"""Code switching, bounded text planning, and local multilingual recognition."""
from pathlib import Path
from functools import lru_cache
from typing import NamedTuple
import re, unicodedata
from phrases import PAUSES, plan

LATIN=re.compile('[A-Za-z]')
HAN=re.compile('[一-鿿]')
KANA=re.compile('[ぁ-ゖァ-ヺｦ-ﾟー]')
WORDS=re.compile(r"[a-zA-Z]+(?:['’\-][a-zA-Z]+)*|\d+(?:\.\d+)?")
START=re.compile(r'[一-鿿ぁ-ゖァ-ヺｦ-ﾟa-zA-Z0-9０-９]')
TAGS=re.compile(r'\[(?:中|中文|英|英文|英语|日|日文|日语|zh|en|ja|auto|自动|短停|长停|break|long-break)\]',re.I)
LABELS={'中文':'zh','中':'zh','日':'ja','日文':'ja','日语':'ja',
        '英文':'en','英语':'en','英':'en','自动':'auto'}
# Match an English phrase, including apostrophes, hyphenated words and acronyms.
_ISLAND=re.compile(r"[A-Za-z][A-Za-z0-9]*(?:[.’'\-][A-Za-z0-9]+)*(?:[ \t]+(?:[A-Za-z][A-Za-z0-9]*(?:[.’'\-][A-Za-z0-9]+)*|\d+(?:\.\d+)?))*")
# Script changes provide strong evidence only in one direction. A kanji-only
# span can be ordinary Japanese. Split off Mandarin with explicit cues.
_ZH_END=re.compile(r'(?:你们好|大家好|早上好|你好|晚上好|下午好|明天|今天|晚安|早安|欢迎|再见|谢谢|我想说|中文|日语|叫做|叫|比如说|朋友们|朋友|接下来|我说|他说|她说|你说|这句|你看|一起说|写作|是|读作|念作|再说一遍|么|吗|啊|吧|呀|了|呢|的|你|我|说|听|这|个|们|请|爱|后|边|里|给|讲|译|为|见|谢|别|词|语|觉|学过)(?=[一-鿿]{0,6}$)')
_ZH_START=re.compile(r'(?:大家|中文|你好|谢谢|我|你|今天|明天|这|那|然后|朋友|请|再见|说|是|很|接下来|再|吗|呀|吧|对|和|真|他|她|也|就|没|在|好听|下次|意味着|现在|接着)')
_STRONG_ZH=re.compile(r'你|我|们|请|这|说|谢谢|大家好|早上好|晚上好|下午好|明天|今天|晚安|早安|欢迎|叫|念作|听|好呀|后|还|语|吗|个|没|给|讲|译|为|见|谢|别|词|觉|吧|呢|爱')
_PUNCT=re.compile(r'[。!?;、\n]+[”’」』）】"’]*|[,:](?!\d)|\.(?=\s|$|[一-鿿ぁ-ヺ])')
class Segment(NamedTuple):
    text: str
    lang: str
    caption: str

def detect(text,requested='auto'):
    if requested=='ja' and (KANA.search(text) or HAN.search(text)):return 'ja'
    if KANA.search(text):return 'ja'
    if HAN.search(text):return 'zh'
    if LATIN.search(text):return 'en'
    return 'zh' if requested=='auto' else requested

def normalize(t):
    return unicodedata.normalize('NFKC',t).translate(str.maketrans({'’':"'",'‘':"'",'“':'"','”':'"','—':'，'}))

def _windows(t):
    """Bound all segmenter and punctuation model calls, even without spaces."""
    start=0
    while len(t)-start>320:
        w=t[start:start+300]
        at=0
        for pat in (r'[。！？!?；;\n]+[”’」』"]*|\.\s+',r'[、，,：:](?!\d)|\s+',r'[ぁ-ゖ](?=[一-鿿])|(?<=[一-鿿])(?=[A-Za-z])'):
            marks=[m.end() for m in re.finditer(pat,w) if m.end()>120]
            if marks:
                at=marks[-1]
                break
        if not at:
            # Try a dictionary edge for unpunctuated, all-Han paragraphs.
            if HAN.fullmatch(w[-1]) and not KANA.search(w):
                import jieba_fast
                pos=0
                for word in jieba_fast.cut(w,HMM=False):
                    pos+=len(word)
                    if pos>280:break
                    if pos>=205:at=pos
            if not at:at=280
        yield t[start:start+at]
        start+=at
    if t[start:]:yield t[start:]

