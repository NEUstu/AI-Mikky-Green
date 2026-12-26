"""Lightweight pitch-synchronous correction only for vocal tracks supplied by the user.

The original singer's measured local period guides voiced parts of the new
voice. Uncertain, very short and unvoiced regions pass through unchanged.
"""
import numpy as np
from scipy import fft,signal,ndimage

SR=48000
STEP=240  # 5 ms
RATE=12000
L=576     # 48 ms
LO=14
HI=181


def _pitch(x):
    a=signal.resample_poly(x,1,4)
    a=np.pad(a,(L//2,L//2))
    f=np.lib.stride_tricks.sliding_window_view(a,L)[::STEP//4]
    f=f-f.mean(axis=1,keepdims=True)
    spectrum=fft.rfft(f,n=L*2,axis=1)
    ac=fft.irfft(spectrum.real**2+spectrum.imag**2,axis=1)
    power=np.cumsum(f*f,axis=1)
    lag=np.arange(LO-1,HI+2)
    norm=np.sqrt(np.maximum(1.e-14,power[:,L-1-lag]*(power[:,-1:]-power[:,lag-1])))
    corr=np.clip(ac[:,lag]/norm,-1,1)
    mid=corr[:,1:-1]
    peak=(corr[:,:-2]<mid)&(mid>=corr[:,2:])
    # A gentle short-lag preference limits octave-down errors.
    score=np.where(peak,mid-.035*np.log2(lag[1:-1]/LO),-1.)
    pos=np.argmax(score,axis=1)+1
    i=np.arange(len(pos))
    prev,curr,nxt=corr[i,pos-1],corr[i,pos],corr[i,pos+1]
    refine=.5*(nxt-prev)/np.maximum(1e-6,2*curr-prev-nxt)
    period=lag[pos]+np.clip(refine,-.49,.49)
    pitch=RATE/period
    level=np.sqrt(power[:,-1]/L)
    conf=np.where((level>max(np.percentile(level,90)*.025,1e-4))&(score[i,pos-1]>0),curr,0.)
    return ndimage.median_filter(pitch,5),conf


def _marks(y,guide,lo,hi,f0):
    """Find repeatable glottal events near each expected pulse."""
    center=lo
    marks=[]
    while center<hi:
        t=SR/f0[min(len(f0)-1,int(center/STEP))]
        width=max(3,round(t*(.21 if marks else .49)))
        left=max(0,round(center)-width)
        right=min(len(guide),round(center)+width+1)
        if left>=right:break
        support=guide[left:right]
        ramp=1.-.5*((np.arange(len(support))+left-center)/width)**2
        p=left+int(np.argmax((support-support.min())*ramp))
        marks.append((p,int(round(t))))
        center=p+t
    return marks


def follow(source,converted):
    """TD-PSOLA, preserving the generated vocal's formants and sample count."""
    if len(converted)<SR*.12:return converted
    n=len(converted)
    if n!=len(source):raise ValueError('歌声轨与音色轨时长不一致。')
    src,c1=_pitch(source)
    dst,c2=_pitch(converted)
    valid=(c1>.68)&(c2>.65)&(src>68)&(src<815)&(dst>68)&(dst<810)
    ratio=src/dst
    valid &= (ratio>=.52)&(ratio<=1.95)
    # Do not impose a pitch through unvoiced syllables or a bad octave estimate.
    mask=ndimage.binary_closing(valid,structure=np.ones(3))
    labels,count=ndimage.label(mask)
    if not count:return converted
    guide=signal.sosfiltfilt(signal.butter(3,1200,fs=SR,output='sos'),converted)
    result=converted.copy()
    for s in ndimage.find_objects(labels):
        a,b=s[0].start,s[0].stop
        if b-a<13:continue
        cents=1200*np.log2(ratio[a:b])
        if np.percentile(abs(cents),70)<32:continue
        # Eliminate isolated gross pitch errors while allowing genuine slides.
        target=ndimage.gaussian_filter1d(np.log2(src[a:b]),1.0)
        target=2**target
        lo=max(0,int(a*STEP))
        hi=min(n,int(b*STEP))
        marks=_marks(converted,guide,lo,hi,dst)
        if len(marks)<4:continue
        weight=np.zeros(hi-lo,np.float32)
        acc=np.zeros_like(weight)
        j=0
        center=float(marks[0][0])
        while center<hi:
            while j+1<len(marks) and center>(marks[j][0]+marks[j+1][0])*.5:
                j+=1
            p,t=marks[j]
            anchor=round(center)
            left=max(-t,lo-anchor,-p)
            right=min(t+1,hi-anchor,n-p)
            if right>left:
                win=.5+.5*np.cos(np.arange(left,right)*(np.pi/t))
                sl=slice(anchor+left-lo,anchor+right-lo)
                weight[sl]+=win
                acc[sl]+=converted[p+left:p+right]*win
            center+=SR/target[min(len(target)-1,max(0,round(center/STEP)-a))]
        ramp=max(1,min((hi-lo)//4,STEP*4))
        mix=np.minimum(1.,weight*6.)
        mix[:ramp]*=np.linspace(0,1,ramp)
        mix[-ramp:]*=np.linspace(1,0,ramp)
        result[lo:hi]=(1.-mix)*converted[lo:hi]+mix*acc/np.maximum(weight,.01)
    return result
