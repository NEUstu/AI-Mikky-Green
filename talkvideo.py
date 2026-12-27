"""Local flower-radio video. Uses the supplied host illustration and the WAV's sibling SRT."""
from pathlib import Path
from functools import lru_cache
from math import sin, cos, pi
import argparse, bisect, os, re, subprocess, sys, tempfile, unicodedata
import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont
BASE=Path(__file__).resolve().parent
if str(BASE) not in sys.path:sys.path.insert(0,str(BASE))
from mv import _sound, _codec, ffmpeg, WIN, W, H, FPS, glow
GREEN=(27,65,55)
LEAF=(68,113,86)
GOLD=(179,131,73)
PINK=(220,111,88)
SAGE=(137,160,130)
FONT_DIR=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'
@lru_cache(maxsize=96)
def _face(size,kind='medium'):
    seq={'bold':['msyhbd.ttc','msjhbd.ttc'],'light':['msyhl.ttc','msjh.ttc'],
         'jp':['YuGothB.ttc','msgothic.ttc'],'roman':['georgia.ttf','times.ttf'],
         'small':['segoeuisb.ttf','arialbd.ttf'],'heavy':['georgiab.ttf','timesbd.ttf']}.get(kind,[])
    for name in seq+['msyh.ttc','simsun.ttc','arial.ttf']:
        if (FONT_DIR/name).is_file():return ImageFont.truetype(str(FONT_DIR/name),size)
    return ImageFont.load_default()
def _weight(s):
    return sum(1 if unicodedata.east_asian_width(c) in ('W','F') else .51 for c in s)
def _cuts(s):
    # Retain punctuation with the preceding phrase and keep English words intact.
    parts=re.findall(r"[a-zA-Z0-9]+(?:['’.-][a-zA-Z0-9]+)*|.",s)
    tokens=[]
    for p in parts:
        if len(p)>18:tokens.extend(p)
        elif p in '。、，！？：；…」』】）!?,.:;”’)]}' and tokens:tokens[-1]+=p
        else:tokens.append(p)
    return tokens
def _pages(s):
    tokens=_cuts(s)
    pages=[]
    while tokens:
        running=0.;best=[];i=0
        for i,t in enumerate(tokens):
            running+=_weight(t)
            if running>30:break
            if running>=15:
                reward=4 if t[-1] in '。！？?!.' else 2.1 if t[-1] in '、，；,-:; ' else 0
                best.append((running*.3+reward,i+1))
        if running<=30:
            part=''.join(tokens).strip()
            if part:pages.append(part)
            break
        at=max(best)[1] if best else max(1,i)
        part=''.join(tokens[:at]).strip()
        if part:pages.append(part)
        tokens=tokens[at:]
    return pages
def _time(t):
    h,m,s=re.split(':',t)
    return int(h)*3600+int(m)*60+float(s.replace(',','.'))
def _cues(path,duration):
    if not path.is_file():return []
    raw=path.read_bytes()
    for encoding in ('utf-8-sig','utf-16','gb18030'):
        try:
            s=raw.decode(encoding)
            if '-->' in s:break
        except UnicodeError:continue
    else:return []
    out=[]
    for block in re.split(r'\n[ \t]*\n',s.replace('\r','').strip()):
        hit=re.search(r'(\d+:\d\d:\d\d[,.]\d{1,3})\s*-->\s*(\d+:\d\d:\d\d[,.]\d{1,3})[^\n]*\n(.*)',block,re.DOTALL)
        if not hit:continue
        t0=max(0.,_time(hit[1])); t1=min(duration,_time(hit[2]))
        if t1<=t0:continue
        words=' '.join(re.sub('<[^<>]*>','',hit[3]).split())
        pages=_pages(words)
        total=sum(map(_weight,pages))
        t=t0
        for phrase in pages:
            end=min(t1,t+(t1-t0)*_weight(phrase)/max(.1,total))
            out.append((t,end,phrase));t=end
    return sorted(out)
