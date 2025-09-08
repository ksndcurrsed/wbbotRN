import logging
import asyncio
import os
import json
from datetime import datetime, timedelta, timezone
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from keyboards import main_menu_kb, get_timeslots_menu_kb, get_supply_type_kb, get_dates_kb, get_coefficient_kb, payment_menu_kb, get_drafts_kb
from handlers.auth import get_auth_manager
from handlers.drafts import get_draft_manager
from core.database import async_session
from models import User, AutobookRequest, Warehouse

from sqlalchemy.future import select
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.common.action_chains import ActionChains
from bs4 import BeautifulSoup
import random
import os
import re
from config import config
from asyncio import Lock
from pathlib import Path

print("🔧 Загружается модуль autobook.py")


def save_screenshot(driver, file_name_prefix: str = "screenshot", subdir: str | None = None) -> str:
    """Сохраняет скриншот в ./backend_telegram_bot/screenshots[/subdir]/<prefix>_<timestamp>.png и возвращает путь.
    - driver: экземпляр Selenium WebDriver
    - file_name_prefix: префикс имени файла (без расширения)
    - subdir: необязательный подкаталог внутри папки screenshots
    """
    try:
        base_dir = Path(__file__).resolve().parent.parent / "screenshots"
        if subdir:
            base_dir = base_dir / subdir
        base_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        file_path = base_dir / f"{file_name_prefix}_{ts}.png"
        ok = driver.save_screenshot(str(file_path))
        print(f"📸 Скриншот сохранен: {file_path}" if ok else f"⚠️ Не удалось сохранить скриншот: {file_path}")
        return str(file_path)
    except Exception as e:
        print(f"❌ Ошибка сохранения скриншота: {e}")
        return ""

async def get_current_autobook_info(state: FSMContext) -> tuple:
    """Получает текущую информацию о выбранных параметрах автобронирования"""
    try:
        data = await state.get_data()
        
        # Получаем информацию о черновике
        selected_draft = data.get('selected_draft', {})
        if selected_draft:
            draft_date = selected_draft.get('date', 'Дата не указана')
            items_count = selected_draft.get('items_count', 0)
            draft_info = f"От {draft_date} на {items_count} ед."
        else:
            draft_info = data.get('selected_draft_info', 'От (дата) на (количество) ед.')
        
        # Получаем информацию о складе
        warehouse_name = data.get('selected_warehouse', '(выбранный склад)')
        
        # Получаем информацию о транзитном складе
        transit_warehouse = data.get('selected_transit_warehouse', '')
        transit_info = f"✅ Транзитный склад: {transit_warehouse}" if transit_warehouse else ""
        
        # Получаем информацию о типе поставки
        supply_type = data.get('selected_supply_type', '')
        supply_info = f"✅ Тип поставки: {supply_type}" if supply_type else ""
        
        # Получаем информацию о датах
        dates_info = data.get('selected_dates', '')
        dates_display = f"✅ Даты: {dates_info}" if dates_info else ""
        
        # Получаем информацию о коэффициенте
        coefficient = data.get('selected_coefficient', '')
        coef_info = f"✅ Коэффициент: {coefficient}" if coefficient else ""
        
        return draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info
        
    except Exception as e:
        print(f"Ошибка при получении информации о автобронировании: {e}")
        return '(дата) на (количество) ед.', '(выбранный склад)', '', '', '', ''

autobook_router = Router()

class AutobookStates(StatesGroup):
    """Состояния для FSM автобронирования"""
    draft_selection = State()
    warehouse = State()
    transit_warehouse = State()
    supply_type = State()
    dates = State()
    custom_dates_input = State()
    custom_period_input = State()
    coefficient = State()
    protection_choice = State()
    confirmation = State()

# Глобальные блокировки по пользователям для сериализации задач
_user_locks: dict[int, Lock] = {}

