from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile
from keyboards import main_menu_kb, get_timeslots_menu_kb, tarif_menu_kb, payment_menu_kb
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from states import AuthStates
import random
import string
import asyncio

# 🔧 ВАЖНО: Главная страница веб-приложения теперь доступна по роуту /zhopapeniszalupa/
# вместо корневого пути / для избежания конфликтов с Django

start_router = Router()

# 🔧 DEBUG: Специальные debug команды
@start_router.message(F.text == "/debug")
async def debug_command(message: Message):
    """DEBUG: Проверка работы обработчиков"""
    print(f"🔍 DEBUG: Получена команда /debug от {message.from_user.id}")
    await message.answer("🔧 **DEBUG WORKS!** ✅\n\n"
                        "**Доступные команды:**\n"
                        "• `/users` - список всех пользователей\n"
                        "• `/user_info <id>` - информация о пользователе\n"
                        "• `/db_stats` - статистика базы данных\n"
                        "• `/clear_autobook` - удалить все заявки автоброни\n"
                        "• `/clear_timeslots` - удалить все заявки поиска таймслотов\n"
                        "• `/clear_all_requests` - удалить все заявки\n\n"
                        "Обработчик работает корректно!")

@start_router.message(F.text == "/ping")
async def ping_command(message: Message):
    """DEBUG: Простой ping-pong тест"""
    print(f"🔍 PING: Получена команда /ping от {message.from_user.id}")
    await message.answer("🏓 **Pong!** ✅")

@start_router.message(F.text == "/start")
async def start(message: Message):
    try:
        await message.delete()
    except:
        pass
    try:
        await message.answer(
            f"Привет, {message.from_user.first_name}\n"
            "Я известный Слотбот-100 от Фулфилмент Царицыно\n"
            "И вот что я умею на  Wildberries:\n"
            "✅Бронировать поставки\n"
            "✅Искать слоты\n"
            "✅Перераспределять товары.\n\n"
            "Уникальное предложение любая автобронь по 100р\n\n"
            "Фулфилмент Царицыно\n"
            "FBO(FBW) и FBS\n\n"
            "✔️ Фулфилмент Царицыно в Москве\n"
            "📍 Автомобильный проезд 10 стр 14 \n"
            "✔️ Фулфилмент Царицыно в Санкт-Петербурге\n"
            "📍ул. Фабричная, 1н\n"
            "✔️ Фулфилмент Царицыно в Казани\n"
            "📍 8 фулфилментов\n\n"
            "Также у нас услуги по логистике\n"
            "✔️ Забор грузов с южных ворот и карго в Москве\n"
            "✔️ Карго-доставка: Китай -> Москва и Казань \n"
            "✔️ Доставка ВБ по всей России (полный список - по запросу)\n\n"
            "Свяжитесь с нами:\n"
            "✉️Поддержка https://t.me/Zeitbers\n"
            "📢Канал Слотбот-100 https://t.me/zeitberspro",
            reply_markup=main_menu_kb
        )
    except Exception as e:
        await message.answer("Привет! Я Слотбот-100", reply_markup=main_menu_kb)
        print(f"Start error: {e}")

@start_router.message(F.text.startswith("/start payment_success"))
async def payment_success_start(message: Message):
    """Обработчик для редиректа после успешной оплаты"""
    try:
        await message.delete()
    except:
        pass
    
    await message.answer(
        "🎉 **Оплата прошла успешно!**\n\n"
        "✅ Ваша услуга активирована\n"
        "🚀 Теперь вы можете пользоваться всеми возможностями бота\n\n"
        "📋 **Доступные функции:**\n"
        "• 🔍 Поиск свободных слотов\n"
        "• 📦 Автобронирование поставок\n"
        "• 📊 Статистика и аналитика\n"
        "• 🔄 Перераспределение товаров\n\n"
        "Выберите нужную функцию в меню ниже 👇\n\n"
        "💬 Поддержка: https://t.me/Zeitbers",
        reply_markup=main_menu_kb
    )

@start_router.message(F.text.startswith("/start payment_fail"))
async def payment_fail_start(message: Message):
    """Обработчик для редиректа после неуспешной оплаты"""
    try:
        await message.delete()
    except:
        pass
    
    await message.answer(
        "❌ **Оплата не была завершена**\n\n"
        "Возможные причины:\n"
        "• Недостаточно средств на карте\n"
        "• Банк отклонил операцию\n"
        "• Технические проблемы\n\n"
        "🔄 **Что делать:**\n"
        "• Попробуйте оплатить снова\n"
        "• Используйте другую карту\n"
        "• Обратитесь в поддержку\n\n"
        "💬 Поддержка: https://t.me/Zeitbers",
        reply_markup=main_menu_kb
    )