def _lines(text,f,width):
    tokens=_cuts(text)
    lines=[]
    while tokens:
        row=''
        for i,s in enumerate(tokens):
            if not row and s.isspace():continue
            if row and f.getlength(row+s)>width:
                lines.append(row.strip());tokens=tokens[i:];break
            row+=s
        else:
            if row.strip():lines.append(row.strip())
            break
    return lines
def _layout(text,width,height,limit=3,max_size=46,kind=None):
    if not kind:kind='jp' if re.search('[ぁ-ヾ]',text) else 'bold'
    for size in range(max_size,12,-2):
        f=_face(size,kind)
        lines=_lines(text,f,width)
        step=round(size*1.48)
        if len(lines)<=limit and len(lines)*step<=height and all(f.getlength(r)<=width+2 for r in lines):
            if len(lines)>1 and (kind=='jp' or f.getlength(lines[-1])<width*.52):
                lines=_balance(text,lines,f,width)
            return f,lines,step
    return f,lines,step
def _balance(text,lines,f,width):
    # Avoid a one-word (or one-kana) orphan. Prefer commas to an arbitrary CJK line break.
    tokens=_cuts(text)
    target=f.getlength(text)/len(lines)
    best={0:(0,[])}
    size=[f.getlength(t) for t in tokens]
    for row in lines:
        new={}
        for start,(prior,chosen) in best.items():
            length=0
            for i in range(start,len(tokens)):
                t=tokens[i]
                length+=size[i]
                if length>width+3:break
                if t.isspace():continue
                nxt=i+1
                while nxt<len(tokens) and tokens[nxt].isspace():nxt+=1
                loss=prior+((target-length)/width)**2
                if t[-1] in '。！？，、;,.?!':loss-=.038
                if t[-1] in 'をのにはでともへが':loss-=.026
                if length<width*.32:loss+=.5
                if nxt not in new or new[nxt][0]>loss:new[nxt]=(loss,chosen+[''.join(tokens[start:i+1])])
        best=new
    proposal=best.get(len(tokens),(0,lines))[1]
    return proposal if all(f.getlength(s)<=width+2 for s in proposal) else lines
def _tracking(d,x,y,text,color,font,spacing):
    for c in text:
        d.text((x,y),c,font=font,fill=color,anchor='lm')
        x+=font.getlength(c)+spacing
def _petal(d,x,y,s,a,color):
    def pt(u,v):return (round(x+s*(u*cos(a)-v*sin(a))),round(y+s*(u*sin(a)+v*cos(a))))
    points=[pt(0,0),pt(.23,-.17),pt(.54,-.23),pt(.86,-.21),pt(1.,-.07),pt(1.,.1),pt(.88,.23),pt(.54,.22),pt(.31,.17)]
    d.polygon(points,color)
def _flower(d,x,y,s,color,c):
    for i in range(9):_petal(d,x,y,s,2*pi*i/9+.45,color)
    d.ellipse([x-s*.29,y-s*.29,x+s*.29,y+s*.29],fill=c)
def _sprig(d,x,y,s,a,tint=(163,178,144)):
    def point(u,v):return round(x+s*(u*cos(a)-v*sin(a))),round(y+s*(u*sin(a)+v*cos(a)))
    stem=[point(.1*sin(u*pi),-u) for u in np.linspace(0,1,24)]
    d.line(stem,fill=tint,width=max(round(s*.013),1))
    for i in range(2,10):
        u=.1*i;side=(-1)**i
        start=point(.1*sin(u*pi),-u)
        _petal(d,*start,s*(.26-.1*u),a-pi/2+side*(.6+.38*sin(i)),tint)
