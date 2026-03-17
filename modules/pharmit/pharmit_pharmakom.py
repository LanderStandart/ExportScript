#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import sys
# from engine import Db, existPath, read_ini, my_log, put_file
import requests
import datetime
import time
from requests.auth import HTTPBasicAuth
from calendar import monthrange
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db


class Pharmit(Db):
    def __init__(self):
        super().__init__(module='__name__')        
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.url_file_id = self.read_ini(self.conf, 'URL_FILE_ID', self.conf)
        self.url_get_file_id = self.read_ini(self.conf, 'URL_GET_FILE_ID', self.conf)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)
        self.DB.cheak_db(self.read_ini(self.conf, 'TABLE', self.path_ini), 'TABLE')
        self.DB.cheak_db(self.read_ini(self.conf, 'PROCEDURE', self.path_ini), 'PROCEDURE')
        self.DB.cheak_db(self.read_ini(self.conf, 'TRIGGER', self.path_ini), 'TRIGGER')
        self.auth=HTTPBasicAuth(self.read_ini(self.conf, 'LOGIN', self.conf),self.read_ini(self.conf, 'PASS', self.conf))

    def get_Data(self,date_start=None, profile_id=None):
        self.profile_id = profile_id
        if not date_start and int(datetime.datetime.now().strftime('%H')) >22 and int(datetime.datetime.now().strftime('%M')) < 50:
            self.logger.info('check_date')
            self.check_date()
            self.get_Decada()
            return
        if not date_start:
            self.getDate()
            self.get_Decada()
        else:
            self.date_start=date_start


        self.logger.info(self.date_start + '   '+datetime.datetime.now().strftime('%H'))
        self.fileID = self.getToken(datetime.datetime.strptime(self.date_start, '%d.%m.%Y').strftime('%Y%m%d'))
        print(f'FileID-{self.fileID}')
        if self.fileID!=0:
            val = {'date_start': self.date_start, 'date_end': self.date_start, 'profile_id': self.profile_id}
            self.data = self.DB.get_from_base(__name__, 'move', val)
            self.put_packet(self.getPacket())
        # date_start = datetime.date.today()-datetime.timedelta(days=11)

        if not date_start:
            self.check_date()
        self.get_Decada()
        return

    def send_request(self, type,data=None,header=None,auth=None,url=None):
        header = {'Content-type': 'application/json'} if type=='POST' else None
        res = requests.request(type,url=url,data=data,headers=header,auth=auth)
        self.logger.info(f'{self.url_file_id}--{type}-{res.status_code}- {res.reason}-\n{res.text}')
        return res.text


    def getToken(self, date,type='DateSale'):
        headers = {'Content-type': 'application/json', 'Accept': 'application/json'}
        data = json.dumps({type: date})
        #self.logger.error(data)
        res=self.send_request(data=data,type='POST',header=headers,auth=self.auth,url=self.url_file_id)
        if "Данные за эту дату уже загружены!" in res:
            self.logger.error("Данные за эту дату уже загружены!")
            res=0
            
            #res=self.send_request(url=self.url_get_file_id+date,type='GET',auth=self.auth)
        return res

    def getPacket(self):
        packet = []
        i = 1
        j = 0
        for pack in self.data:

            one_str = {'typeid': pack[0],
                       'DateId': pack[1],
                       'TimeId':str(pack[18]).replace(':',''),
                       'ExternalGoodId': pack[2],
                       'ProducerName': pack[3],
                       'GoodName': pack[4],
                       'Quantity': str(pack[5]),
                       'WholesalePriceKzt': str(pack[6]),
                       'PriceKzt': str(pack[7]),
                       'Pharm': pack[8],
                       'PharmBin': pack[9],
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
            self.check_null(pack)
            packet.append(one_str)
            i += 1
            if i == 100:
                i = 0
                self.send_packet(packet,j)
                packet = []
            j += 1
        self.send_packet(packet,j)
        print(j)
        return j


    def send_packet(self, packet,count,last=None):
        data = json.dumps(packet, ensure_ascii=False).encode('utf8')
        headers = {'Content-type': 'application/json'}
        print(self.path+str(count)+'.json')
       # print(packet)
        self.put_file(self.path+str(self.fileID)+'_'+str(count)+'.json',data)

        self.send_request(data=data,type='POST',header=headers,auth=self.auth,url=self.url_load)

    def put_packet(self,count):
        self.send_request(type='PUT',auth=self.auth,url=f'{self.url_file_id}/{self.fileID}_{count}')
        self.logger.info(f'PUT packets {self.fileID}_{count}')

    def getDate(self):
        if not self.read_ini(self.conf,'DATE_START',self.conf):
            self.date_start = datetime.date.today()-datetime.timedelta(days=1)#datetime.datetime.now() if int(datetime.datetime.now().strftime('%H'))!=23 else datetime.date.today()-datetime.timedelta(days=1)
            self.date_start = self.date_start.strftime('%d.%m.%Y')
        else:
            self.date_start=self.read_ini(self.conf,'DATE_START',self.conf)
        return self.date_start

    def check_null(self,packet):
       # TypeId, GoodName, Pharm, Quantity, FileId, ProviderSaleId
        if not packet[0]  or not packet[4]  or not packet[8]  or not packet[5]  or not packet[15] :
            self.logger.error(f'Пустые значения -TypeId {packet[0]} GoodName {packet[4]} Pharm {packet[8]} Quantity {packet[5]} ProviderSaleId {packet[15]}')

    def check_date(self):
        #return
        chk_date=datetime.datetime.strptime(self.read_ini(self.conf,'DATE_CHECK',self.conf), '%d.%m.%Y').strftime('%Y%m%d')
        url=f'{self.url_load}?startDate={chk_date}'
        res = self.send_request(url=url, type='GET', auth=self.auth)
        res = json.loads(res.replace("'",'"'))
        noDate=res['noDates']
        for date in noDate:
            c_date=datetime.datetime.strptime(str(date),'%Y%m%d').strftime('%d.%m.%Y')
            self.get_Data(date_start=c_date)
            date_now = datetime.datetime.now().strftime('%d.%m.%Y')
            self.logger.info(date_now)
            if date_now == c_date:
                c_date = ''
                self.logger.info('за сегодня не выгружаем')
                return 
        return

    def getPacket_decada(self):
        
        packet = []
        i = 1
        j = 0
        for pack in self.data:

            one_str = {'typeid': pack[0],
                       'Tender': pack[1],
                       'GoodName': pack[2],
                       'producerName': pack[3],
                       'Pharm': pack[4],
                       'Pharmaddress': pack[5],
                       'barcode': str(pack[6]),
                       'quantity': pack[7],
                       'FileId': self.fileID,
         }
            #self.check_null(pack)
            packet.append(one_str)
            i += 1
            if i == 100:
                i = 0
                self.send_packet(packet,j)
                packet = []
            j += 1
        self.send_packet(packet,j)
        time.sleep(5)
        print(j)
        return j

    def get_Decada(self):
        self.logger.info('get_Decada')
        today =datetime.date.today().strftime('%d')
        date_go = None
        month = str(int(datetime.date.today().strftime('%m')) ) if int(datetime.date.today().strftime('%m')) != 1 else '12'
        year = str(int(datetime.date.today().strftime('%Y'))) if int(month) != 1 else str(int(datetime.date.today().strftime('%Y')))
#        month = month if not self.read_ini(self.conf,'MONTH',self.conf) else  self.read_ini(self.conf,'MONTH',self.conf)
        month = self.read_ini(self.conf, 'MONTH', self.conf) if self.read_ini(self.conf, 'MONTH', self.conf)  else str(int(datetime.date.today().strftime('%m')) - 1) if int(datetime.date.today().strftime('%m')) != 1 else '12'
        year = year if not self.read_ini(self.conf,'YEAR',self.conf) else self.read_ini(self.conf,'YEAR',self.conf)
        self.logger.info(self.read_ini(self.conf,'YEAR',self.conf))
        last_day=str(monthrange(int(year), int(month))[1])
        date_start = f'01.{month}.{year}' 
        self.logger.info(f'{today} {month}  {year}')
        month = month if len(month)==2 else '0'+month 
        if today=='04' or self.read_ini(self.conf,'DECADA',self.conf)=='5':
            #month
            date_go=year+month
            type='MonthSale'
            date_end = f'{last_day}.{month}.{year}'


        if not date_go:
            return
        self.logger.info(f'{type} {date_go}')
        self.fileID = self.getToken(date=date_go,type=type)
        val = {'date_start': date_start, 'date_end': date_end, 'profile_id': self.profile_id}
        self.data = self.DB.get_from_base(__name__, 'decada', val)
        self.put_packet(self.getPacket_decada())





