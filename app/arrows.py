from __future__ import annotations

import math
from typing import Tuple
from PIL import Image, ImageDraw

from app.models import ArrowType, VisualStyle


# Natural aspect ratios (width / height) for compact UI thumbnails & default proportions
ARROW_ASPECTS: dict[str, float] = {
    "none": 1.0,
    "left": 2.05,
    "right": 2.05,
    "up": 0.64,
    "down": 0.64,
    "up_left": 1.08,
    "up_right": 1.08,
    "down_left": 1.08,
    "down_right": 1.08,
    "turn_up_left": 1.25,
    "turn_up_right": 1.25,
    "turn_down_left": 1.25,
    "turn_down_right": 1.25,
    "uturn_left": 1.12,
    "uturn_right": 1.12,
    "stairs_up_right": 1.24,
    "stairs_up_left": 1.24,
    "stairs_down_right": 1.24,
    "stairs_down_left": 1.24,
    "left_right": 2.25,
    "up_down": 0.66,
    "fork_left_up": 1.65,
    "fork_right_up": 1.65,
    "fork_left_right_up": 2.30,
}

# Maximum aspect ratios when expand=True (widening arrows across landscape signs)
ARROW_MAX_ASPECTS: dict[str, float] = {
    "left": 4.2,
    "right": 4.2,
    "left_right": 4.8,
    "up": 0.70,
    "down": 0.70,
    "up_down": 0.72,
    "turn_up_left": 1.85,
    "turn_up_right": 1.85,
    "turn_down_left": 1.85,
    "turn_down_right": 1.85,
    "stairs_up_right": 1.42,
    "stairs_up_left": 1.42,
    "stairs_down_right": 1.42,
    "stairs_down_left": 1.42,
    "fork_left_up": 2.40,
    "fork_right_up": 2.40,
    "fork_left_right_up": 3.10,
}


def get_arrow_natural_aspect(arrow_type: ArrowType) -> float:
    return ARROW_ASPECTS.get(arrow_type, 1.0)


def _draw_capsule(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    radius: float,
    color: Tuple[int, int, int, int],
) -> None:
    w = max(1, int(round(radius * 2)))
    draw.line([p1, p2], fill=color, width=w)
    r = radius
    draw.ellipse([p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r], fill=color)
    draw.ellipse([p2[0] - r, p2[1] - r, p2[0] + r, p2[1] + r], fill=color)


def _draw_polyline_rounded(
    draw: ImageDraw.ImageDraw,
    pts: list[Tuple[float, float]],
    radius: float,
    color: Tuple[int, int, int, int],
) -> None:
    if len(pts) < 2:
        return
    for i in range(len(pts) - 1):
        _draw_capsule(draw, pts[i], pts[i + 1], radius, color)


def _draw_chevron_head(
    draw: ImageDraw.ImageDraw,
    tip: Tuple[float, float],
    angle_rad: float,
    wing_len: float,
    radius: float,
    color: Tuple[int, int, int, int],
    rounded: bool = True,
) -> None:
    """Draws a bold 45-degree chevron arrowhead pointing along angle_rad."""
    a1 = angle_rad + math.pi * 0.75
    a2 = angle_rad - math.pi * 0.75
    w1 = (tip[0] + wing_len * math.cos(a1), tip[1] + wing_len * math.sin(a1))
    w2 = (tip[0] + wing_len * math.cos(a2), tip[1] + wing_len * math.sin(a2))
    if rounded:
        _draw_capsule(draw, tip, w1, radius, color)
        _draw_capsule(draw, tip, w2, radius, color)
    else:
        ux, uy = math.cos(angle_rad), math.sin(angle_rad)
        nx, ny = -uy, ux
        sharp_tip = (tip[0] + ux * (radius * 1.10), tip[1] + uy * (radius * 1.10))
        neck_half = radius * 1.02
        head_base_x = sharp_tip[0] - ux * (wing_len * 0.98)
        head_base_y = sharp_tip[1] - uy * (wing_len * 0.98)
        hw = wing_len * 0.90
        poly = [
            sharp_tip,
            (head_base_x + nx * hw, head_base_y + ny * hw),
            (head_base_x + nx * neck_half, head_base_y + ny * neck_half),
            (head_base_x - nx * neck_half, head_base_y - ny * neck_half),
            (head_base_x - nx * hw, head_base_y - ny * hw),
        ]
        draw.polygon(poly, fill=color)


