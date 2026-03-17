#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json,os
import glob,sys
from datetime import datetime
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML

class Halyk(Db):
    def __init__(self):
        super().__init__(module='__name__')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)
        self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)


    def get_Data(self, profile_id=None):
        xml_creator=XML()
        self.profile_id = profile_id
        suffix = '_g' if self.profile_id else ''
        #self.profile_id = self.profile_id if self.profile_id else '1'

        print(self.profile_id)

        self.file_name = self.path + self.read_ini(self.conf, 'COMPANYID', self.conf)
        print(self.file_name)


        if not self.date_start:
            self.date_start = datetime.now().strftime('%d.%m.%Y')



        val = {'profile_id': self.profile_id}
        sql_name = 'full'+suffix

        self.data = self.DB.get_from_base(__name__, sql_name, val)

        attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance","xmlns":"halyk_market"}
#    attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance",}
        gl_root = xml_creator.add_root(root='merchant_offers', attrib=attrib)

# КазФармаси
        # attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "xmlns": "kaspiShopping","xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance",
        #           "xsi:schemaLocation":"kaspiShopping http://kaspi.kz/kaspishopping.xsd"}
        # gl_root = XML.add_root(self, root='kaspi_catalog', attrib=attrib)

        root =  gl_root



        xml_creator.add_element('company', root,data=self.read_ini(self.conf, 'COMPANY', self.conf))
        xml_creator.add_element( 'merchantid', root, data=self.read_ini(self.conf, 'merchantid', self.conf))
        xml_creator.add_element( 'brand', root,data=self.read_ini(self.conf, 'COMPANY', self.conf))



        root1 = xml_creator.add_element( 'offers', gl_root)
        for s in self.data:
            attrib= {"sku":s[5]}
            offer = xml_creator.add_element( 'offer', root1, attrib=attrib)
            xml_creator.add_element( 'model', offer, data=self.clear_string(s[0]))
            # avail=XML.add_element(self, 'availabilities', offer)
            avail=xml_creator.add_element( 'stocks', offer)
            citiprice = xml_creator.add_element( 'cityprices', offer)
            xml_creator.add_element('loanPeriod', offer,data='3')
            if self.profile_id:
                ShopID = json.loads(self.read_ini(self.conf, 'SHOPID', self.conf).replace("'", '"'))
                CityID = json.loads(self.read_ini(self.conf, 'CityID', self.conf).replace("'", '"'))
                IDS=str(s[6]).split(',')

                for ID in IDS:
                    shop=ShopID[ID]
                    city=CityID[ID]
                   # for shop in str(s[6]).split(','):
    
                    attrib = {"available": "yes", "storeId": shop}
                    xml_creator.add_element( 'stock', avail, attrib=attrib)
    
               
                    attrib = {"cityId": city}
                    xml_creator.add_element( 'cityprice', citiprice, data=str(s[1]),attrib=attrib)

            else:
                #attrib = {"available": "yes", "storeId": self.read_ini(self.conf, 'shopID', self.conf)}
                #XML.add_element(self, 'availability', avail, attrib=attrib)
                xml_creator.add_element( 'price', offer,data=str(s[1]))
        print('save')
        xml_creator.save_file(root=gl_root, filename=f'{self.file_name}.xml')
        FTP_work(self.conf).upload_FTP('./' + f'{self.file_name}.xml', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)),isbynary=True)



    def chk_file(self, Login):
        self.logger.info(f'{self.path}{Login}_*')
        path = f'{self.path}{Login}_*'
        try:
            list_of_files = glob.glob(path)  # * means all if need specific format then *.csv
            latest_file = max(list_of_files, key=os.path.getctime)
            file_time = datetime.fromtimestamp(os.path.getmtime(latest_file)).strftime('%d.%m.%Y')
            res = 1 if file_time == datetime.now().strftime('%d.%m.%Y') else 0
            return res
        except:
            return 0
