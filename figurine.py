"""Procedural waist-up figurine in glTF 2.0. No third-party models or textures.
Input coordinates follow the design sheet. Output is Y-up, right-handed, +Z in front.
Run with NumPy to rebuild. All surfaces, trim, bows, eyes and strands are meshes.
"""
from pathlib import Path
import json,struct,math,sys
import numpy as np
from math import sin,cos,sqrt,pi
TAU=2*pi
OUT=Path(__file__).resolve().parent/'assets'/'Mikky.glb'
OUT.parent.mkdir(exist_ok=True)
group='Head'
data={}
def setgroup(name):
    global group
    group=name
    data.setdefault(name,[[],[],[],[]])
def color(c):
    if isinstance(c,str):
        return np.asarray([int(c[i:i+2],16) for i in (0,2,4)],float)
    return np.array(c,dtype=float)
def normalize(v):
    return v/np.maximum(1.e-10,np.linalg.norm(v,axis=-1,keepdims=True))
def append(p,c,tri,delta=None):
    pos,colors,faces,alt=data[group]
    size=sum(q.shape[0] for q in pos)
    pos.append(np.array(p,float).reshape(-1,3))
    colors.append(np.clip(c,1,255).reshape(-1,3))
    faces.append(np.asarray(tri).reshape(-1,3)+size)
    alt.append(np.zeros_like(pos[-1]) if delta is None else np.asarray(delta,dtype=float).reshape(-1,3))
def shade(c,normal,shine=0):
    light=np.clip(normal@np.array([-.43,-.71,.558]),-1.,1.)
    rim=(np.maximum(0,-normal[...,0]-.6)+np.maximum(0,-normal[...,1]-.8))*.18
    soft=.92+.10*light + .055*np.tanh(12*(light+.3)) + rim
    glint=np.maximum(0.,normal@np.array([-.38,-.54,.751]))**18*shine
    return color(c)*soft[...,None]+np.array([1.,.89,.81])*glint[...,None]+np.array([1.,.37,.23])*np.maximum(0,-light[...,None])*7
def surface(p,c,shine=0,wrap=True,other=None,ink=None):
    p=np.asarray(p,float)
    r,k,_=p.shape
    across=np.roll(p,-1,1)-np.roll(p,1,1) if wrap else np.gradient(p,axis=1)
    down=np.gradient(p,axis=0)
    normals=normalize(np.cross(across,down))
    if np.mean((p-p.mean(axis=1,keepdims=True))*normals)<-.05 and wrap:normals*=-1
    if not wrap and np.mean(normals[...,2])<0:normals*=-1
    rgb=shade(c,normals,shine)
    if ink is not None:rgb=ink(rgb,normals)
    a=np.arange(k*(r-1)).reshape(-1,k)
    b=np.roll(a,-1,axis=1)
    if not wrap:a,b=a[:,:-1],b[:,:-1]
    faces=np.stack([a,a+k,b,b,a+k,b+k],axis=-1).reshape(-1,3)
    append(p,rgb,faces,None if other is None else other-p)
def curve(keys,sub=4):
    a=np.array(keys,float)
    if len(a)==2:return np.linspace(a[0],a[1],sub+1)
    s=[]
    for j in range(len(a)-1):
        p,q,r,t=a[max(j-1,0)],a[j],a[j+1],a[min(j+2,len(a)-1)]
        u=(np.arange(sub)/sub)[:,None]
        s.extend(q+.5*u*((r-p)+u*((2*p-5*q+4*r-t)+u*(3*q-p-3*r+t))))
    return np.array([*s,a[-1]])
def spin(x,angles):
    for a,(i,j) in zip(angles,((0,1),(0,2),(1,2))):
        if a:
            v=x[...,i].copy()
            x[...,i]=v*cos(a)-x[...,j]*sin(a)
            x[...,j]=v*sin(a)+x[...,j]*cos(a)
    return x
def ball(center,size,c,shine=0,rot=(0,0,0),lr=12,around=23,other=None,ink=None):
    v=np.linspace(-pi/2+.0001,pi/2-.0001,lr)[:,None]
    u=np.arange(around)[None,:]*TAU/around
    base=np.stack([np.sin(u)*np.cos(v),np.sin(v)+np.zeros_like(u),np.cos(u)*np.cos(v)],axis=2)
    p=spin(base*np.array(size),rot)+center
    alt=None if other is None else spin(base*np.array(other[1]),rot)+other[0]
    surface(p,c,shine,other=alt,ink=ink)
