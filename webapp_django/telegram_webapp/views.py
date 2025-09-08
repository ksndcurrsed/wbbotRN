from django.shortcuts import render
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from .models import TimeslotRequest, AutobookRequest, User
from datetime import datetime, date, timedelta
from collections import defaultdict
import json
import os
from django.db import connection
import logging
logger = logging.getLogger(__name__)
from django.utils import timezone

print("🔍 DEBUG: МОДУЛЬ VIEWS.PY ЗАГРУЖЕН!")
print("🔍 DEBUG: Все импорты успешны")
print("🔍 DEBUG: Время загрузки модуля:", datetime.now())
print("🔍 DEBUG: ID процесса:", os.getpid())

def mainmenu(request):
    """Главная страница web-app (теперь доступна по роуту zhopapeniszalupa)"""
    print(f"🔍 MAINMENU: Вызвана функция mainmenu для {request.path} с user_id={request.GET.get('user_id', 'N/A')}")
    print(f"🔍 MAINMENU: request.method = {request.method}")
    print(f"🔍 MAINMENU: request.META.get('PATH_INFO') = {request.META.get('PATH_INFO')}")
    print(f"🔍 MAINMENU: request.META.get('REQUEST_URI') = {request.META.get('REQUEST_URI')}")
    print(f"🔍 MAINMENU: request.META.get('HTTP_HOST') = {request.META.get('HTTP_HOST')}")
    
    user_id = request.GET.get('user_id', '')
    balance = 0
    subscription_status = "Нет подписки"
    
    logger.info(f"🔍 MAINMENU: Получен запрос с user_id: {user_id}")
    
    if user_id:
        try:
            from .models import User
            from datetime import datetime
            
            logger.info(f"🔍 MAINMENU: Импорты успешны, ищем пользователя {user_id}")
            
            # Получаем пользователя
            user = User.objects.filter(telegram_id=user_id).first()
            
            if not user:
                # Попробуем поиск по числовому ID
                try:
                    user_id_int = int(user_id)
                    user = User.objects.filter(telegram_id=user_id_int).first()
                except ValueError:
                    pass
            
            logger.info(f"🔍 MAINMENU: Пользователь найден: {user is not None}")
            
            if user:
                # Берем autobron_count как баланс перемещений
                balance = user.autobron_count
                logger.info(f"🔍 MAINMENU: autobron_count = {balance}")
                
                # Определяем статус подписки
                if user.subscription_until:
                    now = datetime.now()
                    if user.subscription_until > now:
                        subscription_status = f"До {user.subscription_until.strftime('%d.%m.%Y')}"
                    else:
                        subscription_status = "Подписка истекла"
                elif user.is_authorized:
                    subscription_status = "Авторизован"
                else:
                    subscription_status = "Не авторизован"
                
                logger.info(f"🔍 MAINMENU: subscription_status = {subscription_status}")
            else:
                logger.warning(f"🔍 MAINMENU: Пользователь с telegram_id {user_id} не найден в БД")
                
        except Exception as e:
            logger.error(f"❌ MAINMENU: Ошибка получения данных для mainmenu: {e}")
    else:
        print(f"🔍 DEBUG: user_id не передан")
        logger.info(f"🔍 MAINMENU: user_id не передан")
    
    print(f"🔍 DEBUG: Финальные значения - balance: {balance}, subscription_status: {subscription_status}")
    logger.info(f"🔍 MAINMENU: Финальные значения - balance: {balance}, subscription_status: {subscription_status}")
    
    context = {
        'title': 'WB Bot - Главная',
        'user_id': user_id,
        'init_data': request.GET.get('initData', ''),
        'balance': balance,
        'subscription_status': subscription_status
    }
    
    print(f"🔍 DEBUG: Контекст для шаблона: {context}")
    print(f"🔍 DEBUG: Рендерим шаблон: telegram_webapp/index.html")
    
    try:
        response = render(request, 'telegram_webapp/index.html', context)
        print(f"🔍 DEBUG: Шаблон успешно отрендерен, размер ответа: {len(response.content)} байт")
        return response
    except Exception as e:
        print(f"❌ DEBUG: Ошибка рендеринга шаблона: {e}")
        import traceback
        print(f"❌ DEBUG: {traceback.format_exc()}")
        # Возвращаем простой HTML в случае ошибки
        return HttpResponse(f"""
        <html><body>
        <h1>Ошибка рендеринга</h1>
        <p>Ошибка: {e}</p>
        <p>Попытка рендерить: telegram_webapp/index.html</p>
        <p>Контекст: {context}</p>
        </body></html>
        """)

