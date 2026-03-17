#  Autor by Lander (c) 2021. Created for Standart-N LLT
# Создание XML
# содание основной ветви <root name="attrib">
# add_root(root='root' attrib=["name":"attrib"])
# создание ветви <elem name="attrib">
# add_element(element,root,attrib=["name":"attrib"])
# переменная root указыает узел в который добавляем ветвь
# Создаем подветвь
# add_subelement(subelem='subelem', elem=element, data=date,attrib={"name":"attrib"})
import sys
import xml.etree.ElementTree as xml
import re
sys.path.insert (0,".")
from system import System

class XML(System):
    def __init__(self):
        super().__init__(module=__name__)
        pass
    
    def _filter_printable(self, text):
        """
        Фильтрует строку, оставляя только печатные символы
        Удаляет управляющие символы, но сохраняет знаки препинания, цифры, буквы
        """
        if text is None:
            return ''
        
        text = str(text)
        # Удаляем управляющие символы (U+0000 до U+001F и U+007F)
        # Но оставляем табуляцию (\t), перевод строки (\n), возврат каретки (\r)
        filtered_text = ''
        for char in text:
            # Оставляем печатные символы (включая пробелы) и основные управляющие для форматирования
            if char == '\t' or char == '\n' or char == '\r':
                filtered_text += char
            elif char >= ' ' and char <= '~':  # Печатные ASCII символы
                filtered_text += char
            elif ord(char) > 127:  # Unicode символы (кириллица и др.)
                filtered_text += char
        return filtered_text
    
    def _clean_attrib(self, attrib):
        """Очищает значения в словаре атрибутов"""
        if not attrib:
            return None
        clean_attrib = {}
        for key, value in attrib.items():
            clean_attrib[key] = self._filter_printable(value)
        return clean_attrib

    #Красивое форматирование с отступами
    def pretty(self, elem, level=0):
        i = "\n" + level * "  "
        if len(elem):
            if not elem.text or not elem.text.strip():
                elem.text = i + "  "
            if not elem.tail or not elem.tail.strip():
                elem.tail = i
            for elem in elem:
                self.pretty(elem, level + 1)
            if not elem.tail or not elem.tail.strip():
                elem.tail = i
        else:
            if level and (not elem.tail or not elem.tail.strip()):
                elem.tail = i

    def add_root(self, root, attrib=None):
        clean_attrib = self._clean_attrib(attrib)
        self.root = xml.Element(root, clean_attrib) if clean_attrib else xml.Element(root)
        return self.root

    def add_element(self, element, root=None, attrib=None, data=None):
        clean_attrib = self._clean_attrib(attrib)
        appt = xml.Element(element, clean_attrib) if clean_attrib else xml.Element(element)
        root.append(appt)
        
        data = '' if data is None or len(str(data)) < 1 or data == 'None' else data
        appt.text = self._filter_printable(data)
        return appt

    def add_subelement(self, subelem, data, elem=None, attrib=None):
        clean_attrib = self._clean_attrib(attrib)
        sub = xml.SubElement(elem, subelem, clean_attrib) if clean_attrib else xml.SubElement(elem, subelem)
        
        data = str(data)
        data = '' if data is None or len(str(data)) < 1 or data == 'None' else data
        sub.text = self._filter_printable(data)
        return sub

    def save_file(self, root, filename,xml_declaration=True):
        self.pretty(root)
        xml.ElementTree.write(xml.ElementTree(root), filename, encoding='utf-8', method='xml', xml_declaration=xml_declaration)    