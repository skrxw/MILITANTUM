"""History: реальная история расчётов и действий пользователя (поиск, фильтр, сортировка, детали)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView, QTableWidget, QWidget

import expert_db as db
from analytics import SORTS, filter_runs, load_runs
from design import (RED, WHITE, AppButton, DashPage, EmptyState, Panel, SearchBox, Select, StatStrip, data_row,
                    fit_table_height, hbox, header_labels, label, mono_label, page_head, panel_title, style_table,
                    table_item, vbox)
from shell_ui import clear_layout



class HistoryPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.runs, self.shown = [], []
        self.add(page_head('Archive / Real records', 'History', 'Every expert analysis you ran, and what you did in the app.'))
        self.stats = StatStrip([('00', 'Analyses'), ('—', 'Last analysis'), ('—', 'Latest winner'), ('00', 'Actions logged')])
        self.add(self.stats)
        self.gap(24)
        self.empty = EmptyState('No history yet', 'Your analyses will be listed here after you run the expert system.',
                                'Run expert analysis', lambda: ctx.go('expert'))
        self.add(self.empty)
        self.content = QWidget()
        cl = vbox(self.content)
        tools = QWidget()
        tl = hbox(tools, spacing=14)
        self.search = SearchBox('Search by number, date or winner')
        self.search.edit.textChanged.connect(self.apply)
        self.winner_filter = Select(['All winners'], minimum_width=210)
        self.sort = Select(SORTS, minimum_width=190)
        self.winner_filter.currentIndexChanged.connect(self.apply)
        self.sort.currentIndexChanged.connect(self.apply)
        tl.addWidget(self.search, 1)
        tl.addWidget(self.winner_filter)
        tl.addWidget(self.sort)
        cl.addWidget(tools)
        cl.addSpacing(20)
        row = QWidget()
        rl = hbox(row, spacing=24)
        left = Panel()
        left.add(panel_title('01', 'Analyses', 'Select a row to see its details.'))
        self.table = QTableWidget(0, 5)
        style_table(self.table, 54)
        header_labels(self.table, ['No.', 'Date', 'Winner', 'Score', 'Tracks'], stretch={2})
        self.table.horizontalHeader().setMinimumSectionSize(60)
        self.table.itemSelectionChanged.connect(self.pick)
        left.add(self.table)
        self.none_found = mono_label('No analyses match your search.', 10, '#aaaaaa')
        self.none_found.hide()
        left.add(self.none_found)
        self.details = Panel()
        self.details_holder = vbox()
        self.details.lay.addLayout(self.details_holder)
        rl.addWidget(left, 3, Qt.AlignmentFlag.AlignTop)
        rl.addWidget(self.details, 2, Qt.AlignmentFlag.AlignTop)
        cl.addWidget(row)
        cl.addSpacing(24)
        log = Panel()
        log.add(panel_title('03', 'Activity log', 'The latest 20 actions in your workspace.'))
        self.log_table = QTableWidget(0, 2)
        style_table(self.log_table, 46)
        header_labels(self.log_table, ['Time', 'Action'], stretch={1})
        self.log_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        log.add(self.log_table)
        cl.addWidget(log)
        self.add(self.content)

    def refresh(self):
        conn = self.ctx.conn
        self.runs = load_runs(conn)
        actions = conn.execute('SELECT created_at, action FROM actions ORDER BY id DESC LIMIT 20').fetchall()
        total_actions = conn.execute('SELECT COUNT(*) FROM actions').fetchone()[0]
        has = bool(self.runs)
        self.empty.setVisible(not has)
        self.content.setVisible(has or bool(actions))
        newest = max(self.runs, key=lambda r: r['id']) if has else None
        self.stats.set_values([(f'{len(self.runs):02d}', 'Analyses'), (newest['created_at'][:10] if newest else '—', 'Last analysis'),
                               ((newest['winner'] or '—') if newest else '—', 'Latest winner'), (f'{total_actions:02d}', 'Actions logged')])
        current = self.winner_filter.currentText()
        self.winner_filter.blockSignals(True)
        self.winner_filter.clear()
        self.winner_filter.addItems(['All winners'] + sorted({r['winner'] for r in self.runs if r['winner']}))
        index = self.winner_filter.findText(current)
        self.winner_filter.setCurrentIndex(max(0, index))
        self.winner_filter.blockSignals(False)
        self.log_table.setRowCount(len(actions))
        for i, a in enumerate(actions):
            self.log_table.setItem(i, 0, table_item(a['created_at'].replace('T', ' ')))
            self.log_table.setItem(i, 1, table_item(a['action'], '#ffffff'))
        fit_table_height(self.log_table)
        self.apply()

    def apply(self, *args):
        winner = self.winner_filter.currentText()
        self.shown = filter_runs(self.runs, self.search.text(), '' if winner == 'All winners' else winner, self.sort.currentText())
        self.table.blockSignals(True)
        self.table.setRowCount(len(self.shown))
        for i, r in enumerate(self.shown):
            vals = [f"#{r['id']}", r['created_at'].replace('T', ' '), r['winner'] or '—',
                    f"{r['score']:.2f}" if r['score'] is not None else '—', r['tracks']]
            for j, v in enumerate(vals):
                self.table.setItem(i, j, table_item(v, '#ffffff' if j == 2 else None, bold=(j == 2)))
        self.table.blockSignals(False)
        fit_table_height(self.table)
        self.none_found.setVisible(bool(self.runs) and not self.shown)
        keep = next((i for i, r in enumerate(self.shown) if r['id'] == self.ctx.selected_run_id), 0 if self.shown else -1)
        if keep >= 0:
            self.table.selectRow(keep)
        if keep >= 0:
            self.ctx.selected_run_id = self.shown[keep]['id']
        self.show_details(self.shown[keep] if keep >= 0 else None)

    def pick(self):
        rows = self.table.selectionModel().selectedRows()
        if rows and rows[0].row() < len(self.shown):
            self.ctx.selected_run_id = self.shown[rows[0].row()]['id']
            self.show_details(self.shown[rows[0].row()])

    def show_details(self, run):
        clear_layout(self.details_holder)
        self.details_holder.addWidget(panel_title('02', 'Analysis details', 'Ranking and settings of the selected analysis.'))
        if run is None:
            self.details_holder.addWidget(mono_label('Nothing selected.', 10, '#aaaaaa'))
            return
        conn = self.ctx.conn
        totals, _ = db.get_run_details(conn, run['id'])
        self.details_holder.addWidget(data_row('Analysis', f"#{run['id']}"))
        self.details_holder.addWidget(data_row('Date', run['created_at'].replace('T', ' ')))
        self.details_holder.addWidget(data_row('Method', run['method']))
        self.details_holder.addWidget(data_row('Tracks compared', str(run['tracks'])))
        weights = db.get_run_weights(conn, run['id'])
        self.details_holder.addWidget(data_row('Weights', ' / '.join(f"{w['weight'] * 100:.0f}%" for w in weights)))
        self.details_holder.addSpacing(18)
        self.details_holder.addWidget(mono_label('Ranking', 9, '#aaaaaa'))
        self.details_holder.addSpacing(6)
        for t in totals:
            line = QWidget()
            ll = hbox(line, (0, 6, 0, 6), 12)
            first = t['rank'] == 1
            ll.addWidget(label(f"{t['rank']:02d}", 10, 700, RED if first else '#777777', mono=True))
            ll.addWidget(label(t['title'], 12, 700 if first else 400, WHITE if first else '#cccccc', wrap=True), 1)
            ll.addWidget(label(f"{t['total_score']:.2f}", 11, 700, WHITE, mono=True))
            self.details_holder.addWidget(line)
        self.details_holder.addSpacing(18)
        buttons = hbox(spacing=10)
        ai = AppButton('AI advice', 'outline')
        rep = AppButton('Report', 'primary', 'arrow')
        ai.clicked.connect(lambda: self.ctx.go('recommendations'))
        rep.clicked.connect(lambda: self.ctx.go('reports'))
        buttons.addWidget(ai)
        buttons.addWidget(rep)
        buttons.addStretch(1)
        self.details_holder.addLayout(buttons)
