import asyncio
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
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
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from asyncio import Lock

# Глобальные блокировки по пользователям для сериализации задач поиска таймслотов
_timeslot_user_locks: dict[int, Lock] = {}

async def _get_user_lock(user_id: int) -> Lock:
    if user_id not in _timeslot_user_locks:
        _timeslot_user_locks[user_id] = Lock()
    return _timeslot_user_locks[user_id]

timeslots_router = Router()

async def select_supply_type_on_page(driver, supply_type):
    """Выбирает тип поставки на странице поиска таймслотов"""
    try:
        # Проверяем, что драйвер работает
        if not driver:
            print("❌ Драйвер None в select_supply_type_on_page")
            return
        
        try:
            # Проверяем, что драйвер отвечает
            driver.current_url
        except Exception as e:
            print(f"❌ Драйвер не отвечает в select_supply_type_on_page: {e}")
            return
        
        # Короб выбран по умолчанию, для других типов нужно выбрать
        if "Короб" in supply_type or "📦" in supply_type:
            print("🔍 Тип поставки: Короб (по умолчанию)")
            return
            
        print(f"🔍 Выбираем тип поставки: {supply_type}")
        
        # Определяем какую опцию искать
        target_text = None
        if "Палеты" in supply_type or "🗄️" in supply_type:
            target_text = "Monopallets"
        elif "Суперсейф" in supply_type or "💍" in supply_type:
            target_text = "Supersafe"
        
        if not target_text:
            print(f"❌ Неизвестный тип поставки: {supply_type}")
            return
            
        # Кликаем на меню
        dropdown_button = driver.find_element(By.XPATH, "//button[@class='Select__icon__vHD8O-nrQt']")
        dropdown_button.click()
        await asyncio.sleep(random.uniform(1, 2))
        
        # Ждем появления списка опций
        WebDriverWait(driver, 5).until(EC.presence_of_element_located((By.CLASS_NAME, "Dropdown-list__t9adDp5yfG")))
        dropdown_list = driver.find_element(By.CLASS_NAME, "Dropdown-list__t9adDp5yfG")
        options = dropdown_list.find_elements(By.CLASS_NAME, "Dropdown-option__RB5QJjXmkL")
        
        # Ищем и кликаем нужную опцию
        for option in options:
            if target_text in option.text:
                option_text = option.text
                option.click()
                print(f"✅ Выбран тип поставки: {option_text}")
                await asyncio.sleep(random.uniform(2, 4))
                return
                
        print(f"❌ Не найдена опция '{target_text}' в списке")
        
    except Exception as e:
        print(f"⚠️ Ошибка при выборе типа поставки: {e}")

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

@timeslots_router.callback_query(F.data.regexp(r"^page_\d+$"), TimeslotStates.warehouse)
async def timeslots_page_nav(callback: CallbackQuery, state: FSMContext):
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
        await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
        print(f"DEBUG PAGINATION: page={page}, message_edited=True")
    except Exception as e:
        print(f"ERROR editing message: {e}")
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
    await callback.answer()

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
    await state.set_state(TimeslotStates.coefficient)
    msg = (
        f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
        f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
        f"✅ <b>Даты:</b> <i>{date_label}</i>\n"
        "☑️ <b>Коэфициент:</b> <i>не выбран</i>\n"
        "__________________________________\n"
        "Выберите коэффициент:"
    )
    kb = await get_coefficient_kb()
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer(f"Даты: {date_label}")

