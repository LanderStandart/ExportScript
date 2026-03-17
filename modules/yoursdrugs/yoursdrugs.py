#  Autor by Lander (c) 2020. Created for Standart-N LLT
from engines import Db,  FTP_work, existPath, read_ini, my_log, sys
import re
sys.path.insert(0, "./engine")
from CSV import CSV_File

logger = my_log.get_logger(__name__)
class Yoursdrugs(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.DB = Db()
        self.profile_id = profile_id
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        existPath(self.path)




    def get_Data(self):
        if self.profile_id:
            val = {'profile_id': self.profile_id}
            pharmname = self.DB.get_from_base(__name__, 'pharmname', val)
            pharm = pharmname[0][0]
            self.file_name = f'{self.path}{pharm}'
            logger.info('Формируем - ' + self.file_name)
        val={'profile_id':self.profile_id}
        self.data = self.DB.get_from_base(__name__, 'warebase',val)
        # i=0
        # while i < len(self.data):
        #     print(self.data[i][0])
        #     self.data[i][0] = re.sub('[-\d{1,5}={\d{1,8}\|\d{1,8}}\n\r]','',self.data[i][0])
        #
        #     i=i+1

        logger.info(self.file_name)
        CSV_File(self.file_name, self.data,  delimeter=';', encoding='utf-8').create_csv()
        FTP_work(self.conf).upload_FTP(self.file_name + '.csv',isbynary=False)








