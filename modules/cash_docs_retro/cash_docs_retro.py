#  Autor by Lander (c) 2021. Created for Standart-N LLT
import json
import glob
import sys
# ИСПРАВЛЕНИЕ 1: Импортируем date напрямую
from datetime import datetime, date
from calendar import calendar, monthrange
sys.path.insert(0, "./engine")
from system import System
from ftp import FTP_work
from firebirdsql import Db
from CSV import CSV_File


class Cash_Docs_Retro(Db, System):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger.info(f'Init...{__name__}')
        self.DB = Db()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        
        try:
            self.default_year = int(self.read_ini(self.conf, 'DEFAULT_YEAR', self.conf) or 2021)
        except (ValueError, TypeError):
            self.default_year = 2021
            self.logger.warning(f"Could not parse DEFAULT_YEAR from config, using default: {self.default_year}")

        self.default_month_str = self.read_ini(self.conf, 'DEFAULT_MONTH', self.conf)

        #INVOICE
        self.invoice_path = self.read_ini(self.conf, 'INVOICE_PATH', self.conf)
        self.existPath(self.invoice_path)
        #CASH_DOCS
        self.cash_docs_path = self.read_ini(self.conf, 'CASH_DOCS_PATH', self.conf)
        self.existPath(self.cash_docs_path)

        self.logger.info(f'Finish Init...{__name__}')

    @staticmethod
    def get_month_ranges(year):
        """
        Генерирует список кортежей с диапазонами дат для каждого месяца года.
        """
        month_ranges = []
        for month in range(1, 13):
            # ИСПРАВЛЕНИЕ 2: Используем напрямую класс date
            first_day = date(year, month, 1)
            _, last_day_num = monthrange(year, month)
            last_day = date(year, month, last_day_num)
            month_ranges.append((first_day, last_day))
        return month_ranges    

    def get_Data(self, year=None, month=None, profile_id=None):
        """
        Основной метод для получения данных.
        """
        self.profile_id=profile_id
        # 1. Определяем год и месяц для обработки
        proc_year = year if year is not None else self.default_year
        
        # Добавим проверку на всякий случай
        if not isinstance(proc_year, int) or proc_year <= 0:
            self.logger.error(f"Invalid year for processing: {proc_year}. Must be a positive integer.")
            return

        proc_month = None
        if month is not None:
            try:
                proc_month = int(month)
                if not 1 <= proc_month <= 12:
                    raise ValueError("Month must be between 1 and 12.")
            except (ValueError, TypeError) as e:
                self.logger.error(f"Invalid month value provided: {month}. It must be an integer between 1 and 12. Error: {e}")
                return
        elif self.default_month_str and self.default_month_str.isdigit():
            proc_month = int(self.default_month_str)

        # 2. Генерируем диапазоны дат для обработки
        if proc_month is not None:
            self.logger.info(f"Processing single month: {proc_month}/{proc_year}")
            # ИСПРАВЛЕНИЕ 2: Используем напрямую класс date
            first_day = date(proc_year, proc_month, 1)
            _, last_day_num = monthrange(proc_year, proc_month)
            last_day = date(proc_year, proc_month, last_day_num)
            ranges = [(first_day, last_day)]
        else:
            self.logger.info(f"Processing whole year: {proc_year}")
            ranges = self.get_month_ranges(proc_year)

        # # 3. Основной цикл получения и сохранения данных
        # task = 'invoice'
        # head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        
        # for first, last in ranges:
        #     val = {'start_date': first.strftime('%d.%m.%Y'),'profile_id': self.profile_id,}
        #     self.logger.info(f"Fetching data for period starting: {val['start_date']}")
            
        #     data = self.DB.get_from_base(__name__, task, val, profile='_g')

        #     filename = f'{self.invoice_path}prihod_docs_exchange_{last.strftime("%d.%m.%Y")}_itog.csv'
        #     CSV_File().create_csv(filename, data, header=head, ext='', delimeter=';')
        #     self.logger.info(f"Successfully created file: {filename}")

        # #GET CASH_DOCS (закомментировано, как в оригинале)
        # ...#GET CASH_DOCS
        task = 'cash_docs'
        head = self.get_File(f'./modules/{__name__}/head/', task).split('\n')
        
        for first, last in ranges:
            val = {'start_date': first.strftime('%d.%m.%Y'),'profile_id': self.profile_id,}
            self.logger.info(f"Fetching data for period starting: {val['start_date']}")
            
            data = self.DB.get_from_base(__name__, task, val, profile='_g')
            
            filename = f'{self.cash_docs_path}cash_docs_exchange_{last.strftime("%d.%m.%Y")}_itog.csv'
            CSV_File().create_csv(filename, data, header=head, ext='', delimeter=';')
            self.logger.info(f"Successfully created file: {filename}")


