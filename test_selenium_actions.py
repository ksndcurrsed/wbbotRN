#!/usr/bin/env python3
"""
Тестирование Selenium действий из perform_autobook
Прямое использование Chrome драйвера с локального ПК
"""

import asyncio
import time
import random
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException

def setup_chrome_driver():
    """Настраивает Chrome драйвер для локального использования"""
    chrome_options = Options()
    
    # Используем существующий профиль Chrome (если нужно)
    # chrome_options.add_argument("--user-data-dir=/home/h47zx/.config/google-chrome/Default")
    
    # Отключаем сообщения о автоматизации
    chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    # Дополнительные опции для стабильности
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-blink-features=AutomationControlled")
    
    # Создаем драйвер
    driver = webdriver.Chrome(options=chrome_options)
    
    # Убираем признаки автоматизации
    driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    
    return driver

def test_selenium_actions():
    """Тестирует Selenium действия из perform_autobook"""
    print("🧪 ТЕСТИРОВАНИЕ SELENIUM ДЕЙСТВИЙ")
    print("=" * 50)
    
    driver = None
    
    try:
        # Настройка драйвера
        print("🔧 Настраиваем Chrome драйвер...")
        driver = setup_chrome_driver()
        print("✅ Chrome драйвер создан")
        
        # Тест 1: Переход на страницу черновиков
        print("\n🧪 ТЕСТ 1: Переход на страницу черновиков")
        print("-" * 40)
        
        drafts_url = "https://seller.wildberries.ru/supplies-management/drafts"
        print(f"🌐 Переходим на: {drafts_url}")
        
        driver.get(drafts_url)
        time.sleep(random.uniform(2, 4))
        
        current_url = driver.current_url
        print(f"✅ Текущий URL: {current_url}")
        
        if "drafts" in current_url:
            print("✅ Успешно перешли на страницу черновиков")
        else:
            print("⚠️ Не удалось перейти на страницу черновиков")
        
        # Тест 2: Поиск таблицы черновиков
        print("\n🧪 ТЕСТ 2: Поиск таблицы черновиков")
        print("-" * 40)
        
        try:
            # Ждем загрузки страницы
            time.sleep(random.uniform(3, 5))
            
            # Ищем таблицу черновиков
            print("🔍 Ищем таблицу черновиков...")
            
            # Способ 1: поиск по SVG
            draft_buttons = driver.find_elements(By.XPATH, 
                "//div[@id='tableSettings']//svg[contains(@viewBox, '-6 -3 24 24')]/..")
            
            if not draft_buttons:
                print("⚠️ Способ 1 не сработал, пробуем способ 2...")
                # Способ 2: поиск по классу
                draft_buttons = driver.find_elements(By.XPATH, 
                    "//div[contains(@class, 'Drafs-table-row__cell') and @id='tableSettings']")
            
            if not draft_buttons:
                print("⚠️ Способ 2 не сработал, пробуем способ 3...")
                # Способ 3: поиск строк таблицы
                draft_buttons = driver.find_elements(By.XPATH, 
                    "//div[contains(@class, 'Drafs-table-row') and @role='button']")
            
            if not draft_buttons:
                print("⚠️ Способ 3 не сработал, пробуем способ 4...")
                # Способ 4: поиск по любому кликабельному элементу в таблице
                draft_buttons = driver.find_elements(By.XPATH, 
                    "//div[contains(@class, 'Table')]//div[@role='button']")
            
            print(f"📋 Найдено кнопок черновиков: {len(draft_buttons)}")
            
            if draft_buttons:
                print("✅ Таблица черновиков найдена!")
                
                # Показываем информацию о первых черновиках
                for i, button in enumerate(draft_buttons[:3]):
                    try:
                        button_text = button.text[:100] if button.text else "Нет текста"
                        print(f"   Черновик {i}: {button_text}")
                    except:
                        print(f"   Черновик {i}: [Ошибка чтения]")
            else:
                print("❌ Таблица черновиков не найдена")
                
                # Показываем HTML страницы для отладки
                print("\n🔍 HTML страницы (первые 1000 символов):")
                page_source = driver.page_source[:1000]
                print(page_source)
                
        except Exception as e:
            print(f"❌ Ошибка при поиске таблицы черновиков: {e}")
        
        # Тест 3: Выбор черновика (если найдены)
        print("\n🧪 ТЕСТ 3: Выбор черновика")
        print("-" * 40)
        
        if draft_buttons and len(draft_buttons) > 0:
            try:
                draft_index = 0  # Выбираем первый черновик
                draft_button = draft_buttons[draft_index]
                
                print(f"🖱️ Выбираем черновик {draft_index}")
                
                # Прокручиваем к элементу
                driver.execute_script("arguments[0].scrollIntoView(true);", draft_button)
                time.sleep(1)
                
                # Кликаем на черновик
                draft_button.click()
                print(f"✅ Клик по черновику {draft_index}")
                time.sleep(random.uniform(2, 4))
                
                # Проверяем, что появилась кнопка "Continue creating delivery"
                try:
                    continue_button = driver.find_element(By.XPATH, 
                        "//button[contains(@class, 'button__Bz6TlyBPaM')]//span[contains(text(), 'Continue creating delivery')]/..")
                    print("✅ Кнопка 'Continue creating delivery' найдена")
                    
                    # Кликаем на кнопку
                    continue_button.click()
                    print("✅ Нажата кнопка 'Continue creating delivery'")
                    time.sleep(random.uniform(2, 4))
                    
                except Exception as e:
                    print(f"⚠️ Кнопка 'Continue creating delivery' не найдена: {e}")
                    
                    # Показываем доступные кнопки
                    try:
                        buttons = driver.find_elements(By.TAG_NAME, "button")
                        print(f"📋 Доступные кнопки ({len(buttons)}):")
                        for i, btn in enumerate(buttons[:10]):
                            try:
                                btn_text = btn.text[:50] if btn.text else "Нет текста"
                                print(f"   {i}: {btn_text}")
                            except:
                                print(f"   {i}: [Ошибка чтения]")
                    except:
                        print("⚠️ Не удалось получить список кнопок")
                
            except Exception as e:
                print(f"❌ Ошибка при выборе черновика: {e}")
        else:
            print("⚠️ Черновики не найдены, пропускаем тест")
        
        # Тест 4: Поиск кнопки Next
        print("\n🧪 ТЕСТ 4: Поиск кнопки Next")
        print("-" * 40)
        
        try:
            next_button = driver.find_element(By.XPATH, 
                "//button[@data-testid='steps-next-button-primary']//span[contains(text(), 'Next')]/..")
            print("✅ Кнопка 'Next' найдена")
            
            # Кликаем на кнопку
            next_button.click()
            print("✅ Нажата кнопка 'Next'")
            time.sleep(random.uniform(5, 8))
            
            # Проверяем и закрываем всплывающую подсказку
            try:
                clear_button = driver.find_element(By.XPATH, 
                    "//button[contains(@class, 'button__ymbakhzRxO')]//span[contains(text(), 'Clear')]/..")
                print("🔍 Найдена всплывающая подсказка, закрываем...")
                clear_button.click()
                time.sleep(random.uniform(1, 2))
                print("✅ Всплывающая подсказка закрыта")
            except Exception:
                print("ℹ️ Всплывающая подсказка не найдена или уже закрыта")
            
        except Exception as e:
            print(f"❌ Ошибка при поиске кнопки Next: {e}")
            
            # Показываем доступные кнопки Next
            try:
                next_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), 'Next') or contains(text(), 'Далее')]")
                print(f"📋 Доступные кнопки Next ({len(next_buttons)}):")
                for i, btn in enumerate(next_buttons[:5]):
                    try:
                        btn_text = btn.text[:50] if btn.text else "Нет текста"
                        print(f"   {i}: {btn_text}")
                    except:
                        print(f"   {i}: [Ошибка чтения]")
            except:
                print("⚠️ Не удалось получить список кнопок Next")
        
        # Тест 5: Выбор склада
        print("\n🧪 ТЕСТ 5: Выбор склада")
        print("-" * 40)
        
        try:
            # Ищем поле выбора склада
            warehouse_input = driver.find_element(By.XPATH, 
                "//input[@id='warehouse' and @name='warehouse']")
            print("✅ Поле выбора склада найдено")
            
            # Кликаем на поле
            warehouse_input.click()
            time.sleep(1)
            print("✅ Клик по полю склада")
            
            # Ищем нужный склад в выпадающем списке
            warehouse_name = "СЦ Челябинск 2"  # Тестовый склад
            try:
                warehouse_option = driver.find_element(By.XPATH, 
                    f"//button[contains(@class, 'Dropdown-option')]//span[contains(text(), '{warehouse_name}')]/..")
                print(f"✅ Опция склада '{warehouse_name}' найдена")
                
                # Выбираем склад
                warehouse_option.click()
                print(f"✅ Выбран склад: {warehouse_name}")
                time.sleep(random.uniform(1, 2))
                
            except Exception as e:
                print(f"⚠️ Опция склада '{warehouse_name}' не найдена: {e}")
                
                # Показываем доступные опции
                try:
                    available_options = driver.find_elements(By.XPATH, "//button[contains(@class, 'Dropdown-option')]")
                    print(f"📋 Доступные опции складов ({len(available_options)}):")
                    for i, opt in enumerate(available_options[:5]):
                        try:
                            opt_text = opt.text[:50] if opt.text else "Нет текста"
                            print(f"   {i}: {opt_text}")
                        except:
                            print(f"   {i}: [Ошибка чтения]")
                except:
                    print("⚠️ Не удалось получить список доступных складов")
                
        except Exception as e:
            print(f"❌ Ошибка при выборе склада: {e}")
        
        # Тест 6: Проверка текущего состояния
        print("\n🧪 ТЕСТ 6: Проверка текущего состояния")
        print("-" * 40)
        
        try:
            current_url = driver.current_url
            page_title = driver.title
            print(f"🌐 Текущий URL: {current_url}")
            print(f"📄 Заголовок страницы: {page_title}")
            
            # Проверяем, на каком этапе мы находимся
            if "warehouse" in current_url.lower() or "склад" in page_title.lower():
                print("✅ Находимся на этапе выбора склада")
            elif "transit" in current_url.lower() or "транзит" in page_title.lower():
                print("✅ Находимся на этапе выбора транзитного склада")
            elif "supply" in current_url.lower() or "поставка" in page_title.lower():
                print("✅ Находимся на этапе выбора типа поставки")
            else:
                print("⚠️ Неизвестный этап")
                
        except Exception as e:
            print(f"❌ Ошибка при проверке состояния: {e}")
        
        print("\n✅ Тестирование Selenium действий завершено!")
        
        # Тест 7: Проверка конкретной заявки на бронирование
        print("\n🧪 ТЕСТ 7: Проверка заявки на бронирование")
        print("-" * 40)
        
        # Параметры заявки для проверки
        test_request = {
            "warehouse_name": "СЦ Челябинск 2",
            "supply_type": "📦 Короб", 
            "draft_index": 0,
            "slot_date": "29.08.2024",
            "coefficient": "Free"
        }
        
        print(f"📋 Проверяем заявку:")
        print(f"   🏭 Склад: {test_request['warehouse_name']}")
        print(f"   📦 Тип поставки: {test_request['supply_type']}")
        print(f"   📅 Дата слота: {test_request['slot_date']}")
        print(f"   🎯 Коэффициент: {test_request['coefficient']}")
        print(f"   🔢 Индекс черновика: {test_request['draft_index']}")
        print()
        
        try:
            # Проверяем, что мы находимся на правильной странице
            current_url = driver.current_url
            if "warehouse" not in current_url.lower():
                print("⚠️ Не на странице выбора склада, переходим...")
                # Если нужно, можно добавить переход на нужную страницу
            else:
                print("✅ Находимся на странице выбора склада")
            
            # Проверяем выбранный склад
            try:
                warehouse_field = driver.find_element(By.XPATH, 
                    "//input[@id='warehouse' and @name='warehouse']")
                warehouse_value = warehouse_field.get_attribute('value')
                print(f"🔍 Текущий выбранный склад: {warehouse_value}")
                
                if test_request['warehouse_name'] in warehouse_value:
                    print(f"✅ Склад '{test_request['warehouse_name']}' уже выбран")
                else:
                    print(f"⚠️ Склад '{test_request['warehouse_name']}' не выбран")
                    
            except Exception as e:
                print(f"⚠️ Не удалось проверить выбранный склад: {e}")
            
            # Проверяем тип поставки (если доступно)
            try:
                supply_type_elements = driver.find_elements(By.XPATH, 
                    "//div[contains(@class, 'Supplies-card')]//label[@data-name='Checkbox']")
                
                if supply_type_elements:
                    print(f"📦 Найдено типов поставок: {len(supply_type_elements)}")
                    
                    # Проверяем, выбран ли нужный тип
                    for i, element in enumerate(supply_type_elements):
                        try:
                            parent_card = element.find_element(By.XPATH, "./ancestor::div[contains(@class, 'Supplies-card')]")
                            card_text = parent_card.text[:100] if parent_card.text else ""
                            is_checked = element.is_selected()
                            
                            print(f"   Тип {i}: {card_text[:50]}... {'✅' if is_checked else '❌'}")
                            
                            # Если это короб и он выбран
                            if "короб" in card_text.lower() and is_checked:
                                print(f"✅ Тип поставки '{test_request['supply_type']}' выбран")
                                break
                        except:
                            continue
                    else:
                        print(f"⚠️ Тип поставки '{test_request['supply_type']}' не найден или не выбран")
                else:
                    print("ℹ️ Типы поставок не найдены на текущей странице")
                    
            except Exception as e:
                print(f"⚠️ Не удалось проверить тип поставки: {e}")
            
            # Проверяем дату (если доступно)
            try:
                # Ищем элементы с датой на странице
                date_elements = driver.find_elements(By.XPATH, 
                    "//*[contains(text(), '29.08') or contains(text(), '29.08.2024')]")
                
                if date_elements:
                    print(f"📅 Найдено элементов с датой {test_request['slot_date']}: {len(date_elements)}")
                    for i, elem in enumerate(date_elements[:3]):
                        try:
                            elem_text = elem.text[:50] if elem.text else "Нет текста"
                            print(f"   Элемент {i}: {elem_text}")
                        except:
                            print(f"   Элемент {i}: [Ошибка чтения]")
                else:
                    print(f"⚠️ Дата {test_request['slot_date']} не найдена на странице")
                    
            except Exception as e:
                print(f"⚠️ Не удалось проверить дату: {e}")
            
            # Проверяем коэффициент (если доступно)
            try:
                # Ищем элементы с коэффициентом
                coef_elements = driver.find_elements(By.XPATH, 
                    "//*[contains(text(), 'Free') or contains(text(), 'бесплатно') or contains(text(), '0')]")
                
                if coef_elements:
                    print(f"🎯 Найдено элементов с коэффициентом {test_request['coefficient']}: {len(coef_elements)}")
                    for i, elem in enumerate(coef_elements[:3]):
                        try:
                            elem_text = elem.text[:50] if elem.text else "Нет текста"
                            print(f"   Элемент {i}: {elem_text}")
                        except:
                            print(f"   Элемент {i}: [Ошибка чтения]")
                else:
                    print(f"⚠️ Коэффициент {test_request['coefficient']} не найден на странице")
                    
            except Exception as e:
                print(f"⚠️ Не удалось проверить коэффициент: {e}")
            
            # Итоговая проверка заявки
            print(f"\n📊 ИТОГОВАЯ ПРОВЕРКА ЗАЯВКИ:")
            print(f"   🎯 Цель: Забронировать поставку на {test_request['slot_date']}")
            print(f"   🏭 Склад: {test_request['warehouse_name']}")
            print(f"   📦 Тип: {test_request['supply_type']}")
            print(f"   🎯 Коэффициент: {test_request['coefficient']}")
            print(f"   📋 Черновик: индекс {test_request['draft_index']}")
            
            # Проверяем готовность к бронированию
            try:
                # Ищем кнопку подтверждения или бронирования
                confirm_buttons = driver.find_elements(By.XPATH, 
                    "//button[contains(text(), 'Подтвердить') or contains(text(), 'Confirm') or contains(text(), 'Забронировать')]")
                
                if confirm_buttons:
                    print(f"✅ Найдено кнопок подтверждения: {len(confirm_buttons)}")
                    for i, btn in enumerate(confirm_buttons[:3]):
                        try:
                            btn_text = btn.text[:50] if btn.text else "Нет текста"
                            print(f"   Кнопка {i}: {btn_text}")
                        except:
                            print(f"   Кнопка {i}: [Ошибка чтения]")
                else:
                    print("⚠️ Кнопки подтверждения не найдены")
                    
            except Exception as e:
                print(f"⚠️ Не удалось проверить кнопки подтверждения: {e}")
            
            print(f"\n🎯 Статус заявки: {'Готова к бронированию' if '✅' in driver.page_source else 'Требует дополнительной настройки'}")
            
        except Exception as e:
            print(f"❌ Ошибка при проверке заявки: {e}")
            import traceback
            traceback.print_exc()
        
        print("\n✅ Проверка заявки завершена!")
        
    except Exception as e:
        print(f"❌ Критическая ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()
        
        # Сохраняем скриншот при ошибке
        try:
            if driver:
                from datetime import datetime
                screenshot_name = f"error_screenshot_{datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
                driver.save_screenshot(screenshot_name)
                print(f"📸 Скриншот ошибки сохранен: {screenshot_name}")
        except:
            pass
    
    finally:
        # Закрываем браузер
        if driver:
            print("\n🔒 Закрываем браузер...")
            driver.quit()
            print("✅ Браузер закрыт")

def main():
    """Основная функция тестирования"""
    print("🧪 ТЕСТИРОВАНИЕ SELENIUM ДЕЙСТВИЙ ИЗ perform_autobook")
    print("=" * 70)
    print("🌐 Прямое использование Chrome драйвера")
    print("=" * 70)
    
    # Запускаем тестирование
    test_selenium_actions()
    
    print("\n🎯 ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")

if __name__ == "__main__":
    # Запускаем тестирование
    main()
