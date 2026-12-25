"""Local, bounded PDF feature extraction and ranking for recent-file recovery."""
from pathlib import Path
from io import BytesIO
from difflib import SequenceMatcher
from hashlib import blake2b
import base64,json,math,subprocess,sys,tempfile,unicodedata


def normalize(text):
    return ''.join(c for c in unicodedata.normalize('NFKC',text).casefold() if c.isalnum())


def features(path,cover=True):
    import pymupdf as mu
    try:
        with mu.open(str(path)) as doc:
            if not doc.is_pdf:return {}
            if doc.needs_pass:return {'locked':True}
            n=len(doc)
            if not n:return {}
            data={'pages':n}
            grams=set()
            for i in sorted({0,min(1,n-1),n//2,max(0,n-2),n-1}):
                try:text=normalize(doc[i].get_text()[:3200])
                except Exception:continue
                grams.update(text[j:j+5] for j in range(len(text)-4))
            if grams:
                data['sample']=sorted(blake2b(g.encode(),digest_size=8).hexdigest() for g in grams)[:96]
            if cover:
                pg=doc[0]
                scale=128/max(pg.rect.width,pg.rect.height)
                pix=pg.get_pixmap(matrix=mu.Matrix(scale,scale),colorspace=mu.csRGB,alpha=False)
                data['cover']=base64.b64encode(pix.tobytes('jpeg',jpg_quality=82)).decode('ascii')
            return data
    except Exception:return {}


def worker(folder):
    # No plaintext from the PDF is serialized. Separate MuPDF from the GUI renderer.
    root=Path(folder)
    paths=json.loads((root/'input.json').read_text('utf8'))
    with (root/'output.jsonl').open('x',encoding='utf8') as out:
        for path in paths:
            print(json.dumps(features(path)),file=out,flush=True)


def extract(paths,stop):
    if not paths:return
    with tempfile.TemporaryDirectory(prefix='xf-match-') as tmp:
        folder=Path(tmp)
        (folder/'input.json').write_text(json.dumps([str(p) for p in paths]),encoding='utf8')
        cmd=[sys.executable]
        if not getattr(sys,'frozen',False):cmd.append(str(Path(__file__).with_name('app.py')))
        cmd.extend(['--recent-features',tmp])
        with subprocess.Popen(cmd,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as child:
            try:
                output=folder/'output.jsonl'
                while not output.exists():
                    if stop.wait(.08):return
                    if child.poll() is not None and not output.exists():raise RuntimeError('Feature worker failed')
                with output.open('rb') as source:
                    for path in paths:
                        line=b''
                        while not line.endswith(b'\n'):
                            if stop.is_set():return
                            chunk=source.readline()
                            if chunk:line+=chunk
                            elif child.poll() is not None:
                                line+=source.readline()
                                if not line.endswith(b'\n'):raise RuntimeError('Incomplete PDF features')
                            else:stop.wait(.04)
                        yield path,json.loads(line)
                if child.wait()!=0:raise RuntimeError('Feature worker failed')
            finally:
                if child.poll() is None:child.terminate()
def ink(jpeg):
    from PIL import Image
    if not jpeg:return None
    try:
        with Image.open(BytesIO(jpeg)) as im:
            data=[255-x for x in im.convert('L').resize((24,32)).getdata()]
        avg=sum(data)/len(data)
        norm=math.sqrt(sum((x-avg)**2 for x in data))
        if norm>40:return [(x-avg)/norm for x in data]
    except Exception:pass
    return None


def compare(src,old,old_ink,dest,new,new_ink):
    a,b=normalize(src.stem),normalize(dest.stem)
    parts={'name':SequenceMatcher(None,a,b,autojunk=False).ratio() if a and b else 0}
    if old_ink and new_ink:
        parts['image']=max(0,min(1,sum(x*y for x,y in zip(old_ink,new_ink))))
    n,m=old.get('pages'),new.get('pages')
    if n and m:parts['pages']=min(n,m)/max(n,m)
    if old.get('sample') and new.get('sample'):
        first,second=set(old['sample']),set(new['sample'])
        sample=set(sorted(first|second)[:96])
        parts['text']=len(sample & first & second)/len(sample)
    weights={'name':26,'image':28,'pages':10,'text':36}
    weight=sum(weights[k] for k in parts)
    mean=sum(weights[k]*v for k,v in parts.items())/weight
    # Without corroboration, a name alone must never look like an exact hit.
    score=round(mean*(40+.6*weight))
    if max(parts['name'],parts.get('image',0),parts.get('text',0))<.46:return None
    if score<30 and parts['name']<.85 and parts.get('text',0)<.45:return None
    return min(99,score),{k:round(v*100) for k,v in parts.items()}
