"""Shared visual profiles for the studio, avatar preview and video renderer."""
from pathlib import Path
from math import sin,pi,exp
from typing import NamedTuple
ROOT=Path(__file__).resolve().parent
ASSETS=ROOT/'assets'
class Theme(NamedTuple):
    label:str
    desc:str
    primary:str
    ink:str
    light:str
    surface:str
    accent:str
    rim:str
    glow:str

STYLES={
 'cafe':Theme('花店常服','CAFE LATTE','#676e32','#41362f','#ebefda','#f7f5ee','#e8b3a0','#e7ded1','#f3dbd2'),
 'debut':Theme('出道服 v1.0','FIRST BLOOM','#39735d','#173d35','#e1f1df','#f4f8f0','#f2c388','#d9e7da','#fff0d2'),
 'debut11':Theme('出道服 v1.1','SPRING TEA','#3a756d','#1d4643','#daf0e9','#eff6f3','#f5c59c','#d4e5df','#fff0ce'),
 'nocturne':Theme('夜的亡灵','MIDNIGHT','#734576','#331f40','#efe2f1','#f7f2fb','#d5bbe6','#e2d9ea','#edd8f2'),
 'daylight':Theme('白日战斗服','DAYBREAK','#486984','#223850','#e1edf5','#f4f7fb','#ead19f','#dae3ee','#fcf1d9'),
 'chibi':Theme('奶小绿','PETIT LEAF','#6c7734','#394121','#edf1d8','#f9f8ed','#f6c876','#e6e8d6','#fbebc1'),
 'autumn':Theme('春秋常服','AUTUMN WALK','#965d46','#432f2a','#f7e9d9','#fcf6ef','#d5d97f','#e9ddce','#f6d5ae'),
}
def artwork(key='cafe'):
    return ASSETS/((key if key in STYLES else 'cafe')+'.png')

# New palettes for the supplied character drawing. Skin, eyes, fabrics and
# accessories have separate vertex buffers. No additional model assets needed.
THREADS={
 'debut':('#406c58','#6a8263'), 'debut11':('#5e8c7b','#688977'),
 'nocturne':('#494769','#453350'), 'daylight':('#94aec2','#6b89ad'),
 'chibi':('#98a45b','#7b8748'), 'autumn':('#c4825c','#995a40')
}
def styled_model(key='cafe'):
    import json,hashlib,struct,os,uuid
    orig=ASSETS/'Mikky.glb'
    if key not in THREADS:return orig
    raw=bytearray(orig.read_bytes())
    colors=THREADS[key]
    stamp=hashlib.sha256(raw+str(colors).encode()).hexdigest()[:16]
    home=ROOT.parent if ROOT.name.lower()=='app' else ROOT
    folder=Path(os.environ.get('MIKKY_DATA',home))/'work'/'stage'
    folder.mkdir(exist_ok=True,parents=True)
    dest=folder/(key+'-'+stamp+'.glb')
    if dest.exists() and dest.stat().st_size==len(raw):return dest
    n=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+n])
    base=28+n
    table=[255*(12.92*x/255 if x<1 else 1.055*(x/255)**(1/2.4)-.055) for x in range(256)]
    linear=[min(255,max(1,round(255*((x/255+.055)/1.055)**2.4))) for x in range(256)]
    for m in doc['meshes']:
        if m['name'] not in ('Sleeves','Cap'):continue
        tint=bytes.fromhex(colors[int(m['name']=='Cap')][1:])
        a=doc['accessors'][m['primitives'][0]['attributes']['COLOR_0']]
        view=doc['bufferViews'][a['bufferView']]
        start=base+view['byteOffset']
        assert a['type']=='VEC4' and a['componentType']==5121 and a['count']*4==view['byteLength']
        cache={}
        for i in range(start,start+a['count']*4,4):
            rgb=bytes(raw[i:i+3])
            if rgb not in cache:
                y=sum(table[x]*w for x,w in zip(rgb,(.26,.64,.10)))
                q=(y/116.)**.93
                cache[rgb]=bytes(linear[max(0,min(255,round(c*q+max(0,y-145)*.16)))] for c in tint)
            raw[i:i+3]=cache[rgb]
    tmp=folder/(uuid.uuid4().hex+'.tmp')
    try:
        tmp.write_bytes(raw)
        tmp.replace(dest)
    finally:tmp.unlink(missing_ok=True)
    return dest
def stage_engine():
    for base in (ROOT,ROOT.parent):
        if (base/'Stage.exe').is_file():return base/'Stage.exe'
    raise FileNotFoundError('缺少 Stage.exe，请重新解压完整程序。')
def pose(t,level,angle=None,tilt=0.,zoom=1.,glasses=True,pan=0.,idle=True):
    blink=0.
    if idle:
        for rate,delay in ((4.17,1.72),(7.43,4.27)):
            x=(t-delay+rate*.5)%rate-rate*.5
            blink=max(blink,exp(-((x-.017)/(.079 if x>=0 else .052))**2))
    a=4.8*sin(t*.77)+2.1*sin(t*1.43) if angle is None else angle
    y=tilt+(1.2*sin(t*1.75)+.83*level if idle else 0.)
    return (f'{a:.2f} {y:.2f} {max(0.,min(1.,level)):.3f} {blink:.3f} {t:.3f} {zoom:.3f} {int(glasses)} {pan:.4f}\n').encode('ascii')
