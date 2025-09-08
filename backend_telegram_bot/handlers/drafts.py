import logging

# Отключаем логирование Selenium
logging.getLogger('selenium').setLevel(logging.ERROR)
logging.getLogger('urllib3').setLevel(logging.ERROR)
logging.getLogger('selenium.webdriver.remote.remote_connection').setLevel(logging.ERROR)

from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.context import FSMContext
from keyboards import main_menu_kb
import asyncio
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from states import DraftStates
from services import get_wb_session
from sqlalchemy.ext.asyncio import AsyncSession
import time
import os
import json
from datetime import datetime
from core.database import async_session
from handlers.auth import get_auth_manager
import re

drafts_router = Router()

class WildberriesDraftsManager:
    """Менеджер для работы с черновиками WB"""
    
    def __init__(self, user_id: int):
        self.user_id = user_id
        self.auth_manager = get_auth_manager(user_id)
        self.driver = None
        self.user_folder = f"users/user_{user_id}"
        
        # Создаем папку пользователя если не существует
        os.makedirs(self.user_folder, exist_ok=True)
    
    async def get_driver(self):
        """Получает драйвер от auth_manager"""
        if not self.driver:
            # Перед получением драйвера подхватываем сохраненный profile_path из БД
            try:
                async with async_session() as _session:
                    from services import get_wb_session as _get_wb_session
                    _profile_path = await _get_wb_session(_session, self.user_id)
                    if _profile_path:
                        self.auth_manager.profile_path = _profile_path
            except Exception:
                pass
            # Проверяем есть ли уже драйвер в auth_manager
            if hasattr(self.auth_manager, 'driver') and self.auth_manager.driver:
                self.driver = self.auth_manager.driver
            else:
                # Создаем новый драйвер через auth_manager
                self.driver = self.auth_manager.get_driver()
        
        # Гарантируем валидность сессии и запускаем keepalive
        try:
            await self.auth_manager.ensure_session_valid()
            await self.auth_manager.start_keepalive()
        except Exception:
            pass
        return self.driver

    def get_profile_folder(self, profile_name: str):
        """Создает и возвращает путь к папке профиля"""
        # Очищаем имя профиля от недопустимых символов
        clean_profile_name = re.sub(r'[<>:"/\\|?*]', '_', profile_name)
        profile_folder = os.path.join(self.user_folder, f"profile_{clean_profile_name}")
        os.makedirs(profile_folder, exist_ok=True)
        return profile_folder

    async def save_draft_to_json(self, draft_data: dict, profile_name: str, draft_index: int):
        """Сохраняет черновик в JSON файл с накоплением данных"""
        try:
            profile_folder = self.get_profile_folder(profile_name)
            json_file = os.path.join(profile_folder, f"draft_{draft_index}.json")
            
            # Удаляем существующий файл при перезапросе
            if os.path.exists(json_file):
                try:
                    os.remove(json_file)
                    print(f"🗑️ Удален существующий файл {json_file}")
                except Exception as e:
                    print(f"⚠️ Ошибка удаления существующего файла: {e}")
            
            # Добавляем метаданные
            json_data = {
                "user_id": self.user_id,
                "profile_name": profile_name,
                "draft_index": draft_index,
                "parsed_at": datetime.now().isoformat(),
                "draft_data": draft_data
            }
            
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(json_data, f, ensure_ascii=False, indent=2)
            
            print(f"✅ Черновик {draft_index} сохранен в {json_file}")
            return json_file
            
        except Exception as e:
            print(f"❌ Ошибка сохранения черновика {draft_index}: {e}")
            return None

    async def navigate_to_drafts_page(self):
        """Переход на страницу черновиков"""
        driver = await self.get_driver()
        drafts_url = "https://seller.wildberries.ru/supplies-management/drafts"
        
        # Проверяем, не находимся ли мы уже на нужной странице
        current_url = driver.current_url
        if drafts_url in current_url:
            print("✅ Уже находимся на странице черновиков")
            return True
        
        print(f"🔄 Переход на страницу черновиков: {drafts_url}")
        driver.get(drafts_url)
        
        # Ждем загрузки страницы черновиков
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '.Drafs-table-row__cell__asbozgK4G9'))
            )
            print("✅ Страница черновиков загружена")
            await asyncio.sleep(1)
            return True
        except TimeoutException:
            print("❌ Не удалось загрузить страницу черновиков")
            return False

    async def get_drafts_count(self):
        """Получает количество черновиков на странице"""
        try:
            if not await self.navigate_to_drafts_page():
                return 0
            
            driver = await self.get_driver()
            
            # Ищем кнопки черновиков
            draft_buttons = driver.find_elements(
                By.CSS_SELECTOR, 
                '.Drafs-table-row__cell__asbozgK4G9[id="tableSettings"]'
            )
            
            count = len(draft_buttons)
            print(f"🔍 Найдено черновиков: {count}")
            return count
            
        except Exception as e:
            print(f"❌ Ошибка получения количества черновиков: {e}")
            return 0

    async def wait_for_page_load(self, driver):
        """Ждет полной загрузки страницы"""
        try:
            # Ждем готовности документа
            WebDriverWait(driver, 10).until(
                lambda d: d.execute_script("return document.readyState") == "complete"
            )
            await asyncio.sleep(0.5)
            return True
        except:
            return False

    async def get_total_pages(self, driver):
        """Определяет общее количество страниц"""
        try:
            # Ищем все кнопки пагинации с числами
            page_buttons = driver.find_elements(By.CSS_SELECTOR, 'button.Pagination-button__iS2Kc\\+gMvR')
            page_numbers = []
            
            for button in page_buttons:
                text = button.text.strip()
                if text.isdigit():
                    page_numbers.append(int(text))
            
            if page_numbers:
                max_page = max(page_numbers)
                print(f"📄 Найдено страниц: {max_page}")
                return max_page
            else:
                print("📄 Пагинация не найдена, предполагаем 1 страницу")
                return 1
                
        except Exception as e:
            print(f"⚠️ Ошибка определения количества страниц: {e}")
            return 1

    async def go_to_page(self, driver, page_number):
        """Переходит на указанную страницу"""
        try:
            # Сначала ищем кнопку с нужным номером страницы
            page_buttons = driver.find_elements(By.CSS_SELECTOR, 'button.Pagination-button__iS2Kc\\+gMvR')
            
            for button in page_buttons:
                if button.text.strip() == str(page_number):
                    # Проверяем, не выбрана ли уже эта страница
                    if 'Pagination-button--isSelected' in button.get_attribute('class'):
                        print(f"✅ Страница {page_number} уже выбрана")
                        return True
                    
                    print(f"🔄 Переходим на страницу {page_number}")
                    driver.execute_script("arguments[0].click();", button)
                    
                    # Ждем загрузки новой страницы
                    await asyncio.sleep(1)
                    await self.wait_for_page_load(driver)
                    
                    # Ждем появления товаров
                    try:
                        WebDriverWait(driver, 5).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, '.Supply-table-row__S7CgsdoluN'))
                        )
                    except TimeoutException:
                        # Возможно, на странице нет товаров
                        pass
                    
                    print(f"✅ Переход на страницу {page_number} выполнен")
                    return True
            
            print(f"❌ Кнопка страницы {page_number} не найдена")
            return False
            
        except Exception as e:
            print(f"❌ Ошибка перехода на страницу {page_number}: {e}")
            return False

    async def parse_products_on_page(self, driver):
        """Парсит товары на текущей странице"""
        products = []
        
        try:
            # Ищем строки товаров
            rows = driver.find_elements(By.CSS_SELECTOR, '.Supply-table-row__S7CgsdoluN')
            print(f"📦 Товаров на странице: {len(rows)}")
            
            for row in rows:
                try:
                    product_data = {}
                    
                    # Получаем фото товара
                    try:
                        img_element = row.find_element(By.CSS_SELECTOR, '[id="imgSrc"] img')
                        product_data['photo'] = img_element.get_attribute('src')
                    except:
                        product_data['photo'] = None
                    
                    # Получаем штрихкод
                    try:
                        barcode_element = row.find_element(By.CSS_SELECTOR, '[id="barcode"] span')
                        product_data['barcode'] = barcode_element.text.strip()
                    except:
                        product_data['barcode'] = "Не найден"
                    
                    # Получаем количество
                    try:
                        quantity_element = row.find_element(By.CSS_SELECTOR, '[id="quantity"] span')
                        product_data['quantity'] = quantity_element.text.strip()
                    except:
                        product_data['quantity'] = "0"
                    
                    # Получаем название товара
                    try:
                        name_element = row.find_element(By.CSS_SELECTOR, '[id="subjectName"] a')
                        product_data['name'] = name_element.text.strip()
                        product_data['product_url'] = name_element.get_attribute('href')
                        
                        # Извлекаем nm_id из URL
                        url = product_data['product_url']
                        if '/catalog/' in url:
                            nm_id = url.split('/catalog/')[1].split('/')[0]
                            product_data['nm_id'] = nm_id
                        else:
                            product_data['nm_id'] = ""
                    except:
                        try:
                            name_element = row.find_element(By.CSS_SELECTOR, '[id="subjectName"] span')
                            product_data['name'] = name_element.text.strip()
                            product_data['product_url'] = ""
                            product_data['nm_id'] = ""
                        except:
                            product_data['name'] = "Название не найдено"
                            product_data['product_url'] = ""
                            product_data['nm_id'] = ""
                    
                    # Получаем артикул поставщика
                    try:
                        supplier_barcode_element = row.find_element(By.CSS_SELECTOR, '[id="nmSa"] span')
                        product_data['sku'] = supplier_barcode_element.text.strip()
                    except:
                        product_data['sku'] = "Не найден"
                    
                    # Получаем бренд
                    try:
                        brand_element = row.find_element(By.CSS_SELECTOR, '[id="brandName"] span')
                        product_data['brand'] = brand_element.text.strip()
                    except:
                        product_data['brand'] = "Не найден"
                    
                    # Получаем размер
                    try:
                        size_element = row.find_element(By.CSS_SELECTOR, '[id="tsName"] span')
                        product_data['size'] = size_element.text.strip()
                    except:
                        product_data['size'] = "Не найден"
                    
                    # Получаем цвет
                    try:
                        color_element = row.find_element(By.CSS_SELECTOR, '[id="colorName"] span')
                        product_data['color'] = color_element.text.strip()
                    except:
                        product_data['color'] = "Не найден"

                    products.append(product_data)
                    
                except Exception as e:
                    print(f"⚠️ Ошибка парсинга товара: {e}")
                    continue
                    
        except Exception as e:
            print(f"❌ Ошибка парсинга товаров на странице: {e}")
        
        return products

    async def parse_single_draft(self, draft_index: int, profile_name: str, callback=None):
        """Парсит один черновик и сохраняет в JSON"""
        try:
            # Переходим на страницу черновиков
            if not await self.navigate_to_drafts_page():
                return False
            
            driver = await self.get_driver()
            
            # Ищем кнопки черновиков
            draft_buttons = driver.find_elements(
                By.CSS_SELECTOR, 
                '.Drafs-table-row__cell__asbozgK4G9[id="tableSettings"]'
            )
            
            if draft_index > len(draft_buttons) or draft_index < 1:
                print(f"❌ Черновик {draft_index} не найден")
                return False
            
            button = draft_buttons[draft_index - 1]
            
            # Получаем информацию о черновике из строки таблицы
            try:
                row = button.find_element(By.XPATH, "./ancestor::tr | ./ancestor::div[contains(@class, 'table-row')]")
                
                # Ищем дату в строке
                date_text = "Дата не найдена"
                try:
                    date_elements = row.find_elements(By.CSS_SELECTOR, 'span')
                    for date_element in date_elements:
                        text = date_element.text.strip()
                        if re.match(r'\d{1,2}\.\d{1,2}\.\d{4}', text):
                            date_text = text
                            break
                except:
                    pass
                
                if date_text == "Дата не найдена":
                    date_text = datetime.now().strftime("%d.%m.%Y")
                    
            except Exception as e:
                print(f"Ошибка получения информации о черновике: {e}")
                date_text = datetime.now().strftime("%d.%m.%Y")
            
            print(f"🔄 Парсинг черновика {draft_index} от {date_text}")
            
            # Обновляем сообщение о начале парсинга черновика
            if callback:
                try:
                    await callback.message.edit_text(f"⏳ Открываем черновик {draft_index}...")
                except Exception as e:
                    print(f"⚠️ Ошибка обновления сообщения: {e}")
            
            # Сохраняем URL страницы черновиков
            drafts_page_url = driver.current_url
            
            # Кликаем по кнопке черновика
            try:
                driver.execute_script("arguments[0].click();", button)
                print("✅ Клик по кнопке черновика выполнен")
            except Exception as e:
                print(f"❌ Ошибка клика по кнопке черновика: {e}")
                return False
            
            # Ждем загрузки страницы с товарами
            await asyncio.sleep(2)
            await self.wait_for_page_load(driver)
            
            # Проверяем, есть ли товары в черновике
            try:
                # Пытаемся найти таблицу товаров
                WebDriverWait(driver, 5).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, '.Supply-table-row__S7CgsdoluN'))
                )
                print("✅ Найдены товары в черновике")
                has_products = True
            except TimeoutException:
                print("ℹ️ Товары в черновике не найдены (пустой черновик)")
                has_products = False
            
            all_products = []
            total_pages = 1
            
            if has_products:
                # Определяем количество страниц
                total_pages = await self.get_total_pages(driver)
                
                            # Парсим все страницы
            for page in range(1, total_pages + 1):
                print(f"🔄 Парсим страницу {page} из {total_pages}")
                
                # Обновляем сообщение для каждой страницы
                if callback:
                    try:
                        await callback.message.edit_text(f"⏳ Обрабатываем страницу {page} из {total_pages}...")
                    except Exception as e:
                        print(f"⚠️ Ошибка обновления сообщения: {e}")
                
                # Переходим на нужную страницу (если не первая)
                if page > 1:
                        success = await self.go_to_page(driver, page)
                        if not success:
                            print(f"⚠️ Не удалось перейти на страницу {page}, завершаем парсинг")
                            break
                    
                    # Парсим товары на текущей странице
                page_products = await self.parse_products_on_page(driver)
                all_products.extend(page_products)
                    
                print(f"✅ На странице {page} найдено {len(page_products)} товаров")
                    
                    # Небольшая пауза между страницами
                await asyncio.sleep(0.3)
            
            # Возвращаемся на страницу черновиков
            try:
                driver.get(drafts_page_url)
                await asyncio.sleep(1)
                await self.wait_for_page_load(driver)
            except Exception as e:
                print(f"⚠️ Ошибка возврата на страницу черновиков: {e}")
            
            # Обновляем сообщение о завершении парсинга черновика
            if callback:
                try:
                    await callback.message.edit_text(f"✅ Черновик {draft_index} обработан ({len(all_products)} товаров)")
                except Exception as e:
                    print(f"⚠️ Ошибка обновления сообщения: {e}")
            
            # Формируем данные черновика
            draft_data = {
                'draft_index': draft_index,
                'draft_date': date_text,
                'products_count': len(all_products),
                'products': all_products,
                'pages_parsed': total_pages,
                'is_empty': len(all_products) == 0
            }
            
            # Сохраняем в JSON
            json_file = await self.save_draft_to_json(draft_data, profile_name, draft_index)
            
            if json_file:
                if len(all_products) == 0:
                    print(f"✅ Черновик {draft_index} (пустой) сохранен в {json_file}")
                else:
                    print(f"✅ Черновик {draft_index} ({len(all_products)} товаров) сохранен в {json_file}")
                return True
            else:
                print(f"❌ Ошибка сохранения черновика {draft_index}")
                return False
            
        except Exception as e:
            print(f"❌ Ошибка парсинга черновика {draft_index}: {e}")
            # Пытаемся вернуться на страницу черновиков
            try:
                driver = await self.get_driver()
                driver.get("https://seller.wildberries.ru/supplies-management/drafts")
                await asyncio.sleep(2)
                await self.wait_for_page_load(driver)
            except:
                pass
            return False

    async def parse_all_drafts(self, profile_name: str, max_drafts: int = 10):
        """Парсит все черновики и сохраняет в JSON файлы"""
        try:
            # Получаем количество черновиков
            drafts_count = await self.get_drafts_count()
            
            if drafts_count == 0:
                print("❌ Черновики не найдены")
                return []
            
            # Ограничиваем количество черновиков
            actual_count = min(drafts_count, max_drafts)
            print(f"🔄 Начинаем парсинг {actual_count} черновиков из {drafts_count}")
            
            parsed_drafts = []
            
            for i in range(1, actual_count + 1):
                print(f"\n--- Парсинг черновика {i} из {actual_count} ---")
                
                success = await self.parse_single_draft(i, profile_name)
                
                if success:
                    parsed_drafts.append(i)
                    print(f"✅ Черновик {i} обработан")
                else:
                    print(f"❌ Ошибка обработки черновика {i}")
                
                # Пауза между черновиками
                if i < actual_count:
                    await asyncio.sleep(1)
            
            print(f"\n🎉 Парсинг завершен! Обработано {len(parsed_drafts)} из {actual_count} черновиков")
            return parsed_drafts
            
        except Exception as e:
            print(f"❌ Ошибка парсинга всех черновиков: {e}")
            return []

    async def parse_all_drafts_with_progress(self, profile_name: str, max_drafts: int = 10, callback=None):
        """Парсит все черновики с обновлением сообщения о прогрессе"""
        # Ранний ответ на callback, чтобы избежать таймаута Telegram
        if callback:
            try:
                await callback.answer()
            except Exception:
                pass
        try:
            # Получаем количество черновиков
            drafts_count = await self.get_drafts_count()
            
            if drafts_count == 0:
                print("❌ Черновики не найдены")
                if callback:
                    await callback.message.edit_text("❌ Черновики не найдены")
                return []
            
            # Ограничиваем количество черновиков
            actual_count = min(drafts_count, max_drafts)
            print(f"🔄 Начинаем парсинг {actual_count} черновиков из {drafts_count}")
            
            # Обновляем сообщение о начале парсинга
            if callback:
                try:
                    await callback.message.edit_text(f"⏳ Начинаем парсинг {actual_count} черновиков...")
                except Exception as e:
                    print(f"⚠️ Ошибка обновления сообщения: {e}")
            
            parsed_drafts = []
            
            for i in range(1, actual_count + 1):
                print(f"\n--- Парсинг черновика {i} из {actual_count} ---")
                
                # Обновляем сообщение о прогрессе
                if callback:
                    try:
                        await callback.message.edit_text(f"⏳ Собираем данные с черновика {i} из {actual_count}...")
                    except Exception as e:
                        print(f"⚠️ Ошибка обновления сообщения: {e}")
                
                success = await self.parse_single_draft(i, profile_name, callback)
                
                if success:
                    parsed_drafts.append(i)
                    print(f"✅ Черновик {i} обработан")
                else:
                    print(f"❌ Ошибка обработки черновика {i}")
                
                # Небольшая пауза между черновиками
                if i < actual_count:
                    await asyncio.sleep(0.5)
            
            print(f"\n🎉 Парсинг завершен! Обработано {len(parsed_drafts)} из {actual_count} черновиков")
            
            # Отвечаем на callback в конце
            if callback:
                try:
                    await callback.answer()
                except Exception as e:
                    print(f"⚠️ Ошибка ответа на callback: {e}")
            
            return parsed_drafts
            
        except Exception as e:
            print(f"❌ Ошибка парсинга всех черновиков: {e}")
            if callback:
                try:
                    await callback.message.edit_text(f"❌ Ошибка парсинга: {e}")
                except:
                    pass
            return []

    def clear_profile_drafts(self, profile_name: str):
        """Удаляет все JSON файлы черновиков для профиля"""
        try:
            profile_folder = self.get_profile_folder(profile_name)
            deleted_count = 0
            
            # Ищем все JSON файлы черновиков
            for filename in os.listdir(profile_folder):
                if filename.startswith('draft_') and filename.endswith('.json'):
                    filepath = os.path.join(profile_folder, filename)
                    
                    try:
                        os.remove(filepath)
                        deleted_count += 1
                        print(f"🗑️ Удален файл: {filename}")
                    except Exception as e:
                        print(f"⚠️ Ошибка удаления {filename}: {e}")
            
            print(f"✅ Удалено {deleted_count} файлов черновиков для профиля {profile_name}")
            return deleted_count
            
        except Exception as e:
            print(f"❌ Ошибка очистки черновиков профиля {profile_name}: {e}")
            return 0

    def get_saved_drafts(self, profile_name: str):
        """Получает список сохраненных черновиков для профиля"""
        try:
            profile_folder = self.get_profile_folder(profile_name)
            print(f"🔍 [get_saved_drafts] Ищем черновики в папке: {profile_folder}")
            
            # Проверяем существование папки
            if not os.path.exists(profile_folder):
                print(f"❌ [get_saved_drafts] Папка не существует: {profile_folder}")
                return []
            
            drafts = []
            
            # Получаем список всех файлов в папке
            all_files = os.listdir(profile_folder)
            print(f"🔍 [get_saved_drafts] Все файлы в папке: {all_files}")
            
            # Ищем все JSON файлы черновиков
            for filename in all_files:
                if filename.startswith('draft_') and filename.endswith('.json'):
                    filepath = os.path.join(profile_folder, filename)
                    
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            data = json.load(f)
                        
                        drafts.append({
                            'index': data['draft_data']['draft_index'],
                            'date': data['draft_data']['draft_date'],
                            'products_count': data['draft_data']['products_count'],
                            'parsed_at': data['parsed_at'],
                            'file_path': filepath
                        })
                    except Exception as e:
                        print(f"Ошибка чтения {filename}: {e}")
            
            # Сортируем по индексу
            drafts.sort(key=lambda x: x['index'])
            print(f"✅ [get_saved_drafts] Возвращаем {len(drafts)} черновиков")
            for draft in drafts:
                print(f"   📋 Черновик {draft['index']}: {draft['date']}")
            return drafts
            
        except Exception as e:
            print(f"❌ [get_saved_drafts] Ошибка получения сохраненных черновиков: {e}")
            import traceback
            traceback.print_exc()
            return []

