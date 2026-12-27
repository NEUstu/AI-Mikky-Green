"""Portrait preview, portable GLB renderer bridge, and optional external Cubism viewer."""
from pathlib import Path
import os,sys,json,math,time,traceback,threading
BASE=Path(__file__).resolve().parent
sys.path.insert(0,str(BASE))
from wardrobe import STYLES,ASSETS,artwork,pose,stage_engine,styled_model
from PySide6.QtCore import Qt,QTimer,QRectF,QPointF,QProcess,Signal
from PySide6.QtGui import (QPainter,QPainterPath,QColor,QImage,QPixmap,QPen,QLinearGradient,QFont)
from PySide6.QtWidgets import QWidget

def validate_model(file):
    file=Path(file).resolve(strict=True)
    if not file.name.lower().endswith('.model3.json') or file.stat().st_size>8*1024**2:
        raise ValueError('请从已解压的模型目录选择 .model3.json 文件。')
    spec=json.loads(file.read_text('utf-8-sig'))
    refs=spec.get('FileReferences',{})
    if not refs.get('Moc') or not refs.get('Textures') or not str(refs['Moc']).lower().endswith('.moc3'):
        raise ValueError('模型需要 .moc3 和贴图文件。')
    def visit(v):
        if isinstance(v,dict):
            for k,w in v.items():
                if k in ('Name','FadeInTime','FadeOutTime','Sound'):continue
                yield from visit(w)
        if isinstance(v,list):
            for w in v:yield from visit(w)
        if isinstance(v,str):
            if v.startswith(('\\\\','//')) or ':' in v or '..' in Path(v).parts:
                raise ValueError('模型引用的文件须保存在模型目录内。')
            f=(file.parent/v).resolve()
            if not f.is_relative_to(file.parent) or not f.is_file():raise ValueError('缺少模型资源 '+Path(v).name)
            yield f
    list(visit(refs))
    return file

