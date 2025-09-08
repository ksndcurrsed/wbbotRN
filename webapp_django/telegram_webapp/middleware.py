import re
from django.http import HttpResponsePermanentRedirect

class NormalizeLeadingSlashesMiddleware:
    """Redirects URLs starting with '//' to a normalized single-slash path.
    Helps when upstream/proxy or callers produce paths like //webapp/...
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        print(f"🔍 DEBUG: MIDDLEWARE: Обрабатывается запрос {request.method} {request.path}")
        print(f"🔍 DEBUG: MIDDLEWARE: request.get_full_path() = {request.get_full_path()}")
        print(f"🔍 DEBUG: MIDDLEWARE: request.META.get('PATH_INFO') = {request.META.get('PATH_INFO')}")
        
        path = request.get_full_path()  # includes query string
        if request.path.startswith('//'):
            print(f"🔍 DEBUG: MIDDLEWARE: Обнарулен путь с двойным слешем, нормализуем")
            normalized_path = re.sub(r'^/+', '/', request.path)
            if request.META.get('QUERY_STRING'):
                normalized_path = f"{normalized_path}?{request.META['QUERY_STRING']}"
            print(f"🔍 DEBUG: MIDDLEWARE: Перенаправляем на {normalized_path}")
            return HttpResponsePermanentRedirect(normalized_path)
        
        print(f"🔍 DEBUG: MIDDLEWARE: Передаем запрос дальше")
        response = self.get_response(request)
        print(f"🔍 DEBUG: MIDDLEWARE: Получен ответ: {response.status_code}")
        return response 