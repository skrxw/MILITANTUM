"""Дизайн-система MILITANTUM: цвета, шрифты, глобальные стили (QSS) и свои виджеты.

Все значения перенесены из Figma Make (src/index.css): цвета, размеры, отступы,
шрифты Inter и DM Mono. Здесь же лежат переиспользуемые элементы интерфейса:
кнопки, поля, панели, таблицы, диаграммы, модальные окна и уведомления.
"""
from __future__ import annotations

from i18n import tr
import math
from pathlib import Path
from string import Template

from PySide6.QtCore import QObject, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QIcon, QImage, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractButton, QComboBox, QDialog, QFrame, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
                               QSpinBox, QTableWidget, QVBoxLayout, QWidget, QToolTip)

BASE = Path(__file__).resolve().parent
ASSETS = BASE / 'assets'

# --- палитра Figma Make ------------------------------------------------------
BLACK = '#080808'       # фон
INK = '#111111'         # дополнительные поверхности
PAPER = '#e9e8e4'       # светлые поверхности
WHITE = '#f4f3ef'       # основной светлый текст
RED = '#e11919'         # красный акцент
WINE = '#4e080d'        # бордовый
GRAY = '#b8b5b1'        # второстепенный текст
LINE = '#2b2b2b'        # границы
# дополнительные оттенки из CSS макета
HEADER_BG, SECTION_BG, PANEL_BG, PANEL_LINE = '#0a0a0a', '#0b0b0b', '#141414', '#3b3535'
MUTED, DIM, TEAL_PAPER = '#bcb9b5', '#a3a09d', '#dad9d5'
RESULT_BG, RESULT_LINE = '#190c0e', '#5b161b'


# --- размер окна (аналог vw/vh из CSS) --------------------------------------
class _Viewport(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.w, self.h = 1440, 900

    def set_size(self, w, h):
        if (w, h) != (self.w, self.h):
            self.w, self.h = w, h
            self.changed.emit()


VIEW = _Viewport()


def clamp(lo, value, hi):
    return max(lo, min(hi, value))


def vw(percent, lo, hi):
    """Аналог CSS clamp(lo, percent*vw, hi)."""
    return clamp(lo, VIEW.w * percent / 100, hi)


# --- шрифты ------------------------------------------------------------------
SANS = ['Inter', 'Segoe UI', 'Arial', 'sans-serif']
MONO = ['DM Mono', 'Consolas', 'Cascadia Mono', 'Courier New', 'monospace']
_WEIGHTS = {400: QFont.Weight.Normal, 500: QFont.Weight.Medium, 600: QFont.Weight.DemiBold,
            700: QFont.Weight.Bold, 800: QFont.Weight.ExtraBold, 900: QFont.Weight.Black}


def load_fonts():
    """Подключает шрифты из assets/fonts (Inter, при наличии — DM Mono)."""
    for path in sorted((ASSETS / 'fonts').glob('*')):
        if path.suffix.lower() in ('.ttf', '.otf'):
            QFontDatabase.addApplicationFont(str(path))


def make_font(px, weight=400, mono=False, tracking=0.0, underline=False):
    f = QFont()
    f.setFamilies(MONO if mono else SANS)
    f.setPixelSize(max(1, round(px)))
    f.setWeight(_WEIGHTS.get(weight, QFont.Weight.Normal))
    f.setUnderline(underline)
    if tracking:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, tracking * px)
    return f


def label(text='', px=13, weight=400, color=WHITE, mono=False, tracking=0.0, upper=False, wrap=False,
          align=None, underline=False):
    text = tr(text)
    # V3.2: readable typography, with mono reserved for short metadata and numbers.
    # Wrapping explanatory text uses Inter rather than the compressed terminal look.
    if wrap and weight <= 600 and px < 18:
        mono = False
        px = max(14, px + 2)
        if len(text) > 60 and not text.isupper():
            upper = False
    elif px <= 11:
        px = 12 if mono else 14
    elif px <= 15:
        px = 15 if not mono else max(13, px)
    elif px == 18 and weight >= 700:
        px = 22
    w = QLabel(text.upper() if upper else text)
    w.setFont(make_font(px, weight, mono, tracking, underline))
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setStyleSheet(f'color:{color};background:transparent;')
    w.setWordWrap(wrap)
    if wrap:
        w.setContentsMargins(0, 2, 0, 2)
        w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    if align is not None:
        w.setAlignment(align)
    return w


def eyebrow(text, color='#aaaaaa'):
    return label(text, 12, 500, color, mono=True, tracking=0.035, upper=True)


def mono_label(text, px=9, color=MUTED, upper=True, wrap=False):
    return label(text, px, 400, color, mono=True, upper=upper, wrap=wrap)


# --- иконки (контуры из SVG макета, рисуются кистью) ------------------------------
_ICONS = {
    'menu': [[(4, 7), (20, 7)], [(4, 12), (20, 12)], [(4, 17), (20, 17)]],
    'search': [('circle', 11, 11, 7), [(20, 20), (16, 16)]],
    'arrow': [[(5, 12), (19, 12)], [(14, 7), (19, 12), (14, 17)]],
    'play': [[(9, 7), (17, 12), (9, 17), (9, 7)]],
    'plus': [[(12, 5), (12, 19)], [(5, 12), (19, 12)]],
    'edit': [[(4, 20), (8, 19), (19, 8), (16, 5), (5, 16), (4, 20)], [(14, 7), (17, 10)]],
    'trash': [[(5, 7), (19, 7)], [(9, 7), (9, 4), (15, 4), (15, 7)], [(8, 10), (8, 18)], [(12, 10), (12, 18)],
              [(16, 10), (16, 18)], [(6, 7), (7, 21), (17, 21), (18, 7)]],
    'close': [[(6, 6), (18, 18)], [(18, 6), (6, 18)]],
    'check': [[(5, 12), (9, 16), (19, 6)]],
    'download': [[(12, 3), (12, 15)], [(7, 10), (12, 15), (17, 10)], [(5, 20), (19, 20)]],
    'mail': [('rect', 3, 5, 18, 14), [(4, 7), (12, 13), (20, 7)]],
    'logout': [[(10, 5), (5, 5), (5, 19), (10, 19)], [(13, 8), (17, 12), (13, 16)], [(17, 12), (9, 12)]],
    'user': [('circle', 12, 8, 4), [(4, 21), (5, 16), (8, 14), (12, 14), (16, 14), (19, 16), (20, 21)]],
}
_icon_cache = {}


