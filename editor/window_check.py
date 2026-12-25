"""Local QA for independent document windows (app.py --window-test)."""
from pathlib import Path
import tempfile
import traceback

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

import engine
import languages
import json


def check(app, window):
    errors = []

    def fail(t, v, tb):
        traceback.print_exception(t, v, tb)
        errors.append(t)

    import sys
    old_hook = sys.excepthook
    sys.excepthook = fail
    try:
        with tempfile.TemporaryDirectory(prefix='XFWindows-') as tmp:
            tmp = Path(tmp)
            a = tmp / 'xf-window-a.pdf'
            b = tmp / 'xf-window-b.pdf'
            a.write_bytes(engine.demo())
            b.write_bytes(engine.demo())

            home = window(light=True)
            docs = home.documents
            docs.activate(home)
            docs.home = home
            docs.set_resume(False)
            assert docs.windows == [home] and len(home.pages) == 0

            # Home stays open; each open creates its own top-level window.
            assert home.open_files([a]) and len(docs.windows) == 2
            doc_a = docs.current()
            assert doc_a is not home and doc_a.isWindow() and doc_a.pages
            assert home.pages == [] and app.mainWin is doc_a
            assert home.open_files([b]) and len(docs.windows) == 3
            doc_b = docs.current()
            assert doc_b not in (home, doc_a) and doc_b.isWindow() and doc_b.pages
            tops = [x for x in app.topLevelWidgets() if isinstance(x, window)]
            assert len(tops) == 3 and all(x.isWindow() for x in tops)

            # “返回首页” raises the existing home window; it never replaces
            # or closes the document window.
            doc_a.back()
            app.processEvents()
            assert app.mainWin is home and doc_a in docs.windows and doc_a.pages
            docs.activate(doc_a)

            # Clicking another native window makes it the current window.
            doc_b.raise_()
            doc_b.activateWindow()
            app.processEvents()
            assert docs.current() is doc_b and app.mainWin is doc_b
            docs.activate(doc_a)

            # Reopening an already open path raises that window, no duplicate.
            assert doc_a.open_files([a]) and len(docs.windows) == 3
            assert docs.current() is doc_a and app.mainWin is doc_a

            # Per-window titles and dirty marker.
            doc_a.dirty = True
            docs.sync()
            assert doc_a.windowTitle().startswith('● ') and 'xf-window-a' in doc_a.windowTitle()
            doc_a.dirty = False
            docs.sync()
            assert not doc_a.windowTitle().startswith('● ')

            # Resizing one document window must not move/resize another.
            doc_a.setMinimumSize(700, 500)
            doc_a.resize(760, 610)
            app.processEvents()
            before = doc_b.geometry()
            doc_a.resize(740, 600)
            app.processEvents()
            assert doc_b.geometry() == before

            # Closing one document leaves the others alone and is reopenable.
            doc_b.close()
            app.processEvents()
            assert doc_b not in docs.windows and doc_a in docs.windows and home in docs.windows
            assert doc_a.pages and home.pages == []
            assert docs.current() is not None and docs.current() in docs.windows
            assert any(p is not None and Path(p).resolve() == b.resolve()
                       for p, *_ in docs.closed)
            count = len(docs.windows)
            docs.reopen()
            app.processEvents()
            assert len(docs.windows) == count + 1
            reopened = docs.current()
            assert 'xf-window-b' in reopened.windowTitle() and reopened.pages

            # Closing the home window keeps documents open; asking for home
            # again creates a fresh independent window instead of reusing one.
            home.close()
            app.processEvents()
            assert docs.home is None and doc_a in docs.windows and reopened in docs.windows
            new_home = docs.show_home(doc_a)
            app.processEvents()
            assert new_home is docs.home and new_home.isWindow() and app.mainWin is new_home
            assert doc_a.pages and reopened.pages
            docs.activate(doc_a)
            doc_a.fill_window_menu()
            texts = [x.text() for x in doc_a.window_menu.actions()]
            assert any('xf-window' in t for t in texts) and any('首页' in t for t in texts)

            # Window menu and the private per-window list stay in sync.
            assert set(docs.windows) == {new_home, doc_a, reopened}
            assert all(x.peers is docs.windows for x in docs.windows)

            # The v2 session stores each window separately (path, view and
            # native geometry).  A quick round-trip of the persisted JSON.
            docs.set_resume(True)
            docs.save_session(reopened)
            state = json.loads(languages.settings().value('startup/windows-v2', ''))
            assert len(state['docs']) == 2
            assert state['home'] and state['home']['geometry']
            assert all(d['geometry'] and d['path'] and 'zoom' in d for d in state['docs'])
            assert any(d['active'] for d in state['docs'])
            docs.set_resume(False)
            assert not languages.settings().value('startup/windows-v2', '')

            # Cmd+Q path: dirty check can cancel all quitting, and a clean
            # request really closes every window.  Only ask for this document.
            original = QMessageBox.question
            try:
                QMessageBox.question = lambda *args, **kwargs: QMessageBox.Cancel
                doc_a.dirty = True
                assert docs.request_quit() is False and not docs.quitting
                assert doc_a in docs.windows and len(docs.windows) == 3
            finally:
                QMessageBox.question = original
            doc_a.dirty = False
            assert docs.request_quit() is True
            app.processEvents()
            assert docs.quitting and docs.windows == []
            return 0 if not errors else 1
    except Exception:
        traceback.print_exc()
        return 1
    finally:
        sys.excepthook = old_hook
