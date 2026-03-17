#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import sys

import requests
import datetime
from requests.auth import HTTPBasicAuth
from calendar import monthrange
from tqdm import tqdm

sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db


class Hyperion(Db):
    def __init__(self, profile_id=None):
        self.DB = Db()
        self.path_ini = __name__
        super().__init__(module=__name__)

        self.conf = self.path_ini.upper()
        self.url_file_id = self.read_ini(self.conf, 'URL_FILE_ID', self.conf)
        self.url_get_file_id = self.read_ini(self.conf, 'URL_GET_FILE_ID', self.conf)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)

        self.DB.cheak_db(self.read_ini(self.conf, 'TABLE', self.path_ini), 'TABLE')
        self.DB.cheak_db(self.read_ini(self.conf, 'PROCEDURE', self.path_ini), 'PROCEDURE')
        self.DB.cheak_db(self.read_ini(self.conf, 'TRIGGER', self.path_ini), 'TRIGGER')


        self.group_id = self.read_ini(self.conf, 'group_id', self.path_ini)

    def get_Data(self, date_start=None, type_no=None, profile_id=None):
        self.profile_id = profile_id
        self.base = self.DB.get_from_base(self.path_ini, 'getbase', {"profile_id": self.profile_id})[0][
            0] if self.profile_id else 1
        self.logger.info(self.base)
        self.Logins = json.loads(self.read_ini(self.conf, 'LOGIN', self.conf).replace("'", '"'))[
            str(self.base)] if self.base else self.read_ini(self.conf, 'LOGIN', self.conf)
        #    self.password = json.loads(self.read_ini(self.conf, 'PASS', self.conf).replace("'", '"'))[str(self.base)] if self.base  else self.read_ini(self.conf, 'PASS', self.conf)
        self.token = self.Logins
        self.logger.info(f'{date_start}_-{self.Logins}__ {self.base}_{self.profile_id}')
        #  exit
        if not date_start:
            self.check_date()
        # and int(datetime.datetime.now().strftime('%H')) != 23 and int(datetime.datetime.now().strftime('%M')) < 50:
        #       self.get_Decada()

        # return

        self.date_start = self.getDate() if not date_start else date_start

        print(self.date_start + '   ' + datetime.datetime.now().strftime('%H'))
        self.fileID = '10'
        self.logger.info(f'FileID-{self.fileID}')
        if self.fileID != 0:
            if self.profile_id:
                val = {'date_start': self.date_start, 'date_end': self.date_start, 'profile_id': self.profile_id,
                       'base_agent': self.base, 'group_id': self.group_id}
                self.data = self.DB.get_from_base(__name__, 'move', val)
            else:
                val = {'date_start': self.date_start, 'date_end': self.date_start}
                self.data = self.DB.get_from_base(__name__, 'move_alone', val)
            self.logger.info('getPacket')
            self.getPacket()
        # date_start = datetime.date.today()-datetime.timedelta(days=11)

        # if not date_start:
        #     self.check_date()
        #        self.get_Decada()
        return

    def send_request(self, type, data=None, header=None, auth=None, url=None):
        header = headers = {'Content-type': 'application/json', 'X-Auth-Token': self.token}
        res = requests.request(type, url=url, data=data, headers=header)
        #        self.logger.info(f'{self.url_file_id}-{res.status_code}- {res.reason}-\n{res.text}')
        return res.text

    def getPacket(self):
        packet = []
        i = 1
        j = 0
        pbar = tqdm(total=len(self.data))
        for pack in self.data:

            one_str = {'typeid': pack[0],
                       'DateId': pack[1],
                       'TimeId': str(pack[18]).replace(':', ''),
                       'ExternalGoodId': pack[2],
                       'ProducerName': pack[3],
                       'GoodName': pack[4],
                       'Quantity': str(pack[5]),
                       'WholesalePriceKzt': str(pack[6]),
                       'PriceKzt': str(pack[7]),
                       'Pharm': pack[8],
                       'PharmBin': pack[9],
                       'Barcode': pack[20],
                       'Pharmaddress': pack[10],
                       'Index': pack[11],
                       'LocalityName': '',
                       'PharmX': '',
                       'PharmY': '',
                       'DistribName': pack[12],
                       'DistribBin': pack[13],
                       'DistribAdress': pack[14],
                       'ProviderSaleId': pack[15],
                       'FileId': self.fileID,
                       'QuantityBalance': str(pack[17]), }
            #       print(one_str)
            self.check_null(pack)
            packet.append(one_str)
            pbar.update(1)
            i += 1
            if i == 100:
                i = 0
                self.send_packet(packet, j)
                packet = []
            j += 1
        self.send_packet(packet, j)
        #        pbar.write(j)
        return j

    def send_packet(self, packet, count, last=None, suf=''):
        data = json.dumps(packet, ensure_ascii=False).encode('utf8')

        headers = {'Content-type': 'application/json', 'X-Auth-Token': self.token}

        #       print(self.path+str(count)+'.json')
        # self.logger.info(self.path+str(self.fileID)+'_'+str(count)+'.json')
        self.put_file(self.path + str(datetime.date.today().strftime('%d')) + '_' + suf + str(count) + '.json', data)

        self.send_request(data=data, type='POST', header=headers, url=self.url_load)

    def put_packet(self, count):
        self.send_request(type='PUT', auth=self.auth, url=self.url_file_id + f'/{self.fileID}_{count}')

    def getDate(self):
        if not self.read_ini(self.conf, 'DATE_START', self.conf):
            self.date_start = datetime.datetime.now() if int(
                datetime.datetime.now().strftime('%H')) > 5 else datetime.date.today() - datetime.timedelta(days=1)
            self.date_start = self.date_start.strftime('%d.%m.%Y')
        else:
            self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)
        return self.date_start

    def check_null(self, packet):
        # TypeId, GoodName, Pharm, Quantity, FileId, ProviderSaleId
        if not packet[0] or not packet[4] or not packet[8] or not packet[5] or not packet[15]:
            self.logger.error(
                f'Пустые значения -TypeId {packet[0]} GoodName {packet[4]} Pharm {packet[8]} Quantity {packet[5]} ProviderSaleId {packet[15]}')

    def check_date(self):
        # return
        self.logger.info(f'CHECK')
        noPeriod = None
        chk_date = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_CHECK', self.conf), '%d.%m.%Y').strftime(
            '%Y%m%d')
        url = self.url_load
        res = self.send_request(url=url, type='GET')
        res = json.loads(res.replace("'", '"'))
        self.logger.info(res)
        print(res['noPeriods'])
        if res['noPeriods']:
            txtP = str(res['noPeriods'][:6])
            self.logger.info(f'CHECK_Period - {txtP}')
            txtP = str(res['noDates'])
            self.logger.info(f'CHECK_Date - {txtP}')
            noPeriod = res['noPeriods'][:6]
        if noPeriod:
            year1 = datetime.datetime.strptime(str(noPeriod), '%Y%m').strftime('%Y')
            month = datetime.datetime.strptime(str(noPeriod), '%Y%m').strftime('%m')
            self.logger.info(f'{year1}__{month}')
            self.get_Decada(year1, month, '1')

        noDate = res['noDates']
        for date in noDate:
            c_date = datetime.datetime.strptime(str(date), '%Y%m%d').strftime('%d.%m.%Y')
            date_now = datetime.datetime.now().strftime('%d.%m.%Y')
            if date_now == c_date:
                return
            self.get_Data(date_start=c_date, type_no='noDates')

        return

    def getPacket_decada(self, date_go):

        packet = []
        i = 1
        j = 0
        for pack in self.data:
            one_str = {'typeid': pack[0],
                       'Dateid': date_go,
                       'Tender': pack[1],
                       'GoodName': pack[2],
                       'ExternalGoodId': pack[9],
                       'producerName': pack[3],
                       'Pharm': pack[4],
                       'Pharmaddress': pack[5],
                       'barcode': str(pack[6]),
                       'quantity': pack[7],
                       'quantitybalance': pack[8],
                       'DistribName': pack[10],
                       'DistribBin': pack[11],
                       'FileId': '10'
                       }

            # self.check_null(pack)
            packet.append(one_str)

            i += 1
            if i == 100:
                i = 0
                self.send_packet(packet, j)
                packet = []
            j += 1

        self.send_packet(packet, j)
        print(j)
        return j

    def getPacket_decada_quant(self, date_go):

        packet1 = []
        i = 1
        j = 0
        for pack in self.data1:
            one_str = {'typeid': '1',
                       'Dateid': date_go,
                       'GoodName': pack[0],
                       'ExternalGoodId': pack[1],
                       'quantitybalance': pack[3],
                       'Pharm': pack[2],
                       'Pharmaddress': '',
                       'barcode': pack[4],
                       'producerName': pack[5],

                       'FileId': '10'
                       }

            # self.check_null(pack)
            packet1.append(one_str)
            #     print(one_str)

            i += 1
            if i == 100:
                i = 0
                self.send_packet(packet1, j, suf='quant')
                packet1 = []
            j += 1

        self.send_packet(packet1, j, suf='quant')
        print(j)
        return j

    def get_Decada(self, yer=None, mnth=None, action=None):
        act = action
        today = datetime.date.today().strftime('%d')
        date_go = None
        if not mnth:
            month = self.read_ini(self.conf, 'MONTH', self.conf) if self.read_ini(self.conf, 'MONTH', self.conf) else str(
                int(datetime.date.today().strftime('%m')) - 1) if int(
                datetime.date.today().strftime('%m')) != 1 else '12'
            year = self.read_ini(self.conf, 'YEAR', self.conf) if self.read_ini(self.conf, 'YEAR', self.conf) else str(
                int(datetime.date.today().strftime('%Y'))) if int(month) != 1 else str(
                int(datetime.date.today().strftime('%Y')) - 1)
        else:
            year = yer
            month = mnth
        last_day = str(monthrange(int(year), int(month))[1])
        month = month if len(month) > 1 else '0' + month
        date_start = f'01.{month}.{year}'
        #        if today=='3' or self.read_ini(self.conf,'DECADA',self.conf)=='5' or act:
        if act:
            # month
            self.logger.info(f'month- {month}')
            date_go = year + month
            self.type = 'MonthSale'
            date_end = f'{last_day}.{month}.{year}'

        self.logger.info(f'{today} - Decada {date_go}')

        if str(date_go) in 'None':
            return
        self.logger.info(f'{date_go}--{self.type}')
        #        self.fileID = self.getToken(date=date_go,type=self.type)

        val = {'date_start': date_start, 'date_end': date_end, 'profile_id': self.profile_id, 'base_agent': self.base,
               'group_id': self.group_id}
        self.data = self.DB.get_from_base(__name__, 'decada', val)
        self.getPacket_decada(date_go)
        year = year if int(month) + 1 < 13 else str(int(year) + 1)
        month_dec = int(month) + 1 if int(month) + 1 < 13 else 1
        val = {'date_start': f'01.{month_dec}.{year}', 'profile_id': self.profile_id}
        self.logger.info(f'остатки 01.{month_dec}.{year}')
        self.data1 = self.DB.get_from_base(__name__, 'decadaquant', val)
        self.getPacket_decada_quant(date_go)
        return


