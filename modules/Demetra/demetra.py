import datetime

import requests,json
from system import System
from CSV import CSV_File
from ftp import FTP_work
from firebirdsql import Db
from requests import request
from lxml import etree
from xml.etree import ElementTree


class Demetra(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)
        self.DB = Db()
        # self.SYS = System()
        self.path_ini = __name__



        self.conf = self.path_ini.upper()
        self.url = self.read_ini(self.conf, 'URL', self.path_ini.lower())
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini.lower())
        self.profiles_on = self.read_ini(self.conf, 'PROFILES_ON', self.path_ini.lower())
        self.DBwarebase = Db(self.read_ini(self.conf, 'HOST', self.path_ini.lower()),self.read_ini(self.conf, 'path_to_warebase', self.path_ini.lower()))
        self.existPath(self.path)



    def get_Data(self,profile_id=None):
        self.profile_id = profile_id
        response = requests.get(self.url)
        tree = etree.XML(response.content)
        warebase= []
        for orders in tree.getchildren():
            for order in orders.getchildren():
                text=order.get('sku')
                for item in order.getchildren():
                    if item.tag =='{kaspiShopping}cityprices':
                        for cityprice in item.getchildren():
                            price=cityprice.text
                            warebase.append([text,price])



        #загружаем в таблицу
#CREATE TABLE DEMETRA_PRICE (
#    WARE_ID DM_UUID,
#    PRICE DM_DOUBLE)
        sql = 'DELETE FROM DEMETRA_PRICE' #очищаем таблицу
        self.DB.get_sql(sql=sql,commit=1)
        #загружаем данные
        for wares in warebase:
            sql=f"INSERT INTO DEMETRA_PRICE(WARE_ID,PRICE) VALUES ('{wares[0]}',{wares[1]})"
            self.DB.get_sql(sql=sql, commit=1)
        self.logger.info(f'DATA LOADED {len(warebase)} line')

        sql = f"SELECT right(replace(w.ware_id,'-',''),20)as ware_id,sname,quant,price_o,price,g$profile_id from warebase_g w where g$profile_id in ({self.profiles_on})"
        warebase = self.DBwarebase.get_sql(sql)
        lst = []
        task = 'warebase'
        self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        for stroka in warebase:
            stores_dict = zip(self.keys, stroka)
            lst.append(dict(stores_dict))
        filename = (f"{self.path}warebase.json")
        print(filename)
        # data = json.dumps(result, ensure_ascii=False, indent=4).encode('utf8')
        with open(filename, "w") as write_file:
            json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)

        FTP_work(self.conf).upload_FTP('./' + filename, extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)),isbynary=False)



        #print(price_file.text)
        # file_date = datetime.datetime.now().strftime('%Y%m%d_%H%M')
        # self.count = self.read_ini(self.conf, 'count', self.path_ini.lower())
        # self.file_name = f"{self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)}{self.read_ini(self.conf, 'companyID', self.path_ini)}_stock_{self.count}"
        # self.logger.info('Формируем: '+self.file_name)
        # task = 'full_g'
        # self.head = self.get_File(f'./modules/{self.path_ini}/head/', task).split('\n')
        # val = {'profile_id': str(self.profile_id)}
        # data = self.DB.get_from_base(__name__, task, val)
        # try:
        #     result = CSV_File().create_csv(self.file_name, data, self.head)
        #     self.logger.info(f'CSV returns {result}')
        #     #result = FTP_work(self.conf).upload_FTP(self.file_name + '.csv')
        #     self.logger.info(f'result - {result}')
        #     if result<1:
        #         raise ValueError("What's is goes wrong")
        #
        # except ValueError:
        #     return 0
        # else:
        #
        #     self.read_ini(self.conf, 'count', self.path_ini.lower(),save=1, values=int(self.count)+1)
        #     return 1