class Portrait(QWidget):
    failed=Signal(str)
    def __init__(self):
        super().__init__()
        self.key='cafe'
        self.orig=QPixmap(str(artwork()))
        self.stamp=QPixmap()
        self.started=time.monotonic()
        self.level=0.
        self.speaking=False
        self.kind=0
        self.angle=None
        self.tilt=0.
        self.zoom=1.
        self.glasses=True
        self.grip=None
        self.w,self.h=518,666
        self.buf=bytearray()
        self.image=QImage()
        self.waiting=False
        self.proc=QProcess(self)
        self.proc.readyReadStandardOutput.connect(self.receive)
        self.proc.errorOccurred.connect(self.error)
        self.proc.finished.connect(self.finished)
        self.clock=QTimer(self,interval=62)
        self.clock.timeout.connect(self.frame)
        self.live=QProcess(self)
        self.live.readyReadStandardOutput.connect(self.live.readAllStandardOutput)
        self.live.finished.connect(self.live_closed)
        self.live.errorOccurred.connect(self.live_err)
        self.setMinimumHeight(190)
        self.setMinimumWidth(200)
    def change(self,key):
        restart=self.kind==1 and self.key!=key
        if restart:self.switch(0)
        self.key=key
        self.stamp=QPixmap(str(artwork(key)))
        if restart:self.switch(1)
        self.update()
    def show_level(self,value,playing):
        self.level=min(1.,max(0.,value)) if playing else 0.
        self.speaking=playing
        if self.live.state()==QProcess.Running and self.live.bytesToWrite()<100:
            self.live.write(('%.3f\n'%self.level).encode('ascii'))
        if self.kind!=1:self.update()
    def reset(self):
        self.angle=None
        self.tilt=0.
        self.zoom=1.
        self.update()
    def start_live(self,path):
        if self.live.state()!=QProcess.NotRunning:
            self.live.kill()
            self.live.waitForFinished(1500)
        validate_model(path)
        exe=Path(sys.executable).with_name('python.exe')
        self.live.start(str(exe),['-B',str(BASE/'avatar.py'),str(path)])
    def live_closed(self,code,*args):
        if code and self.live.exitStatus()==QProcess.NormalExit:
            info=bytes(self.live.readAllStandardError()).decode('utf8','replace').splitlines()
            self.failed.emit(('模型打开失败  '+info[-1]) if info else '模型打开失败，请检查 OpenGL 与资源。')
    def live_err(self,err):
        if err==QProcess.FailedToStart:self.failed.emit('无法启动 Live2D 预览窗口。')
    def switch(self,i):
        if self.kind==i:return
        self.kind=i
        self.clock.stop()
        if i!=1:
            if self.proc.state()!=QProcess.NotRunning:
                self.proc.kill()
                self.proc.waitForFinished(1200)
            self.setCursor(Qt.ArrowCursor)
            self.setToolTip('')
        else:
            try:
                exe=stage_engine()
                model=styled_model(self.key)
                if not model.is_file():raise ValueError('缺少 Mikky.glb')
                self.setCursor(Qt.OpenHandCursor)
                self.setToolTip('拖动旋转，滚轮缩放，双击恢复自动转头。按右键切换眼镜。')
                self.buf.clear()
                self.waiting=False
                self.proc.start(str(exe),[str(model),str(self.w),str(self.h)])
                self.clock.start()
            except (OSError,ValueError) as e:
                self.kind=0
                self.failed.emit(str(e))
        self.update()
    def error(self,err):
        if err==QProcess.FailedToStart and self.kind==1:self.finished()
    def finished(self,*args):
        self.clock.stop()
        if self.kind==1:
            self.kind=0
            self.update()
            self.failed.emit('3D 渲染器未能启动，请检查 Stage.exe 和 Mikky.glb。')
    def frame(self):
        if self.kind!=1 or not self.isVisible() or self.window().isMinimized() or self.waiting or self.proc.state()!=QProcess.Running:return
        self.waiting=True
        self.proc.write(pose(time.monotonic()-self.started,self.level,self.angle,self.tilt,self.zoom,self.glasses))
    def receive(self):
        self.buf.extend(bytes(self.proc.readAllStandardOutput()))
        n=self.w*self.h*4
        if len(self.buf)>=n:
            self.image=QImage(bytes(self.buf[:n]),self.w,self.h,QImage.Format_ARGB32).copy()
            del self.buf[:n]
            self.waiting=False
            self.update()
    def shutdown(self):
        self.kind=0
        self.clock.stop()
        for p in (self.proc,self.live):
            if p.state()!=QProcess.NotRunning:
                p.kill()
                p.waitForFinished(1800)
    def mousePressEvent(self,e):
        if self.kind!=1:return
        if e.button()==Qt.RightButton:self.glasses=not self.glasses
        else:
            self.grip=(e.position(),self.angle or 0,self.tilt)
            self.setCursor(Qt.ClosedHandCursor)
    def mouseMoveEvent(self,e):
        if self.grip:
            a,b,c=self.grip
            self.angle=max(-170,min(170,b+(e.position().x()-a.x())*.54))
            self.tilt=max(-19,min(19,c+(e.position().y()-a.y())*.21))
    def mouseReleaseEvent(self,e):
        self.grip=None
        if self.kind==1:self.setCursor(Qt.OpenHandCursor)
    def mouseDoubleClickEvent(self,e):
        if self.kind==1:self.reset()
    def wheelEvent(self,e):
        if self.kind==1:self.zoom=min(1.65,max(.68,self.zoom+e.angleDelta().y()/1700))
    def draw_mouth(self,p):
        if self.level<.035:return
        p.save()
        p.translate(431,342)
        p.scale(1-.14*self.level,1)
        openness=3.+15*self.level
        lip=QPainterPath(QPointF(-19,0))
        lip.quadTo(0,4.2-openness*.42,19,0)
        lip.quadTo(0,4.6+openness*1.48,-19,0)
        p.setBrush(QColor('#7a3e42'))
        p.setPen(QPen(QColor('#552f31'),1.3))
        p.drawPath(lip)
        p.setClipPath(lip,Qt.IntersectClip)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor('#dc8585'))
        p.drawEllipse(QPointF(-1,4+openness*.75),12,openness*.42)
        if self.level>.43:
            p.setBrush(QColor('#fff6e9'))
            p.drawEllipse(QPointF(0,-2.2),15,3.8)
        p.restore()
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform|QPainter.TextAntialiasing)
        w,h=self.width(),self.height()
        bounds=QRectF(0,0,w,h)
        path=QPainterPath()
        path.addRoundedRect(bounds,15,15)
        p.setClipPath(path)
        theme=STYLES[self.key]
        grad=QLinearGradient(0,0,w*.75,h)
        grad.setColorAt(0,QColor(theme.glow))
        grad.setColorAt(.55,QColor(theme.surface))
        grad.setColorAt(1,QColor(theme.light))
        p.fillRect(bounds,grad)
        p.setPen(QPen(QColor('#ccffffff'),2))
        p.setBrush(QColor('#52ffffff'))
        p.drawEllipse(QPointF(w*.5,h*.48),w*.46,w*.46)
        if self.kind==1:
            if not self.image.isNull():
                s=min(w/self.w,h/self.h)*1.035
                tw,th=self.w*s,self.h*s
                p.drawImage(QRectF((w-tw)*.5,(h-th)*.24,tw,th),self.image)
            else:
                p.setPen(QColor(theme.ink))
                p.drawText(bounds,Qt.AlignCenter,'3D 模型加载中…')
        elif self.kind==2 and self.key!='cafe':
            side=min(w,h)*.94
            p.drawPixmap(QRectF((w-side)*.5,(h-side)*.5,side,side),self.stamp,QRectF(self.stamp.rect()))
        else:
            s=max(w/828,h/939)
            # Keep the beret and face in frame on wide or unusually tall windows.
            s=min(s,h/535)
            p.save()
            p.translate((w-s*828)*.5,0)
            p.scale(s,s)
            p.drawPixmap(0,0,self.orig)
            self.draw_mouth(p)
            p.restore()
        if self.key!='cafe' and self.kind!=2:
            d=min(w*.225,86)
            p.setPen(QPen(QColor('#d8ffffff'),3))
            p.setBrush(QColor(theme.glow))
            p.drawEllipse(QRectF(w-d-14,h-d-14,d,d))
            clip=QPainterPath()
            clip.addEllipse(QRectF(w-d-14,h-d-14,d,d))
            p.save()
            p.setClipPath(clip,Qt.IntersectClip)
            p.drawPixmap(QRectF(w-d-14,h-d-14,d,d),self.stamp,QRectF(self.stamp.rect()))
            p.restore()
        if self.kind!=2 or self.key=='cafe':
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(38,32,32,163))
            p.drawRoundedRect(QRectF(12,h-39,97,27),13,13)
            p.setPen(QPen(QColor('#ebf7a2'),2,Qt.SolidLine,Qt.RoundCap))
            for i,k in enumerate((.35,.75,1.,.49)):
                a=1.2+k*(2+self.level*6)
                x=25+4*i
                p.drawLine(QPointF(x,h-25.5-a),QPointF(x,h-25.5+a))
            p.setPen(QColor('white'))
            f=QFont('Microsoft YaHei UI')
            f.setPixelSize(11)
            f.setWeight(QFont.Medium)
            p.setFont(f)
            p.drawText(QRectF(45,h-39,61,27),Qt.AlignVCenter,'口型同步' if self.speaking else ('拖动旋转' if self.kind==1 else '播放联动'))
        p.end()

