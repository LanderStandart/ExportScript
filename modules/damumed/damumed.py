#  Autor by Lander (c) 2020. Created for Standart-N LLT
import sys,os
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML


class Damumed(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        self.existPath(self.path)
        
        self.file_name =self.path+ self.read_ini(self.conf, 'ID_CLIENT',self.path_ini)
        self.logger.info('Формируем - '+self.file_name)
        


    def get_Data(self, profile_id=None):
        xml_creator=XML()
        self.profile_id = profile_id
        if self.profile_id is None:
            self.logger.info('Алгоритм работает только для сетей !!!')
            exit()
        val = {'profile_id': self.profile_id}
        # pharmname = self.DB.get_from_base(__name__, 'pharmname', val)
        # pharm = pharmname[0][0]
        ignore_profile = self.read_ini(self.conf, 'PROFILES_OFF',self.path_ini)
        lst = self.profile_id.split(",")
        for id in lst:               
                  gl_root=xml_creator.add_root(self,root='drugs' )
                  SQL_DAMUMED =self.get_File('./modules/damumed/sql/','SQL_DAMUMED')
                  SQL = SQL_DAMUMED.format(profile_id=id)
                  result = self.DB.get_sql(SQL)
                  for s in result:
                      attrib={"storeName":s[0],"drugName":str(s[1]),"manufacturer":str(s[2]),"country":str(s[3]),"dosage":s[4],"packaging":s[5],
                                "registrationNumber":s[6],"balance":str(s[7]),"price":str(s[8]) }
                      if not s[1]:
                          self.logger.error(f'Пустое наименование {s[6]}')
                      xml_creator.add_element(self,'drug',gl_root,attrib=attrib)
                  xml_creator.save_file(root=gl_root,filename=self.file_name + str(id) +".xml")
                  Archiv(self.file_name+id, 'xml').zip_File()
            #    FTP_work(self.conf).upload_FTP(self.file_name+self.profile_id + '.zip',isbynary=True)
        
        lst_file = self.list_file_in_path(self.path, 'xml')
        for file in lst_file:
             os.remove(file)
        fl = [f for f in self.list_file_in_path(self.path, 'zip') if os.path.exists(f)] 
        for fname in fl:
             FTP_work(self.conf).upload_FTP(fname,  isbynary=True,rename=False)