def _split_kanji(t,requested):
    if requested=='ja' or not (KANA.search(t) and HAN.search(t)):
        return [t]
    cuts=set()
    for m in re.finditer('[一-鿿]+',t):
        word=m[0]
        if not _STRONG_ZH.search(word):
            continue
        left=KANA.search(t[:m.start()]) is not None
        right=KANA.search(t[m.end():]) is not None
        if left and _ZH_START.match(word):
            cuts.add(m.start())
        if right:
            matches=list(_ZH_END.finditer(word))
            if matches:
                cuts.add(m.start()+matches[-1].end())
    # A space at a language boundary is useful even without punctuation.
    for m in re.finditer(r'(?<=[一-鿿])\s+(?=[ぁ-ヺ])|(?<=[ぁ-ヺ])\s+(?=[一-鿿])',t):
        if requested=='zh' or _STRONG_ZH.search(t):
            cuts.add(m.end())
    corners=sorted({0,len(t)}|cuts)
    return [t[a:b] for a,b in zip(corners,corners[1:])]

def _lexical(t,requested):
    marks={0,len(t)}
    if LATIN.search(t) and (HAN.search(t) or KANA.search(t)):
        for match in _ISLAND.finditer(t):
            word=match[0]
            if (word.lower()=='ai' or len(word)==1) and not KANA.search(t):
                continue
            marks.update((match.start(),match.end()))
    points=sorted(marks)
    return [u for a,b in zip(points,points[1:]) for u in _split_kanji(t[a:b],requested)]

def _tag_window(t,lang):
    if not START.search(t):return []
    if not KANA.search(t) and not LATIN.search(t) and lang!='ja':
        return [(t,detect(t,lang))]
    # Carry punctuation with the preceding language and preserve every lexical unit.
    fragments=[]
    last=0
    boundaries=[m.end() for m in _PUNCT.finditer(t)]+[len(t)]
    for stop in boundaries:
        for a in _lexical(t[last:stop],lang):
            if not START.search(a):
                if fragments:fragments[-1]+=a
                continue
            fragments.append(a)
        last=stop
    result=[]
    for i,s in enumerate(fragments):
        s=s.strip()
        use=detect(s,lang)
        if lang=='auto' and use=='zh' and not LATIN.search(s) and not _STRONG_ZH.search(s):
            # An isolated Japanese kanji noun before the next clause is common.
            before=i>0 and KANA.search(fragments[i-1]) and fragments[i-1].strip().endswith(('、',',',':'))
            after=i+1<len(fragments) and KANA.search(fragments[i+1]) and s.endswith(('、',',',':'))
            if (before or after) and len(HAN.findall(s))<=5 and not _ZH_START.match(s):
                use='ja'
        if result and use==result[-1][1]:
            sep=' ' if use=='en' else ''
            result[-1]=(result[-1][0]+sep+s,use)
        else:result.append((s,use))
    return result

def taglang(t,lang='auto'):
    # Used by recording conversion as well as TTS. Explicit labels never become speech.
    result=[]
    for raw,mode in _blocks(t,lang):
        if mode is not None:
            result.extend(_tag_window(normalize(raw).strip(),mode))
    return result

def _blocks(text,lang):
    start=0
    for m in TAGS.finditer(text):
        for section in _windows(text[start:m.start()]):
            yield section,lang
        marker=m[0].lower()
        if marker in PAUSES:
            yield PAUSES[marker],None
        else:
            token=marker[1:-1]
            lang=LABELS.get(token,token)
        start=m.end()
    for section in _windows(text[start:]):
        yield section,lang

def group_foreign(t,lang):
    en=lang=='en'
    if en:
        t=t.translate(str.maketrans('。？！、','.?!,')).replace('…',',')
    else:
        t=t.replace(',','、')
    # Preserve a short greeting and the words it leads into.
    parts=re.split(r'(?<=[!?。;])\s*|(?<=\.)\s+',t)
    def size(s):return len(WORDS.findall(s)) if en else len(s)
    limit=15 if en else 29
    minlen=4 if en else 11
    chunks=[]
    for p in parts:
        if not START.search(p):continue
        p=p.strip()
        while size(p)>limit:
            if en:
                keys=list(WORDS.finditer(p))
                end=keys[limit].start()
                begin=keys[5].start()
                cuts=[a.end() for a in re.finditer(r'[,;:]\s+|\s+(?=and |but |so |because |when |while |if )',p[:end+1],re.I) if a.start()>=begin]
                at=cuts[-1] if cuts else keys[min(limit,len(keys)-minlen)].start()
            else:
                cuts=[a.end() for a in re.finditer('[、。！？!?]|けれども|ですから|のとき|ので|から|には|けど|たら|そして',p[:limit]) if a.end()>10]
                if not cuts:
                    try:
                        import pyopenjtalk
                        seq=pyopenjtalk.run_frontend(p)
                        marks=[];pos=0
                        for w in seq:
                            pos+=len(w['string'])
                            if 11<=pos<=limit-2 and w['pos']=='助詞':marks.append(pos)
                        cuts=marks
                    except Exception:pass
                at=cuts[-1] if cuts else min(limit-2,len(p)-minlen)
            chunks.append(p[:at].strip())
            p=p[at:].strip()
        if chunks and (size(chunks[-1])<minlen or size(p)<minlen) and size(p)+size(chunks[-1])<=(limit if en else 24):
            chunks[-1]+= (' ' if en else '')+p
        else:chunks.append(p)
    return [p for p in chunks if START.search(p)]

