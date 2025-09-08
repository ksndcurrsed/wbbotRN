from django.urls import path
from . import views

print("🔍 URLS: telegram_webapp.urls загружен")
print("🔍 URLS: views.mainmenu доступен:", views.mainmenu is not None)

app_name = 'telegram_webapp'

urlpatterns = [
    # Основные страницы веб-приложения
    path('zhopapeniszalupa/', views.mainmenu, name='zhopapeniszalupa'),  # Главная страница
    path('requests/', views.requests, name='requests'),
    path('statistics/', views.statistics, name='statistics'),
    path('analytics/', views.analytics, name='analytics'),
    path('redistribution/', views.redistribution, name='redistribution'),
    path('quotas/', views.quotas, name='quotas'),
    
    # Просмотр черновика
    path('draft_view/', views.draft_view, name='draft_view'),
    
    # Настройки автообновления
    path('auto-refresh-settings/', views.auto_refresh_settings, name='auto_refresh_settings'),
    
    # API endpoints
    path('api/requests/', views.api_requests, name='api_requests'),
    path('api/statistics/', views.api_statistics, name='api_statistics'),
    path('api/statistics-by-date/', views.api_statistics_by_date, name='api_statistics_by_date'),
    path('api/analytics/', views.api_analytics, name='api_analytics'),
    path('api/redistribution/', views.api_redistribution, name='api_redistribution'),
    path('api/quotas/', views.api_quotas, name='api_quotas'),
    path('api/main/', views.api_main, name='api_main'),
    path('api/check-updates/', views.api_check_updates, name='api_check_updates'),
    path('api/payment-history/', views.api_payment_history, name='api_payment_history'),
    path('api/stop-request/', views.api_stop_request, name='api_stop_request'),
]

print(f"🔍 URLS: Создано {len(urlpatterns)} URL паттернов") 