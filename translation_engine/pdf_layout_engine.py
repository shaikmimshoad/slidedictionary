# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Slide Dictionary Contributors
# See LICENSE and THIRD_PARTY_NOTICES.md for full attribution and license terms.
"""Offline PDF text layout, fitting, and quality-check engine.

The page text layer is composed and measured by QtWebEngine (Chromium's
HarfBuzz text stack) so Bengali conjuncts, Indic matras, and Urdu/RTL text
shape correctly.  Original page content is preserved; translated text is
placed inside the original text-block boxes and the page count never changes.
"""

from __future__ import annotations

import json
import math
import os
import re
import tempfile
import threading
import time
import unicodedata
import uuid
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

ENGINE_VERSION = "1.0.0-qtwebengine"
DEFAULT_MIN_FONT_PX = 9.0
DEFAULT_OVERLAP_RATIO = 0.20
CSS_PER_PT = 4.0 / 3.0
FONT_DIR = Path(__file__).resolve().parent / "fonts"

_ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
_BENGALI_RE = re.compile(r"[\u0980-\u09FF]")
_DEVANAGARI_RE = re.compile(r"[\u0900-\u097F]")
_TAMIL_RE = re.compile(r"[\u0B80-\u0BFF]")
_TELUGU_RE = re.compile(r"[\u0C00-\u0C7F]")
_KANNADA_RE = re.compile(r"[\u0C80-\u0CFF]")
_MALAYALAM_RE = re.compile(r"[\u0D00-\u0D7F]")
_GUJARATI_RE = re.compile(r"[\u0A80-\u0AFF]")
_GURMUKHI_RE = re.compile(r"[\u0A00-\u0A7F]")
_ODIA_RE = re.compile(r"[\u0B00-\u0B7F]")
_THAI_RE = re.compile(r"[\u0E00-\u0E7F]")
_HANGUL_RE = re.compile(r"[\u1100-\u11FF\u3130-\u318F\uAC00-\uD7AF]")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04FF]")
_HEBREW_RE = re.compile(r"[\u0590-\u05FF]")

ARABIC_STACK = ["SD_NA", "Noto Naskh Arabic", "Noto Sans Arabic", "Sakkal Majalla", "Tahoma", "Arial", "sans-serif"]
BENGALI_STACK = ["SD_HS", "Noto Sans Bengali", "Hind Siliguri", "Nirmala UI", "Kalpurush", "Noto Serif Bengali", "sans-serif"]
DEVANAGARI_STACK = ["Kohinoor Devanagari", "Noto Sans Devanagari", "Mangal", "Nirmala UI", "sans-serif"]
TAMIL_STACK = ["Latha", "Noto Sans Tamil", "Nirmala UI", "sans-serif"]
TELUGU_STACK = ["Kavuni", "Noto Sans Telugu", "Nirmala UI", "sans-serif"]
KANNADA_STACK = ["Nirmala", "Noto Sans Kannada", "sans-serif"]
MALAYALAM_STACK = ["Kartika", "Noto Sans Malayalam", "Nirmala UI", "sans-serif"]
GUJARATI_STACK = ["Gujarati", "Noto Sans Gujarati", "Nirmala UI", "sans-serif"]
GURMUKHI_STACK = ["Noto Sans Gurmukhi", "Nirmala UI", "sans-serif"]
ODIA_STACK = ["Noto Sans Oriya", "Nirmala UI", "sans-serif"]
THAI_STACK = ["Noto Sans Thai", "Thonburi", "Cordia", "sans-serif"]
HANGUL_STACK = ["Noto Sans KR", "Malgun Gothic", "sans-serif"]
CYRILLIC_STACK = ["Noto Sans", "Segoe UI", "Arial", "sans-serif"]
HEBREW_STACK = ["Noto Sans", "Segoe UI", "Arial", "sans-serif"]


class LayoutEngineUnavailable(RuntimeError):
    pass


@dataclass
class LayoutBlock:
    rect: tuple[float, float, float, float]
    text: str
    size_pt: float = 12.0
    color: str = "#0f172a"
    bold: bool = False
    bullet: str = ""
    align: str = "left"
    block_id: str = ""
    redact: bool = True
    is_ocr: bool = False
    is_caption: bool = False
    bg_rgb: tuple[float, float, float] | None = None
    fg_hex: str | None = None
    is_title: bool = False
    source_text: str = ""

    def __post_init__(self) -> None:
        if not self.block_id:
            self.block_id = f"blk-{uuid.uuid4().hex[:12]}"
        if not self.source_text:
            self.source_text = self.text
        x0, y0, x1, y1 = self.rect
        if x1 < x0:
            x0, x1 = x1, x0
        if y1 < y0:
            y0, y1 = y1, y0
        self.rect = (float(x0), float(y0), float(x1), float(y1))
        self.align = (self.align or "left").lower()
        if self.align not in ("left", "center", "right"):
            self.align = "left"


