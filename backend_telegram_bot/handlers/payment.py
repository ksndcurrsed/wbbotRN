from aiogram import Router, F, Bot
from aiogram.types import CallbackQuery, Message, LabeledPrice, PreCheckoutQuery, InlineKeyboardMarkup, InlineKeyboardButton
from config import TOCHKA_API_TOKEN, TOCHKA_CUSTOMER_CODE, TOCHKA_CLIENT_ID, TOCHKA_WEBHOOK_URL, BOT_TOKEN
from models import Payment
from datetime import datetime, timedelta
from core.database import async_session
from keyboards import payment_menu_kb
import requests
from requests.exceptions import Timeout
import logging

logger = logging.getLogger("tochka_payment")
payment_router = Router()

def get_telegram_bot_url():
    """Получает URL бота для редиректа при неуспешной оплате"""
    # Используем актуальный username бота
    return "https://t.me/timeslots_wb_bot?start=payment_fail"

def get_telegram_start_url():
    """Получает URL для запуска бота с командой /start"""
    # Используем актуальный username бота
    return "https://t.me/timeslots_wb_bot?start=payment_success"

def get_merchant_id():
    """Получить merchantId через API Точки по customerCode из settings."""
    url = f"https://enter.tochka.com/uapi/acquiring/v1.0/retailers?customerCode={TOCHKA_CUSTOMER_CODE}"
    headers = {
        "Authorization": f"Bearer {TOCHKA_API_TOKEN}",
        "Content-Type": "application/json"
    }
    try:
        response = requests.get(url, headers=headers)
        logger.info(f"Запрос merchantId: {response.status_code} {response.text}")
        if response.status_code == 200:
            data = response.json().get("Data", {})
            retailers = data.get("Retailer", [])
            if retailers and isinstance(retailers, list):
                merchant_id = retailers[0].get("merchantId")
                if merchant_id:
                    logger.info(f"Получен merchantId: {merchant_id}")
                    return merchant_id, None
                else:
                    return None, "merchantId не найден в ответе API Точка"
            else:
                return None, "Retailer не найден в ответе API Точка"
        else:
            return None, f"Ошибка API Точка при получении merchantId: {response.status_code} {response.text}"
    except Exception as e:
        logger.exception("Ошибка при получении merchantId через API Точка")
        return None, f"Исключение: {str(e)}"

def create_tochka_payment_link(user_id, amount, purpose, email=None):
    """Создать ссылку на оплату через API Точки"""
    # Получаем merchantId
    merchant_id, error = get_merchant_id()
    if not merchant_id:
        logger.error(f"Не удалось получить merchantId: {error}")
        return None, None, f"Не удалось получить merchantId: {error}"

    url = "https://enter.tochka.com/uapi/acquiring/v1.0/payments_with_receipt"
    
    payload = {
        "Data": {
            "customerCode": TOCHKA_CUSTOMER_CODE,
            "merchantId": merchant_id,
            "amount": amount,
            "purpose": purpose,
            "paymentMode": ["sbp", "card"],
            "redirectUrl": get_telegram_start_url(),
            "failRedirectUrl": get_telegram_bot_url(),
            "Client": {
                "email": email or "user@example.com",
                "telegram_id": str(user_id)
            },
            "Items": [
                {
                    "vatType": "none",
                    "name": purpose,
                    "amount": amount,
                    "quantity": 1,
                    "paymentMethod": "full_payment",
                    "paymentObject": "service",
                    "measure": "шт."
                }
            ]
        }
    }
    logger.info(f"Создаем новую ссылку на оплату для пользователя {user_id}")
    logger.info(f"Payload: {payload}")
    
    headers = {
        "Authorization": f"Bearer {TOCHKA_API_TOKEN}",
        "Content-Type": "application/json"
    }
    
    try:
        response = requests.post(url, headers=headers, json=payload)
        logger.info(f"Ответ API Точка: {response.status_code} {response.text}")
        
        if response.status_code == 200:
            data = response.json().get('Data', {})
            operation_id = data.get('operationId')
            payment_link = data.get('paymentLink')
            
            logger.info(f"operationId: {operation_id}")
            logger.info(f"paymentLink: {payment_link}")
            
            if operation_id and payment_link:
                logger.info(f"Успешно создана ссылка на оплату: {payment_link}")
                return payment_link, operation_id, None
            else:
                error_msg = "Не удалось получить operationId или paymentLink из ответа API"
                logger.error(f"{error_msg}. Ответ: {data}")
                return None, None, error_msg
        else:
            error_msg = f"Ошибка API Точка: {response.status_code} {response.text}"
            logger.error(error_msg)
            return None, None, error_msg
            
    except Exception as e:
        error_msg = f"Исключение при создании ссылки на оплату: {str(e)}"
        logger.error(error_msg)
        return None, None, error_msg

