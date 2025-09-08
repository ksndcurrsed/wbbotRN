import asyncio
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from aiogram.fsm.context import FSMContext
from states import TimeslotStates
from keyboards import get_timeslots_menu_kb, get_supply_type_kb, get_dates_kb, get_coefficient_kb, get_no_subscription_kb, get_confirm_kb
from models import Warehouse, TimeslotRequest
from sqlalchemy.future import select
from core.database import async_session
from sqlalchemy import func
from datetime import datetime, timedelta
from datetime import datetime as dt
from handlers.auth import get_auth_manager
from bs4 import BeautifulSoup
import random

timeslots_router = Router()

@timeslots_router.callback_query(F.data == "menu_search")
async def timeslots_menu(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await state.set_state(TimeslotStates.warehouse)
    print("FSM SET TO:", await state.get_state())
    msg = (
        "☑️ <b>Склад:</b> <i>не выбран</i>\n"
        "☑️ Тип поставки: не выбран\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэфициент: не выбран\n"
        "__________________________________\n"
        "Выберите склад:"
    )
    kb = await get_timeslots_menu_kb(page=1)
    await callback.message.delete()
    await callback.message.answer(msg, reply_markup=kb, parse_mode="HTML")

# Исправленный обработчик пагинации - убираем проверку состояния из декоратора
@timeslots_router.callback_query(F.data.regexp(r"^page_\d+$"))
async def timeslots_page_nav(callback: CallbackQuery, state: FSMContext):
    # Проверяем состояние внутри функции
    current_state = await state.get_state()
    if current_state != TimeslotStates.warehouse:
        await callback.answer("Пожалуйста, начните выбор склада заново через меню поиска.", show_alert=True)
        return
    
    page = int(callback.data.split('_')[1])
    kb = await get_timeslots_menu_kb(page=page)
    msg = (
        "☑️ <b>Склад:</b> <i>не выбран</i>\n"
        "☑️ Тип поставки: не выбран\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэфициент: не выбран\n"
        "__________________________________\n"
        "Выберите склад:"
    )
    
    try:
        # Используем edit_text вместо delete + answer для более плавной работы
        await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
        print(f"DEBUG PAGINATION: page={page}, message_edited=True")
    except Exception as e:
        print(f"ERROR editing message: {e}")
        # Fallback: если не удалось отредактировать, удаляем и создаем новое
        try:
            await callback.message.delete()
            await callback.message.answer(msg, reply_markup=kb, parse_mode="HTML")
            print(f"DEBUG PAGINATION: page={page}, message_recreated=True")
        except Exception as e2:
            print(f"ERROR recreating message: {e2}")
    
    await callback.answer()

# Обработчик для кнопки с номером текущей страницы
@timeslots_router.callback_query(F.data.regexp(r"^current_page_\d+$"))
async def current_page_handler(callback: CallbackQuery):
    await callback.answer()  # Просто подтверждаем нажатие без действий

@timeslots_router.callback_query(F.data.regexp(r"^warehouse_\d+$"), TimeslotStates.warehouse)
async def timeslots_select_warehouse(callback: CallbackQuery, state: FSMContext):
    warehouse_id = int(callback.data.split('_')[1])
    async with async_session() as session:
        result = await session.execute(select(Warehouse).where(Warehouse.id == warehouse_id))
        warehouse = result.scalar_one_or_none()
    
    if not warehouse:
        await callback.answer("Склад не найден", show_alert=True)
        return
    
    await state.update_data(warehouse_id=warehouse_id, warehouse_name=warehouse.name)
    # Переводим FSM на следующий этап (тип поставки)
    await state.set_state(TimeslotStates.supply_type)
    
    msg = (
        f"✅ <b>Склад:</b> <i>{warehouse.name}</i>\n"
        "☑️ <b>Тип поставки:</b> <i>не выбран</i>\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэфициент: не выбран\n"
        "__________________________________\n"
        "Выберите тип поставки:"
    )
    
    kb = get_supply_type_kb()
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer("Склад выбран!")

@timeslots_router.callback_query(F.data.regexp(r"^supplytype_(box|monopallet|supersafe)$"), TimeslotStates.supply_type)
async def timeslots_select_supply_type(callback: CallbackQuery, state: FSMContext):
    supply_type_map = {
        "supplytype_box": "📦 Короб",
        "supplytype_monopallet": "🗄️ Палеты",
        "supplytype_supersafe": "💍 Суперсейф"
    }
    supply_type_code = callback.data
    supply_type = supply_type_map.get(supply_type_code, "не выбран")
    await state.update_data(supply_type=supply_type)
    data = await state.get_data()
    # Переводим FSM на этап выбора дат
    await state.set_state(TimeslotStates.dates)
    msg = (
        f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
        f"✅ <b>Тип поставки:</b> <i>{supply_type}</i>\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэфициент: не выбран\n"
        "__________________________________\n"
        "Выберите даты:"
    )
    kb = get_dates_kb()
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer("Тип поставки выбран!")

@timeslots_router.callback_query(F.data.in_(["date_today", "date_tomorrow", "date_week", "date_month"]), TimeslotStates.dates)
async def timeslots_select_date_preset(callback: CallbackQuery, state: FSMContext):
    date_map = {
        "date_today": "Сегодня",
        "date_tomorrow": "Завтра",
        "date_week": "Неделя",
        "date_month": "Месяц"
    }
    date_code = callback.data
    date_label = date_map.get(date_code, "не выбраны")
    await state.update_data(date_choice=date_label)
    data = await state.get_data()
    # Переводим FSM на этап выбора коэффициента
    await state.set_state(TimeslotStates.coefficient)
    msg = (
        f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
        f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
        f"✅ <b>Даты:</b> <i>{date_label}</i>\n"
        "☑️ <b>Коэфициент:</b> <i>не выбран</i>\n"
        "__________________________________\n"
        "Выберите коэффициент:"
    )
    kb = get_coefficient_kb()
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer(f"Даты: {date_label}")

# Вызов финального этапа после выбора коэффициента
@timeslots_router.callback_query(F.data.regexp(r"^coef_(free|[1-9]|10|20)$"), TimeslotStates.coefficient)
async def timeslots_select_coefficient(callback: CallbackQuery, state: FSMContext):
    coef_map = {
        "coef_free": "🆓 Только бесплатно",
        "coef_1": "1️⃣ до x1",
        "coef_2": "2️⃣ до x2",
        "coef_3": "3️⃣ до x3",
        "coef_4": "4️⃣ до x4",
        "coef_5": "5️⃣ до x5",
        "coef_6": "6️⃣ до x6",
        "coef_7": "7️⃣ до x7",
        "coef_8": "8️⃣ до x8",
        "coef_9": "9️⃣ до x9",
        "coef_10": "🔟 до x10",
        "coef_20": "⛔ до x20"
    }
    coef_code = callback.data
    coef_label = coef_map.get(coef_code, "не выбран")
    await state.update_data(coefficient=coef_label)
    data = await state.get_data()
    # --- Проверка подписки ---
    telegram_id = callback.from_user.id
    from models import User
    from sqlalchemy.future import select
    async with async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        has_subscription = user and user.subscription_until and user.subscription_until > datetime.utcnow()
    # --- Формируем итоговое сообщение ---
    msg = (
        f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
        f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
        f"✅ <b>Даты:</b> <i>{data.get('date_choice','-')}</i>\n"
        f"✅ <b>Коэфициент:</b> <i>{coef_label}</i>\n"
        "__________________________________\n"
    )
    if has_subscription:
        msg += "Проверьте правильность всех данных"
        kb = get_confirm_kb()
    else:
        msg += "Для продолжения необходима действующая подписка"
        kb = get_no_subscription_kb()
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer(f"Коэфициент: {coef_label}")

async def search_timeslot_worker(telegram_id: int, req_id: int, warehouse_name: str, supply_type: str, date_choice: str, coefficient: str, bot):
    from dateutil import parser as date_parser
    auth_manager = get_auth_manager(telegram_id)
    driver = auth_manager.create_driver()
    url = "https://seller.wildberries.ru/dynamic-product-categories/delivery"
    found = False
    
    # --- Определяем дату окончания поиска ---
    try:
        try:
            if "." in date_choice:
                parts = date_choice.split(".")
                if len(parts) == 2:
                    date_until = datetime.strptime(date_choice+f'.{datetime.now().year}', "%d.%m.%Y")
                else:
                    date_until = datetime.strptime(date_choice, "%d.%m.%Y")
            else:
                date_until = date_parser.parse(date_choice, dayfirst=True)
        except Exception:
            date_until = datetime.now() + timedelta(days=1)
        date_until = date_until.replace(hour=23, minute=59, second=59)
    except Exception:
        date_until = datetime.now() + timedelta(days=1)
    
    try:
        while datetime.now() < date_until:
            driver.get(url)
            await asyncio.sleep(random.uniform(2.5, 4.5))
            html = driver.page_source
            soup = BeautifulSoup(html, "html.parser")
            
            # --- Получаем список реальных складов из БД (один раз до цикла) ---
            if 'real_warehouses' not in locals():
                async with async_session() as session:
                    result = await session.execute(select(Warehouse.name))
                    real_warehouses = set([row[0] for row in result.all()])
            
            # --- УЛУЧШЕННЫЙ ПАРСИНГ ТАБЛИЦЫ ---
            try:
                # Ищем таблицу с тарифами доставки
                table = soup.find('div', class_='Table__table__')
                if not table:
                    # Альтернативный поиск таблицы
                    table = soup.find('table')
                    if not table:
                        for div_table in soup.find_all('div'):
                            if div_table.find_all('tr') or div_table.find_all(['th', 'td']):
                                table = div_table
                                break
                
                if not table:
                    with open("debug_slots.txt", "w", encoding="utf-8") as f:
                        f.write("Таблица не найдена\n")
                    continue
                
                # --- Парсим заголовки (даты) ---
                header_dates = []
                all_rows = table.find_all('tr')
                
                # Ищем строку заголовков с датами
                header_row = None
                for row in all_rows:
                    # Проверяем, содержит ли строка даты
                    text_content = row.get_text()
                    if any(month in text_content for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or \
                       ('.' in text_content and any(char.isdigit() for char in text_content) and len([x for x in text_content.split() if '.' in x and any(c.isdigit() for c in x)]) > 2):
                        header_row = row
                        break
                
                if header_row:
                    # Извлекаем даты из заголовков
                    header_cells = header_row.find_all(['th', 'td'])
                    for cell in header_cells:
                        cell_text = cell.get_text(strip=True)
                        # Ищем паттерн даты
                        if cell_text and (any(month in cell_text for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or 
                                         (len(cell_text) >= 4 and '.' in cell_text and any(c.isdigit() for c in cell_text))):
                            # Преобразуем дату в нужный формат
                            try:
                                if '.' in cell_text:
                                    # Формат 25.07 или 25.07.25
                                    parts = cell_text.split('.')
                                    if len(parts) == 2:
                                        formatted_date = f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{str(datetime.now().year)[2:]}"
                                    elif len(parts) == 3:
                                        formatted_date = f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{parts[2].zfill(2)}"
                                    else:
                                        formatted_date = cell_text
                                else:
                                    # Формат "25 июля"
                                    month_map = {
                                        'января': '01', 'февраля': '02', 'марта': '03', 'апреля': '04',
                                        'мая': '05', 'июня': '06', 'июля': '07', 'августа': '08',
                                        'сентября': '09', 'октября': '10', 'ноября': '11', 'декабря': '12'
                                    }
                                    for month_name, month_num in month_map.items():
                                        if month_name in cell_text:
                                            day = ''.join(filter(str.isdigit, cell_text))
                                            if day:
                                                formatted_date = f"{day.zfill(2)}.{month_num}.{str(datetime.now().year)[2:]}"
                                                break
                                    else:
                                        formatted_date = cell_text
                                header_dates.append(formatted_date)
                            except:
                                header_dates.append(cell_text)
                
                # --- Найти строку нужного склада ---
                target_row = None
                for row in all_rows:
                    # Ищем ячейку с названием склада
                    warehouse_cells = row.find_all('span', class_='Text__hvuSwRM2ok')
                    for warehouse_cell in warehouse_cells:
                        warehouse_text = warehouse_cell.get_text(strip=True)
                        if warehouse_name.lower() in warehouse_text.lower():
                            target_row = row
                            break
                    if target_row:
                        break
                
                if not target_row:
                    with open("debug_slots.txt", "w", encoding="utf-8") as f:
                        f.write(f"Склад {warehouse_name} не найден в таблице\n")
                    continue
                
                # --- ИСПРАВЛЕННОЕ извлечение коэффициентов ---
                # Получаем все ячейки строки склада
                all_cells = target_row.find_all('td')
                
                # Создаем список для результатов
                date_coefficient_pairs = []
                
                # Проходим по ячейкам и ищем коэффициенты
                coefficient_index = 0
                for i, cell in enumerate(all_cells):
                    # Пропускаем первую ячейку (название склада)
                    if i == 0:
                        continue
                    
                    # Ищем ячейки с коэффициентами (они содержат класс Tariffs-table-cell)
                    if cell.find('div', class_='Tariffs-table-cell__oY3E4UM4PH'):
                        # Проверяем, не является ли это ячейкой с ценами (содержит "/")
                        cell_text = cell.get_text(strip=True)
                        if '/' in cell_text and any(c.isdigit() for c in cell_text.replace('/', '').replace(',', '').replace('.', '')):
                            # Это ячейка с ценами, пропускаем
                            continue
                        
                        # Ищем коэффициент в ячейке
                        coeff_value = None
                        
                        # 1. Ищем чипы с коэффициентами
                        chip = cell.find('div', class_='Chips__text__SwOqIFmPRh')
                        if chip:
                            coeff_value = chip.get_text(strip=True)
                        else:
                            # 2. Ищем текст "Пока недоступна"
                            unavailable = cell.find('span', string='Пока недоступна')
                            if unavailable:
                                coeff_value = 'недоступна'
                            else:
                                # 3. Проверяем общий текст ячейки
                                if cell_text and not any(char in cell_text for char in ['/', '₽']) and len(cell_text) < 50:
                                    coeff_value = cell_text
                        
                        # Если нашли коэффициент, сопоставляем с датой
                        if coeff_value and coefficient_index < len(header_dates):
                            date_coefficient_pairs.append((header_dates[coefficient_index], coeff_value))
                            coefficient_index += 1
                
                # --- Записываем результат в файл ---
                with open("debug_slots.txt", "w", encoding="utf-8") as f:
                    if date_coefficient_pairs:
                        for date_str, coeff_str in date_coefficient_pairs:
                            f.write(f"{warehouse_name.lower()} {date_str} {coeff_str}\n")
                    else:
                        f.write(f"{warehouse_name.lower()} - данные не найдены\n")
                        f.write(f"Найдено дат в заголовке: {len(header_dates)}\n")
                        f.write(f"Даты: {header_dates}\n")
                        # Отладочная информация
                        f.write("\nОтладочная информация по ячейкам:\n")
                        for i, cell in enumerate(all_cells):
                            cell_text = cell.get_text(strip=True)
                            has_tariff_class = bool(cell.find('div', class_='Tariffs-table-cell__oY3E4UM4PH'))
                            f.write(f"Ячейка {i}: '{cell_text}' (has_tariff_class: {has_tariff_class})\n")
                
            except Exception as e:
                with open("debug_slots.txt", "w", encoding="utf-8") as f:
                    f.write(f"Ошибка парсинга: {e}\n")
                    f.write(f"HTML: {str(soup)[:1000]}...\n")
            
            # --- Проверяем условия поиска ---
            found = False
            try:
                # Определяем диапазон дат заявки
                date_from = None
                date_to = None
                # Поддержка форматов: '25.07.25', '25.07', '2025-07-25', ...
                if '-' in date_choice:
                    # Диапазон дат через тире
                    parts = date_choice.split('-')
                    if len(parts) == 2:
                        date_from = date_parser.parse(parts[0].strip(), dayfirst=True)
                        date_to = date_parser.parse(parts[1].strip(), dayfirst=True)
                elif ' ' in date_choice or ',' in date_choice:
                    # Список дат
                    date_list = [d.strip() for d in date_choice.replace(',', ' ').split() if d.strip()]
                    date_from = date_to = None  # Для списка дат будем сравнивать каждую отдельно
                else:
                    # Одна дата
                    try:
                        date_from = date_to = date_parser.parse(date_choice.strip(), dayfirst=True)
                    except:
                        date_from = date_to = None

                # Определяем максимальный коэффициент
                coef_map = {
                    'бесплатно': 0,
                    'до x1': 1, 'до x2': 2, 'до x3': 3, 'до x4': 4, 'до x5': 5, 'до x6': 6, 'до x7': 7, 'до x8': 8, 'до x9': 9, 'до x10': 10, 'до x20': 20
                }
                coef_label = coefficient.lower().replace('⛔', '').replace('🔟', '').replace('🆓', '').replace('до', 'до ').replace('x', 'x').replace(' ', '')
                max_coef = None
                for k, v in coef_map.items():
                    if k.replace(' ', '') in coef_label:
                        max_coef = v
                        break
                if max_coef is None:
                    max_coef = 100  # если не распознано, считаем что любое

                # Читаем результат парсинга и проверяем условия
                with open("debug_slots.txt", "r", encoding="utf-8") as f:
                    content = f.read()
                lines = content.strip().split('\n')
                for line in lines:
                    parts = line.split()
                    if len(parts) >= 3:
                        slot_date_str = parts[1]
                        coef_str = parts[2]
                        # Парсим дату
                        try:
                            slot_date = date_parser.parse(slot_date_str, dayfirst=True)
                        except:
                            continue
                        # Парсим коэффициент
                        if coef_str == "бесплатно":
                            coef_val = 0
                        elif coef_str.startswith("×") or coef_str.startswith("x"):
                            try:
                                coef_val = int(coef_str[1:])
                            except:
                                continue
                        elif coef_str == "недоступна":
                            continue
                        else:
                            # Попытка вытащить число
                            try:
                                coef_val = int(''.join(filter(str.isdigit, coef_str)))
                            except:
                                continue
                        # Проверяем дату
                        date_ok = False
                        if date_from and date_to:
                            print(f"DEBUG: slot_date={slot_date.date()}, date_from={date_from.date()}, date_to={date_to.date()}, coef_val={coef_val}, max_coef={max_coef}, line={line}")
                            date_ok = date_from.date() <= slot_date.date() <= date_to.date()
                        elif 'date_list' in locals():
                            print(f"DEBUG: slot_date={slot_date.date()}, date_list={date_list}, coef_val={coef_val}, max_coef={max_coef}, line={line}")
                            date_ok = any(abs((slot_date.date() - date_parser.parse(d, dayfirst=True).date()).days) == 0 for d in date_list)
                        else:
                            print(f"DEBUG: slot_date={slot_date.date()}, coef_val={coef_val}, max_coef={max_coef}, line={line}")
                            date_ok = True
                        # Проверяем коэффициент
                        if date_ok and coef_val <= max_coef:
                            found = True
                            break
            except Exception as e:
                print(f"Ошибка проверки условий поиска: {e}")
                found = False
            
            if found:
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                # Найти строку с найденным таймслотом для даты и коэффициента
                found_date = None
                found_coeff = None
                with open("debug_slots.txt", "r", encoding="utf-8") as f:
                    lines = f.read().strip().split('\n')
                    for line in lines:
                        parts = line.split()
                        if len(parts) >= 3:
                            slot_date_str = parts[1]
                            coef_str = parts[2]
                            try:
                                slot_date = date_parser.parse(slot_date_str, dayfirst=True)
                            except:
                                continue
                            if date_from and date_to:
                                date_ok = date_from.date() <= slot_date.date() <= date_to.date()
                            elif 'date_list' in locals():
                                date_ok = any(abs((slot_date.date() - date_parser.parse(d, dayfirst=True).date()).days) == 0 for d in date_list)
                            else:
                                date_ok = True
                            # Коэффициент
                            if coef_str == "бесплатно":
                                coef_val = 0
                            elif coef_str.startswith("×") or coef_str.startswith("x"):
                                try:
                                    coef_val = int(coef_str[1:])
                                except:
                                    continue
                            elif coef_str == "недоступна":
                                continue
                            else:
                                try:
                                    coef_val = int(''.join(filter(str.isdigit, coef_str)))
                                except:
                                    continue
                            if date_ok and coef_val <= max_coef:
                                found_date = slot_date_str
                                found_coeff = coef_str
                                break
                msg = (
                    "‼️ Найден таймслот ‼️\n"
                    f"Склад: {warehouse_name}\n"
                    f"Тип поставки: {supply_type}\n"
                    f"Дата: {found_date if found_date else date_choice} Коэффициент: {found_coeff if found_coeff else coefficient}\n"
                )
                kb = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="Перейти в поставки", url="https://seller.wildberries.ru/supplies-management/all-supplies")],
                        [InlineKeyboardButton(text="Повторить поиск", callback_data=f"repeat_timeslot_search_{req_id}")]
                    ]
                )
                await bot.send_message(telegram_id, msg, reply_markup=kb)
                async with async_session() as session:
                    req = await session.get(TimeslotRequest, req_id)
                    if req:
                        req.status = "success"
                        req.result_info = f"Найден слот: {found_date if found_date else ''} {found_coeff if found_coeff else ''}"
                        await session.commit()
                break
            
            # --- Рандомные действия для имитации пользователя ---
            actions = [
                lambda: driver.execute_script("window.scrollTo(0, document.body.scrollHeight/2);") or asyncio.sleep(random.uniform(0.5, 1.5)),
                lambda: driver.execute_script("window.scrollTo(0, 0);") or asyncio.sleep(random.uniform(0.5, 1.5)),
                lambda: driver.execute_script("window.scrollTo(0, document.body.scrollHeight);") or asyncio.sleep(random.uniform(0.5, 1.5)),
                lambda: driver.execute_script("window.scrollTo(0, Math.random()*document.body.scrollHeight);") or asyncio.sleep(random.uniform(0.5, 1.5)),
            ]
            random.shuffle(actions)
            for act in actions[:random.randint(1, 3)]:
                await act()
            await asyncio.sleep(random.uniform(10, 13))
        else:
            async with async_session() as session:
                req = await session.get(TimeslotRequest, req_id)
                if req:
                    req.status = "failed"
                    req.result_info = "Не найдено до даты окончания заявки"
                    await session.commit()
    except Exception as e:
        await bot.send_message(telegram_id, f"❌ Ошибка поиска таймслота: {e}")
        async with async_session() as session:
            req = await session.get(TimeslotRequest, req_id)
            if req:
                req.status = "failed"
                req.result_info = f"Ошибка: {e}"
                await session.commit()
    finally:
        try:
            driver.quit()
        except:
            pass

