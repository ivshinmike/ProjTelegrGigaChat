"""
Модуль для работы с GigaChat API.
Предоставляет функции для получения токена авторизации.
"""

import os
import ssl
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
from gigachat import GigaChat
import httpx
import urllib3


# Загружаем переменные окружения из .env файла
load_dotenv()


def _patch_gigachat_client_ssl(giga_instance):
    """
    Рекурсивно ищет и патчит все httpx.Client и httpx.AsyncClient внутри объекта GigaChat.
    """
    visited = set()
    
    def patch_client(client):
        if id(client) in visited:
            return
        visited.add(id(client))
        
        if isinstance(client, (httpx.Client, httpx.AsyncClient)):
            try:
                client.verify = False
            except:
                pass
            # Также патчим транспорт, если он есть
            try:
                if hasattr(client, '_transport'):
                    transport = client._transport
                    if transport is not None:
                        if hasattr(transport, '_pool'):
                            pool = transport._pool
                            if pool is not None and hasattr(pool, '_ssl_context'):
                                ssl_context = ssl.create_default_context()
                                ssl_context.check_hostname = False
                                ssl_context.verify_mode = ssl.CERT_NONE
                                pool._ssl_context = ssl_context
            except:
                pass
    
    def search_and_patch(obj, depth=0, max_depth=5):
        """Рекурсивно ищет httpx клиенты в объекте"""
        if depth > max_depth or id(obj) in visited:
            return
        visited.add(id(obj))
        
        # Патчим сам объект, если это httpx клиент
        patch_client(obj)
        
        # Проверяем все атрибуты (включая приватные)
        try:
            for attr_name in dir(obj):
                try:
                    attr = getattr(obj, attr_name, None)
                    if attr is not None and not isinstance(attr, (type, type(None).__class__)):
                        patch_client(attr)
                        # Рекурсивно проверяем вложенные объекты
                        if depth < max_depth and hasattr(attr, '__dict__'):
                            search_and_patch(attr, depth + 1, max_depth)
                except (AttributeError, TypeError):
                    pass
        except:
            pass
    
    # Начинаем поиск с корневого объекта
    search_and_patch(giga_instance)


def _format_time_remaining(seconds: int) -> str:
    """
    Преобразует секунды в человекочитаемый формат.
    
    Args:
        seconds: Количество секунд
        
    Returns:
        str: Отформатированная строка времени (например, "2 часа 30 минут 15 секунд")
    """
    if seconds < 0:
        return "истек"
    
    if seconds == 0:
        return "менее секунды"
    
    # Разбиваем на компоненты
    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60
    
    parts = []
    
    if days > 0:
        parts.append(f"{days} {_pluralize(days, 'день', 'дня', 'дней')}")
    if hours > 0:
        parts.append(f"{hours} {_pluralize(hours, 'час', 'часа', 'часов')}")
    if minutes > 0:
        parts.append(f"{minutes} {_pluralize(minutes, 'минута', 'минуты', 'минут')}")
    if secs > 0 and len(parts) < 2:  # Показываем секунды только если нет много компонентов
        parts.append(f"{secs} {_pluralize(secs, 'секунда', 'секунды', 'секунд')}")
    
    if not parts:
        return "менее секунды"
    
    return " ".join(parts)


def _pluralize(count: int, one: str, few: str, many: str) -> str:
    """
    Выбирает правильную форму слова в зависимости от числа.
    
    Args:
        count: Число
        one: Форма для 1, 21, 31, ...
        few: Форма для 2-4, 22-24, ...
        many: Форма для 5-20, 25-30, ...
        
    Returns:
        str: Правильная форма слова
    """
    if count % 10 == 1 and count % 100 != 11:
        return one
    elif 2 <= count % 10 <= 4 and (count % 100 < 10 or count % 100 >= 20):
        return few
    else:
        return many