@start_router.message(F.text.startswith("/start create_request"))
async def create_request_start(message: Message):
    """Обработчик для создания запроса"""
    try:
        await message.delete()
    except:
        pass
    
    # Просто вызываем существующий обработчик /start
    await start(message)

@start_router.message(F.text.startswith("/start payment"))
async def payment_start(message: Message):
    """Обработчик для оплаты - ведет на menu_subscription"""
    try:
        await message.delete()
    except:
        pass
    
    # Перенаправляем на tarif_payment
    await message.answer(
        "💳 **Оплата услуг**\n\n"
        "Выберите тариф для оплаты:",
        reply_markup=payment_menu_kb
    )

@start_router.message(F.text.startswith("/start payment_history"))
async def payment_history_start(message: Message):
    """Обработчик для просмотра истории платежей"""
    try:
        await message.delete()
    except:
        pass
    
    await message.answer(
        "📜 История платежей\n\n"
        "Здесь будет отображаться история ваших платежей.\n\n"
        "💡 Для просмотра детальной информации используйте веб-приложение.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🌐 Открыть веб-приложение", callback_data="main_redistribution")],
            [InlineKeyboardButton(text="🏠", callback_data="main_menu")]
        ])
    )

# 🔧 ПРОСТОЙ ТЕСТ ОБРАБОТЧИКА
@start_router.message(F.text == "/test")
async def simple_test(message: Message):
    """Простой тест для проверки обработчиков"""
    await message.answer("✅ Тест работает!")
    print(f"Test command handled for {message.from_user.id}")

# 🔧 ОТЛАДОЧНЫЕ КОМАНДЫ ДЛЯ БД
@start_router.message(F.text == "/users")
async def debug_users(message: Message):
    """Показывает всех пользователей из БД"""
    try:
        from core.database import async_session
        from models import User
        from sqlalchemy.future import select
        
        async with async_session() as session:
            result = await session.execute(select(User))
            users = result.scalars().all()
            
            if not users:
                await message.answer("📊 База данных пользователей пуста")
                return
            
            response = f"👥 **Пользователи в БД ({len(users)}):**\n\n"
            
            for user in users:
                phone = user.phone if user.phone else "❌ Не указан"
                authorized = "✅ Да" if user.is_authorized else "❌ Нет"
                subscription = user.subscription_until.strftime("%d.%m.%Y") if user.subscription_until else "❌ Нет"
                
                response += f"🆔 **ID:** `{user.telegram_id}`\n"
                response += f"📱 **Телефон:** `{phone}`\n"
                response += f"🔐 **Авторизован:** {authorized}\n"
                response += f"💰 **Подписка до:** {subscription}\n"
                response += f"🎯 **Автобронь:** {user.autobron_count}\n"
                response += f"📅 **Создан:** {user.created_at.strftime('%d.%m.%Y %H:%M')}\n"
                response += "─" * 30 + "\n"
            
            # Отправляем по частям если текст слишком длинный
            if len(response) > 4000:
                parts = [response[i:i+4000] for i in range(0, len(response), 4000)]
                for part in parts:
                    await message.answer(part, parse_mode="Markdown")
            else:
                await message.answer(response, parse_mode="Markdown")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка получения пользователей: `{str(e)}`", parse_mode="Markdown")
        print(f"Debug users error: {e}")