def _draw_classic_straight_arrow(
    img: Image.Image,
    p_tail: Tuple[float, float],
    p_tip: Tuple[float, float],
    shaft_half: float,
    head_half: float,
    head_len: float,
    style: VisualStyle,
) -> None:
    dx = p_tip[0] - p_tail[0]
    dy = p_tip[1] - p_tail[1]
    length = math.hypot(dx, dy)
    if length < 1:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux

    neck = (p_tip[0] - ux * head_len, p_tip[1] - uy * head_len)
    poly = [
        (p_tail[0] + nx * shaft_half, p_tail[1] + ny * shaft_half),
        (neck[0] + nx * shaft_half, neck[1] + ny * shaft_half),
        (neck[0] + nx * head_half, neck[1] + ny * head_half),
        p_tip,
        (neck[0] - nx * head_half, neck[1] - ny * head_half),
        (neck[0] - nx * shaft_half, neck[1] - ny * shaft_half),
        (p_tail[0] - nx * shaft_half, p_tail[1] - ny * shaft_half),
    ]

    if style == "classic":
        draw = ImageDraw.Draw(img)
        off = max(2, int(round(shaft_half * 0.08)))
        shadow_poly = [(x + off, y + off) for x, y in poly]
        draw.polygon(shadow_poly, fill=(210, 210, 210, 255))
        draw.polygon(poly, fill=(10, 10, 10, 255))
    elif style == "gradient":
        w, h = img.size
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)

        grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grad)
        steps = 64
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 1) / steps
            val = int(round(248 - t0 * 145))
            c = (val, val, val, 255)
            cx0 = p_tail[0] + dx * t0
            cy0 = p_tail[1] + dy * t0
            cx1 = p_tail[0] + dx * t1
            cy1 = p_tail[1] + dy * t1
            band_w = max(w, h) * 2
            p_a = (cx0 - nx * band_w, cy0 - ny * band_w)
            p_b = (cx0 + nx * band_w, cy0 + ny * band_w)
            p_c = (cx1 + nx * band_w, cy1 + ny * band_w)
            p_d = (cx1 - nx * band_w, cy1 - ny * band_w)
            gdraw.polygon([p_a, p_b, p_c, p_d], fill=c)

        img.paste(grad, (0, 0), mask)
        draw = ImageDraw.Draw(img)
        ow = max(2, int(round(shaft_half * 0.14)))
        draw.polygon(poly, outline=(15, 15, 15, 255), width=ow)


def _draw_arc_points(
    cx: float,
    cy: float,
    radius: float,
    start_deg: float,
    end_deg: float,
    steps: int = 36,
) -> list[Tuple[float, float]]:
    pts = []
    for i in range(steps + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * (i / steps))
        pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
    return pts


