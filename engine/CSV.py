# Autor by Lander (c) 2021. Created for Standart-N LLT
# Создание CSV
import sys
import csv
import locale
try:
    from engine.system import System
except ImportError:
    sys.path.insert(0, ".")
    from system import System

class CSV_File(System):
    def __init__(self):
        super().__init__(module=__name__)

    def _clean_value(self, value, target_encoding='cp1251'):
        """
        Очистка значения для записи в CSV.
        Удаляет переносы строк, табуляцию, пробелы и исправляет кодировку.
        """
        if value is None:
            return ''
        
        # 1. Приводим к строке
        s = str(value)
        
        # 2. Заменяем переносы строк и табуляцию на пробелы
        # (CSV не любит переносы строк внутри одной ячейки)
        s = s.replace('\r', ' ').replace('\n', ' ').replace('\t', ' ')
        
        # 3. Удаляем пробелы по краям
        s = s.strip()
        
        # 4. Проверяем кодировку (для UTF-8 -> CP1251)
        # Если строка содержит символы, которые нельзя записать в целевую кодировку,
        # попытаемся перекодировать их (грубая попытка исправить "кракозябры")
        try:
            # Проверяем, можно ли закодировать в целевую кодировку
            s.encode(target_encoding)
        except (UnicodeDecodeError, UnicodeEncodeError):
            try:
                # Если кодировка отличается (например, пришли UTF-8, а надо CP1251)
                s = s.encode('utf-8').decode(target_encoding, errors='replace')
            except:
                # Если совсем беда, просто заменяем проблемные символы на ?
                s = s.encode(target_encoding, errors='replace').decode(target_encoding)
        
        return s

    def create_csv(self, filename, data, header=None, profile_code=None, 
                  delimeter=';', decimal_separator=',', encoding='cp1251', 
                  quotechar="'", ext='.csv', dialect='excel', quota=None,
                  decimal_places=None, replace_chars=None):
        """
        Создание CSV файла с расширенными возможностями форматирования
        """
        self.filename = filename
        self.data = data
        self.header = header
        self.profile_code = profile_code
        self.delimeter = delimeter
        self.decimal_separator = decimal_separator
        self.quotechar = quotechar
        self.encoding = encoding
        self.ext = ext
        self.dialect = dialect
        self.quota = quota
        self.decimal_places = decimal_places
        self.replace_chars = replace_chars or {}

        res_row = []
        self.logger.info('Create File:' + self.filename + self.ext)
        
        try:
            with open(self.filename + self.ext, 'w', newline='', encoding=self.encoding) as f:
                writer = csv.writer(f, dialect=self.dialect, delimiter=self.delimeter, 
                                  escapechar='~', quotechar=self.quotechar)
                row_count = 0
                
                # --- ЗАПИСЬ ЗАГОЛОВКА С ОЧИСТКОЙ ---
                if self.header is not None:
                    clean_header = [self._clean_value(h, self.encoding) for h in self.header]
                    writer.writerow(clean_header)
                
                # --- ЗАПИСЬ ДАННЫХ ---
                for row in self.data:
                    if self.profile_code is not None:
                        row = [self.profile_code] + row
                    
                    processed_row = []
                    for idx, value in enumerate(row):
                        
                        # Базовая проверка на None
                        if value is None:
                            processed_value = ''
                        
                        # Если это число
                        elif isinstance(value, (int, float)):
                            # Округление (ИСПРАВЛЕНО: было decimal_points, стало decimal_places)
                            if self.decimal_places is not None:
                                value = round(value, self.decimal_places)
                            
                            # Преобразуем число в строку с нужным разделителем
                            str_value = str(value)
                            if self.decimal_separator == ',' and '.' in str_value:
                                str_value = str_value.replace('.', ',')
                            elif self.decimal_separator == '.' and ',' in str_value:
                                str_value = str_value.replace(',', '.')
                            processed_value = str_value
                        
                        # Если это строка или что-то другое
                        else:
                            # ПРИМЕНЯЕМ ОЧИСТКУ КОДИРОВКИ И СИМВОЛОВ
                            processed_value = self._clean_value(value, self.encoding)
                        
                        # Замена символов в указанных колонках
                        if idx in self.replace_chars:
                            for old_char, new_char in self.replace_chars[idx].items():
                                processed_value = processed_value.replace(old_char, new_char)
                        
                        processed_row.append(processed_value)
                    
                    # Применение кавычек если нужно
                    if self.quota:
                        for y in self.quota:
                            if y < len(processed_row):
                                if processed_row[y] is None or processed_row[y] == ' ':
                                    processed_row[y] = ''
                                processed_row[y] = str(processed_row[y]).replace("'", "")
                                processed_row[y] = '"' + str(processed_row[y]) + '"'
                    
                    writer.writerow(processed_row)
                    row_count += 1
                
                status = f'Created a file {self.filename}{self.ext} encoding - {self.encoding} containing {row_count} rows'
                if self.decimal_places is not None:
                    status += f', numbers rounded to {self.decimal_places} decimal places'
                if self.replace_chars:
                    status += f', character replacement applied in columns: {list(self.replace_chars.keys())}'
                
        except Exception as e:
            self.logger.error(f'Error creating CSV: {str(e)}')
            return 0
        else:
            return status
