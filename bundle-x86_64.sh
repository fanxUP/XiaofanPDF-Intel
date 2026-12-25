#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test "$(uname -m)" = x86_64
app="$PWD/Xiaofan PDF Editor.app"
test ! -e "$app"
test -s editor/migan_pipeline_v2.onnx
test -s python/lib/python3.12/site-packages/cv2.so
test ! -d python/lib/python3.12/site-packages/cv2
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp Info.plist "$app/Contents/"
xcrun clang -arch x86_64 -mmacosx-version-min=15.0 -Os launcher.c -o "$app/Contents/MacOS/XiaofanPDF"
python/bin/python3.12 -IB - <<'PY'
from pathlib import Path as P
from PIL import Image
import shutil
r=P('Xiaofan PDF Editor.app/Contents/Resources')
qt={'QtCore','QtGui','QtWidgets','QtPrintSupport','QtNetwork','QtSvg','QtDBus','QtOpenGL'}
def exclude(folder,names):
 skip=set(shutil.ignore_patterns('__pycache__','.DS_Store','*.pyc','*.pyo')(folder,names))
 path=P(folder).as_posix()
 if path.endswith('/site-packages/PySide6'):
  skip.update(n for n in names if n.startswith('Qt') and n!='Qt' and n.split('.')[0] not in qt or n.startswith('libpyside6qml'))
  skip.update({'lrelease','qmlformat','qmllint','qmlls','svgtoqml','scripts','glue','doc','typesystems'})
 elif path.endswith('/PySide6/Qt/lib'):
  skip.update(n for n in names if n.endswith('.framework') and n.split('.')[0] not in qt)
 elif path.endswith('/PySide6/Qt'):skip.update({'libexec','metatypes'})
 elif path.endswith('/PySide6/Qt/plugins'):skip.update({'designer','platforminputcontexts','qmltooling','sqldrivers'})
 elif path.endswith('/Qt/plugins/imageformats'):skip.add('libqpdf.dylib')
 return skip
for src in ['python','editor']:
 shutil.copytree(src,r/src,symlinks=True,ignore=exclude)
Image.open('editor/logo.ico').convert('RGBA').save(r/'Xiaofan.icns',format='ICNS')
for lang,n in [('zh-Hans','小范 PDF 编辑器'),('zh-Hant','小范 PDF 編輯器')]:
 d=r/(lang+'.lproj');d.mkdir()
 (d/'InfoPlist.strings').write_text('CFBundleDisplayName = "'+n+'";',encoding='utf-16')
PY
codesign --force --sign - --timestamp=none "$app"
codesign --verify --strict "$app"
"$app/Contents/MacOS/XiaofanPDF" --verify-install
"$app/Contents/MacOS/XiaofanPDF" --mac-check
QT_QPA_PLATFORM=offscreen "$app/Contents/MacOS/XiaofanPDF" --qt-link-test 6.8.3
mkdir dmg-root
ditto "$app" "dmg-root/Xiaofan PDF Editor.app"
ln -s /Applications dmg-root/Applications
cp RELEASE-macOS-x86_64.md dmg-root/
hdiutil create -fs HFS+ -format UDZO -volname 'Xiaofan PDF 1.9.0' -srcfolder dmg-root Xiaofan-PDF-Editor-1.9.0-macOS-x86_64.dmg
hdiutil verify Xiaofan-PDF-Editor-1.9.0-macOS-x86_64.dmg
