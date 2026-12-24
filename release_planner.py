"""Local release plans. No publication or distribution is performed."""
from datetime import date
import library_db

STATUSES = ('Draft', 'In progress', 'Ready for release', 'Scheduled', 'Released')
TASKS = ('Mastering', 'Cover artwork', 'Distribution', 'Promotion')

def init(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS release_plans (
        id INTEGER PRIMARY KEY, track_id INTEGER REFERENCES tracks(id) ON DELETE SET NULL,
        title TEXT NOT NULL, artist TEXT NOT NULL, album TEXT NOT NULL,
        release_date TEXT NOT NULL, status TEXT NOT NULL,
        checklist INTEGER NOT NULL DEFAULT 0 CHECK(checklist BETWEEN 0 AND 15),
        notes TEXT NOT NULL DEFAULT '', source_run_id INTEGER, source_score REAL,
        UNIQUE(track_id,release_date))''')
    conn.commit()

def list_plans(conn):
    return conn.execute('SELECT * FROM release_plans ORDER BY release_date,id').fetchall()

def save(conn, track_id, artist, album, release_date, status, checklist, notes='', plan_id=None, source_run_id=None):
    date.fromisoformat(release_date)
    if status not in STATUSES or type(checklist) is not int or not 0 <= checklist <= 15:
        raise ValueError('Invalid release status or checklist.')
    if status in ('Ready for release','Scheduled','Released') and checklist != 15:
        raise ValueError('Complete all four preparation tasks first.')
    if status == 'Scheduled' and date.fromisoformat(release_date) < date.today():
        raise ValueError('Scheduled date cannot be in the past.')
    if status == 'Released' and date.fromisoformat(release_date) > date.today():
        raise ValueError('A future release cannot be marked released.')
    artist, album, notes = artist.strip(), album.strip(), notes.strip()
    if not artist or len(artist)>200 or len(album)>200 or len(notes)>2000:
        raise ValueError('Enter an artist and keep notes within 2000 characters.')
    track=conn.execute('SELECT * FROM tracks WHERE id=?',(track_id,)).fetchone()
    if not track: raise ValueError('Track not found.')
    score=None
    if source_run_id is not None:
        result=conn.execute('''SELECT t.total_score FROM totals t JOIN alternatives a ON a.id=t.alternative_id
            WHERE t.run_id=? AND a.title=?''',(source_run_id,track['title'])).fetchone()
        if result is None: raise ValueError('Track is not in the selected analysis.')
        score=result[0]
    values=(track_id,track['title'],artist,album,release_date,status,checklist,notes,source_run_id,score)
    with conn:
        if plan_id is None:
            plan_id=conn.execute('INSERT INTO release_plans(track_id,title,artist,album,release_date,status,checklist,notes,source_run_id,source_score) VALUES(?,?,?,?,?,?,?,?,?,?)',values).lastrowid
        else:
            if not conn.execute('UPDATE release_plans SET track_id=?,title=?,artist=?,album=?,release_date=?,status=?,checklist=?,notes=?,source_run_id=?,source_score=? WHERE id=?',(*values,plan_id)).rowcount:
                raise ValueError('Release plan not found.')
        library_db.log(conn,'Release plan saved: '+track['title'])
    return plan_id

def delete(conn,plan_id):
    with conn:
        conn.execute('DELETE FROM release_plans WHERE id=?',(plan_id,))
        library_db.log(conn,'Release plan deleted')

def days_until(value,today=None):
    return (date.fromisoformat(value)-(today or date.today())).days