def make_pixmap(name, color=WHITE, size=18, width=1.7):
    scale = 2
    pm = QPixmap(size * scale, size * scale)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), width * size * scale / 24)
    pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    k = size * scale / 24
    for shape in _ICONS.get(name, _ICONS['arrow']):
        if shape and shape[0] == 'circle':
            _, cx, cy, r = shape
            p.drawEllipse(QPointF(cx * k, cy * k), r * k, r * k)
        elif shape and shape[0] == 'rect':
            _, x, y, w, h = shape
            p.drawRect(QRectF(x * k, y * k, w * k, h * k))
        else:
            path = QPainterPath(QPointF(shape[0][0] * k, shape[0][1] * k))
            for x, y in shape[1:]:
                path.lineTo(x * k, y * k)
            p.drawPath(path)
    p.end()
    pm.setDevicePixelRatio(scale)
    return pm


def icon(name, color=WHITE, size=18):
    key = (name, color, size)
    if key not in _icon_cache:
        _icon_cache[key] = QIcon(make_pixmap(name, color, size))
    return _icon_cache[key]


# --- глобальные стили -----------------------------------------------------------
_QSS = Template('''
QMainWindow, QDialog { background:$BLACK; }
QWidget { color:$WHITE; selection-background-color:$RED; selection-color:white; }
QLabel { background:transparent; }
QToolTip { background:#141414; color:$WHITE; border:1px solid #555; padding:6px; }
QScrollArea { border:0; background:transparent; }
QScrollBar:vertical { background:#111; width:8px; margin:0; }
QScrollBar::handle:vertical { background:#4b4b4b; min-height:30px; }
QScrollBar:horizontal { background:#111; height:8px; margin:0; }
QScrollBar::handle:horizontal { background:#4b4b4b; min-width:30px; }
QScrollBar::add-line, QScrollBar::sub-line { width:0; height:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }

/* кнопки */
QPushButton[variant="primary"], QPushButton[variant="outline"], QPushButton[variant="ghost"], QPushButton[variant="danger"] {
    min-height:46px; padding:0 16px; border:1px solid transparent; border-radius:5px; }
QPushButton[variant="primary"] { background:$RED; color:white; }
QPushButton[variant="primary"]:hover { background:#ff2929; }
QPushButton[variant="primary"]:pressed { background:#b51019; }
QPushButton[variant="primary"]:focus, QPushButton[variant="outline"]:focus { border:1px solid #ff7578; }
QPushButton[variant="primary"]:disabled { background:#4a1717; color:#8a6a6a; }
QPushButton[variant="outline"] { background:transparent; color:$WHITE; border-color:#666; }
QPushButton[variant="outline"]:hover { border-color:$RED; color:$RED; }
QPushButton[variant="outline"][tone="light"] { color:#111; border-color:#555; }
QPushButton[variant="ghost"] { background:transparent; color:$WHITE; border-color:#333; }
QPushButton[variant="ghost"]:hover { border-color:#777; }
QPushButton[variant="danger"] { background:#670e14; color:white; border-color:#a41d26; }
QPushButton[variant="danger"]:hover { background:#8a141c; }
QPushButton[variant="text"] { background:transparent; border:0; padding:0; color:$WHITE; }
QPushButton[variant="text"]:hover { color:$RED; }
QPushButton[variant="text"][tone="light"] { color:#111; }
QPushButton[variant="format"] { min-width:58px; min-height:44px; border:1px solid #555; background:transparent; color:#777; border-radius:0; }
QPushButton[variant="format"]:checked { background:$RED; border-color:$RED; color:white; }
QPushButton[variant="icon"] { background:transparent; border:1px solid #444; color:$WHITE; min-width:40px; max-width:40px; min-height:40px; max-height:40px; border-radius:0; }
QPushButton[variant="icon"]:hover { border-color:$RED; }
QPushButton[variant="rowicon"] { background:transparent; border:0; min-width:34px; max-width:34px; min-height:34px; max-height:34px; }
QPushButton[variant="rowicon"]:hover { background:#222; }

/* поля ввода */
QLineEdit[kind="underline"] { background:transparent; border:0; border-bottom:1px solid #777; min-height:48px; padding:0 3px; color:$WHITE; }
QLineEdit[kind="underline"]:focus { border-bottom:1px solid $RED; }
QLineEdit[kind="underline"]:read-only { color:#9b9a96; border-bottom:1px solid #3a3a3a; }
QLineEdit[kind="underline"][tone="light"] { color:#111; }
QLineEdit[kind="search"] { background:transparent; border:0; color:$WHITE; min-height:46px; }
QLineEdit[kind="search"][tone="light"] { color:#111; }
QFrame#search { border:1px solid #777; background:transparent; }
QTextEdit[kind="field"] { background:transparent; border:1px solid #555; color:$WHITE; padding:8px; }
QTextEdit[kind="field"]:focus { border-color:$RED; }
QTextEdit[kind="field"]:read-only { color:#9b9a96; border-color:#3a3a3a; }
QComboBox { background:transparent; border:1px solid #777; min-height:46px; padding:0 34px 0 14px; color:$WHITE; border-radius:0; }
QComboBox:hover, QComboBox:focus { border-color:$RED; }
QComboBox[tone="light"] { color:#111; }
QComboBox::drop-down { border:0; width:0; }
QComboBox::down-arrow { image:none; }
QComboBox QAbstractItemView { background:#141414; color:$WHITE; border:1px solid #444; selection-background-color:$RED; selection-color:white; outline:0; padding:0; }
QSpinBox[kind="score"] { background:#0d0d0d; border:1px solid #555; min-height:36px; min-width:72px; max-width:78px; color:white; padding:0px; }
QSpinBox[kind="score"]:focus { border-color:$RED; }
QCheckBox { spacing:10px; background:transparent; }
QCheckBox::indicator { width:14px; height:14px; border:1px solid #777; background:transparent; }
QCheckBox::indicator:checked { background:$RED; border-color:$RED; }
QCheckBox[tone="light"] { color:#111; }
QSlider::groove:horizontal { height:2px; background:#444; }
QSlider::sub-page:horizontal { background:$RED; }
QSlider::handle:horizontal { background:$RED; width:12px; height:12px; margin:-5px 0; border-radius:6px; }

/* панели */
QFrame#panel { background:$PANEL_BG; border:1px solid $PANEL_LINE; border-radius:8px; }
QFrame#panelTitle { background:transparent; border:0; border-bottom:1px solid #333; }
QFrame#statStrip { background:transparent; border:1px solid $PANEL_LINE; }
QFrame#statCell { background:transparent; border:0; border-right:1px solid $PANEL_LINE; }
QFrame#pageHead { background:transparent; border:0; border-bottom:1px solid $PANEL_LINE; }
QFrame#dataRow { background:transparent; border:0; border-bottom:1px solid #333; }
QFrame#dataRow[tone="light"] { border-bottom:1px solid #aaa; }
QFrame#formError { background:#260b0d; border:0; border-left:3px solid $RED; }
QFrame#resultPanel { background:$RESULT_BG; border:1px solid $RESULT_LINE; }
QFrame#dropdown { background:#0b0b0b; border:1px solid #444; border-top:3px solid $RED; }
QFrame#toast { background:#ecebe6; border:0; border-left:4px solid $RED; }
QFrame#toast QLabel { background:transparent; }

/* таблицы */
QTableWidget { background:transparent; border:0; gridline-color:transparent; color:#d1cfca; outline:0; }
QTableWidget::item { padding:0 10px; border-bottom:1px solid #292929; }
QTableWidget::item:selected { background:#1e1e1e; color:white; }
QHeaderView { background:transparent; }
QHeaderView::section { background:transparent; color:$MUTED; border:0; border-bottom:1px solid #333; padding:0 10px; }
QTableCornerButton::section { background:transparent; border:0; }
''')


