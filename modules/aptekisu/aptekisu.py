#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob
import sys
from datetime import datetime
from calendar import monthrange
sys.path.insert(0, "./engine")
from ftp import FTP_work
from firebirdsql import Db
from CSV import CSV_File




class Aptekisu(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.logger.info(f'Init...{__name__}')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = f'./export/{__name__}/'
        self.existPath(self.path)
        self.profile_id = profile_id
        self.client = self.read_ini(self.conf, 'CLIENT', self.conf)
        self.logger.info(f'Finish Init...{__name__}')

    def get_Data(self):

        suffix = '_g' if self.profile_id else ''
        task = f'full{suffix}'

        # head = get_File(f'./modules/{__name__}/head/', task).split('\n')

        val = {'profile_id': self.profile_id}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix) if self.profile_id else self.DB.get_from_base(__name__, task,  profile=suffix)
        filename = f'{self.path}{self.client}_{self.profile_id}_{self.date_end.strftime("%d%m%Y")}_move'if self.profile_id else f'{self.path}{self.client}'

        CSV_File().create_csv(filename, data,  delimeter='\t', encoding='utf-8')
        FTP_work(self.conf).upload_FTP(filename + '.csv', isbynary=False)