def external(path):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
    from PySide6.QtGui import QSurfaceFormat
    import live2d
    path=validate_model(path)
    fmt=QSurfaceFormat()
    fmt.setVersion(3,3)
    fmt.setProfile(QSurfaceFormat.CompatibilityProfile)
    fmt.setAlphaBufferSize(8)
    fmt.setStencilBufferSize(8)
    QSurfaceFormat.setDefaultFormat(fmt)
    app=QApplication([])
    class Cubism(QOpenGLWidget):
        level=0.
        model=None
        def initializeGL(self):
            try:
                live2d.init()
                live2d.glInit()
                self.model=live2d.Model()
                self.model.LoadModelJson(str(path))
            except Exception:
                traceback.print_exc()
                QTimer.singleShot(0,lambda:app.exit(1))
        def resizeGL(self,w,h):
            if self.model:self.model.Resize(w,h)
        def paintGL(self):
            live2d.clearBuffer(.96,.94,.89,1.)
            if self.model:
                self.model.Update()
                self.model.SetParamById('ParamMouthOpenY',self.level)
                self.model.Draw()
        def closeEvent(self,e):
            timer.stop()
            self.makeCurrent()
            self.model=None
            live2d.dispose()
            self.doneCurrent()
            e.accept()
    win=Cubism()
    win.setWindowTitle('AI Mikky Green  ·  '+path.stem)
    win.resize(520,710)
    timer=QTimer(interval=33)
    timer.timeout.connect(win.update)
    timer.start()
    win.show()
    def read():
        for line in sys.stdin:
            try:win.level=max(0.,min(1.,float(line)))
            except ValueError:pass
    threading.Thread(target=read,daemon=True).start()
    return app.exec()

if __name__=='__main__':sys.exit(external(sys.argv[1]))
