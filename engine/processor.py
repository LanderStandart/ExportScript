import configparser
import traceback
from datetime import datetime
import pytz
from concurrent.futures import ThreadPoolExecutor, as_completed
from engine.system import System
from engines import ExportData
from thread_manager.registry import can_create_thread, register_thread, unregister_thread, get_thread_context, set_thread_context
from analytics.sender import send_analytics_to_server
from config import CONFIG_FILE, MOSCOW_TIMEZONE, MAX_THREADS_PER_LEVEL

class ExportProcessor():
    """Класс для обработки выгрузок с поддержкой многопоточности"""
    
    def __init__(self):
        self.config = configparser.ConfigParser()
        self.config.read(CONFIG_FILE)
        self.params = self.config.items('PARAMS')
    
    def safe_export(self, exp_instance, firm: str, queue: str) -> tuple:
        """Безопасное выполнение выгрузки с обработкой ошибок"""
        try:
            # Выполняем выгрузку
            exp_instance.create('file', firm=firm, queue=queue)
            return True, None
            
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            print(f"✗ Ошибка при выгрузке {firm}: {error_msg}")
            return False, error_msg
    
    def process_export_worker(self, firm: str, parent_context=None) -> tuple:
        """Рабочая функция для обработки выгрузки"""
        moscow_tz = pytz.timezone(MOSCOW_TIMEZONE)
        start_time = datetime.now(moscow_tz)
        
        try:
            system_instance = System(module=firm.lower())
            context = get_thread_context()
            level_str = f"уровень {context.level}" if context else "основной поток"
            
            print(f"\n--- Обработка выгрузки: {firm} ({level_str}) ---")
            
            # Проверка периодичности запуска ДО создания ExportData
            planner_result = system_instance.planner(firm)
            if planner_result != 1:
                print(f"⏸️ Выгрузка {firm} пропущена по расписанию")
                return False, firm, "Skipped by schedule"
            
            # Создаем экземпляр ExportData только если нужно выполнять выгрузку
            exp_instance = ExportData()
            exp_instance.logger.info(f'Формируем: {firm}')
            
            # Очистка путей
            try:
                path = exp_instance.read_ini(firm.upper(), 'PATH_EXPORT', firm)
                exp_instance.clear_export_path(path)
                log_path = './log/'
                exp_instance.clear_export_path(log_path)
            except Exception as e:
                print(f"⚠️ Ошибка при очистке путей: {str(e)}")
            
            queue = exp_instance.read_ini(firm.upper(), 'QUEUE', firm)
            
            # Безопасное выполнение выгрузки
            success, error = self.safe_export(exp_instance, firm, queue)
            
            # Фиксируем время завершения
            end_time = datetime.now(moscow_tz)
            
            if success:
                system_instance.logger.info(f" Выгрузка {firm} завершена успешно ({level_str})")
                system_instance.update_last_start(firm)
                send_analytics_to_server(firm, True, start_time, end_time)
                return True, firm, "Success"
            else:
                system_instance.logger.error(f" Выгрузка {firm} завершена с ошибкой ({level_str})")
                send_analytics_to_server(firm, False, start_time, end_time, error_message=error)
                return False, firm, error
                
        except Exception as e:
            error_msg = f"{type(e).name__}: {str(e)}"
            end_time = datetime.now(moscow_tz)
            system_instance.logger.error(f" Критическая ошибка при обработке {firm}: {error_msg}")
            send_analytics_to_server(firm, False, start_time, end_time, error_message=error_msg)
            return False, firm, error_msg
                
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            end_time = datetime.now(moscow_tz)
            system_instance.logger.error(f" Критическая ошибка при обработке {firm}: {error_msg}")
            send_analytics_to_server(firm, False, start_time, end_time, error_message=error_msg)
            return False, firm, error_msg
    
    def process_export(self, firm: str, parent_context=None) -> tuple:
        """Обрабатывает выгрузку с контролем потоков"""
        # Проверяем, можем ли создать поток
        if not can_create_thread(parent_context):
            print(f"⚠️ Достигнут лимит потоков, выполняем {firm} в текущем потоке")
            return self.process_export_worker(firm, parent_context)
        
        # Регистрируем новый поток
        new_context = register_thread(parent_context)
        if not new_context:
            print(f"⚠️ Не удалось зарегистрировать поток для {firm}, выполняем в текущем потоке")
            return self.process_export_worker(firm, parent_context)
        
        try:
            # Устанавливаем контекст для текущего потока
            set_thread_context(new_context)
            
            # Выполняем обработку
            return self.process_export_worker(firm, new_context)
            
        finally:
            # Отменяем регистрацию потока
            unregister_thread(new_context)
    
    def process_single_export(self, firm: str) -> None:
        """Обработка одиночной выгрузки"""
        result = self.process_export(firm)
        status = "✓" if result[0] else "✗"
        print(f"{status} {firm}: {result[2]}")
    
    def process_all_exports(self) -> None:
        """Многопоточная обработка всех выгрузок из конфигурации"""
        firms_to_process = []
        for i in self.params:
            if int(i[1]) != 0:
                firms_to_process.append(i[0].title())

        if not firms_to_process:
            print("Нет выгрузок для обработки")
            return

        print(f"\n=== Запуск обработки {len(firms_to_process)} выгрузок ===")

        # Определяем количество потоков для первого уровня
        max_workers = min(len(firms_to_process), MAX_THREADS_PER_LEVEL[0])

        results = []
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Запускаем задачи
            future_to_firm = {
                executor.submit(self.process_export, firm, None): firm 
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

        # Статистика
        success_count = sum(1 for success, _, _ in results if success)
        print(f"\n=== Итоговая статистика ===")
        print(f"Всего обработано: {len(results)}")
        print(f"Успешно: {success_count}")
        print(f"С ошибками: {len(results) - success_count}")