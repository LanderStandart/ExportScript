# Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob, sys
import os
from collections import defaultdict
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML
from datetime import datetime, timedelta

class Iteka_1(Db):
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
        self.LoginsFtp = json.loads(self.read_ini(self.conf, 'LOGINFTP', self.conf).replace("'", '"'))
        self.PassFtp = json.loads(self.read_ini(self.conf, 'PASSWORDFTP', self.conf).replace("'", '"'))
        self.PhName = json.loads(self.read_ini(self.conf, 'PHNAME', self.conf).replace("'", '"'))
        self.file_name = ''

    def get_Data(self, profile_id=None):
        """
        Основной метод - вызывается системой
        Обрабатывает ВСЕ профили из таблицы ITEKA_PROFILES ОДНИМ запросом
        """
        print("🚀 ЗАПУСК Iteka_1.get_Data()")
        
        # Шаг 1: Получаем список ВСЕХ профилей из ITEKA_PROFILES
        target_profile_ids = self._get_iteka_profiles()
        if not target_profile_ids:
            return ["Нет профилей в таблице ITEKA_PROFILES"]
        
        print(f"📋 ВСЕ профили из ITEKA_PROFILES: {len(target_profile_ids)} шт")
        print(f"   Первые 10: {target_profile_ids[:10]}...")
        
        # Шаг 2: Формируем строку с ID через запятую для ОДНОГО запроса
        profile_ids_str = ",".join(target_profile_ids)
        print(f"🎯 Выполняем ОДИН запрос full_g для {len(target_profile_ids)} профилей")
        
        # ОДИН запрос для всех данных!
        val = {'profile_id': profile_ids_str}
        sql_name = 'full_g'
        
        print("📊 Выполняем запрос full_g...")
        all_data = self.get_from_base(__name__, sql_name, val)
        print(f"✅ Получено {len(all_data)} записей из БД")
        
        if not all_data:
            return ["Нет данных для обработки"]
        
        # Шаг 3: Группируем данные по profile_id
        grouped_data = defaultdict(list)
        for item in all_data:
            if len(item) >= 8:  # Проверяем что есть profile_id (8-е поле)
                profile_id = str(item[7])  # profile_id из запроса
                # Добавляем ВСЕ данные - они уже отфильтрованы запросом по ITEKA_PROFILES
                grouped_data[profile_id].append(item[:7])  # первые 7 полей
        
        print(f"📦 Сгруппировано данных для {len(grouped_data)} профилей")
        
        # Показываем статистику по первым 10 профилям
        print("📊 Статистика по первым 10 профилям:")
        for i, profile_id in enumerate(list(grouped_data.keys())[:10]):
            count = len(grouped_data.get(profile_id, []))
            print(f"   {i+1}. Профиль {profile_id}: {count} записей")
        
        if len(grouped_data) > 10:
            print(f"   ... и еще {len(grouped_data) - 10} профилей")
        
        # Шаг 4: Получаем дополнительные данные для ВСЕХ профилей
        pharmnames = self._get_pharmnames(target_profile_ids)
        bins = self._get_bins(target_profile_ids)
        
        # Шаг 5: Обрабатываем каждый профиль из ITEKA_PROFILES
        results = []
        print(f"🎯 Начинаем обработку {len(target_profile_ids)} профилей...")
        
        for i, profile_id in enumerate(target_profile_ids, 1):
            try:
                print(f"📦 Обработка {i}/{len(target_profile_ids)}: профиль {profile_id}")
                result = self._process_profile(profile_id, grouped_data, pharmnames, bins)
                results.append(result)
                if "успешно" in result.lower():
                    print(f"   ✅ Успешно")
                else:
                    print(f"   ⚠ {result}")
            except Exception as e:
                error_msg = f"❌ Ошибка для {profile_id}: {str(e)}"
                results.append(error_msg)
                print(f"   ❌ {error_msg}")
        
        success_count = len([r for r in results if 'успешно' in r.lower()])
        error_count = len([r for r in results if 'ошибка' in r.lower() or 'не найдены' in r.lower()])
        no_data_count = len([r for r in results if 'нет данных' in r.lower()])
        
        print(f"🏁 ОБРАБОТКА ЗАВЕРШЕНА")
        print(f"   ✅ Успешно: {success_count}")
        print(f"   ❌ Ошибки: {error_count}") 
        print(f"   📭 Нет данных: {no_data_count}")
        print(f"   📊 Всего: {len(results)}")
        
        return results

    def _get_iteka_profiles(self):
        """Получает список ВСЕХ профилей из таблицы ITEKA_PROFILES"""
        try:
            # Создаем временный SQL файл
            sql_content = "SELECT id FROM ITEKA_PROFILES ORDER BY id"
            
            temp_sql_path = os.path.join(os.path.dirname(__file__), 'sql', 'get_iteka_profiles.sql')
            os.makedirs(os.path.dirname(temp_sql_path), exist_ok=True)
            
            with open(temp_sql_path, 'w', encoding='utf-8') as f:
                f.write(sql_content)
            
            # Выполняем запрос
            data = self.get_from_base(__name__, 'get_iteka_profiles', {})
            
            # Удаляем временный файл
            try:
                os.remove(temp_sql_path)
            except:
                pass
            
            profile_ids = [str(item[0]) for item in data] if data else []
            print(f"📄 Из ITEKA_PROFILES получено {len(profile_ids)} профилей")
            return profile_ids
            
        except Exception as e:
            print(f"❌ Ошибка получения профилей из ITEKA_PROFILES: {str(e)}")
            return []

    def _get_pharmnames(self, profile_ids):
        """Получает названия аптек для ВСЕХ профилей"""
        print(f"🏥 Получаем названия аптек для {len(profile_ids)} профилей...")
        pharmnames = {}
        
        # Используем batch запрос для эффективности
        try:
            profile_ids_str = ",".join(profile_ids)
            sql_content = f"SELECT id, caption FROM G$PROFILES WHERE id IN ({profile_ids_str})"
            
            temp_sql_path = os.path.join(os.path.dirname(__file__), 'sql', 'pharmnames_batch.sql')
            os.makedirs(os.path.dirname(temp_sql_path), exist_ok=True)
            
            with open(temp_sql_path, 'w', encoding='utf-8') as f:
                f.write(sql_content)
            
            batch_data = self.get_from_base(__name__, 'pharmnames_batch', {})
            
            try:
                os.remove(temp_sql_path)
            except:
                pass
            
            for item in batch_data:
                profile_id = str(item[0])
                caption = item[1]
                pharmnames[profile_id] = caption
            
            print(f"✅ Получено {len(pharmnames)} названий аптек из batch запроса")
            
        except Exception as e:
            print(f"⚠ Batch запрос не удался, используем индивидуальные: {str(e)}")
            # Fallback на индивидуальные запросы
            for profile_id in profile_ids:
                val = {'profile_id': profile_id}
                try:
                    data = self.get_from_base(__name__, 'pharmname', val)
                    if data and data[0][0]:
                        pharmnames[profile_id] = data[0][0]
                    else:
                        pharmnames[profile_id] = self.read_ini(self.conf, 'COMPANY', self.conf)
                except Exception as e:
                    pharmnames[profile_id] = self.read_ini(self.conf, 'COMPANY', self.conf)
        
        return pharmnames

    def _get_bins(self, profile_ids):
        """Получает BINы для ВСЕХ профилей"""
        print(f"🔑 Получаем BIN коды для {len(profile_ids)} профилей...")
        bins = {}
        
        # Используем batch запрос для эффективности
        try:
            profile_ids_str = ",".join(profile_ids)
            sql_content = f"SELECT id, bin FROM G$PROFILES WHERE id IN ({profile_ids_str}) AND bin IS NOT NULL AND bin <> '210140007182'"
            
            temp_sql_path = os.path.join(os.path.dirname(__file__), 'sql', 'bins_batch.sql')
            os.makedirs(os.path.dirname(temp_sql_path), exist_ok=True)
            
            with open(temp_sql_path, 'w', encoding='utf-8') as f:
                f.write(sql_content)
            
            batch_data = self.get_from_base(__name__, 'bins_batch', {})
            
            try:
                os.remove(temp_sql_path)
            except:
                pass
            
            for item in batch_data:
                profile_id = str(item[0])
                bin_code = item[1]
                bins[profile_id] = bin_code
            
            print(f"✅ Получено {len(bins)} BIN кодов из batch запроса")
            
        except Exception as e:
            print(f"⚠ Batch запрос не удался, используем индивидуальные: {str(e)}")
            # Fallback на индивидуальные запросы
            for profile_id in profile_ids:
                val = {'profile_id': profile_id}
                try:
                    data = self.get_from_base(__name__, 'bin', val)
                    if data and data[0][0]:
                        bins[profile_id] = data[0][0]
                except Exception as e:
                    pass
        
        return bins

    def _process_profile(self, profile_id, data, pharmnames, bins):
        """Обрабатывает один профиль"""
        profile_id_str = str(profile_id)
        
        # Получаем FTP credentials через BIN
        ftp_login, ftp_password = self._get_ftp_login_password(profile_id_str, bins)
        
        if not ftp_login or not ftp_password:
            return f"Не найдены FTP credentials для {profile_id_str}"
        
        profile_data = data.get(profile_id_str, [])
        if not profile_data:
            return f"Нет данных для {profile_id_str}"

        print(f"   📝 Формируем XML ({len(profile_data)} товаров)...")

        # Создаем XML
        xml_creator = XML()
        attrib = {"date": datetime.now().strftime('%Y-%m-%d %H:%M'), "price_list_type": "0"}
        gl_root = xml_creator.add_root(root='yml_catalog', attrib=attrib)
        root = xml_creator.add_element('shop', gl_root)

        pharm = pharmnames.get(profile_id_str, self.read_ini(self.conf, 'COMPANY', self.conf))
        xml_creator.add_element('company', root, data=pharm)

        lvl1 = xml_creator.add_element('currencies', root)
        attrib = {"id": "KZ", "rate": "1"}
        lvl2 = xml_creator.add_element('currency', lvl1, attrib=attrib)

        root1 = xml_creator.add_element('offers', gl_root)
        for s in profile_data:
            attrib = {"id": s[5], "type": "medicine"}
            offer = xml_creator.add_element('offer', root1, attrib=attrib)
            xml_creator.add_element('name', offer, data=s[0])
            xml_creator.add_element('price', offer, data=str(s[1]))
            xml_creator.add_element('country_of_origin', offer, data=str(s[2]))
            xml_creator.add_element('vendor', offer, data=str(s[3]))
            xml_creator.add_element('count', offer, data=str(s[4]))
            xml_creator.add_element('offer_id', offer, data=str(s[5]))
            xml_creator.add_element('barcode', offer, data=str(s[6]))
            
        # Обновляем счетчик
        count = self.read_ini(self.conf, 'COUNT', self.conf)
        upd_count = int(count) + 1
        output_filename = f'{self.path}{ftp_login}_0_{str(upd_count)}.xml'
        
        xml_creator.save_file(root=gl_root, filename=output_filename)
        self.read_ini(self.conf, 'COUNT', self.conf, save=1, values=upd_count)

        # Загрузка на FTP
        try:
            ftp_worker = FTP_work(self.conf, ftp_login, ftp_password)
            ftp_worker.upload_FTP('./' + output_filename, isbynary=True)
            return f"Успешно обработан profile_id: {profile_id_str}, файл: {output_filename}"
        except Exception as e:
            return f"Ошибка загрузки для profile_id {profile_id_str}: {str(e)}"

    def _get_ftp_login_password(self, profile_id, bins):
        """Получает логин и пароль FTP через BIN"""
        profile_id_str = str(profile_id)
        bin_code = bins.get(profile_id_str)
        
        if bin_code:
            ftp_login = self.LoginsFtp.get(bin_code)
            ftp_password = self.PassFtp.get(bin_code)
            if ftp_login and ftp_password:
                return ftp_login, ftp_password
        
        # Если не нашли по BIN, пробуем прямые логины (для обратной совместимости)
        direct_login = self.Logins.get(profile_id_str)
        direct_password = self.Pass.get(profile_id_str)
        if direct_login and direct_password:
            return direct_login, direct_password
        
        return None, None

    def chk_file(self, Login):
        path = f'{self.path}{Login}_*'
        try:
            list_of_files = glob.glob(path)
            latest_file = max(list_of_files, key=os.path.getctime)
            file_time = datetime.fromtimestamp(os.path.getmtime(latest_file)).strftime('%d.%m.%Y')
            return 1 if file_time == datetime.now().strftime('%d.%m.%Y') else 0
        except:
            return 0