def stylesheet():
    return _QSS.substitute(BLACK=BLACK, WHITE=WHITE, RED=RED, PANEL_BG=PANEL_BG, PANEL_LINE=PANEL_LINE,
                           MUTED=MUTED, RESULT_BG=RESULT_BG, RESULT_LINE=RESULT_LINE)


def repolish(widget):
    widget.style().unpolish(widget)
    widget.style().polish(widget)


# --- базовые контейнеры -------------------------------------------------------------
def box(name='', bg=None, border=None):
    """QFrame с именем (для QSS) и необязательным фоном/рамкой."""
    f = QFrame()
    if name:
        f.setObjectName(name)
    style = ''
    if bg:
        style += f'background:{bg};'
    if border:
        style += border
    if style:
        f.setStyleSheet((f'QFrame#{name}' if name else 'QFrame') + '{' + style + '}')
    return f


def vbox(parent=None, margins=(0, 0, 0, 0), spacing=0):
    lay = QVBoxLayout(parent) if parent is not None else QVBoxLayout()
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return lay


def hbox(parent=None, margins=(0, 0, 0, 0), spacing=0):
    lay = QHBoxLayout(parent) if parent is not None else QHBoxLayout()
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return lay


def flags(*items):
    """Склеивает флаги выравнивания в int для QPainter.drawText (работает во всех версиях PySide6)."""
    value = 0
    for item in items:
        value |= int(getattr(item, 'value', item))
    return value


class NoWheelMixin:
    """Колёсико прокручивает страницу, а не меняет значение поля, пока оно не в фокусе."""

    def wheelEvent(self, event):
        if self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class DisplayText(QWidget):
    """Крупный заголовок с отрицательным трекингом и плотным межстрочным интервалом
    (как .page-head h1, .hero h1 в Figma). Размер шрифта зависит от ширины окна
    (clamp(lo, vw, hi)); если строка не помещается, шрифт уменьшается, а не обрезается."""

    def __init__(self, text, vw_percent=None, lo=40, hi=200, px=None, weight=900, tracking=-0.07, lh=0.85,
                 color=WHITE, accent=None, upper=False, mono=False, align=Qt.AlignmentFlag.AlignLeft):
        super().__init__()
        text = tr(text)
        self.lines = (text.upper() if upper else text).split('\n')
        self.vwp, self.lo, self.hi, self.fixed_px = vw_percent, lo, hi, px
        self.weight, self.tracking, self.lh, self.color = weight, tracking, lh, QColor(color)
        self.accent, self.mono, self.align = accent, mono, align
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        VIEW.changed.connect(self._reflow)
        self._reflow()

    def set_text(self, text):
        self.lines = tr(text).split('\n')
        self._reflow()
        self.update()

    def _nominal_px(self):
        return self.fixed_px if self.fixed_px else vw(self.vwp, self.lo, self.hi)

    def _font(self, px):
        return make_font(px, self.weight, self.mono, self.tracking)

    def _fit_px(self):
        px = self._nominal_px()
        avail = self.width()
        if avail > 20:
            fm = QFontMetricsF(self._font(px))
            widest = max(fm.horizontalAdvance(line) for line in self.lines)
            if widest > avail:
                px = max(8, px * avail / widest * 0.985)
        return px

    def _height_for(self, px):
        return int(px * 0.76 + (len(self.lines) - 1) * px * self.lh + px * 0.26) + 2

    def _reflow(self):
        self.setFixedHeight(self._height_for(self._fit_px()))
        self.updateGeometry()
        self.update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setFixedHeight(self._height_for(self._fit_px()))

    def minimumSizeHint(self):
        return QSize(0, self._height_for(self._nominal_px()))

    def sizeHint(self):
        px = self._nominal_px()
        fm = QFontMetricsF(self._font(px))
        return QSize(int(max(fm.horizontalAdvance(line) for line in self.lines)), self._height_for(px))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        px = self._fit_px()
        font = self._font(px)
        p.setFont(font)
        fm = QFontMetricsF(font)
        y = px * 0.76
        for i, line in enumerate(self.lines):
            main, tail = line, ''
            if self.accent and i == len(self.lines) - 1 and line.endswith(self.accent):
                main, tail = line[:-len(self.accent)], self.accent
            width = fm.horizontalAdvance(line)
            if self.align == Qt.AlignmentFlag.AlignHCenter:
                x = (self.width() - width) / 2
            elif self.align == Qt.AlignmentFlag.AlignRight:
                x = self.width() - width
            else:
                x = 0
            p.setPen(self.color)
            p.drawText(QPointF(x, y + i * px * self.lh), main)
            if tail:
                p.setPen(QColor(RED))
                p.drawText(QPointF(x + fm.horizontalAdvance(main), y + i * px * self.lh), tail)


