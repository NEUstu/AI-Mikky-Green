"""Batch polishing of already-generated 48 kHz mono TTS WAVs. Keep the original and write new files."""
import sys,os
from pathlib import Path
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H))
os.environ.update(OMP_NUM_THREADS='2',OPENBLAS_NUM_THREADS='2',MKL_NUM_THREADS='2')
import numpy as np
import soundfile as sf
from polish import denoise,SR
def clean_file(src,dst):
    src=Path(src).resolve(strict=True)
    info=sf.info(src)
    if src.suffix.lower()!='.wav' or info.samplerate!=SR or info.channels!=1 or info.frames<1200:
        raise ValueError('只支持配音室导出的 48 kHz 单声道 WAV。')
    dst.mkdir(exist_ok=True,parents=True)
    # Write to a new unique path. Process long clips in blocks with a context overlap.
    index=0
    while True:
        name=src.stem+'-轻降噪'+(f'-{index}' if index else '')+'.wav'
        out=dst/name
        try:
            stream=out.open('xb')
            break
        except FileExistsError:index+=1
    with stream,sf.SoundFile(src,'r') as inp,sf.SoundFile(stream,'w',SR,1,format='WAV',subtype='PCM_16') as writer:
        start=0
        blend=SR//4
        last=None
        while start<info.frames:
            inp.seek(start)
            x=inp.read(18*SR,dtype='float32')
            y=denoise(x)
            if last is not None:
                w=np.sin(np.linspace(0,np.pi/2,blend,dtype='float32'))**2
                y[:blend]=last*(1-w)+y[:blend]*w
            if start+len(x)>=info.frames:
                writer.write(y)
                break
            writer.write(y[:-blend])
            last=y[-blend:]
            start+=len(x)-blend
    if sf.info(out).frames!=info.frames:raise RuntimeError('长度校验失败，请检查磁盘空间。')
    return out
if __name__=='__main__':
    if not sys.argv[1:]:
        print('请将配音室导出的 WAV 文件拖到「给旧配音降噪.bat」图标上。可一次拖入多个文件。')
        raise SystemExit(0)
    count=0
    for p in sys.argv[1:]:
        try:print('已保存',clean_file(Path(p),H/'旧录音修复'))
        except Exception as e:count+=1; print('无法处理',Path(p).name,str(e))
    raise SystemExit(1 if count else 0)
