"""Pick a reading locally. Each new take changes the sampling, not the script."""
import json,re
from functools import lru_cache
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from languages import match_foreign,asr_multi,read_units,pronounce
from rhythm import han,metrics,gaps,levels
from voice import status
SR=48000
@lru_cache(maxsize=1)
def rec():
    from transcribe import recognizer
    status('正在载入本地回听模型…')
    return recognizer()
@lru_cache(maxsize=1)
def profile_data():
    return json.loads((Path(__file__).parent/'models/rhythm.json').read_text('utf8'))

@lru_cache(maxsize=1)
def _normalizer():
    from text.zh_normalization.text_normlization import TextNormalizer
    return TextNormalizer()

def _zh_units(t):
    from check_text import phonemes
    t=pronounce(t,'zh')
    if re.search(r'\d',t):
        try:t=''.join(_normalizer().normalize(t))
        except Exception:pass
    tokens=[]
    for run in re.findall(r'[一-鿿]+|[a-zA-Z]+|\d+',t):
        if run.isascii():tokens.extend('@'+c for c in run.lower())
        else:tokens.extend(phonemes(run))
    return tokens

def assess(x,text,speed,style,check=True,lang='zh'):
    clean=bool(han(text)) and not re.search(r'[a-zA-Z\d]',text)
    m=metrics(x,SR,text)
    db=profile_data()['questions' if re.search('[？?]',text) else 'chat']
    error=0;miss=0;heard=''
    if check and lang in ('en','ja'):
        wav=np.pad(resample_poly(x,1,3).astype('float32'),(1600,2400))
        heard,_=asr_multi(wav,lang)
        error,miss=match_foreign(text,heard,lang)
        n=len(read_units(text,lang))
        rate=n/max(.18,m['seconds']-m['head']-m['tail'])/speed
        too_fast=max(0.,rate/(4.2 if lang=='en' else 10.5)-1)
        cost=2*error+miss+.8*too_fast+max(0,m['longest']-.59)
        return dict(cost=round(cost,3),py=error,lost=miss,heard=heard,risk=bool(error or too_fast>.18),**m)
    if check and lang=='zh':
        wav=resample_poly(x,1,3).astype('float32')
        wav=np.pad(wav,(1600,2400))
        heard=rec().generate(input=wav,batch_size=1,disable_pbar=True)[0]['text']
        from check_text import distance
        a,b=_zh_units(text),_zh_units(heard)
        error,miss=distance(a,b),max(0,len(a)-len(b))
    n=len(han(text))
    pace=m['pace']/speed
    low,mid,high=db['pace']
    target=mid+style.get('pace_bias',0)
    rate_penalty=(abs(pace-target)*.2+max(pace-high,low-pace,0)*.85) if n>=6 and clean else 0
    flat=(max(0,db['span'][0]-m['span'])/150) if n>=9 and style.get('voice')!='calm' else 0
    pitch_penalty=abs(m['f0'][1]-style.get('pitch',db['pitch'][1]))/310
    rest=max(0,m['longest']-min(db['longest'][2],.48))+.4*max(0,m['head']-.25)
    penalty=error*3.0+miss*.55+min(3,rate_penalty)+flat+pitch_penalty+rest
    risk=error>0 or rate_penalty>.65 or m['longest']>.68 or flat>.36
    return dict(cost=round(penalty,3),py=error,lost=miss,heard=heard,risk=risk,**m)
