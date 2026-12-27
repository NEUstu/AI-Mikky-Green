"""CPU-only text, cache, SRT and segmented writing regressions. No network or GPU."""
from pathlib import Path
import tempfile,sys,json,re,time
H=Path(__file__).resolve().parent
sys.path.insert(0,str(H))
import prepare
prepare.setup()
import voice
from languages import segments,normalize,TAGS,START,Segment
import readback as rb
import numpy as np, soundfile as sf

def parse(t):
    hours,minutes,sec,ms=map(int,re.split('[:,]', t))
    return ((hours*60+minutes)*60+sec)*1000+ms

def run():
    items=[
       ('今日はお元気ですか？','auto',['ja']),('こんにちは','auto',['ja']),('我在等你。','auto',['zh']),
       ('Good morning! Would you like a cup of coffee?', 'auto',['en']),
       ('明天见，See you tomorrow! また明日ね。','auto',['zh','en','ja']),
       ('你好 Hello こんにちは','auto',['zh','en','ja']),('東京都渋谷区','ja',['ja']),
       ('我今天用的是 AI 语音，听起来还不错吧？','auto',['zh']),
       ('今天下雨了。[短停]Hello there![long-break]さようなら。','auto',['zh','en','ja']),
       ('今天我们说Hello world然后说おはようございます。','auto',['zh','en','zh','ja']),
       ('你好こんにちは大家好','auto',['zh','ja','zh']),
       ('谢谢、ありがとう、Thank you!','auto',['zh','ja','en']),
       ('[zh]好呀！[ja]東京大学[en]Good luck![auto]再见。','auto',['zh','ja','en','zh']),
       ('大家一起来看YouTube上的新视频。','auto',['zh','en','zh']),
       ('今日は天気がいいですね。See you tomorrow,朋友。','auto',['ja','en','zh']),
       ('小猫叫ミルク。今日は晴れです。','auto',['zh','ja']),
       ('晚上好，こんばんは！','auto',['zh','ja']),
       ('こんにちは、世界！','auto',['ja']),
       ('[ja]私は日本語を勉強しています。[zh]我会努力的。','auto',['ja','zh']),
       ('我是明前奶绿，hello everyone，大家好。','auto',['zh','en','zh']),
       ('不需要停顿[短停]下一句。'*25,'auto',None),
       ('请读这个数，3.14，和2026年12月25日。','auto',None)]
    for text,lang,want in items:
        seq=list(segments(text,lang,False))
        spoken=[x for x in seq if isinstance(x,Segment)]
        codes=[x.lang for x in spoken]
        if len(text)<100:print(text,[(s.caption,s.lang) for s in spoken])
        assert want is None or codes==want, codes
        assert START.findall(normalize(TAGS.sub('',text)))==START.findall(normalize(''.join(x.caption for x in spoken)))
    for text in ['When you arrive, call me. I have to catch the early train tomorrow. '*80,'雨の日には窓を開けてピアノの音を聞きます。'*100,'请把小猫放在这里然后我陪你一起走回家。'*100,
                 '这是今天的第四个测试'*200,'A'*4000,'我'*3200,'你好[长停]'*64,'这本书讲的是如何提高自己的听力和口语水平'*420,'多语言[ja]また明日。[en]Many thanks.[zh]谢谢！'*83]:
        seq=list(segments(text,'auto',False))
        original=START.findall(normalize(TAGS.sub('',text)))
        for attr in ['text','caption']:
            displayed=START.findall(normalize(''.join(getattr(p,attr) for p in seq if isinstance(p,Segment))))
            assert displayed==original,(len(original),len(displayed),text[:60])
        print('CONSERVE',len(text),len(seq),max(len(s.text) for s in seq if isinstance(s,Segment)))
    def fake(engine,ref,text,speed,seed,temp,top,penalty,lang):
        calls.append((text,lang))
        if len(calls)==4 and not restart:raise InterruptedError('sample interruption')
        return np.pad((.25*np.sin(2*np.pi*270*np.arange(3840)/48000)).astype('float32'),(960,960))
    calls=[]
    restart=False
    voice.text_audio=fake
    rb.status=lambda msg:None
    rng=np.random.default_rng(849)
    for amp,sep,prune in [(.04,.28,False),(.002,.07,False),(.002,.35,True)]:
        x=np.r_[rng.normal(0,amp,8000),np.zeros(round(sep*48000)),rng.normal(0,.11,24000)].astype('float32')
        result=rb.clean_lead(x)
        assert (len(result)<len(x))==prune and np.array_equal(result,x[-len(result):])
    with tempfile.TemporaryDirectory(dir=prepare.W) as tmp:
        prepare.W=Path(tmp)
        target=Path(tmp)/'测试.wav'
        txt='明天见，See you tomorrow! また明日ね。[长停]'*50
        style=dict(speed=1.,temperature=.82,top_p=.85,voice='chat')
        args=(None,H/'models/warm.wav',txt,1.,2026,style,True,'auto',target,'original')
        try:rb.render(*args)
        except InterruptedError:pass
        else:raise AssertionError
        assert not target.exists()
        for f in (Path(tmp)/'resume').glob('*/*.pcm'):
            with f.open('ab') as p:p.write(b'junk')
        for f in (Path(tmp)/'resume').glob('*/*.jsonl'):
            with f.open('ab') as p:p.write(b'[1,')
        restart=True
        flagged=rb.render(*args)
        n=len([v for v in segments(txt,'auto',False) if isinstance(v,Segment)])
        assert not flagged and len(calls)==n+1,(n,len(calls))
        with sf.SoundFile(target) as wav:
            assert wav.samplerate==48000 and wav.channels==1 and wav.subtype=='PCM_16'
            seconds=wav.frames/48000
        srt=target.with_suffix('.srt').read_text('utf8').strip().split('\n\n')
        assert len(srt)==n
        end=0
        for i,part in enumerate(srt,1):
            lines=part.splitlines()
            assert int(lines[0])==i
            a,b=map(parse,lines[1].split(' --> '))
            assert end<=a<b<=round(seconds*1000)
            end=b
        print('RESUME',n,'segments',round(seconds,2),'s',len(srt),'cues')
        assert rb.render(None,H/'models/warm.wav','你好，欢迎。',1.,2026,style,True,'auto',Path(tmp)/'short.wav','clear')==[]
        assert not list((Path(tmp)/'resume').glob('*'))
        # When all regular candidates miss a syllable, preserve content while
        # trying a comma as a phrase boundary. No neural inference in this test.
        from unittest.mock import patch
        sent='我想了想，指着窗边那一小束白色的花。'
        fail=dict(risk=True,py=1,pace=5,lost=1,cost=4)
        ok=dict(risk=False,py=0,pace=5,lost=0,cost=0)
        unit=(Segment(sent,'zh',sent),0,0)
        with patch.object(rb,'assess',side_effect=[fail]*5+[ok]):
            sound,flag=rb._take(None,H/'models/warm.wav',unit,1.,2026,style,False,1,1)
            assert not flag and len(sound)>5760
            assert rb.han(''.join(t for t,_ in calls[-2:]))==rb.han(sent)
        with patch.object(rb,'assess',return_value=fail):
            sound,flag=rb._take(None,H/'models/warm.wav',unit,1.,2026,style,False,1,1)
            assert flag and len(sound)==5760
        print('FALLBACK checked both acceptance and rejection')
    print('PASS')
if __name__=='__main__':run()