# Глобальный словарь для хранения менеджеров черновиков
draft_managers = {}

def get_draft_manager(user_id: int):
    """Получает или создает менеджер черновиков для пользователя"""
    if user_id not in draft_managers:
        draft_managers[user_id] = WildberriesDraftsManager(user_id)
    return draft_managers[user_id]

@drafts_router.callback_query(lambda c: c.data and c.data.startswith('select_profile_'))
async def select_profile_handler(callback: CallbackQuery, state: FSMContext):
    """Обработчик выбора профиля - показывает меню действий"""
    telegram_id = callback.from_user.id
    
    # Сохраняем выбранный профиль
    profile_index = int(callback.data.split('_')[-1]) - 1
    await state.update_data(selected_profile_index=profile_index)
    
    # Получаем auth_manager для переключения профиля
    auth_manager = get_auth_manager(telegram_id)
    
    try:
        # Получаем список профилей
        profiles = await auth_manager.get_profiles()
        
        if profile_index < len(profiles):
            selected_profile = profiles[profile_index]
            print(f"🎯 Выбранный профиль: {selected_profile}")
            
            # Сохраняем имя профиля в state
            await state.update_data(selected_profile_name=selected_profile)
            
            # Проверяем текущий профиль и переключаем если нужно
            try:
                # Открываем мобильное меню профилей
                profile_button = auth_manager.driver.find_element(
                    By.CSS_SELECTOR, 'button[data-testid="mobile-menu-icon-profile-button-button-interface"]'
                )
                profile_button.click()
                await asyncio.sleep(2)
                
                # Ищем список поставщиков
                suppliers_list = WebDriverWait(auth_manager.driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, 'ul.suppliers-list_SuppliersList--is-new__list__8T4M7'))
                )
                
                # Ищем все элементы поставщиков
                supplier_items = suppliers_list.find_elements(
                    By.CSS_SELECTOR, 'li.suppliers-list_SuppliersList--is-new__item__6l5cP'
                )
                
                if profile_index < len(supplier_items):
                    # Ищем чекбокс в нужном элементе
                    checkbox = supplier_items[profile_index].find_element(
                        By.CSS_SELECTOR, 'span.checkbox_Checkbox__icon__J+Qyq.checkbox_Checkbox__icon--radio__2vWbx'
                    )
                    
                    # Кликаем по чекбоксу
                    checkbox.click()
                    await asyncio.sleep(1)
                    print("✅ Профиль успешно переключен!")
                else:
                    print(f"⚠️ Профиль с индексом {profile_index} не найден")
                        
            except Exception as e:
                print(f"⚠️ Ошибка переключения профиля: {e}")
        
    except Exception as e:
        print(f"Ошибка работы с профилями: {e}")
    
    # Показываем меню действий
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📥 Спарсить черновики в JSON", callback_data="parse_drafts_json")],
        [InlineKeyboardButton(text="📂 Показать сохраненные черновики", callback_data="show_saved_drafts")],
        [InlineKeyboardButton(text="🔙 Назад к профилям", callback_data="back_to_profiles")],
        [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
    ])
    
    await callback.message.edit_text(
        f"✅ <b>Профиль выбран:</b> {selected_profile}\n\n"
        "Выберите действие:",
        reply_markup=kb,
        parse_mode="HTML"
    )
    await callback.answer()

