"""Реальная отправка почты по SMTP.

Настройки берутся из переменных окружения или из файла `.env` рядом с main.py
(пример — `.env.example`). Пароль нигде не хранится в исходном коде.

    MILITANTUM_SMTP_HOST, MILITANTUM_SMTP_PORT (465 = SSL, иначе STARTTLS),
    MILITANTUM_SMTP_USER, MILITANTUM_SMTP_PASSWORD
"""
import os
import smtplib
import socket
import ssl
from email.message import EmailMessage
from pathlib import Path

from accounts import normalize

ENV_FILE = Path(__file__).resolve().parent / '.env'
NOT_CONFIGURED = ('Email is not configured. Set the SMTP parameters '
                  '(see README.md, section "Email setup") in Settings or the local .env file.')


def load_env_file(path=ENV_FILE):
    """Читает строки KEY=VALUE из .env; уже заданные переменные окружения важнее."""
    try:
        text = Path(path).read_text(encoding='utf-8')
    except OSError:
        return
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def settings():
    local = {}
    try:
        for line in ENV_FILE.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if line and not line.startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                local[key.strip()] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    def get(key, default=''):
        return os.getenv(key, local.get(key, default))
    return {
        'host': get('MILITANTUM_SMTP_HOST').strip(),
        'port': get('MILITANTUM_SMTP_PORT', '465').strip() or '465',
        'user': get('MILITANTUM_SMTP_USER').strip(),
        'password': get('MILITANTUM_SMTP_PASSWORD'),
    }


def is_configured():
    s = settings()
    return bool(s['host'] and s['user'] and s['password'])


def ensure_configured():
    if not is_configured():
        raise ValueError(NOT_CONFIGURED)


def status_text():
    """Для страницы Settings: без пароля."""
    s = settings()
    if is_configured():
        return f"Configured: {s['user']} via {s['host']}:{s['port']}"
    return 'Not configured'


def send_email(recipient, subject, text, attachment=None):
    """attachment = (имя_файла, bytes, 'text/csv')."""
    recipient = normalize(recipient)
    ensure_configured()
    s = settings()
    try:
        port = int(s['port'])
    except ValueError:
        raise ValueError('MILITANTUM_SMTP_PORT must be a number.') from None
    message = EmailMessage()
    message['From'] = normalize(s['user'])
    message['To'] = recipient
    message['Subject'] = subject
    message.set_content(text)
    if attachment:
        name, data, mime = attachment
        maintype, subtype = mime.split('/', 1)
        message.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    context = ssl.create_default_context()
    try:
        if port == 465:
            with smtplib.SMTP_SSL(s['host'], port, timeout=12, context=context) as server:
                server.login(s['user'], s['password'])
                server.send_message(message)
        else:
            with smtplib.SMTP(s['host'], port, timeout=12) as server:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()
                server.login(s['user'], s['password'])
                server.send_message(message)
    except smtplib.SMTPAuthenticationError:
        raise ValueError('The mail server rejected the login or password.') from None
    except smtplib.SMTPRecipientsRefused:
        raise ValueError('The mail server rejected the recipient address.') from None
    except (smtplib.SMTPException, ssl.SSLError) as exc:
        raise ValueError(f'Mail server error: {exc}') from None
    except (socket.timeout, TimeoutError):
        raise ValueError('The mail server did not respond in time.') from None
    except OSError as exc:
        raise ValueError(f'Cannot connect to the mail server: {exc}') from None
