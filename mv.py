"""Original procedural seaside short. Only a user-selected audio file is muxed.

Run in the MamboTTS GPT-SoVITS runtime, e.g.
  python -B mv.py --out sea.mp4 --title 潮汐来信
  python -B mv.py --audio my-vocal-mix.wav --out sea-with-audio.mp4 --title 海岸
All scenery is drawn locally. No source song, film frames or character art required.
"""
import os, sys, argparse, math, shutil, subprocess, tempfile, functools
from pathlib import Path
import numpy as np
import cv2 as cv
from PIL import Image, ImageDraw, ImageFont
from math import pi, sin, cos, exp
W,H,FPS=1280,720,24
RGB=cv.COLOR_RGB2BGR
AA=cv.LINE_AA
TAU=2*pi
WIN=getattr(subprocess,'CREATE_NO_WINDOW',0)
def ffmpeg():
    c=[Path(sys.executable).with_name('ffmpeg.exe')]
    if os.getenv('MAMBO_HOME'):c.append(Path(os.environ['MAMBO_HOME'])/'GPT-SoVITS/runtime/ffmpeg.exe')
    return next((str(a) for a in c if a.is_file()),None) or shutil.which('ffmpeg') or 'ffmpeg'
def rgb(s):
    return tuple(bytes.fromhex(s))
def ui(v):
    return np.clip(v,0,255).astype('uint8')
def smooth(x):
    a=np.clip(x,0,1)
    return a*a*(3-2*a)
def mix(a,b,w):
    return (1-w)*a+w*b
def poly(img,pts,c):
    cv.fillPoly(img,[np.array(pts,'int32')],c,lineType=AA)
def rect(img,x,y,w,h,c):
    cv.rectangle(img,(int(x),int(y)),(int(x+w),int(y+h)),c,-1)
def dot(img,x,y,r,c):
    cv.circle(img,(int(x),int(y)),int(r),c,-1,AA)
def stroke(img,x,y,x2,y2,c,n=1):
    cv.line(img,(int(x),int(y)),(int(x2),int(y2)),c,n,AA)
def stripe(img,pts,c,n=1):
    cv.polylines(img,[np.array(pts,'int32')],False,c,n,AA)
def streak(img,x,y,length,c):
    stroke(img,x-length,y,x+length,y,c,1)
    stroke(img,x,y-length*.7,x,y+length*.7,c)
def glow(a,x,y,r,c,opacity=1.):
    x,y,r=int(x),int(y),int(r)
    i,j=max(0,x-r),max(0,y-r)
    u,v=min(a.shape[1],x+r+1),min(a.shape[0],y+r+1)
    if u<=i or v<=j:return
    s=(np.arange(i,u,dtype='float32')-x)/max(1,r)
    t=(np.arange(j,v,dtype='float32')-y)/max(1,r)
    val=np.maximum(0,1-s**2-t[:,None]**2)**3
    area=a[j:v,i:u]
    aura=val[...,None]*np.array(c,'float32')*opacity
    if area.dtype==np.uint8:cv.add(area,ui(aura),area)
    else:area+=aura
def noise(rng,w,h,nx,ny):
    return cv.resize(rng.standard_normal((max(ny,2),max(nx,2))).astype('float32'),(w,h),interpolation=cv.INTER_CUBIC)
def blendbg(a,b,f):
    return (mix(np.asarray(a,'float32'),np.asarray(b,'float32'),f[...,None]))
