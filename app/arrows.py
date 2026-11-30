from __future__ import annotations

import math
from typing import Tuple
from PIL import Image, ImageDraw

from app.models import ArrowType, VisualStyle


# Natural aspect ratios (width / height) for each arrow type
ARROW_ASPECTS: dict[str, float] = {
    "none": 1.0,
    "left": 1.65,
    "right": 1.65,
    "up": 0.68,
    "down": 0.68,
    "up_left": 1.05,
    "up_right": 1.05,
    "down_left": 1.05,
    "down_right": 1.05,
    "turn_up_left": 1.05,
    "turn_up_right": 1.05,
    "turn_down_left": 1.05,
    "turn_down_right": 1.05,
    "uturn_left": 1.05,
    "uturn_right": 1.05,
    "stairs_up_right": 1.15,
    "stairs_up_left": 1.15,
    "stairs_down_right": 1.15,
    "stairs_down_left": 1.15,
    "left_right": 1.80,
    "up_down": 0.72,
    "fork_left_up": 1.45,
    "fork_right_up": 1.45,
    "fork_left_right_up": 2.05,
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
        # Sharp polygon arrowhead: extend slightly past tip so it covers any stem cap cleanly
        ux, uy = math.cos(angle_rad), math.sin(angle_rad)
        nx, ny = -uy, ux
        sharp_tip = (tip[0] + ux * (radius * 1.15), tip[1] + uy * (radius * 1.15))
        neck_half = radius * 1.0
        head_base_x = sharp_tip[0] - ux * (wing_len * 0.95)
        head_base_y = sharp_tip[1] - uy * (wing_len * 0.95)
        hw = wing_len * 0.85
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
        # Subtle shadow + crisp black polygon with thin light border (like Word classic)
        draw = ImageDraw.Draw(img)
        off = max(2, int(round(shaft_half * 0.08)))
        shadow_poly = [(x + off, y + off) for x, y in poly]
        draw.polygon(shadow_poly, fill=(210, 210, 210, 255))
        draw.polygon(poly, fill=(10, 10, 10, 255))
    elif style == "gradient":
        # Mask + axial gradient from white tail to dark gray tip + double outline
        w, h = img.size
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).polygon(poly, fill=255)

        grad = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gdraw = ImageDraw.Draw(grad)
        steps = 64
        for i in range(steps):
            t0 = i / steps
            t1 = (i + 1) / steps
            val = int(round(248 - t0 * 145))  # white -> medium-dark gray
            c = (val, val, val, 255)
            cx0 = p_tail[0] + dx * t0
            cy0 = p_tail[1] + dy * t0
            cx1 = p_tail[0] + dx * t1
            cy1 = p_tail[1] + dy * t1
            # Draw thick perpendicular band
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
) -> Image.Image:
    """Renders the specified arrow fitted into (box_w, box_h) as a crisp RGBA image."""
    if arrow_type == "none" or box_w <= 4 or box_h <= 4:
        return Image.new("RGBA", (max(1, box_w), max(1, box_h)), (0, 0, 0, 0))

    target_aspect = get_arrow_natural_aspect(arrow_type)
    box_aspect = box_w / box_h

    if box_aspect >= target_aspect:
        fit_h = box_h
        fit_w = int(round(fit_h * target_aspect))
    else:
        fit_w = box_w
        fit_h = int(round(fit_w / target_aspect))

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
    pad = m * 0.15

    # Straight 8-direction arrows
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
            rad = H * 0.105
            wing = H * 0.34
            safe_pad = max(pad, rad * 1.75)
            p1 = (safe_pad, H / 2)
            p2 = (W - safe_pad, H / 2)
            if arrow_type == "left":
                p1, p2 = p2, p1
        elif arrow_type in ("up", "down"):
            rad = W * 0.105
            wing = W * 0.34
            safe_pad = max(pad, rad * 1.75)
            p1 = (W / 2, H - safe_pad)
            p2 = (W / 2, safe_pad)
            if arrow_type == "down":
                p1, p2 = p2, p1
        else:
            # Diagonal inside square-ish box
            rad = m * 0.090
            wing = m * 0.30
            cx, cy = W / 2, H / 2
            half_span = (m / 2) - max(pad, rad * 1.65)
            dx = half_span * math.cos(ang)
            dy = half_span * math.sin(ang)
            p1 = (cx - dx, cy - dy)
            p2 = (cx + dx, cy + dy)

        if style in ("classic", "gradient"):
            _draw_classic_straight_arrow(
                img,
                p1,
                p2,
                shaft_half=rad * 1.15,
                head_half=wing * 0.72,
                head_len=wing * 0.88,
                style=style,
            )
        else:
            _draw_capsule(draw, p1, p2, rad, rgba)
            _draw_chevron_head(draw, p2, ang, wing, rad, rgba, rounded=True)

    elif arrow_type in ("turn_up_left", "turn_up_right", "turn_down_left", "turn_down_right"):
        rad = m * 0.090
        wing = m * 0.26
        R = m * 0.26
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55

        if arrow_type == "turn_up_right":
            x_stem = W * 0.23
            y_bot = H * 0.86
            y_top = H * 0.34
            x_tip = W * 0.82
            cy = y_top + R
            cx = x_stem + R
            pts = [(x_stem, y_bot), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 270)
            pts.append((x_tip - tip_inset, y_top))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_top), 0.0, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_up_left":
            x_stem = W * 0.77
            y_bot = H * 0.86
            y_top = H * 0.34
            x_tip = W * 0.18
            cy = y_top + R
            cx = x_stem - R
            pts = [(x_stem, y_bot), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, -90)
            pts.append((x_tip + tip_inset, y_top))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_top), math.pi, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_down_right":
            x_stem = W * 0.23
            y_top = H * 0.14
            y_bot = H * 0.66
            x_tip = W * 0.82
            cy = y_bot - R
            cx = x_stem + R
            pts = [(x_stem, y_top), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 90)
            pts.append((x_tip - tip_inset, y_bot))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_bot), 0.0, wing, rad, rgba, rounded=rounded)

        elif arrow_type == "turn_down_left":
            x_stem = W * 0.77
            y_top = H * 0.14
            y_bot = H * 0.66
            x_tip = W * 0.18
            cy = y_bot - R
            cx = x_stem - R
            pts = [(x_stem, y_top), (x_stem, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, 90)
            pts.append((x_tip + tip_inset, y_bot))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x_tip, y_bot), math.pi, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("uturn_left", "uturn_right"):
        rad = m * 0.084
        wing = m * 0.22
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.21
        cx = W * 0.50
        cy = H * 0.39
        if arrow_type == "uturn_right":
            x1 = cx - R
            x2 = cx + R
            pts = [(x1, H * 0.84), (x1, cy)]
            pts += _draw_arc_points(cx, cy, R, 180, 360)
            pts.append((x2, H * 0.73 - tip_inset))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x2, H * 0.73), math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        else:
            x1 = cx + R
            x2 = cx - R
            pts = [(x1, H * 0.84), (x1, cy)]
            pts += _draw_arc_points(cx, cy, R, 0, -180)
            pts.append((x2, H * 0.73 - tip_inset))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (x2, H * 0.73), math.pi * 0.5, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("stairs_up_left", "stairs_up_right", "stairs_down_left", "stairs_down_right"):
        # Bold 3-step staircase + diagonal direction arrow (inspired by А4 бой / РЕГИСТРАЦИЯ А3)
        step_rad = m * 0.042
        arr_rad = m * 0.072
        wing = m * 0.21
        rounded = style == "modern"
        d_inset = 0.0 if rounded else wing * 0.39

        if arrow_type == "stairs_up_left":
            # Steps ascending to top-left; arrow below-left pointing up-left (↖)
            stair_pts = [
                (W * 0.14, H * 0.14),
                (W * 0.37, H * 0.14),
                (W * 0.37, H * 0.38),
                (W * 0.60, H * 0.38),
                (W * 0.60, H * 0.62),
                (W * 0.83, H * 0.62),
                (W * 0.83, H * 0.86),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.49, H * 0.82)
            a_tip = (W * 0.17, H * 0.50)
            _draw_capsule(draw, a_tail, (a_tip[0] + d_inset, a_tip[1] + d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, -math.pi * 0.75, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_up_right":
            # Mirrored: steps ascending to top-right; arrow below-right pointing up-right (↗)
            stair_pts = [
                (W * 0.86, H * 0.14),
                (W * 0.63, H * 0.14),
                (W * 0.63, H * 0.38),
                (W * 0.40, H * 0.38),
                (W * 0.40, H * 0.62),
                (W * 0.17, H * 0.62),
                (W * 0.17, H * 0.86),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.51, H * 0.82)
            a_tip = (W * 0.83, H * 0.50)
            _draw_capsule(draw, a_tail, (a_tip[0] - d_inset, a_tip[1] + d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, -math.pi * 0.25, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_down_right":
            # Steps descending left->right; arrow above-right pointing down-right (↘)
            stair_pts = [
                (W * 0.11, H * 0.24),
                (W * 0.32, H * 0.24),
                (W * 0.32, H * 0.46),
                (W * 0.53, H * 0.46),
                (W * 0.53, H * 0.68),
                (W * 0.74, H * 0.68),
                (W * 0.74, H * 0.89),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.58, H * 0.13)
            a_tip = (W * 0.88, H * 0.43)
            _draw_capsule(draw, a_tail, (a_tip[0] - d_inset, a_tip[1] - d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, math.pi * 0.25, wing, arr_rad, rgba, rounded=rounded)

        elif arrow_type == "stairs_down_left":
            # Steps descending right->left; arrow above-left pointing down-left (↙)
            stair_pts = [
                (W * 0.89, H * 0.24),
                (W * 0.68, H * 0.24),
                (W * 0.68, H * 0.46),
                (W * 0.47, H * 0.46),
                (W * 0.47, H * 0.68),
                (W * 0.26, H * 0.68),
                (W * 0.26, H * 0.89),
            ]
            _draw_polyline_rounded(draw, stair_pts, step_rad, rgba)
            a_tail = (W * 0.42, H * 0.13)
            a_tip = (W * 0.12, H * 0.43)
            _draw_capsule(draw, a_tail, (a_tip[0] + d_inset, a_tip[1] - d_inset), arr_rad, rgba)
            _draw_chevron_head(draw, a_tip, math.pi * 0.75, wing, arr_rad, rgba, rounded=rounded)

    elif arrow_type == "left_right":
        rad = H * 0.105
        wing = H * 0.33
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        safe_pad = max(pad, rad * 2.25)
        p_l = (safe_pad, H / 2)
        p_r = (W - safe_pad, H / 2)
        _draw_capsule(draw, (p_l[0] + tip_inset, p_l[1]), (p_r[0] - tip_inset, p_r[1]), rad, rgba)
        _draw_chevron_head(draw, p_l, math.pi, wing, rad, rgba, rounded=rounded)
        _draw_chevron_head(draw, p_r, 0.0, wing, rad, rgba, rounded=rounded)

    elif arrow_type == "up_down":
        rad = W * 0.105
        wing = W * 0.33
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        safe_pad = max(pad, rad * 2.25)
        p_t = (W / 2, safe_pad)
        p_b = (W / 2, H - safe_pad)
        _draw_capsule(draw, (p_t[0], p_t[1] + tip_inset), (p_b[0], p_b[1] - tip_inset), rad, rgba)
        _draw_chevron_head(draw, p_t, -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        _draw_chevron_head(draw, p_b, math.pi * 0.5, wing, rad, rgba, rounded=rounded)

    elif arrow_type in ("fork_left_up", "fork_right_up"):
        rad = m * 0.075
        wing = m * 0.21
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.26
        y_bot = H * 0.89
        y_top = H * 0.13
        y_branch = H * 0.62
        if arrow_type == "fork_left_up":
            x_stem = W * 0.72
            _draw_capsule(draw, (x_stem, y_bot), (x_stem, y_top + tip_inset), rad, rgba)
            _draw_chevron_head(draw, (x_stem, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
            pts = [(x_stem, H * 0.84)]
            pts += _draw_arc_points(x_stem - R, y_branch + R, R, 0, -90)
            pts.append((W * 0.10 + tip_inset, y_branch))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (W * 0.10, y_branch), math.pi, wing, rad, rgba, rounded=rounded)
        else:
            x_stem = W * 0.28
            _draw_capsule(draw, (x_stem, y_bot), (x_stem, y_top + tip_inset), rad, rgba)
            _draw_chevron_head(draw, (x_stem, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
            pts = [(x_stem, H * 0.84)]
            pts += _draw_arc_points(x_stem + R, y_branch + R, R, 180, 270)
            pts.append((W * 0.90 - tip_inset, y_branch))
            _draw_polyline_rounded(draw, pts, rad, rgba)
            _draw_chevron_head(draw, (W * 0.90, y_branch), 0.0, wing, rad, rgba, rounded=rounded)

    elif arrow_type == "fork_left_right_up":
        rad = m * 0.072
        wing = m * 0.20
        rounded = style == "modern"
        tip_inset = 0.0 if rounded else wing * 0.55
        R = m * 0.25
        cx = W * 0.50
        y_bot = H * 0.89
        y_top = H * 0.13
        y_branch = H * 0.64
        # Center up
        _draw_capsule(draw, (cx, y_bot), (cx, y_top + tip_inset), rad, rgba)
        _draw_chevron_head(draw, (cx, y_top), -math.pi * 0.5, wing, rad, rgba, rounded=rounded)
        # Left branch
        pts_l = [(cx, H * 0.84)]
        pts_l += _draw_arc_points(cx - R, y_branch + R, R, 0, -90)
        pts_l.append((W * 0.10 + tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_l, rad, rgba)
        _draw_chevron_head(draw, (W * 0.10, y_branch), math.pi, wing, rad, rgba, rounded=rounded)
        # Right branch
        pts_r = [(cx, H * 0.84)]
        pts_r += _draw_arc_points(cx + R, y_branch + R, R, 180, 270)
        pts_r.append((W * 0.90 - tip_inset, y_branch))
        _draw_polyline_rounded(draw, pts_r, rad, rgba)
        _draw_chevron_head(draw, (W * 0.90, y_branch), 0.0, wing, rad, rgba, rounded=rounded)

    # Downsample cleanly to (fit_w, fit_h), then center in (box_w, box_h)
    downsampled = img.resize((fit_w, fit_h), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
    ox = (box_w - fit_w) // 2
    oy = (box_h - fit_h) // 2
    out.paste(downsampled, (ox, oy), downsampled)
    return out


def render_arrow_block(
    arrow_type: ArrowType,
    box_w: int,
    box_h: int,
    style: VisualStyle = "modern",
    duplicate: bool = False,
    stack_vertical: bool = False,
    color: Tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    """Renders either a single arrow or two identical arrows side-by-side (or stacked) in (box_w, box_h)."""
    if not duplicate or arrow_type == "none":
        return render_arrow_image(arrow_type, box_w, box_h, style=style, color=color)

    out = Image.new("RGBA", (max(1, box_w), max(1, box_h)), (0, 0, 0, 0))
    if stack_vertical:
        gap = max(8, int(box_h * 0.08))
        sub_h = max(16, (box_h - gap) // 2)
        sub = render_arrow_image(arrow_type, box_w, sub_h, style=style, color=color)
        out.paste(sub, (0, 0), sub)
        out.paste(sub, (0, sub_h + gap), sub)
    else:
        gap = max(10, int(box_w * 0.08))
        sub_w = max(16, (box_w - gap) // 2)
        sub = render_arrow_image(arrow_type, sub_w, box_h, style=style, color=color)
        out.paste(sub, (0, 0), sub)
        out.paste(sub, (sub_w + gap, 0), sub)
    return out