@drafts_router.callback_query(F.data == "parse_drafts_json")
async def parse_drafts_json_handler(callback: CallbackQuery, state: FSMContext):
    """Обработчик парсинга черновиков в JSON"""
    telegram_id = callback.from_user.id
    
    # Получаем данные из state
    data = await state.get_data()
    profile_name = data.get('selected_profile_name', 'unknown_profile')
    
    # Получаем менеджер черновиков
    draft_manager = get_draft_manager(telegram_id)
    
    # Проверяем, есть ли уже сохраненные черновики
    saved_drafts = draft_manager.get_saved_drafts(profile_name)
    
    if saved_drafts:
        # Если есть сохраненные черновики, показываем их
        result_text = f"📂 <b>Найдены сохраненные черновики</b>\n"
        result_text += f"👤 Профиль: {profile_name}\n"
        result_text += f"📋 Количество черновиков: {len(saved_drafts)}\n\n"
        
        for draft in saved_drafts:
            result_text += f"📋 <b>Черновик {draft['index']}</b>\n"
            result_text += f"   📅 Дата: {draft['date']}\n"
            result_text += f"   📦 Товаров: {draft['products_count']}\n"
            result_text += f"   ⏰ Спаршен: {draft['parsed_at'][:19]}\n\n"
        
        result_text += "Используйте кнопку '🔄 Перепарсить' для обновления данных."
        
        # Кнопки для продолжения
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📂 Показать детали", callback_data="show_saved_drafts")],
            [InlineKeyboardButton(text="🔄 Перепарсить", callback_data="parse_drafts_json_force")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")],
            [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
        ])
        
        await callback.message.edit_text(result_text, reply_markup=kb, parse_mode="HTML")
    else:
        # Если нет сохраненных черновиков, запускаем парсинг
        await callback.message.edit_text("⏳ Начинаем парсинг черновиков в JSON файлы...")
        
        try:
            # Запускаем парсинг всех черновиков с обновлением сообщения
            parsed_drafts = await draft_manager.parse_all_drafts_with_progress(profile_name, max_drafts=10, callback=callback)
            
            if parsed_drafts:
                # Показываем результат
                result_text = f"✅ <b>Парсинг завершен!</b>\n\n"
                result_text += f"📁 Профиль: {profile_name}\n"
                result_text += f"📋 Обработано черновиков: {len(parsed_drafts)}\n"
                result_text += f"📂 Папка: users/user_{telegram_id}/profile_{profile_name}\n\n"
                result_text += "Черновики сохранены в JSON файлы."
                
                # Кнопки для продолжения
                kb = InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📂 Показать сохраненные", callback_data="show_saved_drafts")],
                    [InlineKeyboardButton(text="🔄 Перепарсить", callback_data="parse_drafts_json_force")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")],
                    [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
                ])
                
                await callback.message.edit_text(result_text, reply_markup=kb, parse_mode="HTML")
            else:
                await callback.message.edit_text(
                    "❌ Не удалось спарсить черновики. Возможно, они отсутствуют или произошла ошибка.",
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                        [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="parse_drafts_json")],
                        [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")]
                    ])
                )
            
        except Exception as e:
            print(f"Ошибка парсинга черновиков: {e}")
            await callback.message.edit_text(
                "❌ Произошла ошибка при парсинге черновиков.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="parse_drafts_json")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")]
                ])
            )

