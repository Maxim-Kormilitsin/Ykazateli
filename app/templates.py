from __future__ import annotations

import base64
import copy
from functools import lru_cache
import io
import json
from PIL import Image, ImageDraw

from app.arrows import render_arrow_image


TEMPLATES_CATALOG: list[dict] = [
    {
        "id": "tpl-reg-plain",
        "group": "Регистрация",
        "title": "Регистрация (просто надпись)",
        "description": "Без стрелки, крупный заголовок и название",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "РЕГИСТРАЦИЯ",
                "main_text": "МЕРОПРИЯТИЕ",
                "bottom_text": "",
                "arrow": "none",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-reg-arrow",
        "group": "Регистрация",
        "title": "Регистрация со стрелкой",
        "description": "Текст сверху, крупная стрелка снизу",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "РЕГИСТРАЦИЯ",
                "main_text": "ЗАГРУЗОЧНЫЙ ХОЛЛ",
                "bottom_text": "",
                "arrow": "up",
                "arrow_placement": "bottom",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-reg-floor",
        "group": "Регистрация",
        "title": "Регистрация со стрелкой и этажом",
        "description": "Стрелка в середине между заголовком и этажом",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "РЕГИСТРАЦИЯ",
                "main_text": "АУДИТОРИЯ",
                "bottom_text": "2 ЭТАЖ",
                "arrow": "up",
                "arrow_placement": "between",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-reg-stairs",
        "group": "Регистрация",
        "title": "Регистрация по лестнице + этаж",
        "description": "Иконка лестницы в центре и подпись этажа",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "РЕГИСТРАЦИЯ",
                "main_text": "",
                "bottom_text": "3 ЭТАЖ",
                "arrow": "stairs_up_left",
                "arrow_placement": "between",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-rooms-arrow-right",
        "group": "Аудитории (разные позиции)",
        "title": "Аудитории слева · стрелка справа",
        "description": "Список аудиторий и поворот направо",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "ЗАГОЛОВОК · 3 ЭТАЖ",
                "main_text": "АУД. 101\nАУД. 102\nАУД. 103",
                "bottom_text": "",
                "arrow": "turn_up_right",
                "arrow_placement": "right",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-rooms-arrow-left",
        "group": "Аудитории (разные позиции)",
        "title": "Стрелка слева · аудитории справа",
        "description": "Поворот налево слева, список справа",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "ЗАГОЛОВОК · 3 ЭТАЖ",
                "main_text": "АУД. 201\nАУД. 202\nАУД. 203",
                "bottom_text": "",
                "arrow": "turn_up_left",
                "arrow_placement": "left",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-rooms-arrow-bottom",
        "group": "Аудитории (разные позиции)",
        "title": "Аудитория сверху · стрелка снизу",
        "description": "Крупный номер аудитории и стрелка снизу",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "ЗАГОЛОВОК",
                "main_text": "АУДИТОРИЯ",
                "bottom_text": "",
                "arrow": "up",
                "arrow_placement": "bottom",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-rooms-arrow-top",
        "group": "Аудитории (разные позиции)",
        "title": "Стрелка сверху · аудитории снизу",
        "description": "Стрелка над аудиторией",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "ЗАГОЛОВОК",
                "main_text": "АУД. 101\nАУД. 102",
                "bottom_text": "",
                "arrow": "down",
                "arrow_placement": "top",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-stairs-rooms",
        "group": "Аудитории (разные позиции)",
        "title": "Лестница + список аудиторий + этаж",
        "description": "Лестница сбоку, этаж снизу",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "",
                "main_text": "АУД. 301\nАУД. 302",
                "bottom_text": "3 ЭТАЖ",
                "arrow": "stairs_up_left",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-stairs-two-blocks",
        "group": "Аудитории (разные позиции)",
        "title": "Лестница сбоку + 2 блока (классы)",
        "description": "Крупная лестница слева и 2 группы с разделителем",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "7 КЛАСС",
                "main_text": "Г - 400\nГ - 406",
                "bottom_text": "",
                "arrow": "stairs_up_left",
                "arrow_placement": "side_blocks",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": {
                    "top_text": "8-9 КЛАСС",
                    "main_text": "Г - 404",
                    "bottom_text": "",
                    "arrow": "none",
                    "arrow_placement": "auto",
                    "duplicate_arrow": False,
                },
            },
        },
    },
    {
        "id": "tpl-fork-labels",
        "group": "Развилки и два направления",
        "title": "Развилка с подписями направлений",
        "description": "Прямо и направо с отдельными блоками",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "",
                "main_text": "",
                "bottom_text": "",
                "arrow": "fork_right_up",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "dir_labels": {
                    "up": "8-9 КЛАСС\nА - 303\nА - 320",
                    "right": "7 КЛАСС\nБ - 205",
                },
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-lr-labels",
        "group": "Развилки и два направления",
        "title": "Два направления (← Лево | Право →)",
        "description": "Одна стрелка ←→ и подписи слева и справа",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "single",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "",
                "main_text": "",
                "bottom_text": "",
                "arrow": "left_right",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "dir_labels": {
                    "left": "7 КЛАСС\nГ - 400\nГ - 406",
                    "right": "8-9 КЛАСС\nА - 303",
                },
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-split-lr",
        "group": "Разделённые (50 / 50)",
        "title": "Разделённый (лево | право)",
        "description": "Две половины листа с выровненными стрелками",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "split",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "7 КЛАСС",
                "main_text": "АУД. 101",
                "bottom_text": "",
                "arrow": "left",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
            "right": {
                "top_text": "8-9 КЛАСС",
                "main_text": "АУД. 202",
                "bottom_text": "",
                "arrow": "right",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-split-shared",
        "group": "Разделённые (50 / 50)",
        "title": "Разделённый с общим заголовком",
        "description": "Общий заголовок сверху и 2 стороны",
        "sheet": {
            "name": "",
            "format": "A4",
            "layout": "split",
            "style": "modern",
            "shared_header": "ОБЩИЙ ЗАГОЛОВОК",
            "shared_footer": "",
            "left": {
                "top_text": "7 КЛАСС",
                "main_text": "АУД. 101\nАУД. 102",
                "bottom_text": "",
                "arrow": "turn_up_left",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
            "right": {
                "top_text": "8-9 КЛАСС",
                "main_text": "АУД. 205",
                "bottom_text": "",
                "arrow": "up",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": None,
            },
        },
    },
    {
        "id": "tpl-split-two-blocks",
        "group": "Разделённые (50 / 50)",
        "title": "Разделённый · по 2 блока + стрелки",
        "description": "По 2 группы классов с разделителем и стрелки внизу",
        "sheet": {
            "name": "",
            "format": "A3",
            "layout": "split",
            "style": "modern",
            "shared_header": "",
            "shared_footer": "",
            "left": {
                "top_text": "7 КЛАСС",
                "main_text": "Г - 400\nГ - 406",
                "bottom_text": "",
                "arrow": "left",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": {
                    "top_text": "8-9 КЛАСС",
                    "main_text": "Г - 404",
                    "bottom_text": "",
                    "arrow": "none",
                    "arrow_placement": "auto",
                    "duplicate_arrow": False,
                },
            },
            "right": {
                "top_text": "7 КЛАСС",
                "main_text": "Б - 502",
                "bottom_text": "",
                "arrow": "right",
                "arrow_placement": "auto",
                "duplicate_arrow": False,
                "uppercase": True,
                "secondary": {
                    "top_text": "8-9 КЛАСС",
                    "main_text": "А - 303\nА - 320",
                    "bottom_text": "",
                    "arrow": "none",
                    "arrow_placement": "auto",
                    "duplicate_arrow": False,
                },
            },
        },
    },
]


