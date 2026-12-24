"""Release planner page: calendar, editable plans and preparation checklist."""
import sqlite3
from PySide6.QtCore import QDate, QLocale, QTimer, Qt
from PySide6.QtGui import QColor, QTextCharFormat
from PySide6.QtWidgets import QCalendarWidget,QCheckBox,QDateEdit,QLineEdit,QPlainTextEdit,QWidget,QTableWidget,QProgressBar
from design import DashPage,Panel,AppButton,Select,label,page_head,hbox,vbox,style_table,header_labels,table_item,fit_table_height,confirm_box
from i18n import tr
import i18n, release_planner as planner, library_db, expert_db

class ReleasePage(DashPage):
    def __init__(self,ctx):
        super().__init__(ctx)
        self.plan_id=None; self.source=None; self.rows=[]; self.marked=[]
        self.add(page_head('Studio / Release planning','Release planner','Plan a release from expert results. Dates and statuses are local plans, not actual distribution.'))
        self.summary=label('',16,600,wrap=True); self.add(self.summary); self.gap(16)
        panel=Panel(); self.add(panel)
        self.calendar=QCalendarWidget(); self.calendar.setGridVisible(False); self.calendar.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader); self.calendar.setMaximumHeight(260)
        self.calendar.setLocale(QLocale('ru_RU' if i18n.LANG=='ru' else 'en_US'))
        self.calendar.setStyleSheet('QCalendarWidget QWidget{alternate-background-color:#242424;} QCalendarWidget QAbstractItemView{background:#161616;color:white;selection-background-color:#b51d2b;selection-color:white;font-size:15px;} QCalendarWidget QWidget#qt_calendar_navigationbar{background:#252525;} QCalendarWidget QToolButton{color:white;background:#252525;}')
        self.calendar.clicked.connect(self.pick_date)
        panel.add(self.calendar); self.gap(20)
        panel=Panel(); self.add(panel)
        panel.add(label('Release schedule',22,700)); self.empty=label('No release plans yet.',15,400,wrap=True); panel.add(self.empty); panel.lay.addSpacing(12)
        self.table=QTableWidget(0,6); style_table(self.table,66); header_labels(self.table,['Track','Release date','Status','Preparation','Days until release','Analysis'],stretch=[0,2]); panel.add(self.table)
        self.table.cellClicked.connect(self.edit)
        controls=QWidget(); cl=hbox(controls,spacing=10)
        for text,cb in [('New plan',self.new_plan),('Delete plan',self.remove)]:
            b=AppButton(text,'primary' if text=='New plan' else 'outline'); b.clicked.connect(cb); cl.addWidget(b)
            if text=='Delete plan': self.delete_button=b
        cl.addStretch(); panel.add(controls); self.gap(20)
        panel=Panel(); self.add(panel); panel.add(label('Release details',22,700)); panel.lay.addSpacing(12)
        self.track=Select(); self.artist=QLineEdit(); self.album=QLineEdit(); self.when=QDateEdit(QDate.currentDate().addDays(7)); self.when.setCalendarPopup(True); self.when.setDisplayFormat('dd.MM.yyyy'); self.when.dateChanged.connect(self.calendar.setSelectedDate); self.status=Select(planner.STATUSES); self.notes=QPlainTextEdit(); self.notes.setMaximumHeight(100)
        fields=[('Track',self.track),('Artist',self.artist),('Album',self.album),('Release date',self.when),('Status',self.status),('Notes',self.notes)]
        for i in range(0,len(fields),2):
            row=QWidget(); rl=hbox(row,spacing=18)
            for name,widget in fields[i:i+2]:
                col=QWidget(); vl=vbox(col,spacing=6); vl.addWidget(label(name,15,600)); widget.setMinimumHeight(40); vl.addWidget(widget); rl.addWidget(col,1)
            panel.add(row); panel.lay.addSpacing(14)
        self.track.currentIndexChanged.connect(self.track_changed)
        self.checks=[]
        panel.add(label('Preparation checklist',18,700))
        checkrow=QWidget(); checklay=hbox(checkrow,spacing=12)
        for task in planner.TASKS:
            c=QCheckBox(tr(task)); self.checks.append(c); checklay.addWidget(c)
        panel.add(checkrow)
        self.source_label=label('',14,400,wrap=True); panel.add(self.source_label)
        self.progress=label('',15,600); panel.add(self.progress); self.progressbar=QProgressBar(); self.progressbar.setRange(0,4); self.progressbar.setTextVisible(False); self.progressbar.setStyleSheet("QProgressBar{background:#292929;border:0;height:8px;} QProgressBar::chunk{background:#df171d;}"); panel.add(self.progressbar); panel.lay.addSpacing(14)
        for c in self.checks: c.toggled.connect(self.update_progress)
        b=AppButton('Save plan'); b.clicked.connect(self.save); panel.add(b)
        self.form=panel
    def new_plan(self,*_):
        self.reset(); self.ctx.scroll_to(self.form)
    def pick_date(self,d):
        matches=[i for i,r in enumerate(self.rows) if r['release_date']==d.toString('yyyy-MM-dd')]
        if matches:
            self.table.selectRow(matches[0]); self.edit(matches[0])
        else:
            self.reset(); self.when.setDate(d); self.ctx.scroll_to(self.form)
    def update_progress(self,*_):
        self.progressbar.setValue(sum(c.isChecked() for c in self.checks))
        self.progress.setText(f'{sum(c.isChecked() for c in self.checks)} / 4 · {sum(c.isChecked() for c in self.checks)*25}%')
    def refresh(self):
        if self.ctx.is_guest: return
        planner.init(self.ctx.conn)
        tracks=library_db.list_tracks(self.ctx.conn)
        self.tracks={r['id']:r for r in tracks}
        self.track.blockSignals(True); self.track.clear()
        for r in tracks: self.track.addItem(r['title'],r['id'])
        self.track.blockSignals(False)
        self.rows=planner.list_plans(self.ctx.conn)
        self.table.setRowCount(len(self.rows))
        for old in self.marked: self.calendar.setDateTextFormat(old,QTextCharFormat())
        self.marked=[]
        fmt=QTextCharFormat(); fmt.setBackground(QColor('#861c29')); fmt.setForeground(QColor('#ffffff'))
        for i,r in enumerate(self.rows):
            days=planner.days_until(r['release_date']); delta='—' if r['status']=='Released' else str(days)
            vals=[r['title'],r['release_date'],tr(r['status']),f"{r['checklist'].bit_count()}/4",delta, f"#{r['source_run_id']} · {r['source_score']:.2f}" if r['source_score'] is not None else '—']
            for j,val in enumerate(vals): self.table.setItem(i,j,table_item(val))
            d=QDate.fromString(r['release_date'],'yyyy-MM-dd'); self.calendar.setDateTextFormat(d,fmt); self.marked.append(d)
        self.empty.setVisible(not self.rows); self.table.setVisible(bool(self.rows)); self.table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded); self.table.setFixedHeight(min(360, 60+74*len(self.rows)))
        self.summary.setText(f"{tr('Total plans')}: {len(self.rows)}     ·     {tr('Scheduled')}: {sum(r['status']=='Scheduled' for r in self.rows)}     ·     {tr('Released')}: {sum(r['status']=='Released' for r in self.rows)}")
        self.reset()
        pending=getattr(self.ctx,'release_prefill',None)
        self.ctx.release_prefill=None
        if pending:
            title,run_id=pending
            for i in range(self.track.count()):
                if self.track.itemText(i)==title:
                    self.track.setCurrentIndex(i); self.source=run_id; self.show_source(); QTimer.singleShot(0, lambda: self.ctx.scroll_to(self.form) if self.ctx.window.current == "releases" else None); break
            else: self.ctx.notify(tr('Add this track to the catalogue first.'),'error')
    def show_source(self):
        self.source_label.setText(f"{tr('Source analysis')}: #{self.source}" if self.source is not None else tr('No source analysis selected.'))
    def track_changed(self,*_):
        self.source=None; self.show_source()
        row=getattr(self,'tracks',{}).get(self.track.currentData())
        self.artist.setText('тёмный принц' if row and 'тёмный принц' in row['producers'] else '')
        self.album.setText(row['album'] if row else '')
    def reset(self,*_):
        self.plan_id=None; self.delete_button.setEnabled(False); self.source=None; self.table.clearSelection(); self.track.setCurrentIndex(0); self.track_changed(); self.when.setDate(QDate.currentDate().addDays(7)); self.status.setCurrentIndex(0); self.notes.clear()
        for c in self.checks: c.setChecked(False)
        self.update_progress()
    def edit(self,row,*_):
        r=self.rows[row]; self.delete_button.setEnabled(True); self.plan_id=r['id']; self.track.setCurrentIndex(self.track.findData(r['track_id'])); self.artist.setText(r['artist']); self.album.setText(r['album']); self.when.setDate(QDate.fromString(r['release_date'],'yyyy-MM-dd')); self.status.setCurrentIndex(planner.STATUSES.index(r['status'])); self.notes.setPlainText(r['notes']); self.source=r['source_run_id']; self.show_source()
        for i,c in enumerate(self.checks): c.setChecked(bool(r['checklist'] & (1<<i)))
        self.update_progress()
        QTimer.singleShot(0, lambda: self.ctx.scroll_to(self.form) if self.ctx.window.current == 'releases' else None)
    def save(self,*_):
        try:
            planner.save(self.ctx.conn,self.track.currentData(),self.artist.text(),self.album.text(),self.when.date().toString('yyyy-MM-dd'),planner.STATUSES[self.status.currentIndex()],sum((1<<i) for i,c in enumerate(self.checks) if c.isChecked()),self.notes.toPlainText(),self.plan_id,self.source)
        except (ValueError,sqlite3.Error) as exc:
            msg=tr('A plan for this track and date already exists.') if isinstance(exc,sqlite3.IntegrityError) else tr(str(exc)); self.ctx.notify(msg,'error'); return
        self.refresh(); self.ctx.notify(tr('Release plan saved.'))
    def remove(self,*_):
        if self.plan_id is None: return
        if confirm_box(self,'Delete plan','Delete this release plan?','Delete',danger=True):
            planner.delete(self.ctx.conn,self.plan_id); self.refresh(); self.ctx.notify(tr('Release plan deleted.'))
