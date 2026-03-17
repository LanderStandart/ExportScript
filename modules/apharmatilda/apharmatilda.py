#  Autor by Lander (c) 2021. Created for Standart-N LLT
import sys,os
sys.path.insert(0, "./engine")
from firebirdsql import Db
from system import System
from CSV import CSV_File
from Archiv import Archiv
from ftp import FTP_work





class Apharmatilda(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)
        self.CSV_File = CSV_File()
        self.DB = Db()
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = f'./export/{__name__}/'
        self.existPath(self.path)




    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        suffix = '_g' if self.profile_id else ''
        task = f'full{suffix}'

        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')

        val = {'profile_id': self.profile_id}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix) if self.profile_id else self.DB.get_from_base(__name__, task,  profile=suffix)
        filename = f'{self.path}/export.csv'
        self.CSV_File.create_csv(self.getFilename(i), data, head, delimeter='|', encoding='utf-8')
        self.CSV_File.create_csv(filename, data,head)
        #FTP_work(self.conf).upload_FTP(filename + '.csv', isbynary=False)





