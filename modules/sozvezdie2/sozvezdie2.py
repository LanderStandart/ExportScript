#  Autor by Lander (c) 2021. Created for Standart-N LLT
import re
import datetime
import itertools,json,sys
from pathlib import Path
import os
from tqdm import tqdm
sys.path.insert(0, "./engine")
from system import System
from firebirdsql import Db
from ftp import FTP_work
from Archiv import Archiv
from XMLcreate import XML





class Sozvezdie2(Db):
    def __init__(self):
        super().__init__(module=__name__)
        self.logger.info('Init')
        self.DB = Db()
        self.xml_create=XML()
        self.path_ini = __name__
        self.conf = self.path_ini.upper()
        self.alone = str(self.read_ini('BASE_CONF', 'ALONE'))
        self.path = self.read_ini(self.conf, 'PATH_EXPORT', self.path_ini)
        self.existPath(self.path)
        # self. = read_ini(self.conf, 'CLIENT_ID', self.path_ini)
        # Тип выгрузки 1- первичная 0-текущая
        self.type = int(self.read_ini(self.conf, 'TYPE', self.path_ini))


    def get_Filename(self):  # формируем имя файла
        # {datetime}_{code_client}_{dep_code}_bat.xml  = 2021061110315_1_bat.xml
        self.filename = f"{self.path}{self.date_end.strftime('%Y%m%d%H%M%S')}_{self.client_id}_{self.dep_code}_bat.xml"
        self.logger.info('Формируем файл - ' + self.filename)
        return self.filename

    def create_export(self, root, element, data, head_file, sql,  gl_root=None):
        # Формируем шапку XML файла
        
        sql_query = self.get_File(f'./modules/{__name__}/sql/',sql)

        if self.type:
            attrib = {"type": root, "map_pharmacy_ids": self.dep_code}
        else:
            attrib = {"type": root, "datestart": self.date_start.strftime("%Y-%m-%dT%H:%M:%S"),
                      "dateend": self.date_end.strftime("%Y-%m-%dT23:59:59"), "map_pharmacy_ids": self.dep_code}

        if gl_root is not None:
            self.rt = self.xml_create.add_element(root=gl_root, element='action', attrib=attrib)
            self.el = self.xml_create.add_element(root, self.rt)

        heads = self.get_File(f'./modules/{__name__}/head/', head_file)
        heads = heads.split('\n')
        x = 0
        pbar = tqdm(total=len(data), desc=head_file)
        for pid in data:
            #если на входе PART_ID то берем дату из параметров, если PART_ID+DATE # (для остатков -remhant) то соответственно из входных данных
            da_strt = self.date_start if type(pid) == int else pid[1]
            da_end = self.date_end if type(pid) == int else pid[1]
            pid = str(pid) if type(pid) == int else str(pid[0])

            datestart1 = (da_strt + datetime.timedelta(days=1)).strftime('%d.%m.%Y') if self.type else da_strt.strftime('%d.%m.%Y')
            if 'batch' in sql and self.profile_id:
                val = {'pid':pid,'departmentcode':str(self.dep_code),'profile_id':self.profile_id}
            elif 'batch' in sql:
                val = {'pid': pid, 'departmentcode': str(self.dep_code)}

            val = {'pid':pid,'date_start':da_strt.strftime('%d.%m.%Y'),'datestart1':datestart1,'datestart2':da_strt.strftime('%d.%m.%Y'),
                   'date_end':da_end.strftime('%d.%m.%Y'),'departmentcode':str(self.dep_code),'profile_id':self.profile_id}


            data = self.DB.get_from_base(__name__, sql_file=None, val=val, profile=self.suffix,sql_q=sql_query)



            distr_id = []
            distr_id1 = []

            for row in data:#обрабатываем результаты запроса

                el1 = self.xml_create.add_element(element, self.el)

                if 'move_first' in sql:
                    #                   print (row[2], row[21])
                    self.doc_dates1.append([row[2],
                                            datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_START', self.path_ini),
                                                                       "%d.%m.%Y")])
                    if row[1] in distr_id1:
                        self.logger.error('Дубль в первичке- ' + str(row))
                        continue
                    distr_id1.append(row[1])
                elif 'move' in sql:
                    move_data = datetime.datetime.strptime(row[21].strftime("%d.%m.%Y"), "%d.%m.%Y")
                    if self.type and row[21] == datetime.datetime.strptime(
                            self.read_ini(self.conf, 'DATE_START', self.path_ini), "%d.%m.%Y"):
                        # print(row[21],move_data,'eee',row[2])
                        continue
                    if row[1] in distr_id:
                        self.logger.error('Дубль - ' + str(row))
                        continue
                    distr_id.append(row[1])
                    move_data = datetime.datetime.strptime(row[21].strftime("%d.%m.%Y"), "%d.%m.%Y")
                    # print(type(row[21]),row[21],type(self.date_start.strftime('%Y-%m-%d')),type(move_data),row[2])
                    self.doc_dates.append([row[2], move_data])
                if 'batch' in sql:
                    self.batch_id.append(row[0])
                  #  self.logger.info(row[9])
                    regex = r"[\w]+"
                    row[9] = ' '.join(re.findall(r"[\w]+",row[9],re.MULTILINE | re.UNICODE))
                   # self.logger.info(row[9])


                y = 0
                for head in heads:
                    # помещаем значение из строки запроса по колонкам в переменную
                    exp_data = row[y]
                    if row[y] == None:
                        row[y] = ''
                    if 'base' in head_file and y == 4 and row[4] < 0:
                        self.logger.info(str(row))

                    if head != 'nomenclature_codes':
                        self.xml_create.add_subelement(subelem=head, elem=el1, data=exp_data)
                    else:
                        el2 = self.xml_create.add_element(head, el1)
                        self.xml_create.add_subelement(subelem='code', elem=el2, data=exp_data, attrib={"owner": "map"})
                    y += 1
            x += 1
            pbar.update(1)

        return self.rt

    def get_Data(self, profile_id=None):
        
        self.profile_id = profile_id
        self.suffix = '_g' if self.profile_id else ''
        self.dep_code = self.read_ini(self.conf, 'DEP_CODE', self.path_ini) if int(self.alone) == 1 else profile_id
        # CLIENT_ID пока получаем из ini но думаю для сети нужно привязку к профиль ИД
        val = {'profile': self.profile_id}
       # self.base = self.DB.get_from_base(__name__, 'base', val, self.suffix) if self.profile_id else ''
        # получаем код клиента либо из Словаря или просто значение
        try:
            self.client_id = json.loads(self.read_ini(self.conf, 'CLIENT_ID', self.conf).replace("'", '"'))[
                str(self.base[0][0])]
            self.logger.info('Свой код у каждого юрлица')
        except:
            self.logger.info('Один код на все')
            try:
                self.client_id = int(self.read_ini(self.conf, 'CLIENT_ID', self.conf))
            except:
                self.logger.error('No Code')
                self.client_id = 0
                return
        #Если профиль нам не нужен выходим
        if self.profile_id:
            if (self.client_id == 0) :
                return self.logger.info(f'Профиль №{self.profile_id} - не участвует в выгрузке')

        self.get_Date()
        self.get_Filename()
        part_id = []
        part_id1 = []
        self.batch_id = []
        #Собираем партии по которым будет выгрузка
        # Если первичная выгрузкв
        if self.type:
            task=f'parts_first'
            val = {'date_start':self.date_start.strftime('01.%m.%Y'),'profile_id':self.profile_id} if self.profile_id else {'date_start':self.date_start.strftime('01.%m.%Y')}
            data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
            for po in data:
                part_id1.append(po[0])
            part_id1 = list(set(part_id1))
            self.date_start = self.date_start + datetime.timedelta(days=1)
        # Регулярная выгрузка
        task = f'parts'
        val = {'date_start': self.date_start.strftime('%d.%m.%Y'),'profile_id': self.profile_id,
               'date_end': self.date_end.strftime('%d.%m.%Y')} if self.profile_id else {'date_start': self.date_start.strftime('%d.%m.%Y'),
                                                                                                'date_end': self.date_end.strftime('%d.%m.%Y')}
        data = self.DB.get_from_base(__name__, task, val, profile=self.suffix)
        for po in data:
            part_id.append(po[0])
        part_id = list(set(part_id))
        parts = list(set(part_id + part_id1))
        self.logger.info(str(len(parts)))

        # Create XML
        if self.type:
            self.date_start = self.date_start - datetime.timedelta(days=1)
        gl_root = self.xml_create.add_root(root='map-actions',
                                 attrib={"client_id": str(self.client_id)})
        self.xml_create.add_element(element='data_version', root=gl_root, data='6')

        self.create_export(gl_root=gl_root, root='batches', element='batch', data=parts, head_file='goods',
                           sql='action_batch')
        self.logger.info('distr')
        self.doc_dates = []
        self.doc_dates1 = []

        if self.type:
            self.logger.info('Собираю первичные движения')
            self.create_export(gl_root=gl_root, root='distributions', element='distribution', data=parts,
                               head_file='move', sql='action_move_first')
            self.create_export(root='distributions', element='distribution', data=part_id, head_file='move',
                               sql='action_move')
        else:
            self.create_export(gl_root=gl_root, root='distributions', element='distribution', data=part_id,
                               head_file='move', sql='action_move')

        docs = self.doc_dates
        docs.sort()
        docs2 = list(docs for docs, _ in itertools.groupby(docs))
        docs1 = self.doc_dates1
        docs1 = list(docs1 for docs1, _ in itertools.groupby(docs1))
        self.check_move(part_id1, docs1)
        # LogIt(str(docs2))
        self.logger.info('remnant')
        if self.type:

            self.create_export(gl_root=gl_root, root='remnants', element='remnant', data=docs1, head_file='base',
                               sql='action_remnant_first')
            self.create_export(gl_root=None, root='remnants', element='remnant', data=docs2, head_file='base',
                               sql='action_remnant')
        else:
            self.create_export(gl_root=gl_root, root='remnants', element='remnant', data=docs2, head_file='base',
                               sql='action_remnant')

        self.check_batch(self.batch_id, parts)
        self.xml_create.save_file(root=gl_root, filename=self.filename)

        fn = self.filename.replace('./', '')
        fn = fn.replace('/', "\\")
        fn1 = fn.split('.')
        pf = Path(os.path.abspath(os.curdir) + '/' + fn1[0] + '.zip')

        Archiv(fn1[0], fn1[1]).zip_File()
        sendname =os.path.abspath(os.curdir) + '/' + fn1[0] + '.zip'
       # self.MailTo(sendname,'v.bratescu@yandex.ru','d_dmitry@standart-n.ru','Выгрузка Братеску','smtp.yandex.ru','v.bratescu@yandex.ru','qerwvvnbkhzdcczz')
        #self.MailTo(sendname, 'd_dmitry@standart-n.ru', 'd_dmitry@standart-n.ru,landerneo@yandex.ru', 'subj', '192.168.67.235', 'fs', 'teric0ls1')
        pf.rename(Path(pf.parent, "{}.{}".format(pf.stem, 'tmp')))
        #self.logger.info('./' + fn1[0] + '.tmp')
        FTP_work(self.conf).upload_FTP('./' + fn1[0] + '.tmp',
                                       extpath=str(self.read_ini(self.conf, 'FTP_PATH', self.path_ini)), isbynary=True,
                                       rename=True)
        # ,extpath=str(read_ini(self.conf, 'FTP_PATH'))
        self.logger.info('END')

    def get_Date(self):
        if self.type:
            self.logger.info('Выбранна первичная выгрузка')
            self.date_start = datetime.datetime.strptime(self.read_ini(self.conf, 'DATE_START', self.path_ini), "%d.%m.%Y")
            self.date_end = datetime.datetime.today() - datetime.timedelta(days=1)
        # datetime.datetime.strptime(read_ini(self.conf, 'DATE_END'),"%d.%m.%Y")#
        else:
            self.logger.info('Выбрана текущая выгрузка')
            self.date_start = datetime.date.today() - datetime.timedelta(days=92)
            self.date_end = datetime.datetime.today() - datetime.timedelta(days=1)

    def check_move(self, parts, docs):
        for part in parts:
            # if part not in docs: print(part)
            good = 0
            for doc in docs:
                good = good + doc.count(part)
            if not good:
                self.logger.info(str(part) + '- нет выгрузки')

    def check_batch(self, batch, parts):
        # batch_clear = list(batch for batch, _ in itertools.groupby(batch))
        result = [x for x in parts if x not in set(batch)]
        if result:
            self.logger.error(str(result) + ' - нет партий')