def _background(title,has_captions,skin='cafe',model=False):
    from wardrobe import STYLES,artwork
    theme=STYLES.get(skin,STYLES['cafe'])
    # Illustration is shown at its natural aspect ratio. No face or body warping.
    host=Image.open(artwork()).convert('RGB')
    scale=678/host.width
    host=host.resize((678,round(host.height*scale)),Image.Resampling.LANCZOS)
    image=Image.new('RGB',(W,H),theme.glow)
    if not model:image.paste(host,(602,-1))
    else:
        layer=ImageDraw.Draw(image)
        layer.ellipse((686,39,1256,609),fill=theme.light,outline='#fff8ed',width=4)
        for x,y0 in ((739,115),(1129,53),(1191,475),(729,426)):
            _flower(layer,x,y0,24,tuple(bytes.fromhex(theme.accent[1:])),(255,249,210))
    y,x=np.mgrid[0:H,0:W].astype('float32')
    light=5.4*np.cos(x*.0056-y*.002)+3.3*np.sin((x+y)*.007)
    light+=np.random.default_rng(4141).normal(0,1.4,(H,W))
    paper=np.clip(np.array(tuple(bytes.fromhex(theme.surface[1:])),'float32')+light[...,None],0,255).astype('uint8')
    mask=np.asarray(image)
    curve=616+.00077*(y-355)**2
    image=Image.fromarray(np.where((x<curve)[...,None],paper,mask))
    d=ImageDraw.Draw(image)
    # Small botanical engravings and an arch follow the glass-house portrait.
    _sprig(d,496,-24,110,2.61,(217,222,194))
    _sprig(d,564,-35,206,2.74,(226,225,199))
    _sprig(d,689,-22,171,3.61,(209,218,190))
    _sprig(d,561,767,103,-.45,(221,223,192))
    _sprig(d,653,765,216,-.38,(207,216,185))
    _sprig(d,0,753,120,.42,(210,218,188))
    _flower(d,609,664,28,(246,222,190),(220,173,111))
    _flower(d,669,65,29,(252,240,209),(219,174,115))
    for dx,col,thickness in [(0,(253,248,228),6),(-8,(209,171,109),1)]:
        d.line([(int(curve[j,0])+dx,j) for j in range(H)],fill=col,width=thickness)
    for h in [151,570]:
        cx=round(curve[h,0])-8
        d.polygon([(cx,h-9),(cx+5,h),(cx,h+9),(cx-5,h)],fill=GOLD)
    d.ellipse((63,60,121,118),fill=GREEN)
    _flower(d,92,89,20,(250,241,214),(226,149,96))
    _tracking(d,135,77,'明前奶绿',theme.ink,_face(25,'bold'),3)
    _tracking(d,136,107,'AI MIKKY GREEN',theme.primary,_face(11,'small'),2.4)
    if skin in STYLES and skin!='cafe':
        sticker=Image.open(artwork(skin)).convert('RGBA')
        sticker.thumbnail((88,88),Image.Resampling.LANCZOS)
        image.paste(sticker,(571,19),sticker)
    d.rounded_rectangle((442,68,549,106),radius=19,fill=GREEN)
    d.ellipse((455,83,463,91),fill=(244,160,122))
    d.text((475,86),'AI 配音',fill=(255,249,225),font=_face(17,'bold'),anchor='lm')
    d.line((70,157,548,157),fill=(208,203,173),width=1)
    if title and has_captions:
        t=title.strip()
        f,lines,step=_layout(t,484,83,limit=2,max_size=24,kind='medium')
        if len(lines)>2:lines=lines[:2];lines[-1]=lines[-1][:-1]+'…'
        for j,line in enumerate(lines):d.text((69,197+j*step),line,font=f,fill=LEAF,anchor='lm')
    else:
        _tracking(d,72,200,'G R E E N H O U S E    /    O N   A I R',LEAF,_face(13,'small'),1)
    d.text((62,239),'“',font=_face(86,'heavy'),fill=PINK,anchor='lt')
    d.text((528,501),'”',font=_face(64,'heavy'),fill=(221,178,133),anchor='lt')
    d.line((70,598,537,598),fill=(219,209,181))
    return np.asarray(image).copy(),scale
