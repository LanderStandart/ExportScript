#  Autor by Lander (c) 2020. Created for Standart-N LLT
import json

from engines import Db,  FTP_work, existPath, read_ini, my_log, sys,os,get_File
import re
sys.path.insert(0, "./engine")
from CSV import CSV_File

logger = my_log.get_logger(__name__)
class Proactive_Site(Db):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.DB = Db()
        self.profile_id = profile_id
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = read_ini(self.conf, 'PATH_EXPORT',self.path_ini)
        existPath(self.path)
        self.dict_data = {}

        self.file_name = self.path + read_ini(self.conf, 'ID_CLIENT',self.path_ini)
        logger.info('Формируем - ' + self.file_name)


    def get_Data(self):
        self.keys = get_File(f'./modules/{__name__}/head/', 'warebase').split('\n')
        self.data = self.DB.get_from_base(__name__, 'warebase')

        l = set(os.listdir(read_ini(self.conf, 'PATH_IMAGES', self.path_ini)))
        local_files = set(filter(lambda x: 'NAME' in x, l))


        i=0
        list_data =[]
       # print(list(local_files))
        while i < len(self.data):
            for j in self.data[i]:
                stroka = j.split(':')
                self.dict_data[stroka[0]]=stroka[1]

            self.dict_data['category'] = re.sub('\d+=|{(.*?)}|\r|\n', '', self.dict_data['category'])
            file_loc = (list(set(filter(lambda x: self.dict_data['url_pic'] in x, local_files))))
            if file_loc:
                url_file=''
                for fl_name in file_loc:
                    url_file = url_file +f'{read_ini(self.conf, "URL_PIC", self.path_ini)}{fl_name};'
                self.dict_data['url_pic']=url_file
            else:
                self.dict_data['url_pic'] = ''


            list_data.append(self.dict_data)
            self.dict_data={}
            i=i+1

        with open(f'{self.file_name}.json', "w") as final:
            json.dump(list_data, final,ensure_ascii=False,indent=4)
        #     self.data[i][5] = re.sub('\d+=|{(.*?)}','',self.data[i][5])
        #       # [-\d{1,5}={\d{1,8}\|\d{1,8}}\n\r]
        #     logger.info(self.data[i][5])
        #     logger.info('-------------')
        #     file_loc = (list(set(filter(lambda x:self.data[i][6] in x,local_files))))
        #   #  print(self.data[i][6])
        #   #  print(file_loc)
        #     #self.data[i][6] = f'{read_ini(self.conf, "URL_PIC", self.path_ini)}NAME{self.data[i][6]}~.jpg'
        #     if file_loc:
        #         z=0
        #         for fl_name in file_loc:
        #
        #             self.data[i][6+z] = f'{read_ini(self.conf, "URL_PIC", self.path_ini)}{fl_name}'
        #             z=z+1
        #             if z>3:
        #                 break
        #           #  print(self.data[i][6+z])
        #     else: self.data[i][6]=''
        #     i=i+1
        #
        #logger.info(self.file_name)
        # CSV_File(self.file_name, self.data,  delimeter=';', encoding='utf-8').create_csv()
        FTP_work(self.conf).upload_FTP(self.file_name + '.csv',isbynary=True,extpath=str(read_ini(self.conf, 'FTP_PATH', self.path_ini)))

        FTP_work(self.conf).sinhro(str(read_ini(self.conf, 'FTP_PATH_IMG', self.path_ini)),str(read_ini(self.conf, 'PATH_IMAGES', self.path_ini)))








