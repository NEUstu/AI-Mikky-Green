"""Local approximate Mandarin ASR comparison. Tone-free pinyin tolerates ordinary ASR homophones."""
import re
from functools import lru_cache
from rhythm import han
@lru_cache(maxsize=2000)
def phonemes(s):
    from pypinyin import lazy_pinyin
    return tuple(lazy_pinyin(han(s).replace('嗯','恩').replace('噢','哦')))
def distance(a,b):
    last=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        row=[i]
        for j,y in enumerate(b,1):
            row.append(min(last[j]+1,row[-1]+1,last[j-1]+int(x!=y)))
        last=row
    return last[-1]
def compare(txt,asr):
    a,b=han(txt),han(asr)
    return dict(chars=len(a),diff=distance(a,b),py=distance(phonemes(a),phonemes(b)),lost=max(0,len(a)-len(b)))