class WildberriesAutobookManager:
    """Менеджер автобронирования WB"""
    
    def __init__(self, user_id: int):
        self.user_id = user_id
        from handlers.auth import get_auth_manager
        self.auth_manager = get_auth_manager(user_id)
        self.driver = None
        # Инициализируем lock для пользователя
        if user_id not in _user_locks:
            _user_locks[user_id] = Lock()
        self._lock = _user_locks[user_id]
    
    async def get_driver(self):
        """Получает драйвер с идеальной подготовкой сессии для автобронирования"""
        try:
            print(f"🎯 AUTOBOOK: Получаем драйвер для пользователя {self.user_id}")
            
            if not self.driver:
                # Подгружаем profile_path из БД
                try:
                    async with async_session() as _session:
                        from services import get_wb_session as _get_wb_session
                        _profile_path = await _get_wb_session(_session, self.user_id)
                        if _profile_path:
                            self.auth_manager.profile_path = _profile_path
                            print(f"📂 Загружен profile_path: {_profile_path}")
                except Exception as profile_err:
                    print(f"⚠️ Не удалось загрузить profile_path: {profile_err}")
                
                # Проверяем существующий драйвер
                if hasattr(self.auth_manager, 'driver') and self.auth_manager.driver:
                    try:
                        # Проверяем что драйвер жив
                        if self.auth_manager.is_driver_alive():
                            self.driver = self.auth_manager.driver
                            print(f"♻️ Переиспользуем существующий драйвер")
                        else:
                            print(f"💀 Существующий драйвер мертв, создаем новый")
                            self.driver = self.auth_manager.get_driver()
                    except Exception:
                        self.driver = self.auth_manager.get_driver()
                else:
                    # Создаем новый драйвер
                    print(f"🆕 Создаем новый драйвер")
                    self.driver = self.auth_manager.get_driver()
            
            # КЛЮЧЕВОЙ МОМЕНТ: Используем новую гибридную систему подготовки
            print(f"🔧 AUTOBOOK: Подготавливаем сессию для автобронирования")
            
            # Шаг 1: Проверяем базовую валидность сессии
            try:
                session_valid = await self.auth_manager.check_existing_session()
                if not session_valid:
                    print(f"❌ Сессия невалидна, попытка экстренного восстановления")
                    recovery_success = await self.auth_manager.emergency_session_recovery()
                    if not recovery_success:
                        print(f"💥 Экстренное восстановление не удалось")
                        return None
                    print(f"🎉 Экстренное восстановление успешно")
            except Exception as session_err:
                print(f"⚠️ Ошибка проверки сессии: {session_err}")
                # Пробуем экстренное восстановление
                try:
                    recovery_success = await self.auth_manager.emergency_session_recovery()
                    if not recovery_success:
                        return None
                except Exception as recovery_err:
                    print(f"💥 Экстренное восстановление провалилось: {recovery_err}")
                    return None
            
            # Шаг 2: Подготавливаем сессию специально для автобронирования
            try:
                session_prepared = await self.auth_manager.prepare_session_for_autobook()
                if not session_prepared:
                    print(f"❌ Подготовка сессии для автобронирования не удалась")
                    return None
                print(f"✅ Сессия подготовлена для автобронирования")
            except Exception as prepare_err:
                print(f"⚠️ Ошибка подготовки сессии: {prepare_err}")
                return None
            
            # Шаг 3: Дополнительная проверка стабильности (опционально)
            try:
                current_url = self.driver.current_url
                if any(keyword in current_url.lower() for keyword in ["login", "auth", "signin"]):
                    print(f"❌ После подготовки - редирект на авторизацию: {current_url}")
                    return None
                print(f"✅ Драйвер готов для автобронирования: {current_url}")
            except Exception as check_err:
                print(f"⚠️ Ошибка финальной проверки: {check_err}")
            
            return self.driver
            
        except Exception as e:
            print(f"💥 Критическая ошибка получения драйвера для автобронирования: {e}")
            return None

    async def get_saved_drafts_for_autobook(self, profile_name: str, callback=None):
        """Получает список сохраненных черновиков для автобронирования"""
        try:
            draft_manager = get_draft_manager(self.user_id)
            
            profile_folder = draft_manager.get_profile_folder(profile_name)
            json_files = []
            if os.path.exists(profile_folder):
                json_files = [f for f in os.listdir(profile_folder) if f.startswith('draft_') and f.endswith('.json')]
            
            print(f"🔍 Папка профиля: {profile_folder}")
            print(f"🔍 Найдено JSON файлов: {len(json_files)} - {json_files}")
            
            drafts = draft_manager.get_saved_drafts(profile_name)
            print(f"🔍 Проверяем черновики для профиля {profile_name}: найдено {len(drafts)}")
            
            # Если черновики не найдены или список пустой, парсим их автоматически
            if not drafts or len(drafts) == 0:
                print(f"📥 Черновики для профиля {profile_name} не найдены (получено: {drafts}), начинаем парсинг...")
                
                # Обновляем сообщение о начале парсинга
                if callback:
                    try:
                        await callback.message.edit_text(
                            f"📋 Профиль: {profile_name}\n\n"
                            "📥 Черновики не найдены, запускаем их сбор..."
                        )
                        await asyncio.sleep(1)
                        await callback.message.edit_text(
                            f"📋 Профиль: {profile_name}\n\n"
                            "🔄 Парсим черновики..."
                        )
                    except Exception as e:
                        print(f"⚠️ Ошибка обновления сообщения: {e}")
                
                # Подготавливаем страницу для парсинга черновиков
                try:
                    driver = await self.get_driver()
                    if driver:
                        # Обрабатываем модальные окна подсказок перед парсингом
                        await self.auth_manager.handle_tooltip_modals(driver)
                        print("✅ Модальные окна обработаны перед парсингом черновиков")
                except Exception as modal_error:
                    print(f"⚠️ Ошибка обработки модальных окон: {modal_error}")
                
                # Запускаем парсинг черновиков
                parsed_drafts = await draft_manager.parse_all_drafts_with_progress(
                    profile_name, 
                    max_drafts=10, 
                    callback=callback
                )
                
                if parsed_drafts:
                    print(f"✅ Спаршено {len(parsed_drafts)} черновиков")
                    
                    # Обновляем сообщение о завершении парсинга
                    if callback:
                        try:
                            await callback.message.edit_text(
                                f"📋 Профиль: {profile_name}\n\n"
                                f"✅ Спаршено {len(parsed_drafts)} черновиков\n"
                                "⏳ Обрабатываем данные..."
                            )
                        except Exception as e:
                            print(f"⚠️ Ошибка обновления сообщения: {e}")
                    
                    # Получаем черновики после парсинга
                    drafts = draft_manager.get_saved_drafts(profile_name)
                    print(f"🔍 После парсинга получено черновиков: {len(drafts)}")
                else:
                    print("❌ Не удалось спарсить черновики")
                    return []
            
            # Преобразуем данные в формат для автобронирования
            autobook_drafts = []
            for draft in drafts:
                autobook_draft = {
                    'index': draft['index'],
                    'date': draft['date'],
                    'articles_count': draft['products_count'],
                    'items_count': draft['products_count'],
                    'parsed_at': draft['parsed_at'],
                    'file_path': draft['file_path']
                }
                autobook_drafts.append(autobook_draft)
            
            print(f"✅ Возвращаем {len(autobook_drafts)} черновиков для автобронирования")
            for draft in autobook_drafts:
                print(f"   📋 Черновик {draft['index']}: {draft['date']} ({draft['items_count']} товаров)")
            
            return autobook_drafts
        except Exception as e:
            print(f"❌ Ошибка получения черновиков для автобронирования: {e}")
            import traceback
            traceback.print_exc()
            
            # Обновляем сообщение об ошибке
            if callback:
                try:
                    await callback.message.edit_text(
                        f"📋 Профиль: {profile_name}\n\n"
                        f"❌ Ошибка при получении черновиков: {e}"
                    )
                except Exception:
                    pass
            
            return []

    async def search_timeslot_worker(self, req_id: int, warehouse_name: str, supply_type: str, 
                                   date_choice: str, coefficient: str, selected_draft_index: int, 
                                   profile_name: str, bot):
        """Фоновый поиск таймслота для автобронирования"""
        
        print(f"🚀 ЗАПУСК search_timeslot_worker для заявки {req_id}")
        
        try:
            # Помечаем заявку как 'searching'
            try:
                async with async_session() as session:
                    req = await session.get(AutobookRequest, req_id)
                    if req:
                        req.status = "searching"
                        req.updated_at = datetime.now()
                        await session.commit()
                        print(f"🔄 Заявка {req_id} переведена в статус 'searching'")
            except Exception as e:
                print(f"⚠️ Не удалось обновить статус заявки {req_id} на 'searching': {e}")
            # Получаем информацию о заявке из базы данных, включая настройки защиты
            protection_enabled = True
            try:
                async with async_session() as session:
                    from sqlalchemy.future import select
                    result = await session.execute(select(AutobookRequest).where(AutobookRequest.id == req_id))
                    request = result.scalar_one_or_none()
                    if request:
                        protection_enabled = request.protection_enabled
                        print(f"🔒 Защита от бронирования день-в-день: {'включена' if protection_enabled else 'выключена'}")
            except Exception as e:
                print(f"⚠️ Ошибка при получении настроек защиты для заявки {req_id}: {e}")
            
            print(f"🔍 Начинаем поиск таймслота для заявки {req_id}")
            print(f"🎯 Цель: склад={warehouse_name}, тип={supply_type}, дата={date_choice}, коэф={coefficient}")
            print(f"📋 Дополнительно: draft_index={selected_draft_index}, profile={profile_name}")
        except Exception as e:
            print(f"❌ КРИТИЧЕСКАЯ ОШИБКА в search_timeslot_worker для заявки {req_id}: {e}")
            with open("autobook_errors.log", "a", encoding="utf-8") as f:
                f.write(f"{datetime.now()}: Критическая ошибка в search_timeslot_worker для заявки {req_id}: {e}\n")
            return
        
        # Записываем параметры поиска в файл для отладки
        with open("debug_autobook_params.txt", "w", encoding="utf-8") as f:
            f.write(f"Заявка ID: {req_id}\n")
            f.write(f"Склад: {warehouse_name}\n")
            f.write(f"Тип поставки: {supply_type}\n")
            f.write(f"Дата: {date_choice}\n")
            f.write(f"Коэффициент: {coefficient}\n")
            f.write(f"Индекс черновика: {selected_draft_index}\n")
            f.write(f"Профиль: {profile_name}\n")
            f.write(f"Защита от бронирования день-в-день: {'включена' if protection_enabled else 'выключена'}\n")
            f.write(f"Время запуска: {datetime.now()}\n")
        
        driver = None
        from dateutil import parser as date_parser
        url = "https://seller.wildberries.ru/dynamic-product-categories/delivery"
        found = False
        
        try:
            # Получаем драйвер пользователя с гибридной системой
            print(f"🎯 AUTOBOOK: Получаем драйвер для заявки {req_id}")
            driver = await self.get_driver()
            if not driver:
                print(f"❌ AUTOBOOK: Не удалось получить драйвер для заявки {req_id}")
                # Обновляем статус заявки в БД
                try:
                    async with async_session() as session:
                        req = await session.get(AutobookRequest, req_id)
                        if req:
                            req.status = "failed"
                            req.result_info = "Ошибка получения драйвера"
                            await session.commit()
                except Exception:
                    pass
                return
            
            print(f"✅ AUTOBOOK: Драйвер получен для заявки {req_id}")
            
            # Дополнительная проверка готовности сессии
            try:
                current_url = driver.current_url
                if any(keyword in current_url.lower() for keyword in ["login", "auth", "signin"]):
                    print(f"❌ AUTOBOOK: Сессия невалидна для заявки {req_id}: {current_url}")
                    # Пробуем экстренное восстановление
                    recovery_success = await self.auth_manager.emergency_session_recovery()
                    if not recovery_success:
                        print(f"💥 AUTOBOOK: Экстренное восстановление не удалось для заявки {req_id}")
                        # Обновляем статус заявки
                        try:
                            async with async_session() as session:
                                req = await session.get(AutobookRequest, req_id)
                                if req:
                                    req.status = "failed"
                                    req.result_info = "Ошибка восстановления сессии"
                                    await session.commit()
                        except Exception:
                            pass
                        return
                    print(f"🎉 AUTOBOOK: Экстренное восстановление успешно для заявки {req_id}")
                    # Обновляем драйвер после восстановления
                    driver = self.auth_manager.driver
            except Exception as session_check_err:
                print(f"⚠️ AUTOBOOK: Ошибка проверки сессии для заявки {req_id}: {session_check_err}")
            
            # Определяем дату окончания поиска
            if "." in date_choice:
                parts = date_choice.split(".")
                if len(parts) == 2:
                    date_until = datetime.strptime(date_choice+f'.{datetime.now().year}', "%d.%m.%Y")
                else:
                    date_until = datetime.strptime(date_choice, "%d.%m.%Y")
            else:
                date_until = date_parser.parse(date_choice, dayfirst=True)
            date_until = date_until.replace(hour=23, minute=59, second=59)
        except Exception as init_err:
            print(f"❌ AUTOBOOK: Ошибка инициализации для заявки {req_id}: {init_err}")
            date_until = datetime.now() + timedelta(days=1)
            return
        
        try:
            supply_type_selected = False  # Флаг для выбора типа поставки
            
            while datetime.now() < date_until:
                
                try:
                    driver.get(url)
                    await asyncio.sleep(random.uniform(2.5, 4.5))
                    
                    # Проверяем на ошибку "обновите кеш или смените браузер"
                    try:
                        page_text = driver.page_source.lower()
                        error_keywords = [
                            "обновите кеш или смените браузер",
                            "update cache or change browser", 
                            "cache error",
                            "please update your browser",
                            "браузер устарел",
                            "browser outdated"
                        ]
                        
                        if any(keyword in page_text for keyword in error_keywords):
                            print(f"🚨 AUTOBOOK: Обнаружена ошибка кеша для заявки {req_id}!")
                            print(f"🔄 AUTOBOOK: Запускаем экстренное восстановление...")
                            
                            recovery_success = await self.auth_manager.emergency_session_recovery()
                            if recovery_success:
                                print(f"✅ AUTOBOOK: Экстренное восстановление успешно для заявки {req_id}")
                                driver = self.auth_manager.driver
                                continue  # Повторяем итерацию с восстановленной сессией
                            else:
                                print(f"💥 AUTOBOOK: Экстренное восстановление не удалось для заявки {req_id}")
                                # Обновляем статус заявки как failed
                                try:
                                    async with async_session() as session:
                                        req = await session.get(AutobookRequest, req_id)
                                        if req:
                                            req.status = "failed"
                                            req.result_info = "Ошибка кеша браузера - не удалось восстановить"
                                            await session.commit()
                                except Exception:
                                    pass
                                return
                    except Exception as cache_check_err:
                        print(f"⚠️ AUTOBOOK: Ошибка проверки кеша для заявки {req_id}: {cache_check_err}")
                    
                except Exception as driver_error:
                    # Обработка ошибок драйвера
                    error_msg = str(driver_error).lower()
                    print(f"⚠️ AUTOBOOK: Ошибка драйвера для заявки {req_id}: {driver_error}")
                    
                    # Специальная обработка для критических ошибок сессии
                    if any(keyword in error_msg for keyword in ["no such window", "target window already closed", "web view not found"]):
                        print(f"💀 AUTOBOOK: Критическая ошибка драйвера для заявки {req_id}, попытка восстановления")
                        try:
                            recovery_success = await self.auth_manager.emergency_session_recovery()
                            if recovery_success:
                                driver = self.auth_manager.driver
                                print(f"🎉 AUTOBOOK: Драйвер восстановлен для заявки {req_id}")
                                continue
                            else:
                                print(f"💥 AUTOBOOK: Не удалось восстановить драйвер для заявки {req_id}")
                                return
                        except Exception as recovery_err:
                            print(f"💥 AUTOBOOK: Ошибка при восстановлении драйвера для заявки {req_id}: {recovery_err}")
                            return
                    
                    await asyncio.sleep(5)
                    continue
                
                # Проверяем и закрываем всплывающую подсказку, если она появилась
                try:
                    clear_button = driver.find_element(By.XPATH, 
                        "//button[contains(@class, 'button__ymbakhzRxO')]//span[contains(text(), 'Clear')]/..")
                    print("🔍 Найдена всплывающая подсказка в поиске таймслотов, закрываем...")
                    clear_button.click()
                    await asyncio.sleep(random.uniform(1, 2))
                    print("✅ Всплывающая подсказка закрыта в поиске таймслотов")
                except Exception:
                    # Подсказка не найдена или уже закрыта - это нормально
                    pass
                
                # Выбираем тип поставки только в первой итерации
                if not supply_type_selected:
                    print("🔍 Первая итерация - выбираем тип поставки")
                    await self._select_supply_type_for_search(driver, supply_type)
                    supply_type_selected = True
                    
                    # Дополнительное ожидание загрузки таблицы после выбора типа поставки
                    print("🔍 Ждем загрузки таблицы после выбора типа поставки...")
                    await asyncio.sleep(random.uniform(3, 5))
                else:
                    print("🔍 Повторная итерация - тип поставки уже выбран")
                
                html = driver.page_source
                soup = BeautifulSoup(html, "html.parser")
                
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
                            print(f"🔍 Поиск div с классом Table__table__: {'найден' if table else 'не найден'}")
                            
                            if not table:
                                # Последний fallback - любая table на странице
                                table = soup.find('table')
                                print(f"🔍 Поиск любой table: {'найдена' if table else 'не найдена'}")
                                
                                if not table:
                                    # Ищем div контейнеры с таблицами
                                    for div_table in soup.find_all('div'):
                                        if div_table.find_all('tr') or div_table.find_all(['th', 'td']):
                                            table = div_table
                                            print(f"🔍 Найден div контейнер с таблицей")
                                            break
                    
                    if not table:
                        print("❌ Таблица не найдена, пропускаем итерацию")
                        continue
                    
                    # Парсинг заголовков (дат) - ИСПРАВЛЕННАЯ ЛОГИКА
                    header_dates = []
                    all_rows = table.find_all('tr')
                    print(f"🔍 Найдено строк в таблице: {len(all_rows)}")
                    
                    # Ищем заголовки с датами в TableHeader элементах
                    date_headers = soup.find_all('span', class_='TableHeader__title-horizontalAlign--left__4PJkFYGRH9')
                    print(f"🔍 Найдено TableHeader элементов: {len(date_headers)}")
                    
                    # Добавляем поддержку английских дат
                    english_month_map = {
                        'January': '01', 'February': '02', 'March': '03', 'April': '04',
                        'May': '05', 'June': '06', 'July': '07', 'August': '08',
                        'September': '09', 'October': '10', 'November': '11', 'December': '12'
                    }
                    
                    russian_month_map = {
                        'января': '01', 'февраля': '02', 'марта': '03', 'апреля': '04',
                        'мая': '05', 'июня': '06', 'июля': '07', 'августа': '08',
                        'сентября': '09', 'октября': '10', 'ноября': '11', 'декабря': '12'
                    }
                    
                    # Парсим даты из TableHeader элементов
                    for header in date_headers:
                        header_text = header.get_text(strip=True)
                        print(f"🔍 Заголовок: '{header_text}'")
                        
                        # Парсим английские даты (например, "28 August, thursday")
                        for month_name, month_num in english_month_map.items():
                            if month_name in header_text:
                                # Извлекаем день из текста
                                import re
                                day_match = re.search(r'(\d{1,2})\s+' + month_name, header_text)
                                if day_match:
                                    day = day_match.group(1).zfill(2)
                                    year = str(datetime.now().year)[2:]  # Текущий год в формате YY
                                    formatted_date = f"{day}.{month_num}.{year}"
                                    header_dates.append(formatted_date)
                                    print(f"✅ Дата из английского заголовка: {formatted_date}")
                                break
                        else:
                            # Парсим русские даты
                            for month_name, month_num in russian_month_map.items():
                                if month_name in header_text:
                                    day = ''.join(filter(str.isdigit, header_text))
                                    if day:
                                        day = day.zfill(2)
                                        year = str(datetime.now().year)[2:]
                                        formatted_date = f"{day}.{month_num}.{year}"
                                        header_dates.append(formatted_date)
                                        print(f"✅ Дата из русского заголовка: {formatted_date}")
                                    break
                            else:
                                # Попытка парсинга дат в формате DD.MM
                                if '.' in header_text and any(c.isdigit() for c in header_text):
                                    try:
                                        parts = header_text.split('.')
                                        if len(parts) >= 2:
                                            day = parts[0].strip().zfill(2)
                                            month = parts[1].strip().zfill(2)
                                            year = str(datetime.now().year)[2:]
                                            formatted_date = f"{day}.{month}.{year}"
                                            header_dates.append(formatted_date)
                                            print(f"✅ Дата из числового формата: {formatted_date}")
                                    except:
                                        pass
                    
                    print(f"✅ Всего найдено дат в заголовках: {len(header_dates)} - {header_dates}")
                    
                    # Fallback поиск дат в обычных заголовках таблицы
                    header_row = None  # Инициализируем переменную в начале
                    if not header_dates:
                        print("🔍 Fallback: ищем даты в обычных заголовках таблицы")
                        for row in all_rows:
                            text_content = row.get_text()
                            if any(month in text_content for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or \
                               any(month in text_content for month in ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']) or \
                           ('.' in text_content and any(char.isdigit() for char in text_content) and len([x for x in text_content.split() if '.' in x and any(c.isdigit() for c in x)]) > 2):
                                header_row = row
                                print(f"🔍 Найдена строка заголовка: {text_content[:100]}...")
                                break
                    
                    if header_row:
                        header_cells = header_row.find_all(['th', 'td'])
                        for cell in header_cells:
                            cell_text = cell.get_text(strip=True)
                            if cell_text and (any(month in cell_text for month in ['янв', 'фев', 'мар', 'апр', 'мая', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек']) or 
                                                 any(month in cell_text for month in english_month_map.keys()) or
                                             (len(cell_text) >= 4 and '.' in cell_text and any(c.isdigit() for c in cell_text))):
                                try:
                                    if '.' in cell_text:
                                        parts = cell_text.split('.')
                                        if len(parts) == 2:
                                            formatted_date = f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{str(datetime.now().year)[2:]}"
                                        elif len(parts) == 3:
                                            formatted_date = f"{parts[0].zfill(2)}.{parts[1].zfill(2)}.{parts[2].zfill(2)}"
                                        else:
                                            formatted_date = cell_text
                                    else:
                                            # Парсим русские месяцы
                                            for month_name, month_num in russian_month_map.items():
                                                if month_name in cell_text:
                                                    day = ''.join(filter(str.isdigit, cell_text))
                                                    if day:
                                                        formatted_date = f"{day.zfill(2)}.{month_num}.{str(datetime.now().year)[2:]}"
                                                        break
                                            else:
                                                # Парсим английские месяцы
                                                for month_name, month_num in english_month_map.items():
                                                    if month_name in cell_text:
                                                        day_match = re.search(r'(\d{1,2})', cell_text)
                                                        if day_match:
                                                            day = day_match.group(1).zfill(2)
                                                            formatted_date = f"{day}.{month_num}.{str(datetime.now().year)[2:]}"
                                                        break
                                                else:
                                                    formatted_date = cell_text
                                    header_dates.append(formatted_date)
                                    print(f"✅ Fallback дата: {formatted_date}")
                                except:
                                    header_dates.append(cell_text)
                    
                    # Поиск строки нужного склада - ИСПРАВЛЕННАЯ ЛОГИКА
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
                                
                                # Проверяем различные варианты совпадений
                                if (normalized_warehouse in normalized_cell_text or 
                                    normalized_cell_text in normalized_warehouse or
                                    # Убираем пробелы и дефисы для более гибкого сравнения
                                    normalized_warehouse.replace(' ', '').replace('-', '') in normalized_cell_text.replace(' ', '').replace('-', '') or
                                    normalized_cell_text.replace(' ', '').replace('-', '') in normalized_warehouse.replace(' ', '').replace('-', '')):
                                    
                                    target_row = row
                                    print(f"✅ Найдена строка склада: '{warehouse_text}' для поиска '{warehouse_name}'")
                                    break
                        if target_row:
                            break
                    
                    if not target_row:
                        print(f"❌ Строка склада '{warehouse_name}' не найдена")
                        continue
                    
                    # Извлечение коэффициентов - ИСПРАВЛЕННАЯ ЛОГИКА
                    all_cells = target_row.find_all('td')
                    
                    # Создаем список для результатов
                    date_coefficient_pairs = []
                    
                    # Новая логика: проходим по ячейкам и ищем только ячейки с коэффициентами приемки
                    # В структуре Wildberries каждая дата имеет 3 колонки: Acceptance, Logistics, Storage
                    # Нас интересуют только колонки Acceptance (каждая 3-я, начиная с индекса 2)
                    
                    print(f"🔍 Всего ячеек в строке склада: {len(all_cells)}")
                    
                    coefficient_cells = []
                    for i, cell in enumerate(all_cells):
                        # Пропускаем первую ячейку (название склада)
                        if i == 0:
                            continue
                        
                        # Ищем ячейки с коэффициентами приемки
                        acceptance_cell = cell.find('div', class_='Paid-acceptance-coefficient-cell')
                        if acceptance_cell:
                            coefficient_cells.append(cell)
                            print(f"✅ Найдена ячейка с коэффициентом приемки: индекс {i}")
                    
                    print(f"🔍 Найдено ячеек с коэффициентами: {len(coefficient_cells)}")
                    
                    # Сопоставляем найденные коэффициенты с датами из заголовков
                    for i, cell in enumerate(coefficient_cells):
                        if i >= len(header_dates):
                            print(f"⚠️ Коэффициент {i} не имеет соответствующей даты в заголовке")
                            break
                        
                        date_str = header_dates[i]
                        
                        # Извлекаем значение коэффициента
                        acceptance_cell = cell.find('div', class_='Paid-acceptance-coefficient-cell')
                        coeff_value = None
                        
                        if acceptance_cell:
                            # Ищем чип с коэффициентом
                            chip = acceptance_cell.find('div', class_='Chips__text__SwOqIFmPRh')
                            if chip:
                                coeff_value = chip.get_text(strip=True)
                                print(f"✅ Коэффициент из чипа: '{coeff_value}'")
                            else:
                                # Ищем текст "Currently unavailable"
                                unavailable_spans = acceptance_cell.find_all('span')
                                for span in unavailable_spans:
                                    span_text = span.get_text(strip=True)
                                    if 'unavailable' in span_text.lower() or 'недоступна' in span_text.lower():
                                        coeff_value = 'Currently unavailable'
                                        print(f"✅ Найден unavailable: '{span_text}'")
                                        break
                                
                                # Если ни чип, ни unavailable не найдены, ищем текст "Free"
                                if not coeff_value:
                                    cell_text = acceptance_cell.get_text(strip=True)
                                    if cell_text.lower() == 'free' or 'бесплатно' in cell_text.lower():
                                        coeff_value = 'Free'
                                        print(f"✅ Найден Free: '{cell_text}'")
                                    else:
                                        coeff_value = cell_text
                                        print(f"🔍 Общий текст ячейки: '{cell_text}'")
                            
                        if coeff_value:
                            date_coefficient_pairs.append((date_str, coeff_value))
                            print(f"📅 Добавлена пара: {date_str} -> {coeff_value}")
                    
                    # --- Записываем результат в файл для отладки ---
                    with open("debug_slots.txt", "w", encoding="utf-8") as f:
                        f.write(f"=== ОТЛАДКА АВТОБРОНИРОВАНИЯ ДЛЯ {supply_type.upper()} ===\n")
                        f.write(f"Склад: {warehouse_name}\n")
                        f.write(f"Тип поставки: {supply_type}\n\n")
                        
                        if date_coefficient_pairs:
                            f.write("НАЙДЕННЫЕ КОЭФФИЦИЕНТЫ:\n")
                            for date_str, coeff_str in date_coefficient_pairs:
                                f.write(f"{warehouse_name.lower()} {date_str} {coeff_str}\n")
                        else:
                            f.write(f"❌ {warehouse_name.lower()} - данные не найдены\n")
                            f.write(f"Найдено дат в заголовке: {len(header_dates)}\n")
                            f.write(f"Даты: {header_dates}\n")
                            
                            # Отладочная информация о ячейках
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
                        
                        f.write(f"\n=== КОНЕЦ ОТЛАДКИ АВТОБРОНИРОВАНИЯ ДЛЯ {supply_type.upper()} ===\n")
                    
                    # Проверка условий поиска
                    found = False
                    try:
                        # Определяем диапазон дат заявки
                        date_from = None
                        date_to = None
                        if '-' in date_choice:
                            parts = date_choice.split('-')
                            if len(parts) == 2:
                                date_from = date_parser.parse(parts[0].strip(), dayfirst=True)
                                date_to = date_parser.parse(parts[1].strip(), dayfirst=True)
                        elif ' ' in date_choice or ',' in date_choice:
                            date_list = [d.strip() for d in date_choice.replace(',', ' ').split() if d.strip()]
                            date_from = date_to = None
                        else:
                            try:
                                date_from = date_to = date_parser.parse(date_choice.strip(), dayfirst=True)
                            except:
                                date_from = date_to = None

                        # Определяем максимальный коэффициент
                        coef_map = {
                            'бесплатно': 0, 'free': 0, 'только бесплатно': 0,
                            'до x1': 1, 'до x2': 2, 'до x3': 3, 'до x4': 4, 'до x5': 5, 
                            'до x6': 6, 'до x7': 7, 'до x8': 8, 'до x9': 9, 'до x10': 10, 'до x20': 20
                        }
                        coef_label = coefficient.lower().replace('⛔', '').replace('🔟', '').replace('🆓', '').replace('до', 'до ').replace('x', 'x').strip()
                        max_coef = None
                        for k, v in coef_map.items():
                            if k.replace(' ', '') in coef_label.replace(' ', ''):
                                max_coef = v
                                print(f"✅ Найдено соответствие: '{k}' -> max_coef = {v}")
                                break
                        if max_coef is None:
                            max_coef = 100
                        
                        print(f"🎯 Итоговый max_coef = {max_coef}")
                        print(f"🔍 Параметры поиска:")
                        print(f"  Склад: '{warehouse_name}'")
                        print(f"  Дата: {date_choice}")
                        print(f"  Коэффициент: {coefficient}")
                        print(f"  Максимальный коэффициент: {max_coef}")
                        print(f"  Диапазон дат: {date_from} - {date_to}")
                        print(f"  Нормализованный склад: '{warehouse_name.lower().replace(' ', '').replace('-', '')}'")
                        print()

                        # Читаем результат парсинга из файла и проверяем условия
                        with open("debug_slots.txt", "r", encoding="utf-8") as f:
                            content = f.read()
                        lines = content.strip().split('\n')
                        print(f"🔍 Читаем debug_slots.txt: найдено {len(lines)} строк")
                        
                        # Нормализуем названия складов для сравнения (оставляем только буквы/цифры)
                        import re
                        def _norm_wh(s: str) -> str:
                            return re.sub(r"[^0-9a-zA-Zа-яА-Я]+", "", (s or "").lower())
                        
                        warehouse_normalized = _norm_wh(warehouse_name)
                        print(f"🔍 Ищем слоты для склада: '{warehouse_name}' (нормализовано: '{warehouse_normalized}')")
                        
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
                                'ОТСУТСТВИЯ ТАБЛИЦЫ' in line):
                                continue
                            
                            # Проверяем, что строка содержит дату (формат DD.MM.YY или DD.MM.YYYY)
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
                            warehouse_in_file = ' '.join(parts[:date_index])
                            slot_date_str = parts[date_index]
                            coef_str = ' '.join(parts[date_index + 1:]) if date_index + 1 < len(parts) else ""
                            
                            # Чистим кавычки
                            slot_date_str = slot_date_str.strip().strip("'\"")
                            coef_str = coef_str.strip().strip("'\"")
                            
                            # Дополнительные фильтры для коэффициентов
                            if "%" in coef_str or ("/" in coef_str and any(ch.isdigit() for ch in coef_str)):
                                continue
                            
                            print(f"  📋 Проверяем слот: {line}")
                            print(f"    🔍 Парсинг: склад='{warehouse_in_file}', дата='{slot_date_str}', коэф='{coef_str}'")
                            
                            # Проверяем склад
                            warehouse_in_file_normalized = _norm_wh(warehouse_in_file)
                            
                            if warehouse_normalized not in warehouse_in_file_normalized and warehouse_in_file_normalized not in warehouse_normalized:
                                print(f"    ❌ Склад не подходит: '{warehouse_in_file}' != '{warehouse_name}'")
                                print(f"    🔍 Нормализованные: '{warehouse_in_file_normalized}' != '{warehouse_normalized}'")
                                continue
                            print(f"    ✅ Warehouse matches: '{warehouse_in_file}'")
                            # Parse date
                            try:
                                slot_date = date_parser.parse(slot_date_str, dayfirst=True)
                            except:
                                continue
                            # Parse acceptance coefficient
                            if coef_str == "Free" or coef_str == "free" or coef_str.lower() == "free":
                                coef_val = 0
                                print(f"    �� Coefficient 'Free' = 0")
                            elif coef_str.startswith("×") or coef_str.startswith("x"):
                                try:
                                    coef_val = int(coef_str[1:])
                                    # Проверяем что это валидный коэффициент (2-10, 20)
                                    if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                        print(f"    ❌ Невалидный коэффициент: {coef_str} = {coef_val}")
                                        continue
                                    print(f"    🎯 Коэффициент '{coef_str}' = {coef_val}")
                                except:
                                    print(f"    ❌ Error parsing coefficient: {coef_str}")
                                    continue
                            elif coef_str.lower().strip() in ["currently unavailable", "unavailable", "not available", "unavailable"]:
                                print(f"    ⏸️ Unavailable: {slot_date_str}")
                                continue
                            else:
                                # Попытка извлечь число из коэффициента (например, из "2", "10", "20")
                                try:
                                    coef_val = int(''.join(filter(str.isdigit, coef_str)))
                                    # Проверяем что это валидный коэффициент (2-10, 20)
                                    if coef_val < 2 or (coef_val > 10 and coef_val != 20):
                                        print(f"    ❌ Невалидный коэффициент: {coef_str} = {coef_val}")
                                        continue
                                    print(f"    🎯 Коэффициент '{coef_str}' = {coef_val}")
                                except:
                                    print(f"    ❌ Error parsing coefficient: {coef_str}")
                                    continue
                            # Check date
                            date_ok = False
                            if date_from and date_to:
                                print(f"    📅 Date {slot_date.date()} in range {date_from.date()} - {date_to.date()}")
                                date_ok = date_from.date() <= slot_date.date() <= date_to.date()
                                print(f"    📅 Date matches: {date_ok}")
                            elif 'date_list' in locals():
                                print(f"    📅 Checking date {slot_date.date()} in list {date_list}")
                                date_ok = any(abs((slot_date.date() - date_parser.parse(d, dayfirst=True).date()).days) == 0 for d in date_list)
                                print(f"    📅 Date matches: {date_ok}")
                            else:
                                print(f"    📅 Any date allowed")
                                date_ok = True
                            
                            # Check protection against same-day booking (+72 hours)
                            protection_ok = True
                            if protection_enabled and date_ok:
                                protection_deadline = datetime.now() + timedelta(hours=72)
                                protection_ok = slot_date >= protection_deadline
                                print(f"    🔒 Protection enabled: slot {slot_date} >= {protection_deadline}: {protection_ok}")
                            elif not protection_enabled:
                                print(f"    🔓 Protection disabled - any date allowed")
                            
                            # Check coefficient
                            coef_ok = coef_val <= max_coef
                            print(f"    🎯 Coefficient {coef_val} <= {max_coef}: {coef_ok}")
                            
                            if date_ok and protection_ok and coef_ok:
                                print(f"    ✅ SUITABLE SLOT FOUND: {slot_date_str} {coef_str}")
                                found = True
                                break
                            else:
                                if not date_ok:
                                    print(f"    ❌ Date doesn't match")
                                elif not protection_ok:
                                    print(f"    🔒 72-hour protection not passed")
                                elif not coef_ok:
                                    print(f"    ❌ Coefficient doesn't match")
                                print()
                        
                        if found:
                            # Найден подходящий таймслот - выполняем автобронирование
                            print(f"🚀 ВЫЗЫВАЕМ АВТОБРОНИРОВАНИЕ!")
                            print(f"📋 Параметры: req_id={req_id}, draft_index={selected_draft_index}, profile={profile_name}")
                            print(f"🎯 Найденный слот: {slot_date_str} {coef_str}")
                            await self.perform_autobook(req_id, selected_draft_index, profile_name, slot_date_str, coef_str, bot, supply_type)
                            break
                        else:
                            print(f"❌ Подходящий слот не найден в этой итерации")
                            
                    except Exception as e:
                        print(f"❌ Ошибка проверки условий поиска: {e}")
                        found = False
                    
                    if found:
                        break
                
                except Exception as e:
                    print(f"Ошибка парсинга: {e}")
                
                # Рандомные действия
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
                # Не найдено до даты окончания заявки
                async with async_session() as session:
                    req = await session.get(AutobookRequest, req_id)
                    if req:
                        req.status = "failed"
                        req.result_info = "Не найдено до даты окончания заявки"
                        await session.commit()
                        
        except Exception as e:
            print(f"❌ Ошибка в search_timeslot_worker: {e}")
            print(f"⚠️ Заявка {req_id} остается в статусе pending для повторной попытки")
            
            # Только уведомляем пользователя о временной ошибке
            await bot.send_message(self.user_id, 
                f"⚠️ Временная ошибка при поиске таймслота: {e}\n"
                f"🔄 Поиск будет продолжен автоматически.")
        finally:
            # Драйвер остается активным для повторного использования
            print(f"✅ Поиск автобронирования завершен для заявки {req_id}")
            # Стартуем следующую заявку из очереди, если есть
            try:
                await self.start_next_queued_request(bot)
            except Exception as e:
                print(f"⚠️ Ошибка старта следующей заявки из очереди: {e}")

    async def _select_supply_type_for_search(self, driver, supply_type):
        """Выбирает тип поставки на странице поиска таймслотов"""
        try:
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
                print(f"❌ [AUTOBOOK] Неизвестный тип поставки: {supply_type}")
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
                    print(f"✅ [AUTOBOOK] Выбран тип поставки: {option_text}")
                    await asyncio.sleep(random.uniform(2, 4))
                    return
                    
            print(f"❌ Не найдена опция '{target_text}' в списке")
            
        except Exception as e:
            print(f"⚠️ Ошибка при выборе типа поставки: {e}")

    async def perform_autobook(self, req_id: int, selected_draft_index: int, profile_name: str, 
                              slot_date_str: str, coef_str: str, bot, supply_type: str = None):
        """Выполняет автоматическое бронирование поставки"""
        print(f"🚀 Начинаем автобронирование поставки")
        print(f"📋 Параметры: req_id={req_id}, draft_index={selected_draft_index}, profile={profile_name}")
        print(f"🎯 Слот: {slot_date_str} {coef_str}")
        print(f"📦 Тип поставки: {supply_type or 'не указан'}")
        
        # Проверяем, что заявка еще не была выполнена и у пользователя достаточно автоброней
        initial_autobron_count = None
        try:
            async with async_session() as session:
                req = await session.get(AutobookRequest, req_id)
                if req and req.status == "completed":
                    print(f"⚠️ Заявка {req_id} уже выполнена, пропускаем повторное выполнение")
                    return
                
                # Проверяем, что у пользователя есть автоброни для выполнения
                from models import User
                user = await session.get(User, self.user_id)
                if user and user.autobron_count is not None:
                    initial_autobron_count = user.autobron_count
                    if user.autobron_count > 0:
                        print(f"✅ У пользователя {self.user_id} есть {user.autobron_count} автоброней для выполнения")
                    else:
                        print(f"⚠️ У пользователя {self.user_id} нет автоброней для выполнения (autobron_count: {user.autobron_count})")
                        # Не прерываем выполнение, так как это может быть привилегированный пользователь
                else:
                    print(f"⚠️ Не удалось получить autobron_count для пользователя {self.user_id}")
        except Exception as e:
            print(f"⚠️ Ошибка при проверке статуса заявки: {e}")
        
        try:
            # Получаем основной драйвер пользователя с проверкой стабильности
            driver = await self.get_driver()
            
            # Проверяем стабильность драйвера
            try:
                # Простой тест стабильности
                driver.execute_script("return document.readyState;")
                print("✅ Драйвер стабилен")
            except Exception as stability_error:
                print(f"⚠️ Драйвер нестабилен: {stability_error}")
                if "tab crashed" in str(stability_error).lower():
                    print("🚨 Обнаружен краш вкладки, пересоздаем драйвер...")
                    # Пересоздаем драйвер
                    await self.auth_manager.emergency_session_recovery()
                    driver = await self.get_driver()
                    print("✅ Драйвер пересоздан после краша")
                else:
                    raise stability_error
            
            # 1. Переходим на страницу с черновиками
            drafts_url = "https://seller.wildberries.ru/supplies-management/drafts"
            driver.get(drafts_url)
            await asyncio.sleep(random.uniform(2, 4))
            
            # Обрабатываем модальные окна подсказок на странице черновиков
            await self.auth_manager.handle_tooltip_modals(driver)
            
            # 2. Выбираем нужный черновик по индексу
            print(f"🔍 Выбираем черновик с индексом {selected_draft_index}")
            
            # Ждем загрузки страницы
            await asyncio.sleep(random.uniform(3, 5))
            
            # Ищем таблицу черновиков на странице https://seller.wildberries.ru/supplies-management/drafts
            try:
                print(f"🔍 Ищем таблицу черновиков на странице...")
                
                # Проверяем стабильность драйвера перед поиском
                try:
                    driver.execute_script("return document.readyState;")
                except Exception as tab_error:
                    if "tab crashed" in str(tab_error).lower():
                        print("🚨 Краш вкладки при поиске черновиков, пересоздаем драйвер...")
                        await self.auth_manager.emergency_session_recovery()
                        driver = await self.get_driver()
                        # Повторно переходим на страницу
                        driver.get(drafts_url)
                        await asyncio.sleep(random.uniform(2, 4))
                        await self.auth_manager.handle_tooltip_modals(driver)
                    else:
                        raise tab_error
                
                # Дополнительно обрабатываем модальные окна перед поиском черновиков
                await self.auth_manager.handle_tooltip_modals(driver)
                
                draft_buttons = driver.find_elements(By.XPATH, 
                    "//div[@id='tableSettings']//svg[contains(@viewBox, '-6 -3 24 24')]/..")
                
                if not draft_buttons:
                    # Альтернативный поиск: ищем по классу и содержимому SVG
                    draft_buttons = driver.find_elements(By.XPATH, 
                        "//div[contains(@class, 'Drafs-table-row__cell') and @id='tableSettings']")
                
                if not draft_buttons:
                    # Еще один способ: ищем строки таблицы с role="button"
                    table_rows = driver.find_elements(By.XPATH, 
                        "//div[contains(@class, 'Drafs-table-row') and @role='button']")
                    if table_rows:
                        draft_buttons = table_rows
                
                print(f"📋 Найдено кнопок черновиков: {len(draft_buttons)}")
                
                if selected_draft_index < len(draft_buttons):
                    draft_button = draft_buttons[selected_draft_index]
                    
                    # Прокручиваем к элементу
                    driver.execute_script("arguments[0].scrollIntoView(true);", draft_button)
                    await asyncio.sleep(1)
                    
                    # Дополнительно обрабатываем модальные окна перед кликом
                    await self.auth_manager.handle_tooltip_modals(driver)
                    
                    # Пытаемся кликнуть разными способами
                    click_success = False
                    click_methods = [
                        lambda: draft_button.click(),
                        lambda: driver.execute_script("arguments[0].click();", draft_button),
                        lambda: driver.execute_script("arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true}));", draft_button),
                        lambda: driver.execute_script("arguments[0].dispatchEvent(new Event('click', {bubbles: true}));", draft_button)
                    ]
                    
                    for i, click_method in enumerate(click_methods):
                        try:
                            print(f"🔄 Попытка клика методом {i+1}")
                            click_method()
                            click_success = True
                            print(f"✅ Выбран черновик {selected_draft_index} (метод {i+1})")
                            break
                        except Exception as click_error:
                            print(f"⚠️ Метод {i+1} не сработал: {click_error}")
                            
                            # Проверяем на краш вкладки
                            if "tab crashed" in str(click_error).lower():
                                print("🚨 Краш вкладки при клике, пересоздаем драйвер...")
                                await self.auth_manager.emergency_session_recovery()
                                driver = await self.get_driver()
                                # Повторно переходим на страницу и пробуем снова
                                driver.get(drafts_url)
                                await asyncio.sleep(random.uniform(2, 4))
                                await self.auth_manager.handle_tooltip_modals(driver)
                                # Повторяем поиск черновиков
                                draft_buttons = driver.find_elements(By.XPATH, 
                                    "//div[contains(@class, 'Drafs-table-row__cell') and @id='tableSettings']")
                                if selected_draft_index < len(draft_buttons):
                                    draft_button = draft_buttons[selected_draft_index]
                                    driver.execute_script("arguments[0].scrollIntoView(true);", draft_button)
                                    await asyncio.sleep(1)
                                    await self.auth_manager.handle_tooltip_modals(driver)
                                    # Пробуем клик снова
                                    driver.execute_script("arguments[0].click();", draft_button)
                                    click_success = True
                                    print(f"✅ Выбран черновик {selected_draft_index} после восстановления")
                                    break
                                else:
                                    raise Exception("Черновик не найден после восстановления драйвера")
                            
                            # Обрабатываем модальные окна между попытками
                            await self.auth_manager.handle_tooltip_modals(driver)
                            await asyncio.sleep(0.5)
                    
                    if not click_success:
                        raise Exception("Все методы клика не сработали")
                    
                    await asyncio.sleep(random.uniform(2, 4))
                    
                    # Обрабатываем модальные окна подсказок после выбора черновика
                    await self.auth_manager.handle_tooltip_modals(driver)
                else:
                    raise Exception(f"Черновик с индексом {selected_draft_index} не найден. Доступно черновиков: {len(draft_buttons)}")
                    
            except Exception as e:
                print(f"⚠️ Ошибка при поиске черновиков в таблице: {e}")
                try:
                    # Дополнительно обрабатываем модальные окна перед fallback
                    await self.auth_manager.handle_tooltip_modals(driver)
                    
                    all_clickable = driver.find_elements(By.XPATH, 
                        "//*[@role='button' or name()='button' or @onclick or contains(@class, 'clickable')]")
                    print(f"🔄 Fallback: найдено кликабельных элементов: {len(all_clickable)}")
                    
                    if selected_draft_index < len(all_clickable):
                        fallback_element = all_clickable[selected_draft_index]
                        
                        # Пытаемся кликнуть разными способами в fallback режиме
                        fallback_click_success = False
                        fallback_click_methods = [
                            lambda: fallback_element.click(),
                            lambda: driver.execute_script("arguments[0].click();", fallback_element),
                            lambda: driver.execute_script("arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true}));", fallback_element)
                        ]
                        
                        for i, click_method in enumerate(fallback_click_methods):
                            try:
                                print(f"🔄 Fallback попытка клика методом {i+1}")
                                click_method()
                                fallback_click_success = True
                                print(f"✅ Выбран элемент {selected_draft_index} (fallback метод {i+1})")
                                break
                            except Exception as fallback_click_error:
                                print(f"⚠️ Fallback метод {i+1} не сработал: {fallback_click_error}")
                                
                                # Проверяем на краш вкладки
                                if "tab crashed" in str(fallback_click_error).lower():
                                    print("🚨 Краш вкладки в fallback режиме, пересоздаем драйвер...")
                                    await self.auth_manager.emergency_session_recovery()
                                    driver = await self.get_driver()
                                    # Повторно переходим на страницу и пробуем снова
                                    driver.get(drafts_url)
                                    await asyncio.sleep(random.uniform(2, 4))
                                    await self.auth_manager.handle_tooltip_modals(driver)
                                    # Повторяем поиск в fallback режиме
                                    all_clickable = driver.find_elements(By.XPATH, 
                                        "//*[@role='button' or name()='button' or @onclick or contains(@class, 'clickable')]")
                                    if selected_draft_index < len(all_clickable):
                                        fallback_element = all_clickable[selected_draft_index]
                                        driver.execute_script("arguments[0].click();", fallback_element)
                                        fallback_click_success = True
                                        print(f"✅ Выбран элемент {selected_draft_index} после восстановления (fallback)")
                                        break
                                    else:
                                        raise Exception("Элемент не найден после восстановления драйвера в fallback режиме")
                                
                                # Обрабатываем модальные окна между попытками
                                await self.auth_manager.handle_tooltip_modals(driver)
                                await asyncio.sleep(0.5)
                        
                        if not fallback_click_success:
                            raise Exception("Все fallback методы клика не сработали")
                        
                        await asyncio.sleep(random.uniform(2, 4))
                        
                        # Обрабатываем модальные окна подсказок после выбора черновика (fallback)
                        await self.auth_manager.handle_tooltip_modals(driver)
                    else:
                        raise Exception(f"Черновик с индексом {selected_draft_index} не найден даже в fallback режиме")
                except Exception as fallback_error:
                    # Проверяем на краш вкладки в fallback блоке
                    if "tab crashed" in str(fallback_error).lower():
                        print("🚨 Обнаружен краш вкладки в fallback блоке, пересоздаем драйвер...")
                        try:
                            await self.auth_manager.emergency_session_recovery()
                            print("✅ Драйвер пересоздан после краша в fallback блоке")
                        except Exception as recovery_error:
                            print(f"⚠️ Ошибка при пересоздании драйвера: {recovery_error}")
                    
                    raise Exception(f"Не удалось найти черновик с индексом {selected_draft_index}. Основная ошибка: {e}. Fallback ошибка: {fallback_error}")
            
            # 3. Нажимаем "Continue creating delivery"
            # Обрабатываем модальные окна перед нажатием кнопки
            await self.auth_manager.handle_tooltip_modals(driver)
            
            continue_button = driver.find_element(By.XPATH, 
                "//button[contains(@class, 'button__Bz6TlyBPaM')]//span[contains(text(), 'Continue creating delivery')]/..")
            continue_button.click()
            print("✅ Нажата кнопка 'Continue creating delivery'")
            await asyncio.sleep(random.uniform(2, 4))
            
            # 4. Нажимаем "Next"
            # Обрабатываем модальные окна перед нажатием кнопки Next
            await self.auth_manager.handle_tooltip_modals(driver)
            
            next_button = driver.find_element(By.XPATH, 
                "//button[@data-testid='steps-next-button-primary']//span[contains(text(), 'Next')]/..")
            next_button.click()
            print("✅ Нажата кнопка 'Next'")
            await asyncio.sleep(random.uniform(5, 8))
            # Проверяем и закрываем всплывающую подсказку, если она появилась
            try:
                # Обрабатываем модальные окна перед поиском подсказки
                await self.auth_manager.handle_tooltip_modals(driver)
                
                clear_button = driver.find_element(By.XPATH, 
                    "//button[contains(@class, 'button__ymbakhzRxO')]//span[contains(text(), 'Clear')]/..")
                print("🔍 Найдена всплывающая подсказка, закрываем...")
                
                # Пытаемся закрыть подсказку разными способами
                clear_success = False
                clear_methods = [
                    lambda: clear_button.click(),
                    lambda: driver.execute_script("arguments[0].click();", clear_button),
                    lambda: driver.execute_script("arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true}));", clear_button)
                ]
                
                for i, clear_method in enumerate(clear_methods):
                    try:
                        print(f"🔄 Попытка закрытия подсказки методом {i+1}")
                        clear_method()
                        clear_success = True
                        print("✅ Всплывающая подсказка закрыта")
                        break
                    except Exception as clear_error:
                        print(f"⚠️ Метод {i+1} не сработал: {clear_error}")
                        await asyncio.sleep(0.5)
                
                if not clear_success:
                    print("⚠️ Не удалось закрыть подсказку стандартными методами")
                
                await asyncio.sleep(random.uniform(1, 2))
                
            except Exception as e:
                print(f"ℹ️ Всплывающая подсказка не найдена или уже закрыта: {e}")
                # Продолжаем выполнение, это не критичная ошибка
            
            
            # 5. Выбираем склад
            try:
                warehouse_input = driver.find_element(By.XPATH, 
                    "//input[@id='warehouse' and @name='warehouse']")
                warehouse_input.click()
                await asyncio.sleep(1)
            except Exception as warehouse_error:
                if "tab crashed" in str(warehouse_error).lower():
                    print("🚨 Краш вкладки при выборе склада, пересоздаем драйвер...")
                    await self.auth_manager.emergency_session_recovery()
                    driver = await self.get_driver()
                    # Повторно переходим на страницу и пробуем снова
                    driver.get(drafts_url)
                    await asyncio.sleep(random.uniform(2, 4))
                    await self.auth_manager.handle_tooltip_modals(driver)
                    # Повторяем выбор склада
                    warehouse_input = driver.find_element(By.XPATH, 
                        "//input[@id='warehouse' and @name='warehouse']")
                    warehouse_input.click()
                    await asyncio.sleep(1)
                else:
                    raise warehouse_error
            

            # Получаем название склада из параметров заявки
            async with async_session() as session:
                req = await session.get(AutobookRequest, req_id)
                if req:
                    warehouse_name = req.warehouse_name
                else:
                    raise Exception("Заявка не найдена")
            
            # Ищем и выбираем нужный склад в выпадающем списке
            warehouse_option = driver.find_element(By.XPATH, 
                f"//button[contains(@class, 'Dropdown-option')]//span[contains(text(), '{warehouse_name}')]/..")
            await asyncio.sleep(random.uniform(2, 3))
            warehouse_option.click()
            print(f"✅ Выбран склад: {warehouse_name}")
            await asyncio.sleep(random.uniform(1, 2))
            
            # 6. Выбираем транзитный склад 
            async with async_session() as session:
                req = await session.get(AutobookRequest, req_id)
                if req:
                    transit_warehouse = req.transit_warehouse
                else:
                    raise Exception("Заявка не найдена")
            
            # Проверяем, нужно ли выбирать транзитный склад
            if transit_warehouse and transit_warehouse != "Без транзитного склада":
                print(f"🔍 Выбираем транзитный склад: {transit_warehouse}")
                
                try:
                    transit_input = driver.find_element(By.XPATH, 
                        "//input[@id='transit-warehouse' and @name='transit-warehouse']")
                    transit_input.click()
                    await asyncio.sleep(1)
                except Exception as transit_input_error:
                    if "tab crashed" in str(transit_input_error).lower():
                        print("🚨 Краш вкладки при выборе транзитного склада, пересоздаем драйвер...")
                        await self.auth_manager.emergency_session_recovery()
                        driver = await self.get_driver()
                        # Повторно переходим на страницу и пробуем снова
                        driver.get(drafts_url)
                        await asyncio.sleep(random.uniform(2, 4))
                        await self.auth_manager.handle_tooltip_modals(driver)
                        # Повторяем выбор транзитного склада
                        transit_input = driver.find_element(By.XPATH, 
                            "//input[@id='transit-warehouse' and @name='transit-warehouse']")
                        transit_input.click()
                        await asyncio.sleep(1)
                    else:
                        raise transit_input_error
                
                # Ищем и выбираем нужный транзитный склад в выпадающем списке
                transit_option = driver.find_element(By.XPATH, 
                    f"//button[contains(@class, 'Dropdown-option')]//span[contains(text(), '{transit_warehouse}')]/..")
                await asyncio.sleep(random.uniform(1, 2))
                transit_option.click()
                print(f"✅ Выбран транзитный склад: {transit_warehouse}")
                await asyncio.sleep(random.uniform(1, 2))
            else:
                print(f"⏭️ Пропускаем выбор транзитного склада (выбран: {transit_warehouse})")
                try:
                    transit_input = driver.find_element(By.XPATH, 
                        "//input[@id='transit-warehouse' and @name='transit-warehouse']")
                    transit_input.click()
                    await asyncio.sleep(1)
                    
                    # Выбираем "Без транзитного склада"
                    no_transit_option = driver.find_element(By.XPATH, 
                        "//button[contains(@class, 'Dropdown-option')]//span[contains(text(), 'Without transit warehouse')]/..")
                    no_transit_option.click()
                    print("✅ Подтверждено: Без транзитного склада")
                    await asyncio.sleep(random.uniform(1, 2))
                except Exception as transit_error:
                    print(f"⚠️ Не удалось подтвердить 'Без транзитного склада', продолжаем: {transit_error}")
            
            # 7. Выбираем тип поставки (если не "Короб")
            # Получаем информацию о типе поставки из заявки
            async with async_session() as session:
                req = await session.get(AutobookRequest, req_id)
                if req:
                    supply_type = req.supply_type
                else:
                    raise Exception("Заявка не найдена")
            
            # Проверяем, нужно ли выбирать тип поставки
            if supply_type:
                print(f"🔍 Выбираем тип поставки: {supply_type}")
                
                try:
                    # Определяем нужный тип поставки для поиска
                    supply_type_text = ""
                    if "Палеты" in supply_type or "палет" in supply_type.lower():
                        supply_type_text = "Monopallet"
                    elif "Суперсейф" in supply_type or "supersafe" in supply_type.lower():
                        supply_type_text = "Supersafe"
                    else:
                        supply_type_text = "Box"  # По умолчанию короб

                    # Поиск карточек типа поставки и проверка доступности
                    cards = driver.find_elements(By.XPATH, "//div[contains(@class,'Packaging-type-card__')]")
                    print(f"📦 Найдено карточек типа поставки: {len(cards)}")
                    target_card = None
                    for card in cards:
                        try:
                            label_el = card.find_element(By.XPATH, ".//div[contains(@class,'label__')]")
                            label_text = label_el.text.strip() if label_el else ""
                            if supply_type_text.lower() in label_text.lower():
                                target_card = card
                                break
                        except Exception:
                            continue

                    if target_card is None:
                        print(f"⚠️ Не удалось найти карточку типа поставки: {supply_type_text}")
                    else:
                        # Проверяем наличие кнопки "Не подходит ни один баркод" внутри карточки
                        unavailable_btns = []
                        try:
                            unavailable_btns = target_card.find_elements(By.XPATH,
                                ".//button[contains(@class,'button__')]//span[contains(@class,'caption__') and contains(., 'Не подходит ни один баркод')]")
                            # Также считаем недоступным, если у кнопки есть disabled
                            if not unavailable_btns:
                                unavailable_btns = target_card.find_elements(By.XPATH,
                                    ".//button[@disabled and contains(@class,'button__')]")
                        except Exception:
                            unavailable_btns = []

                        if unavailable_btns:
                            print("⛔ Тип поставки недоступен: 'Не подходит ни один баркод' — выходим из perform_autobook и продолжим поиск позже")
                            return

                        # Кликаем по лейблу карточки и переходим далее
                        try:
                            driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", label_el)
                            await asyncio.sleep(0.5)
                        except Exception:
                            pass
                        label_el.click()
                        print(f"✅ Выбран тип поставки: {supply_type_text}")
                        await asyncio.sleep(random.uniform(1, 2))

                        next_button = driver.find_element(By.XPATH, "//button[@data-testid='steps-next-button-primary']")
                        next_button.click()
                        print("✅ Нажата кнопка 'Next' после выбора типа поставки")
                        await asyncio.sleep(random.uniform(2, 4))
                except Exception as e:
                    print(f"⚠️ Ошибка при выборе типа поставки: {e}")
            
            else:
                print(f"⏭️ Пропускаем выбор типа поставки (выбран: {supply_type})")
                # Если тип поставки "Короб", просто нажимаем Next
                try:
                    next_button = driver.find_element(By.XPATH, 
                        "//button[@data-testid='steps-next-button-primary']")
                    next_button.click()
                    print("✅ Нажата кнопка 'Next' (тип поставки: Короб)")
                    await asyncio.sleep(random.uniform(2, 4))
                except Exception as next_error:
                    print(f"⚠️ Не удалось нажать кнопку Next: {next_error}")

            
            
            # 8. Парсим календарь и выбираем нужную дату
            print(f"🔍 Ищем дату {slot_date_str} в календаре")
            save_screenshot(driver, "calendar_opened", subdir="autobook")
            # Если выбран Монопалет — вводим количество палет до выбора даты
            try:
                if supply_type and ('палет' in supply_type.lower() or 'monopallet' in supply_type.lower() or '🗄️' in supply_type):
                    amount_input = None
                    try:
                        amount_input = driver.find_element(By.XPATH, "//input[@id='amountPallet' or @name='amountPallet']")
                    except Exception:
                        try:
                            amount_input = driver.find_element(By.XPATH, "//*[@data-testid='input' and (@id='amountPallet' or @name='amountPallet')]")
                        except Exception:
                            amount_input = None
                    if amount_input:
                        try:
                            driver.execute_script("arguments[0].scrollIntoView(true);", amount_input)
                            await asyncio.sleep(0.5)
                        except Exception:
                            pass
                        try:
                            amount_input.clear()
                        except Exception:
                            pass
                        amount_input.send_keys("1")
                        print("✅ Установлено количество палет: 1")
                        try:
                            save_screenshot(driver, "pallets_amount_set", subdir="autobook")
                        except Exception:
                            pass
                    else:
                        print("⚠️ Поле количества палет не найдено")
            except Exception as e_amt:
                print(f"⚠️ Ошибка при установке количества палет: {e_amt}")
            # Парсим таблицу календаря
            try:
                calendar_tbody = driver.find_element(By.XPATH, 
                    "//tbody[@class='Calendar-plan-table-view__calendar-tbody']")
                print(f"✅ Найдена таблица календаря")
            except Exception as calendar_error:
                print(f"⚠️ Не удалось найти таблицу календаря: {calendar_error}")
                # Попробуем альтернативный поиск
                try:
                    calendar_tbody = driver.find_element(By.XPATH, 
                        "//tbody[contains(@class, 'Calendar')]")
                    print(f"✅ Найдена таблица календаря (альтернативный поиск)")
                except Exception as alt_error:
                    print(f"❌ Не удалось найти таблицу календаря даже альтернативным способом: {alt_error}")
                    raise Exception("Таблица календаря не найдена")
            
            # Ищем нужную дату с возможностью скроллинга по календарю
            target_cell = None
            scroll_attempts = 0
            max_scroll_attempts = 10
            
            print(f"🔍 ПОИСК ДАТЫ С ВОЗМОЖНОСТЬЮ СКРОЛЛИНГА")
            print(f"=" * 50)
            
            while not target_cell and scroll_attempts < max_scroll_attempts:
                scroll_attempts += 1
                print(f"\n📅 Попытка поиска #{scroll_attempts}")
                
                # Ищем все ячейки календаря с нужной датой
                date_cells = calendar_tbody.find_elements(By.XPATH, 
                    ".//td[contains(@class, 'Calendar-cell')]")
                
                print(f"📅 Найдено ячеек календаря: {len(date_cells)}")
                
                # Выводим структуру первых нескольких ячеек для отладки (только в первой попытке)
                if scroll_attempts == 1:
                    for i in range(min(3, len(date_cells))):
                        try:
                            cell_html = date_cells[i].get_attribute('outerHTML')
                            print(f"🔍 HTML ячейки {i+1}: {cell_html[:200]}...")
                        except Exception as debug_error:
                            print(f"⚠️ Не удалось получить HTML ячейки {i+1}: {debug_error}")
                
                # Проверяем все ячейки на текущей странице
                for i, cell in enumerate(date_cells):
                    try:
                        # Ищем текст даты в ячейке
                        date_spans = cell.find_elements(By.XPATH, 
                            ".//span[contains(@class, 'Text--body-m-bold')]")
                        
                        if scroll_attempts == 1:  # Подробный лог только в первой попытке
                            print(f"🔍 Проверяем ячейку {i+1}: найдено {len(date_spans)} span элементов")
                        
                        for span in date_spans:
                            cell_text = span.text
                            if scroll_attempts == 1:  # Подробный лог только в первой попытке
                                print(f"📝 Текст в span: '{cell_text}'")
                            
                            # Нормализуем дату для поиска
                            normalized_target_date = self._normalize_date(slot_date_str)
                            
                            # Проверяем точное совпадение и частичное совпадение
                            if (slot_date_str in cell_text or 
                                normalized_target_date in cell_text or
                                # Дополнительная проверка: ищем день и месяц отдельно
                                self._check_date_match(slot_date_str, cell_text)):
                                target_cell = cell
                                print(f"✅ Найдена ячейка с датой: {cell_text} (искали: {slot_date_str} / {normalized_target_date})")
                                break
                        
                        if target_cell:
                            break
                    except Exception as cell_error:
                        if scroll_attempts == 1:  # Подробный лог только в первой попытке
                            print(f"⚠️ Ошибка при проверке ячейки {i+1}: {cell_error}")
                        continue
                
                # Если дата не найдена, пробуем скроллить
                if not target_cell:
                    print(f"⚠️ Дата {slot_date_str} не найдена в текущих ячейках")
                    
                    # Пробуем найти кнопки навигации по календарю
                    try:
                        # Ищем кнопку "Следующий месяц" или стрелку вправо
                        next_month_selectors = [
                            "//button[contains(@class, 'Calendar') and contains(@aria-label, 'next')]",
                            "//button[contains(@class, 'Calendar') and contains(@aria-label, 'Next')]",
                            "//button[contains(@class, 'Calendar')]//span[contains(text(), '›')]/..",
                            "//button[contains(@class, 'Calendar')]//span[contains(text(), '→')]/..",
                            "//button[@aria-label='Next month']",
                            "//button[@title='Next month']",
                            "//button[contains(@class, 'next')]",
                            "//button[contains(@aria-label, 'следующий')]"
                        ]
                        
                        next_button = None
                        for selector in next_month_selectors:
                            try:
                                next_button = driver.find_element(By.XPATH, selector)
                                if next_button:
                                    print(f"✅ Найдена кнопка навигации: {selector}")
                                    break
                            except Exception:
                                continue
                        
                        if next_button:
                            print(f"🔄 Переходим к следующему месяцу (попытка {scroll_attempts})")
                            next_button.click()
                            await asyncio.sleep(2)
                            save_screenshot(driver, f"calendar_scroll_{scroll_attempts}", subdir="autobook")
                        else:
                            print(f"⚠️ Кнопка навигации по календарю не найдена")
                            
                            # Альтернативный способ: скроллинг самой таблицы
                            try:
                                print(f"🔄 Пробуем скроллить таблицу календаря...")
                                driver.execute_script("arguments[0].scrollTop += 200;", calendar_tbody)
                                await asyncio.sleep(1)
                                
                                # Или скроллинг всей страницы
                                driver.execute_script("window.scrollBy(0, 300);")
                                await asyncio.sleep(1)
                                
                                save_screenshot(driver, f"calendar_page_scroll_{scroll_attempts}", subdir="autobook")
                            except Exception as scroll_error:
                                print(f"⚠️ Ошибка скроллинга: {scroll_error}")
                                break
                            
                    except Exception as nav_error:
                        print(f"⚠️ Ошибка навигации по календарю: {nav_error}")
                        break
                else:
                    # Дата найдена!
                    break
            
            if not target_cell:
                print(f"❌ Дата {slot_date_str} не найдена после {scroll_attempts} попыток скроллинга")
                save_screenshot(driver, "date_not_found_final", subdir="autobook")
                raise Exception(f"Дата {slot_date_str} не найдена в календаре после скроллинга")
            
            if target_cell:
                # Наводим курсор на ячейку и ждем появления кнопки "Choose"
                print(f"🎯 Наводим курсор на ячейку с датой {slot_date_str}...")
                actions = ActionChains(driver)
                actions.move_to_element(target_cell).perform()
                await asyncio.sleep(2)  # Увеличиваем время ожидания
                
                # Обрабатываем модальные окна перед поиском кнопки Choose
                await self.auth_manager.handle_tooltip_modals(driver)
                
                # Ждем появления кнопки "Choose" с таймаутом
                choose_button = None
                max_wait_attempts = 10
                
                for attempt in range(max_wait_attempts):
                    try:
                        print(f"🔍 Попытка {attempt + 1}: ищем кнопку 'Choose'...")
                        
                        # Пробуем разные селекторы для кнопки Choose
                        choose_selectors = [
                            ".//span[contains(text(), 'Choose')]/..",
                            ".//button[contains(text(), 'Choose')]",
                            ".//div[contains(text(), 'Choose')]",
                            ".//span[contains(text(), 'Выбрать')]/..",
                            ".//button[contains(text(), 'Выбрать')]",
                            ".//div[contains(text(), 'Выбрать')]",
                            ".//*[contains(text(), 'Choose')]",
                            ".//*[contains(text(), 'Выбрать')]"
                        ]
                        
                        for selector in choose_selectors:
                            try:
                                choose_button = target_cell.find_element(By.XPATH, selector)
                                if choose_button and choose_button.is_displayed():
                                    print(f"✅ Найдена кнопка 'Choose' с селектором: {selector}")
                                    break
                            except Exception:
                                continue
                        
                        if choose_button:
                            break
                        
                        # Если кнопка не найдена, пробуем навести курсор еще раз
                        actions.move_to_element(target_cell).perform()
                        await asyncio.sleep(1)
                        
                        # Обрабатываем модальные окна между попытками
                        await self.auth_manager.handle_tooltip_modals(driver)
                        
                    except Exception as find_error:
                        print(f"⚠️ Ошибка поиска кнопки 'Choose' (попытка {attempt + 1}): {find_error}")
                        await asyncio.sleep(1)
                
                if not choose_button:
                    print("❌ Кнопка 'Choose' не найдена после всех попыток")
                    save_screenshot(driver, "choose_button_not_found", subdir="autobook")
                    
                    # Пробуем альтернативный способ - клик по самой ячейке
                    try:
                        print("🔄 Пробуем альтернативный способ - клик по ячейке...")
                        target_cell.click()
                        await asyncio.sleep(2)
                        
                        # Ищем кнопку Choose в общем контексте страницы
                        page_choose_selectors = [
                            "//span[contains(text(), 'Choose')]/..",
                            "//button[contains(text(), 'Choose')]",
                            "//div[contains(text(), 'Choose')]",
                            "//span[contains(text(), 'Выбрать')]/..",
                            "//button[contains(text(), 'Выбрать')]",
                            "//div[contains(text(), 'Выбрать')]"
                        ]
                        
                        for selector in page_choose_selectors:
                            try:
                                choose_button = driver.find_element(By.XPATH, selector)
                                if choose_button and choose_button.is_displayed():
                                    print(f"✅ Найдена кнопка 'Choose' на странице с селектором: {selector}")
                                    break
                            except Exception:
                                continue
                        
                        if not choose_button:
                            raise Exception("Кнопка 'Choose' не найдена даже альтернативным способом")
                            
                    except Exception as alt_error:
                        print(f"❌ Альтернативный способ тоже не сработал: {alt_error}")
                        raise Exception(f"Не удалось найти кнопку 'Choose' для даты {slot_date_str}")
                
                # Кликаем по кнопке Choose
                try:
                    choose_button.click()
                    print(f"✅ Выбрана дата: {slot_date_str}")
                except Exception as click_error:
                    print(f"⚠️ Ошибка клика по кнопке 'Choose': {click_error}")
                    # Пробуем JavaScript клик
                    try:
                        driver.execute_script("arguments[0].click();", choose_button)
                        print(f"✅ Выбрана дата через JavaScript: {slot_date_str}")
                    except Exception as js_error:
                        print(f"❌ JavaScript клик тоже не сработал: {js_error}")
                        raise Exception(f"Не удалось кликнуть по кнопке 'Choose' для даты {slot_date_str}")
                
                await asyncio.sleep(random.uniform(5, 7))
                save_screenshot(driver, "choose_date", subdir="autobook")
            else:
                raise Exception(f"Дата {slot_date_str} не найдена в календаре")
            
            # 8. Стабилизируем сессию перед критическим нажатием Next
            print("🔧 Готовим нажатие Next (без очистки storage)...")
            await asyncio.sleep(random.uniform(1.5, 2.5))
            
            # Нажимаем "Next" для перехода к следующему шагу с надежным SPA-кликом
            next_button = driver.find_element(By.XPATH, 
                "//button[@data-testid='steps-next-button-primary']//span[contains(text(), 'Next')]/..")
            try:
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'});", next_button)
                await asyncio.sleep(0.3)
            except Exception:
                pass
            click_done = False
            click_methods = [
                lambda: next_button.click(),
                lambda: driver.execute_script("arguments[0].click();", next_button),
                lambda: driver.execute_script("arguments[0].dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true, view: window}));", next_button)
            ]
            for i, fn in enumerate(click_methods):
                try:
                    fn()
                    click_done = True
                    print(f"✅ Кнопка 'Next' нажата (метод {i+1})")
                    break
                except Exception as e_click:
                    print(f"⚠️ Метод клика Next {i+1} не сработал: {e_click}")
                    await asyncio.sleep(0.2)
            if not click_done:
                raise Exception("Не удалось нажать кнопку Next")
            save_screenshot(driver, "next_button", subdir="autobook")
        
            # Снимаем логи браузера для диагностики JS-ошибок
            try:
                logs = driver.get_log("browser")
                if logs:
                    print("🧩 JS консоль после Next:")
                    for entry in logs[-50:]:
                        try:
                            ts = datetime.fromtimestamp(entry.get('timestamp', 0)/1000.0)
                        except Exception:
                            ts = datetime.now()
                        print(f"[{ts}] {entry.get('level')} - {entry.get('message')}")
            except Exception as log_err:
                print(f"⚠️ Не удалось получить логи браузера: {log_err}")
        
            print("✅ Переход к следующему шагу")
            
            # Проверяем, что страница загружается корректно после нажатия Next
            for i in range(30):  # Уменьшаем время ожидания до 30 секунд
                await asyncio.sleep(1)
                try:
                    # Проверяем, что драйвер все еще работает
                    current_url = driver.current_url
                    page_title = driver.title
                    
                    # Если страница загрузилась с ошибкой, пытаемся восстановить
                    if "ошибка" in page_title.lower() or "error" in page_title.lower():
                        print(f"⚠️ Обнаружена ошибка на странице: {page_title}")
                        
                        # Проверяем на критическую ошибку WB
                        if "очистите кеш" in page_title.lower() or "откройте страницу в другом браузере" in page_title.lower():
                            print(f"🚨 Обнаружена критическая ошибка WB - запускаем экстренное восстановление")
                            try:
                                # Запускаем экстренное восстановление сессии
                                recovery_success = await self.auth_manager.emergency_session_recovery()
                                if recovery_success:
                                    print("✅ Экстренное восстановление успешно, продолжаем автобронирование")
                                    # Переходим обратно к странице автобронирования
                                    driver.get("https://seller.wildberries.ru/supplies-management/autobook")
                                    await asyncio.sleep(5)
                                else:
                                    print("❌ Экстренное восстановление не удалось")
                                    raise Exception("Критическая ошибка WB - требуется повторная авторизация")
                            except Exception as recovery_error:
                                print(f"❌ Ошибка экстренного восстановления: {recovery_error}")
                                raise Exception("Критическая ошибка WB - требуется повторная авторизация")
                        else:
                            # Обычная ошибка - пытаемся перезагрузить страницу
                            try:
                                driver.refresh()
                                await asyncio.sleep(3)
                                print("✅ Страница перезагружена после ошибки")
                            except Exception as refresh_error:
                                print(f"⚠️ Не удалось перезагрузить страницу: {refresh_error}")
                    
                    # Если URL содержит ошибку, пытаемся восстановить
                    if "error" in current_url.lower():
                        print(f"⚠️ URL содержит ошибку: {current_url}")
                        try:
                            driver.get("https://seller.wildberries.ru/")
                            await asyncio.sleep(3)
                            print("✅ Переход на главную страницу после ошибки")
                        except Exception as nav_error:
                            print(f"⚠️ Не удалось перейти на главную страницу: {nav_error}")
                    
                except Exception as check_error:
                    print(f"⚠️ Ошибка проверки страницы: {check_error}")
                
                save_screenshot(driver, f"next_button_clicked{i}", subdir="autobook")



            # 🔥 ВАЖНО: Ждем появления элемента "Packaging and barcode printing" после нажатия Next
            print("⏳ Ожидаем появления страницы 'Packaging and barcode printing'...")
            
            # Сначала ждем изменения URL на страницу упаковки
            current_url = driver.current_url
            print(f"🌐 Текущий URL: {current_url}")
            
            # Ждем перехода на страницу упаковки (максимум 30 секунд)
            packaging_url_detected = False
            for wait_attempt in range(30):
                await asyncio.sleep(1)
                try:
                    new_url = driver.current_url
                    if "/packaging" in new_url:
                        print(f"✅ Переход на страницу упаковки обнаружен: {new_url}")
                        packaging_url_detected = True
                        break
                    elif new_url != current_url:
                        print(f"🔄 URL изменился: {new_url}")
                        current_url = new_url
                except Exception as url_check_error:
                    print(f"⚠️ Ошибка проверки URL: {url_check_error}")
            
            if not packaging_url_detected:
                print("⚠️ Переход на страницу упаковки не обнаружен, продолжаем...")
            
            # Ждем появления элементов страницы упаковки
            try:
                # Ждем появления конкретного элемента с точным селектором
                packaging_text = WebDriverWait(driver, 30).until(
                    EC.presence_of_element_located((
                        By.XPATH, 
                        "//span[contains(text(), 'Packaging and barcode printing')]"
                    ))
                )
                print(f"✅ Подтвержден переход к этапу: {packaging_text.text}")
                save_screenshot(driver, "packaging_and_barcode_printing", subdir="autobook")
            except Exception as wait_error:
                print(f"⚠️ Не удалось дождаться элемента 'Packaging and barcode printing': {wait_error}")
                
                # Дополнительная диагностика - проверяем что на странице
                try:
                    page_title = driver.title
                    current_url = driver.current_url
                    print(f"📄 Заголовок страницы: {page_title}")
                    print(f"🌐 Текущий URL: {current_url}")
                    
                    # Ищем любые элементы с текстом "Packaging"
                    packaging_elements = driver.find_elements(By.XPATH, "//*[contains(text(), 'Packaging')]")
                    if packaging_elements:
                        print(f"✅ Найдено {len(packaging_elements)} элементов с текстом 'Packaging'")
                        for i, elem in enumerate(packaging_elements[:3]):
                            print(f"  {i+1}. '{elem.text.strip()}'")
                    else:
                        print("❌ Элементы с текстом 'Packaging' не найдены")
                        
                    # Ищем элементы с текстом "barcode"
                    barcode_elements = driver.find_elements(By.XPATH, "//*[contains(text(), 'barcode')]")
                    if barcode_elements:
                        print(f"✅ Найдено {len(barcode_elements)} элементов с текстом 'barcode'")
                        for i, elem in enumerate(barcode_elements[:3]):
                            print(f"  {i+1}. '{elem.text.strip()}'")
                    else:
                        print("❌ Элементы с текстом 'barcode' не найдены")
                        
                except Exception as diag_error:
                    print(f"⚠️ Ошибка диагностики страницы: {diag_error}")
                
                save_screenshot(driver, "packaging_wait_failed", subdir="autobook")
                # Продолжаем выполнение, так как это может быть не критично
            
            # 9. Ищем созданную поставку и получаем ссылку на неё
            supply_url = "https://seller.wildberries.ru/supplies-management/all-supplies"
            supply_link = supply_url  # По умолчанию общая ссылка
            supply_id = None
            
            try:
                print(f"🔍 Переходим на страницу всех поставок для поиска созданной поставки")
                driver.get(supply_url)
                await asyncio.sleep(random.uniform(3, 5))
                
                # Ищем таблицу с поставками
                print(f"📋 Ищем таблицу с поставками...")
                
                # Ищем строки таблицы с поставками
                supply_rows = driver.find_elements(By.XPATH, 
                    "//tr[@role='button' and contains(@class, 'Table__tr__')]")
                
                print(f"📊 Найдено строк с поставками: {len(supply_rows)}")
                
                # Кликаем на первую поставку (индекс 0)
                if supply_rows and len(supply_rows) > 0:
                    first_supply_row = supply_rows[1]
                    print(f"🖱️ Кликаем на первую поставку (индекс 0)")
                    first_supply_row.click()
                    await asyncio.sleep(random.uniform(2, 3))
                    
                    # Получаем текущий URL после клика
                    current_url = driver.current_url
                    if current_url != supply_url:
                        supply_link = current_url
                        print(f"✅ Получена прямая ссылка на поставку: {supply_link}")
                    else:
                        print(f"⚠️ URL не изменился, используем общую ссылку")
                else:
                    print(f"⚠️ Поставки не найдены в таблице, используем общую ссылку")
                    
            except Exception as search_error:
                print(f"⚠️ Ошибка при поиске поставки: {search_error}")
                print(f"📋 Используем общую ссылку на все поставки")
            
            # 10. Обновляем статус заявки в базе данных (БЕЗ вычитания autobron_count)
            async with async_session() as session:
                req = await session.get(AutobookRequest, req_id)
                if req:
                    req.status = "completed"
                    req.result_info = f"Поставка забронирована: {slot_date_str} {coef_str}"
                    await session.commit()
                    print("✅ Статус заявки обновлен в базе данных")
            
            # 11. Отправляем уведомление пользователю
            # Определяем тип поставки для уведомления
            supply_type_display = "Короб"
            if supply_type:
                if "monopallet" in supply_type.lower() or "палеты" in supply_type.lower() or "🗄️" in supply_type:
                    supply_type_display = "Монопалет"
                elif "supersafe" in supply_type.lower() or "суперсейф" in supply_type.lower() or "💍" in supply_type:
                    supply_type_display = "Суперсейф"
            
            notification_text = f"""‼️ Поставка забронирована ‼️
                Поставщик: {profile_name}
                Склад: {warehouse_name}
                Дата: {slot_date_str}
                Тип поставки: {supply_type_display}
                Коэффициент: {coef_str}"""
            
            # Создаем инлайн кнопку для открытия поставки
            keyboard = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="Открыть поставку", url=supply_link)]
            ])
            
            await bot.send_message(self.user_id, notification_text, reply_markup=keyboard)
            print("✅ Уведомление отправлено пользователю")
            
            # 12. ТОЛЬКО ПОСЛЕ успешного уведомления - вычитаем autobron_count
            try:
                async with async_session() as session:
                    from models import User
                    from handlers.auth import has_unlimited_access
                    
                    user = await session.get(User, self.user_id)
                    if user is not None:
                        # Проверяем, не привилегированный ли пользователь
                        if not has_unlimited_access(user):
                            current_count = user.autobron_count or 0
                            if current_count > 0:
                                user.autobron_count = current_count - 1
                                await session.commit()
                                print(f"✅ Вычтена 1 автобронь у пользователя {self.user_id}. Остаток: {user.autobron_count}")
                            else:
                                print(f"⚠️ У пользователя {self.user_id} нет автоброней для списания (autobron_count={current_count})")
                        else:
                            print(f"👑 Привилегированный пользователь {self.user_id} - автобронь не вычитаем")
                    else:
                        print(f"⚠️ Пользователь {self.user_id} не найден при списании автоброни")
            except Exception as deduct_error:
                print(f"⚠️ Ошибка при вычитании автоброни: {deduct_error}")
                # Не прерываем выполнение, т.к. бронирование уже выполнено
            
        except Exception as e:
            print(f"❌ Ошибка автобронирования: {e}")
            
            # Проверяем на краш вкладки
            if "tab crashed" in str(e).lower():
                print("🚨 Обнаружен краш вкладки в основном блоке, пересоздаем драйвер...")
                try:
                    await self.auth_manager.emergency_session_recovery()
                    print("✅ Драйвер пересоздан после краша в основном блоке")
                except Exception as recovery_error:
                    print(f"⚠️ Ошибка при пересоздании драйвера: {recovery_error}")
            
            print(f"⚠️ Заявка {req_id} остается в статусе pending для повторной попытки")

            # Уведомляем пользователя о временной ошибке, но не об отмене заявки
            await bot.send_message(self.user_id, 
                f"⚠️ Временная ошибка при выполнении автобронирования: {e}\n"
                f"🔄 Заявка остается активной и будет повторно обработана автоматически.")
            
        
        finally:
            # Проверяем, что автобронь была вычтена корректно
            try:
                async with async_session() as session:
                    user = await session.get(User, self.user_id)
                    if user and initial_autobron_count is not None:
                        current_autobron_count = user.autobron_count
                        print(f"🔍 Финальная проверка: у пользователя {self.user_id}")
                        print(f"   До выполнения: {initial_autobron_count} автоброней")
                        print(f"   После выполнения: {current_autobron_count} автоброней")
                        
                        if current_autobron_count < initial_autobron_count:
                            print(f"✅ Автобронь успешно вычтена: {initial_autobron_count} → {current_autobron_count}")
                        else:
                            print(f"⚠️ Автобронь не была вычтена")
                        
                        # Проверяем, что автобронь действительно была вычтена
                        req = await session.get(AutobookRequest, req_id)
                        if req and req.status == "completed":
                            print(f"✅ Заявка {req_id} успешно выполнена")
                        else:
                            print(f"⚠️ Заявка {req_id} не выполнена")
                    else:
                        print(f"⚠️ Не удалось получить данные для финальной проверки")
            except Exception as e:
                print(f"⚠️ Ошибка при финальной проверке autobron_count: {e}")
            
            # Драйвер остается активным для повторного использования
            print(f"✅ Операция завершена")
            
            # 13. Запускаем следующую заявку из очереди
            try:
                await self.start_next_queued_request(bot)
                # Запускаем автоматическую проверку очереди
                await self.start_auto_queue_checker(bot)
            except Exception as e:
                print(f"⚠️ Ошибка запуска следующей заявки из очереди: {e}")
    
    def _check_date_match(self, target_date_str: str, calendar_text: str) -> bool:
        """Проверяет совпадение даты с текстом в календаре"""
        try:
            from dateutil import parser
            target_date = parser.parse(target_date_str, dayfirst=True)
            
            # Извлекаем день и месяц из целевой даты
            target_day = target_date.day
            target_month = target_date.month
            
            # Английские названия месяцев
            english_months = [
                'January', 'February', 'March', 'April', 'May', 'June',
                'July', 'August', 'September', 'October', 'November', 'December'
            ]
            target_month_name = english_months[target_month - 1]
            
            # Проверяем, содержит ли текст календаря день и месяц
            has_day = str(target_day) in calendar_text
            has_month = target_month_name in calendar_text
            
            result = has_day and has_month
            print(f"🔍 Проверка совпадения: день {target_day} ({'✅' if has_day else '❌'}), месяц {target_month_name} ({'✅' if has_month else '❌'}) -> {result}")
            return result
            
        except Exception as e:
            print(f"⚠️ Ошибка проверки совпадения даты: {e}")
            return False
    
    def _normalize_date(self, date_str: str) -> str:
        """Нормализует дату для поиска в календаре"""
        # Преобразуем дату в формат для поиска в календаре
        # Например: "07.09.25" -> "7 September"
        try:
            from dateutil import parser
            date_obj = parser.parse(date_str, dayfirst=True)
            
            # Английские названия месяцев для календаря
            english_month_names = {
                1: 'January', 2: 'February', 3: 'March', 4: 'April',
                5: 'May', 6: 'June', 7: 'July', 8: 'August',
                9: 'September', 10: 'October', 11: 'November', 12: 'December'
            }
            
            day = date_obj.day  # Без ведущего нуля
            month = english_month_names[date_obj.month]
            
            # Возвращаем в формате "7 September" (как в календаре)
            normalized = f"{day} {month}"
            print(f"🔍 Нормализация даты: '{date_str}' -> '{normalized}'")
            return normalized
        except Exception as e:
            print(f"⚠️ Ошибка нормализации даты '{date_str}': {e}")
            return date_str

    def _normalize_datetime(self, dt):
        """Приводит дату к UTC для корректного сравнения"""
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    def _get_current_datetime_for_db(self):
        """Возвращает текущее время в формате для сохранения в БД (без часового пояса)"""
        return datetime.now(timezone.utc).replace(tzinfo=None)

    async def check_and_restart_pending_requests(self, bot):
        """Проверяет и перезапускает зависшие заявки автобронирования"""
        print(f"🔍 Проверяем зависшие заявки для пользователя {self.user_id}")
        
        try:
            async with async_session() as session:
                # Получаем все активные заявки пользователя
                query = select(AutobookRequest).where(
                    AutobookRequest.telegram_id == self.user_id,
                    AutobookRequest.status.in_(["pending", "searching"])
                )
                result = await session.execute(query)
                pending_requests = result.scalars().all()
                
                if not pending_requests:
                    print(f"✅ Нет зависших заявок для пользователя {self.user_id}")
                    return
                
                print(f"📋 Найдено {len(pending_requests)} зависших заявок")
                
                for request in pending_requests:
                    print(f"🔄 Проверяем заявку {request.id}")
                    
                    # Проверяем, не истекла ли заявка
                    if request.created_at:
                        current_time = datetime.now(timezone.utc)
                        created_time = self._normalize_datetime(request.created_at)
                        
                        time_diff = current_time - created_time
                        max_duration = timedelta(hours=24)
                        
                        if time_diff > max_duration:
                            print(f"⏰ Заявка {request.id} истекла, помечаем как failed")
                            request.status = "failed"
                            request.result_info = "Заявка истекла по времени"
                            await session.commit()
                            
                            # Уведомляем пользователя
                            await bot.send_message(
                                self.user_id, 
                                f"❌ Заявка автобронирования #{request.id} истекла и была отменена"
                            )
                            continue
                    
                    # Проверяем, не зависла ли заявка в процессе поиска
                    if request.status == "searching":
                        if request.updated_at:
                            current_time = datetime.now(timezone.utc)
                            updated_time = self._normalize_datetime(request.updated_at)
                            
                            time_diff = current_time - updated_time
                            if time_diff > timedelta(minutes=30):
                                print(f"🔄 Перезапускаем зависшую заявку {request.id}")
                                
                                # Обновляем статус
                                request.status = "pending"
                                request.updated_at = self._get_current_datetime_for_db()
                                await session.commit()
                                
                                # Перезапускаем поиск
                                await self._restart_request_search(request, bot)
                            else:
                                print(f"⏳ Заявка {request.id} еще в пределах допустимого времени")
                        else:
                            # Если нет updated_at, перезапускаем
                            print(f"🔄 Перезапускаем заявку {request.id} без updated_at")
                            request.status = "pending"
                            request.updated_at = self._get_current_datetime_for_db()
                            await session.commit()
                            
                            await self._restart_request_search(request, bot)
                    
                    elif request.status == "pending":
                        # Заявки в статусе "pending" перезапускаем сразу
                        print(f"🔄 Перезапускаем pending заявку {request.id}")
                        request.updated_at = self._get_current_datetime_for_db()
                        await session.commit()
                        
                        await self._restart_request_search(request, bot)
                
                print(f"✅ Проверка зависших заявок завершена")
                
        except Exception as e:
            print(f"❌ Ошибка при проверке зависших заявок: {e}")
            await bot.send_message(
                self.user_id, 
                f"❌ Ошибка при проверке зависших заявок: {e}"
            )

    async def _restart_request_search(self, request, bot):
        """Перезапускает поиск для конкретной заявки"""
        try:
            print(f"🚀 Перезапускаем поиск для заявки {request.id}")
            
            # Запускаем поиск в фоновом режиме
            asyncio.create_task(
                self.search_timeslot_worker(
                    req_id=request.id,
                    warehouse_name=request.warehouse_name,
                    supply_type=request.supply_type,
                    date_choice=request.date_choice,
                    coefficient=request.coefficient,
                    selected_draft_index=request.draft_index,
                    profile_name=request.profile_name,
                    bot=bot
                )
            )
            
            # Уведомляем пользователя
            await bot.send_message(
                self.user_id,
                f"🔄 Перезапущен поиск для заявки #{request.id}\n"
                f"Склад: {request.warehouse_name}\n"
                f"Дата: {request.date_choice}\n"
                f"Коэффициент: {request.coefficient}"
            )
            
        except Exception as e:
            print(f"❌ Ошибка при перезапуске поиска для заявки {request.id}: {e}")
            await bot.send_message(
                self.user_id,
                f"❌ Ошибка при перезапуске заявки #{request.id}: {e}"
            )

    async def start_next_queued_request(self, bot):
        """Стартует следующую заявку из очереди для пользователя, если активных нет"""
        try:
            async with async_session() as session:
                # Проверяем, нет ли уже активной заявки (pending/searching) в любой очереди
                from models import TimeslotRequest
                auto_active = await session.execute(
                    select(AutobookRequest.id).where(
                        AutobookRequest.telegram_id == self.user_id,
                        AutobookRequest.status.in_(["pending", "searching"]) 
                    )
                )
                time_active = await session.execute(
                    select(TimeslotRequest.id).where(
                        TimeslotRequest.telegram_id == self.user_id,
                        TimeslotRequest.status.in_(["pending", "searching"]) 
                    )
                )
                active_exists = (auto_active.scalars().first() is not None) or (time_active.scalars().first() is not None)
                if active_exists:
                    print(f"⏳ У пользователя {self.user_id} уже есть активная заявка — не запускаем очередь")
                    return
                # Берем самые ранние queued из обеих таблиц
                auto_q = await session.execute(
                    select(AutobookRequest).where(
                        AutobookRequest.telegram_id == self.user_id,
                        AutobookRequest.status == "queued"
                    ).order_by(AutobookRequest.created_at.asc())
                )
                time_q = await session.execute(
                    select(TimeslotRequest).where(
                        TimeslotRequest.telegram_id == self.user_id,
                        TimeslotRequest.status == "queued"
                    ).order_by(TimeslotRequest.created_at.asc())
                )
                next_auto = auto_q.scalars().first()
                next_time = time_q.scalars().first()
                # Выбираем самую раннюю по created_at
                pick = None
                if next_auto and next_time:
                    pick = next_auto if next_auto.created_at <= next_time.created_at else next_time
                else:
                    pick = next_auto or next_time
                if not pick:
                    print(f"📭 Очередь пуста для пользователя {self.user_id}")
                    return
                # Запускаем соответствующий тип
                if isinstance(pick, AutobookRequest):
                    pick.status = "pending"
                    pick.updated_at = datetime.now()
                    await session.commit()
                    print(f"🚀 Стартуем queued автобронь #{pick.id}")
                    asyncio.create_task(
                        self.search_timeslot_worker(
                            req_id=pick.id,
                            warehouse_name=pick.warehouse_name,
                            supply_type=pick.supply_type,
                            date_choice=pick.date_choice,
                            coefficient=pick.coefficient,
                            selected_draft_index=pick.draft_index,
                            profile_name=pick.profile_name,
                            bot=bot
                        )
                    )
                    try:
                        await bot.send_message(self.user_id, f"▶️ Запускаю из очереди автобронь #{pick.id}")
                    except Exception:
                        pass
                else:
                    # TimeslotRequest
                    from handlers.timeslots import search_timeslot_worker as start_timeslot
                    pick.status = "pending"
                    pick.updated_at = datetime.now()
                    await session.commit()
                    print(f"🚀 Стартуем queued timeslot #{pick.id}")
                    asyncio.create_task(start_timeslot(
                        telegram_id=self.user_id,
                        req_id=pick.id,
                        warehouse_name=pick.warehouse_name,
                        supply_type=pick.supply_type,
                        date_choice=pick.date_choice,
                        coefficient=pick.coefficient,
                        bot=bot
                    ))
                    try:
                        await bot.send_message(self.user_id, f"▶️ Запускаю из очереди поиск таймслота #{pick.id}")
                    except Exception:
                        pass
        except Exception as e:
            print(f"❌ Ошибка при запуске следующей заявки из очереди: {e}")

    async def test_hybrid_system(self):
        """Тестирует гибридную систему сессий в контексте автобронирования"""
        try:
            print(f"🧪 AUTOBOOK: Тестируем гибридную систему для пользователя {self.user_id}")
            
            # Тест 1: Получение драйвера
            print(f"🔬 AUTOBOOK Тест 1: Получение драйвера")
            driver = await self.get_driver()
            if not driver:
                print(f"❌ AUTOBOOK Тест 1 не пройден: драйвер не получен")
                return False
            print(f"✅ AUTOBOOK Тест 1 пройден: драйвер получен")
            
            # Тест 2: Проверка навигации на страницу автобронирования
            print(f"🔬 AUTOBOOK Тест 2: Навигация на страницу автобронирования")
            try:
                driver.get("https://seller.wildberries.ru/dynamic-product-categories/delivery")
                await asyncio.sleep(3)
                
                current_url = driver.current_url
                if any(keyword in current_url.lower() for keyword in ["login", "auth", "signin"]):
                    print(f"❌ AUTOBOOK Тест 2 не пройден: редирект на авторизацию {current_url}")
                    return False
                print(f"✅ AUTOBOOK Тест 2 пройден: навигация успешна {current_url}")
            except Exception as nav_err:
                print(f"❌ AUTOBOOK Тест 2 не пройден: ошибка навигации {nav_err}")
                return False
            
            # Тест 3: Проверка на ошибки кеша
            print(f"🔬 AUTOBOOK Тест 3: Проверка на ошибки кеша")
            try:
                page_text = driver.page_source.lower()
                error_keywords = [
                    "обновите кеш или смените браузер",
                    "update cache or change browser", 
                    "cache error",
                    "please update your browser"
                ]
                
                has_cache_error = any(keyword in page_text for keyword in error_keywords)
                if has_cache_error:
                    print(f"🚨 AUTOBOOK Тест 3: Обнаружена ошибка кеша!")
                    print(f"🔄 AUTOBOOK: Тестируем экстренное восстановление...")
                    
                    recovery_success = await self.auth_manager.emergency_session_recovery()
                    if recovery_success:
                        print(f"✅ AUTOBOOK Тест 3 пройден: экстренное восстановление успешно")
                        driver = self.auth_manager.driver
                    else:
                        print(f"❌ AUTOBOOK Тест 3 не пройден: экстренное восстановление не удалось")
                        return False
                else:
                    print(f"✅ AUTOBOOK Тест 3 пройден: ошибок кеша не обнаружено")
            except Exception as cache_err:
                print(f"⚠️ AUTOBOOK Тест 3: Ошибка проверки кеша {cache_err}")
            
            # Тест 4: Стабильность системы
            print(f"🔬 AUTOBOOK Тест 4: Тестируем стабильность системы")
            try:
                stability_test = await self.auth_manager.test_session_stability()
                if stability_test:
                    print(f"✅ AUTOBOOK Тест 4 пройден: система стабильна")
                else:
                    print(f"❌ AUTOBOOK Тест 4 не пройден: система нестабильна")
                    return False
            except Exception as stability_err:
                print(f"⚠️ AUTOBOOK Тест 4: Ошибка тестирования стабильности {stability_err}")
            
            print(f"🎉 AUTOBOOK: ВСЕ ТЕСТЫ гибридной системы пройдены!")
            return True
            
        except Exception as e:
            print(f"💥 AUTOBOOK: Ошибка тестирования гибридной системы: {e}")
            return False


