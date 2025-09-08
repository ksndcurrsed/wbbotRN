from aiogram import Router, F
from aiogram.types import Message, CallbackQuery
from keyboards import tarif_menu_kb
from core.database import async_session

tarif_router = Router()

@tarif_router.callback_query(F.data == "menu_subscription")
async def tarif_menu(callback: CallbackQuery):
    telegram_id = callback.from_user.id
    
    # Получаем информацию о пользователе
    phone_text = ""
    subscription_text = "Подписка не активна"
    
    try:
        async with async_session() as session:
            from models import User
            from sqlalchemy.future import select
            import datetime
            
            result = await session.execute(select(User).where(User.telegram_id == telegram_id))
            user = result.scalar_one_or_none()
            
            if user and user.is_authorized and user.phone:
                phone_text = f"\nВаш номер: {user.phone}"
                
                # Проверяем статус подписки
                if user.subscription_until:
                    now = datetime.datetime.utcnow()
                    if user.subscription_until > now:
                        # Подписка активна
                        subscription_text = f"Подписка активна до {user.subscription_until.strftime('%d.%m.%Y')}"
                    else:
                        # Подписка истекла
                        subscription_text = "Подписка истекла"
                else:
                    # Подписка не была оформлена
                    subscription_text = "Подписка не активна"
                    
    except Exception as e:
        pass
    
    await callback.message.delete()
    await callback.message.answer(
        f"💰 Тарифы:\n"
        f"100 ₽ - Подписка на 30 дней\n"
        f"100 ₽ - 1 автобронь\n"
        f"500 ₽ - 5 автоброней\n"
        f"1000 ₽ - 10 автоброней\n"
        f"3000 ₽ - 30 автоброней\n"
        f"10000 ₽ - 100 автоброней{phone_text}\n\n"
        f"{subscription_text}",
        reply_markup=tarif_menu_kb
    )
    await callback.answer()