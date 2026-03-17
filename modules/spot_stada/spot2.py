#  Autor by Lander (c) 2021. Created for Standart-N LLT
#from engine import FTP_work, Archiv, Db, os, existPath, self.read_ini, get_File, put_file, my_log, CSV_File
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

#logger = my_log.get_logger(__name__)


class Spot2(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.logger = self.get_logger(__name__)
        self.logger.info('Init')
        self.DB = Db()
        self.path_ini = __name__
        # self.profile_id = profile_id
        self.conf = self.path_ini.upper()

        # Если есть в настройках Путь для экспорта берем его или в штатный путь выгружаем
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini) if self.read_ini(self.conf, 'PATH_EXPORT',
                                                                                  self.path_ini) else f'./export/{__name__}/'
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')
        self.wares_set = self.read_ini(self.conf, 'WARES_SET', self.path_ini)
        #        self.distr = json.loads(self.read_ini(self.conf, 'ID_DISTR', self.path_ini))
        self.existPath(self.path)

    def get_key(self, d, value):
        for k, v in d.items():
            if v == value:
                return k

    def get_iddistr(self, data):
        # Get ID_DISTR
        # task = 'iddistr'
        # txt = []
        # val = {'profile_id': self.profile_id}
        # data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
        # for ee in data:
        #     str1 = ' '.join([str(e) for e in ee])
        #     txt.append(str1)
        #     str1 = ''
        # self.iddistr = ''.join(txt).lower()
        # if not self.iddistr:
        #     return

        self.iddistr = self.read_ini(self.conf, 'ID_DISTR', self.path_ini)

    def get_date(self, task):
        date_s = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_START', self.path_ini), '%d.%m.%Y') if self.read_ini(
            self.conf, 'DATE_START', self.path_ini) else datetime.date.today()
        date_e = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_END', self.path_ini), '%d.%m.%Y') if self.read_ini(
            self.conf, 'DATE_END', self.path_ini) else datetime.date.today()
        self.date_start = date_s - datetime.timedelta(
            days=45) #if task == 'offtake' or task == 'delivery' else date_s - datetime.timedelta(days=7)
        self.date_end = date_s - datetime.timedelta(days=1)
        self.logger.info(f'{date_s} -{date_e}  date_start - {self.date_start} ')

        # self.date_start = datetime.datetime.strptime('01.11.2020', '%d.%m.%Y')
        # self.date_end = datetime.datetime.strptime('30.11.2020', '%d.%m.%Y')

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

        if isinstance(self.date_start, datetime.date):
            date_go = datetime.datetime.combine(self.date_start, datetime.time.min)

        if isinstance(self.date_end, datetime.date):
            date_end = datetime.datetime.combine(self.date_end, datetime.time.max)
        else:
            date_end = self.date_end

        self.logger.info(f'{task} -- {date_go} -- {date_end}')
        data_all = []

        ttl = date_end - date_go
        pbar = tqdm(total=ttl.days + 1)
        self.name_distr = ''

        data = []

        while date_go <= date_end:
            val = {'datestart': date_go.strftime('%d.%m.%Y'),
                   'profile': self.profile_id,
                   'profile_id': self.profile_id,
                   'wares_set': self.wares_set,
                   'iddistr': self.read_ini(self.conf, 'ID_DISTR', self.path_ini)}

            if task == 'stocks' or task == 'stocks_tt':
                val['dateend'] = (date_go + datetime.timedelta(days=1)).strftime('%d.%m.%Y')
                data = self.get_stocks(date_end)
                date_go = date_end

            if task in 'ttoptions' or task in 'sku':
                date_go = date_end
            data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
            data_all.extend(data)
            date_go = date_go + datetime.timedelta(days=1)
            pbar.update(1)

        pbar.close()

        self.logger.info(f'{task} -{self.profile_id} ')

        if task not in ['offtake_report', 'stocks_report', 'stocks_tt_report']:
            self.data_1 = [e.copy() for e in data_all]
            data_all = []
            for dat1 in self.data_1:
                if task == 'sku':
                    reg = re.compile(r"^\s+|\n|\r|;|\s+$")
                    dat1[2] = reg.sub(' ', dat1[2])

            data_all.extend(self.data_1)

        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        if task in ['stocks_tt_report', 'offtake_report', 'delivery_report', 'stocks_report']:
            task = f'{task}_{self.profile_id}'

        CSV_File().create_csv(f'{self.path}\{task}', data_all, head, delimeter=';', encoding='utf-8')
        self.send_file(f'{self.path}\{task}.csv',task)
    def check_data_for_update(self):
        # Проверка данных на начало периода
        check_sql_start = f"""
            SELECT COUNT(*) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE = '{self.date_start.strftime('%d.%m.%Y')}'
        """
        count_start = self.DB.get_sql(check_sql_start, '', 0)[0][0]

        # Проверка данных на конец периода
        check_sql_end = f"""
            SELECT COUNT(*) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE = '{self.date_end.strftime('%d.%m.%Y')}'
        """
        count_end = self.DB.get_sql(check_sql_end, '', 0)[0][0]

        # Если данных на начало или конец периода нет, возвращаем True для обновления
        if count_start == 0 or count_end == 0:
            return True

        # Если данные есть, проверяем их актуальность
        # Например, можно проверить, когда последний раз обновлялись данные
        last_update_sql = f"""
            SELECT MAX(LAST_UPDATE) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE BETWEEN 
                '{self.date_start.strftime('%d.%m.%Y')}' 
                AND '{self.date_end.strftime('%d.%m.%Y')}'
        """
        last_update = self.DB.get_sql(last_update_sql, '', 0)[0][0]

        # Если данные устарели (например, последнее обновление было более суток назад), возвращаем True
        if last_update and (datetime.datetime.now() - last_update).days > 1:
            return True

        return False


    def get_Data(self,profile_id=None):
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        self.get_date('offtake')
        #        sql =f"execute procedure L_EXPORT_SPOT_GET ('{self.wares_set}','{self.date_start.strftime('%d.%m.%Y')}','{self.date_end.strftime('%d.%m.%Y')}')"
        #        data = self.DB.get_sql(sql ,'',1)
        # Проверяем, нужно ли обновить данные
        if self.check_data_for_update():
            sql = f"""
                execute procedure L_EXPORT_SPOT_GET (
                    '{self.wares_set}',
                    '{self.date_start.strftime('%d.%m.%Y')}',
                    '{self.date_end.strftime('%d.%m.%Y')}'
                )
            """
            data = self.DB.get_sql(sql, '', 1)
            self.logger.info(f'Процедура L_EXPORT_SPOT_GET выполнена для периода {self.date_start} - {self.date_end}')
        else:
            self.logger.info(f'Данные актуальны для периода {self.date_start} - {self.date_end}')

        for i in self.expfile:
            self.get_date(i.lower())
            self.create_data_file(i.lower())

    def send_file(self, filename, task):
        self.Logins = 'kurmet_pharm'
        self.password = 'JOgug509'

        url = "http://santo.spot2d.com/upload/auto"

        payload = {'__login': self.Logins,
                   '__password': self.password}
        files = [
            ('ufile', (f'{task}.csv', open(filename, 'rb'),
                       'text/plain'))
        ]

        response = requests.request("POST", url, data=payload, files=files)
        self.logger.info(response.text)
