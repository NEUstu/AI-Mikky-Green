"""Local source separation, timeline-preserving voice transfer and video remux.

Only inputs selected by the user are decoded. All intermediate files stay in an
isolated temporary directory. No song, video, or online source is fetched.
"""
from __future__ import annotations

import gc
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly
from scipy.ndimage import gaussian_filter1d

from prepare import G, H
from voice import convert, status

SR = 48000
FF = G / 'runtime' / 'ffmpeg.exe'
UVR = G / 'tools' / 'uvr5'
BS = UVR / 'uvr5_weights' / 'model_bs_roformer_ep_317_sdr_12.9755.ckpt'


def _ff(*args):
    """Avoid shell interpolation even if a user file name contains shell characters."""
    proc = subprocess.run(
        [str(FF), '-hide_banner', '-v','error', '-nostdin', '-n', *map(str,args)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    if proc.returncode:
        detail = proc.stderr.decode('utf8','replace').strip().replace('\n',' ')
        raise RuntimeError('音视频处理失败，请检查是否有可读的音轨及足够磁盘空间。' + detail[:140])


def _decode(src, dst, film):
    options = ['-af','aresample=async=1:first_pts=0'] if film else []
    _ff('-protocol_whitelist','file','-i',src,'-map','0:a:0','-vn','-sn','-dn',
        *options, '-ac','2','-ar',SR,'-c:a','pcm_f32le','-rf64','auto',dst)
    if sf.info(dst).frames < SR//4:
        raise ValueError('音轨至少需 0.25 秒，请检查输入文件。')


def _mux(src, track, folder):
    """Prefer the original picture bits. Re-encode only for incompatible streams."""
    for i,codec in enumerate((['-c:v','copy'],['-c:v','mpeg4','-q:v','3','-pix_fmt','yuv420p','-r','30'])):
        dest = folder / f'video-{i}.mp4'
        try:
            _ff('-protocol_whitelist','file','-i',src,'-i',track,'-map','0:V:0','-map','1:a:0',
                *codec, '-c:a','aac','-b:a','256k','-movflags','+faststart',dest)
            return dest
        except RuntimeError:
            if i:raise
            status('原视频流无法直接封装到 MP4，正在转码画面…')


def _separator():
    """Load only the installed BS-RoFormer tensor dictionary, never a user model."""
    import torch
    if not BS.is_file():
        raise FileNotFoundError('缺少曼波整合包中的 BS-RoFormer 分离模型。请导入纯人声并关闭分离，或恢复原模型。')
    if str(UVR) not in sys.path:
        sys.path.insert(0,str(UVR))
    from tools.uvr5.bsroformer import Roformer_Loader
    loader = Roformer_Loader.__new__(Roformer_Loader)
    loader.model_type='bs_roformer'
    loader.config=loader.get_default_config()
    net=loader.get_model_from_config()
    net.load_state_dict(torch.load(BS, map_location='cpu',weights_only=True))
    from prepare import device
    return net.eval().to(device())


def _separate_window(net, part):
    import torch
    dev=next(net.parameters()).device
    x=resample_poly(part,147,160,axis=0)
    tensor=torch.from_numpy(np.ascontiguousarray(x.T)).unsqueeze(0).to(dev)
    with torch.inference_mode(), torch.autocast(dev.type,enabled=dev.type=='cuda'):
        y=net(tensor).float().cpu().numpy().reshape(2,-1).T
    if not np.isfinite(y).all():
        raise RuntimeError('人声分离出现数值异常，已停止以免写出失真音频。')
    return resample_poly(y,160,147,axis=0)[:len(part)]


def _fade(n):
    return np.sin(np.linspace(0,np.pi/2,n,dtype=np.float32))**2


def _wav(path, frames, channels=2, subtype='FLOAT'):
    fmt='RF64' if frames*channels*(4 if subtype=='FLOAT' else 2) >= 2**32-4096 else 'WAV'
    return sf.SoundFile(path,'w',samplerate=SR,channels=channels,format=fmt,subtype=subtype)


def _windows(file, size, step, margin):
    """Read fixed windows with context, including the two file boundaries."""
    pos=0
    while pos<file.frames:
        length=min(size,file.frames-pos)
        begin=max(0,pos-margin)
        file.seek(begin)
        buf=file.read(length+margin+pos-begin,dtype='float32',always_2d=True)
        before=begin+margin-pos
        after=size+2*margin-len(buf)-before
        chunk=np.pad(buf,((before,after),(0,0)),mode='constant')
        yield pos,length,chunk
        if pos+length==file.frames:break
        pos+=step


def _overlap(out,chunk,prev,blend,final):
    if prev is not None:
        n=len(prev)
        f=blend.reshape((-1,)+(1,)*(chunk.ndim-1))
        chunk[:n]=prev*(1-f)+chunk[:n]*f
    if final:
        out.write(chunk)
        return None
    out.write(chunk[:-len(blend)])
    return chunk[-len(blend):].copy()


def separate(src,dest):
    """8 s stereo windows at 44.1 kHz, 1 s margins and 1 s overlap at 48 kHz."""
    import torch
    status('正在载入本机 BS-RoFormer 人声分离模型…')
    net=_separator()
    size,step,margin=6*SR,5*SR,SR
    prev=None
    blend=_fade(size-step)
    try:
        with sf.SoundFile(src) as inp,_wav(dest,inp.frames) as out:
            n=inp.frames
            for pos,length,x in _windows(inp,size,step,margin):
                status(f'分离人声与背景 · {round(100*pos/n)}%')
                if np.max(abs(x))<1.e-6:
                    y=np.zeros((length,2),np.float32)
                else:
                    y=_separate_window(net,x)[margin:margin+length].copy()
                prev=_overlap(out,y,prev,blend,pos+length==n)
            if out.tell()!=n:raise RuntimeError('分离音轨长度异常。')
    finally:
        del net
        gc.collect()
        torch.cuda.empty_cache()


def _read_text(x,lang,alternate):
    from languages import asr_multi, START
    if alternate and START.search(alternate):
        return alternate,lang
    text,use=asr_multi(x,lang)
    if use not in ('zh','en','ja') or not START.search(text):
        # Sustained vowels can have no transcript. The waveform provides the content codes.
        return {'en':'Ah.','ja':'ああ。'}.get(lang,'啊。'),('zh' if lang=='auto' else lang)
    # Avoid recognizer hallucinations on instrument bleed or long held notes.
    text=text.strip()
    if len(text)>60 and len(set(text))<7:text=text[:18]
    return text[:240],use


def _local_text(t,begin,end,frames):
    if not t:return ''
    a=round(len(t)*max(0,begin)/frames)
    b=round(len(t)*min(frames,end)/frames)
    # Don't cut a Latin word in two.
    while 0<a<len(t) and t[a].isascii() and t[a-1].isalpha() and t[a-1].isascii():
        a-=1
    while b<len(t) and t[b].isalpha() and t[b].isascii():
        b+=1
    return t[a:b].strip()


def _level(x,sr):
    step=sr//100
    frames=np.pad(x,(0,(-len(x))%step)).reshape(-1,step)
    return np.sqrt(np.mean(frames*frames,axis=1)+1e-14)


def _dynamic_match(src,wet,floor):
    # Use broad, slow RMS curves so consonants are not individually gated.
    a=_level(src,SR)
    b=_level(wet,SR)
    a2=gaussian_filter1d(a*a,9.)
    b2=gaussian_filter1d(b*b,9.)
    global_gain=np.sqrt(np.mean(a2)/max(np.mean(b2),1e-10))
    if not np.isfinite(global_gain) or global_gain>150.:
        raise RuntimeError('合成的人声过弱，请尝试导入更清晰的单人录音。')
    adaptive=np.sqrt((a2+1e-12)/(b2+1e-10))
    gain=gaussian_filter1d(np.clip(adaptive,global_gain*.35,global_gain*2.8),3.)
    envelope=gaussian_filter1d(a,1.7)
    gain*=np.clip((envelope-floor*.08)/max(1e-8,floor*.92),0.,1.)
    return wet*np.interp(np.arange(len(src))/(SR//100)-.5,np.arange(len(gain)),gain).astype(np.float32)


def _scan_peak(path):
    best=0.
    with sf.SoundFile(path) as inp:
        for b in inp.blocks(16*SR,dtype='float32',always_2d=True):
            best=max(best,float(np.max(_level(b.mean(1),SR))))
    return best


def _convert_stem(session,args,source,dest):
    from polish import denoise
    from media_pitch import follow
    peak=_scan_peak(source)
    if peak<.00025:raise ValueError('没有检测到有效人声。纯人声文件请关闭分离后重试。')
    engine=session.ensure(args)
    # Keep windows on exact 40 ms code boundaries. 0.48 s of surrounding context
    # protects consonants. The brief shared transition crossfades two predictions.
    size,margin,overlap=SR*12,SR*12//25,SR*3//25
    step=size-overlap
    prev=None
    blend=_fade(overlap)
    last=0
    did_convert=False
    sing=args.mode=='song'
    ref=H/'models'/'refer.wav'
    with sf.SoundFile(source) as inp,_wav(dest,inp.frames,1) as out:
        n=inp.frames
        for k,(pos,length,chunk) in enumerate(_windows(inp,size,step,margin)):
            status(f'{"转换歌声" if sing else "转换人声"} · {round(pos*100/n)}% · {pos/SR:.1f} / {n/SR:.1f} 秒')
            active=chunk[margin:margin+length].mean(axis=1)
            if np.max(_level(active,SR))<max(peak*.004,.0002):
                wet=np.zeros(length,np.float32)
            else:
                expanded=min(size+2*margin, math.ceil((length+2*margin)/(SR*.04))*int(SR*.04))
                src=chunk[:expanded].mean(axis=1)
                x=resample_poly(src,1,3).astype(np.float32)
                x*=.85/max(.001,float(np.max(np.abs(x))))
                alternate=_local_text(args.transcript.strip(),pos-margin,pos+length+margin,n)
                txt,lang=_read_text(x,args.lang,alternate)
                y=convert(engine,ref,x,txt,args.seed+k,lang)
                if len(y)!=len(src) or not np.isfinite(y).all():
                    raise RuntimeError('转换音轨时长或电平异常。')
                if sing:
                    status(f'跟随输入人声的音高 · 第 {k+1} 段')
                    y=follow(src,y)
                if args.quality!='original':
                    y=denoise(y)
                y=_dynamic_match(src,y,max(peak*.007,.0002))
                wet=y[margin:margin+length].copy()
                did_convert=True
            prev=_overlap(out,wet,prev,blend,pos+length==n)
            last=out.tell()
        if not did_convert:raise ValueError('没有找到可转换的人声，请检查音轨。')
        if last!=n:raise RuntimeError('换声音轨与原片长度不符。')


def _mix(master,vocal,converted,dest,stems,mono,vocal_db=0.,backing_db=0.):
    from contextlib import ExitStack
    voice_gain=10.**(vocal_db/20.)
    backing_gain=10.**(backing_db/20.)
    def blocks():
        with ExitStack() as stack:
            r=stack.enter_context(sf.SoundFile(converted))
            if stems:
                m=stack.enter_context(sf.SoundFile(master))
                v=stack.enter_context(sf.SoundFile(vocal))
                if not m.frames==v.frames==r.frames:
                    raise RuntimeError('混音前的时长检查未通过。')
            for voice in r.blocks(SR*10,dtype='float32',always_2d=True):
                if stems:
                    background=m.read(len(voice),dtype='float32')-v.read(len(voice),dtype='float32')
                    yield background*backing_gain+voice*voice_gain
                elif mono:yield voice
                else:yield np.repeat(voice,2,axis=1)
    # Two disk passes keep RAM bounded and avoid changing dynamics between blocks.
    peak=max(float(np.max(np.abs(x))) for x in blocks())
    if not np.isfinite(peak) or peak<1.e-5:raise RuntimeError('录音电平异常。')
    gain=min(1.,.945/peak) if stems else min(.945/peak,min(4.,.925/peak)*voice_gain)
    frames=sf.info(master).frames
    with _wav(dest,frames,1 if mono and not stems else 2,'PCM_16') as out:
        for x in blocks():out.write(x*gain)
        if out.tell()!=frames:raise RuntimeError('导出前的时长检查未通过。')


def export_stems(master,isolated,new_voice,vocal_dst,backing_dst):
    """Keep the stems sample aligned and apply a single common scale for headroom."""
    if vocal_dst.exists() or backing_dst.exists():
        raise FileExistsError('同名分轨文件已存在，未覆盖。')
    n=sf.info(master).frames
    if n!=sf.info(isolated).frames or n!=sf.info(new_voice).frames:
        raise RuntimeError('分轨时长不一致。')
    def blocks():
        with sf.SoundFile(master) as dry,sf.SoundFile(isolated) as est,sf.SoundFile(new_voice) as vox:
            for b in dry.blocks(8*SR,dtype='float32',always_2d=True):
                acc=b-est.read(len(b),dtype='float32',always_2d=True)
                yield vox.read(len(b),dtype='float32',always_2d=True),acc
    peak=max(max(np.max(abs(v)),np.max(abs(a))) for v,a in blocks())
    if not np.isfinite(peak):raise RuntimeError('分离音轨出现无效采样。')
    gain=min(1.,.96/max(peak,.001))
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=str(vocal_dst.parent),prefix='.tracks-') as tmp:
        va,vb=Path(tmp)/'v.wav',Path(tmp)/'b.wav'
        with _wav(va,n,sf.info(new_voice).channels,'PCM_16') as f,_wav(vb,n,2,'PCM_16') as g:
            for v,a in blocks():
                f.write(v*gain)
                g.write(a*gain)
            if f.tell()!=g.tell() or g.tell()!=n:raise RuntimeError('导出分轨失败。')
        va.rename(vocal_dst)
        vb.rename(backing_dst)

def split_audio(args):
    target=Path(args.out)
    back=target.with_name(target.stem+'-伴奏.wav')
    if back.exists():raise FileExistsError('输出目录内已存在同名伴奏。')
    with TemporaryDirectory(prefix='mikky-split-') as tmp:
        master,stem=Path(tmp)/'master.wav',Path(tmp)/'stem.wav'
        status('正在解码音频…')
        _decode(args.media,master,False)
        separate(master,stem)
        status('正在导出立体声人声与伴奏…')
        export_stems(master,stem,stem,target,back)
        status('已分别保存人声与伴奏。')

def process(session,args):
    """Convert the first audio stream and publish a WAV or picture-preserving MP4."""
    src=Path(args.media).resolve(strict=True)
    dst=Path(args.out).resolve()
    film=args.mode=='film'
    if args.mode not in ('song','film','record'):raise ValueError('换声模式无效。')
    if not src.is_file() or dst.exists():raise ValueError('请选择本地输入文件和新的输出路径。')
    if dst.suffix.lower()!=('.mp4' if film else '.wav'):raise ValueError('视频输出需为 MP4，音频输出需为 WAV。')
    if not FF.is_file():raise FileNotFoundError('缺少音视频组件 ffmpeg.exe，请检查程序目录。')
    dst.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(prefix='laplace-media-') as workspace:
        folder=Path(workspace)
        master=folder/'input.wav'
        converted=folder/'new.wav'
        status('正在读取首条音轨…')
        _decode(src,master,film)
        vocal=master
        if args.stems:
            vocal=folder/'vocals.wav'
            separate(master,vocal)
        _convert_stem(session,args,vocal,converted)
        status('正在还原背景并对齐时长…' if args.stems else '正在校验换声时长…')
        output=folder/'mix.wav'
        _mix(master,vocal,converted,output,args.stems,args.mode=='record',
             getattr(args,'vocal_db',0.),getattr(args,'backing_db',0.))
        if args.stems and getattr(args,'keep_stems',False):
            export_stems(master,vocal,converted,dst.with_name(dst.stem+'-新声.wav'),
                         dst.with_name(dst.stem+'-伴奏.wav'))
        if film:
            status('正在封装视频画面及新音轨…')
            output=_mux(src,output,folder)
        with output.open('rb') as reader,dst.open('xb') as writer:
            shutil.copyfileobj(reader,writer,length=1024*1024)
        status(f'已输出 {sf.info(master).duration:.2f} 秒的{"视频" if film else "音频"}。')