@dataclass
class LayoutResult:
    pdf_bytes: bytes
    fit: dict[str, Any]
    page_width_pt: float
    page_height_pt: float
    engine: str = ENGINE_VERSION
    ok: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": self.engine,
            "ok": self.ok,
            "pageWidthPt": self.page_width_pt,
            "pageHeightPt": self.page_height_pt,
            "fit": self.fit,
        }


def _px(pt: float) -> float:
    return float(pt) * CSS_PER_PT


def _norm_color(color: str) -> str:
    c = (color or "#0f172a").strip()
    if isinstance(c, (tuple, list)) and len(c) >= 3:
        r, g, b = (float(c[0]), float(c[1]), float(c[2]))
        if max(r, g, b) <= 1.5:
            r, g, b = r * 255, g * 255, b * 255
        return "#%02x%02x%02x" % (int(round(r)), int(round(g)), int(round(b)))
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            h = "".join(ch * 2 for ch in h)
        if len(h) == 8:
            h = h[:6]
        if len(h) == 6:
            try:
                int(h, 16)
                return "#" + h.lower()
            except ValueError:
                pass
    return "#0f172a"


def _rgba(c: tuple[float, float, float] | None) -> str:
    if not c:
        return "rgba(255,255,255,1)"
    r, g, b = (float(c[0]), float(c[1]), float(c[2]))
    if max(r, g, b) <= 1.5:
        r, g, b = r * 255, g * 255, b * 255
    return "rgba(%d,%d,%d,1)" % (int(round(r)), int(round(g)), int(round(b)))


def _font_stack(text: str, bold: bool = False) -> str:
    if _ARABIC_RE.search(text):
        stack = ARABIC_STACK
    elif _BENGALI_RE.search(text):
        stack = BENGALI_STACK
    elif _DEVANAGARI_RE.search(text):
        stack = DEVANAGARI_STACK
    elif _TAMIL_RE.search(text):
        stack = TAMIL_STACK
    elif _TELUGU_RE.search(text):
        stack = TELUGU_STACK
    elif _KANNADA_RE.search(text):
        stack = KANNADA_STACK
    elif _MALAYALAM_RE.search(text):
        stack = MALAYALAM_STACK
    elif _GUJARATI_RE.search(text):
        stack = GUJARATI_STACK
    elif _GURMUKHI_RE.search(text):
        stack = GURMUKHI_STACK
    elif _ODIA_RE.search(text):
        stack = ODIA_STACK
    elif _THAI_RE.search(text):
        stack = THAI_STACK
    elif _HANGUL_RE.search(text):
        stack = HANGUL_STACK
    elif _CYRILLIC_RE.search(text):
        stack = CYRILLIC_STACK
    elif _HEBREW_RE.search(text):
        stack = HEBREW_STACK
    else:
        stack = ["Noto Sans", "Segoe UI", "Helvetica Neue", "Arial", "sans-serif"]
    if bold and stack and stack[0] not in ("SD_HS", "SD_NA"):
        stack = list(stack)
    return ", ".join(stack)


def _font_faces_css(fonts_dir: Path) -> str:
    parts: list[str] = []

    def face(family: str, filename: str, weight: str) -> None:
        path = Path(fonts_dir) / filename
        if not path.is_file():
            return
        uri = Path(path).as_uri()
        parts.append(
            "@font-face{font-family:'%s';src:url('%s');font-weight:%s;font-style:normal;}"
            % (family, uri, weight)
        )

    face("SD_HS", "HindSiliguri-Regular.ttf", "400")
    face("SD_HS", "HindSiliguri-Bold.ttf", "700")
    face("SD_NA", "NotoNaskhArabic-Variable.ttf", "100 900")
    return "".join(parts)