@start_router.message(F.text.startswith("/user_info"))
async def debug_user_info(message: Message):
    """Показывает информацию о конкретном пользователе. Использование: /user_info 123456789"""
    try:
        parts = message.text.split()
        if len(parts) != 2:
            await message.answer("📝 **Использование:** `/user_info <telegram_id>`\n**Пример:** `/user_info 123456789`", parse_mode="Markdown")
            return
            
        try:
            user_id = int(parts[1])
        except ValueError:
            await message.answer("❌ **Ошибка:** ID должен быть числом", parse_mode="Markdown")
            return
        
        from core.database import async_session
        from models import User, AutobookRequest, TimeslotRequest, Payment
        from sqlalchemy.future import select
        from sqlalchemy import func
        
        async with async_session() as session:
            # Получаем пользователя
            result = await session.execute(select(User).where(User.telegram_id == user_id))
            user = result.scalar_one_or_none()
            
            if not user:
                await message.answer(f"❌ **Пользователь с ID `{user_id}` не найден**", parse_mode="Markdown")
                return
            
            # Статистика по заявкам автобронирования
            autobook_result = await session.execute(
                select(func.count(AutobookRequest.id)).where(AutobookRequest.user_id == user.id)
            )
            autobook_count = autobook_result.scalar() or 0
            
            # Статистика по заявкам поиска слотов
            timeslot_result = await session.execute(
                select(func.count(TimeslotRequest.id)).where(TimeslotRequest.user_id == user.id)
            )
            timeslot_count = timeslot_result.scalar() or 0
            
            # Статистика по платежам
            payment_result = await session.execute(
                select(func.count(Payment.id)).where(Payment.user_id == user.id)
            )
            payment_count = payment_result.scalar() or 0
            
            phone = user.phone if user.phone else "❌ Не указан"
            authorized = "✅ Да" if user.is_authorized else "❌ Нет"
            subscription = user.subscription_until.strftime("%d.%m.%Y %H:%M") if user.subscription_until else "❌ Нет"
            
            response = f"👤 **Информация о пользователе**\n\n"
            response += f"🆔 **Telegram ID:** `{user.telegram_id}`\n"
            response += f"📱 **Телефон:** `{phone}`\n"
            response += f"🔐 **Авторизован:** {authorized}\n"
            response += f"💰 **Подписка до:** {subscription}\n"
            response += f"🎯 **Остаток автобронь:** {user.autobron_count}\n"
            response += f"📅 **Создан:** {user.created_at.strftime('%d.%m.%Y %H:%M')}\n"
            response += f"🔄 **Обновлен:** {user.updated_at.strftime('%d.%m.%Y %H:%M')}\n\n"
            response += f"📊 **Статистика активности:**\n"
            response += f"⚡️ **Заявки автобронь:** {autobook_count}\n"
            response += f"🔍 **Заявки поиска:** {timeslot_count}\n"
            response += f"💳 **Платежи:** {payment_count}\n"
            
            await message.answer(response, parse_mode="Markdown")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка получения информации: `{str(e)}`", parse_mode="Markdown")
        print(f"Debug user info error: {e}")

@start_router.message(F.text == "/db_stats")
async def debug_db_stats(message: Message):
    """Показывает общую статистику по БД"""
    try:
        from core.database import async_session
        from models import User, AutobookRequest, TimeslotRequest, Payment, Warehouse
        from sqlalchemy.future import select
        from sqlalchemy import func
        
        async with async_session() as session:
            # Считаем записи в каждой таблице
            users_result = await session.execute(select(func.count(User.id)))
            users_count = users_result.scalar() or 0
            
            autobook_result = await session.execute(select(func.count(AutobookRequest.id)))
            autobook_count = autobook_result.scalar() or 0
            
            timeslot_result = await session.execute(select(func.count(TimeslotRequest.id)))
            timeslot_count = timeslot_result.scalar() or 0
            
            payment_result = await session.execute(select(func.count(Payment.id)))
            payment_count = payment_result.scalar() or 0
            
            warehouse_result = await session.execute(select(func.count(Warehouse.id)))
            warehouse_count = warehouse_result.scalar() or 0
            
            # Считаем авторизованных пользователей
            auth_result = await session.execute(
                select(func.count(User.id)).where(User.is_authorized == True)
            )
            auth_count = auth_result.scalar() or 0
            
            response = f"📊 **Статистика базы данных**\n\n"
            response += f"👥 **Пользователи:** {users_count} (авторизовано: {auth_count})\n"
            response += f"⚡️ **Заявки автобронь:** {autobook_count}\n"
            response += f"🔍 **Заявки поиска:** {timeslot_count}\n"
            response += f"💳 **Платежи:** {payment_count}\n"
            response += f"🏬 **Склады:** {warehouse_count}\n\n"
            response += f"🔢 **Всего записей:** {users_count + autobook_count + timeslot_count + payment_count + warehouse_count}\n"
            
            await message.answer(response, parse_mode="Markdown")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка получения статистики: `{str(e)}`", parse_mode="Markdown")
        print(f"Debug db stats error: {e}")

