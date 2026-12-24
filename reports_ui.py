"""Reports: предпросмотр отчёта, экспорт в TXT/CSV через диалог сохранения и реальная отправка по SMTP."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QWidget

import accounts
import expert_db as db
import mail_service
import reports
from i18n import tr
from design import (RED, WHITE, AppButton, DashPage, EmptyState, ErrorBanner, FormField, Panel, Select, hbox, label,
                    message_box, mono_label, page_head, panel_title, vbox)
from shell_ui import clear_layout

FORMATS = ['TXT', 'CSV', 'PDF']


class ReportsPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.run_ids = []
        self.run_select = Select(minimum_width=230)
        self.run_select.currentIndexChanged.connect(self.pick_run)
        self.add(page_head('Output / Export and share', 'Reports', 'Preview a report, save it to a file or send it by email.', self.run_select))
        self.empty = EmptyState('No report available', 'Run an expert analysis first. A report is built from its saved results.',
                                'Run expert analysis', lambda: ctx.go('expert'))
        self.add(self.empty)
        self.content = QWidget()
        row = hbox(self.content, spacing=24)
        self.preview_panel = Panel()
        self.preview_panel.add(panel_title('01', 'Report preview', 'Exactly what the exported file will contain.'))
        self.preview = vbox()
        self.preview_panel.lay.addLayout(self.preview)
        side = QWidget()
        sl = vbox(side, spacing=24)
        export = Panel()
        export.add(panel_title('02', 'Export', 'Save the report to your computer.'))
        self.fmt = Select(FORMATS, minimum_width=120)
        export.add(mono_label('File format', 9, '#aaaaaa'))
        export.lay.addSpacing(6)
        export.add(self.fmt)
        export.lay.addSpacing(16)
        save = AppButton('Save to file', 'primary', 'arrow')
        save.clicked.connect(self.save_file)
        export.add(save)
        mail = Panel()
        mail.add(panel_title('03', 'Send by email', 'The report is sent as an attachment through your SMTP account.'))
        self.mail_status = mono_label('', 9, '#aaaaaa', wrap=True)
        mail.add(self.mail_status)
        mail.lay.addSpacing(14)
        self.recipient = FormField('Recipient email', placeholder='name@example.com')
        mail.add(self.recipient)
        self.error = ErrorBanner()
        mail.add(self.error)
        mail.lay.addSpacing(10)
        self.send_btn = AppButton('Send report', 'outline')
        self.send_btn.clicked.connect(self.send_mail)
        mail.add(self.send_btn)
        sl.addWidget(export)
        sl.addWidget(mail)
        sl.addStretch(1)
        row.addWidget(self.preview_panel, 3)
        row.addWidget(side, 2)
        self.add(self.content)

    # --- данные ---------------------------------------------------------
    def refresh(self):
        runs = db.get_runs(self.ctx.conn)
        self.run_ids = [r['id'] for r in runs]
        self.run_select.blockSignals(True)
        self.run_select.clear()
        self.run_select.addItems([f"Analysis #{r['id']}" for r in runs] or ['No analyses'])
        target = self.ctx.selected_run_id if self.ctx.selected_run_id in self.run_ids else (self.run_ids[0] if self.run_ids else None)
        if target is not None:
            self.run_select.setCurrentIndex(self.run_ids.index(target))
        self.run_select.blockSignals(False)
        self.run_select.setEnabled(bool(runs))
        has = bool(runs)
        self.empty.setVisible(not has)
        self.content.setVisible(has)
        self.mail_status.setText(tr(mail_service.status_text()))
        user = self.ctx.user
        if user and not self.recipient.text():
            self.recipient.setText(user['email'])
        self.error.clear()
        self.render(target)

    def pick_run(self, index):
        if 0 <= index < len(self.run_ids):
            self.ctx.selected_run_id = self.run_ids[index]
            self.render(self.run_ids[index])

    def current_id(self):
        i = self.run_select.currentIndex()
        return self.run_ids[i] if 0 <= i < len(self.run_ids) else None

    def author(self):
        return self.ctx.display_name if not self.ctx.is_guest else None

    def render(self, run_id):
        clear_layout(self.preview)
        if run_id is None:
            return
        try:
            r = reports.build_report(self.ctx.conn, run_id, self.author())
        except ValueError as exc:
            self.preview.addWidget(label(str(exc), 11, 400, '#e9868c', mono=True, wrap=True))
            return
        p = self.preview
        p.addWidget(mono_label(f"MILITANTUM / {tr('Expert system report')} / {tr('Analysis #%s' % r['run_id'])}", 9, '#d25c64', wrap=True))
        p.addSpacing(10)
        p.addWidget(label(r['winner']['title'], 30, 800, upper=True, tracking=-0.05, wrap=True))
        p.addWidget(mono_label(f"{tr('Recommended lead single')} · {r['winner']['total']:.2f} / 10 · {r['date_text']}", 10, '#aaaaaa', wrap=True))
        if r['author']:
            p.addWidget(mono_label(f"Prepared for: {r['author']}", 12, '#aaaaaa'))
        p.addSpacing(18)
        p.addWidget(label(r['summary'], 14, 400, '#e2dfdc', wrap=True))
        p.addSpacing(20)
        p.addWidget(mono_label('Criterion weights', 9, '#aaaaaa'))
        p.addSpacing(6)
        p.addWidget(label('  ·  '.join(f"{tr(c['name'])} {c['weight'] * 100:.0f}%" for c in r['criteria']), 13, 400, WHITE, wrap=True))
        p.addSpacing(20)
        p.addWidget(mono_label('Ranking', 9, '#aaaaaa'))
        p.addSpacing(6)
        for t in r['ranking']:
            line = QWidget()
            ll = hbox(line, (0, 7, 0, 7), 12)
            first = t['rank'] == 1
            ll.addWidget(label(f"{t['rank']:02d}", 10, 700, RED if first else '#777777', mono=True))
            ll.addWidget(label(t['title'], 12, 700 if first else 400, WHITE if first else '#cccccc', wrap=True), 1)
            ll.addWidget(label(f"{t['total']:.2f}", 11, 700, WHITE, mono=True))
            p.addWidget(line)
        p.addSpacing(20)
        p.addWidget(mono_label('Final recommendation', 9, '#aaaaaa'))
        p.addSpacing(6)
        p.addWidget(label(r['recommendation'], 14, 400, '#e2dfdc', wrap=True))
        p.addSpacing(20)
        p.addWidget(mono_label('Release readiness (local ML)', 9, '#aaaaaa'))
        for item in r['ml']:
            p.addWidget(label(f"{item['title']} — {tr(item['category'])}", 12, 600, '#ff7578', wrap=True))
        p.addSpacing(14)
        p.addWidget(mono_label('Limitations', 9, '#aaaaaa'))
        p.addSpacing(6)
        p.addWidget(label(r['limitations'], 13, 400, '#c4c1be', wrap=True))

    # --- действия -------------------------------------------------------
    def save_file(self):
        run_id = self.current_id()
        if run_id is None:
            return
        fmt = self.fmt.currentText()
        default = str(Path.home() / f'militantum_analysis_{run_id}.{fmt.lower()}')
        flt = {'CSV':'CSV files (*.csv)', 'PDF':'PDF files (*.pdf)', 'TXT':'Text files (*.txt)'}[fmt]
        path, _ = QFileDialog.getSaveFileName(self, 'Save report', default, flt)
        if not path:
            return                                    # пользователь отменил диалог
        if not path.lower().endswith('.' + fmt.lower()):
            path += '.' + fmt.lower()
        try:
            reports.export(self.ctx.conn, run_id, path, self.author())
        except (OSError, ValueError) as exc:
            message_box(self.window(), 'Export failed', f'The report could not be saved: {exc}')
            return
        self.ctx.log(f'Exported report #{run_id} as {fmt}')
        self.ctx.notify(f'Report saved: {Path(path).name}')

    def send_mail(self):
        run_id = self.current_id()
        if run_id is None:
            return
        self.error.clear()
        recipient = self.recipient.text().strip()
        if not accounts.valid_email(recipient):
            self.error.show_error('Enter a valid recipient email address.')
            return
        if not mail_service.is_configured():
            self.error.show_error(mail_service.NOT_CONFIGURED)
            return
        fmt = self.fmt.currentText()
        self.send_btn.setEnabled(False)
        self.send_btn.setText(tr('SENDING…'))
        self.send_btn.repaint()
        try:
            text = reports.report_text(self.ctx.conn, run_id, self.author())
            mail_service.send_email(recipient, f'MILITANTUM — expert analysis #{run_id}', text,
                                    reports.attachment(self.ctx.conn, run_id, fmt, self.author()))
        except ValueError as exc:
            self.error.show_error(str(exc))
        else:
            self.ctx.log(f'Emailed report #{run_id} to {recipient}')
            self.ctx.notify(f'Report sent to {recipient}')
        finally:
            self.send_btn.setEnabled(True)
            self.send_btn.setText(tr('SEND REPORT'))
