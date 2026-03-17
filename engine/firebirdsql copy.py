
from engine.system import System
import fdb, sys
import csv
from functools import wraps

class Db(System):
    def __init__(self, host=None, database=None, module=''):
        if module == '__name__':
            module = 'DBSystem'
        super().__init__(module=module)

        section = 'BASE_CONF'
        self.host = self.read_ini(section, 'HOST') if not host else host
        self.database = self.read_ini(section, 'PATH') if not database else database
        self.conn = None
        self.curs = None
        self._connect()
        self.logger.info(f"Инициализация класса Db для модуля: {module}")

    def _connect(self, retries=3, delay=5):
        """Устанавливает соединение с базой данных с возможностью повторных попыток"""
        for attempt in range(retries):
            try:
                self.conn = fdb.connect(
                    host=self.host,
                    database=self.database,
                    user='sysdba',
                    password='masterkey'
                )
                self.curs = self.conn.cursor()
                # Проверяем соединение простым запросом
                self.curs.execute("SELECT 1 FROM RDB$DATABASE")
                return
            except fdb.Error as e:
                if attempt == retries - 1:
                    self.logger.error(f"Не удалось подключиться к базе после {retries} попыток")
                    raise
                self.logger.warning(f"Попытка подключения {attempt + 1} не удалась. Повтор через {delay} сек...")
                time.sleep(delay)
                # Закрываем соединение, если оно было частично установлено
                if self.conn:
                    try:
                        self.conn.close()
                    except:
                        pass
    
    def _reconnect_on_failure(func):
        """Декоратор для автоматического переподключения при ошибках"""
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            retries = 3
            delay = 5
            for attempt in range(retries):
                try:
                    return func(self, *args, **kwargs)
                except (fdb.Error, fdb.DatabaseError) as e:
                    error_msg = str(e)
                    if 'Error reading data from the connection' in error_msg or attempt == retries - 1:
                        self.logger.warning(f"Ошибка соединения (попытка {attempt + 1}/{retries}): {error_msg}")
                        try:
                            if self.conn:
                                self.conn.close()
                        except:
                            pass
                        self._connect()
                        if attempt == retries - 1:
                            self.logger.error("Все попытки переподключения исчерпаны")
                            raise
                        time.sleep(delay)
                    else:
                        raise
        return wrapper

    @_reconnect_on_failure
    def get_sql(self, sql, where=None, commit=None, res_dict=None,show=None):
        """Выполняет SQL-запрос с обработкой ошибок"""
        full_sql = sql + (' ' + where if where else '')
        if show:
            self.logger.info(f"Выполняем запрос:\n{full_sql}")

        #self.logger.info(f"Выполняем запрос:\n{full_sql}")
        
        try:
            query = self.curs.execute(full_sql)
        except fdb.Error as e:
            self._handle_sql_error(e, full_sql)
            return None

        # Получаем имена колонок
        names = [col[0] for col in query.description] if query.description else []
        result = []
        
        try:
            # Читаем данные порциями для больших результатов
            while True:
                rows = query.fetchmany(1000)  # Читаем по 1000 строк за раз
                if not rows:
                    break
                    
                if res_dict and names:
                    result.extend({name: value for name, value in zip(names, row)} for row in rows)
                else:
                    result.extend(list(row) for row in rows)
        except fdb.Error as e:
            self.logger.error(f"Ошибка при получении данных: {str(e)}")
            raise

        if commit:
            try:
                self.conn.commit()
            except fdb.Error as e:
                self.logger.error(f"Ошибка при коммите: {str(e)}")
                raise

        return result

    def _handle_sql_error(self, error, sql):
        """Обрабатывает ошибки SQL-запросов"""
        err_msg = str(error)
        self.logger.error(f"SQL ошибка в запросе:\n{sql}\nОшибка: {err_msg}")
        
        if 'Table unknown' in err_msg:
            raise ValueError(f"Таблица не найдена: {err_msg}")
        elif 'Procedure unknown' in err_msg:
            raise ValueError(f"Процедура не найдена: {err_msg}")
        elif 'violation of PRIMARY or UNIQUE KEY constraint' in err_msg:
            raise ValueError(f"Нарушение уникальности ключа: {err_msg}")
        else:
            raise RuntimeError(f"SQL ошибка: {err_msg}")
        
    @_reconnect_on_failure
    def get_from_base(self, module, sql_file, val=None, profile='', sql_q=None, res_dict=None):
        """Получает данные из базы с обработкой ошибок соединения"""
        path = f'./modules/{module}/sql{profile}/'
        self.SQL = self.get_File(path=path, file=sql_file) if sql_file else sql_q
        self.SQL = self.prepare_sql(self.SQL, values=val)
        return self.get_sql(self.SQL, None, None, res_dict)

    def create_sql(self, string, module):
        s = self().get_File('./modules/' + module + '/scripts/', string)
        sq = s.split('^')
        for se in sq:
            self.get_sql(sql=se, commit=1)
            # print('se')

        self.logger.info('CREATE ->' + string[5])

        return

    def cheak_db(self, name1, type):
        return
        frm = inspect.stack()[1]
        mod = inspect.getmodule(frm[0])
        if not name1: return self.logger.error(f'Нет параметров для проверки - {type}')
        names = name1.split(',')
        for name in names:
            if type == 'TABLE':
                sql = f"select r.rdb$FIELD_id from RDB$RELATIONS r where r.rdb$relation_name='{name}'"
            elif type == 'PROCEDURE':
                sql = f"select r.rdb$procedure_id from RDB$PROCEDURES r where r.rdb$procedure_name='{name}'"
            elif type == 'TRIGGER':
                sql = f"select r.rdb$trigger_name from RDB$TRIGGERS r where r.rdb$trigger_name='{name}'"
            print(name)
            result = self.get_sql(sql)
            if result:
                print(result)
            else:
                print('Создаем' + name)
                self.create_sql(name, mod.__name__)

    # Запрос к базе с условием
    # Добавлена возможность выбрать результат будет списком или словарем с именами колонок
    # def get_sql(self, sql, where=None, commit=None,res_dict=None):
    #     self.sql = sql
    #     self.commit = commit
    #     self.where = where
    #     if self.where:
    #         self.sql = self.sql + ' ' + self.where
    #     # query = self.curs.execute(self.sql)
    #     self.logger.info('Запрос-\n'+self.sql)
    #     # проверка корректности запроса
    #     try:
    #         query = self.curs.execute(self.sql)
    #     except Exception as Error:
    #         Err = Error.args
    #         Errs = Err[0].split('- ')
    #         self.logger.error(''.join(str(Err)))

    #         if Errs:
    #             if self.search(Errs, 'Table unknown\n'):
    #                 msg = 'Таблица не найдена\n'
    #                 sql_err = 'errTable'
    #             elif self.search(Errs, 'Procedure unknown\n'):
    #                 msg = 'Процедура не найдена\n'
    #                 sql_err = 'errProcedure'
    #             else:
    #                 self.logger.error('Ошибка в запросе')
    #                 if len(Errs) > 2:
    #                      self.logger.error('Вероятная ошибка - ' + Errs[2] + self.sql)
    #                 else:
    #                      self.logger.error('Неизвестная ошибка: ' + str(Err))
    #                      self.logger.error(self.sql)
    #                 sql_err = 'errSql'
    #             # logger.error(msg)
    #             if 'errTable' in sql_err or 'errProcedure' in sql_err:
    #                 self.create_sql(Errs)
    #                 return self.get_sql(sql, where, commit)
    #             else:
    #                 sys.exit(sql_err)

    #     # Вывод результатов или проведение
    #     result = []
    #     names=[]
    #     if self.commit:
    #         self.conn.commit()
    #         return
    #     else:
    #         #  Get Name Fields
    #         for name in query.description:
    #             names.append(name[0])

    #         for i in query:
    #             #print(type(i))

    #             dict_value={obj : state for obj, state in zip(names, i)} if res_dict else list(i)
    #             #result.append(list(i))
    #             result.append(dict_value)
    #         #print(result)
    #         # LogIt(self.sql + 'Содержит ' + str(len(result)))
    #         self.conn.commit()
    #         if result:
    #             return result
    #         else:
    #             # logger.error(f' {self.sql }- Запрос вернул Пустоту')
    #             return result

    def search(self, list, n):
        for i in range(len(list)):

            if list[i] == n:
                return i
        return False

    # def get_from_base(self, module, sql_file, val=None, profile='', sql_q=None,res_dict=None):
    #     path = f'./modules/{module}/sql{profile}/'
    #     self.SQL = self.get_File(path=path, file=sql_file) if sql_file else sql_q
    #     # self.SQL = self().get_File(path=path, file=sql_file)
    #     self.SQL = self.prepare_sql(self.SQL, values=val)
    #     data = self.get_sql(self.SQL, None, None,res_dict)
    #     return data

    def prepare_sql(self, sql, values=None):
        try:
            res = sql.format(**values) if values else sql

        except KeyError as Key:
            sys.exit(self.logger.error(f'Не задан параметр - {Key} \n в запросе \n {sql}'))

        return res

    def getsqltocsv(self, filename, module, sql_file, val=None, profile=None, header=None, profile_code=None,
                    delimeter=';', encoding='cp1251', quotechar="'", ext='.csv'
                    , dialect='excel', quota=None, commit=None):
        profile_q = 'sql_q' if profile else 'sql'
        path = f'./modules/{module}/{profile_q}/'

        self.filename = filename
        self.header = header
        self.profile_code = profile_code
        self.delimeter = delimeter
        self.quotechar = quotechar
        self.encoding = encoding
        self.ext = ext
        self.dialect = dialect

        res_row = []
        self.quota = quota
        self.logger.info('Create File:' + self.filename + self.ext)

        self.SQL = self.get_File(path=path, file=sql_file) if sql_file else sql_q
        self.SQL = self.prepare_sql(self.SQL, values=val)
        # query = self.curs.execute(self.sql)
        # проверка корректности запроса

        try:
            query = self.curs.execute(self.SQL)
        except Exception as Error:
            Err = Error.args
            Errs = Err[0].split('- ')
            self.logger.error(''.join(str(Err)))

            if Errs:
                if self.search(Errs, 'Table unknown\n'):
                    msg = 'Таблица не найдена\n'
                    sql_err = 'errTable'
                elif self.search(Errs, 'Procedure unknown\n'):
                    msg = 'Процедура не найдена\n'
                    sql_err = 'errProcedure'
                else:
                    self.logger.error('Ошибка в запросе')
                    self.logger.error('Вероятная ошибка - ' + Errs[2] + self.sql)
                    sql_err = 'errSql'
                # logger.error(msg)
                if 'errTable' in sql_err or 'errProcedure' in sql_err:
                    self.create_sql(Errs)
                    return self.get_sql(sql, where, commit)
                else:
                    sys.exit(sql_err)
        # Вывод результатов или проведение
        result = []

        try:
            with open(self.filename + self.ext, 'w', newline='', encoding=self.encoding) as f:
                writer = csv.writer(f, dialect=self.dialect, delimiter=self.delimeter, escapechar='~',
                                    quotechar=self.quotechar)
                if self.header is not None:
                    writer.writerow(self.header)
                for res_row in query:
                    writer.writerow(res_row)

            self.conn.commit()
        except:
            return 0
        else:
            return 1
