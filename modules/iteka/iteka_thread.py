#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
import os

sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML

class Iteka_thread(Db):
    def __init__(self):
        super().__init__(module='__name__')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)
        self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)
        self.Logins = json.loads(self.read_ini(self.conf, 'LOGIN', self.conf).replace("'", '"'))
        self.Pass = json.loads(self.read_ini(self.conf, 'PASSWORD', self.conf).replace("'", '"'))
        self.file_name = ''
        
        # Настройки многопоточности
        self.max_workers = 4  # Максимальное количество потоков
        self.thread_lock = threading.Lock()

    def getType(self, profile_id):
        # type = 0 Выгрузка полного прайса
        # type = 1 Выгрузка изменений относительно пункта 1
        Log = self.Logins[profile_id] if profile_id in self.Logins else self.Logins.get('1', 'default')
        chkFile = self.chk_file(f'{Log}_0')
        export_type = 0  # Ваша логика определения типа
        print(f'LOGIN-{Log}--{export_type}')
        return export_type

    def process_single_profile(self, profile_id):
        """Обработка одного профиля в отдельном потоке"""
        try:
            print(f"\n--- Обработка профиля: {profile_id} ---")
            
            suffix = '_g' if profile_id else ''
            current_profile_id = profile_id if profile_id else '1'

            if current_profile_id not in self.Logins:
                print(f"⚠️ Профиль {current_profile_id} не найден в конфигурации")
                return False, profile_id, "Profile not found"

            self.file_name = self.path + self.Logins[current_profile_id]
            print(f"Файл: {self.file_name}")
            
            date_start = datetime.now() - timedelta(hours=1)
            date_start_str = date_start.strftime('%d.%m.%Y  %H:%M')
            export_type = self.getType(current_profile_id)
            
            if not date_start_str:
                date_start_str = datetime.now().strftime('%d.%m.%Y')

            # Получаем данные
            if export_type == 0:
                val = {'profile_id': current_profile_id}
                sql_name = 'full' + suffix
            else:
                val = {'date_start': date_start_str, 'profile_id': current_profile_id}
                sql_name = 'new' + suffix
                
            data = self.get_from_base(__name__, sql_name, val)

            # Создаем XML
            attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "price_list_type": str(export_type)}
            gl_root = XML.add_root(self, root='yml_catalog', attrib=attrib)
            root = XML.add_element(self, 'shop', gl_root)

            val = {'profile_id': current_profile_id}
            pharmname = self.get_from_base(__name__, 'pharmname', val)
            pharm = pharmname[0][0] if current_profile_id else self.read_ini(self.conf, 'COMPANY', self.conf)

            XML.add_element(self, 'company', root, data=pharm)
            lvl1 = XML.add_element(self, 'currencies', root)
            attrib = {"id": "KZ", "rate": "1"}
            lvl2 = XML.add_element(self, 'currency ', lvl1, attrib=attrib)
            root1 = XML.add_element(self, 'offers', gl_root)
            
            for s in data:
                attrib = {"id": s[5], "type": "medicine"}
                offer = XML.add_element(self, 'offer', root1, attrib=attrib)
                XML.add_element(self, 'name', offer, data=s[0])
                XML.add_element(self, 'price', offer, data=str(s[1]))
                XML.add_element(self, 'country_of_origin', offer, data=str(s[2]))
                XML.add_element(self, 'vendor', offer, data=str(s[3]))
                XML.add_element(self, 'count', offer, data=str(s[4]))
                XML.add_element(self, 'offer_id', offer, data=str(s[5]))
                XML.add_element(self, 'barcode', offer, data=str(s[6]))
                
            # Безопасное обновление счетчика
            with self.thread_lock:
                count = self.read_ini(self.conf, 'COUNT', self.conf)
                upd_count = int(count) + 1
                self.read_ini(self.conf, 'COUNT', self.conf, save=1, values=upd_count)

            filename = f'{self.file_name}_{export_type}_{str(upd_count)}.xml'
            XML().save_file(root=gl_root, filename=filename)

            # Загрузка на FTP
            try:
                FTP_work(self.conf, self.Logins[current_profile_id], self.Pass[current_profile_id]).upload_FTP('./' + filename, isbynary=True)
                print(f"✓ Профиль {profile_id} обработан успешно")
                return True, profile_id, filename
            except Exception as e:
                error_msg = f"FTP error: {str(e)}"
                print(f"✗ Ошибка FTP для профиля {profile_id}: {error_msg}")
                return False, profile_id, error_msg
                
        except Exception as e:
            error_msg = f"{type(e).__name__}: {str(e)}"
            print(f"✗ Критическая ошибка при обработке профиля {profile_id}: {error_msg}")
            return False, profile_id, error_msg

    def process_profiles_parallel(self, profile_ids):
        """Многопоточная обработка списка профилей"""
        if not profile_ids:
            print("Нет профилей для обработки")
            return []

        print(f"🚀 Запуск многопоточной обработки {len(profile_ids)} профилей...")
        
        results = []
        
        # Фильтруем только существующие профили
        valid_profile_ids = [pid for pid in profile_ids if pid in self.Logins]
        invalid_profile_ids = [pid for pid in profile_ids if pid not in self.Logins]
        
        print(f"Найдено профилей в конфиге: {len(valid_profile_ids)}")
        print(f"Профилей не в конфиге: {len(invalid_profile_ids)}")
        
        if not valid_profile_ids:
            return []

        with ThreadPoolExecutor(max_workers=min(self.max_workers, len(valid_profile_ids))) as executor:
            future_to_profile = {
                executor.submit(self.process_single_profile, profile_id): profile_id 
                for profile_id in valid_profile_ids
            }
            
            for future in as_completed(future_to_profile):
                profile_id = future_to_profile[future]
                try:
                    result = future.result(timeout=300)  # Таймаут 5 минут
                    results.append(result)
                    status = "✓" if result[0] else "✗"
                    print(f"{status} Профиль {profile_id}: {result[2]}")
                except TimeoutError:
                    results.append((False, profile_id, "Timeout error"))
                    print(f"✗ Профиль {profile_id}: TIMEOUT - превышено время выполнения")
                except Exception as e:
                    results.append((False, profile_id, f"Thread error: {str(e)}"))
                    print(f"✗ Профиль {profile_id}: ERROR - {str(e)}")

        return results
    def get_Data(self, profile_id=None):
        """Основной метод с поддержкой многопоточности"""
        if isinstance(profile_id, list):
            # Многопоточная обработка списка профилей
            return self.process_profiles_parallel(profile_id)
        else:
            # Одиночная обработка
            return self.process_single_profile(profile_id)

    # Старые методы остаются для совместимости
    def getUserFTP(self):
        # ... существующий код ...
        pass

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

