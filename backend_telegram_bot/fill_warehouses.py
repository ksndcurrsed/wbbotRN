import asyncio
from models import Warehouse
from core.database import async_session
from sqlalchemy import select, func
import aiohttp
from config import WB_API_KEY

WAREHOUSES_API_URL = "https://supplies-api.wildberries.ru/api/v1/warehouses"

async def fetch_warehouses():
    headers = {"Authorization": WB_API_KEY}
    async with aiohttp.ClientSession() as session:
        async with session.get(WAREHOUSES_API_URL, headers=headers) as resp:
            if resp.status != 200:
                print(f"Ошибка запроса к WB API: {resp.status}")
                return []
            data = await resp.json()
            warehouses = [w["name"] for w in data if "name" in w]
            return warehouses

async def fill_warehouses():
    async with async_session() as session:
        count = await session.scalar(select(func.count()).select_from(Warehouse))
        if count and count > 0:
            print("Таблица складов уже заполнена.")
            return
        warehouse_names = await fetch_warehouses()
        if not warehouse_names:
            print("Не удалось получить список складов с WB API.")
            return
        for name in warehouse_names:
            wh = Warehouse(name=name)
            session.add(wh)
        await session.commit()
        print(f"Добавлено {len(warehouse_names)} складов.")

if __name__ == "__main__":
    asyncio.run(fill_warehouses()) 