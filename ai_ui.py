"""AI Recommendations: объяснение выбора на основе правил экспертной системы (ai_advisor.py)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

import ai_advisor
import release_model
import expert_db as db
import library_db
from design import (RED, WHITE, AppButton, CoverImage, DashPage, DisplayText, EmptyState, Panel, Select, ScoreBar, box, hbox,
                    label, mono_label, page_head, panel_title, vbox)


class AIPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.run_select = Select(minimum_width=230)
        self.run_select.currentIndexChanged.connect(self.pick_run)
        self.add(page_head('Intelligence / Expert + local ML', 'AI recommendations',
                           'Weighted expert results and a local release-readiness classifier.', self.run_select))
        self.holder = vbox()
        self.col.addLayout(self.holder)
        self.run_ids = []

    def refresh(self):
        conn = self.ctx.conn
        runs = db.get_runs(conn)
        self.run_ids = [r['id'] for r in runs]
        self.run_select.blockSignals(True)
        self.run_select.clear()
        self.run_select.addItems([f"Analysis #{r['id']}" for r in runs] or ['No analyses'])
        target = self.ctx.selected_run_id if self.ctx.selected_run_id in self.run_ids else (self.run_ids[0] if self.run_ids else None)
        if target is not None:
            self.run_select.setCurrentIndex(self.run_ids.index(target))
        self.run_select.blockSignals(False)
        self.run_select.setEnabled(bool(runs))
        self.render(target)

    def pick_run(self, index):
        if 0 <= index < len(self.run_ids):
            self.ctx.selected_run_id = self.run_ids[index]
            self.render(self.run_ids[index])

    def render(self, run_id):
        from shell_ui import clear_layout
        clear_layout(self.holder)
        ctx = self.ctx
        advice = ai_advisor.build_advice(ctx.conn, run_id) if run_id is not None else None
        if advice is None:
            self.holder.addWidget(EmptyState('No analysis to explain', 'Run an expert analysis first. The recommendations are built from its results.',
                                             'Run expert analysis', lambda: ctx.go('expert')))
            return
        cover = 'cover_militantum.jpg'
        for row in library_db.list_tracks(ctx.conn):
            if row['title'] == advice['winner']:
                cover = f'cover_{library_db.cover_of(row)}.jpg'
                break
        else:
            cover = f"cover_{library_db.guess_cover(advice['winner'])}.jpg"

        hero = box('aiHero', '#190c0e', 'border:1px solid #5b161b;')
        hl = hbox(hero, (28, 28, 28, 28), 28)
        hl.addWidget(CoverImage(cover, size=(220, 220)), 0, Qt.AlignmentFlag.AlignTop)
        info = vbox(spacing=12)
        info.addWidget(label(f"PRIMARY RECOMMENDATION / ANALYSIS #{advice['run_id']} / WEIGHTED SCORE {advice['score']:.2f} OF 10", 9, 400, '#ec9298', mono=True, wrap=True))
        info.addWidget(label('Lead single', 12, 400, '#aaaaaa', mono=True, upper=True))
        info.addWidget(label(advice['winner'], 38, 800, upper=True, tracking=-0.025, wrap=True))
        info.addWidget(label(advice['explanation'], 11, 400, '#cccccc', mono=True, wrap=True))
        buttons = hbox(spacing=12)
        report = AppButton('Open full report', 'primary', 'arrow')
        report.clicked.connect(lambda: ctx.go('reports'))
        buttons.addWidget(report)
        plan = AppButton('Plan release', 'outline')
        def open_plan():
            ctx.release_prefill = (advice['winner'], run_id)
            ctx.go('releases')
        plan.clicked.connect(open_plan)
        buttons.addWidget(plan)
        buttons.addStretch(1)
        info.addSpacing(6)
        info.addLayout(buttons)
        hl.addLayout(info, 1)
        score = vbox(spacing=0)
        score.addWidget(label(f"{advice['score']:.2f}", 70, 700, tracking=-0.08, align=Qt.AlignmentFlag.AlignRight))
        score.addWidget(label('/ 10 weighted', 10, 400, '#aaaaaa', mono=True, upper=True, align=Qt.AlignmentFlag.AlignRight))
        score.addStretch(1)
        hl.addLayout(score)
        self.holder.addWidget(hero)
        self.holder.addSpacing(24)

        model = Panel()
        model.add(panel_title('ML', 'Release readiness', 'Nearest-centroid classification / saved expert averages'))
        model.add(label(release_model.LIMITATION, 12, 400, '#b8b5b1', wrap=True))
        model.lay.addSpacing(16)
        predictions = release_model.classify_run(ctx.conn, run_id)
        for item in predictions:
            card = box('releaseCard', '#190c0e', 'border:1px solid #5b161b; border-radius:6px;')
            cl = vbox(card, (16, 14, 16, 14), 6)
            cl.addWidget(label(item['title'], 16, 700, wrap=True))
            color = {'Release candidate':'#9bc99f', 'Refine before release':'#dda455', 'Rework and reassess':'#ff7578'}.get(item['category'], '#dedbd7')
            cl.addWidget(label(item['category'], 20, 700, color, wrap=True))
            cl.addWidget(label(item['action'], 12, 400, '#dddddd', wrap=True))
            cl.addWidget(label('Weakest: %s · %.1f / 10' % (item['weakest'], item['weakest_score']), 11, 400, '#b8b5b1', wrap=True))
            cl.addSpacing(8)
            for name, value in zip(release_model.NAMES, item['values']):
                cl.addWidget(ScoreBar(name, value))
            cl.addWidget(label('Centroid distances: ' + ' · '.join('%s %.2f' % pair for pair in item['distances'].items()), 10, 400, '#b8b5b1', wrap=True))
            model.add(card)
            model.lay.addSpacing(10)
        if not predictions:
            model.add(label('No complete set of five expert averages for this analysis.', 12, 400, '#b8b5b1', wrap=True))
        self.holder.addWidget(model)
        self.holder.addSpacing(24)

        self.holder.addWidget(self.two_lists(('01', 'Strengths', 'Criteria where the winner scores high.', advice['strengths']),
                                             ('02', 'Weaknesses', 'Criteria that need attention.', advice['weaknesses'])))
        self.holder.addSpacing(24)
        rules = Panel()
        rules.add(panel_title('03', 'Triggered rules (IF–THEN)', 'Rules of the knowledge base that fired in this analysis.'))
        for code, text in advice['rules']:
            row = QWidget()
            rl = hbox(row, (0, 8, 0, 8), 14)
            rl.addWidget(label(code, 10, 700, RED, mono=True), 0, Qt.AlignmentFlag.AlignTop)
            rl.addWidget(label(text, 10, 400, '#cccccc', mono=True, wrap=True), 1)
            rules.add(row)
        self.holder.addWidget(rules)
        self.holder.addSpacing(24)
        improve = [(i['title'], i['text']) for i in advice['improvements']] or [('No improvements required', 'No criterion is below the weakness threshold.')]
        self.holder.addWidget(self.two_lists(('04', 'Improvement suggestions', 'Derived from the weakest criteria.', [{'title': t, 'text': x} for t, x in improve]),
                                             ('05', 'Limitations of the method', 'Read before using the result.', [{'title': 'Rule-based, not a neural network', 'text': advice['limitations']}])))

    def two_lists(self, left, right):
        wrap = QWidget()
        lay = hbox(wrap, spacing=24)
        for num, title, desc, items in (left, right):
            panel = Panel()
            panel.add(panel_title(num, title, desc))
            for item in items:
                block = vbox(spacing=5)
                block.addWidget(label(item['title'], 13, 700, wrap=True))
                block.addWidget(label(item['text'], 10, 400, '#d1ceca', mono=True, wrap=True))
                holder = QWidget()
                holder.setLayout(block)
                panel.add(holder)
                panel.lay.addSpacing(16)
            panel.lay.addStretch(1)
            lay.addWidget(panel, 1)
        return wrap
