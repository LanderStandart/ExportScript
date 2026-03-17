import os
import threading
from functools import wraps
from typing import Callable, Any
from .registry import get_thread_context

def thread_controlled(max_threads: int = 1, force_sequential_if_nested: bool = True) -> Callable:
    """
    Декоратор для контроля создания потоков в методах
    """
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            context = get_thread_context()
            
            # Если мы уже во вложенном потоке и нужно принудительно последовательное выполнение
            if force_sequential_if_nested and context and context.level > 0:
                print(f"🔒 Принудительное последовательное выполнение {func.__name__} (уровень {context.level})")
                # Устанавливаем флаг для последовательного выполнения
                old_value = os.environ.get('FORCE_SEQUENTIAL_MODE')
                os.environ['FORCE_SEQUENTIAL_MODE'] = '1'
                try:
                    return func(*args, **kwargs)
                finally:
                    if old_value is None:
                        del os.environ['FORCE_SEQUENTIAL_MODE']
                    else:
                        os.environ['FORCE_SEQUENTIAL_MODE'] = old_value
            
            # Проверяем, можем ли создать потоки
            if context and not context.can_create_child():
                print(f"⚠️ Лимит дочерних потоков достигнут для {func.__name__}")
                # Выполняем последовательно
                return func(*args, **kwargs)
            
            # Обычное выполнение
            return func(*args, **kwargs)
        
        return wrapper
    return decorator

def sequential_in_nested_threads(func: Callable) -> Callable:
    """Декоратор для принудительно последовательного выполнения во вложенных потоках"""
    return thread_controlled(max_threads=1, force_sequential_if_nested=True)(func)

def limit_threads(max_threads: int) -> Callable:
    """Декоратор для ограничения количества потоков"""
    return thread_controlled(max_threads=max_threads, force_sequential_if_nested=False)