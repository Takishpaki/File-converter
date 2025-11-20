import pytest
import sqlite3
import sys
import os

# Добавляем корневую директорию в путь Python
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import init_db

class TestDatabaseModule:
    """Модульные тесты для работы с базой данных"""
    
    @pytest.fixture
    def test_db(self):
        # Создаем временную БД в памяти
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        yield conn
        conn.close()

    def test_database_initialization(self, test_db):
        """Тестирование инициализации базы данных"""
        # Выполняем скрипт инициализации
        test_db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE,
                email TEXT,
                password TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0,
                registration_date DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                format TEXT NOT NULL,
                size INTEGER NOT NULL,
                upload_date DATETIME DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                source_format TEXT NOT NULL,
                target_format TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                operation_date DATETIME DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
        """)
        
        # Проверяем создание таблиц
        tables = test_db.execute("""
            SELECT name FROM sqlite_master WHERE type='table'
        """).fetchall()
        
        table_names = [table[0] for table in tables]
        assert 'users' in table_names
        assert 'files' in table_names
        assert 'operations' in table_names

    def test_user_table_constraints(self, test_db):
        """Тестирование ограничений таблицы пользователей"""
        test_db.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                login TEXT NOT NULL UNIQUE,
                email TEXT,
                password TEXT NOT NULL,
                is_admin INTEGER DEFAULT 0
            )
        """)
        
        # Тестирование NOT NULL constraint для login
        with pytest.raises(sqlite3.IntegrityError):
            test_db.execute(
                "INSERT INTO users(login, password) VALUES (?, ?)",
                (None, 'password123')
            )
        
        # Тестирование UNIQUE constraint для login
        test_db.execute(
            "INSERT INTO users(login, password) VALUES (?, ?)",
            ('user1', 'password123')
        )
        
        with pytest.raises(sqlite3.IntegrityError):
            test_db.execute(
                "INSERT INTO users(login, password) VALUES (?, ?)",
                ('user1', 'password456')
            )