@start_router.callback_query(F.data == "close_menu")
async def close_menu(callback: CallbackQuery):
    try:
        await callback.message.delete()
        await callback.answer()
        print(f"Close menu handled for {callback.from_user.id}")
    except Exception as e:
        await callback.answer()
        print(f"Close menu error: {e}")

# Временные обработчики для кнопок главного меню
@start_router.callback_query(F.data == "requests")
async def requests_handler(callback: CallbackQuery):
    """Открывает веб-приложение со списком запросов"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗒 Открыть список запросов", web_app=WebAppInfo(url=f"{webapp_url.rstrip('/')}/requests/?user_id={user_id}"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "🗒 **Список запросов**\n\n"
        "Здесь вы можете просмотреть все ваши заявки на поиск таймслотов и автоброни.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Requests button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "statistics")
async def statistics_handler(callback: CallbackQuery):
    """Открывает веб-приложение со статистикой слотов"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌟 Открыть статистику слотов", web_app=WebAppInfo(url=f"{webapp_url.rstrip('/')}/statistics/?user_id={user_id}"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "🌟 **Статистика слотов**\n\n"
        "Детальная статистика по найденным таймслотам и успешным бронированиям.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Statistics button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "analytics")
async def analytics_handler(callback: CallbackQuery):
    """Открывает веб-приложение с аналитикой слотов"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Открыть аналитику слотов", web_app=WebAppInfo(url=f"{webapp_url.rstrip('/')}/analytics/?user_id={user_id}"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "📊 **Аналитика слотов**\n\n"
        "Графики и аналитика по эффективности поиска таймслотов.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Analytics button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "quotas")
async def quotas_handler(callback: CallbackQuery):
    """Открывает веб-приложение со статистикой квот"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📈 Открыть статистику квот", web_app=WebAppInfo(url=f"{webapp_url.rstrip('/')}/quotas/?user_id={user_id}"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "📈 **Квоты - статистика**\n\n"
        "Статистика использования квот по складам и товарам.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Quotas button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "redistribution")
async def redistribution_handler(callback: CallbackQuery):
    """Открывает веб-приложение с перераспределением квот"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📉 Открыть перераспределение квот", web_app=WebAppInfo(url=f"{webapp_url.rstrip('/')}/redistribution/?user_id={user_id}"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "📉 **Квоты - Перераспределение**\n\n"
        "Инструменты для перераспределения квот между складами.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Redistribution button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "main_redistribution")
async def main_redistribution_handler(callback: CallbackQuery):
    """Открывает веб-приложение с главной страницей (перераспределение товаров)"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    user_id = callback.from_user.id
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    # Создаем URL с user_id для главной страницы (новый роут zhopapeniszalupa)
    webapp_url_with_user = f"{webapp_url.rstrip('/')}/zhopapeniszalupa/?user_id={user_id}"
    
    print(f"🔍 DEBUG: Сформирован URL для главной страницы: {webapp_url_with_user}")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚚 Открыть главную страницу", web_app=WebAppInfo(url=webapp_url_with_user))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "🚚 **Главная страница - Перераспределение товаров**\n\n"
        "Инструменты для перераспределения товаров между складами.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Main page (zhopapeniszalupa) button handled for {user_id}")

@start_router.callback_query(F.data == "instruction")
async def instruction_handler(callback: CallbackQuery):
    """Отправляет PDF инструкцию пользователю"""
    try:
        # Проверяем, что пользователь может получать файлы
        if not callback.from_user:
            await callback.answer("❌ Ошибка: пользователь не найден")
            return
        
        print(f"📃 User {callback.from_user.id} requested instruction PDF")
        # Путь к PDF файлу
        pdf_path = "instruction.pdf"
        
        # Показываем текущую рабочую директорию для отладки
        import os
        current_dir = os.getcwd()
        print(f"🔍 Current working directory: {current_dir}")
        print(f"🔍 Looking for PDF at: {os.path.abspath(pdf_path)}")
        
        # Проверяем, существует ли файл
        import os
        if not os.path.exists(pdf_path):
            # Пробуем альтернативные пути
            alternative_paths = [
                "/app/instruction.pdf",  # Docker контейнер
                "./instruction.pdf",     # Текущая директория
                "../instruction.pdf",    # Родительская директория
                "backend_telegram_bot/instruction.pdf"  # Относительный путь
            ]
            
            for alt_path in alternative_paths:
                if os.path.exists(alt_path):
                    pdf_path = alt_path
                    print(f"✅ Found PDF at alternative path: {pdf_path}")
                    break
            else:
                await callback.answer("❌ Файл инструкции не найден")
                print(f"❌ Instruction PDF not found at any path")
                print(f"🔍 Tried paths: {[pdf_path] + alternative_paths}")
                return
        
        # Проверяем, что файл действительно является PDF
        if not pdf_path.lower().endswith('.pdf'):
            await callback.answer("❌ Файл не является PDF документом")
            print(f"File {pdf_path} is not a PDF")
            return
        
        # Проверяем, что файл доступен для чтения
        if not os.access(pdf_path, os.R_OK):
            await callback.answer("❌ Файл недоступен для чтения")
            print(f"File {pdf_path} is not readable")
            return
        
        # Проверяем размер файла (не должен быть слишком большим)
        file_size = os.path.getsize(pdf_path)
        max_size = 50 * 1024 * 1024  # 50 MB
        if file_size > max_size:
            await callback.answer("❌ Файл слишком большой для отправки")
            print(f"File {pdf_path} is too large: {file_size} bytes")
            return
        
        # Отправляем PDF файл
        print(f"📤 Preparing to send PDF: {pdf_path}")
        document = FSInputFile(pdf_path)
        
        # Получаем размер файла для информации
        file_size = os.path.getsize(pdf_path)
        file_size_mb = round(file_size / (1024 * 1024), 1)
        print(f"📁 File size: {file_size_mb} MB")
        
        await callback.message.answer_document(
            document=document,
            caption=f"📃 **Инструкция по использованию бота**\n\n"
                    f"📁 Размер файла: {file_size_mb} MB\n\n"
                    "📋 **Содержание инструкции:**\n"
                    "• 🚀 Автобронирование поставок\n"
                    "• 🔍 Поиск таймслотов\n"
                    "• 💳 Оплата и подписки\n"
                    "• ⚙️ Настройки и конфигурация\n\n"
                    "📖 Откройте файл для подробного изучения"
        )
        
        await callback.answer("✅ Инструкция отправлена")
        print(f"✅ Instruction PDF sent to user {callback.from_user.id}")
        print(f"📁 File: {pdf_path}, Size: {file_size_mb} MB")
        
    except Exception as e:
        await callback.answer("❌ Ошибка при отправке инструкции")
        print(f"❌ Error sending instruction PDF: {e}")
        print(f"🔍 User ID: {callback.from_user.id}, File path: {pdf_path}")
        
        # Пытаемся отправить более подробную информацию об ошибке
        try:
            await callback.message.answer(
                f"❌ **Ошибка при отправке инструкции**\n\n"
                f"🔍 **Детали ошибки:**\n"
                f"• Тип: {type(e).__name__}\n"
                f"• Описание: {str(e)}\n\n"
                f"📞 Обратитесь к администратору для решения проблемы"
            )
        except:
            pass  # Если не удалось отправить детали ошибки, просто игнорируем




@start_router.callback_query(F.data == "main_menu")
async def main_menu_handler(callback):
    await callback.message.delete()
    try:
        await callback.message.answer(
            f"Привет, {callback.from_user.first_name}\n"
            "Я известный Слотбот-100 от Фулфилмент Царицыно\n"
            "И вот что я умею на  Wildberries:\n"
            "✅Бронировать поставки\n"
            "✅Искать слоты\n"
            "✅Перераспределять товары.\n\n"
            "Уникальное предложение любая автобронь по 100р\n\n"
            "Фулфилмент Царицыно\n"
            "FBO(FBW) и FBS\n\n"
            "✔️ Фулфилмент Царицыно в Москве\n"
            "📍 Автомобильный проезд 10 стр 14 \n"
            "✔️ Фулфилмент Царицыно в Санкт-Петербурге\n"
            "📍ул. Фабричная, 1н\n"
            "✔️ Фулфилмент Царицыно в Казани\n"
            "📍 8 фулфилментов\n\n"
            "Также у нас услуги по логистике\n"
            "✔️ Забор грузов с южных ворот и карго в Москве\n"
            "✔️ Карго-доставка: Китай -> Москва и Казань \n"
            "✔️ Доставка ВБ по всей России (полный список - по запросу)\n\n"
            "Свяжитесь с нами:\n"
            "✉️Поддержка https://t.me/Zeitbers\n"
            "📢Канал Слотбот-100 https://t.me/zeitberspro",
            reply_markup=main_menu_kb
        )
    except Exception as e:
        await callback.message.answer("Привет! Я Слотбот-100", reply_markup=main_menu_kb)
    await callback.answer()

@start_router.message(F.text == "/clear_autobook")
async def clear_autobook_requests(message: Message):
    """Удаляет все заявки автоброни из базы данных"""
    try:
        from core.database import async_session
        from models import AutobookRequest
        from sqlalchemy.future import select
        from sqlalchemy import delete
        
        async with async_session() as session:
            # Сначала подсчитаем количество заявок
            count_result = await session.execute(select(AutobookRequest.id))
            total_count = len(count_result.all())
            
            if total_count == 0:
                await message.answer("✅ Заявок автоброни для удаления не найдено")
                return
            
            # Удаляем все заявки автоброни
            await session.execute(delete(AutobookRequest))
            await session.commit()
            
            await message.answer(f"✅ Успешно удалено {total_count} заявок автоброни из базы данных")
            print(f"Clear autobook requests: {total_count} records deleted by user {message.from_user.id}")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка при удалении заявок автоброни: `{str(e)}`", parse_mode="Markdown")
        print(f"Clear autobook error: {e}")

@start_router.message(F.text == "/clear_timeslots")
async def clear_timeslot_requests(message: Message):
    """Удаляет все заявки поиска таймслотов из базы данных"""
    try:
        from core.database import async_session
        from models import TimeslotRequest
        from sqlalchemy.future import select
        from sqlalchemy import delete
        
        async with async_session() as session:
            # Сначала подсчитаем количество заявок
            count_result = await session.execute(select(TimeslotRequest.id))
            total_count = len(count_result.all())
            
            if total_count == 0:
                await message.answer("✅ Заявок поиска таймслотов для удаления не найдено")
                return
            
            # Удаляем все заявки поиска таймслотов
            await session.execute(delete(TimeslotRequest))
            await session.commit()
            
            await message.answer(f"✅ Успешно удалено {total_count} заявок поиска таймслотов из базы данных")
            print(f"Clear timeslot requests: {total_count} records deleted by user {message.from_user.id}")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка при удалении заявок поиска таймслотов: `{str(e)}`", parse_mode="Markdown")
        print(f"Clear timeslot error: {e}")

@start_router.message(F.text == "/clear_all_requests")
async def clear_all_requests(message: Message):
    """Удаляет все заявки (автоброни и поиска таймслотов) из базы данных"""
    try:
        from core.database import async_session
        from models import AutobookRequest, TimeslotRequest
        from sqlalchemy.future import select
        from sqlalchemy import delete
        
        async with async_session() as session:
            # Подсчитываем количество заявок каждого типа
            autobook_count_result = await session.execute(select(AutobookRequest.id))
            autobook_count = len(autobook_count_result.all())
            
            timeslot_count_result = await session.execute(select(TimeslotRequest.id))
            timeslot_count = len(timeslot_count_result.all())
            
            total_count = autobook_count + timeslot_count
            
            if total_count == 0:
                await message.answer("✅ Заявок для удаления не найдено")
                return
            
            # Удаляем все заявки
            await session.execute(delete(AutobookRequest))
            await session.execute(delete(TimeslotRequest))
            await session.commit()
            
            await message.answer(f"✅ Успешно удалено {total_count} заявок из базы данных:\n"
                               f"• Заявок автоброни: {autobook_count}\n"
                               f"• Заявок поиска таймслотов: {timeslot_count}")
            print(f"Clear all requests: {total_count} records deleted by user {message.from_user.id}")
                
    except Exception as e:
        await message.answer(f"❌ Ошибка при удалении заявок: `{str(e)}`", parse_mode="Markdown")
        print(f"Clear all requests error: {e}")

@start_router.message(F.text == "/check_queue")
async def check_queue(message: Message):
    """Проверяет и запускает очередь заявок пользователя"""
    try:
        from core.database import async_session
        from models import AutobookRequest, TimeslotRequest
        from sqlalchemy.future import select
        from handlers.autobook import WildberriesAutobookManager
        
        async with async_session() as session:
            # Проверяем активные заявки
            auto_active = await session.execute(
                select(AutobookRequest.id).where(
                    AutobookRequest.telegram_id == message.from_user.id,
                    AutobookRequest.status.in_(["pending", "searching"]) 
                )
            )
            time_active = await session.execute(
                select(TimeslotRequest.id).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status.in_(["pending", "searching"]) 
                )
            )
            
            active_auto = auto_active.scalars().first()
            active_time = time_active.scalars().first()
            
            if active_auto or active_time:
                await message.answer("⏳ У вас есть активные заявки. Очередь не запускается.")
                return
            
            # Проверяем заявки в очереди
            queued_auto = await session.execute(
                select(AutobookRequest).where(
                    AutobookRequest.telegram_id == message.from_user.id,
                    AutobookRequest.status == "queued"
                ).order_by(AutobookRequest.created_at.asc())
            )
            queued_time = await session.execute(
                select(TimeslotRequest).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status == "queued"
                ).order_by(TimeslotRequest.created_at.asc())
            )
            
            queued_auto_req = queued_auto.scalars().first()
            queued_time_req = queued_time.scalars().first()
            
            if not queued_auto_req and not queued_time_req:
                await message.answer("📭 Очередь пуста.")
                return
            
            # Запускаем очередь
            manager = WildberriesAutobookManager(message.from_user.id)
            await manager.start_next_queued_request(message.bot)
            
            await message.answer("✅ Очередь проверена и запущена.")
            
    except Exception as e:
        await message.answer(f"❌ Ошибка при проверке очереди: {e}")
        print(f"Check queue error: {e}")


