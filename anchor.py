"""Optional shared SoVITS reference while GPT follows the phrase-specific prompt. One worker per engine."""
from contextlib import contextmanager
@contextmanager
def anchor(engine,ref):
    import torch
    from voice import reference
    if ref is None:
        yield
        return
    cache=getattr(engine,'_voice_cache',{})
    if str(ref) not in cache:
        with torch.no_grad():
            previous=engine.prompt_cache
            try:
                engine.prompt_cache={**previous,'refer_spec':[]}
                engine.set_ref_audio(str(ref))
                txt=reference(ref)
                phones,bert,norm=engine.text_preprocessor.segment_and_extract_feature_for_text(txt,'all_zh','v4')
                engine.prompt_cache.update(phones=phones,bert_features=bert,norm_text=norm,prompt_text=txt,prompt_lang='all_zh')
                cache[str(ref)]=engine.prompt_cache
                engine._voice_cache=cache
            finally:
                engine.prompt_cache=previous
    old=engine.using_vocoder_synthesis
    def decode(*args,**kw):
        first=engine.prompt_cache
        try:
            engine.prompt_cache=cache[str(ref)]
            return old(*args,**kw)
        finally:
            engine.prompt_cache=first
    engine.using_vocoder_synthesis=decode
    try:
        yield
    finally:
        engine.using_vocoder_synthesis=old
