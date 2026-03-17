import requests
from datetime import datetime
import pytz
from config import API_KEY, API_URL, MOSCOW_TIMEZONE, DEFAULT_POINT_ID, DEFAULT_POINT_NAME, ERROR_MESSAGE_MAX_LENGTH, REQUEST_TIMEOUT

def send_analytics_to_server(export_name: str, status: bool, start_time: datetime, 
                           end_time: datetime = None, point_id: int = DEFAULT_POINT_ID, 
                           point_name: str = DEFAULT_POINT_NAME, error_message: str = "") -> bool:
    """
    Отправляет аналитику выгрузки на сервер с временем начала и завершения
    """
    try:
        # Если время завершения не указано, используем текущее время
        if end_time is None:
            moscow_tz = pytz.timezone(MOSCOW_TIMEZONE)
            end_time = datetime.now(moscow_tz)
        
        data = {
            "exportname": export_name,
            "pointid": point_id,
            "pointname": point_name,
            "status": "string_ok" if status else "string_error",
            "start_date": start_time.isoformat(),
            "end_date": end_time.isoformat(),
            "error_message": error_message[:ERROR_MESSAGE_MAX_LENGTH]
        }
        
        headers = {
            'Content-Type': 'application/json',
            'X-API-Key': API_KEY
        }
        
        response = requests.post(API_URL, json=data, timeout=REQUEST_TIMEOUT, headers=headers)
        
        if response.status_code == 201:
            print(f"✓ Аналитика отправлена для {export_name}")
            return True
        else:
            print(f"✗ Ошибка отправки аналитики: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"✗ Ошибка при отправке аналитики: {str(e)}")
        return False