"""Remember the selected export directory across tools and sessions."""
from pathlib import Path
from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QFileDialog
import languages

def folder():
    last=languages.settings().value('export/lastFolder','')
    if last and Path(last).is_absolute() and Path(last).is_dir():
        return Path(last)
    return Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or Path.home())

def remember(path):
    languages.settings().setValue('export/lastFolder',str(Path(path).absolute()))

def save_file(parent,title,suggested,filters):
    result=QFileDialog.getSaveFileName(parent,title,str(folder()/Path(suggested).name),filters)
    if result[0]:remember(Path(result[0]).parent)
    return result

def directory(parent,title):
    result=QFileDialog.getExistingDirectory(parent,title,str(folder()))
    if result:remember(result)
    return result
