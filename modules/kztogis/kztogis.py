#  Autor by Lander (c) 2020. Created for Standart-N LLT
sys.path.insert(0, "./engine")
import sys
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from CSV import CSV_File

class Kztogis(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.path_ini=__name__
        self.CSV_File=CSV_File()
        self.conf = 'KZTOGIS'
        self.existPath(self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini))
        self.head = self.read_ini(self.conf, 'HEAD',self.path_ini).split(';')
        self.file_name = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini) + self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)

    def get_Data(self,profile_id=None):
        self.profile_id = profile_id
        if self.profile_id:
            self.SQL = "SELECT  sname, cast(quant as numeric(9,2)), price FROM warebase_g w "
            self.profile_name = self.DB.get_sql("SELECT caption FROM G$PROFILES where id="+str(self.profile_id))[0][0]
            self.where = " where w.quant>0 and w.g$profile_id="+str(self.profile_id)
            self.file_name = self.file_name+'_'+str(self.profile_id)
        else:
            self.SQL = "SELECT  sname, cast(quant as numeric(9,2)), price FROM warebase w "
            self.profile_name = read_ini('BASE_CONF', 'CLIENT')
            self.where =None


        self.logger.info('Формируем: '+self.file_name)
        CSV_File.create_csv(self,self.file_name, self.DB.get_sql(self.SQL, self.where), self.head,self.profile_name)
        FTP_work(self.conf).upload_FTP(self.file_name + '.csv')