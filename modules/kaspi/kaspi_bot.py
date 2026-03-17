#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json,sys,re
import glob
from datetime import datetime
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML

class Kaspi_Bot(Db,System):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.shopID = self.read_ini(self.conf, 'shopID', self.conf)
        self.existPath(self.path)

        self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        suffix = '_g' if self.profile_id else ''

        print(self.profile_id)
        self.file_name = self.path + self.read_ini(self.conf, 'COMPANYID', self.conf)
        print(self.file_name)

        if not self.date_start:
            self.date_start = datetime.now().strftime('%d.%m.%Y')

        val = {'profile_id': self.profile_id}
        sql_name = 'full'+suffix
        self.data = self.DB.get_from_base(__name__, sql_name, val)

        attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "xmlns": "kaspiShopping","xmlns:xsi":"http://www.w3.org/2001/XMLSchema-instance",
                "xsi:schemaLocation":"kaspiShopping http://kaspi.kz/kaspishopping.xsd"}
        gl_root = XML.add_root(self, root='kaspi_catalog', attrib=attrib)
        root = gl_root

        XML.add_element(self, 'company', root, data=self.read_ini(self.conf, 'COMPANY', self.conf))
        XML.add_element(self, 'merchantid', root, data=self.read_ini(self.conf, 'merchantid', self.conf))

        root1 = XML.add_element(self, 'offers', gl_root)
        
        # Группируем данные по SKU
        grouped_offers = {}
        for s in self.data:
            sku = s[5]
            if sku not in grouped_offers:
                grouped_offers[sku] = {
                    'model': self.clear_string(s[0]),
                    'prices': [],  # Все цены для этого товара
                    'profile_data': []
                }
            
            # Разбиваем строку с магазинами и обрабатываем каждый
            shop_ids = str(s[6]).split(',') if s[6] else []
            price_val = float(s[1]) if s[1] else 0
            
            # Сохраняем все цены
            grouped_offers[sku]['prices'].append(price_val)
            
            # Добавляем данные для каждого магазина
            for shop_id in shop_ids:
                if shop_id.strip():  # Проверяем, что не пустая строка
                    grouped_offers[sku]['profile_data'].append({
                        'profile_id': shop_id.strip(),
                        'price': price_val,
                        'quantity': s[7] if s[7] else 0
                    })

        # Создаем предложения
        for sku, offer_data in grouped_offers.items():
            attrib = {"sku": sku}
            offer = XML.add_element(self, 'offer', root1, attrib=attrib)
            XML.add_element(self, 'model', offer, data=offer_data['model'])
            
            # ДОБАВЛЯЕМ МАКСИМАЛЬНУЮ ЦЕНУ В ОТДЕЛЬНЫЙ ТЕГ <price>
            if offer_data['prices']:
                max_price = max(offer_data['prices'])
                XML.add_element(self, 'price', offer, data=str(int(max_price)))
            
            avail = XML.add_element(self, 'availabilities', offer)
          #  citiprice = XML.add_element(self, 'cityprices', offer)
            
            # Обрабатываем все магазины для этого SKU
            for profile in offer_data['profile_data']:
                try:
                    shop = int(profile['profile_id'])
                    shopid = 21 if shop == 23 else shop
                    
                    # Добавляем availability для каждого магазина
                    #attrib = {"available": "yes", "storeId": f'{shopid}', "stockCount": str(profile['quantity'])}
                    attrib = {"available": "yes", "storeId": f'{shopid}', "stockCount": str(int(float(profile['quantity'])))}
                    XML.add_element(self, 'availability', avail, attrib=attrib)
                    
                    # # Добавляем cityprice для каждого магазина
                    # attrib = {"cityId": self.read_ini(self.conf, 'cityID', self.conf)}
                    # XML.add_element(self, 'cityprice', citiprice, data=str(int(profile['price'])), attrib=attrib)
                except (ValueError, TypeError) as e:
                    self.logger.error(f"Error to  profile {profile['profile_id']}: {e}")
                    continue

        print('save')
        XML().save_file(root=gl_root, filename=f'{self.file_name}.xml')
        FTP_work(self.conf).upload_FTP('./' + f'{self.file_name}.xml', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True)
    def chk_file(self, Login):
        self.logger.info(f'{self.path}{Login}_*')
        path = f'{self.path}{Login}_*'
        try:
            list_of_files = glob.glob(path)
            latest_file = max(list_of_files, key=os.path.getctime)
            file_time = datetime.fromtimestamp(os.path.getmtime(latest_file)).strftime('%d.%m.%Y')
            res = 1 if file_time == datetime.now().strftime('%d.%m.%Y') else 0
            return res
        except:
            return 0