async def get_payment_info(operation_id):
    """Получает информацию о платеже из API Точки"""
    api_url = f"https://enter.tochka.com/uapi/acquiring/v1.0/payments/{operation_id}"
    headers = {"Authorization": f"Bearer {TOCHKA_API_TOKEN}"}
    
    try:
        logger.info(f"Получаем информацию о платеже {operation_id}")
        resp = requests.get(api_url, headers=headers)
        logger.info(f"Ответ API при получении информации о платеже: {resp.status_code}")
        
        if resp.status_code == 200:
            data = resp.json().get('Data', {})
            operation_list = data.get('Operation')
            
            logger.info(f"Данные платежа: {data}")
            logger.info(f"Список операций: {operation_list}")
            
            if isinstance(operation_list, list) and operation_list:
                operation = operation_list[0]
                amount = operation.get('amount')
                purpose = operation.get('purpose', 'Подписка')
                logger.info(f"Найдена информация о платеже: purpose={purpose}, amount={amount}")
                return purpose, amount
            else:
                amount = data.get('amount')
                purpose = data.get('purpose', 'Подписка')
                logger.info(f"Найдена информация о платеже: purpose={purpose}, amount={amount}")
                return purpose, amount
        else:
            logger.error(f"Ошибка API при получении информации о платеже: {resp.status_code} {resp.text}")
            return None
    except Exception as e:
        logger.error(f"Ошибка при получении информации о платеже: {e}")
        logger.exception("Полный стек ошибки:")
        return None

