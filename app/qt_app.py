from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sys
import uuid

from PyQt6.QtCore import (
    QObject,
    QRectF,
    QRunnable,
    QSize,
    Qt,
    QThreadPool,
    QTimer,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QIcon,
    QPainter,
    QPalette,
    QPen,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
    QWidgetAction,
)

from app.arrows import render_arrow_image
from app.docx_builder import build_docx_bytes
from app.logo import ASSETS_DIR, ensure_logo_assets, render_logo_image
from app.models import (
    ARROW_CATALOG,
    DirectionalLabels,
    MULTI_DIR_BRANCHES,
    PageFormat,
    SheetConfig,
    SignPanel,
    SubSignBlock,
    VisualStyle,
)
from app.pdf_builder import build_pdf_bytes
from app.renderer import render_sheet_png_bytes
from app.templates import get_templates_list


MULTI_DIR_BRANCH_DEFS: dict[str, list[tuple[str, str, str]]] = {
    "fork_right_up": [
        ("up", "↑ Прямо / Вверх", "Напр.: 8-9 класс\nА-303\nА-320"),
        ("right", "→ Направо", "Напр.: 7 класс\nБ-205"),
    ],
    "fork_left_up": [
        ("up", "↑ Прямо / Вверх", "Напр.: 8-9 класс\nА-303\nА-320"),
        ("left", "← Налево", "Напр.: 7 класс\nБ-205"),
    ],
    "fork_left_right_up": [
        ("up", "↑ Прямо", "Напр.: 8-9 класс\nА-303"),
        ("left", "← Налево", "Напр.: 7 класс\nГ-400"),
        ("right", "→ Направо", "Напр.: 10 класс\nБ-205"),
    ],
    "left_right": [
        ("left", "← Налево", "Напр.: 7 класс\nГ-400\nГ-406"),
        ("right", "→ Направо", "Напр.: 8-9 класс\nА-303"),
    ],
    "up_down": [
        ("up", "↑ Вверх", "Напр.: 3 этаж\nА-303"),
        ("down", "↓ Вниз", "Напр.: 1 этаж\nРегистрация"),
    ],
}

PLACEMENT_OPTIONS: list[tuple[str, str, bool]] = [
    ("auto", "Авто", True),
    ("top", "Стрелка сверху", False),
    ("bottom", "Стрелка снизу", False),
    ("left", "Стрелка слева", False),
    ("right", "Стрелка справа", False),
    ("between", "В середине", False),
    ("both_sides", "По бокам", False),
    ("side_blocks", "Стрелка сбоку · 2 блока", True),
]

STYLE_OPTIONS: list[tuple[VisualStyle, str]] = [
    ("modern", "Современный"),
    ("classic", "Классический"),
    ("gradient", "Объёмный"),
]


APP_QSS = """
QMainWindow, QDialog {
    background-color: #eef2f6;
    color: #0f172a;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QFrame#TopBar {
    background-color: #ffffff;
    border-bottom: 1px solid #e2e8f0;
}

QLabel#AppTitle {
    font-size: 15px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#AppSubtitle {
    font-size: 11.5px;
    color: #64748b;
}

QLabel#SummaryPill {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 14px;
    padding: 5px 12px;
    font-size: 12px;
    color: #0f172a;
}

QPushButton {
    border-radius: 8px;
    font-weight: 600;
    padding: 6px 12px;
    border: 1px solid #cbd5e1;
    background-color: #ffffff;
    color: #0f172a;
}

QPushButton:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton:disabled {
    opacity: 0.5;
    color: #94a3b8;
    background-color: #f1f5f9;
    border-color: #e2e8f0;
}

QPushButton#PrimaryBtn, QPushButton[primary="true"] {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #2563eb;
    padding: 8px 16px;
}

QPushButton#PrimaryBtn:hover, QPushButton[primary="true"]:hover {
    background-color: #1d4ed8;
    border-color: #1d4ed8;
}

QPushButton#PrimaryBtn:disabled, QPushButton[primary="true"]:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
    color: #ffffff;
}

QPushButton[compact="true"] {
    padding: 4px 8px;
    font-size: 11.5px;
    border-radius: 6px;
}

QFrame#Sidebar, QFrame#Inspector {
    background-color: #ffffff;
    border-color: #e2e8f0;
}

QFrame#Sidebar {
    border-right: 1px solid #e2e8f0;
}

QFrame#Inspector {
    border-left: 1px solid #e2e8f0;
}

QFrame#PreviewPane {
    background-color: #e2e8f0;
}

QFrame#PreviewToolbar {
    background-color: #f8fafc;
    border-bottom: 1px solid #e2e8f0;
}

QFrame#ControlPill {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
}

QPushButton[seg="true"] {
    border: none;
    background: transparent;
    padding: 4px 9px;
    border-radius: 6px;
    color: #64748b;
    font-size: 12px;
}

QPushButton[seg="true"]:hover {
    background-color: #f1f5f9;
    color: #0f172a;
}

QPushButton[seg="true"]:checked {
    background-color: #2563eb;
    color: #ffffff;
}

QFrame#SplitControls {
    background-color: #f8fafc;
    border-bottom: 1px solid #e2e8f0;
}

QFrame#SideTabsWrap {
    background-color: #e2e8f0;
    border-radius: 8px;
}

QPushButton[sidetab="true"] {
    border: none;
    background: transparent;
    padding: 5px 10px;
    border-radius: 6px;
    color: #64748b;
    font-weight: 700;
}

QPushButton[sidetab="true"]:checked {
    background-color: #ffffff;
    color: #2563eb;
}

QFrame#StepCard {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}

QLabel#StepNum {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 800;
    font-size: 11.5px;
    border-radius: 10px;
    min-width: 20px;
    max-width: 20px;
    min-height: 20px;
    max-height: 20px;
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 8px;
    color: #0f172a;
    font-size: 13px;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1.5px solid #2563eb;
}

QComboBox#StyleCombo {
    border: none;
    background-color: #ffffff;
    color: #0f172a;
    padding: 4px 22px 4px 8px;
    font-weight: 600;
    font-size: 12px;
    min-width: 132px;
}

QComboBox#StyleCombo::drop-down {
    border: none;
    width: 18px;
}

QComboBox QAbstractItemView,
QComboBox QListView {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 3px;
    outline: none;
    selection-background-color: #eff6ff;
    selection-color: #1d4ed8;
}

QComboBox QAbstractItemView::item,
QComboBox QListView::item {
    background-color: #ffffff;
    color: #0f172a;
    padding: 6px 10px;
    min-height: 22px;
    border-radius: 4px;
}

QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected,
QComboBox QListView::item:hover,
QComboBox QListView::item:selected {
    background-color: #eff6ff;
    color: #1d4ed8;
}

QFrame#SpacingBox {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
}

QSlider::groove:horizontal {
    height: 5px;
    background: #cbd5e1;
    border-radius: 2px;
}

QSlider::sub-page:horizontal {
    background: #2563eb;
    border-radius: 2px;
}

QSlider::handle:horizontal {
    background: #ffffff;
    border: 2px solid #2563eb;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}

QSlider::handle:horizontal:hover {
    background: #eff6ff;
}

QPushButton[checkpill="true"] {
    border-radius: 13px;
    padding: 4px 8px;
    font-size: 11px;
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    color: #334155;
}

QPushButton[checkpill="true"]:checked {
    background-color: #eff6ff;
    border: 1px solid #93c5fd;
    color: #2563eb;
}

QPushButton[arrowbtn="true"] {
    background-color: #ffffff;
    border: 1.5px solid #e2e8f0;
    border-radius: 8px;
    padding: 4px;
    font-size: 10.5px;
    color: #334155;
}

QPushButton[arrowbtn="true"]:hover {
    border-color: #93c5fd;
}

QPushButton[arrowbtn="true"]:checked {
    background-color: #eff6ff;
    border: 1.5px solid #2563eb;
    color: #1d4ed8;
}

QPushButton[placebtn="true"] {
    background-color: #f8fafc;
    border: 1.5px solid #e2e8f0;
    border-radius: 8px;
    padding: 6px 8px;
    font-size: 12px;
    color: #334155;
}

QPushButton[placebtn="true"]:hover {
    border-color: #93c5fd;
}

QPushButton[placebtn="true"]:checked {
    background-color: #2563eb;
    border-color: #2563eb;
    color: #ffffff;
}

QFrame#DirBox {
    background-color: #f0f7ff;
    border: 1px solid #bfdbfe;
    border-radius: 8px;
}

QFrame#ExtraDetailsBox {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}

QFrame#SheetCard {
    background-color: #ffffff;
    border: 1.5px solid #e2e8f0;
    border-radius: 9px;
}

QFrame#SheetCard:hover {
    border-color: #93c5fd;
}

QFrame#SheetCard[active="true"] {
    background-color: #eff6ff;
    border: 1.5px solid #2563eb;
}

QPushButton#FmtBadgeA3 {
    background-color: #f5f3ff;
    color: #7c3aed;
    border: 1px solid #ddd6fe;
    border-radius: 10px;
    padding: 1px 8px;
    font-size: 11px;
    font-weight: 700;
}

QPushButton#FmtBadgeA4 {
    background-color: #e0f2fe;
    color: #0284c7;
    border: 1px solid #bae6fd;
    border-radius: 10px;
    padding: 1px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#LayoutBadge {
    background-color: #f1f5f9;
    color: #475569;
    border-radius: 10px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 700;
}

QLabel#PaperMeta {
    background-color: rgba(255, 255, 255, 0.9);
    border: 1px solid #cbd5e1;
    border-radius: 12px;
    padding: 4px 12px;
    font-size: 12px;
    font-weight: 600;
    color: #475569;
}

QFrame#EmptyStage {
    background-color: rgba(255, 255, 255, 0.95);
    border: 1.5px dashed #cbd5e1;
    border-radius: 16px;
}

QLabel#ToastLabel {
    background-color: #0f172a;
    color: #ffffff;
    border-radius: 16px;
    padding: 8px 16px;
    font-weight: 600;
    font-size: 12.5px;
}

QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollArea > QWidget > QWidget {
    background-color: #ffffff;
}

QScrollArea#ArrowPickerScroll > QWidget > QWidget {
    background-color: #f8fafc;
}
"""


def build_light_palette() -> QPalette:
    pal = QPalette()
    bg = QColor("#eef2f6")
    white = QColor("#ffffff")
    alt = QColor("#f8fafc")
    text = QColor("#0f172a")
    muted = QColor("#64748b")
    hi = QColor("#2563eb")
    hi_text = QColor("#ffffff")

    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        pal.setColor(group, QPalette.ColorRole.Window, bg)
        pal.setColor(group, QPalette.ColorRole.WindowText, text)
        pal.setColor(group, QPalette.ColorRole.Base, white)
        pal.setColor(group, QPalette.ColorRole.AlternateBase, alt)
        pal.setColor(group, QPalette.ColorRole.ToolTipBase, white)
        pal.setColor(group, QPalette.ColorRole.ToolTipText, text)
        pal.setColor(group, QPalette.ColorRole.Text, text)
        pal.setColor(group, QPalette.ColorRole.Button, white)
        pal.setColor(group, QPalette.ColorRole.ButtonText, text)
        pal.setColor(group, QPalette.ColorRole.Highlight, hi)
        pal.setColor(group, QPalette.ColorRole.HighlightedText, hi_text)

    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Window, bg)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, muted)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, alt)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, muted)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, alt)
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, muted)
    return pal


def apply_light_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setPalette(build_light_palette())
    app.setStyleSheet(APP_QSS)


def _uid() -> str:
    return "s-" + uuid.uuid4().hex[:7]


def _default_right_panel() -> SignPanel:
    return SignPanel(
        top_text="8-9 КЛАСС",
        main_text="АУД. 202",
        bottom_text="",
        arrow="right",
        arrow_placement="auto",
    )


def _normalize_dir_labels(dl: DirectionalLabels | None) -> DirectionalLabels | None:
    if dl is None:
        return None
    if not any((dl.up.strip(), dl.down.strip(), dl.left.strip(), dl.right.strip())):
        return None
    return dl


def _has_legacy_directional_secondary(p: SignPanel) -> bool:
    return bool(
        p.arrow in MULTI_DIR_BRANCH_DEFS
        and _normalize_dir_labels(p.dir_labels) is None
        and p.secondary is not None
        and p.secondary.arrow == "none"
        and any(
            (
                p.secondary.top_text.strip(),
                p.secondary.main_text.strip(),
                p.secondary.bottom_text.strip(),
            )
        )
    )


