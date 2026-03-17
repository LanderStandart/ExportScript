#  Autor by Lander (c) 2020. Created for Standart-N LLT
import re
import datetime
import itertools,json,sys
from pathlib import Path
import os
from tqdm import tqdm
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv


class Test(Db):
    def __init__(self):
        self.logger = self.Logs(__name__)
        self.DB = Db()

        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        self.existPath(self.path)




    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        if self.profile_id:
            val = {'profile_id': self.profile_id}
            pharmname = self.DB.get_from_base(__name__, 'pharmname', val)
            pharm = pharmname[0][0]
            self.file_name = f'{self.path}{pharm}'
            self.logger.info('Формируем - ' + self.file_name)
        val={'profile_id':self.profile_id}
        self.data = self.DB.getsqltocsv(module=__name__,sql_file='warebase',val=val,filename=f'{self.path}export')
        # i=0
        # while i < len(self.data):
        #     print(self.data[i][0])
        #     self.data[i][0] = re.sub('[-\d{1,5}={\d{1,8}\|\d{1,8}}\n\r]','',self.data[i][0])
        #
        #     i=i+1

        # logger.info(self.file_name)
        # CSV_File(self.file_name, self.data,  delimeter=';', encoding='utf-8').create_csv()
        # FTP_work(self.conf).upload_FTP(self.file_name + '.csv',isbynary=False)








