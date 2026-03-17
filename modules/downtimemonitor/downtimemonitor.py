# Autor by Lander (c) 2024. Created for Standart-N LLT
import sys
import smtplib
import logging
from datetime import datetime
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import glob
import os

sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db

class Downtimemonitor(Db, System):
    def __init__(self, profile_id=None):
        super().__init__(module=__name__)
        self.DB = Db(module=__name__)
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        

       
        
        # Безопасное чтение настроек email
        self.smtp_server = self.read_ini(self.conf, 'SMTP_SERVER', self.conf)
        self.smtp_port = self.read_ini(self.conf, 'SMTP_PORT', self.conf) 
        self.email_user = self.read_ini(self.conf, 'EMAIL_USER', self.conf) 
        self.email_password = self.read_ini(self.conf, 'EMAIL_PASSWORD', self.conf)
        self.from_email =self.read_ini(self.conf, 'FROM_EMAIL', self.conf) 
        self.path_export= self.read_ini(self.conf, 'path_export', self.conf) 
        if self.path_export:
           self.existPath(self.path_export)
        to_emails_str = self.read_ini(self.conf, 'TO_EMAILS', self.conf) 
        self.to_emails = [email.strip() for email in to_emails_str.split(',')] if to_emails_str else []
        
        # Настройки периода для планировщика
        self.period_hours =self.read_ini(self.conf, 'PERIOD_HOUR', self.conf)  
        
        self.logger.info(f'Инициализация модуля мониторинга downtime')

    def _safe_get_config(self, key, default, type='str'):
        """Безопасное получение конфигурационных параметров"""
        try:
            value = self.read_ini(self.conf, key, self.conf, default)
            if value is None:
                return default
                
            if type == 'int':
                return int(value) if value else default
            elif type == 'bool':
                return bool(int(value)) if value else default
            else:
                return str(value) if value else default
                
        except Exception as e:
            self.logger.warning(f"Ошибка чтения параметра {key}: {e}, используем значение по умолчанию: {default}")
            return default

    def get_Data(self, profile_id=None):
        """Основной метод для выгрузки данных (интеграция с ExportProcessor)"""
        self.profile_id = profile_id
        self.logger.info("Запуск мониторинга проблемных аптек")
        
        try:
            # Очистка старых файлов
            self.cleanup_old_files()
            
            # Получение проблемных профилей
            profiles = self.get_problem_profiles()
            
            if profiles:
                # Попытка отправки email
                email_sent = self.send_email(profiles)
                
                # Сохранение в файл независимо от отправки email
                self.save_report_to_file(profiles)
                
                self.logger.info(f"Мониторинг завершен. Найдено проблем: {len(profiles)}")
                return True
            else:
                self.logger.info("Мониторинг завершен. Проблемных аптек не найдено")
                return True  # Возвращаем True даже если проблем нет - это нормально
            
        except Exception as e:
            self.logger.error(f"Ошибка мониторинга: {e}")
            return False

    def get_problem_profiles(self):
        """Получение списка проблемных профилей"""
        try:
            # Используем прямое обращение к процедуре UTPR_QUEUE_LOOK
            sql = """
            SELECT 
                PROFILE_ID,
                SPROFILE,
                CMNT,
                EXEVER,
                INSERTDT,
                MSECS,
                ENDFLAG,
                ENDTEXT,
                VIP
            FROM UTPR_QUEUE_LOOK(0)
            WHERE (ENDFLAG = -1 OR (ENDFLAG = 1 AND DATEDIFF(HOUR, INSERTDT, CURRENT_TIMESTAMP) > 8))
            """
            
            data = self.DB.get_sql(sql, res_dict=True)
            
            profiles = []
            if data:
                for row in data:
                    profile = self.process_profile_data(row)
                    if profile:
                        profiles.append(profile)
            
            self.logger.info(f"Найдено проблемных профилей: {len(profiles)}")
            return profiles
            
        except Exception as e:
            self.logger.error(f"Ошибка получения данных: {e}")
            return []

    def process_profile_data(self, row):
        """Обработка данных профиля"""
        try:
            status = "Неизвестный статус"
            downtime_text = ""
            
            endflag = self._safe_int(row.get('ENDFLAG'))
            insertdt = row.get('INSERTDT')
            
            if endflag == -1:
                status = "Ошибка загрузки пакета"
            elif endflag == 1 and insertdt:
                # Вычисляем время простоя
                hours_diff = self.calculate_downtime_hours(insertdt)
                if hours_diff > 1:
                    status = "Нет связи с сервером"
                    if hours_diff > 24:
                        days = int(hours_diff // 24)
                        hours = int(hours_diff % 24)
                        downtime_text = f"{days} дн {hours} ч"
                    else:
                        downtime_text = f"{int(hours_diff)} ч"
            
            # Пропускаем профили без проблем связи
            if "Нет связи" not in status and "Ошибка" not in status:
                return None
            
            return {
                'id': self._safe_int(row.get('PROFILE_ID')),
                'name': self.fix_encoding(row.get('SPROFILE', '')),
                'status': status,
                'last_connection': insertdt,
                'downtime': downtime_text,
                'comment': self.fix_encoding(row.get('CMNT', '')),
                'endflag': endflag
            }
            
        except Exception as e:
            self.logger.error(f"Ошибка обработки профиля: {e}")
            return None

    def _safe_int(self, value, default=0):
        """Безопасное преобразование в int"""
        try:
            if value is None:
                return default
            return int(value)
        except (ValueError, TypeError):
            return default

    def calculate_downtime_hours(self, last_connection):
        """Вычисление времени простоя в часах"""
        if not last_connection:
            return 0
        
        try:
            if isinstance(last_connection, str):
                # Пробуем разные форматы даты
                for fmt in ['%Y-%m-%d %H:%M:%S', '%d.%m.%Y %H:%M:%S', '%Y-%m-%d']:
                    try:
                        last_connection = datetime.strptime(last_connection, fmt)
                        break
                    except:
                        continue
            
            if isinstance(last_connection, datetime):
                diff = datetime.now() - last_connection
                return diff.total_seconds() / 3600  # часы
        except Exception as e:
            self.logger.debug(f"Ошибка расчета времени простоя: {e}")
        
        return 0

    def fix_encoding(self, text):
        """Исправление проблем с кодировкой"""
        if text is None:
            return ""
        
        if isinstance(text, str):
            return text
        
        if isinstance(text, bytes):
            try:
                return text.decode('windows-1251')
            except:
                try:
                    return text.decode('utf-8', errors='replace')
                except:
                    return str(text)
        
        return str(text)

    def generate_html_report(self, profiles):
        """Генерация HTML отчета"""
        if not profiles:
            return """
            <html>
            <head>
                <meta charset="UTF-8">
                <title>Отчет по аптекам</title>
            </head>
            <body>
                <h2>Отчет по аптекам без связи с сервером</h2>
                <p><strong>Дата формирования:</strong> {date}</p>
                <p style="color: green;">Нет аптек с проблемами связи.</p>
            </body>
            </html>
            """.format(date=datetime.now().strftime('%d.%m.%Y %H:%M:%S'))

        table_rows = ""
        for profile in profiles:
            status_color = "#ff0000" if "Нет связи" in profile['status'] else "#ff6600"
            last_conn = profile['last_connection']
            if isinstance(last_conn, datetime):
                last_conn = last_conn.strftime('%d.%m.%Y %H:%M:%S')
                
            table_rows += f"""
            <tr>
                <td>{profile['id']}</td>
                <td>{profile['name']}</td>
                <td style="color: {status_color};">{profile['status']}</td>
                <td>{last_conn}</td>
                <td style="color: #ff0000; font-weight: bold;">{profile['downtime']}</td>
                <td>{profile['comment']}</td>
            </tr>
            """

        html_template = """
        <html>
        <head>
            <meta charset="UTF-8">
            <title>Отчет по аптекам</title>
            <style>
                table {{
                    border-collapse: collapse;
                    width: 100%;
                    font-family: Arial, sans-serif;
                    font-size: 14px;
                }}
                th, td {{
                    border: 1px solid #ddd;
                    padding: 8px;
                    text-align: left;
                }}
                th {{
                    background-color: #f2f2f2;
                    font-weight: bold;
                }}
                tr:nth-child(even) {{
                    background-color: #f9f9f9;
                }}
            </style>
        </head>
        <body>
            <h2>Отчет по аптекам без связи с сервером</h2>
            <p><strong>Дата формирования:</strong> {date}</p>
            <p><strong>Количество проблемных аптек:</strong> {count}</p>
            <table>
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Название аптеки</th>
                        <th>Статус</th>
                        <th>Последнее соединение</th>
                        <th>Время простоя</th>
                        <th>Комментарий</th>
                    </tr>
                </thead>
                <tbody>
                    {table_rows}
                </tbody>
            </table>
            <br>
            <p><em>Это автоматическое сообщение. Пожалуйста, не отвечайте на него.</em></p>
        </body>
        </html>
        """

        return html_template.format(
            date=datetime.now().strftime('%d.%m.%Y %H:%M:%S'),
            count=len(profiles),
            table_rows=table_rows
        )

    def send_email(self, profiles):
        """Отправка email отчета с SSL/TLS"""
        if not self.email_user or not self.email_password:
            self.logger.warning("Email не настроен, пропускаем отправку")
            return False

        server = None
        try:
            self.logger.info("Подготовка к отправке email с SSL/TLS...")
            subject = f"Отчет по аптекам без связи с сервером - {datetime.now().strftime('%d.%m.%Y')}"
            html_content = self.generate_html_report(profiles)

            msg = MIMEMultipart()
            msg['From'] = self.from_email
            msg['To'] = ', '.join(self.to_emails)
            msg['Subject'] = subject
            msg['Content-Type'] = 'text/html; charset=utf-8'
            msg.attach(MIMEText(html_content, 'html', 'utf-8'))

            self.logger.info(f"Подключение к SMTP с SSL: {self.smtp_server}:{self.smtp_port}")
            
            # Используем SMTP_SSL для прямого SSL соединения
            server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port, timeout=30)
            
            # Отключаем проверку сертификата если нужно (для тестов)
            # server.context.check_hostname = False
            # server.context.verify_mode = ssl.CERT_NONE
            
            self.logger.info("SSL соединение установлено, аутентификация...")
            server.login(self.email_user, self.email_password)
            
            self.logger.info("Отправка сообщения...")
            server.send_message(msg)
            
            self.logger.info("Email успешно отправлен через SSL")
            return True

        except smtplib.SMTPConnectError as e:
            self.logger.error(f"Ошибка подключения к SMTP серверу: {e}")
            return False
        except smtplib.SMTPAuthenticationError as e:
            self.logger.error(f"Ошибка аутентификации: {e}")
            return False
        except Exception as e:
            self.logger.error(f"Ошибка отправки email: {e}")
            return False
        finally:
            if server:
                try:
                    server.quit()
                except:
                    pass

    def save_report_to_file(self, profiles):
        """Сохранение отчета в файл"""
        try:
            # Используем путь из BASE_CONF или текущую директорию
            export_path = self.path_export if self.path_export else './export/'
            os.makedirs(export_path, exist_ok=True)
            
            filename = f"{export_path}downtime_report_{datetime.now().strftime('%Y-%m-%d_%H-%M')}.html"
            html_content = self.generate_html_report(profiles)
            
            with open(filename, 'w', encoding='utf-8') as f:
                f.write(html_content)
            
            self.logger.info(f"Отчет сохранен в файл: {filename}")
            return filename
        except Exception as e:
            self.logger.error(f"Ошибка сохранения отчета в файл: {e}")
            return None

    def cleanup_old_files(self, days=7):
        """Очистка старых отчетов"""
        try:
            current_time = datetime.now()
            export_path = self.path_export if self.path_export else './export/'
            pattern = f"{export_path}downtime_report_*.html"
            
            deleted_count = 0
            for filepath in glob.glob(pattern):
                if os.path.isfile(filepath):
                    file_time = datetime.fromtimestamp(os.path.getmtime(filepath))
                    file_age = (current_time - file_time).days
                    
                    if file_age > days:
                        os.remove(filefilepath)
                        deleted_count += 1
                        self.logger.info(f"Удален старый файл: {filepath}")
            
            if deleted_count > 0:
                self.logger.info(f"Очистка завершена. Удалено файлов: {deleted_count}")
                
        except Exception as e:
            self.logger.error(f"Ошибка при очистке файлов: {e}")