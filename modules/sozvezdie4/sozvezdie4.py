#  Autor by Lander (c) 2021. Created for Standart-N LLT
import re
import datetime
import itertools, json, sys
from pathlib import Path
import os
from tqdm import tqdm
from collections import defaultdict

sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML


class Sozvezdie4(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger.info('Init')
        self.DB = Db()
        self.path_ini = __name__    
        self.conf = self.path_ini.upper()
        self.alone = str(self.read_ini('BASE_CONF', 'ALONE'))
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.existPath(self.path)
        self.type = int(self.read_ini(self.conf, 'TYPE', self.path_ini))

    def get_Filename(self):
        self.filename = f"{self.path}{self.date_end.strftime('%Y%m%d%H%M%S')}_{self.client_id}_{self.dep_code}_bat.xml"
        self.logger.info('Формируем файл - ' + self.filename)
        return self.filename

# ... внутри класса Sozvezdie2

    def create_export(self, root, element, data, head_file, sql, gl_root=None, collection_set=None):
        sql_query = self.get_File(f'./modules/{__name__}/sql/', sql)

        if self.type:
            attrib = {"type": root, "map_pharmacy_ids": self.dep_code}
        else:
            attrib = {"type": root, "datestart": self.date_start.strftime("%Y-%m-%dT%H:%M:%S"),
                        "dateend": self.date_end.strftime("%Y-%m-%dT23:59:59"), "map_pharmacy_ids": self.dep_code}

        if gl_root is not None:
            self.rt = XML().add_element(root=gl_root, element='action', attrib=attrib)
            self.el = XML().add_element(root, self.rt)

        heads = self.get_File(f'./modules/{__name__}/head/', head_file).split('\n')

        # --- НОВАЯ ЛОГИКА: МАССОВАЯ ЗАГРУЗКА С РАЗБИВКОЙ НА ЧАНКИ ---
        if '{pids}' in sql_query:
            if not data:
                self.logger.warning(f"Список данных для {sql} пуст, пропускаю.")
                return self.rt

            self.logger.info(f"Выполняю массовый запрос для {head_file} ({len(data)} элементов)")
            
            # !!! НОВЫЙ КОД: разбиваем данные на чанки
            CHUNK_SIZE = 1400  # Безопасный размер, меньше лимита в 1500
            all_grouped_data = defaultdict(list)
            
            # Разделяем список ID на части
            data_chunks = [data[i:i + CHUNK_SIZE] for i in range(0, len(data), CHUNK_SIZE)]
            total_chunks = len(data_chunks)

            # Показываем прогресс по обработке чанков
            with tqdm(total=total_chunks, desc=f"{head_file} (chunks)") as pbar:
                for chunk in data_chunks:
                    pids_str = ','.join(map(str, chunk))

                    val = {
                        'pids': pids_str,
                        'date_start': self.date_start.strftime('%d.%m.%Y'),
                        'datestart1': self.date_start.strftime('%d.%m.%Y'),
                        'date_end': self.date_end.strftime('%d.%m.%Y'),
                        'departmentcode': str(self.dep_code),
                        'profile_id': self.profile_id
                    }

                    # Выполняем запрос для текущего чанка
                    all_data = self.DB.get_from_base(__name__, sql_file=None, val=val, profile=self.suffix, sql_q=sql_query)
                    
                    # Собираем результаты из всех чанков в один словарь
                    for row in all_data:
                        # Группируем по первому столбцу (map_batch_id или batch_id)
                        all_grouped_data[row[0]].append(row)
                        if collection_set is not None:
                            collection_set.add(row[0])
                    
                    pbar.update(1)

            # Обрабатываем все собранные данные и создаем XML
            with tqdm(total=len(all_grouped_data), desc=f"{head_file} (xml)") as pbar_xml:
                for batch_id, rows in all_grouped_data.items():
                    distr_id = set()
                    for row in rows:
                        if row[1] in distr_id: # Проверка на дубликаты для move
                            self.logger.error(f'Дубль - {row}')
                            continue
                        distr_id.add(row[1])

                        el1 = XML().add_element(element, self.el)
                        for y, head in enumerate(heads):
                            exp_data = row[y] if row[y] is not None else ''
                            if head != 'nomenclature_codes':
                                XML().add_subelement(subelem=head, elem=el1, data=exp_data)
                            else:
                                el2 = XML().add_element(head, el1)
                                XML().add_subelement(subelem='code', elem=el2, data=exp_data, attrib={"owner": "map"})
                    pbar_xml.update(1)

        # --- СТАРАЯ ЛОГИКА: ПОЭЛЕМЕНТНАЯ ЗАГРУЗКА ---
        else:
            pbar = tqdm(total=len(data), desc=head_file)
            for pid_item in data:
                da_strt = self.date_start if isinstance(pid_item, (int, str)) else pid_item[1]
                da_end = self.date_end if isinstance(pid_item, (int, str)) else pid_item[1]
                pid = str(pid_item) if isinstance(pid_item, (int, str)) else str(pid_item[0])

                datestart1 = (da_strt + datetime.timedelta(days=1)).strftime('%d.%m.%Y') if self.type else da_strt.strftime('%d.%m.%Y')
                
                val = {'pid': pid, 'date_start': da_strt.strftime('%d.%m.%Y'), 'datestart1': datestart1,
                    'date_end': da_end.strftime('%d.%m.%Y'), 'departmentcode': str(self.dep_code), 'profile_id': self.profile_id}

                query_data = self.DB.get_from_base(__name__, sql_file=None, val=val, profile=self.suffix, sql_q=sql_query)

                for row in query_data:
                    el1 = XML().add_element(element, self.el)
                    for y, head in enumerate(heads):
                        exp_data = row[y] if row[y] is not None else ''
                        if head != 'nomenclature_codes':
                            XML().add_subelement(subelem=head, elem=el1, data=exp_data)
                        else:
                            el2 = XML().add_element(head, el1)
                            XML().add_subelement(subelem='code', elem=el2, data=exp_data, attrib={"owner": "map"})
                pbar.update(1)

        return self.rt

    # ... остальная часть класса Sozvezdie2 ...

    def get_Data(self, profile_id=None):
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        self.dep_code = self.read_ini(self.conf, 'DEP_CODE', self.path_ini) if int(self.alone) == 1 else profile_id
        
        try:
            client_id_str = self.read_ini(self.conf, 'CLIENT_ID', self.conf).replace("'", '"')
            client_id_dict = json.loads(client_id_str)
            self.client_id = client_id_dict.get(str(self.base[0][0]), 0) if self.base else 0
            self.logger.info('Свой код у каждого юрлица')
        except (json.JSONDecodeError, AttributeError, IndexError, TypeError):
            self.logger.info('Один код на все')
            try:
                self.client_id = int(self.read_ini(self.conf, 'CLIENT_ID', self.conf))
            except (ValueError, TypeError):
                self.logger.error('No Code')
                self.client_id = 0
                return

        if self.profile_id and self.client_id == 0:
            return self.logger.info(f'Профиль №{self.profile_id} - не участвует в выгрузке')

        self.get_Date()
        self.get_Filename()
        
        part_id = set()
        part_id1 = set()
        self.batch_id = []

        if self.type:
            task = 'parts_first'
            val = {'date_start': self.date_start.strftime('01.%m.%Y'), 'profile_id': self.profile_id} if self.profile_id else {'date_start': self.date_start.strftime('01.%m.%Y')}
            data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
            part_id1.update(po[0] for po in data)
            self.date_start = self.date_start + datetime.timedelta(days=1)
        
        task = 'parts'
        val = {'date_start': self.date_start.strftime('%d.%m.%Y'), 'profile_id': self.profile_id,
            'date_end': self.date_end.strftime('%d.%m.%Y')} if self.profile_id else {
            'date_start': self.date_start.strftime('%d.%m.%Y'),
            'date_end': self.date_end.strftime('%d.%m.%Y')
        }
        data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
        part_id.update(po[0] for po in data)
        
        parts = list(part_id.union(part_id1))
        self.logger.info(f"Всего партий для обработки: {len(parts)}")

        if self.type:
            self.date_start = self.date_start - datetime.timedelta(days=1)
        
        gl_root = XML().add_root(root='map-actions', attrib={"client_id": str(self.client_id)})
        XML().add_element(element='data_version', root=gl_root, data='6')

        self.create_export(gl_root=gl_root, root='batches', element='batch', data=parts, head_file='goods', sql='action_batch')
        
        self.logger.info('distr')
        
        # Создаем set'ы для сбора ID партий с движениями
        primary_moved_ids = set()
        regular_moved_ids = set()

        if self.type:
            self.logger.info('Собираю первичные движения')
            self.create_export(gl_root=gl_root, root='distributions', element='distribution', data=parts, head_file='move', sql='action_move_first', collection_set=primary_moved_ids)
            self.create_export(gl_root=gl_root, root='distributions', element='distribution', data=list(part_id), head_file='move', sql='action_move', collection_set=regular_moved_ids)
        else:
            self.create_export(gl_root=gl_root, root='distributions', element='distribution', data=list(part_id), head_file='move', sql='action_move', collection_set=regular_moved_ids)

        self.logger.info('remnant')
        if self.type:
            if primary_moved_ids:
                self.create_export(gl_root=gl_root, root='remnants', element='remnant', data=list(primary_moved_ids), head_file='base', sql='action_remnant_first')
            if regular_moved_ids:
                self.create_export(gl_root=None, root='remnants', element='remnant', data=list(regular_moved_ids), head_file='base', sql='action_remnant')
        else:
            if regular_moved_ids:
                self.create_export(gl_root=gl_root, root='remnants', element='remnant', data=list(regular_moved_ids), head_file='base', sql='action_remnant')

        self.check_batch(self.batch_id, parts)
        XML().save_file(root=gl_root, filename=self.filename)

        fn = self.filename.replace('./', '').replace('/', "\\")
        fn1 = fn.split('.')
        pf = Path(os.path.abspath(os.curdir) + '/' + fn1[0] + '.zip')

        Archiv(fn1[0], fn1[1]).zip_File()
        sendname = os.path.abspath(os.curdir) + '/' + fn1[0] + '.zip'
        pf.rename(Path(pf.parent, "{}.{}".format(pf.stem, 'tmp')))
        
        FTP_work(self.conf).upload_FTP('./' + fn1[0] + '.tmp',
                                    extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True,
                                    rename=True)
        self.logger.info('END')

    def get_Date(self):
        if self.type:
            self.logger.info('Выбранна первичная выгрузка')
            self.date_start = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_START', self.path_ini), "%d.%m.%Y")
            self.date_end = datetime.datetime.today() - datetime.timedelta(days=1)
        else:
            self.logger.info('Выбрана текущая выгрузка')
            self.date_start = datetime.date.today() - datetime.timedelta(days=92)
            self.date_end = datetime.datetime.today() - datetime.timedelta(days=1)

    def check_move(self, parts, docs):
        docs_set = set(doc[0] for doc in docs)
        missing_parts = [part for part in parts if part not in docs_set]
        if missing_parts:
            self.logger.info(f"Отсутствуют в выгрузке: {missing_parts}")

    def check_batch(self, batch, parts):
        batch_set = set(batch)
        parts_set = set(parts)
        missing_batches = list(parts_set - batch_set)
        if missing_batches:
            self.logger.error(f"Нет партий: {missing_batches}")