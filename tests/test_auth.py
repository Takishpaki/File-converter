import pytest
import sqlite3
import os
import sys

# Добавляем корневую директорию в путь Python
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app, bcrypt, get_db

class TestAuthModule:
    """Модульные тесты для компонентов аутентификации"""
    
    @pytest.fixture
    def client(self):
        app.config['TESTING'] = True
        app.config['WTF_CSRF_ENABLED'] = False
        
        # Создаем временную базу данных в файле
        import tempfile
        self.db_fd, self.db_path = tempfile.mkstemp()
        
        # Устанавливаем переменную окружения для тестовой БД
        os.environ['TEST_DB_PATH'] = self.db_path
        
        # Создаем таблицы в тестовой базе
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.executescript("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE,
                email TEXT,
                password TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0,
                registration_date DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                format TEXT NOT NULL,
                size INTEGER NOT NULL,
                upload_date DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                source_format TEXT NOT NULL,
                target_format TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                operation_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
        """)
        conn.close()
        
        with app.test_client() as client:
            yield client
        
        # Очистка после тестов
        os.close(self.db_fd)
        os.unlink(self.db_path)
        if 'TEST_DB_PATH' in os.environ:
            del os.environ['TEST_DB_PATH']

    def setup_method(self):
        """Очистка базы данных перед каждым тестом"""
        conn = get_db()
        conn.execute("DELETE FROM operations")
        conn.execute("DELETE FROM files") 
        conn.execute("DELETE FROM users")
        conn.commit()
        conn.close()

    def test_tc_auth_001_registration_valid_data(self, client):
        """TC-AUTH-001: Регистрация нового пользователя с валидными данными"""
        response = client.post('/auth/register', json={
            'login': 'testuser',
            'email': 'test@example.com',
            'password': 'password'
        })
        
        assert response.status_code == 201
        data = response.get_json()
        assert data['message'] == 'Регистрация успешна'
        assert 'user_id' in data

    def test_tc_auth_002_registration_existing_login(self, client):
        """TC-AUTH-002: Регистрация пользователя с существующим логином"""
        # Сначала создаем пользователя через API
        response1 = client.post('/auth/register', json={
            'login': 'admin',
            'email': 'admin@example.com',
            'password': 'password123'
        })
        assert response1.status_code == 201

        # Пытаемся создать пользователя с тем же логином
        response2 = client.post('/auth/register', json={
            'login': 'admin',
            'email': 'test@example.com',
            'password': 'password456'
        })
        
        assert response2.status_code == 400
        data = response2.get_json()
        assert 'error' in data
        assert 'уже существует' in data['error']

    def test_tc_auth_003_login_valid_credentials(self, client):
        """TC-AUTH-003: Авторизация с корректными учетными данными"""
        # Создаем тестового пользователя через API
        register_response = client.post('/auth/register', json={
            'login': 'testadmin',
            'email': 'admin@example.com',
            'password': 'mypassword'
        })
        assert register_response.status_code == 201

        # Логинимся с правильными данными
        login_response = client.post('/auth/login', json={
            'login': 'testadmin',
            'password': 'mypassword'
        })
        
        assert login_response.status_code == 200
        data = login_response.get_json()
        assert data['message'] == 'Вход выполнен'
        assert data['login'] == 'testadmin'

    def test_tc_auth_004_login_invalid_password(self, client):
        """TC-AUTH-004: Авторизация с неверным паролем"""
        # Создаем тестового пользователя через API
        register_response = client.post('/auth/register', json={
            'login': 'testuser',
            'email': 'test@example.com',
            'password': 'correctpassword'
        })
        assert register_response.status_code == 201

        # Пытаемся залогиниться с неправильным паролем
        login_response = client.post('/auth/login', json={
            'login': 'testuser',
            'password': 'wrongpassword'
        })
        
        assert login_response.status_code == 401
        data = login_response.get_json()
        assert 'error' in data
        assert 'Неверный логин или пароль' in data['error']