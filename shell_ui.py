"""Каркас навигации: верхнее меню публичных страниц (с выпадающим Workspace) и боковая панель."""
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QScrollArea, QSizePolicy, QWidget

from i18n import tr
from design import (BLACK, RED, WHITE, AppButton, Wordmark, flags, hbox, icon_button, label, line_separator,
                    make_font, make_pixmap, mono_label, text_button, vbox)

PUBLIC_PAGES = ('home', 'archive', 'about')
AUTH_PAGES = ('signin', 'signup', 'recovery')
STUDIO_PAGES = ('tracks', 'expert', 'analytics', 'recommendations', 'history', 'reports', 'releases', 'music')
ACCOUNT_PAGES = ('profile', 'settings')
PROTECTED = STUDIO_PAGES + ACCOUNT_PAGES

NAV_GROUPS = [
    ('Public', [('home', 'Home'), ('archive', 'Archive'), ('about', 'About')]),
    ('Studio', [('tracks', 'Track management'), ('expert', 'Expert system'), ('analytics', 'Analytics'),
                ('recommendations', 'AI recommendations'), ('history', 'History'), ('reports', 'Reports'), ('releases', 'Release planner'), ('music', 'Music discovery')]),
    ('Account', [('profile', 'Profile'), ('settings', 'Settings')]),
]
WORKSPACE_ITEMS = [('expert', 'Expert System'), ('analytics', 'Analytics'),
                   ('recommendations', 'AI Recommendations'), ('history', 'History'), ('reports', 'Reports'), ('releases', 'Release planner'), ('music', 'Music discovery')]


class ElideLabel(QLabel):
    """Подпись, которая обрезается многоточием, а не растягивает панель."""

    def __init__(self, text, px, weight, color, mono=False):
        super().__init__(text)
        self.setFont(make_font(max(13 if mono else 15, px), weight, mono))
        self.color = QColor(color)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setToolTip(text)

    def sizeHint(self):
        return QSize(60, int(self.font().pixelSize() * 1.6))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setFont(self.font())
        p.setPen(self.color)
        text = QFontMetricsF(self.font()).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        p.drawText(QRectF(0, 0, self.width(), self.height()), flags(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter), text)