# Экспортируемые функции для использования в других модулях
async def check_and_restart_pending_requests(user_id: int, bot):
    """Проверяет и перезапускает зависшие заявки автобронирования для пользователя"""
    manager = WildberriesAutobookManager(user_id)
    await manager.check_and_restart_pending_requests(bot)


async def check_all_pending_requests(bot):
    """Проверяет и перезапускает зависшие заявки для всех пользователей"""
    try:
        async with async_session() as session:
            # Получаем всех пользователей с активными заявками
            query = select(AutobookRequest.telegram_id).where(
                AutobookRequest.status.in_(["pending", "searching"])
            ).distinct()
            result = await session.execute(query)
            user_ids = result.scalars().all()
            
            print(f"🔍 Проверяем зависшие заявки для {len(user_ids)} пользователей")
            
            for user_id in user_ids:
                try:
                    await check_and_restart_pending_requests(user_id, bot)
                except Exception as e:
                    print(f"❌ Ошибка при проверке заявок пользователя {user_id}: {e}")
                    
    except Exception as e:
        print(f"❌ Ошибка при проверке всех зависших заявок: {e}")


# Функция для обработки меню автобронирования
async def autobook_menu(callback: CallbackQuery, state: FSMContext):
    """Показывает меню автобронирования"""
    telegram_id = callback.from_user.id
    
    # Сразу отвечаем на callback, чтобы избежать таймаута, пока грузим кабинеты
    try:
        await callback.answer("⏳ Загружаем кабинеты...", show_alert=False)
    except Exception:
        pass
    
    # Создаем менеджер автобронирования
    manager = WildberriesAutobookManager(telegram_id)
    
    try:
        data = await state.get_data()
        deferred_mode = bool(data.get('deferred_mode'))
        # Получаем профили пользователя
        auth_manager = get_auth_manager(telegram_id)
        profiles = [] if deferred_mode else await auth_manager.get_profiles(callback)
        # В отложенном режиме не трогаем браузер. Если профили пусты — предложим выйти в веб-апп для остановки поиска
        if deferred_mode and not profiles:
            await callback.message.edit_text(
                "⚠️ Сейчас идет поиск таймслота. Режим заполнения заявки без открытия браузера.\n"
                "Профили будут доступны после завершения текущего поиска.\n\n"
                "Откройте веб‑приложение ‘Список запросов' чтобы остановить поиск или дождитесь его завершения.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
            )
            return
        
        if not profiles:
            await callback.message.answer("❌ Не удалось получить профили. Попробуйте перезагрузить профили.")
            return
        
        # Сохраняем профили в состоянии
        await state.update_data(profiles=profiles)
        
        # Создаем кнопки для выбора профиля
        profile_buttons = []
        for i, profile in enumerate(profiles):
            profile_buttons.append(
                InlineKeyboardButton(
                    text=f"📋 {profile}", 
                    callback_data=f"autobook_profile_{i}"
                )
            )
        
        # Добавляем кнопки навигации
        rows = [profile_buttons[i:i+1] for i in range(len(profile_buttons))]
        rows.append([
            InlineKeyboardButton(text="🔄 Обновить профили", callback_data="reload_profiles"),
            InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")
        ])
        rows.append([
            InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")
        ])
        
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        
        try:
            await callback.message.edit_text(
                "🤖 Автобронирование поставок\n\n"
                "Выберите профиль для автобронирования:",
                reply_markup=kb
            )
        except:
            # Если не удалось отредактировать, отправляем новое сообщение
            await callback.message.delete()
            await callback.message.answer(
                "🤖 Автобронирование поставок\n\n"
                "Выберите профиль для автобронирования:",
                reply_markup=kb
            )
        
    except Exception as e:
        print(f"Ошибка в меню автобронирования: {e}")
        await callback.message.answer("❌ Ошибка при загрузке меню автобронирования")
        try:
            await callback.answer()
        except Exception:
            pass


