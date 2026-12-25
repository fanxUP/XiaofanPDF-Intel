"""Read-only offline notices, no browser or remote content."""
import sys
from pathlib import Path
from PySide6.QtWidgets import QDialog,QVBoxLayout,QTabWidget,QPlainTextEdit,QDialogButtonBox,QLabel
import languages

def caption():
    return dict(zh_TW='授權與隱私',ar='التراخيص والخصوصية',zh="许可与隐私",en="Legal",ja="利用条件",ko="약관",de="Rechtliches",fr="Mentions",it="Note legali",pt="Termos",es="Avisos",ru="Правила")[languages.code]

def show_notices(parent):
    base=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
    dlg=QDialog(parent)
    dlg.setWindowTitle(caption())
    dlg.resize(800,560)
    layout=QVBoxLayout(dlg)
    layout.addWidget(QLabel("Xiaofan PDF  1.9.0    © 小范共享    ·    AGPL-3.0-only    ·    No warranty / 不提供担保"))
    tabs=QTabWidget()
    layout.addWidget(tabs)
    for title,name in [("声明 / Notice","NOTICE.md"),("隐私 / Privacy","docs/PRIVACY.md"),("AGPL","LICENSE"),("组件 / Libraries","THIRD_PARTY.md"),("源码 / Source","docs/BUILD.md"),("macOS","MAC.md")]:
        view=QPlainTextEdit()
        view.setReadOnly(True)
        try:
            view.setPlainText((base/name).read_text("utf-8-sig"))
        except OSError:
            view.setPlainText("Missing file / 缺少文件 "+name)
        tabs.addTab(view,title)
    close=QDialogButtonBox(QDialogButtonBox.Close)
    close.rejected.connect(dlg.reject)
    layout.addWidget(close)
    dlg.exec()
