# WB Bot Web App - Django

Django приложение для Telegram Web App интерфейса бота WB Bot.

## Установка

1. Установите зависимости:
```bash
pip install -r requirements.txt
```

2. Выполните миграции:
```bash
python manage.py migrate
```

3. Создайте суперпользователя (опционально):
```bash
python manage.py createsuperuser
```

4. Запустите сервер разработки:
```bash
python manage.py runserver
```

## Структура проекта

```
webapp_django/
├── webapp_django/          # Основные настройки Django
├── telegram_webapp/        # Приложение для Web App
├── templates/              # HTML шаблоны
│   └── telegram_webapp/
├── static/                 # Статические файлы
│   ├── css/
│   └── js/
└── requirements.txt        # Зависимости
```

## Страницы Web App

- `/webapp/` - Главная страница
- `/webapp/requests/` - Список запросов
- `/webapp/statistics/` - Статистика слотов
- `/webapp/analytics/` - Аналитика слотов
- `/webapp/quotas/` - Квоты - статистика
- `/webapp/redistribution/` - Перераспределение

## API Endpoints

- `GET /webapp/api/requests/` - Получение списка запросов
- `GET /webapp/api/statistics/` - Получение статистики

## Настройка для продакшена

1. Измените `DEBUG = False` в settings.py
2. Настройте `ALLOWED_HOSTS`
3. Измените `SECRET_KEY`
4. Настройте статические файлы для продакшена
5. Настройте базу данных

## Интеграция с aiogram ботом

Для интеграции с вашим aiogram ботом:

1. Обновите `WEBAPP_URL` в keyboards.py на URL вашего Django сервера
2. Добавьте логику получения данных из базы данных aiogram бота в views.py
3. Настройте аутентификацию пользователей

## Особенности

- Поддержка темной темы Telegram
- Адаптивный дизайн
- Интеграция с Telegram Web App API
- Bootstrap 5 для UI
- Chart.js для графиков 