@lru_cache(maxsize=64)
def render_template_icon_png_bytes(sheet_json: str) -> bytes:
    """Renders a crisp 148x104 schematic pictogram PNG for a template sheet JSON."""
    data = json.loads(sheet_json)
    W, H = 148, 104
    img = Image.new("RGBA", (W, H), (255, 255, 255, 255))
    draw = ImageDraw.Draw(img)
    style = data.get("style", "modern")

    pad_x, pad_y = 8, 7

    def draw_bars(bx: int, by: int, bw: int, bh: int, lines: int = 1, kind: str = "main", align: str = "center") -> None:
        if bw < 6 or bh < 3 or lines <= 0:
            return
        color = (15, 23, 42, 255) if kind == "main" else (71, 85, 105, 255)
        width_frac = 0.84 if kind == "main" else 0.56
        gap = max(2, min(4, bh // (lines * 3 + 1)))
        bar_h = max(3, min(10 if kind == "main" else 6, (bh - gap * (lines - 1)) // lines))
        tot_h = bar_h * lines + gap * (lines - 1)
        cy = by + max(0, (bh - tot_h) // 2)
        for idx in range(lines):
            w_scale = width_frac * (0.86 if (lines > 1 and idx == lines - 1) else 1.0)
            bar_w = max(8, int(bw * w_scale))
            if align == "center":
                rx0 = bx + (bw - bar_w) // 2
            elif align == "left":
                rx0 = bx
            else:
                rx0 = bx + bw - bar_w
            ry0 = cy + idx * (bar_h + gap)
            rad = max(1, bar_h // 2)
            draw.rounded_rectangle([rx0, ry0, rx0 + bar_w, ry0 + bar_h], radius=rad, fill=color)

    def paste_arrow(ax: int, ay: int, aw: int, ah: int, arrow_id: str, duplicate: bool = False) -> None:
        if arrow_id == "none" or aw < 8 or ah < 8:
            return
        if duplicate and not arrow_id.startswith("fork_"):
            sub_w = max(6, (aw - 4) // 2)
            for off_x in (0, sub_w + 4):
                a_img = render_arrow_image(arrow_id, sub_w, ah, style=style, expand=False)  # type: ignore[arg-type]
                img.paste(a_img, (ax + off_x, ay), a_img)
            return
        a_img = render_arrow_image(arrow_id, aw, ah, style=style, expand=False)  # type: ignore[arg-type]
        img.paste(a_img, (ax, ay), a_img)

    def draw_mini_panel(box: tuple[int, int, int, int], p: dict) -> None:
        x0, y0, x1, y1 = box
        w = max(16, x1 - x0)
        h = max(16, y1 - y0)
        arrow = p.get("arrow") or "none"
        place = p.get("arrow_placement") or "auto"
        dup = bool(p.get("duplicate_arrow"))
        top_t = (p.get("top_text") or "").strip()
        main_t = (p.get("main_text") or "").strip()
        bot_t = (p.get("bottom_text") or "").strip()
        dir_labels = p.get("dir_labels") or {}
        sec = p.get("secondary")
        has_sec = isinstance(sec, dict) and any((sec.get(k) or "").strip() for k in ("top_text", "main_text", "bottom_text"))

        if arrow in ("fork_right_up", "fork_left_up", "fork_left_right_up", "left_right", "up_down") and dir_labels:
            if arrow == "left_right":
                txt_h = int(h * 0.42)
                mid = x0 + w // 2
                draw_bars(x0 + 2, y0 + 2, (w // 2) - 5, txt_h, lines=2, kind="main")
                draw_bars(mid + 3, y0 + 2, (w // 2) - 5, txt_h, lines=2, kind="main")
                draw.line([(mid, y0 + 2), (mid, y0 + txt_h)], fill=(71, 85, 105, 255), width=1)
                paste_arrow(x0 + 4, y0 + txt_h + 6, w - 8, h - txt_h - 8, arrow)
                return
            if arrow in ("fork_right_up", "fork_left_up"):
                top_h = int(h * 0.34)
                draw_bars(x0 + int(w * 0.14), y0 + 2, int(w * 0.72), top_h, lines=2, kind="main")
                ah = int(h * 0.48)
                aw = int(w * 0.48)
                if arrow == "fork_right_up":
                    paste_arrow(x0 + 3, y0 + top_h + 4, aw, ah, arrow)
                    draw_bars(x0 + aw + 6, y0 + top_h + 6, w - aw - 9, ah - 4, lines=2, kind="sub")
                else:
                    draw_bars(x0 + 3, y0 + top_h + 6, w - aw - 9, ah - 4, lines=2, kind="sub")
                    paste_arrow(x1 - aw - 3, y0 + top_h + 4, aw, ah, arrow)
                return
            if arrow == "fork_left_right_up":
                top_h = int(h * 0.30)
                draw_bars(x0 + int(w * 0.22), y0 + 2, int(w * 0.56), top_h, lines=2, kind="main")
                side_w = int(w * 0.26)
                mid_w = w - 2 * side_w - 6
                paste_arrow(x0 + side_w + 3, y0 + top_h + 6, mid_w, h - top_h - 8, arrow)
                draw_bars(x0 + 1, y0 + top_h + 10, side_w - 2, h - top_h - 14, lines=2, kind="sub")
                draw_bars(x1 - side_w + 1, y0 + top_h + 10, side_w - 2, h - top_h - 14, lines=2, kind="sub")
                return
            paste_arrow(x0 + w // 4, y0 + h // 3, w // 2, h // 3, arrow)
            draw_bars(x0 + 4, y0 + 2, w - 8, h // 4, lines=1, kind="main")
            draw_bars(x0 + 4, y1 - h // 4, w - 8, h // 4 - 2, lines=1, kind="sub")
            return

        use_side_blocks = place == "side_blocks" or (
            place == "auto" and arrow.startswith("stairs_") and has_sec and (sec or {}).get("arrow", "none") == "none"
        )
        if use_side_blocks and arrow != "none":
            on_right = arrow.endswith("_right") or arrow == "right"
            arr_w = int(w * 0.42)
            txt_w = w - arr_w - 6
            if on_right:
                tx0 = x0
                ax0 = x0 + txt_w + 6
            else:
                ax0 = x0
                tx0 = x0 + arr_w + 6
            paste_arrow(ax0, y0 + 4, arr_w, h - 8, arrow, duplicate=dup)
            blk_h = (h - 10) // 2
            draw_bars(tx0, y0 + 3, txt_w, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(tx0, y0 + 5 + blk_h // 3, txt_w, max(8, (blk_h * 2) // 3 - 4), lines=2, kind="main")
            div_y = y0 + h // 2
            draw.line([(tx0 + 4, div_y), (tx0 + txt_w - 4, div_y)], fill=(15, 23, 42, 255), width=2)
            draw_bars(tx0, div_y + 4, txt_w, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(tx0, div_y + 6 + blk_h // 3, txt_w, max(8, (blk_h * 2) // 3 - 4), lines=1, kind="main")
            return

        if has_sec and (sec or {}).get("arrow", "none") == "none" and arrow != "none" and place not in ("left", "right", "both_sides", "between"):
            arr_h = int(h * 0.28)
            txt_h = max(16, h - arr_h - 4)
            if place == "top":
                paste_arrow(x0 + 4, y0 + 2, w - 8, arr_h, arrow, duplicate=dup)
                ty0 = y0 + arr_h + 4
            else:
                ty0 = y0
                paste_arrow(x0 + 4, y1 - arr_h - 1, w - 8, arr_h, arrow, duplicate=dup)
            blk_h = (txt_h - 6) // 2
            draw_bars(x0 + 4, ty0 + 1, w - 8, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(x0 + 2, ty0 + 2 + blk_h // 3, w - 4, max(6, (blk_h * 2) // 3 - 2), lines=1, kind="main")
            div_y = ty0 + txt_h // 2
            draw.line([(x0 + 6, div_y), (x1 - 6, div_y)], fill=(15, 23, 42, 255), width=1)
            draw_bars(x0 + 4, div_y + 3, w - 8, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(x0 + 2, div_y + 4 + blk_h // 3, w - 4, max(6, (blk_h * 2) // 3 - 2), lines=1, kind="main")
            return

        main_lines = [ln for ln in main_t.splitlines() if ln.strip()]
        if place == "auto":
            if arrow == "none":
                eff_place = "none"
            elif arrow.startswith("stairs_") and main_t and (len(main_lines) >= 2 or not top_t):
                eff_place = "left" if arrow.endswith("_left") else "right"
            elif bot_t:
                eff_place = "between"
            else:
                eff_place = "bottom"
        else:
            eff_place = place if arrow != "none" else "none"

        if eff_place in ("left", "right") and arrow != "none":
            hdr_h = 10 if top_t else 0
            ftr_h = 10 if bot_t else 0
            if top_t:
                draw_bars(x0 + 4, y0 + 1, w - 8, 8, lines=1, kind="sub")
            if bot_t:
                draw_bars(x0 + 8, y1 - 9, w - 16, 8, lines=1, kind="sub")
            ry0 = y0 + hdr_h
            rh = max(12, h - hdr_h - ftr_h)
            aw = int(w * 0.40)
            tw = w - aw - 6
            ax = x0 if eff_place == "left" else x1 - aw
            tx = x0 + aw + 6 if eff_place == "left" else x0
            paste_arrow(ax, ry0 + 3, aw, rh - 6, arrow, duplicate=dup)
            draw_bars(tx, ry0 + 3, tw, rh - 6, lines=min(3, max(1, len(main_lines))), kind="main")
            return

        if eff_place == "both_sides" and arrow != "none":
            sw = int(w * 0.24)
            cw = w - 2 * sw - 6
            paste_arrow(x0, y0 + 6, sw, h - 12, arrow)
            paste_arrow(x1 - sw, y0 + 6, sw, h - 12, arrow)
            draw_bars(x0 + sw + 3, y0 + 6, cw, h - 12, lines=min(2, max(1, len(main_lines))), kind="main")
            return

        slots: list[tuple[str, int]] = []
        if eff_place == "none":
            if top_t:
                slots.append(("sub", 1))
            if main_t:
                slots.append(("main", min(2, max(1, len(main_lines)))))
            if bot_t:
                slots.append(("sub", 1))
        elif eff_place == "top":
            if top_t:
                slots.append(("sub", 1))
            slots.append(("arrow", 1))
            if main_t:
                slots.append(("main", min(2, max(1, len(main_lines)))))
            if bot_t:
                slots.append(("sub", 1))
        elif eff_place == "between":
            if top_t:
                slots.append(("sub", 1))
            if main_t and bot_t:
                slots.append(("main", min(2, len(main_lines))))
            elif main_t and not top_t and not bot_t:
                slots.append(("main", 1))
            slots.append(("arrow", 1))
            if bot_t:
                slots.append(("sub", 1))
            elif main_t and not bot_t:
                slots.append(("main", 1))
        else:
            if top_t:
                slots.append(("sub", 1))
            if main_t:
                slots.append(("main", min(2, max(1, len(main_lines)))))
            if bot_t:
                slots.append(("sub", 1))
            slots.append(("arrow", 1))

        if not slots:
            return
        weights = [3.2 if k == "arrow" else (2.4 if k == "main" else 1.2) for k, _ in slots]
        tot_w = sum(weights) or 1.0
        gap_v = 3
        usable_h = max(12, h - gap_v * (len(slots) - 1))
        cy = y0
        for (kind, lcnt), wt in zip(slots, weights):
            sh = max(6, int(round(usable_h * (wt / tot_w))))
            if kind == "arrow":
                paste_arrow(x0 + 4, cy, w - 8, sh, arrow, duplicate=dup)
            else:
                draw_bars(x0 + 2, cy, w - 4, sh, lines=lcnt, kind=kind)
            cy += sh + gap_v

    content_y0 = pad_y
    content_y1 = H - pad_y
    shared_hdr = (data.get("shared_header") or "").strip()
    shared_ftr = (data.get("shared_footer") or "").strip()
    if data.get("layout") == "split" and shared_hdr:
        draw_bars(pad_x + 12, pad_y, W - 2 * pad_x - 24, 10, lines=1, kind="sub")
        content_y0 = pad_y + 13
    if data.get("layout") == "split" and shared_ftr:
        draw_bars(pad_x + 12, H - pad_y - 10, W - 2 * pad_x - 24, 10, lines=1, kind="sub")
        content_y1 = H - pad_y - 13

    if data.get("layout") == "split":
        cx = W // 2
        draw.line([(cx, content_y0), (cx, content_y1)], fill=(15, 23, 42, 255), width=2)
        draw_mini_panel((pad_x, content_y0, cx - 5, content_y1), data.get("left") or {})
        draw_mini_panel((cx + 5, content_y0, W - pad_x, content_y1), data.get("right") or {})
    else:
        draw_mini_panel((pad_x, content_y0, W - pad_x, content_y1), data.get("left") or {})

    draw.rectangle([0, 0, W - 1, H - 1], outline=(203, 213, 225, 255), width=1)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def template_icon_data_url(sheet_json: str) -> str:
    b64 = base64.b64encode(render_template_icon_png_bytes(sheet_json)).decode("ascii")
    return f"data:image/png;base64,{b64}"


def get_templates_list(include_data_url: bool = True) -> list[dict]:
    out = copy.deepcopy(TEMPLATES_CATALOG)
    for tpl in out:
        s_json = json.dumps(tpl["sheet"], sort_keys=True, ensure_ascii=False)
        if include_data_url:
            tpl["icon"] = template_icon_data_url(s_json)
        else:
            tpl["icon_png"] = render_template_icon_png_bytes(s_json)
    return out
