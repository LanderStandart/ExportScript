#  Autor by Lander (c) 2021. Created for Standart-N LLT
import time
import datetime
import os, sys,re
import configparser
import pathlib
from pathlib import Path
import logging
import smtplib,ssl
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from charset_normalizer import from_path


import logging
import datetime
from pathlib import Path
import os
import re

class Log:
    def __init__(self, max_log_age_days=7):
        """
        Инициализация логгера.
        
        :param max_log_age_days: максимальный возраст логов в днях (по умолчанию 7)
        """
        self._log_format = "%(asctime)s - [%(levelname)s] (%(filename)s).%(funcName)s(%(lineno)d) - %(message)s"
        self.datefmt = '%m-%d %H:%M'
        self.max_log_age_days = max_log_age_days
        self.log_dir = Path("./log")
        
        # Создаем основную директорию для логов
        self._ensure_log_directory()
        
        # Очищаем старые логи при инициализации
        self._clean_old_logs()

    def _ensure_log_directory(self):
        """Создает директорию для логов, если она не существует."""
        if not self.log_dir.exists():
            self.log_dir.mkdir(parents=True, exist_ok=True)
            print(f"Каталог {self.log_dir} создан.")
        # else:
        #     print(f"Каталог {self.log_dir} найден.")

    def _clean_old_logs(self):
        """Удаляет логи старше max_log_age_days дней."""
        try:
            current_time = datetime.datetime.now()
            for log_file in self.log_dir.glob("*.log"):
                # Получаем время создания файла
                file_creation_time = datetime.datetime.fromtimestamp(log_file.stat().st_mtime)
                
                # Проверяем возраст файла
                if (current_time - file_creation_time).days > self.max_log_age_days:
                    log_file.unlink()
                    print(f"Удален старый лог-файл: {log_file}")
        except Exception as e:
            print(f"Ошибка при очистке старых логов: {e}")

    def _get_log_filename(self, module):
        """
        Генерирует имя файла для логов.
        
        :param module: имя модуля, которое будет добавлено к имени файла
        :return: полный путь к файлу лога
        """
        date = datetime.datetime.now().strftime('%Y%m%d')
        time = datetime.datetime.now().strftime('%H%M')
        
        if module:
            # Убираем небезопасные символы из имени модуля
            safe_module = re.sub(r'[\\/*?:"<>|]', "_", module)
            filename = f"{date}_{safe_module}_{time}.log"
        else:
            filename = f"{date}_general_{time}.log"
            
        return self.log_dir / filename

    def get_file_handler(self, module):
        """
        Создает и возвращает FileHandler для записи логов в файл.
        
        :param module: имя модуля для включения в имя файла
        """
        filename = self._get_log_filename(module)
        file_handler = logging.FileHandler(filename, encoding='utf-8')
        file_handler.setLevel(logging.INFO)
        file_handler.setFormatter(logging.Formatter(self._log_format, datefmt=self.datefmt))
        return file_handler

    def get_stream_handler(self):
        """
        Создает и возвращает StreamHandler для вывода логов в консоль.
        """
        stream_handler = logging.StreamHandler()
        stream_handler.setLevel(logging.INFO)
        stream_handler.setFormatter(logging.Formatter(self._log_format, datefmt=self.datefmt))
        return stream_handler

    def get_logger(self, name, module=''):
        """
        Создает и возвращает настроенный логгер.
        
        :param name: Имя логгера (обычно __name__)
        :param module: Имя модуля, которое будет добавлено в имя файла
        """
        logger = logging.getLogger(name)
        logger.setLevel(logging.INFO)

        # Очищаем существующие handlers, чтобы избежать дублирования
        if logger.hasHandlers():
            logger.handlers.clear()

        # Добавляем handlers
        logger.addHandler(self.get_file_handler(module))
        logger.addHandler(self.get_stream_handler())

        return logger

    def set_max_log_age(self, days):
        """
        Устанавливает максимальный возраст логов в днях.
        
        :param days: количество дней для хранения логов
        """
        self.max_log_age_days = days
        self._clean_old_logs()

