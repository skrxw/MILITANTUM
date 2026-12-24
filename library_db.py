"""Каталог треков и журнал действий в персональной SQLite-базе пользователя.

Таблица tracks расширена полями album, duration, status, cover. Для баз,
созданных старой версией, недостающие столбцы добавляются автоматически
(данные не теряются).
"""
import re
import sqlite3
from datetime import datetime

STATUSES = ('Published', 'Draft')
COVERS = ('militantum', 'flowers', 'hotel', 'discount')   # файлы assets/cover_<name>.jpg

# Стартовый каталог нового аккаунта:
# (title, released, producers, writers, album, duration, status, cover)
# Длительность неизвестна, поэтому оставлена пустой, а не выдумана.
SEED_TRACKS = [
    ("Welcome To Militantum", "July 10, 2026", "тёмный принц (darkprincess) & narxi", "тёмный принц (darkprincess) & narxi", "Welcome To Militantum", "", "Published", "militantum"),
    ("цветы (flowers)", "June 13, 2025", "—", "—", "", "", "Published", "flowers"),
    ("noir (шум)", "October 7, 2024", "—", "—", "", "", "Published", "hotel"),
    ("скидка (discount)", "September 5, 2025", "—", "—", "", "", "Published", "discount"),
    ("завтра (tomorrow)", "July 10, 2026", "тёмный принц (darkprincess), silver gloria & 1 more", "тёмный принц (darkprincess), silver gloria & 1 more", "Welcome To Militantum", "", "Published", "flowers"),
    ("one more time", "July 10, 2026", "тёмный принц (darkprincess) & narxi", "тёмный принц (darkprincess) & narxi", "Welcome To Militantum", "", "Published", "hotel"),
    ("каркас (carcosa)", "July 10, 2026", "тёмный принц (darkprincess) & kuromee", "тёмный принц (darkprincess) & kuromee", "Welcome To Militantum", "", "Published", "hotel"),
    ("утекай (flow away)", "July 10, 2026", "тёмный принц (darkprincess)", "тёмный принц (darkprincess) & Илья Лагутенко", "Welcome To Militantum", "", "Published", "discount"),
    ("парфюм (perfume)", "July 10, 2026", "OLY (Prod), SHAZY & 2 more", "тёмный принц (darkprincess), OLY (Prod) & luvthat", "Welcome To Militantum", "", "Published", "flowers"),
    ("after all", "July 10, 2026", "тёмный принц (darkprincess)", "тёмный принц (darkprincess)", "Welcome To Militantum", "", "Published", "militantum"),
    ("одной из (one of)", "July 10, 2026", "тёмный принц (darkprincess) & narxi", "тёмный принц (darkprincess) & narxi", "Welcome To Militantum", "", "Published", "discount"),
]

_DATE_FORMATS = ('%B %d, %Y', '%b %d, %Y', '%d %B %Y', '%d %b %Y', '%Y-%m-%d', '%d.%m.%Y')


def log(conn, action):
    conn.execute('INSERT INTO actions(created_at,action) VALUES (?,?)',
                 (datetime.now().isoformat(timespec='seconds'), action))


def parse_date(text):
    """Дата релиза -> datetime или None. Допускается и просто год («2025»)."""
    text = (text or '').strip()
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    if re.fullmatch(r'\d{4}', text):
        return datetime(int(text), 1, 1)
    return None


def release_year(text):
    d = parse_date(text)
    if d:
        return d.year
    match = re.search(r'(19|20)\d{2}', text or '')
    return int(match.group()) if match else None


def parse_duration(text):
    """'4:12' -> 252 секунды; пустая строка -> None."""
    match = re.fullmatch(r'(\d{1,3}):([0-5]\d)', (text or '').strip())
    return int(match.group(1)) * 60 + int(match.group(2)) if match else None


def format_seconds(total):
    h, rest = divmod(int(total), 3600)
    m, s = divmod(rest, 60)
    return f'{h}:{m:02d}:{s:02d}' if h else f'{m}:{s:02d}'


def guess_cover(title):
    """Обложка по названию — для треков, у которых обложка не выбрана."""
    t = (title or '').casefold()
    if 'flower' in t or 'цвет' in t or 'tomorrow' in t or 'perfume' in t:
        return 'flowers'
    if 'discount' in t or 'скидка' in t or 'flow away' in t or 'one of' in t:
        return 'discount'
    if 'noir' in t or 'one more' in t or 'carcosa' in t:
        return 'hotel'
    return 'militantum'


def cover_of(row):
    value = row['cover'] if 'cover' in row.keys() else ''
    return value if value in COVERS else guess_cover(row['title'])