def statistics(request):
    """Страница статистики слотов"""
    return render(request, 'telegram_webapp/statistics.html', {
        'title': 'Статистика слотов',
        'user_id': request.GET.get('user_id', ''),
    })

def analytics(request):
    """Страница аналитики слотов"""
    return render(request, 'telegram_webapp/analytics.html', {
        'title': 'Аналитика слотов',
        'user_id': request.GET.get('user_id', ''),
    })

def quotas(request):
    """Страница квот - статистика"""
    return render(request, 'telegram_webapp/quotas.html', {
        'title': 'Квоты - статистика',
        'user_id': request.GET.get('user_id', ''),
    })

def redistribution(request):
    """Страница перераспределения"""
    return render(request, 'telegram_webapp/redistribution.html', {
        'title': 'Перераспределение',
        'user_id': request.GET.get('user_id', ''),
    })

@csrf_exempt
@require_http_methods(["GET"])
def api_requests(request):
    """API для получения списка запросов с фильтрацией из реальной базы данных"""
    request_type = request.GET.get('type', 'current-search')
    user_id = request.GET.get('user_id', '')
    
    if not user_id:
        return JsonResponse({'requests': []})
    
    try:
        # Проверяем, существует ли пользователь (не блокируем выдачу, если его нет)
        user = User.objects.filter(telegram_id=user_id).first()
        if not user:
            pass
        
        if request_type == 'current-search':
            # Активные заявки поиска таймслотов
            requests = TimeslotRequest.objects.filter(
                telegram_id=user_id,
                status__in=['pending', 'searching', 'queued']
            ).order_by('-created_at')
            
        elif request_type == 'current-booking':
            # Активные заявки автоброни
            requests = AutobookRequest.objects.filter(
                telegram_id=user_id,
                status__in=['pending', 'searching', 'queued']
            ).order_by('-created_at')
            
        elif request_type == 'archive-search':
            # Архив поиска таймслотов
            requests = TimeslotRequest.objects.filter(
                telegram_id=user_id,
                status__in=['success', 'failed']
            ).order_by('-created_at')
            
        elif request_type == 'archive-booking':
            # Архив автоброни
            requests = AutobookRequest.objects.filter(
                telegram_id=user_id,
                status__in=['completed', 'failed']
            ).order_by('-created_at')
            
        else:
            requests = []
        
        # Если после выборки requests оказался QuerySet, материализуем список
        if hasattr(requests, 'values'):
            requests = list(requests)
        
        # Преобразуем в JSON
        requests_data = []
        for req in requests:
            request_data = {
                'id': req.id,
                'type': 'Поиск таймслота' if isinstance(req, TimeslotRequest) else 'Автобронь',
                'warehouse_name': req.warehouse_name or 'Не указан',
                'supply_type': req.supply_type or 'Не указан',
                'coefficient': req.coefficient or 'Не указан',
                'date_choice': req.date_choice or 'Не указана',
                'status': req.status,
                'created_at': req.created_at.isoformat(),
                'result_info': req.result_info
            }
            
            # Добавляем специфичные поля для автоброни
            if isinstance(req, AutobookRequest):
                request_data['profile_name'] = req.profile_name
                request_data['transit_warehouse'] = req.transit_warehouse
            
            requests_data.append(request_data)
        
        return JsonResponse({'requests': requests_data})
        
    except Exception as e:
        logger.error(f"Ошибка получения заявок: {e}")
        return JsonResponse({'requests': [], 'error': str(e)})

