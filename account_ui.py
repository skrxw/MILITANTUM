"""Вход, регистрация, восстановление пароля, профиль и настройки (интерфейс аккаунта)."""
from datetime import datetime

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor
from i18n import tr
from PySide6.QtWidgets import QCheckBox, QFrame, QSizePolicy, QTextEdit, QWidget, QBoxLayout, QFileDialog

import expert_db
import library_db
import mail_service
import user_tools
import accounts
from pathlib import Path
from design import (BLACK, RED, VIEW, WHITE, AppButton, CoverImage, DashPage, DisplayText, ErrorBanner, FormField,
                    Panel, Wordmark, box, data_row, eyebrow, hbox, icon_button, label, make_font, mono_label,
                    page_head, panel_title, vbox)


def fmt_date(iso, pattern='%d %b %Y, %H:%M'):
    try:
        return datetime.fromisoformat(iso).strftime(pattern)
    except (TypeError, ValueError):
        return '—'


def two_fields(a, b):
    row = QWidget()
    lay = hbox(row, spacing=24)
    lay.addWidget(a, 1)
    lay.addWidget(b, 1)
    return row


def masked(email):
    name, _, domain = email.partition('@')
    return (name[:1] + '••••' if name else '••••') + '@' + domain


class AuthPage(QWidget):
    """Экран входа / регистрации / восстановления пароля: слева фото, справа форма (как auth-page)."""

    def __init__(self, ctx, kind):
        super().__init__()
        self.ctx, self.kind, self.step = ctx, kind, 0
        self.settings = QSettings('MILITANTUM', 'MILITANTUM')
        root = hbox(self)

        # --- левая часть: изображение и заголовок
        self.visual = CoverImage('hero_clean.jpg', anchor=(0.4, 0.5), shade=QColor(0, 0, 0, 77))
        vl = vbox(self.visual, (35, 35, 35, 35))
        mark = Wordmark(WHITE, 18)
        mark.clicked.connect(lambda: ctx.go('home'))
        vl.addWidget(mark, 0, Qt.AlignmentFlag.AlignLeft)
        vl.addStretch(1)
        vl.addWidget(eyebrow('PRIVATE ARTIST SYSTEM / SECURE ACCESS', '#e0e0e0'))
        vl.addSpacing(25)
        self.big_title = DisplayText('', 8.6, 70, 130, tracking=-0.1, lh=0.72, accent='.')
        vl.addWidget(self.big_title)
        vl.addSpacing(25)
        vl.addWidget(label('Sound survives where memory fails.', 10, 400, WHITE, mono=True, upper=True))
        vl.addStretch(1)
        vl.addWidget(label('©2026 / MILITANTUM ARCHIVE', 10, 400, '#dddddd', mono=True, upper=True))
        root.addWidget(self.visual, 55)

        # --- правая часть: форма на светлом фоне
        side = box('authSide', '#e9e8e4')
        sl = vbox(side, (50, 30, 50, 50))
        top = hbox()
        top.addStretch(1)
        close = icon_button('close', 'Back to home', 'rowicon', '#111111')
        close.clicked.connect(lambda: ctx.go('home'))
        top.addWidget(close)
        sl.addLayout(top)
        sl.addStretch(1)
        form = QWidget()
        form.setMaximumWidth(450)
        fl = vbox(form)
        self.index = label('', 10, 400, RED, mono=True)
        self.heading = DisplayText('', None, 30, 50, px=50, weight=800, tracking=-0.065, lh=1.0, color='#111111')
        self.sub = label('', 12, 400, '#666666', mono=True, wrap=True)
        fl.addWidget(self.index)
        fl.addSpacing(10)
        fl.addWidget(self.heading)
        fl.addSpacing(8)
        fl.addWidget(self.sub)
        fl.addSpacing(30)
        self.name = FormField('Full name', placeholder='Your name', tone='light', maxlen=100)
        self.email = FormField('Email address', placeholder='name@email.com', tone='light')
        self.code = FormField('6-digit code', placeholder='000000', tone='light', maxlen=6)
        self.password = FormField('Password', True, 'At least 8 characters', tone='light', maxlen=128)
        self.confirm = FormField('Confirm password', True, 'Repeat password', tone='light', maxlen=128)
        self.password_hint = label('', 12, 500, '#555555', wrap=True)
        self.password.edit.textChanged.connect(self.update_strength)
        for w in (self.name, self.email, self.code, self.password, self.confirm):
            fl.addWidget(w)
        fl.addWidget(self.password_hint)
        self.error = ErrorBanner()
        fl.addWidget(self.error)
        fl.addSpacing(8)
        meta = QWidget()
        ml = hbox(meta, (0, 0, 0, 22))
        self.remember = QCheckBox(tr('Remember email'))
        self.remember.setProperty('tone', 'light')
        self.remember.setFont(make_font(14, 400))
        self.forgot = AppButton('Forgot password?', 'text', tone='light')
        self.forgot.clicked.connect(lambda: ctx.go('recovery'))
        self.resend = AppButton('Resend code', 'text', tone='light')
        self.resend.clicked.connect(self.resend_code)
        ml.addWidget(self.remember)
        ml.addStretch(1)
        ml.addWidget(self.forgot)
        ml.addWidget(self.resend)
        fl.addWidget(meta)
        self.submit_button = AppButton('', 'primary', 'arrow')
        self.submit_button.clicked.connect(self.submit)
        fl.addWidget(self.submit_button)
        fl.addSpacing(24)
        switch = QWidget()
        sw = hbox(switch)
        sw.addStretch(1)
        self.switch_text = label('', 10, 400, '#111111', mono=True)
        self.switch_button = AppButton('', 'text', tone='light')
        self.switch_button.clicked.connect(self.switch)
        sw.addWidget(self.switch_text)
        sw.addSpacing(6)
        sw.addWidget(self.switch_button)
        sw.addStretch(1)
        fl.addWidget(switch)
        form.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        form_row = hbox()                       # растягивающие отступы по бокам центрируют форму и дают ей до 450px
        form_row.addStretch(1)
        form_row.addWidget(form, 100)
        form_row.addStretch(1)
        sl.addLayout(form_row)
        sl.addStretch(1)
        root.addWidget(side, 45)
        for edit in (self.email.edit, self.code.edit, self.password.edit, self.confirm.edit, self.name.edit):
            edit.returnPressed.connect(self.submit)
        self.apply_step()

    # --- вид формы в зависимости от режима и шага
    def apply_step(self):
        kind, step = self.kind, self.step
        titles = {'signin': ('ENTER THE', 'ARCHIVE.'), 'signup': ('CREATE', 'IDENTITY.')}
        titles['recovery'] = [('RECOVER', 'ACCESS.'), ('ENTER', 'THE CODE.'), ('NEW', 'PASSWORD.')][step] if kind == 'recovery' else None
        t = titles[kind]
        self.big_title.set_text(f'{t[0]}\n{t[1]}')
        self.index.setText(tr({'signin': '01', 'signup': '02', 'recovery': '03'}[kind] + ' / ACCESS'))
        heading = {'signin': 'Sign in', 'signup': 'Create account'}
        heading['recovery'] = ['Password recovery', 'Confirm your code', 'Set new password'][step]
        self.heading.set_text(heading[kind])
        if kind == 'recovery' and step == 1:
            sub = f'Enter the code sent to {masked(self.email.text().strip().lower())}.'
        else:
            sub = {'signin': 'Use your registered account credentials.', 'signup': 'Join the private MILITANTUM workspace.',
                   'recovery': ['We will send a six-digit code to your email.', '', 'Create a strong password for your account.']}[kind]
            sub = sub[step] if kind == 'recovery' else sub
        self.sub.setText(tr(sub))
        recovery = kind == 'recovery'
        self.name.setVisible(kind == 'signup')
        self.email.setVisible(kind != 'recovery' or step == 0)
        self.code.setVisible(recovery and step == 1)
        self.password.setVisible(kind in ('signin', 'signup') or (recovery and step == 2))
        self.password.caption.setText(tr('NEW PASSWORD' if recovery else 'PASSWORD'))
        self.confirm.setVisible(kind == 'signup' or (recovery and step == 2))
        self.password_hint.setVisible(kind == 'signup' or (recovery and step == 2))
        self.update_strength(self.password.text())
        if recovery:
            self.index.setText(tr(f'RECOVERY / STEP {step+1} OF 3'))
        self.remember.setVisible(kind == 'signin')
        self.forgot.setVisible(kind == 'signin')
        self.resend.setVisible(recovery and step == 1)
        button = {'signin': 'Sign in', 'signup': 'Create account'}
        button['recovery'] = ['Send verification code', 'Verify code', 'Save new password'][step]
        self.submit_button.setText(tr(button[kind]).upper())
        self.switch_text.setText(tr('New to the system?' if kind == 'signin' else 'Already registered?'))
        self.switch_button.setText(tr('Create account' if kind == 'signin' else 'Sign in').upper())
        self.error.clear()

    def update_strength(self, password):
        text, color = user_tools.password_feedback(password)
        # Bright form: use darker equivalent colors for readable contrast.
        colors = {'#ff7578':'#a91523', '#dda455':'#795100', '#9bc99f':'#315e39', '#a6a29e':'#555555'}
        self.password_hint.setText(tr(text))
        self.password_hint.setStyleSheet(f'color:{colors.get(color, "#555555")};background:transparent;')

    def refresh(self):
        self.step = 0
        for w in (self.name, self.code, self.password, self.confirm):
            w.clear()
        if self.kind == 'signin':
            saved = self.settings.value('remember_email', '', str)
            self.email.setText(saved)
            self.remember.setChecked(bool(saved))
        elif self.kind == 'recovery' and not self.email.text():
            pass
        self.apply_step()

    def switch(self):
        self.ctx.go('signup' if self.kind == 'signin' else 'signin')

    # --- действия
    def submit(self):
        self.error.clear()
        try:
            getattr(self, f'do_{self.kind}')()
        except Exception as exc:           # любые ошибки проверки данных/БД показываем в форме
            self.error.show_error(str(exc))

    def do_signin(self):
        uid = self.ctx.accounts.login(self.email.text(), self.password.text())
        if self.remember.isChecked():
            self.settings.setValue('remember_email', self.email.text().strip().lower())
        else:
            self.settings.remove('remember_email')
        self.password.clear()
        self.ctx.login(uid)
        self.ctx.notify('Welcome back to MILITANTUM')

    def do_signup(self):
        uid = self.ctx.accounts.register(self.name.text(), self.email.text(), self.password.text(), self.confirm.text())
        self.password.clear()
        self.confirm.clear()
        self.ctx.login(uid)
        self.ctx.notify('Account successfully created')

    def send_code(self):
        mail_service.ensure_configured()              # без настроенной почты письмо не отправить
        self.ctx.accounts.request_reset(self.email.text(), mail_service.send_email)

    def resend_code(self):
        self.error.clear()
        try:
            self.send_code()
            self.ctx.notify('Verification code sent')
        except Exception as exc:
            self.error.show_error(str(exc))

    def do_recovery(self):
        accounts = self.ctx.accounts
        if self.step == 0:
            self.send_code()
            self.step = 1
            self.apply_step()
            self.ctx.notify('If the account exists, a verification code was sent')
        elif self.step == 1:
            accounts.verify_reset_code(self.email.text(), self.code.text())
            self.step = 2
            self.apply_step()
            self.ctx.notify('Code confirmed')
        else:
            accounts.reset(self.email.text(), self.code.text(), self.password.text(), self.confirm.text())
            self.password.clear()
            self.confirm.clear()
            self.ctx.notify('Password successfully changed')
            self.ctx.go('signin')


