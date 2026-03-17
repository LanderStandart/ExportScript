# thread_manager/registry.py
import threading
import time
from typing import Dict, Optional

# Перенесите настройки прямо в файл, чтобы избежать циклических импортов
MAX_THREAD_DEPTH = 2
MAX_TOTAL_THREADS = 12
MAX_THREADS_PER_LEVEL = {
    0: 4,  # На первом уровне максимум 4 потока
    1: 2,  # На втором уровне максимум 2 потока на каждый родительский
    2: 1   # На третьем уровне только последовательное выполнение
}

# Thread-local storage
thread_local_data = threading.local()

class ThreadContext:
    """Контекст для управления потоками"""
    def __init__(self, level=0, parent_id=None):
        self.level = level
        self.parent_id = parent_id
        self.thread_id = threading.current_thread().ident
        self.children_count = 0
        self.max_children = MAX_THREADS_PER_LEVEL.get(level, 1)
    
    def can_create_child(self):
        """Проверить, можно ли создать дочерний поток"""
        if self.level >= MAX_THREAD_DEPTH:
            return False
        if self.children_count >= self.max_children:
            return False
        return True
    
    def register_child(self):
        """Зарегистрировать дочерний поток"""
        self.children_count += 1

# Глобальный реестр потоков
thread_registry = {
    'lock': threading.Lock(),
    'active_count': 0,
    'threads_by_level': {level: 0 for level in range(MAX_THREAD_DEPTH + 1)},
    'thread_tree': {}
}

def get_thread_context() -> ThreadContext:
    """Получить контекст текущего потока"""
    if not hasattr(thread_local_data, 'context'):
        thread_local_data.context = ThreadContext()
    return thread_local_data.context

def set_thread_context(context: ThreadContext) -> None:
    """Установить контекст для текущего потока"""
    thread_local_data.context = context

def can_create_thread(parent_context: Optional[ThreadContext] = None) -> bool:
    """Проверить, можно ли создать новый поток"""
    with thread_registry['lock']:
        # Проверяем общий лимит
        if thread_registry['active_count'] >= MAX_TOTAL_THREADS:
            return False
        
        # Если есть родительский контекст, проверяем его ограничения
        if parent_context:
            if not parent_context.can_create_child():
                return False
            
            # Проверяем лимит для уровня
            next_level = parent_context.level + 1
            if next_level > MAX_THREAD_DEPTH:
                return False
            
            level_limit = MAX_THREADS_PER_LEVEL.get(next_level, 0)
            if thread_registry['threads_by_level'].get(next_level, 0) >= level_limit:
                return False
        
        return True

def register_thread(parent_context: Optional[ThreadContext] = None) -> Optional[ThreadContext]:
    """Зарегистрировать новый поток"""
    with thread_registry['lock']:
        if thread_registry['active_count'] >= MAX_TOTAL_THREADS:
            return None
        
        # Определяем уровень нового потока
        level = 0 if parent_context is None else parent_context.level + 1
        
        # Создаем контекст для нового потока
        new_context = ThreadContext(level, parent_context.thread_id if parent_context else None)
        
        # Регистрируем поток
        thread_registry['active_count'] += 1
        thread_registry['threads_by_level'][level] = thread_registry['threads_by_level'].get(level, 0) + 1
        
        # Обновляем дерево потоков
        thread_id = new_context.thread_id
        thread_registry['thread_tree'][thread_id] = {
            'level': level,
            'parent': parent_context.thread_id if parent_context else None,
            'children': []
        }
        
        # Регистрируем как дочерний у родителя
        if parent_context:
            parent_context.register_child()
            parent_id = parent_context.thread_id
            if parent_id in thread_registry['thread_tree']:
                thread_registry['thread_tree'][parent_id]['children'].append(thread_id)
        
        print(f"📊 Зарегистрирован поток уровня {level}. Всего потоков: {thread_registry['active_count']}")
        return new_context

def unregister_thread(context: ThreadContext) -> None:
    """Отменить регистрацию потока"""
    with thread_registry['lock']:
        thread_registry['active_count'] = max(0, thread_registry['active_count'] - 1)
        level = context.level
        thread_registry['threads_by_level'][level] = max(0, thread_registry['threads_by_level'].get(level, 1) - 1)
        
        # Удаляем из дерева
        thread_id = context.thread_id
        if thread_id in thread_registry['thread_tree']:
            del thread_registry['thread_tree'][thread_id]
        
        print(f"📊 Отменена регистрация потока уровня {level}. Осталось потоков: {thread_registry['active_count']}")

def shutdown_all_threads(timeout: int = 30) -> None:
    """Безопасное завершение всех потоков"""
    print("\n🛑 Начинаем завершение всех потоков...")
    
    start_time = time.time()
    while True:
        with thread_registry['lock']:
            if thread_registry['active_count'] == 0:
                print("✓ Все потоки завершены")
                break
            
            active = thread_registry['active_count']
            print(f"⏳ Ожидаем завершения {active} потоков...")
        
        if time.time() - start_time > timeout:
            print(f"⚠️ Таймаут! Остались активные потоки после {timeout} секунд")
            with thread_registry['lock']:
                for thread_id, info in thread_registry['thread_tree'].items():
                    print(f"  Поток {thread_id}: уровень={info['level']}")
            break
        
        time.sleep(1)

def get_thread_stats() -> Dict:
    """Получить статистику по потокам"""
    with thread_registry['lock']:
        return {
            'active_count': thread_registry['active_count'],
            'by_level': dict(thread_registry['threads_by_level']),
            'tree_size': len(thread_registry['thread_tree'])
        }