# Autor by Lander (c) 2021. Created for Standart-N LLT
import datetime
import json
from engine.system import System
from engine.firebirdsql import Db
from engine.CSV import CSV_File
from engine.sftp import SFTPHandler

class Wolt(Db, System):
    def __init__(self):
        super().__init__(module=__name__)
        self.CSV_File = CSV_File()
        self.DB = Db()
        self.path_ini = __name__
        
        # Получаем конфиг как словарь
        sections = __name__.upper()
        self.conf = self._get_sftp_config()
        self.nac = self.read_ini(sections,'NAC',sections)
        self.group = self.read_ini(sections,'GROUP',sections)
        self.weight_group = self.read_ini(sections,'WEIGHT_GROUP',sections)
        self.venue_id = self.read_ini(sections,'VENUE_ID',sections)
        self.path = f'./export/{__name__}/'
        self.period = ''
        self.existPath(self.path)

        self.LAST_RUN_FLAG_FILE = 'last_full_export_date.flag'
        
        # Инициализация SFTP клиента
        self.sftp_client = None
        if self._use_sftp():
            self.sftp_client = SFTPHandler(self.conf)
            self.logger.info("SFTP client initialized")

    def _is_first_run_today(self):
        """Проверяет, была ли сегодня уже полная выгрузка."""
        today_str = datetime.date.today().isoformat()  # Получаем дату в формате 'YYYY-MM-DD'
        
        try:
            with open(self.LAST_RUN_FLAG_FILE, 'r') as f:
                last_run_date = f.read().strip()
            # Если дата в файле совпадает с сегодняшней, это не первый запуск
            return last_run_date != today_str
        except FileNotFoundError:
            # Если файла нет, это точно первый запуск за день
            return True
        
    def _mark_as_run_today(self):
        """Записывает текущую дату в файл-флаг."""
        today_str = datetime.date.today().isoformat()
        try:
            with open(self.LAST_RUN_FLAG_FILE, 'w') as f:
                f.write(today_str)
            self.logger.info(f"Updated last run flag with date: {today_str}")
        except IOError as e:
            self.logger.error(f"Failed to write to flag file: {e}")

    def _get_sftp_config(self):
        """Возвращает конфиг SFTP как словарь"""
        section = __name__.upper()
        self.logger.info(f"Loading SFTP configuration from section: {section}")
        return {
            'SFTP_HOST': self.read_ini(section, 'SFTP_HOST', section),
            'SFTP_PORT': self.read_ini(section, 'SFTP_PORT', section) or '22',
            'SFTP_USER': self.read_ini(section, 'SFTP_USER', section),
            'SSH_KEY_PATH': self.read_ini(section, 'SSH_KEY_PATH', section),
            'PASSPHRASE': self.read_ini(section, 'PASSPHRASE', section) or None,
            'SFTP_REMOTE_PATH': self.read_ini(section, 'SFTP_REMOTE_PATH', section) or '.',
            'USE_SFTP': self.read_ini(section, 'USE_SFTP', section) or '0'
        }

    def _use_sftp(self):
        """Определяет, использовать ли SFTP"""
        use_sftp = self.conf.get('USE_SFTP') == '1'
        self.logger.info(f"USE_SFTP flag is set to: {use_sftp}")
        return use_sftp

    def _upload_file(self, filename,subfolder=None):
        """Универсальный метод загрузки файла (FTP/SFTP)"""
        self.logger.info(f"Starting file upload process for: {filename}")
        
        if self._use_sftp():
            self.logger.info('Using SFTP for file transfer')
            if self.sftp_client:
                remote_path = subfolder
                self.logger.info(f"Attempting to upload {filename} to remote path: {remote_path}")
                result = self.sftp_client.upload_file(filename, remote_path)
                if result:
                    self.logger.info(f"Successfully uploaded {filename} to SFTP server")
                else:
                    self.logger.error(f"Failed to upload {filename} to SFTP server")
                return result
            else:
                self.logger.error("SFTP client not initialized")
                return False
        else:
            self.logger.info("SFTP is disabled in configuration")
            return False

    def _build_remote_path(self, folder_name):
        """Build full remote upload path for common and profile exports."""
        venue_id = self._get_venue_id()
        if self.profile_id and venue_id:
            return f'/{venue_id}/{folder_name}'
        if self.profile_id:
            return f'/{folder_name}'

        base_remote_path = (self.conf.get('SFTP_REMOTE_PATH') or '.').rstrip('/')
        return f'{base_remote_path}/{folder_name}'

    def _get_venue_id(self):
        """Resolve venue_id from config string or mapping by profile_id."""
        if not self.venue_id:
            return None

        if not self.profile_id:
            return self.venue_id

        try:
            venue_map = json.loads(self.venue_id)
        except (TypeError, ValueError):
            return self.venue_id

        if isinstance(venue_map, dict):
            return venue_map.get(str(self.profile_id)) or venue_map.get(self.profile_id)

        return self.venue_id

    def get_Data(self, profile_id=None):
        self.logger.info("Starting data export process")
        self.profile_id = profile_id
        suffix = '_g' if self.profile_id else ''


        # Обработка inventory_updates
        if self._is_first_run_today():
            val = {'nac': self.nac, 'group': self.group, 'weight_group': self.weight_group,'profile_id':self.profile_id}
        else:
            val = {'nac': self.nac, 'group': self.group, 'weight_group': self.weight_group,'period':self.period,'profile_id':self.profile_id}

        task = 'inventory_updates'
        self.logger.info(f"Processing {task} data")

        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        
        data = self.DB.get_from_base(__name__, task, val=val) if self.profile_id else self.DB.get_from_base(__name__, task, profile=suffix, val=val)
        filename = f'{self.path}/{task}'
        self.logger.info(filename)
        self.CSV_File.create_csv(filename, data, head)
        self._upload_file(f'{filename}.csv', subfolder=self._build_remote_path('INVENTORY_UPDATE_CSV'))

        # Обработка price_updates
        if self._is_first_run_today():
            val = {'nac': self.nac, 'group': self.group,'profile_id':self.profile_id}
        else:
            val = {'nac': self.nac, 'group': self.group,'period':self.period,'profile_id':self.profile_id}
            
        task = 'price_updates'
        self.logger.info(f"Processing {task} data")
        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        
        data = self.DB.get_from_base(__name__, task, val=val) if self.profile_id else self.DB.get_from_base(__name__, task, profile=suffix, val=val)
        filename = f'{self.path}/{task}'
        self.CSV_File.create_csv(filename, data, head)
        self._upload_file(f'{filename}.csv', subfolder=self._build_remote_path('ITEM_UPDATE_CSV'))

    def close(self):
        """Explicitly close SFTP resources before interpreter shutdown."""
        if hasattr(self, 'sftp_client') and self.sftp_client:
            try:
                self.sftp_client.disconnect()
            except Exception:
                pass
            finally:
                self.sftp_client = None

    def __del__(self):
        pass