# --- Profile ----------------------------------------------------------------------------------------------------
class ProfilePage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.editing = False
        self.edit_button = AppButton('Edit profile', 'outline', 'edit', trailing=False)
        self.edit_button.clicked.connect(self.toggle_edit)
        self.add(page_head('Account / Identity', 'Profile', 'Personal details and system access.', self.edit_button))
        self.card_holder = vbox()
        self.add_layout(self.card_holder)
        self.gap(24)
        zone = box('dangerZone', '#190d0e', 'border:1px solid #471e21;')
        zl = hbox(zone, (26, 26, 26, 26), 20)
        text = vbox(spacing=8)
        text.addWidget(label('SESSION CONTROL', 8, 400, '#9c4b50', mono=True))
        text.addWidget(label('End current session', 17, 700))
        text.addWidget(mono_label('You will need to sign in again to access your workspace.', 9, MUTED_TEXT, wrap=True))
        out = AppButton('Sign out', 'danger', 'logout', trailing=False)
        out.clicked.connect(ctx.logout)
        zl.addLayout(text, 1)
        zl.addWidget(out)
        self.add(zone)

    def add_layout(self, layout):
        self.col.addLayout(layout)

    def toggle_edit(self):
        self.editing = not self.editing
        self.render()

    def refresh(self):
        self.editing = False
        self.render()

    def render(self):
        from shell_ui import clear_layout
        clear_layout(self.card_holder)
        user = self.ctx.user
        if user is None:
            return
        self.edit_button.setText(tr('CANCEL' if self.editing else 'EDIT PROFILE'))
        card = box('profileCard', border='border:1px solid #383838;')
        card.setMinimumHeight(300)
        cl = hbox(card)
        portrait = box('portrait', '#4e080d', 'border:0;')
        pl = vbox(portrait)
        pl.addStretch(1)
        pl.addWidget(label(self.ctx.initials, 72, 900, tracking=-0.08, align=Qt.AlignmentFlag.AlignCenter))
        tag = label('MEMBER', 8, 400, mono=True, tracking=0.1, align=Qt.AlignmentFlag.AlignCenter)
        tag.setStyleSheet('color:white;border:1px solid white;padding:5px 8px;background:transparent;')
        pl.addWidget(tag, 0, Qt.AlignmentFlag.AlignHCenter)
        pl.addStretch(1)
        portrait.setFixedWidth(190)
        cl.addWidget(portrait)

        name_box = box('profileName', border='border:0;border-right:1px solid #383838;')
        nl = vbox(name_box, (26, 28, 26, 28))
        nl.addWidget(label(f'ACCOUNT / {user["id"]:03d}', 12, 400, '#aaaaaa', mono=True))
        nl.addStretch(1)
        nl.addWidget(label(user['name'], 34, 800, tracking=-0.06, upper=True, wrap=True))
        nl.addSpacing(16)
        nl.addWidget(label('Member since ' + fmt_date(user['created_at'], '%B %Y'), 12, 400, '#aaaaaa', mono=True))
        cl.addWidget(name_box, 10)

        data = QWidget()
        dl = vbox(data, (26, 28, 26, 28))
        dl.addStretch(1)
        if self.editing:
            self.name_field = FormField('Full name', text=user['name'], maxlen=100)
            self.bio_label = label('ABOUT', 9, 500, mono=True)
            self.bio = QTextEdit()
            self.bio.setProperty('kind', 'field')
            self.bio.setFont(make_font(15))
            self.bio.setPlainText(user['bio'])
            self.bio.setMinimumHeight(110)
            self.error = ErrorBanner()
            save = AppButton('Save changes')
            save.clicked.connect(self.save)
            dl.addWidget(self.name_field)
            dl.addWidget(self.bio_label)
            dl.addSpacing(4)
            dl.addWidget(self.bio)
            dl.addSpacing(12)
            dl.addWidget(self.error)
            dl.addSpacing(12)
            dl.addWidget(save, 0, Qt.AlignmentFlag.AlignLeft)
        else:
            conn = self.ctx.conn
            dl.addWidget(data_row('Email', user['email']))
            dl.addWidget(data_row('About', user['bio'] or '—'))
            dl.addWidget(data_row('Last access', fmt_date(user['last_login'])))
            dl.addWidget(data_row('Tracks in catalogue', str(len(library_db.list_tracks(conn)))))
            dl.addWidget(data_row('Analyses run', str(len(expert_db.get_runs(conn)))))
        dl.addStretch(1)
        cl.addWidget(data, 12)
        self.card_holder.addWidget(card)

    def save(self):
        try:
            self.ctx.accounts.update(self.ctx.user_id, self.name_field.text(), self.bio.toPlainText())
        except Exception as exc:
            self.error.show_error(str(exc))
            return
        self.editing = False
        self.ctx.user_changed()
        self.render()
        self.ctx.notify('Profile changes saved')


