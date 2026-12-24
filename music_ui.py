"""Music discovery page. Network work runs outside the GUI thread."""
from PySide6.QtCore import QObject, Signal, Slot, QRunnable, QThreadPool, Qt, QUrl
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLineEdit, QWidget, QTableWidget, QFileDialog, QSlider
from PySide6.QtMultimedia import QMediaPlayer,QAudioOutput
from design import DashPage, Panel, AppButton, Select, label, page_head, hbox, style_table, header_labels, table_item, fit_table_height
from i18n import tr
import music_catalog as api
class Signals(QObject):
    finished=Signal(object,object,object)
class Job(QRunnable):
    def __init__(self,fn): super().__init__(); self.fn=fn; self.signals=Signals()
    def run(self):
        try: self.signals.finished.emit(self,self.fn(),None)
        except Exception: self.signals.finished.emit(self,None,'Music service unavailable. Check connection or try again later.')
class MusicPage(DashPage):
    def __init__(self,ctx):
        super().__init__(ctx); self.rows=[]; self.jobs=[]; self.generation=0; self.mode="recording"; self.actions={}
        self.add(page_head('Studio / Music discovery','Music discovery','Find music metadata, save favorites and import recordings. Audio previews only; no distribution.')); self.gap()
        p=Panel(); self.add(p); self.query=QLineEdit(); self.query.setPlaceholderText(tr('Track or artist')); self.query.setMinimumHeight(42); self.query.returnPressed.connect(lambda:self.search("recording")); p.add(self.query); p.lay.addSpacing(10)
        bar=QWidget(); lay=hbox(bar,spacing=8)
        for title,fn in [('Search tracks',lambda:self.search('recording')),('Search artists',lambda:self.search('artist')),('Recent releases',lambda:self.search('release')),('Favorites',self.show_favorites)]:
            b=AppButton(title,'outline'); b.clicked.connect(fn); lay.addWidget(b)
        p.add(bar); p.lay.addSpacing(10); self.message=label('',15,400,wrap=True); p.add(self.message)
        self.table=QTableWidget(0,4); style_table(self.table); header_labels(self.table,['Track / name','Artist','Album','Release date'],stretch=[0,1,2]); p.add(self.table); self.table.itemSelectionChanged.connect(self.selected)
        self.gap(); p=Panel(); self.add(p); p.add(label('Selected result',22,700)); p.lay.addSpacing(10)
        self.cover=label('',15,400); self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter); self.cover.setMaximumWidth(160)
        self.details=label('',15,400,wrap=True); info=QWidget(); il=hbox(info,spacing=16); il.addWidget(self.cover); il.addWidget(self.details,1); p.add(info)
        bar=QWidget(); lay=hbox(bar,spacing=8)
        for title,fn in [('Load cover',self.load_cover),('Save favorite',self.save_favorite),('Remove favorite',self.remove_favorite),('Import recording',self.import_recording)]:
            b=AppButton(title,'outline'); b.clicked.connect(fn); lay.addWidget(b); self.actions[title]=b
        p.add(bar); p.lay.addSpacing(10)
        b=AppButton('Track information','outline'); b.clicked.connect(self.track_info); p.add(b); self.actions['Track information']=b
        b=AppButton('Play preview','outline'); b.clicked.connect(self.preview); p.add(b); self.actions['Play preview']=b
        self.gap(); p=Panel(); self.add(p); p.add(label('Local audio player',22,700)); self.audio=QAudioOutput(self); self.player=QMediaPlayer(self); self.player.setAudioOutput(self.audio); self.audio.setVolume(.5); self.filename=label('',15,400,wrap=True); p.add(self.filename)
        bar=QWidget(); lay=hbox(bar,spacing=8)
        for title,fn in [('Open audio file',self.open_audio),('Play',self.player.play),('Pause',self.player.pause),('Stop',self.player.stop)]:
            b=AppButton(title,'outline'); b.clicked.connect(fn); lay.addWidget(b)
        p.add(bar); self.seek=QSlider(Qt.Orientation.Horizontal); self.seek.sliderMoved.connect(self.player.setPosition); self.player.durationChanged.connect(lambda n:self.seek.setRange(0,n)); self.player.positionChanged.connect(self.seek.setValue); p.add(self.seek); self.player.errorOccurred.connect(lambda *_:self.filename.setText(tr('Audio file cannot be played.')))
        self.gap(); p=Panel(); self.add(p); p.add(label('Upcoming releases (7 days)',22,700)); self.reminders=label('',15,400,wrap=True); p.add(self.reminders); self.selected()
    def refresh(self):
        self.generation+=1; self.player.stop(); self.player.setSource(QUrl()); self.filename.clear(); self.show_favorites(); self.reminders.setText('\n'.join(f"{r['release_date']} · {r['title']}" for r in api.upcoming(self.ctx.conn)) or tr('No upcoming releases.'))
    def work(self,fn,done):
        self.generation+=1; generation=self.generation; user=self.ctx.user_id; self.message.setText(tr('Loading…')); job=Job(fn); self.jobs.append(job)
        job.generation=generation; job.user=user; job.done=done
        job.signals.finished.connect(self.finish,Qt.ConnectionType.QueuedConnection); QThreadPool.globalInstance().start(job)
    @Slot(object,object,object)
    def finish(self,job,value,error):
        self.jobs.remove(job)
        if job.generation!=self.generation or job.user!=self.ctx.user_id:return
        self.message.setText(tr(error or 'Request completed.'))
        if not error: job.done(value)
    def search(self,mode):
        q=self.query.text().strip(); self.mode=mode
        if mode!='release' and not q: return self.message.setText(tr('Enter a search query'))
        self.display([]); self.work(lambda:api.search(q,mode),self.display)
    def display(self,rows):
        self.table.blockSignals(True); self.rows=rows; self.cover.clear(); self.table.clearSelection(); self.table.setRowCount(len(rows))
        keys=('title',) if self.mode=='artist' else ('title','artist','album','date')
        header_labels(self.table,['Artist'] if self.mode=='artist' else ['Track / name','Artist','Album','Release date'])
        for i,row in enumerate(rows):
            for j,k in enumerate(keys):self.table.setItem(i,j,table_item(row[k]))
        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); self.table.setFixedHeight(min(330, max(124,60+64*len(rows)))); self.table.blockSignals(False); self.selected(); self.message.setText(tr(f"{len(rows)} results"))
    def current(self):
        i=self.table.currentRow(); return self.rows[i] if 0<=i<len(self.rows) and self.table.selectedItems() else None
    def selected(self,*_):
        self.generation+=1; self.cover.clear(); r=self.current(); self.details.setText(' · '.join(dict.fromkeys(filter(None,[r['title'],r['artist'],r['album'],r['date']]))) if r else tr('Select a result to see actions.'))
        for name,b in self.actions.items():
            b.setEnabled(bool(r) and (name != 'Import recording' or r['kind']=='recording') and (name!='Load cover' or bool(r.get('release_id') or r.get('artwork'))) and (name!='Play preview' or bool(r.get('preview'))) and (name!='Remove favorite' or self.mode=='favorites'))
    def load_cover(self):
        r=self.current()
        if not r or not (r.get('release_id') or r.get('artwork')):return self.message.setText(tr('No cover reference.'))
        def show(data):
            pix=QPixmap(); pix.loadFromData(data); self.cover.setPixmap(pix.scaled(250,250,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation)) if not pix.isNull() else self.message.setText(tr('No cover reference.'))
        self.work(lambda:api.row_cover(r),show)
    def save_favorite(self):
        r=self.current()
        if r: api.favorite(self.ctx.conn,r); self.ctx.notify('Favorite saved.')
    def remove_favorite(self):
        r=self.current()
        if r: api.unfavorite(self.ctx.conn,r['id']); self.show_favorites()
    def show_favorites(self):
        self.generation+=1; self.mode="favorites"; self.display(api.favorites(self.ctx.conn))
    def import_recording(self):
        r=self.current()
        if r:
            try: api.import_track(self.ctx.conn,r); self.ctx.notify('Recording imported.')
            except ValueError as e:self.ctx.notify(str(e),'error')
    def track_info(self):
        r=self.current()
        if not r:return
        self.details.setText('\n'.join(f'{tr(k)}: {v or "—"}' for k,v in [('Track / name',r['title']),('Artist',r['artist']),('Album',r['album']),('Release date',r['date']),('Duration',r['duration']),('Genre',r.get('genre')),('Source',r.get('source','MusicBrainz'))]))
    def preview(self):
        r=self.current()
        if r and r.get('preview'):
            self.player.setSource(QUrl(r['preview'])); self.filename.setText(tr('Audio preview')+' · '+r['title']); self.player.play()
    def open_audio(self):
        path,_=QFileDialog.getOpenFileName(self,tr('Open audio file'),'','Audio (*.mp3 *.wav *.flac *.ogg *.m4a)')
        if path:self.player.setSource(QUrl.fromLocalFile(path)); self.filename.setText(path)