class Wordmark(QPushButton):
    """● MILITANTUM — логотип (кликабельный)."""

    def __init__(self, color=WHITE, size=18):
        super().__init__()
        self.color, self.size = QColor(color), size
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setStyleSheet('border:0;background:transparent;')
        self.setFont(make_font(size, 900, tracking=-0.06))
        self.setFixedSize(int(size * 8.6), int(size * 1.6))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        p.setFont(make_font(self.size * 0.72, 400))
        p.setPen(QColor(RED))
        p.drawText(QPointF(0, self.height() / 2 + self.size * 0.26), '●')
        p.setFont(make_font(self.size, 900, tracking=-0.06))
        p.setPen(self.color)
        p.drawText(QPointF(self.size * 1.15, self.height() / 2 + self.size * 0.36), 'MILITANTUM')


# --- кнопки и поля ---------------------------------------------------------------------
class AppButton(QPushButton):
    """Кнопка Figma (.button): DM Mono 10px, верхний регистр, без скруглений."""

    def __init__(self, text, variant='primary', icon_name=None, tone='dark', trailing=True):
        super().__init__(tr(text).upper())
        self.setProperty('variant', variant)
        self.setProperty('tone', tone)
        self.setFont(make_font(14, 600, tracking=0.005))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if variant != 'text':
            self.setMinimumHeight(46)
        if icon_name:
            color = '#111111' if tone == 'light' and variant == 'outline' else WHITE
            self.setIcon(icon(icon_name, color, 16))
            self.setIconSize(QSize(16, 16))
            if trailing:
                self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        if variant == 'text':
            self.setFont(make_font(14, 500, underline=True))


def text_button(text, tone='dark'):
    return AppButton(text, 'text', tone=tone)


def icon_button(name, tooltip='', variant='icon', color=WHITE):
    b = QPushButton()
    b.setProperty('variant', variant)
    b.setIcon(icon(name, color, 18))
    b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setToolTip(tr(tooltip))
    return b


class Select(NoWheelMixin, QComboBox):
    """Выпадающий список в стиле макета (uppercase, стрелка рисуется вручную)."""

    def __init__(self, items=(), tone='dark', minimum_width=150):
        super().__init__()
        self.setProperty('tone', tone)
        self.tone = tone
        self.setFont(make_font(14, 500))
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(8)
        self.addItems(list(items))
        self.setMinimumWidth(minimum_width)
        self.currentIndexChanged.connect(self._selection_hint)
        self._selection_hint()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def addItems(self, items):
        for item in items:
            super().addItem(tr(item), item)

    def _selection_hint(self, *_args):
        self.setToolTip(QComboBox.currentText(self))

    def showPopup(self):
        # Show complete translated choices without making the entire toolbar wider.
        fm = QFontMetricsF(self.font())
        wanted = max([self.width()] + [int(fm.horizontalAdvance(self.itemText(i))) + 44
                                        for i in range(self.count())])
        screen = self.screen()
        maximum = screen.availableGeometry().width() - 32 if screen else wanted
        self.view().setMinimumWidth(min(wanted, maximum))
        super().showPopup()

    def currentText(self):
        value = self.currentData()
        return str(value) if value is not None else super().currentText()

    def findText(self, text, flags=Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchCaseSensitive):
        return self.findData(text, Qt.ItemDataRole.UserRole, flags)

    def setCurrentText(self, text):
        index = self.findText(text)
        if index >= 0:
            self.setCurrentIndex(index)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor('#111111' if self.tone == 'light' else WHITE), 1.4))
        x, y = self.width() - 22, self.height() / 2 - 2
        p.drawLine(QPointF(x, y), QPointF(x + 4, y + 4))
        p.drawLine(QPointF(x + 4, y + 4), QPointF(x + 8, y))


class ScoreSpin(NoWheelMixin, QSpinBox):
    """Поле оценки 1..10."""

    def __init__(self, value=5):
        super().__init__()
        self.setProperty('kind', 'score')
        self.setRange(1, 10)
        self.setValue(value)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.setFont(make_font(15, 600, mono=True))
        self.setFixedSize(76, 42)
        self.lineEdit().setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lineEdit().setStyleSheet("QLineEdit { color:#f4f3ef; background:#0d0d0d; border:0; padding:0px; }")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


class FormField(QWidget):
    """Поле формы: подпись DM Mono 9px + строка ввода с нижней границей."""

    def __init__(self, caption, password=False, placeholder='', text='', tone='dark', maxlen=254,
                 readonly=False, bottom=20):
        super().__init__()
        lay = vbox(self, (0, 0, 0, bottom), 4)
        self.caption = label(caption, 9, 500, '#111111' if tone == 'light' else WHITE, mono=True, upper=True)
        self.edit = QLineEdit()
        self.edit.setProperty('kind', 'underline')
        self.edit.setProperty('tone', tone)
        self.edit.setFont(make_font(15))
        self.edit.setPlaceholderText(tr(placeholder))
        self.edit.setMaxLength(maxlen)
        self.edit.setText(text)
        self.edit.setReadOnly(readonly)
        if password:
            self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        lay.addWidget(self.caption)
        if password:
            row = hbox(spacing=8)
            row.addWidget(self.edit, 1)
            self.reveal = AppButton('Show', 'outline', tone=tone)
            self.reveal.setAccessibleName('Show or hide password')
            self.reveal.clicked.connect(self.toggle_password)
            row.addWidget(self.reveal)
            lay.addLayout(row)
        else:
            lay.addWidget(self.edit)

    def toggle_password(self):
        hidden = self.edit.echoMode() == QLineEdit.EchoMode.Password
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if hidden else QLineEdit.EchoMode.Password)
        self.reveal.setText(tr('HIDE' if hidden else 'SHOW'))

    def text(self):
        return self.edit.text()

    def setText(self, value):
        self.edit.setText(value)

    def clear(self):
        self.edit.clear()
        if hasattr(self, 'reveal'):
            self.edit.setEchoMode(QLineEdit.EchoMode.Password)
            self.reveal.setText(tr('SHOW'))


