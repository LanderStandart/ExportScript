#  Autor by Lander (c) 2020. Created for Standart-N LLT
import datetime
import json
import re
import os,sys

sys.path.insert(0, "./engine")
from firebirdsql import Db
from system import System
from ftp import FTP_work


class Apteka_Mos(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)
        self.DB = Db()

        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.FTP = FTP_work(self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.org_id = self.read_ini(self.conf, 'ORG_ID', self.path_ini)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.existPath(self.path)
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')


    def get_Data(self, profile_id=None):
        try:
            task = 'assort'
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {"org_id": self.org_id}
            lst = []
            data = self.DB.get_from_base(__name__, task, val)
            reg = re.compile(r".\d+={\d+}")
            i = 1
            for stroka in data:
                #stroka[7] = reg.sub('', stroka[7]) if stroka[7] is not None else stroka[7]
                stores_dict = zip(self.keys, stroka)
                lst.append(dict(stores_dict))


            filename = (f"{self.path}assort.json")
            #data = json.dumps(result, ensure_ascii=False, indent=4).encode('utf8')
            with open(filename, "w") as write_file:
                json.dump(lst, write_file,indent=4, ensure_ascii=False, default=float)

            self.FTP.upload_FTP(filename, isbynary=True, rename=False)



        except EnvironmentError as e :
            print(e)
            return 0
        else:
            return 1
















