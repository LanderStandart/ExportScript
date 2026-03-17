#  Autor by Lander (c) 2020. Created for Standart-N LLT
import datetime
import json
import re
import os
import sys
from pathlib import Path

sys.path.insert(0, "./engine")
from firebirdsql import Db
from system import System
from ftp import FTP_work

class Aurma(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.FTP = FTP_work(self.conf)
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.org_id = self.read_ini(self.conf, 'ORG_ID', self.path_ini)
        self.url_load = self.read_ini(self.conf, 'URL_LOAD', self.conf)
        self.existPath(self.path)
        self.expfile = self.read_ini(self.conf, 'FILE_LIST', self.path_ini).split(',')

    def _should_generate_file(self, filename, max_age_hours=24):
        """
        Проверяет, нужно ли генерировать файл
        Returns:
            True если файла нет или он старше max_age_hours
            False если файл существует и свежий
        """
        file_path = Path(filename)
        
        # Если файла нет - нужно генерировать
        if not file_path.exists():
            self.logger.info(f'Файл не существует: {filename}')
            return True
        
        # Получаем время модификации файла
        file_mtime = datetime.datetime.fromtimestamp(file_path.stat().st_mtime)
        now = datetime.datetime.now()
        file_age = now - file_mtime
        
        # Проверяем возраст файла
        if file_age.total_seconds() / 3600 > max_age_hours:
            self.logger.info(f'Файл устарел: {filename} (возраст: {file_age})')
            return True
        else:
            self.logger.info(f'Файл актуален: {filename} (возраст: {file_age})')
            return False

    def _convert_to_int(self, value):
        """Преобразует значение в int, убирая дробную часть"""
        if value is None:
            return 0
        try:
            # Преобразуем в float, затем в int (отбрасываем дробную часть)
            return int(float(value))
        except (ValueError, TypeError):
            return 0

    def _convert_barcode_to_array(self, barcode_value):
        """Преобразует штрихкод в массив"""
        if barcode_value is None:
            return []
        
        barcode_str = str(barcode_value).strip()
        
        # Если пустая строка
        if not barcode_str:
            return []
        
        # Если строка содержит разделители (запятые, точки с запятой и т.д.)
        if ',' in barcode_str or ';' in barcode_str:
            # Разделяем по разным разделителям
            barcodes = re.split(r'[,;]', barcode_str)
            # Очищаем каждый штрихкод и убираем пустые
            result = [code.strip() for code in barcodes if code.strip()]
            return result
        else:
            # Один штрихкод - возвращаем в массиве
            return [barcode_str]

    def get_Data(self, profile_id=None):
        try:
            # Обрабатываем файл stokes - объединяем данные всех профилей
            task = 'stokes'
            filename = f"{self.path}{task}.json"
            
            # Всегда генерируем stokes (или добавьте проверку если нужно)
            self.logger.info(f'Начинаем генерацию файла: {filename}')
            
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            lst = []
            
            # Если передан список профилей через запятую
            if profile_id and ',' in str(profile_id):
                profile_list = [pid.strip() for pid in profile_id.split(',')]
                self.logger.info(f'Объединяем данные stokes для профилей: {profile_list}')
                
                for single_profile_id in profile_list:
                    self._add_profile_data_to_list(lst, single_profile_id)
            elif profile_id:
                # Одиночный профиль
                self.logger.info(f'Генерируем stokes для профиля: {profile_id}')
                self._add_profile_data_to_list(lst, profile_id)
            else:
                self.logger.warning('Не указан profile_id для генерации stokes')
            
            # Сохраняем объединенный JSON файл
            with open(filename, "w", encoding='utf-8') as write_file:
                json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)

            self.logger.info(f'Файл stokes успешно сгенерирован: {filename} (записей: {len(lst)})')
            
            # Выгружаем на FTP
            self.FTP.upload_FTP(filename, isbynary=True, rename=False)
            self.logger.info(f'Файл stokes выгружен на FTP: {filename}')
            
            # Обрабатываем файл nomenclature (общий для всех)
            task = 'nomenclature'
            filename = f"{self.path}{task}.json"
            
            # Проверяем, нужно ли генерировать файл
            if not self._should_generate_file(filename):
                self.logger.info(f'Файл {filename} актуален, пропускаем генерацию')
                return 1
            
            self.logger.info(f'Начинаем генерацию файла: {filename}')
            
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {"org_id": self.org_id}
            lst = []
            data = self.DB.get_from_base(__name__, task, val)
            
            for stroka in data:
                stores_dict = zip(self.keys, stroka)
                record = dict(stores_dict)
                
                # Преобразуем count и price в int (убираем дробные части)
                if 'count' in record:
                    record['count'] = self._convert_to_int(record['count'])
                if 'price' in record:
                    record['price'] = self._convert_to_int(record['price'])
                
                # Преобразуем barcode в массив
                if 'barcodes' in record:
                    record['barcodes'] = self._convert_barcode_to_array(record['barcodes'])
                
                lst.append(record)

            # Сохраняем JSON файл
            with open(filename, "w", encoding='utf-8') as write_file:
                json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)

            self.logger.info(f'Файл nomenclature успешно сгенерирован: {filename}')
            
            # Выгружаем на FTP
            self.FTP.upload_FTP(filename, isbynary=True, rename=False)
            self.logger.info(f'Файл nomenclature выгружен на FTP: {filename}')

        except EnvironmentError as e:
            self.logger.error(f'Ошибка при генерации файла: {e}')
            return 0
        except Exception as e:
            self.logger.error(f'Непредвиденная ошибка: {e}')
            return 0
        else:
            return 1

    def _add_profile_data_to_list(self, data_list, profile_id):
        """Добавляет данные профиля в общий список"""
        try:
            val = {"profile_id": profile_id}
            data = self.DB.get_from_base(__name__, 'stokes', val)
            
            if not data:
                self.logger.warning(f'Нет данных stokes для профиля {profile_id}')
                return
            
            for stroka in data:
                stores_dict = zip(self.keys, stroka)
                record = dict(stores_dict)
                
                # Преобразуем count и price в int (убираем дробные части)
                if 'count' in record:
                    record['count'] = self._convert_to_int(record['count'])
                if 'price' in record:
                    record['price'] = self._convert_to_int(record['price'])
                
                # Преобразуем barcode в массив
                if 'barcodes' in record:
                    record['barcodes'] = self._convert_barcode_to_array(record['barcodes'])
                
                data_list.append(record)
                
            self.logger.info(f'Добавлено {len(data)} записей от профиля {profile_id}')
            
        except Exception as e:
            self.logger.error(f'Ошибка получения данных для профиля {profile_id}: {e}')

    def get_Data_with_force(self, profile_id=None, force_generate=False):
        """
        Расширенная версия с принудительной генерацией
        """
        try:
            # Обрабатываем stokes - объединяем данные всех профилей
            task = 'stokes'
            filename = f"{self.path}{task}.json"
            
            self.logger.info(f'Начинаем генерацию файла stokes: {filename}')
            
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            lst = []
            
            if profile_id:
                if ',' in str(profile_id):
                    profile_list = [pid.strip() for pid in profile_id.split(',')]
                    for single_profile_id in profile_list:
                        self._add_profile_data_to_list(lst, single_profile_id)
                else:
                    self._add_profile_data_to_list(lst, profile_id)
            
            with open(filename, "w", encoding='utf-8') as write_file:
                json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)

            self.logger.info(f'Файл stokes успешно сгенерирован: {filename}')
            self.FTP.upload_FTP(filename, isbynary=True, rename=False)
            
            # Обрабатываем nomenclature с проверкой принудительной генерации
            task = 'nomenclature'
            filename = f"{self.path}{task}.json"
            
            if not force_generate and not self._should_generate_file(filename):
                self.logger.info(f'Файл {filename} актуален, пропускаем генерацию')
                return 1
            
            self.logger.info(f'Начинаем генерацию файла nomenclature: {filename}')
            
            self.keys = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
            val = {"org_id": self.org_id}
            lst = []
            data = self.DB.get_from_base(__name__, task, val)
            
            for stroka in data:
                stores_dict = zip(self.keys, stroka)
                record = dict(stores_dict)
                
                # Преобразуем count и price в int (убираем дробные части)
                if 'count' in record:
                    record['count'] = self._convert_to_int(record['count'])
                if 'price' in record:
                    record['price'] = self._convert_to_int(record['price'])
                
                # Преобразуем barcode в массив
                if 'barcodes' in record:
                    record['barcodes'] = self._convert_barcode_to_array(record['barcodes'])
                
                lst.append(record)

            with open(filename, "w", encoding='utf-8') as write_file:
                json.dump(lst, write_file, indent=4, ensure_ascii=False, default=float)

            self.logger.info(f'Файл nomenclature успешно сгенерирован: {filename}')
            self.FTP.upload_FTP(filename, isbynary=True, rename=False)

        except Exception as e:
            self.logger.error(f'Ошибка при генерации файла: {e}')
            return 0
        else:
            return 1