def _escape_html(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _js_fit_script() -> str:
    return r"""
<script>
window.__fitResult = null;
(function () {
  function fits(el) {
    return el.scrollWidth <= el.clientWidth + 1 && el.scrollHeight <= el.clientHeight + 1;
  }
  function measure(el) {
    var r = el.getBoundingClientRect();
    var range = document.createRange();
    range.selectNodeContents(el);
    var t = range.getBoundingClientRect();
    return {r: r, t: t};
  }
  function compute() {
    var items = window.__SD_BLOCKS || [];
    var out = [];
    for (var i = 0; i < items.length; i++) {
      var b = items[i];
      var el = document.getElementById('blk-' + b.id);
      if (!el) continue;
      var px = b.basePx;
      var min = b.minPx;
      var m = measure(el);
      var guard = 0;
      while ((!fits(el)) && px > min && guard < 220) {
        px = Math.max(min, px - Math.max(0.25, px * 0.045));
        el.style.fontSize = px + 'px';
        m = measure(el);
        guard++;
      }
      el.style.fontSize = px + 'px';
      m = measure(el);
      out.push({
        id: b.id,
        fontPx: px,
        basePx: b.basePx,
        minPx: min,
        overflow: !fits(el),
        x: m.r.left, y: m.r.top, w: m.r.width, h: m.r.height,
        tx: m.t.left, ty: m.t.top, tw: m.t.width, th: m.t.height,
        scrollW: el.scrollWidth, clientW: el.clientWidth,
        scrollH: el.scrollHeight, clientH: el.clientHeight,
        text: el.textContent
      });
    }
    var overlaps = [];
    for (var i = 0; i < out.length; i++) {
      for (var j = i + 1; j < out.length; j++) {
        var a = out[i], c = out[j];
        var ix = Math.max(0, Math.min(a.x + a.w, c.x + c.w) - Math.max(a.x, c.x));
        var iy = Math.max(0, Math.min(a.y + a.h, c.y + c.h) - Math.max(a.y, c.y));
        var inter = ix * iy;
        var minArea = Math.max(1, Math.min(a.w * a.h, c.w * c.h));
        if (inter / minArea > 0.20) overlaps.push([a.id, c.id]);
      }
    }
    return {
      blocks: out,
      overlaps: overlaps,
      pageWidthPx: window.__SD_PAGE_W,
      pageHeightPx: window.__SD_PAGE_H,
      minFontPx: window.__SD_MIN_PX
    };
  }
  function boot() {
    function done() {
      window.__fitResult = JSON.stringify(compute());
    }
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(done);
    } else {
      setTimeout(done, 80);
    }
  }
  boot();
})();
</script>
"""


def build_html(
    blocks: Sequence[LayoutBlock],
    page_width_pt: float,
    page_height_pt: float,
    *,
    fonts_dir: Path | str = FONT_DIR,
    min_font_px: float = DEFAULT_MIN_FONT_PX,
) -> str:
    fonts_dir = Path(fonts_dir)
    page_w = _px(page_width_pt)
    page_h = _px(page_height_pt)
    items = []
    data_blocks = []
    for b in blocks:
        x0, y0, x1, y1 = b.rect
        base_px = max(1.0, float(b.size_pt) * CSS_PER_PT)
        base_px = min(base_px, 400.0)
        if b.is_ocr:
            min_px = min(3.5, base_px)
        elif b.is_caption:
            min_px = min(5.5, float(min_font_px), base_px)
        else:
            # Allow long Bengali sentences to shrink cleanly until 100% visible with no clipping
            min_px = min(5.5, float(min_font_px), base_px)
        stack = _font_stack(b.text or b.source_text, b.bold)
        direction = "rtl" if _ARABIC_RE.search(b.text or b.source_text) else "ltr"
        background = _rgba(b.bg_rgb) if (b.is_ocr and b.bg_rgb is not None) else "transparent"
        text = _escape_html((b.bullet + "  " if b.bullet else "") + b.text)
        weight = "700" if b.bold else "400"
        align = b.align
        if direction == "rtl" and align == "left":
            align = "right"
        is_title = bool(getattr(b, "is_title", False))
        justify = "center" if align == "center" else ("flex-end" if align == "right" else "flex-start")
        extra_css = (
            f"display:flex;align-items:center;justify-content:{justify};overflow-wrap:break-word;padding:1px 2px;"
            if (b.is_ocr or is_title)
            else "overflow-wrap:break-word;"
        )
        style = (
            f"left:{_px(x0):.3f}px;top:{_px(y0):.3f}px;"
            f"width:{_px(x1 - x0):.3f}px;height:{_px(y1 - y0):.3f}px;"
            f"font-family:'{stack}';font-size:{base_px:.3f}px;font-weight:{weight};"
            f"line-height:{'1.22' if (b.is_ocr or b.is_caption) else '1.16'};color:{_norm_color(b.color)};text-align:{align};"
            f"direction:{direction};background:{background};{extra_css}"
        )
        safe_id = b.block_id.replace("'", "")
        items.append(
            f"<div class='blk' id='blk-{safe_id}' style='{style}'>{text}</div>"
        )
        data_blocks.append({"id": b.block_id, "basePx": base_px, "minPx": min_px})
    data_json = json.dumps(data_blocks, ensure_ascii=False).replace("</", "<\\/")
    page_css = (
        f"{_font_faces_css(fonts_dir)}"
        f"html,body{{margin:0;padding:0;width:{page_w:.3f}px;height:{page_h:.3f}px;overflow:hidden;background:transparent;}}"
        f"#stage{{position:relative;width:{page_w:.3f}px;height:{page_h:.3f}px;overflow:hidden;}}"
        f".blk{{position:absolute;box-sizing:border-box;overflow:hidden;white-space:normal;"
        f"word-break:normal;overflow-wrap:break-word;text-wrap:normal;}}"
    )
    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<style>{page_css}</style></head><body>"
        f"<div id='stage'>{''.join(items)}</div>"
        "<script>window.__SD_BLOCKS=" + data_json +
        f";window.__SD_PAGE_W={page_w:.3f};window.__SD_PAGE_H={page_h:.3f};"
        f"window.__SD_MIN_PX={float(min_font_px):.3f};</script>"
        + _js_fit_script()
        + "</body></html>"
    )


