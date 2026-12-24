"""Учётные записи и восстановление пароля. Только стандартная библиотека.

Пароли хранятся как PBKDF2-HMAC-SHA256 с индивидуальной солью (в открытом виде
пароль в базе не хранится). Все сообщения об ошибках — на английском, т.к. язык
интерфейса приложения английский.
"""
import hashlib
import hmac
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data'
ROUNDS = 600_000


def valid_email(email):
    return (len(email) <= 254
            and bool(re.fullmatch(r'[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+', email))
            and '\r' not in email and '\n' not in email)


def normalize(email):
    email = email.strip().lower()
    if not valid_email(email):
        raise ValueError('Enter a valid email address.')
    return email


def password_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return salt.hex() + ':' + hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ROUNDS).hex()


def verify(password, stored):
    return hmac.compare_digest(password_hash(password, bytes.fromhex(stored.split(':')[0])), stored)


def check_password(password):
    if not 8 <= len(password) <= 128:
        raise ValueError('Password must be 8 to 128 characters long.')


def check_name(name):
    name = name.strip()
    if not 1 <= len(name) <= 100:
        raise ValueError('Enter your name (up to 100 characters).')
    return name


def now_iso():
    return datetime.now().isoformat(timespec='seconds')


class Accounts:
    def __init__(self, path=None):
        DATA.mkdir(exist_ok=True)
        self.conn = sqlite3.connect(path or DATA / 'accounts.db')
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript('''CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE, password TEXT NOT NULL, bio TEXT NOT NULL DEFAULT '',
            recovery TEXT, recovery_until REAL, attempts INTEGER DEFAULT 0, recovery_sent REAL DEFAULT 0);''')
        self._migrate()
        self.conn.commit()

    def _migrate(self):
        """Старые базы без столбцов created_at / last_login дополняются на месте."""
        columns = {row['name'] for row in self.conn.execute('PRAGMA table_info(users)')}
        for name in ('created_at', 'last_login'):
            if name not in columns:
                self.conn.execute(f'ALTER TABLE users ADD COLUMN {name} TEXT')

    # --- регистрация и вход -------------------------------------------------
    def register(self, name, email, password, confirm):
        name, email = check_name(name), normalize(email)
        check_password(password)
        if password != confirm:
            raise ValueError('Passwords do not match.')
        try:
            with self.conn:
                cur = self.conn.execute(
                    'INSERT INTO users(name,email,password,created_at,last_login) VALUES(?,?,?,?,?)',
                    (name, email, password_hash(password), now_iso(), now_iso()))
            return cur.lastrowid
        except sqlite3.IntegrityError:
            raise ValueError('This email is already registered.') from None

    def login(self, email, password):
        email = normalize(email)
        row = self.conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        if not row or not verify(password, row['password']):
            raise ValueError('Incorrect email or password.')
        with self.conn:
            self.conn.execute('UPDATE users SET last_login=? WHERE id=?', (now_iso(), row['id']))
        return row['id']

    # --- профиль ------------------------------------------------------------
    def profile(self, user_id):
        return self.conn.execute(
            'SELECT id,name,email,bio,created_at,last_login FROM users WHERE id=?', (user_id,)).fetchone()

    def update(self, user_id, name, bio):
        name = check_name(name)
        if len(bio) > 500:
            raise ValueError('About: at most 500 characters.')
        with self.conn:
            self.conn.execute('UPDATE users SET name=?,bio=? WHERE id=?', (name, bio.strip(), user_id))

    def change_password(self, user_id, old, new, confirm):
        check_password(new)
        if new != confirm:
            raise ValueError('Passwords do not match.')
        row = self.conn.execute('SELECT password FROM users WHERE id=?', (user_id,)).fetchone()
        if not row or not verify(old, row['password']):
            raise ValueError('Current password is incorrect.')
        with self.conn:
            self.conn.execute(
                'UPDATE users SET password=?,recovery=NULL,recovery_until=NULL,attempts=0 WHERE id=?',
                (password_hash(new), user_id))

    # --- восстановление пароля ---------------------------------------------
    def request_reset(self, email, sender):
        email = normalize(email)
        row = self.conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        if not row:
            return  # не раскрываем, есть ли такой аккаунт
        if time.time() - row['recovery_sent'] < 60:
            raise ValueError('You can request a new code in 60 seconds.')
        code = f'{secrets.randbelow(1_000_000):06d}'
        # Сначала реальная отправка письма; код в интерфейсе не показывается.
        sender(email, 'MILITANTUM — password recovery',
               f'Code: {code}. It is valid for 10 minutes. If you did not request it, ignore this email.')
        now = time.time()
        with self.conn:
            self.conn.execute(
                'UPDATE users SET recovery=?,recovery_until=?,attempts=0,recovery_sent=? WHERE id=?',
                (password_hash(code), now + 600, now, row['id']))

    def _check_code(self, row, code):
        if not row or not row['recovery'] or row['recovery_until'] < time.time() or row['attempts'] >= 5:
            raise ValueError('The code is not valid. Request a new code.')
        if not verify(code.strip(), row['recovery']):
            with self.conn:
                self.conn.execute('UPDATE users SET attempts=attempts+1 WHERE id=?', (row['id'],))
            raise ValueError('Incorrect verification code.')

    def verify_reset_code(self, email, code):
        """Проверка кода без смены пароля (шаг 2 восстановления). Код не расходуется."""
        email = normalize(email)
        row = self.conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        self._check_code(row, code)

    def reset(self, email, code, new, confirm):
        email = normalize(email)
        check_password(new)
        if new != confirm:
            raise ValueError('Passwords do not match.')
        row = self.conn.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
        self._check_code(row, code)
        with self.conn:
            self.conn.execute(
                'UPDATE users SET password=?,recovery=NULL,recovery_until=NULL,attempts=0 WHERE id=?',
                (password_hash(new), row['id']))
