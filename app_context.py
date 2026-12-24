"""Общее состояние приложения: кто вошёл, какая база открыта, навигация и уведомления.

Страницы получают объект AppContext и через него обращаются к базе, переходят
на другие страницы (ctx.go) и показывают уведомления (ctx.notify).
"""
import sqlite3

import expert_db
import library_db
import release_planner
import music_catalog
from accounts import DATA


class AppContext:
    def __init__(self, accounts):
        self.accounts = accounts
        self.user_id = None
        self.user_conn = None                    # персональная база вошедшего пользователя
        self.guest_conn = library_db.guest_connection()   # каталог для гостя (в памяти, только чтение)
        self.release_prefill = None
        self.selected_run_id = None              # расчёт, выбранный в History / Reports / AI
        # Эти функции подставляет главное окно
        self.go = lambda page: None
        self.notify = lambda message, kind='success': None
        self.logout = lambda: None
        self.login = lambda user_id: None            # открыть сессию после входа/регистрации
        self.user_changed = lambda: None             # обновить имя в шапке и боковой панели
        self.scroll_to = lambda widget: None         # прокрутить страницу к виджету
        self.window = None

    # --- сессия -----------------------------------------------------------
    @property
    def is_guest(self):
        return self.user_id is None

    @property
    def conn(self):
        """База, с которой работают страницы: личная у пользователя, стартовый каталог у гостя."""
        return self.user_conn if self.user_conn is not None else self.guest_conn

    def open_session(self, user_id):
        self.close_session()
        DATA.mkdir(exist_ok=True)
        path = DATA / f'user_{user_id}.db'
        expert_db.init_db(path)                   # схема + стартовые оценки (при первом входе)
        self.user_conn = expert_db.connect(path)
        library_db.init(self.user_conn)
        release_planner.init(self.user_conn)
        music_catalog.init(self.user_conn)           # каталог треков (+ миграция старых баз)
        self.user_id = user_id
        self.release_prefill = None
        self.selected_run_id = None

    def close_session(self):
        if self.user_conn is not None:
            self.user_conn.close()
        self.user_conn = None
        self.user_id = None
        self.release_prefill = None
        self.selected_run_id = None

    def shutdown(self):
        self.close_session()
        self.guest_conn.close()

    # --- данные пользователя ----------------------------------------------
    @property
    def user(self):
        return self.accounts.profile(self.user_id) if self.user_id is not None else None

    @property
    def display_name(self):
        user = self.user
        return user['name'] if user else 'Guest'

    @property
    def initials(self):
        parts = self.display_name.split()
        letters = ''.join(p[0] for p in parts[:2]) or '?'
        return letters.upper()

    def log(self, action):
        if self.user_conn is not None:
            with self.user_conn:
                library_db.log(self.user_conn, action)
