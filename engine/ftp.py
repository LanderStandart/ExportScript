pass#  Autor by Lander (c) 2021. Created for Standart-N LLT
#Выгрузка на ФТП
import ftplib
from ftplib import FTP,FTP_TLS
from system import System
import os.path,pathlib
from tqdm import tqdm

class FTP_work(System):
    def __init__(self,sections,user=None,passw=None):
        super().__init__(module=__name__)
        self.sections = sections
        self.host = self.read_ini(self.sections, 'FTP_HOST',sections)
        self.port = int(self.read_ini(self.sections, 'FTP_PORT',sections))
        self.ftp_user = user if user else self.read_ini(self.sections, 'FTP_USER',sections)
        self.ftp_password = passw if passw else self.read_ini(self.sections, 'FTP_PASSWORD',sections)
        self.status = self.read_ini(self.sections, 'STATUS',sections)


    def upload_FTP(self, file_name, isbynary=None, extpath=None, rename=None):
        self.file_name = pathlib.Path(file_name)
        self.logger.info(f'Проверка файла: {self.file_name}')
        
        # Проверка существования файла
        if not self.file_name.exists():
            self.logger.error(f'Файл не найден: {self.file_name}')
            return 0
        
        # Проверка что это файл, а не директория
        if not self.file_name.is_file():
            self.logger.error(f'Указанный путь не является файлом: {self.file_name}')
            return 0
        
        # Проверка размера файла (не пустой ли)
        if self.file_name.stat().st_size == 0:
            self.logger.warning(f'Файл пустой: {self.file_name}')
            # Можно добавить return 0 если не хотим отправлять пустые файлы
            # return 0

        if self.status == '1':
            self.isbynary = isbynary
            try:
                self.logger.info(f'Connect to FTP - {self.host}:{self.port} for Upload {self.file_name}')
                
                try:
                    f_obj = open(self.file_name, 'rb')
                except Exception as Error:
                    Err = Error.args
                    Errs = Err[0].split('- ')
                    self.logger.error(''.join(str(Err)))
                    return 0

                filesize = os.path.getsize(self.file_name)
                ext_filename = pathlib.Path(self.file_name).name

                self.logger.info(f'Connect to FTP - {self.host}:{self.port} for Upload {ext_filename}')

                try:
                    ftp = FTP()
                    ftp.encoding = 'utf-8'
                    self.logger.info(f'Connect to FTP- {self.host}:{self.port}')
                    ftp.connect(self.host, self.port, timeout=10)
                    ftp.login(self.ftp_user, self.ftp_password)
                except Exception as e:
                    self.logger.error(f'Нет Связи с ФТП файл {self.file_name} не выгружен: {e}')
                    f_obj.close()
                    return 0

                if extpath:
                    try:
                        ftp.cwd(str(extpath))
                    except Exception as e:
                        self.logger.error(f'Ошибка смены директории на FTP: {e}')
                        ftp.quit()
                        f_obj.close()
                        return 0
                        
                self.logger.info('Upload:' + ext_filename)

                try:
                    if self.isbynary:
                        with tqdm(unit='blocks', unit_scale=True, leave=False, miniters=1, desc='Uploading......',
                                total=filesize) as tqdm_instance:
                            ftp.storbinary('STOR ' + ext_filename, f_obj, 2048,
                                        callback=lambda sent: tqdm_instance.update(len(sent)))
                    else:
                        with tqdm(unit='blocks', unit_scale=True, leave=False, miniters=1, desc='Uploading......',
                                total=filesize) as tqdm_instance:
                            ftp.storlines('STOR ' + ext_filename, f_obj,
                                        callback=lambda sent: tqdm_instance.update(len(sent)))
                            
                except Exception as e:
                    self.logger.error(f'Ошибка загрузки файла на FTP: {e}')
                    ftp.quit()
                    f_obj.close()
                    return 0

                if rename:
                    try:
                        ftp.rename(fromname=ext_filename, toname=os.path.splitext(ext_filename)[0] + '.zip')
                    except Exception as e:
                        self.logger.error(f'Ошибка переименования файла на FTP: {e}')
                        # Не прерываем выполнение, т.к. файл уже загружен

                ftp.quit()
                f_obj.close()
                
            except Exception as Error:
                Err = Error.args
                self.logger.error(f'Ошибка при загрузке на FTP: {Error}')
                try:
                    ftp.quit()
                except:
                    pass
                try:
                    f_obj.close()
                except:
                    pass
                return 0
            else:
                self.logger.info(f'Файл {ext_filename} успешно загружен на FTP')
                return 1
        else:
            self.logger.info(str(self.host) + ':' + str(self.port))
            ext_filename = os.path.basename(self.file_name)
            self.logger.info(ext_filename)
            self.logger.warning('FTP:Тестовый режим выгрузка отключена')
            return 1
    
    def upload_files_FTP_batch(self, file_list, isbynary=None, extpath=None, rename=None):
        """
        Загружает список файлов на FTP в одном соединении (более эффективно)
        """
        if self.status != '1':
            self.logger.warning('FTP:Тестовый режим выгрузка отключена')
            return [1] * len(file_list)
        
        # Предварительная проверка всех файлов
        valid_files = []
        for file_name in file_list:
            file_path = pathlib.Path(file_name)
            if not file_path.exists():
                self.logger.error(f'Файл не найден: {file_path}')
            elif not file_path.is_file():
                self.logger.error(f'Указанный путь не является файлом: {file_path}')
            elif file_path.stat().st_size == 0:
                self.logger.warning(f'Файл пустой: {file_path}')
                valid_files.append(file_name)  # Все равно добавляем, но с предупреждением
            else:
                valid_files.append(file_name)
        
        if not valid_files:
            self.logger.error('Нет валидных файлов для загрузки')
            return [0] * len(file_list)
        
        results = []
        
        try:
            ftp = FTP()
            ftp.encoding = 'utf-8'
            self.logger.info(f'Connect to FTP- {self.host}:{self.port}')
            ftp.connect(self.host, self.port, timeout=10)
            ftp.login(self.ftp_user, self.ftp_password)
            
            if extpath:
                try:
                    ftp.cwd(str(extpath))
                except Exception as e:
                    self.logger.error(f'Ошибка смены директории на FTP: {e}')
                    ftp.quit()
                    return [0] * len(file_list)
            
            for file_name in valid_files:
                try:
                    file_path = pathlib.Path(file_name)
                    ext_filename = file_path.name
                    
                    self.logger.info(f'Uploading: {ext_filename}')
                    
                    with open(file_path, 'rb') as f_obj:
                        filesize = os.path.getsize(file_name)
                        
                        if isbynary:
                            with tqdm(unit='blocks', unit_scale=True, leave=False, miniters=1, 
                                    desc=f'Uploading {ext_filename}', total=filesize) as tqdm_instance:
                                ftp.storbinary('STOR ' + ext_filename, f_obj, 2048,
                                            callback=lambda sent: tqdm_instance.update(len(sent)))
                        else:
                            with tqdm(unit='blocks', unit_scale=True, leave=False, miniters=1,
                                    desc=f'Uploading {ext_filename}', total=filesize) as tqdm_instance:
                                ftp.storlines('STOR ' + ext_filename, f_obj,
                                            callback=lambda sent: tqdm_instance.update(len(sent)))
                    
                    if rename:
                        try:
                            ftp.rename(fromname=ext_filename, toname=os.path.splitext(ext_filename)[0] + '.zip')
                        except Exception as e:
                            self.logger.error(f'Ошибка переименования файла на FTP: {e}')
                    
                    results.append(1)
                    self.logger.info(f'{ext_filename} - Uploaded successfully')
                    
                except Exception as error:
                    self.logger.error(f'Ошибка при загрузке {file_name}: {error}')
                    results.append(0)
            
            ftp.quit()
            
        except Exception as error:
            self.logger.error(f'Ошибка соединения с FTP: {error}')
            results = [0] * len(valid_files)
        
        # Добавляем нули для пропущенных файлов
        final_results = []
        file_idx = 0
        for file_name in file_list:
            if file_name in valid_files:
                final_results.append(results[file_idx])
                file_idx += 1
            else:
                final_results.append(0)
        
        return final_results   

    def sinhro(self,REMOTE_FOLDER,LOCAL_FOLDER):
        if self.status == '1':
            try:

                server = FTP(self.host)
                server.login(self.ftp_user,self.ftp_password)
                server.set_pasv(True)

                server.cwd(REMOTE_FOLDER)
                os.chdir(LOCAL_FOLDER)

                remote_files = set(server.nlst())
                l = set(os.listdir(os.curdir))

                local_files = set(filter(lambda x:'NAME' in x,l))
                trasfer = local_files - remote_files
                print(len(trasfer))
                # exit()
                for local_file in trasfer:

                   self.logger.info(local_file)

                   server.storbinary('STOR ' + local_file, open(local_file, 'rb'))
                server.close()
            except ftplib.all_errors as Error:
                Err = Error.args
                Errs = Err[0].split('- ')
                self.logger.error(''.join(str(Err)))
                ftp.quit()
            else:
                self.logger.info(f'{local_file}-Загружен OK!')

        else:
            self.logger.info(str(self.host) +':'+ str(self.port))
            self.logger.warning('FTP:Тестовый режим выгрузка отключена')



