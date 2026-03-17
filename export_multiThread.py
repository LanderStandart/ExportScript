from engine import ExportData
import configparser
import sys
from concurrent.futures import ThreadPoolExecutor
from system import System

# Инициализация
EXP = ExportData()
logger = EXP.Logs(__name__)
config = configparser.ConfigParser()
config.read('./config.ini')
params = config.items('PARAMS')

def process_firm(firm, queue):
    """
    Функция для обработки одной фирмы в отдельном потоке.
    """
    logger.info(f'Формируем: {firm}  QUEUE = {queue}')
    EXP.create('file', firm=firm, queue=queue)
    data = {
        "exportname": firm,
        "pointid": 12,
        "pointname": "ScriptTest",
        "status": "string_ok"
    }
    # s_request('POST', data=json.dumps(data), header=None, auth=None, url='http://192.168.67.62:8000/api/point')

if __name__ == "__main__":
    # Если переданы аргументы командной строки, обрабатываем одну фирму
    if len(sys.argv) > 1:
        firm = sys.argv[1]
        queue = EXP.read_ini(firm.upper(), 'QUEUE', firm)
        process_firm(firm, queue)
    else:
        # Создаем пул потоков
        with ThreadPoolExecutor() as executor:
            futures = []
            for i in params:
                if int(i[1]) != 0:
                    firm = i[0].title()
                    logger.info('Формируем: ' + firm)
                    path = EXP.read_ini(firm.upper(), 'PATH_EXPORT', firm)
                    EXP.clear_export_path(path)
                    queue = EXP.read_ini(firm.upper(), 'QUEUE', firm)
                    path = './log/'
                    EXP.clear_export_path(path)
                    # Проверка периодичности запуска
                    if EXP.planner(firm) == 1:
                        # Запускаем задачу в отдельном потоке
                        futures.append(executor.submit(process_firm, firm, queue))

            # Ожидаем завершения всех задач
            for future in futures:
                future.result()  # Это гарантирует, что все потоки завершатся перед выходом