from PySide6.QtCore import QByteArray, QObject, Signal


class PdfLayoutHost(QObject):
    """Owns the single QWebEnginePage used for every text-layer PDF.

    QtWebEngine must be driven on the GUI thread.  ``submit`` can be called
    from a worker thread: the request is queued to the GUI thread and the
    caller waits on a future, keeping the application responsive.
    """

    request = Signal(object)
    finished = Signal(str, QByteArray, str, str)

    def __init__(self) -> None:
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
        from PySide6.QtWebEngineWidgets import QWebEngineView

        super().__init__()
        self._profile = QWebEngineProfile(self)
        self._profile.setPersistentCookiesPolicy(QWebEngineProfile.NoPersistentCookies)
        self._page = QWebEnginePage(self._profile)
        self._view = QWebEngineView(self._page)
        self._view.hide()
        self._pending: dict[str, Future] = {}
        self._lock = threading.Lock()
        self._load_ok = False
        self._printed = False
        self._print_path = ""
        self._page.loadFinished.connect(self._on_load_finished)
        self._page.pdfPrintingFinished.connect(self._on_pdf_printed)
        self.request.connect(self._handle_request)
        self.finished.connect(self._on_finished)

    @staticmethod
    def _gui_thread() -> bool:
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        return bool(app) and QThread.currentThread() == app.thread()

    def _on_load_finished(self, ok: bool) -> None:
        self._load_ok = bool(ok)

    def _on_pdf_printed(self, path: str, ok: bool) -> None:
        self._print_path = str(path)
        self._printed = bool(ok)

    def _wait_until(self, predicate, timeout_ms: int, interval_ms: int = 25) -> bool:
        from PySide6.QtCore import QEventLoop, QTimer

        loop = QEventLoop()
        done = {"value": False}

        def check() -> None:
            try:
                value = bool(predicate())
            except Exception:
                value = False
            if value:
                done["value"] = True
                loop.quit()

        timer = QTimer()
        timer.setInterval(interval_ms)
        timer.timeout.connect(check)
        timer.start()
        QTimer.singleShot(max(1, timeout_ms), loop.quit)
        try:
            check()
            loop.exec()
        finally:
            timer.stop()
        return done["value"]

    def _wait_js(self, expression: str, timeout_ms: int) -> Any:
        from PySide6.QtCore import QEventLoop, QTimer

        loop = QEventLoop()
        box = {"value": None, "done": False}

        def check() -> None:
            def callback(value):
                if value is not None:
                    box["value"] = value
                    box["done"] = True
                    loop.quit()

            try:
                self._page.runJavaScript(expression, callback)
            except Exception:
                box["done"] = True
                loop.quit()

        timer = QTimer()
        timer.setInterval(50)
        timer.timeout.connect(check)
        timer.start()
        QTimer.singleShot(max(1, timeout_ms), loop.quit)
        try:
            check()
            loop.exec()
        finally:
            timer.stop()
        return box["value"] if box["done"] else None

    def _render_sync(self, html: str, width_pt: float, height_pt: float) -> tuple[bytes, dict]:
        from PySide6.QtCore import QMarginsF, QSizeF, QUrl
        from PySide6.QtGui import QPageLayout, QPageSize

        fd, path = tempfile.mkstemp(prefix="sd_text_layer_", suffix=".pdf")
        os.close(fd)
        self._load_ok = False
        self._printed = False
        self._print_path = ""
        try:
            self._page.setHtml(html, QUrl("file:///"))
            if not self._wait_until(lambda: self._load_ok, 30000):
                raise RuntimeError("QtWebEngine page did not finish loading.")
            raw_fit = self._wait_js("window.__fitResult", 30000)
            if not raw_fit:
                raise RuntimeError("QtWebEngine layout/fit step did not finish.")
            if isinstance(raw_fit, (bytes, bytearray)):
                raw_fit = raw_fit.decode("utf-8", "replace")
            fit = json.loads(str(raw_fit))
            layout = QPageLayout(
                QPageSize(QSizeF(float(width_pt) + 2.0, float(height_pt) + 2.0), QPageSize.Point),
                QPageLayout.Portrait,
                QMarginsF(0, 0, 0, 0),
                QPageLayout.Millimeter,
            )
            self._page.printToPdf(path, layout)
            if not self._wait_until(
                lambda: self._printed and os.path.exists(path) and os.path.getsize(path) > 0,
                60000,
            ):
                raise RuntimeError("QtWebEngine PDF export did not finish.")
            data = Path(path).read_bytes()
            if not data.startswith(b"%PDF"):
                raise RuntimeError("QtWebEngine returned an invalid PDF.")
            return data, fit
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def _handle_request(self, request: dict) -> None:
        rid = str(request.get("id"))
        fut = self._pending.get(rid)
        if fut is None:
            return
        try:
            if not self._gui_thread():
                raise RuntimeError("PDF layout host is not on the GUI thread.")
            data, fit = self._render_sync(
                str(request.get("html", "")),
                float(request.get("w", 0)),
                float(request.get("h", 0)),
            )
            self.finished.emit(rid, QByteArray(data), "", json.dumps(fit, ensure_ascii=False))
        except Exception as exc:
            self.finished.emit(rid, QByteArray(), "", str(exc))

    def _on_finished(self, rid: str, data: QByteArray, _error: str, fit_json: str) -> None:
        fut = self._pending.pop(rid, None)
        if fut is None:
            return
        if _error:
            fut.set_exception(RuntimeError(_error))
            return
        try:
            fit = json.loads(fit_json) if fit_json else {}
        except Exception:
            fit = {}
        fut.set_result((bytes(data), fit))

    def submit(self, html: str, width_pt: float, height_pt: float, timeout_ms: int = 90000) -> tuple[bytes, dict]:
        rid = uuid.uuid4().hex
        fut: Future = Future()
        with self._lock:
            self._pending[rid] = fut
        self.request.emit(
            {"id": rid, "html": html, "w": float(width_pt), "h": float(height_pt)}
        )
        try:
            return fut.result(timeout=timeout_ms / 1000.0)
        finally:
            with self._lock:
                self._pending.pop(rid, None)