# Вызов финального этапа после выбора коэффициента
@timeslots_router.callback_query(F.data.regexp(r"^coef_(free|[1-9]|10|20)$"), TimeslotStates.coefficient)
async def timeslots_select_coefficient(callback: CallbackQuery, state: FSMContext):
    telegram_id = callback.from_user.id
    if telegram_id == 1747057123 or telegram_id == 5338309574 or telegram_id == 2060610559:
        print(f"👑 Привилегированный пользователь {telegram_id} - пропускаем проверки")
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
        
        # Пропускаем все проверки и показываем подтверждение
        msg = (
            f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
            f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
            f"✅ <b>Даты:</b> <i>{data.get('date_choice','-')}</i>\n"
            f"✅ <b>Коэфициент:</b> <i>{coef_label}</i>\n"
            f"👑 У вас безлимитный доступ к поиску таймслотов!\n"
            "__________________________________\n"
            "Проверьте правильность всех данных"
        )
        kb = get_confirm_kb()
        await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
        await callback.answer(f"Коэфициент: {coef_label}")
        return
    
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
    telegram_id = callback.from_user.id
    from models import User
    from sqlalchemy.future import select
    from handlers.auth import has_unlimited_access, is_privileged_user
    async with async_session() as session:
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        has_access = has_unlimited_access(user)
    privilege_info = ""
    if has_access and is_privileged_user(user.telegram_id):
        privilege_info = "\n👑 У вас безлимитный доступ к поиску таймслотов!"
    
    msg = (
        f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
        f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
        f"✅ <b>Даты:</b> <i>{data.get('date_choice','-')}</i>\n"
        f"✅ <b>Коэфициент:</b> <i>{coef_label}</i>{privilege_info}\n"
        "__________________________________\n"
    )
    if has_access:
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
    
    # Проверяем статус заявки в самом начале
    try:
        async with async_session() as check_session:
            req_check = await check_session.get(TimeslotRequest, req_id)
            if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                print(f"🛑 Заявка {req_id} уже имеет статус '{req_check.status}', прекращаем выполнение")
                return
    except Exception as e:
        print(f"⚠️ Ошибка проверки статуса заявки в начале: {e}")
    
    # Подхватываем сохраненный profile_path из БД, чтобы всегда работать с одним профилем на диске
    try:
        async with async_session() as _session:
            from services import get_wb_session as _get_wb_session
            _profile_path = await _get_wb_session(_session, telegram_id)
            if _profile_path:
                auth_manager.profile_path = _profile_path
    except Exception:
        pass
    
    # Переводим заявку в статус 'searching'
    try:
        async with async_session() as session:
            req = await session.get(TimeslotRequest, req_id)
            if req:
                # Проверяем, что заявка еще не остановлена
                if req.status in ['failed', 'cancelled', 'stopped']:
                    print(f"🛑 Заявка {req_id} уже имеет статус '{req.status}', не переводим в 'searching'")
                    return
                
                req.status = 'searching'
                req.updated_at = datetime.utcnow()
                await session.commit()
                print(f"🔄 Заявка {req_id} переведена в статус 'searching'")
    except Exception as e:
        print(f"⚠️ Не удалось перевести заявку {req_id} в 'searching': {e}")

    print(f"🔍 Начинаем поиск таймслота для заявки {req_id}")
    print(f"🎯 Цель: склад={warehouse_name}, тип={supply_type}, дата={date_choice}, коэф={coefficient}")
    
    driver = None
    url = "https://seller.wildberries.ru/dynamic-product-categories/delivery"
    found = False
    
    try:
        # Получаем существующий драйвер пользователя или создаем новый
        driver = auth_manager.get_driver()
        if not driver:
            raise Exception("Не удалось создать Chrome драйвер для поиска таймслота")
        
        print(f"✅ Chrome драйвер получен для поиска таймслота")
        
        # Гарантируем валидность сессии и запускаем keepalive
        try:
            await auth_manager.ensure_session_valid()
            await auth_manager.start_keepalive()
        except Exception:
            pass
        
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
        
        supply_type_selected = False
        iteration_count = 0  # Счетчик итераций для принудительного перезапуска
        
        while datetime.now() < date_until:
            iteration_count += 1
            
            # Проверяем статус заявки - если она уже остановлена, прекращаем поиск
            try:
                async with async_session() as check_session:
                    req = await check_session.get(TimeslotRequest, req_id)
                    if req and req.status in ['failed', 'cancelled', 'stopped']:
                        print(f"🛑 Заявка {req_id} остановлена (статус: '{req.status}'), прекращаем поиск")
                        return
            except Exception as check_e:
                print(f"⚠️ Ошибка проверки статуса заявки: {check_e}")
            
            try:
                # Принудительный перезапуск драйвера каждые 15 итераций для предотвращения memory leak
                if iteration_count % 15 == 0:
                    print(f"🔄 Принудительный перезапуск драйвера после {iteration_count} итераций")
                    try:
                        driver.quit()
                    except Exception:
                        pass
                driver = auth_manager.get_driver()
                    supply_type_selected = False  # Сбрасываем флаг выбора типа поставки
                    print(f"✅ Драйвер перезапущен, продолжаем поиск")
                
                # Очистка памяти каждые 7 итераций
                elif iteration_count % 7 == 0:
                    print(f"🧹 Очистка памяти Chrome (итерация {iteration_count})")
                    auth_manager.force_memory_cleanup()
                
                driver.get(url)
                await asyncio.sleep(random.uniform(2.5, 4.5))
                
            except Exception as driver_error:
                # Обработка ошибок драйвера (script timeout, memory issues)
                error_msg = str(driver_error).lower()
                if any(keyword in error_msg for keyword in ['script timeout', 'memory', 'crash', 'session', 'browser']):
                    print(f"🚨 Ошибка драйвера (память/таймаут): {driver_error}")
                    print(f"🔄 Принудительный перезапуск драйвера...")
                    
                    try:
                        driver.quit()
                    except Exception:
                        pass
                    
                    # Получаем новый драйвер
                driver = auth_manager.get_driver()
                    supply_type_selected = False  # Сбрасываем флаг выбора типа поставки
                    
                if not driver:
                        print(f"❌ Не удалось перезапустить драйвер, прерываем поиск")
                        break
                    
                    print(f"✅ Драйвер перезапущен после ошибки, продолжаем поиск")
                    continue
                else:
                    # Другие ошибки - просто логируем и продолжаем
                    print(f"⚠️ Ошибка в итерации {iteration_count}: {driver_error}")
                    await asyncio.sleep(5)
                    continue

            # Проверяем редирект на страницу авторизации
            try:
                current_url = driver.current_url
                if "seller-auth.wildberries.ru" in current_url:
                    print("❌ Обнаружен редирект на авторизацию, пытаемся восстановить сессию...")
                    try:
                        session_valid = await auth_manager.check_existing_session()
                    except Exception as _e_chk:
                        print(f"⚠️ Ошибка проверки существующей сессии: {_e_chk}")
                        session_valid = False
                    if not session_valid:
                        print("❌ Сессия недействительна. Требуется повторная авторизация. Пропускаем итерацию.")
                        continue
                    # Повторяем переход на страницу таймслотов
                    driver.get(url)
                    await asyncio.sleep(random.uniform(2.5, 4.5))
            except Exception as _e_url:
                print(f"⚠️ Не удалось проверить текущий URL: {_e_url}")
            
            # Проверяем статус заявки перед основными операциями
            try:
                async with async_session() as check_session:
                    req_check = await check_session.get(TimeslotRequest, req_id)
                    if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                        print(f"🛑 Заявка {req_id} имеет статус '{req_check.status}', прекращаем поиск")
                        return
            except Exception as e:
                print(f"⚠️ Ошибка проверки статуса заявки: {e}")
            
            # Выбираем тип поставки только в первой итерации
            if not supply_type_selected:
                print("🔍 Первая итерация - выбираем тип поставки")
                await select_supply_type_on_page(driver, supply_type)
                supply_type_selected = True
                
                # Проверяем, что драйвер все еще работает после выбора типа поставки
                if not driver:
                    print("❌ Драйвер стал None после выбора типа поставки")
                    driver = auth_manager.get_driver()
                    if not driver:
                        raise Exception("Не удалось восстановить Chrome драйвер после выбора типа поставки")
                    print("✅ Драйвер восстановлен после выбора типа поставки")
                
                # Дополнительное ожидание загрузки таблицы после выбора типа поставки
                print("🔍 Ждем загрузки таблицы после выбора типа поставки...")
                await asyncio.sleep(random.uniform(3, 5))
            else:
                print("🔍 Повторная итерация - тип поставки уже выбран")
            
            # Проверяем драйвер перед получением HTML
            if not driver:
                print("❌ Драйвер None перед получением HTML")
                driver = auth_manager.get_driver()
                if not driver:
                    raise Exception("Не удалось восстановить Chrome драйвер перед получением HTML")
                print("✅ Драйвер восстановлен перед получением HTML")
            
            # Пытаемся дождаться появления контента с датами перед чтением HTML
            try:
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.XPATH,
                        "//*[contains(text(),'янв') or contains(text(),'фев') or contains(text(),'мар') or contains(text(),'апр') or contains(text(),'мая') or contains(text(),'июн') or contains(text(),'июл') or contains(text(),'авг') or contains(text(),'сен') or contains(text(),'окт') or contains(text(),'ноя') or contains(text(),'дек') or contains(text(),'.')]")
                    )
                )
            except Exception:
                pass
            
            html = driver.page_source
            soup = BeautifulSoup(html, "html.parser")
            
            print(f"🔍 Получен HTML, длина: {len(html)} символов")
            
            if 'real_warehouses' not in locals():
                async with async_session() as session:
                    result = await session.execute(select(Warehouse.name))
                    real_warehouses = set([row[0] for row in result.all()])
                print(f"🔍 Загружено {len(real_warehouses)} складов из БД")
            
            try:
                # Ищем правильную таблицу - table с классом Table__table__hIJWwahVFd
                table = soup.find('table', class_='Table__table__hIJWwahVFd')
                print(f"🔍 Поиск таблицы 'Table__table__hIJWwahVFd': {'найдена' if table else 'не найдена'}")
                
                if not table:
                    # Fallback - ищем любую table с классом начинающимся на Table__table__
                    table = soup.find('table', class_=lambda x: x and 'Table__table__' in x)
                    print(f"🔍 Поиск таблицы с классом Table__table__*: {'найдена' if table else 'не найдена'}")
                    
                    if not table:
                        # Дополнительный поиск div с классом Table__table__
                        table = soup.find('div', class_='Table__table__')
                        print(f"🔍 Поиск div 'Table__table__': {'найдена' if table else 'не найдена'}")
                    
                    if not table:
                        div_tables = []
                        for div_table in soup.find_all('div'):
                            if div_table.find_all('tr') or div_table.find_all(['th', 'td']):
                                div_tables.append(div_table)
                                table = div_table
                                break
                        print(f"🔍 Поиск div с tr/td: найдено {len(div_tables)} подходящих div")
                
                # Дополнительный робастный поиск контейнера таблицы по классам ('table', 'tariff', 'slots', 'grid')
                if not table:
                    try:
                        for cand in soup.find_all('div', class_=True):
                            cls_list = cand.get('class', [])
                            cls_str = ' '.join(cls_list).lower()
                            if any(token in cls_str for token in ['table', 'tariff', 'slots', 'grid']):
                                # Предпочтем контейнеры с большим количеством дочерних элементов
                                if len(cand.find_all('div')) >= 20 or len(list(cand.children)) >= 10:
                                    table = cand
                                    print("🔍 Найден контейнер таблицы по ключевым классам")
                                    break
                    except Exception:
                        pass
                
                if not table:
                    with open("debug_slots.txt", "w", encoding="utf-8") as f:
                        f.write(f"=== ОТЛАДКА ОТСУТСТВИЯ ТАБЛИЦЫ ===\n")
                        f.write(f"Тип поставки: {supply_type}\n")
                        f.write(f"Склад: {warehouse_name}\n")
                        f.write(f"URL: {driver.current_url}\n")
                        f.write(f"HTML содержит классы:\n")
                        all_classes = set()
                        for elem in soup.find_all(class_=True):
                            all_classes.update(elem.get('class', []))
                        for cls in sorted(all_classes):
                            if 'table' in cls.lower() or 'tariff' in cls.lower():
                                f.write(f"  - {cls}\n")
                        f.write(f"\nПервые 3000 символов HTML:\n{html[:3000]}...\n")
                    print(f"❌ Таблица не найдена для {supply_type}, отладочная информация записана в debug_slots.txt")
                    continue
                
                print(f"✅ Таблица найдена для {supply_type}")
                
                header_dates = []
                all_rows = table.find_all('tr')
                print(f"🔍 Найдено строк в таблице: {len(all_rows)}")
                
                # Ищем заголовки с датами в TableHeader элементах
                # Даты находятся в span внутри TableHeader__title-horizontalAlign--left__4PJkFYGRH9
                date_headers = soup.find_all('span', class_='TableHeader__title-horizontalAlign--left__4PJkFYGRH9')
                print(f"🔍 Найдено заголовков TableHeader: {len(date_headers)}")
                
                # Парсим английские даты из заголовков
                english_month_map = {
                    'January': '01', 'February': '02', 'March': '03', 'April': '04',
                    'May': '05', 'June': '06', 'July': '07', 'August': '08',
                    'September': '09', 'October': '10', 'November': '11', 'December': '12'
                }
                
                for header in date_headers:
                    header_text = header.get_text(strip=True)
                    print(f"🔍 Заголовок даты: '{header_text}'")
                    
                    # Парсим дату в формате "28 August, thursday"
                    for month_name, month_num in english_month_map.items():
                        if month_name in header_text:
                            # Извлекаем день
                            day_match = None
                            words = header_text.split()
                            for word in words:
                                if word.isdigit() and 1 <= int(word) <= 31:
                                    day_match = word
                                    break
                            
                            if day_match:
                                formatted_date = f"{day_match.zfill(2)}.{month_num}.25"
                                header_dates.append(formatted_date)
                                print(f"✅ Дата '{header_text}' -> '{formatted_date}'")
                                break
                
                print(f"🔍 Найдено дат в заголовках: {len(header_dates)}")
                print(f"🔍 Даты: {header_dates}")
                
                # Fallback - если не нашли даты в TableHeader, ищем в обычных заголовках
                if not header_dates:
                header_row = None
                for i, row in enumerate(all_rows):
                    text_content = row.get_text()
                    if any(month in text_content for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or \
                           any(month in text_content for month in english_month_map.keys()) or \
                       ('.' in text_content and any(char.isdigit() for char in text_content) and len([x for x in text_content.split() if '.' in x and any(c.isdigit() for c in x)]) > 2):
                        header_row = row
                            print(f"✅ Найдена строка заголовков (fallback): строка {i}")
                        break
                
                if header_row:
                    # Извлекаем даты из заголовков
                    header_cells = header_row.find_all(['th', 'td'])
                    for cell in header_cells:
                        cell_text = cell.get_text(strip=True)
                        if cell_text and (any(month in cell_text for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or 
                                             any(month in cell_text for month in english_month_map.keys()) or
                                         (len(cell_text) >= 4 and '.' in cell_text and any(c.isdigit() for c in cell_text))):
                            # Преобразуем дату в нужный формат
                            try:
                                    # Обработка английских дат
                                    for month_name, month_num in english_month_map.items():
                                        if month_name in cell_text:
                                            day_match = None
                                            words = cell_text.split()
                                            for word in words:
                                                if word.isdigit() and 1 <= int(word) <= 31:
                                                    day_match = word
                                                    break
                                            if day_match:
                                                formatted_date = f"{day_match.zfill(2)}.{month_num}.25"
                                                header_dates.append(formatted_date)
                                                break
                                    else:
                                        # Обработка русских дат и точечного формата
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
                
                target_row = None
                for row in all_rows:
                    # Ищем span с текстом склада в классе Text__hvuSwRM2ok Text--size-medium__lv7IqGP5De
                    warehouse_cells = row.find_all('span', class_='Text__hvuSwRM2ok')
                    for warehouse_cell in warehouse_cells:
                        warehouse_text = warehouse_cell.get_text(strip=True)
                        # Улучшенное сопоставление названий складов
                        if warehouse_text and len(warehouse_text) > 3:
                            # Нормализуем названия для сравнения
                            normalized_warehouse = warehouse_name.lower().strip()
                            normalized_cell_text = warehouse_text.lower().strip()
                            
                            # Точное совпадение
                            if normalized_warehouse == normalized_cell_text:
                            target_row = row
                                print(f"✅ Найден склад (точное совпадение): '{warehouse_text}'")
                                break
                            
                            # Частичное совпадение (содержит)
                            elif normalized_warehouse in normalized_cell_text or normalized_cell_text in normalized_warehouse:
                                target_row = row
                                print(f"✅ Найден склад (частичное совпадение): '{warehouse_text}' для запроса '{warehouse_name}'")
                                break
                            
                            # Сопоставление по ключевым словам (для случаев типа "алматы атакент")
                            warehouse_words = set(normalized_warehouse.split())
                            cell_words = set(normalized_cell_text.split())
                            if len(warehouse_words & cell_words) >= min(2, len(warehouse_words)):
                                target_row = row
                                print(f"✅ Найден склад (по ключевым словам): '{warehouse_text}' для запроса '{warehouse_name}'")
                            break
                    if target_row:
                        break
                
                if not target_row:
                    with open("debug_slots.txt", "w", encoding="utf-8") as f:
                        f.write(f"Склад {warehouse_name} не найден в таблице для типа поставки {supply_type}\n")
                        # Выводим все найденные склады для отладки
                        found_warehouses = []
                        for row in all_rows:
                            warehouse_cells = row.find_all('span', class_='Text__hvuSwRM2ok')
                            for warehouse_cell in warehouse_cells:
                                warehouse_text = warehouse_cell.get_text(strip=True)
                                if warehouse_text and len(warehouse_text) > 2:
                                    found_warehouses.append(warehouse_text)
                        f.write(f"Найденные склады: {found_warehouses}\n")
                    print(f"❌ Склад {warehouse_name} не найден в таблице для {supply_type}")
                    continue
                
                # Получаем все ячейки строки склада
                all_cells = target_row.find_all('td')
                
                # Создаем список для результатов
                date_coefficient_pairs = []
                
                # Новая логика: проходим по ячейкам и ищем только ячейки с коэффициентами приемки
                # В структуре Wildberries каждая дата имеет 3 колонки: Acceptance, Logistics, Storage
                # Нас интересуют только колонки Acceptance (каждая 3-я, начиная с индекса 2)
                
                print(f"🔍 Всего ячеек в строке склада: {len(all_cells)}")
                
                coefficient_cells = []
                for i, cell in enumerate(all_cells):
                    # Пропускаем первую ячейку (название склада) и пустые ячейки
                    if i == 0:
                        continue
                    
                    # Ищем только ячейки с коэффициентами приемки
                        acceptance_cell = cell.find('div', class_='Paid-acceptance-coefficient-cell')
                        if acceptance_cell:
                        coeff_value = None
                        
                        # Ищем чип с коэффициентом
                            chip = acceptance_cell.find('div', class_='Chips__text__SwOqIFmPRh')
                            if chip:
                                coeff_value = chip.get_text(strip=True)
                            else:
                            # Ищем текст "Currently unavailable"
                                unavailable_span = acceptance_cell.find('span')
                                if unavailable_span and 'unavailable' in unavailable_span.get_text().lower():
                                    coeff_value = 'Currently unavailable'
                        
                        if coeff_value:
                            coefficient_cells.append((i, coeff_value))
                            print(f"🔍 Ячейка {i}: найден коэффициент '{coeff_value}'")
                
                # Сопоставляем коэффициенты с датами
                # В идеальной ситуации количество коэффициентов должно совпадать с количеством дат
                print(f"🔍 Найдено дат: {len(header_dates)}, коэффициентов: {len(coefficient_cells)}")
                
                for idx, (cell_index, coeff_value) in enumerate(coefficient_cells):
                    if idx < len(header_dates):
                        date_str = header_dates[idx]
                        date_coefficient_pairs.append((date_str, coeff_value))
                        print(f"✅ Сопоставлено: {date_str} -> {coeff_value}")
                    else:
                        print(f"⚠️ Коэффициент '{coeff_value}' не сопоставлен с датой (недостаточно дат)")
                
                with open("debug_slots.txt", "w", encoding="utf-8") as f:
                    f.write(f"=== ОТЛАДКА ДЛЯ {supply_type.upper()} ===\n")
                    f.write(f"Склад: {warehouse_name}\n")
                    f.write(f"Тип поставки: {supply_type}\n\n")
                    
                    f.write(f"Найдено дат в заголовках: {len(header_dates)}\n")
                    f.write(f"Даты: {header_dates}\n\n")
                    
                    f.write(f"Найдено коэффициентов: {len(coefficient_cells)}\n")
                    for cell_index, coeff_value in coefficient_cells:
                        f.write(f"Ячейка {cell_index}: {coeff_value}\n")
                    f.write("\n")
                    
                    if date_coefficient_pairs:
                        f.write("НАЙДЕННЫЕ КОЭФФИЦИЕНТЫ:\n")
                        for date_str, coeff_str in date_coefficient_pairs:
                            f.write(f"{warehouse_name.lower()} {date_str} {coeff_str}\n")
                    else:
                        f.write(f"❌ {warehouse_name.lower()} - данные не найдены\n")
                        
                        # Отладочная информация
                        f.write("\n=== ОТЛАДОЧНАЯ ИНФОРМАЦИЯ ПО ЯЧЕЙКАМ ===\n")
                        for i, cell in enumerate(all_cells):
                            cell_text = cell.get_text(strip=True)
                            has_tariff_class = bool(cell.find('div', class_='Tariffs-table-cell__oY3E4UM4PH'))
                            has_acceptance_cell = bool(cell.find('div', class_='Paid-acceptance-coefficient-cell'))
                            f.write(f"Ячейка {i}: '{cell_text}' (has_tariff_class: {has_tariff_class}, has_acceptance_cell: {has_acceptance_cell})\n")
                            
                            # Детальная информация о ячейках с коэффициентами
                            if has_acceptance_cell:
                                acceptance_cell = cell.find('div', class_='Paid-acceptance-coefficient-cell')
                                chip = acceptance_cell.find('div', class_='Chips__text__SwOqIFmPRh')
                                unavailable_span = acceptance_cell.find('span')
                                f.write(f"  -> Коэффициент в чипе: {chip.get_text(strip=True) if chip else 'НЕТ'}\n")
                                f.write(f"  -> Текст unavailable: {unavailable_span.get_text(strip=True) if unavailable_span and 'unavailable' in unavailable_span.get_text().lower() else 'НЕТ'}\n")
                    
                    f.write(f"\n=== КОНЕЦ ОТЛАДКИ ДЛЯ {supply_type.upper()} ===\n")
                
            except Exception as e:
                with open("debug_slots.txt", "w", encoding="utf-8") as f:
                    f.write(f"Ошибка парсинга: {e}\n")
                    f.write(f"HTML: {str(soup)[:1000]}...\n")
            
            # Проверяем статус заявки перед финальной проверкой
            try:
                async with async_session() as check_session:
                    req_check = await check_session.get(TimeslotRequest, req_id)
                    if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                        print(f"🛑 Заявка {req_id} имеет статус '{req_check.status}', прекращаем поиск")
                        return
            except Exception as e:
                print(f"⚠️ Ошибка проверки статуса заявки: {e}")
            
            found = False
            try:
                # Определяем диапазон дат заявки
                date_from = None
                date_to = None
                if '-' in date_choice:
                    # Диапазон дат через тире
                    parts = date_choice.split('-')
                    if len(parts) == 2:
                        date_from = date_parser.parse(parts[0].strip(), dayfirst=True)
                        date_to = date_parser.parse(parts[1].strip(), dayfirst=True)
                elif ' ' in date_choice or ',' in date_choice:
                    # Список дат
                    date_list = [d.strip() for d in date_choice.replace(',', ' ').split() if d.strip()]
                    date_from = date_to = None
                else:
                    try:
                        if date_choice.lower() == "сегодня":
                            date_from = date_to = datetime.now()
                            print(f"🔍 'Сегодня' преобразовано в дату: {date_from.date()}")
                        else:
                            date_from = date_to = date_parser.parse(date_choice.strip(), dayfirst=True)
                            print(f"🔍 Дата '{date_choice}' преобразована в: {date_from.date()}")
                    except Exception as e:
                        print(f"❌ Ошибка парсинга даты '{date_choice}': {e}")
                        date_from = date_to = None

                # Определяем максимальный коэффициент
                coef_map = {
                    'бесплатно': 0,
                    'толькобесплатно': 0,
                    'до x1': 1, 'до x2': 2, 'до x3': 3, 'до x4': 4, 'до x5': 5, 'до x6': 6, 'до x7': 7, 'до x8': 8, 'до x9': 9, 'до x10': 10, 'до x20': 20
                }
                coef_label = coefficient.lower().replace('⛔', '').replace('🔟', '').replace('🆓', '').replace('до', 'до ').replace('x', 'x').replace(' ', '')
                print(f"🔍 Исходный коэффициент: '{coefficient}' -> обработанный: '{coef_label}'")
                
                max_coef = None
                for k, v in coef_map.items():
                    if k.replace(' ', '') in coef_label:
                        max_coef = v
                        print(f"✅ Найдено соответствие: '{k}' -> max_coef = {v}")
                        break
                if max_coef is None:
                    max_coef = 100
                    print(f"⚠️ Коэффициент не распознан, используем max_coef = 100")
                
                print(f"🎯 Итоговый max_coef = {max_coef}")

                # Читаем результат парсинга и проверяем условия
                with open("debug_slots.txt", "r", encoding="utf-8") as f:
                    content = f.read()
                lines = content.strip().split('\n')
                print(f"🔍 Читаем debug_slots.txt: найдено {len(lines)} строк")
                
                # Ищем строки с данными о слотах (формат: "склад дата коэффициент")
                for line in lines:
                    # Пропускаем заголовки и диагностические строки
                    if (line.startswith('===') or 
                        line.startswith('Склад:') or 
                        line.startswith('Тип поставки:') or
                        line.startswith('URL:') or
                        line.startswith('HTML') or
                        line.startswith('Первые') or
                        line.startswith('Ячейка') or
                        line.startswith('->') or
                        line.startswith('—>') or
                        'has_tariff_class' in line or 
                        'has_acceptance_cell' in line or 
                        'ОТЛАДОЧНАЯ' in line or
                        'ОТСУТСТВИЯ ТАБЛИЦЫ' in line or
                        ':' in line):
                        continue
                    
                    # Проверяем, что строка содержит дату (формат DD.MM.YY или DD.MM.YYYY)
                    import re
                    if not re.search(r'\d{1,2}\.\d{1,2}\.\d{2,4}', line):
                        continue
                    
                    parts = line.split()
                    if len(parts) < 3:
                        continue
                    
                    # Ищем дату в строке
                    date_index = -1
                    for i, part in enumerate(parts):
                        if re.match(r'\d{1,2}\.\d{1,2}\.\d{2,4}', part):
                            date_index = i
                            break
                    
                    if date_index < 1:  # Должно быть минимум 1 слово перед датой (название склада)
                        continue
                    
                    # Извлекаем данные
                    slot_date_str = parts[date_index]
                    coef_str = ' '.join(parts[date_index + 1:]) if date_index + 1 < len(parts) else ""
                    
                    # Чистим кавычки
                    slot_date_str = slot_date_str.strip().strip("'\"")
                    coef_str = coef_str.strip().strip("'\"")
                    
                    # Дополнительные фильтры для коэффициентов
                    if "%" in coef_str or ("/" in coef_str and any(ch.isdigit() for ch in coef_str)):
                        continue
                        
                    print(f"🔍 Обрабатываем строку: '{line}' -> дата='{slot_date_str}', коэф='{coef_str}'")
                    
                    try:
                        slot_date = date_parser.parse(slot_date_str, dayfirst=True)
                        print(f"🔍 Дата распарсена: {slot_date.date()}")
                    except Exception as e:
                        print(f"❌ Ошибка парсинга даты '{slot_date_str}': {e}")
                        continue
                    if coef_str == "Free" or coef_str == "бесплатно":
                        coef_val = 0
                    elif coef_str.startswith("×") or coef_str.startswith("x"):
                        try:
                            coef_val = int(coef_str[1:])
                            # Проверяем что это валидный коэффициент (2-10, 20)
                            if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                continue
                        except:
                            continue
                    elif coef_str == "Currently unavailable" or coef_str == "недоступна":
                        continue
                    else:
                        # Попытка извлечь число из коэффициента (например, из "2", "10", "20")
                        try:
                            coef_val = int(''.join(filter(str.isdigit, coef_str)))
                            # Проверяем что это валидный коэффициент (2-10, 20)
                            if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                continue
                        except:
                            continue
                    # Проверяем дату
                    date_ok = False
                    if date_from and date_to:
                        date_ok = date_from.date() <= slot_date.date() <= date_to.date()
                    elif 'date_list' in locals():
                        date_ok = any(abs((slot_date.date() - date_parser.parse(d, dayfirst=True).date()).days) == 0 for d in date_list)
                    else:
                        date_ok = True
                    # Проверяем коэффициент
                    print(f"🔍 Проверяем слот: дата={slot_date.date()}, коэф={coef_val}, max_coef={max_coef}, date_ok={date_ok}")
                    if date_ok and coef_val <= max_coef:
                        print(f"✅ НАЙДЕН ПОДХОДЯЩИЙ СЛОТ! Дата: {slot_date.date()}, Коэффициент: {coef_val}")
                        found = True
                        break
                    else:
                        print(f"❌ Слот не подходит: date_ok={date_ok}, coef_val={coef_val} <= max_coef={max_coef} = {coef_val <= max_coef}")
            except Exception as e:
                print(f"Ошибка проверки условий поиска: {e}")
                found = False
            
            print(f"🔍 После проверки условий: found = {found}")
            
            if found:
                # Проверяем статус заявки перед отправкой уведомления
                try:
                    async with async_session() as check_session:
                        req_check = await check_session.get(TimeslotRequest, req_id)
                        if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                            print(f"🛑 Заявка {req_id} имеет статус '{req_check.status}', прекращаем поиск")
                            return
                except Exception as e:
                    print(f"⚠️ Ошибка проверки статуса заявки: {e}")
                
                print("🎯 ВХОДИМ В БЛОК ОТПРАВКИ УВЕДОМЛЕНИЯ!")
                from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
                found_date = None
                found_coeff = None
                print("🔍 Читаем debug_slots.txt для поиска деталей найденного слота...")
                with open("debug_slots.txt", "r", encoding="utf-8") as f:
                    lines = f.read().strip().split('\n')
                    for line in lines:
                        parts = line.split()
                        if len(parts) >= 3:
                            slot_date_str = None
                            coef_str = parts[-1]
                            
                            for part in parts[1:-1]:
                                if '.' in part and any(c.isdigit() for c in part):
                                    slot_date_str = part
                                    break
                            
                            if not slot_date_str:
                                continue
                                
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
                            if coef_str == "Free" or coef_str == "бесплатно":
                                coef_val = 0
                            elif coef_str.startswith("×") or coef_str.startswith("x"):
                                try:
                                    coef_val = int(coef_str[1:])
                                    if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                        continue
                                except:
                                    continue
                            elif coef_str == "Currently unavailable" or coef_str == "недоступна":
                                continue
                            else:
                                try:
                                    coef_val = int(''.join(filter(str.isdigit, coef_str)))
                                    # Проверяем что это валидный коэффициент (2-10, 20)
                                    if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                        continue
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
                print(f"📤 ОТПРАВЛЯЕМ УВЕДОМЛЕНИЕ В TELEGRAM! ID: {telegram_id}")
                print(f"📤 Текст сообщения: {msg}")
                await bot.send_message(telegram_id, msg, reply_markup=kb)
                print("✅ УВЕДОМЛЕНИЕ ОТПРАВЛЕНО УСПЕШНО!")
                
                print("💾 Обновляем статус заявки в БД...")
                # Проверяем статус заявки перед обновлением на success
                try:
                    async with async_session() as check_session:
                        req_check = await check_session.get(TimeslotRequest, req_id)
                        if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                            print(f"🛑 Заявка {req_id} уже имеет статус '{req_check.status}', не обновляем на success")
                            return
                except Exception as e:
                    print(f"⚠️ Ошибка проверки статуса заявки: {e}")
                
                async with async_session() as session:
                    req = await session.get(TimeslotRequest, req_id)
                    if req:
                        req.status = "success"
                        req.result_info = f"Найден слот: {found_date if found_date else ''} {found_coeff if found_coeff else ''}"
                        await session.commit()
                        print("✅ Статус заявки обновлен на 'success'")
                break
            
            # Проверяем статус заявки перед ожиданием
            try:
                async with async_session() as check_session:
                    req_check = await check_session.get(TimeslotRequest, req_id)
                    if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                        print(f"🛑 Заявка {req_id} имеет статус '{req_check.status}', прекращаем поиск")
                        return
            except Exception as e:
                print(f"⚠️ Ошибка проверки статуса заявки: {e}")
            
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
            # Проверяем статус заявки перед обновлением
            try:
                async with async_session() as check_session:
                    req_check = await check_session.get(TimeslotRequest, req_id)
                    if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                        print(f"🛑 Заявка {req_id} уже имеет статус '{req_check.status}', не обновляем")
                        return
            except Exception as e:
                print(f"⚠️ Ошибка проверки статуса заявки: {e}")
            
            async with async_session() as session:
                req = await session.get(TimeslotRequest, req_id)
                if req:
                    req.status = "failed"
                    req.result_info = "Не найдено до даты окончания заявки"
                    await session.commit()
    except Exception as e:
        error_msg = f"❌ Ошибка поиска таймслота: {e}"
        should_restart = False
        
        # Специальная обработка для ошибок драйвера
        if "'NoneType' object has no attribute" in str(e):
            error_msg = "⚠️ Временная ошибка при поиске таймслота: проблема с браузером\n🔄 Поиск будет продолжен автоматически."
            should_restart = True
        elif "driver" in str(e).lower() or "chrome" in str(e).lower():
            error_msg = "⚠️ Временная ошибка при поиске таймслота: проблема с браузером\n🔄 Поиск будет продолжен автоматически."
            should_restart = True
        
        await bot.send_message(telegram_id, error_msg)
        
        # Если это ошибка драйвера, пробуем перезапустить поиск
        if should_restart:
            try:
                print(f"🔄 Перезапуск поиска таймслота для заявки {req_id}...")
                await asyncio.sleep(5)  # Ждем 5 секунд перед перезапуском
                
                # Перезапускаем поиск
                asyncio.create_task(search_timeslot_worker(
                    telegram_id=telegram_id,
                    req_id=req_id,
                    warehouse_name=warehouse_name,
                    supply_type=supply_type,
                    date_choice=date_choice,
                    coefficient=coefficient,
                    bot=bot
                ))
                print(f"✅ Поиск таймслота перезапущен для заявки {req_id}")
                return  # Выходим из функции, не помечаем как failed
                
            except Exception as restart_error:
                print(f"❌ Ошибка при перезапуске поиска: {restart_error}")
        
        # Проверяем статус заявки перед обновлением в случае ошибки
        try:
            async with async_session() as check_session:
                req_check = await check_session.get(TimeslotRequest, req_id)
                if req_check and req_check.status in ['failed', 'cancelled', 'stopped']:
                    print(f"🛑 Заявка {req_id} уже имеет статус '{req_check.status}', не обновляем при ошибке")
                    return
        except Exception as check_e:
            print(f"⚠️ Ошибка проверки статуса заявки при ошибке: {check_e}")
        
        async with async_session() as session:
            req = await session.get(TimeslotRequest, req_id)
            if req:
                req.status = "failed"
                req.result_info = f"Ошибка: {e}"
                await session.commit()
    finally:
        # Драйвер остается активным для повторного использования
        print(f"✅ Поиск таймслота завершен для заявки {req_id}")
        # Запускаем следующую заявку из общей очереди (автобронь/таймслот), если есть
        try:
            from handlers.autobook import WildberriesAutobookManager
            manager = WildberriesAutobookManager(telegram_id)
            await manager.start_next_queued_request(bot)
            # Запускаем автоматическую проверку очереди
            await manager.start_auto_queue_checker(bot)
        except Exception as e:
            print(f"⚠️ Ошибка запуска следующей заявки из очереди: {e}")

@timeslots_router.callback_query(F.data == "confirm_timeslot", TimeslotStates.coefficient)
async def timeslots_confirm(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    telegram_id = callback.from_user.id
    # Создаем заявку с учетом очереди (одна активная, остальные в очереди)
    # Используем единый lock из автобука для синхронизации между типами заявок
    from handlers.autobook import WildberriesAutobookManager
    manager = WildberriesAutobookManager(telegram_id)
    async with manager._lock:
        async with async_session() as session:
            # Проверяем активные заявки
            from models import AutobookRequest
            auto_active = await session.execute(select(AutobookRequest.id).where(
                AutobookRequest.telegram_id == telegram_id,
                AutobookRequest.status.in_(["pending", "searching"]) 
            ))
            time_active = await session.execute(select(TimeslotRequest.id).where(
                TimeslotRequest.telegram_id == telegram_id,
                TimeslotRequest.status.in_(["pending", "searching"]) 
            ))
            has_active = (auto_active.scalars().first() is not None) or (time_active.scalars().first() is not None)
            status_value = 'queued' if has_active else 'pending'
            req = TimeslotRequest(
                telegram_id=telegram_id,
                warehouse_id=None,
                warehouse_name=data.get('warehouse_name'),
                supply_type=data.get('supply_type'),
                date_choice=data.get('date_choice'),
                coefficient=data.get('coefficient'),
                status=status_value,
                result_info=None
            )
            session.add(req)
            await session.commit()
            req_id = req.id
        # Если нет активной — запускаем
        if status_value == 'pending':
            asyncio.create_task(search_timeslot_worker(
                telegram_id=telegram_id,
                req_id=req_id,
                warehouse_name=data.get('warehouse_name'),
                supply_type=data.get('supply_type'),
                date_choice=data.get('date_choice'),
                coefficient=data.get('coefficient'),
                bot=callback.bot
            ))
            await callback.message.edit_text("Заявка успешно создана! Поиск запущен. Ожидайте оповещения о подходящем таймслоте.", reply_markup=None)
        else:
            await callback.message.edit_text("⏳ У вас уже есть начатая заявка. Новая заявка добавлена в очередь и будет выполнена сразу после текущей.", reply_markup=None)
        
        # Запускаем автоматическую проверку очереди
        try:
            await manager.start_auto_queue_checker(callback.bot)
        except Exception as e:
            print(f"⚠️ Ошибка запуска автоматической проверки очереди: {e}")
    await callback.answer("Заявка подтверждена!")

@timeslots_router.callback_query(F.data == "date_custom_list", TimeslotStates.dates)
async def timeslots_custom_dates_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TimeslotStates.custom_dates_input)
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

@timeslots_router.message(TimeslotStates.custom_dates_input)
async def timeslots_custom_dates_input(message: Message, state: FSMContext):
    """Обработчик ввода кастомных дат"""
    try:
        dates_text = message.text.strip()
        
        # Парсим даты
        dates = []
        if ',' in dates_text:
            # Разделяем по запятой
            date_parts = [d.strip() for d in dates_text.split(',')]
        elif ' ' in dates_text:
            # Разделяем по пробелу
            date_parts = [d.strip() for d in dates_text.split()]
        else:
            # Одна дата
            date_parts = [dates_text]
        
        # Валидируем и форматируем даты
        valid_dates = []
        for date_str in date_parts:
            try:
                # Парсим дату
                if '.' in date_str:
                    parts = date_str.split('.')
                    if len(parts) == 2:
                        # Формат DD.MM
                        day, month = parts
                        year = datetime.now().year
                        date_obj = datetime.strptime(f"{day.zfill(2)}.{month.zfill(2)}.{year}", "%d.%m.%Y")
                    elif len(parts) == 3:
                        # Формат DD.MM.YYYY
                        day, month, year = parts
                        date_obj = datetime.strptime(f"{day.zfill(2)}.{month.zfill(2)}.{year}", "%d.%m.%Y")
                    else:
                        continue
                    
                    # Форматируем дату для сохранения
                    formatted_date = date_obj.strftime("%d.%m.%Y")
                    valid_dates.append(formatted_date)
                    
                else:
                    # Пробуем другие форматы
                    from dateutil import parser
                    date_obj = parser.parse(date_str, dayfirst=True)
                    formatted_date = date_obj.strftime("%d.%m.%Y")
                    valid_dates.append(formatted_date)
                    
            except Exception as e:
                print(f"Ошибка парсинга даты '{date_str}': {e}")
                continue
        
        if not valid_dates:
            await message.answer(
                "❌ Не удалось распарсить даты. Проверьте формат.\n"
                "Примеры: 01.01.2025, 10.01.2025, 01.02.2025"
            )
            return
        
        # Сохраняем даты в состоянии
        await state.update_data(date_choice=','.join(valid_dates))
        
        # Показываем выбранные даты
        dates_list = '\n'.join([f"• {date}" for date in valid_dates])
        msg = (
            f"✅ Выбраны даты:\n{dates_list}\n\n"
            "Теперь выберите коэффициент:"
        )
        
        # Создаем клавиатуру для коэффициентов
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Назад к датам", callback_data="back_to_dates")],
            [InlineKeyboardButton(text="🆓 Только бесплатно", callback_data="coef_free")],
            [InlineKeyboardButton(text="1️⃣ Коэффициент 1", callback_data="coef_1")],
            [InlineKeyboardButton(text="2️⃣ Коэффициент 2", callback_data="coef_2")],
            [InlineKeyboardButton(text="3️⃣ Коэффициент 3", callback_data="coef_3")],
            [InlineKeyboardButton(text="4️⃣ Коэффициент 4", callback_data="coef_4")],
            [InlineKeyboardButton(text="5️⃣ Коэффициент 5", callback_data="coef_5")],
            [InlineKeyboardButton(text="🏠 Домой", callback_data="menu_search")]
        ])
        
        await message.answer(msg, reply_markup=kb, parse_mode="HTML")
        await state.set_state(TimeslotStates.coefficient)
        
    except Exception as e:
        print(f"Ошибка обработки кастомных дат: {e}")
        await message.answer(
            "❌ Ошибка обработки дат. Попробуйте еще раз.\n"
            "Примеры: 01.01.2025, 10.01.2025, 01.02.2025"
        )

