import logging
import subprocess
import sys
import re

# Отключаем логирование Selenium
logging.getLogger('selenium').setLevel(logging.ERROR)
logging.getLogger('urllib3').setLevel(logging.ERROR)
logging.getLogger('selenium.webdriver.remote.remote_connection').setLevel(logging.ERROR)
logging.getLogger('undetected_chromedriver').setLevel(logging.ERROR)

import os
import asyncio
import json
from datetime import datetime, timedelta
from sqlalchemy import select
from core.database import async_session
from models import User
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, BufferedInputFile
from aiogram.fsm.context import FSMContext
from keyboards import get_main_menu_kb
import random
import string
from PIL import Image, ImageDraw, ImageFont
import io
import asyncio
import undetected_chromedriver as uc
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from states import AuthStates
from services import save_wb_session, get_wb_session
from sqlalchemy.ext.asyncio import AsyncSession
import time
import os
import json
from core.database import async_session
import tempfile
import uuid
import shutil

auth_router = Router()

def check_chrome_installed():
    """Проверяет установлен ли Chrome в системе"""
    try:
        # Проверяем наличие Chrome
        result = subprocess.run(['which', 'google-chrome'], capture_output=True, text=True)
        if result.returncode == 0:
            return True
        
        result = subprocess.run(['which', 'chrome'], capture_output=True, text=True)
        if result.returncode == 0:
            return True
            
        result = subprocess.run(['which', 'chromium-browser'], capture_output=True, text=True)
        if result.returncode == 0:
            return True
            
        return False
    except Exception:
        return False

def get_chrome_version():
    """Получает версию Chrome"""
    try:
        result = subprocess.run(['google-chrome', '--version'], capture_output=True, text=True)
        if result.returncode == 0:
            # Извлекаем номер версии из вывода
            version_text = result.stdout.strip()
            if 'Google Chrome' in version_text:
                version = version_text.split()[-1].split('.')[0]
                return int(version)
        return 138
    except Exception:
        return 138

def setup_chromedriver_cache():
    """Настраивает кэш для ChromeDriver"""
    try:
        cache_dir = os.path.expanduser("~/.cache/chromedriver")
        os.makedirs(cache_dir, exist_ok=True)
        
        os.environ['CHROMEDRIVER_CACHE_DIR'] = cache_dir
        
        print(f"ChromeDriver кэш настроен в: {cache_dir}")
        return cache_dir
    except Exception as e:
        print(f"Ошибка настройки кэша ChromeDriver: {e}")
        return None

