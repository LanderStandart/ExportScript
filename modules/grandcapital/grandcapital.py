#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import sys
import requests
import datetime
from requests.auth import HTTPBasicAuth
from calendar import monthrange
from tqdm import tqdm
sys.path.insert(0, "./engine")
from firebirdsql import Db
from system import System
from CSV import CSV_File
from Archiv import Archiv
from ftp import FTP_work


class Grandcapital(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.CSV_File =CSV_File()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.client_id = json.loads(self.read_ini(self.conf, 'CLIENT_ID', self.conf).replace("'", '"'))
       # self.client_id= self.read_ini(self.conf, 'CLIENT_ID', self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)
        
        self.type = int(self.read_ini(self.conf, 'TYPE', self.path_ini))
        # self.DB.cheak_db(read_ini(self.conf, 'TABLE', self.path_ini), 'TABLE')
        # self.DB.cheak_db(read_ini(self.conf, 'PROCEDURE', self.path_ini), 'PROCEDURE')
        # self.DB.cheak_db(read_ini(self.conf, 'TRIGGER', self.path_ini), 'TRIGGER')




    def get_Data(self,date_start=None, profile_id=None):
        self.profile_id = profile_id
        
        self.filename=self.getFileName()
        self.getDate()
        self.logger.info(f'Формируем остатки по профилю- {self.profile_id}')
        file_ost = self.path + self.filename
        sql_file = 'warebase' if not self.profile_id else 'warebase_g'
        date_ost = self.date_start if self.type == 0 else self.date_start+datetime.timedelta(days=1)
        val={'date_beg':self.date_start.strftime('%d.%m.%Y'),'date_ost':date_ost.strftime('%d.%m.%Y'),'profile':self.profile_id}
        self.data = self.DB.get_from_base(__name__,sql_file,val)
        head = self.get_File(f'./modules/{__name__}/head/', sql_file).split('\n')
        self.CSV_File.create_csv(file_ost,self.data,ext='.ost',header=head, decimal_separator=',')
        FTP_work(self.conf).upload_FTP(f'{file_ost}.ost', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True,rename=False)
        

        self.logger.info(f'Формируем движение по профилю- {self.profile_id}')
        file_ost = self.path + self.filename
        sql_file = 'move' if not self.profile_id else 'move_g'
        val = {'date_start': self.date_start.strftime('%d.%m.%Y 00:00:00'), 'date_end': self.date_end.strftime('%d.%m.%Y 23:59:59'),
               'profile': self.profile_id}
        self.data = self.DB.get_from_base(__name__, sql_file, val)
        head = self.get_File(f'./modules/{__name__}/head/', sql_file).split('\n')
        self.CSV_File.create_csv(file_ost, self.data, ext='.mov',header=head, decimal_separator=',')
        FTP_work(self.conf).upload_FTP(f'{file_ost}.mov', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True,rename=False)

        self.logger.info(f'Формируем движение за 14 дней по профилю- {self.profile_id}')
        file_ost = self.path + self.filename
        sql_file = 'move' if not self.profile_id else 'move_g'
        self.date_start = self.date_start- datetime.timedelta(days=14)
        val = {'date_start': self.date_start.strftime('%d.%m.%Y 00:00:00'), 'date_end': self.date_end.strftime('%d.%m.%Y 23:59:59'),
               'profile': self.profile_id}
        # val = {'date_start': self.date_start.strftime('01.05.2025 00:00:00'), 'date_end': self.date_end.strftime('%d.%m.%Y 23:59:59'),
        #        'profile': self.profile_id}
        self.data = self.DB.get_from_base(__name__, sql_file, val)
        head = self.get_File(f'./modules/{__name__}/head/', sql_file).split('\n')
        self.CSV_File.create_csv(file_ost, self.data, ext='.mov',header=head, decimal_separator=',')
        ext_path='./PackageData'
        FTP_work(self.conf).upload_FTP(f'{file_ost}.mov', extpath=ext_path, isbynary=True,rename=False)



    def getFileName(self):
        return f'{self.client_id[self.profile_id]}${datetime.datetime.now().strftime("%Y%m%d%H%M%S")}'

    def getDate(self):
        self.date_start = datetime.datetime.now() if self.type == 0 else datetime.datetime.strptime(datetime.datetime.now().strftime('%d.%m.%Y'),'%d.%m.%Y')- datetime.timedelta(days=1)
        self.date_end = datetime.datetime.now() -datetime.timedelta(days=1)
        self.logger.info(f'Create as period {self.date_start} to {self.date_end}')

