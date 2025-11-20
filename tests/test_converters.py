import pytest
import os
import tempfile
import sys

# Добавляем корневую директорию в путь Python
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from converters import convert_data, get_supported_formats

class TestConvertersModule:
    """Модульные тесты для компонентов конвертации"""
    
    @pytest.fixture
    def temp_dir(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    def test_convert_data_csv_to_json(self, temp_dir):
        """Тестирование конвертации CSV в JSON"""
        # Создаем тестовый CSV файл
        csv_content = """id;name;email;age;city;salary
1;John Doe;john@example.com;30;Moscow;50000
2;Jane Smith;jane@example.com;25;SPb;60000"""
        
        csv_path = os.path.join(temp_dir, 'test.csv')
        with open(csv_path, 'w', encoding='utf-8-sig') as f:
            f.write(csv_content)
        
        # Конвертируем в JSON
        result_file = convert_data(csv_path, 'csv', 'json')
        json_path = os.path.join(temp_dir, result_file)
        
        assert os.path.exists(json_path)
        assert result_file == 'test.json'
        
        # Проверяем содержимое JSON
        import json
        with open(json_path, 'r', encoding='utf-8') as f:
            json_data = json.load(f)
        
        assert isinstance(json_data, list)
        assert len(json_data) == 2

    def test_convert_data_json_to_xml(self, temp_dir):
        """Тестирование конвертации JSON в XML"""
        # Создаем тестовый JSON файл
        json_content = [
            {"id": "1", "name": "John Doe", "email": "john@example.com"},
            {"id": "2", "name": "Jane Smith", "email": "jane@example.com"}
        ]
        
        json_path = os.path.join(temp_dir, 'test.json')
        import json
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(json_content, f, ensure_ascii=False, indent=4)
        
        # Конвертируем в XML
        result_file = convert_data(json_path, 'json', 'xml')
        xml_path = os.path.join(temp_dir, result_file)
        
        assert os.path.exists(xml_path)
        assert result_file == 'test.xml'
        
        # Проверяем структуру XML
        import xml.etree.ElementTree as ET
        tree = ET.parse(xml_path)
        root = tree.getroot()
        
        assert root.tag == 'data'
        assert len(root) == 2

    def test_convert_data_unsupported_format(self, temp_dir):
        """Тестирование обработки неподдерживаемого формата"""
        csv_path = os.path.join(temp_dir, 'test.csv')
        with open(csv_path, 'w') as f:
            f.write('test data')
        
        with pytest.raises(ValueError, match="Неподдерживаемый исходный формат"):
            convert_data(csv_path, 'txt', 'json')

    def test_convert_data_file_not_found(self):
        """Тестирование обработки отсутствующего файла"""
        with pytest.raises(FileNotFoundError):
            convert_data('nonexistent.csv', 'csv', 'json')

    def test_get_supported_formats(self):
        """Тестирование получения списка поддерживаемых форматов"""
        formats = get_supported_formats()
        
        assert 'input' in formats
        assert 'output' in formats
        assert 'csv' in formats['input']
        assert 'json' in formats['input']
        assert 'xml' in formats['input']