@drafts_router.callback_query(F.data == "parse_drafts_json_force")
async def parse_drafts_json_force_handler(callback: CallbackQuery, state: FSMContext):
    """Обработчик принудительного парсинга черновиков в JSON (с удалением старых файлов)"""
    telegram_id = callback.from_user.id
    
    # Получаем данные из state
    data = await state.get_data()
    profile_name = data.get('selected_profile_name', 'unknown_profile')
    
    # Получаем менеджер черновиков
    draft_manager = get_draft_manager(telegram_id)
    
    # Показываем сообщение о начале очистки
    await callback.message.edit_text("🗑️ Очищаем старые файлы черновиков...")
    
    try:
        # Очищаем существующие JSON файлы перед новым парсингом
        deleted_count = draft_manager.clear_profile_drafts(profile_name)
        
        # Показываем сообщение о начале парсинга
        await callback.message.edit_text("⏳ Начинаем парсинг черновиков в JSON файлы...")
        
        # Запускаем парсинг всех черновиков с обновлением сообщения
        parsed_drafts = await draft_manager.parse_all_drafts_with_progress(profile_name, max_drafts=10, callback=callback)
        
        if parsed_drafts:
            # Показываем результат
            result_text = f"✅ <b>Парсинг завершен!</b>\n\n"
            result_text += f"📁 Профиль: {profile_name}\n"
            result_text += f"📋 Обработано черновиков: {len(parsed_drafts)}\n"
            result_text += f"🗑️ Удалено старых файлов: {deleted_count}\n"
            result_text += f"📂 Папка: users/user_{telegram_id}/profile_{profile_name}\n\n"
            result_text += "Черновики сохранены в JSON файлы."
            
            # Кнопки для продолжения
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="📂 Показать сохраненные", callback_data="show_saved_drafts")],
                [InlineKeyboardButton(text="🔄 Перепарсить", callback_data="parse_drafts_json_force")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
            
            await callback.message.edit_text(result_text, reply_markup=kb, parse_mode="HTML")
        else:
            await callback.message.edit_text(
                "❌ Не удалось спарсить черновики. Возможно, они отсутствуют или произошла ошибка.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="parse_drafts_json_force")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")]
                ])
            )
        
    except Exception as e:
        print(f"Ошибка парсинга черновиков: {e}")
        await callback.message.edit_text(
            "❌ Произошла ошибка при парсинге черновиков.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Попробовать еще раз", callback_data="parse_drafts_json_force")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")]
            ])
        )

