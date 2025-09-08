import logging
import asyncio
import os
import time
import re
from datetime import datetime, timedelta
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.common.action_chains import ActionChains
from bs4 import BeautifulSoup
import random
from pathlib import Path
import undetected_chromedriver as uc

# Минимальные функции для тестирования
def save_screenshot(driver, name, subdir="test"):
    """Сохраняет скриншот"""
    try:
        screenshots_dir = Path("screens") / subdir
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        filename = f"{name}_{timestamp}.png"
        filepath = screenshots_dir / filename
        
        driver.save_screenshot(str(filepath))
        print(f"📸 Скриншот сохранен: {filepath}")
    except Exception as e:
        print(f"⚠️ Ошибка сохранения скриншота: {e}")

def normalize_date(date_str):
    """Нормализует дату для поиска"""
    # Убираем лишние пробелы и приводим к стандартному виду
    return date_str.strip().replace("  ", " ")

def check_date_match(target_date, cell_text):
    """Проверяет совпадение даты"""
    try:
        # Простая проверка на совпадение числа
        target_day = target_date.split()[0]
        return target_day in cell_text
    except:
        return False

def create_test_driver():
    """Создает Chrome драйвер для тестирования"""
    print("🔧 Создаем Chrome драйвер для тестирования...")
    
    # Создаем временную папку для профиля
    profile_path = "./test_wb_session"
    os.makedirs(profile_path, exist_ok=True)
    
    try:
        options = uc.ChromeOptions()
        
        # Постоянный профиль для сохранения сессии
        options.add_argument(f"--user-data-dir={profile_path}")
        options.add_argument("--profile-directory=Default")
        
        # Базовые настройки
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        
        # НЕ headless для визуального контроля
        options.add_argument("--window-size=1280,1024")
        
        # Указываем правильную версию Chrome (138)
        driver = uc.Chrome(options=options, version_main=138)
        
        # Убираем webdriver флаг
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        print(f"✅ Chrome драйвер создан успешно")
        return driver
        
    except Exception as e:
        print(f"❌ Ошибка создания Chrome драйвера с версией 138: {e}")
        print("🔧 Пробуем создать стандартный Chrome драйвер...")
        
        # Fallback на стандартный webdriver
        try:
            options = webdriver.ChromeOptions()
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument(f"--user-data-dir={profile_path}")
            options.add_argument("--profile-directory=Default")
            options.add_argument("--window-size=1280,1024")
            
            driver = webdriver.Chrome(options=options)
            
            # Убираем webdriver флаг
            driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            print(f"✅ Стандартный Chrome драйвер создан успешно")
            return driver
            
        except Exception as e2:
            print(f"❌ Ошибка создания стандартного Chrome драйвера: {e2}")
            return None

