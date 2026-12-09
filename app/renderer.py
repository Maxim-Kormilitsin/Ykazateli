from __future__ import annotations

import io
import os
from dataclasses import dataclass
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.arrows import render_arrow_block, render_directional_fork_arrow
from app.models import (
    MULTI_DIR_BRANCHES,
    ArrowPlacement,
    ArrowType,
    DirectionalLabels,
    PageFormat,
    SheetConfig,
    SignPanel,
    SubSignBlock,
    VisualStyle,
)


from functools import lru_cache

FONT_PATHS = {
    "modern": [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\tahomabd.ttf",
        r"C:\Windows\Fonts\calibrib.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ],
    "classic": [
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ],
    "gradient": [
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ],
}


def _get_font_path(style: VisualStyle) -> str:
    for path in FONT_PATHS.get(style, FONT_PATHS["modern"]):
        if os.path.exists(path):
            return path
    for fallback in (
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\tahoma.ttf",
    ):
        if os.path.exists(fallback):
            return fallback
    return ""


@lru_cache(maxsize=256)
def _load_font(font_path: str, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    sz = max(8, int(size))
    if font_path:
        try:
            return ImageFont.truetype(font_path, sz)
        except OSError:
            pass
    for fallback in (
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
    ):
        if os.path.exists(fallback):
            try:
                return ImageFont.truetype(fallback, sz)
            except OSError:
                continue
    try:
        return ImageFont.load_default(size=sz)
    except TypeError:
        return ImageFont.load_default()


# Printable canvas dimensions in pixels
# A3 printable: 400 x 277 mm, A4 printable: 277 x 190 mm (10mm margins)
SHEET_PIXEL_SIZES = {
    "preview": {
        "A3": (1260, 873),
        "A4": (1260, 864),
    },
    "print": {
        "A3": (3780, 2618),
        "A4": (2726, 1870),
    },
}


@dataclass
class TextBlockMetrics:
    lines: list[str]
    font: ImageFont.FreeTypeFont
    line_heights: list[int]
    line_widths: list[int]
    line_gap: int
    total_w: int
    total_h: int
    letter_spacing: float = 0.0
    scale_x: float = 1.0
    scale_y: float = 1.0
    raw_total_w: int = 0
    raw_total_h: int = 0
    font_path: str = ""
    line_gap_ratio: float = 0.14


@dataclass
class BlockSpec:
    top_text: str
    main_text: str
    bottom_text: str
    arrow: ArrowType
    arrow_placement: ArrowPlacement
    duplicate_arrow: bool
    uppercase: bool
    letter_spacing: float = 0.0
    line_spacing: float = 0.14
    text_scale_x: float = 1.0
    text_scale_y: float = 1.0
    dir_labels: Optional[DirectionalLabels] = None
    legacy_secondary: Optional[SubSignBlock] = None


@dataclass
class VerticalPlan:
    placement: str
    t_top: str
    t_main: str
    t_bot: str
    top_m: Optional[TextBlockMetrics]
    main_m: Optional[TextBlockMetrics]
    bot_m: Optional[TextBlockMetrics]
    arr_w: int
    arr_h: int
    gap_y: int


def _normalize_text(text: str, uppercase: bool) -> str:
    t = (text or "").strip()
    if uppercase:
        t = t.upper()
    return t


def _measure_line_tracked(
    draw: ImageDraw.ImageDraw,
    line: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
    tracking_px: float,
) -> tuple[int, int, int, list[tuple[str, float]]]:
    """Measures a single line with extra character tracking_px; returns (w, h, min_y, [(ch, x_rel), ...])."""
    if not line:
        b = draw.textbbox((0, 0), " ", font=font)
        return max(1, b[2] - b[0]), max(1, b[3] - b[1]), int(b[1]), []
    positions: list[tuple[str, float]] = []
    cursor = 0.0
    min_x: Optional[float] = None
    max_x: Optional[float] = None
    min_y: Optional[float] = None
    max_y: Optional[float] = None
    n = len(line)
    for idx, ch in enumerate(line):
        cb = draw.textbbox((cursor, 0), ch, font=font)
        if ch != " ":
            min_x = cb[0] if min_x is None else min(min_x, cb[0])
            max_x = cb[2] if max_x is None else max(max_x, cb[2])
            min_y = cb[1] if min_y is None else min(min_y, cb[1])
            max_y = cb[3] if max_y is None else max(max_y, cb[3])
        positions.append((ch, cursor))
        if idx < n - 1:
            adv = draw.textlength(ch, font=font)
            cursor += adv + tracking_px
    if min_x is None or max_x is None or min_y is None or max_y is None:
        b = draw.textbbox((0, 0), " ", font=font)
        return max(1, b[2] - b[0]), max(1, b[3] - b[1]), int(b[1]), []
    shifted = [(ch, px - min_x) for ch, px in positions]
    return max(1, int(round(max_x - min_x))), max(1, int(round(max_y - min_y))), int(round(min_y)), shifted


def _measure_multiline(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font_path: str,
    font_size: int,
    line_gap_ratio: float = 0.14,
    letter_spacing: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> TextBlockMetrics:
    font = _load_font(font_path, max(8, font_size))
    widths: list[int] = []
    heights: list[int] = []
    ref_bbox = draw.textbbox((0, 0), "АБВГ890", font=font)
    ref_h = max(1, ref_bbox[3] - ref_bbox[1])
    ls = max(0.0, float(letter_spacing or 0.0))
    lg_ratio = max(0.0, float(line_gap_ratio))
    sx = max(0.5, min(3.0, float(scale_x if scale_x is not None else 1.0)))
    sy = max(0.5, min(3.0, float(scale_y if scale_y is not None else 1.0)))
    tracking_px = font.size * ls if ls > 0.001 else 0.0
    for line in lines:
        if tracking_px > 0.0:
            lw, lh, _, _ = _measure_line_tracked(draw, line if line else " ", font, tracking_px)
            widths.append(lw)
            heights.append(lh)
        else:
            bbox = draw.textbbox((0, 0), line if line else " ", font=font)
            widths.append(max(1, bbox[2] - bbox[0]))
            heights.append(max(1, bbox[3] - bbox[1]))
    gap = int(round(ref_h * lg_ratio))
    raw_total_w = max(widths) if widths else 0
    raw_total_h = sum(heights) + max(0, len(lines) - 1) * gap
    total_w = max(1, int(round(raw_total_w * sx))) if raw_total_w else 0
    total_h = max(1, int(round(raw_total_h * sy))) if raw_total_h else 0
    return TextBlockMetrics(
        lines=lines,
        font=font,
        line_heights=heights,
        line_widths=widths,
        line_gap=gap,
        total_w=total_w,
        total_h=total_h,
        letter_spacing=ls,
        scale_x=sx,
        scale_y=sy,
        raw_total_w=raw_total_w,
        raw_total_h=raw_total_h,
        font_path=font_path,
        line_gap_ratio=lg_ratio,
    )


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: str,
    max_w: int,
    max_h: int,
    max_size: int,
    min_size: int = 12,
    line_gap_ratio: float = 0.14,
    allow_2col: bool = False,
    letter_spacing: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> Optional[TextBlockMetrics]:
    if not text or max_w <= 8 or max_h <= 8:
        return None
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not raw_lines:
        return None

    candidates = [raw_lines]
    if len(raw_lines) == 1 and " " in raw_lines[0] and len(raw_lines[0]) >= 12:
        words = raw_lines[0].split()
        if len(words) >= 2:
            best_split = None
            best_diff = 10**9
            for i in range(1, len(words)):
                l1 = " ".join(words[:i])
                l2 = " ".join(words[i:])
                diff = abs(len(l1) - len(l2))
                if diff < best_diff:
                    best_diff = diff
                    best_split = [l1, l2]
            if best_split:
                candidates.append(best_split)
    elif (
        allow_2col
        and len(raw_lines) >= 3
        and len(raw_lines) <= 6
        and all(len(ln) <= 11 for ln in raw_lines)
        and max_w > max_h * 2.0
    ):
        paired = []
        for i in range(0, len(raw_lines), 2):
            if i + 1 < len(raw_lines):
                paired.append(f"{raw_lines[i]}   {raw_lines[i + 1]}")
            else:
                paired.append(raw_lines[i])
        candidates.append(paired)

    sx = max(0.5, min(3.0, float(scale_x if scale_x is not None else 1.0)))
    sy = max(0.5, min(3.0, float(scale_y if scale_y is not None else 1.0)))
    eff_max_size = max(min_size, int(round(max_size / sy)))

    best_overall: Optional[TextBlockMetrics] = None
    best_font_size = -1

    for idx, lines in enumerate(candidates):
        lo, hi = min_size, max(min_size, eff_max_size)
        best_sz = min_size
        while lo <= hi:
            mid = (lo + hi) // 2
            m = _measure_multiline(
                draw, lines, font_path, mid, line_gap_ratio,
                letter_spacing=letter_spacing, scale_x=sx, scale_y=sy,
            )
            if m.total_w <= max_w and m.total_h <= max_h:
                best_sz = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if idx == 0 or best_sz >= best_font_size * 1.25:
            best_font_size = best_sz
            best_overall = _measure_multiline(
                draw, lines, font_path, best_sz, line_gap_ratio,
                letter_spacing=letter_spacing, scale_x=sx, scale_y=sy,
            )

    return best_overall


def _draw_text_block(
    draw: ImageDraw.ImageDraw,
    metrics: TextBlockMetrics,
    cx: float,
    y_top: float,
    style: VisualStyle,
    color: Tuple[int, int, int] = (0, 0, 0),
) -> None:
    sx = float(getattr(metrics, "scale_x", 1.0) or 1.0)
    sy = float(getattr(metrics, "scale_y", 1.0) or 1.0)
    ls = max(0.0, float(getattr(metrics, "letter_spacing", 0.0) or 0.0))

    if abs(sx - 1.0) < 0.005 and abs(sy - 1.0) < 0.005:
        y = y_top
        tracking_px = metrics.font.size * ls if ls > 0.001 else 0.0
        for i, line in enumerate(metrics.lines):
            if tracking_px > 0.0:
                lw, _, min_y, char_pos = _measure_line_tracked(draw, line, metrics.font, tracking_px)
                x_base = cx - lw / 2
                y_draw = y - min_y
                off = max(2, int(round(metrics.font.size * 0.045))) if style == "gradient" else 0
                for ch, px in char_pos:
                    if ch == " ":
                        continue
                    if off:
                        draw.text((x_base + px + off, y_draw + off), ch, font=metrics.font, fill=(190, 190, 190))
                    draw.text((x_base + px, y_draw), ch, font=metrics.font, fill=color)
            else:
                bbox = draw.textbbox((0, 0), line, font=metrics.font)
                w = bbox[2] - bbox[0]
                x = cx - w / 2 - bbox[0]
                y_draw = y - bbox[1]
                if style == "gradient":
                    off = max(2, int(round(metrics.font.size * 0.045)))
                    draw.text((x + off, y_draw + off), line, font=metrics.font, fill=(190, 190, 190))
                draw.text((x, y_draw), line, font=metrics.font, fill=color)
            y += metrics.line_heights[i] + metrics.line_gap
        return

    target_img = getattr(draw, "_image", None)
    if target_img is None:
        return

    dst_w = max(1, int(metrics.total_w))
    dst_h = max(1, int(metrics.total_h))
    ss = 2 if (metrics.font.size <= 450 and max(dst_w, dst_h) <= 2400) else 1
    font_path = getattr(metrics, "font_path", "") or getattr(metrics.font, "path", "")
    hi_font = _load_font(font_path, max(8, int(round(metrics.font.size * ss)))) if ss > 1 else metrics.font

    tmp_probe = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    hi_m = (
        _measure_multiline(
            tmp_probe,
            metrics.lines,
            font_path,
            hi_font.size,
            line_gap_ratio=getattr(metrics, "line_gap_ratio", 0.14),
            letter_spacing=ls,
            scale_x=1.0,
            scale_y=1.0,
        )
        if ss > 1
        else metrics
    )

    hi_w = max(1, int(hi_m.raw_total_w or hi_m.total_w))
    hi_h = max(1, int(hi_m.raw_total_h or hi_m.total_h))
    pad = 4 * ss
    off_hi = max(2, int(round(hi_font.size * 0.045))) if style == "gradient" else 0
    tmp_w = hi_w + 2 * pad + off_hi
    tmp_h = hi_h + 2 * pad + off_hi
    tmp = Image.new("RGBA", (tmp_w, tmp_h), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)

    y_cur = float(pad)
    tracking_px = hi_font.size * ls if ls > 0.001 else 0.0
    for i, line in enumerate(hi_m.lines):
        if tracking_px > 0.0:
            lw, _, min_y, char_pos = _measure_line_tracked(tdraw, line, hi_font, tracking_px)
            x_base = pad + hi_w / 2.0 - lw / 2.0
            y_draw = y_cur - min_y
            for ch, px in char_pos:
                if ch == " ":
                    continue
                if off_hi:
                    tdraw.text((x_base + px + off_hi, y_draw + off_hi), ch, font=hi_font, fill=(190, 190, 190, 255))
                tdraw.text((x_base + px, y_draw), ch, font=hi_font, fill=(color[0], color[1], color[2], 255))
        else:
            bbox = tdraw.textbbox((0, 0), line, font=hi_font)
            w = bbox[2] - bbox[0]
            x = pad + hi_w / 2.0 - w / 2.0 - bbox[0]
            y_draw = y_cur - bbox[1]
            if off_hi:
                tdraw.text((x + off_hi, y_draw + off_hi), line, font=hi_font, fill=(190, 190, 190, 255))
            tdraw.text((x, y_draw), line, font=hi_font, fill=(color[0], color[1], color[2], 255))
        y_cur += hi_m.line_heights[i] + hi_m.line_gap

    scale_res_x = dst_w / hi_w
    scale_res_y = dst_h / hi_h
    resized_w = max(1, int(round(tmp_w * scale_res_x)))
    resized_h = max(1, int(round(tmp_h * scale_res_y)))
    stretched = tmp.resize((resized_w, resized_h), Image.Resampling.LANCZOS)

    paste_x = int(round(cx - dst_w / 2.0 - pad * scale_res_x))
    paste_y = int(round(y_top - pad * scale_res_y))
    target_img.paste(stretched, (paste_x, paste_y), stretched)


def _cap_text_smaller_than_main(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: str,
    max_w: int,
    budget_h: int,
    cap_size: int,
    main_m: Optional[TextBlockMetrics],
    ratio_to_main: float = 0.78,
    line_gap_ratio: float = 0.14,
    letter_spacing: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> Optional[TextBlockMetrics]:
    if not text:
        return None
    eff_max = cap_size
    if main_m is not None:
        main_vis_sz = main_m.font.size * float(getattr(main_m, "scale_y", 1.0) or 1.0)
        eff_max = min(cap_size, max(14, int(round(main_vis_sz * ratio_to_main))))
    return _fit_text(
        draw,
        text,
        font_path,
        max_w,
        max(16, budget_h),
        eff_max,
        line_gap_ratio=line_gap_ratio,
        letter_spacing=letter_spacing,
        scale_x=scale_x,
        scale_y=scale_y,
    )


def _has_text(s: str) -> bool:
    return bool((s or "").strip())


def _sub_block_has_content(sec: Optional[SubSignBlock]) -> bool:
    if sec is None:
        return False
    if _has_text(sec.top_text) or _has_text(sec.main_text) or _has_text(sec.bottom_text):
        return True
    if sec.arrow != "none":
        return True
    if sec.dir_labels and any(
        _has_text(getattr(sec.dir_labels, d)) for d in ("up", "down", "left", "right")
    ):
        return True
    return False


def _extract_directional_map(spec: BlockSpec, uppercase: bool) -> Optional[dict[str, tuple[str, str]]]:
    """
    Returns {branch_key: (subtitle, rooms_text)} if directional branch layout should be used,
    otherwise None.
    """
    branches = MULTI_DIR_BRANCHES.get(spec.arrow)
    if not branches:
        return None

    def split_branch(raw_text: str) -> tuple[str, str]:
        txt = _normalize_text(raw_text, uppercase)
        if not txt:
            return ("", "")
        lines = [ln.strip() for ln in txt.splitlines() if ln.strip()]
        if len(lines) >= 2:
            first_low = lines[0].lower()
            label_hints = (
                "класс",
                "курс",
                "регистр",
                "резерв",
                "этаж",
                "налево",
                "направо",
                "прямо",
                "вверх",
                "вниз",
                "зал",
                "секц",
                "выход",
                "вход",
            )
            if any(h in first_low for h in label_hints) or (len(lines[0]) > 7 and any(ch.isdigit() for ch in lines[1])):
                return (lines[0], "\n".join(lines[1:]))
        return ("", txt)

    # 1. Explicit dir_labels
    if spec.dir_labels is not None:
        result: dict[str, tuple[str, str]] = {}
        for b in branches:
            val = getattr(spec.dir_labels, b, "") or ""
            sub, rooms = split_branch(val)
            if sub or rooms:
                result[b] = (sub, rooms)
        if result:
            return result

    # 2. Legacy backward-compatible auto-mapping: multi-direction arrow + secondary with arrow="none"
    sec = spec.legacy_secondary
    if sec is not None and sec.arrow == "none" and _sub_block_has_content(sec):
        p_sub = " · ".join(
            p for p in (_normalize_text(spec.top_text, uppercase), _normalize_text(spec.bottom_text, uppercase)) if p
        )
        p_main = _normalize_text(spec.main_text, uppercase)
        if not p_main and p_sub:
            p_main, p_sub = p_sub, ""

        s_sub = " · ".join(
            p for p in (_normalize_text(sec.top_text, uppercase), _normalize_text(sec.bottom_text, uppercase)) if p
        )
        s_main = _normalize_text(sec.main_text, uppercase)
        if not s_main and s_sub:
            s_main, s_sub = s_sub, ""

        if (p_sub or p_main) and (s_sub or s_main):
            if spec.arrow == "fork_right_up":
                return {"up": (p_sub, p_main), "right": (s_sub, s_main)}
            if spec.arrow == "fork_left_up":
                return {"up": (p_sub, p_main), "left": (s_sub, s_main)}
            if spec.arrow == "left_right":
                return {"left": (p_sub, p_main), "right": (s_sub, s_main)}
            if spec.arrow == "up_down":
                return {"up": (p_sub, p_main), "down": (s_sub, s_main)}
            if spec.arrow == "fork_left_right_up":
                return {"left": (p_sub, p_main), "right": (s_sub, s_main)}

    return None


def _fit_branch_pair(
    draw: ImageDraw.ImageDraw,
    font_path: str,
    subtitle: str,
    rooms: str,
    box_w: int,
    box_h: int,
    allow_2col: bool = False,
    line_gap_ratio: float = 0.14,
    letter_spacing: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
) -> tuple[Optional[TextBlockMetrics], Optional[TextBlockMetrics], int, int]:
    """Fits a directional branch (optional small subtitle + large rooms) into (box_w, box_h)."""
    if not subtitle and not rooms:
        return None, None, 0, 0
    if not rooms:
        m_sub = _fit_text(
            draw, subtitle, font_path, box_w, box_h, int(box_h * 0.55),
            line_gap_ratio=line_gap_ratio, letter_spacing=letter_spacing,
            scale_x=scale_x, scale_y=scale_y,
        )
        return m_sub, None, 0, m_sub.total_h if m_sub else 0
    if not subtitle:
        m_rm = _fit_text(
            draw, rooms, font_path, box_w, box_h, int(box_h * 0.62),
            line_gap_ratio=line_gap_ratio, allow_2col=allow_2col, letter_spacing=letter_spacing,
            scale_x=scale_x, scale_y=scale_y,
        )
        return None, m_rm, 0, m_rm.total_h if m_rm else 0

    gap = max(4, int(box_h * 0.04))
    sub_budget = int(box_h * 0.28)
    rm_budget = max(20, box_h - sub_budget - gap)
    m_rm = _fit_text(
        draw, rooms, font_path, box_w, rm_budget, int(box_h * 0.52),
        line_gap_ratio=line_gap_ratio, allow_2col=allow_2col, letter_spacing=letter_spacing,
        scale_x=scale_x, scale_y=scale_y,
    )
    sub_cap = int(box_h * 0.24)
    if m_rm:
        rm_vis_sz = m_rm.font.size * float(getattr(m_rm, "scale_y", 1.0) or 1.0)
        sub_cap = min(sub_cap, max(14, int(round(rm_vis_sz * 0.72))))
    m_sub = _fit_text(
        draw, subtitle, font_path, box_w, sub_budget, sub_cap,
        line_gap_ratio=line_gap_ratio, letter_spacing=letter_spacing,
        scale_x=scale_x, scale_y=scale_y,
    )
    # Give leftover subtitle vertical budget back to rooms
    if m_sub and m_rm:
        rem_h = max(rm_budget, box_h - m_sub.total_h - gap)
        if rem_h > m_rm.total_h + 6:
            m_rm2 = _fit_text(
                draw, rooms, font_path, box_w, rem_h, int(box_h * 0.54),
                line_gap_ratio=line_gap_ratio, allow_2col=allow_2col, letter_spacing=letter_spacing,
                scale_x=scale_x, scale_y=scale_y,
            )
            if m_rm2 and m_rm2.font.size >= m_rm.font.size:
                m_rm = m_rm2
                rm_vis_sz2 = m_rm.font.size * float(getattr(m_rm, "scale_y", 1.0) or 1.0)
                sub_cap2 = min(sub_budget, max(14, int(round(rm_vis_sz2 * 0.72))))
                if m_sub.font.size * float(getattr(m_sub, "scale_y", 1.0) or 1.0) > sub_cap2:
                    m_sub = _fit_text(
                        draw, subtitle, font_path, box_w, sub_budget, sub_cap2,
                        line_gap_ratio=line_gap_ratio, letter_spacing=letter_spacing,
                        scale_x=scale_x, scale_y=scale_y,
                    )

    tot_h = (m_sub.total_h if m_sub else 0) + (m_rm.total_h if m_rm else 0) + (gap if (m_sub and m_rm) else 0)
    return m_sub, m_rm, gap, tot_h


def _draw_branch_pair(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y_top: float,
    style: VisualStyle,
    m_sub: Optional[TextBlockMetrics],
    m_rm: Optional[TextBlockMetrics],
    gap: int,
) -> None:
    cur_y = y_top
    if m_sub:
        _draw_text_block(draw, m_sub, cx, cur_y, style)
        cur_y += m_sub.total_h + gap
    if m_rm:
        _draw_text_block(draw, m_rm, cx, cur_y, style)


def _render_directional_block_impl(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    spec: BlockSpec,
    dir_map: dict[str, tuple[str, str]],
    style: VisualStyle,
) -> None:
    x0, y0, x1, y1 = box
    w = max(40, x1 - x0)
    h = max(40, y1 - y0)
    font_path = _get_font_path(style)
    ls = spec.letter_spacing
    lg = spec.line_spacing
    sx = max(0.5, min(3.0, float(getattr(spec, "text_scale_x", 1.0) or 1.0)))
    sy = max(0.5, min(3.0, float(getattr(spec, "text_scale_y", 1.0) or 1.0)))

    # Optional overall header/footer ONLY when using explicit dir_labels (not legacy secondary)
    bx0, by0, bx1, by1 = x0, y0, x1, y1
    if spec.dir_labels is not None:
        t_top = _normalize_text(spec.top_text, spec.uppercase)
        t_bot = _normalize_text(spec.bottom_text, spec.uppercase)
        if t_top:
            top_m = _fit_text(draw, t_top, font_path, w, int(h * 0.14), int(h * 0.13), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if top_m:
                _draw_text_block(draw, top_m, x0 + w / 2, by0, style)
                by0 += top_m.total_h + int(h * 0.03)
        if t_bot:
            bot_m = _fit_text(draw, t_bot, font_path, w, int(h * 0.14), int(h * 0.13), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if bot_m:
                _draw_text_block(draw, bot_m, x0 + w / 2, by1 - bot_m.total_h, style)
                by1 -= bot_m.total_h + int(h * 0.03)

    bw = max(40, bx1 - bx0)
    bh = max(40, by1 - by0)
    arrow = spec.arrow

    if arrow == "fork_right_up":
        up_sub, up_rm = dir_map.get("up", ("", ""))
        rt_sub, rt_rm = dir_map.get("right", ("", ""))

        up_col_w = int(bw * 0.54)
        up_max_h = int(bh * 0.43)
        u_sub_m, u_rm_m, u_gap, u_tot_h = _fit_branch_pair(
            draw, font_path, up_sub, up_rm, up_col_w, up_max_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        up_cx = bx0 + up_col_w / 2
        if u_tot_h > 0:
            _draw_branch_pair(draw, up_cx, by0, style, u_sub_m, u_rm_m, u_gap)

        arr_x0 = bx0 + int(bw * 0.08)
        arr_x1 = bx0 + int(bw * 0.55)
        arr_y0 = by0 + (u_tot_h + int(bh * 0.03) if u_tot_h > 0 else int(bh * 0.04))
        arr_y1 = by1
        arr_w = max(40, arr_x1 - arr_x0)
        arr_h = max(40, arr_y1 - arr_y0)

        stem_ratio = max(0.22, min(0.50, (up_cx - arr_x0) / arr_w))
        arr_img, anchors = render_directional_fork_arrow(
            "fork_right_up",
            arr_w,
            arr_h,
            style=style,
            stem_x_ratio=stem_ratio,
            branch_y_ratio=0.58,
        )
        canvas.paste(arr_img, (arr_x0, arr_y0), arr_img)

        rt_x0 = arr_x1 + int(bw * 0.03)
        rt_w = max(30, bx1 - rt_x0)
        rt_box_h = int(bh * 0.66)
        r_sub_m, r_rm_m, r_gap, r_tot_h = _fit_branch_pair(
            draw, font_path, rt_sub, rt_rm, rt_w, rt_box_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        if r_tot_h > 0:
            tip_y = arr_y0 + anchors.get("right", (arr_w, int(arr_h * 0.58)))[1]
            ry = max(by0 + int(bh * 0.16), min(by1 - r_tot_h, tip_y - r_tot_h / 2))
            _draw_branch_pair(draw, rt_x0 + rt_w / 2, ry, style, r_sub_m, r_rm_m, r_gap)
        return

    if arrow == "fork_left_up":
        up_sub, up_rm = dir_map.get("up", ("", ""))
        lt_sub, lt_rm = dir_map.get("left", ("", ""))

        up_col_w = int(bw * 0.54)
        up_x0 = bx1 - up_col_w
        up_max_h = int(bh * 0.43)
        u_sub_m, u_rm_m, u_gap, u_tot_h = _fit_branch_pair(
            draw, font_path, up_sub, up_rm, up_col_w, up_max_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        up_cx = up_x0 + up_col_w / 2
        if u_tot_h > 0:
            _draw_branch_pair(draw, up_cx, by0, style, u_sub_m, u_rm_m, u_gap)

        arr_x0 = bx0 + int(bw * 0.45)
        arr_x1 = bx1 - int(bw * 0.08)
        arr_y0 = by0 + (u_tot_h + int(bh * 0.03) if u_tot_h > 0 else int(bh * 0.04))
        arr_y1 = by1
        arr_w = max(40, arr_x1 - arr_x0)
        arr_h = max(40, arr_y1 - arr_y0)

        stem_ratio = max(0.50, min(0.78, (up_cx - arr_x0) / arr_w))
        arr_img, anchors = render_directional_fork_arrow(
            "fork_left_up",
            arr_w,
            arr_h,
            style=style,
            stem_x_ratio=stem_ratio,
            branch_y_ratio=0.58,
        )
        canvas.paste(arr_img, (arr_x0, arr_y0), arr_img)

        lt_x1 = arr_x0 - int(bw * 0.03)
        lt_w = max(30, lt_x1 - bx0)
        lt_box_h = int(bh * 0.66)
        l_sub_m, l_rm_m, l_gap, l_tot_h = _fit_branch_pair(
            draw, font_path, lt_sub, lt_rm, lt_w, lt_box_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        if l_tot_h > 0:
            tip_y = arr_y0 + anchors.get("left", (0, int(arr_h * 0.58)))[1]
            ly = max(by0 + int(bh * 0.16), min(by1 - l_tot_h, tip_y - l_tot_h / 2))
            _draw_branch_pair(draw, bx0 + lt_w / 2, ly, style, l_sub_m, l_rm_m, l_gap)
        return

    if arrow == "fork_left_right_up":
        up_sub, up_rm = dir_map.get("up", ("", ""))
        lt_sub, lt_rm = dir_map.get("left", ("", ""))
        rt_sub, rt_rm = dir_map.get("right", ("", ""))

        up_col_w = int(bw * 0.64)
        up_max_h = int(bh * 0.36)
        u_sub_m, u_rm_m, u_gap, u_tot_h = _fit_branch_pair(
            draw, font_path, up_sub, up_rm, up_col_w, up_max_h, allow_2col=True, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        up_cx = bx0 + bw / 2
        if u_tot_h > 0:
            _draw_branch_pair(draw, up_cx, by0, style, u_sub_m, u_rm_m, u_gap)

        side_w = int(bw * 0.28)
        gap_x = int(bw * 0.025)
        arr_x0 = bx0 + side_w + gap_x
        arr_x1 = bx1 - side_w - gap_x
        arr_y0 = by0 + (u_tot_h + int(bh * 0.03) if u_tot_h > 0 else int(bh * 0.04))
        arr_y1 = by1
        arr_w = max(40, arr_x1 - arr_x0)
        arr_h = max(40, arr_y1 - arr_y0)

        arr_img, anchors = render_directional_fork_arrow(
            "fork_left_right_up",
            arr_w,
            arr_h,
            style=style,
            stem_x_ratio=0.50,
            branch_y_ratio=0.60,
        )
        canvas.paste(arr_img, (arr_x0, arr_y0), arr_img)

        side_box_h = int(bh * 0.60)
        l_sub_m, l_rm_m, l_gap, l_tot_h = _fit_branch_pair(
            draw, font_path, lt_sub, lt_rm, side_w, side_box_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        if l_tot_h > 0:
            tip_y = arr_y0 + anchors.get("left", (0, int(arr_h * 0.60)))[1]
            ly = max(by0 + int(bh * 0.24), min(by1 - l_tot_h, tip_y - l_tot_h / 2))
            _draw_branch_pair(draw, bx0 + side_w / 2, ly, style, l_sub_m, l_rm_m, l_gap)

        r_sub_m, r_rm_m, r_gap, r_tot_h = _fit_branch_pair(
            draw, font_path, rt_sub, rt_rm, side_w, side_box_h, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        if r_tot_h > 0:
            tip_y = arr_y0 + anchors.get("right", (arr_w, int(arr_h * 0.60)))[1]
            ry = max(by0 + int(bh * 0.24), min(by1 - r_tot_h, tip_y - r_tot_h / 2))
            _draw_branch_pair(draw, bx1 - side_w / 2, ry, style, r_sub_m, r_rm_m, r_gap)
        return

    if arrow == "left_right":
        lt_sub, lt_rm = dir_map.get("left", ("", ""))
        rt_sub, rt_rm = dir_map.get("right", ("", ""))

        col_gap = int(bw * 0.06)
        col_w = (bw - col_gap) // 2
        text_h_max = int(bh * 0.58)
        l_sub_m, l_rm_m, l_gap, l_tot_h = _fit_branch_pair(
            draw, font_path, lt_sub, lt_rm, col_w, text_h_max, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        r_sub_m, r_rm_m, r_gap, r_tot_h = _fit_branch_pair(
            draw, font_path, rt_sub, rt_rm, col_w, text_h_max, allow_2col=False, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )

        # Match subtitle font size across left and right for clean visual symmetry
        if l_sub_m and r_sub_m and l_sub_m.font.size != r_sub_m.font.size:
            target_sub_vis = min(int(round(l_sub_m.font.size * sy)), int(round(r_sub_m.font.size * sy)))
            if int(round(l_sub_m.font.size * sy)) > target_sub_vis:
                l_sub_m = _fit_text(
                    draw, lt_sub, font_path, col_w, int(text_h_max * 0.28), target_sub_vis,
                    line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy,
                )
                l_tot_h = (l_sub_m.total_h if l_sub_m else 0) + (l_rm_m.total_h if l_rm_m else 0) + (l_gap if (l_sub_m and l_rm_m) else 0)
            if int(round(r_sub_m.font.size * sy)) > target_sub_vis:
                r_sub_m = _fit_text(
                    draw, rt_sub, font_path, col_w, int(text_h_max * 0.28), target_sub_vis,
                    line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy,
                )
                r_tot_h = (r_sub_m.total_h if r_sub_m else 0) + (r_rm_m.total_h if r_rm_m else 0) + (r_gap if (r_sub_m and r_rm_m) else 0)

        sub_band_h = max(l_sub_m.total_h if l_sub_m else 0, r_sub_m.total_h if r_sub_m else 0)
        both_sub_gap = max(l_gap if (l_sub_m and l_rm_m) else 0, r_gap if (r_sub_m and r_rm_m) else 0)
        rm_band_h = max(l_rm_m.total_h if l_rm_m else 0, r_rm_m.total_h if r_rm_m else 0)
        text_band_h = sub_band_h + (both_sub_gap if (sub_band_h and rm_band_h) else 0) + rm_band_h

        gap_y = int(bh * 0.04)
        arr_h = max(int(bh * 0.26), min(int(bh * 0.44), bh - text_band_h - gap_y))
        arr_w = int(bw * 0.94)
        arr_img = render_arrow_block("left_right", arr_w, arr_h, style=style, duplicate=False, expand=True)

        total_h = text_band_h + gap_y + arr_h
        cur_y = by0 + (bh - total_h) / 2
        rm_y0 = cur_y + (sub_band_h + both_sub_gap if sub_band_h else 0)

        if l_sub_m:
            _draw_text_block(draw, l_sub_m, bx0 + col_w / 2, cur_y, style)
        if l_rm_m:
            _draw_text_block(draw, l_rm_m, bx0 + col_w / 2, rm_y0 + (rm_band_h - l_rm_m.total_h) / 2, style)

        if r_sub_m:
            _draw_text_block(draw, r_sub_m, bx1 - col_w / 2, cur_y, style)
        if r_rm_m:
            _draw_text_block(draw, r_rm_m, bx1 - col_w / 2, rm_y0 + (rm_band_h - r_rm_m.total_h) / 2, style)

        # Crisp divider between left and right text columns
        sep_x = int(bx0 + bw / 2)
        sep_w = max(2, int(round(bw * 0.003)))
        sep_y0 = int(cur_y)
        sep_y1 = int(cur_y + text_band_h)
        if sep_y1 > sep_y0 + 10:
            draw.line([(sep_x, sep_y0), (sep_x, sep_y1)], fill=(0, 0, 0), width=sep_w)

        canvas.paste(arr_img, (int(bx0 + (bw - arr_w) / 2), int(cur_y + text_band_h + gap_y)), arr_img)
        return

    if arrow == "up_down":
        up_sub, up_rm = dir_map.get("up", ("", ""))
        dn_sub, dn_rm = dir_map.get("down", ("", ""))
        part_h = int(bh * 0.31)
        u_sub_m, u_rm_m, u_gap, u_tot_h = _fit_branch_pair(
            draw, font_path, up_sub, up_rm, bw, part_h, allow_2col=True, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        d_sub_m, d_rm_m, d_gap, d_tot_h = _fit_branch_pair(
            draw, font_path, dn_sub, dn_rm, bw, part_h, allow_2col=True, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy
        )
        gap_y = int(bh * 0.03)
        arr_h = max(int(bh * 0.28), bh - u_tot_h - d_tot_h - 2 * gap_y)
        arr_w = int(bw * 0.92)
        arr_img = render_arrow_block("up_down", arr_w, arr_h, style=style, duplicate=False, expand=True)

        tot_h = u_tot_h + arr_h + d_tot_h + gap_y * (1 if u_tot_h else 0) + gap_y * (1 if d_tot_h else 0)
        cur_y = by0 + (bh - tot_h) / 2
        if u_tot_h > 0:
            _draw_branch_pair(draw, bx0 + bw / 2, cur_y, style, u_sub_m, u_rm_m, u_gap)
            cur_y += u_tot_h + gap_y
        canvas.paste(arr_img, (int(bx0 + (bw - arr_w) / 2), int(cur_y)), arr_img)
        cur_y += arr_h + gap_y
        if d_tot_h > 0:
            _draw_branch_pair(draw, bx0 + bw / 2, cur_y, style, d_sub_m, d_rm_m, d_gap)
        return


def _resolve_placement(
    arrow: ArrowType,
    requested: ArrowPlacement,
    top_text: str,
    main_text: str,
    bottom_text: str,
    box_w: int,
    box_h: int,
) -> str:
    if arrow == "none":
        return "none"
    if requested != "auto":
        return requested

    main_lines = [ln for ln in main_text.splitlines() if ln.strip()]
    is_wide = box_w > box_h * 1.08

    if arrow.startswith("stairs_"):
        if is_wide and main_text and (len(main_lines) >= 2 or not top_text):
            return "stairs_side_left" if arrow.endswith("_left") else "stairs_side_right"
        return "between" if bottom_text else "bottom"

    if arrow in (
        "up",
        "down",
        "up_down",
        "turn_up_left",
        "turn_up_right",
        "turn_down_left",
        "turn_down_right",
    ):
        if len(main_lines) >= 3 and is_wide:
            return "right"
        if len(main_lines) >= 2 and is_wide and not top_text and not bottom_text:
            return "right"
        return "between" if bottom_text else "bottom"

    return "between" if bottom_text else "bottom"


def _plan_vertical_block(
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    spec: BlockSpec,
    style: VisualStyle,
    forced_top_max: Optional[int] = None,
) -> Optional[VerticalPlan]:
    x0, y0, x1, y1 = box
    w = max(20, x1 - x0)
    h = max(20, y1 - y0)
    font_path = _get_font_path(style)

    t_top = _normalize_text(spec.top_text, spec.uppercase)
    t_main = _normalize_text(spec.main_text, spec.uppercase)
    t_bot = _normalize_text(spec.bottom_text, spec.uppercase)

    placement = _resolve_placement(spec.arrow, spec.arrow_placement, t_top, t_main, t_bot, w, h)
    if placement in ("stairs_side_left", "stairs_side_right", "both_sides", "left", "right", "none"):
        return None

    gap_y = int(h * 0.028)

    # Split multi-line main_text above/below when "between" has no top/bottom
    if placement == "between" and not t_top and not t_bot and t_main:
        m_lines = [ln.strip() for ln in t_main.splitlines() if ln.strip()]
        if len(m_lines) >= 2:
            split_idx = (len(m_lines) + 1) // 2
            t_top = "\n".join(m_lines[:split_idx])
            t_bot = "\n".join(m_lines[split_idx:])
            t_main = ""

    n_texts = sum(1 for t in (t_top, t_main, t_bot) if t)
    if n_texts == 0:
        return None

    hero_max = int(h * 0.58)
    top_max = int(h * 0.17) if t_main else int(h * 0.36)
    bot_max = int(h * 0.16) if (t_main or t_top) else int(h * 0.36)
    if forced_top_max is not None:
        top_max = min(top_max, forced_top_max)

    is_horiz = spec.arrow in ("left", "right", "left_right")

    # Arrow baseline allocation (generous height, and wide horizontal stretch)
    if n_texts == 1:
        arrow_target_frac = 0.48
    elif n_texts == 2:
        arrow_target_frac = 0.33 if is_horiz else 0.44
    else:
        arrow_target_frac = 0.31 if is_horiz else 0.40

    if spec.arrow.startswith("stairs_"):
        arrow_target_frac = max(arrow_target_frac, 0.48)

    arrow_min_h = int(h * arrow_target_frac)
    text_budget = max(36, h - arrow_min_h - gap_y * n_texts)

    if placement == "between" and n_texts == 2:
        if t_top and t_bot and not t_main:
            top_budget = int(text_budget * 0.50)
            bot_budget = max(20, text_budget - top_budget)
            main_budget = 0
            top_max = max(top_max, int(h * 0.28))
            bot_max = max(bot_max, int(h * 0.28))
        elif t_top and t_main and not t_bot:
            top_budget = int(text_budget * 0.30)
            main_budget = max(20, text_budget - top_budget)
            bot_budget = 0
        else:  # t_main and t_bot and not t_top
            bot_budget = int(text_budget * 0.28)
            main_budget = max(20, text_budget - bot_budget)
            top_budget = 0
    elif n_texts == 1:
        top_budget = text_budget if t_top else 0
        main_budget = text_budget if t_main else 0
        bot_budget = text_budget if t_bot else 0
    else:
        top_budget = int(text_budget * (0.24 if t_main else 0.56)) if t_top else 0
        bot_budget = int(text_budget * (0.24 if (t_main or t_top) else 0.56)) if t_bot else 0
        main_budget = max(20, text_budget - top_budget - bot_budget)

    ls = max(0.0, float(spec.letter_spacing or 0.0))
    lg = max(0.0, float(spec.line_spacing if spec.line_spacing is not None else 0.14))
    sx = max(0.5, min(3.0, float(getattr(spec, "text_scale_x", 1.0) or 1.0)))
    sy = max(0.5, min(3.0, float(getattr(spec, "text_scale_y", 1.0) or 1.0)))

    # Fit main first so room numbers always lead visual hierarchy
    main_m = (
        _fit_text(
            draw, t_main, font_path, w, max(16, main_budget), hero_max,
            line_gap_ratio=lg, allow_2col=True, letter_spacing=ls,
            scale_x=sx, scale_y=sy,
        )
        if t_main
        else None
    )
    top_m = (
        _cap_text_smaller_than_main(
            draw, t_top, font_path, w, top_budget, top_max, main_m, 0.76,
            line_gap_ratio=lg, letter_spacing=ls,
            scale_x=sx, scale_y=sy,
        )
        if t_top
        else None
    )
    bot_m = (
        _cap_text_smaller_than_main(
            draw, t_bot, font_path, w, bot_budget, bot_max, main_m, 0.78,
            line_gap_ratio=lg, letter_spacing=ls,
            scale_x=sx, scale_y=sy,
        )
        if t_bot
        else None
    )

    # Reclaim unused top/bot budget to boost main_m (rooms) even further!
    if main_m and (top_m or bot_m):
        used_other = (top_m.total_h if top_m else 0) + (bot_m.total_h if bot_m else 0)
        expanded_main_budget = max(main_budget, text_budget - used_other)
        if expanded_main_budget > main_m.total_h + 10:
            main_m2 = _fit_text(
                draw, t_main, font_path, w, expanded_main_budget, hero_max,
                line_gap_ratio=lg, allow_2col=True, letter_spacing=ls,
                scale_x=sx, scale_y=sy,
            )
            if main_m2 and main_m2.font.size > main_m.font.size:
                main_m = main_m2

    actual_text_h = sum(m.total_h for m in (top_m, main_m, bot_m) if m is not None)
    elements_count = sum(1 for m in (top_m, main_m, bot_m) if m is not None) + 1
    spare_h = h - actual_text_h - gap_y * (elements_count - 1)

    # Wide horizontal arrows (left/right/left_right) stay sleek vertically so they stretch wide;
    # tall/fork/stairs arrows get generous vertical height.
    max_arr_frac = 0.36 if (is_horiz and n_texts >= 2) else (0.50 if is_horiz else 0.60)
    min_arr_frac = 0.25 if (is_horiz and n_texts >= 2) else (0.28 if is_horiz else 0.36)
    arr_h = max(int(h * min_arr_frac), min(int(h * max_arr_frac), int(spare_h * 0.94)))
    arr_w = int(w * 0.94)

    return VerticalPlan(
        placement=placement,
        t_top=t_top,
        t_main=t_main,
        t_bot=t_bot,
        top_m=top_m,
        main_m=main_m,
        bot_m=bot_m,
        arr_w=arr_w,
        arr_h=arr_h,
        gap_y=gap_y,
    )


def _draw_vertical_plan(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    spec: BlockSpec,
    plan: VerticalPlan,
    style: VisualStyle,
    forced_arr_h: Optional[int] = None,
    forced_arr_y: Optional[int] = None,
) -> None:
    x0, y0, x1, y1 = box
    w = max(20, x1 - x0)
    h = max(20, y1 - y0)

    arr_h = forced_arr_h if forced_arr_h is not None else plan.arr_h
    arr_w = plan.arr_w
    gap_y = plan.gap_y

    arr_img = render_arrow_block(
        spec.arrow, arr_w, arr_h, style=style, duplicate=spec.duplicate_arrow, expand=True
    )

    if forced_arr_y is not None and plan.placement in ("bottom", "top", "between"):
        arr_x = int(x0 + (w - arr_w) / 2)
        canvas.paste(arr_img, (arr_x, int(forced_arr_y)), arr_img)

        if plan.placement == "bottom":
            text_items = [m for m in (plan.top_m, plan.main_m, plan.bot_m) if m is not None]
            if text_items:
                tot_th = sum(m.total_h for m in text_items) + gap_y * max(0, len(text_items) - 1)
                avail_h = max(10, forced_arr_y - gap_y - y0)
                cur_y = y0 + max(0, (avail_h - tot_th) / 2)
                for m in text_items:
                    _draw_text_block(draw, m, x0 + w / 2, cur_y, style)
                    cur_y += m.total_h + gap_y
            return

        if plan.placement == "top":
            cur_y = float(y0)
            if plan.top_m:
                _draw_text_block(draw, plan.top_m, x0 + w / 2, cur_y, style)
            rest = [m for m in (plan.main_m, plan.bot_m) if m is not None]
            if rest:
                ry0 = forced_arr_y + arr_h + gap_y
                tot_rh = sum(m.total_h for m in rest) + gap_y * max(0, len(rest) - 1)
                cur_ry = ry0 + max(0, (y1 - ry0 - tot_rh) / 2)
                for m in rest:
                    _draw_text_block(draw, m, x0 + w / 2, cur_ry, style)
                    cur_ry += m.total_h + gap_y
            return

        if plan.placement == "between":
            above = [m for m in (plan.top_m, plan.main_m) if m is not None] if plan.bot_m else (
                [plan.top_m] if plan.top_m else []
            )
            below = [plan.bot_m] if plan.bot_m else ([plan.main_m] if plan.main_m else [])
            if above:
                tot_ah = sum(m.total_h for m in above) + gap_y * max(0, len(above) - 1)
                cur_ay = y0 + max(0, (forced_arr_y - gap_y - y0 - tot_ah) / 2)
                for m in above:
                    _draw_text_block(draw, m, x0 + w / 2, cur_ay, style)
                    cur_ay += m.total_h + gap_y
            if below:
                by_start = forced_arr_y + arr_h + gap_y
                tot_bh = sum(m.total_h for m in below) + gap_y * max(0, len(below) - 1)
                cur_by = by_start + max(0, (y1 - by_start - tot_bh) / 2)
                for m in below:
                    _draw_text_block(draw, m, x0 + w / 2, cur_by, style)
                    cur_by += m.total_h + gap_y
            return

    ordered: list[Tuple[str, object]] = []
    if plan.placement == "top":
        # "Заголовок сверху" ALWAYS sits at the top when enabled
        if plan.top_m:
            ordered.append(("text", plan.top_m))
        ordered.append(("arrow", arr_img))
        if plan.main_m:
            ordered.append(("text", plan.main_m))
        if plan.bot_m:
            ordered.append(("text", plan.bot_m))
    elif plan.placement == "between":
        if plan.top_m and plan.main_m and not plan.bot_m:
            ordered.append(("text", plan.top_m))
            ordered.append(("arrow", arr_img))
            ordered.append(("text", plan.main_m))
        else:
            if plan.top_m:
                ordered.append(("text", plan.top_m))
            if plan.main_m:
                ordered.append(("text", plan.main_m))
            ordered.append(("arrow", arr_img))
            if plan.bot_m:
                ordered.append(("text", plan.bot_m))
    else:  # "bottom"
        if plan.top_m:
            ordered.append(("text", plan.top_m))
        if plan.main_m:
            ordered.append(("text", plan.main_m))
        if plan.bot_m:
            ordered.append(("text", plan.bot_m))
        ordered.append(("arrow", arr_img))

    total_content_h = sum(
        obj.total_h if kind == "text" else arr_h for kind, obj in ordered
    ) + gap_y * max(0, len(ordered) - 1)

    cur_y = y0 + (h - total_content_h) / 2
    for kind, obj in ordered:
        if kind == "text":
            m_obj: TextBlockMetrics = obj  # type: ignore[assignment]
            _draw_text_block(draw, m_obj, x0 + w / 2, cur_y, style)
            cur_y += m_obj.total_h + gap_y
        else:
            canvas.paste(arr_img, (int(x0 + (w - arr_w) / 2), int(cur_y)), arr_img)
            cur_y += arr_h + gap_y


def _render_sub_block(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    spec: BlockSpec,
    style: VisualStyle,
    forced_top_max: Optional[int] = None,
) -> None:
    dir_map = _extract_directional_map(spec, spec.uppercase)
    if dir_map is not None:
        _render_directional_block_impl(canvas, draw, box, spec, dir_map, style)
        return

    x0, y0, x1, y1 = box
    w = max(20, x1 - x0)
    h = max(20, y1 - y0)
    font_path = _get_font_path(style)

    t_top = _normalize_text(spec.top_text, spec.uppercase)
    t_main = _normalize_text(spec.main_text, spec.uppercase)
    t_bot = _normalize_text(spec.bottom_text, spec.uppercase)

    placement = _resolve_placement(spec.arrow, spec.arrow_placement, t_top, t_main, t_bot, w, h)
    has_arrow = spec.arrow != "none"
    ls = max(0.0, float(spec.letter_spacing or 0.0))
    lg = max(0.0, float(spec.line_spacing if spec.line_spacing is not None else 0.14))
    sx = max(0.5, min(3.0, float(getattr(spec, "text_scale_x", 1.0) or 1.0)))
    sy = max(0.5, min(3.0, float(getattr(spec, "text_scale_y", 1.0) or 1.0)))

    hero_max = int(h * (0.86 if (not has_arrow and not t_top and not t_bot) else 0.56))
    top_max = int(h * 0.18) if t_main else int(h * 0.38)
    bot_max = int(h * 0.17) if (t_main or t_top) else int(h * 0.36)
    if forced_top_max is not None:
        top_max = min(top_max, forced_top_max)

    # 1. Smart Stairs Side-by-Side Mode:
    #    [Top Header spanning full width w at top]
    #    [Stairs huge] | [Main text huge]
    #    [Bottom Footer spanning full width w at bottom]
    if placement in ("stairs_side_left", "stairs_side_right") and has_arrow:
        gap_x = int(w * 0.04)
        arr_col_w = int(w * 0.48)
        txt_col_w = max(20, w - arr_col_w - gap_x)

        # Estimate main_m first to keep header/footer strictly smaller than room numbers
        est_mid_h = int(h * (0.64 if (t_top and t_bot) else (0.78 if (t_top or t_bot) else 0.96)))
        est_main_m = (
            _fit_text(draw, t_main, font_path, txt_col_w, est_mid_h, int(est_mid_h * 0.58), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )

        top_m = (
            _cap_text_smaller_than_main(draw, t_top, font_path, w, int(h * 0.16), top_max, est_main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_top
            else None
        )
        bot_m = (
            _cap_text_smaller_than_main(draw, t_bot, font_path, w, int(h * 0.16), bot_max, est_main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_bot
            else None
        )

        mid_y0 = y0 + (top_m.total_h + int(h * 0.035) if top_m else 0)
        mid_y1 = y1 - (bot_m.total_h + int(h * 0.035) if bot_m else 0)
        mid_h = max(30, mid_y1 - mid_y0)

        if placement == "stairs_side_left":
            arr_x0 = x0
            txt_x0 = x0 + arr_col_w + gap_x
        else:
            txt_x0 = x0
            arr_x0 = x0 + txt_col_w + gap_x

        main_m = (
            _fit_text(draw, t_main, font_path, txt_col_w, int(mid_h * 0.94), int(mid_h * 0.60), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )

        if top_m:
            _draw_text_block(draw, top_m, x0 + w / 2, y0, style)

        if main_m:
            _draw_text_block(draw, main_m, txt_x0 + txt_col_w / 2, mid_y0 + (mid_h - main_m.total_h) / 2, style)

        arr_h = int(mid_h * 0.92)
        arr_img = render_arrow_block(spec.arrow, arr_col_w, arr_h, style=style, duplicate=spec.duplicate_arrow, expand=True)
        canvas.paste(arr_img, (arr_x0, int(mid_y0 + (mid_h - arr_h) / 2)), arr_img)

        if bot_m:
            _draw_text_block(draw, bot_m, x0 + w / 2, y1 - bot_m.total_h, style)
        return

    # 2. Both Sides Mode: [Top Header] / [Arrow] [Text] [Arrow]
    if placement == "both_sides" and has_arrow:
        gap_x = int(w * 0.03)
        side_w = int(w * 0.25)
        center_w = max(20, w - 2 * side_w - 2 * gap_x)
        center_x0 = x0 + side_w + gap_x

        est_rem_h = int(h * (0.78 if t_top else 0.98))
        est_main_m = (
            _fit_text(draw, t_main, font_path, center_w, int(est_rem_h * (0.74 if t_bot else 0.94)), int(est_rem_h * 0.56), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )

        rem_y0 = y0
        top_m = (
            _cap_text_smaller_than_main(draw, t_top, font_path, w, int(h * 0.18), top_max, est_main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_top
            else None
        )
        if top_m:
            rem_y0 += top_m.total_h + int(h * 0.035)
            _draw_text_block(draw, top_m, x0 + w / 2, y0, style)

        rem_h = max(20, y1 - rem_y0)
        main_m = (
            _fit_text(draw, t_main, font_path, center_w, int(rem_h * (0.74 if t_bot else 0.94)), int(rem_h * 0.56), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )
        bot_m = (
            _cap_text_smaller_than_main(draw, t_bot, font_path, center_w, int(rem_h * 0.22), int(rem_h * 0.20), main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_bot
            else None
        )

        txt_items = [m for m in (main_m, bot_m) if m is not None]
        if txt_items:
            t_gap = int(rem_h * (0.04 + max(0.0, lg - 0.14) * 0.06))
            tot_th = sum(m.total_h for m in txt_items) + max(0, len(txt_items) - 1) * t_gap
            cur_y = rem_y0 + (rem_h - tot_th) / 2
            for m in txt_items:
                _draw_text_block(draw, m, center_x0 + center_w / 2, cur_y, style)
                cur_y += m.total_h + t_gap

        arr_h = int(rem_h * 0.88)
        arr_img = render_arrow_block(spec.arrow, side_w, arr_h, style=style, duplicate=False, expand=True)
        ay = int(rem_y0 + (rem_h - arr_h) / 2)
        canvas.paste(arr_img, (x0, ay), arr_img)
        canvas.paste(arr_img, (x1 - side_w, ay), arr_img)
        return

    # 3. Horizontal Split Mode: Arrow Left or Arrow Right
    if placement in ("left", "right") and has_arrow:
        gap_x = int(w * 0.035)
        arrow_col_w = int(w * (0.48 if spec.duplicate_arrow else 0.45))
        text_col_w = max(20, w - arrow_col_w - gap_x)

        est_rem_h = int(h * (0.78 if t_top else 0.98))
        est_main_m = (
            _fit_text(draw, t_main, font_path, text_col_w, int(est_rem_h * (0.74 if t_bot else 0.94)), int(est_rem_h * 0.56), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )

        rem_y0 = y0
        top_m = (
            _cap_text_smaller_than_main(draw, t_top, font_path, w, int(h * 0.18), top_max, est_main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_top
            else None
        )
        if top_m:
            rem_y0 += top_m.total_h + int(h * 0.035)
            _draw_text_block(draw, top_m, x0 + w / 2, y0, style)

        rem_h = max(20, y1 - rem_y0)
        if placement == "left":
            arr_x0 = x0
            txt_x0 = x0 + arrow_col_w + gap_x
        else:
            txt_x0 = x0
            arr_x0 = x0 + text_col_w + gap_x

        main_m = (
            _fit_text(draw, t_main, font_path, text_col_w, int(rem_h * (0.74 if t_bot else 0.94)), int(rem_h * 0.56), line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_main
            else None
        )
        bot_m = (
            _cap_text_smaller_than_main(draw, t_bot, font_path, text_col_w, int(rem_h * 0.22), int(rem_h * 0.20), main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
            if t_bot
            else None
        )

        txt_items = [m for m in (main_m, bot_m) if m is not None]
        if txt_items:
            t_gap = int(rem_h * (0.04 + max(0.0, lg - 0.14) * 0.06))
            tot_th = sum(m.total_h for m in txt_items) + max(0, len(txt_items) - 1) * t_gap
            cur_y = rem_y0 + (rem_h - tot_th) / 2
            for m in txt_items:
                _draw_text_block(draw, m, txt_x0 + text_col_w / 2, cur_y, style)
                cur_y += m.total_h + t_gap

        arr_h = int(rem_h * 0.92)
        arr_img = render_arrow_block(
            spec.arrow,
            arrow_col_w,
            arr_h,
            style=style,
            duplicate=spec.duplicate_arrow,
            stack_vertical=(spec.arrow in ("left", "right", "left_right", "stairs_up_left", "stairs_up_right", "stairs_down_left", "stairs_down_right")),
            expand=True,
        )
        canvas.paste(arr_img, (arr_x0, int(rem_y0 + (rem_h - arr_h) / 2)), arr_img)
        return

    # 4. Vertical Stack Modes: no arrow or bottom/top/between
    gap_y = int(h * (0.030 + max(0.0, lg - 0.14) * 0.06))
    n_texts = sum(1 for t in (t_top, t_main, t_bot) if t)

    if not has_arrow:
        if n_texts == 0:
            return
        if n_texts == 1:
            solo_max = int(h * 1.20)
            solo_budget = int(h * 0.92)
            main_m = (
                _fit_text(draw, t_main, font_path, w, solo_budget, solo_max, line_gap_ratio=lg, allow_2col=True, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_main
                else None
            )
            top_cap = solo_max if forced_top_max is None else min(solo_max, forced_top_max)
            top_m = (
                _fit_text(draw, t_top, font_path, w, solo_budget, top_cap, line_gap_ratio=lg, allow_2col=True, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_top
                else None
            )
            bot_m = (
                _fit_text(draw, t_bot, font_path, w, solo_budget, solo_max, line_gap_ratio=lg, allow_2col=True, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_bot
                else None
            )
        else:
            main_frac = 0.68 if (t_top or t_bot) else 0.92
            if t_top and t_bot:
                main_frac = 0.56
            main_m = (
                _fit_text(draw, t_main, font_path, w, int(h * main_frac), hero_max, line_gap_ratio=lg, allow_2col=True, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_main
                else None
            )
            top_cap = top_max if not t_main else int(h * 0.22)
            bot_cap = bot_max if not (t_main or t_top) else int(h * 0.22)
            if forced_top_max is not None:
                top_cap = min(top_cap, forced_top_max)
            top_m = (
                _cap_text_smaller_than_main(draw, t_top, font_path, w, int(h * (0.24 if t_main else 0.72)), top_cap, main_m, 0.76, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_top
                else None
            )
            bot_m = (
                _cap_text_smaller_than_main(draw, t_bot, font_path, w, int(h * (0.22 if (t_main or t_top) else 0.72)), bot_cap, main_m, 0.78, line_gap_ratio=lg, letter_spacing=ls, scale_x=sx, scale_y=sy)
                if t_bot
                else None
            )

        items = [m for m in (top_m, main_m, bot_m) if m is not None]
        tot_h = sum(m.total_h for m in items) + max(0, len(items) - 1) * gap_y
        cur_y = y0 + (h - tot_h) / 2
        for m in items:
            _draw_text_block(draw, m, x0 + w / 2, cur_y, style)
            cur_y += m.total_h + gap_y
        return

    if n_texts == 0:
        arr_w = int(w * 0.92)
        arr_h = int(h * 0.92)
        arr_img = render_arrow_block(spec.arrow, arr_w, arr_h, style=style, duplicate=spec.duplicate_arrow, expand=True)
        canvas.paste(arr_img, (int(x0 + (w - arr_w) / 2), int(y0 + (h - arr_h) / 2)), arr_img)
        return

    plan = _plan_vertical_block(draw, box, spec, style, forced_top_max=forced_top_max)
    if plan is not None:
        _draw_vertical_plan(canvas, draw, box, spec, plan, style)


def _panel_to_spec(panel: SignPanel) -> BlockSpec:
    return BlockSpec(
        top_text=panel.top_text,
        main_text=panel.main_text,
        bottom_text=panel.bottom_text,
        arrow=panel.arrow,
        arrow_placement=panel.arrow_placement,
        duplicate_arrow=panel.duplicate_arrow,
        uppercase=panel.uppercase,
        letter_spacing=getattr(panel, "letter_spacing", 0.0),
        line_spacing=getattr(panel, "line_spacing", 0.14),
        text_scale_x=getattr(panel, "text_scale_x", 1.0),
        text_scale_y=getattr(panel, "text_scale_y", 1.0),
        dir_labels=panel.dir_labels,
        legacy_secondary=panel.secondary,
    )


def _sec_to_spec(sec: SubSignBlock, uppercase: bool) -> BlockSpec:
    return BlockSpec(
        top_text=sec.top_text,
        main_text=sec.main_text,
        bottom_text=sec.bottom_text,
        arrow=sec.arrow,
        arrow_placement=sec.arrow_placement,
        duplicate_arrow=sec.duplicate_arrow,
        uppercase=uppercase,
        letter_spacing=getattr(sec, "letter_spacing", 0.0),
        line_spacing=getattr(sec, "line_spacing", 0.14),
        text_scale_x=getattr(sec, "text_scale_x", 1.0),
        text_scale_y=getattr(sec, "text_scale_y", 1.0),
        dir_labels=sec.dir_labels,
        legacy_secondary=None,
    )


def _has_lower_secondary(panel: SignPanel) -> bool:
    if not _sub_block_has_content(panel.secondary):
        return False
    spec = _panel_to_spec(panel)
    if _extract_directional_map(spec, panel.uppercase) is not None:
        return False
    return True


def _should_use_side_blocks(panel: SignPanel) -> bool:
    if panel.arrow == "none":
        return False
    if _extract_directional_map(_panel_to_spec(panel), panel.uppercase) is not None:
        return False
    if panel.arrow_placement == "side_blocks":
        return True
    if (
        panel.arrow_placement == "auto"
        and panel.arrow.startswith("stairs_")
        and _has_lower_secondary(panel)
        and panel.secondary is not None
        and panel.secondary.arrow == "none"
    ):
        return True
    return False


@dataclass
class StackedGroupPlan:
    items: list[tuple[Optional[TextBlockMetrics], Optional[TextBlockMetrics], Optional[TextBlockMetrics], int, int]]
    div_gap: int
    total_h: int


def _plan_stacked_text_groups(
    draw: ImageDraw.ImageDraw,
    max_w: int,
    max_h: int,
    specs: list[BlockSpec],
    font_path: str,
    forced_sub_cap: Optional[int] = None,
    allow_2col: bool = True,
) -> StackedGroupPlan:
    clean_specs = [
        s
        for s in specs
        if any(
            _has_text(x)
            for x in (s.top_text, s.main_text, s.bottom_text)
        )
    ]
    if not clean_specs:
        return StackedGroupPlan(items=[], div_gap=0, total_h=0)

    n = len(clean_specs)
    div_gap = max(22, int(max_h * 0.10)) if n >= 2 else 0
    avail_h = max(30, max_h - div_gap * (n - 1))

    # Weight height budget so a 2-line room block gets slightly more space than a 1-line block
    weights: list[float] = []
    for s in clean_specs:
        tm = _normalize_text(s.main_text, s.uppercase)
        tt = _normalize_text(s.top_text, s.uppercase)
        tb = _normalize_text(s.bottom_text, s.uppercase)
        m_lines = max(1, len([ln for ln in tm.splitlines() if ln.strip()])) if tm else 0
        w_val = max(1.0, float(m_lines)) + (0.45 if tt and tm else 0.0) + (0.45 if tb and (tm or tt) else 0.0)
        weights.append(w_val)
    tot_w = sum(weights) or 1.0
    if n == 2:
        f0 = max(0.38, min(0.62, weights[0] / tot_w))
        budgets = [int(avail_h * f0), max(24, avail_h - int(avail_h * f0))]
    else:
        budgets = [int(avail_h * (wt / tot_w)) for wt in weights]

    def fit_one(
        s: BlockSpec,
        bh: int,
        sub_cap_override: Optional[int] = None,
        main_cap_override: Optional[int] = None,
    ) -> tuple[Optional[TextBlockMetrics], Optional[TextBlockMetrics], Optional[TextBlockMetrics], int, int]:
        tt = _normalize_text(s.top_text, s.uppercase)
        tm = _normalize_text(s.main_text, s.uppercase)
        tb = _normalize_text(s.bottom_text, s.uppercase)
        if not tm and tt:
            tm, tt = tt, ""

        ls = max(0.0, float(s.letter_spacing or 0.0))
        lg = max(0.0, float(s.line_spacing if s.line_spacing is not None else 0.14))
        sx = max(0.5, min(3.0, float(getattr(s, "text_scale_x", 1.0) or 1.0)))
        sy = max(0.5, min(3.0, float(getattr(s, "text_scale_y", 1.0) or 1.0)))

        gap = max(4, int(bh * (0.045 + max(0.0, lg - 0.14) * 0.06)))
        has_sub = bool(tt or tb)
        hero_cap = int(bh * (0.58 if has_sub else 0.72))
        if main_cap_override is not None:
            hero_cap = min(hero_cap, main_cap_override)

        sub_share = (0.25 if tt else 0.0) + (0.24 if tb else 0.0)
        main_budget = max(18, int(bh * (1.0 - sub_share)) - gap * ((1 if tt else 0) + (1 if tb else 0)))
        main_m = (
            _fit_text(
                draw,
                tm,
                font_path,
                max_w,
                main_budget,
                hero_cap,
                line_gap_ratio=lg,
                allow_2col=allow_2col,
                letter_spacing=ls,
                scale_x=sx,
                scale_y=sy,
            )
            if tm
            else None
        )

        top_cap = int(bh * 0.23) if tm else int(bh * 0.56)
        bot_cap = int(bh * 0.22) if (tm or tt) else int(bh * 0.56)
        if sub_cap_override is not None:
            top_cap = min(top_cap, sub_cap_override)
            bot_cap = min(bot_cap, sub_cap_override)

        top_m = (
            _cap_text_smaller_than_main(
                draw,
                tt,
                font_path,
                max_w,
                int(bh * 0.26),
                top_cap,
                main_m,
                0.72,
                line_gap_ratio=lg,
                letter_spacing=ls,
                scale_x=sx,
                scale_y=sy,
            )
            if tt
            else None
        )
        bot_m = (
            _cap_text_smaller_than_main(
                draw,
                tb,
                font_path,
                max_w,
                int(bh * 0.25),
                bot_cap,
                main_m,
                0.72,
                line_gap_ratio=lg,
                letter_spacing=ls,
                scale_x=sx,
                scale_y=sy,
            )
            if tb
            else None
        )

        # Return spare vertical space to main_m
        if main_m and (top_m or bot_m):
            used_sub = (top_m.total_h if top_m else 0) + (bot_m.total_h if bot_m else 0)
            gaps_used = gap * ((1 if top_m else 0) + (1 if bot_m else 0))
            rem_h = max(main_budget, bh - used_sub - gaps_used)
            if rem_h > main_m.total_h + 8:
                main_m2 = _fit_text(
                    draw, tm, font_path, max_w, rem_h, hero_cap,
                    line_gap_ratio=lg, allow_2col=allow_2col, letter_spacing=ls,
                    scale_x=sx, scale_y=sy,
                )
                if main_m2 and main_m2.font.size > main_m.font.size:
                    main_m = main_m2

        parts = [m for m in (top_m, main_m, bot_m) if m is not None]
        tot_bh = sum(m.total_h for m in parts) + gap * max(0, len(parts) - 1)
        return top_m, main_m, bot_m, gap, tot_bh

    fitted = [fit_one(s, bh, sub_cap_override=forced_sub_cap) for s, bh in zip(clean_specs, budgets)]

    # Harmonize subtitle & main font sizes across blocks for visual balance
    if n >= 2:
        top_sizes = [int(round(it[0].font.size * getattr(it[0], "scale_y", 1.0))) for it in fitted if it[0] is not None]
        main_sizes = [int(round(it[1].font.size * getattr(it[1], "scale_y", 1.0))) for it in fitted if it[1] is not None]
        target_sub = min(top_sizes) if top_sizes else forced_sub_cap
        if forced_sub_cap is not None and target_sub is not None:
            target_sub = min(target_sub, forced_sub_cap)
        max_allowed_main = int(round(min(main_sizes) * 1.24)) if len(main_sizes) >= 2 else None
        fitted = [
            fit_one(s, bh, sub_cap_override=target_sub, main_cap_override=max_allowed_main)
            for s, bh in zip(clean_specs, budgets)
        ]

    total_h = sum(it[4] for it in fitted) + div_gap * (n - 1)
    return StackedGroupPlan(items=fitted, div_gap=div_gap, total_h=total_h)


def _draw_stacked_text_groups(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y_top: float,
    max_w: int,
    plan: StackedGroupPlan,
    style: VisualStyle,
    draw_divider: bool = True,
) -> None:
    cur_y = y_top
    n = len(plan.items)
    for idx, (top_m, main_m, bot_m, gap, _) in enumerate(plan.items):
        parts = [m for m in (top_m, main_m, bot_m) if m is not None]
        for p_idx, m in enumerate(parts):
            _draw_text_block(draw, m, cx, cur_y, style)
            cur_y += m.total_h + (gap if p_idx < len(parts) - 1 else 0)
        if idx < n - 1:
            if draw_divider:
                div_y = int(round(cur_y + plan.div_gap / 2))
                line_w = max(20, int(max_w * 0.80))
                lx0 = int(cx - line_w / 2)
                lx1 = int(cx + line_w / 2)
                stroke = max(2, int(round(max_w * 0.0055)))
                draw.line([(lx0, div_y), (lx1, div_y)], fill=(0, 0, 0), width=stroke)
            cur_y += plan.div_gap


def _render_side_blocks_panel(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    panel: SignPanel,
    style: VisualStyle,
) -> None:
    x0, y0, x1, y1 = box
    w = max(40, x1 - x0)
    h = max(40, y1 - y0)
    font_path = _get_font_path(style)

    arrow_on_right = panel.arrow.endswith("_right") or panel.arrow == "right"
    gap_x = int(w * 0.045)
    arr_col_w = int(w * 0.45)
    txt_col_w = max(40, w - arr_col_w - gap_x)

    if arrow_on_right:
        txt_x0 = x0
        arr_x0 = x0 + txt_col_w + gap_x
    else:
        arr_x0 = x0
        txt_x0 = x0 + arr_col_w + gap_x

    arr_h = int(h * 0.90)
    arr_img = render_arrow_block(
        panel.arrow,
        arr_col_w,
        arr_h,
        style=style,
        duplicate=panel.duplicate_arrow,
        stack_vertical=(
            panel.arrow in ("left", "right", "left_right", "stairs_up_left", "stairs_up_right", "stairs_down_left", "stairs_down_right")
        ),
        expand=True,
    )
    canvas.paste(arr_img, (arr_x0, int(y0 + (h - arr_h) / 2)), arr_img)

    specs = [_panel_to_spec(panel)]
    if _has_lower_secondary(panel) and panel.secondary is not None:
        specs.append(_sec_to_spec(panel.secondary, panel.uppercase))

    plan = _plan_stacked_text_groups(draw, txt_col_w, h, specs, font_path, allow_2col=True)
    if plan.items:
        start_y = y0 + max(0, (h - plan.total_h) / 2)
        _draw_stacked_text_groups(
            draw,
            txt_x0 + txt_col_w / 2,
            start_y,
            txt_col_w,
            plan,
            style,
            draw_divider=(len(plan.items) >= 2),
        )


def _render_synchronized_pair(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box_l: Tuple[int, int, int, int],
    spec_l: Optional[BlockSpec],
    box_r: Tuple[int, int, int, int],
    spec_r: Optional[BlockSpec],
    style: VisualStyle,
) -> None:
    if spec_l is None and spec_r is None:
        return
    if spec_l is not None and spec_r is None:
        _render_sub_block(canvas, draw, box_l, spec_l, style)
        return
    if spec_r is not None and spec_l is None:
        _render_sub_block(canvas, draw, box_r, spec_r, style)
        return

    assert spec_l is not None and spec_r is not None
    # Check if both are non-directional vertical plans (or have matching top_text)
    dir_l = _extract_directional_map(spec_l, spec_l.uppercase)
    dir_r = _extract_directional_map(spec_r, spec_r.uppercase)
    if dir_l is not None or dir_r is not None:
        _render_sub_block(canvas, draw, box_l, spec_l, style)
        _render_sub_block(canvas, draw, box_r, spec_r, style)
        return

    plan_l = _plan_vertical_block(draw, box_l, spec_l, style)
    plan_r = _plan_vertical_block(draw, box_r, spec_r, style)

    # Synchronize top_text cap if both have top_text
    if plan_l and plan_r and plan_l.top_m and plan_r.top_m:
        l_vis = int(round(plan_l.top_m.font.size * getattr(plan_l.top_m, "scale_y", 1.0)))
        r_vis = int(round(plan_r.top_m.font.size * getattr(plan_r.top_m, "scale_y", 1.0)))
        min_top_sz = min(l_vis, r_vis)
        if l_vis != min_top_sz:
            plan_l = _plan_vertical_block(draw, box_l, spec_l, style, forced_top_max=min_top_sz)
        if r_vis != min_top_sz:
            plan_r = _plan_vertical_block(draw, box_r, spec_r, style, forced_top_max=min_top_sz)

    if (
        plan_l is not None
        and plan_r is not None
        and spec_l.arrow != "none"
        and spec_r.arrow != "none"
    ):
        shared_arr_h = min(plan_l.arr_h, plan_r.arr_h)
        y0 = box_l[1]
        y1 = box_l[3]
        gap = plan_l.gap_y

        if plan_l.placement == plan_r.placement == "bottom":
            tl_items = [m for m in (plan_l.top_m, plan_l.main_m, plan_l.bot_m) if m is not None]
            tr_items = [m for m in (plan_r.top_m, plan_r.main_m, plan_r.bot_m) if m is not None]
            tl_h = sum(m.total_h for m in tl_items) + gap * max(0, len(tl_items) - 1)
            tr_h = sum(m.total_h for m in tr_items) + gap * max(0, len(tr_items) - 1)
            max_th = max(tl_h, tr_h)
            tot_h = max_th + gap + shared_arr_h
            shared_arr_y = int(y0 + ((y1 - y0) - tot_h) / 2 + max_th + gap)
            _draw_vertical_plan(canvas, draw, box_l, spec_l, plan_l, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            _draw_vertical_plan(canvas, draw, box_r, spec_r, plan_r, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            return

        if plan_l.placement == plan_r.placement == "top":
            top_h = max(plan_l.top_m.total_h if plan_l.top_m else 0, plan_r.top_m.total_h if plan_r.top_m else 0)
            shared_arr_y = int(y0 + (top_h + gap if top_h else 0))
            _draw_vertical_plan(canvas, draw, box_l, spec_l, plan_l, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            _draw_vertical_plan(canvas, draw, box_r, spec_r, plan_r, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            return

        if plan_l.placement == plan_r.placement == "between":
            def above_h(p: VerticalPlan) -> int:
                items = [m for m in (p.top_m, p.main_m) if m is not None] if p.bot_m else ([p.top_m] if p.top_m else [])
                return sum(m.total_h for m in items) + gap * max(0, len(items) - 1)

            def below_h(p: VerticalPlan) -> int:
                items = [p.bot_m] if p.bot_m else ([p.main_m] if p.main_m else [])
                return sum(m.total_h for m in items) + gap * max(0, len(items) - 1)

            max_ab = max(above_h(plan_l), above_h(plan_r))
            max_bl = max(below_h(plan_l), below_h(plan_r))
            tot_h = max_ab + gap + shared_arr_h + gap + max_bl
            shared_arr_y = int(y0 + ((y1 - y0) - tot_h) / 2 + max_ab + gap)
            _draw_vertical_plan(canvas, draw, box_l, spec_l, plan_l, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            _draw_vertical_plan(canvas, draw, box_r, spec_r, plan_r, style, forced_arr_h=shared_arr_h, forced_arr_y=shared_arr_y)
            return

        _draw_vertical_plan(canvas, draw, box_l, spec_l, plan_l, style, forced_arr_h=shared_arr_h)
        _draw_vertical_plan(canvas, draw, box_r, spec_r, plan_r, style, forced_arr_h=shared_arr_h)
        return

    # Fallback when one/both sides are non-vertical (e.g. horizontal or no-arrow): still keep top headers matched
    _render_sub_block(canvas, draw, box_l, spec_l, style)
    _render_sub_block(canvas, draw, box_r, spec_r, style)


def _render_asymmetric_split_aligned(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box_l: Tuple[int, int, int, int],
    panel_l: SignPanel,
    box_r: Tuple[int, int, int, int],
    panel_r: SignPanel,
    style: VisualStyle,
) -> None:
    """
    Solves asymmetric split sheets (e.g. left has 1 block, right has 2 blocks with arrow='none'):
    stacks each side's text blocks cleanly into the upper/lower text band and aligns BOTH arrows
    at the exact same vertical Y level and identical size—leaving ZERO empty half-column void!
    """
    font_path = _get_font_path(style)
    lx0, y0, lx1, y1 = box_l
    rx0, _, rx1, _ = box_r
    col_w = min(lx1 - lx0, rx1 - rx0)
    ch = y1 - y0

    arrows_on_top = (panel_l.arrow_placement == "top") or (panel_r.arrow_placement == "top")
    is_horiz = (
        panel_l.arrow in ("left", "right", "left_right")
        and panel_r.arrow in ("left", "right", "left_right")
    )
    arr_h = int(ch * (0.27 if is_horiz else 0.32))
    arr_w = int(col_w * 0.94)
    gap_y = int(ch * 0.035)
    text_band_h = max(40, ch - arr_h - gap_y)

    specs_l = [_panel_to_spec(panel_l)]
    if _has_lower_secondary(panel_l) and panel_l.secondary is not None:
        specs_l.append(_sec_to_spec(panel_l.secondary, panel_l.uppercase))

    specs_r = [_panel_to_spec(panel_r)]
    if _has_lower_secondary(panel_r) and panel_r.secondary is not None:
        specs_r.append(_sec_to_spec(panel_r.secondary, panel_r.uppercase))

    plan_l = _plan_stacked_text_groups(draw, col_w, text_band_h, specs_l, font_path, allow_2col=False)
    plan_r = _plan_stacked_text_groups(draw, col_w, text_band_h, specs_r, font_path, allow_2col=False)

    # Match subtitle font sizes across Left and Right halves
    sub_sizes = [
        int(round(it[0].font.size * getattr(it[0], "scale_y", 1.0)))
        for pl in (plan_l, plan_r)
        for it in pl.items
        if it[0] is not None
    ]
    if sub_sizes:
        min_sub = min(sub_sizes)
        plan_l = _plan_stacked_text_groups(draw, col_w, text_band_h, specs_l, font_path, forced_sub_cap=min_sub, allow_2col=False)
        plan_r = _plan_stacked_text_groups(draw, col_w, text_band_h, specs_r, font_path, forced_sub_cap=min_sub, allow_2col=False)

    if arrows_on_top:
        arr_y = y0
        text_y0 = y0 + arr_h + gap_y
    else:
        text_y0 = y0
        arr_y = y1 - arr_h

    for bx0, bx1, pnl, tplan in ((lx0, lx1, panel_l, plan_l), (rx0, rx1, panel_r, plan_r)):
        bw = bx1 - bx0
        if tplan.items:
            _draw_stacked_text_groups(
                draw,
                bx0 + bw / 2,
                text_y0 + max(0, (text_band_h - tplan.total_h) / 2),
                bw,
                tplan,
                style,
                draw_divider=(len(tplan.items) >= 2),
            )
        arr_img = render_arrow_block(
            pnl.arrow,
            arr_w,
            arr_h,
            style=style,
            duplicate=pnl.duplicate_arrow,
            expand=True,
        )
        canvas.paste(arr_img, (int(bx0 + (bw - arr_w) / 2), int(arr_y)), arr_img)


def _render_panel(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    panel: SignPanel,
    style: VisualStyle,
) -> None:
    if _should_use_side_blocks(panel):
        _render_side_blocks_panel(canvas, draw, box, panel, style)
        return

    x0, y0, x1, y1 = box
    spec = _panel_to_spec(panel)
    if not _has_lower_secondary(panel):
        _render_sub_block(canvas, draw, box, spec, style)
        return

    assert panel.secondary is not None
    h = y1 - y0
    mid_gap = int(h * 0.04)
    half_h = (h - mid_gap) // 2
    _render_sub_block(canvas, draw, (x0, y0, x1, y0 + half_h), spec, style)
    _render_sub_block(
        canvas,
        draw,
        (x0, y0 + half_h + mid_gap, x1, y1),
        _sec_to_spec(panel.secondary, panel.uppercase),
        style,
    )


def render_sheet_image(sheet: SheetConfig, mode: str = "preview") -> Image.Image:
    """Renders an entire A3 or A4 landscape sheet (single or split) as an RGB PIL Image."""
    fmt: PageFormat = sheet.format if sheet.format in ("A3", "A4") else "A4"
    W, H = SHEET_PIXEL_SIZES[mode][fmt]
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font_path = _get_font_path(sheet.style)

    pad_x = int(W * 0.030)
    pad_y = int(H * 0.038)

    if sheet.layout == "single":
        _render_panel(canvas, draw, (pad_x, pad_y, W - pad_x, H - pad_y), sheet.left, sheet.style)
        return canvas

    content_y0 = pad_y
    shared_hdr = _normalize_text(sheet.shared_header, sheet.left.uppercase or sheet.right.uppercase)
    if shared_hdr:
        hdr_max_h = int(H * 0.14)
        hdr_m = _fit_text(draw, shared_hdr, font_path, W - 2 * pad_x, hdr_max_h, int(H * 0.13))
        if hdr_m:
            _draw_text_block(draw, hdr_m, W / 2, pad_y, sheet.style)
            content_y0 = pad_y + hdr_m.total_h + int(H * 0.03)

    content_y1 = H - pad_y
    shared_ftr = _normalize_text(sheet.shared_footer, sheet.left.uppercase or sheet.right.uppercase)
    if shared_ftr:
        ftr_max_h = int(H * 0.16)
        ftr_m = _fit_text(draw, shared_ftr, font_path, W - 2 * pad_x, ftr_max_h, int(H * 0.13))
        if ftr_m:
            ftr_y = H - pad_y - ftr_m.total_h
            _draw_text_block(draw, ftr_m, W / 2, ftr_y, sheet.style)
            content_y1 = ftr_y - int(H * 0.03)

    cx = W // 2
    div_w = max(3, int(round(W * 0.0045)))
    div_y0 = content_y0
    div_y1 = content_y1
    draw.line([(cx, div_y0), (cx, div_y1)], fill=(0, 0, 0), width=div_w)
    r = div_w / 2
    draw.ellipse([cx - r, div_y0 - r, cx + r, div_y0 + r], fill=(0, 0, 0))
    draw.ellipse([cx - r, div_y1 - r, cx + r, div_y1 + r], fill=(0, 0, 0))

    inner_pad = int(W * 0.024)
    lx0, lx1 = pad_x, cx - inner_pad
    rx0, rx1 = cx + inner_pad, W - pad_x

    left_sec = _has_lower_secondary(sheet.left)
    right_sec = _has_lower_secondary(sheet.right)
    left_side_blk = _should_use_side_blocks(sheet.left)
    right_side_blk = _should_use_side_blocks(sheet.right)

    # Split sheet where one or both sides have a lower secondary group (arrow="none"):
    # stack each column's groups cleanly with horizontal dividers and keep BOTH main arrows
    # aligned on the same baseline and identical size.
    can_stacked_split_align = (
        (left_sec or right_sec)
        and not left_side_blk
        and not right_side_blk
        and sheet.left.arrow != "none"
        and sheet.right.arrow != "none"
        and _extract_directional_map(_panel_to_spec(sheet.left), sheet.left.uppercase) is None
        and _extract_directional_map(_panel_to_spec(sheet.right), sheet.right.uppercase) is None
        and sheet.left.arrow_placement not in ("left", "right", "both_sides", "between")
        and sheet.right.arrow_placement not in ("left", "right", "both_sides", "between")
        and (not left_sec or (sheet.left.secondary is not None and sheet.left.secondary.arrow == "none"))
        and (not right_sec or (sheet.right.secondary is not None and sheet.right.secondary.arrow == "none"))
    )
    if can_stacked_split_align:
        _render_asymmetric_split_aligned(
            canvas,
            draw,
            (lx0, content_y0, lx1, content_y1),
            sheet.left,
            (rx0, content_y0, rx1, content_y1),
            sheet.right,
            sheet.style,
        )
        return canvas

    if (left_sec and not left_side_blk) or (right_sec and not right_side_blk):
        ch = content_y1 - content_y0
        mid_gap = int(ch * 0.045)
        half_h = (ch - mid_gap) // 2

        top_l = (lx0, content_y0, lx1, content_y0 + half_h)
        top_r = (rx0, content_y0, rx1, content_y0 + half_h)
        _render_synchronized_pair(
            canvas,
            draw,
            top_l,
            _panel_to_spec(sheet.left),
            top_r,
            _panel_to_spec(sheet.right),
            sheet.style,
        )

        bot_y0 = content_y0 + half_h + mid_gap
        bot_l = (lx0, bot_y0, lx1, content_y1)
        bot_r = (rx0, bot_y0, rx1, content_y1)
        sec_l_spec = _sec_to_spec(sheet.left.secondary, sheet.left.uppercase) if left_sec and not left_side_blk and sheet.left.secondary else None
        sec_r_spec = _sec_to_spec(sheet.right.secondary, sheet.right.uppercase) if right_sec and not right_side_blk and sheet.right.secondary else None
        _render_synchronized_pair(canvas, draw, bot_l, sec_l_spec, bot_r, sec_r_spec, sheet.style)
    elif left_side_blk or right_side_blk:
        _render_panel(canvas, draw, (lx0, content_y0, lx1, content_y1), sheet.left, sheet.style)
        _render_panel(canvas, draw, (rx0, content_y0, rx1, content_y1), sheet.right, sheet.style)
    else:
        _render_synchronized_pair(
            canvas,
            draw,
            (lx0, content_y0, lx1, content_y1),
            _panel_to_spec(sheet.left),
            (rx0, content_y0, rx1, content_y1),
            _panel_to_spec(sheet.right),
            sheet.style,
        )

    return canvas


def render_sheet_png_bytes(sheet: SheetConfig, mode: str = "preview") -> bytes:
    img = render_sheet_image(sheet, mode=mode)
    buf = io.BytesIO()
    if mode == "print":
        dpi = (240, 240) if sheet.format == "A3" else (250, 250)
        img.save(buf, format="PNG", dpi=dpi, optimize=True)
    else:
        img.save(buf, format="PNG")
    return buf.getvalue()
