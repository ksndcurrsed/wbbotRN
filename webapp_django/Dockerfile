FROM python:3.11-slim

# Установка системных зависимостей
RUN apt-get update && apt-get install -y \
    libpq-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Создание рабочей директории
WORKDIR /app

# Копирование requirements.txt и установка Python зависимостей
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копирование кода приложения
COPY . .

# Переменные окружения для базы данных
ENV DB_HOST=postgres
ENV DB_PORT=5432
ENV DB_NAME=bot_db
ENV DB_USER=bot_user
ENV DB_PASSWORD=bot_password
ENV DJANGO_SETTINGS_MODULE=webapp_django.settings

# Создание директории для статических файлов
RUN mkdir -p /app/staticfiles

# Порт для Django приложения
EXPOSE 8001

# Скрипт для запуска с проверкой базы данных
COPY <<EOF /app/start.sh
#!/bin/bash
set -e

# Ждем готовности базы данных
echo "Waiting for database..."
while ! python manage.py check --database default 2>&1; do
    echo "Database is not ready yet. Waiting..."
    sleep 2
done

echo "Database is ready!"

# Собираем статические файлы
echo "Collecting static files..."
python manage.py collectstatic --noinput

# Запускаем сервер
echo "Starting Django server..."
exec python manage.py runserver 0.0.0.0:8001
EOF

RUN chmod +x /app/start.sh

# Команда для запуска Django сервера
CMD ["/app/start.sh"] 