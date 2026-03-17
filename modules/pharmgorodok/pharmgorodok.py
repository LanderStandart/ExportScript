#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json,sys,re
import glob
from datetime import datetime
from pathlib import Path
import smtplib
from email import encoders
from email.mime.text import MIMEText
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML

class Pharmgorodok(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.conf)
        self.existPath(self.path)

        self.date_start = self.read_ini(self.conf, 'DATE_START', self.conf)

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        suffix = '_g' if self.profile_id else ''
        # self.profile_id = self.profile_id if self.profile_id else '1'

        print(self.profile_id)
        self.file_name = self.path + self.read_ini(self.conf, 'COMPANYID', self.conf)
        print(self.file_name)

        if not self.date_start:
            self.date_start = datetime.now().strftime('%d.%m.%Y')

        val = {'profile_id': self.profile_id}
        sql_name = 'full'+suffix
        self.data = self.DB.get_from_base(__name__, sql_name, val)

        # СОЗДАЕМ ЭКЗЕМПЛЯР КЛАССА XML
        xml_creator = XML()

        attrib = {"ВерсияФормата": "2"}
        
        # ИСПОЛЬЗУЕМ ЭКЗЕМПЛЯР, А НЕ КЛАСС
        gl_root = xml_creator.add_root(root='Главный', attrib=attrib)
        root = gl_root

        # ВСЕ ВЫЗОВЫ ЧЕРЕЗ ЭКЗЕМПЛЯР
        Company = json.loads(self.read_ini(self.conf, 'COMPANY', self.conf).replace("'", '"'))
        attrib = {"ДатаВыгрузки": self.date_start,"ТипЦены": "Розничная","Организация": Company[self.profile_id]}
        main = xml_creator.add_element('Аптека', root,  attrib=attrib)

               
        for s in self.data:
            # attrib = {"sku": s[5]}
            offer = xml_creator.add_element('Товар', main)
            xml_creator.add_element('НаименованиеТовара', offer, data=s[0])
            xml_creator.add_element('УникальныйИдентификатор', offer, data=s[6])
            offer_detail = xml_creator.add_element('ДетальныеДанные', offer)
            xml_creator.add_element('Наименование', offer_detail, data=s[0])
            xml_creator.add_element('НаименованиеПолное', offer_detail, data=s[0])
            xml_creator.add_element('Артикул', offer_detail)
            xml_creator.add_element('КодНоменклатуры', offer_detail)
            xml_creator.add_element('УникальныйИдентификатор', offer_detail, data=s[6])
            xml_creator.add_element('ТипЦен', offer_detail, data='Розничная')
            xml_creator.add_element('ЕдиницаЦены', offer_detail, data='ТГ')
            xml_creator.add_element('БазоваяЕдиницаИзмерения', offer_detail, data='уп')
            xml_creator.add_element('ЕдиницЕдиницаХраненияОстатковаЦены', offer_detail, data='уп')
            xml_creator.add_element('СтранаПроисхождения', offer_detail, data=s[7])
            xml_creator.add_element('КоличествоОстатокВЕдиницеОстатка', offer_detail, data=s[9])
            xml_creator.add_element('Цена', offer_detail, data=s[1])


        # СОХРАНЕНИЕ ТОЖЕ ЧЕРЕЗ ЭКЗЕМПЛЯР
        exp_filename=f'{self.file_name}_{self.profile_id}.xml'
        xml_creator.save_file(root=gl_root, filename=exp_filename,xml_declaration=False)
        # FTP_work(self.conf).upload_FTP('./' + f'{self.file_name}.xml', extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True)
        adresat=self.read_ini(self.conf, 'EMAIL', self.conf).split(',')

        self.MailTo(exp_filename,adresat)


        
    def MailTo(self, filename, toemail):
        basename = f'{Path(filename).stem}.xml'
        from_addr = "pharmacom_almaty2@mail.ru"
        file_to_attach = filename
        to_emails = toemail
        
        msg = MIMEMultipart()
        msg["From"] = from_addr
        msg["Subject"] = Path(filename).stem
        msg["To"] = ", ".join(toemail)
        msg.attach(MIMEText(f"Выгрузка данных {Path(filename).stem}"))

        try:
            with open(file_to_attach, "rb") as fil:
                part = MIMEApplication(
                    fil.read(),
                    Name=basename
                )
            part['Content-Disposition'] = f'attachment; filename="{basename}"'
            msg.attach(part)
        except IOError as e:
            print(f"Ошибка при открытии файла вложения {file_to_attach}: {e}")
            return

        try:
            # ПОЛНОЕ SSL СОЕДИНЕНИЕ для mail.ru
            smtp = smtplib.SMTP_SSL('smtp.mail.ru', 465)  # Порт 465 для SSL
            # smtp = smtplib.SMTP_SSL('smtp.mail.ru', 587)  # Или порт 587 с SSL
            
            smtp.ehlo()
            smtp.login('pharmacom_almaty2@mail.ru', 'PXSdHmh7ggK1t6mFMEHc')
            smtp.sendmail(from_addr, to_emails, msg.as_string())
            print("Email успешно отправлен через SSL!")
        except smtplib.SMTPException as err:
            print(f'Ошибка отправки email: {err}')
            
            # Альтернативный вариант с обычным SMTP + starttls
            try:
                print("Пробуем альтернативный метод с STARTTLS...")
                smtp = smtplib.SMTP('smtp.mail.ru', 587)
                smtp.ehlo()
                smtp.starttls()  # Явно включаем STARTTLS
                smtp.ehlo()  # Повторный ehlo после starttls
                smtp.login('pharmacom_almaty2@mail.ru', 'PXSdHmh7ggK1t6mFMEHc')
                smtp.sendmail(from_addr, to_emails, msg.as_string())
                print("Email успешно отправлен через STARTTLS!")
            except Exception as err2:
                print(f'Ошибка при альтернативной отправке: {err2}')
                raise err2
        finally:
            if 'smtp' in locals():
                smtp.quit()
        
       