def tube(keys,rad,c,n=7,sub=4,shine=0,target=None):
    def path(pts):
        p=curve(pts,sub)
        r=p[:,3] if p.shape[1]>3 else np.ones(len(p))*rad
        p=p[:,:3]
        forward=normalize(np.gradient(p,axis=0))
        through=np.array([0.,0.,1.])
        u=normalize(np.cross(forward,through))
        if np.min(np.linalg.norm(u,axis=1))<.05:u=normalize(np.cross(forward,[1.,0.,0.]))
        side=normalize(np.cross(u,forward))
        a=np.arange(n)*TAU/n
        return p[:,None,:]+np.maximum(.05,r)[:,None,None]*(u[:,None,:]*np.sin(a)[None,:,None]+side[:,None,:]*np.cos(a)[None,:,None])
    surface(path(keys),c,shine,other=path(target) if target is not None else None)
def loft(keys,c,n=48,sub=3,shine=0,tilt=0,puff=None,ink=None):
    # centres x,y,z followed by x/z radii
    d=curve(keys,sub)
    t=np.arange(n)[None,:]*TAU/n
    x=np.sin(t)*np.maximum(.2,d[:,3:4])
    z=np.cos(t)*np.maximum(.2,d[:,4:5])
    if puff:
        factor=1+puff[1]*np.cos(t*puff[0])
        x*=factor;z*=factor
    p=np.stack((d[:,0:1]+x,d[:,1:2]+x*tilt,d[:,2:3]+z),axis=-1)
    surface(p,c,shine,ink=ink)
def oval(center,rx,ry,c,rad=1.2,tilt=0,dz=0,shine=0,n=26):
    pts=[]
    for i in np.arange(0,n+1)*TAU/n:
        x,y=rx*cos(i),ry*sin(i)
        pts.append((center[0]+x,center[1]+y+x*tilt,center[2]+x*dz))
    tube(pts,rad,c,sub=1,n=6,shine=shine)
def strand(keys,c='81716a',accent=None,outline=True,shine=10):
    # C-shaped sections taper along the comb direction. The ribbon is closed on the back.
    q=curve(keys,5)
    p=q[:,:3]; widths=np.maximum(.16,q[:,3:4])
    z=np.maximum(.12,q[:,4:5])
    tang=normalize(np.gradient(p,axis=0))
    norm=normalize(np.cross(tang,[0,0,1]))
    a=np.arange(16)[None,:]*(TAU/16)
    shell=p[:,None,:]+norm[:,None,:]*(np.sin(a)*widths)[...,None]+np.array([0,0,1.])*(np.cos(a)*z)[...,None]
    def silk(rgb,normal):
        h=(p[:,1:2]-155)/20
        spec=(np.exp(-h**2)*.35+np.exp(-((h-.6)/.23)**2)*.49)*np.maximum(0,np.cos(a))
        return rgb+spec[...,None]*np.array([41,36,32])
    surface(shell,c,shine,ink=silk)
    for i in ([-1,1] if outline else []):
        pts=p+norm*widths*i
        tube(np.c_[pts,np.minimum(.9,widths*.28)],.84,'483838',sub=1,n=4)
    if accent:
        pos=p+norm*widths*-.57
        pos[:,2]+=z[:,0]*.89
        tube(np.c_[pos,np.minimum(widths[:,0]*.157,4.4)],1.2,accent,n=6,sub=1)
def flip(keys,sign):
    return [(430+(k[0]-430)*sign,*k[1:]) for k in keys]

