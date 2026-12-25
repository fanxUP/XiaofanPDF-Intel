import os,sys,fcntl,hashlib,threading
from pathlib import Path
from functools import lru_cache
def base():
    folder=Path(os.environ['LOCALAPPDATA'])/('XiaofanPDF-OSS')
    folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    return folder
def lock(name):
    f=(base()/('.lock-'+hashlib.sha256(name.encode()).hexdigest()[:18])).open('a')
    try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:f.close();return None
    return f
@lru_cache(maxsize=1)
def key():
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    folder=base()
    path=folder/'.data-key'
    with (folder/'.key-lock').open('a') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        if not path.exists():
            with path.open('xb') as f:
                os.fchmod(f.fileno(),0o600)
                f.write(AESGCM.generate_key(bit_length=256))
        return AESGCM(path.read_bytes())
def CryptProtectData(data,desc,entropy,*args):
    iv=os.urandom(12)
    return iv+key().encrypt(iv,data,entropy)
def CryptUnprotectData(data,entropy,*args):
    return '',key().decrypt(data[:12],data[12:],entropy)
def fonts():
    return {f.stem:str(f) for d in ['/System/Library/Fonts','/System/Library/Fonts/Supplemental','/Library/Fonts',Path.home()/'Library/Fonts'] for f in Path(d).glob('*') if f.suffix.lower() in ('.ttf','.ttc') and not f.name.startswith('.')}
def font(file):
    p=Path(file)
    if p.is_absolute() and p.is_file():return p
    root=Path('/System/Library/Fonts')
    english={'arial.ttf':'Arial','times.ttf':'Times New Roman','lucon.ttf':'Courier New','arialbd.ttf':'Arial Bold','timesbd.ttf':'Times New Roman Bold','calibri.ttf':'Arial'}
    if file.lower() in english:
        f=root/'Supplemental'/(english[file.lower()]+'.ttf')
        if f.is_file():return f
    if file in ['simsun.ttc','simfang.ttf','simkai.ttf'] and (root/'Supplemental/Songti.ttc').exists():return root/'Supplemental/Songti.ttc'
    return root/'STHeiti Light.ttc'