class SearchBox(QFrame):
    """Поле поиска с иконкой (.search)."""

    def __init__(self, placeholder, tone='dark'):
        super().__init__()
        self.setObjectName('search')
        self.setMinimumHeight(46)
        lay = hbox(self, (14, 0, 14, 0), 12)
        ic = QLabel()
        ic.setPixmap(make_pixmap('search', '#111111' if tone == 'light' else WHITE, 18))
        self.edit = QLineEdit()
        self.edit.setProperty('kind', 'search')
        self.edit.setProperty('tone', tone)
        self.edit.setFont(make_font(14, 400))
        self.edit.setPlaceholderText(tr(placeholder))
        lay.addWidget(ic)
        lay.addWidget(self.edit, 1)

    def text(self):
        return self.edit.text()

    def clear(self):
        self.edit.clear()


class ErrorBanner(QFrame):
    """Строка ошибки формы: красная полоса слева, ERROR / текст."""

    def __init__(self):
        super().__init__()
        self.setObjectName('formError')
        lay = hbox(self, (14, 12, 14, 12))
        self.text = label('', 9, 400, '#e9868c', mono=True, upper=True, wrap=True)
        lay.addWidget(self.text)
        self.hide()

    def show_error(self, message):
        self.text.setText(tr('ERROR / ') + tr(message).upper())
        self.show()

    def clear(self):
        self.hide()


def line_separator(color='#333333', height=1):
    f = QFrame()
    f.setFixedHeight(height)
    f.setStyleSheet(f'background:{color};border:0;')
    return f