def _copytext(bg,text,subtitle=True):
    image=Image.fromarray(bg)
    d=ImageDraw.Draw(image)
    if not subtitle and _weight(text)>56:
        text=_pages(text)[0]+'…'
    f,lines,step=_layout(text,497,219,limit=3,max_size=45 if subtitle else 56)
    center=382
    for i,s in enumerate(lines):
        y=center+(i-(len(lines)-1)/2)*step
        d.text((68,y),s,font=f,fill=GREEN,anchor='lm')
    return np.asarray(image)
def _lip(a,s,open_,vowel):
    if open_<.045:return
    # Virtual lip contour. Only the smile interior is painted; the surrounding art stays untouched.
    left=602+412*s; right=602+450*s; y0=342*s-1
    r=1.-.29*vowel
    width=(right-left)*r
    mid=(left+right)/2
    xs=np.linspace(-1.,1.,25)
    height=s*(3+14*open_)
    x=mid+width*.5*xs
    arch=y0-.2*xs+s*(2.5-.6*vowel)*(1-xs**2)
    up=arch-(1-xs**2)*height*.27
    down=arch+(1-xs**2)*height*.73
    def contour(x,u,d):
        return np.rint(np.column_stack([np.r_[x,x[::-1]],np.r_[u,d[::-1]]])*16).astype('int32')
    boundary=contour(x,up,down)
    cv.fillPoly(a,[boundary],(116,49,50),cv.LINE_AA,shift=4)
    midt=down-(1-xs**2)*height*.42
    cv.fillPoly(a,[contour(x,midt,down)],(226,119,116),cv.LINE_AA,shift=4)
    if open_>.46:
        teeth=up+(1-xs**2)*min(3.1,height*.22)
        cv.fillPoly(a,[contour(x[3:-3],up[3:-3],teeth[3:-3])],(255,229,208),cv.LINE_AA,shift=4)
    cv.polylines(a,[boundary],True,(134,59,54),1,cv.LINE_AA,shift=4)
def _clock(seconds):
    n=int(max(0,seconds))
    return f'{n//60:02d}:{n%60:02d}'
def _scope(img,i,levels,duration):
    n=len(levels); y=553
    for j in range(71):
        k=i+j-35
        h=1.05+(24*levels[k]**1.35 if 0<=k<n else 0)
        x=74+6*j
        c=PINK if abs(j-35)<2 else LEAF if j<35 else (172,188,158)
        cv.line(img,(x,round(y-h)),(x,round(y+h)),c,3,cv.LINE_AA)
    u=i/max(1,n-1);x=round(72+464*u)
    cv.line(img,(72,599),(536,599),(211,211,181),2,cv.LINE_AA)
    cv.line(img,(72,599),(x,599),SAGE,2,cv.LINE_AA)
    cv.circle(img,(x,599),5,GREEN,-1,cv.LINE_AA)
    for x,val in [(69,_clock(i/FPS)),(473,_clock(round(duration)))]:
        cv.putText(img,val,(x,635),cv.FONT_HERSHEY_SIMPLEX,.56,LEAF,1,cv.LINE_AA)
