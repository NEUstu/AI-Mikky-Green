"""Mikky Green · local PySide studio. The GPU engine lives in a separate process."""
import math, os, sys, json, wave, re
from array import array
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
if '--self-test' in sys.argv or '--test-engine' in sys.argv:
    os.environ['QT_QPA_PLATFORM'] = 'offscreen'
from PySide6.QtCore import (QPointF,QRectF,Qt,QTimer,QUrl,QSize,
                            QProcess,QProcessEnvironment,Signal,QThread)
from PySide6.QtGui import (QFont,QFontDatabase,QIcon,QColor,QPainter,QPen,QPixmap,QPainterPath,
                           QLinearGradient,QDesktopServices,QBrush)
from PySide6.QtMultimedia import QAudioOutput,QMediaPlayer
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QHBoxLayout,
    QVBoxLayout,QComboBox,QPlainTextEdit,QFileDialog,QLineEdit,QSlider,QCheckBox,
    QStackedWidget,QFrame,QMessageBox,QProgressBar,QButtonGroup,QSizePolicy)

MAMBO=Path(os.getenv('MAMBO_HOME') or Path(sys.executable).resolve().parents[1])
ENGINE=MAMBO/'GPT-SoVITS/runtime/python.exe'
DEMO=ROOT/'示例/短句混读.wav'
SCRIPT="你好，欢迎来到花间电台。今天我们来试试三种语言。\nGood morning! Would you like a cup of coffee?\nおはようございます。今日はいい天気ですね。"
TABS=['文字配音','录音换声','歌曲翻唱','影视配音','视频创作']
TITLES=['写下想说的话','给录音换个音色','用原唱带出旋律','为片段重新配音','把声音做成视频']
HINTS=['',
       '尽量使用单人、少混响的干声。保留原录音的停连和时长。',
       '导入本地歌曲，分离人声、跟随原唱音高，再混回立体声伴奏。纯人声请关闭分离。',
       '处理第一条音轨中的所有人声，保留原画面。多人重叠对话不能分别指定角色。',
       '只为现有音频制作画面。口播可配同名 SRT，歌词版支持同名 LRC、SRT 和封面图。']
MODES=[[],[('换声录音  ·  WAV','record')],[('翻唱音频  ·  WAV','song'),('雨景歌词  ·  MP4 + WAV','songcover'),('海岸手记  ·  MP4 + WAV','songmv')],
       [('原片换声  ·  MP4','film')],[('花间口播  ·  MP4','talk'),('雨景歌词  ·  MP4','cover'),('海岸手记  ·  MP4','mv')]]
LANG=[('自动混读','auto'),('中文','zh'),('English','en'),('日本語','ja')]

CSS="""
QWidget {font: 14px "Microsoft YaHei UI"; color:#204e46;}
QWidget#studio { background:#f6f6ee; }
QFrame#sheet { background:#fffefa;border-radius:21px;border:1px solid #e0e6d8; }
QWidget#paper { background:#f7f8f2;border-radius:14px;border:1px solid #dee8dc; }
QWidget#deck { background:#12483e;border-radius:18px; }
QLabel {background:transparent; border:0;}
QLabel#title {font-size:23px; font-weight:700;color:#153f36;}
QLabel#logo {font-size:22px;font-weight:700;letter-spacing:2px;}
QLabel#en {font:bold 10px 'Segoe UI';letter-spacing:2px;color:#63857b;}
QLabel#small {font-size:13px;color:#5c776f;}
QLabel#light {font-size:14px;color:#fffdee;font-weight:600;}
QLabel#sub {font:12px 'Segoe UI';color:#bfdbcd;}
QLabel#tag {color:#ac6140; font:bold 11px 'Segoe UI';letter-spacing:1px;}
QPushButton {background:#edf3ec; border:0;border-radius:9px;padding:7px 12px;color:#296251;font-weight:600;}
QPushButton:hover {background:#dcebdd;}
QPushButton:pressed {background:#c3dfd2;}
QPushButton:disabled {color:#93a298;}
QPushButton#nav {font-size:15px;background:transparent;border-radius:16px; padding:9px 15px; color:#59756b;}
QPushButton#nav:hover {background:#e5eee3;}
QPushButton#nav:checked {background:#d9ebe0;color:#0d5545;}
QPushButton#ghost {background:transparent;padding:6px 10px;font-size:13px;color:#437266;}
QPushButton#ghost:hover {background:#e7f0e7;}
QPushButton#primary {font-size:16px; background:#106651;color:white; border-radius:13px; padding:11px 26px;}
QPushButton#primary:hover{background:#0b7961;}
QPushButton#primary:checked {background:#a84f35;}
QPushButton#play {background:#ffda91;color:#174339;border-radius:23px;font-size:19px;font-family:"Segoe UI Symbol";padding:0;}
QPushButton#play:hover{background:#ffebbc;}
QPushButton#dark {background:#286154;color:#fffef1;padding:8px 15px;}
QPushButton#dark:hover{background:#367566;}
QPushButton#picker{background:#f1f6ee;border:2px dashed #b7d3bf;border-radius:15px;font-weight:600;font-size:16px;}
QPushButton#picker:hover{background:#e4f4e8;}
QPlainTextEdit {color:#254a44;background:transparent;padding:6px 9px; font:17px "Microsoft YaHei UI"; border:0;selection-background-color:#b5dacc; selection-color:#164035;}
QLineEdit,QComboBox {background:#f5f7ef; border:1px solid #dfe7db; border-radius:9px; padding:7px 10px; min-height:20px;}
QLineEdit:focus,QComboBox:focus {border-color:#67aa92;}
QComboBox::drop-down {border:none;width:21px;}
QComboBox QAbstractItemView {background:#fffef9;selection-background-color:#c1e1d4;selection-color:#123a32;outline:none;padding:4px;}
QSlider::groove:horizontal {height:5px;background:#dfebe2;border-radius:2px;}
QSlider::sub-page:horizontal {background:#60a88f;border-radius:2px;}
QSlider::handle:horizontal {width:14px;margin:-5px 0;background:#19785e;border-radius:7px;}
QCheckBox {spacing:7px;font-size:13px;}
QProgressBar { border:0;background:#ebeee5; border-radius:2px; }
QProgressBar::chunk {background:#e8ab66;}
QToolTip {color:#153f36;background:#fffef8;border:1px solid #dfe7db;padding:6px;}
"""

