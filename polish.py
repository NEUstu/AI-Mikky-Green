"""48 kHz speech polish with a soft voiced/unvoiced mask. Never gate syllable boundaries."""
import numpy as np
from scipy import signal, ndimage, fft
SR=48000
def unit(x):
    z=np.clip(x,0.,1.)
    return z*z*(3.-2.*z)
def denoise(x,sr=SR,amount=1.):
    if sr!=SR or x.ndim!=1: raise ValueError('音质处理需要 48 kHz 单声道输入。')
    if len(x)<1200 or np.max(abs(x))<1.e-5:return x.copy()
    # 40 ms windows; overlap adds at 5 ms intervals. No hard spectral threshold.
    L=1920
    step=240
    win=signal.windows.hann(L,sym=False).astype('float32')
    orig=x.astype('float32')
    sig=signal.sosfiltfilt(signal.butter(2,70,fs=sr,btype='highpass',output='sos'),orig).astype('float32')
    padded=np.pad(sig,(L,L+(-len(sig))%step))
    rows=np.lib.stride_tricks.sliding_window_view(padded,L)[::step]
    bands=np.fft.rfftfreq(L,1/sr).astype('float32')
    # Use normalized autocorrelation of low/mid frequencies, with consonants explicitly protected.
    down=signal.resample_poly(padded,1,3)
    a=np.lib.stride_tricks.sliding_window_view(down,640)[::step//3]
    a=a-a.mean(axis=-1,keepdims=True)
    s=np.cumsum(a*a,axis=1)
    l=np.arange(33,139)
    autoc=fft.irfft(abs(fft.rfft(a,n=1280))**2,axis=-1)
    norm=np.sqrt(np.maximum((s[:,639-l])*(s[:,-1:]-s[:,l-1]),1e-13))
    periodic=np.max(autoc[:,l]/norm,axis=1)
    y=fft.rfft(rows*win)
    power=np.square(abs(y))
    low=np.sum(power[:,7:150],axis=1)+1e-10
    high=np.sum(power[:,185:578],axis=1)+1e-10
    balance=10*np.log10(high/low)
    loud=10*np.log10(np.maximum(1e-12,rows.var(axis=1)))
    vowel=unit((periodic-.44)/.40)*unit((-balance-4.)/13.)
    voiced=ndimage.gaussian_filter1d(vowel,1.65)
    quiet=unit((np.percentile(loud,92)-loud-24)/21)
    unvoiced=unit((balance+11)/13)
    # Relative spectral contrast isolates valleys around harmonics. Retain unvoiced airflow.
    lvl=10*np.log10(power+1e-9)
    peaks=ndimage.maximum_filter1d(lvl,size=9,axis=1)
    floor=ndimage.gaussian_filter(unit((peaks-lvl-4)/12),sigma=(1.4,.9))
    gain=np.interp(bands,[0,140,280,520,950,1600,2750,3800,5400,7400,8500,13500,18000,24000],
                    [0,0,-.38,-.75,-.26,.18,.92,1.08,.48,0,-.30,-.55,-.55,-.55]).astype('float32')
    residual=np.interp(bands,[0,400,1300,3400,6400,12000,24000],[0,.4,1.5,2.15,2.7,3.5,3.5]).astype('float32')
    top=np.interp(bands,[0,3800,5700,8100,9900,13000,18000,24000],[0,0,.55,2.25,4.45,4.8,3.9,3.9]).astype('float32')
    db=gain[None,:]-voiced[:,None]*(top[None,:]+residual[None,:]*floor)
    db-=quiet[:,None]*(1-.68*unvoiced[:,None])*(1.7+2.8*unit((bands-2200)/5500))
    gainmap=np.exp(np.float32(amount*np.log(10)/20)*db)
    wave=fft.irfft(y*gainmap,axis=1)*win
    out=np.zeros_like(padded)
    for i in range(L//step):
        block=wave[i::L//step].ravel()
        out[i*step:i*step+len(block)]+=block
    out=out[L:L+len(orig)]/3.
    # Loudness matching by broadband energy; leave a little inter-sample headroom.
    out*=np.sqrt(np.mean(orig*orig)/max(1e-10,np.mean(out*out)))
    out*=min(1.,.925/np.max(np.abs(out)))
    return out.astype('float32')