class WildberriesAuthManager:
    """Менеджер авторизации WB с сохранением сессий"""
    
    def __init__(self, user_id: int, base_path: str = "./wb_sessions"):
        self.user_id = user_id
        self.base_path = base_path
        self.profile_path = os.path.join(base_path, f"user_{user_id}")
        self.driver = None
        self.keepalive_task = None
        
        if not os.path.exists(self.profile_path):
            os.makedirs(self.profile_path)
    
    def _unlock_chrome_profile(self):
        """Удаляет lock-файлы и убивает висящие процессы Chrome для user-data-dir"""
        try:
            lock_names = [
                'SingletonLock', 'SingletonCookie', 'SingletonSocket', 'SingletonDead',
                'LOCK', '.org.chromium.Chromium.*'
            ]
            for name in lock_names:
                for candidate in os.listdir(self.profile_path):
                    if candidate.startswith('Singleton') or candidate == 'LOCK':
                        try:
                            os.remove(os.path.join(self.profile_path, candidate))
                        except Exception:
                            pass
            try:
                subprocess.run([
                    'bash','-lc', f"pkill -f -- '--user-data-dir={self.profile_path}' || true"
                ], check=False)
            except Exception:
                pass
        except Exception as e:
            print(f"⚠️ Ошибка при разблокировке профиля Chrome: {e}")

    async def get_driver(self):
        if self.driver:
            try:
                self.driver.current_url
                print("Переиспользуем существующий драйвер для работы с черновиками.")
                return self.driver
            except Exception:
                print("Существующий драйвер 'умер', создаем новый.")
                self.driver = None

        print(f"Создаем чистый драйвер и внедряем сессию для user_id={self.user_id}")
        
        from core.redis_client import get_redis
        redis = await get_redis()
        session_key = f"wb_session:{self.user_id}"
        session_json = await redis.get(session_key)
        
        if not session_json:
            print(f"Сессия для user_id={self.user_id} не найдена в Redis.")
            # Фолбэк для первичной авторизации: открываем страницу логина без падения
            self.create_driver()
            if not self.driver:
                raise Exception("Не удалось создать Chrome драйвер для авторизации.")
            try:
                self.driver.get("https://seller-auth.wildberries.ru/")
            except Exception:
                pass
            await asyncio.sleep(2)
            return self.driver
            
        session_data = json.loads(session_json)
        cookies = session_data.get("cookies", [])
        local_storage = session_data.get("localStorage", {})
        
        clean_driver = self.create_driver()
        if not clean_driver:
            raise Exception("Не удалось создать чистый Chrome драйвер для работы с черновиками.")

        print("💉 DRAFTS: Внедряем сессию в чистый браузер...")
        clean_driver.get("https://seller.wildberries.ru/login/ru") 
        await asyncio.sleep(2)

        if local_storage:
            for key, value in local_storage.items():
                clean_driver.execute_script(f"window.localStorage.setItem(arguments[0], arguments[1]);", key, value)
        
        for cookie in cookies:
            if 'expiry' in cookie: cookie['expiry'] = int(cookie['expiry'])
            if 'sameSite' not in cookie or cookie['sameSite'] not in ["Strict", "Lax", "None"]: cookie.pop('sameSite', None)
            try:
                clean_driver.add_cookie(cookie)
            except Exception as e:
                print(f"Не удалось добавить куки: {cookie}. Ошибка: {e}")
        
        clean_driver.refresh()
        await asyncio.sleep(3)

        current_url = clean_driver.current_url
        if "login" in current_url or "auth" in current_url:
            clean_driver.save_screenshot(f"drafts_session_fail_{self.user_id}.png")
            clean_driver.quit()
            raise Exception("Внедрение сессии не удалось, сайт перенаправил на страницу логина.")

        print("Драйвер с валидной сессией готов.")
        self.driver = clean_driver
        return self.driver

    
    def create_driver(self):
        """Создает новый UC драйвер с постоянным профилем"""
        if not check_chrome_installed():
            print("Chrome не найден в системе. Установите Google Chrome.")
            return None
        
        setup_chromedriver_cache()
        
        chrome_version = get_chrome_version()
        print(f"✅ Создаем Chrome драйвер для пользователя {self.user_id}...")
        print(f"🔧 Версия Chrome: {chrome_version}")
        print(f"🔧 DISPLAY: {os.environ.get('DISPLAY', 'не установлен')}")
        
        # Разблокируем профиль перед стартом
        self._unlock_chrome_profile()
        
        try:
            # Создаем новые опции для каждой попытки
            options = uc.ChromeOptions()
            
            # Постоянный профиль для сохранения сессии
            options.add_argument(f"--user-data-dir={self.profile_path}")
            options.add_argument("--profile-directory=Default")
            
            # Основные настройки для стабильности
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--disable-blink-features=AutomationControlled")
            
            # Настройки для работы в Docker контейнере
            options.add_argument("--headless=new")
            options.add_argument("--disable-gpu")
            options.add_argument("--disable-extensions")
            options.add_argument("--disable-plugins")
            options.add_argument("--disable-web-security")
            options.add_argument("--allow-running-insecure-content")
            options.add_argument("--disable-features=VizDisplayCompositor")
            options.add_argument("--no-first-run")
            options.add_argument("--no-default-browser-check")
            options.add_argument("--disable-default-apps")
            options.add_argument("--disable-background-mode")
            options.add_argument("--disable-background-networking")
            options.add_argument("--disable-sync")
            options.add_argument("--disable-background-timer-throttling")
            options.add_argument("--disable-backgrounding-occluded-windows")
            options.add_argument("--disable-renderer-backgrounding")
            options.add_argument("--disable-features=TranslateUI")
            options.add_argument("--disable-ipc-flooding-protection")
            options.add_argument("--disable-setuid-sandbox")
            
            # Размер окна для headless
            options.add_argument("--window-size=1024,768")
            
            # Включаем Xvfb, если указано в окружении
            if os.environ.get("USE_XVFB", "0") == "1":
                options.add_argument("--display=:99")
            
            # Дополнительные настройки для стабильности
            options.add_argument("--disable-background-media-suspend")
            options.add_argument("--disable-component-extensions-with-background-pages")
            options.add_argument("--disable-domain-reliability")
            options.add_argument("--disable-features=AudioServiceOutOfProcess")
            options.add_argument("--disable-hang-monitor")
            options.add_argument("--disable-prompt-on-repost")
            options.add_argument("--disable-sync-preferences")
            options.add_argument("--disable-threaded-animation")
            options.add_argument("--disable-threaded-scrolling")
            options.add_argument("--disable-web-resources")
            options.add_argument("--disable-client-side-phishing-detection")
            options.add_argument("--disable-component-update")
            options.add_argument("--disable-extensions-except")
            options.add_argument("--disable-logging")
            options.add_argument("--disable-print-preview")
            options.add_argument("--disable-xss-auditor")
            options.add_argument("--disable-software-rasterizer")
            
            # Разрешаем Chrome самому выбрать свободный порт DevTools
            options.add_argument("--remote-debugging-port=0")
            
            print(f"🔧 Создаем Chrome драйвер с опциями...")
            
            self.driver = uc.Chrome(
                options=options,
                version_main=chrome_version,
                use_subprocess=True,
                driver_executable_path=None
            )
            # Быстрый пинг JS, чтобы убедиться, что драйвер жив (актуально при повторном создании)
            try:
                _ = self.driver.execute_script("return 1+1;")
            except Exception as ping_e:
                print(f"⚠️ Новый драйвер не отвечает на JS, пересоздаём драйвер: {ping_e}")
                try:
                    self.driver.quit()
                except Exception:
                    pass
                self._unlock_chrome_profile()
                self.driver = uc.Chrome(
                    options=options,
                    version_main=chrome_version,
                    use_subprocess=True,
                    driver_executable_path=None
                )
            try:
                self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            except Exception as _e_exec:
                print(f"⚠️ Не удалось выполнить инициализационный скрипт webdriver override: {_e_exec}")
            print(f"✅ Chrome драйвер успешно создан")
            return self.driver
            
        except Exception as e:
            print(f"❌ Ошибка создания Chrome драйвера: {e}")
            print(f"🔧 Попробуем создать драйвер с дополнительными опциями...")
            
            try:
                # Создаем новые опции для второй попытки
                options2 = uc.ChromeOptions()
                
                # Базовые настройки
                options2.add_argument(f"--user-data-dir={self.profile_path}")
                options2.add_argument("--profile-directory=Default")
                options2.add_argument("--no-sandbox")
                options2.add_argument("--disable-dev-shm-usage")
                options2.add_argument("--headless")
                options2.add_argument("--disable-gpu")
                options2.add_argument("--disable-extensions")
                options2.add_argument("--disable-web-security")
                options2.add_argument("--disable-features=VizDisplayCompositor")
                options2.add_argument("--no-first-run")
                options2.add_argument("--no-default-browser-check")
                options2.add_argument("--disable-default-apps")
                options2.add_argument("--disable-background-mode")
                options2.add_argument("--disable-sync")
                options2.add_argument("--disable-setuid-sandbox")
                options2.add_argument("--disable-background-timer-throttling")
                options2.add_argument("--disable-backgrounding-occluded-windows")
                options2.add_argument("--disable-renderer-backgrounding")
                options2.add_argument("--disable-features=TranslateUI")
                options2.add_argument("--disable-ipc-flooding-protection")
                options2.add_argument("--display=:99")
                options2.add_argument("--window-size=1024,768")
                options2.add_argument("--disable-blink-features=AutomationControlled")
                options2.add_argument("--remote-debugging-port=0")
                
                print(f"🔧 Создаем Chrome драйвер с минимальными опциями...")
                
                self._unlock_chrome_profile()
                self.driver = uc.Chrome(
                    options=options2,
                    version_main=chrome_version,
                    use_subprocess=True,
                    driver_executable_path=None
                )
                # Быстрый пинг JS, чтобы убедиться, что драйвер жив
                try:
                    _ = self.driver.execute_script("return 1+1;")
                except Exception as ping_e2:
                    print(f"⚠️ Новый драйвер (вторая попытка) не отвечает на JS, пересоздаём драйвер: {ping_e2}")
                    try:
                        self.driver.quit()
                    except Exception:
                        pass
                    self._unlock_chrome_profile()
                    self.driver = uc.Chrome(
                        options=options2,
                        version_main=chrome_version,
                        use_subprocess=True,
                        driver_executable_path=None
                    )
                try:
                    self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                except Exception as _e_exec2:
                    print(f"⚠️ Не удалось выполнить инициализационный скрипт webdriver override: {_e_exec2}")
                print(f"✅ Chrome драйвер создан с дополнительными опциями")
                return self.driver
                
            except Exception as e2:
                print(f"❌ Вторая попытка создания драйвера тоже не удалась: {e2}")
                print(f"🔧 Попробуем создать драйвер без undetected-chromedriver...")
                
                try:
                    from selenium import webdriver
                    from selenium.webdriver.chrome.options import Options
                    
                    chrome_options = Options()
                    chrome_options.add_argument("--no-sandbox")
                    chrome_options.add_argument("--disable-dev-shm-usage")
                    chrome_options.add_argument("--headless")
                    chrome_options.add_argument("--disable-gpu")
                    chrome_options.add_argument("--display=:99")
                    chrome_options.add_argument("--window-size=1024,768")
                    chrome_options.add_argument(f"--user-data-dir={self.profile_path}")
                    chrome_options.add_argument("--profile-directory=Default")
                    chrome_options.add_argument("--remote-debugging-port=0")
                    
                    print(f"🔧 Создаем стандартный Chrome драйвер...")
                    
                    self._unlock_chrome_profile()
                    self.driver = webdriver.Chrome(options=chrome_options)
                    try:
                        self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
                    except Exception as _e_exec3:
                        print(f"⚠️ Не удалось выполнить инициализационный скрипт webdriver override: {_e_exec3}")
                    print(f"✅ Стандартный Chrome драйвер создан")
                    return self.driver
                    
                except Exception as e3:
                    print(f"❌ Третья попытка создания драйвера тоже не удалась: {e3}")
                    return None
    
    def restore_session_from_backup(self):
        """Восстанавливает cookies и localStorage из session_backup.json в текущий драйвер"""
        try:
            session_file = os.path.join(self.profile_path, "session_backup.json")
            if not os.path.exists(session_file):
                return False
            with open(session_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            cookies = data.get('cookies') or []
            local_storage = data.get('localStorage') or {}
            target_url = data.get('current_url') or "https://seller.wildberries.ru/"
            # Открываем страницу домена для добавления cookies
            try:
                self.driver.get(target_url)
            except Exception:
                try:
                    self.driver.get("https://seller.wildberries.ru/")
                except Exception:
                    pass
            # Добавляем cookies
            try:
                allowed_keys = {"name","value","path","domain","secure","httpOnly","expiry","sameSite"}
                for cookie in cookies:
                    if not isinstance(cookie, dict):
                        continue
                    name = cookie.get("name")
                    value = cookie.get("value")
                    if not name or value is None:
                        continue
                    sanitized = {k: cookie[k] for k in allowed_keys if k in cookie}
                    try:
                        self.driver.add_cookie(sanitized)
                    except Exception:
                        continue
            except Exception:
                pass
            # Восстанавливаем localStorage
            try:
                for key, value in (local_storage or {}).items():
                    try:
                        self.driver.execute_script("window.localStorage.setItem(arguments[0], arguments[1]);", key, value)
                    except Exception:
                        pass
            except Exception:
                pass
            try:
                self.driver.refresh()
            except Exception:
                pass
            return True
        except Exception as e:
            print(f"Ошибка восстановления сессии из бэкапа: {e}")
            return False

    async def check_existing_session(self):
        """Проверяет существующую сессию"""
        if not self.driver:
            await self.get_driver()
        
        try:
            self.driver.get("https://seller-auth.wildberries.ru/")
            await asyncio.sleep(3)
            
            current_url = self.driver.current_url
            
            # Если не перенаправило на логин - сессия активна
            if "login" not in current_url and "seller-auth.wildberries.ru" in current_url:
                # Запускаем keepalive в фоне
                try:
                    await self.start_keepalive()
                except Exception:
                    pass
                return True
            
            return False
                
        except Exception as e:
            print(f"Ошибка проверки сессии: {e}")
            return False
    
    async def start_auth_process(self, phone: str, telegram_message=None):
        """Начинает процесс авторизации"""
        if not self.driver:
            await self.get_driver()
        
        # Флаг для отслеживания отправленных сообщений о блокировке
        block_message_sent = False
        
        try:
            try:
                self.driver.get("https://seller-auth.wildberries.ru/")
                await asyncio.sleep(3)
            except Exception as nav_e:
                if "Connection refused" in str(nav_e) or "Max retries exceeded" in str(nav_e) or "Failed to establish a new connection" in str(nav_e):
                    print(f"⚠️ Навигация не удалась из-за разрыва соединения с драйвером. Пересоздаём драйвер и повторяем: {nav_e}")
                    try:
                        self.close_driver()
                    except Exception:
                        pass
                    self.driver = None
                    await self.get_driver()
                    self.driver.get("https://seller-auth.wildberries.ru/")
                    await asyncio.sleep(3)
                else:
                    raise
            
            # Ждем загрузку поля телефона
            phone_input = WebDriverWait(self.driver, 15).until(
                EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="phone-input"]'))
            )
            
            # Очищаем и вводим телефон
            phone_input.clear()
            await asyncio.sleep(1)
            phone_input.send_keys(phone[2:])
            
            await asyncio.sleep(2)
            phone_input.send_keys(Keys.RETURN)
            
            await asyncio.sleep(5)
            
            # СНАЧАЛА пытаемся найти поля для ввода SMS кода
            try:
                early_sms_inputs = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'input[data-testid="sms-code-input"]'))
                )
            except Exception:
                early_sms_inputs = []
            if not early_sms_inputs:
                fallback_selectors = [
                    'input[name*="sms"][name*="code"]',
                    'input[autocomplete="one-time-code"]',
                    'input[type="tel"]',
                    'input[placeholder*="код"]',
                    'input[placeholder*="Code"]',
                    'input[name*="otp"]'
                ]
                for sel in fallback_selectors:
                    try:
                        elems = self.driver.find_elements(By.CSS_SELECTOR, sel)
                        if elems:
                            early_sms_inputs = elems
                            break
                    except Exception:
                        continue
            if early_sms_inputs:
                return early_sms_inputs
            
            try:
                error_element = WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'span.Text-HhXTJ17s7D.Text--size-m-ENSgsFb69I.Text--color-White-K-stXP8yHI'))
                )
                
                if error_element:
                    error_text = error_element.text.strip()
                    print(f"Найдена ошибка авторизации: {error_text}")
                    if ("The code request is possible via" in error_text or 
                        "повторите авторизацию" in error_text.lower() or
                        "код можно запросить через" in error_text.lower() or
                        "попробуйте позже" in error_text.lower() or
                        "hours" in error_text.lower() or
                        "minutes" in error_text.lower()):
                        # Извлекаем время блокировки
                        time_match = re.search(r'(\d+)\s*(seconds?|секунд|минут?|часов?|hours?|minutes?)', error_text, re.IGNORECASE)
                        if time_match:
                            seconds = int(time_match.group(1))
                            minutes = seconds // 60
                            remaining_seconds = seconds % 60
                            
                            if minutes > 0:
                                time_str = f"{minutes} мин {remaining_seconds} сек"
                            else:
                                time_str = f"{seconds} сек"
                        else:
                            hours_match = re.search(r'(\d+)\s*hours?', error_text, re.IGNORECASE)
                            minutes_match = re.search(r'(\d+)\s*minutes?', error_text, re.IGNORECASE)
                            
                            if hours_match and minutes_match:
                                hours = int(hours_match.group(1))
                                minutes = int(minutes_match.group(1))
                                time_str = f"{hours} ч {minutes} мин"
                            elif hours_match:
                                hours = int(hours_match.group(1))
                                time_str = f"{hours} ч"
                            elif minutes_match:
                                minutes = int(minutes_match.group(1))
                                time_str = f"{minutes} мин"
                            else:
                                time_str = "неизвестное время"
                        
                        print(f"Обнаружена блокировка авторизации на {time_str}")
                        
                        if telegram_message and not block_message_sent:
                            await telegram_message.answer(f"⚠️ Блокировка авторизации\n\nПовторите авторизацию через {time_str}")
                            block_message_sent = True
                        
                        raise Exception(f"BLOCKED_AUTH: Повторите авторизацию через {time_str}")
            except Exception as e:
                if "BLOCKED_AUTH:" in str(e):
                    raise e
                print("Элемент ошибки блокировки не найден, продолжаем авторизацию")
            
            # Дополнительная проверка на другие возможные селекторы ошибок
            try:
                error_selectors = [
                    'span.Text-HhXTJ17s7D.Text--size-m-ENSgsFb69I.Text--color-White-K-stXP8yHI',
                    '.FormPhoneInputBorderless__error-fWDiaZx8UW',
                    '[data-testid="error-message"]',
                    '.error-message',
                    '.form-error',
                    '.phone-error',
                    'span[class*="Text"]'
                ]
                
                for selector in error_selectors:
                    try:
                        error_elem = self.driver.find_element(By.CSS_SELECTOR, selector)
                        if error_elem and error_elem.text.strip():
                            error_text = error_elem.text.strip()
                            print(f"Найдена ошибка через селектор {selector}: {error_text}")
                            
                            # Проверяем на блокировку
                            if ("seconds" in error_text.lower() or 
                                "секунд" in error_text.lower() or
                                "минут" in error_text.lower() or
                                "часов" in error_text.lower() or
                                "hours" in error_text.lower() or
                                "minutes" in error_text.lower()):
                                
                                # Пробуем извлечь часы и минуты отдельно
                                hours_match = re.search(r'(\d+)\s*hours?', error_text, re.IGNORECASE)
                                minutes_match = re.search(r'(\d+)\s*minutes?', error_text, re.IGNORECASE)
                                
                                if hours_match and minutes_match:
                                    hours = int(hours_match.group(1))
                                    minutes = int(minutes_match.group(1))
                                    time_str = f"{hours} ч {minutes} мин"
                                elif hours_match:
                                    hours = int(hours_match.group(1))
                                    time_str = f"{hours} ч"
                                elif minutes_match:
                                    minutes = int(minutes_match.group(1))
                                    time_str = f"{minutes} мин"
                                else:
                                    time_match = re.search(r'(\d+)\s*(seconds?|секунд|минут?|часов?)', error_text, re.IGNORECASE)
                                    if time_match:
                                        seconds = int(time_match.group(1))
                                        minutes = seconds // 60
                                        remaining_seconds = seconds % 60
                                        
                                        if minutes > 0:
                                            time_str = f"{minutes} мин {remaining_seconds} сек"
                                        else:
                                            time_str = f"{seconds} сек"
                                    else:
                                        time_str = "неизвестное время"
                                
                                print(f"Обнаружена блокировка авторизации на {time_str}")
                                
                                # Отправляем сообщение пользователю в Telegram только один раз
                                if telegram_message and not block_message_sent:
                                    await telegram_message.answer(f"⚠️ Блокировка авторизации\n\nПовторите авторизацию через {time_str}")
                                    block_message_sent = True
                                
                                raise Exception(f"BLOCKED_AUTH: Повторите авторизацию через {time_str}")
                    except:
                        continue
                        
            except Exception as e:
                if "BLOCKED_AUTH:" in str(e):
                    raise e
                print("Дополнительная проверка ошибок не выявила блокировки")
            
            # Выводим все элементы с текстом для отладки и проверяем возможную блокировку
            try:
                all_elements = self.driver.find_elements(By.XPATH, "//*[contains(text(), 'seconds') or contains(text(), 'секунд') or contains(text(), 'минут') or contains(text(), 'часов') or contains(text(), 'hours') or contains(text(), 'minutes')]")
                for elem in all_elements:
                    if elem.text.strip():
                        print(f"Найден элемент с временем: {elem.text.strip()}")
                        
                        # Проверяем, не является ли это блокировкой
                        error_text = elem.text.strip()
                        if ("seconds" in error_text.lower() or 
                            "секунд" in error_text.lower() or
                            "минут" in error_text.lower() or
                            "часов" in error_text.lower() or
                            "hours" in error_text.lower() or
                            "minutes" in error_text.lower()):
                            
                            # Пробуем извлечь часы и минуты отдельно
                            hours_match = re.search(r'(\d+)\s*hours?', error_text, re.IGNORECASE)
                            minutes_match = re.search(r'(\d+)\s*minutes?', error_text, re.IGNORECASE)
                            
                            if hours_match and minutes_match:
                                hours = int(hours_match.group(1))
                                minutes = int(minutes_match.group(1))
                                time_str = f"{hours} ч {minutes} мин"
                            elif hours_match:
                                hours = int(hours_match.group(1))
                                time_str = f"{hours} ч"
                            elif minutes_match:
                                minutes = int(minutes_match.group(1))
                                time_str = f"{minutes} мин"
                            else:
                                time_match = re.search(r'(\d+)\s*(seconds?|секунд|минут?|часов?)', error_text, re.IGNORECASE)
                                if time_match:
                                    seconds = int(time_match.group(1))
                                    minutes = seconds // 60
                                    remaining_seconds = seconds % 60
                                    
                                    if minutes > 0:
                                        time_str = f"{minutes} мин {remaining_seconds} сек"
                                    else:
                                        time_str = f"{seconds} сек"
                                else:
                                    time_str = "неизвестное время"
                            
                            print(f"Обнаружена блокировка авторизации через XPath на {time_str}")
                            
                            # Отправляем сообщение пользователю в Telegram только один раз
                            if telegram_message and not block_message_sent:
                                await telegram_message.answer(f"⚠️ Блокировка авторизации\n\nПовторите авторизацию через {time_str}")
                                block_message_sent = True
                            
                            raise Exception(f"BLOCKED_AUTH: Повторите авторизацию через {time_str}")
            except Exception as e:
                if "BLOCKED_AUTH:" in str(e):
                    raise e
                pass
            
            # Ищем поля для ввода SMS кода, если не было блокировки (повторная попытка)
            if not block_message_sent:
                try:
                    sms_inputs = WebDriverWait(self.driver, 15).until(
                        EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'input[data-testid="sms-code-input"]'))
                    )
                except Exception:
                    sms_inputs = []
                if not sms_inputs:
                    fallback_selectors = [
                        'input[name*="sms"][name*="code"]',
                        'input[autocomplete="one-time-code"]',
                        'input[type="tel"]',
                        'input[placeholder*="код"]',
                        'input[placeholder*="Code"]',
                        'input[name*="otp"]'
                    ]
                    for sel in fallback_selectors:
                        try:
                            elems = self.driver.find_elements(By.CSS_SELECTOR, sel)
                            if elems:
                                sms_inputs = elems
                                break
                        except Exception:
                            continue
                if not sms_inputs:
                    # Последний фолбэк по XPath
                    try:
                        sms_inputs = self.driver.find_elements(By.XPATH, "//input[@type='tel' or contains(translate(@placeholder,'КОД','код'),'код') or contains(@name,'code') or contains(@name,'otp')]")
                    except Exception:
                        sms_inputs = []
                if not sms_inputs:
                    raise Exception("SMS поля не найдены")
                return sms_inputs
            else:
                return None
            
        except Exception as e:
            print(f"Ошибка в процессе авторизации: {e}")
            return None
    
    async def complete_auth(self, sms_code: str, sms_inputs):
        try:
            sms_inputs[0].click()
            await asyncio.sleep(0.5)
            sms_inputs[0].send_keys(sms_code)

            await asyncio.sleep(8)

            current_url = self.driver.current_url

            if "seller.wildberries.ru" in current_url and "login" not in current_url:
                print(f"✅ Авторизация для user_id={self.user_id} успешна. Собираем сессию...")

                session_data = await self.save_additional_session_data()

                if not session_data.get('cookies') or not session_data.get('localStorage'):
                    print("Не удалось собрать данные сессии (куки или localStorage).")
                    return False

                session_json = json.dumps(session_data)

                from core.redis_client import get_redis
                redis = await get_redis()
                session_key = f"wb_session:{self.user_id}"
                await redis.set(session_key, session_json, ex=timedelta(days=7))
                print(f"Сессия для user_id={self.user_id} сохранена в Redis. Ключ: {session_key}")
                
                try:
                    await self.start_keepalive()
                except Exception:
                    pass
                return True

            return False

        except Exception as e:
            print(f"Ошибка завершения авторизации: {e}")
            return False
    
    async def save_additional_session_data(self):
        """Сохраняет дополнительные данные сессии"""
        try:
            cookies = self.driver.get_cookies()
            local_storage = self.driver.execute_script(
                "let items = {}; for (let i = 0; i < localStorage.length; i++) { "
                "let k = localStorage.key(i); items[k] = localStorage.getItem(k); } return items;"
            )
            session_storage = self.driver.execute_script(
                "let items = {}; for (let i = 0; i < sessionStorage.length; i++) { "
                "let k = sessionStorage.key(i); items[k] = sessionStorage.getItem(k); } return items;"
            )
            
            session_data = {
                'cookies': cookies,
                'localStorage': local_storage,
                'sessionStorage': session_storage,
                'current_url': self.driver.current_url
            }
            
            # Сохраняем в файл как backup
            session_file = os.path.join(self.profile_path, "session_backup.json")
            with open(session_file, 'w', encoding='utf-8') as f:
                json.dump(session_data, f, ensure_ascii=False, indent=2)
            
            return session_data
            
        except Exception as e:
            print(f"Ошибка сохранения данных сессии: {e}")
            return {}
    
    async def get_profiles(self, callback=None):
        """Получает список доступных профилей"""
        try:
            # Убеждаемся, что у нас есть драйвер
            if not self.driver:
                print("🔧 Драйвер не инициализирован, создаем новый...")
                if callback:
                    try:
                        await callback.message.edit_text("🔧 Инициализируем браузер...")
                    except:
                        pass
                await self.get_driver()
            
            if not self.driver:
                print("❌ Не удалось получить драйвер для получения профилей")
                return ["Ошибка получения профилей"]
            
            # Проверяем, что драйвер работает
            try:
                current_url = self.driver.current_url
                print(f"🔍 Текущий URL: {current_url}")
            except Exception as e:
                print(f"❌ Драйвер не работает: {e}")
                # Пробуем создать новый драйвер
                self.driver = None
                await self.get_driver()
                if not self.driver:
                    return ["Ошибка получения профилей"]
            
            # Пытаемся убедиться, что сессия валидна
            try:
                await self.ensure_session_valid()
                await self.start_keepalive()
            except Exception:
                pass
            
            # Переходим на главную страницу WB...
            if callback:
                try:
                    await callback.message.edit_text("🌐 Открываем WB Партнеры...")
                except:
                    pass
            self.driver.get("https://seller.wildberries.ru/")
            await asyncio.sleep(3)
            
            # Закрываем баннер cookies, если мешает
            try:
                self.accept_cookies_banner()
            except Exception:
                pass
            
            # Проверяем, что мы авторизованы
            current_url = self.driver.current_url
            print(f"🔍 URL после перехода: {current_url}")
            if "login" in current_url or "auth" in current_url:
                print("❌ Пользователь не авторизован")
                return ["Требуется авторизация"]
            
            print("🔍 Ищем десктопную кнопку профиля...")
            try:
                from selenium.webdriver.common.action_chains import ActionChains
                actions = ActionChains(self.driver)
                chips_button = None
                try:
                    chips_button = WebDriverWait(self.driver, 5).until(
                        EC.element_to_be_clickable((By.CSS_SELECTOR, "[data-testid='desktop-profile-select-button-chips-component']"))
                    )
                except Exception:
                    chips_button = None
                if chips_button:
                    actions.move_to_element(chips_button).pause(0.5).perform()
                else:
                    # Фолбэк: наводим на блок текста чипса без клика
                    chips_text = WebDriverWait(self.driver, 8).until(
                        EC.presence_of_element_located((By.XPATH, "//div[contains(@class,'chips_Chips__text__')]"))
                    )
                    actions.move_to_element(chips_text).pause(0.5).perform()
                    try:
                        chips_text.click()
                    except Exception:
                        pass
                await asyncio.sleep(1.2)
                
                # Ждем контейнер дропдауна и UL списка поставщиков
                try:
                    dropdown = WebDriverWait(self.driver, 8).until(
                        EC.presence_of_element_located((By.XPATH, "//div[contains(@class,'DesktopProfileSelect__dropdown') or contains(@class,'desktop-profile-select_DesktopProfileSelect__dropdown') or contains(@class,'DesktopProfileSelect--dropdown')]"))
                    )
                except Exception:
                    dropdown = WebDriverWait(self.driver, 8).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, "div[class*='DesktopProfileSelect']"))
                    )
                # Ищем UL списка поставщиков разными способами
                try:
                    suppliers_ul = WebDriverWait(dropdown, 8).until(
                        EC.presence_of_element_located((By.XPATH, ".//ul[contains(@class,'suppliers-list_SuppliersList--is-new__list') or contains(@class,'SuppliersList--is-new__list') or contains(@class,'SuppliersList__list') or contains(@class,'suppliers-list')]") )
                    )
                except Exception:
                    suppliers_ul = dropdown
                # Находим элементы списка
                items = []
                try:
                    items = suppliers_ul.find_elements(By.XPATH, ".//li[contains(@class,'SuppliersList') or contains(@class,'suppliers-list') or @role='option']")
                except Exception:
                    try:
                        items = suppliers_ul.find_elements(By.TAG_NAME, "li")
                    except Exception:
                        items = []
                 
                profiles = []
                for li in items:
                    try:
                        # Робастный селектор для названия поставщика
                        name = ""
                        try:
                            name_span = li.find_element(By.CSS_SELECTOR, "span[class*='Text--body-m-bold']")
                            name = name_span.text.strip()
                        except Exception:
                            try:
                                name_span = li.find_element(By.XPATH, ".//span[contains(@class,'text_Text--body-m-bold') or contains(@class,'Text--body-m-bold') or @data-name='Text']")
                                name = name_span.text.strip()
                            except Exception:
                                # Фолбэк: берём текст всего элемента
                                name = li.text.strip()
                        if name:
                            profiles.append(name)
                    except Exception:
                        continue
                
                if profiles:
                    print(f"✅ Найдено {len(profiles)} профилей (dropdown)")
                    if callback:
                        try:
                            await callback.message.edit_text(f"✅ Найдено {len(profiles)} профилей")
                        except:
                            pass
                    return profiles
                else:
                    print("❌ Профили не найдены в dropdown")
            except Exception as e:
                print(f"⚠️ Десктопный формат не найден/не кликабелен: {e}")
            
            # Сохраняем отладочную информацию если не удалось
            try:
                self.driver.save_screenshot(f"debug_profile_button_{self.user_id}.png")
                print(f"📸 Скриншот сохранен: debug_profile_button_{self.user_id}.png")
                html_content = self.driver.page_source
                with open(f"debug_profile_button_{self.user_id}.html", "w", encoding="utf-8") as f:
                    f.write(html_content)
                print(f"📄 HTML сохранен: debug_profile_button_{self.user_id}.html")
                all_buttons = self.driver.find_elements(By.TAG_NAME, "button")
                print(f"🔍 Найдено кнопок на странице: {len(all_buttons)}")
                for i, btn in enumerate(all_buttons[:10]):
                    try:
                        text = btn.text.strip()
                        classes = btn.get_attribute("class")
                        testid = btn.get_attribute("data-testid")
                        print(f"  Кнопка {i+1}: text='{text}', class='{classes}', testid='{testid}'")
                    except:
                        pass
            except Exception as e:
                print(f"⚠️ Ошибка сохранения отладочной информации: {e}")
            return ["Кнопка профиля не найдена"]
            
        except Exception as e:
            print(f"❌ Ошибка получения профилей: {e}")
            return ["Ошибка получения профилей"]
                
    
    def close_driver(self):
        """Закрывает драйвер"""
        if self.driver:
            try:
                self.driver.quit()
            except:
                pass
            self.driver = None
        # Останавливаем keep-alive
        try:
            if self.keepalive_task and not self.keepalive_task.done():
                self.keepalive_task.cancel()
        except Exception:
            pass

    def close_task_session(self, task_id: str = None):
        """Закрывает все ресурсы задач для пользователя (обертка над close_driver)"""
        self.close_driver()

    async def switch_to_profile(self, profile_name: str):
        """Переключает активный профиль через десктопное выпадающее меню.
        Наводит на чипс с текущим именем, ждет список и кликает по radio соответствующего поставщика.
        """
        if not self.driver:
            await self.get_driver()
        from selenium.webdriver.common.action_chains import ActionChains
        # Убеждаемся, что мы на главной
        try:
            self.driver.get("https://seller.wildberries.ru/")
            await asyncio.sleep(2)
        except Exception:
            pass
        # Ищем чипс с текстом имени профиля (или кнопку селектора)
        chips_elem = None
        chip_locators = [
            (By.XPATH, f"//div[contains(@class,'chips_Chips__text')][normalize-space(text())='{profile_name}']"),
            (By.CSS_SELECTOR, "[data-testid='desktop-profile-select-button-chips-component']"),
            (By.XPATH, "//div[contains(@class,'chips_Chips__text--trim__')]")
        ]
        for by, selector in chip_locators:
            try:
                chips_elem = WebDriverWait(self.driver, 6).until(
                    EC.presence_of_element_located((by, selector))
                )
                if chips_elem:
                    break
            except Exception:
                continue
        if not chips_elem:
            raise Exception("Не найден элемент выбора профиля (чипс)")
        # Наводим, чтобы открыть дропдаун
        actions = ActionChains(self.driver)
        actions.move_to_element(chips_elem).perform()
        await asyncio.sleep(1)
        # Ждем UL со списком поставщиков
        suppliers_ul = WebDriverWait(self.driver, 8).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, "ul[class*='suppliers-list_SuppliersList--is-new__list']"))
        )
        items = suppliers_ul.find_elements(By.CSS_SELECTOR, "li[class*='suppliers-list_SuppliersList--is-new__item']")
        if not items:
            raise Exception("Список поставщиков пуст")
        # Ищем элемент по имени и кликаем по radio (label checkbox)
        matched = False
        for li in items:
            try:
                name_span = li.find_element(By.CSS_SELECTOR, "span[class*='text_Text--body-m-bold']")
                supplier = name_span.text.strip()
                if not supplier:
                    continue
                if supplier == profile_name:
                    # Наводим и кликаем по radio
                    try:
                        radio_label = li.find_element(By.CSS_SELECTOR, "label[data-testid='supplier-checkbox-checkbox']")
                    except Exception:
                        radio_label = None
                    target = radio_label or li
                    actions.move_to_element(target).pause(0.2).click(target).perform()
                    await asyncio.sleep(1)
                    matched = True
                    break
            except Exception:
                continue
        if not matched:
            # В качестве fallback кликаем по первому элементу
            try:
                first = items[0]
                actions.move_to_element(first).pause(0.2).click(first).perform()
                await asyncio.sleep(1)
            except Exception:
                pass

    def accept_cookies_banner(self):
        """Закрывает баннер cookies (кнопка Agree), если он отображается."""
        if not self.driver:
            return
        try:
            # Ищем кнопку Agree в баннере cookies
            btn = WebDriverWait(self.driver, 2).until(
                EC.element_to_be_clickable((By.XPATH, "//div[contains(@class,'warning-cookies-banner') or contains(@id,'Portal-warning-cookies-modal')]//button"))
            )
            try:
                # Дополнительно проверим текст
                span = btn.find_element(By.XPATH, ".//span[contains(., 'Agree') or contains(., 'Соглас')]")
                if span:
                    btn.click()
                    time.sleep(0.5)
            except Exception:
                btn.click()
                time.sleep(0.5)
        except Exception:
            pass