async def cli_auth_process(driver):
    """Процесс авторизации через CLI"""
    print(f"\n🔐 НАЧИНАЕМ ПРОЦЕСС АВТОРИЗАЦИИ")
    print(f"=" * 50)
    
    # Ввод номера телефона
    while True:
        phone = input("📱 Введите номер телефона в формате +79181234567: ").strip()
        
        # Валидация номера
        if not phone.startswith("+7") or len(phone) != 12 or not phone[2:].replace(" ", "").replace("-", "").replace("(", "").replace(")", "").isdigit():
            print("❌ Неверный формат. Введите номер в формате +79181234567.")
            continue
        break
    
    print(f"✅ Номер телефона: {phone}")
    
    try:
        # Переходим на страницу авторизации
        print("🌐 Переходим на страницу авторизации WB...")
        driver.get("https://seller-auth.wildberries.ru/")
        await asyncio.sleep(3)
        
        # Ждем загрузку поля телефона
        print("⏳ Ждем загрузку формы авторизации...")
        phone_input = WebDriverWait(driver, 15).until(
            EC.element_to_be_clickable((By.CSS_SELECTOR, '[data-testid="phone-input"]'))
        )
        
        # Очищаем и вводим телефон
        phone_input.clear()
        await asyncio.sleep(1)
        phone_input.send_keys(phone[2:])  # Убираем +7
        
        print(f"📱 Номер телефона введен: {phone}")
        await asyncio.sleep(2)
        phone_input.send_keys(Keys.RETURN)
        
        await asyncio.sleep(5)
        
        # Проверяем на блокировку авторизации
        try:
            error_element = WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, 'span.Text-HhXTJ17s7D.Text--size-m-ENSgsFb69I.Text--color-White-K-stXP8yHI'))
            )
            
            if error_element:
                error_text = error_element.text.strip()
                print(f"⚠️ Найдена ошибка авторизации: {error_text}")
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
                        time_str = "неизвестное время"
                    
                    print(f"❌ БЛОКИРОВКА АВТОРИЗАЦИИ на {time_str}")
                    print(f"Попробуйте позже или авторизуйтесь вручную в браузере")
                    return False
        except Exception:
            print("✅ Блокировка авторизации не обнаружена")
        
        # Ищем поля для ввода SMS кода
        print("🔍 Ищем поля для ввода SMS кода...")
        sms_inputs = []
        
        try:
            sms_inputs = WebDriverWait(driver, 15).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, 'input[data-testid="sms-code-input"]'))
            )
        except Exception:
            # Fallback селекторы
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
                    elems = driver.find_elements(By.CSS_SELECTOR, sel)
                    if elems:
                        sms_inputs = elems
                        break
                except Exception:
                    continue
        
        if not sms_inputs:
            print("❌ Поля для ввода SMS кода не найдены!")
            save_screenshot(driver, "sms_fields_not_found")
            return False
        
        print(f"✅ Найдено {len(sms_inputs)} полей для ввода SMS кода")
        save_screenshot(driver, "sms_fields_found")
        
        # Ввод SMS кода через CLI
        while True:
            sms_code = input("📨 Введите SMS код: ").strip()
            
            if len(sms_code) < 4:
                print("❌ SMS код слишком короткий. Попробуйте еще раз.")
                continue
            break
        
        print(f"📨 SMS код получен: {sms_code}")
        
        # Вводим SMS код
        sms_inputs[0].click()
        await asyncio.sleep(0.5)
        sms_inputs[0].send_keys(sms_code)
        
        print("✅ SMS код введен, ждем авторизации...")
        save_screenshot(driver, "sms_code_entered")
        
        # Ждем редиректа
        await asyncio.sleep(8)
        
        current_url = driver.current_url
        print(f"🔍 URL после ввода SMS: {current_url}")
        
        # Проверяем успешность авторизации
        if "seller.wildberries.ru" in current_url and "login" not in current_url:
            print("✅ АВТОРИЗАЦИЯ УСПЕШНА!")
            save_screenshot(driver, "auth_success")
            return True
        else:
            print("❌ Авторизация не удалась")
            save_screenshot(driver, "auth_failed")
            return False
            
    except Exception as e:
        print(f"❌ Ошибка в процессе авторизации: {e}")
        save_screenshot(driver, "auth_error")
        return False

