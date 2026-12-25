"""Slide Dictionary embedded reader: lives INSIDE the main window and stays out of the way.

Design rules
  * The pages own the screen. Nothing but the pages is visible while reading
    (plus a tiny page counter and a 2px progress line at the bottom).
  * The only controls (Back to course, title, View) sit in a top bar that fades
    in when the pointer touches the top edge and fades out when it leaves.
  * Navigation is keyboard-first (no navigation buttons on screen), with
    invisible click zones on the left/right edges for mouse users.
  * The mouse cursor hides itself after ~2s of stillness.
"""
from __future__ import annotations
import json, time
from pathlib import Path

from PySide6.QtCore import Qt, Signal, QTimer, QEvent, QPropertyAnimation
from PySide6.QtGui import QPixmap, QImage, QCursor, QIntValidator
from PySide6.QtWidgets import (QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QInputDialog, QAbstractItemView,
                               QLineEdit, QFrame, QSizePolicy, QGraphicsOpacityEffect, QListWidget,
                               QListWidgetItem, QMessageBox)

try:
    import pypdfium2 as pdfium
except Exception:
    pdfium = None

STYLE = """
#readerPanel { background: #131f24; }
QLabel#pageView { background: #131f24; color: #ffffff; font-size: 14px; }
QWidget#topBar { background: #1b2b34; border-bottom: 2px solid #37464f; }
QWidget#topBar QPushButton { background: transparent; color: #ffffff; border: 0; font-size: 13.5px; font-weight: 800; }
QWidget#topBar QPushButton#backButton {
  background: #58cc02; color: #ffffff; border: 0; border-bottom: 3px solid #46a302;
  border-radius: 14px; padding: 8px 20px; font-size: 14px; font-weight: 800;
}
QWidget#topBar QPushButton#backButton:hover { background: #61e002; }
QWidget#topBar QPushButton#backButton:pressed { background: #46a302; border-bottom-width: 1px; }
QWidget#topBar QPushButton#viewButton,
QWidget#topBar QPushButton#paneToggleBtn,
QWidget#topBar QPushButton#bothButton {
  background: #22353f; color: #afbec6; border: 2px solid #37464f;
  border-radius: 13px; padding: 7px 14px; font-weight: 800;
}
QWidget#topBar QPushButton#paneToggleBtn:checked {
  background: rgba(88, 204, 2, 0.18); color: #89e219; border-color: #58cc02;
}
QWidget#topBar QPushButton#viewButton:hover,
QWidget#topBar QPushButton#paneToggleBtn:hover:enabled,
QWidget#topBar QPushButton#bothButton:hover:enabled {
  border-color: #58cc02; background: #263c46; color: #ffffff;
}
QWidget#topBar QPushButton#paneToggleBtn:disabled,
QWidget#topBar QPushButton#bothButton:disabled {
  background: #18262e; color: #5b6e78; border-color: #293840;
}
QLabel#titleLabel { color: #ffffff; font-size: 14px; font-weight: 800; background: transparent; }
QPushButton#pageLabel { background: transparent; color: #afbec6; border: 0; font-size: 13px; font-weight: 800; }
QPushButton#pageLabel:hover { color: #ffffff; background: #1b2b34; border-radius: 8px; }
QLineEdit#gotoInput {
  background: #1b2b34; color: #ffffff; border: 2px solid #58cc02;
  border-radius: 10px; padding: 4px 8px; font-size: 14px; font-weight: 700;
}
QFrame#progressLine { background: #58cc02; border: 0; }
QWidget#pageManager { background: #18262e; border-right: 2px solid #37464f; }
QLabel#pmTitle { color: #ffffff; font-size: 14px; font-weight: 800; background: transparent; }
QLabel#pmHint { color: #afbec6; font-size: 12px; background: transparent; }
QListWidget#pmList { background: #131f24; color: #f4f7f6; border: 1px solid #37464f; border-radius: 10px; padding: 6px; }
QListWidget#pmList::item { padding: 10px 8px; border-radius: 8px; margin: 2px 0; }
QListWidget#pmList::item:selected { background: #22353f; color: #89e219; }
QPushButton#pmBtn { background: #22353f; color: #ffffff; border: 2px solid #37464f; border-radius: 10px; padding: 8px 10px; font-weight: 800; }
QPushButton#pmBtn:hover { border-color: #58cc02; background: #263c46; }
QPushButton#pmDanger { background: #5a1f1f; color: #ffffff; border: 2px solid #7a2e2e; border-radius: 10px; padding: 8px 10px; font-weight: 800; }
QPushButton#pmDanger:hover { background: #7a2e2e; }
"""


