"""Installed build smoke test. Synthetic pages only, no network or user data."""
def check(w,root):
    import engine,toolbox as tb
    from repair_ui import Cleanup
    from dataclasses import replace
    def paint(c):
        c.setFillColorRGB(.76,.76,.76)
        c.rect(40,40,48,18,fill=1,stroke=0)
        c.setFillColorRGB(0,0,0)
        c.drawString(22,84,'KEPT TEXT')
        c.showPage()
    def fail(e):raise RuntimeError(str(e))
    original=w.warn
    w.warn=fail
    try:
        pg=engine.Source(data=engine.make_pdf(160,120,paint)).pages()[0]
        target=root/'sample190.pdf'
        target.write_bytes(engine.export([replace(pg,stamp=tb.Watermark(text='DRAFT',face='arial.ttf')),pg]))
        assert w.open_files([str(target)])
        assert 'DRAFT' not in w.pages[1].src.reader.pages[1].extract_text()
        from repair_core import available
        for mode in range(4 if available() else 3):
            w.go(0 if mode==0 else 1)
            old=w.pages[:]
            d=Cleanup(w)
            if mode==3:
                assert d.mi_mode()==2 and d.strategy.count()==2 and not d.more.isChecked()
                d.more.setChecked(True)
                d.inverse.setChecked(True)
                assert d.mi_mode()==1 and not d.strategy.isEnabled()
                d.more.setChecked(False)
                assert d.mi_mode()==2 and d.strategy.isEnabled()
                d.strategy.setCurrentIndex(1)
                assert d.mi_mode()==0
                d.strategy.setCurrentIndex(0)
            if mode==0:
                assert not d.nativeButton.isHidden() and not d.more.isChecked()
                d.nativeButton.click()
                assert not d.mode.isHidden() and d.mode.currentIndex()==0 and not d.action.isHidden()
            else:d.mode.setCurrentIndex(mode)
            if mode>=2:
                from design import QMouseEvent,QEvent,QPointF,QApplication,Qt
                assert d.view.kind==1
                d.view.resize(640,480)
                d.view.hover=QPointF(d.view.frame().center())
                d.view.sync_cursor()
                assert d.view.cursor().shape()==Qt.BlankCursor
                d.shape.setCurrentIndex(0)
                assert d.view.cursor().shape()==Qt.CrossCursor
                d.shape.setCurrentIndex(1)
                assert d.view.cursor().shape()==Qt.BlankCursor
                d.brush.setValue(86)
                def drag():
                    r=d.view.frame()
                    for kind,x,y in [(QEvent.MouseButtonPress,.25,.59),(QEvent.MouseMove,.38,.58),(QEvent.MouseButtonRelease,.55,.59)]:
                        pos=QPointF(r.x()+x*r.width(),r.y()+y*r.height())
                        ev=QMouseEvent(kind,pos,Qt.NoButton if kind==QEvent.MouseMove else Qt.LeftButton,Qt.NoButton if kind==QEvent.MouseButtonRelease else Qt.LeftButton,Qt.NoModifier)
                        QApplication.sendEvent(d.view,ev)
                drag()
                assert d.history and not d.view.strokes,(mode,d.status.text())
                from design import QKeyEvent
                QApplication.sendEvent(d.brush,QKeyEvent(QEvent.KeyPress,Qt.Key_Z,Qt.ControlModifier))
                assert d.pages==old and not d.history
                drag()
            else:d.run(True)
            assert d.history and w.pages==old,(mode,d.status.text())
            d.finish()
            assert w.pages!=old and len(w.pages)==2
            out=engine.Source(data=engine.export(w.pages))
            assert 'KEPT TEXT' in out.reader.pages[w.idx].extract_text()
            if mode==0:assert 'DRAFT' not in out.reader.pages[0].extract_text()
            w.undo()
            assert w.pages==old
            d.deleteLater()
            print('XF-Repair PASS',mode,flush=True)
    finally:w.warn=original
