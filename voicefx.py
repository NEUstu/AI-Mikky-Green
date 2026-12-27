"""Offline effects and microphone processing. No microphones open until Start is clicked."""
import warnings, math, wave, os, sys
from pathlib import Path
from array import array
from datetime import datetime
from uuid import uuid4
with warnings.catch_warnings():
    warnings.simplefilter('ignore',DeprecationWarning)
    import audioop
from PySide6.QtCore import QObject,Qt,QTimer,Signal,QIODevice
from PySide6.QtMultimedia import QAudio,QAudioFormat,QAudioSource,QAudioSink,QMediaDevices

# Semitones, gain dB, gate dBFS, echo wet %, tone shelf %, modulation
PRESETS={
    '自然':(0,0,-62,0,0,0),
    '清亮':(3,1,-53,0,28,0),
    '低沉':(-4,0,-54,2,-24,0),
    '小精灵':(7,0,-55,6,23,0),
    '旧收音机':(0,2,-50,0,40,1),
    '回声':(0,-1,-57,23,6,0),
    '机器人':(-1,0,-50,7,0,2)
}
RATE=48000

class Processor:
    """Two delay heads with complementary tapers, high-pass, expander, EQ and peak knee."""
    def __init__(self):
        self.buf=array('f',[0.])*16384
        self.echo=array('f',[0.])*8192
        self.at=self.at2=0
        self.size=1728
        self.phase=0.
        self.lfo=0.
        self.lp=self.hp=self.prev=0.
        self.env=0.
        self.g=1.
        self.params=PRESETS['自然']
    def process(self,b):
        if not b:return b
        semi,gain,gate,echo,tone,mode=self.params
        if self.params==PRESETS['自然']:return bytes(b)
        ratio=(1.-2.**(semi/12))/self.size
        vol=10.**(gain/20)
        noise=32768*10.**(gate/20)
        wet=echo*.01
        tone*=.009
        data=array('h',b)
        i,j,ph=self.at,self.at2,self.phase
        ring,room=self.buf,self.echo
        freq=self.lfo
        lp,hp,prev=self.lp,self.hp,self.prev
        env,g=self.env,self.g
        for index,s in enumerate(data):
            # Soft expander with ~85 ms release avoids eating the ends of words.
            env=max(abs(s),env*.99975)
            g+=(min(1.,env/noise)**2-g)*(.035 if env>=noise else .0016)
            hp=s-prev+.993*hp
            prev=s
            u=hp*g
            ring[i]=u
            if semi:
                a=ph*self.size+9
                n=int(a)
                h1=ring[(i-n)&16383]+(a-n)*(ring[(i-n-1)&16383]-ring[(i-n)&16383])
                a=(ph+.5 if ph<.5 else ph-.5)*self.size+9
                n=int(a)
                h2=ring[(i-n)&16383]+(a-n)*(ring[(i-n-1)&16383]-ring[(i-n)&16383])
                w=.5-.5*math.cos(6.283185307*ph)
                u=h1*w+h2*(1.-w)
                ph=(ph+ratio)%1.
            lp+=(u-lp)*.18
            u+=(u-lp)*tone
            if mode==1:
                u=math.tanh((u-lp)*.00013)*14400.
            if mode==2:
                u*=.25+.86*math.sin(freq)
                freq=(freq+.01139)%6.283185307
            v=room[j]
            room[j]=u+v*.32
            u=(u+v*wet)*vol
            if abs(u)>24600:u=math.copysign(24600+6790*math.tanh((abs(u)-24600)/6790),u)
            data[index]=int(u)
            i=(i+1)&16383
            j=(j+1)&8191
        self.lp,self.hp,self.prev=lp,hp,prev
        self.at,self.at2,self.phase,self.lfo=i,j,ph,freq
        self.g,self.env=g,env
        return data.tobytes()

def offline_filter(preset):
    semi,gain,gate,echo,tone,mode=preset
    chain=['aresample=48000']
    if preset!=PRESETS['自然']:
        chain+=['highpass=f=68','agate=threshold=%.7f:ratio=1.7:attack=3:release=160'%(10.**(gate/20))]
    if semi:
        r=round(RATE*2**(semi/12))
        chain+=['asetrate='+str(r),'aresample=48000','atempo=%.8f'%(RATE/r)]
    if tone:chain+=['treble=f=3400:g=%.2f'%(tone*.11)]
    if mode==1:chain+=['highpass=f=350','lowpass=f=3700','acompressor=threshold=.08:ratio=5:makeup=2']
    if mode==2:chain+=['tremolo=f=86.9:d=.87']
    if echo:chain+=['aecho=0.92:0.85:151|283:%.3f|%.3f'%(echo/100,echo/255)]
    chain+=['volume=%ddB'%gain,'apad=pad_len=240','alimiter=limit=0.93:level=disabled:attack=5','atrim=start_sample=240','asetpts=PTS-STARTPTS']
    return ','.join(chain)

