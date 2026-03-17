
#  Autor by Lander (c) 2021. Created for Standart-N LLT
import re
import sys
from engines import FTP_work,Archiv,Db,create_dbf,os,existPath,read_ini,list_file_in_path,my_log,clear_export_path
import json
import time,datetime
logger = my_log.get_logger(__name__)
class Ekmi(Db):
    def __init__(self,profile_id=None):
        super().__init__(module=__name__)
        self.profile_id = profile_id
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        existPath(self.path)
        clear_export_path(self.path)
        #список файлов фыгрузки
        self.expfile = read_ini(self.conf, 'FILE_LIST',self.path_ini).split(',')


    def getFilename(self, filename):#формируем имя файла
        self.filename= filename
        return self.path +self.filename

    def get_File(self,path,file):
        try:
            with open(path+file)as file:
                p = file.read()
                # p = p.split('\n')
        except FileNotFoundError:
            logger.error('Файл:' + i + '- недоступен для загрузки')
            exit()
        return p

    def get_Data(self):
        #Если сеть запросы другие
        task = 'tovar'
        suffix = '_g' if self.profile_id else ''
        head = self.get_File(f'./modules/{self.path_ini}/head/',task).split('\n')
        val = {'profile':'1'}
        data = self.DB.get_from_base(__name__, task,val, profile=suffix)
        create_dbf(f'{self.path}tbl1.dbf', head, data)

        fl = list_file_in_path(self.path, '*')

        for fname in fl:
            FTP_work(self.conf).upload_FTP(fname, extpath=str(read_ini(self.conf, 'FTP_PATH', self.path_ini)),
                                           isbynary=True, rename=False)

#         fl=list_file_in_path(self.path,'*')
# #        print(fl)
#         extpath=f'./{self.dep_code[self.profile_id]}/'
#         #FTP_work(self.conf).upload_FTP(file_name + '.csv', extpath=str(read_ini(self.conf, 'FTP_PATH')), isbynary=True,rename=False)
#         for fname in fl:
#             FTP_work(self.conf).upload_FTP(fname, extpath=extpath, isbynary=True,rename=False)












