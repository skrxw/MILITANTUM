"""Публичные страницы: Home и About, а также общий подвал сайта."""
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QGridLayout, QLabel, QSizePolicy, QWidget

import library_db
from i18n import tr
from design import (BLACK, RED, VIEW, WHITE, AppButton, CoverImage, DisplayText, box, clamp, eyebrow, hbox,
                    label, line_separator, make_font, make_pixmap, mono_label, pixmap, vbox, vw)


def years_text(rows):
    """Диапазон лет каталога, например 2024—2026 (считается по данным, а не выдуман)."""
    years = [y for y in (library_db.release_year(r['released']) for r in rows) if y]
    if not years:
        return ''
    return f'{min(years)}—{max(years)}'


class ReflowLabel(QLabel):
    """Подпись, размер шрифта которой зависит от ширины окна (clamp(lo, vw, hi))."""

    def __init__(self, text, vw_percent, lo, hi, weight=400, color=WHITE, tracking=0.0, mono=False, line_height=None):
        super().__init__(tr(text))
        self.params = (vw_percent, lo, hi, weight, tracking, mono)
        self.setWordWrap(True)
        self.setStyleSheet(f'color:{color};background:transparent;')
        VIEW.changed.connect(self._apply)
        self._apply()

    def _apply(self):
        percent, lo, hi, weight, tracking, mono = self.params
        self.setFont(make_font(vw(percent, lo, hi), weight, mono, tracking))


class VerticalText(QWidget):
    """Вертикальная надпись (writing-mode: vertical-rl)."""

    def __init__(self, text, color='#080808'):
        super().__init__()
        self.text_value, self.color = tr(text), QColor(color)
        self.setFixedWidth(30)
        self.setMinimumHeight(320)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(make_font(13, 500, mono=True, tracking=0.07))
        p.setPen(self.color)
        p.translate(self.width() / 2 + 4, 0)
        p.rotate(90)
        p.drawText(QPointF(0, 0), self.text_value)


def footer_link(text, callback, color='#aaaaaa'):
    b = AppButton(text, 'text')
    b.setStyleSheet(f'QPushButton{{color:{color};text-align:left;border:0;background:transparent;}}'
                    'QPushButton:hover{color:#e11919;}')
    b.clicked.connect(callback)
    return b


class Footer(QFrame):
    """Подвал: огромный MILITAN/TUM, навигация и сведения о проекте."""

    def __init__(self, ctx, tone='dark'):
        super().__init__()
        self.setObjectName('siteFooter')
        light = tone == 'light'
        border = '#999999' if light else '#333333'
        self.setStyleSheet(f'QFrame#siteFooter{{background:{"#e9e8e4" if light else BLACK};border:0;border-top:1px solid {border};}}')
        self.setMinimumHeight(430)
        self.lay = hbox(self, (60, 70, 60, 32), 40)
        mark = DisplayText('MILITAN\nTUM', 12, 85, 165, tracking=-0.1, lh=0.65, color='#111111' if light else WHITE)
        self.lay.addWidget(mark, 2, Qt.AlignmentFlag.AlignBottom)
        link_color = '#444444' if light else '#aaaaaa'
        head_color = '#444444' if light else '#aaaaaa'
        nav = vbox(spacing=14)
        nav.addWidget(eyebrow('Navigation', head_color))
        for page, text in (('home', 'Home'), ('archive', 'Archive'), ('about', 'About')):
            nav.addWidget(footer_link(text, lambda _=False, p=page: ctx.go(p), link_color))
        nav.addWidget(footer_link('Sign in' if ctx.is_guest else 'Profile',
                                  lambda: ctx.go('signin' if ctx.is_guest else 'profile'), link_color))
        project = vbox(spacing=14)
        project.addWidget(eyebrow('Project', head_color))
        for line in ('Music archive', 'Lead-single expert system', 'Python · PySide6 · SQLite', '©2026 MILITANTUM'):
            project.addWidget(label(line, 10, 400, link_color, mono=True, upper=True))
        self.lay.addLayout(nav, 1)
        self.lay.addLayout(project, 1)
        VIEW.changed.connect(self._pad)
        self._pad()

    def _pad(self):
        m = int(VIEW.w * 0.034)
        self.lay.setContentsMargins(m, 70, m, 32)