class ReaderPanel(QWidget):
    back_requested = Signal()

    MODES = ("both", "original", "translated")
    MODE_LABEL = {"both": "Both pages", "original": "Original", "translated": "Translated"}
    TOP_ZONE = 64          # px from the top edge that reveals the controls
    INTRO_SECONDS = 4.0    # controls are shown briefly on open so users know they exist

    def __init__(self, original_path, translated_path, parent=None):
        super().__init__(parent)
        if pdfium is None:
            raise RuntimeError("pypdfium2 is required for the reader. Install it with: py -m pip install pypdfium2")
        self.setObjectName("readerPanel")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet(STYLE)

        orig_ok = bool(original_path and Path(str(original_path)).exists())
        trans_ok = bool(translated_path and Path(str(translated_path)).exists())
        self.original_path = str(original_path) if orig_ok else ""
        self.translated_path = str(translated_path) if trans_ok else ""
        self.docs = [
            pdfium.PdfDocument(str(original_path)) if orig_ok else None,
            pdfium.PdfDocument(str(translated_path)) if trans_ok else None,
        ]
        self.total_pages = max(1, max((len(d) if d is not None else 0) for d in self.docs))
        self.current_page = 0
        if orig_ok and trans_ok:
            self.view_mode = "both"
        elif trans_ok:
            self.view_mode = "translated"
        else:
            self.view_mode = "original"
        self.bookmarks, self.notes = set(), {}
        anchor_path = translated_path if trans_ok else original_path
        self.state_path = Path(str(anchor_path)).parent / "reader_state.json"
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            self.current_page = max(0, min(int(state.get("page", 0)), self.total_pages - 1))
            self.bookmarks = {int(x) for x in state.get("bookmarks", [])}
            self.notes = {int(k): str(v) for k, v in state.get("notes", {}).items()}
        except Exception:
            pass

        self._closed = False
        self._render_pending = False
        self._chrome_shown = True
        self._intro_until = time.monotonic() + self.INTRO_SECONDS
        self._last_cursor = QCursor.pos()
        self._still_ticks = 0

        # --- pages: they fill everything; overlays float above them ---------
        root = QHBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 26)
        root.setSpacing(10)
        self.page_views = []
        for _ in range(2):
            view = QLabel()
            view.setObjectName("pageView")
            view.setAlignment(Qt.AlignCenter)
            view.setMinimumSize(160, 160)
            view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)  # pixmap must never drive the size
            root.addWidget(view, 1)
            self.page_views.append(view)

        # --- page manager (reorder/delete) ----------------------------------
        self.page_manager = QWidget(self)
        self.page_manager.setObjectName("pageManager")
        self.page_manager.setAttribute(Qt.WA_StyledBackground, True)
        self.page_manager.setFixedWidth(260)
        pm = QVBoxLayout(self.page_manager)
        pm.setContentsMargins(12, 12, 12, 12)
        pm.setSpacing(10)
        pm_title = QLabel("Pages")
        pm_title.setObjectName("pmTitle")
        pm_hint = QLabel("Drag pages to reorder. Use trash to delete.")
        pm_hint.setObjectName("pmHint")
        pm_hint.setWordWrap(True)
        self.pm_target = QLabel("")
        self.pm_target.setObjectName("pmHint")
        self.pm_target.setWordWrap(True)
        self.pm_switch = QPushButton("Edit: Translated PDF")
        self.pm_switch.setObjectName("pmBtn")
        self.pm_switch.setFocusPolicy(Qt.NoFocus)
        self.pm_switch.setCursor(Qt.PointingHandCursor)
        self.pm_switch.clicked.connect(self._toggle_pm_target)
        self.pm_retranslate = QPushButton("Re-translate this page")
        self.pm_retranslate.setObjectName("pmBtn")
        self.pm_retranslate.setFocusPolicy(Qt.NoFocus)
        self.pm_retranslate.setCursor(Qt.PointingHandCursor)
        self.pm_retranslate.clicked.connect(self._request_retranslate_page)
        self.pm_list = QListWidget()
        self.pm_list.setObjectName("pmList")
        self.pm_list.setDragEnabled(True)
        self.pm_list.setAcceptDrops(True)
        self.pm_list.setDropIndicatorShown(True)
        self.pm_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.pm_list.setDefaultDropAction(Qt.MoveAction)
        self.pm_list.setSelectionMode(QListWidget.SingleSelection)
        self.pm_list.setSpacing(6)
        self.pm_list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.pm_list.verticalScrollBar().setSingleStep(12)
        self.pm_list.currentRowChanged.connect(self._pm_select_page)
        self.pm_list.model().rowsMoved.connect(self._on_pages_reordered)
        self.pm_list.model().layoutChanged.connect(self._on_pages_reordered)
        pm.addWidget(pm_title)
        pm.addWidget(pm_hint)
        pm.addWidget(self.pm_switch)
        pm.addWidget(self.pm_retranslate)
        pm.addWidget(self.pm_list, 1)
        self.page_manager.hide()
        root.insertWidget(0, self.page_manager)
        self._pm_edit_target = "translated" if self.translated_path else "original"
        self._update_pm_target_ui()

        # --- top bar (the ONLY buttons) -------------------------------------
        self.top_bar = QWidget(self)
        self.top_bar.setObjectName("topBar")
        self.top_bar.setAttribute(Qt.WA_StyledBackground, True)
        bar = QHBoxLayout(self.top_bar)
        bar.setContentsMargins(16, 10, 16, 10)
        self.back_button = QPushButton("← Back to course")
        self.back_button.setObjectName("backButton")
        self.back_button.setMinimumHeight(36)
        self.back_button.setToolTip("Esc")
        self.back_button.clicked.connect(self.back_requested.emit)
        title = Path(str(original_path or translated_path)).stem.replace("_ORIGINAL", "")
        self.title_label = QLabel(title)
        self.title_label.setObjectName("titleLabel")
        self.orig_toggle_btn = QPushButton("Hide Original")
        self.orig_toggle_btn.setObjectName("paneToggleBtn")
        self.orig_toggle_btn.setCheckable(True)
        self.orig_toggle_btn.setMinimumHeight(36)
        self.orig_toggle_btn.setToolTip("Show or hide the Original PDF")
        self.orig_toggle_btn.clicked.connect(self.toggle_original_pane)
        self.trans_toggle_btn = QPushButton("Hide Translated")
        self.trans_toggle_btn.setObjectName("paneToggleBtn")
        self.trans_toggle_btn.setCheckable(True)
        self.trans_toggle_btn.setMinimumHeight(36)
        self.trans_toggle_btn.setToolTip("Show or hide the Translated PDF")
        self.trans_toggle_btn.clicked.connect(self.toggle_translated_pane)
        self.both_button = QPushButton("Both (2 PDFs)")
        self.both_button.setObjectName("bothButton")
        self.both_button.setMinimumHeight(36)
        self.both_button.setToolTip("Show Original and Translated side by side (V)")
        self.both_button.clicked.connect(self.show_both_panes)
        for b in (self.back_button, self.orig_toggle_btn, self.trans_toggle_btn, self.both_button):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
        self.pages_button = QPushButton("Pages")
        self.pages_button.setObjectName("viewButton")
        self.pages_button.setMinimumHeight(36)
        self.pages_button.setToolTip("Reorder or delete pages")
        self.pages_button.clicked.connect(self.toggle_page_manager)
        self.note_button = QPushButton("📝 Note")
        self.note_button.setObjectName("viewButton")
        self.note_button.setMinimumHeight(36)
        self.note_button.setToolTip("Add/view important note for this page")
        self.note_button.clicked.connect(self._edit_note)
        for b in (self.back_button, self.orig_toggle_btn, self.trans_toggle_btn, self.both_button):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
        self.pages_button.setFocusPolicy(Qt.NoFocus)
        self.pages_button.setCursor(Qt.PointingHandCursor)
        self.note_button.setFocusPolicy(Qt.NoFocus)
        self.note_button.setCursor(Qt.PointingHandCursor)
        bar.setSpacing(8)
        bar.addWidget(self.back_button)
        bar.addWidget(self.pages_button)
        bar.addWidget(self.note_button)
        bar.addStretch(1)
        bar.addWidget(self.title_label)
        bar.addStretch(1)
        bar.addWidget(self.orig_toggle_btn)
        bar.addWidget(self.trans_toggle_btn)
        bar.addWidget(self.both_button)
        self._opacity = QGraphicsOpacityEffect(self.top_bar)
        self._opacity.setOpacity(1.0)
        self.top_bar.setGraphicsEffect(self._opacity)
        self._fade = QPropertyAnimation(self._opacity, b"opacity", self)
        self._fade.setDuration(160)

        # --- bottom: quiet page counter + hairline progress -----------------
        self.page_label = QPushButton(self)
        self.page_label.setObjectName("pageLabel")
        self.page_label.setFocusPolicy(Qt.NoFocus)
        self.page_label.setToolTip("Click or press G to jump to a page")
        self.page_label.setCursor(Qt.PointingHandCursor)
        self.page_label.clicked.connect(self.open_goto)
        self.progress_line = QFrame(self)
        self.progress_line.setObjectName("progressLine")
        self.goto_input = QLineEdit(self)
        self.goto_input.setObjectName("gotoInput")
        self.goto_input.setAlignment(Qt.AlignCenter)
        self.goto_input.setPlaceholderText("Page")
        self.goto_input.setValidator(QIntValidator(1, self.total_pages, self))
        self.goto_input.returnPressed.connect(self._submit_goto)
        self.goto_input.hide()

        self.poll_timer = QTimer(self)
        self.poll_timer.setInterval(100)
        self.poll_timer.timeout.connect(self._poll)
        self._update_view_button()

    def _edit_note(self):
        current = self.notes.get(self.current_page, "")
        text, ok = QInputDialog.getMultiLineText(self, "Page note", f"Important note for page {self.current_page + 1}:", current)
        if not ok:
            return
        text = (text or "").strip()
        if text:
            self.notes[self.current_page] = text
        else:
            self.notes.pop(self.current_page, None)
        try:
            self._save_state()
        except Exception:
            pass
        if self.page_manager.isVisible():
            self._refresh_page_manager()

    # ------------------------------------------------------------------ page manager
    def toggle_page_manager(self):
        if self.page_manager.isVisible():
            self.page_manager.hide()
        else:
            self._refresh_page_manager()
            self.page_manager.show()
        self._position_overlays()

    def _active_pdf_index(self):
        # When page manager is open, use its selected target.
        if getattr(self, "page_manager", None) is not None and self.page_manager.isVisible():
            if getattr(self, "_pm_edit_target", "translated") == "original" and self.docs[0] is not None:
                return 0
            if self.docs[1] is not None:
                return 1
            return 0
        if self.view_mode == "translated" and self.docs[1] is not None:
            return 1
        if self.view_mode == "original" and self.docs[0] is not None:
            return 0
        if self.docs[1] is not None:
            return 1
        return 0

    def _active_pdf_path(self):
        idx = self._active_pdf_index()
        return self.translated_path if idx == 1 else self.original_path

    def _toggle_pm_target(self):
        if self._pm_edit_target == "translated":
            if not self.original_path:
                return
            self._pm_edit_target = "original"
        else:
            if not self.translated_path:
                return
            self._pm_edit_target = "translated"
        self._update_pm_target_ui()
        self._refresh_page_manager()

    def _update_pm_target_ui(self):
        target = getattr(self, "_pm_edit_target", "translated")
        if target == "original":
            self.pm_switch.setText("Editing: Original PDF (tap to switch)")
            self.pm_retranslate.setEnabled(False)
            self.pm_retranslate.setToolTip("Switch to Translated PDF to re-translate a page.")
        else:
            self.pm_switch.setText("Editing: Translated PDF (tap to switch)")
            can = bool(self.translated_path and self.original_path)
            self.pm_retranslate.setEnabled(can)
            self.pm_retranslate.setToolTip("Re-translate this page from the original PDF.")

    def _request_retranslate_page(self):
        if not self.translated_path or not self.original_path:
            QMessageBox.information(self, "Unavailable", "Re-translate needs both original and translated PDFs.")
            return
        row = self.pm_list.currentRow()
        if row < 0:
            return
        # Signal/callback hook. Main window can connect to this.
        cb = getattr(self, "retranslate_page_callback", None)
        if cb is None:
            QMessageBox.information(self, "Unavailable", "Re-translate page is not connected in this build.")
            return
        ans = QMessageBox.question(self, "Re-translate page", f"Re-translate page {row + 1} from the original PDF?\n\nThis will replace only this translated page.", QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel)
        if ans != QMessageBox.Yes:
            return
        try:
            cb(self.current_page, self.original_path, self.translated_path)
            QMessageBox.information(self, "Started", f"Re-translation started for page {row + 1}.")
        except Exception as e:
            QMessageBox.warning(self, "Could not start", str(e))

    def _refresh_page_manager(self):
        self.pm_list.blockSignals(True)
        self.pm_list.clear()
        idx = self._active_pdf_index()
        doc = self.docs[idx] if idx < len(self.docs) else None
        for i in range(self.total_pages):
            item = QListWidgetItem()
            item.setData(Qt.UserRole, i)
            from PySide6.QtCore import QSize
            item.setSizeHint(QSize(210, 150))
            self.pm_list.addItem(item)
            widget = self._make_page_thumb_widget(i, doc)
            self.pm_list.setItemWidget(item, widget)
        row = min(max(0, self.current_page), max(0, self.total_pages - 1))
        self.pm_list.setCurrentRow(row)
        self.pm_list.blockSignals(False)

    def _make_page_thumb_widget(self, page_index, doc):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(6)
        top = QHBoxLayout()
        top.setContentsMargins(0,0,0,0)
        lbl = QLabel(f"Page {page_index + 1}")
        lbl.setStyleSheet("color:#f4f7f6; font-weight:800; background:transparent;")
        del_btn = QPushButton("🗑")
        del_btn.setFixedSize(28, 28)
        del_btn.setCursor(Qt.PointingHandCursor)
        del_btn.setFocusPolicy(Qt.NoFocus)
        del_btn.setStyleSheet("QPushButton{background:#d64545;color:white;border:0;border-radius:8px;font-weight:900;} QPushButton:hover{background:#ef4444;}")
        del_btn.clicked.connect(lambda _=False, i=page_index: self._delete_page_at(i))
        top.addWidget(lbl)
        top.addStretch(1)
        top.addWidget(del_btn)
        thumb = QLabel()
        thumb.setAlignment(Qt.AlignCenter)
        thumb.setFixedSize(190, 100)
        thumb.setStyleSheet("background:#0f1c21; border:1px solid #37464f; border-radius:8px; color:#afbec6;")
        pix = self._render_page_thumb(doc, page_index, 190, 100)
        if pix is not None and not pix.isNull():
            thumb.setPixmap(pix)
        else:
            thumb.setText(f"Page {page_index + 1}")
        lay.addLayout(top)
        lay.addWidget(thumb)
        return w

    def _render_page_thumb(self, doc, page_index, max_w, max_h):
        if doc is None or page_index < 0 or page_index >= len(doc):
            return None
        try:
            page = doc[page_index]
            w = float(page.get_width())
            h = float(page.get_height())
            if w <= 0 or h <= 0:
                return None
            scale = min(max_w / w, max_h / h)
            bitmap = page.render(scale=scale)
            img = bitmap.to_pil()
            import io as _io
            buf = _io.BytesIO()
            img.save(buf, format='PNG')
            qimg = QImage.fromData(buf.getvalue(), 'PNG')
            if qimg.isNull():
                return None
            return QPixmap.fromImage(qimg).scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        except Exception:
            return None

    def _on_pages_reordered(self, *args):
        if not self._active_pdf_path():
            self._refresh_page_manager()
            return
        # Read original page indices from item UserRole in current visual order.
        new_order = []
        for i in range(self.pm_list.count()):
            it = self.pm_list.item(i)
            val = it.data(Qt.UserRole) if it is not None else None
            if val is None:
                w = self.pm_list.itemWidget(it)
                lbl = w.findChild(QLabel) if w else None
                try:
                    val = int(lbl.text().replace("Page ", "").strip()) - 1
                except Exception:
                    val = i
            new_order.append(int(val))
        if sorted(new_order) != list(range(self.total_pages)):
            self._refresh_page_manager()
            return
        if new_order == list(range(self.total_pages)):
            return
        path_pdf = self._active_pdf_path()
        try:
            from pypdf import PdfReader, PdfWriter
            reader = PdfReader(path_pdf)
            pages = list(reader.pages)
            writer = PdfWriter()
            for idx in new_order:
                if 0 <= idx < len(pages):
                    writer.add_page(pages[idx])
            tmp = Path(path_pdf).with_suffix(".tmp.pdf")
            with open(tmp, "wb") as f:
                writer.write(f)
            tmp.replace(path_pdf)
            if self.current_page in new_order:
                self.current_page = new_order.index(self.current_page)
            self._reload_active_pdf()
            self._refresh_page_manager()
            self._save_state()
            self._show()
        except Exception:
            self._refresh_page_manager()

    def _delete_page_at(self, page_index):
        self.pm_list.setCurrentRow(page_index)
        self._delete_page()

    def _pm_select_page(self, row):
        if row < 0 or row >= self.total_pages:
            return
        self.current_page = row
        try:
            self._save_state()
        except Exception:
            pass
        self._show()

    def _move_page(self, delta):
        if not self._active_pdf_path():
            QMessageBox.information(self, "Unavailable", "No PDF selected.")
            return
        row = self.pm_list.currentRow()
        if row < 0:
            return
        new_row = row + delta
        if new_row < 0 or new_row >= self.total_pages:
            return
        self._reorder_pdf_page(row, new_row)
        self.current_page = new_row
        self._reload_active_pdf()
        self._refresh_page_manager()
        self.pm_list.setCurrentRow(new_row)
        self._save_state()
        self._show()

    def _delete_page(self):
        if not self._active_pdf_path():
            QMessageBox.information(self, "Unavailable", "No PDF selected.")
            return
        row = self.pm_list.currentRow()
        if row < 0 or self.total_pages <= 1:
            QMessageBox.information(self, "Cannot delete", "At least one page must remain.")
            return
        ans = QMessageBox.question(
            self,
            "Delete page",
            f"Delete Page {row + 1}? This will remove it from the PDF file.\n\nYou can cancel if you clicked the wrong page.",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if ans != QMessageBox.Yes:
            return
        self._delete_pdf_page(row)
        self.current_page = min(row, self.total_pages - 1)
        self._reload_active_pdf()
        self._refresh_page_manager()
        self._save_state()
        self._show()

    def _reorder_pdf_page(self, old_index, new_index):
        path = self._active_pdf_path()
        if not path or not Path(path).exists():
            return
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(path)
        pages = list(reader.pages)
        if old_index < 0 or old_index >= len(pages) or new_index < 0 or new_index >= len(pages):
            return
        page = pages.pop(old_index)
        pages.insert(new_index, page)
        writer = PdfWriter()
        for p in pages:
            writer.add_page(p)
        tmp = Path(path).with_suffix(".tmp.pdf")
        with open(tmp, "wb") as f:
            writer.write(f)
        tmp.replace(path)

    def _delete_pdf_page(self, index):
        path = self._active_pdf_path()
        if not path or not Path(path).exists():
            return
        from pypdf import PdfReader, PdfWriter
        reader = PdfReader(path)
        pages = list(reader.pages)
        if index < 0 or index >= len(pages) or len(pages) <= 1:
            return
        pages.pop(index)
        writer = PdfWriter()
        for p in pages:
            writer.add_page(p)
        tmp = Path(path).with_suffix(".tmp.pdf")
        with open(tmp, "wb") as f:
            writer.write(f)
        tmp.replace(path)

    def _reload_active_pdf(self):
        idx = self._active_pdf_index()
        path = self._active_pdf_path()
        if not path or not Path(path).exists():
            return
        try:
            old = self.docs[idx]
            if old is not None:
                try:
                    old.close()
                except Exception:
                    pass
            self.docs[idx] = pdfium.PdfDocument(str(path))
        except Exception:
            return
        self.total_pages = max(1, max((len(d) if d is not None else 0) for d in self.docs))
        self.current_page = max(0, min(self.current_page, self.total_pages - 1))
        self.goto_input.setValidator(QIntValidator(1, self.total_pages, self))

    # ------------------------------------------------------------------ life
    def showEvent(self, event):
        super().showEvent(event)
        if self._closed:
            return
        QApplication.instance().installEventFilter(self)
        self.poll_timer.start()
        self.setFocus(Qt.OtherFocusReason)
        self._place_overlays()
        self.schedule_render(0)

    def hideEvent(self, event):
        super().hideEvent(event)
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        self.poll_timer.stop()

    def shutdown(self):
        """Call before discarding the panel (saves position, releases the PDFs)."""
        if self._closed:
            return
        self._save_state()
        self._closed = True
        self.poll_timer.stop()
        try:
            QApplication.instance().removeEventFilter(self)
        except Exception:
            pass
        for doc in self.docs:
            if doc is None:
                continue
            try:
                doc.close()
            except Exception:
                pass

    # ------------------------------------------------------------ navigation
    def goto(self, page_index):
        page_index = max(0, min(int(page_index), self.total_pages - 1))
        if page_index != self.current_page:
            self.current_page = page_index
            self.render_current_page()

    def page_up(self):
        self.goto(self.current_page - 1)

    def page_down(self):
        self.goto(self.current_page + 1)

    def _available_modes(self):
        has_o, has_t = self.docs[0] is not None, self.docs[1] is not None
        if has_o and has_t:
            return ("both", "original", "translated")
        return ("original",) if has_o else ("translated",)

    def toggle_original_pane(self):
        has_o, has_t = self.docs[0] is not None, self.docs[1] is not None
        if not has_o:
            return
        if not has_t:
            self.view_mode = "original"
        elif self.view_mode == "both":
            self.view_mode = "translated"
        elif self.view_mode == "translated":
            self.view_mode = "both"
        elif self.view_mode == "original":
            self.view_mode = "translated"
        self._update_view_button()
        self.schedule_render(0)

    def toggle_translated_pane(self):
        has_o, has_t = self.docs[0] is not None, self.docs[1] is not None
        if not has_t:
            return
        if not has_o:
            self.view_mode = "translated"
        elif self.view_mode == "both":
            self.view_mode = "original"
        elif self.view_mode == "original":
            self.view_mode = "both"
        elif self.view_mode == "translated":
            self.view_mode = "original"
        self._update_view_button()
        self.schedule_render(0)

    def show_both_panes(self):
        if self.docs[0] is not None and self.docs[1] is not None:
            self.view_mode = "both"
            self._update_view_button()
            self.schedule_render(0)

    def cycle_view(self):
        modes = self._available_modes()
        cur = self.view_mode if self.view_mode in modes else modes[0]
        self.view_mode = modes[(modes.index(cur) + 1) % len(modes)]
        self._update_view_button()
        self.schedule_render(0)

    def _update_view_button(self):
        has_o, has_t = self.docs[0] is not None, self.docs[1] is not None
        show_o = has_o and self.view_mode != "translated"
        show_t = has_t and self.view_mode != "original"
        if not show_o and not show_t:
            show_o = has_o
            show_t = not has_o and has_t
        self.page_views[0].setVisible(show_o)
        self.page_views[1].setVisible(show_t)
        self.orig_toggle_btn.setEnabled(has_o)
        self.orig_toggle_btn.setChecked(show_o)
        self.orig_toggle_btn.setText("Hide Original" if show_o else "Show Original")
        self.trans_toggle_btn.setEnabled(has_t)
        self.trans_toggle_btn.setChecked(show_t)
        self.trans_toggle_btn.setText(("Hide Translated" if show_t else "Show Translated") if has_t else "Not translated yet")
        self.both_button.setVisible(has_o and has_t)
        self.both_button.setEnabled(has_o and has_t and self.view_mode != "both")

    def open_goto(self):
        self.goto_input.setText("")
        self.goto_input.show()
        self.goto_input.raise_()
        self.goto_input.setFocus(Qt.OtherFocusReason)

    def _close_goto(self):
        self.goto_input.hide()
        self.setFocus(Qt.OtherFocusReason)

    def _submit_goto(self):
        text = self.goto_input.text().strip()
        if text.isdigit():
            self.goto(int(text) - 1)
        self._close_goto()

    # --------------------------------------------------------------- input
    def eventFilter(self, obj, event):
        if (event.type() == QEvent.KeyPress and self.isVisible()
                and QApplication.activeWindow() is self.window()):
            if self._handle_key(event):
                return True
        return super().eventFilter(obj, event)

    def _handle_key(self, event):
        key = event.key()
        if event.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return False
        if self.goto_input.isVisible() and self.goto_input.hasFocus():
            if key == Qt.Key_Escape:
                self._close_goto()
                return True
            return False  # digits, Backspace, Enter go to the field
        if key in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp, Qt.Key_Backspace):
            self.page_up()
        elif key in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Space):
            self.page_down()
        elif key == Qt.Key_Home:
            self.goto(0)
        elif key == Qt.Key_End:
            self.goto(self.total_pages - 1)
        elif key == Qt.Key_V:
            self.cycle_view()
        elif key == Qt.Key_G:
            self.open_goto()
        elif key == Qt.Key_F11:
            win = self.window()
            win.showNormal() if win.isFullScreen() else win.showFullScreen()
        elif key == Qt.Key_Escape:
            win = self.window()
            if win.isFullScreen():
                win.showNormal()
            else:
                self.back_requested.emit()
        else:
            return False
        return True

    def mousePressEvent(self, event):
        # Invisible edge zones: left 18% = previous, right 18% = next.
        if event.button() == Qt.LeftButton and self.width() > 0:
            frac = event.position().x() / self.width()
            if frac < 0.18:
                self.page_up()
                return
            if frac > 0.82:
                self.page_down()
                return
        super().mousePressEvent(event)

    def wheelEvent(self, event):
        event.accept()  # no accidental page flips from scrolling

    # ------------------------------------------------- auto-hiding controls
    def _set_chrome(self, show=True):
        # Keep header visible (user requested it stays).
        self._chrome_shown = True
        self.top_bar.setVisible(True)
        try:
            self._fade.stop()
        except Exception:
            pass
        self._opacity.setOpacity(1.0)

    def _poll(self):
        # Keep top bar visible.
        if not self.isVisible() or self._closed:
            return
        self._set_chrome(True)

    def _place_overlays(self):
        w, h = self.width(), self.height()
        self.top_bar.setGeometry(0, 0, w, 58)
        self.page_label.setGeometry((w - 100) // 2, h - 24, 100, 22)
        self.goto_input.setGeometry((w - 90) // 2, h - 62, 90, 32)
        frac = (self.current_page + 1) / self.total_pages
        self.progress_line.setGeometry(0, h - 2, int(w * frac), 2)
        for widget in (self.progress_line, self.page_label, self.top_bar):
            widget.raise_()
        if self.goto_input.isVisible():
            self.goto_input.raise_()

    def schedule_render(self, delay=120):
        if not self._render_pending:
            self._render_pending = True
            QTimer.singleShot(delay, self._delayed_render)

    def _delayed_render(self):
        self._render_pending = False
        if not self._closed:
            self.render_current_page()

    def render_current_page(self):
        if self._closed:
            return
        dpr = self.devicePixelRatioF()
        for idx, doc in enumerate(self.docs):
            view = self.page_views[idx]
            if view.isHidden():
                continue
            if doc is None:
                view.setPixmap(QPixmap())
                view.setText("Not translated yet")
                continue
            if self.current_page >= len(doc):
                view.setPixmap(QPixmap())
                view.setText("No page here")
                continue
            try:
                page = doc[self.current_page]
                box = view.contentsRect()
                avail_w, avail_h = max(100, box.width()), max(100, box.height())
                page_w, page_h = page.get_size()
                scale = min(avail_w / max(1, page_w), avail_h / max(1, page_h), 3.0)
                pil = page.render(scale=scale * dpr).to_pil().convert("RGB")
                page.close()
                image = QImage(pil.tobytes("raw", "RGB"), pil.width, pil.height, pil.width * 3, QImage.Format_RGB888).copy()
                qpix = QPixmap.fromImage(image)
                qpix.setDevicePixelRatio(dpr)
                view.setText("")
                view.setPixmap(qpix)
            except Exception as exc:
                view.setPixmap(QPixmap())
                view.setText(f"Could not display page {self.current_page + 1}\n{exc}")
        self.page_label.setText(f"{self.current_page + 1} / {self.total_pages}")
        self._place_overlays()
        self._save_state()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._place_overlays()
        self.schedule_render()

    def _save_state(self):
        try:
            self.state_path.write_text(json.dumps(
                {"page": self.current_page, "bookmarks": sorted(self.bookmarks),
                 "notes": {str(k): v for k, v in self.notes.items()}}, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass




