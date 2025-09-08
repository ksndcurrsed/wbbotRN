#!/bin/bash


echo "🔨 Полная пересборка всех Docker образов..."

# Останавливаем все контейнеры
echo "🛑 Останавливаем все контейнеры..."
docker compose down

# Удаляем все образы проекта
echo "🗑️ Удаляем старые образы..."
docker compose down --rmi all --volumes --remove-orphans

# Очищаем неиспользуемые образы и контейнеры
echo "🧹 Очищаем неиспользуемые ресурсы..."
docker system prune -f

# Пересобираем все образы без кэша
echo "🔨 Пересобираем все образы без кэша..."
docker compose build --no-cache

echo "✅ Пересборка завершена!"
echo "🚀 Теперь можно запустить сервисы: ./start_services.sh" 