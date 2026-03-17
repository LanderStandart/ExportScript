#  Autor by Lander (c) 2020. Created for Standart-N LLT
import sys
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from CSV import CSV_File

class Otadoya(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.CSV_File=CSV_File()
        
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        self.existPath(self.path)

        
        self.logger.info('Формируем - ' + self.file_name)


    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        val = {'profile': self.profile_id}
        self.data = self.DB.get_from_base(__name__, 'warebase', val)
        self.file_name = self.path + self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)+str(self.profile_id)
        CSV_File.create_csv(self.file_name, self.data,  delimeter='|', encoding='utf-8')
       
        FTP_work(self.conf).upload_FTP(self.file_name + '.csv')