def get_gigachat_token(credentials: str = None, verify_ssl: bool = None) -> tuple[str, int, str]:
    """
    Получает токен авторизации для GigaChat API.
    
    Args:
        credentials: Ключ авторизации. Если не указан, берется из переменной окружения GIGACHAT_CREDENTIALS.
        verify_ssl: Проверять ли SSL сертификаты. Если не указан, берется из переменной окружения GIGACHAT_VERIFY_SSL.
                    По умолчанию True. Установите False для работы с self-signed сертификатами.
    
    Returns:
        tuple[str, int, str]: Кортеж из трех значений:
            - str: Токен доступа
            - int: Секунды до истечения токена
            - str: Секунды в человекочитаемом формате (например, "2 часа 30 минут")
    
    Raises:
        ValueError: Если ключ авторизации не указан и не найден в переменных окружения
    """
    if credentials is None:
        credentials = os.getenv("GIGACHAT_CREDENTIALS")
        if credentials is None:
            raise ValueError(
                "Ключ авторизации не найден. Укажите его в параметре credentials "
                "или установите переменную окружения GIGACHAT_CREDENTIALS в файле .env"
            )
    
    if verify_ssl is None:
        verify_ssl_env = os.getenv("GIGACHAT_VERIFY_SSL", "True")
        verify_ssl = verify_ssl_env.lower() in ("true", "1", "yes")
    
    # Создаем клиент с настройками SSL
    if not verify_ssl:
        # Отключаем предупреждения о небезопасных HTTPS запросах
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        # Патчим httpx.Client чтобы все новые клиенты создавались с verify=False
        original_client_init = httpx.Client.__init__
        original_async_client_init = getattr(httpx, 'AsyncClient', None)
        if original_async_client_init:
            original_async_client_init = original_async_client_init.__init__
        
        def patched_client_init(self, *args, **kwargs):
            # Устанавливаем verify=False если не указано явно
            if 'verify' not in kwargs:
                kwargs['verify'] = False
            return original_client_init(self, *args, **kwargs)
        
        def patched_async_client_init(self, *args, **kwargs):
            # Устанавливаем verify=False если не указано явно
            if 'verify' not in kwargs:
                kwargs['verify'] = False
            return original_async_client_init(self, *args, **kwargs)
        
        # Применяем патч
        httpx.Client.__init__ = patched_client_init
        if original_async_client_init:
            httpx.AsyncClient.__init__ = patched_async_client_init
        
        try:
            giga = GigaChat(credentials=credentials)
            # После создания клиента, пытаемся найти и изменить httpx клиент внутри GigaChat
            _patch_gigachat_client_ssl(giga)
        finally:
            # Восстанавливаем оригинальные методы
            httpx.Client.__init__ = original_client_init
            if original_async_client_init:
                httpx.AsyncClient.__init__ = original_async_client_init
    else:
        giga = GigaChat(credentials=credentials)
    
    response = giga.get_token()
    
    # Извлекаем токен доступа
    access_token = response.access_token
    
    # Получаем время истечения (expires_at в миллисекундах)
    expires_at_ms = response.expires_at
    expires_at_seconds = expires_at_ms / 1000.0
    
    # Вычисляем текущее время в секундах
    current_time_seconds = time.time()
    
    # Вычисляем секунды до истечения
    seconds_remaining = int(expires_at_seconds - current_time_seconds)
    
    # Форматируем время в человекочитаемый вид
    time_remaining_str = _format_time_remaining(seconds_remaining)
    
    return access_token, seconds_remaining, time_remaining_str


def get_gigachat_client(credentials: str = None, verify_ssl: bool = None) -> GigaChat:
    """
    Создает и возвращает клиент GigaChat.
    
    Args:
        credentials: Ключ авторизации. Если не указан, берется из переменной окружения GIGACHAT_CREDENTIALS.
        verify_ssl: Проверять ли SSL сертификаты. Если не указан, берется из переменной окружения GIGACHAT_VERIFY_SSL.
                    По умолчанию True. Установите False для работы с self-signed сертификатами.
    
    Returns:
        GigaChat: Клиент GigaChat
    
    Raises:
        ValueError: Если ключ авторизации не указан и не найден в переменных окружения
    """
    if credentials is None:
        credentials = os.getenv("GIGACHAT_CREDENTIALS")
        if credentials is None:
            raise ValueError(
                "Ключ авторизации не найден. Укажите его в параметре credentials "
                "или установите переменную окружения GIGACHAT_CREDENTIALS в файле .env"
            )
    
    if verify_ssl is None:
        verify_ssl_env = os.getenv("GIGACHAT_VERIFY_SSL", "True")
        verify_ssl = verify_ssl_env.lower() in ("true", "1", "yes")
    
    # Создаем клиент с настройками SSL
    if not verify_ssl:
        # Отключаем предупреждения о небезопасных HTTPS запросах
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        
        # Патчим httpx.Client чтобы все новые клиенты создавались с verify=False
        original_client_init = httpx.Client.__init__
        original_async_client_init = getattr(httpx, 'AsyncClient', None)
        if original_async_client_init:
            original_async_client_init = original_async_client_init.__init__
        
        def patched_client_init(self, *args, **kwargs):
            # Устанавливаем verify=False если не указано явно
            if 'verify' not in kwargs:
                kwargs['verify'] = False
            return original_client_init(self, *args, **kwargs)
        
        def patched_async_client_init(self, *args, **kwargs):
            # Устанавливаем verify=False если не указано явно
            if 'verify' not in kwargs:
                kwargs['verify'] = False
            return original_async_client_init(self, *args, **kwargs)
        
        # Применяем патч
        httpx.Client.__init__ = patched_client_init
        if original_async_client_init:
            httpx.AsyncClient.__init__ = patched_async_client_init
        
        try:
            giga = GigaChat(credentials=credentials)
            # После создания клиента, пытаемся найти и изменить httpx клиент внутри GigaChat
            _patch_gigachat_client_ssl(giga)
        finally:
            # Восстанавливаем оригинальные методы
            httpx.Client.__init__ = original_client_init
            if original_async_client_init:
                httpx.AsyncClient.__init__ = original_async_client_init
        
        return giga
    else:
        return GigaChat(credentials=credentials)


if __name__ == "__main__":
    # Пример использования модуля
    try:
        # Отключаем проверку SSL для работы с self-signed сертификатами
        token, seconds, time_str = get_gigachat_token(verify_ssl=False)
        print(f"Токен доступа: {token}")
        print(f"Секунд до истечения: {seconds}")
        print(f"Время до истечения: {time_str}")
    except ValueError as e:
        print(f"Ошибка: {e}")
    except Exception as e:
        print(f"Ошибка при получении токена: {e}")