@csrf_exempt
@require_http_methods(["GET"])
def api_statistics(request):
    """API для получения статистики из реальной базы данных"""
    user_id = request.GET.get('user_id', '')
    
    if not user_id:
        return JsonResponse({'statistics': {
            'total_requests': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'success_rate': 0.0,
            'timeslot_requests': 0,
            'autobook_requests': 0
        }})
    
    try:
        # Получаем статистику из базы данных
        total_timeslots = TimeslotRequest.objects.filter(telegram_id=user_id).count()
        successful_timeslots = TimeslotRequest.objects.filter(
            telegram_id=user_id, 
            status='success'
        ).count()
        failed_timeslots = TimeslotRequest.objects.filter(
            telegram_id=user_id, 
            status='failed'
        ).count()
        
        total_autobooks = AutobookRequest.objects.filter(telegram_id=user_id).count()
        successful_autobooks = AutobookRequest.objects.filter(
            telegram_id=user_id, 
            status__in=['completed', 'success']
        ).count()
        failed_autobooks = AutobookRequest.objects.filter(
            telegram_id=user_id, 
            status='failed'
        ).count()
        
        total_requests = total_timeslots + total_autobooks
        successful_requests = successful_timeslots + successful_autobooks
        failed_requests = failed_timeslots + failed_autobooks
        
        success_rate = (successful_requests / total_requests * 100) if total_requests > 0 else 0
        
        data = {
            'statistics': {
                'total_requests': total_requests,
                'successful_requests': successful_requests,
                'failed_requests': failed_requests,
                'success_rate': round(success_rate, 1),
                'timeslot_requests': total_timeslots,
                'autobook_requests': total_autobooks
            }
        }
        
    except Exception as e:
        logger.error(f"Ошибка получения статистики: {e}")
        data = {
            'statistics': {
                'total_requests': 0,
                'successful_requests': 0,
                'failed_requests': 0,
                'success_rate': 0.0,
                'timeslot_requests': 0,
                'autobook_requests': 0
            },
            'error': str(e)
        }
    
    return JsonResponse(data)

@csrf_exempt
@require_http_methods(["GET"])
def api_statistics_by_date(request):
    """API для получения статистики автоброней по дате"""
    date_str = request.GET.get('date', '')
    user_id = request.GET.get('user_id', '')
    
    if not date_str:
        return JsonResponse({'warehouses': {}, 'total_bookings': 0})
    
    try:
        # Парсим дату
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        
        # Получаем все успешные автоброни за выбранную дату
        successful_autobooks = AutobookRequest.objects.filter(
            status__in=['completed', 'success'],
            created_at__date=target_date
        )
        
        # Фильтруем по пользователю если указан
        if user_id:
            successful_autobooks = successful_autobooks.filter(telegram_id=user_id)
        
        # Группируем по складам
        warehouses_data = {}
        total_bookings = 0
        
        for booking in successful_autobooks:
            warehouse_name = booking.warehouse_name or 'Неизвестный склад'
            supply_type = booking.supply_type or 'Короб'
            coefficient = booking.coefficient or 'x0'
            
            # Инициализируем структуру для склада
            if warehouse_name not in warehouses_data:
                warehouses_data[warehouse_name] = {
                    'total': 0
                }
            
            # Инициализируем структуру для типа поставки
            if supply_type not in warehouses_data[warehouse_name]:
                warehouses_data[warehouse_name][supply_type] = {}
            
            # Инициализируем структуру для даты
            date_formatted = target_date.strftime('%d.%m.%Y')
            if date_formatted not in warehouses_data[warehouse_name][supply_type]:
                warehouses_data[warehouse_name][supply_type][date_formatted] = {}
            
            # Инициализируем или увеличиваем счетчик для коэффициента
            if coefficient not in warehouses_data[warehouse_name][supply_type][date_formatted]:
                warehouses_data[warehouse_name][supply_type][date_formatted][coefficient] = 0
            
            warehouses_data[warehouse_name][supply_type][date_formatted][coefficient] += 1
            warehouses_data[warehouse_name]['total'] += 1
            total_bookings += 1
        
        return JsonResponse({
            'warehouses': warehouses_data,
            'total_bookings': total_bookings,
            'date': date_str
        })
        
    except ValueError:
        return JsonResponse({'error': 'Неверный формат даты'}, status=400)
    except Exception as e:
        logger.error(f"Ошибка получения статистики по дате: {e}")
        return JsonResponse({
            'warehouses': {},
            'total_bookings': 0,
            'error': str(e)
        })

