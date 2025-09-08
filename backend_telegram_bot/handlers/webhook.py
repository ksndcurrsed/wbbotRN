from aiogram import Router, F
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from config import TOCHKA_API_TOKEN
from models import Payment, User
from datetime import datetime, timedelta
from core.database import async_session
from sqlalchemy.future import select
import logging
import json

logger = logging.getLogger("tochka_webhook")
webhook_router = Router()

async def process_successful_payment_from_webhook(operation_id, amount, purpose, telegram_id=None):
    """Обрабатывает успешную оплату из вебхука"""
    async with async_session() as session:
        # Проверяем, не обработан ли уже этот платеж
        existing_payment = await session.execute(
            select(Payment).where(Payment.invoice_payload == operation_id)
        )
        if existing_payment.scalar_one_or_none():
            logger.info(f"Платеж {operation_id} уже обработан")
            return
        
        # Создаем запись о платеже
        new_payment = Payment(
            telegram_id=telegram_id or "unknown",
            amount=amount,
            service_type=purpose,
            status="paid",
            date=datetime.utcnow(),
            invoice_payload=operation_id,
            provider_payment_charge_id=operation_id
        )
        session.add(new_payment)
        
        # Обновляем пользователя
        if telegram_id:
            result = await session.execute(select(User).where(User.telegram_id == str(telegram_id)))
            user = result.scalar_one_or_none()
            new_user_created = False
            if user is None:
                user = User(telegram_id=str(telegram_id), phone="", is_authorized=False, subscription_until=datetime.utcnow() + timedelta(days=30), autobron_count=3)
                session.add(user)
                new_user_created = True
            
            now = datetime.utcnow()
            
            # Подписка
            if "Подписка" in purpose:
                if user.subscription_until and user.subscription_until > now:
                    user.subscription_until += timedelta(days=30)
                else:
                    user.subscription_until = now + timedelta(days=30)
            # Автоброни
            elif "автоброн" in purpose or "автоброней" in purpose:
                import re
                m = re.search(r"(\d+)", purpose)
                if m:
                    count = int(m.group(1))
                    user.autobron_count = (user.autobron_count or 0) + count
            
            # Отправляем уведомление пользователю
            from main import bot
            try:
                if new_user_created:
                    await bot.send_message(telegram_id, "Вам выданы 1 месяц подписки и 3 авто-брони для проверки нашего бота")
                await bot.send_message(
                    telegram_id,
                    f"✅ Оплата прошла успешно!\n\n"
                    f"Услуга: {purpose}\n"
                    f"Сумма: {amount} ₽\n\n"
                    f"Ваша подписка активирована!"
                )
            except Exception as e:
                logger.error(f"Ошибка при отправке уведомления пользователю {telegram_id}: {e}")
        
        await session.commit()
        logger.info(f"Платеж {operation_id} успешно обработан")

@webhook_router.message(F.text.startswith("/tochka_webhook"))
async def handle_tochka_webhook(message: Message):
    """Обработчик вебхуков от API Точки"""
    try:
        # Парсим данные из сообщения
        webhook_data = json.loads(message.text.replace("/tochka_webhook ", ""))
        
        logger.info(f"Получен вебхук от Точки: {webhook_data}")
        
        # Извлекаем данные платежа
        data = webhook_data.get("Data", {})
        operation_id = data.get("operationId")
        status = data.get("status")
        amount = data.get("amount")
        purpose = data.get("purpose")
        
        # Получаем telegram_id из дополнительных данных
        telegram_id = None
        if "Client" in data:
            client_data = data["Client"]
            telegram_id = client_data.get("telegram_id")
        
        if status == "APPROVED" and operation_id:
            await process_successful_payment_from_webhook(
                operation_id=operation_id,
                amount=amount,
                purpose=purpose,
                telegram_id=telegram_id
            )
            await message.answer("✅ Платеж обработан успешно")
        else:
            logger.warning(f"Получен вебхук с неожиданным статусом: {status}")
            await message.answer(f"⚠️ Получен вебхук со статусом: {status}")
            
    except Exception as e:
        logger.error(f"Ошибка при обработке вебхука: {e}")
        await message.answer(f"❌ Ошибка при обработке вебхука: {str(e)}")

# HTTP обработчик для вебхуков
async def handle_http_webhook(request_data: dict):
    """HTTP обработчик вебхуков от API Точки"""
    try:
        logger.info(f"Получен HTTP вебхук: {request_data}")
        
        # Извлекаем данные платежа
        data = request_data.get("Data", {})
        operation_id = data.get("operationId")
        status = data.get("status")
        amount = data.get("amount")
        purpose = data.get("purpose")
        
        # Получаем telegram_id из дополнительных данных
        telegram_id = None
        if "Client" in data:
            client_data = data["Client"]
            telegram_id = client_data.get("telegram_id")
        
        if status == "APPROVED" and operation_id:
            await process_successful_payment_from_webhook(
                operation_id=operation_id,
                amount=amount,
                purpose=purpose,
                telegram_id=telegram_id
            )
            return {"status": "success"}
        else:
            logger.warning(f"Получен вебхук с неожиданным статусом: {status}")
            return {"status": "ignored", "reason": f"unexpected_status_{status}"}
            
    except Exception as e:
        logger.error(f"Ошибка при обработке HTTP вебхука: {e}")
        return {"status": "error", "error": str(e)} 