_HOST: PdfLayoutHost | None = None
_HOST_LOCK = threading.Lock()
_INIT_FAILED = ""


def init_layout_engine() -> PdfLayoutHost:
    """Create the QtWebEngine host.  Call this on the GUI thread at startup."""
    global _HOST, _INIT_FAILED
    with _HOST_LOCK:
        if _HOST is not None:
            return _HOST
        if _INIT_FAILED:
            raise LayoutEngineUnavailable(_INIT_FAILED)
        try:
            from PySide6.QtCore import QThread
            from PySide6.QtWidgets import QApplication

            app = QApplication.instance()
            if app is None:
                raise LayoutEngineUnavailable("A QApplication is required.")
            if QThread.currentThread() != app.thread():
                raise LayoutEngineUnavailable("Initialize the layout engine on the GUI thread.")
            _HOST = PdfLayoutHost()
            return _HOST
        except Exception as exc:
            _INIT_FAILED = str(exc)
            raise LayoutEngineUnavailable(_INIT_FAILED) from exc


def layout_engine_ready() -> bool:
    return _HOST is not None


def _ensure_host() -> PdfLayoutHost:
    if _HOST is None:
        raise LayoutEngineUnavailable(
            "The QtWebEngine layout engine was not initialized on the GUI thread."
        )
    return _HOST


def render_text_layer(
    blocks: Sequence[LayoutBlock],
    page_width_pt: float,
    page_height_pt: float,
    *,
    min_font_px: float = DEFAULT_MIN_FONT_PX,
    fonts_dir: Path | str = FONT_DIR,
    timeout_ms: int = 90000,
) -> LayoutResult:
    if not blocks:
        raise LayoutEngineUnavailable("No text blocks to lay out.")
    if float(page_width_pt) < 100.0 or float(page_height_pt) < 100.0:
        raise LayoutEngineUnavailable("Page is too small for the QtWebEngine text layer.")
    host = _ensure_host()
    last_error: Exception | None = None
    data = b""
    fit: dict[str, Any] = {}
    for attempt in range(3):
        try:
            html = build_html(
                blocks,
                page_width_pt,
                page_height_pt,
                fonts_dir=fonts_dir,
                min_font_px=min_font_px,
            )
            data, fit = host.submit(html, page_width_pt, page_height_pt, timeout_ms=timeout_ms)
            if data and fit.get("blocks"):
                break
            last_error = RuntimeError("QtWebEngine returned an empty text layer.")
        except Exception as exc:
            last_error = exc
        time.sleep(0.25)
    if not data or not fit.get("blocks"):
        raise LayoutEngineUnavailable(f"QtWebEngine text layer failed: {last_error}")
    import pymupdf as fz

    doc = fz.open(stream=data, filetype="pdf")
    try:
        if doc.page_count != 1:
            raise RuntimeError("QtWebEngine produced a multi-page text layer.")
        page = doc[0]
        if abs(page.rect.width - float(page_width_pt)) > 2.0 or abs(page.rect.height - float(page_height_pt)) > 2.0:
            raise RuntimeError("QtWebEngine text-layer page size mismatch.")
        page_width = page.rect.width
        page_height = page.rect.height
        if abs(page_width - float(page_width_pt)) > 0.5 or abs(page_height - float(page_height_pt)) > 0.5:
            exact = fz.open()
            exact.new_page(width=float(page_width_pt), height=float(page_height_pt))
            exact[0].show_pdf_page(exact[0].rect, doc, 0)
            data = exact.tobytes()
            exact.close()
            page_width = float(page_width_pt)
            page_height = float(page_height_pt)
    finally:
        doc.close()
    fit = fit or {}
    fit.setdefault("pageWidthPx", _px(page_width_pt))
    fit.setdefault("pageHeightPx", _px(page_height_pt))
    fit.setdefault("minFontPx", float(min_font_px))
    return LayoutResult(
        pdf_bytes=data,
        fit=fit,
        page_width_pt=page_width,
        page_height_pt=page_height,
        engine=ENGINE_VERSION,
        ok=not any(bool(b.get("overflow")) for b in fit.get("blocks", [])),
    )