def _get_effective_dir_values(p: SignPanel) -> dict[str, str]:
    empty = {"up": "", "down": "", "left": "", "right": ""}
    if p.arrow not in MULTI_DIR_BRANCH_DEFS:
        return empty
    explicit = _normalize_dir_labels(p.dir_labels)
    if explicit is not None:
        return {
            "up": explicit.up,
            "down": explicit.down,
            "left": explicit.left,
            "right": explicit.right,
        }
    if _has_legacy_directional_secondary(p) and p.secondary is not None:
        def _join_part(b: SignPanel | SubSignBlock) -> str:
            head = " · ".join(x for x in (b.top_text.strip(), b.bottom_text.strip()) if x)
            main = b.main_text.strip()
            return "\n".join(x for x in (head, main) if x)

        p_txt = _join_part(p)
        s_txt = _join_part(p.secondary)
        if p.arrow == "fork_right_up":
            return {**empty, "up": p_txt, "right": s_txt}
        if p.arrow == "fork_left_up":
            return {**empty, "up": p_txt, "left": s_txt}
        if p.arrow == "left_right":
            return {**empty, "left": p_txt, "right": s_txt}
        if p.arrow == "up_down":
            return {**empty, "up": p_txt, "down": s_txt}
        if p.arrow == "fork_left_right_up":
            return {**empty, "left": p_txt, "right": s_txt}
    return empty


def _is_directional_mode_active(p: SignPanel) -> bool:
    defs = MULTI_DIR_BRANCH_DEFS.get(p.arrow)
    if not defs:
        return False
    vals = _get_effective_dir_values(p)
    return any(vals[key].strip() for key, _, _ in defs)


def _panel_summary(p: SignPanel) -> str:
    if p.dir_labels and p.arrow in MULTI_DIR_BRANCH_DEFS:
        vals = _get_effective_dir_values(p)
        parts = [
            " ".join(vals[key].strip().splitlines())
            for key, _, _ in MULTI_DIR_BRANCH_DEFS[p.arrow]
            if vals[key].strip()
        ]
        if parts:
            return " / ".join(parts)
    m = ", ".join(ln.strip() for ln in p.main_text.splitlines() if ln.strip())
    t = p.top_text.strip()
    b = p.bottom_text.strip()
    return " · ".join(x for x in (t, m, b) if x) or "Пустой указатель"


def sheet_title(sh: SheetConfig) -> str:
    if sh.name.strip():
        return sh.name.strip()
    if sh.layout == "split":
        return f"{_panel_summary(sh.left)} | {_panel_summary(sh.right)}"
    return _panel_summary(sh.left)


def pil_bytes_to_pixmap(png_bytes: bytes) -> QPixmap:
    pm = QPixmap()
    pm.loadFromData(png_bytes, "PNG")
    return pm


def get_app_icon() -> QIcon:
    ico_path = ASSETS_DIR / "logo.ico"
    png_path = ASSETS_DIR / "logo.png"
    if not ico_path.exists() or not png_path.exists():
        try:
            ensure_logo_assets()
        except Exception:
            pass
    if ico_path.exists():
        return QIcon(str(ico_path))
    if png_path.exists():
        return QIcon(str(png_path))
    # Fallback in-memory render
    import io
    buf = io.BytesIO()
    render_logo_image(128).save(buf, format="PNG")
    return QIcon(pil_bytes_to_pixmap(buf.getvalue()))


def get_logo_pixmap(size: int = 36) -> QPixmap:
    png_path = ASSETS_DIR / "logo.png"
    if png_path.exists():
        pm = QPixmap(str(png_path))
        if not pm.isNull():
            return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    import io
    buf = io.BytesIO()
    render_logo_image(size * 2).save(buf, format="PNG")
    return pil_bytes_to_pixmap(buf.getvalue()).scaled(
        size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )


class _RenderSignals(QObject):
    finished = pyqtSignal(int, bytes)
    failed = pyqtSignal(int, str)


class _PreviewRenderTask(QRunnable):
    def __init__(self, seq: int, sheet: SheetConfig) -> None:
        super().__init__()
        self.seq = seq
        self.sheet = sheet.model_copy(deep=True)
        self.signals = _RenderSignals()

    def run(self) -> None:
        try:
            png_bytes = render_sheet_png_bytes(self.sheet, mode="preview")
            self.signals.finished.emit(self.seq, png_bytes)
        except Exception as exc:
            self.signals.failed.emit(self.seq, str(exc))


class PreviewCanvas(QWidget):
    sideClicked = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._is_split = False
        self._active_side = "left"
        self._paper_rect = QRectF()
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(320, 220)
        self.setMouseTracking(True)

    def set_preview(self, pixmap: QPixmap | None, is_split: bool, active_side: str) -> None:
        self._pixmap = pixmap
        self._is_split = is_split
        self._active_side = active_side
        self.setCursor(Qt.CursorShape.PointingHandCursor if is_split else Qt.CursorShape.ArrowCursor)
        self.update()

    def update_split_state(self, is_split: bool, active_side: str) -> None:
        self._is_split = is_split
        self._active_side = active_side
        self.setCursor(Qt.CursorShape.PointingHandCursor if is_split else Qt.CursorShape.ArrowCursor)
        self.update()

    def mousePressEvent(self, event) -> None:
        if self._is_split and event.button() == Qt.MouseButton.LeftButton and not self._paper_rect.isEmpty():
            pos = event.position()
            if self._paper_rect.contains(pos):
                mid_x = self._paper_rect.center().x()
                self.sideClicked.emit("left" if pos.x() <= mid_x else "right")
                return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if self._pixmap is None or self._pixmap.isNull():
            self._paper_rect = QRectF()
            return

        avail_w = max(80.0, self.width() - 28.0)
        avail_h = max(80.0, self.height() - 24.0)
        pw = float(self._pixmap.width())
        ph = float(self._pixmap.height())
        if pw <= 0 or ph <= 0:
            return

        pad = 10.0
        scale = min((avail_w - 2 * pad) / pw, (avail_h - 2 * pad) / ph)
        draw_w = pw * scale
        draw_h = ph * scale
        paper_w = draw_w + 2 * pad
        paper_h = draw_h + 2 * pad
        paper_x = (self.width() - paper_w) / 2.0
        paper_y = (self.height() - paper_h) / 2.0
        self._paper_rect = QRectF(paper_x, paper_y, paper_w, paper_h)

        # Soft drop shadow + white sheet frame
        shadow_rect = self._paper_rect.translated(0, 4)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(15, 23, 42, 32))
        painter.drawRoundedRect(shadow_rect, 6, 6)

        painter.setBrush(QColor(255, 255, 255))
        painter.setPen(QPen(QColor(203, 213, 225), 1))
        painter.drawRoundedRect(self._paper_rect, 4, 4)

        img_rect = QRectF(paper_x + pad, paper_y + pad, draw_w, draw_h)
        painter.drawPixmap(img_rect.toRect(), self._pixmap)

        if self._is_split:
            half_w = img_rect.width() / 2.0
            left_rect = QRectF(img_rect.left(), img_rect.top(), half_w, img_rect.height())
            right_rect = QRectF(img_rect.left() + half_w, img_rect.top(), half_w, img_rect.height())
            active_rect = left_rect if self._active_side == "left" else right_rect

            pen = QPen(QColor(37, 99, 235, 175), 2, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(QColor(37, 99, 235, 10))
            painter.drawRoundedRect(active_rect, 4, 4)

            badge_text = "Левая часть" if self._active_side == "left" else "Правая часть"
            font = QFont(self.font())
            font.setPointSize(8)
            font.setBold(True)
            painter.setFont(font)
            fm = painter.fontMetrics()
            tw = fm.horizontalAdvance(badge_text) + 14
            th = fm.height() + 6
            if self._active_side == "left":
                bx = active_rect.left() + 8
            else:
                bx = active_rect.right() - tw - 8
            by = active_rect.top() + 6
            badge_rect = QRectF(bx, by, tw, th)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(15, 23, 42, 185))
            painter.drawRoundedRect(badge_rect, 4, 4)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)