@csrf_exempt
@require_http_methods(["GET"]) 
def api_analytics(request):
    """API для получения аналитики слотов"""
    supply_type_param = request.GET.get('supply_type', 'Короб')
    period = request.GET.get('period', 'week')
    user_id = request.GET.get('user_id', '')
    
    logger.info(f"🔍 API Analytics: supply_type={supply_type_param}, period={period}, user_id={user_id}")
    
    try:
        # Определяем диапазон дат
        today = date.today()
        if period == 'week':
            start_date = today - timedelta(days=6)  # 7 дней включая сегодня
            days_count = 7
        else:
            start_date = today - timedelta(days=29)  # 30 дней включая сегодня
            days_count = 30
        
        # Генерируем массив дат для заголовков таблицы
        dates = []
        for i in range(days_count):
            current_date = start_date + timedelta(days=i)
            dates.append({
                'full': current_date.strftime('%d.%m.%Y'),
                'short': current_date.strftime('%d.%m'),
                'day': current_date.strftime('%a').upper()[:2]
            })
        
        # Получаем все склады из БД
        from .models import Warehouse
        all_warehouses = list(Warehouse.objects.all().values_list('name', flat=True))
        logger.info(f"🔍 API Analytics: найдено {len(all_warehouses)} складов в БД")
        
        if not all_warehouses:
            logger.warning("⚠️ API Analytics: таблица складов пуста, используем демо-данные")
            all_warehouses = ['Москва', 'Санкт-Петербург', 'Екатеринбург', 'Новосибирск', 'Казань']
        
        # Получаем успешные автоброни за период
        autobooks = AutobookRequest.objects.filter(
            status__in=['completed', 'success'],
            created_at__date__gte=start_date,
            created_at__date__lte=today
        )
        
        # Фильтруем по типу поставки
        if supply_type_param.lower().startswith('короб'):
            # Ищем 'Короб', 'Box', и emoji
            autobooks = autobooks.filter(
                supply_type__isnull=False,
                supply_type__iregex=r'(короб|box|📦)'
            )
        else:
            # Палеты
            autobooks = autobooks.filter(
                supply_type__isnull=False,
                supply_type__iregex=r'(палет|pallet|monopallet|🗄️)'
            )
        
        # Фильтруем по пользователю если указан
        if user_id:
            autobooks = autobooks.filter(telegram_id=user_id)
        
        logger.info(f"🔍 API Analytics: найдено {autobooks.count()} автоброни за период")
        
        # Если нет данных, добавляем демо-данные
        if not autobooks.exists():
            logger.warning("⚠️ API Analytics: нет реальных данных, используем демо-данные")
            # Здесь можно добавить генерацию демо-данных для тестирования
        
        # Группируем данные по складам и датам
        warehouses_data = defaultdict(lambda: defaultdict(lambda: {
            'value': 0,
            'details': defaultdict(int)
        }))
        
        for booking in autobooks:
            warehouse_name = booking.warehouse_name or 'Неизвестный склад'
            coefficient = booking.coefficient or 'x0'
            booking_date = booking.created_at.date().strftime('%d.%m.%Y')
            
            # Увеличиваем счетчики
            warehouses_data[warehouse_name][booking_date]['value'] += 1
            warehouses_data[warehouse_name][booking_date]['details'][coefficient] += 1
        
        result_warehouses = {}
        
        # Сначала добавляем все склады из БД
        for warehouse_name in all_warehouses:
            result_warehouses[warehouse_name] = {}
        
        # Также добавляем склады из заявок
        for warehouse_name in warehouses_data.keys():
            if warehouse_name not in result_warehouses:
                result_warehouses[warehouse_name] = {}
        
        # Заполняем данными
        for warehouse_name in result_warehouses.keys():
            warehouse_dates = warehouses_data.get(warehouse_name, {})
            
            for date_info in dates:
                date_key = date_info['full']
                if date_key in warehouse_dates:
                    day_data = warehouse_dates[date_key]
                    total_bookings = day_data['value']
                    
                    # Формируем детали с процентами и цветами
                    details = []
                    for coeff, count in day_data['details'].items():
                        percentage = round((count / total_bookings) * 100)
                        
                        # Определяем цвет на основе коэффициента
                        coeff_num = int(''.join(filter(str.isdigit, coeff))) if any(ch.isdigit() for ch in coeff) else 0
                        if coeff_num <= 1:
                            color = 'green'
                        elif coeff_num <= 5:
                            color = 'orange'
                        else:
                            color = 'red'
                        
                        details.append({
                            'x': coeff,
                            'pct': f'{percentage}%',
                            'color': color
                        })
                    
                    result_warehouses[warehouse_name][date_key] = {
                        'value': total_bookings,
                        'details': details
                    }
        
        logger.info(f"✅ API Analytics: найдено {len(result_warehouses)} складов, {len(dates)} дат")
        return JsonResponse({
            'dates': dates,
            'warehouses': result_warehouses,
            'period': period,
            'supply_type': supply_type_param
        })
        
    except Exception as e:
        logger.error(f"❌ Ошибка получения аналитики: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return JsonResponse({
            'dates': [],
            'warehouses': {},
            'error': str(e)
        })