@drafts_router.callback_query(F.data == "show_saved_drafts")
async def show_saved_drafts_handler(callback: CallbackQuery, state: FSMContext):
    """Показывает список сохраненных черновиков"""
    telegram_id = callback.from_user.id
    
    # Получаем данные из state
    data = await state.get_data()
    profile_name = data.get('selected_profile_name', 'unknown_profile')
    
    # Получаем менеджер черновиков
    draft_manager = get_draft_manager(telegram_id)
    
    try:
        # Получаем список сохраненных черновиков
        saved_drafts = draft_manager.get_saved_drafts(profile_name)
        
        if saved_drafts:
            result_text = f"📂 <b>Сохраненные черновики</b>\n"
            result_text += f"👤 Профиль: {profile_name}\n\n"
            
            for draft in saved_drafts:
                result_text += f"📋 <b>Черновик {draft['index']}</b>\n"
                result_text += f"   📅 Дата: {draft['date']}\n"
                result_text += f"   📦 Товаров: {draft['products_count']}\n"
                result_text += f"   ⏰ Спаршен: {draft['parsed_at'][:19]}\n\n"
            
            # Кнопки
            kb = InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Обновить список", callback_data="show_saved_drafts")],
                [InlineKeyboardButton(text="📥 Спарсить заново", callback_data="parse_drafts_json")],
                [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")],
                [InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu")]
            ])
            
            await callback.message.edit_text(result_text, reply_markup=kb, parse_mode="HTML")
        else:
            await callback.message.edit_text(
                f"📂 Сохраненные черновики для профиля '{profile_name}' не найдены.\n\n"
                "Сначала выполните парсинг черновиков.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                    [InlineKeyboardButton(text="📥 Спарсить черновики", callback_data="parse_drafts_json")],
                    [InlineKeyboardButton(text="🔙 Назад", callback_data=f"select_profile_{data.get('selected_profile_index', 0) + 1}")]
                ])
            )
        
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка получения сохраненных черновиков: {e}")
        await callback.message.edit_text("❌ Ошибка получения списка сохраненных черновиков.")
        await callback.answer()