# --- панели, статистика, пустые состояния ------------------------------------------------------------------
class Panel(QFrame):
    """Тёмная панель .panel: фон #161616, рамка #383838, отступ 28px."""

    def __init__(self, padding=28):
        super().__init__()
        self.setObjectName('panel')
        self.lay = vbox(self, (padding, padding, padding, padding), 0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.lay.setAlignment(Qt.AlignmentFlag.AlignTop)

    def add(self, widget, *args, **kw):
        self.lay.addWidget(widget, *args, **kw)


def panel_title(num, title, description):
    f = QFrame()
    f.setObjectName('panelTitle')
    lay = hbox(f, (0, 0, 0, 16), 12)
    n = label(num, 10, 400, RED, mono=True)
    n.setAlignment(Qt.AlignmentFlag.AlignTop)
    col = vbox(spacing=6)
    col.addWidget(label(title, 18, 700, upper=True, wrap=True))
    desc = label(description, 14, 400, MUTED, wrap=True)
    col.addWidget(desc)
    lay.addWidget(n, 0, Qt.AlignmentFlag.AlignTop)
    lay.addLayout(col, 1)
    wrapper = QWidget()
    wl = vbox(wrapper, (0, 0, 0, 16))
    wrapper.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
    wl.addWidget(f)
    wrapper.desc = desc          # чтобы страница могла менять подпись (например, сумму весов)
    return wrapper


def data_row(caption, value, tone='dark'):
    f = QFrame()
    f.setObjectName('dataRow')
    f.setProperty('tone', tone)
    lay = hbox(f, (0, 14, 0, 14), 20)
    lay.addWidget(label(caption, 12, 500, '#555555' if tone == 'light' else MUTED, wrap=True), 1)
    v = label(value, 14, 600, '#111111' if tone == 'light' else WHITE, wrap=True,
              align=Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    lay.addWidget(v, 2)
    return f


class StatStrip(QFrame):
    """Полоса карточек статистики (.stat-strip)."""

    def __init__(self, items, value_color=WHITE, label_color=MUTED):
        super().__init__()
        self.setObjectName('statStrip')
        self.lay = hbox(self)
        self.cells = []
        for value, caption in items:
            cell = QFrame()
            cell.setObjectName('statCell')
            cl = vbox(cell, (25, 25, 25, 25), 7)
            v = label(value, 30 if len(str(value)) < 15 else 22, 700, value_color, tracking=-0.035, wrap=True)
            c = label(caption, 9, 400, label_color, mono=True, upper=True, wrap=True)
            cl.addWidget(v)
            cl.addWidget(c)
            self.lay.addWidget(cell, 1)
            self.cells.append((v, c))
        cell.setStyleSheet('QFrame#statCell{border:0;}')   # у последней карточки нет правой границы

    def set_values(self, items):
        for (v, c), (value, caption) in zip(self.cells, items):
            v.setText(value)
            v.setFont(make_font(30 if len(str(value)) < 15 else 22, 700, tracking=-0.035))
            c.setText(tr(caption).upper())


class EmptyState(QFrame):
    """Пустое состояние: большой «Ø», заголовок, пояснение и кнопка."""

    def __init__(self, title, text, button=None, callback=None, tone='dark'):
        super().__init__()
        lay = vbox(self, (20, 60, 20, 60), 14)
        lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        center = Qt.AlignmentFlag.AlignHCenter
        lay.addWidget(label('Ø', 80, 400, '#cfcfcf' if tone == 'light' else '#333333', mono=True), 0, center)
        lay.addWidget(label(title, 26, 800, '#111111' if tone == 'light' else WHITE, upper=True), 0, center)
        lay.addWidget(label(text, 10, 400, MUTED, mono=True, wrap=True, align=Qt.AlignmentFlag.AlignHCenter), 0, center)
        if button and callback:
            b = AppButton(button, 'outline', tone=tone)
            b.clicked.connect(callback)
            lay.addWidget(b, 0, center)


class ScoreBar(QWidget):
    """Строка «название — полоса — значение» (.score-bars)."""

    def __init__(self, caption, value, vmax=10.0):
        super().__init__()
        self.caption, self.value, self.vmax = caption, value, vmax
        self.setFixedHeight(50)
        self.setMinimumWidth(250)
        self.setToolTip(f'{caption}: {value:.2f} / {vmax:g}')

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        name_w = min(310, w * 0.53)
        p.setFont(make_font(14, 500))
        p.setPen(QColor('#dedbd7'))
        p.drawText(QRectF(0, 0, name_w - 8, h), flags(Qt.AlignmentFlag.AlignLeft, Qt.AlignmentFlag.AlignVCenter, Qt.TextFlag.TextWordWrap), tr(self.caption))
        bar_x, bar_w = name_w + 5, max(1, w - name_w - 60)
        p.fillRect(QRectF(bar_x, h / 2 - 4, bar_w, 8), QColor('#3c2426'))
        p.fillRect(QRectF(bar_x, h / 2 - 4, bar_w * max(0, min(1, self.value / self.vmax)), 8), QColor('#dda455' if self.value < 7 else RED))
        p.setPen(QColor(WHITE))
        p.drawText(QRectF(w - 52, 0, 52, h), flags(Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignVCenter), f'{self.value:.2f}')


class BarChart(QWidget):
    """Столбчатая диаграмма. series = [(название, цвет, [значения])]; значения 0..vmax.
    track=True рисует бордовую «шкалу до максимума» за красным столбцом, как в макете."""

    def __init__(self, height=270):
        super().__init__()
        self.categories, self.series, self.vmax, self.track = [], [], 10.0, False
        self.setMinimumHeight(height)
        self.setMinimumWidth(240)
        self.setMouseTracking(True)
        self._hits = []

    def mouseMoveEvent(self, event):
        for rect, text in self._hits:
            if rect.contains(event.position()):
                QToolTip.showText(event.globalPosition().toPoint(), text, self)
                return
        QToolTip.hideText()

    def set_data(self, categories, series, vmax=10.0, track=False):
        self.categories, self.series, self.vmax, self.track = categories, series, vmax, track
        self._hits = []
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        w, h = self.width(), self.height()
        if not self.categories:
            p.setFont(make_font(10, 400, mono=True))
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(0, 0, w, h), flags(Qt.AlignmentFlag.AlignCenter), tr('NO DATA YET'))
            return
        left, top, bottom = 42, 34, 64
        self._hits = []
        plot_w, plot_h = w - left - 4, h - top - bottom
        base_y = top + plot_h
        small = make_font(13, 500)
        p.setFont(small)
        for tick in (0, self.vmax / 2, self.vmax):                  # шкала слева: 0, 5, 10
            y = base_y - plot_h * tick / self.vmax
            p.setPen(QColor('#333333'))
            if tick:
                p.drawLine(QPointF(left, y), QPointF(w, y))
            p.setPen(QColor('#a6a29e'))
            p.drawText(QRectF(0, y - 10, left - 6, 20), flags(Qt.AlignmentFlag.AlignRight, Qt.AlignmentFlag.AlignVCenter), f'{tick:g}')
        p.setPen(QPen(QColor('#444444'), 1))
        p.drawLine(QPointF(left, base_y), QPointF(w, base_y))
        n, m = len(self.categories), max(1, len(self.series))
        slot = plot_w / n
        group_w = min(slot * 0.68, 64 * m)
        bar_w = group_w / m
        for i, cat in enumerate(self.categories):
            gx = left + slot * i + (slot - group_w) / 2
            for j, (_name, color, values) in enumerate(self.series):
                v = max(0.0, min(self.vmax, values[i]))
                x = gx + bar_w * j
                if self.track and m == 1:
                    p.fillRect(QRectF(x, top, bar_w, plot_h), QColor('#532124'))
                bh = plot_h * v / self.vmax
                rect = QRectF(x, base_y - bh, max(1, bar_w - (2 if m > 1 else 0)), max(1, bh))
                p.fillRect(rect, QColor(color))
                self._hits.append((rect, f'{cat} · {_name}: {values[i]:.2f} / {self.vmax:g}'))
                p.setPen(QColor(WHITE))
                p.setFont(small)
                p.drawText(QRectF(x - 6, base_y - bh - 20, bar_w + 12, 20), flags(Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignVCenter), f'{values[i]:.1f}')
            p.setPen(QColor('#b8b5b1'))
            p.drawText(QRectF(left + slot * i, base_y + 6, slot, bottom - 6),
                       flags(Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignTop, Qt.TextFlag.TextWordWrap), cat)


class RadarChart(QWidget):
    """Five-criterion comparison, fixed scale 0–10, actual expert averages."""
    def __init__(self):
        super().__init__()
        self.rows = []
        self.setMinimumHeight(365)
        self.setMinimumWidth(280)

    def set_data(self, rows):
        self.rows = list(rows)
        self.setToolTip('\n'.join(f'{n}: winner {a:.2f}, average {b:.2f}' for n,a,b in self.rows))
        self.update()

    def paintEvent(self, event):
        if len(self.rows) < 3:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        cx, cy = w/2, h/2
        r = max(52, min(w*0.235, h*0.29))
        angles = [-math.pi/2 + i*math.tau/len(self.rows) for i in range(len(self.rows))]
        def point(i, value):
            a = angles[i]
            return QPointF(cx+r*value*math.cos(a)/10, cy+r*value*math.sin(a)/10)
        for tick in (2,4,6,8,10):
            p.setPen(QPen(QColor('#454040'),1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolygon(QPolygonF([point(i,tick) for i in range(len(self.rows))]))
        for i, (name, _, _) in enumerate(self.rows):
            p.setPen(QPen(QColor('#454040'),1))
            p.drawLine(QPointF(cx,cy),point(i,10))
            a=angles[i]
            x=cx+(r+43)*math.cos(a); y=cy+(r+43)*math.sin(a)
            p.setFont(make_font(13,500))
            p.setPen(QColor('#d4d1ce'))
            label_w = min(150, w * 0.43)
            rect=QRectF(max(0,min(w-label_w,x-label_w/2)), max(0,min(h-52,y-26)),label_w,52)
            p.drawText(rect, flags(Qt.AlignmentFlag.AlignCenter,Qt.TextFlag.TextWordWrap), tr(name))
        for index, color in ((2,'#aaaaaa'),(1,RED)):
            fill=QColor(color); fill.setAlpha(35)
            p.setBrush(QBrush(fill));p.setPen(QPen(QColor(color),2))
            p.drawPolygon(QPolygonF([point(i,row[index]) for i,row in enumerate(self.rows)]))


DONUT_COLORS = ['#e11919', '#6d242a', '#999999', '#4b4b4b', '#c25a5a', '#2f2f2f']


class DonutChart(QWidget):
    """Кольцевая диаграмма (.donut) с подписью в центре."""

    def __init__(self, size=145):
        super().__init__()
        self.slices, self.center, self.sub = [], '', ''
        self.setFixedSize(size, size)

    def set_data(self, slices, center, sub):
        self.slices, self.center, self.sub = slices, center, sub
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = 25
        rect = QRectF(thickness / 2, thickness / 2, self.width() - thickness, self.height() - thickness)
        total = sum(v for _, v in self.slices)
        pen = QPen(QColor('#2b2b2b'), thickness)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        if total <= 0:
            p.drawArc(rect, 0, 360 * 16)
        else:
            start = 90 * 16
            for i, (_name, value) in enumerate(self.slices):
                span = int(round(360 * 16 * value / total))
                pen.setColor(QColor(DONUT_COLORS[i % len(DONUT_COLORS)]))
                p.setPen(pen)
                p.drawArc(rect, start, -span)
                start -= span
        p.setPen(QColor(WHITE))
        p.setFont(make_font(26, 700))
        p.drawText(QRectF(0, self.height() / 2 - 22, self.width(), 28), flags(Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignVCenter), self.center)
        p.setPen(QColor(MUTED))
        p.setFont(make_font(12, 500))
        p.drawText(QRectF(0, self.height() / 2 + 8, self.width(), 20), flags(Qt.AlignmentFlag.AlignHCenter, Qt.AlignmentFlag.AlignVCenter), tr(self.sub).upper())


# --- изображения ---------------------------------------------------------------------------------------------
_pixmaps = {}


def pixmap(name, gray=False):
    key = (name, gray)
    if key not in _pixmaps:
        pm = QPixmap(str(ASSETS / name))
        if gray and not pm.isNull():
            pm = QPixmap.fromImage(pm.toImage().convertToFormat(QImage.Format.Format_Grayscale8))
        _pixmaps[key] = pm
    return _pixmaps[key]


class CoverImage(QWidget):
    """Аналог CSS object-fit: cover — картинка заполняет область без искажений, лишнее обрезается.
    anchor — какая часть картинки остаётся в кадре (0..1), shade — полупрозрачное затемнение."""

    def __init__(self, name, anchor=(0.5, 0.5), gray=False, shade=None, size=None, zoom=1.0, contain=False):
        super().__init__()
        self.pm = pixmap(name, gray)
        self.ax, self.ay = anchor
        self.shade = QColor(shade) if shade else None
        self.zoom = zoom
        self.contain = contain
        if size:
            self.setFixedSize(*size)
            self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        else:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self.setMinimumSize(1, 1)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor('#111111'))
        if not self.pm.isNull() and w > 0 and h > 0:
            pw, ph = self.pm.width(), self.pm.height()
            if self.contain:
                scale = min(w / pw, h / ph)
                dw, dh = pw*scale, ph*scale
                p.drawPixmap(QRectF((w-dw)/2, (h-dh)/2, dw, dh), self.pm, QRectF(0,0,pw,ph))
            else:
                scale = max(w / pw, h / ph) * self.zoom
                sw, sh = w / scale, h / scale
                p.drawPixmap(QRectF(0, 0, w, h), self.pm, QRectF((pw - sw) * self.ax, (ph - sh) * self.ay, sw, sh))
        if self.shade:
            p.fillRect(self.rect(), self.shade)


def thumb(name, size):
    return CoverImage(name, size=(size, size))


# --- прокручиваемые страницы ---------------------------------------------------------------------------------
def scroll_wrap(widget, background=BLACK):
    """Оборачивает страницу в вертикально прокручиваемую область."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    area.setStyleSheet(f'QScrollArea{{background:{background};border:0;}}')
    widget.setObjectName('pageRoot')
    widget.setStyleSheet(f'QWidget#pageRoot{{background:{background};}}')
    area.setWidget(widget)
    area.page = widget
    return area


class DashPage(QWidget):
    """Основа страниц рабочей области: контент по центру, максимум 1500px, поля clamp(28, 4vw, 65)."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        outer = hbox(self)
        self.inner = QWidget()
        self.inner.setMaximumWidth(1600)
        self.inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.col = vbox(self.inner, (0, 45, 0, 100), 0)
        outer.addStretch(1)
        outer.addWidget(self.inner, 1000)
        outer.addStretch(1)
        self.col.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._pad()
        VIEW.changed.connect(self._pad)

    def _pad(self):
        pad = int(vw(2.3, 24, 44))
        self.col.setContentsMargins(pad, 36, pad, 64)

    def add(self, widget, *args, **kw):
        self.col.addWidget(widget, *args, **kw)

    def gap(self, px=24):
        self.col.addSpacing(px)

    def refresh(self):
        """Вызывается при каждом открытии страницы — перечитывает данные из SQLite."""


def page_head(eyebrow_text, title, description, action=None):
    f = QFrame()
    f.setObjectName('pageHead')
    lay = hbox(f, (0, 0, 0, 28), 24)
    left = vbox(spacing=0)
    left.addWidget(eyebrow(eyebrow_text))
    left.addSpacing(18)
    left.addWidget(DisplayText(title, 4.8, 36, 64, tracking=-0.025, lh=1.05, upper=True))
    left.addSpacing(14)
    left.addWidget(label(description, 14, 400, MUTED, wrap=True))
    lay.addLayout(left, 1)
    if action is not None:
        lay.addWidget(action, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
    wrapper = QWidget()
    wl = vbox(wrapper, (0, 0, 0, 30))
    wl.addWidget(f)
    return wrapper


# --- таблицы -------------------------------------------------------------------------------------------------------
def style_table(table: QTableWidget, row_height=56):
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setShowGrid(False)
    table.setFrameShape(QFrame.Shape.NoFrame)
    table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    table.verticalHeader().setVisible(False)
    table.verticalHeader().setDefaultSectionSize(max(56, row_height + 8))
    table.horizontalHeader().setFixedHeight(58)
    table.horizontalHeader().setHighlightSections(False)
    table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    table.horizontalHeader().setFont(make_font(13, 600))
    table.setFont(make_font(15, 400))
    table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    table.setWordWrap(True)
    table.setTextElideMode(Qt.TextElideMode.ElideRight)
    table.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)


def fit_table_height(table: QTableWidget, minimum_rows=0):
    """Таблица занимает ровно столько высоты, сколько нужно строкам: прокручивается вся страница."""
    rows = max(table.rowCount(), minimum_rows)
    total = table.horizontalHeader().height() + 2 + sum(
        table.rowHeight(i) if i < table.rowCount() else table.verticalHeader().defaultSectionSize()
        for i in range(rows))
    table.setFixedHeight(total + 14)   # запас под горизонтальную полосу прокрутки


def header_labels(table, labels, stretch=None):
    table.setColumnCount(len(labels))
    table.setHorizontalHeaderLabels([tr(l).upper() for l in labels])
    hh = table.horizontalHeader()
    hh.setMinimumSectionSize(64)
    for i in range(len(labels)):
        hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if (stretch is None or i in stretch)
                                else QHeaderView.ResizeMode.ResizeToContents)


def cell_widget(table, row, col, widget):
    """Вставка виджета в ячейку (обложка + название, кнопки действий)."""
    holder = QWidget()
    holder.setStyleSheet('background:transparent;')
    lay = hbox(holder, (12, 0, 12, 0), 12)
    lay.addWidget(widget)
    lay.addStretch(1)
    table.setCellWidget(row, col, holder)
    return holder


def table_item(text, color=None, align=None, bold=False):
    from PySide6.QtWidgets import QTableWidgetItem
    item = QTableWidgetItem(tr(str(text)))
    item.setToolTip(str(text))
    if color:
        item.setForeground(QColor(color))
    if align is not None:
        item.setTextAlignment(align)
    if bold:
        f = make_font(15, 700)
        item.setFont(f)
    return item


# --- модальные окна и уведомления -----------------------------------------------------------------------------
class Modal(QDialog):
    """Модальное окно Figma: тёмная карточка с рамкой #555 и жёсткой бордовой тенью 12px."""
    SHADOW = 12

    def __init__(self, parent, title, width=590, eyebrow_text='MILITANTUM / DIALOG'):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        self.setMinimumWidth(width)
        s = self.SHADOW
        root = vbox(self, (28, 28, 28 + s, 28 + s), 0)
        head = hbox(spacing=16)
        titles = vbox(spacing=8)
        titles.addWidget(eyebrow(eyebrow_text))
        titles.addWidget(label(title, 30, 800, upper=True, tracking=-0.05, wrap=True))
        close = icon_button('close', 'Close')
        close.clicked.connect(self.reject)
        head.addLayout(titles, 1)
        head.addWidget(close, 0, Qt.AlignmentFlag.AlignTop)
        root.addLayout(head)
        root.addSpacing(20)
        root.addWidget(line_separator())
        root.addSpacing(24)
        self.body = vbox(spacing=0)
        root.addLayout(self.body)
        self.actions = hbox(spacing=12)

    def add_actions(self, *buttons):
        self.actions.addStretch(1)
        for b in buttons:
            self.actions.addWidget(b)
        self.body.addSpacing(26)
        self.body.addLayout(self.actions)

    def paintEvent(self, event):
        p = QPainter(self)
        s = self.SHADOW
        p.fillRect(QRectF(s, s, self.width() - s, self.height() - s), QColor('#4d090e'))
        main = QRectF(0, 0, self.width() - s, self.height() - s)
        p.fillRect(main, QColor('#141414'))
        p.setPen(QPen(QColor('#555555'), 1))
        p.drawRect(main.adjusted(0.5, 0.5, -0.5, -0.5))

    def exec(self):
        top = self.parentWidget().window() if self.parentWidget() else None
        overlay = None
        if top is not None:
            overlay = QWidget(top)
            overlay.setStyleSheet('background:rgba(0,0,0,205);')
            overlay.setGeometry(top.rect())
            overlay.show()
            overlay.raise_()
        self.adjustSize()
        if top is not None:
            center = top.mapToGlobal(top.rect().center())
            self.move(center - QPoint(self.width() // 2, self.height() // 2))
        try:
            return super().exec()
        finally:
            if overlay is not None:
                overlay.deleteLater()


def message_box(parent, title, text, button='Close'):
    m = Modal(parent, title, 520)
    m.body.addWidget(label(text, 13, 400, '#aaaaaa', mono=True, wrap=True))
    ok = AppButton(button)
    ok.clicked.connect(m.accept)
    m.add_actions(ok)
    m.exec()


def confirm_box(parent, title, text, ok_text='Confirm', cancel_text='Cancel', danger=False):
    m = Modal(parent, title, 520)
    m.body.addWidget(label(text, 13, 400, '#aaaaaa', mono=True, wrap=True))
    cancel = AppButton(cancel_text, 'ghost')
    ok = AppButton(ok_text, 'danger' if danger else 'primary')
    cancel.clicked.connect(m.reject)
    ok.clicked.connect(m.accept)
    m.add_actions(cancel, ok)
    return m.exec() == QDialog.DialogCode.Accepted


class Toast(QFrame):
    """Уведомление в правом нижнем углу (.toast)."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName('toast')
        self.setMinimumWidth(330)
        lay = hbox(self, (18, 16, 18, 16), 14)
        self.icon = QLabel()
        self.title = label('', 11, 700, '#111111', upper=True)
        self.text = label('', 9, 400, '#555555', mono=True, wrap=True)
        col = vbox(spacing=4)
        col.addWidget(self.title)
        col.addWidget(self.text)
        close = icon_button('close', 'Dismiss', 'rowicon', '#111111')
        close.clicked.connect(self.hide)
        lay.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(col, 1)
        lay.addWidget(close)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text, kind='success'):
        self.title.setText(tr('ACTION COMPLETED' if kind == 'success' else 'ACTION FAILED'))
        self.icon.setPixmap(make_pixmap('check' if kind == 'success' else 'close', RED, 18, 2.2))
        self.text.setText(tr(text).upper())
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.timer.start(2800 if kind == 'success' else 5000)

    def reposition(self):
        parent = self.parentWidget()
        if parent:
            self.adjustSize()
            self.move(parent.width() - self.width() - 25, parent.height() - self.height() - 25)
