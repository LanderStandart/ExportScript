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


class Spot_Stada(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.logger = self.get_logger(__name__)
        self.logger.info('Init')
        self.DB = Db()
        self.path_ini = __name__
        # self.profile_id = profile_id
        self.conf = self.path_ini.upper()

        # Р•СЃР»Рё РµСЃС‚СЊ РІ РЅР°СЃС‚СЂРѕР№РєР°С… РџСѓС‚СЊ РґР»СЏ СЌРєСЃРїРѕСЂС‚Р° Р±РµСЂРµРј РµРіРѕ РёР»Рё РІ С€С‚Р°С‚РЅС‹Р№ РїСѓС‚СЊ РІС‹РіСЂСѓР¶Р°РµРј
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

        self.date_start = datetime.datetime.strptime('01.11.2024', '%d.%m.%Y')
        self.date_end = datetime.datetime.strptime('31.12.2024', '%d.%m.%Y')

    def get_stocks(self, date_start, date_end):
       
        self.logger.info(f"Расчет остатков с {date_start.strftime('%d.%m.%Y')} по {date_end.strftime('%d.%m.%Y')}")
        
        # 1. Получаем начальные остатки на первую дату периода
        val = {
            'wares_set': self.wares_set,
            'datestart': date_start.strftime('%d.%m.%Y')
        }
        initial_stocks = self.DB.get_from_base(__name__, 'first_stocks', val, profile=self.suffix, res_dict=True)
        
        if not initial_stocks:
            self.logger.warning("Нет начальных остатков!")
            return []

        # 2. Получаем ВСЕ движения за весь период
        val = {
            'wares_set': self.wares_set,
            'datestart': date_start.strftime('%d.%m.%Y'),
            'dateend': (date_end + datetime.timedelta(days=1)).strftime('%d.%m.%Y')
        }
        all_movements = self.DB.get_from_base(__name__, 'day_stocks', val, profile=self.suffix, res_dict=True)
        
        # 3. Группируем движения по дням
        movements_by_date = defaultdict(list)
        for move in all_movements:
            try:
                move_date = datetime.datetime.strptime(move['DOCDATE'], '%d.%m.%Y').date()
                movements_by_date[move_date].append(move)
            except Exception as e:
                self.logger.error(f"Ошибка обработки даты движения: {move['DOCDATE']}. Ошибка: {str(e)}")
                continue

        # 4. Инициализируем текущие остатки
        current_stocks = {}
        for item in initial_stocks:
            key = (item['PROFILE_ID'], item['WARE_ID'], item['PRICE'])
            current_stocks[key] = float(item['QUANT'])

        # 5. Проходим по каждому дню периода
        result = []
        current_date = date_start.date()
        
        with tqdm(total=(date_end - date_start).days + 1, desc="Формирование остатков") as pbar:
            while current_date <= date_end.date():
                # Применяем движения за текущий день (если есть)
                if current_date in movements_by_date:
                    for move in movements_by_date[current_date]:
                        key = (move['PROFILE_ID'], move['WARE_ID'], move['PRICE'])
                        current_stocks[key] = current_stocks.get(key, 0) + float(move['QUANT'])
                
                # Формируем записи остатков на текущую дату
                for (profile_id, ware_id, price), quantity in current_stocks.items():
                    if quantity > 0:  # Только положительные остатки
                        result.append({
                            'ID_DISTR': self.iddistr,
                            'DATA_S': current_date.strftime('%d.%m.%Y'),
                            'PROFILE_ID': profile_id,
                            'WARE_ID': ware_id,
                            'QUANT': f"{quantity:.2f}",
                            'PRICE': f"{price:.2f}" if price else "0.00"
                        })
                
                current_date += datetime.timedelta(days=1)
                pbar.update(1)
        
        self.logger.info(f"Сформировано {len(result)} записей об остатках")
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
                data = self.get_stocks(date_go, date_end)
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

    def check_data_for_update(self):
        # РџСЂРѕРІРµСЂРєР° РґР°РЅРЅС‹С… РЅР° РЅР°С‡Р°Р»Рѕ РїРµСЂРёРѕРґР°
        check_sql_start = f"""
            SELECT COUNT(*) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE = '{self.date_start.strftime('%d.%m.%Y')}'
        """
        count_start = self.DB.get_sql(check_sql_start, '', 0)[0][0]

        # РџСЂРѕРІРµСЂРєР° РґР°РЅРЅС‹С… РЅР° РєРѕРЅРµС† РїРµСЂРёРѕРґР°
        check_sql_end = f"""
            SELECT COUNT(*) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE = '{self.date_end.strftime('%d.%m.%Y')}'
        """
        count_end = self.DB.get_sql(check_sql_end, '', 0)[0][0]

        # Р•СЃР»Рё РґР°РЅРЅС‹С… РЅР° РЅР°С‡Р°Р»Рѕ РёР»Рё РєРѕРЅРµС† РїРµСЂРёРѕРґР° РЅРµС‚, РІРѕР·РІСЂР°С‰Р°РµРј True РґР»СЏ РѕР±РЅРѕРІР»РµРЅРёСЏ
        if count_start == 0 or count_end == 0:
            return True

        # Р•СЃР»Рё РґР°РЅРЅС‹Рµ РµСЃС‚СЊ, РїСЂРѕРІРµСЂСЏРµРј РёС… Р°РєС‚СѓР°Р»СЊРЅРѕСЃС‚СЊ
        # РќР°РїСЂРёРјРµСЂ, РјРѕР¶РЅРѕ РїСЂРѕРІРµСЂРёС‚СЊ, РєРѕРіРґР° РїРѕСЃР»РµРґРЅРёР№ СЂР°Р· РѕР±РЅРѕРІР»СЏР»РёСЃСЊ РґР°РЅРЅС‹Рµ
        last_update_sql = f"""
            SELECT MAX(LAST_UPDATE) 
            FROM L_EXPORT_SPOT 
            WHERE WARES_SET_D$UUID = '{self.wares_set}'
            AND DOCDATE BETWEEN 
                '{self.date_start.strftime('%d.%m.%Y')}' 
                AND '{self.date_end.strftime('%d.%m.%Y')}'
        """
        last_update = self.DB.get_sql(last_update_sql, '', 0)[0][0]

        # Р•СЃР»Рё РґР°РЅРЅС‹Рµ СѓСЃС‚Р°СЂРµР»Рё (РЅР°РїСЂРёРјРµСЂ, РїРѕСЃР»РµРґРЅРµРµ РѕР±РЅРѕРІР»РµРЅРёРµ Р±С‹Р»Рѕ Р±РѕР»РµРµ СЃСѓС‚РѕРє РЅР°Р·Р°Рґ), РІРѕР·РІСЂР°С‰Р°РµРј True
        if last_update and (datetime.datetime.now() - last_update).days > 1:
            return True

        return False


    def get_Data(self,profile_id=None):
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        self.get_date('offtake')
        #        sql =f"execute procedure L_EXPORT_SPOT_GET ('{self.wares_set}','{self.date_start.strftime('%d.%m.%Y')}','{self.date_end.strftime('%d.%m.%Y')}')"
        #        data = self.DB.get_sql(sql ,'',1)
        # РџСЂРѕРІРµСЂСЏРµРј, РЅСѓР¶РЅРѕ Р»Рё РѕР±РЅРѕРІРёС‚СЊ РґР°РЅРЅС‹Рµ
        if self.check_data_for_update():
            sql = f"""
                execute procedure L_EXPORT_SPOT_GET (
                    '{self.wares_set}',
                    '{self.date_start.strftime('%d.%m.%Y')}',
                    '{self.date_end.strftime('%d.%m.%Y')}'
                )
            """
            data = self.DB.get_sql(sql, '', 1)
            self.logger.info(f'РџСЂРѕС†РµРґСѓСЂР° L_EXPORT_SPOT_GET РІС‹РїРѕР»РЅРµРЅР° РґР»СЏ РїРµСЂРёРѕРґР° {self.date_start} - {self.date_end}')
        else:
            self.logger.info(f'Р”Р°РЅРЅС‹Рµ Р°РєС‚СѓР°Р»СЊРЅС‹ РґР»СЏ РїРµСЂРёРѕРґР° {self.date_start} - {self.date_end}')

        for i in self.expfile:
            self.get_date(i.lower())
            self.create_data_file(i.lower())

    def send_file(self, filename, task):
        self.Logins = 'kurmet_pharm'
        self.password = 'JOgug509'
#jnk-farm   3Pk-pVx-z8M-iTc
        url = "http://stada_kz.spot2d.com/upload/auto"

        payload = {'__login': self.Logins,
                   '__password': self.password}
        files = [
            ('ufile', (f'{task}.csv', open(filename, 'rb'),
                       'text/plain'))
        ]

        response = requests.request("POST", url, data=payload, files=files)
        self.logger.info(response.text)