@timeslots_router.callback_query(F.data == "confirm_timeslot", TimeslotStates.coefficient)
async def timeslots_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    telegram_id = callback.from_user.id
    # Сохраняем заявку в БД
    async with async_session() as session:
        req = TimeslotRequest(
            telegram_id=telegram_id,
            warehouse_id=None,  # можно добавить warehouse_id, если нужно
            warehouse_name=data.get('warehouse_name'),
            supply_type=data.get('supply_type'),
            date_choice=data.get('date_choice'),
            coefficient=data.get('coefficient'),
            status='pending',
            result_info=None
        )
        session.add(req)
        await session.commit()
        req_id = req.id
    # Запускаем фоновый поиск таймслота
    asyncio.create_task(search_timeslot_worker(
        telegram_id=telegram_id,
        req_id=req_id,
        warehouse_name=data.get('warehouse_name'),
        supply_type=data.get('supply_type'),
        date_choice=data.get('date_choice'),
        coefficient=data.get('coefficient'),
        bot=callback.bot
    ))
    await callback.message.edit_text("Заявка успешно создана! Ожидайте оповещения о подходящем таймслоте.", reply_markup=None)
    await callback.answer("Заявка подтверждена!")

@timeslots_router.callback_query(F.data == "date_custom_list", TimeslotStates.dates)
async def timeslots_custom_dates_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TimeslotStates.dates)  # Остаёмся на этом этапе
    msg = (
        "Введите дату или несколько дат\n"
        "Примеры:\n"
        "01.01.2025\n"
        "01.01.2025, 10.01.2025\n"
        "01.01.2025 01.02.2025\n"
        "\n<b>Внимание!</b> Будет создано несколько заявок на каждую дату!"
    )
    await callback.message.edit_text(msg, reply_markup=None, parse_mode="HTML")
    await callback.answer("Введите даты")

@timeslots_router.callback_query(F.data == "date_custom_range", TimeslotStates.dates)
async def timeslots_custom_range_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TimeslotStates.dates)  # Остаёмся на этом этапе
    msg = (
        "Введите период\n"
        "Пример:\n"
        "01.01.2025-30.01.2025\n"
        "\n<b>Внимание!</b> Будет создана одна заявка на весь период!"
    )
    await callback.message.edit_text(msg, reply_markup=None, parse_mode="HTML")
    await callback.answer("Введите период")

# --- Обработчик кнопки Повторить поиск ---
@timeslots_router.callback_query(lambda c: c.data and c.data.startswith('repeat_timeslot_search_'))
async def repeat_timeslot_search(callback: CallbackQuery, state: FSMContext):
    print(f"REPEAT SEARCH HANDLER: {callback.data}")
    await state.clear()
    await state.set_state(TimeslotStates.warehouse)
    msg = (
        "☑️ <b>Склад:</b> <i>не выбран</i>\n"
        "☑️ Тип поставки: не выбран\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэфициент: не выбран\n"
        "__________________________________\n"
        "Выберите склад:"
    )
    kb = await get_timeslots_menu_kb(page=1)
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer("Начат новый поиск таймслота", show_alert=True)