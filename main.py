"""MILITANTUM — точка входа. Запуск: python main.py

MainWindow собирает приложение из готовых страниц и отвечает за навигацию:
  * публичный режим  — верхнее меню + Home / Archive / About;
  * рабочая область  — боковая панель + страницы студии и аккаунта (только после входа);
  * экраны доступа   — Sign In / Sign Up / Password Recovery на весь экран.
"""
import sys
import subprocess
import i18n
from i18n import tr
import traceback

from PySide6.QtCore import QPoint, Qt, QSettings
from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget, QWidget

import design
import user_tools
import accounts
from accounts import Accounts
from account_ui import AuthPage, ProfilePage, SettingsPage
from ai_ui import AIPage
from analytics_ui import AnalyticsPage
from app_context import AppContext
from design import VIEW, Toast, hbox, message_box, scroll_wrap, vbox, vw
from expert_ui import ExpertPage
from history_ui import HistoryPage
from library_ui import ArchivePage, TrackManagementPage
from public_ui import AboutPage, HomePage
from reports_ui import ReportsPage
from release_ui import ReleasePage
from music_ui import MusicPage
import music_catalog
from shell_ui import ACCOUNT_PAGES, AUTH_PAGES, PROTECTED, PUBLIC_PAGES, STUDIO_PAGES, PublicHeader, Sidebar

