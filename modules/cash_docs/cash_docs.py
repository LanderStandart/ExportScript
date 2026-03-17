#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob
import sys
from datetime import datetime
from calendar import monthrange
sys.path.insert(0, "./engine")
from system import System
from ftp import FTP_work
from firebirdsql import Db
from CSV import CSV_File




class Cash_Docs(Db,System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger.info(f'Init...{__name__}')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        #INVOICE
        self.invoice_path = self.read_ini(self.conf, 'INVOICE_PATH', self.conf)
        self.existPath(self.invoice_path)
        #CASH_DOCS
        self.cash_docs_path = self.read_ini(self.conf, 'CASH_DOCS_PATH', self.conf)
        self.existPath(self.cash_docs_path)


        self.logger.info(f'Finish Init...{__name__}')

    def get_Data(self):
#GET INVOICE

        task = 'invoice'
        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        data = self.DB.get_from_base(__name__, task, profile='_g')
        task = 'invoice_path'
        filen =self.DB.get_from_base(__name__, task, profile='_g')
        filename = f'{self.invoice_path}{filen[1][13]}'
        CSV_File().create_csv(filename, data,header=head, ext='', delimeter=';')
#GET CASH_DOCS

        task = 'cash_docs'
        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        data = self.DB.get_from_base(__name__, task, profile='_g')
        task = 'cash_docs_path'
        filen =self.DB.get_from_base(__name__, task, profile='_g')
        filename = f'{self.cash_docs_path}{filen[1][11]}'
        CSV_File().create_csv(filename, data,header=head,ext='',  delimeter=';')

        # FTP_work(self.conf).upload_FTP(filename + '.csv', isbynary=False)