@start_router.message(F.text == "/check_timeslot_queue")
async def check_timeslot_queue(message: Message):
    """Проверяет и запускает очередь заявок таймслотов пользователя"""
    try:
        from core.database import async_session
        from models import TimeslotRequest
        from sqlalchemy.future import select
        
        async with async_session() as session:
            # Проверяем активные заявки таймслотов
            time_active = await session.execute(
                select(TimeslotRequest.id).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status.in_(["pending", "searching"]) 
                )
            )
            
            active_time = time_active.scalars().first()
            
            if active_time:
                await message.answer("⏳ У вас есть активные заявки таймслотов. Очередь не запускается.")
                return
            
            # Проверяем заявки таймслотов в очереди
            queued_time = await session.execute(
                select(TimeslotRequest).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status == "queued"
                ).order_by(TimeslotRequest.created_at.asc())
            )
            
            queued_time_req = queued_time.scalars().first()
            
            if not queued_time_req:
                await message.answer("📭 Очередь таймслотов пуста.")
                return
            
            # Запускаем очередь таймслотов
            from handlers.timeslots import search_timeslot_worker
            asyncio.create_task(search_timeslot_worker(
                telegram_id=message.from_user.id,
                req_id=queued_time_req.id,
                warehouse_name=queued_time_req.warehouse_name,
                supply_type=queued_time_req.supply_type,
                date_choice=queued_time_req.date_choice,
                coefficient=queued_time_req.coefficient,
                bot=message.bot
            ))
            
            await message.answer(f"✅ Запущена заявка таймслота #{queued_time_req.id} из очереди.")
            
    except Exception as e:
        await message.answer(f"❌ Ошибка при проверке очереди таймслотов: {e}")
        print(f"Check timeslot queue error: {e}")