dark='483636';hair='8c7b71';ash='9d8f83';nut='684f47';lime='c4d64e';ribbon='38252e';ivory='ebe7df';gold='d9b571';skin='ffe9df'
setgroup('Coat')
# Broad knit, waist and collar. Silhouette stays tapered even from the side.
loft([(430,412,-5,44,43),(430,438,-6,93,68),(430,471,-6,164,83),(430,508,-2,176,94),(430,577,0,166,109),(430,628,0,173,115),(430,670,-3,159,102),(430,751,0,124,78),(430,831,-1,125,84),(430,910,0,161,98),(430,940,0,165,99)],ivory,64,3,5,puff=(26,.008))
loft([(430,330,-7,38,42),(430,362,-8,42,43),(430,425,-4,43,47),(430,466,-3,61,51)],skin,n=36)
loft([(430,382,-2,53,51),(430,392,-2,54,53),(430,418,-2,55,56),(430,451,-2,65,63),(430,466,-2,78,67)],'e7e5dd',n=72,puff=(18,.014))
loft([(430,742,-7,121,77),(430,764,-6,134,84),(430,920,-4,195,113),(430,940,-3,194,114)],'473633',n=56,puff=(15,.037))
loft([(430,755,-4,135,87),(430,765,-4,138,89),(430,786,-4,140,90),(430,795,-4,140,89)],'342a2c',n=56)
for sign in (-1,1):
    for offset in (0,7):
        pts=[]
        for i in range(23):
            a=pi*i/22
            pts.append((430+sign*76*sin(a),443+(45+offset)*cos(a),54+36*cos(a)))
        tube(pts[:12],4.8,gold if offset==0 else 'a78957',n=8,sub=1,shine=45)
    for dy in [506,607,709]:
        for dx in (0,9):
            path=[]
            for q in range(13):
                y=dy+q*8.5
                x=sign*(dx+28*sin(pi*q/12))
                z=np.interp(y,[506,577,628,670,751,831],[95,112,118,103,81,85])-.0017*x*x
                path.append((430+x,y,z))
            tube(path,2.1,'d8cec1',n=5,sub=1)
    x=430+sign*154
    ball((x,516,-4),(48,80,54),skin,rot=(-sign*.32,0,0))
    loft([(x,548,0,54,54),(x+sign*25,616,0,43,55),(x+sign*68,835,10,54,58),(x+sign*78,940,15,72,62)],ivory,n=32)
    setgroup('Sleeves')
    # Draped oversized sleeves with wide contrasting folds.
    side=flip([(572,525 if sign==1 else 443,0,35,56),(605,565 if sign==1 else 474,-6,53,67),(623,642,5,58,80),(645,707,12,48,72),(654,766,15,62,82),(663,824,24,68,89),(673,916,15,81,89),(684,940,13,83,90)],sign)
    loft(side,'98705b' if sign>0 else '946c5a',n=43,puff=(9,.061))
    strand(flip([(579,528 if sign>0 else 443,52,2,3),(573,571 if sign>0 else 475,66,20,13),(564,668,87,35,15),(550,810,104,34,16),(579,940,114,44,18)],sign),'725244')
    strand(flip([(654,619,34,3,2),(647,700,70,24,9),(660,767,102,21,8),(692,861,114,23,10),(704,935,98,6,6)],sign),'c99976',outline=False)
    setgroup('Coat')
    tube(flip([(524,454,65),(510,557,121),(482,684,127),(453,775,126)],sign),3.8,'8f6943',sub=8,shine=38)
    for k in range(14):
        q=k/14
        x=430+sign*(95-73*q)
        y=457+q*318
        z=np.interp(y,[457,557,684,775],[66,123,128,129])
        ball((x,y,z),(3.9,6,3.9),gold,38,lr=6,around=8)
# Chest pin and hanging ID badge
for x,y,hue in [(320,620,'55434a'),(344,668,'b8d433')]:
    ball((x,y,122),(28,28,8),'4b3136',12)
    ball((x,y,126),(23,23,7),hue,20)
    oval((x,y,133),17,17,'b5716d' if y>640 else gold,1.7)
    tube([(x-14,y-13,134),(x+14,y+13,134)],2.4,ribbon)
    tube([(x-14,y+13,134),(x+14,y-13,134)],2.4,ribbon)
def block(x,y,z,w,h,d,c):
    loft([(x,y-h/2,z,w*.5,d*.5),(x,y+h/2,z,w*.5,d*.5)],c,n=8,sub=1)
block(431,834,136,92,128,24,'38262e')
block(431,836,152,70,95,8,'faefe4')
block(451,836,158,9,88,3,lime)
ball((423,819,161),(14,10,4),'bba497')
for s in [-1,1]:
    ball((423+5*s,819,165),(1.4,2.1,1),'3c343d')
    ball((423+8*s,812,161),(4.1,6.3,4.1),'907268',rot=(s*.51,0,0))
