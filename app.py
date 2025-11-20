from flask import Flask, request, jsonify, send_file, render_template
from flask_login import LoginManager, login_user, logout_user, login_required, UserMixin, current_user
from flask_bcrypt import Bcrypt
import sqlite3
import os
import csv
import json
import xml.etree.ElementTree as ET

# --- Настройки приложения ---
app = Flask(__name__)
app.secret_key = "SK_819"

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "index"

# Используем тестовую БД если указана в переменной окружения
DB_PATH = os.environ.get('TEST_DB_PATH', 'database.db')

# --- Модель пользователя ---
class User(UserMixin):
    def __init__(self, id, login, is_admin=False):
        self.id = id
        self.login = login
        self.is_admin = is_admin

@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    conn.close()
    if row:
        is_admin = bool(row["is_admin"]) if "is_admin" in row.keys() else False
        return User(id=row["id"], login=row["login"], is_admin=is_admin)
    return None

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

# --- Инициализация БД ---
def init_db():
    # Не инициализируем базу если это тестовый режим
    if os.environ.get('TEST_DB_PATH'):
        return
        
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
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

    # Создаём администратора, если его нет
    admin_exists = conn.execute("SELECT * FROM users WHERE login = ?", ("Артем",)).fetchone()
    if not admin_exists:
        hashed = bcrypt.generate_password_hash("6708").decode("utf-8")
        conn.execute("INSERT INTO users(login, password, is_admin) VALUES (?, ?, ?)", ("Артем", hashed, 1))
        conn.commit()
    conn.close()

