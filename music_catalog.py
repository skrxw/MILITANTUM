"""Read-only music services and personal offline catalogue. No audio streaming."""
import json, os, threading, time, uuid
from urllib.error import HTTPError, URLError
from datetime import date, timedelta
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import library_db

_lock=threading.Lock(); _last=0.0

def request(url, params=None, binary=False):
    global _last
    if params: url += '?' + urlencode(params)
    with _lock:
        time.sleep(max(0,1.1-(time.monotonic()-_last)))
        try:
            with urlopen(Request(url,headers={'User-Agent':'MILITANTUM/5.0 (student desktop project; contact: '+os.environ.get('MILITANTUM_CONTACT','local educational use')+')','Accept':'image/*' if binary else 'application/json'}),timeout=12) as response:
                data=response.read(4_000_001)
                if len(data)>4_000_000: raise ValueError('Response too large')
                return data if binary else json.loads(data)
        finally: _last=time.monotonic()

def credit(r):
    return ''.join(c.get('name',c.get('artist',{}).get('name',''))+c.get('joinphrase','') for c in r.get('artist-credit',[]))

def mb_search(query, mode='recording', today=None):
    query=query.strip()
    if mode not in ('recording','artist','release'): raise ValueError('Invalid search mode')
    if mode=='release':
        today=today or date.today(); query=('artist:'+json.dumps(query,ensure_ascii=False)+' AND ' if query else '')+f'date:[{today-timedelta(days=30)} TO {today}]'
    if not query or len(query)>500: raise ValueError('Enter a search query')
    payload=request('https://musicbrainz.org/ws/2/'+mode,{'query':query,'fmt':'json','limit':20})
    out=[]
    for r in payload.get(mode+'s',[]):
        release=(r.get('releases') or [{}])[0] if mode=='recording' else r if mode=='release' else {}
        out.append({'id':r['id'],'kind':mode,'title':r.get('title',r.get('name','')),'artist':credit(r) if mode!='artist' else r.get('name',''),'album':release.get('title',''),'date':r.get('first-release-date') or release.get('date',''),'duration':f"{r['length']//60000}:{(r['length']//1000)%60:02d}" if r.get('length') else '', 'release_id':release.get('id','')})
    if mode=='artist': out.sort(key=lambda r:r['title'].casefold()!=query.casefold())
    return out

def cover(release_id):
    return request('https://coverartarchive.org/release/'+str(uuid.UUID(release_id))+'/front-250',binary=True)

def itunes_search(query, mode='recording', today=None):
    today=today or date.today()
    entity={'recording':'song','artist':'musicArtist','release':'album'}[mode]
    payload=request('https://itunes.apple.com/search',{'term':query or 'music','entity':entity,'limit':50,'country':'KZ'})
    out=[]
    for r in payload.get('results',[]):
        ident=r.get({'recording':'trackId','artist':'artistId','release':'collectionId'}[mode])
        if not ident: continue
        d=r.get('releaseDate','')[:10]
        if mode=='release' and not ((today-timedelta(days=30)).isoformat()<=d<=today.isoformat()): continue
        ms=r.get('trackTimeMillis',0)
        out.append(dict(id='itunes:'+str(ident),kind=mode,title=r.get('trackName') or r.get('collectionName') or r.get('artistName',''),artist=r.get('artistName',''),album=r.get('collectionName',''),date=d,duration=f'{ms//60000}:{ms//1000%60:02d}' if ms else '',release_id='',artwork=r.get('artworkUrl100',''),preview=r.get('previewUrl',''),genre=r.get('primaryGenreName',''),source='iTunes'))
    if mode=='recording': out.sort(key=lambda r:r['artist'].casefold()!=query.casefold())
    return out[:20]

_cache={}
def search(query,mode='recording',today=None):
    query=query.strip()
    if mode not in ('recording','artist','release') or (not query and mode!='release') or len(query)>500: raise ValueError('Enter a search query')
    key=(query.casefold(),mode,today or date.today())
    if key in _cache and time.monotonic()-_cache[key][0]<300: return _cache[key][1]
    try:
        rows=itunes_search(query,mode,today) if mode!='release' else mb_search(query,mode,today)
        if not rows and mode!='release': rows=mb_search(query,mode,today)
    except (HTTPError,URLError,TimeoutError,ValueError,OSError):
        rows=mb_search(query,mode,today) if mode!='release' else itunes_search(query,mode,today)
    if len(_cache)>=100: _cache.clear()
    _cache[key]=(time.monotonic(),rows)
    return rows

def row_cover(row):
    if row.get('artwork'): return request(row['artwork'],binary=True)
    return cover(row['release_id'])

def init(conn):
    conn.execute('CREATE TABLE IF NOT EXISTS music_favorites (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    conn.execute("CREATE TABLE IF NOT EXISTS music_imports (id TEXT PRIMARY KEY, track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE, payload TEXT NOT NULL DEFAULT '{}')")
    if 'payload' not in {r[1] for r in conn.execute('PRAGMA table_info(music_imports)')}:
        conn.execute("ALTER TABLE music_imports ADD COLUMN payload TEXT NOT NULL DEFAULT '{}'")
    conn.commit()

def favorite(conn,row):
    with conn: conn.execute('INSERT OR REPLACE INTO music_favorites VALUES (?,?)',(row['id'],json.dumps(row,ensure_ascii=False)))

def favorites(conn): return [json.loads(r[0]) for r in conn.execute('SELECT payload FROM music_favorites ORDER BY rowid DESC')]

def unfavorite(conn,id):
    with conn: conn.execute('DELETE FROM music_favorites WHERE id=?',(id,))

def import_track(conn,row):
    if row['kind']!='recording': raise ValueError('Select a recording to import')
    if conn.execute('SELECT 1 FROM music_imports WHERE id=?',(row['id'],)).fetchone(): raise ValueError('Recording already imported')
    values=(row['title'],row['date'] or '—','—','—',row['album'],row['duration'],'Published' if row['date'] else 'Draft','')
    library_db.validate(values)
    with conn:
        tid=conn.execute('INSERT INTO tracks(title,released,producers,writers,album,duration,status,cover) VALUES(?,?,?,?,?,?,?,?)',values).lastrowid
        conn.execute('INSERT INTO music_imports(id,track_id,payload) VALUES (?,?,?)',(row['id'],tid,json.dumps(row,ensure_ascii=False))); library_db.log(conn,'Track imported: '+row['title'])
    return tid

def upcoming(conn,today=None):
    today=today or date.today(); end=today+timedelta(days=7)
    return conn.execute("SELECT title,release_date FROM release_plans WHERE status='Scheduled' AND release_date BETWEEN ? AND ? ORDER BY release_date",(today.isoformat(),end.isoformat())).fetchall()