# Back of the hair and neck.
setgroup('Head')
loft([(429,51,-44,31,31),(429,87,-56,124,81),(429,155,-64,156,105),(429,279,-83,156,105),(432,368,-101,149,95),(442,425,-113,139,82),(443,456,-116,86,40)],'67534e',n=57,puff=(13,.023))
for s in (-1,1):
    ball((430+s*109,297,-3),(19,34,19),'f6c8bc',6,rot=(s*.4,0,0))
    ball((430+s*110,294,11),(10,19,4),'d48770',rot=(s*.4,0,0))
def cheek(rgb,norm):
    v=np.linspace(0,1,len(rgb))[:,None]
    x=np.arange(rgb.shape[1])[None,:]/rgb.shape[1]*TAU
    blush=np.exp(-((v-.598)/.067)**2)*np.exp(-((np.abs(np.sin(x))-.595)/.17)**2)*np.maximum(0,np.cos(x))
    return np.minimum(255,rgb+np.array([4,3,2]))-blush[...,None]*np.array([0,46,38])
loft([(430,110,-1,23,34),(430,128,0,80,73),(430,175,4,109,96),(430,223,5,117,104),(430,270,4,115,103),(430,307,4,112,98),(430,328,4,98,92),(430,351,6,74,81),(430,369,12,40,63),(430,379,17,18,42),(430,381,15,1,.8)],skin,n=70,sub=4,ink=cheek)
# Petite nose, ear pearl, rim of the chin.
ball((430,304,101),(4,4.6,3.1),'ffe3d4',30)
tube([(427,307,104,.18),(430,308,104,.9),(432,307,104,.12)],1.,'c69785',n=5)
ball((528,333,48),(11,11.5,10),'efeaea',80)
ball((525,329,57),(3.8,3.2,2.8),'ffffff',20,lr=7)
for s in [-1,1]:
    tube(flip([(462,231,104,1),(482,226,99,2),(503,225,87,1.3),(514,227,76,.2)],s),1.1,'5e4138')
    for dx in (0,5,10,15):
        tube(flip([(493+dx,296,89-dx*.74),(490+dx,302,89-dx*.74)],s),.47,'df978c',sub=1,n=4)

setgroup('Blink')
for s in (-1,1):
    x=430+s*52
    def eye_piece(dx,dy,z,rx,ry,rz,hue,gloss=0,lr=12,around=24):
        xx=x+s*dx
        h=273-abs(dx)*.03
        ball((xx,269+dy,z),(rx,ry,rz),hue,gloss,rot=(-s*.07,-s*.21,0),
             lr=lr,around=around,other=((xx,h,z-1),(rx,.10,.11)))
    eye_piece(0,0,98,29,17,6,'fffdf1')
    eye_piece(-1,-.6,104,16.4,16.8,2.3,'493e31')
    eye_piece(-1,0,106,14.8,15.5,1.6,'8b983e',10)
    eye_piece(-1,5,107.2,13,10.2,1.3,'c8c75b',12)
    eye_piece(-1,-5,108.2,13,9.7,1,'605635')
    eye_piece(-.7,-1,109.4,6.7,10.1,.9,'3e302e')
    eye_piece(-1,9,110.3,6.8,3.9,.7,'eddb80')
    eye_piece(-6*s,-6.5,112.4,4.5,4.3,1,'fffffc',25)
    eye_piece(6*s,4.5,112,1.8,1.9,1,'fffee9')
    for n in range(-2,3):
        eye_piece(n*4,13-n*n*.8,110,1,1.5,.5,'ffed9a',lr=6,around=7)
    lash=flip([(451,263,111,.6),(464,255,113,2.7),(481,253,111,3.9),(501,254,105,3.4),(512,251,98,1.6),(519,245,91,.15)],s)
    lid=flip([(451,271,111,.6),(464,274,113,1.7),(481,275,111,2.3),(501,271,105,2.6),(511,267,98,1.6),(516,264,91,.2)],s)
    tube(lash,2.4,'3d2c2d',sub=4,target=lid)
    lower=flip([(459,277,107,.09),(473,284,106,.5),(493,282,101,1.15),(505,274,95,.4)],s)
    closed=flip([(459,273,105,.09),(473,275,104,.1),(493,273,100,.12),(505,270,95,.1)],s)
    tube(lower,1,'805244',target=closed)
    tube(flip([(497,256,107,2.2),(506,249,103,.8),(508,245,103,.1)],s),1.,'412f32',
         target=flip([(497,272,107,1.5),(506,273,103,.7),(508,274,103,.1)],s))
