#  Autor by Lander (c) 2020. Created for Standart-N LLT
import sys
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from CSV import CSV_File



class Kz103(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.conf = 'KZ103'
        self.CSV = CSV_File()
        self.path_ini=__name__
        self.path = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        self.existPath(self.path)
        self.head = [self.read_ini(self.conf, 'HEAD',self.path_ini)]
        self.file_name = self.path #+ self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id

        if self.profile_id:
            self.SQL = "SELECT  sname, cast(quant as numeric(9,2)), price FROM warebase_g w where quant>0"
            self.profile_name = self.DB.get_sql("SELECT caption FROM G$PROFILES where id="+str(self.profile_id))[0][0]
            self.DB.get_sql("SELECT DESCRIPTION FROM G$PROFILES where id=" + str(self.profile_id))[0][0]
            self.where = " and w.g$profile_id=" + str(self.profile_id)
            val={'profile_id':self.profile_id}
            self.data =self.DB.get_from_base(__name__,'warebase',val) 
            
            

        else:
            self.SQL = "SELECT  sname, cast(quant as numeric(9,2)), price FROM warebase w "
            self.profile_name = self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)
            self.where = None

        pharm=self.DB.get_sql("SELECT DESCRIPTION FROM G$PROFILES where id=" + str(self.profile_id))[0][0]
        self.where = " and w.g$profile_id=" + str(self.profile_id)
        self.file_name = self.path+pharm#'_'+str(self.profile_id)
        

 #       self.file_name = self.path + self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)+'_'+str(self.profile_id)
        head = self.get_File(f'./modules/{__name__}/head/', 'warebase').split('\n')
        # Проверяем есть ли данные перед созданием CSV
        if not self.data or len(self.data) == 0:
            self.logger.warning(f'Нет данных для профиля {self.profile_id}, CSV файл не создается')
            return True  # или False в зависимости от логики
        else:
            self.CSV.create_csv(filename=self.file_name, data=self.data, header=head, profile_code=self.profile_name,delimeter=';', encoding='utf-8', decimal_separator='.')
            FTP_work(self.conf).upload_FTP(self.file_name + '.csv')