@timeslots_router.callback_query(F.data == "date_custom_range", TimeslotStates.dates)
async def timeslots_custom_range_prompt(callback: CallbackQuery, state: FSMContext):
    await state.set_state(TimeslotStates.custom_period_input)
    msg = (
        "Введите период\n"
        "Пример:\n"
        "27.08.2025-29.08.2025\n"
        "\n<b>Внимание!</b> Будет создана одна заявка на весь период!"
    )
    await callback.message.edit_text(msg, reply_markup=None, parse_mode="HTML")
    await callback.answer("Введите период")

@timeslots_router.message(TimeslotStates.custom_period_input)
async def timeslots_custom_range_input(message: Message, state: FSMContext):
    """Обработчик ввода кастомного периода"""
    try:
        range_text = message.text.strip()
        
        # Проверяем формат периода (DD.MM.YYYY-DD.MM.YYYY)
        if '-' not in range_text:
            await message.answer(
                "❌ Неверный формат периода. Используйте формат:\n"
                "27.08.2025-29.08.2025"
            )
            return
        
        start_date_str, end_date_str = range_text.split('-', 1)
        start_date_str = start_date_str.strip()
        end_date_str = end_date_str.strip()
        
        # Парсим даты
        try:
            # Парсим начальную дату
            start_date = datetime.strptime(start_date_str, "%d.%m.%Y")
            
            # Парсим конечную дату
            end_date = datetime.strptime(end_date_str, "%d.%m.%Y")
            
            # Проверяем, что конечная дата после начальной
            if end_date <= start_date:
                await message.answer("❌ Конечная дата должна быть после начальной даты.")
                return
            
            # Форматируем даты для сохранения
            start_formatted = start_date.strftime("%d.%m.%Y")
            end_formatted = end_date.strftime("%d.%m.%Y")
            
            # Сохраняем период в состоянии
            await state.update_data(date_choice=f"{start_formatted}-{end_formatted}")
            
            # Показываем выбранный период
            msg = (
                f"✅ Выбран период:\n"
                f"• Начало: {start_formatted}\n"
                f"• Конец: {end_formatted}\n\n"
                "Теперь выберите коэффициент:"
            )
            
            # Используем клавиатуру коэффициентов из keyboards.py
            from keyboards import get_coefficient_kb
            kb = await get_coefficient_kb()
            
            # Добавляем кнопку "Назад к датам" в начало клавиатуры
            kb.inline_keyboard.insert(0, [InlineKeyboardButton(text="🔙 Назад к датам", callback_data="back_to_dates")])
            
            await message.answer(msg, reply_markup=kb, parse_mode="HTML")
            await state.set_state(TimeslotStates.coefficient)
            
        except Exception as e:
            print(f"Ошибка парсинга периода: {e}")
            await message.answer(
                "❌ Ошибка парсинга периода. Проверьте формат:\n"
                "01.01.2025-30.01.2025"
            )
        
    except Exception as e:
        print(f"Ошибка обработки кастомного периода: {e}")
        await message.answer(
            "❌ Ошибка обработки периода. Попробуйте еще раз.\n"
            "Пример: 01.01.2025-30.01.2025"
        )

