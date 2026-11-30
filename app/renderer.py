from __future__ import annotations

import io
import os
from dataclasses import dataclass
from typing import Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from app.arrows import render_arrow_block
from app.models import ArrowPlacement, ArrowType, PageFormat, SheetConfig, SignPanel, SubSignBlock, VisualStyle


FONT_PATHS = {
    "modern": [
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\tahomabd.ttf",
    ],
    "classic": [
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ],
    "gradient": [
        r"C:\Windows\Fonts\ariblk.ttf",
        r"C:\Windows\Fonts\impact.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
    ],
}


def _get_font_path(style: VisualStyle) -> str:
    for path in FONT_PATHS.get(style, FONT_PATHS["modern"]):
        if os.path.exists(path):
            return path
    return r"C:\Windows\Fonts\arialbd.ttf"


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


def _normalize_text(text: str, uppercase: bool) -> str:
    t = (text or "").strip()
    if uppercase:
        t = t.upper()
    return t


def _measure_multiline(
    draw: ImageDraw.ImageDraw,
    lines: list[str],
    font_path: str,
    font_size: int,
    line_gap_ratio: float = 0.20,
) -> TextBlockMetrics:
    font = ImageFont.truetype(font_path, max(8, font_size))
    widths: list[int] = []
    heights: list[int] = []
    ref_bbox = draw.textbbox((0, 0), "АБВГ890", font=font)
    ref_h = max(1, ref_bbox[3] - ref_bbox[1])
    for line in lines:
        bbox = draw.textbbox((0, 0), line if line else " ", font=font)
        widths.append(max(1, bbox[2] - bbox[0]))
        heights.append(max(1, bbox[3] - bbox[1]))
    gap = int(round(ref_h * line_gap_ratio))
    total_w = max(widths) if widths else 0
    total_h = sum(heights) + max(0, len(lines) - 1) * gap
    return TextBlockMetrics(
        lines=lines,
        font=font,
        line_heights=heights,
        line_widths=widths,
        line_gap=gap,
        total_w=total_w,
        total_h=total_h,
    )


def _fit_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    font_path: str,
    max_w: int,
    max_h: int,
    max_size: int,
    min_size: int = 12,
    line_gap_ratio: float = 0.20,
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

    best_overall: Optional[TextBlockMetrics] = None
    best_font_size = -1

    for idx, lines in enumerate(candidates):
        lo, hi = min_size, max(min_size, max_size)
        best_sz = min_size
        while lo <= hi:
            mid = (lo + hi) // 2
            m = _measure_multiline(draw, lines, font_path, mid, line_gap_ratio)
            if m.total_w <= max_w and m.total_h <= max_h:
                best_sz = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if idx == 0 or best_sz >= best_font_size * 1.18:
            best_font_size = best_sz
            best_overall = _measure_multiline(draw, lines, font_path, best_sz, line_gap_ratio)

    return best_overall


def _draw_text_block(
    draw: ImageDraw.ImageDraw,
    metrics: TextBlockMetrics,
    cx: float,
    y_top: float,
    style: VisualStyle,
    color: Tuple[int, int, int] = (0, 0, 0),
) -> None:
    y = y_top
    for i, line in enumerate(metrics.lines):
        bbox = draw.textbbox((0, 0), line, font=metrics.font)
        w = bbox[2] - bbox[0]
        x = cx - w / 2 - bbox[0]
        y_draw = y - bbox[1]
        if style == "gradient":
            off = max(2, int(round(metrics.font.size * 0.045)))
            draw.text((x + off, y_draw + off), line, font=metrics.font, fill=(190, 190, 190))
        draw.text((x, y_draw), line, font=metrics.font, fill=color)
        y += metrics.line_heights[i] + metrics.line_gap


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

    # Smart stairs layout:
    # - Wide sheet with 2+ audience lines (or audience without top_text): side-by-side stairs + audience, floor across bottom
    # - Otherwise (e.g. header + stairs + floor, or split half): large stairs centered between top/main and floor
    if arrow.startswith("stairs_"):
        if is_wide and main_text and (len(main_lines) >= 2 or not top_text):
            return "stairs_side_left" if arrow.endswith("_left") else "stairs_side_right"
        return "between" if bottom_text else "bottom"

    # Vertical / curved arrows with multi-line room list on wide sheet -> side-by-side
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


