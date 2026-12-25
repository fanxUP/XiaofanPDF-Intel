"""One detector, three offline CTC readers. Never infer language from the UI."""
import re,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'ocr_models'
KO=re.compile('[가-힣]')
RU=re.compile('[А-Яа-яЁё]')
JA=re.compile('[ぁ-ヿ]')
CJK=re.compile('[一-鿿ぁ-ヿ가-힣]')
def select(primary,ko,ru):
    text,conf=primary[:2]
    if text.strip() and conf>.96 and (text.strip().isdecimal() or JA.search(text)):
        return primary
    # Compare only evidence in the specialist's own script. A recognizer
    # can confidently skip unknown glyphs and read just a number or a space.
    best=primary
    def score(row):
        t,c=row[:2]
        return c if t.strip() else 0
    for result,pattern in ((ko,KO),(ru,RU)):
        t,c=result[:2]
        n=len(pattern.findall(t))
        if not n or c<.65:continue
        if n==1 and (c<.90 or len(t.strip())>2):continue
        if pattern is RU and n<3 and text.isascii() and score(primary)>.88:continue
        longer=len(t.strip())>=len(text.strip())+max(2,len(text.strip())*.4)
        # Short Hangul words followed by numbers can look like fewer Han
        # glyphs. Prefer the full Hangul reading if both agree on the suffix.
        suffix=re.sub(r'[^a-zA-Z0-9]','',t)
        mixed_ko=(pattern is KO and n>=3 and c>=.82 and score(primary)<.96
                  and n>len(CJK.findall(text)) and len(suffix)>=3
                  and suffix==re.sub(r'[^a-zA-Z0-9]','',text))
        if mixed_ko or (pattern is KO and n>=2 and c>=.91 and c>=score(primary)-.015) or score(result)>score(best)+.012 or (n>=2 and c>=.84 and longer and best is primary):
            best=result
    return best

class Readers:
    def __init__(self,main,threads):
        from rapidocr_onnxruntime.ch_ppocr_rec.text_recognize import TextRecognizer
        self.main=main
        self.extra=[TextRecognizer(dict(model_path=str(ROOT/(lang+'.onnx')),rec_img_shape=[3,48,320],
            rec_batch_num=5,use_dml=False,use_cuda=False,intra_op_num_threads=threads,inter_op_num_threads=1))
            for lang in ('ko','ru')]
    def __call__(self,crops,return_word_box=False):
        start=time.monotonic()
        results=[r(crops,return_word_box)[0] for r in (self.main,*self.extra)]
        return [select(*rows) for rows in zip(*results)],time.monotonic()-start