def label(s,kind=''):
    w=QLabel(s)
    w.setTextFormat(Qt.PlainText)
    w.setObjectName(kind)
    return w

def button(s,fn,kind=''):
    w=QPushButton(s)
    w.setObjectName(kind)
    w.setCursor(Qt.PointingHandCursor)
    w.clicked.connect(fn)
    return w

def box(parent=None,vertical=False,margin=0,gap=10):
    b=(QVBoxLayout if vertical else QHBoxLayout)(parent)
    b.setContentsMargins(margin,margin,margin,margin)
    b.setSpacing(gap)
    return b

class Choice(QComboBox):
    def paintEvent(self,event):
        super().paintEvent(event)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#537c6a'),1.6,Qt.SolidLine,Qt.RoundCap))
        x,y=self.width()-13,self.height()//2
        p.drawLine(x-4,y-2,x,y+2)
        p.drawLine(x,y+2,x+4,y-2)
        p.end()

def combo(values):
    w=Choice()
    for title,key in values:w.addItem(title,key)
    w.setCursor(Qt.PointingHandCursor)
    return w

def cut(widget,text,width):
    widget.setToolTip(text)
    widget.setText(widget.fontMetrics().elidedText(text,Qt.ElideMiddle,max(70,width)))

def timestamp(ms):
    secs=int(ms/1000)
    return '%02d:%02d'%(secs//60,secs%60)

def flower():
    canvas=QPixmap(104,104)
    canvas.fill(Qt.transparent)
    p=QPainter(canvas)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(52,52)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#1c6350'))
    p.drawEllipse(QPointF(0,0),50,50)
    p.rotate(-12)
    p.setBrush(QColor('#fff6db'))
    for _ in range(6):
        p.drawEllipse(QRectF(-11,-36,22,33))
        p.rotate(60)
    p.setBrush(QColor('#f7bc69'))
    p.drawEllipse(QPointF(0,0),10,10)
    p.end()
    return canvas.scaled(48,48,Qt.KeepAspectRatio,Qt.SmoothTransformation)

class Portrait(QWidget):
    def __init__(self):
        super().__init__()
        self.img=QPixmap(str(ROOT/'host.png'))
        self.level=0.
        self.live=False
        self.setMinimumWidth(280)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.setToolTip('原创 2D 立绘，按试听音量联动口型')
    def show_level(self,value,playing):
        self.level=value
        self.live=playing
        self.update()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        w,h=self.width(),self.height()
        clip=QPainterPath()
        clip.addRoundedRect(QRectF(0,0,w,h),21,21)
        p.setClipPath(clip)
        p.fillRect(self.rect(),QColor('#a7cfc1'))
        scale=max(w/1024,h/1536)
        p.save()
        p.translate((w-1024*scale)/2,(h-1536*scale)*.39)
        p.scale(scale,scale)
        p.drawPixmap(0,0,self.img)
        a=self.level
        if a>.045:
            p.translate(526,681)
            d=4+a*34
            lip=QPainterPath(QPointF(-31,-2))
            lip.cubicTo(-13,5-12*a,12,5-12*a,31,-3)
            lip.cubicTo(19,d*1.3,-18,d*1.3,-31,-2)
            p.setPen(QPen(QColor('#9f5352'),2.6))
            p.setBrush(QColor('#983d4a'))
            p.drawPath(lip)
            p.setClipPath(lip,Qt.IntersectClip)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#f18f86'))
            p.drawEllipse(QRectF(-24,d*.5,48,d))
            if a>.34:
                p.setBrush(QColor('#fff3df'))
                p.drawEllipse(QRectF(-28,-12,56,13))
        p.restore()
        g=QLinearGradient(0,h-165,0,h)
        g.setColorAt(0,QColor(9,53,42,0))
        g.setColorAt(1,QColor(8,48,38,232))
        p.fillRect(self.rect(),g)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16,70,53,200))
        p.drawRoundedRect(QRectF(17,17,105,28),14,14)
        p.setBrush(QColor('#ffb38c' if self.live else '#d9efa2'))
        p.drawEllipse(QPointF(33,31),4,4)
        p.setPen(QColor('#fffcea'))
        p.setFont(QFont('Segoe UI',9,QFont.Bold))
        p.drawText(44,35,'ON AIR' if self.live else 'STANDBY')
        p.setFont(QFont('Microsoft YaHei UI',17,QFont.Bold))
        p.drawText(22,h-48,'明前奶绿')
        p.setFont(QFont('Microsoft YaHei UI',10))
        p.drawText(22,h-22,'AI 音色   /   原创 2D 口型联动')
        p.setPen(QPen(QColor('#ffe4a8'),3.6,Qt.SolidLine,Qt.RoundCap))
        for i,b in enumerate((.25,.7,1,.43,.72,.18)):
            x=w-65+7*i
            r=b*(7+13*a)
            p.drawLine(QPointF(x,h-49-r),QPointF(x,h-49+r))
        p.end()