def check_payment_status(operation_id):
    """Проверяет статус платежа и возвращает (status, error)"""
    api_url = f"https://enter.tochka.com/uapi/acquiring/v1.0/payments/{operation_id}"
    headers = {"Authorization": f"Bearer {TOCHKA_API_TOKEN}"}
    
    for attempt in range(2):  # Попробуем 2 раза
        try:
            logger.info(f"Проверяем статус платежа для operation_id: {operation_id} (попытка {attempt + 1})")
            logger.info(f"URL запроса: {api_url}")
            logger.info(f"Заголовки запроса: {headers}")
            
            resp = requests.get(api_url, headers=headers, timeout=10)
            logger.info(f"Ответ API Точка: {resp.status_code}")
            logger.info(f"Текст ответа: {resp.text}")
            
            if resp.status_code == 404:
                logger.error(f"Платеж не найден: {resp.status_code} {resp.text}")
                return None, "Платеж не найден"
            elif resp.status_code != 200:
                logger.error(f"Ошибка API Точка при проверке платежа: {resp.status_code} {resp.text}")
                if attempt == 0:  # Если это первая попытка, попробуем еще раз
                    logger.info("Повторяем запрос...")
                    continue
                return None, f"Ошибка API Точка: {resp.status_code}"
            
            # Логируем полный ответ для отладки
            response_data = resp.json()
            logger.info(f"Полный ответ API: {response_data}")
            
            data = response_data.get('Data', {})
            operation_list = data.get('Operation')
            
            logger.info(f"Data: {data}")
            logger.info(f"Operation list: {operation_list}")
            
            if isinstance(operation_list, list) and operation_list:
                status = operation_list[0].get('status')
                logger.info(f"Статус из operation_list[0]: {status}")
            else:
                status = data.get('status')
                logger.info(f"Статус из data: {status}")
                
            if not status:
                logger.error(f"Статус платежа не найден в ответе API. Полный ответ: {response_data}")
                return None, "Статус платежа не найден"
                
            logger.info(f"Найден статус платежа: {status}")
            
            # Логируем все возможные статусы для отладки
            status_mapping = {
                "CREATED": "Платеж создан, но не оплачен",
                "PENDING": "Платеж в обработке",
                "APPROVED": "Платеж одобрен",
                "REJECTED": "Платеж отклонен",
                "EXPIRED": "Платеж истек",
                "CANCELLED": "Платеж отменен"
            }
            
            status_description = status_mapping.get(status, f"Неизвестный статус: {status}")
            logger.info(f"Описание статуса: {status_description}")
            
            return status, None
            
        except Timeout:
            logger.error(f"Таймаут при проверке платежа (попытка {attempt + 1})")
            if attempt == 0:
                logger.info("Повторяем запрос из-за таймаута...")
                continue
            return None, "Таймаут при проверке платежа"
        except Exception as e:
            logger.error(f"Ошибка при проверке статуса платежа (попытка {attempt + 1}): {e}")
            logger.exception("Полный стек ошибки:")
            if attempt == 0:
                logger.info("Повторяем запрос из-за ошибки...")
                continue
            return None, str(e)
    
    return None, "Не удалось проверить статус платежа после повторных попыток"

@payment_router.callback_query(F.data == "tarif_payment")
async def tarif_payment_handler(callback: CallbackQuery):
    await callback.message.delete()
    await callback.message.answer("⚠️ ВНИМАНИЕ! ⚠️\n🔹 Бот будет работать только на аккаунте, с которого вы производите оплату!\n🔹 Осуществляя оплату убедитесь, под каким аккаунтом сейчас работаете!\n🔹 Перенос подписки и автоброней между аккаунтами не осуществляется!\n🔹 Не пересылайте сообщения с оплатой другим пользователям, это приведет к зачислению средств на другой аккаунт!\n🔹 Осуществляя оплату, вы автоматически соглашаетесь с офертой (https://telegra.ph/Polzovatelskoe-soglashenie-08-13-14)!\nВыберите услугу:", reply_markup=payment_menu_kb)

@payment_router.callback_query(F.data == "pay_subscription")
async def pay_subscription_handler(callback: CallbackQuery):
    """Обработчик для кнопки 'Оплатить' из меню без подписки"""
    await callback.message.delete()
    await callback.message.answer("⚠️ ВНИМАНИЕ! ⚠️\n🔹 Бот будет работать только на аккаунте, с которого вы производите оплату!\n🔹 Осуществляя оплату убедитесь, под каким аккаунтом сейчас работаете!\n🔹 Перенос подписки и автоброней между аккаунтами не осуществляется!\n🔹 Не пересылайте сообщения с оплатой другим пользователям, это приведет к зачислению средств на другой аккаунт!\n🔹 Осуществляя оплату, вы автоматически соглашаетесь с офертой (https://telegra.ph/Polzovatelskoe-soglashenie-08-13-14)!\nВыберите услугу:", reply_markup=payment_menu_kb)