setgroup('Mouth')
def mouthstrip(h0,h1,z,c,lift=.0):
    a=np.linspace(-1,1,23)
    def edge(b):
        y=342+2.8*(1-a*a)+b*(1-a*a)
        return np.stack([430+19*a,y,z-1.8*a*a],axis=-1)
    p=np.stack([edge(h0),edge(h1)])
    q=np.stack([edge(lift[0]),edge(lift[1])])
    surface(p,c,wrap=False,other=q)
mouthstrip(-.8,.8,94,'8e4441',(-4.3,15.5))
mouthstrip(.3,.52,94.4,'ee867a',(7,14.7))
mouthstrip(-.42,-.3,94.5,'fff0d9',(-3.9,-1.3))
for i in (-1,1):
    closed=[(410,342,93,.22),(416,343.6,94,1.03),(430,344.3+i*.51,95,1.02),(444,343.6,94,1.03),(450,342,93,.2)]
    opened=[(410,342,93,.22),(416,345+i*5,94,.91),(430,350.2+i*9.8,95,.97),(444,345+i*5,94,.91),(450,342,93,.2)]
    tube(closed,1,'8d4f48',sub=5,target=opened)
setgroup('Frames')
for side in (-1,1):
    lx=430+side*51
    for part in (0,1):
        p=[]
        for t in np.linspace(0,pi,25)+pi*part:
            dx=43*np.sign(cos(t))*abs(cos(t))**.86
            dy=(21 if sin(t)>0 else 18.5)*np.sign(sin(t))*abs(sin(t))**.81
            p.append((lx+side*dx,275+dy-.105*dx,123-.32*dx))
        tube(p,1.51,'4b3939' if part else '826448',shine=34,n=6,sub=1)
    tube(flip([(521,267,111),(535,263,77),(543,262,30),(543,265,-10)],side),1.65,'64483a',sub=4)
    ball((lx+side*42,270,110),(2.9,2.9,1.9),gold,36,lr=7,around=9)
tube([(420,274,136),(430,271,138),(440,274,136)],1.6,'674736',shine=27)
setgroup('Head')
# Layered fringe. Sections in front are swept to the edge of the eyeglass rims.
for s in [-1,1]:
    strand(flip([(457,82,32,6,7),(512,120,46,42,26),(542,190,60,36,19),(550,247,51,26,16),(527,317,47,.15,.2)],s),'877368')
    strand(flip([(450,93,54,18,10),(510,157,87,36,14),(531,213,95,29,9),(518,281,92,.18,.2)],s),'9b897f')
strand([(377,75,42,14,8),(355,152,80,31,14),(347,215,92,24,15),(350,264,87,.17,.15)],'89796f')
strand([(490,77,44,17,12),(489,158,103,32,13),(497,215,110,20,7),(505,255,111,.18,.2)],'9a897d')
strand([(405,81,75,19,11),(384,139,111,37,18),(382,201,120,30,10),(392,240,126,.12,.15)],'a39389')
strand([(438,83,74,24,12),(412,135,117,37,18),(422,193,126,22,13),(404,246,125,.14,.2)],'aa9991')
strand([(461,87,77,12,9),(461,141,128,24,15),(475,198,119,17,11),(478,234,121,.16,.2)],'a89589')
strand([(464,91,110,4.2,5),(456,161,145,5.4,6),(440,209,143,7.1,5),(406,268,128,.24,.12)],'b4c34b',shine=32)
setgroup('Locks')
# Long side locks and tied braid.
for x,dr,c in [(294,-1,'6f594d'),(558,1,'82695c')]:
    strand([(x,142,-50,10,5),(x+dr*8,225,-22,38,24),(x+dr*12,322,-31,40,25),(x+dr*4,405,-12,31,16),(x-dr*4,476,-16,.2,.22)],c)
for j in range(7):
    x,y,z=295-7*sin(j*.58),137+j*20,26
    ball((x,y,z),(16,22,14),'67534e' if j%2 else '8e7565',12,rot=((1 if j%2 else -1)*.52,0,0),lr=10,around=12)
