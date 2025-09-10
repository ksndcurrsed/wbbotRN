import os

try:
    from decouple import config
except ImportError:
    def config(key, default=None, cast=None):
        value = os.environ.get(key, default)
        if cast and value is not None:
            return cast(value)
        return value

# Telegram Bot Configuration
BOT_TOKEN = config("BOT_TOKEN")

# Database Configuration
DB_HOST = config('DB_HOST', 'localhost')
DB_PORT = config('DB_PORT', '5432')
DB_USER = config('DB_USER', 'bot_user')
DB_PASSWORD = config('DB_PASSWORD', 'bot_password123')
DB_NAME = config('DB_NAME', 'bot_db')
DB_URL = config("DB_URL", default=f"postgresql+asyncpg://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

# Payment Configuration
TELEGRAM_PAYMENTS_TOKEN = config("TELEGRAM_PAYMENTS_TOKEN")
YOOKASSA_SHOP_ID = config("YOOKASSA_SHOP_ID", default=1127615, cast=int)
YOOKASSA_SECRET_KEY = config("YOOKASSA_SECRET_KEY", default="test_-MD6Hlj6k5uBNGvv6Ld88BZMt9NApn_rEJC-0aqds8A")

# Tochka API Configuration
TOCHKA_CLIENT_ID = config("TOCHKA_CLIENT_ID", default="dc2c393d57eb6272eb6a1d1512cd3d1e")
TOCHKA_API_TOKEN = config("TOCHKA_API_TOKEN", default="eyJ0eXAiOiJKV1QiLCJhbGciOiJSUzI1NiJ9.eyJpc3MiOiIxNGE2N2QxMDIyZjA2Y2UxNTNmMjZmN2M2ZWQ4MmNmOSJ9.TUUKSph0mCpNfE8VlOhzpOmPH0YPKGl5sjEaDWawonlmYOhT8g-BTUDkeC_t-6E_SERNxkb2pfBWexo7-h-eDossTwbNY1rbWkPCI2YAJq-jM9egccI8DB1KwSA6qDVlDcfxU768TE_wjRPsi8OjpWD7sTa560z1tGKEqzC71LJw4rFPthrJ-K63NLklz4qmFGMKP4rAXIu0acvqINfFRc8mVgmjtxNEnLQuSZbEtFYiDL1aWJitGn65WYKWHLMzpnDgn2mvLIvlA-U_RabyIGqN02zMOipUbrSTcnEndxbV59no6zLIiXlAIWxsNtKjfPY9zSXYqLzfFpC8B7sS3fv35ZpyBxNBwOMVfFfI9eZWjtfs5ycXBq00nUtLJLE_h1-M7dWMvClQJ4MiOEoImvL_UMuZvX3LeaXJqB20xf77x6R2_xCIenhAPpS7W3ONMwUiPhwBwSkKhDSU30vB-axsy0x-u0BZrXH0LScw8wZnf2FbTZWkhWYJK9OI5hDx")
TOCHKA_CUSTOMER_CODE = config("TOCHKA_CUSTOMER_CODE", default="302601473")
TOCHKA_WEBHOOK_URL = config("TOCHKA_WEBHOOK_URL", default="https://00e833f9595d.ngrok-free.app")

# Pricing Configuration
SUBSCRIPTION_PRICE = config("SUBSCRIPTION_PRICE", default=1000, cast=int)
AUTOBOOK_PRICES = {
    1: config("AUTOBOOK_PRICE_1", default=100, cast=int),
    5: config("AUTOBOOK_PRICE_5", default=450, cast=int), 
    10: config("AUTOBOOK_PRICE_10", default=800, cast=int),
    20: config("AUTOBOOK_PRICE_20", default=1500, cast=int),
    50: config("AUTOBOOK_PRICE_50", default=3500, cast=int),
    100: config("AUTOBOOK_PRICE_100", default=6000, cast=int)
}

# Wildberries API Configuration
WB_API_KEY = config("WB_API_KEY")

# Redis Configuration
REDIS_HOST = config('REDIS_HOST', 'localhost')
REDIS_PORT = config('REDIS_PORT', 6379, cast=int)

# Web App Configuration  
WEBAPP_URL = config("WEBAPP_URL", default="http://localhost:8001/webapp/")