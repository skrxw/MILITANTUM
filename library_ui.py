"""Каталог треков: страница Archive (публичный просмотр) и Track management (добавление,
редактирование, удаление). Данные берутся из SQLite через library_db."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHeaderView, QLabel, QTableWidget, QWidget

import library_db
from i18n import tr
from design import (BLACK, RED, VIEW, AppButton, CoverImage, DashPage, DisplayText, EmptyState, ErrorBanner,
                    FormField, Modal, Panel, SearchBox, Select, StatStrip, box, cell_widget, confirm_box,
                    data_row, eyebrow, fit_table_height, header_labels, hbox, icon_button, label, line_separator,
                    make_font, mono_label, style_table, table_item, vbox)
from public_ui import Footer, years_text
from shell_ui import ElideLabel, clear_layout

STATUS_FILTER = ['All releases', 'Published', 'Draft']
SORTS = ['Newest first', 'Oldest first', 'A — Z', 'Z — A']
COVER_NAMES = {'militantum': 'Militantum', 'flowers': 'Flowers', 'hotel': 'Hotel', 'discount': 'Discount'}


def cover_file(row):
    return f'cover_{library_db.cover_of(row)}.jpg'


def two_columns(left, right):
    row = QWidget()
    lay = hbox(row, spacing=24)
    lay.addWidget(left, 1)
    lay.addWidget(right, 1)
    return row


class TrackDetails(Modal):
    """Карточка трека (кнопка в Archive)."""

    def __init__(self, parent, row):
        super().__init__(parent, row['title'], 600, 'MILITANTUM / TRACK')
        self.body.addWidget(data_row('Album', row['album'] or '—'))
        self.body.addWidget(data_row('Release date', row['released']))
        self.body.addWidget(data_row('Duration', row['duration'] or '—'))
        self.body.addWidget(data_row('Producers', row['producers']))
        self.body.addWidget(data_row('Writers', row['writers']))
        self.body.addWidget(data_row('Status', row['status']))
        close = AppButton('Close', 'ghost')
        close.clicked.connect(self.accept)
        self.add_actions(close)


# --- Archive --------------------------------------------------------------------------------------------------
class ArchiveRow(QFrame):
    def __init__(self, ctx, index, row, last):
        super().__init__()
        self.setObjectName('archiveRow')
        border = 'border-bottom:1px solid #999;' if last else 'border-bottom:0;'
        self.setStyleSheet(f'QFrame#archiveRow{{background:transparent;border:0;border-top:1px solid #999;{border}}}')
        lay = hbox(self, (0, 16, 0, 16), 24)
        lay.addWidget(label(f'{index:02d}', 11, 400, '#111111', mono=True), 0)
        cover = CoverImage(cover_file(row), size=(105, 105))
        lay.addWidget(cover)
        title = vbox(spacing=8)
        album = (row['album'] or 'Single').upper() + ('  ·  DRAFT' if row['status'] == 'Draft' else '')
        title.addWidget(label(album, 9, 400, '#777777', mono=True))
        title.addWidget(label(row['title'], 25, 700, '#111111', tracking=-0.05, upper=True, wrap=True))
        lay.addLayout(title, 1)
        date = label(row['released'], 10, 400, '#111111', mono=True, upper=True)
        date.setMinimumWidth(130)
        lay.addWidget(date)
        dur = label(row['duration'] or '—', 10, 400, '#111111', mono=True)
        dur.setMinimumWidth(60)
        lay.addWidget(dur)
        more = AppButton('', 'text', 'arrow')
        more.setToolTip('Track details')
        more.setStyleSheet('QPushButton{border:1px solid #555;border-radius:24px;background:transparent;'
                           'min-width:48px;max-width:48px;min-height:48px;max-height:48px;}'
                           'QPushButton:hover{border-color:#e11919;}')
        from design import icon
        more.setIcon(icon('arrow', '#111111', 18))
        more.clicked.connect(lambda: TrackDetails(ctx.window, row).exec())
        lay.addWidget(more)


class ArchivePage(QWidget):
    """Archive: светлая страница со списком релизов, поиском, фильтрами и сортировкой."""

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        root = vbox(self)
        head = box('archiveHead', '#e9e8e4', 'border:0;border-bottom:1px solid #999;')
        hl = vbox(head, (int(VIEW.w * 0.034), 80, int(VIEW.w * 0.034), 70))
        self.head_layout = hl
        self.eyebrow = eyebrow('MILITANTUM / AUDIO CATALOGUE', '#444444')
        hl.addWidget(self.eyebrow)
        hl.addSpacing(50)
        hl.addWidget(DisplayText('THE\nARCHIVE.', 16, 110, 220, tracking=-0.1, lh=0.65, color='#111111', accent='.'))
        hl.addSpacing(40)
        self.intro = mono_label('', 12, '#111111', wrap=True)
        self.intro.setMaximumWidth(460)
        hl.addWidget(self.intro, 0, Qt.AlignmentFlag.AlignRight)
        root.addWidget(head)

        content = box('archiveContent', '#e9e8e4')
        cl = vbox(content, (int(VIEW.w * 0.034), 0, int(VIEW.w * 0.034), 110))
        tools = box('archiveTools', border='border:0;border-bottom:1px solid #777;')
        tl = hbox(tools, (0, 22, 0, 22), 12)
        self.search = SearchBox('Search title, album, producer or year', 'light')
        self.status = Select(STATUS_FILTER, 'light', 150)
        self.year = Select(['All years'], 'light', 130)
        self.sort = Select(SORTS, 'light', 150)
        tl.addWidget(self.search, 1)
        for w in (self.status, self.year, self.sort):
            tl.addWidget(w)
        cl.addWidget(tools)
        count = QWidget()
        cr = hbox(count, (0, 22, 0, 22))
        self.count = label('', 10, 400, '#111111', mono=True, upper=True)
        self.total = label('', 10, 400, '#111111', mono=True, upper=True)
        cr.addWidget(self.count)
        cr.addStretch(1)
        cr.addWidget(self.total)
        cl.addWidget(count)
        self.list_holder = QWidget()
        self.list = vbox(self.list_holder)
        cl.addWidget(self.list_holder)
        root.addWidget(content)
        self.footer_holder = vbox()
        root.addLayout(self.footer_holder)
        self.search.edit.textChanged.connect(self.render)
        for w in (self.status, self.year, self.sort):
            w.currentIndexChanged.connect(self.render)

    def refresh(self):
        rows = library_db.list_tracks(self.ctx.conn)
        years = library_db.years(rows)
        current = self.year.currentText()
        self.year.blockSignals(True)
        self.year.clear()
        self.year.addItems(['All years'] + years)
        self.year.setCurrentText(current if current in years else 'All years')
        self.year.blockSignals(False)
        span = years_text(rows)
        self.eyebrow.setText(tr(f'MILITANTUM / AUDIO CATALOGUE{" / " + span if span else ""}'))
        self.intro.setText(tr(f'{len(rows):02d} documented transmissions across noise, darkwave and post-industrial matter.'.upper()))
        clear_layout(self.footer_holder)
        self.footer_holder.addWidget(Footer(self.ctx, 'light'))
        self.total.setText(tr(f'Catalogue: {len(rows)} tracks'))
        self.render()

    def reset_filters(self):
        self.search.clear()
        self.status.setCurrentIndex(0)
        self.year.setCurrentIndex(0)

    def render(self, *args):
        rows = library_db.filter_tracks(library_db.list_tracks(self.ctx.conn), self.search.text(),
                                        self.status.currentText(), self.year.currentText(), self.sort.currentText())
        self.count.setText(tr(f'{len(rows)} results'))
        clear_layout(self.list)
        if not rows:
            self.list.addWidget(EmptyState('No frequencies found', 'Try a different search phrase or reset the catalogue filter.',
                                           'Reset filters', self.reset_filters, 'light'))
            return
        for i, row in enumerate(rows, 1):
            self.list.addWidget(ArchiveRow(self.ctx, i, row, i == len(rows)))


# --- Track management ------------------------------------------------------------------------------------------------
class TrackDialog(Modal):
    """Форма «Add new track» / «Edit track»."""

    def __init__(self, parent, row=None):
        super().__init__(parent, 'Add new track' if row is None else 'Edit track', 590)
        self.title = FormField('Track title', placeholder='Untitled transmission', text=row['title'] if row else '', maxlen=200)
        self.album = FormField('Album', text=row['album'] if row else '', maxlen=200)
        self.duration = FormField('Duration (m:ss)', placeholder='4:12', text=row['duration'] if row else '', maxlen=8)
        self.released = FormField('Release date', placeholder='July 10, 2026', text=row['released'] if row else '', maxlen=40)
        self.producers = FormField('Producers', text=row['producers'] if row else '', maxlen=400)
        self.writers = FormField('Writers', text=row['writers'] if row else '', maxlen=400)
        self.cover = Select([COVER_NAMES[c] for c in library_db.COVERS], minimum_width=120)
        self.cover.setCurrentText(COVER_NAMES[library_db.cover_of(row)] if row else COVER_NAMES['militantum'])
        self.status = Select(library_db.STATUSES, minimum_width=120)
        self.status.setCurrentText(row['status'] if row else 'Draft')
        self.body.addWidget(self.title)
        self.body.addWidget(two_columns(self.album, self.duration))
        self.body.addWidget(self.released)
        self.body.addWidget(self.producers)
        self.body.addWidget(self.writers)
        pick = QWidget()
        pl = hbox(pick, spacing=24)
        for caption, widget in (('Cover', self.cover), ('Status', self.status)):
            col = vbox(spacing=6)
            col.addWidget(label(caption, 9, 500, mono=True, upper=True))
            col.addWidget(widget)
            pl.addLayout(col, 1)
        self.body.addWidget(pick)
        self.error = ErrorBanner()
        self.body.addSpacing(10)
        self.body.addWidget(self.error)
        cancel = AppButton('Cancel', 'ghost')
        cancel.clicked.connect(self.reject)
        save = AppButton('Save track')
        save.clicked.connect(self.validate)
        self.add_actions(cancel, save)

    def values(self):
        cover_key = {v: k for k, v in COVER_NAMES.items()}[self.cover.currentText()]
        return [self.title.text(), self.released.text(), self.producers.text(), self.writers.text(),
                self.album.text(), self.duration.text(), self.status.currentText(), cover_key]

    def validate(self):
        try:
            values = [v.strip() for v in self.values()]
            library_db.validate(values)
            if library_db.parse_date(values[1]) is None:
                raise ValueError('Release date: use a format like July 10, 2026, 10.07.2026 or just a year.')
        except ValueError as exc:
            self.error.show_error(str(exc))
            return
        self.accept()


def status_pill(status):
    pill = QLabel(tr(status).upper())
    pill.setFont(make_font(12, 600))
    color, border = ('#74a979', '#36583a') if status == 'Published' else ('#aaaaaa', '#555555')
    pill.setStyleSheet(f'color:{color};border:1px solid {border};padding:6px 8px;background:transparent;')
    return pill


class TrackManagementPage(DashPage):
    COLUMNS = ['Track', 'Album', 'Release date', 'Duration', 'Producers', 'Writers', 'Status', '']

    def __init__(self, ctx):
        super().__init__(ctx)
        from design import page_head
        add = AppButton('Add new track', 'primary', 'plus', trailing=False)
        add.clicked.connect(self.add_track)
        self.add(page_head('Studio / Audio library', 'Track management',
                           'Add, edit and control every transmission in the catalogue.', add))
        self.stats = StatStrip([('00', 'Total tracks'), ('00', 'Published'), ('00', 'Drafts'), ('—', 'Total duration')])
        self.add(self.stats)
        self.gap(24)
        panel = Panel(0)
        panel.lay.setContentsMargins(25, 0, 25, 20)
        tools = QWidget()
        tl = hbox(tools, (0, 22, 0, 22), 12)
        self.search = SearchBox('Search track, album, producer or year')
        self.status = Select(['All statuses'] + list(library_db.STATUSES), minimum_width=170)
        self.sort = Select(SORTS, minimum_width=160)
        tl.addWidget(self.search, 1)
        tl.addWidget(self.status)
        tl.addWidget(self.sort)
        panel.add(tools)
        self.table = QTableWidget(0, len(self.COLUMNS))
        style_table(self.table, 64)
        header_labels(self.table, self.COLUMNS, stretch={0, 1, 4, 5})
        self.table.setMinimumWidth(780)
        panel.add(self.table)
        self.empty = EmptyState('The archive is silent', 'No track matches your current search.', 'Reset filters', self.reset_filters)
        panel.add(self.empty)
        self.add(panel)
        self.search.edit.textChanged.connect(self.render)
        self.status.currentIndexChanged.connect(self.render)
        self.sort.currentIndexChanged.connect(self.render)

    def refresh(self):
        self.render()

    def reset_filters(self):
        self.search.clear()
        self.status.setCurrentIndex(0)

    def render(self, *args):
        all_rows = library_db.list_tracks(self.ctx.conn)
        self.stats.set_values([
            (f'{len(all_rows):02d}', 'Total tracks'),
            (f"{sum(r['status'] == 'Published' for r in all_rows):02d}", 'Published'),
            (f"{sum(r['status'] == 'Draft' for r in all_rows):02d}", 'Drafts'),
            (library_db.total_duration(all_rows), 'Total duration')])
        rows = library_db.filter_tracks(all_rows, self.search.text(), self.status.currentText(), sort=self.sort.currentText())
        self.table.setRowCount(0)
        self.table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            holder = QWidget()
            hl = hbox(holder, (12, 0, 12, 0), 12)
            hl.addWidget(CoverImage(cover_file(r), size=(38, 38)))
            name = ElideLabel(r['title'], 11, 700, '#ffffff')
            hl.addWidget(name, 1)
            self.table.setCellWidget(i, 0, holder)
            self.table.setItem(i, 0, table_item(''))
            self.table.setItem(i, 1, table_item(r['album'] or '—'))
            self.table.setItem(i, 2, table_item(r['released']))
            self.table.setItem(i, 3, table_item(r['duration'] or '—'))
            self.table.setItem(i, 4, table_item(r['producers']))
            self.table.setItem(i, 5, table_item(r['writers']))
            holder = QWidget()
            hl = hbox(holder, (12, 0, 12, 0))
            hl.addWidget(status_pill(r['status']))
            hl.addStretch(1)
            self.table.setCellWidget(i, 6, holder)
            actions = QWidget()
            al = hbox(actions, (6, 0, 6, 0))
            edit = icon_button('edit', 'Edit', 'rowicon', '#aaaaaa')
            delete = icon_button('trash', 'Delete', 'rowicon', '#aaaaaa')
            edit.clicked.connect(lambda _=False, row=r: self.edit_track(row))
            delete.clicked.connect(lambda _=False, row=r: self.delete_track(row))
            al.addWidget(edit)
            al.addWidget(delete)
            self.table.setCellWidget(i, 7, actions)
        self.table.setColumnWidth(7, 90)
        header = self.table.horizontalHeader()
        # Maintain usable column widths; horizontal scrolling preserves all data.
        for column, width in ((0, 220), (1, 155), (4, 155), (5, 155), (6, 140)):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(column, max(width, header.sectionSizeHint(column)))
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)
        fit_table_height(self.table)
        self.table.setVisible(bool(rows))
        self.empty.setVisible(not rows)

    # --- действия -------------------------------------------------------------------------------------------------
    def add_track(self):
        dialog = TrackDialog(self.ctx.window)
        if dialog.exec():
            self.persist(dialog.values(), None, 'Track added as ' + dialog.status.currentText().lower())

    def edit_track(self, row):
        dialog = TrackDialog(self.ctx.window, row)
        if dialog.exec():
            self.persist(dialog.values(), row['id'], 'Track changes saved')

    def persist(self, values, track_id, message):
        try:
            library_db.save(self.ctx.conn, values, track_id)
        except Exception as exc:                       # ошибка БД или проверки — показываем понятно
            self.ctx.notify(str(exc), 'error')
            return
        self.render()
        self.ctx.notify(message)

    def delete_track(self, row):
        if confirm_box(self.ctx.window, 'Erase transmission?',
                       f'This permanently removes “{row["title"]}” from the catalogue. This action cannot be undone.',
                       'Delete permanently', 'Keep track', danger=True):
            try:
                library_db.delete(self.ctx.conn, row['id'])
            except Exception as exc:
                self.ctx.notify(str(exc), 'error')
                return
            self.render()
            self.ctx.notify('Track permanently deleted')