class ReleaseCard(QAbstractButton):
    """Карточка релиза (.release-card): обложка, затемнение снизу, номер, название и кнопка play."""

    def __init__(self, number, row):
        super().__init__()
        self.number = number
        self.title = row['title']
        self.date = row['released']
        self.pm = pixmap(f"cover_{library_db.cover_of(row)}.jpg")
        self.hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        VIEW.changed.connect(self._height)
        self._height()

    def _height(self):
        self.setFixedHeight(int(clamp(390, VIEW.w * 0.38, 590)))

    def enterEvent(self, event):
        self.hover = True
        self.update()

    def leaveEvent(self, event):
        self.hover = False
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        if not self.pm.isNull():
            zoom = 1.025 if self.hover else 1.0
            scale = max(w / self.pm.width(), h / self.pm.height()) * zoom
            sw, sh = w / scale, h / scale
            p.drawPixmap(QRectF(0, 0, w, h), self.pm,
                         QRectF((self.pm.width() - sw) / 2, (self.pm.height() - sh) * 0.35, sw, sh))
        p.fillRect(QRectF(0, h * 0.4, w, h * 0.6), QColor(0, 0, 0, 184))      # затемнение: inset 40% 0 0
        p.setPen(QColor('#ffffff'))
        p.setFont(make_font(11, 400, mono=True))
        p.drawText(QPointF(25, 32), self.number)
        title_px = vw(3, 25, 45)
        p.setFont(make_font(12, 500))
        p.drawText(QPointF(28, h - 28), tr(f'MUSIC · {self.date}').upper())
        title_font = make_font(title_px, 700, tracking=-0.025)
        p.setFont(title_font)
        title = QFontMetricsF(title_font).elidedText(self.title, Qt.TextElideMode.ElideRight, w - 28 - 100)
        p.drawText(QPointF(28, h - 28 - 24), title)
        p.setFont(make_font(12, 500))
        p.drawText(QPointF(28, h - 28 - 24 - title_px * 0.95 - 4), tr('LISTENING TO'))
        p.setPen(QPen(QColor('#ffffff'), 1))
        p.drawRect(QRectF(w - 25 - 48, h - 28 - 48, 48, 48))
        p.drawPixmap(int(w - 25 - 48 + 15), int(h - 28 - 48 + 15), make_pixmap('play', '#ffffff', 18))
        p.setPen(QPen(QColor('#444444'), 1))                                  # границы справа и снизу
        p.drawLine(QPointF(w - 0.5, 0), QPointF(w - 0.5, h))
        p.drawLine(QPointF(0, h - 0.5), QPointF(w, h - 0.5))


def section_title(small, title, button_text=None, callback=None, dark=True):
    row = QWidget()
    lay = hbox(row)
    left = vbox(spacing=12)
    left.addWidget(mono_label(small, 12, '#b8b5b1' if dark else '#444444'))
    left.addWidget(DisplayText(title, 6, 45, 82, tracking=-0.025, lh=1.0, upper=True, color=WHITE if dark else '#080808'))
    lay.addLayout(left, 1)
    if button_text:
        b = AppButton(button_text, 'text', 'arrow')
        b.setStyleSheet('QPushButton{color:#ffffff;border:0;border-bottom:1px solid #777;padding:0 0 8px 0;background:transparent;}'
                        'QPushButton:hover{color:#e11919;border-bottom-color:#e11919;}')
        b.clicked.connect(callback)
        lay.addWidget(b, 0, Qt.AlignmentFlag.AlignBottom)
    return row


