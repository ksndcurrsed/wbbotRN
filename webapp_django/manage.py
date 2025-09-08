#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys

print("🔍 DEBUG: MANAGE.PY ЗАГРУЖЕН!")
print("🔍 DEBUG: Python version:", sys.version)
print("🔍 DEBUG: Python path:", sys.path)

def main():
    """Run administrative tasks."""
    print("🔍 DEBUG: Функция main() вызвана")
    print("🔍 DEBUG: sys.argv =", sys.argv)
    
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'webapp_django.settings')
    print("🔍 DEBUG: DJANGO_SETTINGS_MODULE установлен:", os.environ.get('DJANGO_SETTINGS_MODULE'))
    
    try:
        print("🔍 DEBUG: Импортируем django.core.management...")
        from django.core.management import execute_from_command_line
        print("🔍 DEBUG: django.core.management успешно импортирован")
    except ImportError as exc:
        print(f"❌ DEBUG: Ошибка импорта Django: {exc}")
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    
    print("🔍 DEBUG: Вызываем execute_from_command_line...")
    execute_from_command_line(sys.argv)
    print("🔍 DEBUG: execute_from_command_line завершен")


if __name__ == '__main__':
    print("🔍 DEBUG: MANAGE.PY запущен как основной модуль")
    main()