# Глобальный словарь для хранения менеджеров авторизации
auth_managers = {}

def get_auth_manager(user_id: int):
    """Получает или создает менеджер авторизации для пользователя"""
    if user_id not in auth_managers:
        auth_managers[user_id] = WildberriesAuthManager(user_id)
    return auth_managers[user_id]

def generate_captcha_image(text: str) -> io.BytesIO:
    """Генерирует изображение капчи с заданным текстом"""
    # Размеры изображения
    width, height = 200, 80
    
    # Создаем изображение с белым фоном
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    
    # Добавляем шум (случайные линии)
    for _ in range(5):
        x1 = random.randint(0, width)
        y1 = random.randint(0, height)
        x2 = random.randint(0, width)
        y2 = random.randint(0, height)
        draw.line([(x1, y1), (x2, y2)], fill=(random.randint(100, 200), random.randint(100, 200), random.randint(100, 200)), width=2)
    
    # Добавляем точки шума
    for _ in range(50):
        x = random.randint(0, width)
        y = random.randint(0, height)
        draw.point((x, y), fill=(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)))
    
    # Пытаемся использовать системный шрифт, если не получается - используем стандартный
    try:
        font_size = 35
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", font_size)
    except:
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Arial.ttf", 35)
        except:
            font = ImageFont.load_default()
    
    # Вычисляем размер текста для центрирования
    try:
        # Новый способ для Pillow 10+
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
    except AttributeError:
        # Старый способ для совместимости
        text_width, text_height = draw.textsize(text, font=font)
    
    # Позиция для центрированного текста
    x = (width - text_width) // 2
    y = (height - text_height) // 2
    
    # Рисуем текст с небольшими искажениями
    for i, char in enumerate(text):
        char_x = x + i * (text_width // len(text))
        char_y = y + random.randint(-5, 5)
        
        # Случайный цвет для каждой буквы
        color = (random.randint(0, 100), random.randint(0, 100), random.randint(0, 100))
        
        # Рисуем символ
        draw.text((char_x, char_y), char, fill=color, font=font)
    
    # Сохраняем изображение в байтовый поток
    img_buffer = io.BytesIO()
    image.save(img_buffer, format='PNG')
    img_buffer.seek(0)
    
    return img_buffer

# Список привилегированных пользователей
PRIVILEGED_USERS = [
    123456789,  # kirflam - заменить
    987654321,  # Itjget - заменить
    555666777,  # Zeitbers - заменить
    1747057123   # h47zx
]

def is_privileged_user(telegram_id: int) -> bool:
    """Проверяет, является ли пользователь привилегированным с безлимитным доступом"""
    result = telegram_id in PRIVILEGED_USERS
    print(f"🔍 is_privileged_user: telegram_id={telegram_id}, result={result}")
    return result

def has_unlimited_access(user) -> bool:
    """Проверяет, есть ли у пользователя безлимитный доступ"""
    if not user:
        print(f"❌ has_unlimited_access: user is None")
        return False
    
    # Проверяем подписку
    has_subscription = user.subscription_until and user.subscription_until > datetime.utcnow()
    
    # Проверяем привилегированный статус
    is_privileged = is_privileged_user(user.telegram_id)
    
    print(f"🔍 has_unlimited_access DEBUG:")
    print(f"   telegram_id: {user.telegram_id}")
    print(f"   has_subscription: {has_subscription}")
    print(f"   is_privileged: {is_privileged}")
    print(f"   PRIVILEGED_USERS: {PRIVILEGED_USERS}")
    
    # Если есть подписка или пользователь привилегированный - доступ есть
    result = has_subscription or is_privileged
    print(f"   result: {result}")
    
    return result

def cleanup_user_browser_environment(telegram_id: int):
    """Полная очистка окружения браузера пользователя: драйвер, профили, процессы."""
    # 1) Закрыть и убрать менеджер/драйвер из памяти
    if telegram_id in auth_managers:
        try:
            auth_managers[telegram_id].close_task_session(None)
        except Exception:
            pass
        try:
            del auth_managers[telegram_id]
        except Exception:
            pass
    
    # 2) Удалить профили браузера на диске (новый и возможный старый путь)
    try:
        profile_dir = os.path.join("./wb_sessions", f"user_{telegram_id}")
        shutil.rmtree(profile_dir, ignore_errors=True)
    except Exception as _e_rm:
        print(f"⚠️ Не удалось удалить профиль браузера {profile_dir}: {_e_rm}")
    try:
        legacy_profile_dir = os.path.join("./users", f"user_{telegram_id}")
        shutil.rmtree(legacy_profile_dir, ignore_errors=True)
    except Exception as _e_rm2:
        print(f"⚠️ Не удалось удалить старый профиль браузера {legacy_profile_dir}: {_e_rm2}")
    
    # 3) Попробовать убить зависшие процессы Chrome/driver, связанные с профилем
    try:
        # По user-data-dir
        subprocess.run([
            "bash", "-lc",
            f"pkill -f -- '--user-data-dir=./wb_sessions/user_{telegram_id}' || true"
        ], check=False)
        subprocess.run([
            "bash", "-lc",
            f"pkill -f -- './wb_sessions/user_{telegram_id}' || true"
        ], check=False)
        subprocess.run([
            "bash", "-lc",
            f"pkill -f -- './users/user_{telegram_id}' || true"
        ], check=False)
    except Exception as _e_kill:
        print(f"⚠️ Не удалось завершить процессы браузера пользователя {telegram_id}: {_e_kill}")

# ========== HANDLERS ==========

@auth_router.message(F.text == "Авто-бронь")
async def autobron_start(message: Message, state: FSMContext):
    telegram_id = message.from_user.id
    
    # Проверяем сессию в БД
    async with async_session() as session:
        wb_session = await get_wb_session(session, telegram_id)
    
    if wb_session:
        # Проверяем, работает ли сессия в браузере
        auth_manager = get_auth_manager(telegram_id)
        
        try:
            session_valid = await auth_manager.check_existing_session()
            
            if session_valid:
                await message.answer("✅ Сессия WB восстановлена! Можно работать с кабинетом.")
                return
            else:
                await message.answer("⚠️ Сохраненная сессия устарела. Требуется повторная авторизация.")
        except Exception as e:
            print(f"Ошибка проверки сессии: {e}")
            await message.answer("⚠️ Ошибка проверки сессии. Требуется повторная авторизация.")
    
    await state.set_state(AuthStates.phone)
    await message.answer(
        "☑️ Телефон не заполнен\n☑️ Авторизация не пройдена\n"
        "__________________________________\n"
        "Для продолжения нужно отправить номер телефона в формате +79181234567, "
        "который используется для входа на портал WB Партнеры"
    )

@auth_router.message(AuthStates.phone)
async def input_phone(message: Message, state: FSMContext):
    phone = message.text.strip()
    
    # Валидация номера
    if not phone.startswith("+7") or len(phone) != 12 or not phone[2:].replace(" ", "").replace("-", "").replace("(", "").replace(")", "").isdigit():
        await message.answer("❌ Неверный формат. Введите номер в формате +79181234567.")
        return
    
    # Генерируем текст капчи
    captcha = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
    
    try:
        await message.delete()
    except:
        pass
    
    await message.answer(
        f"✅ Телефон {phone}\n☑️ Авторизация не пройдена\n"
        "__________________________________\n"
        "Введите код с картинки:"
    )
    
    # Генерируем изображение капчи
    captcha_image = generate_captcha_image(captcha)
    captcha_photo = BufferedInputFile(captcha_image.read(), filename="captcha.png")
    
    await message.answer_photo(captcha_photo, caption="🔤 Введите символы с картинки")
    
    await state.update_data(phone=phone, captcha=captcha)
    await state.set_state(AuthStates.captcha)

@auth_router.message(AuthStates.captcha)
async def input_captcha(message: Message, state: FSMContext):
    data = await state.get_data()
    captcha = data.get("captcha")
    user_captcha = message.text.strip().lower()
    
    if user_captcha != captcha:
        # Генерируем новую капчу
        new_captcha = ''.join(random.choices(string.ascii_lowercase + string.digits, k=6))
        
        # Генерируем новое изображение капчи
        captcha_image = generate_captcha_image(new_captcha)
        captcha_photo = BufferedInputFile(captcha_image.read(), filename="captcha.png")
        
        await message.answer("❌ Неверная капча. Попробуйте еще раз:")
        await message.answer_photo(captcha_photo, caption="🔤 Введите символы с картинки")
        
        # Обновляем капчу в состоянии
        await state.update_data(captcha=new_captcha)
        return
    
    phone = data.get("phone")
    telegram_id = message.from_user.id
    
    await message.answer("⏳ Ожидайте, идет открытие браузера для авторизации...")
    
    # Получаем менеджер авторизации
    auth_manager = get_auth_manager(telegram_id)
    
    try:
        # Начинаем процесс авторизации
        sms_inputs = await auth_manager.start_auth_process(phone, message)
        
        if not sms_inputs:
            await message.answer("❌ Ошибка: не удалось найти поля для ввода SMS кода. Попробуйте позже.")
            await state.clear()
            return
        
        await state.update_data(phone=phone, sms_inputs=sms_inputs, auth_manager=auth_manager)
        await message.answer("📱 Введите код из SMS:")
        await state.set_state(AuthStates.sms_code)
        
    except Exception as e:
        error_message = str(e)
        if "BLOCKED_AUTH:" in error_message:
            # Извлекаем сообщение о блокировке
            block_message = error_message.replace("BLOCKED_AUTH:", "").strip()
            await message.answer(f"⚠️ {block_message}\n\nПопробуйте авторизацию позже.")
        else:
            print(f"Ошибка авторизации: {e}")
            await message.answer("❌ Ошибка при открытии страницы авторизации. Попробуйте позже.")
        await state.clear()

@auth_router.message(AuthStates.sms_code)
async def input_sms(message: Message, state: FSMContext):
    sms_code = message.text.strip()
    data = await state.get_data()
    
    auth_manager = data.get("auth_manager")
    sms_inputs = data.get("sms_inputs")
    phone = data.get("phone")
    telegram_id = message.from_user.id
    
    if not auth_manager or not sms_inputs:
        await message.answer("❌ Ошибка авторизации, попробуйте через 24 часа.")
        await state.clear()
        return
    
    try:
        # Завершаем авторизацию
        success = await auth_manager.complete_auth(sms_code, sms_inputs)
        
        if success:
            # Сохраняем данные в БД
            session_data = await auth_manager.save_additional_session_data()
            
            async with async_session() as db_session:
                await save_wb_session(db_session, telegram_id, phone)
            
            await message.answer("✅ Авторизация успешна! Сессия сохранена.")
            await state.clear()
            
        else:
            await message.answer("❌ Ошибка авторизации. Проверьте правильность SMS кода.")
            await state.clear()
            
    except Exception as e:
        print(f"Ошибка завершения авторизации: {e}")
        await message.answer("❌ Ошибка авторизации, попробуйте через 24 часа.")
        await state.clear()

@auth_router.callback_query(F.data == "menu_autobook")
async def autobron_menu(callback: CallbackQuery, state: FSMContext):
    """Проверяет авторизацию и перенаправляет на автобронирование"""
    telegram_id = callback.from_user.id
    
    # Если есть активный поиск таймслотов — показываем предупреждение и выходим
    try:
        from sqlalchemy.future import select as sa_select
        from models import TimeslotRequest
        async with async_session() as session:
            res = await session.execute(sa_select(TimeslotRequest).where(
                TimeslotRequest.telegram_id == telegram_id,
                TimeslotRequest.status.in_( ["pending", "searching"] ) 
            ))
            active_ts = res.scalars().first()
        if active_ts:
            await callback.message.answer("У вас есть активная заявка на поиск таймслота, остановите ее, чтобы сделать заявку на авто-бронь, а затем поставьте заявку на поиск таймслота в очередь")
            return
    except Exception as e:
        print(f"menu_autobook: check active timeslot error: {e}")
    
    async with async_session() as session:
        from models import User
        from sqlalchemy.future import select
        
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        
        if user and user.is_authorized and user.wb_session:
            # Пользователь авторизован - перенаправляем на автобронирование
            from handlers.autobook import autobook_menu
            await autobook_menu(callback, state)
            return
        
        elif user:
            # Пользователь есть в БД, но не авторизован - запускаем процесс авторизации заново
            print(f"🔄 Пользователь {telegram_id} найден в БД, но не авторизован. Запускаем авторизацию заново.")
 
     # Если пользователя нет или не авторизован - запрашиваем телефон
    await state.set_state(AuthStates.phone)
    await callback.message.answer(
        "☑️ Телефон не заполнен\n☑️ Авторизация не пройдена\n"
        "__________________________________\n"
        "Для продолжения нужно отправить номер телефона в формате +79181234567, "
        "который используется для входа на портал WB Партнеры"
    )

@auth_router.callback_query(F.data == "autobook_proceed_queued")
async def proceed_autobook_queued(callback: CallbackQuery, state: FSMContext):
    """Переходит в меню автоброни, не останавливая поиск — новые заявки окажутся в очереди"""
    try:
        # Включаем отложенный режим, чтобы не трогать браузер при заполнении заявки
        await state.update_data(deferred_mode=True)
        from handlers.autobook import autobook_menu as open_autobook
        await open_autobook(callback, state)
    except Exception as e:
        print(f"proceed_autobook_queued error: {e}")
        await callback.answer("Ошибка открытия авто-бронь", show_alert=True)

@auth_router.callback_query(F.data == "stop_timeslot_search")
async def stop_timeslot_search(callback: CallbackQuery):
    """Останавливает активные поиски таймслотов пользователя"""
    telegram_id = callback.from_user.id
    try:
        from sqlalchemy.future import select as sa_select
        from models import TimeslotRequest
        async with async_session() as session:
            res = await session.execute(sa_select(TimeslotRequest).where(
                TimeslotRequest.telegram_id == telegram_id,
                TimeslotRequest.status.in_(["pending", "searching"]) 
            ))
            to_stop = res.scalars().all()
            for req in to_stop:
                req.status = 'failed'
                req.result_info = 'Остановлено пользователем'
            await session.commit()
        await callback.answer("Поиск остановлен", show_alert=False)
        await callback.message.answer("Поиск таймслота остановлен. Можете перейти к авто-броне — новые заявки запустятся по очереди.")
    except Exception as e:
        print(f"stop_timeslot_search error: {e}")
        await callback.answer("Ошибка остановки", show_alert=True)

@auth_router.callback_query(F.data == "reload_profiles")
async def reload_profiles(callback: CallbackQuery):
    """Перезагружает список профилей"""
    telegram_id = callback.from_user.id

    # Сразу отвечаем на callback, чтобы не было таймаута у Telegram
    try:
        await callback.answer("⏳ Загружаем кабинеты...", show_alert=False)
    except Exception:
        pass
    
    await callback.message.edit_text("⏳ Обновляем список профилей...")
    
    auth_manager = get_auth_manager(telegram_id)
    
    try:
        profiles = await auth_manager.get_profiles(callback)
        
        profile_buttons = []
        for i, profile in enumerate(profiles):
            profile_buttons.append(
                InlineKeyboardButton(
                    text=profile, 
                    callback_data=f"select_profile_{i+1}"
                )
            )
        
        rows = [profile_buttons[i:i+2] for i in range(0, len(profile_buttons), 2)]
        rows.append([
            InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="reload_profiles")
        ])
        rows.append([
            InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")
        ])
        
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        
        await callback.message.edit_reply_markup(reply_markup=kb)
        
    except Exception as e:
        print(f"Ошибка обновления профилей: {e}")
        try:
            await callback.answer("❌ Ошибка обновления профилей", show_alert=False)
        except Exception:
            pass

