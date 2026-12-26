"""Phrase marks for Mandarin. Explicit pauses win; split long text only at safe boundaries."""
import re
from functools import lru_cache
PAUSES={'[短停]':.24,'[长停]':.60,'[break]':.24,'[long-break]':.60}
MARKERS=re.compile('('+'|'.join(map(re.escape,PAUSES))+')')
SPOKEN=re.compile('[一-鿿0-9a-zA-Z]')
END='。！？!?；;\n…'
COMMA='，,、：:'
def count(s):
    return len(SPOKEN.findall(s))
@lru_cache(maxsize=1)
def punctuation():
    from prepare import G
    import setuptools
    from funasr import AutoModel
    return AutoModel(model=str(G/'tools/asr/models/punc_ct-transformer_zh-cn-common-vocab272727-pytorch'),
                     device='cpu',disable_update=True,disable_pbar=True,disable_log=True,ncpu=2)
def restore(match):
    # Never let a text model add, delete or change a spoken character.
    src=match[0]
    try:
        out=punctuation().generate(input=src,disable_pbar=True)[0]['text'].replace(' ','')
        if re.sub('[，。？！、,.!?]','',out)==src:
            return out.rstrip('，。！？、,.!?')
    except Exception as e:
        print('Punctuation fallback',type(e).__name__,flush=True)
    return src
def safe_cuts(s):
    cuts={len(s):0}
    for m in re.finditer(r'[。！？!?；;…\n，,、：:]+[”’」』）】"]*|(?<!\d)\.(?!\d)|[ \t]+',s):
        if m[0][0] in '.,:' and m.start()>0 and m.end()<len(s) and s[m.start()-1].isdigit() and s[m.end()].isdigit():continue
        if m.start()>0 and m.end()<len(s) and s[m.start()-1].isascii() and s[m.start()-1].isalpha() and s[m.end()].isascii() and s[m.end()].isalpha() and m[0]=='.':continue
        cuts[m.end()]=0 if m[0][0] in END+'.' else 1
    if count(s)>27:
        import jieba_fast
        for m in re.finditer('[一-鿿]+',s):
            pos=m.start()
            for w in jieba_fast.cut(m[0],HMM=False):
                pos+=len(w)
                if pos>=len(s) or s[pos] in END+COMMA+'的了吗呢呀啊吧着过地得儿嘛、”’':continue
                cue=s.startswith(('但是','所以','结果','其实','然后','后来','要不','等到','要是','如果','因为','不过','可是','而且','接着','你们','你就','记得','我想','我就','我们','大家'),pos)
                if s[pos-1] in '了呢吧啊呀嘛':cue=True
                cuts.setdefault(pos,2 if cue else 3)
        # A run of digits or unusual names can have no dictionary boundary.
        # Prefer a real token break, but keep inference bounded even there.
        previous=0
        for stop in sorted(cuts):
            if stop-previous>42:
                for pos in range(previous+24,stop-6,24):
                    cuts.setdefault(pos,3)
            previous=stop
    return cuts
def chunks(text):
    """Optimize the whole phrase grouping so a small tail stays with its context."""
    s=text.strip()
    if not count(s):return []
    cuts=safe_cuts(s)
    best={0:(0.,None)}
    recent=[0]
    for end in sorted(cuts):
        if not end:continue
        options=[]
        while len(recent)>1 and end-recent[0]>45:
            recent.pop(0)
        for start in recent:
            cost=best[start][0]
            part=s[start:end].strip()
            n=count(part)
            if not n:continue
            k=cuts[end] if end<len(s) else 0
            stray=len(re.findall('[。！？!?；;…\n]+(?=.*[一-鿿a-zA-Z0-9])',part))
            loss=cost+1.2+(.002*(n-18)**2)+max(0,n-27)**2*1.35+max(0,7-n)**2*.42
            loss+=[0,2.0,4.7,7.5][k]+stray*4.2
            if n<5:loss+=6
            options.append((loss,start,part,k))
        if options:
            best[end]=min(options,key=lambda p:p[0])
            recent.append(end)
    if len(s) not in best:return [(s,0)]
    parts=[]
    here=len(s)
    while here:
        _,here,part,k=best[here]
        parts.append((part,k))
    return list(reversed(parts))
def plan(text,smart=True):
    pieces=MARKERS.split(text)
    result=[]
    for p in pieces:
        if p in PAUSES:
            result.append(PAUSES[p])
            continue
        p=p.replace('\r','').strip()
        if smart:p=re.sub('[一-鿿]{28,200}',restore,p)
        group=chunks(p)
        for i,(t,k) in enumerate(group):
            t=t.replace('\n','。')
            if k>=2:t+='，'
            result.append(t)
            if i==len(group)-1:continue
            if k:gap=.165 if k==1 else .115
            elif t.endswith(('？','?')):gap=.235
            elif t.endswith('…'):gap=.42
            elif t.endswith(('！','!')):gap=.265
            else:gap=.315
            result.append(gap)
    if not any(isinstance(v,str) for v in result):raise ValueError('停顿符号前后需要配音正文。')
    return result
