from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo

from models import Warehouse
from sqlalchemy import select, func
from core.database import async_session
import math
from config import config


WEBAPP_URL = config("WEBAPP_URL", default="http://localhost:8001/webapp/")

def get_main_menu_kb():
    """Возвращает клавиатуру главного меню"""
    return main_menu_kb

main_menu_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="🧾 Подписка и оплата", callback_data="menu_subscription")],
    [InlineKeyboardButton(text="🗒 Список запросов", callback_data="requests")],
    [InlineKeyboardButton(text="⚡️ Авто-бронь", callback_data="menu_autobook"), InlineKeyboardButton(text="🔍 Поиск таймслотов", callback_data="menu_search")],
    [InlineKeyboardButton(text="ℹ️ Канал 1", url="https://t.me/zeitberspro"), InlineKeyboardButton(text="📃 Инструкция", callback_data="instruction")], # тут будет пдф файл
    [InlineKeyboardButton(text="⭐️ Канал 2", url="https://t.me/FFTZAR")],
    [InlineKeyboardButton(text="🌟 Статистика слотов", callback_data="statistics"), InlineKeyboardButton(text="📊 Аналитика слотов", callback_data="analytics")],
    [InlineKeyboardButton(text="📈 Квоты - статистика", callback_data="quotas"), InlineKeyboardButton(text="📉 Квоты - Перераспределение", callback_data="redistribution")],
    [InlineKeyboardButton(text="🚚 Перераспределение", callback_data="main_redistribution")],
    [InlineKeyboardButton(text="❌ Закрыть меню", callback_data="close_menu")]
])

tarif_menu_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="💰 История оплат", callback_data="payment_history")],
    [InlineKeyboardButton(text="💰 Оплата", callback_data="tarif_payment")],
    [InlineKeyboardButton(text="❌ Оферта", url="https://telegra.ph/Polzovatelskoe-soglashenie-08-13-14")],
    [InlineKeyboardButton(text="🏠", callback_data="main_menu"), InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")],
    [InlineKeyboardButton(text="Удалить номер", callback_data="delete_phone"), InlineKeyboardButton(text="Выйти из бота", callback_data="logout")]
])

payment_menu_kb = InlineKeyboardMarkup(inline_keyboard=[
    [InlineKeyboardButton(text="100 ₽ - Подписка на 30 дней", callback_data="pay_100")],
    [InlineKeyboardButton(text="100 ₽ - 1 автобронь", callback_data="pay_100_autobron_1")],
    [InlineKeyboardButton(text="500 ₽ - 5 автоброней", callback_data="pay_500_autobron_5")],
    [InlineKeyboardButton(text="1000 ₽ - 10 автоброней", callback_data="pay_1000_autobron_10")],
    [InlineKeyboardButton(text="3000 ₽ - 30 автоброней", callback_data="pay_3000_autobron_30")],
    [InlineKeyboardButton(text="10000 ₽ - 100 автоброней", callback_data="pay_10000_autobron_100")],
    [InlineKeyboardButton(text="🏠", callback_data="main_menu"),InlineKeyboardButton(text="Назад", callback_data="menu_subscription"), InlineKeyboardButton(text="❌", callback_data="close_menu")]
])

async def get_timeslots_menu_kb(page: int = 1, per_page: int = 18):
    async with async_session() as session:
        total = await session.scalar(select(func.count()).select_from(Warehouse))
        query = select(Warehouse).offset((page-1)*per_page).limit(per_page)
        result = await session.execute(query)
        warehouses = result.scalars().all()
    
    # Формируем кнопки по 2 в ряд
    buttons = []
    row = []
    for i, wh in enumerate(warehouses, 1):
        row.append(InlineKeyboardButton(text=wh.name, callback_data=f"warehouse_{wh.id}"))
        if i % 2 == 0:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    
    # Пагинация
    total_pages = math.ceil(total / per_page) if total else 1
    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"page_{page-1}"))
    
    # Используем callback_data который не будет обрабатываться
    nav_row.append(InlineKeyboardButton(text=f"Стр {page}/{total_pages}", callback_data=f"current_page_{page}"))
    
    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"page_{page+1}"))
    
    if len(nav_row) == 1:
        pass
    else:
        buttons.append(nav_row)
    
    # Кнопки управления
    control_row = [
        InlineKeyboardButton(text="🏠", callback_data="main_menu"),
        InlineKeyboardButton(text="❌", callback_data="close_menu")
    ]
    
    if len(nav_row) == 1:
        kb = InlineKeyboardMarkup(inline_keyboard=buttons + [nav_row] + [control_row])
    else:
        kb = InlineKeyboardMarkup(inline_keyboard=buttons + [control_row])
    
    return kb


