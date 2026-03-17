#  Autor by Lander (c) 2021. Created for Standart-N LLT

import shutil,sys
# from engine import FTP_work,Archiv,Db,existPath,read_ini,get_File,list_file_in_path,my_log,clear_string,CSV_File
import datetime
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from CSV import CSV_File



class Pharmams(Db):
    def __init__(self):
        self.DB = Db()
        super().__init__(module=__name__)
        self.path_ini = __name__
        self.CSV_File=CSV_File()   
        self.conf = self.path_ini.upper()
        
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.existPath(self.path)
        # список файлов фыгрузки
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')


    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        self.get_Date()
        file_date = datetime.datetime.strptime(self.date_start, "%d.%m.%Y").strftime('%Y%m%d')
        cur_time = datetime.datetime.now().strftime("%H_%M")
        self.date_indoc =datetime.datetime.strptime(self.date_start, "%d.%m.%Y")
        for task in self.expfile:
            self.logger.info(task)
           # val={'Year':datetime.datetime.today().strftime('%Y'),'MONTH':datetime.datetime.today().strftime('%m'),'DAY':datetime.datetime.today().strftime('%d')}
            val={'Year':self.date_indoc.strftime('%Y'),'MONTH':self.date_indoc.strftime('%m'),'DAY':self.date_indoc.strftime('%d')}
            if task not in ('STOCKLOCATIONS','SKUS'):
                val['profile_id'] = self.profile_id
                if task in ('TRANSACTIONS'):
                    val['date_start'] = self.date_start
                    val['date_end'] = self.date_end
            data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
            if task in ('SKUS','MTSSKUS'):
                for stroka in data:
                     index=2 if task in ('MTSSKUS') else 1
                     #stroka[index]=clear_string(str(stroka[index]),'CP1251')
                     if task in ('SKUS'):
                         index=38
                         stroka[index]=self.clear_string(str(stroka[index]),'CP1251')
            self.CSV_File.create_csv(data=data, filename=f'{self.path}{task}_{file_date}_{cur_time}', delimeter='|', ext='.csv',decimal_separator='.', decimal_places=2, encoding='UTF8')    
                                                 #
#
        fl=self.list_file_in_path(self.path,'*')
        for fname in fl:
            FTP_work(self.conf).upload_FTP(fname, extpath=str(self.read_ini(self.conf, 'FTP_PATH',self.path_ini)), isbynary=True,rename=False)
#            shutil(fname,f'c:\Standart-N\PharmMS\{fname}')
#
#
    def get_Date(self):
        date_start =self.read_ini(self.conf, 'DATE_START',self.path_ini)
        if date_start:
            self.logger.info(f'Выбранна дата из настроек-{date_start}')
            self.date_start = datetime.datetime.strptime(str(date_start), "%d.%m.%Y").strftime("%d.%m.%Y")
            self.date_end = datetime.datetime.today() - datetime.timedelta(days=1)
        # datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_END'),"%d.%m.%Y")#
        else:
            self.logger.info('Выбрана текущая выгрузка')
            self.date_start = datetime.date.today().strftime("%d.%m.%Y")
 
#- datetime.timedelta(days=1)).strftime("%d.%m.%Y")
            self.date_end = datetime.datetime.today().strftime("%d.%m.%Y")