def stream_format(device,output=False):
    fmt=QAudioFormat()
    fmt.setSampleFormat(QAudioFormat.Int16)
    for sr in (48000,44100,32000,24000,16000):
        for c in (1,2):
            fmt.setSampleRate(sr)
            fmt.setChannelCount(c)
            if device.isFormatSupported(fmt):return fmt
    raise ValueError('设备不支持常用 PCM 格式，请选择其他设备。')

def wav_writer(p):
    if p.exists():raise FileExistsError(str(p))
    w=wave.open(str(p),'wb')
    w.setparams((1,2,RATE,0,'NONE','not compressed'))
    return w

class Capture(QObject):
    meter=Signal(float,float)
    failed=Signal(str)
    written=Signal(object,object)
    def __init__(self,parent=None):
        super().__init__(parent)
        self.source=self.sink=self.mic=None
        self.running=False
        self.jobs=[]
        self.params=PRESETS['自然']
        self.pump=QTimer(self,interval=18)
        self.pump.setTimerType(Qt.PreciseTimer)
        self.pump.timeout.connect(self.read)
        self.outputs=[]
        self._out=None

    def start(self,folder,in_device,out_device,monitor):
        if self.running:return
        if in_device is None or in_device.isNull():raise ValueError('没有可用的麦克风，请检查设备与权限。')
        if monitor and (out_device is None or out_device.isNull()):raise ValueError('请先选择监听设备。')
        self.folder=Path(folder)
        self.folder.mkdir(exist_ok=True,parents=True)
        self.frames=0
        self.remainder=b''
        self.proc=Processor()
        self.to48=self.from48=None
        self.inf=stream_format(in_device)
        self.outf=stream_format(out_device,True) if monitor else None
        self.raw=self.wet=None
        self.basename='麦克风_'+datetime.now().strftime('%m%d_%H%M%S_')+uuid4().hex[:5]
        self.outputs=[self.folder/(self.basename+'-'+t+'.wav') for t in ('原声','变声')]
        self.running=True
        try:
            self.source=QAudioSource(in_device,self.inf,self)
            self.source.setBufferSize(self.inf.bytesForDuration(110000))
            self.mic=self.source.start()
            if not self.mic or self.source.error()!=QAudio.NoError:
                raise RuntimeError('无法打开麦克风。请检查 Windows 麦克风权限及占用情况。')
            if monitor:
                self.sink=QAudioSink(out_device,self.outf,self)
                self.sink.setBufferSize(self.outf.bytesForDuration(78000))
                self._out=self.sink.start()
                if not self._out or self.sink.error()!=QAudio.NoError:
                    raise RuntimeError('无法打开监听输出。请检查输出设备。')
            self.raw=wav_writer(self.outputs[0])
            self.wet=wav_writer(self.outputs[1])
            self.pump.start()
        except BaseException:
            self.stop(False)
            raise
    def read(self):
        if not self.running:return
        try:
            if self.source.error() not in (QAudio.NoError,QAudio.UnderrunError):
                raise RuntimeError('麦克风连接中断，已有录音已停止。')
            b=self.remainder+bytes(self.mic.readAll())
            count=len(b)//self.inf.bytesPerFrame()*self.inf.bytesPerFrame()
            self.remainder=b[count:]
            if not count:return
            x=b[:count]
            if self.inf.channelCount()==2:x=audioop.tomono(x,2,.5,.5)
            if self.inf.sampleRate()!=RATE:
                x,self.to48=audioop.ratecv(x,2,1,self.inf.sampleRate(),RATE,self.to48)
            self.proc.params=self.params
            y=self.proc.process(x)
            self.frames+=len(y)//2
            self.raw.writeframesraw(x)
            self.wet.writeframesraw(y)
            loudness=audioop.rms(y,2)/32768
            self.meter.emit(self.frames/RATE,min(1.,max(0,(loudness-.003)*5.7)**.66))
            if self._out and self.sink:
                z=y
                if self.outf.sampleRate()!=RATE:
                    z,self.from48=audioop.ratecv(y,2,1,RATE,self.outf.sampleRate(),self.from48)
                if self.outf.channelCount()==2:z=audioop.tostereo(z,2,1,1)
                # Never block the microphone if the selected playback device stalls.
                if self.sink.bytesFree()>0:self._out.write(z[:self.sink.bytesFree()])
            if self.frames*2>2**32-1048576:self.stop()
        except Exception as e:
            self.stop()
            self.failed.emit(str(e))
    def stop(self,publish=True):
        if not self.running:return
        self.running=False
        self.pump.stop()
        for stream in (self.source,self.sink):
            if stream:
                stream.stop()
                stream.deleteLater()
        self.mic=self.source=self.sink=self._out=None
        for w in (self.raw,self.wet):
            if w:
                try:w.close()
                except OSError:pass
        if publish and self.frames>0:
            self.written.emit(*self.outputs)
        elif publish:self.failed.emit('未收到麦克风数据，请检查输入设备。')
        self.meter.emit(0.,0.)