def clear_layout(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().deleteLater()
        elif item.layout():
            clear_layout(item.layout())


# --- верхнее меню ------------------------------------------------------------------------
class NavTab(QAbstractButton):
    """Пункт верхнего меню: DM Mono 11px, активный — белый с красной чертой снизу."""

    def __init__(self, text, suffix=''):
        super().__init__()
        self.text_value, self.suffix, self.active = tr(text).upper(), suffix, False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(make_font(14, 600))
        self.setMouseTracking(True)
        self.hover = False

    def sizeHint(self):
        fm = QFontMetricsF(self.font())
        extra = 22 if self.suffix else 0
        return QSize(int(fm.horizontalAdvance(self.text_value)) + 26 + extra, 72)

    def set_active(self, value):
        self.active = value
        self.update()

    def enterEvent(self, event):
        self.hover = True
        self.update()

    def leaveEvent(self, event):
        self.hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(self.font())
        p.setPen(QColor('#ffffff' if (self.active or self.hover) else '#888888'))
        fm = QFontMetricsF(self.font())
        w = fm.horizontalAdvance(self.text_value)
        total = w + (22 if self.suffix else 0)
        x = (self.width() - total) / 2
        p.drawText(QPointF(x, self.height() / 2 + 4), self.text_value)
        if self.suffix:
            p.setFont(make_font(16, 400, mono=True))
            p.setPen(QColor(RED))
            p.drawText(QPointF(x + w + 9, self.height() / 2 + 5), self.suffix)
        if self.active:
            p.fillRect(QRectF(20, self.height() - 3, self.width() - 40, 3), QColor(RED))


class DropRow(QAbstractButton):
    """Строка выпадающего меню Workspace: «01  Expert System  →»."""

    def __init__(self, number, text):
        super().__init__()
        self.number, self.text_value, self.hover = number, tr(text), False
        self.setFixedHeight(49)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def enterEvent(self, event):
        self.hover = True
        self.update()

    def leaveEvent(self, event):
        self.hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self.hover:
            p.fillRect(self.rect(), QColor('#1b1b1b'))
        p.fillRect(QRectF(0, self.height() - 1, self.width(), 1), QColor('#292929'))
        p.setFont(make_font(12, 400, mono=True))
        p.setPen(QColor('#aaa7a4'))
        p.drawText(QPointF(12, self.height() / 2 + 3), self.number)
        p.setFont(make_font(14, 600))
        p.setPen(QColor('#ffffff' if self.hover else '#bbbbbb'))
        p.drawText(QPointF(42, self.height() / 2 + 4), self.text_value.upper())
        p.drawPixmap(int(self.width() - 30), int(self.height() / 2 - 7), make_pixmap('arrow', '#bbbbbb', 14))


class WorkspaceMenu(QFrame):
    """Всплывающее меню Workspace (закрывается щелчком вне меню)."""
    closed = Signal()

    def __init__(self, parent, on_choose):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName('dropdown')
        self.setFixedWidth(340)
        lay = vbox(self, (8, 8, 8, 8))
        for i, (page, text) in enumerate(WORKSPACE_ITEMS):
            row = DropRow(f'0{i + 1}', text)
            row.clicked.connect(lambda _=False, p=page: (self.hide(), on_choose(p)))
            lay.addWidget(row)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.closed.emit()


class PublicHeader(QFrame):
    """Верхняя панель Home / Archive / About: логотип, меню, вход и регистрация."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName('publicHeader')
        self.setFixedHeight(72)
        self.setStyleSheet('QFrame#publicHeader{background:#0a0a0a;border:0;border-bottom:1px solid #333;}')
        lay = hbox(self, (int(0.034 * 1440), 0, int(0.034 * 1440), 0))
        self.lay = lay
        left = QWidget()
        ll = hbox(left)
        self.wordmark = Wordmark(WHITE, 18)
        self.wordmark.clicked.connect(lambda: ctx.go('home'))
        ll.addWidget(self.wordmark)
        ll.addStretch(1)
        lay.addWidget(left, 1)

        nav = QWidget()
        nl = hbox(nav)
        self.tabs = {}
        for page, text in (('home', 'Home'), ('archive', 'Archive'), ('about', 'About')):
            tab = NavTab(text)
            tab.clicked.connect(lambda _=False, p=page: ctx.go(p))
            nl.addWidget(tab)
            self.tabs[page] = tab
        self.workspace = NavTab('Workspace', '+')
        self.workspace.clicked.connect(self.toggle_menu)
        nl.addWidget(self.workspace)
        lay.addWidget(nav, 0)

        self.actions_holder = QWidget()
        self.actions = hbox(self.actions_holder, spacing=14)
        lay.addWidget(self.actions_holder, 1, Qt.AlignmentFlag.AlignRight)
        self.menu = WorkspaceMenu(self, self.choose)
        self.menu.closed.connect(self._menu_hidden)
        self.refresh_user()

    def toggle_menu(self):
        self.workspace.suffix = '−'
        self.workspace.update()
        self.menu.adjustSize()
        origin = self.workspace.mapToGlobal(QPoint(self.workspace.width() - self.menu.width(), self.workspace.height()))
        self.menu.move(origin)
        self.menu.show()

    def _menu_hidden(self):
        self.workspace.suffix = '+'
        self.workspace.update()

    def choose(self, page):
        self.ctx.go(page)

    def refresh_user(self):
        clear_layout(self.actions)
        ctx = self.ctx
        switch = AppButton('RU / EN', 'outline')
        switch.clicked.connect(ctx.window.switch_language)
        self.actions.addWidget(switch)
        if ctx.is_guest:
            signin = text_button('Sign in')
            signin.clicked.connect(lambda: ctx.go('signin'))
            join = AppButton('Join archive', 'primary', 'arrow')
            join.clicked.connect(lambda: ctx.go('signup'))
            self.actions.addWidget(signin)
            self.actions.addWidget(join)
        else:
            name = text_button(ctx.display_name)
            name.clicked.connect(lambda: ctx.go('profile'))
            out = AppButton('Sign out', 'outline', 'logout')
            out.clicked.connect(ctx.logout)
            self.actions.addWidget(name)
            self.actions.addWidget(out)

    def set_active(self, page):
        for key, tab in self.tabs.items():
            tab.set_active(key == page)
        self.workspace.set_active(page in [p for p, _ in WORKSPACE_ITEMS])

    def set_margin(self, margin):
        self.lay.setContentsMargins(margin, 0, margin, 0)


# --- боковая панель ------------------------------------------------------------------------
class SideNavButton(QAbstractButton):
    """Пункт боковой панели: номер DM Mono 8px + название, активный — красная черта слева."""

    def __init__(self, number, text):
        super().__init__()
        self.number, self.text_value, self.active, self.hover = number, tr(text).upper(), False, False
        self.setFixedHeight(48)
        self.setToolTip(self.text_value)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def set_active(self, value):
        self.active = value
        self.update()

    def enterEvent(self, event):
        self.hover = True
        self.update()

    def leaveEvent(self, event):
        self.hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        if self.hover and not self.active:
            p.fillRect(self.rect(), QColor('#151515'))
        if self.active:
            p.fillRect(self.rect(), QColor('#1e1e1e'))
            p.fillRect(QRectF(0, 0, 2, self.height()), QColor(RED))
        p.setFont(make_font(12, 400, mono=True))
        p.setPen(QColor('#888888' if not self.active else '#bbbbbb'))
        p.drawText(QPointF(12, self.height() / 2 + 3), self.number)
        p.setFont(make_font(15, 600))
        p.setPen(QColor('#ffffff' if self.active else ('#bbbbbb' if self.hover else '#b8b5b1')))
        p.drawText(QRectF(38, 0, self.width()-46, self.height()), flags(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter, Qt.TextFlag.TextWordWrap), self.text_value)


class Sidebar(QFrame):
    """Боковая панель рабочей области (255px): логотип, группы навигации, текущий пользователь."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName('sidebar')
        self.setFixedWidth(288)
        self.setStyleSheet('QFrame#sidebar{background:#080808;border:0;border-right:1px solid #292929;}')
        root = vbox(self, (20, 28, 20, 18))
        self.wordmark = Wordmark(WHITE, 18)
        self.wordmark.clicked.connect(lambda: ctx.go('home'))
        root.addWidget(self.wordmark)
        root.addSpacing(22)
        edition = QFrame()
        edition.setObjectName('edition')
        edition.setStyleSheet('QFrame#edition{border:0;border-top:1px solid #292929;border-bottom:1px solid #292929;background:transparent;}')
        el = vbox(edition, (0, 14, 0, 14))
        el.addWidget(label('ARTIST CONTROL SYSTEM\nEDITION 02 / 2026', 11, 400, '#a3a09d', mono=True))
        root.addWidget(edition)
        root.addSpacing(18)

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setStyleSheet('QScrollArea{background:transparent;border:0;}')
        holder = QWidget()
        holder.setStyleSheet('background:transparent;')
        nl = vbox(holder, (0, 0, 0, 0), 14)
        self.buttons = {}
        for group, items in NAV_GROUPS:
            col = vbox(spacing=2)
            col.addWidget(mono_label(group, 10, '#999591'))
            col.addSpacing(6)
            for i, (page, text) in enumerate(items):
                b = SideNavButton(f'{i + 1:02d}', text)
                b.clicked.connect(lambda _=False, p=page: ctx.go(p))
                col.addWidget(b)
                self.buttons[page] = b
            nl.addLayout(col)
        nl.addStretch(1)
        area.setWidget(holder)
        root.addWidget(area, 1)

        switch = AppButton('RU / EN', 'outline')
        switch.clicked.connect(ctx.window.switch_language)
        root.addWidget(switch)
        root.addWidget(line_separator('#292929'))
        user = QWidget()
        ul = hbox(user, (0, 16, 0, 0), 10)
        self.avatar = QLabel('')
        self.avatar.setFixedSize(35, 35)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar.setFont(make_font(12, 500, mono=True))
        self.avatar.setStyleSheet('border:1px solid #555;background:#171717;color:white;')
        col = vbox(spacing=3)
        self.name = ElideLabel('', 12, 700, WHITE)
        self.email = ElideLabel('', 10, 400, '#a6a29e', mono=True)
        col.addWidget(self.name)
        col.addWidget(self.email)
        out = icon_button('logout', 'Sign out', 'rowicon', '#777777')
        out.clicked.connect(ctx.logout)
        ul.addWidget(self.avatar)
        ul.addLayout(col, 1)
        ul.addWidget(out)
        root.addWidget(user)
        self.refresh_user()

    def refresh_user(self):
        user = self.ctx.user
        self.avatar.setText(self.ctx.initials)
        self.name.setText(user['name'] if user else '')
        self.name.setToolTip(user['name'] if user else '')
        self.email.setText(user['email'] if user else '')
        self.email.setToolTip(user['email'] if user else '')
        self.name.update()
        self.email.update()

    def set_active(self, page):
        for key, b in self.buttons.items():
            b.set_active(key == page)
