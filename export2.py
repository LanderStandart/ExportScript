#  Autor by Lander (c) 2020. Created for Standart-N LLT
from engines import ExportData
import configparser
import sys
import requests
import json
from datetime import datetime
import pytz
import traceback
import os
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# sys.path.insert(0, "./engine")

# API ключ из переменных окружения
API_KEY = os.getenv('API_KEY_MAIN')
print(API_KEY)

def send_analytics_to_server(export_name, status, start_time, end_time=None, point_id=131, point_name="ScriptTest", error_message=""):
    """
    Отправляет аналитику выгрузки на сервер с временем начала и завершения
    """
    try:
        # Если время завершения не указано, используем текущее время
        if end_time is None:
            moscow_tz = pytz.timezone('Europe/Moscow')
            end_time = datetime.now(moscow_tz)
        
        data = {
            "exportname": export_name,
            "pointid": point_id,
            "pointname": point_name,
            "status": "string_ok" if status else "string_error",
            "start_date": start_time.isoformat(),
            "end_date": end_time.isoformat(),
            "error_message": error_message[:500]  # Ограничиваем длину сообщения об ошибке
        }
        
        # URL вашего API сервера
        api_url = 'http://service.st-n.ru:9000/api/point'
        # api_url = 'http://127.0.0.1:5000/api/point'
        
        headers = {
            'Content-Type': 'application/json',
            'X-API-Key': API_KEY
        }
        
        response = requests.post(api_url, 
                               json=data, 
                               timeout=10,
                               headers=headers)
        
        if response.status_code == 201:
            print(f"✓ Аналитика отправлена для {export_name}")
            print(f"  Время начала: {start_time.strftime('%H:%M:%S')}")
            print(f"  Время завершения: {end_time.strftime('%H:%M:%S')}")
            return True
        elif response.status_code == 401:
            print(f"✗ Ошибка авторизации: неверный API ключ")
            return False
        elif response.status_code == 403:
            print(f"✗ Доступ запрещен: недействительный API ключ")
            return False
        else:
            print(f"✗ Ошибка отправки аналитики: {response.status_code} - {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"✗ Ошибка соединения с сервером аналитики: {str(e)}")
        return False
    except Exception as e:
        print(f"✗ Неожиданная ошибка при отправке аналитики: {str(e)}")
        return False

def safe_export(exp_instance, firm, queue):
    """
    Безопасное выполнение выгрузки с обработкой ошибок
    """
    try:
        # Восстанавливаем соединение с базой если нужно
        try:
            if hasattr(exp_instance, 'db') and hasattr(exp_instance.db, 'conn'):
                if exp_instance.db.conn:
                    exp_instance.db.conn.close()
        except:
            pass
        
        # Переподключаемся к базе
        try:
            if hasattr(exp_instance, 'db') and hasattr(exp_instance.db, '_connect'):
                exp_instance.db._connect()
        except:
            pass
        
        # Выполняем выгрузку
        exp_instance.create('file', firm=firm, queue=queue)
        return True, None
        
    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        print(f"✗ Ошибка при выгрузке {firm}: {error_msg}")
        print(f"Трассировка ошибки: {traceback.format_exc()}")
        return False, error_msg

# Проверяем наличие API ключа
if not API_KEY or API_KEY == 'sk_prod_7x9A2b4C6d8E0fG2h4J6k8L0mN2p4Q6r8S0':
    print("⚠️  Внимание: Используется ключ по умолчанию. Для production установите API_KEY_MAIN в .env файле")

EXP = ExportData()
logger = EXP.logger
config = configparser.ConfigParser()
config.read('./config.ini')
params = config.items('PARAMS')

# API ключ из переменных окружения
API_KEY = os.getenv('API_KEY_MAIN')#, 'sk_prod_7x9A2b4C6d8E0fG2h4J6k8L0mN2p4Q6r8S0')

# Обработка выгрузки по аргументу командной строки
# Обработка выгрузки по аргументу командной строки
if len(sys.argv) > 1:
    firm = sys.argv[1]
    try:
        # Фиксируем время начала
        moscow_tz = pytz.timezone('Europe/Moscow')
        start_time = datetime.now(moscow_tz)
        
        queue = EXP.read_ini(firm.upper(), 'QUEUE', firm)
        success, error = safe_export(EXP, firm, queue)
        
        # Фиксируем время завершения
        end_time = datetime.now(moscow_tz)
        
        if success:
            print(f"✓ Выгрузка {firm} завершена успешно")
            send_analytics_to_server(firm, True, start_time, end_time)
        else:
            print(f"✗ Выгрузка {firm} завершена с ошибкой")
            send_analytics_to_server(firm, False, start_time, end_time, error_message=error)
            
    except Exception as e:
        error_msg = f"{type(e).__name__}: {str(e)}"
        end_time = datetime.now(moscow_tz)
        print(f"✗ Критическая ошибка при обработке {firm}: {error_msg}")
        send_analytics_to_server(firm, False, start_time, end_time, error_message=error_msg)

# Обработка выгрузок из конфигурации
for i in params:
    if int(i[1]) != 0:
        firm = i[0].title()
        print(f"\n--- Обработка выгрузки: {firm} ---")
        
        try:
            # Проверка периодичности запуска
            if EXP.planner(firm) == 1:
                logger.info(f'Формируем: {firm}')
                
                # Фиксируем время начала
                moscow_tz = pytz.timezone('Europe/Moscow')
                start_time = datetime.now(moscow_tz)
                
                # Очистка путей
                try:
                    path = EXP.read_ini(firm.upper(), 'PATH_EXPORT', firm)
                    EXP.clear_export_path(path)
                    log_path = './log/'
                    EXP.clear_export_path(log_path)
                except Exception as e:
                    print(f"⚠️ Ошибка при очистке путей: {str(e)}")
                    # Продолжаем выполнение, это не критическая ошибка
                
                queue = EXP.read_ini(firm.upper(), 'QUEUE', firm)
                
                # Безопасное выполнение выгрузки
                success, error = safe_export(EXP, firm, queue)
                
                # Фиксируем время завершения
                end_time = datetime.now(moscow_tz)
                
                if success:
                    print(f"✓ Выгрузка {firm} завершена успешно")
                    send_analytics_to_server(firm, True, start_time, end_time)
                else:
                    print(f"✗ Выгрузка {firm} завершена с ошибкой")
                    send_analytics_to_server(firm, False, start_time, end_time, error_message=error)
                    
            else:
                print(f"⏸️ Выгрузка {firm} пропущена по расписанию")
                
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            end_time = datetime.now(moscow_tz)
            print(f"✗ Критическая ошибка при обработке {firm}: {error_msg}")
            print(f"Трассировка: {traceback.format_exc()}")
            send_analytics_to_server(firm, False, start_time, end_time, error_message=error_msg)
            
            # Пытаемся восстановить соединение для следующих выгрузок
            try:
                if hasattr(EXP, 'db') and hasattr(EXP.db, '_connect'):
                    EXP.db._connect()
                    print("✓ Соединение с базой восстановлено")
            except:
                print("✗ Не удалось восстановить соединение с базой")

print("\n--- Все выгрузки обработаны ---")