class HomePage(QWidget):
    """Главная: hero-баннер, «Listening now», блок About и подвал."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.root = vbox(self)
        VIEW.changed.connect(self._size_hero)
        self.refresh()

    def refresh(self):
        while self.root.count():
            item = self.root.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        ctx = self.ctx
        rows = [r for r in library_db.list_tracks(ctx.conn) if r['status'] == 'Published'] or library_db.list_tracks(ctx.conn)

        # --- hero: картинка уже содержит слово MILITANTUM, поэтому второй заголовок не рисуем
        self.hero = QFrame()
        hl = vbox(self.hero)
        self.hero_image = CoverImage('hero.jpg', anchor=(0.5, 0.82), shade=QColor(0, 0, 0, 24), contain=True)
        il = vbox(self.hero_image, (int(VIEW.w * 0.034), 36, 0, 0))
        il.addWidget(eyebrow('WELCOME TO / MILITANTUM', '#e8e8e8'), 0, Qt.AlignmentFlag.AlignTop)
        il.addStretch(1)
        bar = QFrame()
        bar.setObjectName('heroBar')
        bar.setStyleSheet('QFrame#heroBar{background:#080808;border:0;border-top:1px solid rgba(255,255,255,140);}')
        bar.setMinimumHeight(104)
        bl = hbox(bar, (int(VIEW.w * 0.034), 20, int(VIEW.w * 0.034), 20), 24)
        bl.addWidget(label('A sonic archive of dark romance,\nritual noise and human fracture.', 15, 500, WHITE, wrap=True))
        bl.addStretch(1)
        enter = AppButton('Enter archive', 'primary', 'arrow')
        enter.clicked.connect(lambda: ctx.go('archive'))
        bl.addWidget(enter)
        hl.addWidget(self.hero_image, 1)
        hl.addWidget(bar)
        self.root.addWidget(self.hero)
        self._size_hero()

        # --- Listening now
        section = box('homeSection', '#0b0b0b')
        sl = vbox(section, (int(VIEW.w * 0.034), 105, int(VIEW.w * 0.034), 120))
        sl.addWidget(section_title('01 / Selected transmissions', 'Listening now',
                                   f'View all {len(rows)} tracks', lambda: ctx.go('archive')))
        sl.addSpacing(45)
        grid_holder = box('releaseGrid', border='border:0;border-left:1px solid #444;border-top:1px solid #444;')
        grid = QGridLayout(grid_holder)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(0)
        for i, row in enumerate(rows[:4]):
            card = ReleaseCard(f'0{i + 1}', row)
            card.clicked.connect(lambda: ctx.go('archive'))
            grid.addWidget(card, i // 2, i % 2)
        sl.addWidget(grid_holder)
        if not rows:
            sl.addWidget(label('The catalogue is empty. Add tracks in Track management.', 12, 400, '#aaaaaa', mono=True))
        self.root.addWidget(section)

        # --- About teaser
        teaser = box('aboutTeaser', '#dad9d5')
        teaser.setMinimumHeight(820)
        tl = QGridLayout(teaser)
        tl.setContentsMargins(int(VIEW.w * 0.034), 80, int(VIEW.w * 0.034), 80)
        text = vbox(spacing=0)
        text.addStretch(1)
        text.addWidget(eyebrow('02 / Artist dossier', '#444444'))
        text.addSpacing(24)
        text.addWidget(DisplayText('ABOUT\nMILITANTUM', 8, 68, 124, tracking=-0.015, lh=1.05, color='#080808'))
        text.addSpacing(44)
        para = label('Born from the collision of post-industrial noise and gothic poetry. An independent project '
                     'documenting beauty after collapse.', 14, 400, '#080808', mono=True, wrap=True)
        para.setMaximumWidth(520)
        text.addWidget(para)
        text.addSpacing(36)
        read = AppButton('Read artist biography', 'outline', 'arrow', tone='light')
        read.clicked.connect(lambda: ctx.go('about'))
        text.addWidget(read, 0, Qt.AlignmentFlag.AlignLeft)
        text.addStretch(1)
        tl.addLayout(text, 0, 0)
        artist = CoverImage('artist.jpg', gray=True, anchor=(0.5, 0.35))
        artist.setFixedHeight(610)
        tl.addWidget(artist, 0, 1, Qt.AlignmentFlag.AlignVCenter)
        span = years_text(library_db.list_tracks(ctx.conn))
        tl.addWidget(VerticalText(f'MILITANTUM / ARCHIVE{" / " + span if span else ""}'), 0, 2, Qt.AlignmentFlag.AlignCenter)
        tl.setColumnStretch(0, 42)
        tl.setColumnStretch(1, 45)
        tl.setColumnStretch(2, 13)
        self.root.addWidget(teaser)
        self.root.addWidget(Footer(ctx))

    def _size_hero(self):
        if hasattr(self, 'hero'):
            self.hero.setFixedHeight(max(540, round(VIEW.w*692/1260)+92))


class AboutPage(QWidget):
    """About: фоновый портрет, манифест и «Selected works» из каталога."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.root = vbox(self)
        VIEW.changed.connect(self._size)
        self.refresh()

    def refresh(self):
        while self.root.count():
            item = self.root.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        ctx = self.ctx
        rows = library_db.filter_tracks(library_db.list_tracks(ctx.conn))
        span = years_text(rows)

        self.hero = CoverImage('about.jpg', anchor=(0.5, 0.42), gray=True, shade=QColor(0, 0, 0, 120))
        hl = vbox(self.hero, (int(VIEW.w * 0.034), 50, int(VIEW.w * 0.034), 50))
        hl.addStretch(1)
        hl.addWidget(eyebrow(f'ARTIST DOSSIER{" / ARCHIVE " + span if span else ""}', '#dddddd'))
        hl.addSpacing(30)
        hl.addWidget(DisplayText('ABOUT\nMILITANTUM', 13, 90, 190, tracking=-0.015, lh=1.05))
        self.root.addWidget(self.hero)
        self._size()

        manifesto = box('manifesto', '#e9e8e4')
        ml = hbox(manifesto, (int(VIEW.w * 0.034), 110, int(VIEW.w * 0.034), 110), 30)
        ml.addWidget(mono_label('01 / Biography', 10, '#111111'), 1, Qt.AlignmentFlag.AlignTop)
        right = vbox(spacing=0)
        right.addWidget(ReflowLabel('MILITANTUM is a multidisciplinary music project operating between gothic minimalism, '
                                    'post-industrial noise and fragile pop.', 4.2, 30, 66, 700, '#111111', -0.025))
        right.addSpacing(60)
        cols = hbox(spacing=70)
        for text in (
            f'This application is the working archive of the project. It stores the catalogue of releases '
            f'({len(rows)} tracks at the moment{", " + span if span else ""}), lets you add, edit and remove '
            f'tracks, and keeps every analysis you run in a personal database.',
            'The expert system answers one question: which track should be released as the lead single of the album '
            '"Welcome To Militantum". Several experts score each candidate on five weighted criteria, and the '
            'program ranks the tracks and explains its choice with IF–THEN rules.'):
            cols.addWidget(label(text, 13, 400, '#111111', mono=True, wrap=True), 1, Qt.AlignmentFlag.AlignTop)
        right.addLayout(cols)
        ml.addLayout(right, 3)
        self.root.addWidget(manifesto)

        disco = box('discography', BLACK)
        dl = vbox(disco, (int(VIEW.w * 0.034), 110, int(VIEW.w * 0.034), 110))
        dl.addWidget(section_title('02 / Discography', 'Selected works'))
        dl.addSpacing(45)
        if not rows:
            dl.addWidget(label('No tracks in the catalogue yet.', 12, 400, '#aaaaaa', mono=True))
        for i, r in enumerate(rows[:5]):
            line = box('discoRow', border='border:0;border-top:1px solid #444;background:transparent;')
            rl = hbox(line, (0, 22, 0, 22), 12)
            rl.addWidget(mono_label(f'{i + 1:02d}', 10, WHITE), 1)
            rl.addWidget(label(r['title'], 20, 700, upper=True), 6)
            rl.addWidget(mono_label(r['album'] or '—', 10, WHITE), 3)
            rl.addWidget(mono_label(r['released'], 10, WHITE), 3)
            go = AppButton('', 'text', 'arrow')
            go.setStyleSheet('QPushButton{border:0;background:transparent;}')
            go.clicked.connect(lambda: ctx.go('archive'))
            rl.addWidget(go, 0)
            dl.addWidget(line)
        dl.addWidget(line_separator('#444444'))
        self.root.addWidget(disco)
        self.root.addWidget(Footer(ctx))

    def _size(self):
        if hasattr(self, 'hero'):
            self.hero.setFixedHeight(max(720, VIEW.h - 72))
