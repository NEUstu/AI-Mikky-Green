"""Prepare a GPT-SoVITS v4 project with the installed engine and private work files."""
import sys, os, subprocess, json
from functools import lru_cache
from pathlib import Path
H=Path(__file__).resolve().parent
W=Path(os.environ.get('MIKKY_DATA',H))/'work'
G=Path(sys.executable).resolve().parents[1]
S=G/'GPT_SoVITS'
P=S/'pretrained_models'
V=P/'gsv-v4-pretrained'/'s2Gv4.pth'
def setup():
    (W/'cache').mkdir(parents=True,exist_ok=True)
    os.environ.setdefault('MIKKY_DEVICE','auto')
    os.environ.update(OMP_NUM_THREADS='3',MKL_NUM_THREADS='3',OPENBLAS_NUM_THREADS='2',
                      NUMBA_CACHE_DIR=str(W/'cache'),MPLCONFIGDIR=str(W/'cache/mpl'),
                      PYTHONDONTWRITEBYTECODE='1',HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',
                      HF_HUB_DISABLE_TELEMETRY='1',TOKENIZERS_PARALLELISM='false',MODELSCOPE_OFFLINE='1',
                      GRADIO_ANALYTICS_ENABLED='False',DO_NOT_TRACK='1',WANDB_MODE='disabled',
                      PYTHONUTF8='1',PYTHONHASHSEED='1234',version='v4',hz='25hz',
                      PATH=os.pathsep.join(dict.fromkeys([str(G/'runtime'),*os.environ.get('PATH','').split(os.pathsep)])))
    os.chdir(G)
    # G2pW selects the optional CUDA provider solely by its presence. Some
    # Windows ORT builds list it even when the required CUDA DLLs are absent.
    # Keep this small pronunciation network on CPU in this worker process.
    if S.is_dir():
        import onnxruntime as ort
        ort.get_available_providers=lambda:['CPUExecutionProvider']

@lru_cache(maxsize=1)
def device():
    import torch
    choice=os.environ.get('MIKKY_DEVICE','auto')
    if choice=='cpu' or not torch.cuda.is_available():return 'cpu'
    if choice!='gpu' and torch.cuda.mem_get_info()[0]<3*1024**3:return 'cpu'
    return 'cuda'
def audio():
    import soundfile as sf, numpy as np, torch
    from scipy.signal import resample_poly
    from feature_extractor import cnhubert
    torch.set_num_threads(3)
    d=W/'4-cnhubert'
    d.mkdir(exist_ok=True)
    hub=cnhubert.CNHubert(str(P/'chinese-hubert-base')).eval().half().cuda()
    with torch.no_grad():
        for i,line in enumerate((W/'train.list').read_text('utf8').splitlines()):
            path=Path(line.split('|')[0])
            out=d/(path.name+'.pt')
            if out.exists():continue
            x,sr=sf.read(path,dtype='float32')
            assert sr==32000
            x=torch.from_numpy(resample_poly(x*1145.14,1,2)).view(1,-1).cuda().half()
            feat=hub.model(x)['last_hidden_state'].transpose(1,2).cpu()
            if not torch.isfinite(feat).all():
                feat=hub.float().model(x.float())['last_hidden_state'].transpose(1,2).half().cpu()
                hub.half()
            assert torch.isfinite(feat).all(),path
            torch.save(feat,out)
            if i%25==0: print('HuBERT',i,flush=True)
def linguistic():
    import torch
    torch.set_num_threads(3)
    from tools.portable_runtime import prepare_transformers_flash_attention
    prepare_transformers_flash_attention()
    import runpy
    os.environ.update(inp_text=str(W/'train.list'),inp_wav_dir=str(W/'5-wav32k'),exp_name='Laplace',
        i_part='0',all_parts='1',opt_dir=W.as_posix(),is_half='True',
        bert_pretrained_dir=str(P/'chinese-roberta-wwm-ext-large'),
        pretrained_s2G=str(V),s2config_path=str(S/'configs/s2.json'))
    stage=sys.argv[1]
    if stage=='text':
        import text.chinese2
    os.chdir(H)
    fname='1-get-text.py' if stage=='text' else '3-get-semantic.py'
    main=runpy.run_path(str(S/'prepare_datasets'/fname),run_name='prepare_stage')
    out='2-name2text' if stage=='text' else '6-name2semantic'
    ext='.txt' if stage=='text' else '.tsv'
    rows=(W/(out+'-0'+ext)).read_text('utf8').strip().splitlines()
    assert len(rows)==len((W/'train.list').read_text('utf8').splitlines()),len(rows)
    header='item_name\tsemantic_audio\n' if stage!='text' else ''
    (W/(out+ext)).write_text(header+'\n'.join(rows)+'\n',encoding='utf8')
    print(stage,len(rows))
if __name__=='__main__':
    setup()
    if len(sys.argv)==1:
        for stage in ['audio','semantic','text']:
            print('starting',stage,flush=True)
            subprocess.run([sys.executable,'-u',str(Path(__file__).resolve()),stage],check=True)
    elif sys.argv[1]=='audio':audio()
    else:linguistic()
