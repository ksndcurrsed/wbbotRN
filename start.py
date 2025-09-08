from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from keyboards import main_menu_kb
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from states import AuthStates
import random
import string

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
        await message.answer(f"Привет, {message.from_user.first_name}.\nЯ известный супербот 🤖!\nНа WB я умею бронировать поставки, искать слоты и перераспределять товары.\n Сегодня я нашел 877 слотов и забронировал 491 поставку.\nВчера я нашел 1389 слотов и забронировал 988 поставок.\nПоддержка (https://t.me/Zeitbers) и канал супербота (https://t.me/zeitberspro)", reply_markup=main_menu_kb)
    except Exception as e:
        await message.answer("Привет! Я супербот 🤖", reply_markup=main_menu_kb)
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
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🗒 Открыть список запросов", web_app=WebAppInfo(url=f"{webapp_url}requests/"))],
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
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌟 Открыть статистику слотов", web_app=WebAppInfo(url=f"{webapp_url}statistics/"))],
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
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📊 Открыть аналитику слотов", web_app=WebAppInfo(url=f"{webapp_url}analytics/"))],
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
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📈 Открыть статистику квот", web_app=WebAppInfo(url=f"{webapp_url}quotas/"))],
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
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📉 Открыть перераспределение квот", web_app=WebAppInfo(url=f"{webapp_url}redistribution/"))],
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
    """Открывает веб-приложение с перераспределением товаров"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
    
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚚 Открыть перераспределение", web_app=WebAppInfo(url=f"{webapp_url}redistribution/"))],
        [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
    ])
    
    await callback.message.edit_text(
        "🚚 **Перераспределение товаров**\n\n"
        "Инструменты для перераспределения товаров между складами.",
        reply_markup=kb,
        parse_mode="Markdown"
    )
    print(f"Main redistribution button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "instruction")
async def instruction_handler(callback: CallbackQuery):
    await callback.answer("📃 Инструкция временно недоступна")
    print(f"Instruction button handled for {callback.from_user.id}")

@start_router.callback_query(F.data == "main_menu")
async def main_menu_handler(callback):
    await callback.message.delete()
    try:
        await callback.message.answer(f"Привет, {callback.from_user.first_name}.\nЯ известный супербот 🤖!\nНа WB я умею бронировать поставки, искать слоты и перераспределять товары.\n Сегодня я нашел 877 слотов и забронировал 491 поставку.\nВчера я нашел 1389 слотов и забронировал 988 поставок.\nПоддержка (https://t.me/Superbotsup) и канал супербота (https://t.me/+3Z1lmGHQh0c1ZjNi)", reply_markup=main_menu_kb)
    except Exception as e:
        await callback.message.answer("Привет! Я супербот 🤖", reply_markup=main_menu_kb)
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
