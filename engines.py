import importlib
import importlib.util
import re
import dbf
import sys

from engine.firebirdsql import Db



# sys.path.insert(0, "./engine")
# from firebirdsql import Db



class ExportData(Db):
    def __init__(self):
        super().__init__(module=__name__)
        # Добавляем инициализацию System
        # from engine.system import System  # Импортируем здесь чтобы избежать циклических импортов
        # self.system = System(module=__name__)
        # Пример использования логгера
        self.logger.info(f"Инициализация класса ExportData {__name__}")
        self.logger.error("Тестовое сообщение об ошибке")

    def create(self, filename, firm, queue=None):
        """
        Основной метод для создания выгрузки данных.
        :param filename: Имя файла для выгрузки.
        :param firm: Название фирмы (модуля).
        :param queue: Флаг для обработки в режиме очереди.
        """
        self.firm = firm
        self.module_path = f"./modules/{self.firm.lower()}/"
        self.filename = f"./export/{filename}"
        self.logger.info(f"Используемый путь к модулю: {self.module_path}")

        # Динамическая загрузка модуля
        try:
            spec = importlib.util.spec_from_file_location(
                self.firm.lower(), self.module_path + self.firm.lower() + ".py"
            )
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            self.firmname = getattr(module, self.firm)
            self.Module = self.firmname()
        except FileNotFoundError as e:
            self.logger.error(f"Алгоритм выгрузки {self.firm} недоступен для загрузки: {e}")
            sys.exit(1)
        else:
            self.logger.info(f"Загружен алгоритм выгрузки: {self.firm} в режиме очереди {queue}")

        # Проверка параметров и выполнение выгрузки
        if int(self.read_ini("PARAMS", self.firm.lower())):
            try:
                entity = self.read_ini(self.firm.upper(), "ENTITY", self.firm.lower())
                if int(self.read_ini("BASE_CONF", "ALONE")):
                    self.Module.get_Data()
                else:
                    self._process_profiles(entity, queue)
            except AttributeError as e:
                self.logger.error(f"Нет алгоритма для выгрузки get_DATA(): {e}")

    def _process_profiles(self, entity, queue):
        """
        Обрабатывает профили для выгрузки данных.
        :param entity: Список сущностей для обработки.
        :param queue: Флаг для обработки в режиме очереди.
        """
        if not entity and not int(self.read_ini("BASE_CONF", "ALONE")):
            sql_profile = (
                f"SELECT id, caption FROM G$PROFILES WHERE id {self.get_profile(self.firm.upper())} "
                f"AND status = 0 AND dbsecurekey IS NOT NULL AND CHAR_LENGTH(description) > 2 "
                f"AND dbsecurekey NOT CONTAINING '!'"
            )
            profiles = self.get_sql(sql_profile)
           # self.logger.info(f'Active profiles -> {profiles}')
            self._execute_module(profiles, queue)
        else:
            entity = entity.split(",")
            for ent in entity:
                val = {"baseagent": str(ent)}
                profiles = self.get_from_base(sql_file="baseagent", module=self.firm.lower(), val=val)
                self.logger.info(f'Active profiles -> {profiles}')
                self._execute_module(profiles, queue)

    def _execute_module(self, profiles, queue):
        """
        Выполняет выгрузку данных для списка профилей.
        :param profiles: Список профилей.
        :param queue: Флаг для обработки в режиме очереди.
        """
        if not queue:
            for profile in profiles:
                self.Module.get_Data(profile_id=str(profile[0]))
        else:
            profile_ids = [str(profile[0]) for profile in profiles]
            self.Module.get_Data(profile_id=",".join(profile_ids))

    @staticmethod
    def translit(input_str):
        """
        Транслитерирует строку.
        :param input_str: Входная строка.
        :return: Транслитерированная строка.
        """
        slovar = {
            'а': 'a', 'б': 'b', 'в': 'v', 'г': 'g', 'д': 'd', 'е': 'e', 'ё': 'e',
            'ж': 'zh', 'з': 'z', 'и': 'i', 'й': 'i', 'к': 'k', 'л': 'l', 'м': 'm', 'н': 'n',
            'о': 'o', 'п': 'p', 'р': 'r', 'с': 's', 'т': 't', 'у': 'u', 'ф': 'f', 'х': 'h',
            'ц': 'c', 'ч': 'cz', 'ш': 'sh', 'щ': 'scz', 'ъ': '', 'ы': 'y', 'ь': '', 'э': 'e',
            'ю': 'u', 'я': 'ja', 'А': 'A', 'Б': 'B', 'В': 'V', 'Г': 'G', 'Д': 'D', 'Е': 'E', 'Ё': 'E',
            'Ж': 'ZH', 'З': 'Z', 'И': 'I', 'Й': 'I', 'К': 'K', 'Л': 'L', 'М': 'M', 'Н': 'N',
            'О': 'O', 'П': 'P', 'Р': 'R', 'С': 'S', 'Т': 'T', 'У': 'U', 'Ф': 'F', 'Х': 'H',
            'Ц': 'C', 'Ч': 'CZ', 'Ш': 'SH', 'Щ': 'SCH', 'Ъ': '', 'Ы': 'y', 'Ь': '', 'Э': 'E',
            'Ю': 'U', 'Я': 'YA', ',': '', '?': '', ' ': '_', '~': '', '!': '', '@': '', '#': '',
            '$': '', '%': '', '^': '', '&': '', '*': '', '(': '', ')': '', '-': '', '=': '', '+': '',
            ':': '', ';': '', '<': '', '>': '', "'": '', '"': '', '\\': '', '/': '', '№': '',
            '[': '', ']': '', '{': '', '}': '', 'ґ': '', 'ї': '', 'є': '', 'Ґ': 'g', 'Ї': 'i',
            'Є': 'e', '—': ''
        }
        return "".join(slovar.get(char, char) for char in input_str)

    def get_profile(self, firm):
        """
        Возвращает SQL-условие для фильтрации профилей.
        :param firm: Название фирмы.
        :return: SQL-условие.
        """
        section = "BASE_CONF"
        profiles_on = self.read_ini(firm, "PROFILES_ON", firm) or self.read_ini(section, "PROFILES_ON")
        profiles_off = self.read_ini(firm, "PROFILES_OFF", firm) or self.read_ini(section, "PROFILES_OFF")
        return f"IN ({profiles_on})" if profiles_on else f"NOT IN ({profiles_off})"

    def create_dbf(self, filename, columns, values):
        """
        Создает DBF-файл.
        :param filename: Имя файла.
        :param columns: Столбцы таблицы.
        :param values: Данные для записи.
        """
        self.logger.info(f"Создаем DBF: {filename}")
        with dbf.Table(filename, columns, codepage="cp1251") as table:
            for row in values:
                table.append(tuple(self.clear_string(val) if isinstance(val, str) else val for val in row))
            self.logger.info(f"В файл {filename} добавлено {len(values)} строк")

    @staticmethod
    def clear_string(text, code="cp866"):
        """
        Очищает строку от спецсимволов.
        :param text: Входная строка.
        :param code: Кодировка.
        :return: Очищенная строка.
        """
        if isinstance(text, str):
            text = re.sub(r"^\s+|\n|\r|\s+$", "", text)
            text = "".join(re.findall(r"[a-zA-Zа-яА-Я\d№\s]+", text))
            text = text.encode(code, "ignore").decode(code, "ignore")
        return text if isinstance(text, str) else ""