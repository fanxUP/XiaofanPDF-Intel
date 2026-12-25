from languages import ui_text
"""Read-only local Office PDF publishing, isolated from the editor."""
from pathlib import Path
from zipfile import ZipFile,is_zipfile
from xml.etree import ElementTree as ET
import os
FORMATS={'word':('Word','docx','doc'),'excel':('Excel','xlsx','xls'),'ppt':('PowerPoint','pptx','ppt')}
KINDS={ext:k for k,(_,modern,legacy) in FORMATS.items() for ext in ('.'+modern,'.'+legacy)}

def check_input(src):
    if not src.is_file() or str(src).startswith('\\\\'):raise ValueError(ui_text('请选择本地磁盘上的 Office 文件。'))
    if not is_zipfile(src):return
    with ZipFile(src) as z:
        if sum(i.file_size for i in z.infolist())>512*1024**2:raise ValueError('Office > 512 MiB (unpacked)')
        for name in z.namelist():
            if name.lower().endswith(('vbaproject.bin','connections.xml')):raise ValueError(ui_text('请先另存不含宏及外部数据连接的普通 Office 文件。'))
            if name.endswith('.rels'):
                for rel in ET.fromstring(z.read(name)):
                    if rel.get('TargetMode')=='External' and not rel.get('Type','').endswith('/hyperlink'):
                        raise ValueError(ui_text('检测到外部引用。请先嵌入链接内容后再转换。'))

WPS_IDS={'word':('KWPS.Application','WPS.Application'),
         'excel':('KET.Application','ET.Application'),
         'ppt':('KWPP.Application','WPP.Application')}

def registered(name):
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,name+r'\CLSID'):return True
    except OSError:return False

def alias(name):
    """A WPS-only install can claim the Microsoft ProgID in one or both views."""
    import winreg
    for view in (winreg.KEY_WOW64_64KEY,winreg.KEY_WOW64_32KEY):
        rights=winreg.KEY_READ|view
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,name+r'\CLSID',0,rights) as key:
                cls=winreg.QueryValueEx(key,'')[0]
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT,'CLSID\\'+cls+r'\LocalServer32',0,rights) as key:
                host=winreg.QueryValueEx(key,'')[0].lower()
            if any(k in host for k in ('kingsoft','wps office','\\wps.exe','\\et.exe','\\wpp.exe')):return True
            if any(k in host for k in ('\\winword.exe','\\excel.exe','\\powerpnt.exe')):return False
        except OSError:continue
    kind=next(k for k,v in FORMATS.items() if name==v[0]+'.Application')
    return None

def check_sheet_output(path):
    import pymupdf,re
    with pymupdf.open(path) as pdf:
        if not pdf.page_count:raise ValueError("WPS PDF")
        for page in pdf:
            text=page.get_text()
            if re.search(r'(?<!\S)#{2,}(?!\S)',text) or (not text.strip() and not page.get_image_info() and not page.get_drawings()):
                raise ValueError('WPS · '+ui_text('请预览核对，复杂排版、图表及公式可能有差异。')+' (## / ∅) → '+ui_text('内置引擎'))

def backend(kind,choice='auto'):
    if choice in ('auto','builtin'):return 'builtin'
    tool=Path('/Applications/LibreOffice.app/Contents/MacOS/soffice')
    if choice=='libre' and tool.is_file():return tool
    return None

NEED="所选转换引擎不可用。"
ALT="使用本机 LibreOffice 转换。请核对分页、字体和表格。"

def libreoffice(tool,src,dest):
    import subprocess,tempfile,shutil
    with tempfile.TemporaryDirectory(prefix='xflo-') as folder:
        work=Path(folder)
        profile=work/'profile'
        (profile/'user').mkdir(parents=True)
        (profile/'user'/'registrymodifications.xcu').write_text(
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '</item></oor:items>',encoding='utf8')
        tmp=work/('document'+src.suffix.lower())
        shutil.copyfile(src,tmp)
        args=[str(tool),'-env:UserInstallation='+profile.as_uri(),'--headless','--norestore',
              '--convert-to','pdf','--outdir',str(work),str(tmp)]
        result=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL,creationflags=0,timeout=480)
        output=work/'document.pdf'
        if result.returncode or not output.is_file() or not output.stat().st_size:
            raise ValueError('LibreOffice · '+ui_text('转换失败'))
        shutil.copyfile(output,dest)

