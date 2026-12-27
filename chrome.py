"""Theme-aware controls, vector icons and the costume picker."""
from PySide6.QtCore import Qt,QRectF,QSize
from PySide6.QtGui import QIcon,QPixmap,QPainter,QPainterPath,QColor,QPen
from PySide6.QtWidgets import QPushButton
from wardrobe import STYLES,artwork

PATHS={
    'text':'M4 4h16v5M4 9V4M12 4v16M8 20h8',
    'wave':'M3 10v4M7 5v14M11 8v8M15 3v18M19 7v10M22 11v2',
    'song':'M9 17V5l11-2v12M9 17a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0ZM20 15a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0Z',
    'movie':'M4 3h16q1 0 1 1v16q0 1-1 1H4q-1 0-1-1V4q0-1 1-1Zm3 0v18M17 3v18M3 8h4m10 0h4M3 16h4m10 0h4M7 12h10',
    'video':'M4 5h11q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V7q0-2 2-2ZM17 10l5-3v10l-5-3',
    'mic':'M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-3 0h6',
    'fx':'M4 4v10m0 4v2M12 4v3m0 4v9M20 4v7m0 4v5M2 14h4v4H2ZM10 7h4v4h-4ZM18 11h4v4h-4Z',
    'split':'M3 12h4c6 0 4-7 10-7h4m-4-3 4 3-4 3M7 12c6 0 4 7 10 7h4m-4-3 4 3-4 3',
    'history':'M3 11a9 9 0 1 1 1 6M3 5v6h6m3-4v6l4 2',
    'folder':'M2 18V6q0-2 2-2h5l2 3h9q2 0 2 2v9q0 2-2 2H4q-2 0-2-2Zm0-8h20',
    'down':'M5 16v4h14v-4M12 3v11m-5-5 5 5 5-5',
    'play':'M7 4.5v15l12-7.5Z',
    'pause':'M8 5v14m8-14v14',
    'settings':'M12 2l2.1 2.4 3.1-.2.8 3 2.8 1.3-.9 3.4.9 3.4-2.8 1.4-.8 3-3.1-.2-2.1 2.4-2.1-2.4-3.1.2-.8-3-2.8-1.4.9-3.4-.9-3.4L6 7.2l.8-3 3.1.2ZM15.3 12a3.3 3.3 0 1 1-6.6 0 3.3 3.3 0 1 1 6.6 0Z',
    'refresh':'M21 11a9 9 0 1 0-2 7M21 5v6h-6',
    'add':'M4 12h16M12 4v16',
    'spark':'M11 3c0 6-2 9-9 9 7 0 9 3 9 9 0-6 2-9 9-9-7 0-9-3-9-9Zm8-1v5m-2.5-2.5h5',
    'export':'M12 16V3M7 8l5-5 5 5M4 14v5q0 2 2 2h12q2 0 2-2v-5',
    'clock':'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
}
def icon(name,color='#5d5b42'):
    data='<svg xmlns="http://www.w3.org/2000/svg" width="72" height="72" viewBox="0 0 24 24"><path stroke="'+color+'" stroke-width="'+('2.9' if name=='pause' else '1.8')+'" stroke-linecap="round" stroke-linejoin="round" fill="'+(color if name=='play' else 'none')+'" d="'+PATHS[name]+'"/></svg>'
    p=QPixmap()
    p.loadFromData(data.encode('utf8'),'SVG')
    return QIcon(p)

class Stamp(QPushButton):
    def __init__(self,key):
        super().__init__()
        self.key=key
        self.im=QPixmap(str(artwork(key)))
        self.setCheckable(True)
        self.setMinimumSize(29,32)
        self.setMaximumHeight(54)
        self.setAccessibleName(STYLES[key].label)
        self.setToolTip(STYLES[key].label)
        self.setCursor(Qt.PointingHandCursor)
    def sizeHint(self):return QSize(40,44)
    def paintEvent(self,e):
        p=QPainter(self)
        p.setRenderHints(QPainter.Antialiasing|QPainter.SmoothPixmapTransform)
        d=min(self.width(),self.height())-5
        left=(self.width()-d)/2
        top=(self.height()-d)/2
        r=QRectF(left,top,d,d)
        t=STYLES[self.key]
        if self.isChecked() or self.underMouse():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(t.primary if self.isChecked() else t.accent),2))
            p.drawEllipse(r.adjusted(-1,-1,1,1))
        c=QPainterPath()
        c.addEllipse(r.adjusted(1,1,-1,-1))
        p.setClipPath(c)
        p.fillRect(r,QColor(t.light))
        src=QRectF(186,72,490,490) if self.key=='cafe' else QRectF(self.im.rect())
        p.drawPixmap(r,self.im,src)
        p.end()

