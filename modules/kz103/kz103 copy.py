#  Autor by Lander (c) 2020. Created for Standart-N LLT
import sys
import os
import glob
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from CSV import CSV_File

class Kz103(System):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.conf = 'KZ103'
        self.CSV = CSV_File()
        self.path_ini = __name__
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.existPath(self.path)
        self.head = [self.read_ini(self.conf, 'HEAD', self.path_ini)]
        self.file_name = self.path
        self.created_files = []  # Список созданных файлов

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        
        # Если передан список профилей через запятую (режим QUEUE=1)
        if profile_id and ',' in str(profile_id):
            return self._process_multiple_profiles(profile_id)
        # Если передан конкретный профиль
        elif profile_id:
            return self._process_single_profile(profile_id)
        else:
            # Если профиль не передан - обрабатываем все профили
            return self._process_all_profiles()

    def _process_multiple_profiles(self, profile_ids):
        """Обработка нескольких профилей в пакетном режиме"""
        profile_list = [pid.strip() for pid in profile_ids.split(',')]
        self.logger.info(f'Пакетная обработка {len(profile_list)} профилей: {profile_list}')
        
        created_count = 0
        for profile_id in profile_list:
            if self._process_single_profile_data(profile_id):
                created_count += 1
        
        # Пакетная выгрузка всех созданных файлов на FTP
        if self.created_files:
            self._upload_all_files()
            self.logger.info(f'Пакетная выгрузка завершена. Создано файлов: {created_count}, выгружено на FTP: {len(self.created_files)}')
        else:
            self.logger.info('Нет файлов для выгрузки на FTP')
        
        return True

    def _process_single_profile(self, profile_id):
        """Обработка одного профиля с немедленной выгрузкой"""
        self.logger.info(f'Обработка профиля {profile_id}')
        
        if self._process_single_profile_data(profile_id):
            # Немедленная выгрузка на FTP
            if self.created_files:
                last_file = self.created_files[-1]  # Последний созданный файл
                ftp_result = FTP_work(self.conf).upload_FTP(last_file)
                if ftp_result:
                    self.logger.info(f'Файл успешно выгружен на FTP: {last_file}')
                else:
                    self.logger.error(f'Ошибка выгрузки на FTP: {last_file}')
            return True
        return False

    def _process_all_profiles(self):
        """Обработка всех профилей с последующей пакетной выгрузкой"""
        self.logger.info('Запуск обработки всех профилей')
        
        # Получаем список всех активных профилей
        sql_profile = (
            f"SELECT id, caption, DESCRIPTION FROM G$PROFILES WHERE id {self._get_profile_filter()} "
            f"AND status = 0 AND dbsecurekey IS NOT NULL AND CHAR_LENGTH(description) > 2 "
            f"AND dbsecurekey NOT CONTAINING '!'"
        )
        profiles = self.DB.get_sql(sql_profile)
        
        if not profiles:
            self.logger.warning('Не найдено профилей для обработки')
            return True
        
        self.logger.info(f'Найдено профилей для обработки: {len(profiles)}')
        
        # Обрабатываем каждый профиль
        created_count = 0
        for profile in profiles:
            profile_id, profile_name, pharm = profile
            if self._process_profile_data(profile_id, profile_name, pharm):
                created_count += 1
        
        # Пакетная выгрузка всех созданных файлов
        if self.created_files:
            self._upload_all_files()
            self.logger.info(f'Пакетная выгрузка завершена. Создано файлов: {created_count}, выгружено на FTP: {len(self.created_files)}')
        else:
            self.logger.info('Нет файлов для выгрузки')
        
        return True

    def _process_single_profile_data(self, profile_id):
        """Обработка данных одного профиля"""
        try:
            # Получаем информацию о профиле
            profile_info = self.DB.get_sql(
                f"SELECT caption, DESCRIPTION FROM G$PROFILES where id={profile_id}"
            )
            
            if not profile_info:
                self.logger.error(f'Профиль {profile_id} не найден')
                return False
                
            profile_name, pharm = profile_info[0]
            return self._process_profile_data(profile_id, profile_name, pharm)
            
        except Exception as e:
            self.logger.error(f'Ошибка обработки профиля {profile_id}: {e}')
            return False

    def _process_profile_data(self, profile_id, profile_name, pharm):
        """Обработка данных конкретного профиля и создание CSV"""
        try:
            # Получаем данные
            val = {'profile_id': profile_id}
            data = self.DB.get_from_base(__name__, 'warebase', val)
            
            if not data or len(data) == 0:
                self.logger.warning(f'Нет данных для профиля {profile_id} ({pharm})')
                return False
            
            # Создаем CSV файл
            file_name = self.path + self._clean_filename(pharm)
            head = self.get_File(f'./modules/{__name__}/head/', 'warebase').split('\n')
            
            result = self.CSV.create_csv(
                filename=file_name, 
                data=data, 
                header=head, 
                profile_code=profile_name,
                delimeter=';', 
                encoding='utf-8', 
                decimal_separator='.'
            )
            
            if result != 0:
                full_file_path = file_name + '.csv'
                self.created_files.append(full_file_path)
                self.logger.info(f'Файл создан для профиля {profile_id}: {full_file_path}')
                return True
            else:
                self.logger.error(f'Ошибка создания файла для профиля {profile_id}')
                return False
                
        except Exception as e:
            self.logger.error(f'Ошибка обработки данных профиля {profile_id}: {e}')
            return False

    def _upload_all_files(self):
        """Пакетная выгрузка всех созданных файлов на FTP"""
        if not self.created_files:
            self.logger.warning('Нет файлов для пакетной выгрузки')
            return False
        
        self.logger.info(f'Начинаем пакетную выгрузку {len(self.created_files)} файлов на FTP')
        
        try:
            # Используем метод upload_files_FTP_batch для пакетной загрузки
            ftp = FTP_work(self.conf)
            results = ftp.upload_files_FTP_batch(self.created_files)
            
            # Анализируем результаты
            success_count = sum(1 for result in results if result == 1)
            failed_count = len(results) - success_count
            
            if failed_count == 0:
                self.logger.info(f'Все {success_count} файлов успешно выгружены на FTP')
                return True
            else:
                self.logger.warning(f'Выгружено {success_count} из {len(results)} файлов. Ошибок: {failed_count}')
                return False
                
        except Exception as e:
            self.logger.error(f'Ошибка пакетной выгрузки на FTP: {e}')
            return False

    def _get_profile_filter(self):
        """Возвращает SQL-условие для фильтрации профилей"""
        profiles_on = self.read_ini(self.conf, "PROFILES_ON", self.conf)
        profiles_off = self.read_ini(self.conf, "PROFILES_OFF", self.conf)
        return f"IN ({profiles_on})" if profiles_on else f"NOT IN ({profiles_off})"

    def _clean_filename(self, filename):
        """Очищает имя файла от недопустимых символов"""
        invalid_chars = '<>:"/\\|?*'
        for char in invalid_chars:
            filename = filename.replace(char, '_')
        return filename.strip()