class System(Log):
    # def __init__(self):
    #     self.logger = self.Logs(__name__)
    #
    # def Logs(self,name,module=''):
    #
    #     return self.get_logger(name,module)
    def __init__(self, module=''):
        """
        Инициализация класса System.
        :param module: Подпапка для логов (если требуется).
        """
        super().__init__()
        self.module = module
        self.logger = self.get_logger(name=__name__, module=self.module)


    def read_ini(self,sections, params, modules=None, save=None, values=None):
        config = configparser.ConfigParser()
        self.modules = modules.lower() if modules else modules
        root_path = f'{os.getcwd()}'
        path = root_path if not self.modules else os.path.join(root_path,'modules',self.modules)
        path_ini = os.path.join(path,'config.ini')
        try:
            config.read(path_ini)
            if not save:
                return config.get(sections, params)
            else:
                # config[sections][params]=str(values)
                config.set(sections, params, str(values))
                with open(path_ini, 'w') as configfile:
                    config.write(configfile)

        except:
            self.logger.error(f'Нет параметра - {params} в настройках - {sections} модуля {self.modules} - {path}\config.ini')

    def list_file_in_path(self,path, ext):
        curDir = pathlib.Path(path)
        curPatt = "*." + ext
        fList = []
        for curFile in curDir.glob(curPatt):
            fList.append(str(curFile))
        return fList

    # def get_File(self,path, file):
    #     try:
    #         with open(path + file,buffering=1024000) as file:
    #             self.p = file.read()
    #             # p = p.split('\n')
    #     except FileNotFoundError:
    #         self.logger.error('Файл:' + path + file + '- недоступен для загрузки')
    #         sys.exit()