@drafts_router.callback_query(F.data == "back_to_profiles")
async def back_to_profiles_handler(callback: CallbackQuery, state: FSMContext):
    """Возврат к списку профилей"""
    telegram_id = callback.from_user.id
    
    # Получаем менеджер авторизации
    auth_manager = get_auth_manager(telegram_id)
    
    try:
        # Получаем профили
        profiles = await auth_manager.get_profiles()
        
        if not profiles or len(profiles) == 0:
            await callback.message.edit_text("❌ Не удалось получить список профилей.")
            await callback.answer()
            return
        
        # Создаем кнопки для профилей
        profile_buttons = []
        for i, profile in enumerate(profiles):
            profile_buttons.append(
                InlineKeyboardButton(
                    text=profile, 
                    callback_data=f"select_profile_{i+1}"
                )
            )
        
        # Разбиваем кнопки по рядам (по 2)
        rows = [profile_buttons[i:i+2] for i in range(0, len(profile_buttons), 2)]
        
        # Добавляем служебные кнопки
        rows.append([
            InlineKeyboardButton(text="🏠 Домой", callback_data="main_menu"),
            InlineKeyboardButton(text="🔄 Обновить", callback_data="reload_profiles")
        ])
        rows.append([
            InlineKeyboardButton(text="❌ Закрыть", callback_data="close_menu")
        ])
        
        kb = InlineKeyboardMarkup(inline_keyboard=rows)
        
        await callback.message.edit_text(
            f"☑️ Кабинет WB: подключен\n☑️ Черновик: готов\n"
            "__________________________________\n"
            "Выберите кабинет WB:",
            reply_markup=kb
        )
        await callback.answer()
        
    except Exception as e:
        print(f"Ошибка возврата к профилям: {e}")
        await callback.message.edit_text("❌ Ошибка получения списка кабинетов.")
        await callback.answer()

@drafts_router.callback_query(F.data == "reload_profiles")
async def reload_profiles_handler(callback: CallbackQuery, state: FSMContext):
    """Перезагружает список профилей"""
    await back_to_profiles_handler(callback, state)

@drafts_router.callback_query(F.data == "close_menu")
async def close_menu_handler(callback: CallbackQuery):
    """Закрывает меню"""
    try:
        await callback.message.delete()
    except:
        pass
    await callback.answer("Меню закрыто")