def get_supply_type_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📦 Короб", callback_data="supplytype_box")],
            [InlineKeyboardButton(text="🗄️ Палеты", callback_data="supplytype_monopallet")],
            [InlineKeyboardButton(text="💍 Суперсейф", callback_data="supplytype_supersafe")],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_to_warehouse"),
                InlineKeyboardButton(text="🏠", callback_data="main_menu"),
                InlineKeyboardButton(text="❌", callback_data="close_menu")
            ]
        ]
    )
    return kb


def get_dates_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Сегодня", callback_data="date_today"), 
            InlineKeyboardButton(text="Завтра", callback_data="date_tomorrow"),
            InlineKeyboardButton(text="Неделя", callback_data="date_week")],
            [InlineKeyboardButton(text="Месяц", callback_data="date_month")],
            [InlineKeyboardButton(text="Ввести свои даты", callback_data="date_custom_list"),
            InlineKeyboardButton(text="Ввести свой период", callback_data="date_custom_range")],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_to_supply_type"),
                InlineKeyboardButton(text="🏠", callback_data="main_menu"),
                InlineKeyboardButton(text="❌", callback_data="close_menu")
            ]
        ]
    )
    return kb


async def get_coefficient_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🆓 Только бесплатно", callback_data="coef_free")],
            [
                InlineKeyboardButton(text="1️⃣ до x1", callback_data="coef_1"),
                InlineKeyboardButton(text="2️⃣ до x2", callback_data="coef_2"),
                InlineKeyboardButton(text="3️⃣ до x3", callback_data="coef_3"),
            ],
            [
                InlineKeyboardButton(text="4️⃣ до x4", callback_data="coef_4"),
                InlineKeyboardButton(text="5️⃣ до x5", callback_data="coef_5"),
                InlineKeyboardButton(text="6️⃣ до x6", callback_data="coef_6"),
            ],
            [
                InlineKeyboardButton(text="7️⃣ до x7", callback_data="coef_7"),
                InlineKeyboardButton(text="8️⃣ до x8", callback_data="coef_8"),
                InlineKeyboardButton(text="9️⃣ до x9", callback_data="coef_9"),
            ],
            [InlineKeyboardButton(text="🔟 до x10", callback_data="coef_10")],
            [InlineKeyboardButton(text="⛔ до x20", callback_data="coef_20")],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_to_dates"),
                InlineKeyboardButton(text="🏠", callback_data="main_menu"),
                InlineKeyboardButton(text="❌", callback_data="close_menu")
            ]
        ]
    )
    return kb


def get_no_subscription_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💳 Оплатить", callback_data="pay_subscription")],
            [InlineKeyboardButton(text="🔄 Проверить", callback_data="check_subscription")],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_to_coefficient"),
                InlineKeyboardButton(text="🏠", callback_data="main_menu"),
                InlineKeyboardButton(text="❌", callback_data="close_menu")
            ]
        ]
    )
    return kb


def get_confirm_kb():
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_timeslot")],
            [
                InlineKeyboardButton(text="Назад", callback_data="back_to_coefficient"),
                InlineKeyboardButton(text="🏠", callback_data="main_menu"),
                InlineKeyboardButton(text="❌", callback_data="close_menu")
            ]
        ]
    )
    return kb


def get_drafts_kb(drafts, user_id):
    """Возвращает клавиатуру для выбора черновиков"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
    
    draft_buttons = []
    for i, draft in enumerate(drafts[:10]):
        date_str = draft.get('date', 'Дата не указана')
        articles_count = draft.get('articles_count', 0)
        items_count = draft.get('items_count', 0)
        btn1 = InlineKeyboardButton(
            text=f"✅ От {date_str}",
            callback_data=f"autobook_draft_{i}"
        )
        btn2 = InlineKeyboardButton(
            text=f"👁 Просмотр",
            callback_data=f"view_draft_{i}_{user_id}"
        )
        btn3 = InlineKeyboardButton(
            text=f"Арт: {articles_count} Тов: {items_count}",
            callback_data=f"autobook_draft_{i}"
        )
        draft_buttons.append([btn1, btn2])
        draft_buttons.append([btn3])
    
    # Добавляем кнопки навигации
    draft_buttons.append([
        InlineKeyboardButton(text="🔄 Обновить черновики", callback_data="refresh_drafts")
    ])
    draft_buttons.append([
        InlineKeyboardButton(text="🔙 Назад", callback_data="menu_autobook"),
        InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")
    ])
    draft_buttons.append([
        InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")
    ])
    
    return InlineKeyboardMarkup(inline_keyboard=draft_buttons)