#
 #       return self.p


    def get_File(self, path, file):
        try:
            file_path = Path(path) / file
            self.logger.debug(f'Пытаемся открыть файл: {file_path.absolute()}')

            if not file_path.exists():
                self.logger.error(f'Файл не существует: {file_path.absolute()}')
                raise FileNotFoundError(f'Файл не найден: {file_path.absolute()}')

            # Пытаемся прочитать файл в кодировке cp1251
            try:
                with open(file_path, 'r', encoding='cp1251') as f:
                    content = f.read()
                self.logger.info(f'Файл успешно прочитан: {file_path.absolute()} (кодировка: cp1251)')
                return content
            except UnicodeDecodeError:
                # Если не удалось прочитать в cp1251, пробуем utf-8
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                self.logger.info(f'Файл успешно прочитан: {file_path.absolute()} (кодировка: utf-8)')
                return content

        except FileNotFoundError as e:
            self.logger.error(f'Ошибка при открытии файла: {str(e)}')
            raise
        except Exception as e:
            self.logger.error(f'Непредвиденная ошибка при чтении файла: {str(e)}')
            raise
    # def get_File(self, path, file):
    #     try:
    #         file_path = Path(path) / file
    #         self.logger.debug(f'Пытаемся открыть файл: {file_path.absolute()}')

    #         if not file_path.exists():
    #             self.logger.error(f'Файл не существует: {file_path.absolute()}')
    #             raise FileNotFoundError(f'Файл не найден: {file_path.absolute()}')

    #         # Определяем кодировку
    #         result = from_path(file_path).best()
    #         if result is None:
    #             raise ValueError("Не удалось определить кодировку файла")

    #         # Читаем файл как байты и декодируем с удалением BOM
    #         with open(file_path, 'rb') as f:
    #             raw_data = f.read()
            
    #         # Декодируем с удалением BOM
    #         content = raw_data.decode(result.encoding, errors='replace')
            
    #         # Удаляем BOM если он есть (альтернативный способ)
    #         if content.startswith('\ufeff'):
    #             content = content[1:]
            
    #         self.logger.info(f'Файл успешно прочитан: {file_path.absolute()} (кодировка: {result.encoding})')
    #         return content

    #     except FileNotFoundError as e:
    #         self.logger.error(f'Ошибка при открытии файла: {str(e)}')
    #         raise
    #     except Exception as e:
    #         self.logger.error(f'Непредвиденная ошибка при чтении файла: {str(e)}')
    #         raise

    def clear_export_path(self, path, sec=86000):
        """
        Удаляет старые файлы в указанной директории, игнорируя поддиректории.
        :param path: Путь к директории с файлами.
        :param sec: Время в секундах, после которого файл считается старым.
        """
        self.logger.info(f'Удаляем старые выгрузки в - {path}')
        now = datetime.datetime.now()
        i = 0

        if not path:
            return self.logger.error('Не указан путь для удаления выгрузок')

        try:
            with os.scandir(path) as files:
                for file in files:
                    # Проверяем, является ли элемент файлом
                    if file.is_file():
                        time_file = time.ctime(os.path.getctime(file.path))
                        time_file = datetime.datetime.strptime(time_file, '%c')

                        # Если файл старше указанного времени, удаляем его
                        if now - time_file > datetime.timedelta(seconds=sec):
                            print('Удален - ' + file.name)
                            i += 1
                            os.remove(file.path)

            self.logger.info(f'Удалено {i} файлов')
        except FileNotFoundError:
            self.logger.info('Удалять нечего')
        except Exception as e:
            self.logger.error(f'Ошибка при удалении файлов: {e}')

    def existPath(self,path):
        if not path: return self.logger.error('Не указан путь для  выгрузок')
        if os.path.exists(path):
            path_info=f'Каталог -{path} найден'
        else:
            path_info=f'Каталог -{path}  ненайден, создаем...'
            os.mkdir(path)
        self.logger.info(path_info)

    def put_file(self,filen, data):
        type_f = 'ab' if type(data) == bytes else 'a'
        with open(filen, type_f) as file:
            file.write(data)

    def update_last_start(self, module):
        """Обновляет время последнего запуска для модуля"""
        now = datetime.datetime.today()
        period = self.read_ini(module.upper(), 'PERIOD', module.lower())
        start_time = self.read_ini(module.upper(), 'START_TIME', module.lower())
        
        format_time = '%d.%m.%Y %H:%M:%S'
        if period == 'MONTH':
            next_month = (now.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
            next_start = next_month.replace(hour=0, minute=0, second=0)
        else:
            if start_time:
                hour, minute = map(int, start_time.split(':'))
                next_start = now.replace(hour=hour, minute=minute, second=0)
                if next_start < now:
                    next_start += datetime.timedelta(days=1)
            else:
                next_start = now

        self.read_ini(module.upper(), 'LAST_START', module.lower(), save=1, 
                    values=next_start.strftime(format_time))
        self.logger.info(f'Обновлено время последнего запуска для {module}: {next_start.strftime(format_time)}')


    def planner(self, module):
        now = datetime.datetime.today()
        last_start = self.read_ini(module.upper(), 'LAST_START', module.lower())
        period = self.read_ini(module.upper(), 'PERIOD', module.lower())
        period_hour = self.read_ini(module.upper(), 'PERIOD_HOUR', module.lower())
        start_time = self.read_ini(module.upper(), 'START_TIME', module.lower())
        exclude_time_start = self.read_ini(module.upper(), 'EXCLUDE_TIME_START', module.lower())  # Начало диапазона исключения
        exclude_time_end = self.read_ini(module.upper(), 'EXCLUDE_TIME_END', module.lower())      # Конец диапазона исключения
        
        if not period:
            self.logger.info('Не задан период, запускаемся')
            res = 1
            return res
        
        # Парсим время последнего запуска
        last_start_dt = datetime.datetime.strptime(last_start, '%d.%m.%Y %H:%M:%S')
        last_start_diff = now - last_start_dt
        
        self.logger.info(f'Последний запуск: {last_start}, период: {period}, прошло: {last_start_diff}')
        
        # Проверяем, не находимся ли мы в диапазоне исключения
        if self._is_in_exclude_time(now, exclude_time_start, exclude_time_end):
            self.logger.info(f'Текущее время находится в диапазоне исключения ({exclude_time_start}-{exclude_time_end}), пропускаем запуск')
            return 0
        
        # Проверяем условия запуска в зависимости от периода
        if period == 'MONTH':
            # Запуск раз в месяц
            if last_start_diff.days < 31:
                self.logger.info('Следующий месячный запуск еще не подошел')
                res = 0
            else:
                res = self._check_start_time(now, start_time, last_start_dt, period)
        
        elif period == 'DAY':
            # Запуск раз в день
            if last_start_diff.days < 1:
                if not start_time:
                    self.logger.info('Суточный запуск без START_TIME еще не подошел')
                    res = 0
                else:
                    # Если прошло меньше дня, проверяем время суток
                    res = self._check_start_time(now, start_time, last_start_dt, period)
            else:
                # Прошел день или больше - запускаем
                res = 1
        
        elif period == 'HOUR':
            # Почасовой запуск
            if last_start_diff.total_seconds() / (60 * 60) < int(period_hour):
                self.logger.info('Следующий почасовой запуск еще не подошел')
                res = 0
            else:
                res = 1
        else:
            self.logger.info('Неизвестный период, запускаемся')
            res = 1
        
        # Если нужно запускаться, обновляем время последнего запуска
        if res == 1:
            format_time = '%d.%m.%Y %H:%M:%S'
            if period == 'MONTH':
                # Для месячного запуска устанавливаем на начало следующего месяца
                next_month = (now.replace(day=1) + datetime.timedelta(days=32)).replace(day=1)
                next_start = next_month.replace(hour=0, minute=0, second=0)
            else:
                # Для дневного/почасового - текущее время или указанное время
                if start_time:
                    hour, minute = map(int, start_time.split(':'))
                    next_start = now.replace(hour=hour, minute=minute, second=0)
                    # Если указанное время уже прошло сегодня, планируем на завтра
                    if next_start < now:
                        next_start += datetime.timedelta(days=1)
                else:
                    next_start = now
            
            self.read_ini(module.upper(), 'LAST_START', module.lower(), save=1, 
                        values=next_start.strftime(format_time))
            self.logger.info(f'Обновлено время следующего запуска: {next_start.strftime(format_time)}')
        
        return res

    def _is_in_exclude_time(self, now, exclude_start, exclude_end):
        """
        Проверяет, находится ли текущее время в диапазоне исключения
        
        Args:
            now: текущее время
            exclude_start: время начала исключения (формат "HH:MM")
            exclude_end: время окончания исключения (формат "HH:MM")
        
        Returns:
            bool: True если текущее время в диапазоне исключения
        """
        if not exclude_start or not exclude_end:
            return False
        
        try:
            # Парсим время начала и окончания исключения
            start_hour, start_minute = map(int, exclude_start.split(':'))
            end_hour, end_minute = map(int, exclude_end.split(':'))
            
            # Создаем datetime объекты для сегодняшнего дня
            exclude_start_today = now.replace(hour=start_hour, minute=start_minute, second=0)
            exclude_end_today = now.replace(hour=end_hour, minute=end_minute, second=0)
            
            # Если время окончания меньше времени начала (переход через полночь)
            if exclude_end_today < exclude_start_today:
                # Диапазон охватывает полночь (например, 22:00-06:00)
                if now >= exclude_start_today or now <= exclude_end_today:
                    return True
            else:
                # Обычный диапазон в пределах одного дня
                if exclude_start_today <= now <= exclude_end_today:
                    return True
            
            return False
            
        except (ValueError, AttributeError) as e:
            self.logger.error(f'Ошибка парсинга времени исключения: {exclude_start}-{exclude_end}, ошибка: {e}')
            return False

    def _check_start_time(self, now, start_time, last_start_dt, period):
        """
        Проверяет, подошло ли время для запуска с учетом периода
        
        Args:
            now: текущее время
            start_time: целевое время запуска
            last_start_dt: время последнего запуска
            period: период запуска ('DAY' или 'MONTH')
        
        Returns:
            int: 1 если нужно запускаться, 0 если нет
        """
        if not start_time:
            return 1  # Если время не указано, запускаем сразу
        
        try:
            # Парсим указанное время (формат "HH:MM")
            target_hour, target_minute = map(int, start_time.split(':'))
            
            # Создаем datetime объект для целевого времени сегодня
            target_time_today = now.replace(hour=target_hour, minute=target_minute, second=0)
            
            # Для дневного периода проверяем, что сегодня еще не запускались в целевое время
            if period == 'DAY':
                # Запускаем если:
                # 1. Сейчас позже целевого времени сегодня И
                # 2. Последний запуск был ДО целевого времени сегодня
                if now >= target_time_today and last_start_dt < target_time_today:
                    return 1
                else:
                    self.logger.info(f'Время запуска ({start_time}) еще не наступило или уже был запуск сегодня')
                    return 0
            
            # Для месячного периода
            elif period == 'MONTH':
                # Запускаем если наступило целевое время и последний запуск был до этого времени
                if now >= target_time_today and last_start_dt < target_time_today:
                    return 1
                else:
                    self.logger.info(f'Время месячного запуска ({start_time}) еще не наступило')
                    return 0
            
            return 0
            
        except ValueError as e:
            self.logger.error(f'Неверный формат времени: {start_time}, ошибка: {e}')
            return 1

    

    def clear_string(self, text, code='cp866'):
        if isinstance(text, str):
            text = re.sub("^\s+|\n|\r|\s+$", '', text)

            regex = r"[a-zA-Z]+|[а-яА-Я]+|\d+|№|\s"
            text1 = re.findall(regex, text)
            text = ''.join(text1)

            text = text.encode(code, 'ignore')
        else:
            text = ''

        return text.decode(code, 'ignore')

    def MailTo(self,filename,from_addr,to_addr,subj,smtp,login,password):
        #  Archiv(filename, 'xls').zip_File()
        basename = os.path.basename(filename)
        from_addr = from_addr
        file_to_attach = filename
        to_emails = to_addr.split(',')
        msg = MIMEMultipart()
        msg["From"] = from_addr
        msg["Subject"] = subj
        msg["To"] = ", ".join(to_emails)
        # msg.attach(MIMEText('text'))

        try:
            with open(file_to_attach, "rb") as fil:
                part = MIMEApplication(
                    fil.read(),
                    Name=basename
                )
            # After the file is closed
            part['Content-Disposition'] = 'attachment; filename="%s"' % basename
            msg.attach(part)
        except IOError:
            print(f"Ошибка при открытии файла вложения {file_to_attach}")


        with smtplib.SMTP_SSL(smtp)as server:

        #   smtp.starttls()
            server.ehlo()
            server.login(login, password)
            server.sendmail(from_addr, to_emails, msg.as_string())
    # except smtplib.SMTPException as err:
        #     print('Что - то пошло не так...')
        #     raise err


