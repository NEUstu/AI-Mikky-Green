"""Install verified Windows release assets from a local directory or GitHub Releases."""
from pathlib import Path,PurePosixPath
from PySide6.QtCore import QThread,Signal,Qt
from PySide6.QtWidgets import (QDialog,QPushButton,QLabel,QProgressBar,QVBoxLayout,
                               QHBoxLayout,QFileDialog,QListWidget,QMessageBox)
import json,hashlib,sys,shutil,zipfile,os,uuid,time,urllib.request,urllib.error

ROOT=Path(__file__).resolve().parent
HOME=ROOT.parent if ROOT.name.lower()=='app' else ROOT
VERSION='v5.0.0'
REMOTE='https://github.com/NEUstu/AI-Mikky-Green/releases/download/'+VERSION+'/'
TITLES=['推理运行环境','PyTorch 核心','CUDA 运算库','矩阵运算库','多语种读音','语音合成引擎','人声分离与校读','奶绿音色']
CHUNK=1024*1024

def manifest():
    p=ROOT/'parts.json'
    if not p.is_file():return []
    return json.loads(p.read_text('utf8'))
def ready(meta,home=HOME):
    if not meta.get('markers'):return False
    try:
        return all((home/name).is_file() and (home/name).stat().st_size==n for name,n in meta['markers'])
    except OSError:return False
def needed(home=HOME):
    return [m for m in manifest() if not ready(m,home)]
def member(name,home):
    path=PurePosixPath(name)
    if path.is_absolute() or len(path.parts)<3 or path.parts[0]!='AI Mikky Green' or '..' in path.parts or '\\' in name or ':' in name:
        raise ValueError('压缩包路径不符合本版本格式。')
    if path.parts[1]!='engine' and path.parts[1:3]!=('app','models'):
        raise ValueError('压缩包中包含超出引擎目录的文件。')
    target=home.joinpath(*path.parts[1:])
    if not target.resolve().is_relative_to(home.resolve()):raise ValueError('解压路径超出程序目录。')
    return target

class Worker(QThread):
    progress=Signal(str,int)
    ok=Signal()
    error=Signal(str)
    def __init__(self,items,source,home=HOME,check=False,parent=None):
        super().__init__(parent)
        self.home=home
        self.items=items
        self.source=source
        self.check_only=check
        self.cache=home/'work'/'downloads'
        self.last=0
    def publish(self,step,done,total,force=False):
        now=time.monotonic()
        if force or now-self.last>=.16:
            self.progress.emit(step,round(100*done/max(1,total)))
            self.last=now
        if self.isInterruptionRequested():raise InterruptedError()
    def get(self,m):
        name=m['name']
        n=m['size']
        if self.source:
            file=self.source/name
            if not file.is_file():raise FileNotFoundError('所选目录缺少 '+name)
        else:
            self.cache.mkdir(exist_ok=True,parents=True)
            file=self.cache/(name+'.part')
            have=file.stat().st_size if file.exists() else 0
            if have>n:have=0
            if have<n:
                headers={'User-Agent':'AI-Mikky-Green/5.0','Accept':'application/octet-stream'}
                if have:headers['Range']='bytes=%s-'%have
                url=REMOTE+name
                self.publish('正在连接 GitHub  '+name,have,n,True)
                with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=30) as r:
                    if r.status==206:
                        if not r.headers.get('Content-Range','').startswith('bytes %s-'%have):raise ValueError('服务器续传位置不一致。')
                    elif r.status==200:have=0
                    else:raise ValueError('服务器未能返回资源。')
                    with file.open('ab' if have else 'wb') as out:
                        while have<n:
                            self.publish('下载  '+name,have,n)
                            block=r.read(min(CHUNK,n-have))
                            if not block:break
                            out.write(block)
                            have+=len(block)
        if file.stat().st_size!=n:raise ValueError('文件不完整，请续传或重新下载 '+name)
        self.publish('核验  '+name,0,n,True)
        h=hashlib.sha256()
        with file.open('rb') as f:
            for block in iter(lambda:f.read(CHUNK),b''):
                h.update(block)
                self.publish('核验  '+name,f.tell(),n)
        if h.hexdigest()!=m['sha256']:
            if not self.source:file.unlink(missing_ok=True)
            raise ValueError(name+' 与发布版本校验值不一致，未安装。')
        return file
    def install(self,file,m):
        done=0
        name=m['name']
        with zipfile.ZipFile(file) as z:
            files=z.infolist()
            if len(files)!=m['entries'] or sum(a.file_size for a in files)!=m['bytes']:
                raise ValueError('资源清单与压缩包不匹配。')
            # Install marker files last. A cancelled run cannot look complete.
            marks={v for v,_ in m['markers']}
            files.sort(key=lambda e:e.filename.split('/',1)[1] in marks)
            self.publish('安装  '+name,0,m['bytes'],True)
            for e in files:
                target=member(e.filename,self.home)
                target.parent.mkdir(parents=True,exist_ok=True)
                if target.exists() and target.stat().st_size==e.file_size:
                    import zlib
                    crc=0
                    with target.open('rb') as f:
                        for chunk in iter(lambda:f.read(CHUNK),b''):
                            crc=zlib.crc32(chunk,crc)
                            self.publish('核验已安装文件  '+name,done+f.tell(),m['bytes'])
                    if crc==e.CRC:
                        done+=e.file_size
                        continue
                tmp=target.with_name('.install-'+uuid.uuid4().hex)
                try:
                    with tmp.open('xb') as out,z.open(e) as src:
                        for chunk in iter(lambda:src.read(CHUNK),b''):
                            out.write(chunk)
                            done+=len(chunk)
                            self.publish('安装  '+name,done,m['bytes'])
                    tmp.replace(target)
                finally:tmp.unlink(missing_ok=True)
            self.publish('完成  '+name,m['bytes'],m['bytes'],True)
        if not ready(m,self.home):raise ValueError(name+' 安装检查失败，请重新安装。')
    def run(self):
        try:
            for i,m in enumerate(self.items,1):
                if not self.check_only and ready(m,self.home):continue
                if not self.check_only:
                    space=shutil.disk_usage(self.home).free
                    if space<m['bytes']+(m['size'] if not self.source else 0):
                        raise ValueError('可用空间不足，当前组件至少需要 %.1f GB。'%((m['bytes']+m['size'])/1e9))
                file=self.get(m)
                if not self.check_only:self.install(file,m)
                if not self.source:file.unlink(missing_ok=True)
            self.ok.emit()
        except InterruptedError:self.error.emit('已停止。再次选择下载可续传，完整的已装组件会保留。')
        except urllib.error.HTTPError as e:self.error.emit('GitHub 返回 HTTP %s。可改用从文件夹安装。'%e.code)
        except Exception as e:self.error.emit(str(e)[:290])