MUTED_TEXT = '#a6a29e'


# --- Settings ---------------------------------------------------------------------------------------------------
class SettingsPage(DashPage):
    def __init__(self, ctx):
        super().__init__(ctx)
        self.add(page_head('Account / Configuration', 'Settings', 'Manage identity, security and email.'))

        # 01 Personal details
        p1 = Panel()
        p1.add(panel_title('01', 'Personal details', 'Update the information attached to your account.'))
        self.name = FormField('Full name', maxlen=100)
        self.email = FormField('Email address', readonly=True)
        self.bio_caption = label('ABOUT', 9, 500, mono=True)
        self.bio = QTextEdit()
        self.bio.setProperty('kind', 'field')
        self.bio.setFont(make_font(15))
        self.bio.setMinimumHeight(105)
        self.err1 = ErrorBanner()
        save = AppButton('Save details')
        save.clicked.connect(self.save_details)
        for w in (self.name, self.email, self.bio_caption):
            p1.add(w)
        p1.add(self.bio)
        p1.lay.addSpacing(14)
        p1.add(self.err1)
        p1.lay.addSpacing(14)
        p1.add(save, 0, Qt.AlignmentFlag.AlignLeft)
        row = QWidget()
        self.settings_row = QBoxLayout(QBoxLayout.Direction.LeftToRight, row)
        self.settings_row.setContentsMargins(0,0,0,0)
        self.settings_row.setSpacing(20)
        self.settings_row.addWidget(p1,1)

        # 02 Password
        p2 = Panel()
        p2.add(panel_title('02', 'Change password', 'Use 8 to 128 characters.'))
        self.old = FormField('Current password', True, 'Current password', maxlen=128)
        self.new = FormField('New password', True, 'New password', maxlen=128)
        self.confirm = FormField('Confirm password', True, 'Repeat password', maxlen=128)
        self.err2 = ErrorBanner()
        change = AppButton('Update password')
        change.clicked.connect(self.change_password)
        p2.add(self.old)
        p2.add(self.new)
        p2.add(self.confirm)
        p2.add(self.err2)
        p2.lay.addSpacing(14)
        p2.add(change, 0, Qt.AlignmentFlag.AlignLeft)
        self.settings_row.addWidget(p2,1)
        self.add(row)
        self.gap(20)
        VIEW.changed.connect(self.reflow_settings)
        self.reflow_settings()

        # 03 Email service
        p3 = Panel()
        p3.add(panel_title('03', 'Email service', 'SMTP settings are read from the environment or the .env file.'))
        self.mail_status = label('', 11, 700, wrap=True)
        p3.add(self.mail_status)
        p3.lay.addSpacing(8)
        p3.add(mono_label('Reports and recovery codes are sent through this account. The password is never shown or stored in code.', 9, MUTED_TEXT, wrap=True))
        p3.lay.addSpacing(16)
        self.smtp_host = FormField('SMTP host', placeholder='smtp.gmail.com')
        self.smtp_port = FormField('Port', placeholder='465', maxlen=5)
        self.smtp_user = FormField('Sender email', placeholder='name@example.com')
        self.smtp_password = FormField('App password', True, 'Enter password locally', maxlen=254)
        p3.add(two_fields(self.smtp_host, self.smtp_port))
        p3.add(self.smtp_user)
        p3.add(self.smtp_password)
        p3.add(label('Use a provider-generated app password. Stored locally in .env, excluded from Git. Never include this file in submission.', 12, 400, '#b8b5b1', wrap=True))
        save_mail = AppButton('Save email settings')
        save_mail.clicked.connect(self.save_mail_settings)
        p3.add(save_mail, 0, Qt.AlignmentFlag.AlignLeft)
        p3.lay.addSpacing(14)
        self.err3 = ErrorBanner()
        p3.add(self.err3)
        p3.lay.addSpacing(14)
        self.test_mail = AppButton('Send test email', 'outline', 'mail', trailing=False)
        self.test_mail.clicked.connect(self.send_test)
        p3.add(self.test_mail, 0, Qt.AlignmentFlag.AlignLeft)
        self.add(p3)
        self.gap(20)
        backup = Panel()
        backup.add(panel_title('04', 'Database backup', 'Save a private ZIP of consistent SQLite snapshots.'))
        backup.add(label('Contains account hashes and personal records. Never upload this backup to a public GitHub repository.', 12, 400, '#b8b5b1', wrap=True))
        button = AppButton('Save backup', 'outline')
        button.clicked.connect(self.backup)
        backup.add(button, 0, Qt.AlignmentFlag.AlignLeft)
        backup.lay.addSpacing(16)
        self.daily_backup = QCheckBox(tr('Automatically back up once per day on sign-in'))
        self.daily_backup.setFont(make_font(15))
        self.daily_backup.setChecked(QSettings('MILITANTUM','MILITANTUM').value('daily_backup',False,bool))
        self.daily_backup.toggled.connect(self.toggle_daily_backup)
        backup.add(self.daily_backup)
        backup.add(label('Opt-in · saved under data/private_backups, excluded from Git.', 12, 400, '#b8b5b1', wrap=True))
        self.add(backup)
        self.gap(20)
        language = Panel()
        language.add(panel_title('05', 'Interface language', 'Choose your preferred interface language.'))
        switch = AppButton('RU / EN', 'outline')
        switch.clicked.connect(ctx.window.switch_language)
        language.add(switch, 0, Qt.AlignmentFlag.AlignLeft)
        self.add(language)

    def reflow_settings(self):
        self.settings_row.setDirection(QBoxLayout.Direction.LeftToRight if VIEW.w >= 1350 else QBoxLayout.Direction.TopToBottom)

    def save_mail_settings(self):
        self.err3.clear()
        try:
            user_tools.write_smtp_config(mail_service.ENV_FILE, self.smtp_host.text(), self.smtp_port.text(),
                                         self.smtp_user.text(), self.smtp_password.text())
        except (ValueError, OSError) as exc:
            self.err3.show_error(str(exc))
            return
        self.smtp_password.clear()
        self.mail_status.setText(tr(mail_service.status_text()))
        self.ctx.notify('Local email settings saved. Send a test email to verify.')

    def toggle_daily_backup(self, enabled):
        QSettings('MILITANTUM','MILITANTUM').setValue('daily_backup', enabled)
        if enabled:
            try:
                user_tools.daily_backup(accounts.DATA)
            except Exception as exc:
                self.ctx.notify('Automatic backup failed: ' + str(exc), 'error')

    def backup(self):
        filename, _ = QFileDialog.getSaveFileName(self, 'Save private backup', str(Path.home() / 'militantum_backup.zip'), 'ZIP (*.zip)')
        if not filename:
            return
        if not filename.lower().endswith('.zip'):
            filename += '.zip'
        try:
            user_tools.backup_databases(accounts.DATA, filename)
        except Exception as exc:
            self.ctx.notify(str(exc), 'error')
            return
        self.ctx.notify('Private database backup saved')

    def refresh(self):
        user = self.ctx.user
        if user is None:
            return
        self.name.setText(user['name'])
        self.email.setText(user['email'])
        self.bio.setPlainText(user['bio'])
        for banner in (self.err1, self.err2, self.err3):
            banner.clear()
        for field in (self.old, self.new, self.confirm):
            field.clear()
        self.mail_status.setText(tr(mail_service.status_text()))
        smtp = mail_service.settings()
        self.smtp_host.setText(smtp['host'] or 'smtp.gmail.com')
        self.smtp_port.setText(smtp['port'])
        self.smtp_user.setText(smtp['user'] or user['email'])
        self.smtp_password.clear()

    def save_details(self):
        self.err1.clear()
        try:
            self.ctx.accounts.update(self.ctx.user_id, self.name.text(), self.bio.toPlainText())
        except Exception as exc:
            self.err1.show_error(str(exc))
            return
        self.ctx.user_changed()
        self.ctx.notify('Personal details updated')

    def change_password(self):
        self.err2.clear()
        try:
            self.ctx.accounts.change_password(self.ctx.user_id, self.old.text(), self.new.text(), self.confirm.text())
        except Exception as exc:
            self.err2.show_error(str(exc))
            return
        for field in (self.old, self.new, self.confirm):
            field.clear()
        self.ctx.notify('Password changed successfully')

    def send_test(self):
        self.err3.clear()
        self.test_mail.setEnabled(False)
        self.test_mail.setText(tr('SENDING…'))
        self.test_mail.repaint()
        try:
            mail_service.send_email(self.ctx.user['email'], 'MILITANTUM — test email',
                                    'This is a test message from MILITANTUM. Email delivery works.')
        except Exception as exc:
            self.err3.show_error(str(exc))
            return
        finally:
            self.test_mail.setEnabled(True)
            self.test_mail.setText(tr('SEND TEST EMAIL'))
        self.ctx.notify('Test email sent to ' + self.ctx.user['email'])
