"""Local utilities; never transmit passwords or personal DB backups."""
from datetime import date
import os
from pathlib import Path
import sqlite3
import tempfile
import zipfile
from accounts import normalize

def password_feedback(password):
    """Length heuristic only, not a security guarantee."""
    if not password:
        return 'Enter at least 8 characters.', '#a6a29e'
    if len(password) < 8:
        return 'Too short — minimum 8 characters.', '#ff7578'
    if len(password) < 12:
        return 'Meets minimum length · longer is better.', '#dda455'
    return '12+ characters · use a unique, unpredictable password.', '#9bc99f'

def write_smtp_config(path, host, port, user, password):
    """Explicit local setup; atomic write, no printing of secrets."""
    host = host.strip()
    user = normalize(user)
    if not host or any(c.isspace() for c in host) or any(c in host for c in '="/'):
        raise ValueError('Enter a valid SMTP host.')
    try:
        port = int(port)
        if not 1 <= port <= 65535:
            raise ValueError()
    except (ValueError, TypeError):
        raise ValueError('SMTP port must be between 1 and 65535.') from None
    if not password or any(c in password for c in '\r\n') or password != password.strip():
        raise ValueError('Enter an app password without surrounding spaces.')
    if any(c in password for c in '\"\''):
        raise ValueError('Quotes are not supported in .env app passwords.')
    path = Path(path)
    data = f'MILITANTUM_SMTP_HOST={host}\nMILITANTUM_SMTP_PORT={port}\nMILITANTUM_SMTP_USER={user}\nMILITANTUM_SMTP_PASSWORD={password}\n'
    fd, tmp = tempfile.mkstemp(prefix='.smtp-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)

def backup_databases(data_dir, output):
    """Consistent SQLite snapshots in a ZIP; excludes .env and recovery secrets outside databases."""
    data_dir, output = Path(data_dir), Path(output)
    databases = sorted(data_dir.glob('*.db'))
    if not databases:
        raise ValueError('No databases to back up.')
    if output.resolve() in [p.resolve() for p in databases]:
        raise ValueError('Choose a ZIP file, not a database.')
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for source in databases:
            src = sqlite3.connect(source.resolve().as_uri()+'?mode=ro', uri=True)
            target = sqlite3.connect(tmp/source.name)
            try:
                src.backup(target)
            finally:
                target.close()
                src.close()
        # Write a fresh archive then replace; never truncate original on failure.
        fd, temp_zip = tempfile.mkstemp(suffix='.zip', dir=output.parent)
        os.close(fd)
        try:
            with zipfile.ZipFile(temp_zip, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                for file in sorted(tmp.glob('*.db')):
                    z.write(file, 'data/'+file.name)
            os.replace(temp_zip, output)
        finally:
            if os.path.exists(temp_zip):
                os.unlink(temp_zip)


def daily_backup(data_dir, today=None):
    """Optional one backup per calendar day, only when enabled by user."""
    root = Path(data_dir)
    folder = root / 'private_backups'
    folder.mkdir(exist_ok=True)
    dest = folder / f"backup_{(today or date.today()).isoformat()}.zip"
    if dest.exists():
        return None
    backup_databases(root, dest)
    return dest
