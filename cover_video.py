"""Render a local album-cover movie. Only the selected audio and adjacent artwork/lyrics are used.

Example (in the local GPT-SoVITS Python environment):
  python -B cover_video.py --audio mix.wav --source original.flac --out cover.mp4
An original.lrc or original.srt provides timed lines. Artwork can be original.jpg or
original.png. The supplied art is kept still. Moving components are drawn procedurally.
"""
import argparse
import bisect
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

if __package__:
    from . import mv, talkvideo as captions
else:
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import mv
    import talkvideo as captions


W, H, FPS = mv.W, mv.H, mv.FPS
BASE = Path(__file__).resolve().parent
MILK = (255, 247, 222)
PEACH = (255, 174, 145)
MIST = (174, 209, 211)
AA = cv.LINE_AA
STAMP = re.compile(r'\[(?:(\d+):)?(\d+):(\d{1,2})(?:[.:](\d{1,3}))?\]')


def _lyrics(path, duration):
    """LRC has priority. A timestamp with no words is an explicit musical break."""
    lyric = path.with_suffix('.lrc')
    if lyric.is_file():
        raw = lyric.read_bytes()
        for enc in ('utf-8-sig', 'utf-16', 'gb18030', 'cp932'):
            try:
                data = raw.decode(enc)
                if STAMP.search(data):
                    break
            except UnicodeError:
                continue
        else:
            data = ''
        # A positive LRC offset makes the words appear earlier.
        match = re.search(r'\[offset\s*:\s*([+-]?\d+)\s*\]', data, re.I)
        advance = int(match[1]) / 1000 if match else 0.
        by_time = {}
        for line in data.splitlines():
            stamps = list(STAMP.finditer(line))
            if not stamps:
                continue
            text = line[stamps[-1].end():].strip()
            text = re.sub(r'<(?:\d+:)?\d+:\d{1,2}(?:[.:]\d+)?[>]', '', text)
            for stamp in stamps:
                hr, minute, sec, sub = stamp.groups()
                t = 3600*int(hr or 0) + 60*int(minute) + int(sec) + float('0.'+(sub or '0')) - advance
                group = by_time.setdefault(t, [])
                if text and text not in group:
                    group.append(text)
        ordered = sorted(t for t in by_time if t < duration) + [duration]
        result = []
        for at, end in zip(ordered, ordered[1:]):
            if end <= 0 or not by_time[at]:
                continue
            pages = captions._pages('   '.join(by_time[at]))
            total = sum(map(captions._weight, pages))
            pos = at
            for line in pages:
                stop = min(end, pos + (end-at)*captions._weight(line)/max(.1, total))
                if stop > 0:
                    result.append((max(0., pos), stop, line))
                pos = stop
        if result:
            return result
    return captions._cues(path.with_suffix('.srt'), duration)


