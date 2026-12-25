"""Chapter indices are shared by all locales. Never infer tools from translated titles."""
from PySide6.QtCore import QObject, Qt, QEvent
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog

# The contents page is 0. Each following topic uses its position in topics.json.
TOOLS = {'merge':6,'split':6,'pages':6,'crop':7,'stamp':7,'numbers':7,
         'lock':7,'unlock':7,'photos':8,'raster':8,'images':8,'compress':8,
         'ocr':10,'office':11}
DIALOGS = {'Cleanup':20,'Exercise':20,'Hub':6,'PageManager':6,'PrintPanel':9,'Settings':12,'Multi':15,
           'FolderDialog':16,'Preview':18,'Library':15,'ReplaceDialog':3}


def inside(widget, parent):
    return widget is not None and (widget is parent or parent.isAncestorOf(widget))


def editor_topic(w):
    if w.stack.currentIndex()==0:
        return 0
    focus = QApplication.focusWidget()
    if w.ai.vision.picker or inside(focus,w.ai.vision) or focus is w.ai.memory_btn:
        return 14
    if inside(focus,w.ai):
        return 13
    if not w.finder.isHidden():
        return 5
    if w.inline is not None:
        from scan_edit import ScanLine
        par = w.inline.par
        if hasattr(par,'cell'):
            return 4
        return 10 if isinstance(par, ScanLine) else 3
    if w.mode:
        return {'grid':4,'original':3}.get(w.mode,5)
    if not w.ai.isHidden():
        return 13
    return 2


def dialog_topic(dialog, focus):
    explicit = dialog.property('helpTopic')
    if explicit is not None:
        return explicit
    kind = type(dialog).__name__
    if kind=='Convert':
        return 10 if dialog.ocr_entry else 11
    if kind in ('StyleTool','OutputDialog'):
        return TOOLS.get(dialog.k,6)
    if kind=='Hub' and focus:
        return TOOLS.get(focus.property('helpTool'),6)
    if kind=='Library':
        p=dialog.groups
        if focus is p.backup:
            return 17
        if focus in (dialog.new_folder,p.folder_btn,p.manage_btn) or inside(focus,p.offline):
            return 16
    return DIALOGS.get(kind)


class DialogHelp(QObject):
    """Qt blocks main-window shortcuts during exec(). Help belongs to the active dialog."""
    def eventFilter(self, obj, event):
        if event.type()!=QEvent.KeyPress or event.key()!=Qt.Key_F1 or event.modifiers()!=Qt.NoModifier:
            return False
        dialog = QApplication.activeWindow()
        if not isinstance(dialog,QDialog) or isinstance(dialog,QFileDialog):
            return False
        owner = dialog.parentWidget()
        while owner is not None and getattr(owner,"dialog_help",None) is not self:
            owner = owner.parentWidget()
        if owner is None:
            return False
        topic=dialog_topic(dialog,QApplication.focusWidget())
        if topic is None:
            return False
        if not event.isAutoRepeat():
            owner.show_help(topic,dialog)
        return True


