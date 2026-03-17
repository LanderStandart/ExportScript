#  Autor by Lander (c) 2020. Created for Standart-N LLT
import datetime
import json
from firebirdsql import Db
from system import System
import requests
import re
import os


class Kazpharm_Site(System):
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
        try:
            self.profile_lst = self.profile_id.split(',')
            for i in self.profile_lst:
                self.logger.info(i)
                task = 'warebase'
                self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
                val = {"profile_id": i}
                lst = []
                data = self.DB.get_from_base(__name__, task, val)
                reg = re.compile(r".\d+={\d+}")
                i = 1
                for stroka in data:
                    stroka[7] = reg.sub('', stroka[7]) if stroka[7] is not None else stroka[7]
                    stores_dict = zip(self.keys, stroka)
                    lst.append(dict(stores_dict))
                    i += 1
                    if i == 100:
                        result = {"list": lst}
                        data = json.dumps(result, ensure_ascii=False, indent=4).encode('utf8')
                        self.res = self.send_request(data=data, type='POST', url=self.url_load)
                        # self.logger.info(self.res)
                        result.clear()
                        lst.clear()
                        i = 0
                if i > 1:
                    result = {"list": lst}
                    data = json.dumps(result, ensure_ascii=False, indent=4).encode('utf8')
                    self.res = self.send_request(data=data, type='POST', url=self.url_load)



        except:

            return 0
        else:
            return 1
