@start_router.message(F.text == "/check_all_queues")
async def check_all_queues(message: Message):
    """Проверяет и запускает общую очередь всех типов заявок пользователя"""
    try:
        from core.database import async_session
        from models import AutobookRequest, TimeslotRequest
        from sqlalchemy.future import select
        
        async with async_session() as session:
            # Проверяем активные заявки всех типов
            auto_active = await session.execute(
                select(AutobookRequest.id).where(
                    AutobookRequest.telegram_id == message.from_user.id,
                    AutobookRequest.status.in_(["pending", "searching"]) 
                )
            )
            time_active = await session.execute(
                select(TimeslotRequest.id).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status.in_(["pending", "searching"]) 
                )
            )
            
            active_auto = auto_active.scalars().first()
            active_time = time_active.scalars().first()
            
            if active_auto or active_time:
                await message.answer("⏳ У вас есть активные заявки. Очередь не запускается.")
                return
            
            # Проверяем заявки в очереди всех типов
            queued_auto = await session.execute(
                select(AutobookRequest).where(
                    AutobookRequest.telegram_id == message.from_user.id,
                    AutobookRequest.status == "queued"
                ).order_by(AutobookRequest.created_at.asc())
            )
            queued_time = await session.execute(
                select(TimeslotRequest).where(
                    TimeslotRequest.telegram_id == message.from_user.id,
                    TimeslotRequest.status == "queued"
                ).order_by(TimeslotRequest.created_at.asc())
            )
            
            queued_auto_req = queued_auto.scalars().first()
            queued_time_req = queued_time.scalars().first()
            
            if not queued_auto_req and not queued_time_req:
                await message.answer("📭 Очередь пуста.")
                return
            
            # Запускаем общую очередь
            from handlers.autobook import WildberriesAutobookManager
            manager = WildberriesAutobookManager(message.from_user.id)
            await manager.start_next_queued_request(message.bot)
            
            await message.answer("✅ Общая очередь проверена и запущена.")
            
    except Exception as e:
        await message.answer(f"❌ Ошибка при проверке общей очереди: {e}")
        print(f"Check all queues error: {e}")