async def test_calendar_selection():
    """Тестирует выбор даты в календаре WB"""
    
    # URL с календарем (замените на ваш если нужно)
    url = 'https://seller.wildberries.ru/supplies-management/new-supply/choose-date?warehouseId=218987&draftID=49cf8d61-75a7-4fa4-aef8-738df4713d38&transitWarehouseId=&preorderID=44105085'
    
    # Дата для поиска
    slot_date_str = "5 сентября"  # 5 сентября
    
    print(f"🚀 ТЕСТИРОВАНИЕ КАЛЕНДАРЯ WB")
    print(f"=" * 50)
    print(f"🎯 Дата для поиска: {slot_date_str}")
    print(f"🔗 URL календаря: {url}")
    
    # Создаем драйвер Chrome (НЕ headless)
    driver = create_test_driver()
    if not driver:
        print("❌ Не удалось создать драйвер")
        return
    
    try:
        # Проверяем, нужна ли авторизация
        print("\n🔍 ПРОВЕРКА АВТОРИЗАЦИИ")
        print("=" * 30)
        
        # Сначала проверим, авторизованы ли мы уже
        driver.get("https://seller-auth.wildberries.ru/")
        await asyncio.sleep(3)
        
        current_url = driver.current_url
        print(f"🔍 Текущий URL: {current_url}")
        
        if "login" in current_url or "auth" in current_url:
            print("❌ Требуется авторизация")
            
            # Запускаем процесс авторизации
            auth_success = await cli_auth_process(driver)
            if not auth_success:
                print("❌ Авторизация не удалась, завершаем тестирование")
                return
        else:
            print("✅ Уже авторизованы!")
        
        # Переходим на страницу календаря
        print(f"\n🌐 ПЕРЕХОД НА КАЛЕНДАРЬ")
        print("=" * 30)
        print("🌐 Переходим на страницу календаря...")
        driver.get(url)
        await asyncio.sleep(3)
        
        print(f"🔍 Ищем дату {slot_date_str} в календаре")
        save_screenshot(driver, "calendar_opened")
        
        # Если выбран Монопалет — вводим количество палет до выбора даты
        try:
            supply_type = "Монопалет"  # Для тестирования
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
                    save_screenshot(driver, "pallets_amount_set")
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
        
        # Ищем нужную дату с возможностью скроллинга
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
                        normalized_target_date = normalize_date(slot_date_str)
                        
                        # Проверяем точное совпадение и частичное совпадение
                        if (slot_date_str in cell_text or 
                            normalized_target_date in cell_text or
                            # Дополнительная проверка: ищем день и месяц отдельно
                            check_date_match(slot_date_str, cell_text)):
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
                        save_screenshot(driver, f"calendar_scroll_{scroll_attempts}")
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
                            
                            save_screenshot(driver, f"calendar_page_scroll_{scroll_attempts}")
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
            save_screenshot(driver, "date_not_found_final")
            raise Exception(f"Дата {slot_date_str} не найдена в календаре после скроллинга")
        
        if target_cell:
            print(f"\n🎯 НАЧИНАЕМ ТЕСТИРОВАНИЕ ЛОГИКИ ВЫБОРА ДАТЫ")
            print(f"=" * 50)
            
            # Убеждаемся, что ячейка видна на экране
            try:
                print("🔍 Прокручиваем страницу к найденной ячейке...")
                driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", target_cell)
                await asyncio.sleep(1)
                save_screenshot(driver, "cell_scrolled_into_view")
            except Exception as scroll_error:
                print(f"⚠️ Ошибка прокрутки к ячейке: {scroll_error}")
            
            # Проверяем, что ячейка действительно видна и кликабельна
            try:
                print("🔍 Проверяем видимость и кликабельность ячейки...")
                is_displayed = target_cell.is_displayed()
                is_enabled = target_cell.is_enabled()
                location = target_cell.location
                size = target_cell.size
                print(f"📍 Ячейка видна: {is_displayed}, активна: {is_enabled}")
                print(f"📍 Позиция: {location}, размер: {size}")
            except Exception as check_error:
                print(f"⚠️ Ошибка проверки ячейки: {check_error}")
            
            # Наводим курсор на ячейку с нужной датой несколькими способами
            print("🖱️ Пробуем навести курсор на ячейку...")
            
            cursor_success = False
            
            # Способ 1: Обычное наведение курсора
            try:
                actions = ActionChains(driver)
                actions.move_to_element(target_cell).perform()
                print(f"✅ Курсор наведен обычным способом")
                cursor_success = True
            except Exception as e1:
                print(f"⚠️ Обычное наведение не сработало: {e1}")
            
            # Способ 2: Наведение с паузой
            if not cursor_success:
                try:
                    actions = ActionChains(driver)
                    actions.move_to_element(target_cell).pause(1).perform()
                    print(f"✅ Курсор наведен с паузой")
                    cursor_success = True
                except Exception as e2:
                    print(f"⚠️ Наведение с паузой не сработало: {e2}")
            
            # Способ 3: Клик для активации + наведение
            if not cursor_success:
                try:
                    target_cell.click()
                    await asyncio.sleep(0.5)
                    actions = ActionChains(driver)
                    actions.move_to_element(target_cell).perform()
                    print(f"✅ Курсор наведен после клика")
                    cursor_success = True
                except Exception as e3:
                    print(f"⚠️ Клик + наведение не сработало: {e3}")
            
            # Способ 4: JavaScript наведение
            if not cursor_success:
                try:
                    driver.execute_script("""
                        var event = new MouseEvent('mouseover', {
                            view: window,
                            bubbles: true,
                            cancelable: true
                        });
                        arguments[0].dispatchEvent(event);
                    """, target_cell)
                    print(f"✅ Курсор наведен через JavaScript")
                    cursor_success = True
                except Exception as e4:
                    print(f"⚠️ JavaScript наведение не сработало: {e4}")
            
            # Способ 5: Наведение на центр ячейки
            if not cursor_success:
                try:
                    actions = ActionChains(driver)
                    actions.move_to_element_with_offset(target_cell, target_cell.size['width']//2, target_cell.size['height']//2).perform()
                    print(f"✅ Курсор наведен на центр ячейки")
                    cursor_success = True
                except Exception as e5:
                    print(f"⚠️ Наведение на центр не сработало: {e5}")
            
            if not cursor_success:
                print(f"❌ Не удалось навести курсор ни одним способом!")
            
            print(f"🖱️ Наведение курсора завершено (успех: {cursor_success})")
            save_screenshot(driver, "cursor_moved")
            
            # Ждем 2 секунды после наведения курсора для появления попапа
            print("⏳ Ждем 2 секунды для появления попапа...")
            await asyncio.sleep(2)
            print("⏳ Ждем появления попапа с кнопкой Choose...")
            
            # Сохраняем скриншот страницы для отладки
            save_screenshot(driver, "after_hover_wait")
            
            # Выводим HTML всей страницы для поиска попапа
            try:
                page_html = driver.page_source
                if "Custom-popup" in page_html:
                    print("✅ Попап Custom-popup найден на странице")
                    # Извлекаем и выводим HTML попапа для отладки
                    soup = BeautifulSoup(page_html, 'html.parser')
                    popup_div = soup.find('div', class_='Custom-popup')
                    if popup_div:
                        print(f"🔍 HTML попапа: {str(popup_div)[:500]}...")
                else:
                    print("❌ Попап Custom-popup НЕ найден на странице")
                
                if "Choose" in page_html:
                    print("✅ Текст 'Choose' найден на странице")
                    # Ищем все элементы с текстом Choose
                    soup = BeautifulSoup(page_html, 'html.parser')
                    choose_elements = soup.find_all(text=lambda text: text and 'Choose' in text)
                    print(f"🔍 Найдено элементов с текстом 'Choose': {len(choose_elements)}")
                    for i, elem in enumerate(choose_elements[:3]):  # Показываем первые 3
                        parent = elem.parent if hasattr(elem, 'parent') else None
                        print(f"  {i+1}. Родитель: {parent.name if parent else 'None'}, класс: {parent.get('class') if parent else 'None'}")
                else:
                    print("❌ Текст 'Choose' НЕ найден на странице")
            except Exception as debug_error:
                print(f"⚠️ Ошибка при анализе HTML страницы: {debug_error}")
            
            # Ищем и кликаем кнопку "Choose" в появившемся попапе
            choose_button_found = False
            
            print(f"\n🔍 НАЧИНАЕМ ПОИСК КНОПКИ 'CHOOSE'")
            print(f"=" * 40)
            
            # Вариант 1: Точный селектор из вашего примера
            print("🔍 Вариант 1: Точный селектор...")
            try:
                choose_button = WebDriverWait(driver, 3).until(
                    EC.element_to_be_clickable((
                        By.XPATH, 
                        "//div[@class='Custom-popup']//button[@data-testid='calendar-cell-choose-date-1-4-button-secondary']//span[contains(text(), 'Choose')]/.."
                    ))
                )
                choose_button.click()
                print(f"✅ Нажата кнопка 'Choose' (точный селектор)")
                choose_button_found = True
                await asyncio.sleep(2)
            except (TimeoutException, NoSuchElementException) as e:
                print(f"⚠️ Кнопка 'Choose' не найдена по точному селектору: {e}")
            
            # Вариант 2: Поиск по классу кнопки и тексту
            if not choose_button_found:
                print("🔍 Вариант 2: Поиск по классу кнопки...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//button[contains(@class, 'button__')]//span[contains(text(), 'Choose')]/..")
                    choose_button.click()
                    print(f"✅ Нажата кнопка 'Choose' (по классу кнопки)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена по классу кнопки")
            
            # Вариант 3: Поиск любой кнопки с текстом Choose
            if not choose_button_found:
                print("🔍 Вариант 3: Общий поиск кнопки...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//button//span[contains(text(), 'Choose')]/..")
                    choose_button.click()
                    print(f"✅ Нажата кнопка 'Choose' (общий поиск)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена общим поиском")
            
            # Вариант 4: Поиск по data-testid без учета точного значения
            if not choose_button_found:
                print("🔍 Вариант 4: Поиск по data-testid...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//button[contains(@data-testid, 'calendar-cell-choose-date')]//span[contains(text(), 'Choose')]/..")
                    choose_button.click()
                    print(f"✅ Нажата кнопка 'Choose' (по data-testid)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена по data-testid")
            
            # Вариант 5: Поиск кнопки в любом попапе
            if not choose_button_found:
                print("🔍 Вариант 5: Поиск в любом попапе...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//div[contains(@class, 'Custom-popup')]//button//span[contains(text(), 'Choose')]/..")
                    choose_button.click()
                    print(f"✅ Нажата кнопка 'Choose' (в любом попапе)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена в попапах")
            
            # Вариант 6: Поиск по тексту кнопки с классом caption
            if not choose_button_found:
                print("🔍 Вариант 6: Поиск по классу caption...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//span[@class='caption__hRApPYLnnH' and contains(text(), 'Choose')]/..")
                    choose_button.click()
                    print(f"✅ Нажата кнопка 'Choose' (по классу caption)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена по классу caption")
            
            # Вариант 7: CSS селектор для поиска кнопки
            if not choose_button_found:
                print("🔍 Вариант 7: CSS селектор...")
                try:
                    choose_button = driver.find_element(By.CSS_SELECTOR, 
                        "div.Custom-popup button[data-testid*='calendar-cell-choose-date'] span")
                    if "Choose" in choose_button.text:
                        choose_button.click()
                        print(f"✅ Нажата кнопка 'Choose' (CSS селектор)")
                        choose_button_found = True
                        await asyncio.sleep(2)
                    else:
                        print(f"⚠️ Найденная кнопка не содержит текст 'Choose': {choose_button.text}")
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена через CSS селектор")
            
            # Вариант 8: Поиск всех кнопок в попапе и выбор с текстом Choose
            if not choose_button_found:
                print("🔍 Вариант 8: Перебор всех кнопок в попапе...")
                try:
                    popup_buttons = driver.find_elements(By.XPATH, "//div[@class='Custom-popup']//button")
                    print(f"🔍 Найдено кнопок в попапе: {len(popup_buttons)}")
                    
                    for i, btn in enumerate(popup_buttons):
                        try:
                            btn_text = btn.text.strip()
                            print(f"  Кнопка {i+1}: '{btn_text}'")
                            if "Choose" in btn_text:
                                btn.click()
                                print(f"✅ Нажата кнопка 'Choose' (перебор кнопок в попапе)")
                                choose_button_found = True
                                await asyncio.sleep(2)
                                break
                        except Exception as btn_error:
                            print(f"⚠️ Ошибка при проверке кнопки {i+1}: {btn_error}")
                    
                    if not choose_button_found:
                        print(f"⚠️ Среди кнопок попапа не найдена кнопка с текстом 'Choose'")
                except Exception as popup_error:
                    print(f"⚠️ Ошибка при поиске кнопок в попапе: {popup_error}")
            
            # Вариант 9: JavaScript клик если элемент найден но не кликабельный
            if not choose_button_found:
                print("🔍 Вариант 9: JavaScript клик...")
                try:
                    choose_button = driver.find_element(By.XPATH, 
                        "//div[@class='Custom-popup']//button//span[contains(text(), 'Choose')]/..")
                    driver.execute_script("arguments[0].click();", choose_button)
                    print(f"✅ Нажата кнопка 'Choose' (JavaScript клик)")
                    choose_button_found = True
                    await asyncio.sleep(2)
                except NoSuchElementException:
                    print(f"⚠️ Кнопка 'Choose' не найдена для JavaScript клика")
            
            # Если кнопка так и не найдена, кликаем по самой ячейке
            if not choose_button_found:
                print(f"❌ Кнопка 'Choose' не найдена ни одним способом, кликаем по самой ячейке")
                try:
                    target_cell.click()
                    print(f"✅ Кликнули по ячейке календаря как fallback")
                except Exception as cell_click_error:
                    print(f"❌ Не удалось кликнуть даже по ячейке: {cell_click_error}")
                    # Пробуем JavaScript клик по ячейке
                    try:
                        driver.execute_script("arguments[0].click();", target_cell)
                        print(f"✅ JavaScript клик по ячейке календаря")
                    except Exception as js_cell_error:
                        print(f"❌ JavaScript клик по ячейке тоже не сработал: {js_cell_error}")
                        raise Exception(f"Не удалось выбрать дату {slot_date_str} в календаре")
                await asyncio.sleep(2)
            
            save_screenshot(driver, "after_choose_click")
            
            # После успешного клика по Choose ждем и скроллим к кнопке Next
            print(f"\n🔄 ПОИСК И ПОДГОТОВКА КНОПКИ NEXT")
            print(f"=" * 40)
            
            # Ждем немного, чтобы интерфейс обновился
            await asyncio.sleep(2)
            save_screenshot(driver, "before_next_search")
            
            # Ищем кнопку Next
            print("🔍 Ищем кнопку Next...")
            next_button = None
            
            # Несколько вариантов поиска кнопки Next
            next_selectors = [
                "//button[@data-testid='steps-next-button-primary']",
                "//button[contains(@class, 'button__I8dwnFm136')]//span[contains(text(), 'Next')]/..",
                "//button[@type='button']//span[contains(text(), 'Next')]/..",
                "//button[contains(@class, 'fullWidth__')]//span[contains(text(), 'Next')]/.."
            ]
            
            for i, selector in enumerate(next_selectors):
                try:
                    next_button = driver.find_element(By.XPATH, selector)
                    if next_button:
                        print(f"✅ Кнопка Next найдена селектором #{i+1}: {selector}")
                        break
                except Exception:
                    continue
            
            if not next_button:
                print("❌ Кнопка Next не найдена!")
                save_screenshot(driver, "next_button_not_found")
                raise Exception("Кнопка Next не найдена")
            
            # Проверяем состояние кнопки
            try:
                is_enabled = next_button.is_enabled()
                is_displayed = next_button.is_displayed()
                disabled_attr = next_button.get_attribute("disabled")
                print(f"📍 Кнопка Next - видна: {is_displayed}, активна: {is_enabled}, disabled: {disabled_attr}")
            except Exception as check_error:
                print(f"⚠️ Ошибка проверки состояния кнопки Next: {check_error}")
            
            # Скроллим к кнопке Next
            print("🔄 Скроллим к кнопке Next...")
            try:
                driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", next_button)
                await asyncio.sleep(1)
                save_screenshot(driver, "next_button_scrolled")
                print("✅ Скролл к кнопке Next выполнен")
            except Exception as scroll_error:
                print(f"⚠️ Ошибка скролла к кнопке Next: {scroll_error}")
        else:
            raise Exception(f"Дата {slot_date_str} не найдена в календаре")

        # Ждем, пока кнопка Next станет активной (не disabled)
        print(f"\n🔍 ОЖИДАНИЕ И КЛИК ПО КНОПКЕ NEXT")
        print(f"=" * 40)
        print("⏳ Ожидаем активации кнопки Next...")
        
        try:
            # Ждем, что кнопка станет кликабельной
            next_button = WebDriverWait(driver, 15).until(
                EC.element_to_be_clickable((By.XPATH, "//button[@data-testid='steps-next-button-primary' and not(@disabled)]"))
            )
            print(f"✅ Кнопка Next активна и готова к клику")
            
            # Дополнительное ожидание для стабильности
            await asyncio.sleep(2)
            
            # Еще раз убеждаемся, что кнопка видна
            try:
                driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", next_button)
                await asyncio.sleep(1)
            except Exception:
                pass
            
            # Пробуем несколько способов клика
            click_success = False
            
            # Способ 1: Обычный клик
            try:
                next_button.click()
                print("✅ Кнопка Next нажата обычным кликом")
                click_success = True
            except Exception as e1:
                print(f"⚠️ Обычный клик не сработал: {e1}")
            
            # Способ 2: JavaScript клик
            if not click_success:
                try:
                    driver.execute_script("arguments[0].click();", next_button)
                    print("✅ Кнопка Next нажата через JavaScript")
                    click_success = True
                except Exception as e2:
                    print(f"⚠️ JavaScript клик не сработал: {e2}")
            
            # Способ 3: ActionChains клик
            if not click_success:
                try:
                    actions = ActionChains(driver)
                    actions.move_to_element(next_button).click().perform()
                    print("✅ Кнопка Next нажата через ActionChains")
                    click_success = True
                except Exception as e3:
                    print(f"⚠️ ActionChains клик не сработал: {e3}")
            
            if click_success:
                print("✅ Переход к следующему шагу")
                save_screenshot(driver, "after_next_click")
            else:
                print("❌ Не удалось нажать кнопку Next ни одним способом")
                save_screenshot(driver, "next_click_failed")
                
        except Exception as next_error:
            print(f"⚠️ Ошибка с кнопкой Next: {next_error}")
            save_screenshot(driver, "next_error")

        # Ждем появления элемента "Packaging and barcode printing" после нажатия Next
        print(f"\n⏳ ОЖИДАЕМ СТРАНИЦУ 'PACKAGING AND BARCODE PRINTING'")
        print(f"=" * 60)
        print("⏳ Ожидаем появления страницы 'Packaging and barcode printing'...")
        
        try:
            # Ждем появления конкретного элемента с точным селектором
            packaging_text = WebDriverWait(driver, 60).until(
                EC.presence_of_element_located((
                    By.XPATH, 
                    "//span[@class='Text__jKJsQramuu Text--title-l-bold__TLL1sK0htF Text--black__hIzfx5PELf Text--textDecoration-none__rkxLphaqR0' and @data-name='Text' and contains(text(), 'Packaging and barcode printing')]"
                ))
            )
            print(f"✅ УСПЕХ! Подтвержден переход к этапу: {packaging_text.text}")
            save_screenshot(driver, "packaging_and_barcode_printing")
            
            print(f"\n🎉 ТЕСТИРОВАНИЕ ЗАВЕРШЕНО УСПЕШНО!")
            print(f"=" * 50)
            
        except Exception as wait_error:
            print(f"⚠️ Не удалось дождаться элемента 'Packaging and barcode printing' по точному селектору: {wait_error}")
            
            # Попробуем альтернативный поиск
            try:
                alt_packaging = WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((
                        By.XPATH, 
                        "//span[contains(text(), 'Packaging and barcode printing')]"
                    ))
                )
                print(f"✅ Найден элемент альтернативным поиском: {alt_packaging.text}")
                save_screenshot(driver, "packaging_found_alternative")
            except Exception as alt_error:
                print(f"❌ Альтернативный поиск тоже не сработал: {alt_error}")
                save_screenshot(driver, "final_state_error")
        
        # Оставляем браузер открытым для визуального контроля
        print(f"\n👀 БРАУЗЕР ОСТАЕТСЯ ОТКРЫТЫМ ДЛЯ ВИЗУАЛЬНОГО КОНТРОЛЯ")
        print(f"Нажмите Enter в терминале когда закончите просмотр...")
        input()
        
    except Exception as e:
        print(f"❌ Ошибка во время тестирования: {e}")
        save_screenshot(driver, "error_state")
        print(f"\n👀 БРАУЗЕР ОСТАЕТСЯ ОТКРЫТЫМ ДЛЯ АНАЛИЗА ОШИБКИ")
        print(f"Нажмите Enter в терминале когда закончите просмотр...")
        input()
    
    finally:
        print("🔚 Закрываем браузер...")
        driver.quit()

if __name__ == "__main__":
    print("🚀 ТЕСТИРОВАНИЕ КАЛЕНДАРЯ WB С АВТОРИЗАЦИЕЙ")
    print("=" * 60)
    print("📋 Этапы тестирования:")
    print("  1. 🔐 Авторизация (ввод телефона и SMS через CLI)")
    print("  2. 🗓️ Поиск даты '5 сентября' в календаре")
    print("  3. 🖱️ Наведение курсора на ячейку")
    print("  4. ⏳ Ожидание попапа (2 сек)")
    print("  5. 🔍 Поиск и клик по кнопке 'Choose'")
    print("  6. ➡️ Нажатие кнопки 'Next'")
    print("  7. 📦 Ожидание страницы 'Packaging and barcode printing'")
    print("=" * 60)
    
    # Запускаем тест
    asyncio.run(test_calendar_selection())