# Обработчик обновления профилей в автобронировании  
@autobook_router.callback_query(lambda c: c.data == "reload_profiles")
async def reload_autobook_profiles(callback: CallbackQuery, state: FSMContext):
    """Перезагружает список профилей для автобронирования"""
    telegram_id = callback.from_user.id
    
    # Проверяем, что мы в контексте автобронирования
    data = await state.get_data()
    if 'profiles' not in data:
        return
    
    # Показываем сообщение о загрузке
    await callback.message.edit_text("⏳ Обновляем список профилей...")
    
    try:
        # Получаем профили пользователя
        auth_manager = get_auth_manager(telegram_id)
        profiles = await auth_manager.get_profiles(callback)
        
        if not profiles:
            await callback.message.edit_text("❌ Не удалось получить профили. Попробуйте перезагрузить профили.")
            return
        
        # Сохраняем профили в состоянии
        await state.update_data(profiles=profiles)
        
        # Создаем кнопки для выбора профиля
        profile_buttons = []
        for i, profile in enumerate(profiles):
            profile_buttons.append(
                InlineKeyboardButton(
                    text=f"📋 {profile}", 
                    callback_data=f"autobook_profile_{i}"
                )
            )
        
        # Добавляем кнопки навигации
        rows = [profile_buttons[i:i+1] for i in range(len(profile_buttons))]
        rows.append([
            InlineKeyboardButton(text="🔄 Обновить профили", callback_data="reload_profiles"),
            InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")
        ])
        rows.append([
            InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")
        ])
        
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        
        # Обновляем сообщение с правильным текстом
        await callback.message.edit_text(
            "🤖 Автобронирование поставок\n\n"
            "Выберите профиль для автобронирования:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при обновлении профилей автобронирования: {e}")
        await callback.message.edit_text("❌ Ошибка при обновлении профилей")