@start_router.message(F.text == "/status")
async def show_status(message: Message):
    """Показывает статус всех заявок пользователя"""
    try:
        from core.database import async_session
        from models import AutobookRequest, TimeslotRequest
        from sqlalchemy.future import select
        
        async with async_session() as session:
            # Получаем все заявки пользователя
            auto_requests = await session.execute(
                select(AutobookRequest).where(
                    AutobookRequest.telegram_id == message.from_user.id
                ).order_by(AutobookRequest.created_at.desc())
            )
            time_requests = await session.execute(
                select(TimeslotRequest).where(
                    TimeslotRequest.telegram_id == message.from_user.id
                ).order_by(TimeslotRequest.created_at.desc())
            )
            
            auto_list = auto_requests.scalars().all()
            time_list = time_requests.scalars().all()
            
            if not auto_list and not time_list:
                await message.answer("📭 У вас нет заявок.")
                return
            
            # Формируем отчет
            report = "📊 **Статус ваших заявок:**\n\n"
            
            if auto_list:
                report += "🤖 **Автобронирование:**\n"
                for req in auto_list[:5]:  # Показываем последние 5
                    status_emoji = {
                        'pending': '⏳',
                        'searching': '🔍',
                        'queued': '📋',
                        'completed': '✅',
                        'failed': '❌'
                    }.get(req.status, '❓')
                    report += f"{status_emoji} #{req.id}: {req.warehouse_name} - {req.date_choice} ({req.status})\n"
                if len(auto_list) > 5:
                    report += f"... и еще {len(auto_list) - 5} заявок\n"
                report += "\n"
            
            if time_list:
                report += "⏰ **Поиск таймслотов:**\n"
                for req in time_list[:5]:  # Показываем последние 5
                    status_emoji = {
                        'pending': '⏳',
                        'searching': '🔍',
                        'queued': '📋',
                        'completed': '✅',
                        'failed': '❌'
                    }.get(req.status, '❓')
                    report += f"{status_emoji} #{req.id}: {req.warehouse_name} - {req.date_choice} ({req.status})\n"
                if len(time_list) > 5:
                    report += f"... и еще {len(time_list) - 5} заявок\n"
            
            await message.answer(report, parse_mode="Markdown")
            
    except Exception as e:
        await message.answer(f"❌ Ошибка при получении статуса: {e}")
        print(f"Show status error: {e}")

@start_router.message(F.text == "/stop_queue_checker")
async def stop_queue_checker(message: Message):
    """Останавливает автоматическую проверку очереди пользователя"""
    try:
        from handlers.autobook import WildberriesAutobookManager
        
        manager = WildberriesAutobookManager(message.from_user.id)
        await manager.stop_auto_queue_checker()
        
        await message.answer("⏹️ Автоматическая проверка очереди остановлена.")
        
    except Exception as e:
        await message.answer(f"❌ Ошибка при остановке проверки очереди: {e}")
        print(f"Stop queue checker error: {e}")


@start_router.message(F.text == "/start_queue_checker")
async def start_queue_checker(message: Message):
    """Запускает автоматическую проверку очереди пользователя"""
    try:
        from handlers.autobook import WildberriesAutobookManager
        
        manager = WildberriesAutobookManager(message.from_user.id)
        await manager.start_auto_queue_checker(message.bot)
        
        await message.answer("🚀 Автоматическая проверка очереди запущена.")
        
    except Exception as e:
        await message.answer(f"❌ Ошибка при запуске проверки очереди: {e}")
        print(f"Start queue checker error: {e}")



