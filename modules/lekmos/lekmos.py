#  Autor by Lander (c) 2021. Created for Standart-N LLT
import sys
import glob,datetime,os
sys.path.insert(0, "./engine")
from system import System
from CSV import CSV_File
from ftp import FTP_work
from firebirdsql import Db





class Lekmos(Db,System):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)
        self.logger.info(f'Init...{__name__}')
        self.DB = Db()
        self.CSV=CSV_File()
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

        self.head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')

        val = {'profile_id': self.profile_id}
        data = self.DB.get_from_base(__name__, task, val, profile=suffix) if self.profile_id else self.DB.get_from_base(__name__, task,  profile=suffix)
        filename = f'{self.path }{self.client}'#f'{self.path}{self.client}_{self.profile_id}_{self.date_end.strftime("%d%m%Y")}_move'if self.profile_id else f'{self.path}{self.client}'
        self.logger.info(filename)
        self.CSV.create_csv(data=data, filename=filename)
        FTP_work(self.conf).upload_FTP(file_name=filename + '.csv', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True)
       # FTP_work(self.conf).upload_FTP(self.filename + '.csv', isbynary=False)
        filename = f'{self.path }wares_{self.client}'
        wares=self.chk_file(filename+'.csv')
        if wares:
            task = f'wares{suffix}'

            self.head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')

            val = {'profile_id': self.profile_id}
            data = self.DB.get_from_base(__name__, task, val, profile=suffix) if self.profile_id else self.DB.get_from_base(
                __name__, task, profile=suffix)
             # f'{self.path}{self.client}_{self.profile_id}_{self.date_end.strftime("%d%m%Y")}_move'if self.profile_id else f'{self.path}{self.client}'

            self.CSV.create_csv(data=data, filename=filename)
           # FTP_work(self.conf).upload_FTP(filename + '.csv', isbynary=False)
        else:
            self.logger.info(f'Номенклатура не требует обновления')

    def chk_file(self, Login):
        self.logger.info(f'Проверяем свежесть - {self.path}{Login}')
        path = f'{self.path}{Login}'

        try:
            # list_of_files = glob.glob(path)  # * means all if need specific format then *.csv
            # latest_file = max(list_of_files, key=os.path.getctime)
            file_time = datetime.date.fromtimestamp(os.path.getmtime(Login))
            period=(file_time-datetime.date.today()).days
            self.logger.info(period)


            res = 1 if -period>2 else 0
            #(datetime.datetime.now() - datetime.timedelta(days=0))
            return res
        except:
            self.logger.info('Не удача - file_time')
            return 1