# Обработчик кнопки "Назад к типу поставки"
@timeslots_router.callback_query(lambda c: c.data == "back_to_supply_type")
async def back_to_supply_type(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору типа поставки"""
    try:
        # Переходим к выбору типа поставки
        await state.set_state(TimeslotStates.supply_type)
        
        # Получаем данные из состояния
        data = await state.get_data()
        
        # Показываем варианты типа поставки
        kb = get_supply_type_kb()
        
        await callback.message.edit_text(
            f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
            "☑️ <b>Тип поставки:</b> <i>не выбран</i>\n"
            "☑️ Даты: не выбраны\n"
            "☑️ Коэффициент: не выбран\n"
            "__________________________________\n"
            "Выберите тип поставки:",
            reply_markup=kb,
            parse_mode="HTML"
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к типу поставки: {e}")
        await callback.answer("❌ Ошибка при возврате к типу поставки")

# Обработчик кнопки "Назад к складу"
@timeslots_router.callback_query(lambda c: c.data == "back_to_warehouse")
async def back_to_warehouse(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору склада"""
    try:
        # Переходим к выбору склада
        await state.set_state(TimeslotStates.warehouse)
        
        # Показываем список складов
        kb = await get_timeslots_menu_kb(page=1)
        await callback.message.edit_text(
            "☑️ <b>Склад:</b> <i>не выбран</i>\n"
            "☑️ Тип поставки: не выбран\n"
            "☑️ Даты: не выбраны\n"
            "☑️ Коэффициент: не выбран\n"
            "__________________________________\n"
            "Выберите склад:",
            reply_markup=kb,
            parse_mode="HTML"
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к складу: {e}")
        await callback.answer("❌ Ошибка при возврате к складу")

# Обработчик кнопки "Назад к датам"
@timeslots_router.callback_query(lambda c: c.data == "back_to_dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору дат"""
    try:
        # Переходим к выбору дат
        await state.set_state(TimeslotStates.dates)
        
        # Получаем данные из состояния
        data = await state.get_data()
        
        # Показываем варианты дат
        kb = get_dates_kb()
        
        await callback.message.edit_text(
            f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
            f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
            "☑️ Даты: не выбраны\n"
            "☑️ Коэффициент: не выбран\n"
            "__________________________________\n"
            "Выберите даты для поиска таймслотов:",
            reply_markup=kb,
            parse_mode="HTML"
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к датам: {e}")
        await callback.answer("❌ Ошибка при возврате к датам")

# Обработчик кнопки "Назад к коэффициенту"
@timeslots_router.callback_query(lambda c: c.data == "back_to_coefficient")
async def back_to_coefficient(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору коэффициента"""
    try:
        # Переходим к выбору коэффициента
        await state.set_state(TimeslotStates.coefficient)
        
        # Получаем данные из состояния
        data = await state.get_data()
        
        # Показываем варианты коэффициентов
        kb = await get_coefficient_kb()
        
        await callback.message.edit_text(
            f"✅ <b>Склад:</b> <i>{data.get('warehouse_name','-')}</i>\n"
            f"✅ <b>Тип поставки:</b> <i>{data.get('supply_type','-')}</i>\n"
            f"✅ <b>Даты:</b> <i>{data.get('date_choice','-')}</i>\n"
            "☑️ <b>Коэффициент:</b> <i>не выбран</i>\n"
            "__________________________________\n"
            "Выберите коэффициент:",
            reply_markup=kb,
            parse_mode="HTML"
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к коэффициенту: {e}")
        await callback.answer("❌ Ошибка при возврате к коэффициенту")

# Обработчик кнопки Повторить поиск
@timeslots_router.callback_query(lambda c: c.data and c.data.startswith('repeat_timeslot_search_'))
async def repeat_timeslot_search(callback: CallbackQuery, state: FSMContext):
    print(f"REPEAT SEARCH HANDLER: {callback.data}")
    await state.clear()
    await state.set_state(TimeslotStates.warehouse)
    msg = (
        "☑️ <b>Склад:</b> <i>не выбран</i>\n"
        "☑️ Тип поставки: не выбран\n"
        "☑️ Даты: не выбраны\n"
        "☑️ Коэффициент: не выбран\n"
        "__________________________________\n"
        "Выберите склад:"
    )
    kb = await get_timeslots_menu_kb(page=1)
    await callback.message.edit_text(msg, reply_markup=kb, parse_mode="HTML")
    await callback.answer("Начат новый поиск таймслота", show_alert=True)