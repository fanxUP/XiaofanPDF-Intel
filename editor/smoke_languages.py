"""Optional installed-app QA via --self-test and XF_QA_LANGUAGES=1."""
import json
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from unittest.mock import patch
import cv2
import numpy as np
from PySide6.QtCore import Qt,QTimer
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QComboBox
import languages as lang
import feedback_ui as feedback
import support_ui as support

def exercise(app,w):
    initial=lang.code
    expected=lang.preferred(lang.settings())
    if expected!='auto':
        assert lang.installation_language()==expected
    assert app.applicationDisplayName()==('小范共享' if initial in ('zh','zh_TW') else 'Xiaofan Shared')
    assert w.base_title.startswith(lang.ui_text('小范 PDF 编辑器')) and w.base_title.endswith('OSS - '+app.applicationDisplayName())
    codes=list(lang.LANGS)
    results=[]
    assert codes[:2]==['zh','zh_TW'] and len(codes)==12
    urls=['https://ifdian.net/a/fanjunjie','https://www.patreon.com/17343686/join']
    with Path('ui-checks.jsonl').open('x',encoding='utf8') as report:
        for code in [x for x in codes if x!=initial]+[initial]:
            picker=w.findChild(QComboBox,'languagePicker')
            assert [picker.itemData(i) for i in range(1,picker.count())]==codes
            i=picker.findData(code)
            picker.setCurrentIndex(i)
            picker.activated.emit(i)
            app.processEvents()
            w=app.mainWin
            assert lang.code==code and (w.layoutDirection()==Qt.RightToLeft)==(code=='ar')
            assert w.area.layoutDirection()==Qt.LeftToRight and not w.grab().isNull()
            assert w.feedback_button.toolTip()==feedback.TEXT[code].split('|')[0]
            w.show_help()
            assert w.guide.language==code and len(w.guide.chapters)==20
            w.guide.go(20)
            assert 'DRAFT' in w.guide.paper.toPlainText() and len(w.guide.actions.actions())==2
            w.guide.close()
            w.support_button.click()
            app.processEvents()
            d=w.findChild(support.SupportDialog)
            assert d and d.isVisible() and d.url==urls[int(code not in ('zh','zh_TW'))]
            with patch.object(support,'QDesktopServices') as browser, patch.object(support,'QApplication') as qa:
                for j,url in enumerate(urls):
                    d.group.button(j).click()
                    app.processEvents()
                    img=d.qr.grab().toImage().convertToFormat(QImage.Format_Grayscale8)
                    data=np.frombuffer(img.constBits(),np.uint8).reshape(img.height(),img.bytesPerLine())
                    assert cv2.QRCodeDetector().detectAndDecode(data[:,:img.width()])[0]==url
                    d.copy_button.click()
                    qa.clipboard.return_value.setText.assert_called_with(url)
                    d.launch.click()
                    browser.openUrl.assert_called_with(support.QUrl(url))
            d.close()
            sent=[]
            def compose():
                dialog=app.activeModalWidget()
                if not isinstance(dialog,feedback.Feedback):
                    if dialog:dialog.reject()
                    return
                try:
                    with patch.object(feedback,'QDesktopServices') as mail, patch.object(feedback,'QApplication') as qa:
                        dialog.address.click()
                        qa.clipboard.return_value.setText.assert_called_with(feedback.ADDRESS)
                        for k in range(2):
                            dialog.kind.setCurrentIndex(k)
                            dialog.body.setPlainText('PDF & ? # 字 + نص')
                            dialog.clip.click()
                            qa.clipboard.return_value.setText.assert_called_with(dialog.subject()+'\n\n'+dialog.message())
                            dialog.mail.click()
                            u=urlsplit(bytes(mail.openUrl.call_args.args[0].toEncoded()).decode())
                            assert (u.scheme,u.path)==('mailto',feedback.ADDRESS)
                            assert parse_qs(u.query)==dict(subject=[dialog.subject()],body=[dialog.message().replace('\n','\r\n')])
                            sent.append(k)
                finally:dialog.reject()
            QTimer.singleShot(80,compose)
            w.feedback_button.click()
            assert sent==[0,1]
            results.append(code)
            print(json.dumps(dict(language=code,initial=initial,installer=expected,help=20,qr=2,feedback=2,default=urls[int(code not in ('zh','zh_TW'))])),file=report,flush=True)
    assert len(results)==12
    return w
