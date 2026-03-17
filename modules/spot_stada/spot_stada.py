import sys
import datetime
from collections import defaultdict
import requests
from requests.auth import HTTPBasicAuth
import re
from pathlib import Path
import os
from tqdm import tqdm
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from CSV import CSV_File
from ftp import FTP_work
from Archiv import Archiv

class Spot_Stada(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.logger = self.get_logger(__name__)
        self.logger.info('Init')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini) if self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini) else f'./export/{__name__}/'
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')
        self.wares_set = self.read_ini(self.conf, 'WARES_SET', self.path_ini)
        self.existPath(self.path)

    def get_date(self, task):
        date_s = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_START', self.path_ini), '%d.%m.%Y') if self.read_ini(
            self.conf, 'DATE_START', self.path_ini) else datetime.date.today()
        date_e = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_END', self.path_ini), '%d.%m.%Y') if self.read_ini(
            self.conf, 'DATE_END', self.path_ini) else datetime.date.today()
        
        # Для остатков берем полный период без смещения
        if task == 'stocks_tt':
            self.date_start = date_s
            self.date_end = date_e
        else:
            self.date_start = date_s - datetime.timedelta(days=45)
            self.date_end = date_s - datetime.timedelta(days=1)
#        self.date_start = datetime.datetime.strptime('01.11.2024', '%d.%m.%Y')
#        self.date_end = datetime.datetime.strptime('30.11.2024', '%d.%m.%Y')
        
        self.logger.info(f'Task: {task}, Period: {self.date_start} - {self.date_end}')

    def get_stocks(self, date_stocks, days_back=None):
    # Определение начальной даты
        if days_back is None:
            date_s = datetime.datetime.strptime(f"01.{date_stocks.strftime('%m.%Y')}", '%d.%m.%Y')
        else:
            temp_date = date_stocks - datetime.timedelta(days=days_back)
            date_s = datetime.datetime.strptime(f"01.{temp_date.strftime('%m.%Y')}", '%d.%m.%Y')

    # Получение начальных остатков
        val = {'wares_set': self.wares_set,
           'datestart': f"01.{date_stocks.strftime('%m.%Y')}"}
        stock_beg = self.DB.get_from_base(__name__, 'first_stocks', val, profile=self.suffix, res_dict=True)

    # Инициализация словаря для отслеживания остатков
        stock_balance = {}
    
    # Заполнение начальных остатков
        for item in stock_beg:
            key = (item['PROFILE_ID'], item['WARE_ID'], item['PRICE'])
            stock_balance[key] = max(0, item.get('QUANT', 0))

        result = []
        date_s = datetime.datetime.strptime(f"01.{date_stocks.strftime('%m.%Y')}", '%d.%m.%Y')

        while date_s < date_stocks + datetime.timedelta(days=1):
        # Получение движений за день
            val = {'wares_set': self.wares_set,
               'datestart': date_s.strftime('%d.%m.%Y')}
            day_stock = self.DB.get_from_base(__name__, 'day_stocks', val, profile=self.suffix, res_dict=True)

        # Обновление остатков
            for item in day_stock:
                key = (item['PROFILE_ID'], item['WARE_ID'], item['PRICE'])
            
            # Обновляем остаток с проверкой на неотрицательность
                current_balance = stock_balance.get(key, 0)
                new_balance = current_balance + item['QUANT']
                stock_balance[key] = max(0, new_balance)

        # Формирование данных для результата
            data = [{'ID_DISTR': self.read_ini(self.conf, 'ID_DISTR', self.path_ini),
                 'DATA_S': date_s.strftime('%d.%m.%Y'),
                 'PROFILE_ID': k[0],
                 'WARE_ID': k[1],
                 'QUANT': v,
                 'PRICE': k[2]} 
                    for k, v in stock_balance.items() if v > 0]

        # Добавление в результат только для нужного периода
            if days_back is None or date_s >= (date_stocks - datetime.timedelta(days=days_back)):
                result.extend([list(row.values()) for row in data])

            date_s = date_s + datetime.timedelta(days=1)

        return result

    def create_data_file(self, task):
        date_go = self.date_start
        date_end = self.date_end

        self.logger.info(f'Creating file for {task} from {date_go} to {date_end}')
        data_all = []

        if task == 'stocks_tt':
            # Используем новый метод для получения остатков
            data_all = self.get_stocks(date_end)
        else:
            # Старая логика для других типов данных
            ttl = date_end - date_go
            pbar = tqdm(total=ttl.days + 1)
            
            while date_go <= date_end:
                val = {
                    'datestart': date_go.strftime('%d.%m.%Y'),
                    'profile': self.profile_id,
                    'profile_id': self.profile_id,
                    'wares_set': self.wares_set,
                    'iddistr': self.read_ini(self.conf, 'ID_DISTR', self.path_ini)
                }
                
                if task in ['offtake', 'delivery']:
                    val['dateend'] = (date_go + datetime.timedelta(days=1)).strftime('%d.%m.%Y')
                
                data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
                data_all.extend(data)
                date_go += datetime.timedelta(days=1)
                pbar.update(1)
            
            pbar.close()

        # Формируем файл
        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        if task in ['stocks_tt_report', 'offtake_report', 'delivery_report', 'stocks_report']:
            task = f'{task}_{self.profile_id}'

        CSV_File().create_csv(f'{self.path}\{task}', data_all, head, delimeter=';', encoding='utf-8')
        self.logger.info(f'File {task} created with {len(data_all)} records')
        self.send_file(f'{self.path}{task}.csv',task)

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        
        # Обновляем данные в базе
        self.get_date('offtake')
        sql = f"""
            execute procedure L_EXPORT_SPOT_GET (
                '{self.wares_set}',
                '{self.date_start.strftime('%d.%m.%Y')}',
                '{self.date_end.strftime('%d.%m.%Y')}'
            )
        """
        data = self.DB.get_sql(sql, '', 1)
        
        # Выгружаем все запрошенные файлы
        for task in self.expfile:
            task = task.lower()
            self.get_date(task)
            self.create_data_file(task)

    def send_file(self, filename, task):
        self.logger.info(f'Send File - {filename}')
        
        # Проверка существования файла
        if not os.path.exists(filename):
            self.logger.error(f"File {filename} Not Found!!!")
            return

        # Данные для авторизации
        auth_data = {
            '__login': 'jnk-farm',
            '__password': 'Jnkfarm2025'
        }

        # URL для загрузки
        url = "https://stada_kz.spot2d.com/upload/auto"

        # Открываем файл в бинарном режиме
        with open(filename, 'rb') as file:
            # Формируем файл для отправки
            files = {
                'ufile': (f'{task}.csv', file, 'text/csv')  # Или 'ufile', если сервер ждет именно такое имя
            }

            # Отправляем POST-запрос
            try:
                response = requests.post(
                    url,
                    data=auth_data,
                    files=files,
                    timeout=30  # Таймаут на случай долгого ответа сервера
                )
                self.logger.info(f"Response Server: {response.text}")
            except Exception as e:
                self.logger.error(f"Errors on upload file: {e}")
