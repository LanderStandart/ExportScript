#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import sys,os
import base64
import requests
import datetime
from requests.auth import HTTPBasicAuth
from calendar import monthrange
from tqdm import tqdm

sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from CSV import CSV_File
from Archiv import Archiv



class Hyperion2(Db,System):
    def __init__(self, profile_id=None):
        self.DB = Db()
        self.path_ini = __name__
        super().__init__(module=__name__)

        self.conf = self.path_ini.upper()
        self.url_upload = self.read_ini(self.conf, 'URL_UPLOAD', self.conf)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)



        self.group_id = self.read_ini(self.conf, 'group_id', self.path_ini)

    def get_Data(self, date_start=None, type_no=None, profile_id=None):
        self.profile_id = profile_id
        self.logger.info(f'Profile -> {self.profile_id}')
        self.base = self.DB.get_from_base(self.path_ini, 'getbase', {"profile_id": self.profile_id})[0][
            0] if self.profile_id else 1
        self.logger.info(f'GETBASE-> {self.base}')
        self.base = self.DB.get_from_base(self.path_ini,'getbase',{"profile_id":self.profile_id})[0][0] if self.profile_id else 1
        self.Logins = json.loads(self.read_ini(self.conf, 'LOGIN', self.conf).replace("'", '"'))[str(self.base)]
        self.logger.error(self.Logins) 

      #  self.Logins = json.loads(self.read_ini(self.conf, 'LOGIN', self.conf).replace("'", '"'))[
       #     str(self.base)] if self.base else self.read_ini(self.conf, 'LOGIN', self.conf)
        #    self.password = json.loads(self.read_ini(self.conf, 'PASS', self.conf).replace("'", '"'))[str(self.base)] if self.base  else self.read_ini(self.conf, 'PASS', self.conf)
        self.token = self.Logins
        self.logger.info(f'{date_start}_-{self.Logins}__ {self.base}_{self.profile_id}')
        #  exit
        if not date_start:
            self.check_date()


        self.date_start = self.getDate() if not date_start else date_start

        print(self.date_start + '   ' + datetime.datetime.now().strftime('%H'))
    
        if self.profile_id:
            val = {'date_start': self.date_start, 'date_end': self.date_start, 'profile_id': self.profile_id,
                    'base_agent': self.base, 'group_id': self.group_id}
            self.data = self.DB.get_from_base(__name__, 'move', val)
        else:
            val = {'date_start': self.date_start, 'date_end': self.date_start}
            self.data = self.DB.get_from_base(__name__, 'move_alone', val)

        filename =f'delivery'
        reslt=CSV_File().create_csv(self.path+filename, self.preprocess_data(self.data,4),  delimeter=';', encoding='utf-8',decimal_places=2)
        self.logger.info(reslt)
        res=self.get_stocks(datetime.datetime.strptime(self.date_start, '%d.%m.%Y'))
        filename1=f'stocks'
        reslt=CSV_File().create_csv(self.path+filename1, self.preprocess_data(res,4),  delimeter=';', encoding='utf-8',decimal_places=2)
        self.logger.info(reslt)
        result = self.compile_file(filename,filename1)

        res=self.send_packet(result)
        self.logger.info(res)

        return
    
    def compile_file(self,filename, filename1):
        arc_name = f'{self.path}_{self.date_start}'
        fl = [f for f in [self.path + filename + '.csv', self.path + filename1 + '.csv'] if os.path.exists(f)]
        self.logger.info(f'Create archive - {arc_name}')
        
        # Создаем архив
        zip_path = f'{arc_name}.zip'
        Archiv().zip_Files(fl, zip_path)
        
        # Читаем архив в бинарном режиме и кодируем в Base64
        with open(zip_path, 'rb') as zip_file:
            zip_data = zip_file.read()
            base64_data = base64.b64encode(zip_data).decode('utf-8')  # Декодируем в строку
        
        # Удаляем временные CSV-файлы (если нужно)
        lst_file = self.list_file_in_path(self.path, 'csv')
        for file in lst_file:
            os.remove(file)
        
        # Возвращаем Base64-строку (или делаем с ней что-то еще)
        return base64_data
        


    def get_stocks(self, date_stocks, days_back=None):
        # Определение начальной даты
        if days_back is None:
            date_s = datetime.datetime.strptime(f"01.{date_stocks.strftime('%m.%Y')}", '%d.%m.%Y')
        else:
            temp_date = date_stocks - datetime.timedelta(days=days_back)
            date_s = datetime.datetime.strptime(f"01.{temp_date.strftime('%m.%Y')}", '%d.%m.%Y')

        # Получение начальных остатков
        val = {'datestart': f"01.{date_stocks.strftime('%m.%Y')}", 'profile_id': self.profile_id}
        stock_beg = self.DB.get_from_base(__name__, 'first_stocks', val, res_dict=True)

        # Инициализация словаря для отслеживания остатков
        stock_balance = {}
        
        # Заполнение начальных остатков
        for item in stock_beg:
            key = (item['PROFILE_ID'], item['WARE_ID'], item['SNAME'], item['BARCODE'], item['SVALUE'])
            stock_balance[key] = max(0, item.get('QUANT', 0))

        # Перебираем все дни от начальной до конечной даты
        current_date = date_s
        while current_date < date_stocks + datetime.timedelta(days=1):
            # Получение движений за день
            val = {
                'profile_id': self.profile_id,
                'datestart': current_date.strftime('%d.%m.%Y')
            }
            day_stock = self.DB.get_from_base(__name__, 'stocks', val, res_dict=True)

            # Обновление остатков
            for item in day_stock:
                key = (item['PROFILE_ID'], item['WARE_ID'], item['SNAME'], item['BARCODE'], item['SVALUE'])
                current_balance = stock_balance.get(key, 0)
                new_balance = current_balance + item['QUANT']
                stock_balance[key] = max(0, new_balance)

            current_date += datetime.timedelta(days=1)

        # Формируем итоговый результат только для конечной даты
        result = [
            {
                'DATA_S': date_stocks.strftime('%Y%m%d'),
                'PROFILE_ID': k[0],
                'WARE_ID': k[1],
                'SNAME': k[2],
                'BARCODE': k[3],
                'SVALUE': k[4],
                'QUANT': v
            } 
            for k, v in stock_balance.items() if v > 0
        ]

        return [list(row.values()) for row in result]

    def send_request(self, type, data=None, header=None, auth=None, url=None):
        header = headers = {'Content-type': 'application/json', 'X-Auth-Token': self.token}
        res = requests.request(type, url=url, data=data, headers=header)
        #        self.logger.info(f'{self.url_file_id}-{res.status_code}- {res.reason}-\n{res.text}')
        return res.text


    def send_packet(self, packet):
            # 1. Проверяем, что packet - строка (уже Base64)
        if not isinstance(packet, str):
            raise ValueError("Packet must be a Base64 string!")
        data=packet
        headers = {'Content-type': 'application/json', 'X-Auth-Token': self.token}

        response = self.send_request(
            type='POST',
            data=data,
            header=headers,
            url=self.url_upload
        )
        return response



    def getDate(self):
        if not self.read_ini(self.conf, 'DATE_START', self.conf):
            self.date_start = datetime.datetime.now() if int(
                datetime.datetime.now().strftime('%H')) > 5 else datetime.date.today() - datetime.timedelta(days=1)
            self.date_start = self.date_start.strftime('%d.%m.%Y')
        else:
            self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)
        return self.date_start

    def check_null(self, packet):
        # TypeId, GoodName, Pharm, Quantity, FileId, ProviderSaleId
        if not packet[0] or not packet[4] or not packet[8] or not packet[5] or not packet[15]:
            self.logger.error(
                f'Пустые значения -TypeId {packet[0]} GoodName {packet[4]} Pharm {packet[8]} Quantity {packet[5]} ProviderSaleId {packet[15]}')

    def check_date(self):
        # return
        self.logger.info(f'CHECK')
        noPeriod = None
        chk_date = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_CHECK', self.conf), '%d.%m.%Y').strftime(
            '%Y%m%d')
        url = self.url_load
        res = self.send_request(url=url, type='GET')
        res = json.loads(res.replace("'", '"'))
        self.logger.info(res)
        #self.logger.info(res['noPeriods'])
        try:
            if str(res['noPeriods']):
                txtP = str(res['noPeriods'][:6])
                self.logger.info(f'CHECK_Period - {txtP}')
                txtP = str(res['noDates'])
                self.logger.info(f'CHECK_Date - {txtP}')
                noPeriod = res['noPeriods'][:6]
        except:
            return
        if noPeriod:
            year1 = datetime.datetime.strptime(str(noPeriod), '%Y%m').strftime('%Y')
            month = datetime.datetime.strptime(str(noPeriod), '%Y%m').strftime('%m')
            self.logger.info(f'Create Summary from = > {year1}__{month}')
            self.get_Decada(year1, month, '1')

        noDate = res['noDates']
        if noDate:
            for date in noDate:
                c_date = datetime.datetime.strptime(str(date), '%Y%m%d').strftime('%d.%m.%Y')
                date_now = datetime.datetime.now().strftime('%d.%m.%Y')
                if date_now == c_date:
                    return
                self.logger.info(f'Create once for -{c_date} ')
                self.get_Data(date_start=c_date, type_no='noDates',profile_id=self.profile_id)

        return

    def preprocess_data(self,data,N):
        processed = []
        for row in data:
            new_row = list(row)
            if len(new_row) > N and new_row[N]:
                # Заменяем ; на , в колонке с индексом 5
                new_row[N] = str(new_row[N]).replace(';', ',')
            processed.append(new_row)
        return processed


    def get_Decada(self, yer=None, mnth=None, action=None):
        act = action
        today = datetime.date.today().strftime('%d')
        date_go = None
        
        if not mnth:
            month = self.read_ini(self.conf, 'MONTH', self.conf) if self.read_ini(self.conf, 'MONTH', self.conf) else str(
                int(datetime.date.today().strftime('%m')) - 1) if int(
                datetime.date.today().strftime('%m')) != 1 else '12'
            year = self.read_ini(self.conf, 'YEAR', self.conf) if self.read_ini(self.conf, 'YEAR', self.conf) else str(
                int(datetime.date.today().strftime('%Y'))) if int(month) != 1 else str(
                int(datetime.date.today().strftime('%Y')) - 1)
        else:
            year = yer
            month = mnth
            
        last_day = str(monthrange(int(year), int(month))[1])
        month = month if len(month) > 1 else '0' + month
        date_start = f'01.{month}.{year}'
        
        if act:
            date_go = year + month
            self.type = 'MonthSale'
            date_end = f'{last_day}.{month}.{year}'
            date_go1=f'{year}{month}{last_day}'

        self.logger.info(f'Decada processing: {date_go}')

        if not date_go:
            return

        # Получаем данные движений за месяц
        val = {'date_start': date_start, 'date_end': date_end, 'profile_id': self.profile_id, 'base_agent': self.base,
            'group_id': self.group_id,'date_go': date_go}
        movements_data = self.DB.get_from_base(__name__, 'decada', val)
        
        # Получаем остатки на следующее число
        next_month = int(month) + 1 if int(month) + 1 < 13 else 1
        next_year = year if int(month) + 1 < 13 else str(int(year) + 1)
        next_month_str = str(next_month) if next_month > 9 else '0' + str(next_month)
        
        val = {'date_start': f'01.{next_month_str}.{next_year}', 'profile_id': self.profile_id,'date_go': date_go1}
        stocks_data = self.DB.get_from_base(__name__, 'decadaquant', val)

        # Создаем CSV файлы
        filename_movements = f'delivery'
        filename_stocks = f'stocks'
        
        CSV_File().create_csv(self.path + filename_movements,self.preprocess_data(movements_data,4) , delimeter=';', encoding='utf-8',decimal_places=2)
        CSV_File().create_csv(self.path + filename_stocks, self.preprocess_data(stocks_data,4), delimeter=';', encoding='utf-8',decimal_places=2)

        # Упаковываем и отправляем - исправляем вызов compile_file
        result = self._compile_decada_files(filename_movements, filename_stocks, date_go)
        response = self.send_packet(result)
        
        self.logger.info(f'Decada packet sent: {response}')
        return response

    def _compile_decada_files(self, filename_movements, filename_stocks, date_go):
        """Вспомогательный метод для упаковки файлов декады"""
        arc_name = f'{self.path}decada_{date_go}'
        fl = [f for f in [self.path + filename_movements + '.csv', self.path + filename_stocks + '.csv'] if os.path.exists(f)]
        self.logger.info(f'Create archive - {arc_name}')
        
        # Создаем архив
        zip_path = f'{arc_name}.zip'
        Archiv().zip_Files(fl, zip_path)
        
        # Читаем архив в бинарном режиме и кодируем в Base64
        with open(zip_path, 'rb') as zip_file:
            zip_data = zip_file.read()
            base64_data = base64.b64encode(zip_data).decode('utf-8')
        
        # Удаляем временные CSV-файлы
        for file in fl:
            if os.path.exists(file):
                os.remove(file)
        
        return base64_data
