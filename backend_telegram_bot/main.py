import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.types import Message
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from handlers.start import start_router
from handlers.tarif import tarif_router
from handlers.payment import payment_router
from handlers.timeslots import timeslots_router
from handlers.auth import auth_router
from handlers.autobook import autobook_router
from handlers.webhook import webhook_router

logging.basicConfig(level=logging.DEBUG)

bot = Bot(token="7831567942:AAHjL__JAJJcZMSBbWNZXnw4hNeLCFt-03g")
dp = Dispatcher(storage=MemoryStorage())

dp.include_routers(
    start_router,
    autobook_router,
    auth_router,
    tarif_router,
    payment_router,
    timeslots_router,
    webhook_router
)

async def main():
    from handlers.autobook import check_all_pending_requests
    await check_all_pending_requests(bot)
    
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())