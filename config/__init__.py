# config/__init__.py
import os
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()

# Настройки потоков
MAX_THREAD_DEPTH = 2
MAX_TOTAL_THREADS = 12
MAX_THREADS_PER_LEVEL = {
    0: 4,  # На первом уровне максимум 4 потока
    1: 2,  # На втором уровне максимум 2 потока на каждый родительский
    2: 1   # На третьем уровне только последовательное выполнение
}

# API настройки
API_KEY = 'LongHorn2024'#os.getenv('API_KEY_MAIN')
API_URL = 'http://service.st-n.ru:9000/api/point1'
# API_URL = 'http://127.0.0.1:5000/api/point'

# Настройки времени
MOSCOW_TIMEZONE = 'Europe/Moscow'
DEFAULT_POINT_ID = 131
DEFAULT_POINT_NAME = "ScriptTest"

# Настройки базы данных
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'port': os.getenv('DB_PORT', '5432'),
    'database': os.getenv('DB_NAME', 'export_db'),
    'user': os.getenv('DB_USER', 'postgres'),
    'password': os.getenv('DB_PASSWORD', '')
}

# Пути
CONFIG_FILE = './config.ini'
LOG_PATH = './log/'
EXPORT_PATH = './exports/'

# Лимиты
ERROR_MESSAGE_MAX_LENGTH = 500
REQUEST_TIMEOUT = 10
THREAD_SHUTDOWN_TIMEOUT = 30