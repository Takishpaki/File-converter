import pytest
import os
import tempfile
import io
import sys

# Добавляем корневую директорию в путь Python
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app, init_db, bcrypt

class TestIntegration:
    """Интеграционные тесты системы конвертации файлов"""
    
    @pytest.fixture
    def client(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        
        with tempfile.TemporaryDirectory() as upload_dir:
            app.config['UPLOAD_FOLDER'] = upload_dir
            
            with app.test_client() as client:
                with app.app_context():
                    init_db()
                yield client

    def test_tc_file_001_upload_valid_csv(self, client):
        """TC-FILE-001: Загрузка валидного CSV файла"""
        # Авторизуемся
        client.post('/auth/register', json={
            'login': 'fileuser', 'email': 'file@example.com', 'password': 'password'
        })
        client.post('/auth/login', json={
            'login': 'fileuser', 'password': 'password'
        })
        
        # Загружаем CSV файл
        csv_data = "id;name;email\n1;John Doe;john@example.com\n2;Jane Smith;jane@example.com"
        response = client.post('/upload', data={
            'file': (io.BytesIO(csv_data.encode('utf-8-sig')), 'test.csv')
        }, content_type='multipart/form-data')
        
        assert response.status_code == 200
        data = response.get_json()
        assert data['message'] == 'Файл загружен'
        assert data['filename'] == 'test.csv'

    def test_tc_conv_001_csv_to_json_conversion(self, client):
        """TC-CONV-001: Конвертация CSV в JSON"""
        # Авторизуемся и загружаем файл
        client.post('/auth/register', json={
            'login': 'convuser', 'email': 'conv@example.com', 'password': 'password'
        })
        client.post('/auth/login', json={
            'login': 'convuser', 'password': 'password'
        })
        
        csv_data = "id;name;email\n1;John Doe;john@example.com\n2;Jane Smith;jane@example.com"
        client.post('/upload', data={
            'file': (io.BytesIO(csv_data.encode('utf-8-sig')), 'test.csv')
        }, content_type='multipart/form-data')
        
        # Конвертируем в JSON
        response = client.post('/convert', json={
            'filename': 'test.csv', 'target_format': 'json'
        })
        
        assert response.status_code == 200
        assert response.content_type == 'application/json'

    def test_tc_hist_001_view_user_history(self, client):
        """TC-HIST-001: Просмотр истории операций пользователя"""
        # Авторизуемся и выполняем операции
        client.post('/auth/register', json={
            'login': 'histuser', 'email': 'hist@example.com', 'password': 'password'
        })
        client.post('/auth/login', json={
            'login': 'histuser', 'password': 'password'
        })
        
        # Загружаем и конвертируем файл
        csv_data = "id;name\n1;Test User"
        client.post('/upload', data={
            'file': (io.BytesIO(csv_data.encode('utf-8-sig')), 'test.csv')
        }, content_type='multipart/form-data')
        
        client.post('/convert', json={
            'filename': 'test.csv', 'target_format': 'json'
        })
        
        # Проверяем историю
        response = client.get('/history')
        assert response.status_code == 200
        history_data = response.get_json()
        assert isinstance(history_data, list)

    def test_tc_admin_001_clear_files_and_operations(self, client):
        """TC-ADMIN-001: Очистка файлов и истории операций администратором"""
        # Регистрируем администратора
        admin_password = 'adminpass'
        client.post('/auth/register', json={
            'login': 'adminuser', 'email': 'admin@example.com', 'password': admin_password
        })

        # Принудительно делаем пользователя админом в БД
        from app import get_db
        with app.app_context():
            conn = get_db()
            conn.execute("UPDATE users SET is_admin=1 WHERE login=?", ('adminuser',))
            conn.commit()
            conn.close()

        # Авторизация администратора
        client.post('/auth/login', json={
            'login': 'adminuser', 'password': admin_password
        })

        # Загружаем несколько файлов и создаем операции
        csv_data = "id;name\n1;User"
        for i in range(2):
            client.post('/upload', data={
                'file': (io.BytesIO(csv_data.encode('utf-8-sig')), f'test{i}.csv')
            }, content_type='multipart/form-data')
            client.post('/convert', json={
                'filename': f'test{i}.csv', 'target_format': 'json'
            })

        # Проверяем, что файлы и операции существуют
        from app import get_db
        with app.app_context():
            conn = get_db()
            files_count = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            ops_count = conn.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
            conn.close()
            assert files_count > 0
            assert ops_count > 0

        # Вызываем очистку файлов и операций
        response = client.post('/admin/clear_files')
        assert response.status_code == 200
        data = response.get_json()
        assert data['message'] == 'Все файлы и история операций очищены'

        # Проверяем, что данные удалены
        with app.app_context():
            conn = get_db()
            files_count_after = conn.execute("SELECT COUNT(*) FROM files").fetchone()[0]
            ops_count_after = conn.execute("SELECT COUNT(*) FROM operations").fetchone()[0]
            conn.close()
            assert files_count_after == 0
            assert ops_count_after == 0

    def test_tc_admin_002_access_admin_panel_regular_user(self, client):
        """TC-ADMIN-002: Попытка доступа к админ-панели обычным пользователем"""
        # Создаем обычного пользователя
        client.post('/auth/register', json={
            'login': 'regularuser', 'email': 'user@example.com', 'password': 'password'
        })
        client.post('/auth/login', json={
            'login': 'regularuser', 'password': 'password'
        })
        
        response = client.get('/admin')
        assert response.status_code == 403