class Resources(QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.job=None
        self.setWindowTitle('AI Mikky Green  ·  资源管理')
        self.resize(555,505)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(22,20,22,20)
        layout.setSpacing(10)
        title=QLabel('离线资源')
        title.setObjectName('title')
        layout.addWidget(title)
        self.note=QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName('small')
        layout.addWidget(self.note)
        self.items=QListWidget()
        self.items.setSelectionMode(QListWidget.NoSelection)
        layout.addWidget(self.items,1)
        self.status=QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        self.status.setObjectName('small')
        layout.addWidget(self.status)
        self.bar=QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.bar.setRange(0,100)
        self.bar.setValue(0)
        layout.addWidget(self.bar)
        row=QHBoxLayout()
        self.local=QPushButton('从文件夹安装')
        self.local.clicked.connect(self.browse)
        self.online=QPushButton('下载缺少的组件')
        self.online.clicked.connect(lambda:self.begin(None))
        self.online.setObjectName('primary')
        self.back=QPushButton('返回')
        self.back.clicked.connect(self.reject)
        row.addWidget(self.local)
        row.addStretch()
        row.addWidget(self.back)
        row.addWidget(self.online)
        layout.addLayout(row)
        self.refresh()
    def refresh(self):
        self.items.clear()
        meta=manifest()
        for k,m in enumerate(meta):
            state='已找到' if ready(m) else '待安装'
            self.items.addItem('  %02d    %-15s     %5d MB      %s'%(k+1,TITLES[k],round(m['size']/1e6),state))
        missing=needed()
        if not meta:self.note.setText('当前源码目录未提供组件清单。请下载对应版本的完整便携包。')
        elif missing:self.note.setText('还需 %d 个组件，下载量约 %.2f GB。在线安装只从 GitHub 读取发布包。离线安装请选择放有编号 ZIP 的文件夹。'%(len(missing),sum(m['size'] for m in missing)/1e9))
        else:self.note.setText('已找到全部组件的主要文件，可以离线使用。')
        self.online.setEnabled(bool(missing))
        self.local.setEnabled(bool(missing))
    def browse(self):
        folder=QFileDialog.getExistingDirectory(self,'选择 01 至 08 号 ZIP 所在目录',str(HOME.parent))
        if folder:self.begin(Path(folder))
    def begin(self,folder):
        if self.job and self.job.isRunning():return
        self.job=Worker(needed(),folder,parent=self)
        self.job.progress.connect(self.update_status)
        self.job.ok.connect(lambda:self.update_status('安装完成，可返回工作室。',100))
        self.job.error.connect(self.status.setText)
        self.job.finished.connect(self.finish)
        self.online.setEnabled(False)
        self.local.setEnabled(False)
        self.back.setText('停止')
        self.job.start()
    def update_status(self,s,p):
        self.status.setText(s+'  '+str(p)+'%')
        self.bar.setValue(p)
    def finish(self):
        self.refresh()
        self.back.setText('返回')
    def reject(self):
        if self.job and self.job.isRunning():
            self.job.requestInterruption()
            self.status.setText('正在安全停止…')
            return
        super().reject()
    def closeEvent(self,e):
        if self.job and self.job.isRunning():
            self.reject()
            e.ignore()
        else:super().closeEvent(e)
