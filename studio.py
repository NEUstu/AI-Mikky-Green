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

from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QDialog,QListWidget,QDialogButtonBox,QGridLayout,QAbstractItemView
from PySide6.QtCore import QStandardPaths
from PySide6.QtMultimedia import QMediaDevices
from wardrobe import ASSETS,STYLES,styled_model
from avatar import Portrait
from chrome import icon,Stamp,css
from voicefx import PRESETS,Capture,offline_filter

HOME=ROOT.parent if ROOT.name.lower()=='app' else ROOT
MAMBO=Path(os.getenv('MAMBO_HOME') or Path(sys.executable).resolve().parents[1])
ENGINE=HOME/'engine/runtime/python.exe'
if ROOT.name.lower()!='app' and not ENGINE.is_file():ENGINE=MAMBO/'GPT-SoVITS/runtime/python.exe'
FFMPEG=HOME/'runtime/ffmpeg.exe'
if not FFMPEG.is_file():FFMPEG=ENGINE.with_name('ffmpeg.exe')
DEMO=ASSETS/'welcome.wav'
TEST='--self-test' in sys.argv or '--test-engine' in sys.argv
DATA=Path(os.environ.get('MIKKY_DATA') or HOME)
def preferences():
    global DATA
    try:
        DATA.mkdir(exist_ok=True,parents=True)
        with (DATA/('.write-'+uuid4().hex)).open('xb') as f:pass
        Path(f.name).unlink()
    except OSError:
        DATA=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        DATA.mkdir(parents=True,exist_ok=True)
    if not TEST:
        try:
            pref=json.loads((DATA/'settings.json').read_text('utf8'))
            if isinstance(pref,dict):return pref
        except (ValueError,OSError):pass
    return {}
SCRIPT="你好，欢迎来到花间电台。今天我们来试试三种语言。\nGood morning! Would you like a cup of coffee?\nおはようございます。今日はいい天気ですね。"
TABS=['文字配音','录音换声','歌曲翻唱','影视配音','视频创作','麦克风','声音特效','人声分离']
TITLES=['文字配音','录音换声','歌曲翻唱','影视配音','视频创作','麦克风变声','声音特效','人声分离']
HINTS=['',
       '尽量使用单人、少混响的干声。保留原录音的停连和时长。',
       '导入本地歌曲，分离人声、跟随原唱音高，再混回立体声伴奏。纯人声请关闭分离。',
       '处理第一条音轨中的所有人声，保留原画面。多人重叠对话不能分别指定角色。',
       '只为现有音频制作画面。口播可配同名 SRT，歌词版支持同名 LRC、SRT 和封面图。','','','导入影音文件，分别导出人声与立体声背景。两个 WAV 文件会保存在同一目录。']
MODES=[[],[('换声录音  ·  WAV','record')],[('翻唱音频  ·  WAV','song'),('雨景歌词  ·  MP4 + WAV','songcover'),('海岸手记  ·  MP4 + WAV','songmv')],
       [('原片换声  ·  MP4','film')],[('角色口播  ·  MP4','talk'),('雨景歌词  ·  MP4','cover'),('海岸手记  ·  MP4','mv')],[],[],[('人声 + 背景  ·  WAV','split')]]
LANG=[('自动混读','auto'),('中文','zh'),('English','en'),('日本語','ja')]
NAV_ICONS=['text','wave','song','movie','video','mic','fx','split']
ACTION=['生成配音','开始换声','开始翻唱','生成配音','制作视频','开始录音','应用特效','开始分离']
DESC=['按标点和语种自动分段，支持长文','支持 WAV、MP3、FLAC 和视频','请使用本机授权的歌曲或演唱录音','原片保留，另存配音版本','可直接使用下方试听音频','建议戴耳机监听，避免扬声器啸叫','支持本机音频与视频的声音轨道','首次加载模型可能需要一点时间']
FILE_TYPES='音频与视频 (*.wav *.mp3 *.aac *.m4a *.flac *.ogg *.mp4 *.mov *.mkv *.webm *.avi *.opus *.wma);;所有文件 (*.*)'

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

def tool(s,fn,name,kind='tool',size=16):
    w=button(' '+s,fn,kind)
    w.setIcon(icon(name,'#fffefa' if kind in ('dark','primary') else '#706c54'))
    w.setIconSize(QSize(size,size))
    return w

def sep():
    w=QFrame()
    w.setObjectName('sep')
    w.setFixedHeight(1)
    return w

def panel(name='sheet'):
    w=QFrame()
    w.setObjectName(name)
    return w

