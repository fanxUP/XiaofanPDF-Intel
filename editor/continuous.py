"""Continuous document canvas. Only visible sheets keep their rendered bitmaps.

Rendering is progressive: scrolling/zooming shows a cheaper preview from the
instant cache and a short idle timer replaces it with the full-resolution
bitmap.  Finished bitmaps live in a small per-window LRU so revisiting a page
or zoom step does not decode it again.  A background window defers high
resolution work until it is activated.
"""
from bisect import bisect_right
from collections import OrderedDict
from design import *
from engine import render
from scan_edit import targets


class Canvas(QWidget):
    CACHE_LIMIT = 64 * 1024 * 1024

    def __init__(self, w, cls):
        super().__init__()
        self.w = w
        self.cls = cls
        self.pages = []
        self.papers = {}
        self.tops = []
        self.busy = False
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet('Canvas{background:#e6e9f1}')
        self.scroll = w.area.verticalScrollBar()
        self.scroll.setSingleStep(48)
        self.scroll.valueChanged.connect(self.scrolled)
        self.scrollTimer = QTimer(self)
        self.scrollTimer.setSingleShot(True)
        self.scrollTimer.timeout.connect(self.scroll_draw)
        self.hq = QTimer(self)
        self.hq.setSingleShot(True)
        self.hq.timeout.connect(self.refine)
        self.prefetch_timer = QTimer(self)
        self.prefetch_timer.setSingleShot(True)
        self.prefetch_timer.timeout.connect(self.prefetch)
        self.cache = OrderedDict()
        self.cache_bytes = 0
        self.z = 1

    # ------------------------------------------------------------------
    # Bitmap cache
    # ------------------------------------------------------------------
    @staticmethod
    def _pixbytes(pix):
        return max(0, pix.width()) * max(0, pix.height()) * 4

    def cache_get(self, page, width):
        key = (id(page), width)
        entry = self.cache.get(key)
        if entry is None:
            return None
        if entry[0] is not page:
            self.cache.pop(key, None)
            self.cache_bytes -= self._pixbytes(entry[1])
            return None
        self.cache.move_to_end(key)
        return entry

    def cache_put(self, page, width, pix, high):
        key = (id(page), width)
        old = self.cache.pop(key, None)
        if old is not None:
            self.cache_bytes -= self._pixbytes(old[1])
        self.cache[key] = (page, pix, high)
        self.cache_bytes += self._pixbytes(pix)
        while self.cache and self.cache_bytes > self.CACHE_LIMIT:
            _, entry = self.cache.popitem(last=False)
            self.cache_bytes -= self._pixbytes(entry[1])

    def prune_cache(self, pages):
        alive = {id(p) for p in pages}
        for key in list(self.cache):
            if key[0] not in alive:
                entry = self.cache.pop(key)
                self.cache_bytes -= self._pixbytes(entry[1])

    def _apply(self, paper, entry, width):
        page, pix, high = entry
        paper.setPixmap(pix)
        paper.key = page
        paper.resolution = width
        paper.hq = high

    def _render_into(self, paper, page, width, sx, high):
        factor = sx * max(1.25, self.devicePixelRatioF())
        if not high:
            factor *= 0.55
        im = render(page, factor)
        pix = QPixmap.fromImage(im.toqimage())
        pix.setDevicePixelRatio(im.width / max(1, width))
        self._apply(paper, (page, pix, high), width)
        self.cache_put(page, width, pix, high)

    # ------------------------------------------------------------------
    # Layout
    # ------------------------------------------------------------------
    def at(self, y):
        return max(0, min(len(self.pages) - 1, bisect_right(self.tops, y) - 1))

    def reset(self, pages, z=None, jump=None, preview=False):
        w = self.w
        self.busy = True
        try:
            self.prefetch_timer.stop()
            old = self.scroll.value()
            ratio = 0
            if self.tops and w.idx < len(self.tops):
                ratio = (old - self.tops[w.idx]) / self.z
            self.pages = pages
            if z is not None:
                self.z = z
            self.prune_cache(pages)
            self.sizes = []
            self.tops = []
            y = 19
            wid = 0
            for pg in pages:
                a, b = pg.size()
                s = min(self.z, 6000 / max(a, b))
                width = max(1, round(a * s))
                height = max(1, round(b * s))
                self.sizes.append((width, height, width / a, height / b))
                self.tops.append(y)
                y += height + 20
                wid = max(width, wid)
            self.setFixedSize(wid + 36, y)
            self.scroll.setSingleStep(50)
            if jump is not None:
                self.scroll.setValue(self.tops[jump] - 19)
            elif z is not None:
                self.scroll.setValue(round(self.tops[w.idx] + ratio * self.z))
            self.draw(preview=preview)
            if preview:
                self.schedule_hq()
        finally:
            self.busy = False

    def scrolled(self, v):
        if self.busy or self.w.preserve_view or not self.pages or not self.w.pages:
            return
        w = self.w
        idx = self.at(v + w.area.viewport().height() * .42)
        if not w.inline and idx != w.idx and idx < len(w.pages):
            self.activate(idx)
        elif w.inline:
            w.num.setText(str(idx + 1))
            w.list.blockSignals(True)
            w.list.setCurrentRow(idx)
            w.list.blockSignals(False)
        self.scrollTimer.start(12)

    def scroll_draw(self):
        if not self.pages or not self.w.pages:
            return
        self.prefetch_timer.stop()
        self.draw(preview=True)
        self.schedule_hq()

    def schedule_hq(self, delay=150):
        if not self.pages:
            return
        self.hq.start(delay)

    def refine(self):
        if not self.pages or not self.w.pages:
            return
        active = QApplication.activeWindow()
        # Never spend CPU on crisp pages in an unfocused window.  The window
        # activation event calls wake() so the preview is refined immediately
        # when the user returns to it.
        if active is not None and active is not self.w and self.w.isVisible():
            return
        self.draw(preview=False)
        self.hq.stop()
        self.prefetch_timer.start(450)

    def prefetch(self):
        """Warm the previous/next page at the current zoom while idle."""
        if not self.pages or not self.w.pages:
            return
        active = QApplication.activeWindow()
        if active is not None and active is not self.w and self.w.isVisible():
            return
        w = self.w
        for i in (w.idx - 1, w.idx + 1):
            if not 0 <= i < len(self.pages):
                continue
            page, width, _, sx, _ = self.pages[i], *self.sizes[i]
            entry = self.cache_get(page, width)
            if entry is not None and entry[2]:
                continue
            factor = sx * max(1.25, self.devicePixelRatioF())
            im = render(page, factor)
            pix = QPixmap.fromImage(im.toqimage())
            pix.setDevicePixelRatio(im.width / max(1, width))
            self.cache_put(page, width, pix, True)

    def wake(self):
        if not self.pages:
            return
        if any(not getattr(p, 'hq', False) for p in self.papers.values()):
            self.schedule_hq(0)

    def activate(self, i):
        w = self.w
        if w.idx == i and w.paper is self.papers.get(i):
            return
        if not (0 <= i < len(w.pages)):
            return
        if w.paper:
            w.paper.select(-1)
            w.paper.targets = []
            w.paper.hover = None
        w.idx = i
        w.paper = self.ensure(i, preview=True)
        w.num.setText(str(i + 1))
        w.list.blockSignals(True)
        w.list.setCurrentRow(i)
        w.list.blockSignals(False)
        if w.mode == 'grid':
            w.gridtools.refresh()
        if w.mode == 'original':
            w.paper.targets = targets(w.page())
        w.scanner.schedule()
        w.paper.update()
        self.schedule_hq()

    def ensure(self, i, preview=False):
        w = self.w
        if i not in self.papers:
            paper = self.cls(w)
            paper.setParent(self)
            paper.index = i
            paper.setStyleSheet('background:white')
            paper.key = None
            paper.hq = False
            paper.resolution = 0
            self.papers[i] = paper
        paper = self.papers[i]
        a, b, sx, sy = self.sizes[i]
        paper.sx = sx
        paper.sy = sy
        paper.setGeometry((self.width() - a) // 2, self.tops[i], a, b)
        page = self.pages[i]
        current_high = (paper.key is page and paper.resolution == a
                        and getattr(paper, 'hq', False))
        if current_high:
            paper.show()
            return paper
        entry = self.cache_get(page, a)
        if preview:
            if entry is not None:
                self._apply(paper, entry, a)
            else:
                self._render_into(paper, page, a, sx, high=False)
        else:
            if entry is not None and entry[2]:
                self._apply(paper, entry, a)
            else:
                self._render_into(paper, page, a, sx, high=True)
        paper.show()
        return paper

    def draw(self, preview=False):
        if not self.pages or not self.w.pages:
            return
        w = self.w
        top = self.scroll.value()
        h = w.area.viewport().height()
        first = self.at(max(0, top - 80))
        last = self.at(top + h + 80)
        needed = set(range(first, last + 1)) | {w.idx}
        for i in tuple(self.papers):
            if i not in needed:
                paper = self.papers.pop(i)
                paper.hide()
                paper.deleteLater()
        for i in sorted(needed):
            if i < len(self.pages):
                self.ensure(i, preview=preview)
        if w.idx in self.papers:
            w.paper = self.papers[w.idx]
            if w.idx >= len(self.pages) and w.inline:
                # A continuation being edited can disappear after deletion.
                # Keep the input widget alive, outside the remaining sheets.
                w.paper.move(w.paper.x(), self.height() + 10)

    def clear(self):
        self.scrollTimer.stop()
        self.hq.stop()
        self.prefetch_timer.stop()
        self.pages = []
        self.tops = []
        for p in self.papers.values():
            p.hide()
            p.deleteLater()
        self.papers.clear()
        self.cache.clear()
        self.cache_bytes = 0