@payment_router.callback_query(F.data == "check_subscription")
async def check_subscription_handler(callback: CallbackQuery):
    """Обработчик для кнопки 'Проверить' подписку"""
    telegram_id = callback.from_user.id
    
    async with async_session() as session:
        from models import User
        from sqlalchemy.future import select
        from handlers.auth import has_unlimited_access, is_privileged_user
        
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        
        if user and has_unlimited_access(user):
            if is_privileged_user(user.telegram_id):
                await callback.message.edit_text(
                    "👑 У вас безлимитный доступ к поиску таймслотов!\n\n"
                    "Вы можете продолжить создание заявки.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                        [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                    ])
                )
            else:
                await callback.message.edit_text(
                    "✅ У вас есть действующая подписка!\n\n"
                    "Вы можете продолжить создание заявки.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                        [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                    ])
                )
        else:
            await callback.message.edit_text(
                "❌ У вас нет действующей подписки.\n\n"
                "Для продолжения необходима оплата.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💳 Оплатить", callback_data="pay_subscription")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
            )
    
    await callback.answer()

async def process_successful_payment(telegram_id, label, amount, operation_id, session):
    from models import Payment, User
    from sqlalchemy.future import select
    now = datetime.utcnow()
    
    # Проверяем, не был ли этот платеж уже обработан
    result = await session.execute(
        select(Payment).where(Payment.invoice_payload == operation_id)
    )
    existing_payment = result.scalar_one_or_none()
    
    if existing_payment:
        logger.info(f"Платеж {operation_id} уже был обработан ранее")
        return existing_payment
    
    new_payment = Payment(
        telegram_id=telegram_id,
        amount=amount,
        service_type=label,
        status="paid",
        date=now,
        invoice_payload=operation_id,
        provider_payment_charge_id=operation_id
    )
    session.add(new_payment)
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    new_user_created = False
    if user is None:
        user = User(telegram_id=telegram_id, phone="", is_authorized=False, subscription_until=now + timedelta(days=30), autobron_count=3)
        session.add(user)
        new_user_created = True
    # Подписка
    if "Подписка" in label:
        if user.subscription_until and user.subscription_until > now:
            user.subscription_until += timedelta(days=30)
        else:
            user.subscription_until = now + timedelta(days=30)
    # Автоброни
    elif "автоброн" in label or "автоброней" in label:
        import re
        m = re.search(r"(\d+)", label)
        if m:
            count = int(m.group(1))
            user.autobron_count = (user.autobron_count or 0) + count
    await session.commit()
    if new_user_created:
        try:
            from main import bot
            await bot.send_message(telegram_id, "Вам выданы 1 месяц подписки и 3 авто-брони для проверки нашего бота")
        except Exception:
            pass
    return new_payment

@payment_router.callback_query(F.data.startswith("pay_"))
async def pay_any(callback: CallbackQuery):
    telegram_id = callback.from_user.id

    data = callback.data
    amount = None
    label = None

    # Поддержка новых callback_data вида pay_100, pay_500_autobron_5 и т.п.
    try:
        if data == "pay_100":
            amount = 100
            label = "Подписка на 30 дней"
        elif data.startswith("pay_") and "_autobron_" in data:
            # Формат: pay_<amount>_autobron_<count>
            parts = data.split("_")
            amount = int(parts[1])
            count = int(parts[-1])
            label = f"{count} автоброней"
        else:
            # Старый формат pay_<amount>
            amount = int(data.split('_')[1])
    except Exception:
        await callback.message.answer("❌ Ошибка при разборе суммы платежа. Попробуйте позже.")
        await callback.answer()
        return

    # Если использован старый формат, маппим в новый лейбл
    if label is None:
        legacy = {
            100: ("Подписка на 30 дней", "Подписка"),
            290: ("Подписка на 30 дней", "Подписка"),
            310: ("1 автобронь", "Автобронь"),
            500: ("5 автоброней", "Автобронь"),
            1000: ("10 автоброней", "Автобронь"),
            3000: ("30 автоброней", "Автобронь"),
            10000: ("100 автоброней", "Автобронь"),
            1050: ("5 автоброней", "Автобронь"),
            1890: ("10 автоброней", "Автобронь"),
            5250: ("30 автоброней", "Автобронь"),
            17500: ("100 автоброней", "Автобронь"),
        }
        if amount not in legacy:
            await callback.message.answer("❌ Неизвестный тариф. Попробуйте позже.")
            await callback.answer()
            return
        label, service_type = legacy[amount]
    else:
        service_type = "Подписка" if "Подписка" in label else "Автобронь"

    # Создаем ссылку на оплату через Tochka API
    payment_link, operation_id, error = create_tochka_payment_link(
        user_id=telegram_id,
        amount=amount,
        purpose=label,
        email=None
    )
    
    if payment_link and operation_id:
        # Создаем клавиатуру с ссылкой на оплату
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", url=payment_link)],
            [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
        ])
        
        await callback.message.answer(
            f"💳 Оплата через Точка Банк\n\n"
            f"Услуга: {label}\n"
            f"Сумма: {amount} ₽\n\n"
            f"Нажмите кнопку ниже для перехода к оплате:",
            reply_markup=markup
        )
    else:
        # Создаем клавиатуру для повторной попытки
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔄 Попробовать снова", callback_data=callback.data)],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
        ])
        
        await callback.message.answer(
            f"❌ Ошибка при создании ссылки на оплату\n\n"
            f"{error or 'Неизвестная ошибка'}",
            reply_markup=markup
        )