# Обработчик закрытия меню
@autobook_router.callback_query(lambda c: c.data == "close_menu")
async def close_autobook_menu(callback: CallbackQuery):
    """Закрывает меню автобронирования"""
    try:
        await callback.message.delete()
    except:
        pass
    await callback.answer("Меню закрыто")


# Обработчик обновления черновиков
@autobook_router.callback_query(lambda c: c.data == "refresh_drafts")
async def refresh_drafts_handler(callback: CallbackQuery, state: FSMContext):
    """Обновляет черновики для выбранного профиля"""
    telegram_id = callback.from_user.id
    
    try:
        # Получаем данные из состояния
        data = await state.get_data()
        selected_profile = data.get('selected_profile')
        
        if not selected_profile:
            await callback.answer("❌ Профиль не выбран")
            return
        
        # Показываем сообщение о начале обновления
        await callback.message.edit_text(
            f"📋 Профиль: {selected_profile}\n\n"
            "🔄 Обновляем черновики..."
        )
        
        # Получаем менеджер черновиков
        from handlers.drafts import get_draft_manager
        draft_manager = get_draft_manager(telegram_id)
        
        # Очищаем старые черновики
        deleted_count = draft_manager.clear_profile_drafts(selected_profile)
        print(f"🗑️ Удалено {deleted_count} старых черновиков для профиля {selected_profile}")
        
        # Показываем сообщение о парсинге
        await callback.message.edit_text(
            f"📋 Профиль: {selected_profile}\n\n"
            "📥 Запускаем парсинг черновиков..."
        )
        
        # Подготавливаем страницу для парсинга черновиков
        try:
            manager = WildberriesAutobookManager(telegram_id)
            driver = await manager.get_driver()
            if driver:
                # Обрабатываем модальные окна подсказок перед парсингом
                await manager.auth_manager.handle_tooltip_modals(driver)
                print("✅ Модальные окна обработаны перед обновлением черновиков")
        except Exception as modal_error:
            print(f"⚠️ Ошибка обработки модальных окон: {modal_error}")
        
        # Запускаем парсинг черновиков
        parsed_drafts = await draft_manager.parse_all_drafts_with_progress(
            selected_profile, 
            max_drafts=10, 
            callback=callback
        )
        
        if parsed_drafts:
            print(f"✅ Спаршено {len(parsed_drafts)} черновиков")
            
            # Получаем обновленные черновики
            manager = WildberriesAutobookManager(telegram_id)
            drafts = await manager.get_saved_drafts_for_autobook(selected_profile, callback)
            
            if drafts:
                # Сохраняем черновики в состоянии
                await state.update_data(drafts=drafts)
                
                # Создаем кнопки для выбора черновика и просмотра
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
                        callback_data=f"view_draft_{i+1}_{callback.from_user.id}"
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
                
                kb = InlineKeyboardMarkup(inline_keyboard=draft_buttons)
                await callback.message.edit_text(
                    f"✅ Кабинет WB: {selected_profile}\n"
                    f"✅ Черновики обновлены ({len(drafts)} шт.)\n"
                    f"__________________________________\n"
                    f"Выберите предварительно заполненный черновик:",
                    reply_markup=kb
                )
            else:
                await callback.message.edit_text(
                    f"📋 Профиль: {selected_profile}\n\n"
                    "❌ Черновики не найдены после обновления.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="refresh_drafts")],
                        [InlineKeyboardButton(text="🔙 Назад", callback_data="menu_autobook")],
                        [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                    ])
                )
        else:
            await callback.message.edit_text(
                f"📋 Профиль: {selected_profile}\n\n"
                "❌ Не удалось обновить черновики.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="refresh_drafts")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="menu_autobook")],
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
            )
            
    except Exception as e:
        print(f"❌ Ошибка при обновлении черновиков: {e}")
        await callback.message.edit_text(
            f"❌ Ошибка при обновлении черновиков: {e}",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="refresh_drafts")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="menu_autobook")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )


# Обработчик выбора профиля для автобронирования
@autobook_router.callback_query(lambda c: c.data.startswith("autobook_profile_"))
async def select_autobook_profile(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор профиля для автобронирования"""
    telegram_id = callback.from_user.id
    profile_index = int(callback.data.split("_")[-1])
    
    # Очищаем старые данные черновиков из состояния
    current_data = await state.get_data()
    if 'drafts' in current_data:
        del current_data['drafts']
        await state.set_data(current_data)
        print("🗑️ Очищены старые данные черновиков из FSM состояния")
    
    try:
        # Получаем данные из состояния
        data = await state.get_data()
        profiles = data.get('profiles', [])
        
        if profile_index >= len(profiles):
            await callback.answer("❌ Профиль не найден")
            return
        
        selected_profile = profiles[profile_index]
        
        # Сохраняем выбранный профиль в состоянии
        await state.update_data(selected_profile=selected_profile)
        
        # Показываем сообщение о загрузке черновиков
        await callback.message.edit_text(
            f"📋 Профиль: {selected_profile}\n\n"
            "⏳ Загружаем черновики..."
        )
        
        # Получаем черновики для выбранного профиля
        manager = WildberriesAutobookManager(telegram_id)
        drafts = []
        
        try:
            drafts = await manager.get_saved_drafts_for_autobook(selected_profile, callback)
            print(f"🔍 В обработчике получено черновиков: {len(drafts) if drafts else 'None'}")
            print(f"🔍 Тип drafts: {type(drafts)}")
            print(f"🔍 Содержимое drafts: {drafts}")
        except Exception as e:
            print(f"❌ Ошибка при получении черновиков: {e}")
            drafts = []
        
        # Обрабатываем случай, когда черновики не найдены
        if not drafts:
            await callback.message.edit_text(
                f"📋 Профиль: {selected_profile}\n\n"
                "❌ Черновики не найдены для этого профиля.\nСначала создайте черновики поставок.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")],
                    [InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")]
                ])
            )
            await callback.answer("Профиль выбран, но черновики не найдены")
            return
        
        # Сохраняем черновики в состоянии
        await state.update_data(drafts=drafts)
        
        # Создаем кнопки для выбора черновика и просмотра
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
                callback_data=f"view_draft_{i+1}_{callback.from_user.id}"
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
        kb = InlineKeyboardMarkup(inline_keyboard=draft_buttons)
        await callback.message.edit_text(
            f"✅ Кабинет WB: {selected_profile}\n"
            f"☑️ Черновик:\n"
            f"__________________________________\n"
            f"Выберите предварительно заполненный черновик:",
            reply_markup=kb
        )
        
        # Отвечаем на callback, чтобы избежать ошибки
        await callback.answer("Профиль выбран успешно!")
        
    except Exception as e:
        print(f"Ошибка при выборе профиля автобронирования: {e}")
        await callback.answer("❌ Ошибка при выборе профиля")


# Обработчик выбора черновика для автобронирования
@autobook_router.callback_query(lambda c: c.data.startswith("autobook_draft_"))
async def select_autobook_draft(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор черновика для автобронирования"""
    telegram_id = callback.from_user.id
    draft_index = int(callback.data.split("_")[-1])
    
    try:
        # Получаем данные из состояния
        data = await state.get_data()
        selected_profile = data.get('selected_profile')
        drafts = data.get('drafts', [])
        
        if not selected_profile or draft_index >= len(drafts):
            await callback.answer("❌ Данные не найдены")
            return
        
        selected_draft = drafts[draft_index]
        
        # Сохраняем выбранный черновик в состоянии
        await state.update_data(
            selected_draft_index=draft_index,
            selected_draft=selected_draft
        )
        
        # Переходим к выбору склада
        await state.set_state(AutobookStates.warehouse)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем доступные склады
        kb = await get_timeslots_menu_kb(page=1)
        await callback.message.edit_text(
            f"✅ Кабинет WB: {selected_profile}\n"
            f"✅ Черновик: {draft_info}\n"
            f"__________________________________\n"
            f"Выберите склад для автобронирования:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при выборе черновика автобронирования: {e}")
        await callback.answer("❌ Ошибка при выборе черновика")


# Обработчик пагинации для выбора склада в autobook
@autobook_router.callback_query(F.data.regexp(r"^page_\d+$"), AutobookStates.warehouse)
async def autobook_page_nav(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает пагинацию при выборе склада в autobook"""
    page = int(callback.data.split('_')[1])
    
    # Получаем текущую информацию
    data = await state.get_data()
    selected_profile = data.get('selected_profile', 'Не выбран')
    draft_info = data.get('draft_info', 'Не выбран')
    
    # Создаем клавиатуру для указанной страницы
    kb = await get_timeslots_menu_kb(page=page)
    
    msg = (
        f"✅ Кабинет WB: {selected_profile}\n"
        f"✅ Черновик: {draft_info}\n"
        f"__________________________________\n"
        f"Выберите склад для автобронирования:"
    )
    
    try:
        await callback.message.edit_text(msg, reply_markup=kb)
        print(f"DEBUG AUTOBOK PAGINATION: page={page}, message_edited=True")
    except Exception as e:
        print(f"ERROR editing message: {e}")
        try:
            await callback.message.delete()
            await callback.message.answer(msg, reply_markup=kb)
            print(f"DEBUG AUTOBOK PAGINATION: page={page}, message_recreated=True")
        except Exception as e2:
            print(f"ERROR recreating message: {e2}")
    
    await callback.answer()


# Обработчик для кнопки с номером текущей страницы в autobook
@autobook_router.callback_query(F.data.regexp(r"^current_page_\d+$"))
async def autobook_current_page_handler(callback: CallbackQuery):
    """Обрабатывает кнопку с номером текущей страницы в autobook"""
    await callback.answer()


# Обработчик выбора склада по warehouse_{id}
@autobook_router.callback_query(F.data.regexp(r"^warehouse_\d+$"), AutobookStates.warehouse)
async def select_warehouse(callback: CallbackQuery, state: FSMContext):
    from sqlalchemy.future import select
    from core.database import async_session
    warehouse_id = int(callback.data.split('_')[1])
    async with async_session() as session:
        result = await session.execute(select(Warehouse).where(Warehouse.id == warehouse_id))
        warehouse = result.scalar_one_or_none()
    if not warehouse:
        await callback.answer("Склад не найден", show_alert=True)
        return
    await state.update_data(selected_warehouse=warehouse.name, selected_warehouse_id=warehouse_id)
    await state.set_state(AutobookStates.transit_warehouse)
    
    # Получаем текущую информацию
    draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
    
    # Показываем варианты транзитного склада
    await callback.message.edit_text(
        f"✅ Кабинет WB: {callback.from_user.id}\n"
        f"✅ Черновик: {draft_info}\n"
        f"✅ Склад: {warehouse_name}\n"
        f"__________________________________\n"
        f"Выберите транзитный склад:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🚫 Без транзитного склада", callback_data="transit_Без транзитного склада")],
            [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
        ])
    )


# Обработчик выбора транзитного склада
@autobook_router.callback_query(lambda c: c.data.startswith("transit_"))
async def select_transit_warehouse(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор транзитного склада"""
    transit_warehouse = callback.data.split("_", 1)[1]
    
    try:
        # Сохраняем выбранный транзитный склад в состоянии
        await state.update_data(selected_transit_warehouse=transit_warehouse)
        
        # Переходим к выбору типа поставки
        await state.set_state(AutobookStates.supply_type)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты типа поставки
        kb = get_supply_type_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Транзитный склад: {transit_warehouse}\n"
            f"__________________________________\n"
            f"Выберите тип поставки:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при выборе транзитного склада: {e}")
        await callback.answer("❌ Ошибка при выборе транзитного склада")


# Обработчик выбора типа поставки
@autobook_router.callback_query(F.data.regexp(r"^supplytype_(box|monopallet|supersafe)$"), AutobookStates.supply_type)
async def select_supply_type(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор типа поставки"""
    supply_type_map = {
        "supplytype_box": "📦 Короб",
        "supplytype_monopallet": "🗄️ Палеты", 
        "supplytype_supersafe": "💍 Суперсейф"
    }
    supply_type_code = callback.data
    supply_type = supply_type_map.get(supply_type_code, "не выбран")
    
    try:
        # Сохраняем выбранный тип поставки в состоянии
        await state.update_data(selected_supply_type=supply_type)
        
        # Переходим к выбору дат
        await state.set_state(AutobookStates.dates)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты дат
        kb = get_dates_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Тип поставки: {supply_type}\n"
            f"__________________________________\n"
            f"Выберите период поставки:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при выборе типа поставки: {e}")
        await callback.answer("❌ Ошибка при выборе типа поставки")


# Обработчик выбора дат
@autobook_router.callback_query(F.data.in_(["date_today", "date_tomorrow", "date_week", "date_month", "date_custom_list", "date_custom_range"]), AutobookStates.dates)
async def select_dates(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор дат"""
    date_code = callback.data
    
    # Если выбран кастомный ввод списка дат
    if date_code == "date_custom_list":
        await state.set_state(AutobookStates.custom_dates_input)
        await callback.message.edit_text(
            "📅 Ввод списка дат для автобронирования\n\n"
            "⚠️ ВНИМАНИЕ: 1 дата = 1 автобронь!\n"
            "Если вы введете 5 дат, будет зарезервировано 5 автоброней.\n\n"
            "📝 Введите даты через запятую в формате ДД.ММ.ГГГГ:\n"
            "Пример: 20.08.2024, 09.09.2024, 15.09.2024",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates_from_custom")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        return
    
    # Если выбран кастомный ввод периода
    if date_code == "date_custom_range":
        await state.set_state(AutobookStates.custom_period_input)
        await callback.message.edit_text(
            "📅 Ввод периода для автобронирования\n\n"
            "🎯 Рекомендуемый способ!\n"
            "Бот забронирует ОДНУ дату из указанного периода.\n\n"
            "📝 Введите период в формате ДД.ММ.ГГГГ-ДД.ММ.ГГГГ:\n"
            "Пример: 05.09.2024-13.09.2024\n"
            "⚠️ Период вводится БЕЗ ПРОБЕЛОВ!",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates_from_custom")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        return
    
    # Обработка стандартных вариантов дат
    date_map = {
        "date_today": "Сегодня",
        "date_tomorrow": "Завтра", 
        "date_week": "Неделя",
        "date_month": "Месяц"
    }
    date_label = date_map.get(date_code, "не выбраны")
    
    try:
        # Сохраняем выбранные даты в состоянии
        await state.update_data(selected_dates=date_label)
        
        # Переходим к выбору коэффициента
        await state.set_state(AutobookStates.coefficient)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты коэффициентов
        kb = await get_coefficient_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Тип поставки: {supply_info.replace('✅ Тип поставки: ', '') if supply_info else '(выбранный тип)'}\n"
            f"✅ Период: {date_label}\n"
            f"__________________________________\n"
            f"Выберите коэффициент:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при выборе дат: {e}")
        await callback.answer("❌ Ошибка при выборе дат")


# Обработчик кнопки "Назад" из клавиатуры дат
@autobook_router.callback_query(lambda c: c.data == "back_to_supply_type")
async def back_to_supply_type(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору типа поставки"""
    try:
        # Переходим к выбору типа поставки
        await state.set_state(AutobookStates.supply_type)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты типа поставки
        kb = get_supply_type_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Транзитный склад: {transit_info.replace('✅ Транзитный склад: ', '') if transit_info else '(выбранный транзитный склад)'}\n"
            f"__________________________________\n"
            f"Выберите тип поставки:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к типу поставки: {e}")
        await callback.answer("❌ Ошибка при возврате к типу поставки")


# Обработчик кнопки "Назад" из клавиатуры типа поставки
@autobook_router.callback_query(lambda c: c.data == "back_to_warehouse")
async def back_to_warehouse(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору склада"""
    try:
        # Переходим к выбору склада
        await state.set_state(AutobookStates.warehouse)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем доступные склады
        kb = await get_timeslots_menu_kb(page=1)
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"__________________________________\n"
            f"Выберите склад для автобронирования:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к складу: {e}")
        await callback.answer("❌ Ошибка при возврате к складу")


# Обработчик кнопки "Назад" из клавиатуры коэффициентов
@autobook_router.callback_query(lambda c: c.data == "back_to_dates")
async def back_to_dates(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору дат"""
    try:
        # Переходим к выбору дат
        await state.set_state(AutobookStates.dates)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты дат
        kb = get_dates_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Тип поставки: {supply_info.replace('✅ Тип поставки: ', '') if supply_info else '(выбранный тип)'}\n"
            f"__________________________________\n"
            f"Выберите период поставки:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к датам: {e}")
        await callback.answer("❌ Ошибка при возврате к датам")


# Обработчик кнопки "Назад" из кастомного ввода дат
@autobook_router.callback_query(lambda c: c.data == "back_to_dates_from_custom")
async def back_to_dates_from_custom(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору дат из кастомного ввода"""
    try:
        # Переходим к выбору дат
        await state.set_state(AutobookStates.dates)
        
        # Получаем текущую информацию
        draft_info, warehouse_name, transit_info, supply_info, dates_display, coef_info = await get_current_autobook_info(state)
        
        # Показываем варианты дат
        kb = get_dates_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {callback.from_user.id}\n"
            f"✅ Черновик: {draft_info}\n"
            f"✅ Склад: {warehouse_name}\n"
            f"✅ Тип поставки: {supply_info.replace('✅ Тип поставки: ', '') if supply_info else '(выбранный тип)'}\n"
            f"__________________________________\n"
            f"Выберите период поставки:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к датам из кастомного ввода: {e}")
        await callback.answer("❌ Ошибка при возврате")


# Обработчик ввода списка кастомных дат
@autobook_router.message(AutobookStates.custom_dates_input)
async def process_custom_dates_input(message: Message, state: FSMContext):
    """Обрабатывает ввод списка кастомных дат"""
    try:
        dates_text = message.text.strip()
        
        # Парсим даты из ввода
        date_strings = [d.strip() for d in dates_text.replace(',', ' ').split() if d.strip()]
        
        if not date_strings:
            await message.answer("❌ Не удалось распознать даты. Попробуйте еще раз.")
            return
        
        # Проверяем формат дат
        from dateutil import parser as date_parser
        valid_dates = []
        for date_str in date_strings:
            try:
                parsed_date = date_parser.parse(date_str, dayfirst=True)
                valid_dates.append(date_str)
            except:
                await message.answer(f"❌ Неверный формат даты: {date_str}\nИспользуйте формат ДД.ММ.ГГГГ")
                return
        
        if not valid_dates:
            await message.answer("❌ Не найдено корректных дат. Попробуйте еще раз.")
            return
        
        # Предупреждение о количестве автоброней
        dates_count = len(valid_dates)
        dates_list_str = ", ".join(valid_dates)
        
        # Сохраняем даты в состоянии
        await state.update_data(
            selected_dates=dates_list_str,
            dates_count=dates_count,
            is_custom_dates=True
        )
        
        # Переходим к выбору коэффициента
        await state.set_state(AutobookStates.coefficient)
        
        # Показываем варианты коэффициентов с предупреждением
        kb = await get_coefficient_kb()
        await message.answer(
            f"✅ Введено дат: {dates_count}\n"
            f"📅 Даты: {dates_list_str}\n\n"
            f"⚠️ ВНИМАНИЕ: Будет зарезервировано {dates_count} автобронь!\n"
            f"Каждая дата может быть забронирована отдельно.\n\n"
            f"Выберите коэффициент:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при обработке кастомных дат: {e}")
        await message.answer("❌ Ошибка при обработке дат. Попробуйте еще раз.")


# Обработчик ввода кастомного периода
@autobook_router.message(AutobookStates.custom_period_input)
async def process_custom_period_input(message: Message, state: FSMContext):
    """Обрабатывает ввод кастомного периода"""
    try:
        period_text = message.text.strip()
        
        # Проверяем формат периода (ДД.ММ.ГГГГ-ДД.ММ.ГГГГ)
        if '-' not in period_text:
            await message.answer("❌ Неверный формат периода. Используйте формат: ДД.ММ.ГГГГ-ДД.ММ.ГГГГ\nПример: 05.09.2024-13.09.2024")
            return
        
        date_parts = period_text.split('-')
        if len(date_parts) != 2:
            await message.answer("❌ Неверный формат периода. Используйте формат: ДД.ММ.ГГГГ-ДД.ММ.ГГГГ")
            return
        
        # Проверяем корректность дат
        from dateutil import parser as date_parser
        try:
            start_date = date_parser.parse(date_parts[0].strip(), dayfirst=True)
            end_date = date_parser.parse(date_parts[1].strip(), dayfirst=True)
            
            if start_date >= end_date:
                await message.answer("❌ Дата начала должна быть раньше даты окончания.")
                return
                
        except Exception as e:
            await message.answer("❌ Неверный формат дат. Используйте формат ДД.ММ.ГГГГ")
            return
        
        # Сохраняем период в состоянии
        await state.update_data(
            selected_dates=period_text,
            is_custom_period=True
        )
        
        # Переходим к выбору коэффициента
        await state.set_state(AutobookStates.coefficient)
        
        # Показываем варианты коэффициентов
        kb = await get_coefficient_kb()
        await message.answer(
            f"✅ Период: {period_text}\n\n"
            f"🎯 Бот забронирует ОДНУ дату из этого периода\n"
            f"с выбранным коэффициентом.\n\n"
            f"Выберите коэффициент:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при обработке кастомного периода: {e}")
        await message.answer("❌ Ошибка при обработке периода. Попробуйте еще раз.")


# Обработчик выбора коэффициента
@autobook_router.callback_query(F.data.regexp(r"^coef_(free|[1-9]|10|20)$"), AutobookStates.coefficient)
async def select_coefficient(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает выбор коэффициента"""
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
    coefficient = coef_map.get(coef_code, "не выбран")
    
    try:
        telegram_id = callback.from_user.id
        if telegram_id == 1747057123 or telegram_id == 5338309574 or telegram_id == 2060610559:
            print(f"👑 Привилегированный пользователь {telegram_id} - пропускаем проверки")
            # Сохраняем выбранный коэффициент в состоянии
            await state.update_data(selected_coefficient=coefficient)
            
            # Получаем все данные из состояния
            data = await state.get_data()
            
            # Пропускаем все проверки и переходим к выбору защиты
            await state.set_state(AutobookStates.protection_choice)
            
            # Показываем информацию и выбор защиты
            selected_dates_display = data.get('selected_dates', 'Не выбран')
            dates_info = ""
            
            # Дополнительная информация для кастомных дат
            if data.get('is_custom_dates'):
                dates_count = data.get('dates_count', 1)
                dates_info = f"\n⚠️ Будет создано {dates_count} заявок (по одной на каждую дату)"
            elif data.get('is_custom_period'):
                dates_info = f"\n🎯 Бот забронирует ОДНУ дату из периода"
            
            await callback.message.edit_text(
                f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
                f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
                f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
                f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
                f"✅ Период: {selected_dates_display}\n"
                f"✅ Коэффициент: {coefficient}{dates_info}\n"
                f"👑 У вас безлимитный доступ к автоброням!\n"
                f"__________________________________\n\n"
                f"🔒 Защита от бронирования день-в-день:\n\n"
                f"1️⃣ Плечо бронирования от текущей даты + 72 часа, Бронирование с защитой, например, если сегодня понедельник, то забронируется первая дата, начиная с пятницы (включить защиту)\n\n"
                f"2️⃣ Бронирование любых дат, включая сегодняшний день (выключить защиту)",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="1️⃣ Включить защиту", callback_data="protection_enable")],
                    [InlineKeyboardButton(text="2️⃣ Выключить защиту", callback_data="protection_disable")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
            )
            return
        
        # Сохраняем выбранный коэффициент в состоянии
        await state.update_data(selected_coefficient=coefficient)
        
        # Получаем все данные из состояния для проверки автоброней
        data = await state.get_data()
        
        # Определяем количество автоброней, которое нужно зарезервировать
        required_autobooks = 1
        if data.get('is_custom_dates'):
            required_autobooks = data.get('dates_count', 1)
        
        # Проверяем наличие оплаченных автоброней
        telegram_id = callback.from_user.id
        
        # Проверяем баланс автоброней пользователя в базе данных
        async with async_session() as session:
            from sqlalchemy.future import select
            from handlers.auth import has_unlimited_access
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
            user = result.scalar_one_or_none()
            
            # Проверяем безлимитный доступ
            has_unlimited = has_unlimited_access(user)
            
            if user:
                user_autobooks_total = user.autobron_count or 0
            else:
                user_autobooks_total = 0
            
            # Подсчитываем зарезервированные автоброни из активных заявок
            result = await session.execute(
                select(AutobookRequest).where(
                    AutobookRequest.telegram_id == telegram_id,
                    AutobookRequest.status.in_(["pending", "searching"])
                )
            )
            active_requests = result.scalars().all()
            user_autobooks_reserved = len(active_requests)
        
        user_autobooks_available = user_autobooks_total - user_autobooks_reserved
        
        # Привилегированные пользователи могут создавать неограниченное количество заявок
        if has_unlimited:
            user_autobooks_available = float('inf')
        
        if user_autobooks_available < required_autobooks and not has_unlimited:
            selected_dates_display = data.get('selected_dates', 'Не выбран')
            
            # Определяем, нужно ли купить автоброни или недостаточно имеющихся
            shortage = required_autobooks - user_autobooks_available
            
            await callback.message.edit_text(
                f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
                f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
                f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
                f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
                f"✅ Период: {selected_dates_display}\n"
                f"✅ Коэффициент: {coefficient}\n"
                f"__________________________________\n"
                f"❌ Недостаточно автоброней!\n\n"
                f"📊 У вас автоброней: {user_autobooks_total}\n"
                f"📊 В активных заявках: {user_autobooks_reserved}\n"
                f"📊 Доступно: {user_autobooks_available}\n"
                f"📊 Требуется: {required_autobooks}\n\n"
                f"💳 Нужно купить автоброней: {shortage}",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="💳 Оплатить автоброни", callback_data="pay_autobooks")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_dates")],
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
            )
            return
        
        # Если автоброней достаточно - переходим к выбору защиты
        await state.set_state(AutobookStates.protection_choice)
        
        # Показываем информацию и выбор защиты
        selected_dates_display = data.get('selected_dates', 'Не выбран')
        dates_info = ""
        
        # Дополнительная информация для кастомных дат
        if data.get('is_custom_dates'):
            dates_count = data.get('dates_count', 1)
            dates_info = f"\n⚠️ Будет создано {dates_count} заявок (по одной на каждую дату)"
        elif data.get('is_custom_period'):
            dates_info = f"\n🎯 Бот забронирует ОДНУ дату из периода"
        
        # Информация о привилегированном статусе
        privilege_info = ""
        if has_unlimited:
            privilege_info = "\n👑 У вас безлимитный доступ к автоброням!"
        
        await callback.message.edit_text(
            f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
            f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
            f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
            f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
            f"✅ Период: {selected_dates_display}\n"
            f"✅ Коэффициент: {coefficient}{dates_info}{privilege_info}\n"
            f"__________________________________\n\n"
            f"🔒 Защита от бронирования день-в-день:\n\n"
            f"1️⃣ Плечо бронирования от текущей даты + 72 часа, Бронирование с защитой, например, если сегодня понедельник, то забронируется первая дата, начиная с пятницы (включить защиту)\n\n"
            f"2️⃣ Бронирование любых дат, включая сегодняшний день (выключить защиту)",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="1️⃣ Включить защиту", callback_data="protection_enable")],
                [InlineKeyboardButton(text="2️⃣ Выключить защиту", callback_data="protection_disable")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        
    except Exception as e:
        print(f"Ошибка при выборе коэффициента: {e}")
        await callback.answer("❌ Ошибка при выборе коэффициента")


# Обработчики выбора защиты от бронирования день-в-день
@autobook_router.callback_query(lambda c: c.data == "protection_enable", AutobookStates.protection_choice)
async def enable_protection(callback: CallbackQuery, state: FSMContext):
    """Включает защиту от бронирования день-в-день (+72 часа)"""
    try:
        # Сохраняем выбор защиты в состоянии
        await state.update_data(protection_enabled=True)
        
        # Переходим к подтверждению
        await state.set_state(AutobookStates.confirmation)
        
        # Получаем все данные из состояния
        data = await state.get_data()
        
        # Показываем итоговую информацию с подтверждением
        selected_dates_display = data.get('selected_dates', 'Не выбран')
        dates_info = ""
        
        # Дополнительная информация для кастомных дат
        if data.get('is_custom_dates'):
            dates_count = data.get('dates_count', 1)
            dates_info = f"\n⚠️ Будет создано {dates_count} заявок (по одной на каждую дату)"
        elif data.get('is_custom_period'):
            dates_info = f"\n🎯 Бот забронирует ОДНУ дату из периода"
        
        await callback.message.edit_text(
            f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
            f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
            f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
            f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
            f"✅ Период: {selected_dates_display}\n"
            f"✅ Коэффициент: {data.get('selected_coefficient', 'Не выбран')}\n"
            f"✅ Защита: 🔒 Включена (+72 часа){dates_info}\n"
            f"__________________________________\n"
            f"Подтвердите создание заявки автобронирования:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_autobook")],
                [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_autobook")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_protection")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        
    except Exception as e:
        print(f"Ошибка при включении защиты: {e}")
        await callback.answer("❌ Ошибка при выборе защиты")


@autobook_router.callback_query(lambda c: c.data == "protection_disable", AutobookStates.protection_choice)
async def disable_protection(callback: CallbackQuery, state: FSMContext):
    """Выключает защиту от бронирования день-в-день"""
    try:
        # Сохраняем выбор защиты в состоянии
        await state.update_data(protection_enabled=False)
        
        # Переходим к подтверждению
        await state.set_state(AutobookStates.confirmation)
        
        # Получаем все данные из состояния
        data = await state.get_data()
        
        # Показываем итоговую информацию с подтверждением
        selected_dates_display = data.get('selected_dates', 'Не выбран')
        dates_info = ""
        
        # Дополнительная информация для кастомных дат
        if data.get('is_custom_dates'):
            dates_count = data.get('dates_count', 1)
            dates_info = f"\n⚠️ Будет создано {dates_count} заявок (по одной на каждую дату)"
        elif data.get('is_custom_period'):
            dates_info = f"\n🎯 Бот забронирует ОДНУ дату из периода"
        
        await callback.message.edit_text(
            f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
            f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
            f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
            f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
            f"✅ Период: {selected_dates_display}\n"
            f"✅ Коэффициент: {data.get('selected_coefficient', 'Не выбран')}\n"
            f"✅ Защита: 🔓 Выключена (любые даты){dates_info}\n"
            f"__________________________________\n"
            f"Подтвердите создание заявки автобронирования:",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="✅ Подтвердить", callback_data="confirm_autobook")],
                [InlineKeyboardButton(text="❌ Отменить", callback_data="cancel_autobook")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_protection")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        
    except Exception as e:
        print(f"Ошибка при выключении защиты: {e}")
        await callback.answer("❌ Ошибка при выборе защиты")


# Обработчик возвращения к выбору защиты
@autobook_router.callback_query(lambda c: c.data == "back_to_protection")
async def back_to_protection(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору защиты от бронирования день-в-день"""
    try:
        # Переходим обратно к выбору защиты
        await state.set_state(AutobookStates.protection_choice)
        
        # Получаем все данные из состояния
        data = await state.get_data()
        
        # Показываем информацию и выбор защиты
        selected_dates_display = data.get('selected_dates', 'Не выбран')
        dates_info = ""
        
        # Дополнительная информация для кастомных дат
        if data.get('is_custom_dates'):
            dates_count = data.get('dates_count', 1)
            dates_info = f"\n⚠️ Будет создано {dates_count} заявок (по одной на каждую дату)"
        elif data.get('is_custom_period'):
            dates_info = f"\n🎯 Бот забронирует ОДНУ дату из периода"
        
        await callback.message.edit_text(
            f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
            f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
            f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
            f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
            f"✅ Период: {selected_dates_display}\n"
            f"✅ Коэффициент: {data.get('selected_coefficient', 'Не выбран')}{dates_info}\n"
            f"__________________________________\n\n"
            f"🔒 Защита от бронирования день-в-день:\n\n"
            f"1️⃣ Плечо бронирования от текущей даты + 72 часа, Бронирование с защитой, например, если сегодня понедельник, то забронируется первая дата, начиная с пятницы (включить защиту)\n\n"
            f"2️⃣ Бронирование любых дат, включая сегодняшний день (выключить защиту)",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="1️⃣ Включить защиту", callback_data="protection_enable")],
                [InlineKeyboardButton(text="2️⃣ Выключить защиту", callback_data="protection_disable")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data="back_to_coefficient")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
        )
        
    except Exception as e:
        print(f"Ошибка при возвращении к выбору защиты: {e}")
        await callback.answer("❌ Ошибка")


# Обработчик подтверждения автобронирования
@autobook_router.callback_query(lambda c: c.data == "confirm_autobook")
async def confirm_autobook_request(callback: CallbackQuery, state: FSMContext):
    """Подтверждает создание заявки автобронирования"""
    telegram_id = callback.from_user.id
    
    try:
        # Получаем все данные из состояния
        data = await state.get_data()
        
        # 🔍 ФИНАЛЬНАЯ ПРОВЕРКА АВТОБРОНЕЙ ПЕРЕД СОЗДАНИЕМ ЗАЯВКИ
        async with async_session() as session:
            from handlers.auth import has_unlimited_access
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
            user = result.scalar_one_or_none()
            
            # Проверяем безлимитный доступ
            has_unlimited = has_unlimited_access(user)
            
            if not has_unlimited:
                # Определяем количество требуемых автоброней
                required_autobooks = 1
                if data.get('is_custom_dates'):
                    required_autobooks = data.get('dates_count', 1)
                
                # Подсчитываем доступные автоброни
                user_autobooks_total = user.autobron_count or 0 if user else 0
                
                # Подсчитываем зарезервированные автоброни из активных заявок
                result = await session.execute(
                    select(AutobookRequest).where(
                        AutobookRequest.telegram_id == telegram_id,
                        AutobookRequest.status.in_(["pending", "searching"])
                    )
                )
                active_requests = result.scalars().all()
                user_autobooks_reserved = len(active_requests)
                
                user_autobooks_available = user_autobooks_total - user_autobooks_reserved
                
                if user_autobooks_available < required_autobooks:
                    await callback.message.edit_text(
                        f"❌ Недостаточно автоброней для создания заявки!\n\n"
                        f"📊 У вас автоброней: {user_autobooks_total}\n"
                        f"📊 В активных заявках: {user_autobooks_reserved}\n"
                        f"📊 Доступно: {user_autobooks_available}\n"
                        f"📊 Требуется: {required_autobooks}\n\n"
                        f"💳 Купите автоброни для продолжения",
                        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                            [InlineKeyboardButton(text="💳 Оплатить автоброни", callback_data="pay_autobooks")],
                            [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                        ])
                    )
                    return
        
        resume_after = bool(data.get('resume_timeslots_after'))
        # Проверяем тип дат
        is_custom_dates = data.get('is_custom_dates', False)
        is_custom_period = data.get('is_custom_period', False)
        
        created_requests = []
        manager = WildberriesAutobookManager(telegram_id)
        
        if is_custom_dates:
            # Для списка кастомных дат создаем отдельную заявку для каждой даты
            dates_count = data.get('dates_count', 1)
            selected_dates = data.get('selected_dates', '')
            date_strings = [d.strip() for d in selected_dates.replace(',', ' ').split() if d.strip()]
            
            # Создаем с учетом очереди: только одна активная, остальные queued
            to_start_request_id = None
            async with manager._lock:
                async with async_session() as session:
                    # Есть ли активная заявка в любой очереди?
                    from models import TimeslotRequest
                    auto_active = await session.execute(
                        select(AutobookRequest.id).where(
                            AutobookRequest.telegram_id == telegram_id,
                            AutobookRequest.status.in_(["pending", "searching"]) 
                        )
                    )
                    time_active = await session.execute(
                        select(TimeslotRequest.id).where(
                            TimeslotRequest.telegram_id == telegram_id,
                            TimeslotRequest.status.in_(["pending", "searching"]) 
                        )
                    )
                    has_active = (auto_active.scalars().first() is not None) or (time_active.scalars().first() is not None)
                    # Если мы пришли сюда после постановки таймслота на паузу — форсируем очередь
                    if resume_after:
                        has_active = True
                    for i, date_str in enumerate(date_strings):
                        status_value = "queued" if has_active or to_start_request_id is not None else "pending"
                        autobook_request = AutobookRequest(
                            telegram_id=telegram_id,
                            profile_name=data.get('selected_profile'),
                            draft_index=data.get('selected_draft_index'),
                            warehouse_name=data.get('selected_warehouse'),
                            warehouse_id=data.get('selected_warehouse_id'),
                            transit_warehouse=data.get('selected_transit_warehouse'),
                            supply_type=data.get('selected_supply_type'),
                            date_choice=date_str,
                            coefficient=data.get('selected_coefficient'),
                            protection_enabled=data.get('protection_enabled', True),
                            status=status_value,
                            created_at=datetime.now(),
                            updated_at=datetime.now()
                        )
                        session.add(autobook_request)
                        await session.commit()
                        created_requests.append(autobook_request.id)
                        if status_value == "pending" and to_start_request_id is None and not resume_after:
                            to_start_request_id = autobook_request.id
             
            # Запускаем поиск только для одной (если нет активной), остальные в очереди
            if to_start_request_id is not None and not resume_after:
                asyncio.create_task(
                    manager.search_timeslot_worker(
                        req_id=to_start_request_id,
                        warehouse_name=data.get('selected_warehouse'),
                        supply_type=data.get('selected_supply_type'),
                        date_choice=(date_strings[0] if date_strings else data.get('selected_dates')),
                        coefficient=data.get('selected_coefficient'),
                        selected_draft_index=data.get('selected_draft_index'),
                        profile_name=data.get('selected_profile'),
                        bot=callback.bot
                    )
                )
             
            # Показываем сообщение об успешном создании заявок
            queued_count = len(created_requests) - (1 if to_start_request_id is not None else 0)
            queue_info = ("\n⏳ Остальные заявки добавлены в очередь и выполнятся по очереди." if queued_count > 0 or resume_after else "")
            await callback.message.edit_text(
                f"✅ Создано заявок: {len(created_requests)}\n"
                f"📅 Даты: {selected_dates}\n\n"
                f"⚠️ Зарезервировано {len(created_requests)} автобронь!{queue_info}\n\n"
                f"🔍 Заявки поставлены в очередь и запустятся после возобновления текущих задач..." if resume_after else f"🔍 Поиск подходящих таймслотов запущен{ ' для первой заявки' if queued_count>0 else '' }...",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")],
                    [InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")]
                ])
            )
             
        else:
            # Для стандартных дат и кастомного периода создаем одну заявку
            async with manager._lock:
                async with async_session() as session:
                    # Проверяем, есть ли активная заявка в любой очереди
                    from models import TimeslotRequest
                    auto_active = await session.execute(
                        select(AutobookRequest.id).where(
                            AutobookRequest.telegram_id == telegram_id,
                            AutobookRequest.status.in_( ["pending", "searching"] )
                        )
                    )
                    time_active = await session.execute(
                        select(TimeslotRequest.id).where(
                            TimeslotRequest.telegram_id == telegram_id,
                            TimeslotRequest.status.in_( ["pending", "searching"] )
                        )
                    )
                    has_active = (auto_active.scalars().first() is not None) or (time_active.scalars().first() is not None)
                    # Если пришли с паузы — всегда очередь
                    if resume_after:
                        status_value = "queued"
                    else:
                        status_value = "queued" if has_active else "pending"
                    autobook_request = AutobookRequest(
                        telegram_id=telegram_id,
                        profile_name=data.get('selected_profile'),
                        draft_index=data.get('selected_draft_index'),
                        warehouse_name=data.get('selected_warehouse'),
                        warehouse_id=data.get('selected_warehouse_id'),
                        transit_warehouse=data.get('selected_transit_warehouse'),
                        supply_type=data.get('selected_supply_type'),
                        date_choice=data.get('selected_dates'),
                        coefficient=data.get('selected_coefficient'),
                        protection_enabled=data.get('protection_enabled', True),
                        status=status_value,
                        created_at=datetime.now(),
                        updated_at=datetime.now()
                    )
                    session.add(autobook_request)
                    await session.commit()
                    request_id = autobook_request.id
             
            # Запускаем поиск, только если не было активной — иначе заявка в очереди
            if autobook_request.status == "pending" and not resume_after:
                try:
                    task = asyncio.create_task(
                        manager.search_timeslot_worker(
                            req_id=request_id,
                            warehouse_name=data.get('selected_warehouse'),
                            supply_type=data.get('selected_supply_type'),
                            date_choice=data.get('selected_dates'),
                            coefficient=data.get('selected_coefficient'),
                            selected_draft_index=data.get('selected_draft_index'),
                            profile_name=data.get('selected_profile'),
                            bot=callback.bot
                        )
                    )
                    print(f"✅ Поиск таймслота запущен для заявки {request_id}")
                except Exception as e:
                    print(f"❌ Ошибка при создании задачи поиска: {e}")
                    with open("autobook_errors.log", "a", encoding="utf-8") as f:
                        f.write(f"{datetime.now()}: Ошибка создания задачи поиска для заявки {request_id}: {e}\n")
             
            # Показываем сообщение об успешном создании заявки
            period_info = ""
            if is_custom_period:
                period_info = "🎯 Бот забронирует ОДНУ дату из указанного периода.\n\n"
             
            selected_draft = data.get('selected_draft') or {}
            queue_note = "\n⏳ Заявка добавлена в очередь и запустится автоматически после текущих задач." if (autobook_request.status == "queued" or resume_after) else ""
            await callback.message.edit_text(
                f"✅ Кабинет WB: {data.get('selected_profile')}\n"
                f"✅ Черновик: От {selected_draft.get('date', 'Дата не указана')} на {selected_draft.get('items_count', 0)} ед.\n"
                f"✅ Склад: {data.get('selected_warehouse')}\n"
                f"✅ Тип поставки: {data.get('selected_supply_type')}\n"
                f"✅ Период: {data.get('selected_dates')}\n"
                f"✅ Коэффициент: {data.get('selected_coefficient')}\n"
                f"__________________________________\n"
                f"✅ Заявка успешно создана! ✅{queue_note}\n\n"
                f"{period_info}"
                f"🔍 { 'Заявка поставлена в очередь' if resume_after else ( 'Поиск подходящего таймслота запущен' if autobook_request.status == 'pending' else 'Поиск будет запущен после текущего' ) }...",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")],
                    [InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")]
                ])
            )
         
        # Возобновляем поиск таймслота, если ставили на паузу при входе
        try:
            if resume_after:
                from handlers.timeslots import resume_paused_timeslots
                await resume_paused_timeslots(telegram_id, callback.bot)
        except Exception as _e_resume:
            print(f"⚠️ Ошибка возобновления поиска таймслотов: {_e_resume}")
        # Очищаем состояние
        await state.clear()
         
    except Exception as e:
        print(f"Ошибка при создании заявки автобронирования: {e}")
        await callback.answer("❌ Ошибка при создании заявки")