def _render_sub_block(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    top_text: str,
    main_text: str,
    bottom_text: str,
    arrow: ArrowType,
    arrow_placement: ArrowPlacement,
    duplicate_arrow: bool,
    uppercase: bool,
    style: VisualStyle,
) -> None:
    x0, y0, x1, y1 = box
    w = max(20, x1 - x0)
    h = max(20, y1 - y0)
    font_path = _get_font_path(style)

    t_top = _normalize_text(top_text, uppercase)
    t_main = _normalize_text(main_text, uppercase)
    t_bot = _normalize_text(bottom_text, uppercase)

    placement = _resolve_placement(arrow, arrow_placement, t_top, t_main, t_bot, w, h)
    has_arrow = arrow != "none"

    hero_max = int(h * 0.48)
    top_max = int(h * 0.20) if t_main else int(h * 0.40)
    bot_max = int(h * 0.19) if (t_main or t_top) else int(h * 0.38)

    # 1. Special Smart Stairs Side-by-Side Mode:
    #    [Stairs huge] | [Top + Main stacked]   and   [Bottom (Floor) across bottom]
    if placement in ("stairs_side_left", "stairs_side_right") and has_arrow:
        bot_m = _fit_text(draw, t_bot, font_path, w, int(h * 0.18), int(h * 0.18)) if t_bot else None
        bot_h = (bot_m.total_h + int(h * 0.04)) if bot_m else 0
        upper_h = max(30, h - bot_h)

        gap_x = int(w * 0.04)
        arr_col_w = int(w * 0.50)
        txt_col_w = max(20, w - arr_col_w - gap_x)

        if placement == "stairs_side_left":
            arr_x0 = x0
            txt_x0 = x0 + arr_col_w + gap_x
        else:
            txt_x0 = x0
            arr_x0 = x0 + txt_col_w + gap_x

        top_m = _fit_text(draw, t_top, font_path, txt_col_w, int(upper_h * 0.26), int(upper_h * 0.24)) if t_top else None
        main_frac = 0.66 if top_m else 0.92
        main_m = _fit_text(draw, t_main, font_path, txt_col_w, int(upper_h * main_frac), int(upper_h * 0.50)) if t_main else None

        txt_items = [m for m in (top_m, main_m) if m is not None]
        if txt_items:
            t_gap = int(upper_h * 0.05)
            tot_th = sum(m.total_h for m in txt_items) + max(0, len(txt_items) - 1) * t_gap
            cur_y = y0 + (upper_h - tot_th) / 2
            for m in txt_items:
                _draw_text_block(draw, m, txt_x0 + txt_col_w / 2, cur_y, style)
                cur_y += m.total_h + t_gap

        arr_h = int(upper_h * 0.90)
        arr_img = render_arrow_block(arrow, arr_col_w, arr_h, style=style, duplicate=duplicate_arrow)
        canvas.paste(arr_img, (arr_x0, int(y0 + (upper_h - arr_h) / 2)), arr_img)

        if bot_m:
            _draw_text_block(draw, bot_m, x0 + w / 2, y1 - bot_m.total_h, style)
        return

    # 2. Both Sides Mode: [Arrow]  [Text]  [Arrow]
    if placement == "both_sides" and has_arrow:
        rem_y0 = y0
        top_m = None
        if t_top:
            top_m = _fit_text(draw, t_top, font_path, w, int(h * 0.22), top_max)
            if top_m:
                rem_y0 += top_m.total_h + int(h * 0.03)
                _draw_text_block(draw, top_m, x0 + w / 2, y0, style)

        rem_h = max(20, y1 - rem_y0)
        gap_x = int(w * 0.03)
        side_w = int(w * 0.24)
        center_w = max(20, w - 2 * side_w - 2 * gap_x)
        center_x0 = x0 + side_w + gap_x

        main_m = _fit_text(draw, t_main, font_path, center_w, int(rem_h * (0.68 if t_bot else 0.90)), int(rem_h * 0.50))
        bot_m = _fit_text(draw, t_bot, font_path, center_w, int(rem_h * 0.24), int(rem_h * 0.22)) if t_bot else None
        txt_items = [m for m in (main_m, bot_m) if m is not None]
        if txt_items:
            t_gap = int(rem_h * 0.05)
            tot_th = sum(m.total_h for m in txt_items) + max(0, len(txt_items) - 1) * t_gap
            cur_y = rem_y0 + (rem_h - tot_th) / 2
            for m in txt_items:
                _draw_text_block(draw, m, center_x0 + center_w / 2, cur_y, style)
                cur_y += m.total_h + t_gap

        arr_h = int(rem_h * 0.86)
        arr_img = render_arrow_block(arrow, side_w, arr_h, style=style, duplicate=False)
        ay = int(rem_y0 + (rem_h - arr_h) / 2)
        canvas.paste(arr_img, (x0, ay), arr_img)
        canvas.paste(arr_img, (x1 - side_w, ay), arr_img)
        return

    # 3. Horizontal Split Mode: Arrow Left or Arrow Right
    if placement in ("left", "right") and has_arrow:
        rem_y0 = y0
        top_m = None
        if t_top:
            top_m = _fit_text(draw, t_top, font_path, w, int(h * 0.22), top_max)
            if top_m:
                rem_y0 += top_m.total_h + int(h * 0.035)

        rem_h = max(20, y1 - rem_y0)
        gap_x = int(w * 0.035)
        arrow_col_w = int(w * (0.48 if duplicate_arrow else 0.45))
        text_col_w = max(20, w - arrow_col_w - gap_x)

        if placement == "left":
            arr_x0 = x0
            txt_x0 = x0 + arrow_col_w + gap_x
        else:
            txt_x0 = x0
            arr_x0 = x0 + text_col_w + gap_x

        main_frac = 0.70 if t_bot else 0.94
        main_m = _fit_text(draw, t_main, font_path, text_col_w, int(rem_h * main_frac), int(rem_h * 0.52))
        bot_m = _fit_text(draw, t_bot, font_path, text_col_w, int(rem_h * 0.24), int(rem_h * 0.22)) if t_bot else None

        if top_m:
            _draw_text_block(draw, top_m, x0 + w / 2, y0, style)

        txt_items = [m for m in (main_m, bot_m) if m is not None]
        if txt_items:
            t_gap = int(rem_h * 0.05)
            tot_th = sum(m.total_h for m in txt_items) + max(0, len(txt_items) - 1) * t_gap
            cur_y = rem_y0 + (rem_h - tot_th) / 2
            for m in txt_items:
                _draw_text_block(draw, m, txt_x0 + text_col_w / 2, cur_y, style)
                cur_y += m.total_h + t_gap

        arr_h = int(rem_h * 0.90)
        arr_img = render_arrow_block(
            arrow,
            arrow_col_w,
            arr_h,
            style=style,
            duplicate=duplicate_arrow,
            stack_vertical=(arrow in ("left", "right", "left_right", "stairs_up_left", "stairs_up_right", "stairs_down_left", "stairs_down_right")),
        )
        canvas.paste(arr_img, (arr_x0, int(rem_y0 + (rem_h - arr_h) / 2)), arr_img)
        return

    # 4. Vertical Stack Modes: bottom, top, between, or no arrow
    gap_y = int(h * 0.032)
    n_texts = sum(1 for t in (t_top, t_main, t_bot) if t)

    if not has_arrow:
        if n_texts == 0:
            return
        main_frac = 0.64 if (t_top or t_bot) else 0.92
        if t_top and t_bot:
            main_frac = 0.52
        top_m = _fit_text(draw, t_top, font_path, w, int(h * (0.26 if t_main else 0.72)), top_max)
        main_m = _fit_text(draw, t_main, font_path, w, int(h * main_frac), hero_max)
        bot_m = _fit_text(draw, t_bot, font_path, w, int(h * (0.24 if (t_main or t_top) else 0.72)), bot_max)

        items = [m for m in (top_m, main_m, bot_m) if m is not None]
        tot_h = sum(m.total_h for m in items) + max(0, len(items) - 1) * gap_y
        cur_y = y0 + (h - tot_h) / 2
        for m in items:
            _draw_text_block(draw, m, x0 + w / 2, cur_y, style)
            cur_y += m.total_h + gap_y
        return

    # Vertical stack WITH large prominent arrow
    if n_texts == 0:
        arr_w = int(w * 0.90)
        arr_h = int(h * 0.90)
        arr_img = render_arrow_block(arrow, arr_w, arr_h, style=style, duplicate=duplicate_arrow)
        canvas.paste(arr_img, (int(x0 + (w - arr_w) / 2), int(y0 + (h - arr_h) / 2)), arr_img)
        return

    # If user picked "between" with only multi-line main_text, split lines cleanly above/below the arrow
    if placement == "between" and not t_top and not t_bot and t_main:
        m_lines = [ln.strip() for ln in t_main.splitlines() if ln.strip()]
        if len(m_lines) >= 2:
            split_idx = (len(m_lines) + 1) // 2
            t_top = "\n".join(m_lines[:split_idx])
            t_bot = "\n".join(m_lines[split_idx:])
            t_main = ""
            n_texts = 2

    # Give generous space to the arrow so pictograms are big and unmistakable
    if n_texts == 1:
        # Only audience (or only header) + arrow -> 42% text, 54% arrow!
        arrow_target_frac = 0.54
    elif n_texts == 2:
        arrow_target_frac = 0.48
    else:
        arrow_target_frac = 0.44

    if arrow.startswith("stairs_"):
        arrow_target_frac = max(arrow_target_frac, 0.50)

    arrow_min_h = int(h * arrow_target_frac)
    text_budget = max(30, h - arrow_min_h - gap_y * n_texts)

    if placement == "between" and n_texts == 2:
        if t_top and t_bot and not t_main:
            top_budget = int(text_budget * 0.50)
            bot_budget = max(20, text_budget - top_budget)
            main_budget = 0
            top_max = max(top_max, int(h * 0.30))
            bot_max = max(bot_max, int(h * 0.30))
        elif t_top and t_main and not t_bot:
            top_budget = int(text_budget * 0.44)
            main_budget = max(20, text_budget - top_budget)
            bot_budget = 0
            top_max = max(top_max, int(h * 0.30))
        else:  # t_main and t_bot and not t_top
            bot_budget = int(text_budget * 0.44)
            main_budget = max(20, text_budget - bot_budget)
            top_budget = 0
            bot_max = max(bot_max, int(h * 0.28))
    elif n_texts == 1:
        top_budget = text_budget if t_top else 0
        main_budget = text_budget if t_main else 0
        bot_budget = text_budget if t_bot else 0
    else:
        top_budget = int(text_budget * (0.32 if t_main else 0.62)) if t_top else 0
        bot_budget = int(text_budget * (0.30 if (t_main or t_top) else 0.62)) if t_bot else 0
        main_budget = max(20, text_budget - top_budget - bot_budget)

    top_m = _fit_text(draw, t_top, font_path, w, max(16, top_budget), top_max) if t_top else None
    main_m = _fit_text(draw, t_main, font_path, w, max(16, main_budget), hero_max) if t_main else None
    bot_m = _fit_text(draw, t_bot, font_path, w, max(16, bot_budget), bot_max) if t_bot else None

    actual_text_h = sum(m.total_h for m in (top_m, main_m, bot_m) if m is not None)
    elements_count = sum(1 for m in (top_m, main_m, bot_m) if m is not None) + 1
    spare_h = h - actual_text_h - gap_y * (elements_count - 1)
    arr_h = max(int(h * 0.36), min(int(h * 0.62), int(spare_h * 0.95)))
    arr_w = int(w * 0.92)

    arr_img = render_arrow_block(arrow, arr_w, arr_h, style=style, duplicate=duplicate_arrow)

    ordered: list[Tuple[str, object]] = []
    if placement == "top":
        ordered.append(("arrow", arr_img))
        if top_m:
            ordered.append(("text", top_m))
        if main_m:
            ordered.append(("text", main_m))
        if bot_m:
            ordered.append(("text", bot_m))
    elif placement == "between":
        if top_m and main_m and not bot_m:
            ordered.append(("text", top_m))
            ordered.append(("arrow", arr_img))
            ordered.append(("text", main_m))
        else:
            if top_m:
                ordered.append(("text", top_m))
            if main_m:
                ordered.append(("text", main_m))
            ordered.append(("arrow", arr_img))
            if bot_m:
                ordered.append(("text", bot_m))
    else:  # "bottom"
        if top_m:
            ordered.append(("text", top_m))
        if main_m:
            ordered.append(("text", main_m))
        if bot_m:
            ordered.append(("text", bot_m))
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


def _render_panel(
    canvas: Image.Image,
    draw: ImageDraw.ImageDraw,
    box: Tuple[int, int, int, int],
    panel: SignPanel,
    style: VisualStyle,
) -> None:
    x0, y0, x1, y1 = box
    sec: Optional[SubSignBlock] = panel.secondary
    has_sec = sec is not None and (
        bool(sec.top_text.strip())
        or bool(sec.main_text.strip())
        or bool(sec.bottom_text.strip())
        or sec.arrow != "none"
    )

    if not has_sec:
        _render_sub_block(
            canvas,
            draw,
            box,
            panel.top_text,
            panel.main_text,
            panel.bottom_text,
            panel.arrow,
            panel.arrow_placement,
            panel.duplicate_arrow,
            panel.uppercase,
            style,
        )
        return

    h = y1 - y0
    mid_gap = int(h * 0.04)
    half_h = (h - mid_gap) // 2
    _render_sub_block(
        canvas,
        draw,
        (x0, y0, x1, y0 + half_h),
        panel.top_text,
        panel.main_text,
        panel.bottom_text,
        panel.arrow,
        panel.arrow_placement,
        panel.duplicate_arrow,
        panel.uppercase,
        style,
    )
    assert sec is not None
    _render_sub_block(
        canvas,
        draw,
        (x0, y0 + half_h + mid_gap, x1, y1),
        sec.top_text,
        sec.main_text,
        sec.bottom_text,
        sec.arrow,
        sec.arrow_placement,
        sec.duplicate_arrow,
        panel.uppercase,
        style,
    )


