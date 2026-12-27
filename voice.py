"""Local multilingual synthesis and offline HuBERT voice conversion."""
import argparse
import gc
import json
import os
import re
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from prepare import setup, G, H, P, W, V, device
from languages import START,detect,phone_lang,asr_multi

def status(msg):
    print("STATUS "+msg,flush=True)

def inputs(argv=None):
    parser=argparse.ArgumentParser()
    src=parser.add_mutually_exclusive_group(required=True)
    src.add_argument('--text')
    src.add_argument('--text-file',type=Path)
    src.add_argument('--media',type=Path)
    parser.add_argument('--mode',choices=['record','film','song','mv','talk','cover','songcover','songmv','split'],default='record')
    parser.add_argument('--skin',default='cafe')
    parser.add_argument('--use-3d',action='store_true')
    parser.add_argument('--vocal-db',type=float,default=0.)
    parser.add_argument('--backing-db',type=float,default=0.)
    parser.add_argument('--keep-stems',action='store_true')
    parser.add_argument('--title',default='')
    parser.add_argument('--stems',action=argparse.BooleanOptionalAction,default=None)
    src.add_argument('--audio',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--speed',type=float,default=1.0)
    parser.add_argument('--seed',type=int,default=2026)
    parser.add_argument('--fast',action='store_true')
    parser.add_argument('--lang',choices=['auto','zh','en','ja'],default='auto')
    parser.add_argument('--quality',choices=['clear','original','draft'],default='clear')
    parser.add_argument('--style',choices=['chat','lively','calm','steady'],default='chat')
    parser.add_argument('--transcript',default='')
    args=parser.parse_args(argv)
    args.out=args.out.resolve()
    if args.text_file:
        args.text=args.text_file.read_text('utf-8-sig')
    if args.media:
        if not (-24<=args.vocal_db<=12 and -36<=args.backing_db<=12):
            raise ValueError('混音电平超出范围。')
        args.media=args.media.resolve(strict=True)
        if not args.media.is_file():raise ValueError('请选择音频或视频文件。')
        if args.stems is None:args.stems=args.mode in ('song','film','songmv','songcover')
        ext='.mp4' if args.mode not in ('record','song','split') else '.wav'
        if args.out.exists() or args.out.suffix.lower()!=ext:raise ValueError('请选择新的 '+ext+' 文件名。')
        args.out.parent.mkdir(exist_ok=True,parents=True)
        return args
    if args.out.exists() or args.out.suffix.lower()!='.wav':
        raise ValueError('请选用新的 WAV 文件名，已有文件不会被覆盖。')
    if args.audio:
        args.audio=args.audio.resolve(strict=True)
        if args.audio.suffix.lower()!='.wav':raise ValueError('请导入 WAV 录音。')
        args.transcript=args.transcript.strip()
        if len(args.transcript)>200:
            args.media=args.audio
            args.mode='record'
            args.stems=False
    else:
        args.text=args.text.strip()
        if not args.text or not START.search(args.text):
            raise ValueError('请输入中文、英文或日文。')
        if not .7<=args.speed<=1.4:raise ValueError('语速范围为 0.70 到 1.40。')
    return args

def load_engine(ckpt,pth):
    setup()
    import torch
    dev=device()
    if dev=='cpu':
        status('使用 CPU 推理，生成速度取决于处理器和可用内存。')
    elif torch.cuda.mem_get_info()[0]<3*1024**3:
        status('当前可用显存低于 3 GB，多项任务同时运行会很慢。')
    for f in (ckpt,pth,V):
        if not f.is_file():raise FileNotFoundError('缺少模型文件 '+str(f))
    from TTS_infer_pack.TTS import TTS,TTS_Config
    torch.set_num_threads(3)
    settings=dict(device=dev,is_half=(dev=='cuda'),version='v4',
        t2s_weights_path=str(ckpt),vits_weights_path=str(pth),
        bert_base_path=str(P/'chinese-roberta-wwm-ext-large'),cnhuhbert_base_path=str(P/'chinese-hubert-base'))
    cfg=TTS_Config({'custom':settings})
    # The engine saves its configuration while loading models. Keep MamboTTS unchanged.
    cfg.configs_path=str(W/'inference.yaml')
    cfg.save_configs=lambda *args,**kwargs:None
    status('正在加载奶绿音色和语音模型…')
    result=TTS(cfg)
    # Keep headroom before the engine's float -> PCM16 cast (+1 * 32768 wraps).
    decode=result.using_vocoder_synthesis
    def safe_decode(*args,**kwargs):
        y=decode(*args,**kwargs).float()
        return y/torch.clamp(y.abs().amax()/.98,min=1.)
    result.using_vocoder_synthesis=safe_decode
    assert result.configs.version=='v4'
    result._semantic={'zh':(result.t2s_model,result.configs.max_sec,result.configs.mute_emb_sim_matrix,str(ckpt))}
    result._active='zh'
    result._quality='original'
    return result

def choose_voice(engine,lang):
    """Switch only the semantic model. Keep the speaker and reference cache intact."""
    key='zh' if lang=='zh' else 'multi'
    if engine._active==key:return
    if key not in engine._semantic:
        status('正在载入多语种发音模型…')
        path=str(P/'s1v3.ckpt')
        engine.init_t2s_weights(path)
        engine._semantic[key]=(engine.t2s_model,engine.configs.max_sec,engine.configs.mute_emb_sim_matrix,path)
    data=engine._semantic[key]
    engine.t2s_model,engine.configs.max_sec,engine.configs.mute_emb_sim_matrix,engine.configs.t2s_weights_path=data
    engine._active=key

def tone_quality(engine,quality):
    engine.studio_profile={'clear':'v4-40-080-126','draft':'v4-12-080-126','original':'dry'}[quality]
    engine.studio_peak=.87
    engine.studio_denoise=1.26
    if engine._quality==quality:return
    clean=quality!='original'
    if (engine._quality!='original')!=clean:
        engine.init_vocoder('v5dev' if clean else 'v4')
    engine.vits_model.cfm.noise_temperature=.8 if clean else None
    engine._quality=quality

def reference(path):
    if not path.is_file():raise FileNotFoundError('缺少参考录音 '+str(path))
    return path.with_suffix('.txt').read_text('utf8').strip()

def text_audio(engine,ref,text,speed=1.,seed=2026,temperature=.8,top_p=.8,penalty=1.24,lang='zh'):
    import numpy as np
    choose_voice(engine,lang)
    params=dict(text=text,text_lang=phone_lang(lang),ref_audio_path=str(ref),prompt_text=reference(ref),
        prompt_lang='all_zh',top_k=15,top_p=top_p,temperature=temperature,seed=seed,fragment_interval=0.,
        speed_factor=speed,parallel_infer=False,batch_size=1,split_bucket=False,
        text_split_method='cut0',sample_steps={'clear':40,'draft':12,'original':20}[engine._quality],return_fragment=False,
        use_cuda_graph=False,use_flash_attention=False,repetition_penalty=penalty)
    parts=[]
    for sr,wav in list(engine.run(params)):
        if sr!=48000 or not np.any(wav):raise RuntimeError('语音合成失败，请检查文字和模型。')
        parts.append(wav.astype(np.float32)/32768.)
    return np.concatenate(parts)

def analyze(path,transcript='',lang='auto'):
    import numpy as np
    import soundfile as sf
    import torch
    from transcribe import readwav,recognizer
    meta=sf.info(path)
    if not 1<=meta.duration<=30:raise ValueError('录音长度须在 1 到 30 秒之间。')
    x=readwav(path)
    if not np.isfinite(x).all() or np.max(np.abs(x))<.004:raise ValueError('录音过轻或无有效信号。')
    x=x*.85/np.max(np.abs(x))
    if transcript:
        if not START.search(transcript):raise ValueError('请填写正确的录音原文，或留空自动识别。')
        return x,transcript,lang
    status('正在本机识别录音，提取发音…')
    if lang!='zh':
        txt,use=asr_multi(x,lang)
        if use in ('en','ja') and START.search(txt):
            return x,txt,use
        if lang!='auto' or use!='zh':
            raise ValueError('没有可靠识别出中英日录音，请指定语言或填写原文。')
    from readback import rec
    txt=rec().generate(input=x,disable_pbar=True)[0]['text'].strip()
    if not txt:raise ValueError('没有识别出语音，请用清晰的单人说话录音。')
    return x,txt,'zh'

def convert(engine,ref,x,txt,seed=2026,lang='auto'):
    import torch
    import numpy as np
    from TTS_infer_pack.TTS import set_seed
    status('正在保留原录音的节奏并转换音色…')
    set_seed(seed)
    with torch.no_grad():
        engine.set_ref_audio(str(ref))
        pre=engine.text_preprocessor.segment_and_extract_feature_for_text
        prompt=reference(ref)
        rphones,bert,norm=pre(prompt,'all_zh','v4')
        engine.prompt_cache.update(prompt_text=prompt,prompt_lang='all_zh',phones=rphones,bert_features=bert,norm_text=norm)
        from languages import taglang,pronounce
        phones=[]
        for t,use in taglang(txt,lang):
            t=pronounce(t,use)
            if t[-1] not in '。.!?！？、，,':t+=('.' if use=='en' else '。')
            ids,_,_=pre(t,phone_lang(use),'v4')
            phones.extend(ids)
        if not phones:raise ValueError('录音中未识别出可处理的文字。')
        phones=torch.tensor(phones,dtype=torch.long,device=engine.configs.device).unsqueeze(0)
        # Keep the original acoustic timeline. Do not generate a new sequence from the ASR text.
        wav=torch.from_numpy(x).to(device=engine.configs.device,dtype=engine.precision).unsqueeze(0)
        features=engine.cnhuhbert_model.model(wav)['last_hidden_state'].transpose(1,2)
        codes=engine.vits_model.extract_latent(features)
        y=engine.using_vocoder_synthesis(codes,phones,speed=1.,sample_steps={'clear':40,'draft':12,'original':16}[engine._quality])
        y=y.float().cpu().numpy()
        if abs(len(y)-len(x)*3)>4800:raise RuntimeError('转换时间轴异常。')
        return np.pad(y[:len(x)*3],(0,max(0,len(x)*3-len(y))))

def save(path,x):
    import soundfile as sf
    import numpy as np
    if not np.isfinite(x).all() or len(x)<3200 or np.max(np.abs(x))<.003:
        raise RuntimeError('无法生成有效的音频，请检查输入。')
    y=x.astype('float32').copy()
    y-=y.mean()
    y*=.92/np.max(np.abs(y))
    y[:160]*=np.linspace(0,1,160)
    y[-160:]*=np.linspace(1,0,160)
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open('xb') as f:
        sf.write(f,y,48000,format='WAV',subtype='PCM_16')
    status('已生成 %.2f 秒音频。'%(len(y)/48000))

class Session:
    def __init__(self):
        self.engine=None

    def ensure(self,args):
        bundle=ROOT/'models'
        spec=json.loads((bundle/'voice.json').read_text('utf8'))
        ckpt=bundle/spec['gpt']
        pth=bundle/spec['sovits']
        if self.engine is None:
            self.engine=load_engine(ckpt,pth)
        tone_quality(self.engine,args.quality)
        return self.engine

    def run(self,args):
        status('正在准备本地推理环境…')
        setup()
        if args.media:
            if self.engine is not None and (args.stems or args.mode in ('mv','talk','cover','split')):
                # Release cached TTS weights before loading the separate stem model.
                import torch
                from languages import whisper_model
                from readback import rec
                self.engine=None
                rec.cache_clear()
                whisper_model.cache_clear()
                gc.collect()
                torch.cuda.empty_cache()
            if args.mode in ('mv','talk','cover'):
                if args.mode=='mv':from mv import render
                elif args.mode=='cover':from cover_video import render
                else:from talkvideo import render
                if args.mode=='talk':
                    render(args.media,args.out,title=args.title,progress=status,skin=args.skin,model=args.use_3d)
                elif args.mode=='cover':
                    render(args.media,args.out,title=args.title,progress=status,skin=args.skin)
                else:
                    render(args.media,args.out,title=args.title,progress=status)
                return
            import media
            if args.mode=='split':
                media.split_audio(args)
                return
            if args.mode in ('songmv','songcover'):
                wav=args.out.with_suffix('.wav')
                sub=argparse.Namespace(**{**vars(args),'out':wav,'mode':'song'})
                media.process(self,sub)
                if args.mode=='songcover':
                    from cover_video import render
                    render(wav,args.out,title=args.title or args.media.stem,progress=status,source=args.media,skin=args.skin)
                else:
                    from mv import render
                    render(wav,args.out,title=args.title or args.media.stem,progress=status)
            else:media.process(self,args)
            return
        bundle=ROOT/'models'
        profile=json.loads((bundle/'voice.json').read_text('utf8'))['styles'][args.style]
        ref=bundle/('refer.wav' if args.audio else profile['reference'])
        if args.audio:x,transcript,lang=analyze(args.audio,args.transcript,args.lang)
        self.ensure(args)
        flagged=[]
        if args.audio:
            out=convert(self.engine,ref,x,transcript,args.seed,lang)
            if args.quality!='original':
                from polish import denoise
                out=denoise(out,amount=self.engine.studio_denoise)
            save(args.out,out)
        else:
            from readback import render
            from anchor import anchor
            target=bundle/profile['acoustic'] if profile.get('acoustic') else None
            with anchor(self.engine,target):
                flagged=render(self.engine,ref,args.text,args.speed,args.seed,profile,args.fast,args.lang,args.out,args.quality)
        if flagged:
            print('REVIEW '+','.join(map(str,flagged)),flush=True)

def report(e):
    traceback.print_exc()
    msg=str(e).splitlines()[0][:155] if str(e) else type(e).__name__
    if 'out of memory' in msg.lower():msg='显存不足，请关闭占用显卡的程序后重试。'
    print('ERROR '+msg,flush=True)

def main():
    server=sys.argv[1:]==['--serve']
    if not server:args=inputs()
    setup()
    session=Session()
    if not server:
        session.run(args)
        return
    for line in sys.stdin:
        try:
            session.run(inputs(json.loads(line)))
            print('DONE',flush=True)
        except (Exception,SystemExit) as e:
            report(e)
            session=Session()
        gc.collect()

if __name__=='__main__':
    sys.modules.setdefault('voice',sys.modules[__name__])
    try:main()
    except Exception as e:
        report(e)
        sys.exit(1)
