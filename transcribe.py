"""Transcribe local WAVs with the bundled Chinese Paraformer, without network services."""
import os, sys, json, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
G = Path(sys.executable).resolve().parents[1]
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', MODELSCOPE_OFFLINE='1',
                  TOKENIZERS_PARALLELISM='false', OMP_NUM_THREADS='4',
                  PATH=str(G/'runtime')+os.pathsep+os.environ['PATH'])
import numpy as np
import torch
import soundfile as sf
from scipy.signal import resample_poly
torch.set_num_threads(4)
ASR = G / 'tools/asr/models/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-pytorch'
def recognizer():
    from funasr import AutoModel
    from prepare import device
    dev=device()
    return AutoModel(model=str(ASR), device=dev,
                     disable_update=True,disable_pbar=True, disable_log=True, ncpu=4)
def readwav(f,sr=16000):
    x,r=sf.read(f,dtype='float32',always_2d=True)
    x=x.mean(axis=1)
    return resample_poly(x,sr,r).astype('float32') if r!=sr else x
def transcribe(src):
    src=Path(src)
    wavs=sorted(src.glob('*.wav'),key=lambda p:p.stat().st_size)
    cache=HERE/'work'/'asr.jsonl'
    cache.parent.mkdir(exist_ok=True)
    seen={json.loads(s)['name'] for s in cache.read_text('utf-8').splitlines()} if cache.exists() else set()
    wavs=[p for p in wavs if p.name not in seen]
    if not wavs:return
    print('transcribing',len(wavs),flush=True)
    asr=recognizer()
    t=time.time()
    with cache.open('a',encoding='utf8') as out:
        for start in range(0,len(wavs),12):
            files=wavs[start:start+12]
            xs=[readwav(f) for f in files]
            results=asr.generate(input=xs,batch_size=len(files),disable_pbar=True)
            assert len(results)==len(files),len(results)
            for f,x,y in zip(files,xs,results):
                item=dict(name=f.name,text=y['text'],seconds=round(x.size/16000,4))
                out.write(json.dumps(item,ensure_ascii=False)+'\n')
            out.flush()
            print('ASR',start+len(files),round(time.time()-t,1),flush=True)
if __name__=='__main__':
    src=Path(sys.argv[1]).resolve()
    os.chdir(HERE)
    transcribe(src)