class Envelope(QThread):
    result=Signal(str,object,int)
    def __init__(self,path,owner):
        super().__init__(owner)
        self.path=path
    def run(self):
        levels=array('f')
        ms=0
        try:
            with wave.open(str(self.path),'rb') as f:
                if f.getsampwidth()!=2:return
                rate=f.getframerate()
                ms=round(f.getnframes()*1000/rate)
                step=max(1,round(rate*.03))
                while not self.isInterruptionRequested():
                    pcm=array('h',f.readframes(step))
                    if not pcm:break
                    v=pcm[::max(1,len(pcm)//60)]
                    rms=math.sqrt(sum(s*s for s in v)/max(1,len(v)))/32768.
                    levels.append(min(1,max(0,(rms-.005)*6.4)**.68))
        except (EOFError,wave.Error,OSError):
            pass
        finally:
            self.result.emit(str(self.path),levels,ms)

class Wave(QWidget):
    seek=Signal(float)
    def __init__(self):
        super().__init__()
        self.pos=0.
        self.levels=[]
        self.setFixedHeight(50)
        self.setCursor(Qt.PointingHandCursor)
    def mousePressEvent(self,e):
        self.seek.emit(min(1.,max(0.,e.position().x()/self.width())))
    mouseMoveEvent=mousePressEvent
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w=self.width()
        n=len(self.levels)
        for x in range(3,w,5):
            a=int(x*n/w)
            b=max(a+1,int((x+5)*n/w))
            y=1.4+17*max(self.levels[a:b:max(1,(b-a)//20)],default=0)
            color='#f7d689' if x<w*self.pos else '#74ae9b'
            p.setPen(QPen(QColor(color),2.8,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(x,25-y),QPointF(x,25+y))
        p.end()

class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('奶绿花间电台    /    AI Mikky Green   ·   4.0')
        self.setObjectName('studio')
        self.setWindowIcon(QIcon(str(ROOT/'app.ico')))
        self.setMinimumSize(990,660)
        self.resize(1140,766)
        self.setAcceptDrops(True)
        self.folder=ROOT/'作品'
        self.page=0
        self.sources={}
        self.page_settings={}
        self.current=None
        self.video=None
        self.jobs=[]
        self.busy=False
        self.review=''
        self.pending=None
        self.error=''
        self.request=None
        self.take=None
        self.seed=2026
        self.retiring=False
        self.cancelled=False
        self.buffer=b''
        self.time_ms=0
        self.player=QMediaPlayer(self)
        self.speaker=QAudioOutput(self)
        self.player.setAudioOutput(self.speaker)
        self.player.playbackStateChanged.connect(self.play_state)
        self.player.positionChanged.connect(self.position)
        self.player.errorOccurred.connect(self.play_error)
        self.tick=QTimer(self,interval=30)
        self.tick.timeout.connect(lambda:self.position(self.player.position()))
        self.job=QProcess(self)
        self.job.setWorkingDirectory(str(ROOT))
        env=QProcessEnvironment.systemEnvironment()
        for key,value in [('PYTHONUTF8','1'),('PYTHONIOENCODING','utf-8'),('PYTHONDONTWRITEBYTECODE','1')]:
            env.insert(key,value)
        self.job.setProcessEnvironment(env)
        self.job.started.connect(self.send)
        self.job.readyReadStandardOutput.connect(self.messages)
        self.job.readyReadStandardError.connect(self.job.readAllStandardError)
        self.job.errorOccurred.connect(self.job_error)
        self.job.finished.connect(self.finished)
        self.idle=QTimer(self,singleShot=True,interval=115000)
        self.idle.timeout.connect(self.release)

        main=box(self,True,22,16)
        head=box(gap=11)
        icon=QLabel()
        icon.setPixmap(flower())
        head.addWidget(icon)
        mark=box(vertical=True,gap=0)
        mark.addWidget(label('花间电台','logo'))
        mark.addWidget(label('MIKKY GREEN','en'))
        head.addLayout(mark)
        head.addStretch()
        self.nav=QButtonGroup(self)
        for i,name in enumerate(TABS):
            tab=button(name,lambda _,i=i:self.switch(i),'nav')
            tab.setCheckable(True)
            self.nav.addButton(tab,i)
            head.addWidget(tab)
        head.addStretch()
        head.addWidget(button('作品目录  ↗',self.open_folder))
        main.addLayout(head)
        center=box(gap=17)
        main.addLayout(center,1)
        sheet=QFrame()
        sheet.setObjectName('sheet')
        self.panel=box(sheet,True,23,12)
        top=box()
        self.eyebrow=label('','tag')
        self.h1=label('','title')
        top.addWidget(self.h1)
        top.addStretch()
        top.addWidget(self.eyebrow)
        self.panel.addLayout(top)
        self.stack=QStackedWidget()
        self.panel.addWidget(self.stack,1)
        self.text_controls()
        self.media_controls()
        self.actionbar()
        center.addWidget(sheet,64)
        self.face=Portrait()
        center.addWidget(self.face,36)
        main.addWidget(self.deck())
        self.switch(0)
        if DEMO.exists():self.load(DEMO)
        else:self.play.setEnabled(False)

    def text_controls(self):
        page=QWidget()
        self.stack.addWidget(page)
        layout=box(page,True,gap=12)
        surface=QFrame()
        surface.setObjectName('paper')
        card=box(surface,True,8,2)
        self.editor=QPlainTextEdit()
        self.editor.setMinimumHeight(82)
        self.editor.setAcceptDrops(False)
        self.editor.setPlaceholderText('粘贴任意长度的文稿，或拖入 TXT 文件…')
        self.editor.setPlainText(SCRIPT)
        card.addWidget(self.editor,1)
        bar=box(gap=3)
        bar.addWidget(button('导入 TXT',self.pick,'ghost'))
        for s in ['短停','长停']:
            bar.addWidget(button('＋ '+s,lambda _,t=s:self.insert(t),'ghost'))
        self.tag=combo([('指定语言',None),('中文','zh'),('英语','en'),('日语','ja'),('恢复自动','auto')])
        self.tag.activated.connect(self.tag_text)
        self.tag.setToolTip('选中文字可只标注该部分。未选中时，从光标开始指定语言。')
        bar.addWidget(self.tag)
        bar.addStretch()
        self.count=label('','small')
        self.editor.textChanged.connect(self.count_chars)
        self.count_chars()
        bar.addWidget(self.count)
        bar.addWidget(button('清空',self.editor.clear,'ghost'))
        card.addLayout(bar)
        layout.addWidget(surface,1)
        line=box(gap=14)
        self.lang=combo(LANG)
        self.tone=combo([('日常聊天','chat'),('轻快活泼','lively'),('柔和舒缓','calm'),('平稳旁白','steady')])
        self.quality=combo([('清澈降噪','clear'),('原始音质','original')])
        for name,w in [('语言',self.lang),('语气',self.tone),('音质',self.quality)]:
            col=box(vertical=True,gap=6)
            col.addWidget(label(name,'small'))
            col.addWidget(w)
            line.addLayout(col,1)
        layout.addLayout(line)
        line=box(gap=14)
        line.addWidget(label('语速','small'))
        self.speed=QSlider(Qt.Horizontal)
        self.speed.setRange(70,140)
        self.speed.setValue(100)
        self.speed.setPageStep(5)
        self.speedvalue=label('1.00 ×')
        self.speedvalue.setFixedWidth(57)
        self.speed.valueChanged.connect(lambda i:self.speedvalue.setText('%.2f ×'%(i/100)))
        line.addWidget(self.speed,1)
        line.addWidget(self.speedvalue)
        self.reviewbox=QCheckBox('自动校读与重试')
        self.reviewbox.setChecked(True)
        self.reviewbox.setToolTip('逐段识别合成结果，对疑似漏字的片段重试。耗时较长。')
        line.addWidget(self.reviewbox)
        layout.addLayout(line)

    def media_controls(self):
        page=QWidget()
        self.stack.addWidget(page)
        layout=box(page,True,gap=12)
        self.hint=label('','small')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.pickfile=button('',self.pick,'picker')
        self.pickfile.setMinimumHeight(78)
        self.pickfile.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        layout.addWidget(self.pickfile,1)
        self.media_options=QWidget()
        row=box(self.media_options)
        self.stems=QCheckBox('分离人声并保留背景')
        row.addWidget(self.stems)
        row.addStretch()
        self.voice_lang=combo(LANG)
        row.addWidget(self.voice_lang)
        self.voice_quality=combo([('清澈降噪','clear'),('原始音质','original')])
        row.addWidget(self.voice_quality)
        layout.addWidget(self.media_options)
        self.use_last=button('使用下方试听音频',self.last_audio)
        layout.addWidget(self.use_last)
        self.transcript=QLineEdit()
        self.transcript.setPlaceholderText('可选 · 填入对应台词或歌词，留空自动识别')
        layout.addWidget(self.transcript)
        row=box()
        self.mode=Choice()
        self.mode.currentIndexChanged.connect(self.mode_changed)
        row.addWidget(label('导出','small'))
        row.addWidget(self.mode)
        self.video_title=QLineEdit()
        self.video_title.setPlaceholderText('视频标题（可选）')
        row.addWidget(self.video_title,1)
        row.addStretch(0)
        layout.addLayout(row)

    def actionbar(self):
        self.progress=QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(3)
        self.progress.setRange(0,100)
        self.progress.setValue(0)
        self.panel.addWidget(self.progress)
        bar=box()
        info=box(vertical=True,gap=3)
        self.notice=label('','small')
        self.notice.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        self.detail=label('','small')
        self.detail.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        info.addWidget(self.notice)
        info.addWidget(self.detail)
        bar.addLayout(info,1)
        self.action=button('',self.start_stop,'primary')
        self.action.setCheckable(True)
        self.action.setMinimumWidth(150)
        bar.addWidget(self.action)
        self.panel.addLayout(bar)

    def deck(self):
        panel=QFrame()
        panel.setObjectName('deck')
        line=box(panel,gap=19)
        line.setContentsMargins(20,15,20,15)
        self.play=button('▶',self.toggle,'play')
        self.play.setFixedSize(46,46)
        line.addWidget(self.play)
        left=box(vertical=True,gap=4)
        self.track=label('等待生成','light')
        self.track.setFixedWidth(195)
        self.timing=label('00:00   /   00:00','sub')
        left.addWidget(self.track)
        left.addWidget(self.timing)
        line.addLayout(left)
        self.wave=Wave()
        self.wave.seek.connect(self.seek)
        line.addWidget(self.wave,1)
        self.reviewplay=button('定位疑点',self.seek_review,'dark')
        self.reviewplay.hide()
        line.addWidget(self.reviewplay)
        self.movie=button('打开视频  ↗',lambda:self.open_path(self.video),'dark')
        self.movie.hide()
        line.addWidget(self.movie)
        self.create=button('制作视频  →',self.make_video,'dark')
        self.create.setEnabled(False)
        line.addWidget(self.create)
        return panel

    def insert(self,tag):
        self.editor.insertPlainText('['+tag+']')
        self.editor.setFocus()
    def tag_text(self,index):
        tag=self.tag.itemData(index)
        if not tag:return
        c=self.editor.textCursor()
        value=c.selectedText().replace('\u2029','\n')
        self.editor.insertPlainText('['+tag+']'+value+('[auto]' if value and tag!='auto' else ''))
        self.tag.setCurrentIndex(0)
        self.editor.setFocus()
    def count_chars(self):
        self.count.setText(f'{self.editor.document().characterCount()-1:,} 字')
    def notify(self,s):
        cut(self.notice,s,max(250,self.notice.width()-3) if self.isVisible() else 378)
    def switch(self,i):
        if self.busy:return
        if self.page:
            self.page_settings[self.page]=(self.mode.currentIndex(),self.stems.isChecked(),
                self.transcript.text(),self.video_title.text())
        self.page=i
        self.nav.button(i).setChecked(True)
        self.stack.setCurrentIndex(int(i!=0))
        self.h1.setText(TITLES[i])
        self.eyebrow.setText(('01    /    SCRIPT','02    /    VOICE','03    /    COVER','04    /    DUB','05    /    VIDEO')[i])
        self.hint.setText(HINTS[i])
        self.media_options.setVisible(i!=4)
        self.transcript.setVisible(i!=4)
        self.use_last.setVisible(i==4)
        self.use_last.setEnabled(bool(self.current))
        index,stems,words,title=self.page_settings.get(i,(0,i in (2,3),'',''))
        self.stems.setChecked(stems)
        self.transcript.setText(words)
        self.video_title.setText(title)
        self.mode.clear()
        for title,key in MODES[i]:self.mode.addItem(title,key)
        if i:self.mode.setCurrentIndex(index)
        self.mode_changed()
        self.show_source()
        self.set_busy(False)
        self.notify(['支持长文，按标点和语言自动分段','支持 WAV、MP3、M4A 等音频','请选择本机已获授权的歌曲或演唱视频','导入含音轨的 MP4、MKV 或 MOV','选择已有录音，或使用下方试听音频'][i])
    def mode_changed(self):
        mode=self.mode.currentData()
        self.video_title.setVisible(mode in ('songmv','mv','talk','cover','songcover'))
        self.detail.setText('48 kHz  ·  WAV ＋ SRT' if not self.page else (self.mode.currentText() or ''))
    def show_source(self):
        p=self.sources.get(self.page)
        if p:
            cut(self.pickfile,p.name,435)
            self.pickfile.setToolTip(str(p)+'\n点击重新选择')
        else:
            self.pickfile.setText('＋    拖放文件到这里，或点击选择')
            self.pickfile.setToolTip('选择本机文件')
    def choose(self,p):
        if self.busy:return
        if p.suffix.lower()=='.txt':
            try:
                data=p.read_bytes()
                try:s=data.decode('utf-8-sig')
                except UnicodeDecodeError:s=data.decode('gb18030')
                if self.page:self.switch(0)
                self.editor.selectAll()
                self.editor.insertPlainText(s)
                self.notify('已导入 '+p.name+'，按 Ctrl + Z 可撤销')
            except (OSError,UnicodeError):self.notify('无法读取，请使用 UTF-8 文本')
            return
        if self.page==0:self.switch(3 if p.suffix.lower() in ('.mp4','.mkv','.mov','.avi') else 1)
        if self.sources.get(self.page)!=p:
            self.transcript.clear()
            self.video_title.clear()
        self.sources[self.page]=p
        self.show_source()
        self.notify('已选择文件，可开始制作')
    def pick(self):
        f='文稿 (*.txt)' if not self.page else '音频与视频 (*.wav *.mp3 *.aac *.m4a *.flac *.ogg *.mp4 *.mov *.mkv *.webm *.avi);;所有文件 (*.*)'
        p,_=QFileDialog.getOpenFileName(self,'选择本地文件','',f)
        if p:self.choose(Path(p))
    def dragEnterEvent(self,e):
        if not self.busy and e.mimeData().hasUrls() and e.mimeData().urls()[0].isLocalFile():e.acceptProposedAction()
    def dropEvent(self,e):
        p=Path(e.mimeData().urls()[0].toLocalFile())
        if p.is_file():self.choose(p)
    def last_audio(self):
        if self.current:self.choose(self.current)
    def make_video(self):
        if self.busy:return
        self.switch(4)
        self.last_audio()
    def open_folder(self):
        self.folder.mkdir(exist_ok=True)
        self.open_path(self.folder)
    def open_path(self,p):
        if not p or not p.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
            self.notify('无法打开文件，请检查作品目录')

    def set_busy(self,b):
        self.busy=b
        self.action.setChecked(b)
        self.action.setText('停止生成' if b else ('生成配音','开始换声','开始翻唱','生成配音','制作视频')[self.page])
        self.stack.setEnabled(not b)
        self.create.setEnabled(bool(self.current) and not b)
        for tab in self.nav.buttons():tab.setEnabled(not b)
        if b:self.progress.setRange(0,0)
        else:
            self.progress.setRange(0,100)
            self.progress.setValue(0)

    def arguments(self):
        if self.page==0:
            text=self.editor.toPlainText().strip()
            if not text:raise ValueError('请先输入文稿')
            args=['--text='+text,'--lang',self.lang.currentData(),'--style',self.tone.currentData(),
                  '--quality',self.quality.currentData(),'--speed',str(self.speed.value()/100)]
            if not self.reviewbox.isChecked():args.append('--fast')
            return args,'.wav'
        mode=self.mode.currentData()
        p=self.sources.get(self.page)
        if not p or not p.is_file():raise ValueError('请选择本地媒体文件')
        args=['--media',str(p),'--mode',mode,'--title='+(self.video_title.text().strip() or p.stem)]
        if self.page!=4:
            args+=['--stems' if self.stems.isChecked() else '--no-stems','--lang',self.voice_lang.currentData(),
                   '--quality',self.voice_quality.currentData(),'--transcript='+self.transcript.text().strip()]
        return args,('.wav' if mode in ('record','song') else '.mp4')

    def start_stop(self):
        self.action.setChecked(self.busy)
        if self.busy:
            self.cancelled=True
            self.request=None
            self.job.kill()
            self.notify('正在停止…')
            return
        try:
            args,ext=self.arguments()
            if not ENGINE.is_file():raise ValueError('找不到 GPT-SoVITS，请检查 MAMBO_HOME')
            if self.page!=4 and not (ROOT/'models/voice.json').is_file():
                raise ValueError('本地缺少 models/voice.json，请安装音色包')
            self.folder.mkdir(exist_ok=True,parents=True)
        except (ValueError,OSError) as e:
            self.notify(str(e))
            return
        self.player.stop()
        self.error=self.review=''
        self.cancelled=False
        self.idle.stop()
        self.set_busy(True)
        ident=tuple(args)
        if self.take!=ident:self.seed=2026
        self.take=ident
        stamp=datetime.now().strftime('%m%d_%H%M%S')
        self.pending=self.folder/(TABS[self.page]+'_'+stamp+'_'+uuid4().hex[:4]+ext)
        msg=args+['--seed',str(self.seed),'--out',str(self.pending)]
        self.request=(json.dumps(msg,ensure_ascii=False)+'\n').encode('utf8')
        self.notify('正在启动，首次加载模型需要一些时间…')
        if self.retiring:return
        if self.job.state()==QProcess.Running:self.send()
        else:self.launch()
    def launch(self):
        self.buffer=b''
        self.job.start(str(ENGINE),['-B','-u',str(ROOT/'voice.py'),'--serve'])
    def send(self):
        if self.request is not None:
            if self.job.write(self.request)!=len(self.request):
                self.error='模型通信失败，请重试'
                self.job.kill()
            self.request=None
    def release(self):
        if not self.busy and self.job.state()==QProcess.Running:
            self.retiring=True
            self.job.kill()
    def messages(self):
        data=self.buffer+bytes(self.job.readAllStandardOutput())
        lines=data.split(b'\n')
        self.buffer=lines.pop()
        for raw in lines:
            if self.cancelled or not self.busy:continue
            s=raw.decode('utf8','replace').strip()
            if s.startswith('STATUS '):
                self.notify(s[7:])
                m=re.search(r'(\d+)/(\d+) 段',s)
                percent=re.search(r'(\d+)%',s)
                if m or percent:
                    self.progress.setRange(0,100)
                    self.progress.setValue(min(99,int(percent[1]) if percent else int(100*(int(m[1])-1)/max(1,int(m[2])))))
            elif s.startswith('REVIEW '):self.review=s[7:]
            elif s.startswith('ERROR '):self.complete(s[6:])
            elif s=='DONE':self.complete()
    def job_error(self,err):
        if err==QProcess.FailedToStart and self.busy:
            self.complete('无法启动 GPT-SoVITS，请检查路径')
        elif err in (QProcess.ReadError,QProcess.WriteError) and self.busy:
            self.error='模型通信失败，请重试'
            self.job.kill()
    def finished(self,*args):
        self.messages()
        if self.retiring:
            self.retiring=False
            if self.busy and not self.cancelled:
                self.launch()
                return
        if self.busy:
            cause='任务已停止。用相同文稿和参数可续做。' if self.page==0 else '任务已停止'
            self.complete(cause if self.cancelled else self.error or '模型意外退出，请检查显存和本地文件')
    def complete(self,error=''):
        self.request=None
        self.set_busy(False)
        self.idle.start()
        dest=self.pending
        self.error=error
        if not error and (not dest or not dest.exists()):self.error='没有找到输出文件'
        if self.error:
            self.notify(self.error)
            if self.page==2 and dest and dest.with_suffix('.wav').exists():
                self.load(dest.with_suffix('.wav'))
                self.detail.setText('已保留换唱音频，可改用视频创作导出')
            return
        self.progress.setValue(100)
        self.seed+=149
        if dest.suffix=='.wav':
            self.load(dest)
            if self.review:
                self.cues=[int(x) for x in self.review.split(',') if x.isdigit()]
                self.reviewplay.setVisible(bool(self.cues))
                self.reviewplay.setToolTip('依次试听字幕段 '+self.review)
        else:
            if self.page==2:self.load(dest.with_suffix('.wav'))
            self.video=dest
            self.movie.show()
            self.movie.setToolTip(str(dest))
        self.notify('已完成，请试听字幕第 '+self.review+' 段' if self.review else '已保存到作品目录')
        cut(self.detail,dest.name,max(200,self.detail.width()-6))

    def load(self,p):
        self.player.stop()
        self.reviewplay.hide()
        self.current=p
        self.video=None
        self.movie.hide()
        self.time_ms=0
        self.wave.levels=[]
        self.position(0)
        self.player.setSource(QUrl.fromLocalFile(str(p)))
        cut(self.track,('试听示例  ·  三语混读' if p==DEMO else p.stem),193)
        self.create.setEnabled(not self.busy)
        self.play.setEnabled(True)
        self.use_last.setEnabled(True)
        worker=Envelope(p,self)
        self.jobs.append(worker)
        worker.result.connect(self.envelope)
        worker.finished.connect(lambda:self.dispose(worker))
        worker.start()
    def dispose(self,worker):
        if worker in self.jobs:self.jobs.remove(worker)
        worker.deleteLater()
    def envelope(self,path,levels,ms):
        if self.current==Path(path):
            self.time_ms=ms or self.player.duration()
            self.wave.levels=levels
            self.position(self.player.position())
    def toggle(self):
        if self.player.playbackState()==QMediaPlayer.PlayingState:self.player.pause()
        elif self.current:
            if self.player.mediaStatus()==QMediaPlayer.EndOfMedia:self.player.setPosition(0)
            self.player.play()
    def play_state(self,state):
        playing=state==QMediaPlayer.PlayingState
        self.play.setText('Ⅱ' if playing else '▶')
        if playing:self.tick.start()
        else:
            self.tick.stop()
            self.face.show_level(0,False)
    def position(self,ms):
        total=self.time_ms or self.player.duration()
        self.timing.setText(timestamp(ms)+'    /    '+timestamp(total)+'      ·      WAV')
        self.wave.pos=ms/max(1,total)
        self.wave.update()
        if self.player.playbackState()==QMediaPlayer.PlayingState:
            i=ms//30
            y=self.wave.levels[i] if i<len(self.wave.levels) else 0.
            self.face.show_level(.3*self.face.level+.7*y,True)
    def play_error(self,*args):
        if not self.busy:self.notify('试听失败，可从作品目录打开音频')
    def seek(self,x):
        self.player.setPosition(round(x*(self.time_ms or self.player.duration())))
    def seek_review(self):
        number=self.cues.pop(0)
        self.cues.append(number)
        try:
            with self.current.with_suffix('.srt').open(encoding='utf-8-sig') as f:
                for line in f:
                    if line.strip()==str(number):
                        stamp=next(f).split(' --> ')[0]
                        if not re.fullmatch(r'\d+:\d\d:\d\d,\d{3}',stamp):continue
                        h,m,s,ms=map(int,re.split('[:,]',stamp))
                        self.player.setPosition(max(0,((h*60+m)*60+s)*1000+ms-120))
                        self.player.play()
                        self.notify('正在试听第 %s 段，请核对字音'%number)
                        return
        except (OSError,ValueError,StopIteration):
            pass
        self.notify('未找到对应的字幕时间，请检查 SRT 文件')
    def closeEvent(self,event):
        self.player.stop()
        self.idle.stop()
        self.cancelled=True
        self.busy=False
        if self.job.state()!=QProcess.NotRunning:
            self.job.kill()
            self.job.waitForFinished(3500)
        for w in self.jobs:
            w.requestInterruption()
            w.wait()
        event.accept()

def main():
    app=QApplication(sys.argv)
    if not QFontDatabase.families():
        fonts=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'
        for path in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf','seguisym.ttf'):
            QFontDatabase.addApplicationFont(str(fonts/path))
        app.setFont(QFont('Microsoft YaHei UI',10))
    app.setStyle('Fusion')
    app.setStyleSheet(CSS)
    win=Studio()
    screen=app.primaryScreen().availableGeometry()
    win.resize(min(1140,screen.width()-25),min(766,screen.height()-52))
    win.show()
    if '--self-test' in sys.argv or '--test-engine' in sys.argv:
        out=ROOT/'work'
        out.mkdir(exist_ok=True)
        win.folder=out/'window-test'
        def check():
            try:
                win.resize(1140,762)
                app.processEvents()
                assert win.grab().save(str(out/'studio.png'))
                win.editor.setPlainText(SCRIPT*28)
                assert win.arguments()[0][0].endswith(SCRIPT*28)
                for i in range(1,5):
                    win.switch(i)
                    assert win.mode.count()==len(MODES[i])
                    if DEMO.exists():
                        win.choose(DEMO)
                        for j,item in enumerate(MODES[i]):
                            win.mode.setCurrentIndex(j)
                            assert win.arguments()[0][3]==item[1]
                    if i==2:
                        win.mode.setCurrentIndex(1)
                        win.face.show_level(.83,True)
                        win.resize(1000,666)
                        app.processEvents()
                        assert win.grab().save(str(out/'studio-song.png'))
                if '--test-engine' in sys.argv:
                    win.switch(4)
                    win.choose(DEMO)
                    win.mode.setCurrentIndex(0)
                    win.start_stop()
                    def done():
                        if win.busy:
                            QTimer.singleShot(400,done)
                            return
                        print('Engine UI',win.notice.toolTip(),win.video,flush=True)
                        ok=bool(win.video and win.video.is_file() and not win.error)
                        win.close()
                        app.exit(0 if ok else 1)
                    QTimer.singleShot(400,done)
                else:
                    print('Studio self-test OK',ENGINE,ENGINE.is_file(),flush=True)
                    win.close()
                    app.exit(0 if ENGINE.is_file() else 1)
            except BaseException:
                import traceback
                traceback.print_exc()
                win.close()
                app.exit(1)
        QTimer.singleShot(550,check)
    return app.exec()

if __name__=='__main__':
    sys.exit(main())