strand([(390,81,26,11,7),(348,117,70,22,14),(325,194,80,31,20),(313,285,84,27,18),(319,379,96,22,18),(342,467,100,14,11),(351,527,101,1,1)],'827066')
strand([(374,91,118,2,2),(353,146,119,4,3),(330,233,112,4.3,4),(326,306,111,4,3),(336,425,117,3,3),(350,512,107,.13,.16)],lime)
strand([(567,170,39,12,8),(574,240,25,27,20),(568,313,28,24,15),(549,374,42,20,16),(557,408,45,.2,.2)],'735c51')
for j in range(9):
    x=574+49*sin(j*.65)
    y=276+20.8*j
    ball((x,y,-29-5*j),(33-1.17*j,32-1.28*j,30),'78615a' if j%2 else '967d6d',12,rot=((1 if j%2 else -1)*.51,0,0),lr=12,around=16)
# Right-side fabric flowers.
for (cx,cy,cz) in [(605,289,13),(593,324,23)]:
    for k in range(6):
        a=k*TAU/6
        ball((cx+20*sin(a),cy-18*cos(a),cz+3*sin(a)),(11,23,6),ivory if k%2 else 'e4ded9',18,rot=(a,0,.23),lr=10,around=14)
    ball((cx,cy,cz+11),(8,8,5),'e08d72',34)
setgroup('Cap')
loft([(429,17,-19,1,1),(429,25,-19,77,68),(431,49,-17,127,106),(437,78,-15,148,127),(439,103,-6,159,161),(439,119,-2,155,159)],'947469',n=64,sub=4,shine=11,tilt=.22,puff=(9,.012))
loft([(436,111,-2,156,160),(436,120,-2,154,163),(436,123,-2,153,162)],'47312d',n=56,tilt=.23)
setgroup('Hat')
for t in np.linspace(-1.47,1.40,37):
    x=436+154*sin(t)
    z=-2+164*cos(t)
    ball((x,116+(x-436)*.23,z),(5.95,4.65,2.7),'d6b27f',35,rot=(.23,-t,0),lr=6,around=8)
setgroup('Cap')
for t in [-1.08,-.58,-.06,.49,1.04]:
    pts=[(429,16,-19),(430+77*sin(t),25+77*sin(t)*.22,-19+69*cos(t)),(431+127*sin(t),49+127*sin(t)*.22,-17+107*cos(t)),(437+149*sin(t),79+149*sin(t)*.22,-15+128*cos(t)),(439+159*sin(t),109+159*sin(t)*.22,-6+161*cos(t))]
    tube(pts,1.15,'775149',sub=4)
setgroup('Hat')
# Bow, ribbon tails, lime trim, tassel and cabochon.
for s in [-1,1]:
    ball((574+s*24,193+s*22,102),(17,33,9),ribbon,12,rot=(-.76,0,0),lr=13)
    tube([(573,191,115),(578+19*s,191+15*s,116),(575+32*s,192+27*s,110)],2.0,'674654')
strand([(573,190,101,9,6),(567,247,101,11,7),(578,325,89,13,6),(570,412,74,11,5),(567,447,77,9,5)],ribbon,accent=lime)
strand([(578,195,84,6,4),(601,247,53,9,7),(611,268,55,10,5)],ribbon)
ball((573,190,117),(13.4,13.4,8),gold,45)
ball((573,190,124),(9,9,5),lime,40)
tube([(572,197,122),(545,231,105),(537,270,107)],1.0,gold,sub=10)
ball((537,277,108),(4.6,10.4,5.4),gold,34)

# Fine locks, beret seams, knit and metalwork.
setgroup('Head')
strand([(340,108,97,7,6),(311,183,67,17,8),(307,279,69,16,10),(322,344,75,10,6),(343,390,83,.1,.2)],'a39082',outline=False)
strand([(513,124,88,8,3),(550,183,70,16,11),(545,267,87,15,9),(533,310,82,10,5),(519,331,78,.12,.2)],'847066')
strand([(427,109,97,9,3),(401,179,130,25,7),(392,224,131,11,5),(370,246,128,.12,.12)],'aa998d',outline=False)
strand([(439,109,118,13,4),(432,171,142,13,6),(411,223,140,7,4),(385,247,131,.11,.18)],'b6a595',outline=False)
strand([(463,122,113,11,6),(487,172,115,19,12),(487,213,122,9,5),(471,240,122,.2,.1)],'9e8d81',outline=False)
for x,y,z in [(374,159,137),(398,156,148),(417,155,150),(477,150,138),(493,151,134),(524,171,121)]:
    ball((x,y,z),(4.1 if x%2 else 2.2,1.65,1.),'cfb8a4',lr=5,around=8)