# История оплат
@payment_router.callback_query(F.data == "menu_subscription")
async def open_subscription_menu(callback: CallbackQuery):
    from keyboards import tarif_menu_kb
    await callback.message.edit_text("🧾 Подписка и оплата", reply_markup=tarif_menu_kb)
    await callback.answer()

@payment_router.callback_query(F.data == "payment_history")
async def handle_payment_history(callback: CallbackQuery):
    from sqlalchemy.future import select
    from models import Payment, User
    from core.database import async_session
    try:
        print(f"🔍 payment_history clicked by {callback.from_user.id}")
        async with async_session() as session:
            result = await session.execute(select(User).where(User.telegram_id == callback.from_user.id))
            user = result.scalar_one_or_none()
            if not user:
                await callback.message.answer("❌ Пользователь не найден")
                return
            result = await session.execute(select(Payment).where(Payment.telegram_id == callback.from_user.id).order_by(Payment.date.desc()))
            payments = result.scalars().all()
            if not payments:
                await callback.message.answer("💳 История оплат пуста")
                return
            lines = ["💳 История оплат:"]
            for p in payments[:20]:
                lines.append(f"{p.date.strftime('%d.%m.%Y %H:%M')} — {p.service_type} — {p.amount} ₽ — {p.status}")
            await callback.message.answer("\n".join(lines))
    except Exception as e:
        await callback.message.answer(f"❌ Ошибка получения истории оплат: {e}")
        print(f"Ошибка истории оплат: {e}")

