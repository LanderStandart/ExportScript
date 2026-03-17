#  Autor by Lander (c) 2020. Created for Standart-N LLT
from  engines import ExportData
import configparser
import sys
import requests
import json
from datetime import datetime
# sys.path.insert(0, "./engine")

def send_analytics_to_server(export_name, status, point_id=12, point_name="ScriptTest"):
    """
    Отправляет аналитику выгрузки на сервер
    """
    try:
        data = {
            "exportname": export_name,
            "pointid": point_id,
            "pointname": point_name,
            "status": "string_ok" if status else "string_error"
        }
        
        # URL вашего API сервера
        api_url = 'http://192.168.67.62:8000/api/point'
        
        response = requests.post(api_url, 
                               json=data, 
                               timeout=10,
                               headers={'Content-Type': 'application/json'})
        
        if response.status_code == 201:
            print(f"✓ Аналитика отправлена для {export_name}")
        else:
            print(f"✗ Ошибка отправки аналитики: {response.status_code} - {response.text}")
            
    except requests.exceptions.RequestException as e:
        print(f"✗ Ошибка соединения с сервером: {str(e)}")
    except Exception as e:
        print(f"✗ Неожиданная ошибка: {str(e)}")


EXP=ExportData()
logger =EXP.logger
config = configparser.ConfigParser()
config.read('./config.ini')
params = config.items('PARAMS')


# if len(sys.argv)>1:
#     EXP.create('file',firm=sys.argv[1],queue=EXP.read_ini(sys.argv[1],'QUEUE',sys.argv[1]))
# for i in params:
#     if int(i[1]) != 0:
#         firm = i[0].title()
#         logger.info('Формируем:'+ firm)
#         path = EXP.read_ini(firm.upper(),'PATH_EXPORT',firm)
#         EXP.clear_export_path(path)
#         queue = EXP.read_ini(firm.upper(),'QUEUE',firm)
#         path = './log/'
#         EXP.clear_export_path(path)
#         #Проверка переодичности запуска если 1 то запускаем если 0 то пропускаем
#         if EXP.planner(firm) == 1:
#             logger.info(f'Формируем: {firm}  QUEUE = {queue}')
#             EXP.create('file',firm=firm,queue=queue)
#             data = {"exportname": firm,
#                     "pointid": 12,
#                     "pointname": "ScriptTest",
#                     "status": "string_ok"
#                     }

if len(sys.argv) > 1:
    firm = sys.argv[1]
    queue = EXP.read_ini(sys.argv[1], 'QUEUE', sys.argv[1])
    try:
        EXP.create('file', firm=firm, queue=queue)
        # Отправляем аналитику об успешной выгрузке
        send_analytics_to_server(firm, True)
    except Exception as e:
        # Отправляем аналитику об ошибке
        send_analytics_to_server(firm, False)
        logger.error(f"Ошибка при выгрузке {firm}: {str(e)}")

for i in params:
    if int(i[1]) != 0:
        firm = i[0].title()
        logger.info('Формируем:' + firm)
        path = EXP.read_ini(firm.upper(), 'PATH_EXPORT', firm)
        EXP.clear_export_path(path)
        queue = EXP.read_ini(firm.upper(), 'QUEUE', firm)
        path = './log/'
        EXP.clear_export_path(path)
        
        # Проверка периодичности запуска если 1 то запускаем если 0 то пропускаем
        if EXP.planner(firm) == 1:
            logger.info(f'Формируем: {firm}  QUEUE = {queue}')
            try:
                EXP.create('file', firm=firm, queue=queue)
                # Успешная выгрузка - отправляем аналитику
                send_analytics_to_server(firm, True)
                
            except Exception as e:
                # Ошибка выгрузки - отправляем аналитику
                logger.error(f"Ошибка при выгрузке {firm}: {str(e)}")
                send_analytics_to_server(firm, False)
          #  s_request('POST', data=json.dumps(data), header=None, auth=None, url='http://192.168.67.62:8000/api/point')