setgroup('Locks')
for j in range(5):
    w=j*6
    strand([(568-w,185,-45,7.,9.),(608-w,252,8,19.,13.),(613-w,326+5*j,6,12.,11.),(584-w,390,9,23,9),(551,379+7*j,10,7.,6.),(562,331+6*j,39,.2,.2)],['655149','745b50','75645c','68564e','896f62'][j],outline=False)
for j in range(3):
    strand([(302+j*8,156,-55,4.,11.),(272+j*10,234,24,20,15),(260+j*9,337,24,17,11),(279+j*8,410,10,17,12),(284+16*j,446+j*12,33,.2,.18)],['735a50','79635b','6e564c'][j],outline=False)
tube([(291,129,75,.24),(281,174,63,1.5),(270,222,62,1.2),(261,279,60,.09)],1.1,'69463f')
setgroup('Hat')
for j in range(8):
    ball((570-j*3.4,204+j*6.3,121-j*.85),(2.3,3.9,1.5),'d6b077',22,rot=(.52,0,0),lr=6,around=7)
setgroup('Coat')
for i in range(-6,7):
    x=7.55*i;z=53*sqrt(1-(x/56)**2)
    tube([(430+x,388,z),(430+x*1.06,413,z+2),(430+x*1.25,444,z+11)],1.2,'c6bfb8',sub=5,n=4)
for i in range(-9,10):
    a=i*.16
    tube([(430+76*sin(a),442+43*cos(a),52+41*cos(a)),(430+76*sin(a),442+56*cos(a),52+41*cos(a))],1.2,'7c6240',sub=1,n=5)
for s in [-1,1]:
    for k in range(6):
        x=36+k*11
        arr=[]
        for x1,y,rx,z in [(x,505,176,96),(x+8,576,163,111),(x+13,632,175,116),(x+10,673,155,100),(x+4,744,126,78)]:
            arr.append((430+s*x1,y,z*sqrt(1.-(x1/rx)**2)+2.2))
        tube(arr,.94,'ddd7ce',n=5,sub=5)
    setgroup('Sleeves')
    strand(flip([(559,573 if s>0 else 455,28,3,2),(584,629,64,25,10),(584,698,63,27,9),(557,798,69,40,10),(592,944,91,48,12)],s),'916e5f',outline=False)
    for j in range(2):
        tube(flip([(586+6*j,601,86,.2),(582+j*7,675,104,2),(563+j*7,736,108,2),(552+j*5,814,122,1.9),(579+j*5,938,132,1.4)],s),1.8,'b58366' if j==0 else 'c19d6c',sub=5,n=5)
    for y in (740,756,845,860):
        # Follow the sleeve's convex surface at the seam instead of floating in front.
        seam=[]
        for a in np.linspace(-.84,.81,15):
            yy=y+26*a-7*a*a
            cx,cz,rx,rz=[np.interp(yy,[642,707,766,824,916,940],q) for q in
                        ([623,645,654,663,673,684],[5,12,15,24,15,13],[58,48,62,68,81,83],[80,72,82,89,89,90])]
            seam.append((cx+rx*sin(a),yy,cz+rz*cos(a)+3.8))
        tube(flip(seam,s),3.55,'694537',sub=1,n=6)
    setgroup('Coat')
    for j in range(5):
        y=532+j*43
        ball((430,y,np.interp(y,[506,577,628,670,751],[95,112,118,103,81])+3),(3.1,3.1,3.1),gold,30,lr=8,around=9)
block(519,772,104,74,31,7,'3f2924')
block(518,772,108,46,27,4,'c49854')
block(518,772,110,35,15,5,'4e342d')
# Compact indexed glTF, with actual blend shapes and animation curves.
g=dict(asset=dict(version='2.0',generator='AI Mikky Green / Atelier 5'),
       scene=0,scenes=[dict(name='Café Edition',nodes=[0])],nodes=[dict(name='Mikky',children=[1]),dict(name='Neck',translation=[0,1.75,0],children=[])],
       materials=[dict(name='Porcelain',doubleSided=True,pbrMetallicRoughness={'metallicFactor':0.,'roughnessFactor':.78},extensions={'KHR_materials_unlit':{}})],
       extensionsUsed=['KHR_materials_unlit'],meshes=[],buffers=[],bufferViews=[],accessors=[])
