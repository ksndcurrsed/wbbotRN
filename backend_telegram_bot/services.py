from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from models import User
import json
from datetime import datetime, timedelta

async def save_wb_session(session: AsyncSession, telegram_id: int, phone: str, profile_path: str):
    result = await session.execute(select(User).where(User.telegram_id == telegram_id))
    user = result.scalar_one_or_none()
    new_user_created = False
    if user:
        user.phone = phone
        user.wb_session = {"profile_path": profile_path}
        user.is_authorized = True
    else:
        # Новый пользователь: даём тестовую подписку на 1 месяц и 3 автоброни
        user = User(
            telegram_id=telegram_id,
            phone=phone,
            wb_session={"profile_path": profile_path},
            is_authorized=True,
            subscription_until=datetime.utcnow() + timedelta(days=30),
            autobron_count=3,
        )
        session.add(user)
        new_user_created = True
    await session.commit()
    if new_user_created:
        try:
            from main import bot
            await bot.send_message(telegram_id, "Вам выданы 1 месяц подписки и 3 авто-брони для проверки нашего бота")
        except Exception:
            pass

async def get_wb_session(session: AsyncSession, telegram_id: int):
    result = await session.execute(select(User).where(User.telegram_id == telegram_id, User.is_authorized == True))
    user = result.scalar_one_or_none()
    if user and user.wb_session and "profile_path" in user.wb_session:
        return user.wb_session["profile_path"]
    return None

def set_cookies_and_localstorage_in_selenium(driver, cookies: list, local_storage: dict, url: str = "https://seller.wildberries.ru/"):
    """
    Восстанавливает сессию WB на целевой странице кабинета (НЕ /login).
    Используется как фолбэк к профилю Chrome; существующие cookies не очищаются.
    :param driver: Selenium WebDriver
    :param cookies: список cookies
    :param local_storage: dict localStorage
    :param url: url кабинета WB (по умолчанию https://seller.wildberries.ru/)
    """
    driver.get(url)
    # Не очищаем существующие cookies из профиля; лишь добавляем недостающие
    try:
        allowed_keys = {"name","value","path","domain","secure","httpOnly","expiry","sameSite"}
        for cookie in cookies or []:
            try:
                if not isinstance(cookie, dict):
                    continue
                name = cookie.get("name")
                value = cookie.get("value")
                if not name or value is None:
                    continue
                sanitized = {k: cookie[k] for k in allowed_keys if k in cookie}
                driver.add_cookie(sanitized)
            except Exception:
                continue
    except Exception:
        pass
    # Установка localStorage через JS
    try:
        for key, value in (local_storage or {}).items():
            try:
                driver.execute_script("window.localStorage.setItem(arguments[0], arguments[1]);", key, value)
            except Exception:
                pass
    except Exception:
        pass
    try:
        driver.refresh()
    except Exception:
        pass 