# Zenith, middle sky, horizon, shadow, lit rim, ocean, far ridge, near ridge, foreground
palettes=[
'224c79 789cb5 ffeece 5e7592 fffff9 356994 8595a2 586f7c 203649',
'295674 5d9db9 ffdbc6 49688e fff4d8 486983 9892a0 506680 1d354c',
'364168 b8778d ffbc7b 6b5076 ffc986 576181 ab7683 664f6b 26283e',
'191f43 47426e ec797c 44365c f39384 333961 6e4b68 383557 10162f',
'0b112e 1e2d5a 94577a 27294b 995e85 182a4d 483b62 232646 101128',
'050f24 143759 6d678e 1c3153 887698 192b46 304764 172843 0d1529'
]
PAL=[list(map(rgb,s.split())) for s in palettes]
def sky(rng,w,h,horizon,sun,tone):
    p=PAL[tone]
    sx,sy=sun
    xx=np.arange(w,dtype='float32')[None,:]
    yy=np.arange(h,dtype='float32')[:,None]
    y=yy/max(1,horizon)
    a=blendbg(p[0],p[1],smooth(y*1.35))
    a=blendbg(a,p[2],smooth((y-.55)*2.45))
    a=np.repeat(a,w,axis=1)
    dist=np.hypot(xx-sx,(yy-sy)*1.08)
    if tone<=2:
        a+=np.array((109,62,20),'float32')*np.exp(-dist[...,None]/500)
    else:
        for _ in range(620 if tone>3 else 220):
            x1=int(rng.integers(w)); y1=int(rng.integers(min(h,horizon)))
            if y1<rng.uniform(.35,.95)*horizon:
                a[y1,x1]+=rng.uniform(24,172)
        glow(a,sx,sy,185,(37,52,72),.9)
        dot(a,sx,sy,25,(253,244,212))
        dot(a,sx+9,sy-6,23,tuple(map(float,a[max(0,sy-30),sx])))
    # Billows rendered from multiscale density fields; warm side light on the broken rim.
    for layer in range(3):
        n=layer+1
        field=noise(rng,w,h,6*n,9*n)
        field+=noise(rng,w,h,13*n,18*n)*.48
        field+=noise(rng,w,h,31*n,38*n)*.32
        field+=noise(rng,w,h,72*n,74*n)*.17
        field+=noise(rng,w,h,151*n,165*n)*.09
        field+=noise(rng,w,h,307*n,318*n)*.048
        field+=noise(rng,w,h,800,730)*.027
        axis=[.36,.68,.85][layer]
        field-=((y-axis)/[.42,.21,.11][layer])**2
        field-=np.exp(-dist/175)*2.6
        amp=smooth((field-.43)*2.5)
        nx=cv.GaussianBlur(field,(0,0),2.1)
        shine=smooth(.43+(nx-np.roll(nx,-4,0))*1.65+(.85-nx)*.45)
        cloud=blendbg(p[3],p[4],shine)
        a=blendbg(a,cloud,amp*(.55 if tone<=2 else .32))
    if tone<=2:
        glow(a,sx,sy,270,(73,42,6))
        glow(a,sx,sy,94,(75,85,63))
        dot(a,sx,sy,31,(255,255,244))
    return ui(a)
def mountains(rng,img,hz,scale,c,phase):
    w=img.shape[1]
    x=np.arange(w)
    wav=1.25+.6*np.sin(x/166+phase)+.55*np.sin(x/435-.54+phase*.3)
    for f,v in [(8,.48),(17,.22),(50,.11),(157,.05),(330,.035),(990,.017)]:
        wav+=noise(rng,w,2,f,2)[0]*v
    y=hz-scale*wav+scale*.72
    poly(img,list(zip(x,np.minimum(y,hz)))+[(w,hz),(0,hz)],c)
