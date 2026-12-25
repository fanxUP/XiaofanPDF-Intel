"""Local UI catalog. Never translate a user's document or credentials."""
import json, os, sys
from pathlib import Path
from PySide6.QtCore import Qt,QLocale,QSettings,QTranslator,QLibraryInfo,QProcess
LANGS={'zh':'简体中文','zh_TW':'繁體中文','en':'English','ja':'日本語','ko':'한국어','de':'Deutsch','fr':'Français','it':'Italiano','pt':'Português','es':'Español','ru':'Русский','ar':'العربية'}
def settings():
    import startup_health as health
    if health.SAFE:return QSettings(str(Path(health.temp.name)/'safe.ini'),QSettings.IniFormat)
    import mac_support
    return QSettings(str(mac_support.base()/'preferences.ini'),QSettings.IniFormat)
def native():
    for tag in QLocale.system().uiLanguages():
        code=tag.split('-')[0].lower()
        if code=='zh':
            locale=QLocale(tag) if '-' in tag else QLocale.system()
            if locale.script()==QLocale.TraditionalHanScript:return 'zh_TW'
        if code in LANGS:return code
    return 'en'
def installation_language():
    # The installer writes a machine-wide default beside the installed executable.
    # Portable and source builds with no marker keep tracking the OS language.
    if not getattr(sys,'frozen',False):return 'auto'
    marker=Path(sys.executable).with_name('xiaofan-language.ini')
    if not marker.is_file():return 'auto'
    selected=QSettings(str(marker),QSettings.IniFormat).value('Setup/Language','')
    selected='zh_TW' if selected=='zht' else selected
    return selected if selected in LANGS else 'auto'

def preferred(cfg):
    saved=cfg.value('ui/language','auto')
    if saved in LANGS:return saved
    if saved=='auto' and cfg.value('ui/followSystem',False,type=bool):return 'auto'
    return installation_language()

choice=preferred(settings())
code=choice if choice!='auto' else native()
if os.getenv('XF_TEST_LANG') in LANGS:code=os.environ['XF_TEST_LANG']
catalog={} if code=='zh' else json.loads((Path(__file__).parent/'locales'/(code+'.json')).read_text('utf8'))
def ui_text(source):
    if code=='zh' and '中英文扫描件' in source:return source.replace('中英文扫描件','十种语言的扫描件')
    return catalog.get(source,source).replace('Ctrl+', '⌘').replace('Alt+', '⌥')
def install(app):
    app.setApplicationDisplayName('小范共享' if code=='zh' else '小范共享' if code=='zh_TW' else 'Xiaofan Shared')
    app.setLayoutDirection(Qt.RightToLeft if code=='ar' else Qt.LeftToRight)
    name={'zh':'zh_CN','pt':'pt_BR'}.get(code,code)
    app.qt_language=QTranslator(app)
    if app.qt_language.load('qtbase_'+name,QLibraryInfo.path(QLibraryInfo.TranslationsPath)):
        app.installTranslator(app.qt_language)
def selector(parent):
    from PySide6.QtWidgets import QComboBox,QMessageBox
    combo=QComboBox(parent)
    combo.setObjectName('languagePicker')
    combo.addItem(ui_text('跟随系统')+' · '+LANGS[native()],'auto')
    for key,title in LANGS.items():combo.addItem(title,key)
    combo.setCurrentIndex(combo.findData(choice))
    combo.setToolTip(ui_text('语言')+' / Language')
    combo.setAccessibleName(combo.toolTip())
    combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(10)
    combo.setMinimumWidth(max(174,combo.fontMetrics().horizontalAdvance(combo.currentText())+48))
    def change(i):
        global choice,code,catalog
        new=combo.itemData(i)
        if new==choice:return
        cfg=settings()
        cfg.setValue('ui/language',new)
        cfg.setValue('ui/followSystem',new=='auto')
        cfg.sync()
        if cfg.status()!=QSettings.NoError:
            combo.setCurrentIndex(combo.findData(choice))
            QMessageBox.warning(parent,'Language',ui_text('无法保存配置。'))
            return
        new_code=native() if new=='auto' else new
        choice=new
        if new_code==code:return
        code=new_code
        catalog={} if code=='zh' else json.loads((Path(__file__).parent/'locales'/(code+'.json')).read_text('utf8'))
        from PySide6.QtWidgets import QApplication
        app=QApplication.instance()
        app.removeTranslator(app.qt_language)
        app.qt_language.deleteLater()
        install(app)
        parent.switch_language()
    combo.activated.connect(change)
    return combo