def css(t):
    ss="""
QWidget {font:14px 'Microsoft YaHei UI'; color:@I;}
QWidget#studio,QDialog {background:@S;}
QLabel {background:transparent;border:0;}
QLabel#title {font-size:23px;font-weight:700;}
QLabel#brand {font:700 22px 'Segoe UI';letter-spacing:-.45px;}
QLabel#subtitle {font-size:16px;font-weight:600;}
QLabel#micro {color:@P;font:700 10px 'Segoe UI';letter-spacing:1.4px;}
QLabel#small {color:#797568;font-size:13px;}
QLabel#tiny {color:#898573;font-size:12px;}
QLabel#mark {font-size:13px;font-weight:600;color:@P;}
QLabel#tag {font-size:12px;color:@P;background:@L;border-radius:7px;padding:4px 8px;}
QLabel#light {color:#fffefa;font-size:14px;font-weight:600;}
QLabel#sub {color:#dddbc8;font:12px 'Segoe UI';}
QLabel#flag {font-size:12px;background:@L;color:@P;border-radius:10px;padding:4px 10px;}
QFrame#sheet {background:#fffefa;border:1px solid @R;border-radius:18px;}
QFrame#paper {background:@S;border:1px solid @R;border-radius:13px;}
QFrame#deck {background:@I;border:0;border-radius:17px;}
QFrame#sep {background:@R;border:0;}
QPushButton {background:@L;color:@P;border:0;border-radius:9px;padding:7px 12px;font-weight:600;}
QPushButton:hover {background:@R;}
QPushButton:pressed {background:@G;}
QPushButton:disabled {color:#a5a297;}
QPushButton#nav {background:transparent;color:@I;text-align:left;font-size:14px;padding:10px 10px 10px 14px;font-weight:500;}
QPushButton#nav:hover {background:@S;}
QPushButton#nav:checked {background:@L;color:@P;font-weight:700;}
QPushButton#ghost {color:@P;background:transparent;font-weight:500;font-size:13px;padding:5px 7px;}
QPushButton#ghost:hover {background:@L;}
QPushButton#tool {color:@I;background:#fffefa;border:1px solid @R;padding:7px 12px;font-size:13px;font-weight:500;}
QPushButton#tool:hover {background:@L;}
QPushButton#choice {color:#817760;background:transparent;padding:5px 10px;font-size:13px;font-weight:500;}
QPushButton#choice:hover {background:@S;}
QPushButton#choice:checked {background:@L;color:@P;font-weight:700;}
QPushButton#primary {font-size:16px;background:@P;color:#ffffff;padding:11px 21px;border-radius:12px;}
QPushButton#primary:hover {background:@I;}
QPushButton#primary:checked {background:#a34532;}
QPushButton#play {background:#edf0b4;color:@I;padding:0;border-radius:23px;font-size:18px;}
QPushButton#play:hover {background:white;}
QPushButton#dark {background:rgba(255,255,255,26);color:#fffefa;padding:8px 12px;font-size:13px;font-weight:500;}
QPushButton#dark:hover {background:rgba(255,255,255,56);}
QPushButton#dark:disabled {color:#aaa9a6;}
QPushButton#picker {background:@S;border:2px dashed @R;color:@P;font-size:15px;font-weight:600;border-radius:15px;}
QPushButton#picker:hover {background:@L;border-color:@P;}
QPlainTextEdit {background:transparent;border:0;font:17px 'Microsoft YaHei UI';padding:8px 8px 3px 8px;selection-background-color:@L;selection-color:@I;}
QLineEdit,QComboBox,QListWidget {background:#fffefa;border:1px solid @R;border-radius:9px;padding:7px 9px;min-height:20px;}
QLineEdit:focus,QComboBox:focus {border-color:@P;}
QComboBox::drop-down {border:0;width:21px;}
QComboBox QAbstractItemView,QMenu {background:#fffefa;selection-background-color:@L;selection-color:@I;outline:none;padding:4px;}
QComboBox#tagger {background:transparent;border:none;font-size:13px;color:@P;min-height:17px;padding:3px 6px;}
QComboBox#tagger:hover {background:@L;}
QComboBox#device {font-size:13px;}
QSlider::groove:horizontal {height:5px;background:@R;border-radius:2px;}
QSlider::sub-page:horizontal {background:@P;border-radius:2px;}
QSlider::handle:horizontal {width:14px;margin:-5px 0;background:@P;border-radius:7px;}
QSlider:disabled {color:#bfbfbf;}
QCheckBox {spacing:6px;font-size:13px;}
QCheckBox::indicator {width:15px;height:15px;}
QProgressBar {border:0;background:@R;border-radius:2px;}
QProgressBar::chunk {background:@P;border-radius:2px;}
QListWidget::item {padding:9px;border-radius:6px;}
QListWidget::item:selected {background:@L;color:@I;}
QToolTip {color:@I;background:#fffefa;border:1px solid @R;padding:5px;}
QScrollBar:vertical {background:transparent;width:7px;}
QScrollBar::handle:vertical {background:@R;min-height:30px;border-radius:3px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
"""
    for k,v in zip('@P @I @L @S @A @R @G'.split(),t[2:]):ss=ss.replace(k,v)
    return ss
