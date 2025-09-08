"""
URL configuration for webapp_django project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include
from django.http import HttpResponse

print("🔍 DEBUG: ОСНОВНОЙ URLS.PY ЗАГРУЖЕН!")
print("🔍 DEBUG: Пытаемся импортировать telegram_webapp.urls")

try:
    from telegram_webapp import urls as telegram_urls
    print("🔍 DEBUG: telegram_webapp.urls успешно импортирован!")
    print("🔍 DEBUG: telegram_urls =", telegram_urls)
    print("🔍 DEBUG: telegram_urls.urlpatterns =", telegram_urls.urlpatterns)
except Exception as e:
    print(f"❌ DEBUG: Ошибка импорта telegram_webapp.urls: {e}")
    import traceback
    print(f"❌ DEBUG: {traceback.format_exc()}")

# Создаем отладочную view для проверки
def debug_view(request):
    print(f"🔍 DEBUG: DEBUG_VIEW вызван для {request.path}")
    print(f"🔍 DEBUG: request.GET = {dict(request.GET)}")
    print(f"🔍 DEBUG: request.META.get('PATH_INFO') = {request.META.get('PATH_INFO')}")
    
    # Показываем доступные роуты
    available_routes = [
        "/webapp/zhopapeniszalupa/ - Главная страница",
        "/webapp/requests/ - Список запросов", 
        "/webapp/statistics/ - Статистика",
        "/webapp/analytics/ - Аналитика",
        "/webapp/redistribution/ - Перераспределение",
        "/webapp/quotas/ - Квоты",
        "/debug/ - Эта отладочная страница"
    ]
    
    routes_html = "<br>".join([f"• {route}" for route in available_routes])
    
    return HttpResponse(f"""
    <h1>🔍 DEBUG: Путь {request.path} обработан debug_view</h1>
    <h2>Доступные роуты:</h2>
    {routes_html}
    <br><br>
    <strong>Попробуйте: <a href="/webapp/zhopapeniszalupa/?user_id=1747057123">/webapp/zhopapeniszalupa/?user_id=1747057123</a></strong>
    """)

urlpatterns = [
    path('admin/', admin.site.urls),
    path('debug/', debug_view, name='debug'),  # Добавляем отладочный endpoint
]

print("🔍 DEBUG: Основные urlpatterns созданы:", urlpatterns)
print("🔍 DEBUG: Количество основных URL паттернов:", len(urlpatterns))

# Добавляем telegram_webapp.urls с отладкой
print("🔍 DEBUG: Добавляем telegram_webapp.urls в urlpatterns...")
try:
    telegram_patterns = include('telegram_webapp.urls')
    print("🔍 DEBUG: telegram_patterns создан:", telegram_patterns)
    urlpatterns.append(path('webapp/', telegram_patterns))
    print("🔍 DEBUG: telegram_webapp.urls добавлен в urlpatterns")
    print("🔍 DEBUG: Теперь доступен роут /webapp/zhopapeniszalupa/")
except Exception as e:
    print(f"❌ DEBUG: Ошибка при добавлении telegram_webapp.urls: {e}")
    import traceback
    print(f"❌ DEBUG: {traceback.format_exc()}")

print("🔍 DEBUG: Финальные urlpatterns:", urlpatterns)
print("🔍 DEBUG: Количество финальных URL паттернов:", len(urlpatterns))

# Показываем детальную информацию о каждом паттерне
for i, pattern in enumerate(urlpatterns):
    print(f"🔍 DEBUG: Паттерн {i}: {pattern}")
    if hasattr(pattern, 'url_patterns'):
        print(f"🔍 DEBUG:   Включает паттерны: {pattern.url_patterns}")
        for j, sub_pattern in enumerate(pattern.url_patterns):
            print(f"🔍 DEBUG:     Подпаттерн {j}: {sub_pattern}")