def _normalize(values):
    values = [str(v).strip() for v in values]
    if len(values) == 4:
        values += ['', '', 'Published', '']
    if len(values) != 8:
        raise ValueError('Invalid track data.')
    return values


def validate(values):
    title, released, producers, writers, album, duration, status, cover = values
    if not (title and released and producers and writers):
        raise ValueError('Fill in title, release date, producers and writers.')
    if any(len(v) > 500 for v in values):
        raise ValueError('Each field must be at most 500 characters.')
    if duration and parse_duration(duration) is None:
        raise ValueError('Duration must look like 4:12 (minutes:seconds).')
    if status not in STATUSES:
        raise ValueError('Status must be Published or Draft.')
    if cover and cover not in COVERS:
        raise ValueError('Unknown cover.')


def init(conn, tracks=None):
    conn.executescript('''CREATE TABLE IF NOT EXISTS tracks(id INTEGER PRIMARY KEY,title TEXT NOT NULL, released TEXT NOT NULL, producers TEXT NOT NULL,writers TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS actions(id INTEGER PRIMARY KEY,created_at TEXT NOT NULL,action TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY);''')
    columns = {r[1] for r in conn.execute('PRAGMA table_info(tracks)')}
    for name, ddl in (('album', "TEXT NOT NULL DEFAULT ''"), ('duration', "TEXT NOT NULL DEFAULT ''"),
                      ('status', "TEXT NOT NULL DEFAULT 'Published'"), ('cover', "TEXT NOT NULL DEFAULT ''")):
        if name not in columns:
            conn.execute(f'ALTER TABLE tracks ADD COLUMN {name} {ddl}')
    tracks = SEED_TRACKS if tracks is None else tracks
    with conn:
        if not conn.execute("SELECT 1 FROM settings WHERE key='tracks_seeded'").fetchone():
            conn.executemany(
                'INSERT INTO tracks(title,released,producers,writers,album,duration,status,cover) VALUES(?,?,?,?,?,?,?,?)',
                [_normalize(t) for t in tracks])
            conn.execute("INSERT INTO settings VALUES('tracks_seeded')")


def guest_connection():
    """Каталог для гостя: база в памяти со стартовым списком, только для чтения."""
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    init(conn)
    return conn


def list_tracks(conn):
    return conn.execute('SELECT * FROM tracks ORDER BY id').fetchall()


def save(conn, values, track_id=None):
    values = _normalize(values)
    validate(values)
    with conn:
        if track_id is None:
            conn.execute('INSERT INTO tracks(title,released,producers,writers,album,duration,status,cover) VALUES(?,?,?,?,?,?,?,?)', values)
            log(conn, 'Track added: ' + values[0])
        else:
            conn.execute('UPDATE tracks SET title=?,released=?,producers=?,writers=?,album=?,duration=?,status=?,cover=? WHERE id=?', (*values, track_id))
            log(conn, 'Track changed: ' + values[0])


def delete(conn, track_id):
    with conn:
        row = conn.execute('SELECT title FROM tracks WHERE id=?', (track_id,)).fetchone()
        if not row:
            raise ValueError('Track not found.')
        conn.execute('DELETE FROM tracks WHERE id=?', (track_id,))
        log(conn, 'Track deleted: ' + row['title'])


def filter_tracks(rows, query='', status='All statuses', year='All years', sort='Newest first'):
    """Поиск, фильтры и сортировка каталога (общая логика для Archive и Track management)."""
    query = query.casefold().strip()
    result = []
    for r in rows:
        text = ' '.join(str(r[k]) for k in ('title', 'album', 'released', 'producers', 'writers', 'duration', 'status'))
        if query and query not in text.casefold():
            continue
        if status in STATUSES and r['status'] != status:
            continue
        if year not in ('All years', '') and str(release_year(r['released'])) != year:
            continue
        result.append(r)
    key_date = lambda r: ((parse_date(r['released']) or datetime.min), r['id'])
    if sort == 'Newest first':
        result.sort(key=key_date, reverse=True)
    elif sort == 'Oldest first':
        result.sort(key=key_date)
    elif sort == 'A — Z':
        result.sort(key=lambda r: r['title'].casefold())
    elif sort == 'Z — A':
        result.sort(key=lambda r: r['title'].casefold(), reverse=True)
    return result


def years(rows):
    return sorted({str(y) for y in (release_year(r['released']) for r in rows) if y}, reverse=True)


def total_duration(rows):
    seconds = [parse_duration(r['duration']) for r in rows]
    known = [s for s in seconds if s is not None]
    return format_seconds(sum(known)) if known else '—'
