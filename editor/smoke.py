"""Local --self-test. No user documents, network calls, shell launches or printers."""
from pathlib import Path
import os,sys,traceback
from PySide6.QtCore import QSettings, Qt
import languages as lang
import engine,lessons,onboarding,practice_store

def check(app,window):
    home=Path(os.environ['LOCALAPPDATA'])
    lang.settings=lambda:QSettings(str(home/'test.ini'),QSettings.IniFormat)
    try:
        w=app.mainWin=window()
        w.window().setAttribute(Qt.WA_DontShowOnScreen)
        w.documents.activate(w)
        def fail(t,v,tb):
            traceback.print_exception(t,v,tb)
            errors.append(t)
        errors=[]
        sys.excepthook=fail
        app.processEvents()
        if os.environ.get('XF_QA_PERMISSIONS')=='1':
            import protected_reader as pr
            import pymupdf as mu
            # Isolated sample documents only, without touching the system clipboard or printers.
            prompts=[]
            def ask(*args):
                assert prompts
                return prompts.pop(0)
            pr.QInputDialog.getText=ask
            import pdfops
            if os.getenv('XF_SIGNED_FIXTURES'):
                for name in ('visible','invisible'):
                    signed=Path(os.environ['XF_SIGNED_FIXTURES'])/(name+'.pdf')
                    original=signed.read_bytes()
                    assert app.mainWin.open_files([signed]) and not prompts
                    viewer=next(v for v in app.topLevelWidgets() if isinstance(v,pr.Reader) and v.path==signed)
                    assert viewer.locked.signature_view and viewer.findChild(pr.QPushButton,'edit') is None
                    assert not viewer.canvas.pixmap().isNull()
                    if name=='visible':
                        assert 'TEST SIGNATURE QA' in viewer.doc[0].get_text()
                    dest=home/(name+'-copy.pdf')
                    old_dialog=pr.QFileDialog.getSaveFileName
                    try:
                        pr.QFileDialog.getSaveFileName=lambda *args:(str(dest),'')
                        viewer.save_copy()
                    finally:pr.QFileDialog.getSaveFileName=staticmethod(old_dialog)
                    assert signed.read_bytes()==original==dest.read_bytes()
                    viewer.close()
                    app.processEvents()
            for index,(rights,opening) in enumerate([(0,''),(4,''),(16,''),(20,'sample-open')]*2):
                path=home/f'access-{index}.pdf'
                with mu.open() as doc:
                    for n in range(2):doc.new_page().insert_text((50,50),str(n))
                    if index<4:
                        doc.save(str(path),encryption=mu.PDF_ENCRYPT_AES_256,
                                 owner_pw='sample-permission',user_pw=opening,permissions=rights)
                    else:
                        settings=pdfops.PdfProtection(opening,'sample-permission',bool(rights&4),bool(rights&16))
                        path.write_bytes(pdfops.protect(doc.tobytes(),settings))
                original=path.read_bytes()
                if opening:prompts.extend([('wrong',True),(opening,True)])
                assert app.mainWin.open_files([path]) and not prompts
                viewer=next(v for v in app.topLevelWidgets() if isinstance(v,pr.Reader) and v.path==path)
                viewer.step(1)
                assert viewer.num.value()==2 and not viewer.canvas.pixmap().isNull()
                assert viewer.copy_button.isEnabled()==bool(rights&16)
                assert viewer.print_button.isEnabled()==bool(rights&4)
                prompts.extend([('wrong',True),('',False)])
                viewer.edit()
                assert viewer.isVisible() and not prompts
                if opening:
                    prompts.append(('sample-permission',True))
                    viewer.edit()
                    assert not prompts and len(app.mainWin.pages)==2 and not viewer.isVisible()
                else:viewer.close()
                assert original==path.read_bytes()
            plain=home/'plain-test.pdf'
            plain.write_bytes(engine.demo())
            opened=home/'open-test.pdf'
            opened.write_bytes(pdfops.protect(plain.read_bytes(),'test-only'))
            prompts.extend([('wrong',True),('test-only',True)])
            assert app.mainWin.open_files([plain,opened]) and not prompts and app.mainWin.password=='test-only'
            return 0 if not errors else 1
        if os.environ.get('XF_QA_REPAIR')=='1':
            import repair_check
            repair_check.check(w,home)
            return 0 if not errors else 1
        from support_ui import SupportDialog, PLATFORMS
        support=SupportDialog(w)
        assert support.url==PLATFORMS[int(lang.code not in ('zh','zh_TW'))][1]
        for i, (_,url) in enumerate(PLATFORMS):
            support.group.button(i).click()
            assert support.link.text()==url and not support.qr.pixmap().isNull()
        support.close()
        if os.environ.get('XF_QA_LANGUAGES')=='1':
            from smoke_languages import exercise
            w=exercise(app,w)
        onboarding.offer(w,force=True)
        assert len(w.welcome.cards)==15 and 'cleanup' in w.welcome.cards
        w.welcome.cards['merge'].click()
        w.welcome.begin.click()
        assert w.tour and w.tour.course=='merge'
        w.course_action.click()
        assert len(w.pages)==2 and w.tour.index==1
        w.back()
        assert app.mainWin is w.documents.home and w.pages
        w.documents.activate(w)
        assert practice_store.read('merge')['current'][1]==1
        assert onboarding.practice(w,'merge') and len(w.pages)==2
        w.undo()
        assert len(w.pages)==1
        w.back()
        assert app.mainWin is w.documents.home and len(w.peers)==2
        w.documents.activate(w)
        assert w.load([],demo_mode=True)
        if os.environ.get('XF_QA_LANGUAGES')=='1':
            from PySide6.QtCore import QByteArray,QBuffer,QIODevice
            from PySide6.QtCore import QTimer,QEventLoop
            loop=QEventLoop()
            QTimer.singleShot(750,loop.quit)
            loop.exec()
            image=w.grab()
            assert not image.isNull() and len(w.pages)==2
            data=QByteArray()
            stream=QBuffer(data)
            stream.open(QIODevice.WriteOnly)
            assert image.save(stream,'PNG')
            stream.close()
            with Path('qa-demo.png').open('xb') as capture:
                capture.write(bytes(data))
        w.show_help()
        assert len(w.guide.chapters)==20
        w.guide.close()
        assert len(engine.Source(data=engine.export(w.pages)).pages())==2
        w.close()
        app.processEvents()
        if errors:return 1
        return 0
    except Exception:
        traceback.print_exc()
        return 1

