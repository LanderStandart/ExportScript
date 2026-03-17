import datetime
import json
import requests
import base64
import os # <-- Добавляем импорт os

from system import System
from CSV import CSV_File
from ftp import FTP_work
from firebirdsql import Db

class Glovo(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger = self.Logs(__name__)

        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini.lower())
        self.existPath(self.path)
        
        # --- Новые параметры для API ---
        self.api_url = self.read_ini(self.conf, 'API_URL', self.conf)
        self.token = self.read_ini(self.conf, 'TOKEN', self.conf)
        
        # --- Параметр для сохранения JSON ---
        # Читаем флаг, нужно ли сохранять JSON-запросы. По умолчанию - False.
        self.save_payload_json = self.read_ini(self.conf, 'SAVE_PAYLOAD_JSON', self.conf).lower() == 'true'
        self.json_log_path = os.path.join(self.path, 'json_logs')
        if self.save_payload_json:
            self.existPath(self.json_log_path)
            self.logger.info(f"JSON payloads will be saved to: {self.json_log_path}")
        
        # Читаем маппинг profile_id -> store_id из конфигурации
        profile_store_map_str = self.read_ini(self.conf, 'PROFILE_STORE_MAP', self.conf)
        try:
            self.profile_store_map = json.loads(profile_store_map_str.replace("'", '"'))
            self.logger.info(f"Loaded profile-store mapping: {self.profile_store_map}")
        except (json.JSONDecodeError, TypeError) as e:
            self.logger.error(f"Failed to load or parse PROFILE_STORE_MAP from config. Error: {e}")
            self.profile_store_map = {}

    def get_Data(self, profile_id=None):
        if not profile_id:
            self.logger.error("profile_id is required for Glovo integration.")
            return 0

        self.profile_id = profile_id
        self.logger.info(f'Processing for Profile -> {self.profile_id}')

        store_id = self.profile_store_map.get(str(self.profile_id))
        if not store_id:
            self.logger.error(f"No store_id found for profile_id '{self.profile_id}'. Check PROFILE_STORE_MAP in config.")
            return 0
        
        self.logger.info(f'Using store_id -> {store_id}')

        # Логика получения данных...
        task = 'full_g'
        self.head = self.get_File(f'./modules/{self.path_ini}/head/', task).split('\n')
        val = {'profile_id': str(self.profile_id)}
        data = self.DB.get_from_base(__name__, task, val)
        
        try:
            products = self._transform_data_for_api(data)
            
            if not products:
                self.logger.warning(f"No products to update for profile_id: {self.profile_id}")
                return 1

            result = self._send_bulk_update(products, store_id)
            
            self.logger.info(f'API returns {result}')
            
            if not result or 'transaction_id' not in result:
                raise ValueError("API request failed or transaction_id not in response.")

        except ValueError as e:
            self.logger.error(f"Error during API update for profile {self.profile_id}: {str(e)}")
            return 0
        except Exception as e:
            self.logger.error(f"Unexpected error during API update for profile {self.profile_id}: {str(e)}")
            return 0
        else:
            # Увеличиваем счетчик только в случае успеха
            self.count = int(self.read_ini(self.conf, 'count', self.path_ini.lower()))
            self.read_ini(self.conf, 'count', self.path_ini.lower(), save=1, values=self.count + 1)
            return 1
            
    def _transform_data_for_api(self, data):
        products = []
        for row in data:
            if not row[0] or not row[1]:
                self.logger.warning(f"Skipping product with missing ID or name: {row}")
                continue

            product = {
                "id": str(row[0]),
                "name": str(row[1]),
                "price": "{:.2f}".format(float(row[2])) if row[2] else "0.00",
                "available": bool(row[3]) if row[3] is not None else False,
                "quantity": str(int(row[4])) if row[4] is not None else "0"
            }
            
            if len(row) > 5 and row[5]:
                product["image_url"] = str(row[5])
                
            products.append(product)
            
        return products
        
    def _send_bulk_update(self, products, store_id):
        """
        Отправляет запрос на обновление товаров через API Glovo для указанного store_id.
        """
        url = f"{self.api_url}/webhook/stores/{store_id}/menu/updates"
        headers = {
            'Content-Type': 'application/json',
            'Authorization': f'Bearer {self.token}'
        }
        
        payload = {
            "products": products
        }
        
        # --- Блок сохранения JSON ---
        if self.save_payload_json:
            try:
                timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
                filename = f"glovo_payload_store_{store_id}_profile_{self.profile_id}_{timestamp}.json"
                filepath = os.path.join(self.json_log_path, filename)
                
                with open(filepath, 'w', encoding='utf-8') as f:
                    json.dump(payload, f, ensure_ascii=False, indent=2)
                
                self.logger.info(f"Saved JSON payload to: {filepath}")
            except Exception as e:
                self.logger.error(f"Failed to save JSON payload: {e}")
        # --- Конец блока сохранения ---

        self.logger.info(f"Sending bulk update to URL: {url}")
        
        try:
            response = requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
            response.raise_for_status()
            return response.json()
        except requests.exceptions.RequestException as e:
            self.logger.error(f"API request failed: {e}")
            if hasattr(e, 'response') and e.response is not None:
                self.logger.error(f"Response Body: {e.response.text}")
            return None