@csrf_exempt
@require_http_methods(["POST"])
def api_stop_request(request):
    """Останавливает выполнение заявки (таймслот или автобронь) по id.
    Параметры: id, kind ("Поиск таймслота" | "Автобронь"), user_id
    """
    req_id = request.GET.get('id') or request.POST.get('id')
    kind = request.GET.get('kind') or request.POST.get('kind')
    user_id = request.GET.get('user_id') or request.POST.get('user_id')
    if not req_id or not kind:
        return JsonResponse({ 'ok': False, 'error': 'missing_params' }, status=400)
    try:
        req_id_int = int(req_id)
    except ValueError:
        return JsonResponse({ 'ok': False, 'error': 'bad_id' }, status=400)
    try:
        stopped = False
        if kind == 'Поиск таймслота':
            # Помечаем как failed, чтобы не исполнялась (только для указанного пользователя)
            updated = TimeslotRequest.objects.filter(id=req_id_int, telegram_id=user_id).update(status='failed', result_info='Остановлено пользователем')
            stopped = updated > 0
            
            # Запускаем следующую заявку из очереди, если есть
            if stopped:
                try:
                    # Проверяем, есть ли заявки в очереди для этого пользователя
                    queued_autobooks = AutobookRequest.objects.filter(
                        telegram_id=user_id,
                        status='queued'
                    ).order_by('created_at')
                    
                    queued_timeslots = TimeslotRequest.objects.filter(
                        telegram_id=user_id,
                        status='queued'
                    ).order_by('created_at')
                    
                    # Если есть заявки в очереди, запускаем самую раннюю
                    if queued_autobooks.exists() or queued_timeslots.exists():
                        next_request = None
                        
                        # Определяем самую раннюю заявку из обеих очередей
                        if queued_autobooks.exists() and queued_timeslots.exists():
                            # Сравниваем даты создания
                            if queued_autobooks.first().created_at <= queued_timeslots.first().created_at:
                                next_request = queued_autobooks.first()
                            else:
                                next_request = queued_timeslots.first()
                        elif queued_autobooks.exists():
                            next_request = queued_autobooks.first()
                        else:
                            next_request = queued_timeslots.first()
                        
                        if next_request:
                            # Запускаем заявку (меняем статус на pending)
                            next_request.status = 'pending'
                            next_request.updated_at = timezone.now()
                            next_request.save()
                            
                            logger.info(f"Запущена следующая заявка из очереди: ID {next_request.id}, тип: {'Автобронь' if isinstance(next_request, AutobookRequest) else 'Поиск таймслота'}")
                            
                except Exception as e:
                    logger.error(f"Ошибка при попытке запуска следующей заявки: {e}")
        else:
            # Автобронь — помечаем только конкретную заявку пользователя
            updated = AutobookRequest.objects.filter(id=req_id_int, telegram_id=user_id).update(status='failed', result_info='Остановлено пользователем')
            stopped = updated > 0
            
            # Запускаем следующую заявку из очереди, если есть
            if stopped:
                try:
                    # Проверяем, есть ли заявки в очереди для этого пользователя
                    queued_autobooks = AutobookRequest.objects.filter(
                        telegram_id=user_id,
                        status='queued'
                    ).order_by('created_at')
                    
                    queued_timeslots = TimeslotRequest.objects.filter(
                        telegram_id=user_id,
                        status='queued'
                    ).order_by('created_at')
                    
                    # Если есть заявки в очереди, запускаем самую раннюю
                    if queued_autobooks.exists() or queued_timeslots.exists():
                        next_request = None
                        
                        # Определяем самую раннюю заявку из обеих очередей
                        if queued_autobooks.exists() and queued_timeslots.exists():
                            # Сравниваем даты создания
                            if queued_autobooks.first().created_at <= queued_timeslots.first().created_at:
                                next_request = queued_autobooks.first()
                            else:
                                next_request = queued_timeslots.first()
                        elif queued_autobooks.exists():
                            next_request = queued_autobooks.first()
                        else:
                            next_request = queued_timeslots.first()
                        
                        if next_request:
                            # Запускаем заявку (меняем статус на pending)
                            next_request.status = 'pending'
                            next_request.updated_at = timezone.now()
                            next_request.save()
                            
                            logger.info(f"Запущена следующая заявка из очереди: ID {next_request.id}, тип: {'Автобронь' if isinstance(next_request, AutobookRequest) else 'Поиск таймслота'}")
                            
                except Exception as e:
                    logger.error(f"Ошибка при попытке запуска следующей заявки: {e}")
        
        # Попробуем подтолкнуть очередь через сигнал в базу (опционально) или просто вернуть ok
        return JsonResponse({ 'ok': True, 'stopped': stopped })
    except Exception as e:
        logger.error(f"api_stop_request error: {e}")
        return JsonResponse({ 'ok': False, 'error': str(e) }, status=500)