@payment_router.callback_query(F.data.startswith("check_payment_"))
async def check_payment_status_handler(callback: CallbackQuery):
    operation_id = None
    try:
        operation_id = callback.data.split("_", 2)[2]
        logger.info(f"Пользователь {callback.from_user.id} проверяет платеж {operation_id}")
        
        if not operation_id:
            logger.error("operation_id пустой")
            await callback.message.edit_text("❌ Ошибка: не удалось получить ID платежа")
            await callback.answer()
            return
            
        logger.info(f"Вызываем check_payment_status для {operation_id}")
        status, error = check_payment_status(operation_id)
        logger.info(f"Результат check_payment_status: status={status}, error={error}")
        
        if status == "APPROVED":
            logger.info("Платеж одобрен, обрабатываем успешную оплату")
            # Получаем информацию о платеже из базы данных или API
            payment_info = await get_payment_info(operation_id)
            if payment_info:
                label, amount = payment_info
                logger.info(f"Получена информация о платеже: label={label}, amount={amount}")
            else:
                # Fallback значения
                label = "Подписка"
                amount = 1000
                logger.info(f"Используем fallback значения: label={label}, amount={amount}")
                
            async with async_session() as session:
                payment = await process_successful_payment(
                    telegram_id=callback.from_user.id,
                    label=label,
                    amount=amount,
                    operation_id=operation_id,
                    session=session
                )
            
            # Создаем клавиатуру с кнопкой возврата к оплате для повторной проверки
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            if payment:
                await callback.message.edit_text(
                    "✅ Оплата прошла успешно!\n\n"
                    "Услуга активирована и готова к использованию.\n\n"
                    "Вы можете проверить статус еще раз или вернуться к оплате.",
                    reply_markup=markup
                )
            else:
                await callback.message.edit_text(
                    "✅ Оплата прошла успешно!\n\n"
                    "Услуга уже была активирована ранее.\n\n"
                    "Вы можете проверить статус еще раз или вернуться к оплате.",
                    reply_markup=markup
                )
                
        elif status == "CREATED":
            logger.info("Платеж создан, но не оплачен")
            # Создаем клавиатуру с кнопкой возврата к оплате
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            try:
                await callback.message.edit_text(
                    "⏳ Платеж создан, но еще не оплачен\n\n"
                    "Для завершения оплаты:\n"
                    "1. Нажмите 'Вернуться к оплате'\n"
                    "2. Выполните платеж\n"
                    "3. Вернитесь и нажмите 'Проверить оплату' снова\n\n"
                    "💳 Используйте кнопку ниже для перехода к оплате",
                    reply_markup=markup
                )
            except Exception as e:
                if "message is not modified" in str(e):
                    logger.info("Сообщение не изменилось, просто отвечаем на callback")
                    await callback.answer("Статус платежа не изменился")
                    return
                else:
                    raise e
        elif status == "PENDING":
            logger.info("Платеж в обработке")
            # Создаем клавиатуру для повторной проверки
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            try:
                await callback.message.edit_text(
                    "⏳ Платеж обрабатывается\n\n"
                    "Попробуйте проверить позже или вернитесь к оплате.",
                    reply_markup=markup
                )
            except Exception as e:
                if "message is not modified" in str(e):
                    logger.info("Сообщение не изменилось, просто отвечаем на callback")
                    await callback.answer("Статус платежа не изменился")
                    return
                else:
                    raise e
        elif status in ["REJECTED", "EXPIRED", "CANCELLED"]:
            logger.info(f"Платеж отклонен/отменен: {status}")
            # Создаем клавиатуру для создания нового платежа
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Создать новый платеж", callback_data="tarif_payment")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            try:
                await callback.message.edit_text(
                    "❌ Платеж был отклонен или отменен\n\n"
                    "Вы можете создать новый платеж или проверить статус еще раз.",
                    reply_markup=markup
                )
            except Exception as e:
                if "message is not modified" in str(e):
                    logger.info("Сообщение не изменилось, просто отвечаем на callback")
                    await callback.answer("Статус платежа не изменился")
                    return
                else:
                    raise e
        elif status is None and error:
            logger.error(f"Ошибка при проверке платежа {operation_id}: {error}")
            # Создаем клавиатуру для повторной попытки
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            try:
                await callback.message.edit_text(
                    f"❌ Ошибка при проверке платежа\n\n"
                    f"Ошибка: {error}\n\n"
                    f"Попробуйте проверить еще раз или вернитесь к оплате.",
                    reply_markup=markup
                )
            except Exception as e:
                if "message is not modified" in str(e):
                    logger.info("Сообщение не изменилось, просто отвечаем на callback")
                    await callback.answer("Статус платежа не изменился")
                    return
                else:
                    raise e
        else:
            logger.error(f"Неизвестный статус платежа {operation_id}: {status}")
            # Создаем клавиатуру для повторной попытки
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            try:
                await callback.message.edit_text(
                    f"❌ Неизвестная ошибка\n\n"
                    f"Статус: {status}\n\n"
                    f"Попробуйте проверить еще раз или вернитесь к оплате.",
                    reply_markup=markup
                )
            except Exception as e:
                if "message is not modified" in str(e):
                    logger.info("Сообщение не изменилось, просто отвечаем на callback")
                    await callback.answer("Статус платежа не изменился")
                    return
                else:
                    raise e
        
        await callback.answer()
    except Exception as e:
        logger.error(f"Ошибка при обработке проверки платежа: {e}")
        logger.exception("Полный стек ошибки:")
        # Создаем клавиатуру для повторной попытки
        if operation_id:
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
        else:
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
        
        try:
            await callback.message.edit_text(
                "❌ Произошла ошибка при проверке платежа\n\n"
                "Попробуйте проверить еще раз или вернитесь к оплате.",
                reply_markup=markup
            )
        except Exception as edit_error:
            if "message is not modified" in str(edit_error):
                logger.info("Сообщение не изменилось при обработке ошибки")
                await callback.answer("Произошла ошибка при проверке платежа")
            else:
                logger.error(f"Ошибка при редактировании сообщения: {edit_error}")
                await callback.answer("Произошла ошибка при проверке платежа")
        await callback.answer()