def render(audio,out,title='',progress=print,skin='cafe',model=False):
    """Mux any local speech recording with the adjacent SRT or show a title when no SRT exists."""
    cv.setNumThreads(2)
    audio=Path(audio).resolve(strict=True)
    out=Path(out).resolve()
    if out.suffix.lower()!='.mp4':raise ValueError('请选择 MP4 文件保存')
    if out.exists():raise FileExistsError('同名视频已存在，请换一个文件名。')
    out.parent.mkdir(exist_ok=True,parents=True)
    progress('正在读取声波和字幕时间…')
    d,slow,pulse,flux=_sound(audio)
    cues=_cues(audio.with_suffix('.srt'),d)
    lookup=[a for a,b,t in cues]
    count=len(slow)
    # Undo running-average lag on the loudness trace and smooth over a single jaw movement.
    raw=np.clip((slow-.86*np.r_[0.,slow[:-1]])/.14,0,1)
    mouth=np.clip((raw**.63-.08)*1.08,0,1)
    mouth=np.convolve(np.pad(mouth,(1,1),mode='edge'),[.31,.54,.15],'valid')
    base,scale=_background(title,bool(cues),skin,model)
    header=_copytext(base,title.strip() or 'AI Mikky Green',False) if not cues else None
    previous=None;current=base
    motes=np.random.default_rng(3977).uniform(size=(16,4))
    with tempfile.TemporaryDirectory(prefix='radio_',dir=str(out.parent)) as tmp:
        target=Path(tmp)/'radio.mp4'
        cmd=[ffmpeg(),'-nostdin','-hide_banner','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s:v',f'{W}x{H}','-r',str(FPS),'-i','pipe:0','-i',str(audio),'-map','0:v:0','-map','1:a:0',*_codec(),'-pix_fmt','yuv420p','-c:a','aac','-b:a','224k','-movflags','+faststart',str(target)]
        with (Path(tmp)/'log').open('w+b') as log:
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stderr=log,stdout=subprocess.DEVNULL,creationflags=WIN)
            stage=None
            try:
                if model:
                    from wardrobe import pose,stage_engine,styled_model
                    stage=subprocess.Popen([str(stage_engine()),str(styled_model(skin)),'752','960'],
                           stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log,creationflags=WIN)
                for i in range(count):
                    t=i/FPS
                    if i%48==0:progress(f'明前奶绿 · 正在合成口播视频 {100*i//count}%')
                    if cues:
                        j=bisect.bisect_right(lookup,t)-1
                        text=cues[j][2] if j>=0 and t<cues[j][1] else ''
                        if text!=previous:
                            current=_copytext(base,text) if text else base
                            previous=text
                    else:current=header
                    im=current.copy()
                    if model:
                        stage.stdin.write(pose(t,float(mouth[i]),angle=12*sin(t*.69)-6,zoom=1.03))
                        stage.stdin.flush()
                        buf=stage.stdout.read(752*960*4)
                        if len(buf)!=752*960*4:raise RuntimeError('三维画面导出失败，请检查模型文件。')
                        layer=np.frombuffer(buf,dtype=np.uint8).reshape(960,752,4)
                        plate=im[:,680:1244]
                        down=cv.resize(layer,(564,720),interpolation=cv.INTER_AREA)
                        plate[:]=np.clip(down[:,:,2::-1].astype(np.float32)+plate*(1.-down[:,:,3:4]/255.),0,255)
                    else:
                        _lip(im,scale,float(mouth[i]),float(pulse[i]))
                    _scope(im,i,raw,d)
                    for x,y,v,w in motes:
                        xx=716+x*550+8*sin(t*1.3+w*6)
                        yy=(760*y-13*t*(.52+v))%760-20
                        if 807<xx<1102 and 274<yy<510:continue
                        glow(im,xx,yy,3+w*9,(87,72,44),.46+.35*sin(2*t+x*11.))
                    proc.stdin.write(memoryview(im))
                proc.stdin.close()
                if proc.wait():raise BrokenPipeError
            except BrokenPipeError:
                if not proc.stdin.closed:proc.stdin.close()
                proc.wait();log.seek(0)
                raise RuntimeError('口播视频编码失败 '+log.read().decode('utf8','replace')[-350:])
            finally:
                if stage is not None:
                    if stage.poll() is None:stage.kill()
                    stage.wait()
                    stage.stdout.close()
                    try:stage.stdin.close()
                    except BrokenPipeError:pass
                if proc.poll() is None:proc.kill();proc.wait()
                if not proc.stdin.closed:proc.stdin.close()
        if out.exists():raise FileExistsError('同名文件已存在，未覆盖')
        target.rename(out)
    progress('口播视频已完成')
    return out
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--audio',required=True,type=Path)
    ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--title',default='')
    opts=ap.parse_args()
    render(opts.audio,opts.out,opts.title)
