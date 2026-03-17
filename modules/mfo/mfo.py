#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob
from engines import Db, existPath, read_ini, my_log, sys, time, XML,Archiv,FTP_work,get_File
from datetime import datetime
from calendar import monthrange
sys.path.insert(0, "./engine")
from CSV import CSV_File


logger = my_log.get_logger(__name__)


class Mfo(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        logger.info('Init...')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = read_ini(self.conf, 'PATH_EXPORT', self.conf)
        existPath(self.path)
        self.profile_id = profile_id
        self.date_start = read_ini(self.conf, 'DATE_START', self.conf)
        self.date_end = datetime.today()
        self.date_warebase = datetime.today()
        # self.Logins = json.loads(read_ini(self.conf, 'LOGIN', self.conf).replace("'", '"'))
        logger.info('Finish Init...')


    def get_Data(self):
        exit('I can do')
        self.get_Date()
        #остатки
        suffix = '_g' if self.profile_id else exit('Работаем только с сетями')
        task = f'warebase{suffix}'

        head = get_File(f'./modules/{__name__}/head/', task).split('\n')

        val ={'profile_id': self.profile_id,'date_history': self.date_warebase.strftime("%d.%m.%Y"),
              'date_end': self.date_end.strftime("%d.%m.%Y"),'pharm': read_ini(self.conf, 'PHARM', self.conf)}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix)
        CSV_File(f'{self.path}{self.date_end.strftime("%d%m%Y")}BaseMfo', data, head, delimeter=';').create_csv()

        #Закупки
        task = f'buys{suffix}'

        head = get_File(f'./modules/{__name__}/head/', task).split('\n')

        val = {'profile_id': self.profile_id, 'date_start': self.date_start.strftime("%d.%m.%Y"),
               'date_end': self.date_end.strftime("%d.%m.%Y"),
               'pharm': read_ini(self.conf, 'PHARM', self.conf)}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix)
        CSV_File(f'{self.path}{self.date_end.strftime("%d%m%Y")}buys-mfo', data, head, delimeter=';').create_csv()

        # Продажи
        task = f'sales{suffix}'

        head = get_File(f'./modules/{__name__}/head/', task).split('\n')

        val = {'profile_id': self.profile_id, 'date_start': self.date_start.strftime("%d.%m.%Y"),
               'date_end': self.date_end.strftime("%d.%m.%Y"),
               'pharm': read_ini(self.conf, 'PHARM', self.conf)}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix)
        CSV_File(f'{self.path}{self.date_end.strftime("%d%m%Y")}sales-mfo', data, head, delimeter=';').create_csv()




    def get_Date(self):
        # Получаем дату предыдущий месяц или первая половина текущего
        month = read_ini(self.conf, 'MONTH', self.conf) if read_ini(self.conf, 'MONTH', self.conf) else datetime.today().month-1
        year = read_ini(self.conf, 'YEAR', self.conf) if read_ini(self.conf, 'YEAR',self.conf) else datetime.today().year
        last_day = str(monthrange(int(year), int(month))[1])
        if (read_ini(self.conf, 'HALFMONTH', self.conf)) or (datetime.today().date().strftime('%d')=='15'):
            month = datetime.today().month
            last_day = 15
        self.date_start = datetime.strptime(f'01.{month}.{year}', '%d.%m.%Y')
        self.date_end = datetime.strptime(f'{last_day}.{month}.{year}', '%d.%m.%Y')
        self.date_warebase = datetime.strptime(f'01.{month-2}.{year}', '%d.%m.%Y') # date_history



        # FTP_work(self.conf).upload_FTP('./' + f'{self.file_name}.zip',isbynary=True)