PAGE_TITLES = {'home': 'Home', 'archive': 'Archive', 'about': 'About', 'signin': 'Sign in', 'signup': 'Sign up',
               'recovery': 'Password recovery', 'tracks': 'Track management', 'expert': 'Expert system',
               'analytics': 'Analytics', 'recommendations': 'AI recommendations', 'history': 'History',
               'reports': 'Reports', 'releases': 'Release planner', 'music': 'Music discovery', 'profile': 'Profile', 'settings': 'Settings'}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('MILITANTUM')
        self.setMinimumSize(980, 620)
        i18n.set_language(QSettings("MILITANTUM","MILITANTUM").value("language","ru",str))
        self.ctx = AppContext(Accounts())
        ctx = self.ctx
        ctx.window = self
        ctx.go, ctx.notify, ctx.logout, ctx.login = self.go, self.notify, self.logout, self.login
        ctx.user_changed, ctx.scroll_to = self.user_changed, self.scroll_to
        self.pending = None                        # страница, которую хотел открыть гость до входа
        self.current = 'home'

        central = QWidget()
        central.setObjectName('centralRoot')   # фон только у корня: стиль без селектора красил бы ВСЕ дочерние виджеты
        central.setStyleSheet(f'QWidget#centralRoot{{background:{design.BLACK};}}')
        self.setCentralWidget(central)
        root = vbox(central)
        self.modes = QStackedWidget()               # 0 — публичный, 1 — рабочая область, 2 — вход
        root.addWidget(self.modes)

        # публичный режим: шапка + страницы
        public = QWidget()
        pl = vbox(public)
        self.header = PublicHeader(ctx)
        pl.addWidget(self.header)
        self.public_stack = QStackedWidget()
        pl.addWidget(self.public_stack, 1)
        self.modes.addWidget(public)

        # рабочая область: боковая панель + страницы
        workspace = QWidget()
        wl = hbox(workspace)
        self.sidebar = Sidebar(ctx)
        wl.addWidget(self.sidebar)
        self.work_stack = QStackedWidget()
        wl.addWidget(self.work_stack, 1)
        self.modes.addWidget(workspace)

        # экраны доступа
        self.auth_stack = QStackedWidget()
        self.modes.addWidget(self.auth_stack)

        self.pages = {}                              # ключ -> (страница, прокручиваемая область, стек)
        builders = [
            ('home', lambda: HomePage(ctx), self.public_stack), ('archive', lambda: ArchivePage(ctx), self.public_stack),
            ('about', lambda: AboutPage(ctx), self.public_stack),
            ('signin', lambda: AuthPage(ctx, 'signin'), self.auth_stack), ('signup', lambda: AuthPage(ctx, 'signup'), self.auth_stack),
            ('recovery', lambda: AuthPage(ctx, 'recovery'), self.auth_stack),
            ('tracks', lambda: TrackManagementPage(ctx), self.work_stack), ('expert', lambda: ExpertPage(ctx), self.work_stack),
            ('analytics', lambda: AnalyticsPage(ctx), self.work_stack), ('recommendations', lambda: AIPage(ctx), self.work_stack),
            ('music', lambda: MusicPage(ctx), self.work_stack), ('releases', lambda: ReleasePage(ctx), self.work_stack), ('history', lambda: HistoryPage(ctx), self.work_stack), ('reports', lambda: ReportsPage(ctx), self.work_stack),
            ('profile', lambda: ProfilePage(ctx), self.work_stack), ('settings', lambda: SettingsPage(ctx), self.work_stack),
        ]
        for key, build, stack in builders:
            page = build()
            if stack is self.auth_stack:
                page.setMinimumHeight(700)           # на низком окне форма прокручивается, а не сжимается
            area = scroll_wrap(page)
            stack.addWidget(area)
            self.pages[key] = (page, area, stack)

        self.toast = Toast(central)
        VIEW.changed.connect(self.on_view_changed)
        self.go('home')

    # --- навигация ---------------------------------------------------------------
    def go(self, page):
        if page not in self.pages:
            return
        if page in PROTECTED and self.ctx.is_guest:
            self.pending = page
            self.notify(f'Sign in to open {PAGE_TITLES[page]}', 'error')
            page = 'signin'
        elif page in AUTH_PAGES and not self.ctx.is_guest and page != 'recovery':
            page = 'profile'                         # вошедшему пользователю экран входа не нужен
        widget, area, stack = self.pages[page]
        try:
            widget.refresh()
        except Exception as exc:                     # ошибка в одной странице не должна ронять приложение
            traceback.print_exc()
            self.notify(f'Could not load {PAGE_TITLES[page]}: {exc}', 'error')
        stack.setCurrentWidget(area)
        area.verticalScrollBar().setValue(0)
        self.modes.setCurrentIndex(0 if stack is self.public_stack else 1 if stack is self.work_stack else 2)
        self.current = page
        self.header.set_active(page)
        self.sidebar.set_active(page)
        self.setWindowTitle(f'MILITANTUM — {tr(PAGE_TITLES[page])}')

    def switch_language(self):
        if not design.confirm_box(self, 'Switch language',
                'The app will restart. Save your changes first. You will need to sign in again.', 'Apply language'):
            return
        settings = QSettings('MILITANTUM','MILITANTUM')
        settings.setValue('language', 'en' if i18n.LANG == 'ru' else 'ru')
        settings.sync()
        self.ctx.shutdown()
        QApplication.exit(42)

    def login(self, user_id):
        self.ctx.open_session(user_id)
        if QSettings('MILITANTUM','MILITANTUM').value('daily_backup',False,bool):
            try:
                user_tools.daily_backup(accounts.DATA)
            except Exception as exc:
                self.notify('Automatic backup failed: ' + str(exc), 'error')
        self.header.refresh_user()
        self.sidebar.refresh_user()
        target, self.pending = self.pending or 'expert', None
        self.go(target)
        upcoming = music_catalog.upcoming(self.ctx.conn)
        if upcoming: self.notify(tr("Upcoming releases (7 days)")+": "+str(len(upcoming)))

    def logout(self):
        music = self.pages['music'][0]
        music.generation += 1
        music.player.stop()
        music.player.setSource(__import__('PySide6.QtCore',fromlist=['QUrl']).QUrl())
        music.key.clear()
        self.ctx.close_session()
        self.pending = None
        self.header.refresh_user()
        self.sidebar.refresh_user()
        self.go('home')
        self.notify('You have signed out')

    def user_changed(self):
        self.header.refresh_user()
        self.sidebar.refresh_user()

    def scroll_to(self, widget):
        _page, area, _stack = self.pages[self.current]
        point = widget.mapTo(area.widget(), QPoint(0, 0))
        area.verticalScrollBar().setValue(max(0, point.y() - 24))

    def notify(self, message, kind='success'):
        self.toast.show_message(message, kind)

    # --- размеры окна ------------------------------------------------------------
    def on_view_changed(self):
        self.header.set_margin(int(vw(3.4, 20, 80)))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        VIEW.set_size(self.width(), self.height())
        self.toast.reposition()

    def closeEvent(self, event):
        self.ctx.shutdown()
        super().closeEvent(event)


def excepthook(exc_type, exc, tb):
    """Любая непойманная ошибка показывается окном, а не молча закрывает программу."""
    traceback.print_exception(exc_type, exc, tb)
    app = QApplication.instance()
    parent = app.activeWindow() if app else None
    try:
        message_box(parent, 'Unexpected error', f'{exc_type.__name__}: {exc}')
    except Exception:
        pass


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('MILITANTUM')
    app.setOrganizationName('MILITANTUM')
    design.load_fonts()
    app.setFont(design.make_font(15))
    app.setStyleSheet(design.stylesheet())
    sys.excepthook = excepthook
    window = MainWindow()
    screen = app.primaryScreen().availableGeometry()
    window.resize(min(1440, screen.width()), min(900, screen.height()))
    window.show()
    code = app.exec()
    if code == 42:
        subprocess.Popen([sys.executable, str(design.BASE / 'main.py')], cwd=str(design.BASE))
        code = 0
    sys.exit(code)


if __name__ == '__main__':
    main()
