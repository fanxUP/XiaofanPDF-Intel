"""Local, fixed-vocabulary diagnostics. Never persist arguments or exception text."""
import sys, os, time
from pathlib import Path
BASE=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent
TOOL=BASE/'XiaofanDiagnostics.exe'
SAFE=False
temp=None
log=None
stage='boot'
_started=time.perf_counter()
def note(step,code='ok'):
    global stage
    stage=step
    if not log:return
    try:
        with log.open('a',encoding='ascii') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S')+' '+('safe' if SAFE else 'normal')+' '+step+' '+code+'\n')
        if os.getenv("XF_TIMING")=="1":
            with log.with_suffix(".timing").open("a",encoding="ascii") as f:
                f.write(f"{step} {round((time.perf_counter()-_started)*1000)}ms\n")
    except OSError:pass

def message(text):
    print(text,file=sys.stderr)
    from PySide6.QtWidgets import QApplication,QMessageBox
    if QApplication.instance() and not os.getenv('QT_QPA_PLATFORM'):QMessageBox.warning(None,'Xiaofan PDF',text)

def failed(t,v,tb):
    if issubclass(t,KeyboardInterrupt):return
    if 'startup_panel' in sys.modules:sys.modules['startup_panel'].step(-1)
    code,hint=classify(v)
    note(stage,code)
    message('启动失败 / Startup failed ['+stage+' · '+code+'] '+hint)
    sys.__excepthook__(t,v,tb)

def classify(v):
    if isinstance(v,MemoryError):return 'memory','请关闭占用内存较大的程序后重试。 / Free memory and retry.'
    if isinstance(v,PermissionError):return 'access','请检查用户目录写入权限与安全软件记录。 / Check folder permissions and security history.'
    if isinstance(v,OSError) and getattr(v,'winerror',0)==193:return 'architecture','请重装与系统位数匹配的版本。 / Reinstall the correct Windows build.'
    if isinstance(v,(ImportError,FileNotFoundError)) or getattr(v,'winerror',0) in (126,127,1114):
        return 'dependency','组件未找到或无法加载。请检查隔离记录并用完整安装包修复。 / Check quarantine and reinstall the complete package.'
    if isinstance(v,OSError) and (getattr(v,'winerror',0)==112 or v.errno==28):
        return 'disk','请释放系统盘空间后重试。 / Free disk space and retry.'
    return 'exception','请先尝试安全模式，若仍失败请导出诊断报告。 / Try safe mode. If it fails, export a report.'

def run_tool():
    import subprocess
    if log:subprocess.Popen(['/usr/bin/open','-R',str(log)])

def begin(version):
    global log,SAFE,temp
    SAFE=sys.argv[1:]==['--safe-mode']
    sys.excepthook=failed
    try:
        home=Path(os.environ['LOCALAPPDATA'])/'XiaofanPDF-OSS'/'Diagnostics'
        home.mkdir(parents=True,exist_ok=True)
        log=home/(version+'-x86_64'+'.log')
        if log.exists() and log.stat().st_size>=65536:log.replace(log.with_suffix('.old'))
    except (KeyError,OSError):pass
    note('boot')
    if SAFE:
        sys.argv.pop()
        import tempfile
        temp=tempfile.TemporaryDirectory(prefix='xf-safe-',ignore_cleanup_errors=True)
        os.environ['LOCALAPPDATA']=temp.name
        os.environ['QT_OPENGL']='software'
        for key in ('QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','QT_QPA_PLATFORM','QT_STYLE_OVERRIDE','QT_SCALE_FACTOR'):
            os.environ.pop(key,None)
    if getattr(sys,'frozen',False) and TOOL.is_file():
        import subprocess
        try:subprocess.Popen([str(TOOL),'--watch',str(os.getpid())],cwd=BASE)
        except OSError:note('boot','monitor')
    note('imports')
