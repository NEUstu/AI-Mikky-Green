"""Measure Mandarin pace on voiced/active parts, gaps and F0 using the same method for all takes."""
import json, re
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly, find_peaks
H=Path(__file__).resolve().parent
def han(s):
    return re.sub('[^一-鿿]','',s)
def pitch(x,sr):
    if sr!=16000:x=resample_poly(x,16000,sr)
    vals=[]
    w=np.hanning(640)
    for i in range(0,len(x)-640,320):
        block=x[i:i+640]
        if block.std()<.015:continue
        blk=(block-block.mean())*w
        corr=np.correlate(blk,blk,mode='full')[639:]
        peaks=find_peaks(corr[31:130])[0]+31
        if len(peaks):
            lag=peaks[np.argmax(corr[peaks])]
            if corr[lag]>.48*corr[0]:vals.append(16000/lag)
    return [round(float(v)) for v in np.percentile(vals,[10,50,90])] if vals else [0]*3
def levels(x,sr):
    frame=sr//100
    return np.sqrt(np.mean(x[:len(x)//frame*frame].reshape(-1,frame)**2,axis=1))
def gaps(x,sr):
    amp=levels(x,sr)
    active=amp>max(.00022,np.max(abs(x))*.012)
    idx=np.flatnonzero(active)
    if not len(idx):return 0,len(amp),[]
    a,b=idx[0],idx[-1]+1
    rests=[]
    changes=np.diff(np.r_[1,active[a:b].astype(int),1])
    for i,j in zip(np.where(changes==-1)[0],np.where(changes==1)[0]):
        if j-i>=8:rests.append((int(i+a),int(j+a)))
    return int(a),int(b),rests
def metrics(x,sr,txt):
    a,b,pauses=gaps(x,sr)
    gs=[(e-s)*.01 for s,e in pauses]
    active=max(.01,(b-a)*.01-sum(gs))
    syllables=len(han(txt))
    p=pitch(x/max(.001,float(np.max(abs(x)))),sr)
    return dict(seconds=round(len(x)/sr,3),head=a*.01,tail=round(len(x)/sr-b*.01,3),
                pace=round(syllables/active,2),f0=p,span=p[-1]-p[0],longest=round(max(gs+[0]),3),
                gaps=[round(g,2) for g in gs if g>=.13])
def profile():
    import soundfile as sf
    W=H/'work'
    data=json.loads((W/'labels.json').read_text('utf8'))
    result=[]
    for r in data:
        x,sr=sf.read(W/'5-wav32k'/r['name'],dtype='float32')
        result.append(dict(name=r['name'],text=r['y'],**metrics(x,sr,r['y'])))
    (W/'rhythm.json').write_text(json.dumps(result,indent=1,ensure_ascii=False),'utf8')
    def band(z):return [round(float(v),2) for v in np.percentile(z,[10,50,90])]
    def summarize(items):
        return {k:band([r[k] for r in items]) for k in ['pace','span','longest']}|{'pitch':band([r['f0'][1] for r in items]),'n':len(items)}
    stats={'all':summarize(result),'chat':summarize([r for r in result if '？' not in r['text']]),'questions':summarize([r for r in result if '？' in r['text']])}
    print(stats)
    (H/'models/rhythm.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2),'utf8')
    for f in (H/'models').glob('*.wav'):
        x,sr=sf.read(f,dtype='float32')
        print(f.name,metrics(x,sr,f.with_suffix('.txt').read_text('utf8')))
if __name__=='__main__':profile()