class SheetCardWidget(QFrame):
    selected = pyqtSignal(int)
    formatToggled = pyqtSignal(int)
    actionTriggered = pyqtSignal(int, str)

    def __init__(self, idx: int, sheet: SheetConfig, is_active: bool, total: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.idx = idx
        self.setObjectName("SheetCard")
        self.setProperty("active", "true" if is_active else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(4)
        num_lbl = QLabel(f"Лист {idx + 1}")
        num_lbl.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #64748b;")
        top.addWidget(num_lbl)
        top.addStretch(1)

        lay_lbl = QLabel("50/50" if sheet.layout == "split" else "Целый")
        lay_lbl.setObjectName("LayoutBadge")
        top.addWidget(lay_lbl)

        fmt_btn = QPushButton(sheet.format)
        fmt_btn.setObjectName("FmtBadgeA3" if sheet.format == "A3" else "FmtBadgeA4")
        fmt_btn.setToolTip("Нажмите, чтобы переключить A3 / A4")
        fmt_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        fmt_btn.clicked.connect(lambda: self.formatToggled.emit(self.idx))
        top.addWidget(fmt_btn)
        lay.addLayout(top)

        title_lbl = QLabel(sheet_title(sheet))
        title_lbl.setStyleSheet("font-size: 12.5px; font-weight: 600; color: #0f172a;")
        title_lbl.setWordWrap(False)
        title_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        metrics = title_lbl.fontMetrics()
        elided = metrics.elidedText(sheet_title(sheet), Qt.TextElideMode.ElideRight, 220)
        title_lbl.setText(elided)
        lay.addWidget(title_lbl)

        actions = QHBoxLayout()
        actions.setSpacing(4)
        actions.addStretch(1)

        for act, sym, tip, enabled, danger in [
            ("up", "↑", "Выше", idx > 0, False),
            ("down", "↓", "Ниже", idx < total - 1, False),
            ("dup", "⧉", "Дублировать лист", True, False),
            ("del", "✕", "Удалить лист", True, True),
        ]:
            b = QPushButton(sym)
            b.setFixedSize(24, 22)
            b.setEnabled(enabled)
            b.setToolTip(tip)
            hover_col = "#dc2626" if danger else "#0f172a"
            hover_bg = "#fef2f2" if danger else "#f8fafc"
            b.setStyleSheet(
                f"QPushButton {{ padding: 0px; border-radius: 6px; font-size: 12px; color: #64748b; border: 1px solid #e2e8f0; background: #fff; }}"
                f"QPushButton:hover {{ color: {hover_col}; background: {hover_bg}; }}"
                f"QPushButton:disabled {{ color: #cbd5e1; background: #f8fafc; }}"
            )
            b.clicked.connect(lambda _, a=act: self.actionTriggered.emit(self.idx, a))
            actions.addWidget(b)
        lay.addLayout(actions)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.selected.emit(self.idx)
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Конструктор указателей — МЭИ")
        self.setWindowIcon(get_app_icon())
        self.resize(1440, 880)
        self.setMinimumSize(1080, 680)
        self.setAcceptDrops(True)

        self.sheets: list[SheetConfig] = []
        self.selected_index: int = -1
        self.active_side: str = "left"
        self.has_unexported_data: bool = False
        self._syncing_ui: bool = False
        self._last_rendered_sheet_id: str | None = None

        self._preview_seq: int = 0
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.timeout.connect(self._run_preview_render)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)

        self._thread_pool = QThreadPool(self)
        self._thread_pool.setMaxThreadCount(2)
        self._active_tasks: set[_PreviewRenderTask] = set()

        self._arrow_icon_cache: dict[tuple[str, str], QIcon] = {}
        self._arrows_loaded_style: str = ""
        self._templates = get_templates_list(include_data_url=False)
        self._last_export_dir: Path = self._default_save_dir()

        self._build_ui()
        self._build_templates_menu()
        self._populate_arrow_picker("modern")
        self._populate_sec_arrow_combo()
        self._on_state_changed(initial=True)

    @staticmethod
    def _default_save_dir() -> Path:
        downloads = Path.home() / "Downloads"
        if downloads.is_dir():
            return downloads
        return Path.home()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Top Bar
        topbar = QFrame()
        topbar.setObjectName("TopBar")
        topbar.setFixedHeight(58)
        tb_lay = QHBoxLayout(topbar)
        tb_lay.setContentsMargins(16, 8, 16, 8)
        tb_lay.setSpacing(12)

        logo_lbl = QLabel()
        logo_lbl.setPixmap(get_logo_pixmap(36))
        logo_lbl.setFixedSize(36, 36)
        tb_lay.addWidget(logo_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        title_col.setContentsMargins(0, 0, 0, 0)
        t_lbl = QLabel("Конструктор указателей")
        t_lbl.setObjectName("AppTitle")
        sub_lbl = QLabel("Выберите листы, введите аудиторию, укажите стрелку — сохраните готовый PDF или Word")
        sub_lbl.setObjectName("AppSubtitle")
        title_col.addWidget(t_lbl)
        title_col.addWidget(sub_lbl)
        tb_lay.addLayout(title_col)

        tb_lay.addStretch(1)

        self.summary_pill = QLabel("Листов: 0 · A3: 0 · A4: 0")
        self.summary_pill.setObjectName("SummaryPill")
        tb_lay.addWidget(self.summary_pill)

        self.btn_export_pdf = QPushButton("⬇ Скачать PDF")
        self.btn_export_pdf.setObjectName("PrimaryBtn")
        self.btn_export_pdf.setToolTip("Сохранить готовый PDF для печати (цельные страницы без белых полос)")
        self.btn_export_pdf.clicked.connect(lambda: self._export_files("pdf"))
        tb_lay.addWidget(self.btn_export_pdf)

        self.btn_export_docx = QPushButton("⬇ DOCX")
        self.btn_export_docx.setToolTip("Сохранить редактируемый Word (.docx)")
        self.btn_export_docx.clicked.connect(lambda: self._export_files("docx"))
        tb_lay.addWidget(self.btn_export_docx)

        root.addWidget(topbar)

        # 3-Column Splitter Workspace
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(1)
        splitter.setChildrenCollapsible(False)

        splitter.addWidget(self._build_sidebar())
        splitter.addWidget(self._build_preview_pane())
        splitter.addWidget(self._build_inspector())
        splitter.setSizes([285, 705, 450])

        root.addWidget(splitter, 1)

        # Floating toast
        self.toast_label = QLabel(central)
        self.toast_label.setObjectName("ToastLabel")
        self.toast_label.hide()
        self._toast_timer.timeout.connect(self.toast_label.hide)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setMinimumWidth(275)
        sidebar.setMaximumWidth(350)
        lay = QVBoxLayout(sidebar)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        hdr = QWidget()
        hdr_lay = QVBoxLayout(hdr)
        hdr_lay.setContentsMargins(12, 12, 12, 10)
        hdr_lay.setSpacing(8)

        h_lbl = QLabel("Листы")
        h_lbl.setStyleSheet("font-size: 13.5px; font-weight: 700; color: #334155;")
        hdr_lay.addWidget(h_lbl)

        row1 = QHBoxLayout()
        row1.setSpacing(6)
        self.btn_add_sheet = QPushButton("+ Добавить лист")
        self.btn_add_sheet.setProperty("primary", "true")
        self.btn_add_sheet.setStyleSheet("padding: 6px 8px; font-size: 12px;")
        self.btn_add_sheet.clicked.connect(self.add_new_blank_sheet)
        row1.addWidget(self.btn_add_sheet, 1)

        self.btn_templates = QPushButton("Шаблоны ▾")
        self.btn_templates.setToolTip("Добавить готовый пример со схемой")
        self.btn_templates.setStyleSheet("padding: 6px 8px; font-size: 12px;")
        self.btn_templates.clicked.connect(self._open_templates_menu)
        row1.addWidget(self.btn_templates)
        hdr_lay.addLayout(row1)

        row2 = QHBoxLayout()
        row2.setSpacing(6)
        self.btn_save_cfg = QPushButton("💾 Сохранить")
        self.btn_save_cfg.setProperty("compact", "true")
        self.btn_save_cfg.setToolTip("Сохранить все листы в файл .json")
        self.btn_save_cfg.clicked.connect(self.export_config_file)
        row2.addWidget(self.btn_save_cfg, 1)

        self.btn_load_cfg = QPushButton("📂 Загрузить")
        self.btn_load_cfg.setProperty("compact", "true")
        self.btn_load_cfg.setToolTip("Загрузить листы из ранее сохранённого .json")
        self.btn_load_cfg.clicked.connect(self.open_config_dialog)
        row2.addWidget(self.btn_load_cfg, 1)
        hdr_lay.addLayout(row2)

        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("color: #e2e8f0;")
        lay.addWidget(hdr)
        lay.addWidget(line)

        # Scrollable sheet cards list
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sheet_list_container = QWidget()
        self.sheet_list_layout = QVBoxLayout(self.sheet_list_container)
        self.sheet_list_layout.setContentsMargins(10, 10, 10, 10)
        self.sheet_list_layout.setSpacing(8)
        self.sheet_list_layout.addStretch(1)
        scroll.setWidget(self.sheet_list_container)
        self.sheet_list_scroll = scroll
        lay.addWidget(scroll, 1)

        # Sidebar footer
        line2 = QFrame()
        line2.setFrameShape(QFrame.Shape.HLine)
        line2.setStyleSheet("color: #e2e8f0;")
        lay.addWidget(line2)

        ftr = QWidget()
        ftr_lay = QHBoxLayout(ftr)
        ftr_lay.setContentsMargins(8, 8, 8, 8)
        ftr_lay.setSpacing(5)
        ftr_lay.addStretch(1)
        lbl = QLabel("Все листы в:")
        lbl.setStyleSheet("font-size: 11.5px; color: #64748b;")
        ftr_lay.addWidget(lbl)

        self.btn_all_a3 = QPushButton("A3")
        self.btn_all_a3.setProperty("compact", "true")
        self.btn_all_a3.clicked.connect(lambda: self._set_all_formats("A3"))
        ftr_lay.addWidget(self.btn_all_a3)

        self.btn_all_a4 = QPushButton("A4")
        self.btn_all_a4.setProperty("compact", "true")
        self.btn_all_a4.clicked.connect(lambda: self._set_all_formats("A4"))
        ftr_lay.addWidget(self.btn_all_a4)

        sep = QLabel("·")
        sep.setStyleSheet("color: #cbd5e1;")
        ftr_lay.addWidget(sep)

        self.btn_clear_all = QPushButton("Очистить")
        self.btn_clear_all.setProperty("compact", "true")
        self.btn_clear_all.clicked.connect(self._clear_all_sheets)
        ftr_lay.addWidget(self.btn_clear_all)
        ftr_lay.addStretch(1)
        lay.addWidget(ftr)

        return sidebar

    def _build_preview_pane(self) -> QWidget:
        pane = QFrame()
        pane.setObjectName("PreviewPane")
        lay = QVBoxLayout(pane)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # Preview Toolbar
        self.preview_toolbar = QFrame()
        self.preview_toolbar.setObjectName("PreviewToolbar")
        tb = QHBoxLayout(self.preview_toolbar)
        tb.setContentsMargins(12, 8, 12, 8)
        tb.setSpacing(8)

        # Format pill
        fmt_pill = QFrame()
        fmt_pill.setObjectName("ControlPill")
        fp_lay = QHBoxLayout(fmt_pill)
        fp_lay.setContentsMargins(6, 3, 4, 3)
        fp_lay.setSpacing(3)
        fp_lbl = QLabel("Формат:")
        fp_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #64748b; padding-right: 2px;")
        fp_lay.addWidget(fp_lbl)
        self.seg_a3 = QPushButton("A3 (420×297)")
        self.seg_a3.setToolTip("Формат А3 альбомный (420 × 297 мм)")
        self.seg_a3.setProperty("seg", "true")
        self.seg_a3.setCheckable(True)
        self.seg_a3.clicked.connect(lambda: self._set_current_format("A3"))
        self.seg_a4 = QPushButton("A4 (297×210)")
        self.seg_a4.setToolTip("Формат А4 альбомный (297 × 210 мм)")
        self.seg_a4.setProperty("seg", "true")
        self.seg_a4.setCheckable(True)
        self.seg_a4.clicked.connect(lambda: self._set_current_format("A4"))
        fp_lay.addWidget(self.seg_a3)
        fp_lay.addWidget(self.seg_a4)
        tb.addWidget(fmt_pill)

        # Layout pill
        lay_pill = QFrame()
        lay_pill.setObjectName("ControlPill")
        lp_lay = QHBoxLayout(lay_pill)
        lp_lay.setContentsMargins(6, 3, 4, 3)
        lp_lay.setSpacing(3)
        lp_lbl = QLabel("Лист:")
        lp_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #64748b; padding-right: 2px;")
        lp_lay.addWidget(lp_lbl)
        self.seg_single = QPushButton("Целый")
        self.seg_single.setProperty("seg", "true")
        self.seg_single.setCheckable(True)
        self.seg_single.clicked.connect(lambda: self._set_current_layout("single"))
        self.seg_split = QPushButton("Разделённый")
        self.seg_split.setToolTip("Разделённый лист 50/50 (левая | правая часть)")
        self.seg_split.setProperty("seg", "true")
        self.seg_split.setCheckable(True)
        self.seg_split.clicked.connect(lambda: self._set_current_layout("split"))
        lp_lay.addWidget(self.seg_single)
        lp_lay.addWidget(self.seg_split)
        tb.addWidget(lay_pill)

        # Style pill
        sty_pill = QFrame()
        sty_pill.setObjectName("ControlPill")
        sp_lay = QHBoxLayout(sty_pill)
        sp_lay.setContentsMargins(6, 2, 4, 2)
        sp_lay.setSpacing(4)
        sp_lbl = QLabel("Стиль:")
        sp_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #64748b;")
        sp_lay.addWidget(sp_lbl)
        self.combo_style = QComboBox()
        self.combo_style.setObjectName("StyleCombo")
        self.combo_style.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.combo_style.setMinimumWidth(144)
        for val, text in STYLE_OPTIONS:
            self.combo_style.addItem(text, val)
        self.combo_style.view().setMinimumWidth(168)
        self.combo_style.view().setPalette(build_light_palette())
        if self.combo_style.view().parentWidget() is not None:
            self.combo_style.view().parentWidget().setPalette(build_light_palette())
        self.combo_style.currentIndexChanged.connect(self._on_style_changed)
        sp_lay.addWidget(self.combo_style)
        tb.addWidget(sty_pill)

        tb.addStretch(1)
        lay.addWidget(self.preview_toolbar)

        # Stacked Empty vs Live Paper
        self.preview_stack = QStackedWidget()

        # Page 0: Empty stage
        empty_wrap = QWidget()
        ew_lay = QVBoxLayout(empty_wrap)
        ew_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_card = QFrame()
        empty_card.setObjectName("EmptyStage")
        empty_card.setMinimumWidth(480)
        empty_card.setMaximumWidth(540)
        ec_lay = QVBoxLayout(empty_card)
        ec_lay.setContentsMargins(28, 26, 28, 26)
        ec_lay.setSpacing(12)
        ec_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        e_logo = QLabel()
        e_logo.setPixmap(get_logo_pixmap(52))
        e_logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ec_lay.addWidget(e_logo)

        e_title = QLabel("Пока нет ни одного указателя")
        e_title.setStyleSheet("font-size: 17px; font-weight: 700; color: #0f172a;")
        e_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ec_lay.addWidget(e_title)

        e_desc = QLabel(
            "Добавьте чистый лист, выберите готовый шаблон или загрузите\n"
            "ранее сохранённую конфигурацию (.json — можно перетащить файл сюда)."
        )
        e_desc.setStyleSheet("font-size: 12.5px; color: #64748b;")
        e_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        e_desc.setWordWrap(True)
        ec_lay.addWidget(e_desc)

        e_btns = QHBoxLayout()
        e_btns.setSpacing(8)
        btn_empty_add = QPushButton("+ Добавить лист")
        btn_empty_add.setProperty("primary", "true")
        btn_empty_add.clicked.connect(self.add_new_blank_sheet)
        e_btns.addWidget(btn_empty_add)

        btn_empty_tpl = QPushButton("Выбрать шаблон")
        btn_empty_tpl.clicked.connect(lambda: self._open_templates_menu(btn_empty_tpl))
        e_btns.addWidget(btn_empty_tpl)

        btn_empty_load = QPushButton("📂 Загрузить (.json)")
        btn_empty_load.clicked.connect(self.open_config_dialog)
        e_btns.addWidget(btn_empty_load)
        ec_lay.addLayout(e_btns)

        ew_lay.addWidget(empty_card)
        self.preview_stack.addWidget(empty_wrap)

        # Page 1: Paper Preview
        paper_wrap = QWidget()
        pw_lay = QVBoxLayout(paper_wrap)
        pw_lay.setContentsMargins(16, 14, 16, 14)
        pw_lay.setSpacing(10)
        pw_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        meta_row = QHBoxLayout()
        meta_row.addStretch(1)
        self.paper_meta = QLabel("A4 · Альбомная · 297 × 210 мм · Целый лист")
        self.paper_meta.setObjectName("PaperMeta")
        meta_row.addWidget(self.paper_meta)
        meta_row.addStretch(1)
        pw_lay.addLayout(meta_row)

        self.preview_canvas = PreviewCanvas()
        self.preview_canvas.sideClicked.connect(self._on_canvas_side_clicked)
        pw_lay.addWidget(self.preview_canvas, 1)

        self.preview_stack.addWidget(paper_wrap)
        lay.addWidget(self.preview_stack, 1)

        return pane

    def _build_inspector(self) -> QWidget:
        inspector = QFrame()
        inspector.setObjectName("Inspector")
        inspector.setMinimumWidth(430)
        inspector.setMaximumWidth(540)
        lay = QVBoxLayout(inspector)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        self.inspector_stack = QStackedWidget()

        # Page 0: Empty inspector
        empty_ins = QWidget()
        ei_lay = QVBoxLayout(empty_ins)
        ei_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ei_lbl = QLabel("Создайте или выберите лист слева,\nчтобы настроить аудиторию, стрелку и расположение.")
        ei_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ei_lbl.setStyleSheet("color: #64748b; font-size: 13px;")
        ei_lbl.setWordWrap(True)
        ei_lay.addWidget(ei_lbl)
        self.inspector_stack.addWidget(empty_ins)

        # Page 1: Active Inspector
        active_ins = QWidget()
        ai_lay = QVBoxLayout(active_ins)
        ai_lay.setContentsMargins(0, 0, 0, 0)
        ai_lay.setSpacing(0)

        # Split controls header
        self.split_controls = QFrame()
        self.split_controls.setObjectName("SplitControls")
        sc_lay = QVBoxLayout(self.split_controls)
        sc_lay.setContentsMargins(14, 10, 14, 10)
        sc_lay.setSpacing(6)

        tabs_row = QHBoxLayout()
        tabs_row.setSpacing(6)

        tabs_wrap = QFrame()
        tabs_wrap.setObjectName("SideTabsWrap")
        tw_lay = QHBoxLayout(tabs_wrap)
        tw_lay.setContentsMargins(3, 3, 3, 3)
        tw_lay.setSpacing(4)
        self.tab_left = QPushButton("Левая часть")
        self.tab_left.setProperty("sidetab", "true")
        self.tab_left.setCheckable(True)
        self.tab_left.clicked.connect(lambda: self._switch_side("left"))
        self.tab_right = QPushButton("Правая часть")
        self.tab_right.setProperty("sidetab", "true")
        self.tab_right.setCheckable(True)
        self.tab_right.clicked.connect(lambda: self._switch_side("right"))
        tw_lay.addWidget(self.tab_left, 1)
        tw_lay.addWidget(self.tab_right, 1)
        tabs_row.addWidget(tabs_wrap, 1)

        self.btn_copy_side = QPushButton("Дубль → вправо")
        self.btn_copy_side.setProperty("compact", "true")
        self.btn_copy_side.setToolTip("Скопировать эту половину в другую")
        self.btn_copy_side.clicked.connect(self._copy_side)
        tabs_row.addWidget(self.btn_copy_side)

        self.btn_swap_sides = QPushButton("⇄")
        self.btn_swap_sides.setProperty("compact", "true")
        self.btn_swap_sides.setToolTip("Поменять стороны местами")
        self.btn_swap_sides.clicked.connect(self._swap_sides)
        tabs_row.addWidget(self.btn_swap_sides)
        sc_lay.addLayout(tabs_row)

        self.check_shared_header = QCheckBox("Общий заголовок сверху на весь лист")
        self.check_shared_header.setStyleSheet("font-weight: 600; font-size: 12.5px; color: #334155;")
        self.check_shared_header.toggled.connect(self._on_shared_header_toggled)
        sc_lay.addWidget(self.check_shared_header)

        self.input_shared_header = QLineEdit()
        self.input_shared_header.setPlaceholderText("Напр.: 8-9 КЛАСС или 3 ЭТАЖ")
        self.input_shared_header.textEdited.connect(self._on_shared_header_edited)
        sc_lay.addWidget(self.input_shared_header)

        self.check_shared_footer = QCheckBox("Общий текст снизу на весь лист")
        self.check_shared_footer.setStyleSheet("font-weight: 600; font-size: 12.5px; color: #334155;")
        self.check_shared_footer.toggled.connect(self._on_shared_footer_toggled)
        sc_lay.addWidget(self.check_shared_footer)

        self.input_shared_footer = QPlainTextEdit()
        self.input_shared_footer.setPlaceholderText("Напр.: ПРОХОД ЧЕРЕЗ 2 ЭТАЖ")
        self.input_shared_footer.setFixedHeight(54)
        self.input_shared_footer.textChanged.connect(self._on_shared_footer_edited)
        sc_lay.addWidget(self.input_shared_footer)

        ai_lay.addWidget(self.split_controls)

        # Scrollable 3-step cards
        ins_scroll = QScrollArea()
        ins_scroll.setWidgetResizable(True)
        ins_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        ins_body = QWidget()
        ib_lay = QVBoxLayout(ins_body)
        ib_lay.setContentsMargins(12, 12, 12, 14)
        ib_lay.setSpacing(12)

        # Step 1: Audience & Labels
        step1 = self._make_step_card("1", "Аудитория и подписи")
        s1_lay = step1.layout()

        self.input_main_text = QPlainTextEdit()
        self.input_main_text.setPlaceholderText(
            "Введите аудиторию (напр.: Г-400, А-313, Б А З)\nНесколько аудиторий — с новой строки"
        )
        self.input_main_text.setFixedHeight(58)
        self.input_main_text.textChanged.connect(self._on_main_text_edited)
        s1_lay.addWidget(self.input_main_text)

        pills_row = QHBoxLayout()
        pills_row.setSpacing(5)
        self.pill_only_room = QPushButton("Только аудитория")
        self.pill_only_room.setToolTip("Только аудитория и стрелка (без заголовка и подписи снизу)")
        self.pill_only_room.setProperty("checkpill", "true")
        self.pill_only_room.setCheckable(True)
        self.pill_only_room.clicked.connect(self._on_only_room_clicked)
        pills_row.addWidget(self.pill_only_room)

        self.pill_has_top = QPushButton("Заголовок сверху")
        self.pill_has_top.setProperty("checkpill", "true")
        self.pill_has_top.setCheckable(True)
        self.pill_has_top.clicked.connect(self._on_has_top_clicked)
        pills_row.addWidget(self.pill_has_top)

        self.pill_has_bottom = QPushButton("Этаж / подпись")
        self.pill_has_bottom.setProperty("checkpill", "true")
        self.pill_has_bottom.setCheckable(True)
        self.pill_has_bottom.clicked.connect(self._on_has_bottom_clicked)
        pills_row.addWidget(self.pill_has_bottom)
        pills_row.addStretch(1)
        s1_lay.addLayout(pills_row)

        self.top_text_wrap = QWidget()
        ttw_lay = QVBoxLayout(self.top_text_wrap)
        ttw_lay.setContentsMargins(0, 2, 0, 0)
        ttw_lay.setSpacing(3)
        ttw_lbl = QLabel("Заголовок сверху")
        ttw_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #475569;")
        ttw_lay.addWidget(ttw_lbl)
        self.input_top_text = QLineEdit()
        self.input_top_text.setPlaceholderText("Напр.: РЕГИСТРАЦИЯ, 7 КЛАСС, РЕЗЕРВ")
        self.input_top_text.textEdited.connect(self._on_top_text_edited)
        ttw_lay.addWidget(self.input_top_text)
        s1_lay.addWidget(self.top_text_wrap)

        self.bottom_text_wrap = QWidget()
        btw_lay = QVBoxLayout(self.bottom_text_wrap)
        btw_lay.setContentsMargins(0, 2, 0, 0)
        btw_lay.setSpacing(3)
        btw_lbl = QLabel("Этаж / подпись снизу")
        btw_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #475569;")
        btw_lay.addWidget(btw_lbl)
        self.input_bottom_text = QLineEdit()
        self.input_bottom_text.setPlaceholderText("Напр.: 2 ЭТАЖ, 4 ЭТАЖ")
        self.input_bottom_text.textEdited.connect(self._on_bottom_text_edited)
        btw_lay.addWidget(self.input_bottom_text)
        s1_lay.addWidget(self.bottom_text_wrap)

        # Directional labels box
        self.dir_box = QFrame()
        self.dir_box.setObjectName("DirBox")
        db_lay = QVBoxLayout(self.dir_box)
        db_lay.setContentsMargins(10, 8, 10, 8)
        db_lay.setSpacing(6)
        db_hdr = QHBoxLayout()
        db_title = QLabel("Надписи по направлениям стрелки")
        db_title.setStyleSheet("font-size: 12px; font-weight: 700; color: #1e40af;")
        db_hdr.addWidget(db_title)
        db_hdr.addStretch(1)
        self.btn_clear_dir = QPushButton("Сбросить")
        self.btn_clear_dir.setStyleSheet(
            "border: none; background: transparent; color: #64748b; text-decoration: underline; font-size: 11px; padding: 0;"
        )
        self.btn_clear_dir.clicked.connect(self._on_clear_dir_labels)
        db_hdr.addWidget(self.btn_clear_dir)
        db_lay.addLayout(db_hdr)

        db_hint = QLabel("Укажите, куда ведёт каждое направление (подпись сверху, аудитории ниже):")
        db_hint.setStyleSheet("font-size: 11px; color: #475569;")
        db_hint.setWordWrap(True)
        db_lay.addWidget(db_hint)

        self.dir_fields_layout = QVBoxLayout()
        self.dir_fields_layout.setSpacing(6)
        db_lay.addLayout(self.dir_fields_layout)
        self.dir_inputs: dict[str, QPlainTextEdit] = {}
        s1_lay.addWidget(self.dir_box)

        # Text stretching / spacing box
        self.spacing_box = QFrame()
        self.spacing_box.setObjectName("SpacingBox")
        sb_lay = QVBoxLayout(self.spacing_box)
        sb_lay.setContentsMargins(10, 8, 10, 8)
        sb_lay.setSpacing(6)

        sb_hdr = QHBoxLayout()
        sb_hdr.setSpacing(8)
        sb_title = QLabel("Растяжка текста (форма и интервалы)")
        sb_title.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #334155;")
        sb_hdr.addWidget(sb_title)
        sb_hdr.addStretch(1)
        self.btn_stretch_full = QPushButton("На весь лист")
        self.btn_stretch_full.setObjectName("BtnStretchFull")
        self.btn_stretch_full.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_stretch_full.setToolTip("Расширить и вытянуть текст на весь лист (только для этого указателя)")
        self.btn_stretch_full.setStyleSheet(
            "QPushButton#BtnStretchFull { background: #eff6ff; border: 1px solid #93c5fd; color: #1d4ed8; "
            "border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 700; } "
            "QPushButton#BtnStretchFull:hover { background: #dbeafe; }"
        )
        self.btn_stretch_full.clicked.connect(self._on_stretch_full_sheet)
        sb_hdr.addWidget(self.btn_stretch_full)

        self.btn_reset_spacing = QPushButton("Сбросить")
        self.btn_reset_spacing.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_spacing.setStyleSheet(
            "border: none; background: transparent; color: #2563eb; text-decoration: underline; font-size: 11px; padding: 0;"
        )
        self.btn_reset_spacing.clicked.connect(self._on_reset_spacing)
        self.btn_reset_spacing.hide()
        sb_hdr.addWidget(self.btn_reset_spacing)
        sb_lay.addLayout(sb_hdr)

        sb_grid = QGridLayout()
        sb_grid.setHorizontalSpacing(8)
        sb_grid.setVerticalSpacing(5)

        ls_lbl = QLabel("Межбукв. (интервал):")
        ls_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
        self.slider_letter_spacing = QSlider(Qt.Orientation.Horizontal)
        self.slider_letter_spacing.setRange(0, 100)
        self.slider_letter_spacing.setSingleStep(5)
        self.slider_letter_spacing.setPageStep(10)
        self.slider_letter_spacing.setToolTip("Расстояние между буквами")
        self.slider_letter_spacing.valueChanged.connect(self._on_letter_spacing_changed)
        self.lbl_letter_spacing = QLabel("0%")
        self.lbl_letter_spacing.setMinimumWidth(40)
        self.lbl_letter_spacing.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_letter_spacing.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #0f172a;")
        sb_grid.addWidget(ls_lbl, 0, 0)
        sb_grid.addWidget(self.slider_letter_spacing, 0, 1)
        sb_grid.addWidget(self.lbl_letter_spacing, 0, 2)

        lg_lbl = QLabel("Межстроч. (высота):")
        lg_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
        self.slider_line_spacing = QSlider(Qt.Orientation.Horizontal)
        self.slider_line_spacing.setRange(0, 100)
        self.slider_line_spacing.setSingleStep(5)
        self.slider_line_spacing.setPageStep(10)
        self.slider_line_spacing.setToolTip("Расстояние между строками")
        self.slider_line_spacing.valueChanged.connect(self._on_line_spacing_changed)
        self.lbl_line_spacing = QLabel("0%")
        self.lbl_line_spacing.setMinimumWidth(40)
        self.lbl_line_spacing.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_line_spacing.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #0f172a;")
        sb_grid.addWidget(lg_lbl, 1, 0)
        sb_grid.addWidget(self.slider_line_spacing, 1, 1)
        sb_grid.addWidget(self.lbl_line_spacing, 1, 2)

        sx_lbl = QLabel("Ширина букв:")
        sx_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
        self.slider_scale_x = QSlider(Qt.Orientation.Horizontal)
        self.slider_scale_x.setRange(80, 220)
        self.slider_scale_x.setValue(100)
        self.slider_scale_x.setSingleStep(5)
        self.slider_scale_x.setPageStep(10)
        self.slider_scale_x.setToolTip("Растянуть сами буквы по ширине (100% — обычный шрифт)")
        self.slider_scale_x.valueChanged.connect(self._on_scale_x_changed)
        self.lbl_scale_x = QLabel("100%")
        self.lbl_scale_x.setMinimumWidth(40)
        self.lbl_scale_x.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_scale_x.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #0f172a;")
        sb_grid.addWidget(sx_lbl, 2, 0)
        sb_grid.addWidget(self.slider_scale_x, 2, 1)
        sb_grid.addWidget(self.lbl_scale_x, 2, 2)

        sy_lbl = QLabel("Высота букв:")
        sy_lbl.setStyleSheet("font-size: 11.5px; color: #475569;")
        self.slider_scale_y = QSlider(Qt.Orientation.Horizontal)
        self.slider_scale_y.setRange(80, 240)
        self.slider_scale_y.setValue(100)
        self.slider_scale_y.setSingleStep(5)
        self.slider_scale_y.setPageStep(10)
        self.slider_scale_y.setToolTip("Растянуть сами буквы по высоте (100% — обычный шрифт)")
        self.slider_scale_y.valueChanged.connect(self._on_scale_y_changed)
        self.lbl_scale_y = QLabel("100%")
        self.lbl_scale_y.setMinimumWidth(40)
        self.lbl_scale_y.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_scale_y.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #0f172a;")
        sb_grid.addWidget(sy_lbl, 3, 0)
        sb_grid.addWidget(self.slider_scale_y, 3, 1)
        sb_grid.addWidget(self.lbl_scale_y, 3, 2)

        sb_grid.setColumnStretch(1, 1)

        sb_lay.addLayout(sb_grid)
        s1_lay.addWidget(self.spacing_box)

        ib_lay.addWidget(step1)

        # Step 2: Arrow Picker
        step2 = self._make_step_card("2", "Стрелка")
        s2_lay = step2.layout()
        self.selected_arrow_label = QLabel("Вправо")
        self.selected_arrow_label.setStyleSheet("font-size: 12px; font-weight: 700; color: #2563eb;")
        step2_hdr_lay = step2.findChild(QHBoxLayout, "StepHeaderLayout")
        if step2_hdr_lay is not None:
            step2_hdr_lay.addStretch(1)
            step2_hdr_lay.addWidget(self.selected_arrow_label)

        self.arrow_picker_scroll = QScrollArea()
        self.arrow_picker_scroll.setObjectName("ArrowPickerScroll")
        self.arrow_picker_scroll.setWidgetResizable(True)
        self.arrow_picker_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.arrow_picker_scroll.setFixedHeight(250)
        self.arrow_picker_scroll.setStyleSheet(
            "QScrollArea#ArrowPickerScroll { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }"
        )
        self.arrow_picker_body = QWidget()
        self.arrow_picker_body.setStyleSheet("background: #f8fafc;")
        self.arrow_picker_layout = QVBoxLayout(self.arrow_picker_body)
        self.arrow_picker_layout.setContentsMargins(7, 7, 7, 7)
        self.arrow_picker_layout.setSpacing(8)
        self.arrow_picker_scroll.setWidget(self.arrow_picker_body)
        s2_lay.addWidget(self.arrow_picker_scroll)

        self.arrow_btn_group = QButtonGroup(self)
        self.arrow_btn_group.setExclusive(True)
        self.arrow_buttons: dict[str, QPushButton] = {}

        self.check_dup_arrow = QCheckBox("Дублировать стрелку (2 одинаковых значка)")
        self.check_dup_arrow.setStyleSheet("font-weight: 600; font-size: 12.5px; color: #334155;")
        self.check_dup_arrow.toggled.connect(self._on_dup_arrow_toggled)
        s2_lay.addWidget(self.check_dup_arrow)

        ib_lay.addWidget(step2)

        # Step 3: Placement
        step3 = self._make_step_card("3", "Где стрелка (текст — напротив)")
        s3_lay = step3.layout()

        self.placement_dir_hint = QLabel("Надписи привязаны к каждому направлению стрелки автоматически.")
        self.placement_dir_hint.setStyleSheet(
            "font-size: 11.5px; color: #1e40af; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 7px; padding: 6px 8px;"
        )
        self.placement_dir_hint.setWordWrap(True)
        s3_lay.addWidget(self.placement_dir_hint)

        p_grid = QGridLayout()
        p_grid.setSpacing(6)
        self.place_btn_group = QButtonGroup(self)
        self.place_btn_group.setExclusive(True)
        self.place_buttons: dict[str, QPushButton] = {}

        row_idx = 0
        col_idx = 0
        for pid, label, wide in PLACEMENT_OPTIONS:
            btn = QPushButton(label)
            btn.setProperty("placebtn", "true")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _, p_val=pid: self._on_placement_selected(p_val))
            self.place_btn_group.addButton(btn)
            self.place_buttons[pid] = btn
            if wide:
                if col_idx != 0:
                    row_idx += 1
                    col_idx = 0
                p_grid.addWidget(btn, row_idx, 0, 1, 2)
                row_idx += 1
            else:
                p_grid.addWidget(btn, row_idx, col_idx)
                col_idx += 1
                if col_idx >= 2:
                    col_idx = 0
                    row_idx += 1
        s3_lay.addLayout(p_grid)
        ib_lay.addWidget(step3)

        # Extra details collapsible section
        extra_box = QFrame()
        extra_box.setObjectName("ExtraDetailsBox")
        eb_lay = QVBoxLayout(extra_box)
        eb_lay.setContentsMargins(10, 8, 10, 8)
        eb_lay.setSpacing(8)

        self.btn_toggle_extra = QPushButton("▸ Дополнительные настройки")
        self.btn_toggle_extra.setCheckable(True)
        self.btn_toggle_extra.setStyleSheet(
            "QPushButton { border: none; background: transparent; text-align: left; font-weight: 700; color: #64748b; padding: 2px 0; }"
            "QPushButton:hover { color: #0f172a; }"
        )
        self.btn_toggle_extra.toggled.connect(self._on_extra_toggled)
        eb_lay.addWidget(self.btn_toggle_extra)

        self.extra_body = QWidget()
        ex_lay = QVBoxLayout(self.extra_body)
        ex_lay.setContentsMargins(0, 4, 0, 0)
        ex_lay.setSpacing(8)

        self.check_uppercase = QCheckBox("Переводить текст в ЗАГЛАВНЫЕ буквы")
        self.check_uppercase.setChecked(True)
        self.check_uppercase.setStyleSheet("font-weight: 600; font-size: 12.5px; color: #334155;")
        self.check_uppercase.toggled.connect(self._on_uppercase_toggled)
        ex_lay.addWidget(self.check_uppercase)

        sec_sep = QFrame()
        sec_sep.setFrameShape(QFrame.Shape.HLine)
        sec_sep.setStyleSheet("color: #e2e8f0;")
        ex_lay.addWidget(sec_sep)

        self.check_secondary = QCheckBox("Добавить 2-й блок ниже (в той же части)")
        self.check_secondary.setStyleSheet("font-weight: 600; font-size: 12.5px; color: #334155;")
        self.check_secondary.toggled.connect(self._on_secondary_toggled)
        ex_lay.addWidget(self.check_secondary)

        self.secondary_fields = QWidget()
        sf_lay = QVBoxLayout(self.secondary_fields)
        sf_lay.setContentsMargins(0, 2, 0, 0)
        sf_lay.setSpacing(6)

        self.input_sec_top = QLineEdit()
        self.input_sec_top.setPlaceholderText("Заголовок 2-го блока (напр. 8-9 КЛАСС)")
        self.input_sec_top.textEdited.connect(lambda txt: self._on_sec_field("top_text", txt))
        sf_lay.addWidget(self.input_sec_top)

        self.input_sec_main = QPlainTextEdit()
        self.input_sec_main.setPlaceholderText("Аудитория 2-го блока (напр. Г-404)")
        self.input_sec_main.setFixedHeight(52)
        self.input_sec_main.textChanged.connect(
            lambda: self._on_sec_field("main_text", self.input_sec_main.toPlainText())
        )
        sf_lay.addWidget(self.input_sec_main)

        self.input_sec_bottom = QLineEdit()
        self.input_sec_bottom.setPlaceholderText("Подпись снизу (необязательно)")
        self.input_sec_bottom.textEdited.connect(lambda txt: self._on_sec_field("bottom_text", txt))
        sf_lay.addWidget(self.input_sec_bottom)

        sf_row = QHBoxLayout()
        sf_row.setSpacing(6)
        self.combo_sec_arrow = QComboBox()
        self.combo_sec_arrow.view().setPalette(build_light_palette())
        self.combo_sec_arrow.currentIndexChanged.connect(self._on_sec_arrow_changed)
        sf_row.addWidget(self.combo_sec_arrow, 1)

        self.combo_sec_place = QComboBox()
        self.combo_sec_place.view().setPalette(build_light_palette())
        for val, lbl in [
            ("auto", "Авто"),
            ("bottom", "Стрелка снизу"),
            ("top", "Стрелка сверху"),
            ("left", "Стрелка слева"),
            ("right", "Стрелка справа"),
            ("between", "В середине"),
            ("both_sides", "По бокам"),
        ]:
            self.combo_sec_place.addItem(lbl, val)
        self.combo_sec_place.currentIndexChanged.connect(self._on_sec_place_changed)
        sf_row.addWidget(self.combo_sec_place, 1)
        sf_lay.addLayout(sf_row)

        ex_lay.addWidget(self.secondary_fields)
        self.extra_body.hide()
        eb_lay.addWidget(self.extra_body)
        ib_lay.addWidget(extra_box)
        ib_lay.addStretch(1)

        ins_scroll.setWidget(ins_body)
        ai_lay.addWidget(ins_scroll, 1)

        self.inspector_stack.addWidget(active_ins)
        lay.addWidget(self.inspector_stack, 1)
        return inspector

    def _make_step_card(self, num: str, title: str) -> QFrame:
        card = QFrame()
        card.setObjectName("StepCard")
        v = QVBoxLayout(card)
        v.setContentsMargins(11, 10, 11, 10)
        v.setSpacing(8)

        hdr = QHBoxLayout()
        hdr.setObjectName("StepHeaderLayout")
        hdr.setSpacing(8)
        n_lbl = QLabel(num)
        n_lbl.setObjectName("StepNum")
        n_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        t_lbl = QLabel(title)
        t_lbl.setStyleSheet("font-size: 13.5px; font-weight: 700; color: #0f172a;")
        hdr.addWidget(n_lbl)
        hdr.addWidget(t_lbl)
        v.addLayout(hdr)
        return card

    # ------------------------------------------------------------------
    # Templates Menu & Arrow Picker
    # ------------------------------------------------------------------
    def _build_templates_menu(self) -> None:
        self.templates_menu = QMenu(self)
        self.templates_menu.setStyleSheet(
            "QMenu { background: #ffffff; border: 1px solid #cbd5e1; padding: 6px; }"
        )

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFixedSize(410, 520)
        scroll.setStyleSheet("QScrollArea { border: none; background: #ffffff; }")

        container = QWidget()
        container.setStyleSheet("background: #ffffff;")
        v = QVBoxLayout(container)
        v.setContentsMargins(4, 4, 6, 4)
        v.setSpacing(3)

        last_group = None
        for tpl in self._templates:
            grp = tpl.get("group", "")
            if grp and grp != last_group:
                g_lbl = QLabel(grp.upper())
                g_lbl.setStyleSheet(
                    "font-size: 10.5px; font-weight: 800; color: #64748b; padding: 6px 8px 2px 8px;"
                )
                v.addWidget(g_lbl)
                last_group = grp

            btn = QPushButton()
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { border: none; border-radius: 8px; padding: 5px 8px; text-align: left; background: transparent; }"
                "QPushButton:hover { background: #eff6ff; }"
            )
            btn_lay = QHBoxLayout(btn)
            btn_lay.setContentsMargins(4, 3, 4, 3)
            btn_lay.setSpacing(10)

            thumb = QLabel()
            thumb.setFixedSize(74, 52)
            pm = pil_bytes_to_pixmap(tpl["icon_png"]).scaled(
                74, 52, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            thumb.setPixmap(pm)
            thumb.setStyleSheet("border: 1px solid #e2e8f0; border-radius: 5px; background: #fff;")
            btn_lay.addWidget(thumb)

            meta = QVBoxLayout()
            meta.setSpacing(2)
            t1 = QLabel(tpl["title"])
            t1.setStyleSheet("font-size: 12.5px; font-weight: 700; color: #0f172a; background: transparent;")
            fmt = tpl["sheet"].get("format", "A4")
            t2 = QLabel(f"{tpl['description']} ({fmt})")
            t2.setWordWrap(True)
            t2.setStyleSheet("font-size: 11px; color: #64748b; background: transparent;")
            meta.addWidget(t1)
            meta.addWidget(t2)
            btn_lay.addLayout(meta, 1)

            btn.setFixedHeight(64)
            btn.clicked.connect(lambda _, item=tpl: self._add_template(item))
            v.addWidget(btn)

        v.addStretch(1)
        scroll.setWidget(container)

        act = QWidgetAction(self.templates_menu)
        act.setDefaultWidget(scroll)
        self.templates_menu.addAction(act)

    def _open_templates_menu(self, anchor: QWidget | None = None) -> None:
        target = anchor if isinstance(anchor, QWidget) else self.btn_templates
        pos = target.mapToGlobal(target.rect().bottomLeft())
        self.templates_menu.popup(pos)

    def _add_template(self, tpl: dict) -> None:
        self.templates_menu.close()
        sh = SheetConfig.model_validate(json.loads(json.dumps(tpl["sheet"], ensure_ascii=False)))
        sh.id = _uid()
        self.sheets.append(sh)
        self.selected_index = len(self.sheets) - 1
        self.active_side = "left"
        self._on_state_changed(scroll_active=True)
        self.show_toast(f"Добавлен шаблон «{tpl['title']}»")

    def _get_arrow_qicon(self, arrow_id: str, style: VisualStyle) -> QIcon:
        key = (arrow_id, style)
        if key not in self._arrow_icon_cache:
            import io
            img = render_arrow_image(arrow_id, 96, 68, style=style, expand=False)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            self._arrow_icon_cache[key] = QIcon(pil_bytes_to_pixmap(buf.getvalue()))
        return self._arrow_icon_cache[key]

    def _populate_arrow_picker(self, style: VisualStyle) -> None:
        if self._arrows_loaded_style == style and self.arrow_buttons:
            return
        self._arrows_loaded_style = style

        while self.arrow_picker_layout.count():
            item = self.arrow_picker_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for btn in list(self.arrow_buttons.values()):
            self.arrow_btn_group.removeButton(btn)
        self.arrow_buttons.clear()

        groups: dict[str, list[dict]] = {}
        for item in ARROW_CATALOG:
            groups.setdefault(item["group"], []).append(item)

        for grp_name, items in groups.items():
            grp_lbl = QLabel(grp_name.upper())
            grp_lbl.setStyleSheet("font-size: 10px; font-weight: 700; color: #64748b; background: transparent;")
            self.arrow_picker_layout.addWidget(grp_lbl)

            grid = QGridLayout()
            grid.setSpacing(5)
            for c in range(4):
                grid.setColumnStretch(c, 1)
            for idx, item in enumerate(items):
                aid = item["id"]
                btn = QPushButton()
                btn.setProperty("arrowbtn", "true")
                btn.setCheckable(True)
                btn.setMinimumWidth(0)
                btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                btn.setFixedHeight(64)
                btn.setCursor(Qt.CursorShape.PointingHandCursor)

                b_lay = QVBoxLayout(btn)
                b_lay.setContentsMargins(2, 4, 2, 4)
                b_lay.setSpacing(2)
                b_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

                if aid == "none":
                    mark = QLabel("∅")
                    mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    mark.setStyleSheet("font-size: 18px; color: #64748b; background: transparent;")
                    b_lay.addWidget(mark)
                else:
                    icon_lbl = QLabel()
                    icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
                    icon_lbl.setStyleSheet("background: transparent;")
                    pm = self._get_arrow_qicon(aid, style).pixmap(QSize(40, 28))
                    icon_lbl.setPixmap(pm)
                    b_lay.addWidget(icon_lbl)

                txt = QLabel(item["label"])
                txt.setAlignment(Qt.AlignmentFlag.AlignCenter)
                txt.setWordWrap(True)
                txt.setStyleSheet("font-size: 9px; font-weight: 600; color: #334155; background: transparent;")
                b_lay.addWidget(txt)

                btn.clicked.connect(lambda _, a_id=aid: self._on_arrow_selected(a_id))
                self.arrow_btn_group.addButton(btn)
                self.arrow_buttons[aid] = btn
                grid.addWidget(btn, idx // 4, idx % 4)
            self.arrow_picker_layout.addLayout(grid)

        self.arrow_picker_layout.addStretch(1)

    def _populate_sec_arrow_combo(self) -> None:
        self.combo_sec_arrow.clear()
        for item in ARROW_CATALOG:
            self.combo_sec_arrow.addItem(f"{item['symbol']}  {item['label']}", item["id"])

    # ------------------------------------------------------------------
    # State Helpers
    # ------------------------------------------------------------------
    def current_sheet(self) -> SheetConfig | None:
        if not self.sheets or self.selected_index < 0 or self.selected_index >= len(self.sheets):
            return None
        return self.sheets[self.selected_index]

    def active_panel(self) -> SignPanel | None:
        sh = self.current_sheet()
        if sh is None:
            return None
        if sh.layout == "split" and self.active_side == "right":
            return sh.right
        return sh.left

    def show_toast(self, msg: str) -> None:
        self.toast_label.setText(msg)
        self.toast_label.adjustSize()
        cw = self.centralWidget().width()
        ch = self.centralWidget().height()
        x = max(12, (cw - self.toast_label.width()) // 2)
        y = max(12, ch - self.toast_label.height() - 22)
        self.toast_label.move(x, y)
        self.toast_label.show()
        self.toast_label.raise_()
        self._toast_timer.start(2800)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.toast_label.isVisible() and self.centralWidget():
            cw = self.centralWidget().width()
            ch = self.centralWidget().height()
            self.toast_label.move(
                max(12, (cw - self.toast_label.width()) // 2),
                max(12, ch - self.toast_label.height() - 22),
            )

    # ------------------------------------------------------------------
    # Render Synchronization
    # ------------------------------------------------------------------
    def _render_summary(self) -> None:
        total = len(self.sheets)
        a3 = sum(1 for s in self.sheets if s.format == "A3")
        a4 = sum(1 for s in self.sheets if s.format == "A4")
        self.summary_pill.setText(f"Листов: {total} · A3: {a3} · A4: {a4}")

        has_any = total > 0
        self.btn_export_pdf.setEnabled(has_any)
        self.btn_export_docx.setEnabled(has_any)
        self.btn_save_cfg.setEnabled(has_any)

        if a3 > 0 and a4 > 0:
            self.btn_export_pdf.setText("⬇ Скачать 2 PDF (А3 + А4)")
            self.btn_export_docx.setText("⬇ 2 DOCX")
        elif a3 > 0:
            self.btn_export_pdf.setText(f"⬇ Скачать PDF (А3 · {a3})")
            self.btn_export_docx.setText("⬇ DOCX")
        elif a4 > 0:
            self.btn_export_pdf.setText(f"⬇ Скачать PDF (А4 · {a4})")
            self.btn_export_docx.setText("⬇ DOCX")
        else:
            self.btn_export_pdf.setText("⬇ Скачать PDF")
            self.btn_export_docx.setText("⬇ DOCX")

    def _render_sheet_list(self, scroll_active: bool = False) -> None:
        while self.sheet_list_layout.count():
            item = self.sheet_list_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        active_widget: QWidget | None = None
        total = len(self.sheets)
        for idx, sh in enumerate(self.sheets):
            is_act = idx == self.selected_index
            card = SheetCardWidget(idx, sh, is_act, total)
            card.selected.connect(self._on_sheet_selected)
            card.formatToggled.connect(self._on_card_format_toggled)
            card.actionTriggered.connect(self._on_card_action)
            self.sheet_list_layout.addWidget(card)
            if is_act:
                active_widget = card

        self.sheet_list_layout.addStretch(1)
        if scroll_active and active_widget is not None:
            QTimer.singleShot(0, lambda w=active_widget: self.sheet_list_scroll.ensureWidgetVisible(w))

    def _render_toolbar_and_preview_meta(self) -> None:
        sh = self.current_sheet()
        has_sh = sh is not None
        self.preview_toolbar.setVisible(has_sh)
        self.preview_stack.setCurrentIndex(1 if has_sh else 0)
        if sh is None:
            return

        self._syncing_ui = True
        try:
            self.seg_a3.setChecked(sh.format == "A3")
            self.seg_a4.setChecked(sh.format == "A4")
            self.seg_single.setChecked(sh.layout == "single")
            self.seg_split.setChecked(sh.layout == "split")
            idx = self.combo_style.findData(sh.style)
            if idx >= 0:
                self.combo_style.setCurrentIndex(idx)
        finally:
            self._syncing_ui = False

        dims = "420 × 297 мм" if sh.format == "A3" else "297 × 210 мм"
        lay_txt = "Разделённый 50/50" if sh.layout == "split" else "Целый лист"
        self.paper_meta.setText(f"{sh.format} · Альбомная · {dims} · {lay_txt}")
        self.preview_canvas.update_split_state(sh.layout == "split", self.active_side)

    def _render_inspector(self) -> None:
        sh = self.current_sheet()
        if sh is None:
            self._last_rendered_sheet_id = None
            self.inspector_stack.setCurrentIndex(0)
            return

        self.inspector_stack.setCurrentIndex(1)
        same_sheet = self._last_rendered_sheet_id == sh.id
        self._last_rendered_sheet_id = sh.id

        self._populate_arrow_picker(sh.style)

        self._syncing_ui = True
        try:
            self.split_controls.setVisible(sh.layout == "split")

            has_hdr = bool(sh.shared_header.strip()) or (same_sheet and self.check_shared_header.isChecked())
            self.check_shared_header.setChecked(has_hdr)
            self.input_shared_header.setVisible(has_hdr)
            self.input_shared_header.setText(sh.shared_header)

            has_ftr = bool(sh.shared_footer.strip()) or (same_sheet and self.check_shared_footer.isChecked())
            self.check_shared_footer.setChecked(has_ftr)
            self.input_shared_footer.setVisible(has_ftr)
            self.input_shared_footer.setPlainText(sh.shared_footer)

            self.tab_left.setChecked(self.active_side == "left")
            self.tab_right.setChecked(self.active_side == "right")
            self.btn_copy_side.setText("Дубль → вправо" if self.active_side == "left" else "← Дубль влево")

            p = self.active_panel()
            assert p is not None
            self.input_main_text.setPlainText(p.main_text)
            self.input_top_text.setText(p.top_text)
            self.input_bottom_text.setText(p.bottom_text)
            self.check_uppercase.setChecked(p.uppercase)
            self.check_dup_arrow.setChecked(p.duplicate_arrow)

            ls_pct = max(0, min(100, int(round(getattr(p, "letter_spacing", 0.0) * 100))))
            lg_val = getattr(p, "line_spacing", 0.14)
            lg_pct = max(0, min(100, int(round(((lg_val - 0.14) / 0.66) * 100))))
            sx_pct = max(80, min(220, int(round(getattr(p, "text_scale_x", 1.0) * 100))))
            sy_pct = max(80, min(240, int(round(getattr(p, "text_scale_y", 1.0) * 100))))
            self.slider_letter_spacing.setValue(ls_pct)
            self.lbl_letter_spacing.setText(f"{ls_pct}%")
            self.slider_line_spacing.setValue(lg_pct)
            self.lbl_line_spacing.setText(f"{lg_pct}%")
            self.slider_scale_x.setValue(sx_pct)
            self.lbl_scale_x.setText(f"{sx_pct}%")
            self.slider_scale_y.setValue(sy_pct)
            self.lbl_scale_y.setText(f"{sy_pct}%")
            self.btn_reset_spacing.setVisible(ls_pct > 0 or lg_pct > 0 or sx_pct != 100 or sy_pct != 100)

            self._sync_field_pills(p)

            if p.arrow in self.arrow_buttons:
                self.arrow_buttons[p.arrow].setChecked(True)
            found_arrow = next((a for a in ARROW_CATALOG if a["id"] == p.arrow), None)
            self.selected_arrow_label.setText(found_arrow["label"] if found_arrow else "")

            place = p.arrow_placement or "auto"
            if place in self.place_buttons:
                self.place_buttons[place].setChecked(True)

            has_sec = p.secondary is not None
            self.check_secondary.setChecked(has_sec)
            self.secondary_fields.setVisible(has_sec)
            if p.secondary is not None:
                self.input_sec_top.setText(p.secondary.top_text)
                self.input_sec_main.setPlainText(p.secondary.main_text)
                self.input_sec_bottom.setText(p.secondary.bottom_text)
                ai = self.combo_sec_arrow.findData(p.secondary.arrow)
                if ai >= 0:
                    self.combo_sec_arrow.setCurrentIndex(ai)
                pi = self.combo_sec_place.findData(p.secondary.arrow_placement)
                if pi >= 0:
                    self.combo_sec_place.setCurrentIndex(pi)
        finally:
            self._syncing_ui = False

        self._render_directional_box(p)

    def _sync_field_pills(self, p: SignPanel) -> None:
        has_top = bool(p.top_text.strip())
        has_bot = bool(p.bottom_text.strip())
        only_room = not has_top and not has_bot
        self.pill_only_room.setChecked(only_room)
        self.pill_has_top.setChecked(has_top)
        self.pill_has_bottom.setChecked(has_bot)
        self.top_text_wrap.setVisible(has_top)
        self.bottom_text_wrap.setVisible(has_bot)

    def _render_directional_box(self, p: SignPanel) -> None:
        while self.dir_fields_layout.count():
            item = self.dir_fields_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        self.dir_inputs.clear()

        defs = MULTI_DIR_BRANCH_DEFS.get(p.arrow)
        if not defs:
            self.dir_box.hide()
            self._update_directional_hints(p)
            return

        self.dir_box.show()
        vals = _get_effective_dir_values(p)
        for key, lbl_txt, placeholder in defs:
            wrap = QWidget()
            wl = QVBoxLayout(wrap)
            wl.setContentsMargins(0, 0, 0, 0)
            wl.setSpacing(2)
            lbl = QLabel(lbl_txt)
            lbl.setStyleSheet("font-size: 11.5px; font-weight: 700; color: #1e293b;")
            wl.addWidget(lbl)

            ta = QPlainTextEdit()
            ta.setFixedHeight(52)
            ta.setPlaceholderText(placeholder)
            ta.setPlainText(vals.get(key, ""))
            ta.textChanged.connect(lambda k=key, widget=ta: self._on_dir_label_edited(k, widget.toPlainText()))
            wl.addWidget(ta)
            self.dir_inputs[key] = ta
            self.dir_fields_layout.addWidget(wrap)

        self._update_directional_hints(p)

    def _update_directional_hints(self, p: SignPanel) -> None:
        active = _is_directional_mode_active(p)
        has_explicit = _normalize_dir_labels(p.dir_labels) is not None
        self.placement_dir_hint.setVisible(active)
        self.btn_clear_dir.setVisible(has_explicit or _has_legacy_directional_secondary(p))

    def _schedule_preview(self, delay_ms: int = 90) -> None:
        self._preview_timer.stop()
        if self.current_sheet() is None:
            self.preview_canvas.set_preview(None, False, "left")
            return
        if delay_ms <= 0:
            self._run_preview_render()
        else:
            self._preview_timer.start(delay_ms)

    def _run_preview_render(self) -> None:
        sh = self.current_sheet()
        if sh is None:
            return
        self._preview_seq += 1
        seq = self._preview_seq
        task = _PreviewRenderTask(seq, sh)
        self._active_tasks.add(task)
        task.signals.finished.connect(lambda s, b, t=task: self._on_preview_ready(t, s, b))
        task.signals.failed.connect(lambda s, err, t=task: self._on_preview_failed(t, s, err))
        self._thread_pool.start(task)

    def _on_preview_ready(self, task: _PreviewRenderTask, seq: int, png_bytes: bytes) -> None:
        self._active_tasks.discard(task)
        if seq != self._preview_seq:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        pm = pil_bytes_to_pixmap(png_bytes)
        self.preview_canvas.set_preview(pm, sh.layout == "split", self.active_side)

    def _on_preview_failed(self, task: _PreviewRenderTask, seq: int, err: str) -> None:
        self._active_tasks.discard(task)
        if seq == self._preview_seq:
            self.show_toast(f"Ошибка предпросмотра: {err}")

    def _on_panel_edited(self) -> None:
        if self._syncing_ui:
            return
        self.has_unexported_data = len(self.sheets) > 0
        self._render_sheet_list(scroll_active=False)
        self._render_summary()
        self._schedule_preview(90)

    def _on_state_changed(self, initial: bool = False, scroll_active: bool = False) -> None:
        if not initial:
            self.has_unexported_data = len(self.sheets) > 0
        self._render_summary()
        self._render_sheet_list(scroll_active=scroll_active)
        self._render_toolbar_and_preview_meta()
        self._render_inspector()
        self._schedule_preview(0 if scroll_active else 15)

    # ------------------------------------------------------------------
    # Actions & Event Handlers
    # ------------------------------------------------------------------
    def add_new_blank_sheet(self) -> None:
        cur = self.current_sheet()
        sh = SheetConfig(
            id=_uid(),
            format=cur.format if cur else "A4",
            layout="single",
            style=cur.style if cur else "modern",
            left=SignPanel(main_text="АУДИТОРИЯ", arrow="right"),
            right=_default_right_panel(),
        )
        self.sheets.append(sh)
        self.selected_index = len(self.sheets) - 1
        self.active_side = "left"
        self._on_state_changed(scroll_active=True)

    def _on_sheet_selected(self, idx: int) -> None:
        if 0 <= idx < len(self.sheets):
            self.selected_index = idx
            self.active_side = "left"
            self._on_state_changed()

    def _on_card_format_toggled(self, idx: int) -> None:
        if 0 <= idx < len(self.sheets):
            sh = self.sheets[idx]
            sh.format = "A4" if sh.format == "A3" else "A3"
            self._on_state_changed()

    def _on_card_action(self, idx: int, act: str) -> None:
        if not (0 <= idx < len(self.sheets)):
            return
        if act == "up" and idx > 0:
            item = self.sheets.pop(idx)
            self.sheets.insert(idx - 1, item)
            self.selected_index = idx - 1
        elif act == "down" and idx < len(self.sheets) - 1:
            item = self.sheets.pop(idx)
            self.sheets.insert(idx + 1, item)
            self.selected_index = idx + 1
        elif act == "dup":
            copy = self.sheets[idx].model_copy(deep=True)
            copy.id = _uid()
            self.sheets.insert(idx + 1, copy)
            self.selected_index = idx + 1
        elif act == "del":
            self.sheets.pop(idx)
            if not self.sheets:
                self.selected_index = -1
            elif self.selected_index >= len(self.sheets):
                self.selected_index = len(self.sheets) - 1
        self._on_state_changed()

    def _set_all_formats(self, fmt: PageFormat) -> None:
        if not self.sheets:
            return
        for s in self.sheets:
            s.format = fmt
        self._on_state_changed()
        self.show_toast(f"Все листы переведены в {fmt}")

    def _clear_all_sheets(self) -> None:
        self.sheets.clear()
        self.selected_index = -1
        self.active_side = "left"
        self._on_state_changed()
        self.show_toast("Список листов очищен")

    def _set_current_format(self, fmt: PageFormat) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        sh.format = fmt
        self._on_state_changed()

    def _set_current_layout(self, layout: str) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        sh.layout = "split" if layout == "split" else "single"
        if sh.layout == "single":
            self.active_side = "left"
        self._on_state_changed()

    def _on_style_changed(self) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        sh.style = self.combo_style.currentData() or "modern"
        self._on_state_changed()

    def _on_canvas_side_clicked(self, side: str) -> None:
        sh = self.current_sheet()
        if sh is None or sh.layout != "split":
            return
        self.active_side = side
        self._render_toolbar_and_preview_meta()
        self._render_inspector()

    def _switch_side(self, side: str) -> None:
        self.active_side = side
        self._render_toolbar_and_preview_meta()
        self._render_inspector()

    def _copy_side(self) -> None:
        sh = self.current_sheet()
        if sh is None:
            return
        if self.active_side == "left":
            sh.right = sh.left.model_copy(deep=True)
            self.show_toast("Левая часть скопирована в правую")
        else:
            sh.left = sh.right.model_copy(deep=True)
            self.show_toast("Правая часть скопирована в левую")
        self._on_state_changed()

    def _swap_sides(self) -> None:
        sh = self.current_sheet()
        if sh is None:
            return
        sh.left, sh.right = sh.right, sh.left
        self._on_state_changed()
        self.show_toast("Стороны поменяны местами")

    def _on_shared_header_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        self.input_shared_header.setVisible(checked)
        if not checked:
            sh.shared_header = ""
            self._syncing_ui = True
            self.input_shared_header.clear()
            self._syncing_ui = False
            self._on_panel_edited()
        else:
            self.input_shared_header.setFocus()

    def _on_shared_header_edited(self, text: str) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        sh.shared_header = text
        self._on_panel_edited()

    def _on_shared_footer_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        self.input_shared_footer.setVisible(checked)
        if not checked:
            sh.shared_footer = ""
            self._syncing_ui = True
            self.input_shared_footer.clear()
            self._syncing_ui = False
            self._on_panel_edited()
        else:
            self.input_shared_footer.setFocus()

    def _on_shared_footer_edited(self) -> None:
        if self._syncing_ui:
            return
        sh = self.current_sheet()
        if sh is None:
            return
        sh.shared_footer = self.input_shared_footer.toPlainText()
        self._on_panel_edited()

    def _on_main_text_edited(self) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.main_text = self.input_main_text.toPlainText()
        self._on_panel_edited()

    def _on_only_room_clicked(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        self._syncing_ui = True
        try:
            if checked:
                p.top_text = ""
                p.bottom_text = ""
                self.input_top_text.clear()
                self.input_bottom_text.clear()
                self.pill_has_top.setChecked(False)
                self.pill_has_bottom.setChecked(False)
                self.top_text_wrap.hide()
                self.bottom_text_wrap.hide()
            else:
                self.pill_has_top.setChecked(True)
                self.top_text_wrap.show()
                self.input_top_text.setFocus()
        finally:
            self._syncing_ui = False
        if checked:
            self._on_panel_edited()

    def _on_has_top_clicked(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        self.top_text_wrap.setVisible(checked)
        self._syncing_ui = True
        try:
            if not checked:
                p.top_text = ""
                self.input_top_text.clear()
                self.pill_only_room.setChecked(not p.bottom_text.strip())
            else:
                self.pill_only_room.setChecked(False)
                self.input_top_text.setFocus()
        finally:
            self._syncing_ui = False
        if not checked:
            self._on_panel_edited()

    def _on_has_bottom_clicked(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        self.bottom_text_wrap.setVisible(checked)
        self._syncing_ui = True
        try:
            if not checked:
                p.bottom_text = ""
                self.input_bottom_text.clear()
                self.pill_only_room.setChecked(not p.top_text.strip())
            else:
                self.pill_only_room.setChecked(False)
                self.input_bottom_text.setFocus()
        finally:
            self._syncing_ui = False
        if not checked:
            self._on_panel_edited()

    def _on_top_text_edited(self, text: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.top_text = text
        self._syncing_ui = True
        self.pill_only_room.setChecked(not p.top_text.strip() and not p.bottom_text.strip())
        self._syncing_ui = False
        self._on_panel_edited()

    def _on_bottom_text_edited(self, text: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.bottom_text = text
        self._syncing_ui = True
        self.pill_only_room.setChecked(not p.top_text.strip() and not p.bottom_text.strip())
        self._syncing_ui = False
        self._on_panel_edited()

    def _on_dir_label_edited(self, key: str, value: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        if p.dir_labels is None:
            was_legacy = _has_legacy_directional_secondary(p)
            eff = _get_effective_dir_values(p)
            p.dir_labels = DirectionalLabels(**eff)
            if was_legacy:
                p.top_text = ""
                p.main_text = ""
                p.bottom_text = ""
                p.secondary = None
                self._syncing_ui = True
                self.input_top_text.clear()
                self.input_main_text.clear()
                self.input_bottom_text.clear()
                self._sync_field_pills(p)
                self.check_secondary.setChecked(False)
                self.secondary_fields.hide()
                self._syncing_ui = False

        setattr(p.dir_labels, key, value)
        p.dir_labels = _normalize_dir_labels(p.dir_labels)
        self._update_directional_hints(p)
        self._on_panel_edited()

    def _on_clear_dir_labels(self) -> None:
        p = self.active_panel()
        if p is None:
            return
        p.dir_labels = None
        if _has_legacy_directional_secondary(p):
            p.secondary = None
        self._render_inspector()
        self._on_panel_edited()

    def _on_arrow_selected(self, arrow_id: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.arrow = arrow_id  # type: ignore[assignment]
        found = next((a for a in ARROW_CATALOG if a["id"] == arrow_id), None)
        self.selected_arrow_label.setText(found["label"] if found else "")
        self._render_directional_box(p)
        self._on_panel_edited()

    def _on_dup_arrow_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.duplicate_arrow = checked
        self._on_panel_edited()

    def _on_placement_selected(self, place: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.arrow_placement = place  # type: ignore[assignment]
        self._on_panel_edited()

    def _on_extra_toggled(self, expanded: bool) -> None:
        self.btn_toggle_extra.setText(
            "▾ Дополнительные настройки" if expanded else "▸ Дополнительные настройки"
        )
        self.extra_body.setVisible(expanded)

    def _has_custom_spacing(self) -> bool:
        return (
            self.slider_letter_spacing.value() > 0
            or self.slider_line_spacing.value() > 0
            or self.slider_scale_x.value() != 100
            or self.slider_scale_y.value() != 100
        )

    def _on_letter_spacing_changed(self, value: int) -> None:
        self.lbl_letter_spacing.setText(f"{value}%")
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.letter_spacing = round(value / 100.0, 2)
        if p.secondary is not None:
            p.secondary.letter_spacing = p.letter_spacing
        self.btn_reset_spacing.setVisible(self._has_custom_spacing())
        self._on_panel_edited()

    def _on_line_spacing_changed(self, value: int) -> None:
        self.lbl_line_spacing.setText(f"{value}%")
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.line_spacing = round(0.14 + (value / 100.0) * 0.66, 3)
        if p.secondary is not None:
            p.secondary.line_spacing = p.line_spacing
        self.btn_reset_spacing.setVisible(self._has_custom_spacing())
        self._on_panel_edited()

    def _on_scale_x_changed(self, value: int) -> None:
        self.lbl_scale_x.setText(f"{value}%")
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.text_scale_x = round(value / 100.0, 2)
        if p.secondary is not None:
            p.secondary.text_scale_x = p.text_scale_x
        self.btn_reset_spacing.setVisible(self._has_custom_spacing())
        self._on_panel_edited()

    def _on_scale_y_changed(self, value: int) -> None:
        self.lbl_scale_y.setText(f"{value}%")
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.text_scale_y = round(value / 100.0, 2)
        if p.secondary is not None:
            p.secondary.text_scale_y = p.text_scale_y
        self.btn_reset_spacing.setVisible(self._has_custom_spacing())
        self._on_panel_edited()

    def _on_stretch_full_sheet(self) -> None:
        p = self.active_panel()
        if p is None:
            return
        p.letter_spacing = 0.16
        p.text_scale_x = 1.15
        p.text_scale_y = 2.20
        if p.secondary is not None:
            p.secondary.letter_spacing = 0.16
            p.secondary.text_scale_x = 1.15
            p.secondary.text_scale_y = 2.20
        self._syncing_ui = True
        try:
            self.slider_letter_spacing.setValue(16)
            self.lbl_letter_spacing.setText("16%")
            self.slider_scale_x.setValue(115)
            self.lbl_scale_x.setText("115%")
            self.slider_scale_y.setValue(220)
            self.lbl_scale_y.setText("220%")
            self.btn_reset_spacing.show()
        finally:
            self._syncing_ui = False
        self._on_panel_edited()
        self.show_toast("Текст расширен на весь лист (только для этого указателя)")

    def _on_reset_spacing(self) -> None:
        p = self.active_panel()
        if p is None:
            return
        p.letter_spacing = 0.0
        p.line_spacing = 0.14
        p.text_scale_x = 1.0
        p.text_scale_y = 1.0
        if p.secondary is not None:
            p.secondary.letter_spacing = 0.0
            p.secondary.line_spacing = 0.14
            p.secondary.text_scale_x = 1.0
            p.secondary.text_scale_y = 1.0
        self._syncing_ui = True
        try:
            self.slider_letter_spacing.setValue(0)
            self.lbl_letter_spacing.setText("0%")
            self.slider_line_spacing.setValue(0)
            self.lbl_line_spacing.setText("0%")
            self.slider_scale_x.setValue(100)
            self.lbl_scale_x.setText("100%")
            self.slider_scale_y.setValue(100)
            self.lbl_scale_y.setText("100%")
            self.btn_reset_spacing.hide()
        finally:
            self._syncing_ui = False
        self._on_panel_edited()

    def _on_uppercase_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        p.uppercase = checked
        self._on_panel_edited()

    def _on_secondary_toggled(self, checked: bool) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is None:
            return
        if checked:
            if p.secondary is None:
                p.secondary = SubSignBlock(
                    top_text="",
                    main_text="АУД. 2",
                    bottom_text="",
                    arrow="none",
                    letter_spacing=getattr(p, "letter_spacing", 0.0),
                    line_spacing=getattr(p, "line_spacing", 0.14),
                    text_scale_x=getattr(p, "text_scale_x", 1.0),
                    text_scale_y=getattr(p, "text_scale_y", 1.0),
                )
        else:
            p.secondary = None
        self._render_inspector()
        self._on_panel_edited()

    def _on_sec_field(self, field_name: str, value: str) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is not None and p.secondary is not None:
            setattr(p.secondary, field_name, value)
            self._on_panel_edited()

    def _on_sec_arrow_changed(self) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is not None and p.secondary is not None:
            p.secondary.arrow = self.combo_sec_arrow.currentData() or "none"
            self._on_panel_edited()

    def _on_sec_place_changed(self) -> None:
        if self._syncing_ui:
            return
        p = self.active_panel()
        if p is not None and p.secondary is not None:
            p.secondary.arrow_placement = self.combo_sec_place.currentData() or "auto"
            self._on_panel_edited()

    # ------------------------------------------------------------------
    # Save / Load JSON Config & Drag-and-Drop
    # ------------------------------------------------------------------
    def export_config_file(self) -> bool:
        if not self.sheets:
            self.show_toast("Сначала добавьте хотя бы один лист")
            return False
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        default_name = str(self._last_export_dir / f"указатели_конфиг_{stamp}.json")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить конфигурацию указателей",
            default_name,
            "JSON файлы (*.json)",
        )
        if not path:
            return False
        out_path = Path(path)
        self._last_export_dir = out_path.parent
        payload = {
            "app": "ykazateli-mpei",
            "version": 1,
            "exported_at": datetime.now().isoformat(),
            "selectedIndex": self.selected_index,
            "sheets": [s.model_dump() for s in self.sheets],
        }
        out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
        self.has_unexported_data = False
        self.show_toast(f"Конфигурация сохранена ({len(self.sheets)} лист.)")
        return True

    def open_config_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Загрузить конфигурацию указателей",
            str(self._last_export_dir),
            "JSON файлы (*.json);;Все файлы (*.*)",
        )
        if path:
            self._last_export_dir = Path(path).parent
            self.load_config_path(Path(path))

    def load_config_path(self, path: Path) -> bool:
        try:
            raw_text = path.read_text(encoding="utf-8")
            parsed = json.loads(raw_text)
            raw_sheets = None
            sel_idx = 0
            if isinstance(parsed, list):
                raw_sheets = parsed
            elif isinstance(parsed, dict) and isinstance(parsed.get("sheets"), list):
                raw_sheets = parsed["sheets"]
                if isinstance(parsed.get("selectedIndex"), int):
                    sel_idx = parsed["selectedIndex"]
            elif isinstance(parsed, dict) and ("left" in parsed or "format" in parsed):
                raw_sheets = [parsed]

            if not raw_sheets:
                self.show_toast("В файле не найдено ни одного листа указателей")
                return False

            loaded = [SheetConfig.model_validate(item) for item in raw_sheets]
            for s in loaded:
                if not s.id:
                    s.id = _uid()

            if not self.sheets:
                self._apply_loaded_sheets(loaded, sel_idx, "replace", path.name)
            else:
                msg = QMessageBox(self)
                msg.setWindowTitle("Загрузка конфигурации")
                msg.setText(
                    f"В файле «{path.name}» найдено листов: {len(loaded)}.\n"
                    "Заменить текущие листы или добавить в конец списка?"
                )
                btn_replace = msg.addButton("Заменить текущие", QMessageBox.ButtonRole.AcceptRole)
                btn_append = msg.addButton("Добавить в конец", QMessageBox.ButtonRole.ActionRole)
                msg.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
                msg.exec()
                clicked = msg.clickedButton()
                if clicked == btn_replace:
                    self._apply_loaded_sheets(loaded, sel_idx, "replace", path.name)
                elif clicked == btn_append:
                    self._apply_loaded_sheets(loaded, sel_idx, "append", path.name)
            return True
        except Exception as exc:
            self.show_toast(f"Неверный формат .json: {exc}")
            return False

    def _apply_loaded_sheets(
        self, loaded: list[SheetConfig], sel_idx: int, mode: str, filename: str
    ) -> None:
        if mode == "append":
            prev_len = len(self.sheets)
            for s in loaded:
                s.id = _uid()
            self.sheets.extend(loaded)
            self.selected_index = prev_len
            self.active_side = "left"
            self._on_state_changed(scroll_active=True)
            self.show_toast(f"Добавлено листов: {len(loaded)} из «{filename}»")
        else:
            self.sheets = loaded
            self.selected_index = min(max(0, sel_idx), len(self.sheets) - 1)
            self.active_side = "left"
            self._on_state_changed(initial=True, scroll_active=True)
            self.has_unexported_data = False
            self.show_toast(f"Загружена конфигурация: {len(self.sheets)} лист.")

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".json"):
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile() and url.toLocalFile().lower().endswith(".json"):
                    self.load_config_path(Path(url.toLocalFile()))
                    event.acceptProposedAction()
                    return
        super().dropEvent(event)

    # ------------------------------------------------------------------
    # Export PDF / DOCX
    # ------------------------------------------------------------------
    def _export_files(self, kind: str = "pdf", silent_modal: bool = False) -> bool:
        a3_count = sum(1 for s in self.sheets if s.format == "A3")
        a4_count = sum(1 for s in self.sheets if s.format == "A4")
        formats: list[PageFormat] = []
        if a3_count > 0:
            formats.append("A3")
        if a4_count > 0:
            formats.append("A4")
        if not formats:
            return False

        is_pdf = kind == "pdf"
        ext = "pdf" if is_pdf else "docx"
        builder = build_pdf_bytes if is_pdf else build_docx_bytes

        saved_paths: list[Path] = []
        if len(formats) == 1:
            fmt = formats[0]
            default_file = self._last_export_dir / f"указатели_{'А3' if fmt == 'A3' else 'А4'}.{ext}"
            flt = "PDF файлы (*.pdf)" if is_pdf else "Word документы (*.docx)"
            chosen, _ = QFileDialog.getSaveFileName(
                self,
                f"Сохранить указатели ({fmt})",
                str(default_file),
                flt,
            )
            if not chosen:
                return False
            out_path = Path(chosen)
            if out_path.suffix.lower() != f".{ext}":
                out_path = out_path.with_suffix(f".{ext}")
            self._last_export_dir = out_path.parent
            targets = [(fmt, out_path)]
        else:
            chosen_dir = QFileDialog.getExistingDirectory(
                self,
                f"Выберите папку для сохранения указателей А3 и А4 (.{ext})",
                str(self._last_export_dir),
            )
            if not chosen_dir:
                return False
            out_dir = Path(chosen_dir)
            self._last_export_dir = out_dir
            targets = [
                ("A3", out_dir / f"указатели_А3.{ext}"),
                ("A4", out_dir / f"указатели_А4.{ext}"),
            ]

        self.btn_export_pdf.setEnabled(False)
        self.btn_export_docx.setEnabled(False)
        self.btn_export_pdf.setText("Генерация...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            for fmt, out_path in targets:
                data = builder(self.sheets, fmt)
                out_path.write_bytes(data)
                saved_paths.append(out_path)
            self.has_unexported_data = False
        except Exception as exc:
            QMessageBox.critical(self, "Ошибка экспорта", f"Не удалось создать файл:\n{exc}")
            return False
        finally:
            QApplication.restoreOverrideCursor()
            self._render_summary()

        if not silent_modal and saved_paths:
            self._show_export_done_dialog(saved_paths, is_pdf)
        elif saved_paths:
            self.show_toast(f"Сохранено: {', '.join(p.name for p in saved_paths)}")
        return True

    def _show_export_done_dialog(self, paths: list[Path], is_pdf: bool) -> None:
        dlg = QDialog(self)
        dlg.setWindowTitle("Файлы PDF готовы" if is_pdf else "Файлы Word готовы")
        dlg.setMinimumWidth(420)
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(12)

        desc = QLabel(
            "Готовые файлы сохранены:\n" + "\n".join(f"• {p}" for p in paths)
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #334155;")
        lay.addWidget(desc)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        for p in paths:
            b = QPushButton(f"Открыть {p.name}")
            b.clicked.connect(lambda _, fp=p: self._open_in_os(fp))
            btn_row.addWidget(b)

        btn_folder = QPushButton("Открыть папку")
        btn_folder.clicked.connect(lambda: self._open_in_os(paths[0].parent))
        btn_row.addWidget(btn_folder)

        btn_ok = QPushButton("Готово")
        btn_ok.setProperty("primary", "true")
        btn_ok.clicked.connect(dlg.accept)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)

        dlg.exec()

    @staticmethod
    def _open_in_os(path: Path) -> None:
        try:
            if hasattr(os, "startfile"):
                os.startfile(str(path))  # type: ignore[attr-defined]
        except Exception:
            pass

    # ------------------------------------------------------------------
    # Close Confirmation
    # ------------------------------------------------------------------
    def closeEvent(self, event) -> None:
        if self.has_unexported_data and self.sheets:
            box = QMessageBox(self)
            box.setWindowTitle("Выход из программы")
            box.setText(
                f"У вас подготовлено листов: {len(self.sheets)}.\n"
                "Сохранить PDF или конфигурацию перед выходом?"
            )
            btn_pdf = box.addButton("Скачать PDF и выйти", QMessageBox.ButtonRole.AcceptRole)
            btn_cfg = box.addButton("Сохранить конфиг (.json)", QMessageBox.ButtonRole.ActionRole)
            btn_quit = box.addButton("Выйти без сохранения", QMessageBox.ButtonRole.DestructiveRole)
            btn_cancel = box.addButton("Отмена", QMessageBox.ButtonRole.RejectRole)
            box.exec()

            clicked = box.clickedButton()
            if clicked == btn_cancel:
                event.ignore()
                return
            if clicked == btn_pdf:
                if not self._export_files("pdf", silent_modal=True):
                    event.ignore()
                    return
            elif clicked == btn_cfg:
                if not self.export_config_file():
                    event.ignore()
                    return
            elif clicked != btn_quit:
                event.ignore()
                return

        self._preview_timer.stop()
        self._thread_pool.waitForDone(1500)
        super().closeEvent(event)


def run_qt_app() -> int:
    ensure_logo_assets()
    app = QApplication(sys.argv)
    app.setApplicationName("Конструктор указателей")
    app.setOrganizationName("МЭИ")
    app.setWindowIcon(get_app_icon())
    apply_light_theme(app)

    win = MainWindow()
    win.show()
    return app.exec()