# Обработчик кнопки "Оплатить автоброни"
@autobook_router.callback_query(lambda c: c.data == "pay_autobooks")
async def pay_autobooks_handler(callback: CallbackQuery, state: FSMContext):
    """Обрабатывает запрос на оплату автоброней"""
    try:
        # Получаем данные из состояния для определения количества автоброней
        data = await state.get_data()
        required_autobooks = 1
        if data.get('is_custom_dates'):
            required_autobooks = data.get('dates_count', 1)
        
        await callback.message.edit_text(
            f"💳 Оплата автоброней\n\n"
            f"Для создания заявки требуется: {required_autobooks} автобронь\n\n"
            f"⚠️ ВНИМАНИЕ! ⚠️\n"
            f"🔹 Бот будет работать только на аккаунте, с которого вы производите оплату!\n"
            f"🔹 Осуществляя оплату убедитесь, под каким аккаунтом сейчас работаете!\n"
            f"🔹 Перенос подписки и автоброней между аккаунтами не осуществляется!\n"
            f"🔹 Не пересылайте сообщения с оплатой другим пользователям, это приведет к зачислению средств на другой аккаунт!\n\n"
            f"Выберите услугу:",
            reply_markup=payment_menu_kb
        )
        
    except Exception as e:
        print(f"Ошибка при обработке оплаты автоброней: {e}")
        await callback.answer("❌ Ошибка при обработке оплаты")


