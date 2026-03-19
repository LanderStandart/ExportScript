#!/usr/bin/env python3
#  Autor by Lander (c) 2020. Created for Standart-N LLT

import sys
import traceback
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Импорты из наших модулей
from engine.processor import ExportProcessor
from thread_manager.registry import shutdown_all_threads
from config import MAX_THREAD_DEPTH, MAX_TOTAL_THREADS, MAX_THREADS_PER_LEVEL

def preload_runtime_dependencies():
    """Preload optional binary-heavy deps in the main thread before workers start."""
    try:
        import paramiko  # noqa: F401
        import engine.sftp  # noqa: F401
    except Exception as e:
        print(f"Предзагрузка SFTP-зависимостей не выполнена: {e}")

def main():
    """Главная функция приложения"""
    try:
        # Создаем процессор выгрузок
        preload_runtime_dependencies()
        processor = ExportProcessor()
        
        # Обработка выгрузки по аргументу командной строки
        if len(sys.argv) > 1:
            firm = sys.argv[1]
            processor.process_single_export(firm)
            return

        # Многопоточная обработка выгрузок из конфигурации
        processor.process_all_exports()

    except KeyboardInterrupt:
        print("\n\n⚠️ Получен сигнал прерывания")
        shutdown_all_threads()
    except Exception as e:
        print(f"\n\n❌ Критическая ошибка: {str(e)}")
        traceback.print_exc()
        shutdown_all_threads()
    finally:
        # Финальная проверка
        from thread_manager.registry import thread_registry
        if thread_registry['active_count'] > 0:
            print(f"\n⚠️ ВНИМАНИЕ: При завершении программы остались {thread_registry['active_count']} активных потоков!")

if __name__ == "__main__":
    # Выводим информацию о конфигурации потоков
    print(f"=== Конфигурация потоков ===")
    print(f"Максимальная глубина: {MAX_THREAD_DEPTH}")
    print(f"Максимум потоков всего: {MAX_TOTAL_THREADS}")
    print(f"Лимиты по уровням: {MAX_THREADS_PER_LEVEL}")
    print("=" * 30)
    
    main()