buf=bytearray()
def acc(arr,dtype,shape,normalized=False,bounds=False):
    while len(buf)%4:buf.append(0)
    a=np.ascontiguousarray(arr,dtype={5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[dtype])
    view=len(g['bufferViews'])
    g['bufferViews'].append(dict(buffer=0,byteOffset=len(buf),byteLength=a.nbytes))
    buf.extend(a.tobytes())
    ac=dict(bufferView=view,componentType=dtype,count=len(a),type=shape)
    if normalized:ac['normalized']=True
    if bounds:
        ac.update(min=np.atleast_1d(a.min(axis=0)).tolist(),max=np.atleast_1d(a.max(axis=0)).tolist())
    g['accessors'].append(ac)
    return len(g['accessors'])-1
lookup={}
for key,(pos,col,faces,other) in data.items():
    p,c,f,d=[np.concatenate(k) for k in (pos,col,faces,other)]
    # Local origins for rotation around the base of the neck.
    p=(p-[430,935 if key in ('Coat','Sleeves') else 375,0])*np.array([1,-1,1])/320.
    d=d*np.array([1,-1,1])/320.
    linear=np.where(c<=10.31475,c/3294.6,((c/255+.055)/1.055)**2.4)
    rgba=np.column_stack((np.maximum(1,np.round(linear*255)),np.full(len(c),255)))
    assert np.isfinite(p).all() and np.isfinite(c).all() and f.max()<len(p)
    attributes=dict(POSITION=acc(p,5126,'VEC3',bounds=True),COLOR_0=acc(rgba,5121,'VEC4',normalized=True))
    primitive=dict(attributes=attributes,indices=acc(f.flatten(),5123 if len(p)<65536 else 5125,'SCALAR'),material=0)
    node=dict(name=key,mesh=len(g['meshes']))
    mesh=dict(name=key,primitives=[primitive])
    if key in ('Blink','Mouth'):
        mesh['weights']=[0.]
        mesh['extras']={'targetNames':['blink' if key=='Blink' else 'aa']}
        primitive['targets']=[dict(POSITION=acc(d,5126,'VEC3',bounds=True))]
    g['nodes'][0 if key in ('Coat','Sleeves') else 1]['children'].append(len(g['nodes']))
    lookup[key]=len(g['nodes'])
    g['meshes'].append(mesh)
    g['nodes'].append(node)
    print(key,len(p),'vertices',len(f),'triangles')
g['animations']=[]
def animate(name,node,route,times,values):
    i=acc(times,5126,'SCALAR',bounds=True)
    o=acc(values,5126,'VEC4' if route=='rotation' else 'SCALAR')
    g['animations'].append(dict(name=name,channels=[dict(sampler=0,target=dict(node=node,path=route))],samplers=[dict(input=i,output=o,interpolation='LINEAR')]))
animate('Blink',lookup['Blink'],'weights',[0,1.94,2,2.035,2.15,3.6,3.71,3.8,4.2],[0,0,1,1,0,0,1,0,0])
animate('Speech',lookup['Mouth'],'weights',[0,.1,.25,.31,.42,.6,.71,.88,1],[0,.68,.22,.97,.11,.19,.8,.28,0])
animate('Glance',1,'rotation',[0,1.4,3,5.2,6.4],[[0,sin(a/2),0,cos(a/2)] for a in (0,.24,0,-.24,0)])
while len(buf)%4:buf.append(0)
g['buffers']=[dict(byteLength=len(buf))]
head=json.dumps(g,separators=(',',':'),ensure_ascii=False).encode('utf8')
head+=b' '*(-len(head)%4)
with OUT.open('wb') as file:
    file.write(struct.pack('<4sIIII',b'glTF',2,28+len(head)+len(buf),len(head),0x4e4f534a))
    file.write(head)
    file.write(struct.pack('<I4s',len(buf),b'BIN\0'))
    file.write(buf)
print('Saved',OUT,OUT.stat().st_size)