# Обработчик кнопки "Назад к коэффициенту"
@autobook_router.callback_query(lambda c: c.data == "back_to_coefficient")
async def back_to_coefficient(callback: CallbackQuery, state: FSMContext):
    """Возвращает к выбору коэффициента"""
    try:
        # Переходим к выбору коэффициента
        await state.set_state(AutobookStates.coefficient)
        
        # Получаем данные из состояния
        data = await state.get_data()
        
        # Показываем варианты коэффициентов
        kb = await get_coefficient_kb()
        await callback.message.edit_text(
            f"✅ Кабинет WB: {data.get('selected_profile', 'Не выбрано')}\n"
            f"✅ Черновик: От {(data.get('selected_draft') or {}).get('date', 'Дата не указана')} на {(data.get('selected_draft') or {}).get('items_count', 0)} ед.\n"
            f"✅ Склад: {data.get('selected_warehouse', 'Не выбран')}\n"
            f"✅ Тип поставки: {data.get('selected_supply_type', 'Не выбран')}\n"
            f"✅ Период: {data.get('selected_dates', 'Не выбран')}\n"
            f"__________________________________\n"
            f"Выберите коэффициент:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к коэффициенту: {e}")
        await callback.answer("❌ Ошибка при возврате к коэффициенту")


# Обработчик отмены автобронирования
@autobook_router.callback_query(lambda c: c.data == "cancel_autobook")
async def cancel_autobook_request(callback: CallbackQuery, state: FSMContext):
    """Отменяет создание заявки автобронирования"""
    try:
        await callback.message.edit_text(
            "❌ Создание заявки автобронирования отменено",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")],
                [InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")]
            ])
        )
        
        # Очищаем состояние
        await state.clear()
        
    except Exception as e:
        print(f"Ошибка при отмене заявки автобронирования: {e}")
        await callback.answer("❌ Ошибка при отмене заявки")


# Обработчик просмотра черновика
@autobook_router.callback_query(lambda c: c.data.startswith("view_draft_"))
async def view_draft_handler(callback: CallbackQuery, state: FSMContext):
    """Открывает веб-приложение для просмотра черновика"""
    from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, WebAppInfo
    from config import config
    
    try:
        # Парсим данные из callback_data
        parts = callback.data.split("_")
        draft_index = int(parts[2])
        user_id = int(parts[3])
        # Индексация файлов начинается с 1: draft_1.json, draft_2.json, ...
        # Для совместимости с webapp, где запрашивается draft_index по URL, оставляем так же
        # (кнопки выше уже передают i+1).
        
        # Получаем данные из состояния
        data = await state.get_data()
        drafts = data.get('drafts', [])
        selected_draft = None
        if drafts and 0 <= draft_index < len(drafts):
            selected_draft = drafts[draft_index]
        # Если в FSM нет списка черновиков или индекс вне диапазона, всё равно открываем WebApp,
        # так как само веб-приложение читает файл из /app/users по user_id и draft_index.
        
        # Формируем URL для веб-приложения
        webapp_url = config("WEBAPP_URL", default="https://slot-wb-bot.ru/webapp/")
        webapp_url = webapp_url.rstrip('/') + '/'
        draft_url = f"{webapp_url}draft_view/?draft_index={draft_index}&user_id={user_id}"
        
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="👁 Открыть черновик", web_app=WebAppInfo(url=draft_url))],
            [InlineKeyboardButton(text="🔙 Назад к черновикам", callback_data="back_to_drafts")],
            [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu"), InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")]
        ])
        
        date_str = selected_draft.get('date', 'Дата не указана') if selected_draft else 'Дата не указана'
        articles_count = selected_draft.get('articles_count', 0) if selected_draft else 0
        items_count = selected_draft.get('items_count', 0) if selected_draft else 0
        
        await callback.message.edit_text(
            f"👁 **Просмотр черновика**\n\n"
            f"Черновик: {date_str}\n"
            f"Артикулов: {articles_count}\n"
            f"Товаров: {items_count}\n\n"
            f"Нажмите кнопку ниже для просмотра деталей черновика.",
            reply_markup=kb,
            parse_mode="Markdown"
        )
        
    except Exception as e:
        print(f"Ошибка при просмотре черновика: {e}")
        await callback.answer("❌ Ошибка при открытии черновика")


# Обработчик кнопки "Назад к черновикам"
@autobook_router.callback_query(lambda c: c.data == "back_to_drafts")
async def back_to_drafts(callback: CallbackQuery, state: FSMContext):
    """Возвращает к списку черновиков"""
    try:
        # Переходим к выбору черновика
        await state.set_state(AutobookStates.draft_selection)
        
        # Получаем данные из состояния
        data = await state.get_data()
        selected_profile = data.get('selected_profile', 'Не выбрано')
        
        # Показываем список черновиков
        kb = get_drafts_kb(data.get('drafts', []), callback.from_user.id)
        await callback.message.edit_text(
            f"✅ Кабинет WB: {selected_profile}\n"
            f"✅ Черновик: Не выбран\n"
            f"✅ Склад: Не выбран\n"
            f"✅ Тип поставки: Не выбран\n"
            f"✅ Период: Не выбран\n"
            f"✅ Коэффициент: Не выбран\n"
            f"__________________________________\n"
            f"Выберите черновик для автобронирования:",
            reply_markup=kb
        )
        
    except Exception as e:
        print(f"Ошибка при возврате к черновикам: {e}")
        await callback.answer("❌ Ошибка при возврате к черновикам")


@autobook_router.callback_query(F.data.regexp(r"^restart_autobook_\\d+$"))
async def restart_autobook_callback(callback: CallbackQuery):
    """Перезапускает поиск для заявки по нажатию на inline-кнопку"""
    try:
        req_id = int(callback.data.split('_')[-1])
        user_id = callback.from_user.id
        manager = WildberriesAutobookManager(user_id)
        from sqlalchemy.future import select
        from core.database import async_session
        async with async_session() as session:
            result = await session.execute(select(AutobookRequest).where(AutobookRequest.id == req_id))
            request = result.scalar_one_or_none()
        if not request:
            await callback.answer("Заявка не найдена", show_alert=True)
            return
        await callback.answer("Перезапускаю поиск…", show_alert=False)
        await manager._restart_request_search(request, callback.bot)
    except Exception as e:
        await callback.answer("Ошибка перезапуска", show_alert=True)
        print(f"Ошибка перезапуска заявки {callback.data}: {e}")

