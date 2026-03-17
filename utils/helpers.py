import time
from typing import List, Tuple
from thread_manager.registry import get_thread_stats

def monitor_thread_usage(interval: int = 5) -> None:
    """
    Функция для мониторинга использования потоков
    """
    while True:
        stats = get_thread_stats()
        if stats['active_count'] > 0:
            print(f"\n📊 Мониторинг потоков:")
            print(f"  Всего активных: {stats['active_count']}")
            for level, count in stats['by_level'].items():
                if count > 0:
                    print(f"  Уровень {level}: {count}")
        
        time.sleep(interval)

def format_duration(seconds: float) -> str:
    """Форматирование длительности"""
    if seconds < 60:
        return f"{seconds:.1f} сек"
    elif seconds < 3600:
        return f"{seconds/60:.1f} мин"
    else:
        return f"{seconds/3600:.1f} час"

def calculate_success_rate(results: List[Tuple[bool, str, str]]) -> float:
    """Расчет процента успешных выполнений"""
    if not results:
        return 0.0
    success_count = sum(1 for success, _, _ in results if success)
    return (success_count / len(results)) * 100

def print_summary(results: List[Tuple[bool, str, str]], start_time: float) -> None:
    """Вывод сводки выполнения"""
    duration = time.time() - start_time
    success_rate = calculate_success_rate(results)
    
    print(f"\n📈 Сводка выполнения:")
    print(f"  Общее время: {format_duration(duration)}")
    print(f"  Успешность: {success_rate:.1f}%")
    print(f"  Всего задач: {len(results)}")
    print(f"  Успешно: {sum(1 for success, _, _ in results if success)}")
    print(f"  С ошибками: {sum(1 for success, _, _ in results if not success)}")