def publish(src,dest,fit=False,choice='auto'):
    src=Path(src).absolute()
    check_input(src)
    kind=KINDS[src.suffix.lower()]
    tool=backend(kind,choice)
    if not tool:raise ValueError(ui_text(NEED))
    if tool=='builtin':
        from office_local import render
        render(src,dest,fit)
        return 'builtin'
    if isinstance(tool,Path):
        libreoffice(tool,src,dest)
        return 'LibreOffice'
    if tool!='microsoft':
        import tempfile,shutil
        with tempfile.TemporaryDirectory(prefix='xfwps-') as folder:
            tmp=Path(folder)/('input'+src.suffix)
            shutil.copyfile(src,tmp)
            try:
                automate(tmp,dest,fit,tool)
                if not Path(dest).is_file() or not Path(dest).stat().st_size:raise ValueError('WPS PDF')
                if kind=='excel' and is_zipfile(src):
                    try:check_sheet_output(dest)
                    except ValueError:
                        # Some WPS versions compress rows to almost zero at FitToPagesTall=0.
                        # Retry a fresh copy with fixed print zoom and no fit-to-height.
                        # A cold WPS print service can give a bad scale only on the first call.
                        second=Path(folder)/'warm.pdf'
                        automate(tmp,second,fit,tool)
                        try:check_sheet_output(second)
                        except ValueError:
                            second=Path(folder)/'retry.pdf'
                            automate(tmp,second,fit,tool,retry=True)
                            check_sheet_output(second)
                        shutil.copyfile(second,dest)
            except (ValueError,AttributeError,TypeError):
                if choice!='auto' or src.suffix.lower() not in ('.docx','.xlsx','.pptx'):raise
                from office_local import render
                render(src,dest,fit)
                return 'builtin'
        return 'WPS'
    automate(src,dest,fit,tool)
    return 'Microsoft Office'

def automate(src,dest,fit,tool,retry=False):
    import win32com.client as com
    import pythoncom
    src=Path(src).absolute();dest=str(Path(dest).absolute());kind=KINDS[src.suffix.lower()]
    wps=tool!='microsoft'
    prog=tool if wps else FORMATS[kind][0]+'.Application'
    compatibility=wps and prog==FORMATS[kind][0]+'.Application'
    switches={}
    app=doc=None;old=None;shared=False;alerts=None
    if wps or kind=='ppt':
        try:
            running=pythoncom.GetActiveObject(prog)
            shared=True;del running
        except pythoncom.com_error:pass
    try:
        app=com.DispatchEx(prog)
        old=app.AutomationSecurity;app.AutomationSecurity=3
        alerts=app.DisplayAlerts;app.DisplayAlerts=1 if kind=='ppt' else 0
        if kind=='word':
            if wps and not compatibility:
                doc=app.Documents.Open(str(src),False,True,False)
                doc.SaveAs(dest,17)
                return
            doc=app.Documents.Open(str(src),False,True,False,'','',False,'','',Visible=False,NoEncodingDialog=True)
            doc.ExportAsFixedFormat(dest,17,False,0)
        elif kind=='excel':
            if wps and not compatibility:
                doc=app.Workbooks.Open(str(src),0,True)
            else:
                for attr in ('EnableEvents','AskToUpdateLinks'):
                    switches[attr]=getattr(app,attr)
                    setattr(app,attr,False)
                doc=app.Workbooks.Open(str(src),0,True,None,'','',True,AddToMru=False)
            if retry:
                for sheet in doc.Worksheets:
                    if sheet.Visible!=-1:continue
                    setup=sheet.PageSetup
                    zoom=100
                    if fit:
                        width=float(sheet.UsedRange.Left)+float(sheet.UsedRange.Width)
                        for i in range(1,sheet.Shapes.Count+1):
                            shape=sheet.Shapes.Item(i)
                            width=max(width,float(shape.Left)+float(shape.Width))
                        available=(842 if setup.Orientation==2 else 595)-float(setup.LeftMargin)-float(setup.RightMargin)
                        zoom=max(10,min(100,int(available*97/max(1,width))))
                    setup.Zoom=zoom
                app.Calculate()
            elif fit:
                for sheet in doc.Worksheets:
                    if sheet.Visible==-1:
                        setup=sheet.PageSetup;setup.Zoom=False;setup.FitToPagesWide=1;setup.FitToPagesTall=False
            if wps and not compatibility:doc.ExportAsFixedFormat(0,dest)
            else:doc.ExportAsFixedFormat(0,dest,0,True,False)
        else:
            for opened in app.Presentations:
                if os.path.normcase(opened.FullName)==os.path.normcase(str(src)):
                    raise ValueError(ui_text('请关闭这份演示文稿后重试，避免影响正在编辑的内容。'))
            doc=app.Presentations.Open(str(src),-1,-1,0)
            doc.SaveAs(dest,32)
    except pythoncom.com_error as e:
        if wps:raise ValueError('WPS Office · '+ui_text('转换失败')+' · '+hex(e.hresult & 0xffffffff)+' · '+ui_text('内置引擎')+' → DOCX / XLSX / PPTX') from e
        info=e.excepinfo
        msg=info[2] if info and info[2] else str(e)
        raise ValueError(ui_text('本地 ')+FORMATS[kind][0]+ui_text(' 转换失败，请确认 Office 已激活且文件可正常打开、无需密码。\n')+msg[:250]) from e
    finally:
        if doc is not None:
            try:
                if kind=='ppt':doc.Close()
                else:doc.Close(False)
            except Exception:pass
        if app is not None:
            for attr,value in switches.items():
                try:setattr(app,attr,value)
                except Exception:pass
            try:
                if old is not None:app.AutomationSecurity=old
                if alerts is not None:app.DisplayAlerts=alerts
                collection={'word':'Documents','ppt':'Presentations','excel':'Workbooks'}[kind]
                if not shared and getattr(app,collection).Count==0:app.Quit()
            except Exception:pass

