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

# Переменные окружения
ENV PYTHONPATH=/app
ENV WEBHOOK_HOST=0.0.0.0
ENV WEBHOOK_PORT=8080

# Порт для webhook сервера
EXPOSE 8080

# Команда запуска
CMD ["python", "webhook_server.py"] 