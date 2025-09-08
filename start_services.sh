#!/bin/bash

# Скрипт для автоматического запуска всех сервисов в правильном порядке
# Автор: Assistant
# Дата: $(date)

echo "🚀 Запуск сервисов WB Bot..."

# Проверяем наличие .env файла
if [ ! -f ".env" ]; then
    echo "❌ Файл .env не найден в корне проекта!"
    echo "Переместите .env из backend_telegram_bot/ в корень проекта:"
    echo "mv backend_telegram_bot/.env .env"
    exit 1
fi

echo "✅ .env файл найден"

# Проверяем, что nginx на хосте запущен
echo "🔍 Проверяем nginx на хосте..."
if ! systemctl is-active --quiet nginx; then
    echo "❌ Nginx на хосте не запущен!"
    echo "Запустите nginx: sudo systemctl start nginx"
    echo "И включите автозапуск: sudo systemctl enable nginx"
    exit 1
fi

echo "✅ Nginx на хосте работает"

# Останавливаем все контейнеры если они запущены
echo "🛑 Останавливаем существующие контейнеры..."
docker compose down

# Сначала запустим только postgres
echo "🐘 Запускаем PostgreSQL..."
docker compose up -d postgres

# Подождем и проверим, что postgres готов
echo "⏳ Ждем готовности PostgreSQL..."
sleep 10
docker compose logs postgres

# Запустим migrate
echo "🔄 Запускаем миграции базы данных..."
docker compose up -d migrate

# Подождем завершения migrate
echo "⏳ Ждем завершения миграций..."
sleep 30
docker compose logs migrate

# Запустим fill_warehouses
echo "📦 Запускаем заполнение складов..."
docker compose up -d fill_warehouses

# Подождем завершения fill_warehouses
echo "⏳ Ждем заполнения складов..."
sleep 30
docker compose logs fill_warehouses

# Теперь запустим основные сервисы (без nginx)
echo "🤖 Запускаем Telegram бот, Django и Webhook сервер..."
docker compose up -d telegram_bot webapp webhook_server

# Подождем готовности сервисов
echo "⏳ Ждем готовности сервисов..."
sleep 10

# Проверяем статус всех контейнеров
echo "📊 Статус всех контейнеров:"
docker compose ps

echo "✅ Все сервисы запущены!"
echo "🌐 Веб-приложение доступно по адресу: https://slot-wb-bot.ru/webapp/"
echo "🔗 Webhook доступен по адресу: https://slot-wb-bot.ru/webhook"
echo "📋 Nginx на хосте проксирует запросы к Docker контейнерам"

# Показываем логи для проверки
echo "📋 Последние логи:"
docker compose logs --tail=10 