@payment_router.callback_query(F.data.startswith("return_to_payment_"))
async def return_to_payment_handler(callback: CallbackQuery):
    """Возвращает к ссылке на оплату"""
    try:
        operation_id = callback.data.split("_", 3)[3]
        logger.info(f"Пользователь {callback.from_user.id} возвращается к оплате {operation_id}")
        
        if not operation_id:
            await callback.message.edit_text("❌ Ошибка: не удалось получить ID платежа")
            await callback.answer()
            return
        
        # Получаем информацию о платеже
        payment_info = await get_payment_info(operation_id)
        if payment_info:
            label, amount = payment_info
        else:
            label = "Подписка"
            amount = 1000
        
        # Создаем новую ссылку на оплату
        payment_link, new_operation_id, error = create_tochka_payment_link(
            user_id=callback.from_user.id,
            amount=amount,
            purpose=label,
            email=None
        )
        
        if payment_link and new_operation_id:
            # Создаем клавиатуру с ссылкой на оплату
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Оплатить", url=payment_link)],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{new_operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            await callback.message.edit_text(
                f"💳 Оплата через Точка Банк\n\n"
                f"Услуга: {label}\n"
                f"Сумма: {amount} ₽\n\n"
                f"Нажмите кнопку ниже для перехода к оплате:",
                reply_markup=markup
            )
        else:
            # Создаем клавиатуру для повторной попытки
            markup = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
                [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
                [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
            ])
            
            await callback.message.edit_text(
                f"❌ Ошибка при создании ссылки на оплату\n\n"
                f"Ошибка: {error}\n\n"
                f"Попробуйте еще раз или проверьте статус платежа.",
                reply_markup=markup
            )
        
        await callback.answer()
        
    except Exception as e:
        logger.error(f"Ошибка при возврате к оплате: {e}")
        # Создаем клавиатуру для повторной попытки
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="💳 Вернуться к оплате", callback_data=f"return_to_payment_{operation_id}")],
            [InlineKeyboardButton(text="🔄 Проверить оплату", callback_data=f"check_payment_{operation_id}")],
            [InlineKeyboardButton(text="❌ Отмена", callback_data="cancel_payment")]
        ])
        
        await callback.message.edit_text(
            "❌ Произошла ошибка при возврате к оплате\n\n"
            "Попробуйте еще раз или проверьте статус платежа.",
            reply_markup=markup
        )
        await callback.answer()

@payment_router.callback_query(F.data == "cancel_payment")
async def cancel_payment_handler(callback: CallbackQuery):
    await callback.message.delete()
    await callback.answer("Оплата отменена")
