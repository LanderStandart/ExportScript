#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import sys,os
import base64
import requests
import datetime
import configparser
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
        self.profile_id = profile_id
        self.base = None
        self.Logins = None
        self.token = None
        self._context_profile_id = None

    @staticmethod
    def _escape_sql_literal(value):
        return str(value).replace("'", "''")

    def _format_sql_in_list(self, values):
        return ','.join(f"'{self._escape_sql_literal(value)}'" for value in values)

    @staticmethod
    def _strip_quotes(value):
        value = str(value).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            return value[1:-1].strip()
        return value

    @staticmethod
    def _normalize_brands(raw_brands):
        if not raw_brands:
            return []

        if isinstance(raw_brands, str):
            return [brand.strip() for brand in raw_brands.split(',') if brand.strip()]

        return [str(brand).strip() for brand in raw_brands if str(brand).strip()]

    @staticmethod
    def _normalize_profile_ids(raw_profile_id):
        if not raw_profile_id:
            return []

        if isinstance(raw_profile_id, str):
            values = raw_profile_id.split(',')
        elif isinstance(raw_profile_id, (list, tuple, set)):
            values = raw_profile_id
        else:
            values = [raw_profile_id]

        result = []
        seen = set()

        for value in values:
            profile = str(value).strip()
            if not profile or profile in seen:
                continue
            seen.add(profile)
            result.append(profile)

        return result

    def _read_positive_int_config(self, option, default):
        raw_value = str(self._read_config_value(option, str(default))).strip()
        try:
            parsed = int(raw_value)
        except (TypeError, ValueError):
            self.logger.warning(f'Некорректное значение {option}={raw_value}, использую {default}')
            return default

        return parsed if parsed > 0 else default

    @staticmethod
    def _chunk_list(values, batch_size):
        return [values[index:index + batch_size] for index in range(0, len(values), batch_size)]

    def _fetch_rows_by_profile_batches(self, sql_file, values, batch_option='decada_batch_size', default_batch_size=1):
        profile_id = values.get('profile_id')
        profile_list = self._normalize_profile_ids(profile_id)

        if len(profile_list) <= 1:
            return self.DB.get_from_base(__name__, sql_file, values)

        batch_size = self._read_positive_int_config(batch_option, default_batch_size)
        batches = self._chunk_list(profile_list, batch_size)
        result = []

        self.logger.info(
            f'{sql_file}: запускаю {len(batches)} батч(ей) по {batch_size} профил(ю/ям), всего профилей={len(profile_list)}'
        )

        for batch_index, batch_profiles in enumerate(batches, start=1):
            batch_values = dict(values)
            batch_values['profile_id'] = ','.join(batch_profiles)
            self.logger.info(
                f'{sql_file}: батч {batch_index}/{len(batches)} profile_id={batch_values["profile_id"]}'
            )
            batch_rows = self.DB.get_from_base(__name__, sql_file, batch_values)
            if batch_rows:
                result.extend(batch_rows)

        return result

    def _read_config_value(self, option, default=''):
        config = configparser.ConfigParser()
        path_ini = os.path.join(os.getcwd(), 'modules', self.path_ini.lower(), 'config.ini')
        config.read(path_ini)

        if config.has_option(self.conf, option):
            return config.get(self.conf, option)

        return default

    def _read_brands_config(self):
        return self._read_config_value('brands', '')

    def _get_entity_candidates(self):
        raw_entity = self._read_config_value('entity', '')
        if not raw_entity:
            return []

        entities = []
        for item in str(raw_entity).split(','):
            value = self._strip_quotes(item)
            if value:
                entities.append(value)

        return entities

    def _use_getbase(self):
        raw_value = str(self._read_config_value('use_getbase', '1')).strip().lower()
        return raw_value not in ('0', 'false', 'no', 'off')

    def _resolve_base_from_query(self):
        if not self.profile_id:
            return ''

        rows = self.DB.get_from_base(self.path_ini, 'getbase', {"profile_id": self.profile_id})
        if rows and rows[0] and rows[0][0] is not None:
            return str(rows[0][0]).strip()

        return ''

    def _resolve_base_key(self, login_config):
        if self._use_getbase():
            base_key = self._resolve_base_from_query()
            if base_key:
                self.logger.info(f'GETBASE -> {base_key}')
                return base_key

            self.logger.warning('getbase не вернул значение, пробую fallback из config.ini')

        entity_candidates = self._get_entity_candidates()
        if entity_candidates:
            if len(entity_candidates) > 1:
                self.logger.warning(f"В ENTITY указано несколько значений, использую первое: {entity_candidates[0]}")
            return entity_candidates[0]

        if isinstance(login_config, dict):
            if self.profile_id and str(self.profile_id) in login_config:
                return str(self.profile_id)

            if len(login_config) == 1:
                return next(iter(login_config))

        return ''

    def ensure_base_context(self, profile_id=None):
        if profile_id is not None:
            self.profile_id = profile_id

        if self._context_profile_id == self.profile_id and self.token:
            return

        raw_login = self.read_ini(self.conf, 'LOGIN', self.conf)
        try:
            login_config = json.loads(raw_login.replace("'", '"'))
        except (TypeError, json.JSONDecodeError):
            login_config = raw_login

        base_key = self._resolve_base_key(login_config)

        if isinstance(login_config, dict):
            if base_key and base_key in login_config:
                token = login_config[base_key]
            elif len(login_config) == 1:
                base_key = next(iter(login_config))
                token = login_config[base_key]
                self.logger.warning(f"Ключ базы не определен, использую единственный LOGIN ключ: {base_key}")
            else:
                raise KeyError(f'Не удалось определить ключ LOGIN для profile_id={self.profile_id}')
        else:
            token = login_config

        self.base = base_key
        self.Logins = token
        self.token = token
        self._context_profile_id = self.profile_id
        self.logger.info(f'Base context -> base={self.base}, profile_id={self.profile_id}')

    def get_rep_ids(self, brands=None, as_string=True):
        raw_brands = brands if brands is not None else self._read_brands_config()
        brand_list = self._normalize_brands(raw_brands)

        if not brand_list:
            self.logger.info('Список брендов пуст, rep_id фильтр не применен')
            return '' if as_string else []

        brand_cte = '\n    union all\n    '.join(
            f"select cast('{self._escape_sql_literal(brand)}' as varchar(100)) from rdb$database"
            for brand in brand_list
        )

        rows = self.DB.get_from_base(__name__, 'get_repid', {'brand_cte': brand_cte})
        rep_ids = [row[0] for row in rows if row and row[0] is not None]

        if not rep_ids:
            self.logger.warning(f"Не найдены rep_id для брендов: {', '.join(brand_list)}")
            return '' if as_string else []

        self.logger.info(f"Получены rep_id для брендов {', '.join(brand_list)}: {rep_ids}")
        return self._format_sql_in_list(rep_ids) if as_string else rep_ids

    def get_rep_id_condition(self, brands=None, field_name='w.rep_id'):
        brand_list = self._normalize_brands(brands if brands is not None else self._read_brands_config())

        if not brand_list:
            self.logger.info('Список брендов пуст, условие по rep_id не добавлено')
            return ''

        rep_ids = self.get_rep_ids(brands=brand_list, as_string=False)
        if not rep_ids:
            self.logger.warning(f"Для брендов {', '.join(brand_list)} rep_id не найдены, выборка будет пустой")
            return '\n  and 1=0'

        rep_ids_str = self._format_sql_in_list(rep_ids)
        return f'\n  and {field_name} in ({rep_ids_str})'

    def get_Data(self, date_start=None, type_no=None, profile_id=None):
        self.profile_id = profile_id
        self.logger.info(f'Profile -> {self.profile_id}')
        self.ensure_base_context(profile_id=self.profile_id)
        self.logger.info(f'{date_start}_-{self.Logins}__ {self.base}_{self.profile_id}')
        #  exit
        if not date_start:
            self.check_date()


        self.date_start = self.getDate() if not date_start else date_start
        rep_id_condition = self.get_rep_id_condition()

        print(self.date_start + '   ' + datetime.datetime.now().strftime('%H'))
    
        if self.profile_id:
            val = {'date_start': self.date_start, 'date_end': self.date_start, 'profile_id': self.profile_id,
                    'base_agent': self.base, 'group_id': self.group_id, 'rep_id_condition': rep_id_condition}
            self.data = self.DB.get_from_base(__name__, 'move', val)
        else:
            val = {'date_start': self.date_start, 'date_end': self.date_start, 'rep_id_condition': rep_id_condition}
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
        rep_id_condition = self.get_rep_id_condition()
        val = {'datestart': f"01.{date_stocks.strftime('%m.%Y')}", 'profile_id': self.profile_id,
               'rep_id_condition': rep_id_condition}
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
                'datestart': current_date.strftime('%d.%m.%Y'),
                'rep_id_condition': rep_id_condition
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
        self.ensure_base_context(profile_id=self.profile_id)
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
        rep_id_condition = self.get_rep_id_condition()
        rep_id_condition_decadaquant = self.get_rep_id_condition(field_name='ws.rep_id')
        val = {'date_start': date_start, 'date_end': date_end, 'profile_id': self.profile_id, 'base_agent': self.base,
            'group_id': self.group_id,'date_go': date_go, 'rep_id_condition': rep_id_condition}
        movements_data = self._fetch_rows_by_profile_batches('decada', val)
        
        # Получаем остатки на следующее число
        next_month = int(month) + 1 if int(month) + 1 < 13 else 1
        next_year = year if int(month) + 1 < 13 else str(int(year) + 1)
        next_month_str = str(next_month) if next_month > 9 else '0' + str(next_month)
        
        val = {'date_start': f'01.{next_month_str}.{next_year}', 'profile_id': self.profile_id,
               'date_go': date_go1, 'rep_id_condition': rep_id_condition_decadaquant}
        stocks_data = self._fetch_rows_by_profile_batches('decadaquant', val)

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