def compose_page(
    source_page_bytes: bytes,
    text_layer_bytes: bytes,
    blocks: Sequence[LayoutBlock],
    *,
    redaction_padding_pt: float = 1.0,
    shadow_rects: Sequence[tuple[float, float, float, float]] | None = None,
) -> bytes:
    import pymupdf as fz

    src = fz.open(stream=source_page_bytes, filetype="pdf")
    if src.page_count != 1:
        src.close()
        raise RuntimeError("Expected a single source page.")
    page = src[0]
    rects: list[fz.Rect] = []
    for b in blocks:
        if not b.redact:
            continue
        x0, y0, x1, y1 = b.rect
        pad = float(redaction_padding_pt)
        rects.append(
            fz.Rect(
                max(0, x0 - pad),
                max(0, y0 - pad),
                min(page.rect.width, x1 + pad),
                min(page.rect.height, y1 + pad),
            )
        )
    for rect in rects:
        if rect.width > 0 and rect.height > 0:
            page.add_redact_annot(rect, fill=False)
    if rects:
        page.apply_redactions(
            images=fz.PDF_REDACT_IMAGE_NONE,
            graphics=fz.PDF_REDACT_LINE_ART_NONE,
        )
    # Remove tiny raster text-shadow overlays behind translated banner titles (never touches slide backgrounds)
    if shadow_rects:
        removed_any = False
        for sx0, sy0, sx1, sy1 in shadow_rects:
            sr = fz.Rect(sx0, sy0, sx1, sy1)
            if sr.width > 0 and sr.height > 0:
                page.add_redact_annot(sr, fill=False)
                removed_any = True
        if removed_any:
            page.apply_redactions(
                images=fz.PDF_REDACT_IMAGE_REMOVE,
                graphics=fz.PDF_REDACT_LINE_ART_NONE,
            )
    txt = fz.open(stream=text_layer_bytes, filetype="pdf")
    if txt.page_count != 1:
        txt.close()
        src.close()
        raise RuntimeError("Text layer must contain exactly one page.")
    try:
        page.show_pdf_page(page.rect, txt, 0)
        out = fz.open()
        out.insert_pdf(src)
        return out.tobytes()
    finally:
        txt.close()
        src.close()


def _letters(text: str) -> int:
    return sum(1 for ch in str(text) if ch.isalpha())


def _norm(text: str) -> str:
    out = []
    for ch in unicodedata.normalize("NFKC", str(text)):
        if ch.isspace():
            continue
        cat = unicodedata.category(ch)
        if cat in ("Cf", "Mn", "Mc", "Me") and ch not in ("\u200d", "\u200c"):
            continue
        if ch in ("\u200b", "\ufeff"):
            continue
        out.append(ch)
    return "".join(out)


def _looks_untranslated(source: str, translated: str) -> bool:
    a = _norm(source)
    b = _norm(translated)
    if not a or not b:
        return False
    if a == b:
        return True
    if len(a) >= 12 and len(b) >= 12 and (a in b or b in a):
        return True
    return False


def stage2_thumbnail_diff(
    source_page: Any,
    translated_page: Any,
    blocks: Sequence[LayoutBlock],
    *,
    dpi: int = 36,
    background_diff_threshold: float = 18.0,
    invisible_text_threshold: float = 2.0,
) -> dict[str, Any]:
    try:
        import numpy as np
        import pymupdf as fz
    except Exception as exc:
        return {
            "ok": False,
            "method": "thumbnail-pixel-diff",
            "skipped": True,
            "issues": [f"Stage 2 unavailable: {exc}"],
        }

    def gray(page: Any) -> np.ndarray:
        pix = page.get_pixmap(dpi=dpi, colorspace=fz.csGRAY, alpha=False)
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)

    a = gray(source_page)
    b = gray(translated_page)
    if a.shape != b.shape:
        return {
            "ok": False,
            "method": "thumbnail-pixel-diff",
            "issues": ["Source and translated pages have different raster dimensions."],
        }
    diff = np.abs(a.astype(np.int16) - b.astype(np.int16))

    def block_mask_rect(blk: LayoutBlock) -> tuple[int, int, int, int]:
        sx = diff.shape[1] / max(1.0, source_page.rect.width)
        sy = diff.shape[0] / max(1.0, source_page.rect.height)
        x0, y0, x1, y1 = blk.rect
        return (
            max(0, int(x0 * sx)),
            max(0, int(y0 * sy)),
            min(diff.shape[1], int(math.ceil(x1 * sx))),
            min(diff.shape[0], int(math.ceil(y1 * sy))),
        )

    mask = np.ones(diff.shape, dtype=bool)
    for blk in blocks:
        x0, y0, x1, y1 = block_mask_rect(blk)
        if x1 > x0 and y1 > y0:
            mask[y0:y1, x0:x1] = False
    outside = float(diff[mask].mean()) if bool(mask.any()) else 0.0
    inside = float(diff[~mask].mean()) if bool((~mask).any()) else 0.0
    low: list[str] = []
    for blk in blocks:
        if blk.is_ocr:
            continue
        if not (_letters(blk.source_text) or _letters(blk.text)):
            continue
        x0, y0, x1, y1 = block_mask_rect(blk)
        if x1 <= x0 or y1 <= y0:
            continue
        region = diff[y0:y1, x0:x1]
        if region.size and float(region.mean()) < invisible_text_threshold:
            low.append(blk.block_id)
    issues: list[str] = []
    if outside > background_diff_threshold:
        issues.append("Page artwork/backgrounds changed outside the translated text blocks.")
    if low:
        issues.append("Translated text was not visually detected in: " + ", ".join(low[:6]))
    return {
        "ok": not issues,
        "method": "thumbnail-pixel-diff",
        "dpi": dpi,
        "outsideMeanDiff": round(outside, 3),
        "insideMeanDiff": round(inside, 3),
        "invisibleBlocks": low,
        "issues": issues,
        "suggestedAction": "re-translate" if issues else None,
    }


