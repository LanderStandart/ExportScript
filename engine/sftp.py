from pathlib import Path
from engine.system import System
import paramiko, os, sys
from tqdm import tqdm
from paramiko import SSHClient, SFTPClient

class SFTPHandler(System):
    def __init__(self, config_dict):
        """Принимает словарь с конфигурацией"""
        module = 'SFTP'
        super().__init__(module=module)
        self.config = config_dict
        self.ssh = None
        self.sftp = None
        
        self.logger.info("Initializing SFTPHandler with provided configuration")
        
        # Проверка обязательных параметров
        required = ['SFTP_HOST', 'SFTP_USER', 'SSH_KEY_PATH']
        for param in required:
            if not self.config.get(param):
                error_msg = f"Missing required SFTP parameter: {param}"
                self.logger.error(error_msg)
                raise ValueError(error_msg)
        
        # Параметры подключения
        self.host = self.config['SFTP_HOST']
        self.port = int(self.config.get('SFTP_PORT', 22))
        self.username = self.config['SFTP_USER']
        self.private_key_path = self.config['SSH_KEY_PATH']
        self.passphrase = self.config.get('PASSPHRASE')
        self.remote_path = self.config.get('SFTP_REMOTE_PATH', '.')
        
        self.logger.info(f"Configured to connect to {self.username}@{self.host}:{self.port}")

    def _get_app_base_dir(self):
        """Return the application base directory for relative paths."""
        if getattr(sys, 'frozen', False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parent.parent

    def _resolve_private_key_path(self):
        """Resolve SSH key path for source and packaged app."""
        key_path = Path(os.path.expanduser(self.private_key_path))
        if not key_path.is_absolute():
            key_path = self._get_app_base_dir() / key_path
        return key_path.resolve()

    def connect(self):
        """Устанавливаем соединение с SFTP сервером"""
        self.logger.info("Attempting to establish SFTP connection")
        
        try:
            self.ssh = paramiko.SSHClient()
            self.ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
            self.logger.info("SSH client initialized")
            
            # Загружаем приватный ключ
            key_path = self._resolve_private_key_path()
            self.logger.info(f"Loading private key from {key_path}")
            private_key = paramiko.RSAKey.from_private_key_file(
                filename=str(key_path),
                password=self.passphrase
            )
            
            self.logger.info(f"Connecting to {self.host}:{self.port} as {self.username}")
            self.ssh.connect(
                hostname=self.host,
                port=self.port,
                username=self.username,
                pkey=private_key,
                timeout=10
            )
            
            self.sftp = self.ssh.open_sftp()
            self.logger.info("SFTP connection established successfully")
            return True
            
        except Exception as e:
            error_msg = f"SFTP connection failed: {str(e)}"
            self.logger.error(error_msg)
            self.disconnect()
            return False

    def upload_file(self, local_path, remote_path=None):
        """Загружает файл на SFTP сервер"""
        self.logger.info(f"Starting upload of {local_path}")
        
        if not self.sftp:
            self.logger.warning("No active SFTP connection, attempting to connect")
            if not self.connect():
                self.logger.error("Cannot upload file - no SFTP connection")
                return False

        try:
            remote_path = remote_path or self.remote_path
            remote_file = f"{remote_path}/{os.path.basename(local_path)}"
            
            self.logger.info(f"Local file: {local_path}")
            self.logger.info(f"Remote destination: {remote_file}")
            
            # Проверяем существование локального файла
            if not os.path.exists(local_path):
                error_msg = f"Local file not found: {local_path}"
                self.logger.error(error_msg)
                raise FileNotFoundError(error_msg)
            
            # Создаем директорию если нужно
            self._ensure_remote_path(remote_path)
            
            # Загружаем файл с прогресс-баром
            filesize = os.path.getsize(local_path)
            self.logger.info(f"File size: {filesize} bytes")
            
            with tqdm(total=filesize, unit='B', unit_scale=True, 
                     desc=f"Uploading {os.path.basename(local_path)}") as pbar:
                
                def callback(sent_bytes, total_bytes):
                    pbar.update(sent_bytes - pbar.n)
                
                self.logger.info("Starting file transfer")
                self.sftp.put(local_path, remote_file, callback=callback)
            
            self.logger.info(f"File {local_path} successfully uploaded to {remote_file}")
            return True
            
        except Exception as e:
            error_msg = f"File upload failed: {str(e)}"
            self.logger.error(error_msg)
            return False

    def _ensure_remote_path(self, path):
        """Рекурсивно создает директории на сервере"""
        self.logger.info(f"Ensuring remote path exists: {path}")
        
        try:
            self.sftp.chdir(path)
            self.logger.info(f"Remote path {path} already exists")
        except IOError:
            dirs = path.split('/')
            current = ''
            for dir in dirs:
                if not dir:
                    continue
                current += f'/{dir}'
                try:
                    self.sftp.chdir(current)
                    self.logger.debug(f"Changed to directory: {current}")
                except:
                    self.logger.info(f"Creating directory: {current}")
                    self.sftp.mkdir(current)
                    self.sftp.chdir(current)

    def disconnect(self):
        """Закрывает соединение"""
        self.logger.info("Closing SFTP connection")
        try:
            if self.sftp:
                self.sftp.close()
                self.logger.info("SFTP channel closed")
            if self.ssh:
                self.ssh.close()
                self.logger.info("SSH connection closed")
        except Exception as e:
            self.logger.error(f"Error while disconnecting: {str(e)}")
        finally:
            self.sftp = None
            self.ssh = None
            self.logger.info("SFTP handler resources cleaned up")