def edges(x):
    # Trim only surplus leading/trailing silence and keep consonants and breaths around the VAD edges.
    am=levels(x,SR)
    live=np.where(am>max(.00025,.0035*max(abs(x).max(),.01)))[0]
    if not len(live):raise ValueError('没有有效的发音。')
    x=x[max(0,(live[0]-4)*480):min(len(x),(live[-1]+7)*480)].copy()
    fade=min(192,len(x)//4)
    if fade:
        x[:fade]*=np.linspace(0,1,fade)
        x[-fade:]*=np.linspace(1,0,fade)
    a,b,_=gaps(x,SR)
    # Limit level differences between fragments without flattening intonation.
    p=np.percentile(levels(x,SR),92)
    x*=np.clip(.18/max(float(p),.02),.77,1.4)
    return x,a*480,max(0,len(x)-b*480)
def join(items):
    y=[]
    pause=0
    tail=0
    for item in items:
        if isinstance(item,float):
            pause+=round(item*SR)
            continue
        x,head,newtail=edges(item)
        target=pause if pause or y else round(.075*SR)
        y.extend([np.zeros(max(0,target-tail-head),np.float32),x])
        pause=0
        tail=newtail
    y.append(np.zeros(max(0,(pause or round(.17*SR))-tail),np.float32))
    return np.concatenate(y)

def _plan(text,lang,smart):
    from languages import segments
    items=[]
    pause=0
    counts={'zh':0,'en':0,'ja':0}
    for p in segments(text,lang,smart):
        if isinstance(p,float):
            pause+=round(p*SR)
            continue
        items.append((p,counts[p.lang],pause))
        counts[p.lang]+=1
        pause=0
    return items,pause

def _take(engine,ref,unit,speed,seed,style,fast,index,total):
    from voice import text_audio
    seg,pos,_=unit
    use=seg.lang
    p=pronounce(seg.text,use)
    label={'en':'英语','ja':'日语','zh':'中文'}[use]
    addr=f'第 {index}/{total} 段 · {label}'
    preferred=style.get('question') if seg.text.rstrip(' ”」』"]').endswith(('？','?')) else None
    refs=[ref.with_name(preferred) if preferred else ref]+[ref.with_name(a) for a in style.get('alternates',[])]
    if preferred and ref!=refs[0]:refs.insert(1,ref)
    if use!='zh':
        first={'lively':'talk.wav','calm':'calm.wav'}.get(style.get('voice'),'refer.wav')
        refs=[ref.with_name(a) for a in dict.fromkeys((first,'refer.wav','warm.wav','bright.wav','talk.wav'))]
    picks=[]
    for j in range(1 if fast else (6 if use=='ja' else 5)):
        if j>=3 and any(m['py']==0 for m,_ in picks):break
        status(addr+(' · 正在合成…' if not j else ' · 正在调整读法，重新合成…'))
        r=refs[j%len(refs)]
        rate=speed*style['speed']
        if use!='zh':
            rate=speed*{'lively':1.02,'calm':.94}.get(style.get('voice'),1.)
        if j:
            last=min(picks,key=lambda a:a[0]['cost'])[0]
            if use=='zh' and last['pace']/speed>7.1:rate*=.94
            elif last['lost']:rate*=.97
        temp=max(.63,style['temperature']+[0,-.06,.035,0,-.08,-.05][j])
        if j>=3 and use!='ja':r=ref.with_name(('bright.wav','refer.wav')[j-3])
        if j>=4:rate*=.95
        y=text_audio(engine,r,p,rate,(seed+pos*37+[0,1177,2354,0,4439,7983][j])%(2**32-1),
                     temp,style['top_p'],[1.24,1.15,1.28,1.24,1.11,1.18][j],use)
        if fast:return y,False
        status(addr+' · 正在核对发音和节奏…')
        m=assess(y,p,speed,style,lang=use)
        picks.append((m,y))
        print('TAKE',index,j,r.stem,'diff',m['py'],'cost',m['cost'],flush=True)
        if not m['risk']:break
    best,y=min(picks,key=lambda v:v[0]['cost'])
    # Only fall back to a second phrase boundary after all fluent readings
    # failed the pronunciation check. Keep a single subtitle and time span.
    if use=='zh' and best['py']:
        cuts=[m.end() for m in re.finditer('[,，：:；;]',p) if
              min(len(han(p[:m.end()])),len(han(p[m.end():])))>=4]
        if cuts:
            k=min(cuts,key=lambda n:abs(n-len(p)/2))
            status(addr+' · 正在按分句重读并核对…')
            clips=[]
            for n,part in enumerate((p[:k],p[k:])):
                short=part.strip().rstrip(',，：:；;')
                if short[-1] not in '。！？.!?':short+='。'
                clips.append(text_audio(engine,ref,short,speed*style['speed']*.96,
                    (seed+pos*37+9001+n)%(2**32-1),.75,style['top_p'],1.14,'zh'))
            attempt=join([clips[0],.17,clips[1]])
            checked=assess(attempt,p,speed,style,lang=use)
            if checked['py']<best['py'] and checked['cost']<best['cost']:
                best,y=checked,attempt
    return y,bool(best['py'])

def speak(engine,ref,text,speed,seed,style,fast=False,lang='auto'):
    """Compatibility entry point for callers requesting an in-memory array."""
    units,tail=_plan(text,lang,not fast)
    result=[]
    flagged=[]
    for i,unit in enumerate(units,1):
        y,flag=_take(engine,ref,unit,speed,seed,style,fast,i,len(units))
        if unit[2]:result.append(unit[2]/SR)
        result.append(y)
        if flag:flagged.append(i)
    if tail:result.append(tail/SR)
    return join(result),flagged

def _time(sample):
    ms=round(1000*sample/SR)
    sec,ms=divmod(ms,1000)
    minutes,sec=divmod(sec,60)
    hours,minutes=divmod(minutes,60)
    return f'{hours:02d}:{minutes:02d}:{sec:02d},{ms:03d}'

def _silence(f,samples):
    while samples>0:
        n=min(samples,SR)
        f.write(b'\0\0'*n)
        samples-=n

def clean_lead(x):
    """Remove only a weak prefix separated from speech by a genuine silence.

    Detect before gain normalization. Retain the entire consonant onset,
    including quiet frication contiguous with the first vowel.
    """
    a=levels(x,SR)
    if len(a)<34:return x
    p=float(np.percentile(a,92))
    strong=np.flatnonzero(a>max(.006,p*.065))
    if not len(strong) or not 28<=strong[0]<=115:return x
    n=int(strong[0])
    hold=a[:n]<min(.00055,p*.004)
    changes=np.diff(np.r_[0,hold.astype(np.int8),0])
    for start,end in reversed(list(zip(np.flatnonzero(changes==1),np.flatnonzero(changes==-1)))):
        if end-start<11 or start<4 or n-end>25:continue
        if np.max(a[:start])>min(.009,p*.040):return x
        return x[max(0,end-8)*480:]
    return x

def _encode(y,quality,amount=1.,limit=.87):
    if not np.isfinite(y).all() or len(y)<480 or np.max(np.abs(y))<.003:
        raise RuntimeError('这段合成音频无效，请检查文字。')
    if quality!='original':y=clean_lead(y)
    y,head,tail=edges(y)
    if quality!='original':
        from polish import denoise
        y=denoise(y,amount=amount)
    # Bound levels without amplifying quiet syllables to full scale.
    y=y-y.mean()
    scale=.92/max(1.e-8,float(np.max(np.abs(y))))
    if quality!='original' and limit:
        # Check intersample peaks before the final 16-bit quantization.
        scale=min(scale,float(limit)/max(1.e-8,float(np.max(np.abs(resample_poly(y,4,1))))))
    if scale<1.:y*=scale
    fade=min(144,len(y)//3)
    ramp=np.linspace(0,1,fade)
    y[:fade]*=ramp
    y[-fade:]*=ramp[::-1]
    return np.rint(y*32767).astype('<i2').tobytes(),head,tail

def _restore(raw,ledger,total):
    # Only committed rows count. A forced stop can leave a partial PCM segment
    # and/or an incomplete line. Both get replaced on the next invocation.
    raw.seek(0,2)
    frames=raw.tell()//2
    used=offset=0
    rows=[]
    for line in ledger:
        try:
            if not line.endswith(b'\n') or len(rows)>=total:break
            start,end,stop,tail,flag=json.loads(line)
            if not (used<=start<end<=stop<=frames and 0<=tail<stop-used):break
        except (ValueError,TypeError):
            break
        rows.append((start,end,stop,tail,flag))
        offset+=len(line)
        used=stop
    raw.seek(2*used)
    raw.truncate()
    ledger.seek(offset)
    ledger.truncate()
    return rows

def _publish(tmp,final):
    # Both files are in the same folder. On Windows rename is exclusive.
    import os
    if os.name=='nt':
        os.rename(tmp,final)
    else:
        os.link(tmp,final)
        tmp.unlink()

def _finish(raw,rows,units,end,path):
    from tempfile import NamedTemporaryFile
    import soundfile as sf
    srt=path.with_suffix('.srt')
    wavtmp=subtmp=None
    try:
        with NamedTemporaryFile(dir=path.parent,prefix='.laplace-',suffix='.part',delete=False) as fout:
            wavtmp=Path(fout.name)
            raw.seek(0)
            fmt='WAV' if 2*end<2**32-128 else 'RF64'
            with sf.SoundFile(fout,mode='w',samplerate=SR,channels=1,subtype='PCM_16',format=fmt) as wave:
                while True:
                    pcm=raw.read(1024*1024)
                    if not pcm:break
                    wave.buffer_write(pcm,dtype='int16')
        if sf.info(wavtmp).frames!=end:raise RuntimeError('输出音频长度不完整，请确认磁盘空间。')
        with NamedTemporaryFile('w',dir=path.parent,prefix='.laplace-',suffix='.part',
                                encoding='utf8',newline='\n',delete=False) as fout:
            subtmp=Path(fout.name)
            for i,(row,unit) in enumerate(zip(rows,units),1):
                caption=re.sub(r'[\r\n\t]+',' ',unit[0].caption).strip()
                fout.write(f'{i}\n{_time(row[0])} --> {_time(row[1])}\n{caption}\n\n')
        _publish(subtmp,srt)
        try:_publish(wavtmp,path)
        except Exception:
            srt.unlink(missing_ok=True)
            raise
    finally:
        for file in (wavtmp,subtmp):
            if file is not None:file.unlink(missing_ok=True)

def _lock(lock):
    # OS file locks are released on process termination, including GUI cancel.
    import os
    if os.name=='nt':
        import msvcrt
        if lock.tell()==0:
            lock.write(b'0')
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)

def render(engine,ref,text,speed,seed,style,fast,lang,path,quality):
    """Write a WAV + SRT incrementally, resuming interrupted jobs with the same settings."""
    import hashlib
    from prepare import W
    path=Path(path).absolute()
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.suffix.lower()!='.wav' or path.exists() or path.with_suffix('.srt').exists():
        raise ValueError('请选择未使用的 WAV 和同名 SRT 文件名。')
    status('正在按语言和停顿整理文稿…')
    units,finish_pause=_plan(text,lang,not fast)
    total=len(units)
    amount=getattr(engine,'studio_denoise',1.)
    peak_limit=getattr(engine,'studio_peak',.87)
    signature=('v5-1',getattr(engine,'studio_profile','v4b'),amount,peak_limit,str(ref),units,finish_pause,speed,seed,style,fast,lang,quality)
    job=hashlib.sha256(json.dumps(signature,ensure_ascii=False,sort_keys=True).encode('utf8')).hexdigest()[:32]
    root=W/'resume'/job
    root.mkdir(parents=True,exist_ok=True)
    lock_path=root/'active'
    pcm_path=root/'speech.pcm'
    index_path=root/'progress.jsonl'
    with lock_path.open('a+b') as lock:
        try:_lock(lock)
        except OSError as exc:
            raise RuntimeError('相同文稿已在另一个窗口合成，稍后再试。') from exc
        with pcm_path.open('a+b') as raw, index_path.open('a+b') as ledger:
            ledger.seek(0)
            rows=_restore(raw,ledger,total)
            if rows:status(f'上次已完成 {len(rows)}/{total} 段，继续合成…')
            tail=rows[-1][3] if rows else 0
            for index in range(len(rows),total):
                unit=units[index]
                y,flag=_take(engine,ref,unit,speed,seed,style,fast,index+1,total)
                pcm,head,next_tail=_encode(y,quality,amount,peak_limit)
                pause=unit[2] or (round(.075*SR) if index==0 else 0)
                _silence(raw,pause-tail-head)
                offset=raw.tell()//2
                raw.write(pcm)
                raw.flush()
                stop=raw.tell()//2
                row=(offset+head,max(offset+head+1,stop-next_tail),stop,next_tail,flag)
                ledger.write((json.dumps(row)+'\n').encode('ascii'))
                ledger.flush()
                rows.append(row)
                tail=next_tail
            _silence(raw,(finish_pause or round(.17*SR))-tail)
            raw.flush()
            end=raw.tell()//2
            status(f'正在导出 {total} 段配音和同步字幕…')
            _finish(raw,rows,units,end,path)
        for p in (index_path,pcm_path):
            try:p.unlink()
            except OSError:pass
    try:
        lock_path.unlink(missing_ok=True)
        root.rmdir()
    except OSError:pass
    status(f'已生成 {end/SR:.2f} 秒配音和同步字幕。')
    return [i for i,row in enumerate(rows,1) if row[-1]]