@auth_router.callback_query(F.data == "delete_phone")
async def delete_phone(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    
    # Полная очистка окружения браузера и профилей
    cleanup_user_browser_environment(telegram_id)
    
    async with async_session() as session:
        from models import User
        from sqlalchemy.future import select
        
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        
        if user:
            user.phone = None
            user.is_authorized = False
            user.wb_session = None
            await session.commit()
            await callback.message.answer("✅ Номер телефона удалён. Для повторной авторизации используйте кнопку 'Авто-бронь'.")
        else:
            await callback.message.answer("❌ Пользователь не найден в БД.")
    
    await callback.answer()

@auth_router.callback_query(F.data == "logout")
async def logout(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    
    # Полная очистка окружения браузера и профилей
    cleanup_user_browser_environment(telegram_id)
    
    async with async_session() as session:
        from models import User
        from sqlalchemy.future import select
        
        result = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = result.scalar_one_or_none()
        
        if user:
            await session.delete(user)
            await session.commit()
            await callback.message.answer("✅ Вы вышли из бота. Все данные удалены.")
        else:
            await callback.message.answer("❌ Пользователь не найден в БД.")
    
    await callback.answer()


@auth_router.message(F.text == "/close_browser")
async def close_browser_command(message: Message):
    telegram_id = message.from_user.id
    if telegram_id in auth_managers:
        auth_managers[telegram_id].close_task_session(None) # Закрываем все задачи для этого пользователя
        del auth_managers[telegram_id]
        await message.answer("🛑 Браузер закрыт. Сессия WB сохранена в БД.")
    else:
        await message.answer("Браузер уже закрыт или не был запущен.")

@auth_router.message(F.text == "/start_browser")
async def start_browser_command(message: Message):
    telegram_id = message.from_user.id
    # Проверяем сессию в БД
    async with async_session() as session:
        profile_path = await get_wb_session(session, telegram_id)
    if not profile_path:
        await message.answer("❌ Нет сохранённой сессии WB в БД. Сначала авторизуйтесь.")
        return
    # Запускаем UC-драйвер с нужным профилем
    auth_manager = get_auth_manager(telegram_id)
    auth_manager.profile_path = profile_path
    driver = await auth_manager.get_driver()
    driver.get("https://seller.wildberries.ru/")
    await asyncio.sleep(3)
    current_url = driver.current_url
    if "login" not in current_url and "seller.wildberries.ru" in current_url:
        await message.answer("✅ Браузер запущен и сессия WB восстановлена!")
    else:
        await message.answer("⚠️ Браузер запущен, но сессия WB невалидна. Требуется повторная авторизация.")