# --- Конвертер данных ---
def convert_data(source_path, source_format, target_format):
    if not os.path.exists(source_path):
        raise FileNotFoundError(f"Файл {source_path} не найден")

    supported_formats = {"csv", "json", "xml"}
    if source_format not in supported_formats or target_format not in supported_formats:
        raise ValueError("Неподдерживаемый формат")

    data = []
    if source_format == "csv":
        with open(source_path, "r", encoding="utf-8-sig") as f:
            data = list(csv.DictReader(f, delimiter=';'))
    elif source_format == "json":
        with open(source_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    elif source_format == "xml":
        tree = ET.parse(source_path)
        root = tree.getroot()
        for item in root:
            row = {}
            for child in item:
                tag = child.tag.split('}')[-1] if '}' in child.tag else child.tag
                row[tag] = child.text
            data.append(row)

    if not data:
        raise ValueError("Файл пустой")

    base_name = os.path.basename(source_path).rsplit(".", 1)[0]
    new_filename = f"{base_name}.{target_format}"
    output_path = os.path.join(UPLOAD_FOLDER, new_filename)

    if target_format == "csv":
        # Используем фактические ключи из данных, а не жестко заданные
        if data:
            fieldnames = list(data[0].keys())
        else:
            fieldnames = []
        with open(output_path, "w", encoding="utf-8-sig", newline="") as f_csv:
            writer = csv.DictWriter(f_csv, fieldnames=fieldnames, delimiter=',')
            writer.writeheader()
            for row in data:
                writer.writerow(row)

    elif target_format == "json":
        with open(output_path, "w", encoding="utf-8") as f_json:
            json.dump(data, f_json, ensure_ascii=False, indent=4)

    elif target_format == "xml":
        root_elem = ET.Element("data")
        for row in data:
            item = ET.SubElement(root_elem, "item")
            for k, v in row.items():
                ET.SubElement(item, k).text = str(v) if v is not None else ""
        tree = ET.ElementTree(root_elem)
        tree.write(output_path, encoding="utf-8", xml_declaration=True)

    return new_filename

# --- Flask маршруты ---
@app.route("/")
def index():
    return render_template("auth.html")

@app.route("/auth/register", methods=["POST"])
def register():
    data = request.json
    login_input = data.get("login")
    email = data.get("email")
    password = data.get("password")
    if not login_input or not password:
        return jsonify({"error": "Логин и пароль обязательны"}), 400

    hashed = bcrypt.generate_password_hash(password).decode("utf-8")
    conn = get_db()
    try:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO users(login, email, password) VALUES (?, ?, ?)", (login_input, email, hashed))
        conn.commit()
        user_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        return jsonify({"error": "Пользователь с таким логином уже существует"}), 400
    finally:
        conn.close()

    return jsonify({"message": "Регистрация успешна", "user_id": user_id}), 201

@app.route("/auth/login", methods=["POST"])
def login():
    data = request.json
    login_input = data.get("login")
    password = data.get("password")

    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE login = ?", (login_input,)).fetchone()
    conn.close()

    if not row or not bcrypt.check_password_hash(row["password"], password):
        return jsonify({"error": "Неверный логин или пароль"}), 401

    is_admin = bool(row["is_admin"]) if "is_admin" in row.keys() else False
    user = User(id=row["id"], login=row["login"], is_admin=is_admin)
    login_user(user, remember=True)

    redirect_page = "/admin" if user.is_admin else "/converter"
    return jsonify({"message": "Вход выполнен", "user_id": row["id"], "login": row["login"], "is_admin": user.is_admin, "redirect": redirect_page})

@app.route("/auth/logout")
@login_required
def logout():
    logout_user()
    return jsonify({"message": "Вы вышли"})

@app.route("/auth/check_auth")
@login_required
def check_auth():
    return jsonify({"authenticated": True, "user_id": current_user.id, "login": current_user.login, "is_admin": current_user.is_admin})

@app.route("/converter")
@login_required
def converter():
    if current_user.is_admin:
        return "Доступ запрещён", 403
    return render_template("converter.html")

@app.route("/upload", methods=["POST"])
@login_required
def upload():
    file = request.files.get("file")
    if not file:
        return jsonify({"error": "Файл обязателен"}), 400
    filename = file.filename
    ext = filename.split(".")[-1]
    path = os.path.join(UPLOAD_FOLDER, filename)
    file.save(path)
    size = os.path.getsize(path)
    conn = get_db()
    conn.execute("INSERT INTO files(filename, format, size) VALUES (?, ?, ?)", (filename, ext, size))
    conn.commit()
    conn.close()
    return jsonify({"message": "Файл загружен", "filename": filename})

@app.route("/convert", methods=["POST"])
@login_required
def convert():
    data = request.json
    filename = data.get("filename")
    target_format = data.get("target_format")
    if not filename or not target_format:
        return jsonify({"error": "filename и target_format обязательны"}), 400
    path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(path):
        return jsonify({"error": "Файл не найден"}), 404
    source_format = filename.split(".")[-1].lower()
    try:
        new_file = convert_data(path, source_format, target_format)
        status = "success"
    except Exception as e:
        status = "failed"
        return jsonify({"error": str(e)}), 500
    conn = get_db()
    conn.execute("INSERT INTO operations(user_id, source_format, target_format, status) VALUES (?, ?, ?, ?)",
                 (current_user.id, source_format, target_format, status))
    conn.commit()
    conn.close()
    return send_file(os.path.join(UPLOAD_FOLDER, new_file), as_attachment=True)

@app.route("/history")
@login_required
def history():
    conn = get_db()
    if current_user.is_admin:
        rows = conn.execute("SELECT operations.*, users.login FROM operations JOIN users ON operations.user_id = users.id ORDER BY operation_date DESC").fetchall()
        result = [dict(row) for row in rows]
    else:
        rows = conn.execute("SELECT * FROM operations WHERE user_id=? ORDER BY operation_date DESC", (current_user.id,)).fetchall()
        result = [dict(row) for row in rows]
    conn.close()
    return jsonify(result)

@app.route("/admin")
@login_required
def admin_panel():
    if not current_user.is_admin:
        return "Доступ запрещён", 403
    return render_template("admin.html")

@app.route("/admin/history")
@login_required
def admin_history():
    if not current_user.is_admin:
        return jsonify({"error": "Нет доступа"}), 403

    conn = get_db()
    rows = conn.execute("""
        SELECT operations.id, users.login, operations.source_format, operations.target_format, operations.status, operations.operation_date
        FROM operations
        JOIN users ON operations.user_id = users.id
        ORDER BY operations.operation_date DESC
    """).fetchall()
    conn.close()

    result = [dict(row) for row in rows]
    return jsonify(result)


@app.route("/admin/clear_files", methods=["POST"])
@login_required
def clear_files():
    if not current_user.is_admin:
        return jsonify({"error": "Нет доступа"}), 403
    for filename in os.listdir(UPLOAD_FOLDER):
        file_path = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.isfile(file_path):
            os.remove(file_path)
    conn = get_db()
    conn.execute("DELETE FROM files")
    conn.execute("DELETE FROM operations")
    conn.commit()
    conn.close()
    return jsonify({"message": "Все файлы и история операций очищены"})

# --- Запуск приложения ---
if __name__ == "__main__":
    init_db()
    app.run(debug=True, use_reloader=False, host="127.0.0.1", port=5000)
