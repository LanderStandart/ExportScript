
#  Autor by Lander (c) 2021. Created for Standart-N LLT
import re
import sys
from engines import FTP_work,Archiv,Db,create_dbf,os,existPath,read_ini,list_file_in_path,my_log,clear_export_path
import json
import time,datetime
logger = my_log.get_logger(__name__)
class Topcontrol(Db):
    def __init__(self,profile_id=None):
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
        suffix = '_g' if self.profile_id else ''

        for i in self.expfile:
            # logger.info(i)
            self.get_date()
            # self.date_start = datetime.datetime.strptime(read_ini(self.conf, 'DATE_START', self.path_ini), "%d.%m.%Y")
            # self.date_end =  datetime.datetime.strptime(read_ini(self.conf, 'DATE_END', self.path_ini),"%d.%m.%Y")

            head = self.get_File(f'./modules/{self.path_ini}/head/',i.lower()).split('\n')
            val = {'date_start': self.date_start.strftime('%d.%m.%Y'),  'date_end':self.date_end.strftime('%d.%m.%Y')} if not self.profile_id else {'FROM_DATE':date_start,
                                         'date_start':self.date_start.strftime('%d.%m.%Y'),
                                         'profile_id':self.profile_id,
                                         'date_end':datetime.date.today().strftime('%d.%m.%Y')}
            data =[]
            if i.lower()=='dost':
                data_s = self.date_start
                data_e = self.date_end
                while data_s<data_e:
                    logger.info(data_s)
                    val = {'date_start': data_s.strftime('%d.%m.%Y'),
                           'date_end': data_s.strftime('%d.%m.%Y')}
                    data1 = self.DB.get_from_base(__name__, i.lower(), val, profile=suffix)
                    data.extend(data1)
                    data_s = data_s + datetime.timedelta(days=1)
            else:
                data = self.DB.get_from_base(__name__, i.lower(), val, profile=suffix)

            if i.lower()=='tovar':
                reg=re.compile(r".\d+={\d+[|]\d+}")
                for stroka in data:
                    stroka[13]=reg.sub('',stroka[13])
                    stroka[14] = stroka[13]
                    stroka[15] = stroka[13]
                    stroka[16] = stroka[13]
                    stroka[17] = stroka[13]
                    stroka[18] = stroka[13]
                    stroka[19] = stroka[13]
                    stroka[20] = stroka[13]
            create_dbf(f'{self.path}{i.lower()}.dbf', head, data)
    def get_date(self):
        if read_ini(self.conf, 'DATE_START', self.path_ini):
            self.date_start = datetime.datetime.strptime(read_ini(self.conf, 'DATE_START', self.path_ini), "%d.%m.%Y")
            self.date_end = datetime.datetime.strptime(read_ini(self.conf, 'DATE_END', self.path_ini), "%d.%m.%Y")
        else:
            self.date_start =datetime.date.today()-datetime.timedelta(days=31)
            self.date_end =datetime.date.today()-datetime.timedelta(days=1)


#             val={'date_start':date_s.strftime('%d.%m.%Y'),
#                  'date_end':datetime.date.today().strftime('%d.%m.%Y')} if not self.profile_id \
#                 else {'FROM_DATE':date_start,
#                       'date_start':date_s.strftime('%d.%m.%Y'),
#                       'profile_id':self.profile_id,
#                       'date_end':datetime.date.today().strftime('%d.%m.%Y')}
#             if i.lower() == 'stocks':
#                 date_wares = date_s
#                 stocks = []
#                 while date_wares<datetime.datetime.today():
#                     val={'date_wared':date_s.strftime('01.%m.%Y'),'date_ware':date_wares.strftime('%d.%m.%Y'),'profile_id':self.profile_id}
#                     data = self.DB.get_from_base(__name__, i.lower(), val, profile=suffix)
#                     stocks.extend(data)
#                     logger.info(date_wares.strftime('%d.%m.%Y'))
#                     date_wares = date_wares + datetime.timedelta(days=1)
#
#                 CSV_File(self.getFilename(i), stocks, head, delimeter=';', encoding='utf-8').create_csv()
#
#             if i.lower() not in 'stocks':
#                 data=self.DB.get_from_base(__name__,i.lower(),val,profile=suffix)
#                 CSV_File(self.getFilename(i),data, head,delimeter=';',encoding='utf-8').create_csv()
#
#         fl=list_file_in_path(self.path,'*')
# #        print(fl)
#         extpath=f'./{self.dep_code[self.profile_id]}/'
#         #FTP_work(self.conf).upload_FTP(file_name + '.csv', extpath=str(read_ini(self.conf, 'FTP_PATH')), isbynary=True,rename=False)
#         for fname in fl:
#             FTP_work(self.conf).upload_FTP(fname, extpath=extpath, isbynary=True,rename=False)