def render_sheet_image(sheet: SheetConfig, mode: str = "preview") -> Image.Image:
    """Renders an entire A3 or A4 landscape sheet (single or split) as an RGB PIL Image."""
    fmt: PageFormat = sheet.format if sheet.format in ("A3", "A4") else "A4"
    W, H = SHEET_PIXEL_SIZES[mode][fmt]
    canvas = Image.new("RGB", (W, H), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    font_path = _get_font_path(sheet.style)

    pad_x = int(W * 0.032)
    pad_y = int(H * 0.040)

    if sheet.layout == "single":
        _render_panel(canvas, draw, (pad_x, pad_y, W - pad_x, H - pad_y), sheet.left, sheet.style)
        return canvas

    content_y0 = pad_y
    shared_hdr = _normalize_text(sheet.shared_header, sheet.left.uppercase or sheet.right.uppercase)
    if shared_hdr:
        hdr_max_h = int(H * 0.16)
        hdr_m = _fit_text(draw, shared_hdr, font_path, W - 2 * pad_x, hdr_max_h, int(H * 0.15))
        if hdr_m:
            _draw_text_block(draw, hdr_m, W / 2, pad_y, sheet.style)
            content_y0 = pad_y + hdr_m.total_h + int(H * 0.035)

    cx = W // 2
    div_w = max(3, int(round(W * 0.0045)))
    div_y0 = content_y0
    div_y1 = H - pad_y
    draw.line([(cx, div_y0), (cx, div_y1)], fill=(0, 0, 0), width=div_w)
    r = div_w / 2
    draw.ellipse([cx - r, div_y0 - r, cx + r, div_y0 + r], fill=(0, 0, 0))
    draw.ellipse([cx - r, div_y1 - r, cx + r, div_y1 + r], fill=(0, 0, 0))

    inner_pad = int(W * 0.025)
    left_box = (pad_x, content_y0, cx - inner_pad, H - pad_y)
    right_box = (cx + inner_pad, content_y0, W - pad_x, H - pad_y)

    _render_panel(canvas, draw, left_box, sheet.left, sheet.style)
    _render_panel(canvas, draw, right_box, sheet.right, sheet.style)
    return canvas


def render_sheet_png_bytes(sheet: SheetConfig, mode: str = "preview") -> bytes:
    img = render_sheet_image(sheet, mode=mode)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=(mode == "print"))
    return buf.getvalue()
