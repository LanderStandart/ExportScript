#!/usr/bin/env python
# -*- coding: utf-8 -*-
#  Autor by Lander (c) 2020. Created for Standart-N LLT

import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Импортируем модули после рефакторинга
from engine.config_manager import ConfigManager
from engine.export_processor import process_export
from engine.thread_manager import MAX_THREADS_PER_LEVEL
from utils.monitoring import shutdown_all_threads, print_thread_statistics


def main():
    """Главная функция запуска"""
    # Читаем конфигурацию
    config_manager = ConfigManager()
    
    # Обработка выгрузки по аргументу командной строки
    if len(sys.argv) > 1:
        firm = sys.argv[1]
        result = process_export(firm)
        return

    # Получаем список активных фирм
    firms_to_process = config_manager.get_active_firms()
    
    if not firms_to_process:
        print("Нет выгрузок для обработки")
        return

    print(f"\n=== Запуск обработки {len(firms_to_process)} выгрузок ===")
    print(f"Максимум потоков на первом уровне: {MAX_THREADS_PER_LEVEL[0]}")

    # Определяем количество потоков для первого уровня
    max_workers = min(len(firms_to_process), MAX_THREADS_PER_LEVEL[0])

    results = []
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Запускаем задачи
        future_to_firm = {
            executor.submit(process_export, firm, None): firm 
            for firm in firms_to_process
        }
        
        # Собираем результаты
        for future in as_completed(future_to_firm):
            firm = future_to_firm[future]
            try:
                result = future.result()
                results.append(result)
                status = "✓" if result[0] else "✗"
                print(f"{status} {firm}: {result[2]}")
            except Exception as e:
                results.append((False, firm, f"Thread error: {str(e)}"))
                print(f"✗ {firm}: ERROR - {str(e)}")

    # Выводим статистику
    print_thread_statistics(results)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠️ Получен сигнал прерывания")
        shutdown_all_threads()
    except Exception as e:
        print(f"\n\n❌ Критическая ошибка: {str(e)}")
        traceback.print_exc()
        shutdown_all_threads()