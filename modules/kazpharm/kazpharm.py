#  Autor by Lander (c) 2020. Created for Standart-N LLT
import datetime
import json
import sys
import requests
import re
import os
sys.path.insert(0, "./engine")
from firebirdsql import Db
from system import System
from ftp import FTP_work



class Kazpharm(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)
        self.DB = Db()

        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.existPath(self.path)
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')

    def send_request(self, type, data=None, header=None, auth=None, url=None):
        # header = headers = {'Content-type': 'application/json', 'X-Auth-Token': self.token}
        header = {'Content-type': 'application/json'}
        res = requests.request(type, url=url, data=data, headers=header)
        self.logger.info(f'Ответ сервера - {res.status_code}')
        return res.text

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id

           # self.profile_lst = self.profile_id.split(',')
           # for i in self.profile_lst:

        for task in self.expfile:
            self.logger.info(task)
            #task = 'category'
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {"profile_id": self.profile_id}
            lst = []
            data = self.DB.get_from_base(__name__, task, val)
            reg = re.compile(r".\d+={\d+}")
            for stroka in data:
                #stroka[7] = reg.sub('', stroka[7]) if stroka[7] is not None else stroka[7]
                stores_dict = zip(self.keys, stroka)
                lst.append(dict(stores_dict))

            filename = (f"{self.path}{task}.json")
            # data = json.dumps(result, ensure_ascii=False, indent=4).encode('utf8')
            with open(filename, "w") as write_file:
                json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)
            FTP_work(self.conf).upload_FTP('./' + f'{filename}', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)),isbynary=True)




