def slider(mn,mx,value):
    s=QSlider(Qt.Horizontal)
    s.setRange(mn,mx)
    s.setValue(value)
    s.setPageStep(max(1,(mx-mn)//15))
    return s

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
            color='#f9ce9e' if x<w*self.pos else '#c0c69c'
            p.setPen(QPen(QColor(color),2.8,Qt.SolidLine,Qt.RoundCap))
            p.drawLine(QPointF(x,25-y),QPointF(x,25+y))
        p.end()

class Studio(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('AI Mikky Green')
        self.setObjectName('studio')
        self.setWindowIcon(QIcon(str(HOME/'app.ico')))
        self.setMinimumSize(980,635)
        self.setAcceptDrops(True)
        self.cfg=preferences()
        self.folder=Path(self.cfg.get('folder') or DATA/'作品')
        self.devicekey=self.cfg.get('device','auto')
        self.fxproc=QProcess(self)
        self.fxproc.finished.connect(self.after_fx)
        self.fxproc.errorOccurred.connect(self.fx_error)
        self.fxdest=None
        self.capture=Capture(self)
        self.capture.failed.connect(self.mic_failed)
        self.capture.written.connect(self.mic_saved)
        self.capture.meter.connect(self.mic_level)
        self.comparison=None
        self.comparing=False
        self.key='cafe'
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

        self.main=main=box(self,True,18,14)
        head=box(gap=10)
        emblem=QLabel()
        emblem.setPixmap(self.windowIcon().pixmap(42,42))
        head.addWidget(emblem)
        head.addWidget(label('AI Mikky Green','brand'))
        head.addSpacing(4)
        head.addWidget(label('明前奶绿  ·  语音工作室','small'))
        head.addStretch()
        self.device=combo([('自动加速','auto'),('仅用 CPU','cpu'),('优先 NVIDIA','gpu')])
        self.device.setObjectName('device')
        self.device.setCurrentIndex(max(0,self.device.findData(self.devicekey)))
        self.device.setToolTip('自动加速会在可用显存不足时选择 CPU。纯 CPU 的清澈模式可能需要几分钟。')
        self.device.currentIndexChanged.connect(self.release)
        head.addWidget(self.device)
        self.recent=tool('历史作品',self.history,'history')
        head.addWidget(self.recent)
        self.directory=tool('作品目录',self.open_folder,'folder')
        head.addWidget(self.directory)
        self.settings=tool('',self.configure,'settings',size=18)
        self.settings.setText('')
        self.settings.setFixedWidth(41)
        self.settings.setToolTip('设置与关于')
        head.addWidget(self.settings)
        main.addLayout(head)

        self.body=center=box(gap=14)
        main.addLayout(center,1)
        self.rail=rail=panel()
        self.menu=left=box(rail,True,10,4)
        rail.setFixedWidth(148)
        self.nav=QButtonGroup(self)
        for i,name in enumerate(TABS):
            if i in (0,5):
                if i==5:
                    left.addSpacing(4)
                    left.addWidget(sep())
                group=label('  语音创作' if i==0 else '  音频工具','tiny')
                group.setContentsMargins(6,7,0,5)
                left.addWidget(group)
            tab=tool(' '+name,lambda _,i=i:self.switch(i),NAV_ICONS[i],'nav',18)
            tab.setCheckable(True)
            self.nav.addButton(tab,i)
            left.addWidget(tab)
        left.addStretch()
        self.tip=label('','tiny')
        self.tip.setAlignment(Qt.AlignCenter)
        self.tip.setToolTip('音频和文稿只在本机处理')
        left.addWidget(self.tip)
        left.addSpacing(4)
        center.addWidget(rail)

        self.sheet=sheet=panel()
        self.panel=box(sheet,True,22,14)
        top=box()
        self.h1=label('','title')
        top.addWidget(self.h1)
        top.addStretch()
        self.eyebrow=label('','tag')
        top.addWidget(self.eyebrow)
        self.panel.addLayout(top)
        self.stack=QStackedWidget()
        self.panel.addWidget(self.stack,1)
        self.text_controls()
        self.media_controls()
        self.fx_controls()
        self.actionbar()
        center.addWidget(sheet,61)
        self.stage_card=gallery=panel()
        self.gallery=gallerybox=box(gallery,True,13,8)
        line=box(gap=2)
        line.addWidget(label(' 明前奶绿','subtitle'))
        line.addStretch()
        self.faces=QButtonGroup(self)
        for i,title in enumerate(['立绘','3D','贴纸']):
            b=button(title,lambda _,i=i:self.show_face(i),'choice')
            self.faces.addButton(b,i)
            b.setCheckable(True)
            line.addWidget(b)
        self.faces.button(0).setChecked(True)
        gallerybox.addLayout(line)
        self.face=Portrait()
        self.face.failed.connect(self.face_error)
        gallerybox.addWidget(self.face,1)
        line=box(gap=5)
        self.skinname=label('','mark')
        line.addWidget(self.skinname)
        line.addStretch()
        self.save_model=button('保存 GLB',self.export_model,'ghost')
        self.save_model.setToolTip('保存当前配色的三维模型，包含口型、眨眼和转头动画。')
        self.save_model.hide()
        line.addWidget(self.save_model)
        self.import_live=button('导入 Live2D',self.cubism,'ghost')
        self.import_live.setToolTip('打开自己的 Cubism 模型目录内的 .model3.json，在独立窗口联动口型。')
        line.addWidget(self.import_live)
        gallerybox.addLayout(line)
        row=box(gap=2)
        self.skins=QButtonGroup(self)
        for n,key in enumerate(STYLES):
            b=Stamp(key)
            b.clicked.connect(lambda _,x=key:self.theme(x))
            self.skins.addButton(b,n)
            row.addWidget(b,1)
        gallerybox.addLayout(row)
        center.addWidget(gallery,39)
        main.addWidget(self.deck())
        self.theme(self.cfg.get('theme','cafe'))
        self.switch(0)
        if self.missing():
            self.tip.setText('离线资源待安装')
            self.notify('点击生成或设置，安装离线资源')
        if DEMO.exists():self.load(DEMO)
        else:self.play.setEnabled(False)
        self.hot=QShortcut(QKeySequence('Ctrl+Return'),self)
        self.hot.activated.connect(lambda:self.start_stop() if not self.busy and self.page!=5 else None)
        self.action.setToolTip('Ctrl + Enter 开始生成')
        self.compact=None
    def theme(self,key):
        if key not in STYLES:key='cafe'
        self.key=key
        self.skins.button(list(STYLES).index(key)).setChecked(True)
        t=STYLES[key]
        self.setStyleSheet(css(t))
        self.face.change(key)
        self.skinname.setText(' '+t.label+'  ·  主题')
        if self.face.kind==2 and key=='cafe':self.show_face(0)
        for i in range(len(TABS)):
            self.nav.button(i).setIcon(icon(NAV_ICONS[i],t.primary))
        self.play.setIcon(icon('pause' if self.player.playbackState()==QMediaPlayer.PlayingState else 'play',t.ink))
        self.tip.setText('离线资源待安装' if self.missing() else '•   本机处理   v5.0')
        self.update()
    def show_face(self,i):
        if i==2 and self.key=='cafe':self.theme('debut11')
        self.faces.button(i).setChecked(True)
        self.face.switch(i)
        self.save_model.setVisible(self.face.kind==1)
        if self.page==4:self.mode_changed()
    def export_model(self):
        path,_=QFileDialog.getSaveFileName(self,'导出三维半身模型',str(self.folder/('Mikky-'+self.key+'.glb')),'glTF 模型 (*.glb)',options=QFileDialog.DontConfirmOverwrite)
        if not path:return
        try:
            target=Path(path).with_suffix('.glb')
            src=styled_model(self.key).read_bytes()
            with target.open('xb') as f:f.write(src)
            self.notify('已保存 '+target.name)
        except FileExistsError:self.notify('同名文件已存在，请选择新文件名。')
        except OSError as e:self.notify(str(e))
    def face_error(self,s):
        self.faces.button(self.face.kind).setChecked(True)
        self.save_model.setVisible(self.face.kind==1)
        self.notify(s)
    def cubism(self):
        path,_=QFileDialog.getOpenFileName(self,'选择本机 Live2D 模型','','Cubism 模型 (*.model3.json)')
        if not path:return
        try:
            self.face.start_live(path)
            self.notify('正在打开本地 Live2D 预览')
        except (OSError,ValueError,AttributeError,TypeError) as e:self.notify(str(e))
    def resizeEvent(self,e):
        tight=e.size().width()<1120 or e.size().height()<708
        if tight!=self.compact:
            self.compact=tight
            self.rail.setFixedWidth(132 if tight else 148)
            for lay,a,b in [(self.main,10,18),(self.panel,14,22),(self.gallery,9,13),(self.menu,6,10)]:
                n=a if tight else b
                lay.setContentsMargins(n,n,n,n)
            self.menu.setSpacing(1 if tight else 4)
            self.main.setSpacing(9 if tight else 14)
            self.body.setSpacing(9 if tight else 14)
            self.panel.setSpacing(9 if tight else 14)
            self.gallery.setSpacing(5 if tight else 8)
            self.tip.setVisible(not tight)
            self.track.setFixedWidth(150 if tight else 195)
        super().resizeEvent(e)
    def text_controls(self):
        page=QWidget()
        self.stack.addWidget(page)
        layout=box(page,True,gap=12)
        surface=QFrame()
        surface.setObjectName('paper')
        card=box(surface,True,8,2)
        self.editor=QPlainTextEdit()
        self.editor.setMinimumHeight(65)
        self.editor.setTabChangesFocus(True)
        self.editor.setAcceptDrops(False)
        self.editor.setPlaceholderText('粘贴任意长度的文稿，或拖入 TXT 文件…')
        self.editor.setPlainText(SCRIPT)
        card.addWidget(self.editor,1)
        bar=box(gap=3)
        bar.addWidget(tool('导入',self.pick,'folder','ghost',14))
        for s in ['短停','长停']:
            bar.addWidget(button('＋ '+s,lambda _,t=s:self.insert(t),'ghost'))
        self.tag=combo([('指定语言',None),('中文','zh'),('英语','en'),('日语','ja'),('恢复自动','auto')])
        self.tag.setObjectName('tagger')
        self.tag.activated.connect(self.tag_text)
        self.tag.setToolTip('选中文字可只标注该部分。未选中时，从光标开始指定语言。')
        bar.addWidget(self.tag)
        bar.addStretch()
        self.count=label('','small')
        self.editor.textChanged.connect(self.count_chars)
        self.count_chars()
        bar.addWidget(self.count)
        bar.addWidget(button('清空',self.editor.clear,'ghost'))
        card.addWidget(sep())
        card.addLayout(bar)
        layout.addWidget(surface,1)
        line=box(gap=14)
        self.lang=combo(LANG)
        self.tone=combo([('日常聊天','chat'),('轻快活泼','lively'),('柔和舒缓','calm'),('平稳旁白','steady')])
        self.quality=combo([('清澈降噪','clear'),('快速试听','draft'),('原始音质','original')])
        self.quality.setToolTip('清澈使用 40 步解码。快速试听使用 12 步，可关闭自动校读进一步节省时间。')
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
        self.reviewbox.setChecked(self.cfg.get('review',True))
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
        self.pickfile.setMinimumHeight(68)
        self.pickfile.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        layout.addWidget(self.pickfile,1)
        self.media_options=QWidget()
        row=box(self.media_options)
        self.stems=QCheckBox('分离人声并保留背景')
        row.addWidget(self.stems)
        row.addStretch()
        self.voice_lang=combo(LANG)
        row.addWidget(self.voice_lang)
        self.voice_quality=combo([('清澈降噪','clear'),('快速试听','draft'),('原始音质','original')])
        row.addWidget(self.voice_quality)
        layout.addWidget(self.media_options)
        self.stems.toggled.connect(self.mixing_state)
        self.mixpanel=QWidget()
        mix=box(self.mixpanel,True,gap=8)
        row=box(gap=9)
        self.vocal=slider(-24,12,0)
        self.bgm=slider(-36,12,0)
        for name,s in [('人声',self.vocal),('背景',self.bgm)]:
            row.addWidget(label(name,'small'))
            row.addWidget(s,1)
            num=label('0 dB','mark')
            num.setFixedWidth(51)
            row.addWidget(num)
            s.valueChanged.connect(lambda v,n=num:n.setText(f'{v:+} dB'))
            s.setToolTip('向左衰减，向右增益。合成时自动留出峰值余量。')
        mix.addLayout(row)
        self.keep=QCheckBox('另存新声与伴奏分轨')
        mix.addWidget(self.keep)
        layout.addWidget(self.mixpanel)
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
        self.mode.setMinimumWidth(163)
        layout.addLayout(row)


    def fx_controls(self):
        page=QWidget()
        self.stack.addWidget(page)
        layout=box(page,True,gap=11)
        self.fx_hint=label('','small')
        self.fx_hint.setWordWrap(True)
        layout.addWidget(self.fx_hint)
        self.mic_panel=QWidget()
        mic=box(self.mic_panel,True,gap=9)
        line=box(gap=8)
        line.addWidget(label('输入','small'))
        self.in_dev=combo([])
        self.out_dev=combo([])
        for d in (self.in_dev,self.out_dev):
            d.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            d.setMinimumContentsLength(8)
            d.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
        line.addWidget(self.in_dev,1)
        self.refresh=tool('刷新',self.devices,'refresh','ghost',14)
        line.addWidget(self.refresh)
        mic.addLayout(line)
        line=box(gap=8)
        self.monitor=QCheckBox('监听输出')
        self.monitor.setToolTip('建议连接耳机后开启。也可选已安装的虚拟音频线。')
        self.monitor.toggled.connect(self.out_dev.setEnabled)
        self.out_dev.setEnabled(False)
        line.addWidget(self.monitor)
        line.addWidget(self.out_dev,1)
        mic.addLayout(line)
        self.meter=QProgressBar()
        self.meter.setRange(0,100)
        self.meter.setValue(0)
        self.meter.setFixedHeight(6)
        self.meter.setTextVisible(False)
        mic.addWidget(self.meter)
        layout.addWidget(self.mic_panel)
        self.fx_panel=QWidget()
        fbox=box(self.fx_panel,gap=8)
        self.fx_pick=button('＋  拖放音频或视频',self.pick,'picker')
        self.fx_pick.setMinimumHeight(53)
        fbox.addWidget(self.fx_pick,1)
        self.fx_last=button('用试听音频',self.last_audio)
        fbox.addWidget(self.fx_last)
        layout.addWidget(self.fx_panel)
        line=box()
        line.addWidget(label('效果预设'))
        self.preset=combo([(k,k) for k in PRESETS])
        self.preset.currentIndexChanged.connect(self.reset_fx)
        line.addWidget(self.preset,1)
        line.addWidget(button('恢复预设',self.reset_fx,'ghost'))
        layout.addLayout(line)
        self.tuners=[]
        for name,lo,hi,u in [('音高',-12,12,' 半音'),('增益',-15,10,' dB'),('噪声门',-80,-25,' dB'),('回声',0,45,' %'),('亮度',-60,60,' %')]:
            line=box()
            l=label(name,'small')
            l.setFixedWidth(54)
            line.addWidget(l)
            s=slider(lo,hi,lo)
            line.addWidget(s,1)
            n=label(str(lo)+u,'mark')
            n.setAlignment(Qt.AlignRight|Qt.AlignVCenter)
            n.setFixedWidth(74)
            line.addWidget(n)
            s.valueChanged.connect(lambda v,n=n,u=u:n.setText(str(v)+u))
            s.valueChanged.connect(self.adjust_fx)
            self.tuners.append(s)
            layout.addLayout(line)
        self.reset_fx()
        self.mic_next=button('把刚才的干声送去 AI 换声',self.forward_mic)
        self.raw=None
        layout.addWidget(self.mic_next)
        layout.addStretch()
    def mixing_state(self):
        self.keep.setEnabled(self.stems.isChecked())
        self.bgm.setEnabled(self.stems.isChecked())
    def devices(self):
        for d,values,std in ((self.in_dev,QMediaDevices.audioInputs(),QMediaDevices.defaultAudioInput()),
                             (self.out_dev,QMediaDevices.audioOutputs(),QMediaDevices.defaultAudioOutput())):
            prev=d.currentData() or std
            d.clear()
            for v in values:
                d.addItem(v.description(),v)
                if prev.id()==v.id():d.setCurrentIndex(d.count()-1)
            if not values:d.addItem('暂无可用设备',None)
    def adjust_fx(self):
        mode=PRESETS[self.preset.currentText()][5]
        self.capture.params=tuple(s.value() for s in self.tuners)+(mode,)
    def reset_fx(self):
        for s,v in zip(self.tuners,PRESETS[self.preset.currentText()]):s.setValue(v)
        self.adjust_fx()
    def mic_start(self):
        try:
            self.player.stop()
            self.set_busy(True)
            self.capture.start(self.folder,self.in_dev.currentData(),self.out_dev.currentData(),self.monitor.isChecked())
            self.notify('录音中，可实时调整效果')
        except Exception as e:
            self.mic_failed(str(e))
    def mic_failed(self,s):
        self.set_busy(False)
        self.notify(s)
    def mic_level(self,sec,level):
        self.meter.setValue(int(100*level))
        self.face.show_level(level,self.capture.running)
        if sec:self.detail.setText(timestamp(int(sec*1000))+'   ·   48 kHz / 原声 + 变声')
    def mic_saved(self,raw,wet):
        self.raw=raw
        self.mic_next.show()
        self.set_busy(False)
        self.load(wet,raw)
        self.notify('录音完成，可对比原声或继续 AI 换声')
        self.detail.setText(wet.name)
    def forward_mic(self):
        if self.raw and not self.busy:
            self.switch(1)
            self.choose(self.raw)
    def fx_start(self,src,dest,export=False):
        if self.fxproc.state()!=QProcess.NotRunning:return
        if not FFMPEG.is_file():
            self.notify('缺少便携包中的 ffmpeg.exe')
            return
        if not src or not src.is_file():
            self.notify('请先选择音频或视频')
            return
        if dest.exists():
            self.notify('同名文件已存在，请选择新文件名')
            return
        self.fxexport=export
        self.fxsource=src
        self.fxdest=dest
        self.fxtmp=dest.with_name('.mikky-'+uuid4().hex+dest.suffix)
        self.cancelled=False
        args=['-nostdin','-n','-v','error','-protocol_whitelist','file','-i',str(src),'-map','0:a:0','-vn']
        if not export:args+=['-af',offline_filter(self.capture.params),'-ar','48000']
        codec={'.wav':['pcm_s16le'],'.flac':['flac'],'.mp3':['libmp3lame','-b:a','256k']}
        args+=['-c:a',*codec[dest.suffix.lower()],str(self.fxtmp)]
        self.set_busy(True)
        self.notify('正在导出音频…' if export else '正在处理特效…')
        self.fxproc.start(str(FFMPEG),args)
    def fx_error(self,e):
        if e==QProcess.FailedToStart:self.after_fx(1)
    def after_fx(self,code,*a):
        if not self.fxdest:return
        dest=self.fxdest
        self.fxdest=None
        info=bytes(self.fxproc.readAllStandardError()).decode('utf8','replace').strip()
        self.set_busy(False)
        try:
            if self.cancelled:self.notify('已取消音频处理')
            elif code or not self.fxtmp.is_file():self.notify('导出失败  '+(info.splitlines() or ['请检查路径与媒体编码'])[-1])
            elif dest.exists():self.notify('同名文件已存在，已停止导出')
            else:
                self.fxtmp.rename(dest)
                if not self.fxexport:self.load(dest,self.fxsource)
                self.notify('已导出 '+dest.name)
        except OSError as e:self.notify(str(e))
        finally:
            try:self.fxtmp.unlink(missing_ok=True)
            except OSError:pass
    def export_audio(self):
        if not self.current or self.busy:return
        p,fmt=QFileDialog.getSaveFileName(self,'导出试听音频',str(self.folder/(self.current.stem+'-导出')),'WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac)',options=QFileDialog.DontConfirmOverwrite)
        if p:
            ext=fmt.split('*.')[-1].strip(')')
            dest=Path(p)
            if dest.suffix.lower() not in ('.wav','.mp3','.flac'):dest=Path(p+'.'+ext)
            self.fx_start(self.current,dest,True)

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
        self.action=tool('',self.start_stop,'spark','primary',19)
        self.action.setCheckable(True)
        self.action.setMinimumWidth(150)
        bar.addWidget(self.action)
        self.panel.addLayout(bar)

    def deck(self):
        panel=QFrame()
        panel.setObjectName('deck')
        line=box(panel,gap=12)
        line.setContentsMargins(19,12,19,12)
        self.play=button('',self.toggle,'play')
        self.play.setIconSize(QSize(23,23))
        self.play.setToolTip('播放 / 暂停')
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
        self.compare=button('听原声',self.ab,'dark')
        self.compare.hide()
        line.addWidget(self.compare)
        self.reviewplay=button('定位疑点',self.seek_review,'dark')
        self.reviewplay.hide()
        line.addWidget(self.reviewplay)
        self.movie=button('打开视频  ↗',lambda:self.open_path(self.video),'dark')
        self.movie.hide()
        line.addWidget(self.movie)
        self.create=button('制作视频',self.make_video,'dark')
        self.create.setEnabled(False)
        line.addWidget(self.create)
        self.save_as=tool('导出',self.export_audio,'export','dark')
        line.addWidget(self.save_as)
        return panel

    def ab(self):
        if self.busy or not self.comparison:return
        a,b=self.comparison
        when=self.player.position()
        was=self.player.playbackState()==QMediaPlayer.PlayingState
        self.comparing=not self.comparing
        self.load(a if self.comparing else b,keep=True)
        self.compare.setText('听效果' if self.comparing else ('听伴奏' if self.page==7 else '听原声'))
        self.player.setPosition(when)
        if was:self.player.play()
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
        if self.page in (1,2,3,4,7):
            self.page_settings[self.page]=(self.mode.currentIndex(),self.stems.isChecked(),
                self.transcript.text(),self.video_title.text(),self.vocal.value(),self.bgm.value(),self.keep.isChecked())
        self.page=i
        self.nav.button(i).setChecked(True)
        self.stack.setCurrentIndex(0 if i==0 else 2 if i in (5,6) else 1)
        self.h1.setText(TITLES[i])
        self.eyebrow.setText(('中 · 英 · 日','AI 音色转换','原曲跟唱','音画同步','本地渲染','实时音效','离线处理','双轨导出')[i])
        self.hint.setText(HINTS[i])
        self.media_options.setVisible(i in (1,2,3))
        self.mixpanel.setVisible(i in (1,2,3))
        self.transcript.setVisible(i in (1,2,3))
        self.use_last.setVisible(i in (1,4,7))
        self.use_last.setEnabled(bool(self.current))
        self.fx_last.setEnabled(bool(self.current))
        self.mic_panel.setVisible(i==5)
        self.fx_panel.setVisible(i==6)
        self.mic_next.setVisible(i==5 and bool(self.raw))
        if i==5:
            self.devices()
            self.fx_hint.setText('实时变调与音效。点击录音后才会使用麦克风，结束后可用原声进行奶绿 AI 换声。')
        elif i==6:self.fx_hint.setText('在本机调整音高、音色和空间感，另存一份 WAV。可与原声切换试听。')
        index,stems,words,title,db,bg,keep=self.page_settings.get(i,(0,i in (2,3),'','',0,0,False))
        self.stems.setChecked(stems)
        self.transcript.setText(words)
        self.video_title.setText(title)
        self.vocal.setValue(db)
        self.bgm.setValue(bg)
        self.keep.setChecked(keep)
        self.mixing_state()
        self.mode.clear()
        for caption,key in MODES[i]:self.mode.addItem(caption,key)
        if MODES[i]:self.mode.setCurrentIndex(index)
        self.mode_changed()
        self.show_source()
        self.set_busy(False)
        self.notify(DESC[i])
    def mode_changed(self):
        mode=self.mode.currentData()
        self.video_title.setVisible(mode in ('songmv','mv','talk','cover','songcover'))
        s={0:'48 kHz  ·  WAV + SRT',5:'48 kHz  ·  原声 + 变声',6:'48 kHz  ·  WAV'}.get(self.page,self.mode.currentText())
        if mode=='talk':s+='  ·  '+('3D 模型' if self.face.kind==1 else '立绘联动')
        self.detail.setText(s)
    def show_source(self):
        p=self.sources.get(self.page)
        w=self.fx_pick if self.page==6 else self.pickfile
        if p:
            cut(w,p.name,273 if self.page==6 else 396)
            w.setToolTip(str(p)+'\n点击重新选择')
        else:
            w.setText('＋    拖放文件到这里，或点击选择')
            w.setToolTip('选择本机文件')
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
        if self.page in (0,5):self.switch(3 if p.suffix.lower() in ('.mp4','.mkv','.mov','.avi') else 1)
        if self.sources.get(self.page)!=p:
            self.transcript.clear()
            self.video_title.clear()
        self.sources[self.page]=p
        self.show_source()
        self.notify('已选择文件，可开始制作')
    def pick(self):
        f='文稿 (*.txt)' if not self.page else FILE_TYPES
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
        self.mode.setCurrentIndex(0)
        self.last_audio()
    def open_folder(self):
        try:self.folder.mkdir(exist_ok=True,parents=True)
        except OSError as e:return self.notify(str(e))
        self.open_path(self.folder)
    def open_path(self,p):
        if not p or not p.exists() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
            self.notify('无法打开文件，请检查作品目录')

    def history(self):
        dlg=QDialog(self)
        dlg.setWindowTitle('历史作品')
        dlg.resize(590,465)
        main=box(dlg,True,18,10)
        main.addWidget(label('历史作品','title'))
        search=QLineEdit()
        search.setPlaceholderText('搜索文件名')
        main.addWidget(search)
        files=QListWidget()
        main.addWidget(files,1)
        allfiles=[]
        try:
            for p in self.folder.glob('*'):
                if p.suffix.lower() in ('.wav','.mp4','.mp3','.flac') and p.is_file() and not p.name.startswith('.'):
                    allfiles.append((p.stat().st_mtime,p))
        except OSError as e:self.notify(str(e))
        allfiles.sort(reverse=True)
        for t,p in allfiles[:2000]:
            files.addItem(datetime.fromtimestamp(t).strftime('%m-%d   %H:%M')+'     '+p.name)
            files.item(files.count()-1).setData(Qt.UserRole,str(p))
        if not files.count():search.setPlaceholderText('还没有作品，先创作第一段音频吧')
        def find(s):
            for i in range(files.count()):files.item(i).setHidden(s.lower() not in files.item(i).text().lower())
        search.textChanged.connect(find)
        def play(*a):
            it=files.currentItem()
            if not it or it.isHidden():return
            p=Path(it.data(Qt.UserRole))
            if not p.is_file():return
            dlg.accept()
            if p.suffix.lower()=='.mp4':self.open_path(p)
            else:self.load(p)
        files.itemDoubleClicked.connect(play)
        line=box()
        line.addWidget(button('载入示例',lambda:(self.load(DEMO),dlg.accept())))
        line.addWidget(button('打开目录',self.open_folder))
        line.addStretch()
        line.addWidget(button('打开所选',play,'primary'))
        main.addLayout(line)
        dlg.exec()
    def configure(self):
        dlg=QDialog(self)
        dlg.setWindowTitle('设置与关于')
        dlg.setMinimumWidth(510)
        main=box(dlg,True,22,13)
        main.addWidget(label('AI Mikky Green  ·  5.0','title'))
        main.addWidget(label('作品保存在','small'))
        row=box()
        folder=QLineEdit(str(self.folder))
        folder.setReadOnly(True)
        def browse():
            p=QFileDialog.getExistingDirectory(dlg,'更改作品目录',folder.text())
            if p:folder.setText(p)
        row.addWidget(folder,1)
        row.addWidget(button('选择目录',browse))
        main.addLayout(row)
        main.addWidget(label('本地引擎','small'))
        hint=label('','small')
        hint.setWordWrap(True)
        hint.setText(('已找到推理环境。' if ENGINE.exists() else '未找到本地推理环境。')+
            ('已找到奶绿权重。' if self.has_voice() else '尚未安装奶绿权重。')+
            '\n自动加速会优先使用显存充足的 NVIDIA 显卡。CPU 生成较慢。麦克风特效与试听无需 AI 模型。')
        main.addWidget(hint)
        main.addWidget(sep())
        tip=label('非官方爱好者项目。感谢明前奶绿、LAPLACE、MamboTTS、GPT-SoVITS 及开源社区。请使用获准处理的素材，并在发布合成内容时清楚标注 AI。','small')
        tip.setWordWrap(True)
        main.addWidget(tip)
        row=box()
        row.addWidget(button('鸣谢与说明',lambda:self.open_path(HOME/'CREDITS.md'),'ghost'))
        row.addWidget(button('离线资源',lambda:(dlg.accept(),self.resources()),'ghost'))
        row.addWidget(button('释放模型',self.release,'ghost'))
        row.addStretch()
        row.addWidget(button('确定',dlg.accept,'primary'))
        main.addLayout(row)
        if dlg.exec():
            self.folder=Path(folder.text())
            self.save_settings()
    def save_settings(self):
        if TEST:return
        try:
            prefs={'theme':self.key,'folder':str(self.folder),'review':self.reviewbox.isChecked(),'device':self.device.currentData()}
            tmp=DATA/('.settings-'+uuid4().hex+'.tmp')
            tmp.write_text(json.dumps(prefs,ensure_ascii=False,indent=2),encoding='utf8')
            tmp.replace(DATA/'settings.json')
        except OSError:self.notify('设置未保存，请检查目录的写权限')
    def missing(self):
        if ROOT.name.lower()!='app':return False
        from resources import needed
        return bool(needed())
    def resources(self):
        from resources import Resources
        self.release()
        Resources(self).exec()
        self.tip.setText('离线资源待安装' if self.missing() else '•   本机处理   v5.0')
        self.notify('资源尚未安装完整' if self.missing() else '资源已就绪，请点击生成')
    def has_voice(self):
        try:
            d=ROOT/'models'
            cfg=json.loads((d/'voice.json').read_text('utf8'))
            return all((d/p).is_file() for p in (cfg['gpt'],cfg['sovits'],'refer.wav','warm.wav'))
        except (OSError,KeyError,TypeError,ValueError):return False
    def set_busy(self,b):
        self.busy=b
        self.action.setChecked(b)
        self.action.setText((' 结束录音' if self.page==5 else ' 停止任务') if b else ' '+ACTION[self.page])
        self.action.setIcon(icon('mic' if self.page==5 else 'pause' if b else 'spark','#fffefa'))
        self.stack.setEnabled(not b or self.page==5)
        self.mic_panel.setEnabled(not b)
        self.mic_next.setEnabled(not b)
        self.create.setEnabled(bool(self.current) and not b)
        self.compare.setEnabled(not b)
        self.save_as.setEnabled(bool(self.current) and not b)
        self.play.setEnabled(bool(self.current) and not (b and self.page==5))
        self.device.setEnabled(not b)
        self.settings.setEnabled(not b)
        self.recent.setEnabled(not b)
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
        args+=['--skin',self.key]
        if mode=='talk' and self.face.kind==1:args.append('--use-3d')
        if self.page not in (4,7):
            args+=['--vocal-db',str(self.vocal.value()),'--backing-db',str(self.bgm.value())]
            if self.stems.isChecked() and self.keep.isChecked():args.append('--keep-stems')
            args+=['--stems' if self.stems.isChecked() else '--no-stems','--lang',self.voice_lang.currentData(),
                   '--quality',self.voice_quality.currentData(),'--transcript='+self.transcript.text().strip()]
        return args,('.wav' if mode in ('record','song','split') else '.mp4')

    def start_stop(self):
        self.action.setChecked(self.busy)
        if self.busy:
            if self.capture.running:
                self.capture.stop()
                return
            self.cancelled=True
            if self.fxdest:
                self.fxproc.kill()
                return
            self.request=None
            self.job.kill()
            self.notify('正在停止…')
            return
        try:
            self.folder.mkdir(exist_ok=True,parents=True)
            if self.page==5:return self.mic_start()
            if self.page==6:return self.fx_start(self.sources.get(6),self.folder/('特效_'+datetime.now().strftime('%m%d_%H%M%S_')+uuid4().hex[:5]+'.wav'))
            args,ext=self.arguments()
            if self.missing():
                self.resources()
                return
            if not ENGINE.is_file():raise ValueError('请先安装完整的离线推理包')
            if self.page not in (4,7) and not self.has_voice():raise ValueError('请先安装奶绿音色包')
            self.save_settings()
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
        env=self.job.processEnvironment()
        env.insert('MIKKY_DEVICE',self.device.currentData())
        env.insert('MIKKY_DATA',str(DATA))
        self.job.setProcessEnvironment(env)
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
            compare=self.sources.get(self.page) if self.page in (1,2) else dest.with_name(dest.stem+'-伴奏.wav') if self.page==7 else None
            self.load(dest,compare)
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

    def load(self,p,original=None,keep=False):
        self.player.stop()
        if not keep:
            self.comparison=(original,p) if original and original.exists() else None
            self.comparing=False
            self.compare.setVisible(bool(self.comparison))
            self.compare.setText('听伴奏' if self.page==7 else '听原声')
        self.save_as.setEnabled(not self.busy)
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
        self.play.setIcon(icon('pause' if playing else 'play',STYLES[self.key].ink))
        if playing:self.tick.start()
        else:
            self.tick.stop()
            self.face.show_level(0,False)
    def position(self,ms):
        total=self.time_ms or self.player.duration()
        self.timing.setText(timestamp(ms)+'    /    '+timestamp(total)+'  ·  '+(self.current.suffix[1:].upper() if self.current else ''))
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
        self.save_settings()
        if self.capture.running:self.capture.stop()
        self.player.stop()
        self.idle.stop()
        self.cancelled=True
        if self.fxproc.state()!=QProcess.NotRunning:
            self.fxproc.kill()
            self.fxproc.waitForFinished(2500)
        self.face.shutdown()
        self.busy=False
        if self.job.state()!=QProcess.NotRunning:
            self.job.kill()
            self.job.waitForFinished(3500)
        for w in list(self.jobs):
            w.requestInterruption()
            w.wait()
        event.accept()

def main():
    app=QApplication(sys.argv)
    app.setApplicationName('AI Mikky Green')
    app.setOrganizationName('MikkyStudio')
    if not QFontDatabase.families():
        fonts=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'
        for path in ('msyh.ttc','msyhbd.ttc','segoeui.ttf','segoeuib.ttf','seguisym.ttf','meiryo.ttc'):
            QFontDatabase.addApplicationFont(str(fonts/path))
    app.setFont(QFont('Microsoft YaHei UI',10))
    app.setStyle('Fusion')
    win=Studio()
    screen=app.primaryScreen().availableGeometry()
    win.resize(min(1230,screen.width()-22),min(802,screen.height()-48))
    win.show()
    if TEST:
        out=DATA/'work'
        out.mkdir(exist_ok=True,parents=True)
        win.folder=out/'window-test'
        def abort():
            import traceback
            traceback.print_exc()
            win.close()
            app.exit(1)
        def check():
            try:
                win.resize(1230,802)
                app.processEvents()
                assert win.grab().save(str(out/'studio.png'))
                print('Size',win.width(),win.height(),'min',win.minimumSizeHint(),flush=True)
                win.editor.setPlainText(SCRIPT*46)
                assert win.arguments()[0][0].endswith(SCRIPT*46)
                for i in (1,2,3,4,7,5,6):
                    win.switch(i)
                    if i not in (5,6):
                        assert win.mode.count()==len(MODES[i])
                        win.choose(DEMO)
                        for j,item in enumerate(MODES[i]):
                            win.mode.setCurrentIndex(j)
                            assert win.arguments()[0][3]==item[1]
                    if i in (2,5,6):
                        win.theme({2:'nocturne',5:'chibi',6:'autumn'}[i])
                        if i==2:
                            win.show_face(2)
                            win.mode.setCurrentIndex(1)
                        else:win.show_face(0)
                        win.resize(1000,655)
                        app.processEvents()
                        assert win.grab().save(str(out/f'page-{i}.png'))
                for k in STYLES:win.theme(k)
                win.preset.setCurrentText('清亮')
                win.choose(DEMO)
                win.start_stop()
                win.show_face(1)
                def rendered():
                    try:
                        if win.busy or win.face.image.isNull():
                            QTimer.singleShot(150,rendered)
                            return
                        assert win.current!=DEMO and win.current.is_file(),win.notice.text()
                        print('Effects',win.current.stat().st_size,'3D',win.face.image.size(),flush=True)
                        win.switch(4)
                        win.mode.setCurrentIndex(0)
                        win.choose(DEMO)
                        win.resize(1230,802)
                        win.face.show_level(.71,True)
                        app.processEvents()
                        assert win.grab().save(str(out/'studio-3d.png'))
                        assert '--use-3d' in win.arguments()[0]
                        if '--test-engine' in sys.argv:
                            win.start_stop()
                            def done():
                                try:
                                    if win.busy:QTimer.singleShot(300,done)
                                    else:
                                        assert win.video and win.video.exists(),win.notice.text()
                                        print('VIDEO OK',win.video.stat().st_size,flush=True)
                                        win.close()
                                except Exception:abort()
                            done()
                        else:
                            print('SELF TEST OK',flush=True)
                            win.close()
                    except Exception:abort()
                QTimer.singleShot(1600,rendered)
            except Exception:abort()
        QTimer.singleShot(500,check)
        def timeout():
            print('TIMEOUT',win.notice.text(),win.face.proc.errorString(),file=sys.stderr,flush=True)
            win.close()
            app.exit(1)
        QTimer.singleShot(300000 if '--test-engine' in sys.argv else 45000,timeout)
    return app.exec()

if __name__=='__main__':
    sys.exit(main())