def ocean(rng,img,hz,sx,tone):
    h,w=img.shape[:2]
    p=PAL[tone]
    yy,xx=np.mgrid[0:h-hz,0:w].astype('float32')
    z=yy/(h-hz)
    a=blendbg(p[2],p[5],np.sqrt(smooth(z*2.15))*.8+.2)
    col=np.array((255,198,108) if tone<=2 else (179,198,255),'float32')
    falloff=np.exp(-np.abs(xx-sx)/(25+z*86))
    band=noise(rng,w,h-hz,56,h-hz)
    band+=.65*noise(rng,w,h-hz,133,(h-hz)//2)
    band+=.3*noise(rng,w,h-hz,580,h-hz)
    a+=band[...,None]*(4+5*z[...,None])
    a+=falloff[...,None]*col*(.13+.9*smooth(band[...,None]-.02))
    img[hz:]=ui(a)
def town(rng,img,hz,top,p,night,close=False):
    width=img.shape[1]
    x=-60; c=p[7] if not close else p[8]
    while x<width:
        w=int(rng.integers(10,64))*(1+int(close))
        h=int(rng.uniform(.15,1.0)*top)
        y=hz-h
        if rng.random()<.06:y-=int(top*.4)
        shade=tuple(int(v) for v in ui(np.array(c)+rng.uniform(-8,13)))
        side=tuple(int(v) for v in ui(np.array(shade)+np.array([24,13,6])*(.39 if night else 1)))
        rect(img,x,y,w,hz-y+1,shade)
        rect(img,x+w*.78,y,w*.22,hz-y,side)
        rect(img,x-2,y-1,w+3,2,c)
        if rng.random()<.7:rect(img,x+w*.45,y-8,w*.28,9,shade)
        if rng.random()<.32:
            stroke(img,x+8,y-25,x+8,y,c)
            stroke(img,x+1,y-22,x+18,y-25,c)
            if night:dot(img,x+8,y-25,1,(255,130,94))
        d=9 if not close else 16
        for i in range(x+3,x+int(w*.76),d):
            for j in range(y+6,hz-3,d+3):
                tint=side
                if night and rng.random()<.39:tint=(243,175,107) if rng.random()<.62 else (145,191,222)
                rect(img,i,j,d*.48,d*.35,tint)
        x+=w+int(rng.integers(-4,7))
def pylon(img,x,y,c,scale=1.):
    # Lattice tower tapering toward the suspension arms.
    def pt(u,v):return x+u*scale,y+v*scale
    for s in [-1,1]:
        stroke(img,*pt(s*18,0),*pt(s*57,450),c,5)
        for v in [28,97,168]:
            stripe(img,[pt(s*11,v),pt(s*111,v+28),pt(s*9,v+31)],c,3)
            for a in range(4):stroke(img,*pt(s*(15+20*a),v+a*6),*pt(s*(27+20*a),v+30),c)
        for n in range(11):
            b=18+n*3.5
            stroke(img,*pt(s*b,n*41),*pt(-s*(b+3.5),(n+1)*41),c,1)
            stroke(img,*pt(s*b,n*41),*pt(-s*b,n*41),c,2)
def wires(img,x,y,c,s=1.0,offset=0):
    x=int(x);y=int(y)
    poly(img,[(x-6*s,y),(x+6*s,y),(x+14*s,950),(x-14*s,950)],c)
    for v,arm in [(32,99),(94,49),(155,71)]:
        stroke(img,x-arm*s,y+v*s,x+arm*s,y+v*s,c,max(1,int(6*s)))
        for side in [-1,1]:
            u=x+arm*s*.84*side
            stroke(img,x,y+(v+30)*s,u,y+v*s,c,2)
            for j in range(4):stroke(img,u-4*s,y+(v-j*4)*s,u+4*s,y+(v-j*4)*s,c,2)
    for j in [0,1]:
        rect(img,x+(j*58-44)*s,y+188*s,31*s,67*s,c)
        for k in range(5):rect(img,x+(j*58-46)*s,y+(198+k*9)*s,35*s,2*s,c)
    for j in range(6):
        a=np.arange(-5,img.shape[1]+18,12,dtype='float32')
        dx=(a-x-[80,-80,39,53,-62,18][j]*s)/750
        b=y+[20,20,77,145,145,263][j]*s+dx*(70+offset*3+j*26)+122*np.abs(dx)-dx**2*43
        stripe(img,list(zip(a,b)),c,1+(j in [0,5]))
def gull(img,x,y,scale,t,c):
    flap=sin(t*6)*.55+.24*sin(t*3.16)
    for s in [-1,1]:
        p=[(x,y),(x+s*scale*.4,y-scale*(.4+flap*.35)),(x+s*scale,y+scale*(.05-flap)),
           (x+s*scale*.45,y-scale*(.21+flap*.4)),(x,y+scale*.12)]
        poly(img,p,c)
def turbine(img,x,y,s,a):
    c=(216,213,207)
    poly(img,[(x-1*s,y),(x+1*s,y),(x+5*s,y+s*115),(x-5*s,y+s*115)],c)
    for z in range(3):
        th=a+z*TAU/3
        def pt(r,v):return x+s*(r*cos(th)-v*sin(th)),y+s*(r*sin(th)+v*cos(th))
        poly(img,[pt(2,0),pt(21,-3),pt(78,0),pt(24,3),pt(4,2)],c)
    dot(img,x,y,4*s,(243,237,216))
def lights(img,x,y,s,t):
    c=(28,33,45); gold=(235,167,74)
    def pt(a,b):return x+s*a,y+s*b
    stroke(img,*pt(0,-48),*pt(0,720),c,int(17*s))
    for i in range(11):
        stroke(img,*pt(0,120+i*43),*pt(0,143+i*43),gold,int(16*s))
    for sign in [-1,1]:
        stroke(img,*pt(-100,-92*sign),*pt(100,92*sign),c,int(28*s))
        for i in range(5):
            u=40*i-90
            stroke(img,*pt(u,sign*.92*u),*pt(u+20,sign*.92*(u+20)),gold,int(22*s))
    stroke(img,*pt(-68,139),*pt(68,139),c,int(28*s))
    for i in [0,1]:
        cx,cy=pt(-48+i*96,137)
        dot(img,cx,cy,45*s,c)
        dot(img,cx,cy,33*s,(16,19,28))
        hot=(.5+.5*cos(t*6+i*pi))**1.45
        tint=(60+190*hot,25+45*hot,33+25*hot)
        dot(img,cx,cy,26*s,tint)
        glow(img,cx,cy,100*s,(154,38,15),hot)
        if hot>.5:glow(img,cx-3,cy-3,20*s,(100,72,27),hot)
        poly(img,[pt(-95+i*96,109),pt(-80+i*96,92),pt(-16+i*96,92),pt(-1+i*96,109)],c)
    rect(img,x-22*s,y+197*s,44*s,67*s,c)
def train_sprite(w,h,tone,seed):
    rng=np.random.default_rng(seed)
    p=PAL[tone]; night=tone>=3
    img=np.full((h,w,3),p[8],'uint8')
    rail=(71,79,96)
    body=(117,127,149) if night else (194,188,177)
    rect(img,0,9,w,h-14,body)
    rect(img,0,h*.68,w,h*.1,(37,92,103))
    rect(img,0,h*.76,w,5,(210,146,83))
    for y,c in [(18,rail),(33,p[8]),(h-11,rail)]:rect(img,0,y,w,5,c)
    for i in range(0,w,192):
        if i%768==0:
            for j in (11,95):
                rect(img,i+j,41,84,h-45,rail)
                rect(img,i+j+3,44,78,h-52,body)
                rect(img,i+j+9,62,68,h*.34,p[8])
                rect(img,i+j+14,66,57,h*.29,(237,180,106) if night else p[3])
        else:
            rect(img,i+8,48,174,h*.44,p[8])
            rect(img,i+13,52,164,h*.41,(225,165,99) if night else p[3])
            if rng.random()<.75:
                x=i+rng.integers(47,138)
                dot(img,x,h*.45,14,p[8]);rect(img,x-17,h*.49,36,h*.10,p[8])
            rect(img,i+16,54,157,4,(255,244,190))
            rect(img,i+86,52,5,h*.42,rail)
            poly(img,[(i+38,54),(i+56,54),(i+33,h*.54),(i+17,h*.54)],p[1])
    return cv.blur(img,(29,2))

@functools.lru_cache(maxsize=5)
def label(title):
    fontdir=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
    title=' '.join(title.split())[:55]
    def face(sz):
        for n in ['simsun.ttc','msyh.ttc','YuGothM.ttc','times.ttf']:
            if (fontdir/n).exists():return ImageFont.truetype(str(fontdir/n),sz)
        return ImageFont.load_default()
    ascii_only=title.isascii()
    chars=(' ' if len(title)<=11 and not ascii_only else '').join(title)
    size=76
    f=face(size)
    while size>16 and f.getlength(chars)>806:
        size-=3;f=face(size)
    img=Image.new('L',(920,156))
    dr=ImageDraw.Draw(img)
    dr.text((460,78),chars,fill=255,font=f,anchor='mm')
    if not ascii_only:
        dr.line((409,140,511,140),fill=202,width=1)
    alpha=np.asarray(img)
    return alpha,cv.GaussianBlur(alpha,(0,0),4)
def add_title(img,title,opacity):
    if not opacity or not title:return
    a,b=label(title)
    region=img[149:305,180:1100]
    # Modest shadow under ivory type.
    wt=a[...,None].astype('float32')*(opacity/255)
    base=region.astype('float32')*(1-b[...,None]*(opacity*.0030))
    region[:]=ui(base*(1-wt)+wt*np.array([255,250,228]))
class Shot:
    def __init__(self,kind,tone,seed,length):
        self.kind=kind;self.tone=tone;self.seed=seed;self.length=length
        self.rng=r=np.random.default_rng(seed)
        self.p=p=PAL[tone]
        self.hz=hz=[482,801,529,417,502,428,640,536][kind]
        self.sx=sx=int(r.integers(840,1060) if kind in [0,1,4] else r.integers(590,940))
        self.sy=sy=int(hz-(r.integers(218,354) if tone>=3 or kind==1 else r.integers(65,146)))
        self.bg=img=sky(r,1580,838,hz,(sx,sy),tone)
        if kind!=1:
            ocean(r,img,hz,sx,tone)
            if kind not in [0,3,5]:mountains(r,img,hz,68,p[6],r.random()*6)
            else:mountains(r,img,hz,38,p[6],r.random()*6)
            if kind in [2,4,6,7]:
                town(r,img,hz,155,p,tone>=3)
                if kind in [2,6]:pylon(img,1194,hz-317,p[7],.78)
                if kind==6:wires(img,487,230,p[7],.8,4)
        else:
            wires(img,1186,128,p[8],1.48,15)
            pylon(img,288,535,p[7],1.14)
        self.rays=(r.uniform(0,1,(1000,5))).tolist()
        self.tr=None
        if kind in [2,6]:
            self.tr=train_sprite(3840,235 if kind==2 else 180,tone,seed+27)
        self.grass=[]
        if kind in [0,3]:
            for j in range(142):
                x=r.uniform(-125,1600)
                ht=(r.uniform(13,155) if kind==3 else r.uniform(23,133))*(1.-.84*max(0,1-abs(x-780)/590))
                self.grass.append((x,ht,r.uniform(-.35,.32),r.uniform(0,TAU),int(r.integers(1,4))))
        self.stars=[(int(r.uniform(60,1210)),int(r.uniform(0,230)),r.uniform(1,5)) for j in range(15)]
        # Generate emulsion and lens falloff once for each shot.
        self.grain=ui(r.normal(125,3,(216,384)))
        xx,yy=np.meshgrid(np.linspace(-1,1,W,dtype='float32'),np.linspace(-1,1,H,dtype='float32'))
        self.vig=ui(254-28*(xx*xx+yy*yy)**1.4)
        self.vig=cv.cvtColor(self.vig,cv.COLOR_GRAY2RGB)
        self.mist=[]
        for _ in range(46):
            self.mist.append((r.uniform(0,1),r.uniform(0,1),r.uniform(.2,1),r.uniform(.8,1.8)))
    def frame(self,t,energy,pulse):
        kind=self.kind; p=self.p; tone=self.tone; dt=t/self.length
        xcam=int(43+113*dt+7*sin(t*1.31)+2*cos(t*4.3))
        ycam=int(53+6*sin(t*1.62)+5*cos(t*.83)+1.1*sin(t*8.5))
        img=self.bg[ycam:ycam+H,xcam:xcam+W].copy()
        hz=self.hz-ycam; sx=self.sx-xcam; sy=self.sy-ycam
        night=tone>=3
        # A little hand-held drift. Water glints follow the projection of the moon or sunlight.
        if hz<H:
            for dx,dy,phase,z,s in self.rays:
                jump=cos(t*(z*5+2)+phase*TAU)
                if jump<.37:continue
                x=sx+(dx-.5)*(92+470*dy)+jump*9*dy
                y=hz+3+dy*(H-hz)+2*sin(t*1.6+phase*TAU)
                size=(.9+6*dy)*(1+energy*.12)
                if dx<.11 or dx>.89:
                    x=(x+1700*s)%W
                    tint=(144,173,186) if not night else (99,129,159)
                else:
                    tint=(255,242,188) if not night else (163,207,242)
                stroke(img,x-size,y,x+size,y,tint,2 if s>.95 else 1)
            for i in range(3 if kind in [0,5] else 1):
                x=230+i*407-xcam-t*4
                y=hz+6+i*12
                poly(img,[(x,y),(x+52,y),(x+48,y+5),(x+6,y+5)],p[7])
                rect(img,x+19,y-5,27,5,p[7])
                stroke(img,x+25,y-15,x+25,y,p[7],1)
                dot(img,x+25,y-15,1,(255,216,144))
        if kind==3:
            for j in range(5):
                s=.46+.16*j
                x=264+j*216-xcam*1.4
                y=hz+23
                turbine(img,x,y-113*s,s,.58*t+j*1.4)
                rect(img,x-9,y-5,19,6,p[7])
        if kind in [0,1,3,5]:
            for i in range(5 if kind==1 else 3):
                x=(123+i*71+t*(74-i*4)-xcam*.8)%1580
                y=180+sin(i*2)*36+sin(t*.79+i)*9-ycam
                gull(img,x,y,7+i*2.4,t+i,p[8] if kind!=5 else p[6])
        if kind in [2,6]:
            train=self.tr
            h=train.shape[0]
            y=hz-h+92
            rect(img,0,y+h,W,21,p[8]);rect(img,0,y+h+24,W,5,p[8])
            # A train rolls through the crossing with alternating signal lights.
            left=round(W+280-(W+train.shape[1]+500)*dt)
            xa=max(0,left);xb=min(W,left+train.shape[1])
            if xb>xa:img[y:y+h,xa:xb]=train[:,xa-left:xb-left]
            for j in range(10):
                x=(j*184-5*xcam)%1800-140
                rect(img,x,y+h+18,29,260,p[8])
            if kind==2:
                lights(img,1060-(xcam-43)*2.23,202-ycam*.95,1.12,t)
                wires(img,221-(xcam-43)*1.57,48-ycam,p[8],.87)
            else:
                wires(img,985-(xcam-43)*1.93,69-ycam,p[8],.95,4)
                stripe(img,[(0,89),(745,204),(1280,150)],p[8],3)
        if kind in [1,4,5,6,7]:
            if night:
                for x,y,s in self.stars:
                    strength=(1+sin(x+t*s))*.4
                    if strength<.2:continue
                    glow(img,x-xcam,y+50-ycam,5,(120,145,201),strength)
                if kind==5:
                    u=(dt-.35)*4
                    if 0<u<1:
                        x=780-440*u;y=90+138*u
                        for j in range(43):
                            glow(img,x+j*2,y-j*.63,3,(165,184,232),sin(pi*u)*(1-j/43))
            if kind in [4,5,7]:
                for j in range(33):
                    idx=self.rays[j]
                    x=int((idx[0]*1640-t*180)%1640)-80
                    y=653+idx[1]*96
                    glow(img,x,y,8+idx[2]*24,(220,113,57) if j%3 else (79,163,220),.18+idx[3]*.58)
                # The cool wash and amber ceiling lights are separate train-window reflections.
                pane=img.copy()
                poly(pane,[(0,0),(0,616),(276,0)],(107,148,172))
                poly(pane,[(1203,0),(984,720),(1280,720),(1280,0)],(193,130,114))
                cv.addWeighted(img,.91,pane,.09,0,img)
                glow(img,232,6,235,(178,106,60),.28+energy*.11)
                for i in range(3):
                    x=134+i*387+int(2*sin(t))
                    stroke(img,x,-1,x+193,17,(104,98,91),7)
                rect(img,0,687,1280,33,p[8])
                rect(img,0,690,1280,4,p[7])
                rect(img,1176,0,104,720,p[8])
                rect(img,1163,0,13,720,p[7])
                rect(img,1182,0,3,720,p[7])
                # Refracted rain moving down the glass.
                for j,(dx,dy,sz,ph) in enumerate(self.mist):
                    if kind not in [5,7]:break
                    x=1158*dx+4*sin(4*dy+t)
                    y=(715*dy+(t**1.2)*23*sz+10*cos(2*t*ph))%735-25
                    dot(img,x,y,5*sz,(60,72,96))
                    dot(img,x+sz,y+sz,3*sz,(128,143,163))
                    dot(img,x-sz,y-2*sz,sz*1.5,(242,225,197))
        if kind in [3,0]:
            # Wind bends roots and tips differently. Near grass moves faster than the beach.
            if kind==0:
                for i in range(10):
                    x=(255*i-t*428)%2300-200
                    rect(img,x,H-96,14,120,p[8])
                rect(img,0,H-90,W,7,p[8]);rect(img,0,H-52,W,5,p[8])
            for x,ht,s,ph,width in self.grass:
                a=((x-t*(204 if kind==0 else 48)+65)%1640)-95
                top=a+ht*(s+.14*sin(t*3+ph)+.19)
                y=H+6-ht
                color=p[8] if width>1 else p[7]
                stripe(img,[(a,H+1),(a+.28*(top-a),H-ht*.55),(top,y)],color,width)
                if width==2:stroke(img,top,y,top+ht*.07,y-13,p[7],4)
        if kind in [1,4,7]:
            # Several structures at varying depth yield rapidly changing parallax.
            if kind in [1,7]:
                wires(img,round(535-460*dt),210-ycam*1.3,p[8],1.65,21)
            x=int(1550-(1850 if kind!=1 else 1240)*dt)
            if 0<=x<W+64:
                rect(img,x-23,0,40,H,p[8])
                rect(img,x+13,0,5,H,p[7])
                rect(img,x-26,451,49,21,p[7])
                xa=max(0,x-43);xb=min(W,x+47)
                if xb>xa:img[:,xa:xb]=cv.blur(img[:,xa:xb],(21,2))
        if not night:
            glow(img,sx,sy,106,(62,40,18),.37+.55*pulse)
            for i in [1.32,1.54,1.87]:
                glow(img,sx+i*(620-sx),sy+i*(407-sy),20+i*15,(48,97,92),.19+.11*energy)
        # Film texture, gentle corner falloff and an occasional exposure leak.
        cv.multiply(img,self.vig,img,1/255.)
        grain=cv.resize(np.roll(self.grain,round(t*124),axis=1),(W,H),interpolation=cv.INTER_LINEAR)
        cv.addWeighted(img,1.,cv.cvtColor(grain,cv.COLOR_GRAY2RGB),.82,-102.5+energy*2,img)
        if dt>.959 and kind in [1,3,4]:
            glow(img,34,H//2,460,(194,76,30),smooth((dt-.959)*22)*.65)
        return img

def _sound(path):
    # Low-rate envelope and spectral flux are enough for cuts and flare intensity.
    args=[ffmpeg(),'-nostdin','-v','error','-i',str(path),'-map','0:a:0','-ac','1','-ar','12000','-f','f32le','-']
    size=0
    energy=[];flux=[]
    last=np.zeros((1,251))
    taper=np.hanning(500)
    # Decode in chunks to keep working memory bounded even for long narrations.
    with subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=WIN) as decoder:
        while True:
            block=decoder.stdout.read(500*4*512)
            if not block:break
            samples=np.frombuffer(block,dtype='<f4')
            size+=len(samples)
            packets=np.pad(samples,(0,(-len(samples))%500)).reshape(-1,500)
            energy.append(np.sqrt(np.mean(packets**2,axis=1)))
            spec=np.log1p(np.abs(np.fft.rfft(packets*taper,axis=1)))
            flux.append(np.maximum(np.diff(spec,axis=0,prepend=last),0).mean(axis=1))
            last=spec[-1:].copy()
        if decoder.wait() or not size:raise ValueError('文件中没有可解码的音轨，请重新选择。')
    d=size/12000
    energy=np.concatenate(energy)
    flux=np.concatenate(flux)
    def scale(f):return np.clip(f/max(np.percentile(f,94),1e-5),0,1)
    energy=scale(energy)
    motion=scale(flux)
    for i in range(1,len(energy)):
        energy[i]=.86*energy[i-1]+.14*energy[i]
        motion[i]=max(motion[i],motion[i-1]*.68)
    return d,energy,motion,flux
def _shots(frames,env,flux):
    i=k=0
    order=[0,1,2,3,5,4,6,0,2,7,3,6,5,1,0,4,7]
    tones=[2,1,2,2,4,3,2,0,3,4,1,2,4,1,2,3,5]
    while i<frames:
        idx=k%len(order); start=i
        pace=float(env[min(frames-1,i):min(i+60,frames)].mean())
        delta=(4.12,3.2,3.5,4.45,4.7,3.85)[k%6]
        end=i+round(delta*FPS*(1.11-.24*pace))
        if frames-end<44:
            i=frames
        else:
            a,b=end-11,end+12
            bias=1.05-.52*abs(np.arange(a,b)-end)/12
            i=int(a+np.argmax(flux[a:b]*bias)) if np.max(flux[a:b])>1e-5 else end
        yield start,i,order[idx],tones[idx],1729+idx*113+k
        k+=1
def _codec():
    for enc in [['-c:v','libx264','-threads','2','-preset','veryfast','-crf','17'],['-c:v','h264_mf','-b:v','8000k'],['-c:v','mpeg4','-q:v','2','-threads','2']]:
        cmd=[ffmpeg(),'-nostdin','-v','error','-f','lavfi','-i','color=size=1280x720:rate=24','-frames:v','2',*enc,'-f','null','-']
        if subprocess.run(cmd,capture_output=True,creationflags=WIN).returncode==0:return enc
    raise RuntimeError('本机 FFmpeg 没有可用的视频编码器')
def render(audio,out,title='',duration=20.,progress=print):
    """Render a new MP4. An audio path supplies both duration and sound; None makes a silent short."""
    cv.setNumThreads(2)
    out=Path(out).resolve()
    if out.suffix.lower()!='.mp4':raise ValueError('请选用 .mp4 格式保存')
    if out.exists():raise FileExistsError('目标视频已存在，请使用新文件名。')
    out.parent.mkdir(parents=True,exist_ok=True)
    if audio is not None:
        audio=Path(audio).resolve(strict=True)
        progress('正在分析音频的强弱与节奏…')
        duration,env,pulse,flux=_sound(audio)
        count=len(env)
    else:
        if not math.isfinite(duration) or duration<=0:raise ValueError('预览时长必须大于零')
        count=max(1,round(duration*FPS))
        env=np.full(count,.45);pulse=np.full(count,.12);flux=np.zeros(count)
    shots=list(_shots(count,env,flux))
    with tempfile.TemporaryDirectory(dir=str(out.parent),prefix='mv_') as tmp:
        target=Path(tmp)/'finished.mp4'
        cmd=[ffmpeg(),'-nostdin','-hide_banner','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s:v',f'{W}x{H}','-r',str(FPS),'-i','pipe:0']
        if audio is not None:cmd+=['-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:a','aac','-b:a','224k']
        else:cmd+=['-an']
        cmd+=[*_codec(),'-pix_fmt','yuv420p','-movflags','+faststart',str(target)]
        with (Path(tmp)/'video.log').open('w+b') as log:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=log,stdout=subprocess.DEVNULL,creationflags=WIN)
            try:
                for cut,(a,b,kind,tone,seed) in enumerate(shots):
                    shot=Shot(kind,tone,seed,(b-a)/FPS)
                    for n in range(a,b):
                        if n==a or n%48==0:
                            progress('镜头 %d / %d · 正在渲染 %d%%'%(cut+1,len(shots),100*n/count))
                        t=(n-a)/FPS
                        frame=shot.frame(t,env[n],pulse[n])
                        if cut==0 and title:
                            fade=min(smooth(t/.42),smooth((shot.length-t)/.74))
                            if fade>0:add_title(frame,title,float(fade))
                        shade=min(1,(count-n)/min(16,count*.28))
                        if shade<1:frame=cv.convertScaleAbs(frame,alpha=shade)
                        proc.stdin.write(memoryview(frame))
                    del shot
                proc.stdin.close()
                rc=proc.wait()
                if rc:raise BrokenPipeError
            except BrokenPipeError:
                proc.wait()
                log.seek(0)
                raise RuntimeError('视频编码失败 '+log.read().decode('utf8','replace')[-380:])
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
                if not proc.stdin.closed:proc.stdin.close()
        if out.exists():raise FileExistsError('目标视频已存在，未覆盖')
        target.rename(out)
    progress('视频渲染完成')
    return out
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='生成原创海岸旅行 MV，可导入本机已有音频。')
    parser.add_argument('--audio',type=Path)
    parser.add_argument('--out',required=True,type=Path)
    parser.add_argument('--title',default='')
    parser.add_argument('--duration',type=float,default=20.)
    opt=parser.parse_args()
    render(opt.audio,opt.out,opt.title,opt.duration)