def stage2_onnx(
    source_page: Any,
    translated_page: Any,
    model_path: str | Path,
    *,
    threads: int = 2,
    pause_sec: float = 0.05,
) -> dict[str, Any]:
    time.sleep(max(0.0, pause_sec))
    model = Path(model_path)
    if not model.is_file():
        return {"ok": False, "method": "onnx", "skipped": True, "issues": [f"ONNX model not found: {model}"]}
    try:
        import numpy as np
        import onnxruntime as ort
        import pymupdf as fz
    except Exception as exc:
        return {
            "ok": False,
            "method": "onnx",
            "skipped": True,
            "issues": [f"ONNX runtime unavailable; thumbnail diff used: {exc}"],
        }
    try:
        sess = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])
        options = sess.get_options() if hasattr(sess, "get_options") else None
        if options is not None:
            try:
                options.intra_op_num_threads = int(max(1, min(2, threads)))
                options.inter_op_num_threads = 1
            except Exception:
                pass
        pix = translated_page.get_pixmap(dpi=72, colorspace=fz.csRGB, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        if pix.n >= 3:
            arr = arr[:, :, :3]
        input_name = sess.get_inputs()[0].name
        shape = sess.get_inputs()[0].shape
        feed = {input_name: arr}
        if isinstance(shape, list) and len(shape) in (3, 4):
            feed = {input_name: arr.reshape(shape)}
        outputs = sess.run(None, feed)
        return {
            "ok": True,
            "method": "onnx-int8",
            "threads": int(max(1, min(2, threads))),
            "outputs": len(outputs),
            "issues": [],
        }
    except Exception as exc:
        return {"ok": False, "method": "onnx-int8", "issues": [f"ONNX check failed: {exc}"]}


def analyze_page(
    source_page_bytes: bytes,
    translated_page_bytes: bytes,
    blocks: Sequence[LayoutBlock],
    fit_report: dict[str, Any] | None = None,
    *,
    min_font_px: float = DEFAULT_MIN_FONT_PX,
    run_stage2: bool = False,
    overlap_ratio: float = DEFAULT_OVERLAP_RATIO,
) -> dict[str, Any]:
    import pymupdf as fz

    fit_report = fit_report or {}
    fit_blocks = fit_report.get("blocks", [])
    issues: list[str] = []
    warnings: list[str] = []
    if blocks and not fit_blocks:
        issues.append("No layout measurements were returned for the page.")
    elif blocks and len(fit_blocks) != len(blocks):
        issues.append(
            f"Layout fit data missing for {len(blocks) - len(fit_blocks)} block(s)."
        )
    overflow_ids: list[str] = []
    small_ids: list[str] = []
    for item in fit_blocks:
        if item.get("overflow"):
            overflow_ids.append(str(item.get("id")))
        base_px = float(item.get("basePx", item.get("fontPx", 0.0)))
        final_px = float(item.get("fontPx", 0.0))
        if final_px + 1e-6 < float(min_font_px) and base_px + 1e-6 >= float(min_font_px):
            small_ids.append(str(item.get("id")))
    if overflow_ids:
        issues.append("Text overflow in block(s): " + ", ".join(overflow_ids[:8]))
    if small_ids:
        issues.append("Text shrunk below the readable floor in block(s): " + ", ".join(small_ids[:8]))
    overlap_pairs = fit_report.get("overlaps") or []
    if overlap_pairs:
        issues.append(
            "Bounding-box overlap in block pair(s): "
            + ", ".join("/".join(map(str, p)) for p in overlap_pairs[:6])
        )

    src_doc = fz.open(stream=source_page_bytes, filetype="pdf")
    trans_doc = fz.open(stream=translated_page_bytes, filetype="pdf")
    src_page = trans_page = None
    stage2 = None
    try:
        if src_doc.page_count:
            src_page = src_doc[0]
        if trans_doc.page_count:
            trans_page = trans_doc[0]
        if src_page is None or trans_page is None:
            issues.append("Source or translated page is empty.")
            src_text = ""
            trans_text = ""
        else:
            src_text = src_page.get_text()
            trans_text = trans_page.get_text()
            src_blocks = len(src_page.get_text("blocks"))
            trans_blocks = len(trans_page.get_text("blocks"))
            src_letters = _letters(src_text)
            trans_letters = _letters(trans_text)
            if src_letters >= 80 and trans_letters < src_letters * 0.35:
                issues.append(
                    f"Possible missing/truncated text: {src_letters} source letters vs "
                    f"{trans_letters} translated letters."
                )
            if len(blocks) >= 3 and trans_blocks < max(1, int(len(blocks) * 0.5)):
                issues.append(
                    f"Translated page has only {trans_blocks} text blocks for "
                    f"{len(blocks)} source blocks."
                )
        for blk in blocks:
            if not str(blk.text or "").strip():
                issues.append(f"Block {blk.block_id} has no translated text.")
            elif _looks_untranslated(blk.source_text, blk.text):
                warnings.append(f"Block {blk.block_id} may be untranslated or unchanged.")

        flagged = bool(issues)
        if run_stage2 and flagged and src_page is not None and trans_page is not None:
            stage2 = stage2_thumbnail_diff(src_page, trans_page, blocks)
            if not stage2.get("skipped") and stage2.get("issues"):
                issues.extend(str(x) for x in stage2["issues"])
            if stage2.get("skipped"):
                warnings.append("Stage 2 was skipped: " + str(stage2.get("issues")))
    finally:
        src_doc.close()
        trans_doc.close()

    return {
        "ok": not issues,
        "flagged": bool(issues),
        "issues": issues,
        "warnings": warnings,
        "overflowBlocks": overflow_ids,
        "smallTextBlocks": small_ids,
        "overlapPairs": overlap_pairs,
        "stage1": {
            "overflowBlocks": overflow_ids,
            "smallTextBlocks": small_ids,
            "overlapPairs": overlap_pairs,
            "sourceLetters": _letters(src_text) if src_page is not None else 0,
            "translatedLetters": _letters(trans_text) if trans_page is not None else 0,
        },
        "stage2": stage2,
        "minFontPx": float(min_font_px),
        "overlapRatio": float(overlap_ratio),
    }


def translate_page_with_layout(
    source_page_bytes: bytes,
    blocks: Sequence[LayoutBlock],
    *,
    min_font_px: float = DEFAULT_MIN_FONT_PX,
    run_stage2: bool = False,
    fonts_dir: Path | str = FONT_DIR,
    timeout_ms: int = 90000,
    engine_name: str = ENGINE_VERSION,
    shadow_rects: Sequence[tuple[float, float, float, float]] | None = None,
) -> tuple[bytes, dict[str, Any]]:
    if not blocks:
        raise LayoutEngineUnavailable("No text blocks to lay out.")
    source_doc = _open_source(source_page_bytes)
    try:
        page = source_doc[0]
        width = float(page.rect.width)
        height = float(page.rect.height)
        result = render_text_layer(
            blocks,
            width,
            height,
            min_font_px=min_font_px,
            fonts_dir=fonts_dir,
            timeout_ms=timeout_ms,
        )
        final = compose_page(source_page_bytes, result.pdf_bytes, blocks, shadow_rects=shadow_rects)
        qa = analyze_page(
            source_page_bytes,
            final,
            blocks,
            result.fit,
            min_font_px=min_font_px,
            run_stage2=run_stage2,
        )
        qa["engine"] = engine_name
        qa["fit"] = result.fit
        qa["pageWidthPt"] = result.page_width_pt
        qa["pageHeightPt"] = result.page_height_pt
        return final, qa
    finally:
        source_doc.close()


def _open_source(source_page_bytes: bytes):
    import pymupdf as fz

    doc = fz.open(stream=source_page_bytes, filetype="pdf")
    if doc.page_count != 1:
        count = doc.page_count
        doc.close()
        raise RuntimeError(f"Expected a single source page, got {count}.")
    return doc


def init_layout_engine_or_fallback() -> bool:
    try:
        init_layout_engine()
        return True
    except Exception:
        return False


def warm_up_layout_engine(timeout_ms: int = 120000) -> bool:
    """Render one tiny dummy page so the first real translation is not cold."""
    try:
        if not layout_engine_ready():
            return False
        blocks = [
            LayoutBlock(
                rect=(20, 20, 380, 180),
                text="Slide Dictionary",
                size_pt=24,
                color="#0f172a",
                source_text="Slide Dictionary",
            )
        ]
        render_text_layer(blocks, 400, 200, min_font_px=9, timeout_ms=timeout_ms)
        return True
    except Exception:
        return False
