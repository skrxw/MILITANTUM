"""Экспертная система: выбор кандидатов, веса критериев, оценки экспертов,
сравнительная таблица, рейтинг и победитель. Все числа считает Python (expert_system.py)."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from i18n import tr
from PySide6.QtWidgets import QCheckBox, QFrame, QSlider, QTableWidget, QWidget, QHeaderView

import expert_db as db
import expert_system
import library_db
from design import (RED, WHITE, AppButton, CoverImage, DashPage, EmptyState, ErrorBanner, NoWheelMixin, Panel,
                    ScoreBar, ScoreSpin, SearchBox, Select, box, fit_table_height, header_labels, hbox, label,
                    line_separator, make_font, mono_label, page_head, panel_title, style_table, table_item, vbox)
from shell_ui import ElideLabel, clear_layout

STEPS = ['01  Select', '02  Weights', '03  Scores', '04  Result']


class WeightSlider(NoWheelMixin, QSlider):
    def __init__(self):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(0, 100)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


class ExpertPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.selected = set()          # id выбранных кандидатов
        self.weights = {}              # {код критерия: процент (целое)}
        self.spins = {}                # {(id трека, код критерия): поле оценки}
        self.dirty = set()             # id треков, оценки которых изменены, но не сохранены
        self.result_run_id = None
        self.criteria, self.alternatives = [], []

        badge = box('methodBadge', border='border:1px solid #333;')
        bl = hbox(badge, (15, 12, 15, 12), 10)
        bl.addWidget(label('●', 10, 400, '#36a24d'))
        bl.addWidget(label('Method: weighted scoring', 9, 400, '#bbbbbb', mono=True, upper=True))
        self.add(page_head('Decision engine / Weighted model', 'Expert system',
                           'Compare candidate tracks and identify the strongest lead single.', badge))

        # линия процесса
        process = box('processLine', border='border:1px solid #333;')
        pl = hbox(process)
        self.step_labels = []
        for text in STEPS:
            s = label(text, 11, 500, '#a6a29e', mono=True, upper=True, wrap=True)
            pl.addWidget(s, 1)
            self.step_labels.append(s)
        self.add(process)
        self.gap(12)
        self.add(label('Select at least two tracks, set weights to 100%, enter scores for each expert, then analyze. Open AI Recommendations to see the readiness classifier.', 13, 400, '#b8b5b1', wrap=True))
        self.gap(24)

        # A / B
        top = QWidget()
        tl = hbox(top, spacing=24)
        self.panel_a = Panel()
        self.panel_a.add(panel_title('A', 'Candidate tracks', 'Select two or more tracks for comparison.'))
        self.cand_holder = QWidget()
        self.cand_layout = vbox(self.cand_holder)
        self.panel_a.add(self.cand_holder)
        self.panel_a.lay.addSpacing(18)
        add_row = QWidget()
        ar = hbox(add_row, spacing=12)
        self.add_select = Select(minimum_width=200)
        add_button = AppButton('Add candidate', 'outline', 'plus', trailing=False)
        add_button.clicked.connect(self.add_candidate)
        ar.addWidget(self.add_select, 1)
        ar.addWidget(add_button)
        self.panel_a.add(add_row)
        self.panel_a.lay.addStretch(1)
        self.panel_b = Panel()
        self.title_b = panel_title('B', 'Evaluation criteria', 'Total weight: 100%')
        self.panel_b.add(self.title_b)
        self.crit_holder = QWidget()
        self.crit_layout = vbox(self.crit_holder, spacing=22)
        self.panel_b.add(self.crit_holder)
        self.panel_b.lay.addSpacing(18)
        reset = AppButton('Reset to default weights', 'ghost')
        reset.clicked.connect(self.reset_weights)
        self.panel_b.add(reset, 0, Qt.AlignmentFlag.AlignLeft)
        self.panel_b.lay.addStretch(1)
        tl.addWidget(self.panel_a, 1)
        tl.addWidget(self.panel_b, 1)
        self.add(top)
        self.gap(24)

        # C: матрица оценок
        panel_c = Panel()
        panel_c.add(panel_title('C', 'Expert scoring matrix', 'Enter a score from 1 to 10 for every selected track and criterion.'))
        tools = QWidget()
        tr = hbox(tools, (0, 0, 0, 18), 12)
        tr.addWidget(label('Expert', 9, 500, mono=True, upper=True))
        self.expert = Select(minimum_width=280)
        self.expert.currentIndexChanged.connect(self.load_matrix)
        save = AppButton('Save scores', 'outline')
        save.clicked.connect(lambda: self.save_scores())
        tr.addWidget(self.expert)
        tr.addStretch(1)
        tr.addWidget(save)
        panel_c.add(tools)
        self.matrix = QTableWidget(0, 7)
        style_table(self.matrix, 64)
        self.matrix.horizontalHeader().setFixedHeight(88)
        panel_c.add(self.matrix)
        self.matrix_empty = EmptyState('No tracks selected', 'Tick at least two candidate tracks above.')
        panel_c.add(self.matrix_empty)
        panel_c.lay.addSpacing(10)
        panel_c.add(mono_label('Unsaved scores of the selected expert are saved automatically when you run the analysis.', 12, '#aaaaaa', wrap=True))
        panel_c.lay.addSpacing(16)
        self.error = ErrorBanner()
        panel_c.add(self.error)
        panel_c.lay.addSpacing(16)
        run = AppButton('Analyze selected tracks', 'primary', 'arrow')
        run.clicked.connect(self.analyze)
        panel_c.add(run, 0, Qt.AlignmentFlag.AlignLeft)
        self.add(panel_c)
        self.gap(24)

        # результат
        self.result_holder = vbox()
        self.col.addLayout(self.result_holder)
        self.gap(24)

        # D: все сохранённые оценки (поиск и сортировка)
        panel_d = Panel()
        panel_d.add(panel_title('D', 'Saved expert scores', 'Every score stored in the database. Click a column header to sort.'))
        self.score_search = SearchBox('Search expert, track or criterion')
        panel_d.add(self.score_search)
        panel_d.lay.addSpacing(14)
        self.scores_table = QTableWidget(0, 4)
        style_table(self.scores_table, 40)
        header_labels(self.scores_table, ['Expert', 'Track', 'Criterion', 'Score'])
        self.scores_table.setSortingEnabled(True)
        self.scores_table.setFixedHeight(380)
        self.scores_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        panel_d.add(self.scores_table)
        self.add(panel_d)
        self.score_search.edit.textChanged.connect(self.load_scores)

    # --- загрузка данных ---------------------------------------------------------------------------------------------
    def refresh(self):
        conn = self.ctx.conn
        self.criteria = db.get_criteria(conn)
        self.alternatives = db.get_alternatives(conn)
        ids = {a['id'] for a in self.alternatives}
        self.selected = (self.selected & ids) or set(ids)
        self.weights = {c['code']: int(round(c['weight'] * 100)) for c in self.criteria}
        current = self.expert.currentText()
        self.expert.blockSignals(True)
        self.expert.clear()
        self.expert.addItems([e['name'] for e in db.get_experts(conn)])
        if current:
            self.expert.setCurrentText(current)
        self.expert.blockSignals(False)
        self.error.clear()
        self.render_candidates()
        self.render_weights()
        self.load_matrix()
        self.load_scores()
        runs = db.get_runs(conn)
        self.show_run(self.result_run_id if self.result_run_id in [r['id'] for r in runs] else (runs[0]['id'] if runs else None))

    def cover_for(self, title):
        for row in library_db.list_tracks(self.ctx.conn):
            if row['title'] == title:
                return f'cover_{library_db.cover_of(row)}.jpg'
        return f'cover_{library_db.guess_cover(title)}.jpg'

    def averages(self):
        """{id трека: {код критерия: средняя оценка экспертов}} из БД."""
        rows = self.ctx.conn.execute(
            'SELECT e.alternative_id AS a, c.code AS code, AVG(e.score) AS avg FROM evaluations e '
            'JOIN criteria c ON c.id = e.criterion_id GROUP BY e.alternative_id, c.code').fetchall()
        result = {}
        for r in rows:
            result.setdefault(r['a'], {})[r['code']] = r['avg']
        return result

    def preview_score(self, alt_id, avgs):
        values = avgs.get(alt_id, {})
        if any(c['code'] not in values for c in self.criteria):
            return None
        return sum(values[c['code']] * self.weights[c['code']] / 100 for c in self.criteria)

    # --- A: кандидаты ---------------------------------------------------------------------------------------------------
    def render_candidates(self):
        clear_layout(self.cand_layout)
        avgs = self.averages()
        counts = {r['alternative_id']: r['n'] for r in self.ctx.conn.execute(
            'SELECT alternative_id, COUNT(*) AS n FROM evaluations GROUP BY alternative_id')}
        for alt in self.alternatives:
            row = box('candRow', border='border:0;border-bottom:1px solid #333;')
            rl = hbox(row, (0, 14, 0, 14), 14)
            check = QCheckBox()
            check.setChecked(alt['id'] in self.selected)
            check.toggled.connect(lambda state, a=alt['id']: self.toggle_candidate(a, state))
            rl.addWidget(check)
            rl.addWidget(CoverImage(self.cover_for(alt['title']), size=(52, 52)))
            col = vbox(spacing=3)
            col.addWidget(ElideLabel(alt['title'], 12, 700, WHITE))
            col.addWidget(mono_label(f"{counts.get(alt['id'], 0)} expert scores", 12, '#aaaaaa'))
            rl.addLayout(col, 1)
            score = self.preview_score(alt['id'], avgs)
            rl.addWidget(label('—' if score is None else f'{score:.2f}', 17, 400, WHITE, mono=True))
            self.cand_layout.addWidget(row)
        known = {a['title'] for a in self.alternatives}
        free = [r['title'] for r in library_db.list_tracks(self.ctx.conn) if r['title'] not in known]
        self.add_select.clear()
        self.add_select.addItems(free or ['All catalogue tracks are candidates'])
        self.add_select.setEnabled(bool(free))
        self.update_steps()

    def toggle_candidate(self, alt_id, state):
        (self.selected.add if state else self.selected.discard)(alt_id)
        self.load_matrix()
        self.update_steps()

    def add_candidate(self):
        if not self.add_select.isEnabled():
            return
        try:
            alt_id = db.ensure_alternative(self.ctx.conn, self.add_select.currentText())
        except Exception as exc:
            self.ctx.notify(str(exc), 'error')
            return
        self.selected.add(alt_id)
        self.alternatives = db.get_alternatives(self.ctx.conn)
        self.render_candidates()
        self.load_matrix()
        self.ctx.notify('Candidate added. Enter expert scores for it below.')

    # --- B: веса ---------------------------------------------------------------------------------------------------------------
    def render_weights(self):
        clear_layout(self.crit_layout)
        self.sliders = {}
        self.value_labels = {}
        for i, c in enumerate(self.criteria, 1):
            block = vbox(spacing=8)
            top = hbox()
            top.addWidget(label(f'{i:02d} / {c["name"]}', 14, 500, '#dddddd', wrap=True), 1)
            top.addStretch(1)
            value = label(f'{self.weights[c["code"]]}%', 12, 700)
            top.addWidget(value)
            slider = WeightSlider()
            slider.setValue(self.weights[c['code']])
            slider.valueChanged.connect(lambda v, code=c['code']: self.weight_changed(code, v))
            block.addLayout(top)
            block.addWidget(slider)
            self.crit_layout.addLayout(block)
            self.sliders[c['code']], self.value_labels[c['code']] = slider, value
        self.update_total()

    def weight_changed(self, code, value):
        self.weights[code] = value
        self.value_labels[code].setText(f'{value}%')
        self.update_total()
        self.render_candidates_scores_only()
        self.load_matrix_headers()

    def render_candidates_scores_only(self):
        # Предварительные итоги кандидатов зависят от весов — перерисовываем список
        self.render_candidates()

    def update_total(self):
        total = sum(self.weights.values())
        ok = total == 100
        self.title_b.desc.setText(tr(f'TOTAL WEIGHT: {total}%' + ('' if ok else '  —  MUST BE 100%')))
        self.title_b.desc.setStyleSheet(f'color:{"#777777" if ok else RED};background:transparent;')
        self.update_steps()

    def reset_weights(self):
        for c in self.criteria:
            self.weights[c['code']] = int(round(db.DEFAULT_WEIGHTS.get(c['code'], 0) * 100))
        self.render_weights()
        self.render_candidates()
        self.load_matrix_headers()

    def update_steps(self):
        states = [len(self.selected) >= 2, sum(self.weights.values()) == 100 if self.weights else False,
                  not self.dirty, self.result_run_id is not None]
        for i, s in enumerate(self.step_labels):
            active = i == 3 and self.result_run_id is not None
            s.setStyleSheet(f'color:{"white" if (states[i] and i < 3) or active else "#9a9693"};'
                            f'padding:13px 16px;background:{"#202020" if active else "transparent"};'
                            f'border:0;border-right:{"1px solid #333" if i < 3 else "0"};')

    # --- C: матрица оценок --------------------------------------------------------------------------------------------------
    def load_matrix_headers(self):
        import i18n
        compact = {
            'Memorability (hook)': 'Запоминаемость',
            'Originality': 'Оригинальность',
            'Commercial potential': 'Коммерческий\nпотенциал',
            'Production quality': 'Качество\nпродакшена',
            'Fit with album concept': 'Концепция\nальбома',
        }
        names = [tr('Track')]
        for c in self.criteria:
            name = compact.get(c['name'], tr(c['name'])) if i18n.LANG == 'ru' else tr(c['name'])
            names.append(f"{name}\n{self.weights.get(c['code'], 0)}%")
        names.append(tr('Status'))
        self.matrix.setHorizontalHeaderLabels([n.upper() for n in names])
        hh = self.matrix.horizontalHeader()
        # Keep the cover and track title readable even on smaller windows;
        # the matrix scrolls horizontally instead of compressing those columns.
        hh.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hh.resizeSection(0, 225)
        for i, width in enumerate((158, 155, 165, 158, 160, 150), 1):
            if i < hh.count():
                hh.setSectionResizeMode(i, QHeaderView.ResizeMode.Fixed)
                # English headers may be wider than their Russian compact counterparts.
                hh.resizeSection(i, max(width, hh.sectionSizeHint(i)))


    def load_matrix(self, *args):
        conn = self.ctx.conn
        rows = [a for a in self.alternatives if a['id'] in self.selected]
        self.spins, self.dirty = {}, set()
        header_labels(self.matrix, ['Track'] + [c['name'] for c in self.criteria] + ['Status'], stretch={0})
        self.load_matrix_headers()
        self.matrix.setRowCount(0)
        self.matrix.setRowCount(len(rows))
        expert = conn.execute('SELECT id FROM experts WHERE name=?', (self.expert.currentText(),)).fetchone()
        saved = {}
        if expert:
            for r in conn.execute('SELECT e.alternative_id AS a, c.code AS code, e.score FROM evaluations e '
                                  'JOIN criteria c ON c.id=e.criterion_id WHERE e.expert_id=?', (expert['id'],)):
                saved[(r['a'], r['code'])] = r['score']
        self.status_cells = {}
        for i, alt in enumerate(rows):
            holder = QWidget()
            hl = hbox(holder, (12, 0, 12, 0), 12)
            hl.addWidget(CoverImage(self.cover_for(alt['title']), size=(38, 38)))
            hl.addWidget(ElideLabel(alt['title'], 11, 700, WHITE), 1)
            self.matrix.setCellWidget(i, 0, holder)
            has_saved = False
            for j, c in enumerate(self.criteria, 1):
                value = saved.get((alt['id'], c['code']))
                has_saved = has_saved or value is not None
                spin = ScoreSpin(int(round(value)) if value is not None else 5)
                spin.valueChanged.connect(lambda _v, a=alt['id']: self.mark_dirty(a))
                self.spins[(alt['id'], c['code'])] = spin
                cell = QWidget()
                cl = hbox(cell)
                cl.addStretch(1)
                cl.addWidget(spin)
                cl.addStretch(1)
                self.matrix.setCellWidget(i, j, cell)
            status = label('SAVED' if has_saved else 'NOT SAVED', 8, 400, '#74a979' if has_saved else '#aaaaaa', mono=True, wrap=True)
            status.setAlignment(Qt.AlignmentFlag.AlignCenter)
            holder = QWidget()
            sl = hbox(holder, (4, 0, 4, 0))
            sl.addWidget(status)
            self.matrix.setCellWidget(i, len(self.criteria) + 1, holder)
            self.status_cells[alt['id']] = status
        fit_table_height(self.matrix)
        self.matrix.setVisible(bool(rows))
        self.matrix_empty.setVisible(not rows)
        self.update_steps()

    def mark_dirty(self, alt_id):
        self.dirty.add(alt_id)
        cell = self.status_cells.get(alt_id)
        if cell:
            cell.setText(tr('UNSAVED'))
            cell.setStyleSheet('color:#e9868c;background:transparent;')
        self.update_steps()

    def save_scores(self, silent=False):
        """Сохраняет оценки выбранного эксперта для изменённых строк."""
        if not self.dirty:
            if not silent:
                self.ctx.notify('No changes to save')
            return True
        conn = self.ctx.conn
        by_id = {a['id']: a for a in self.alternatives}
        try:
            expert = self.expert.currentText()
            for alt_id in sorted(self.dirty):
                for c in self.criteria:
                    db.save_evaluation(conn, expert, by_id[alt_id]['code'], c['code'], self.spins[(alt_id, c['code'])].value())
            with conn:
                library_db.log(conn, f'Scores saved: {expert}')
            conn.commit()
        except Exception as exc:
            self.error.show_error(str(exc))
            return False
        for alt_id in self.dirty:
            cell = self.status_cells.get(alt_id)
            if cell:
                cell.setText(tr('SAVED'))
                cell.setStyleSheet('color:#74a979;background:transparent;')
        self.dirty = set()
        self.render_candidates()
        self.load_scores()
        if not silent:
            self.ctx.notify('Expert scores saved')
        return True

    # --- расчёт ------------------------------------------------------------------------------------------------------------------
    def analyze(self):
        self.error.clear()
        conn = self.ctx.conn
        try:
            if len(self.selected) < 2:
                raise ValueError('Select at least two tracks to run a comparison.')
            total = sum(self.weights.values())
            if total != 100:
                raise ValueError(f'Criterion weights must total exactly 100% (now {total}%).')
            if self.dirty and not self.save_scores(silent=True):
                return
            db.set_weights(conn, {code: pct / 100 for code, pct in self.weights.items()})
            _totals, _avgs, _recs, run_id = expert_system.compute_results(conn, sorted(self.selected))
            with conn:
                library_db.log(conn, f'Analysis #{run_id} completed')
        except Exception as exc:
            self.error.show_error(str(exc))
            return
        self.result_run_id = run_id
        self.ctx.selected_run_id = run_id
        self.render_candidates()
        self.show_run(run_id)
        self.ctx.notify('Expert analysis completed')
        self.ctx.scroll_to(self.result_panel)

    def show_run(self, run_id):
        clear_layout(self.result_holder)
        self.result_run_id = run_id
        self.update_steps()
        conn = self.ctx.conn
        if run_id is None:
            self.result_panel = EmptyState('No analysis yet', 'Choose the tracks, set the weights, enter expert scores and press “Analyze selected tracks”.')
            self.result_holder.addWidget(self.result_panel)
            return
        totals, _recs = db.get_run_details(conn, run_id)
        criteria = db.get_run_weights(conn, run_id)
        avgs = {}
        for r in db.get_run_criteria_avgs(conn, run_id):
            avgs.setdefault(r['alternative_id'], {})[r['code']] = r['avg_score']
        by_id = {a['id']: a for a in db.get_alternatives(conn)}
        ranking = [(t['alternative_id'], t['total_score']) for t in totals]
        winner = totals[0]
        panel = box('resultPanel')
        panel.setObjectName('resultPanel')
        pl = vbox(panel, (28, 24, 28, 28), 0)
        pl.addWidget(label(f'RECOMMENDED LEAD SINGLE / WEIGHTED EXPERT RESULT / ANALYSIS #{run_id}', 12, 500, '#ec9298', wrap=True))
        pl.addSpacing(22)
        head = hbox(spacing=24)
        head.addWidget(CoverImage(self.cover_for(winner['title']), size=(120, 120)))
        info = vbox(spacing=8)
        info.addWidget(label('01 / WINNER', 9, 400, '#b94c53', mono=True))
        info.addWidget(label(winner['title'], 30, 800, upper=True, tracking=-0.05, wrap=True))
        info.addWidget(label(expert_system.build_explanation(ranking, by_id), 10, 400, '#aaaaaa', mono=True, wrap=True))
        head.addLayout(info, 1)
        score = hbox(spacing=4)
        score.addWidget(label(f'{winner["total_score"]:.2f}', 54, 700, tracking=-0.08), 0, Qt.AlignmentFlag.AlignBottom)
        score.addWidget(label('/10', 14, 400, '#aaaaaa', mono=True), 0, Qt.AlignmentFlag.AlignBottom)
        head.addLayout(score)
        pl.addLayout(head)
        pl.addSpacing(26)

        table = QTableWidget(len(totals), 3 + len(criteria))
        style_table(table, 52)
        header_labels(table, ['Rank', 'Track'] + [c['name'] for c in criteria] + ['Weighted total'], stretch={1})
        win_bg = QBrush(QColor('#320f12'))
        for i, t in enumerate(totals):
            cells = [str(t['rank']).zfill(2), t['title']] + [f"{avgs.get(t['alternative_id'], {}).get(c['code'], 0):.2f}" for c in criteria] + [f"{t['total_score']:.2f}"]
            for j, text in enumerate(cells):
                item = table_item(text, RED if (j == 0 and i == 0) else ('#ffffff' if i == 0 or j == len(cells) - 1 else None), bold=(j in (1, len(cells) - 1)))
                if i == 0:
                    item.setBackground(win_bg)
                table.setItem(i, j, item)
        fit_table_height(table)
        pl.addWidget(table)
        pl.addSpacing(22)
        for t in totals:
            pl.addWidget(ScoreBar(t['title'], t['total_score']))
        pl.addSpacing(22)
        buttons = hbox(spacing=12)
        ai = AppButton('AI recommendations', 'primary', 'arrow')
        ai.clicked.connect(lambda: (setattr(self.ctx, 'selected_run_id', run_id), self.ctx.go('recommendations')))
        rep = AppButton('Open report', 'outline', 'arrow')
        rep.clicked.connect(lambda: (setattr(self.ctx, 'selected_run_id', run_id), self.ctx.go('reports')))
        buttons.addWidget(ai)
        buttons.addWidget(rep)
        buttons.addStretch(1)
        pl.addLayout(buttons)
        self.result_panel = panel
        self.result_holder.addWidget(panel)

    # --- D: сохранённые оценки --------------------------------------------------------------------------------------------
    def load_scores(self, *args):
        query = self.score_search.text().casefold().strip()
        rows = self.ctx.conn.execute(
            'SELECT x.name AS expert, a.title AS track, c.name AS criterion, e.score FROM evaluations e '
            'JOIN experts x ON x.id=e.expert_id JOIN alternatives a ON a.id=e.alternative_id '
            'JOIN criteria c ON c.id=e.criterion_id ORDER BY x.id, a.id, c.id').fetchall()
        rows = [r for r in rows if query in f"{r['expert']} {r['track']} {r['criterion']}".casefold()]
        table = self.scores_table
        table.setSortingEnabled(False)
        table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            table.setItem(i, 0, table_item(r['expert']))
            table.setItem(i, 1, table_item(r['track'], '#ffffff'))
            table.setItem(i, 2, table_item(r['criterion']))
            score = table_item('')
            score.setData(Qt.ItemDataRole.DisplayRole, int(r['score']) if float(r['score']).is_integer() else float(r['score']))
            table.setItem(i, 3, score)
        table.setSortingEnabled(True)