@csrf_exempt
@require_http_methods(["GET"])
def api_redistribution(request):
    """API для получения статистики перераспределений"""
    week_offset = int(request.GET.get('week_offset', 0))
    user_id = request.GET.get('user_id', '')
    
    try:
        # Получаем все склады из БД
        from .models import Warehouse
        all_warehouses = list(Warehouse.objects.values_list('name', flat=True))
        
        # Вычисляем диапазон недели
        today = date.today()
        current_day = today.weekday()
        monday = today - timedelta(days=current_day) + timedelta(weeks=week_offset)
        sunday = monday + timedelta(days=6)
        
        date_range = f"{monday.strftime('%d.%m.%Y')} - {sunday.strftime('%d.%m.%Y')}"
        
        # Получаем успешные автоброни за выбранную неделю
        autobooks = AutobookRequest.objects.filter(
            status__in=['completed', 'success'],
            created_at__date__gte=monday,
            created_at__date__lte=sunday
        )
        
        # Фильтруем по пользователю если указан
        if user_id:
            autobooks = autobooks.filter(telegram_id=user_id)
        
        # Группируем данные по складам
        warehouse_stats = defaultdict(lambda: {'requests': 0, 'items': 0})
        
        for booking in autobooks:
            warehouse_name = booking.warehouse_name or 'Неизвестный склад'
            warehouse_stats[warehouse_name]['requests'] += 1
            warehouse_stats[warehouse_name]['items'] += 1
        
        # Формируем матрицу
        matrix = {}
        total_requests = 0
        total_items = 0
        
        # Заполняем матрицу
        for warehouse in all_warehouses:
            if warehouse in warehouse_stats:
                stats = warehouse_stats[warehouse]
                matrix_key = f"{warehouse}_{warehouse}"
                matrix[matrix_key] = {
                    'requests': stats['requests'],
                    'items': stats['items']
                }
                total_requests += stats['requests']
                total_items += stats['items']
        
        return JsonResponse({
            'range': date_range,
            'total_requests': total_requests,
            'total_items': total_items,
            'warehouses': all_warehouses,
            'matrix': matrix,
            'week_offset': week_offset
        })
        
    except Exception as e:
        logger.error(f"Ошибка получения статистики перераспределений: {e}")
        return JsonResponse({
            'range': 'Ошибка',
            'total_requests': 0,
            'total_items': 0,
            'warehouses': [],
            'matrix': {},
            'error': str(e)
        })

