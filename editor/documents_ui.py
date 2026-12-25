"""Independent document windows.

There is no tab container.  Every document (and the home page) is its own
top-level window.  ``Documents`` owns the small amount of shared state:
which windows exist, which one was active, the reopen-closed list and the
session that remembers window geometry.  The editor itself was always
per-Window, so it can be moved to a real window without changing the page
model or the editing tools.
"""
from pathlib import Path
import json
import math

import languages
from recent_files import History, position, seek
from languages import ui_text
from PySide6.QtCore import QObject, Qt, QEvent, QTimer, QByteArray
from PySide6.QtWidgets import QApplication


class Documents(QObject):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.windows = []
        self.home = None
        self.approved = set()
        self.closed = []
        self.history = History()
        self.resume = languages.settings().value('startup/resume', False, type=bool)
        self.quitting = False
        app.installEventFilter(self)

    # Optional AI sync/offline/backup managers are only needed when the user
    # opens an AI feature.  Keep the home start-up free of those imports.
    @property
    def folder_sync(self):
        if not hasattr(self, '_folder_sync'):
            from ai_folders import Sync
            self._folder_sync = Sync(self)
        return self._folder_sync

    @property
    def offline(self):
        if not hasattr(self, '_offline'):
            from ai_offline import Manager
            self._offline = Manager(self)
        return self._offline

    @property
    def backups(self):
        if not hasattr(self, '_backups'):
            from ai_versions import Scheduler
            self._backups = Scheduler(self)
        return self._backups

    # ------------------------------------------------------------------
    # Window set and current window
    # ------------------------------------------------------------------
    def eventFilter(self, obj, event):
        if event.type() == QEvent.WindowActivate and getattr(obj, 'documents', None) is self:
            if obj in self.windows:
                self.app.mainWin = obj
        return False

    def current(self):
        """The window that should own an open/parent operation right now."""
        w = getattr(self.app, 'mainWin', None)
        if w in self.windows:
            return w
        active = self.app.activeWindow()
        if active in self.windows:
            return active
        return self.windows[-1] if self.windows else None

    def register(self, w):
        if w not in self.windows:
            self.windows.append(w)
        w.base_title = w.windowTitle()
        w.setAttribute(Qt.WA_DeleteOnClose)
        w.peers = self.windows
        self.place(w)
        self.sync()

    def place(self, w):
        """Cascade a new window near the current one instead of at (0,0)."""
        if getattr(w, '_geometry_restored', False):
            return
        base = self.current()
        if base is w or base is None:
            return
        try:
            g = base.frameGeometry()
            s = base.screen().availableGeometry()
            width = min(w.width(), max(640, s.width() - 40))
            height = min(w.height(), max(480, s.height() - 40))
            x = min(max(s.left(), g.x() + 28), s.right() - width + 1)
            y = min(max(s.top(), g.y() + 28), s.bottom() - height + 1)
            w.move(x, y)
        except (AttributeError, RuntimeError, TypeError):
            pass

    def activate(self, w):
        if w is None or w not in self.windows:
            return None
        previous = self.current()
        if previous is not None and previous is not w and previous in self.windows:
            self.history.update(previous)
        self.app.mainWin = w
        if w.isMinimized():
            w.showNormal()
        if not w.isVisible():
            w.show()
        w.raise_()
        w.activateWindow()
        self.sync()
        return w

    def sync(self):
        for v in list(self.windows):
            if v not in self.windows:
                continue
            v.peers = self.windows
            if v.pages:
                name = ('● ' if v.dirty else '') + v.filename
                title = name + '  —  ' + v.base_title
            else:
                title = v.base_title
            if v.windowTitle() != title:
                v.setWindowTitle(title)

    # ------------------------------------------------------------------
    # Resizable home page
    # ------------------------------------------------------------------
    def show_home(self, owner=None):
        if self.home is not None and self.home in self.windows:
            return self.activate(self.home)
        owner = owner or self.current()
        if owner is None:
            return None
        home = type(owner)(light=True)
        if owner.testAttribute(Qt.WA_DontShowOnScreen):
            home.setAttribute(Qt.WA_DontShowOnScreen)
        self.home = home
        return self.activate(home)

    def replace_home(self, owner):
        """Owner has just loaded a document in place (tutorial/import).

        The old Window was the home page; once it contains a document it is
        simply a document window.  A fresh home is created lazily by
        show_home() the next time the user asks for it.
        """
        if self.home is owner:
            self.home = None
            self.sync()

    # ------------------------------------------------------------------
    # Session
    # ------------------------------------------------------------------
    def set_resume(self, index):
        self.resume = bool(index)
        settings = languages.settings()
        settings.setValue('startup/resume', self.resume)
        if not self.resume:
            settings.remove('startup/tabs')
            settings.remove('startup/windows-v2')
        for w in self.windows:
            if hasattr(w, 'startup'):
                w.startup.setCurrentIndex(int(self.resume))

    @staticmethod
    def _geometry(w):
        try:
            return bytes(w.saveGeometry()).hex()
        except (AttributeError, RuntimeError, TypeError):
            return ''

    @staticmethod
    def _restore_geometry(w, value):
        if not isinstance(value, str) or not value:
            return False
        try:
            ok = w.restoreGeometry(QByteArray(bytes.fromhex(value)))
        except (ValueError, TypeError, RuntimeError):
            return False
        w._geometry_restored = bool(ok)
        return bool(ok)

    def save_session(self, active=None):
        if not self.resume:
            return
        if active is None:
            active = self.current()
        docs = []
        for w in self.windows:
            path = getattr(w, 'reopen_path', None)
            if not w.pages or not path or Path(path).suffix.lower() != '.pdf':
                continue
            docs.append(dict(path=str(path), active=w is active,
                             geometry=self._geometry(w), **position(w)))
        home = None
        if self.home is not None and self.home in self.windows:
            home = dict(geometry=self._geometry(self.home), active=self.home is active)
        settings = languages.settings()
        settings.setValue('startup/windows-v2', json.dumps(
            dict(version=2, docs=docs, home=home), ensure_ascii=False))
        # Keep the v1 tab list for users who temporarily roll back to an
        # older Intel build.  The new build reads windows-v2 first.
        tabs = [dict(path=d['path'], active=d['active'], page=d['page'],
                     zoom=d['zoom'], y=d['y'], x=d['x']) for d in docs]
        settings.setValue('startup/tabs', json.dumps(
            dict(home=home is not None, home_active=bool(home and home.get('active')),
                 tabs=tabs), ensure_ascii=False))
        settings.sync()

    def _session_state(self):
        settings = languages.settings()
        try:
            raw = settings.value('startup/windows-v2', '')
            if raw:
                state = json.loads(raw)
                if isinstance(state, dict) and isinstance(state.get('docs'), list):
                    home = state.get('home')
                    if not isinstance(home, dict):
                        home = None
                    return state['docs'], home
        except (ValueError, TypeError):
            pass
        try:
            state = json.loads(settings.value('startup/tabs', '{}'))
            if isinstance(state, dict) and isinstance(state.get('tabs'), list):
                home = {'active': bool(state.get('home_active', False))} if state.get('home') else None
                return state['tabs'], home
        except (ValueError, TypeError):
            pass
        return [], None

    def restore(self, owner):
        if not self.resume:
            return False
        docs, home = self._session_state()
        if not docs and home is None:
            return False
        self.history.restoring = True
        try:
            if not docs:
                # Only the home page was open.  Keep its size/position, but
                # still let the normal first-run/onboarding check run.
                self.home = owner
                self._restore_geometry(owner, home.get('geometry', ''))
                return False
            return self._restore_windows(owner, docs, home)
        finally:
            self.history.restoring = False

    def _restore_windows(self, owner, items, home_state):
        valid = []
        seen = set()
        for item in items:
            if not isinstance(item, dict):
                continue
            try:
                path = Path(item['path'])
                page = int(item['page'])
                zoom, y, x = map(float, (item['zoom'], item['y'], item['x']))
                if not all(map(math.isfinite, (zoom, y, x))) or not 0 <= zoom <= 6000:
                    continue
                if not path.is_absolute() or path.suffix.lower() != '.pdf' or path in seen:
                    continue
            except (ValueError, TypeError, KeyError, OSError, OverflowError, RuntimeError):
                continue
            seen.add(path)
            valid.append((item, path, page, zoom, y, x))
        if not valid:
            return False

        home_restored = home_state is not None
        if home_restored:
            self.home = owner
            self._restore_geometry(owner, home_state.get('geometry', ''))
        else:
            self.home = None

        loaded = []
        active = None
        owner_used = False
        for item, path, page, zoom, y, x in valid:
            if home_state is None and not owner_used and not owner.pages and owner in self.windows:
                target = owner
                owner_used = True
            else:
                target = type(owner)(document_only=True, light=True)
            if item.get('geometry'):
                self._restore_geometry(target, item.get('geometry'))
            target._shown_reader = False
            if not target.isVisible():
                target.show()
            ok = target.load([path], reading=True)
            if not ok:
                if target is not owner:
                    self.approved.add(target)
                    try:
                        target.close()
                    finally:
                        self.approved.discard(target)
                continue
            try:
                seek(target, page, zoom, y, x)
            except (ValueError, IndexError, AttributeError, TypeError):
                pass
            loaded.append(target)
            if item.get('active'):
                active = target

        if not loaded:
            if home_restored:
                self.activate(owner)
            return False
        # A session saved without a home page was started from a file.  If
        # its first document failed to load, the empty placeholder should not
        # survive next to the successfully restored documents.
        if home_state is None and owner not in loaded and owner in self.windows:
            self.approved.add(owner)
            try:
                owner.close()
            finally:
                self.approved.discard(owner)
        if home_restored and isinstance(home_state, dict) and home_state.get('active'):
            self.activate(owner)
        elif active is not None:
            self.activate(active)
        elif home_restored:
            self.activate(loaded[0])
        else:
            self.activate(loaded[0])
        return True

    # ------------------------------------------------------------------
    # Open / close
    # ------------------------------------------------------------------
    def open(self, owner, paths, approved=None):
        success = False
        if owner is None:
            owner = self.current()
        if owner is None:
            return False
        for path in paths:
            key = Path(path).resolve()
            found = next((v for v in self.windows
                          if v.pages and getattr(v, 'reopen_path', None) == key), None)
            if found:
                self.activate(found)
                if not self.history.restoring:
                    self.history.opened(found)
                success = True
                continue
            reuse = owner if (not owner.pages and owner is not self.home) else None
            target = reuse if reuse is not None else type(owner)(document_only=True, light=True)
            self.activate(target)
            target._shown_reader = False
            if target.load([path], reading=True, approved=approved):
                success = True
            else:
                if target._shown_reader:
                    success = True
                if target is not owner:
                    target.close()
        return success

    def open_external(self, paths, approved=None):
        owner = self.current()
        if owner is None:
            return False
        if all(Path(p).suffix.lower() == '.pdf' for p in paths):
            return self.open(owner, paths, approved=approved)
        # Images and Office documents keep their existing conversion dialogs;
        # only the PDF window opening path lives in Documents.
        return owner.open_files(paths)

    def reopen(self):
        if not self.closed:
            return
        path, index, page, zoom = self.closed.pop()
        owner = self.current()
        if path is None:
            self.show_home(owner)
            return
        before = list(self.windows)
        if not self.open(owner, [path]):
            self.sync()
            return
        w = next((v for v in self.windows if v not in before), None)
        if w is None:
            return
        w.zoom = zoom
        w.go(page)

    def remove(self, w):
        if w not in self.windows:
            return
        self.history.update(w)
        index = self.windows.index(w)
        path = getattr(w, 'reopen_path', None)
        last = len(self.windows) == 1
        if not self.quitting and last:
            # A normal "close last window" is also a quit.  Persist before the
            # last document disappears from the window list.
            self.save_session(w)
        if not self.quitting and (w is self.home or (path and Path(path).suffix.lower() == '.pdf')):
            self.closed.append((path, index, w.idx, w.zoom))
            del self.closed[:-20]
        if w is self.home:
            self.home = None
        active_before = self.app.activeWindow()
        self.windows.remove(w)
        if self.quitting:
            return
        if not self.windows:
            QTimer.singleShot(0, self.app.quit)
            return
        if active_before in self.windows and active_before is not w:
            if self.app.mainWin is w:
                self.app.mainWin = active_before
            self.sync()
        else:
            self.activate(self.windows[min(index, len(self.windows) - 1)])

    # ------------------------------------------------------------------
    # Application quit
    # ------------------------------------------------------------------
    def request_quit(self):
        """Ask every dirty document, then close all windows and quit.

        Called both from our File > Quit action and from the application
        Quit event, so Cmd+Q and closing the last window behave the same.
        """
        if self.quitting:
            return True
        if getattr(self, '_quit_asking', False):
            return False
        self._quit_asking = True
        try:
            for w in list(self.windows):
                if getattr(w, 'dirty', False) or getattr(w, 'inline', None) or getattr(w, 'draft', None):
                    self.activate(w)
                    try:
                        if not w.ok():
                            return False
                    except RuntimeError:
                        continue
        finally:
            self._quit_asking = False
        self.save_session(self.current())
        self.quitting = True
        for w in list(self.windows):
            w.close()
        QTimer.singleShot(0, self.app.quit)
        return True

    def raise_all(self):
        for w in self.windows:
            if w.isMinimized():
                w.showNormal()
            w.raise_()
        active = self.current()
        if active is not None:
            active.activateWindow()