def render_arrow_image(
    arrow_type: ArrowType,
    box_w: int,
    box_h: int,
    style: VisualStyle = "modern",
    color: Tuple[int, int, int] = (0, 0, 0),
    supersample: int = 2,
    expand: bool = True,
) -> Image.Image:
    """Renders the specified arrow fitted into (box_w, box_h) as a crisp RGBA image."""
    if arrow_type == "none" or box_w <= 4 or box_h <= 4:
        return Image.new("RGBA", (max(1, box_w), max(1, box_h)), (0, 0, 0, 0))

    nat_aspect = get_arrow_natural_aspect(arrow_type)
    max_aspect = ARROW_MAX_ASPECTS.get(arrow_type, nat_aspect) if expand else nat_aspect
    box_aspect = box_w / box_h

    if box_aspect >= nat_aspect:
        target_aspect = min(box_aspect, max_aspect)
        fit_h = box_h
        fit_w = min(box_w, int(round(fit_h * target_aspect)))
    else:
        fit_w = box_w
        fit_h = min(box_h, int(round(fit_w / nat_aspect)))

    fit_w = max(16, fit_w)
    fit_h = max(16, fit_h)

    W = fit_w * supersample
    H = fit_h * supersample
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    rgba = (color[0], color[1], color[2], 255)
    if style == "gradient":
        rgba = (45, 45, 45, 255)

    m = min(W, H)
    pad = m * 0.055

    straight_angles = {
        "right": 0.0,
        "down_right": math.pi * 0.25,
        "down": math.pi * 0.5,
        "down_left": math.pi * 0.75,
        "left": math.pi,
        "up_left": -math.pi * 0.75,
        "up": -math.pi * 0.5,
        "up_right": -math.pi * 0.25,
    }

    if arrow_type in straight_angles:
        ang = straight_angles[arrow_type]
        if arrow_type in ("left", "right"):
            rad = H * 0.125
            wing = H * 0.37
            safe_pad = max(pad, rad * 1.45)
            p1 = (safe_pad, H / 2)
            p2 = (W - safe_pad, H / 2)
            if arrow_type == "left":
                p1, p2 = p2, p1
            head_len = min(W * 0.34, wing * 1.05)
            head_half = wing * 0.96
            shaft_half = rad * 1.25
        elif arrow_type in ("up", "down"):
            rad = W * 0.145
            wing = W * 0.42
            safe_pad = max(pad, rad * 1.45)
            p1 = (W / 2, H - safe_pad)
            p2 = (W / 2, safe_pad)
            if arrow_type == "down":
                p1, p2 = p2, p1
            head_len = min(H * 0.32, wing * 0.88)
            head_half = wing * 0.96
            shaft_half = rad * 1.25
        else:
            rad = m * 0.105
            wing = m * 0.33
            cx, cy = W / 2, H / 2
            half_span = (m / 2) - max(pad, rad * 1.35)
            dx = half_span * math.cos(ang)
            dy = half_span * math.sin(ang)
            p1 = (cx - dx, cy - dy)
            p2 = (cx + dx, cy + dy)
            head_len = wing * 0.95
            head_half = wing * 0.80
            shaft_half = rad * 1.20

        if style in ("classic", "gradient"):
            _draw_classic_straight_arrow(
                img,
                p1,
                p2,
                shaft_half=shaft_half,
                head_half=head_half,
                head_len=head_len,
                style=style,
            )
        else:
            _draw_capsule(draw, p1, p2, rad, rgba)
            _draw_chevron_head(draw, p2, ang, wing, rad, rgba, rounded=True)

    elif arrow_type in ("turn_up_left", "turn_up_right", "turn_down_left", "turn_down_right"):
        rad = m * 0.100
        wing = m * 0.29
        R = m * 0.28
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55

        if arrow_type == "turn_up_right":
            x_stem = W * 0.19
            y_bot = H * 0.90
            y_top = H * 0.33
            x_tip = W * 0.89
            cy = y_top + R
            cx = x_stem + R
            pts = [(x_stem, y_bot), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 270)
            pts.append((x_tip - tip_inset, y_top))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_top), 0.0, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_up_left":
            x_stem = W * 0.81
            y_bot = H * 0.90
            y_top = H * 0.33
            x_tip = W * 0.11
            cy = y_top + R
            cx = x_stem - R
            pts = [(x_stem, y_bot), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, -90)
            pts.append((x_tip + tip_inset, y_top))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_top), math.pi, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_down_right":
            x_stem = W * 0.19
            y_top = H * 0.10
            y_bot = H * 0.67
            x_tip = W * 0.89
            cy = y_bot - R
            cx = x_stem + R
            pts = [(x_stem, y_top), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 90)
            pts.append((x_tip - tip_inset, y_bot))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_bot), 0.0, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_down_left":
            x_stem = W * 0.81
            y_top = H * 0.10
            y_bot = H * 0.67
            x_tip = W * 0.11
            cy = y_bot - R
            cx = x_stem - R
            pts = [(x_stem, y_top), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, 90)
            pts.append((x_tip + tip_inset, y_bot))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_bot), math.pi, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("uturn_left", "uturn_right"):
        rad = m * 0.095
        wing = m * 0.25
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.24
        cx = W * 0.50
        cy = H * 0.37
        if arrow_type == "uturn_right":
            x1 = cx - R
            x2 = cx + R
            pts = [(x1, H * 0.89), (x1, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 360)
            pts.append((x2, H * 0.77 - tip_inset))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x2, H * 0.77), math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        else:
            x1 = cx + R
            x2 = cx - R
            pts = [(x1, H * 0.89), (x1, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, -180)
            pts.append((x2, H * 0.77 - tip_inset))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x2, H * 0.77), math.pi * 0.5, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("stairs_up_left", "stairs_up_right", "stairs_down_left", "stairs_down_right"):
        step_rad = m * 0.050
        arr_rad = m * 0.082
        wing = m * 0.24
        rounded = style == "modern"
        d_inset = 0.0 if rounded else wing * 0.39

        if arrow_type == "stairs_up_left":
            stair_pts = [
                (W * 0.10, H * 0.10),
                (W * 0.35, H * 0.10),
                (W * 0.35, H * 0.36),
                (W * 0.61, H * 0.36),
                (W * 0.61, H * 0.63),
                (W * 0.87, H * 0.63),
                (W * 0.87, H * 0.90),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.49, H * 0.86)
            a_tip = (W * 0.13, H * 0.50)
            _draw_capsule(draw, a_tail, (a_tip[0] + d_inset, a_tip[1] + d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, -math.pi * 0.75, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_up_right":
            stair_pts = [
                (W * 0.90, H * 0.10),
                (W * 0.65, H * 0.10),
                (W * 0.65, H * 0.36),
                (W * 0.39, H * 0.36),
                (W * 0.39, H * 0.63),
                (W * 0.13, H * 0.63),
                (W * 0.13, H * 0.90),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.51, H * 0.86)
            a_tip = (W * 0.87, H * 0.50)
            _draw_capsule(draw, a_tail, (a_tip[0] - d_inset, a_tip[1] + d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, -math.pi * 0.25, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_down_right":
            stair_pts = [
                (W * 0.09, H * 0.22),
                (W * 0.31, H * 0.22),
                (W * 0.31, H * 0.45),
                (W * 0.54, H * 0.45),
                (W * 0.54, H * 0.68),
                (W * 0.77, H * 0.68),
                (W * 0.77, H * 0.91),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.58, H * 0.10)
            a_tip = (W * 0.90, H * 0.42)
            _draw_capsule(draw, a_tail, (a_tip[0] - d_inset, a_tip[1] - d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, math.pi * 0.25, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_down_left":
            stair_pts = [
                (W * 0.91, H * 0.22),
                (W * 0.69, H * 0.22),
                (W * 0.69, H * 0.45),
                (W * 0.46, H * 0.45),
                (W * 0.46, H * 0.68),
                (W * 0.23, H * 0.68),
                (W * 0.23, H * 0.91),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.42, H * 0.10)
            a_tip = (W * 0.10, H * 0.42)
            _draw_capsule(draw, a_tail, (a_tip[0] + d_inset, a_tip[1] - d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, math.pi * 0.75, wing, arr_rad, rgba, rounded=rounded)

    elif arrow_type == "left_right":
        rad = H * 0.120
        wing = H * 0.35
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        safe_pad = max(pad, rad * 1.55)
        p_l = (safe_pad, H / 2)
        p_r = (W - safe_pad, H / 2)
        _draw_capsule(draw, (p_l[0] + tip_inset, p_l[1]), (p_r[0] - tip_inset, p_r[1]), rad, rgba)
        _draw_chevron_head(draw, p_l, math.pi, wing, rad, rgba, rounded=rounded)
        _draw_chevron_head(draw, p_r, 0.0, wing, rad, rgba, rounded=rounded)

    elif arrow_type == "up_down":
        rad = W * 0.135
        wing = W * 0.38
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.45
        safe_pad = max(pad, rad * 1.45)
        p_t = (W / 2, safe_pad)
        p_b = (W / 2, H - safe_pad)
        _draw_capsule(draw, (p_t[0], p_t[1] + tip_inset), (p_b[0], p_b[1] - tip_inset), rad, rgba)
        _draw_chevron_head(draw, p_t, -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        _draw_chevron_head(draw, p_b, math.pi * 0.5, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("fork_left_up", "fork_right_up"):
        rounded = style == "modern"
        rad = m * (0.062 if rounded else 0.075)
        wing = m * (0.20 if rounded else 0.22)
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.26
        y_bot = H * 0.92
        y_top = H * 0.09
        y_branch = H * 0.62
        if arrow_type == "fork_left_up":
            x_stem = W * 0.76
            _draw_capsule(draw, (x_stem, y_bot), (x_stem, y_top + tip_inset), rad, rgba)
            _draw_chevron_head(draw, (x_stem, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
            pts = [(x_stem, H * 0.88)]
            pts += _draw_arc_points(x_stem - R, y_branch + R, R, 0, -90)
            pts.append((W * 0.08 + tip_inset, y_branch))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (W * 0.08, y_branch), math.pi, wing, rad, rgba, rounded=rounded)
        else:
            x_stem = W * 0.24
            _draw_capsule(draw, (x_stem, y_bot), (x_stem, y_top + tip_inset), rad, rgba)
            _draw_chevron_head(draw, (x_stem, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
            pts = [(x_stem, H * 0.88)]
            pts += _draw_arc_points(x_stem + R, y_branch + R, R, 180, 270)
            pts.append((W * 0.92 - tip_inset, y_branch))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (W * 0.92, y_branch), 0.0, wing, rad, rgba, rounded=rounded)

    elif arrow_type == "fork_left_right_up":
        rounded = style == "modern"
        rad = m * (0.058 if rounded else 0.072)
        wing = m * (0.19 if rounded else 0.21)
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.24
        cx = W * 0.50
        y_bot = H * 0.92
        y_top = H * 0.09
        y_branch = H * 0.64
        _draw_capsule(draw, (cx, y_bot), (cx, y_top + tip_inset), rad, rgba)
        _draw_chevron_head(draw, (cx, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        pts_l = [(cx, H * 0.88)]
        pts_l += _draw_arc_points(cx - R, y_branch + R, R, 0, -90)
        pts_l.append((W * 0.07 + tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_l, rad, rgba)
        _draw_chevron_head(draw, (W * 0.07, y_branch), math.pi, wing, rad, rgba, rounded=rounded)
        pts_r = [(cx, H * 0.88)]
        pts_r += _draw_arc_points(cx + R, y_branch + R, R, 180, 270)
        pts_r.append((W * 0.93 - tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_r, rad, rgba)
        _draw_chevron_head(draw, (W * 0.93, y_branch), 0.0, wing, rad, rgba, rounded=rounded)

    downsampled = img.resize((fit_w, fit_h), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    ox = (box_w - fit_w) // 2
    oy = (box_h - fit_h) // 2
    out.paste(downsampled, (ox, oy), downsampled)
    return out


def render_directional_fork_arrow(
    arrow_type: ArrowType,
    box_w: int,
    box_h: int,
    style: VisualStyle = "modern",
    stem_x_ratio: float = 0.50,
    branch_y_ratio: float = 0.56,
    color: Tuple[int, int, int] = (0, 0, 0),
    supersample: int = 2,
) -> tuple[Image.Image, dict[str, Tuple[int, int]]]:
    """Renders a fork arrow filling (box_w, box_h) with exact stem & branch coordinates for directional text."""
    W = max(16, box_w) * supersample
    H = max(16, box_h) * supersample
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    rgba = (color[0], color[1], color[2], 255)
    if style == "gradient":
        rgba = (45, 45, 45, 255)

    m = min(W, H)
    rounded = style == "modern"
    rad = max(5.0, m * (0.056 if rounded else 0.068))
    wing = max(16.0, m * (0.19 if rounded else 0.21))
    tip_inset = 0.0 if rounded else wing * 0.55

    x_stem = W * stem_x_ratio
    y_bot = H - max(rad * 1.4, H * 0.05)
    y_top = max(rad * 1.6, H * 0.05)
    y_branch = H * branch_y_ratio
    R = min(m * 0.25, max(rad * 2.2, (y_bot - y_branch) * 0.72))

    # Up stem
    _draw_capsule(draw, (x_stem, y_bot), (x_stem, y_top + tip_inset), rad, rgba)
    _draw_chevron_head(draw, (x_stem, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)

    anchors: dict[str, Tuple[int, int]] = {
        "up": (int(round(x_stem / supersample)), int(round(y_top / supersample))),
    }

    if arrow_type in ("fork_left_up", "fork_left_right_up"):
        x_left = max(rad * 1.6, W * 0.04)
        R_l = min(R, max(rad * 2.0, (x_stem - x_left) * 0.42))
        pts_l = [(x_stem, min(y_bot - rad * 0.5, y_branch + R_l))]
        pts_l += _draw_arc_points(x_stem - R_l, y_branch + R_l, R_l, 0, -90)
        pts_l.append((x_left + tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_l, rad, rgba)
        _draw_chevron_head(draw, (x_left, y_branch), math.pi, wing, rad, rgba, rounded=rounded)
        anchors["left"] = (int(round(x_left / supersample)), int(round(y_branch / supersample)))

    if arrow_type in ("fork_right_up", "fork_left_right_up"):
        x_right = W - max(rad * 1.6, W * 0.04)
        R_r = min(R, max(rad * 2.0, (x_right - x_stem) * 0.42))
        pts_r = [(x_stem, min(y_bot - rad * 0.5, y_branch + R_r))]
        pts_r += _draw_arc_points(x_stem + R_r, y_branch + R_r, R_r, 180, 270)
        pts_r.append((x_right - tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_r, rad, rgba)
        _draw_chevron_head(draw, (x_right, y_branch), 0.0, wing, rad, rgba, rounded=rounded)
        anchors["right"] = (int(round(x_right / supersample)), int(round(y_branch / supersample)))

    downsampled = img.resize((max(16, box_w), max(16, box_h)), Image.Resampling.LANCZOS)
    return downsampled, anchors


def render_arrow_block(
    arrow_type: ArrowType,
    box_w: int,
    box_h: int,
    style: VisualStyle = "modern",
    duplicate: bool = False,
    stack_vertical: bool = False,
    color: Tuple[int, int, int] = (0, 0, 0),
    expand: bool = True,
) -> Image.Image:
    """Renders either a single arrow or two identical arrows side-by-side (or stacked) in (box_w, box_h)."""
    if not duplicate or arrow_type == "none":
        return render_arrow_image(arrow_type, box_w, box_h, style=style, color=color, expand=expand)

    out = Image.new("RGBA", (max(1, box_w), max(1, box_h)), (0, 0, 0, 0))
    if stack_vertical:
        gap = max(8, int(box_h * 0.08))
        sub_h = max(16, (box_h - gap) // 2)
        sub = render_arrow_image(arrow_type, box_w, sub_h, style=style, color=color, expand=expand)
        out.paste(sub, (0, 0), sub)
        out.paste(sub, (0, sub_h + gap), sub)
    else:
        gap = max(10, int(box_w * 0.08))
        sub_w = max(16, (box_w - gap) // 2)
        sub = render_arrow_image(arrow_type, sub_w, box_h, style=style, color=color, expand=expand)
        out.paste(sub, (0, 0), sub)
        out.paste(sub, (sub_w + gap, 0), sub)
    return out