@csrf_exempt
@require_http_methods(["GET"])
def api_quotas(request):
    """API для получения данных движения товаров по складам"""
    user_id = request.GET.get('user_id', '')
    
    logger.info(f"🔍 API Quotas: user_id={user_id}")
    
    try:
        # Импортируем модель Warehouse
        from .models import Warehouse
        
        # Проверяем, есть ли склады в базе
        all_warehouses = list(Warehouse.objects.all().values_list('name', flat=True))
        logger.info(f"🔍 API Quotas: найдено {len(all_warehouses)} складов в БД")
        
        if not all_warehouses:
            logger.warning("⚠️ API Quotas: таблица складов пуста, используем демо-данные")
            all_warehouses = ['Москва', 'Санкт-Петербург', 'Екатеринбург', 'Новосибирск', 'Казань']
        
        end_date = date.today()
        start_date = end_date - timedelta(days=29)
        
        logger.info(f"🔍 API Quotas: период с {start_date} по {end_date}")
        
        # Получаем успешные автоброни за период (это поставки НА склад)
        autobooks_to = AutobookRequest.objects.filter(
            status__in=['completed', 'success'],
            created_at__date__gte=start_date,
            created_at__date__lte=end_date
        )
        
        # Фильтруем по пользователю если указан
        if user_id:
            autobooks_to = autobooks_to.filter(telegram_id=user_id)
            logger.info(f"🔍 API Quotas: фильтр по пользователю {user_id}")
        
        logger.info(f"🔍 API Quotas: найдено {autobooks_to.count()} автоброни за период")
        
        # Группируем данные по складам и датам
        warehouse_movement = defaultdict(lambda: {
            'total_to': 0,
            'total_from': 0,
            'daily_to': defaultdict(int),
            'daily_from': defaultdict(int)
        })
        
        # Обрабатываем поставки НА склад
        for booking in autobooks_to:
            warehouse_name = booking.warehouse_name or 'Неизвестный склад'
            booking_date = booking.created_at.date()
            
            warehouse_movement[warehouse_name]['total_to'] += 1
            warehouse_movement[warehouse_name]['daily_to'][booking_date] += 1
        
        # Для демонстрации добавляем фиктивные данные "со склада" (в реальности это должны быть данные о вывозе)
        # В будущем здесь можно добавить реальные данные о вывозе товаров
        for warehouse_name in all_warehouses:
            if warehouse_name in warehouse_movement:
                # Генерируем демо-данные для вывоза (примерно 30% от ввоза)
                total_to = warehouse_movement[warehouse_name]['total_to']
                demo_from = max(0, total_to // 3)  # Примерно треть от ввоза
                warehouse_movement[warehouse_name]['total_from'] = demo_from
                
                # Распределяем по дням
                for i in range(8):
                    check_date = end_date - timedelta(days=7-i)
                    to_count = warehouse_movement[warehouse_name]['daily_to'].get(check_date, 0)
                    from_count = max(0, to_count // 3)  # Примерно треть
                    warehouse_movement[warehouse_name]['daily_from'][check_date] = from_count

        # Формируем данные для каждого склада
        warehouses_data = []
        
        for warehouse in all_warehouses:
            movement = warehouse_movement.get(warehouse, {
                'total_to': 0, 'total_from': 0, 
                'daily_to': {}, 'daily_from': {}
            })
            
            # Генерируем данные для графиков (последние 8 дней)
            to_data = []
            from_data = []
            
            for i in range(8):
                check_date = end_date - timedelta(days=7-i)
                to_count = movement['daily_to'].get(check_date, 0)
                from_count = movement['daily_from'].get(check_date, 0)
                
                to_data.append(to_count)
                from_data.append(from_count)

            
            warehouses_data.append({
                'name': warehouse,
                'toWarehouse': movement['total_to'],
                'fromWarehouse': movement['total_from'],
                'toData': to_data,
                'fromData': from_data
            })
        
        # Сортируем по общему объему движения товаров
        warehouses_data.sort(key=lambda x: x['toWarehouse'] + x['fromWarehouse'], reverse=True)
        
        logger.info(f"✅ API Quotas: найдено {len(warehouses_data)} складов")
        return JsonResponse({
            'warehouses': warehouses_data,
            'period_days': 30,
            'chart_points': 8
        })
        
    except Exception as e:
        logger.error(f"❌ Ошибка получения данных квот: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return JsonResponse({
            'warehouses': [],
            'error': str(e)
        }, status=500)

@csrf_exempt
@require_http_methods(["GET"])
def api_main(request):
    """API для получения основных данных главной страницы"""
    user_id = request.GET.get('user_id', '')
    
    if not user_id:
        return JsonResponse({'error': 'user_id required'}, status=400)
    
    try:
        user = User.objects.filter(telegram_id=user_id).first()
        
        if not user:
            try:
                user_id_int = int(user_id)
                user = User.objects.filter(telegram_id=user_id_int).first()
            except ValueError:
                pass
        
        if user:
            balance = user.autobron_count
            
            if user.subscription_until:
                now = datetime.now()
                if user.subscription_until > now:
                    subscription_status = f"До {user.subscription_until.strftime('%d.%m.%Y')}"
                else:
                    subscription_status = "Подписка истекла"
            elif user.is_authorized:
                subscription_status = "Авторизован"
            else:
                subscription_status = "Не авторизован"
        else:
            balance = 0
            subscription_status = "Нет подписки"
        
        return JsonResponse({
            'balance': balance,
            'subscription_status': subscription_status,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"❌ API_MAIN: Ошибка получения данных: {e}")
        return JsonResponse({'error': str(e)}, status=500)

def api_check_updates(request):
    """API для проверки обновлений - безопасное автообновление"""
    user_id = request.GET.get('user_id', '')
    
    if not user_id:
        return JsonResponse({'error': 'user_id required'}, status=400)
    
    try:
        # Получаем только критически важные данные для автообновления
        user = User.objects.filter(telegram_id=user_id).first()
        
        if not user:
            try:
                user_id_int = int(user_id)
                user = User.objects.filter(telegram_id=user_id_int).first()
            except ValueError:
                pass
        
        if user:
            # Только баланс и статус подписки - минимум данных
            balance = user.autobron_count
            
            if user.subscription_until:
                now = datetime.now()
                if user.subscription_until > now:
                    subscription_status = f"До {user.subscription_until.strftime('%d.%m.%Y')}"
                else:
                    subscription_status = "Подписка истекла"
            elif user.is_authorized:
                subscription_status = "Авторизован"
            else:
                subscription_status = "Не авторизован"
        else:
            balance = 0
            subscription_status = "Нет подписки"
        
        return JsonResponse({
            'balance': balance,
            'subscription_status': subscription_status,
            'timestamp': datetime.now().isoformat(),
            'has_updates': True
        })
        
    except Exception as e:
        logger.error(f"❌ API_CHECK_UPDATES: Ошибка проверки обновлений: {e}")
        return JsonResponse({'error': str(e)}, status=500)

@csrf_exempt
@require_http_methods(["GET"])
def api_payment_history(request):
    """API для получения истории платежей пользователя"""
    user_id = request.GET.get('user_id', '')
    
    try:
        if not user_id:
            return JsonResponse({'payments': []})
        
        # Получаем платежи пользователя из БД
        from .models import Payment
        payments = Payment.objects.filter(
            telegram_id=user_id
        ).order_by('-date')[:20]
        
        # Преобразуем в JSON
        payments_data = []
        for payment in payments:
            # Определяем название услуги
            service_names = {
                'subscription': 'Подписка',
                'autobook': 'Автобронь',
                'timeslot': 'Поиск слотов',
                'redistribution': 'Перераспределение'
            }
            
            service_name = service_names.get(payment.service_type, payment.service_type)
            
            payments_data.append({
                'id': payment.id,
                'amount': float(payment.amount),
                'service_type': service_name,
                'status': payment.status,
                'date': payment.date.isoformat(),
                'provider_charge_id': payment.provider_payment_charge_id
            })
        
        return JsonResponse({
            'payments': payments_data,
            'total_count': len(payments_data)
        })
        
    except Exception as e:
        logger.error(f"Ошибка получения истории платежей: {e}")
        return JsonResponse({
            'payments': [],
            'error': str(e)
        })

def requests(request):
    """Страница списка запросов"""
    return render(request, 'telegram_webapp/requests.html', {
        'user_id': request.GET.get('user_id', ''),
        'init_data': request.GET.get('initData', ''),
    })

def draft_view(request):
    """Страница просмотра черновика"""
    draft_index = request.GET.get('draft_index')
    user_id = request.GET.get('user_id')
    
    if not draft_index or not user_id:
        context = {
            'draft_data': None,
            'draft_id': None,
            'user_id': None,
            'error': True
        }
        return render(request, 'telegram_webapp/draft_view.html', context)
    
    # Получаем данные черновика из файла
    draft_data = get_draft_data(user_id, draft_index)
    
    context = {
        'draft_data': draft_data,
        'draft_id': draft_index,
        'user_id': user_id,
        'error': draft_data is None
    }
    return render(request, 'telegram_webapp/draft_view.html', context)

def get_draft_data(user_id, draft_id):
    """Получает данные черновика из JSON файла"""
    import json
    import os
    
    if not user_id:
        return None
        
    # Базовая папка с пользователями. Монтируется в контейнер webapp как /app/users
    base_users_dir = os.environ.get("USERS_DIR", "/app/users")
    
    # Путь к файлу черновика в папке пользователя бота
    # users/user_{user_id}/profile_*/draft_{draft_id}.json
    user_folder = os.path.join(base_users_dir, f"user_{user_id}")
    
    if not os.path.exists(user_folder):
        return None
    
    # Ищем все профили пользователя
    profile_folders = []
    try:
        for item in os.listdir(user_folder):
            if item.startswith('profile_'):
                profile_folders.append(os.path.join(user_folder, item))
    except Exception as e:
        logger.error(f"Ошибка при поиске профилей: {e}")
        return None
    
    # Ищем файл черновика в каждом профиле
    for profile_folder in profile_folders:
        draft_file_path = os.path.join(profile_folder, f"draft_{draft_id}.json")
        if os.path.exists(draft_file_path):
            try:
                with open(draft_file_path, 'r', encoding='utf-8') as f:
                    draft_data = json.load(f)
                return draft_data
            except (FileNotFoundError, json.JSONDecodeError, Exception) as e:
                logger.error(f"Ошибка при чтении файла черновика {draft_file_path}: {e}")
                continue
    
    logger.warning(f"Черновик {draft_id} не найден в профилях пользователя {user_id}")
    return None

def auto_refresh_settings(request):
    """Страница настроек автообновления"""
    user_id = request.GET.get('user_id', '')
    
    context = {
        'title': 'Настройки автообновления',
        'user_id': user_id,
        'init_data': request.GET.get('initData', '')
    }
    
    return render(request, 'telegram_webapp/auto_refresh_settings.html', context)