def _artwork(source,skin='cafe'):
    from wardrobe import artwork
    fallback = artwork(skin)
    path = next((source.with_suffix(ext) for ext in ('.png','.jpg','.jpeg')
                 if source.with_suffix(ext).is_file()), fallback)
    with Image.open(path) as handle:
        art = ImageOps.exif_transpose(handle).convert('RGBA')
    res = Image.Resampling.LANCZOS
    if path == fallback and skin=='cafe':
        return ImageOps.fit(art.convert('RGB'), (840,840), res, centering=(.5,.38))
    # Preserve transparent edges and complete portrait silhouettes over a softly tinted mat.
    canvas = Image.new('RGB', (840,840), (216,224,211))
    blurred = ImageOps.fit(art, (70,70), res)
    soft = Image.new('RGB', (70,70), (216,224,211))
    soft.paste(blurred, mask=blurred.getchannel('A'))
    canvas.paste(Image.fromarray(cv.GaussianBlur(np.asarray(soft),(0,0),3.5)).resize((840,840)))
    art = ImageOps.contain(art, (840,840), res)
    canvas.paste(art, ((840-art.width)//2,(840-art.height)//2), art.getchannel('A'))
    return canvas


def _window(art, rng):
    # Reflected street lights and condensation on the far side of a pane of glass.
    y, x = np.mgrid[:H,:W].astype('float32')
    matte = np.array(art.resize((7,4)), dtype='float32')
    under = cv.resize(matte, (W,H), interpolation=cv.INTER_CUBIC)
    under *= np.array([.045,.075,.10],dtype='float32')
    under += (10,18,31)
    for u,v,rx,ry,col in [
            (60,121,280,460,(6,54,61)),(530,156,260,213,(23,47,52)),
            (865,702,257,150,(40,19,20)),(1117,-14,199,155,(62,37,33)),
            (99,687,330,120,(40,23,14)),(1351,562,131,320,(17,48,44))]:
        lum = np.exp(-((x-u)/rx)**2-((y-v)/ry)**2)
        under += lum[:,:,None]*np.array(col,dtype='float32')
    overlay = np.zeros_like(under)
    spots = [(29,377),(310,24),(534,658),(1,653),(1043,47),(1268,332),(1126,724)]
    for u,v in spots:
        for i in range(17):
            a,b = int(rng.normal(u,100)),int(rng.normal(v,47))
            r = int(rng.uniform(4,27) if i else rng.uniform(44,83))
            c = [(231,106,57),(254,186,104),(83,184,176),(116,167,244)][int(rng.integers(4))]
            c = np.array(c)*rng.uniform(.11,.59)
            cv.circle(overlay,(a,b),r,tuple(c),-1)
            cv.circle(overlay,(a,b),r,tuple(c*1.36),2)
            cv.ellipse(overlay,(a,b+2*r),(max(2,r//2),r*4),0,0,360,tuple(c*.14),-1)
    under += cv.GaussianBlur(overlay,(0,0),4.3)
    # A dark central band keeps the captions legible even over white artwork.
    under *= (1-.55*np.exp(-((x-929)/401)**6-((y-377)/260)**4))[:,:,None]
    under += rng.normal(0,1.85,(H,W,1))
    base = mv.ui(under)
    # Water beads refract the image beneath them; the lower rim catches window light.
    wet = base.copy()
    for _ in range(2200):
        u,v = int(rng.integers(W)), int(rng.integers(H))
        r = int(1+8*rng.random()**5)
        if 656 < u < 1230 and 160 < v < 595 and rng.random() < .96:
            continue
        h = int(r*rng.uniform(1.,1.6))
        cu = tuple(map(float,base[v,u]))
        cv.ellipse(wet,(u,v),(r,h),0,0,360,tuple(q*.44 for q in cu),-1,AA)
        if r > 2:
            part = tuple(map(float,base[max(v-h*3,0),min(u+r,W-1)]))
            cv.ellipse(wet,(u,v+1),(r-1,h-1),0,0,360,part,-1,AA)
            cv.ellipse(wet,(u,v),(r-1,h-1),0,31,136,(131,164,173),1,AA)
        cv.circle(wet,(u-1,v-h//2),int(r>5),(207,236,235),-1,AA)
    return cv.addWeighted(base,.64,wet,.36,0)


def _record(base):
    # Concentric pressing grooves with an anisotropic, blue-black vinyl sheen.
    y,x = np.mgrid[-212:213,-212:213].astype('float32')
    radius = np.hypot(x,y)
    angle = np.arctan2(y,x)
    shine = (.55+.45*np.cos(2*angle-1.6))**11
    shine += .32*(.55+.45*np.cos(2*angle+1.7))**22
    shade = .76+.22*np.sin(radius*2.7)+.07*np.sin(radius*.45)
    shade *= np.where((radius%35) < 2, .45, 1.)
    plate = (13+shade*(12+87*shine))[:,:,None]*np.array([.76,.97,1.14])
    plate[radius>204] = (17,23,25)
    plate[radius>208] = np.stack([i[radius>208] for i in (28+76*shine,43+103*shine,57+119*shine)],-1)
    plate = mv.ui(plate)
    for r,c in [(90,(22,25,29)),(84,(230,179,124)),(81,(165,84,63)),(78,(225,139,105)),
                (51,(245,200,169)),(48,(39,77,77))]:
        cv.circle(plate,(212,212),r,c,-1,AA)
    region = base[149:574,229:654]
    alpha = np.clip(211-radius,0,1)[:,:,None]
    region[:] = region*(1-alpha)+plate*alpha


def _font(n):
    for name in ('STSONG.TTF','simsun.ttc','msyh.ttf'):
        path = captions.FONT_DIR/name
        if path.is_file():
            return ImageFont.truetype(str(path),n)
    return captions._face(n)


def _text(d,x,y,s,f,color,tracking):
    for c in s:
        d.text((x,y),c,font=f,fill=color,anchor='lm')
        x += f.getlength(c)+tracking


def _aster(d,x,y,r,fill):
    p = []
    for i in range(48):
        a = i*math.tau/48
        distance = r*(.15+.85*math.cos(2*a)**6)
        p.append((x+distance*math.cos(a),y+distance*math.sin(a)))
    d.polygon(p,fill)


def _design(art,title,has_lyrics):
    rng = np.random.default_rng(3721)
    bg = _window(art,rng)
    shadow = np.zeros((H,W),dtype='uint8')
    cv.circle(shadow,(443,376),216,194,-1)
    cv.rectangle(shadow,(91,155),(511,603),211,-1)
    bg = mv.ui(bg*(1.-cv.GaussianBlur(shadow,(0,0),19.)[:,:,None]/255))
    _record(bg)
    image = Image.fromarray(bg)
    d = ImageDraw.Draw(image)
    # The sleeve, pale uncoated paper surrounding the illustration and a thin spine.
    d.rectangle((74,138,516,580),fill=MILK)
    image.paste(art.resize((426,426), Image.Resampling.LANCZOS),(82,146))
    d.line((77,139,77,579),fill=(209,191,165),width=1)
    d.line((78,139,78,579),fill=(255,255,243),width=1)
    _aster(d,92,74,18,PEACH)
    _aster(d,107,62,7,MILK)
    _text(d,125,74,'明前奶绿',captions._face(20,'medium'),MILK,4)
    _text(d,244,75,'AI MIKKY GREEN',captions._face(13,'small'),MIST,3)
    _text(d,1093,74,'SIDE  A',captions._face(15,'small'),MILK,3)
    d.line((1189,74,1203,74),fill=PEACH,width=2)
    d.line((1196,67,1196,81),fill=PEACH,width=2)
    # Small catalogue mark along the lower spine, separate from user-supplied lyrics.
    _text(d,75,646,'RAIN   SESSIONS',captions._face(13,'small'),MILK,3)
    d.line((256,646,318,646),fill=MIST)
    _text(d,337,646,'AI 音声',captions._face(15,'medium'),MILK,3)
    if title:
        y = 221 if has_lyrics else 315
        title = ' '.join(title.split())
        if len(title)>96:
            title = title[:95]+'…'
        for n in range(73 if has_lyrics else 82,23,-2):
            f = _font(n) if not re.search('[ぁ-ヾ]',title) else captions._face(n,'jp')
            lines = captions._lines(title,f,499)
            if len(lines)<=2 and all(f.getlength(line)<=499 for line in lines):
                break
        if len(lines)>2:
            lines = lines[:2]
            lines[-1] = lines[-1][:-1]+'…'
        elif len(lines)==2:
            lines = captions._balance(title,lines,f,499)
        for i,line in enumerate(lines):
            yy = y+(i-(len(lines)-1)/2)*n*1.14
            d.text((703,yy),line,font=f,fill=MILK,anchor='lm',stroke_width=1,stroke_fill=MILK)
    yy = 325 if has_lyrics else 427
    _aster(d,713,yy,10,PEACH)
    d.line((735,yy,786,yy),fill=PEACH,width=1)
    return np.asarray(image).copy()


def _type(text):
    mask = Image.new('L',(516,161))
    draw = ImageDraw.Draw(mask)
    font,lines,dy = captions._layout(text,497,151,limit=3,max_size=38,kind='jp' if re.search('[ぁ-ヾ]',text) else 'medium')
    widths = []
    for i,line in enumerate(lines):
        y = 79+(i-(len(lines)-1)/2)*dy
        draw.text((6,y),line,font=font,anchor='lm',fill=255)
        widths.append((y-dy/2,y+dy/2,font.getlength(line)))
    return np.asarray(mask,dtype='float32')[:,:,None]/255,widths


def _sing(img,t,cue,typeset):
    start,end,_ = cue
    mask,widths = typeset
    elapsed = (t-start)/max(.001,end-start)
    # Line timestamps drive a gentle reading sweep, not inferred word timestamps.
    fade = min(1.,elapsed*10,(1.-elapsed)*10)
    y = 341 + round(6*(1-fade))
    roi = img[y:y+161,699:1215]
    color = np.empty_like(roi)
    color[:] = (227,235,229)
    edge = elapsed * sum(width for _,_,width in widths)
    for top,bottom,width in widths:
        until = max(0,min(515,round(6+edge)))
        color[max(0,round(top)):round(bottom),:until] = PEACH
        edge -= width
    cv.blendLinear(roi,color,1-mask[:,:,0]*fade,mask[:,:,0]*fade,dst=roi)


def _rain(img,t,drops,streaks,pulse):
    # Fast streaks and slow slipping droplets are two independent planes.
    sheet = np.zeros((H,W),dtype='uint8')
    for x,y,v,k in streaks:
        y = (y+v*t)%(H+83)-42
        x = (x-v*t*.119+2*math.sin(t+v))%(W+41)-20
        l = v*.025
        alpha = k*.37 if 663<x<1230 and 115<y<603 else k
        if 74<x<516 and 137<y<580:
            alpha *= .38
        cv.line(sheet,(int(x),int(y)),(int(x-.12*l),int(y+l)),int(alpha),1,AA)
    for x,y,v,k in drops:
        yy = int((y+v*(t+.38*math.sin(2.4*t+x)))%(H+80))-40
        xx = int(x+2*math.sin(yy*.05+k))
        r = int(k)
        cv.line(sheet,(xx,yy),(xx,yy-r*7),9,1,AA)
        cv.ellipse(sheet,(xx,yy),(r,2*r),0,33,146,58,1,AA)
        cv.circle(sheet,(xx-1,yy-r),1,74,-1,AA)
    cv.add(img,cv.cvtColor(sheet,cv.COLOR_GRAY2RGB),dst=img)
    for x,y,col,speed in [(568,17,(25,51,56),.57),(1242,553,(34,62,49),.89),(203,698,(67,31,17),.72)]:
        mv.glow(img,x+31*math.sin(speed*t),y,118,col,.58+.3*math.sin(speed*t)+.19*pulse)
    # A moving glint follows the rim of the record.
    for phase in (0,2.7,4.2):
        a = (t*.74+phase)%math.tau
        x,y = 441+207*math.cos(a),361+207*math.sin(a)
        if x>531:
            mv.glow(img,x,y,13,(150,213,218),min(1.,(x-531)/24)*.55)


def _wave(img,i,levels,duration):
    pos = i/max(1,len(levels)-1)
    for k in range(99):
        x = 708+k*5
        j = i+k-49
        magnitude = levels[j] if 0<=j<len(levels) else 0.
        height = 1+round(24*magnitude**.93)
        cv.line(img,(x,548-height),(x,548+height),
                PEACH if k==49 else (216,229,217) if k<49 else (110,147,151),2,AA)
    x = round(706+494*pos)
    cv.line(img,(706,606),(1200,606),(114,143,145),1,AA)
    cv.line(img,(706,606),(x,606),PEACH,2,AA)
    cv.circle(img,(x,606),4,MILK,-1,AA)
    for x,s in ((706,i/FPS),(1148,round(duration))):
        cv.putText(img,captions._clock(s),(x,648),cv.FONT_HERSHEY_SIMPLEX,.55,MIST,1,AA)


def render(audio,out,title='',progress=print,source=None,skin='cafe'):
    """Mux the local mix. The source path locates sibling sidecars even after a voice conversion."""
    cv.setNumThreads(2)
    audio = Path(audio).resolve(strict=True)
    source = Path(source).resolve() if source else audio
    out = Path(out).resolve()
    if out.suffix.lower() != '.mp4':
        raise ValueError('请使用 .mp4 格式保存歌词视频。')
    if out.exists():
        raise FileExistsError('视频已存在，请更换文件名。')
    out.parent.mkdir(exist_ok=True,parents=True)
    progress('正在读取音频、封面和歌词…')
    duration,env,pulse,_ = mv._sound(audio)
    levels = np.clip((env-.86*np.r_[0.,env[:-1]])/.14,0.,1.)
    cues = _lyrics(source,duration)
    index = [at for at,_,_ in cues]
    if not cues:
        progress('未找到可用的同名 LRC 或 SRT，将只显示封面、标题和声波。')
    base = _design(_artwork(source,skin),title.strip() or source.stem,bool(cues))
    rng = np.random.default_rng(521)
    streaks = rng.uniform([0,0,510,7],[W,H,1460,40],(471,4)).tolist()
    drops = rng.uniform([0,0,13,2],[W,H,84,4.5],(43,4)).tolist()
    drops = [p for p in drops if p[0]<72 or 520<p[0]<695 or p[0]>1215]
    with tempfile.TemporaryDirectory(prefix='sleeve_',dir=str(out.parent)) as tmp:
        target = Path(tmp)/'cover.mp4'
        cmd = [mv.ffmpeg(),'-nostdin','-v','error','-f','rawvideo','-pix_fmt','rgb24','-s:v',f'{W}x{H}',
               '-r',str(FPS),'-i','pipe:0','-i',str(audio),'-map','0:v:0','-map','1:a:0',*mv._codec(),
               '-pix_fmt','yuv420p','-c:a','aac','-b:a','224k','-movflags','+faststart',str(target)]
        with (Path(tmp)/'encode.log').open('w+b') as log:
            proc = subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=log,creationflags=mv.WIN)
            last = None
            try:
                for i in range(len(env)):
                    if i%48==0:
                        progress(f'正在合成雨景歌词视频 {100*i//len(env)}%')
                    t = i/FPS
                    img = base.copy()
                    _rain(img,t,drops,streaks,float(pulse[i]))
                    j = bisect.bisect_right(index,t)-1
                    if j>=0 and t<cues[j][1]:
                        if last!=j:
                            ink = _type(cues[j][2])
                            last = j
                        _sing(img,t,cues[j],ink)
                    _wave(img,i,levels,duration)
                    proc.stdin.write(memoryview(img))
                proc.stdin.close()
                if proc.wait():
                    raise BrokenPipeError
            except BrokenPipeError as exc:
                proc.wait()
                log.seek(0)
                raise RuntimeError('歌词视频编码失败 '+log.read().decode('utf8','replace')[-450:]) from exc
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                if not proc.stdin.closed:
                    proc.stdin.close()
        if out.exists():
            raise FileExistsError('同名视频已存在，未覆盖。')
        target.rename(out)
    progress('歌词视频已完成')
    return out


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--audio',required=True,type=Path)
    cli.add_argument('--source',type=Path)
    cli.add_argument('--title',default='')
    cli.add_argument('--out',required=True,type=Path)
    opts = cli.parse_args()
    render(opts.audio,opts.out,title=opts.title,source=opts.source)