def _units(part,use,smart):
    if use=='zh':
        part=part.replace(',','，').replace('?','？').replace('!','！')
        yield from plan(part,smart=smart)
    else:
        for idx,s in enumerate(group_foreign(part,use)):
            if idx:yield .24
            yield s

def _boundary(previous,use):
    # Cross-language airflow. Keep more separation at sentence endings.
    text=previous.text.rstrip(' ”’」』"）]')
    if text.endswith(('。','?','!','.','！','？',';','；')):return .245 if use!=previous.lang else .305
    if text.endswith(('，',',','、','：',':')):return .18
    return .135 if use!=previous.lang else .15

def _align_caption(raw,parts):
    """Preserve source punctuation, abbreviations and width independently from spoken aliases."""
    # Keep source characters in order. NFKC may expand a single glyph.
    pos=[]
    for i,ch in enumerate(raw):
        for c in START.findall(normalize(ch)):
            pos.append(i)
    count=0
    cursor=0
    for x in parts:
        if isinstance(x,float):
            yield x
            continue
        chunk,use=x
        n=len(START.findall(chunk))
        if not n:continue
        count+=n
        end=pos[count] if count<len(pos) else len(raw)
        while end>cursor and raw[end-1] in '「『“‘（(《【[':end-=1
        caption=raw[cursor:end].strip()
        cursor=end
        yield Segment(chunk,use,caption or chunk)

def segments(text,lang='auto',smart=True):
    """Yield speech and exact pauses. Source is streamed in bounded windows."""
    prev=None
    paused=False
    for raw,use in _blocks(text,lang):
        if use is None:
            yield raw
            paused=True
            continue
        window=normalize(raw).strip()
        if not START.search(window):continue
        parts=[]
        for part,code in _tag_window(window,use):
            for u in _units(part,code,smart):
                parts.append(u if isinstance(u,float) else (u,code))
        for item in _align_caption(raw,parts):
            if isinstance(item,float):
                yield item
                paused=True
                continue
            if prev is not None and not paused:
                yield _boundary(prev,item.lang)
            yield item
            prev=item
            paused=False
    if prev is None:raise ValueError('请输入中文、English 或日本語。')

def timeline(text,lang,smart=True):
    return [(s.text,s.lang) if isinstance(s,Segment) else s for s in segments(text,lang,smart)]

def phone_lang(use):
    return {'ja':'all_ja','zh':'zh','en':'en'}[use]
@lru_cache(maxsize=1)
def whisper_model():
    from voice import status
    from prepare import device
    import whisper
    status('正在载入本机多语种识别模型…')
    return whisper.load_model(str(Path(__file__).resolve().parent/'models/whisper-base.pt'),device=device())
def asr_multi(x,lang):
    import numpy as np
    m=whisper_model()
    r=m.transcribe(np.ascontiguousarray(x,dtype='float32'),language=None if lang=='auto' else lang,
             temperature=0.,task='transcribe',condition_on_previous_text=False,verbose=None,fp16=m.device.type=='cuda',
             sample_len=min(224,28+round(12*len(x)/16000)),no_speech_threshold=.85)
    return r['text'].strip(),r['language']
def pronounce(t,lang):
    # In a Mandarin sentence the inherited front-end often merges the two letter names into one vowel.
    if lang=='zh' and HAN.search(t):
        return re.sub(r'(?<![a-zA-Z]) *[Aa][Ii] *(?![a-zA-Z])','诶哎',t)
    if lang=='en':
        t=re.sub(r'\b(Mr|Dr|Ms|Mrs|St|Prof)\.',r'\1',t)
        t=re.sub(r'\b(AI|TTS|GPT|USB|CPU|GPU|PC|VR|API|USA|UK)\b',lambda m:' '.join(m[0]),t)
    return t
@lru_cache(maxsize=512)
def read_units(t,lang):
    if lang=='ja':
        import pyopenjtalk
        q=pyopenjtalk.g2p(normalize(t),kana=True)
        return tuple(re.sub('[^ァ-ヺーぁ-ゖA-Za-z0-9]','',q))
    from whisper.normalizers import EnglishTextNormalizer
    return tuple(EnglishTextNormalizer()(normalize(t)).lower().split())
def match_foreign(txt,heard,lang):
    from check_text import distance
    a,b=read_units(txt,lang),read_units(heard,lang)
    return distance(a,b),max(0,len(a)-len(b))
