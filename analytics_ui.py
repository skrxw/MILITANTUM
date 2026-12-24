"""Analytics: статистика и диаграммы по реальным сохранённым расчётам (SQLite)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QTableWidget, QWidget

import analytics
from i18n import tr
from design import (RED, WHITE, AppButton, BarChart, RadarChart, DashPage, DonutChart, EmptyState, Panel, Select, StatStrip,
                    DONUT_COLORS, fit_table_height, hbox, header_labels, label, mono_label, page_head, panel_title,
                    style_table, table_item, vbox)
from shell_ui import ElideLabel, clear_layout

PERIODS = {'All analyses': None, 'Last 5 analyses': 5, 'Last 10 analyses': 10}


def legend_item(color, text):
    row = QWidget()
    lay = hbox(row, spacing=8)
    swatch = QWidget()
    swatch.setFixedSize(10, 10)
    swatch.setStyleSheet(f'background:{color};')
    lay.addWidget(swatch)
    lay.addWidget(mono_label(text, 9, '#aaaaaa'))
    return row


class AnalyticsPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.period = Select(list(PERIODS), minimum_width=210)
        self.add(page_head('Insights / Real data', 'Analytics', 'Statistics calculated from your saved expert analyses.', self.period))
        self.period.currentIndexChanged.connect(self.refresh)
        self.stats = StatStrip([('00', 'Analyses run'), ('—', 'Average winning score'), ('—', 'Best winning score'), ('—', 'Most frequent winner')])
        self.add(self.stats)
        self.empty = EmptyState('No analyses yet', 'Run an expert analysis and its statistics will appear here.', 'Run expert analysis', lambda: ctx.go('expert'))
        self.add(self.empty)
        self.content = QWidget()
        cl = vbox(self.content)
        cl.addSpacing(24)
        row1 = QWidget()
        r1 = hbox(row1, spacing=24)
        p1 = Panel()
        p1.add(panel_title('01', 'Winning score per analysis', 'Weighted score of the winner, scale 0–10.'))
        self.bars = BarChart(320)
        p1.add(self.bars)
        p1.lay.addSpacing(10)
        legend = QWidget()
        ll = hbox(legend, spacing=22)
        ll.addWidget(legend_item(RED, 'Weighted score'))
        ll.addWidget(legend_item('#532124', 'Scale to 10'))
        ll.addStretch(1)
        p1.add(legend)
        p2 = Panel()
        p2.add(panel_title('02', 'Winner distribution', 'How often each track took first place.'))
        self.donut = DonutChart(210)
        p2.add(self.donut, 0, Qt.AlignmentFlag.AlignHCenter)
        p2.lay.addSpacing(18)
        self.legend_holder = QWidget()
        self.legend_layout = vbox(self.legend_holder, spacing=8)
        p2.add(self.legend_holder)
        p2.lay.addStretch(1)
        r1.addWidget(p1, 3)
        r1.addWidget(p2, 2)
        cl.addWidget(row1)
        cl.addSpacing(24)
        row2 = QWidget()
        r2 = hbox(row2, spacing=24)
        p3 = Panel()
        self.criteria_title = panel_title('03', 'Criteria profile', 'Winner against the average of all compared tracks.')
        p3.add(self.criteria_title)
        self.criteria_chart = RadarChart()
        p3.add(self.criteria_chart)
        p3.lay.addSpacing(10)
        legend2 = QWidget()
        l2 = hbox(legend2, spacing=22)
        l2.addWidget(legend_item(RED, 'Winner'))
        l2.addWidget(legend_item('#9b9a96', 'Average of candidates'))
        l2.addStretch(1)
        p3.add(legend2)
        p4 = Panel()
        p4.add(panel_title('04', 'Track results', 'Aggregated over the selected analyses.'))
        self.table = QTableWidget(0, 6)
        style_table(self.table, 52)
        header_labels(self.table, ['Track', 'Analyses', 'Avg score', 'Best', 'Wins', 'Win rate'], stretch={0})
        p4.add(self.table)
        r2.addWidget(p3, 1)
        r2.addWidget(p4, 2)
        cl.addWidget(row2)
        self.add(self.content)

    def refresh(self, *args):
        conn = self.ctx.conn
        limit = PERIODS[self.period.currentText()]
        s = analytics.summary(conn, limit)
        has = s['runs'] > 0
        self.empty.setVisible(not has)
        self.content.setVisible(has)
        if not has:
            self.stats.set_values([('00', 'Analyses run'), ('—', 'Average winning score'), ('—', 'Best winning score'), ('—', 'Most frequent winner')])
            return
        self.stats.set_values([(f"{s['runs']:02d}", 'Analyses run'), (f"{s['avg_winning']:.2f}", 'Average winning score'),
                               (f"{s['max_winning']:.2f}", 'Best winning score'),
                               (f"{s['best_wins']:02d}", f"Wins: {s['best_track']}")])
        series = analytics.run_series(conn, limit or 12)
        self.bars.set_data([f'#{r[0]}' for r in series], [('Score', RED, [r[3] for r in series])], 10, track=True)
        dist = analytics.wins_distribution(conn, limit)
        total = sum(n for _, n in dist)
        self.donut.set_data(dist, f'{total:02d}', 'wins')
        clear_layout(self.legend_layout)
        for i, (title, wins) in enumerate(dist):
            row = QWidget()
            rl = hbox(row, spacing=10)
            rl.addWidget(legend_item(DONUT_COLORS[i % len(DONUT_COLORS)], ''))
            rl.addWidget(label(title, 13, 500, '#dedbd7', wrap=True), 1)
            rl.addWidget(label(f'{100 * wins / total:.0f}% · {wins}', 10, 400, WHITE, mono=True))
            self.legend_layout.addWidget(row)
        run_id, profile = analytics.criteria_profile(conn)
        self.criteria_chart.set_data(profile)
        self.criteria_title.desc.setText(tr(f'ANALYSIS #{run_id}: WINNER AGAINST THE AVERAGE OF ALL COMPARED TRACKS.'))
        stats = analytics.track_stats(conn, limit)
        self.table.setRowCount(len(stats))
        for i, t in enumerate(stats):
            values = [t['title'], t['analyses'], f"{t['avg']:.2f}", f"{t['best']:.2f}", t['wins'], f"{t['win_rate']:.0f}%"]
            for j, v in enumerate(values):
                self.table.setItem(i, j, table_item(v, '#ffffff' if j == 0 else None, bold=(j == 0)))
        fit_table_height(self.table)
