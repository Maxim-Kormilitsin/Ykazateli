from __future__ import annotations

import base64
import io
import ipaddress
import json
import os
import socket
import sys
import threading
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from PIL import Image, ImageDraw

from app.arrows import render_arrow_image
from app.docx_builder import build_docx_bytes
from app.models import ARROW_CATALOG, ArrowType, ExportRequest, PageFormat, SheetConfig, VisualStyle
from app.pdf_builder import build_pdf_bytes
from app.renderer import render_sheet_png_bytes


if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS)
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Конструктор указателей МЭИ", version="1.0.0")
app.state.bound_port = 49029
app.state.lan_enabled = False
app.state.auto_shutdown_enabled = False
app.state.server_ref = None
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

_clients_lock = threading.Lock()
_active_clients: dict[str, float] = {}
_had_client = False
_shutdown_timer: threading.Timer | None = None
_shutdown_started = False
_inflight_requests = 0
_last_http_activity = time.monotonic()
CLIENT_STALE_SECONDS = 90.0


def _perform_shutdown_now() -> None:
    global _shutdown_started
    with _clients_lock:
        if _shutdown_started:
            return
        _shutdown_started = True
    srv = getattr(app.state, "server_ref", None)
    if srv is not None:
        srv.should_exit = True
    # Force exit after a brief moment in case HTTP keep-alive sockets linger
    t = threading.Timer(1.2, lambda: os._exit(0))
    t.daemon = True
    t.start()


def _schedule_grace_shutdown(delay: float = 2.6) -> None:
    global _shutdown_timer
    if not getattr(app.state, "auto_shutdown_enabled", False):
        return
    with _clients_lock:
        if _shutdown_started:
            return
        if _shutdown_timer is not None:
            _shutdown_timer.cancel()
        _shutdown_timer = threading.Timer(delay, _check_and_shutdown)
        _shutdown_timer.daemon = True
        _shutdown_timer.start()


def _check_and_shutdown() -> None:
    now = time.monotonic()
    with _clients_lock:
        if _inflight_requests > 0 or (now - _last_http_activity < 2.2):
            reschedule = True
            should_stop = False
        else:
            reschedule = False
            stale = [k for k, ts in _active_clients.items() if now - ts > CLIENT_STALE_SECONDS]
            for k in stale:
                _active_clients.pop(k, None)
            should_stop = _had_client and len(_active_clients) == 0
    if reschedule:
        _schedule_grace_shutdown(2.0)
    elif should_stop:
        _perform_shutdown_now()


def start_client_watchdog() -> None:
    def _loop() -> None:
        while True:
            time.sleep(3.0)
            if not getattr(app.state, "auto_shutdown_enabled", False):
                continue
            now = time.monotonic()
            should_stop = False
            with _clients_lock:
                if _shutdown_started:
                    return
                if _inflight_requests > 0 or (now - _last_http_activity < 4.0):
                    continue
                stale = [k for k, ts in _active_clients.items() if now - ts > CLIENT_STALE_SECONDS]
                for k in stale:
                    _active_clients.pop(k, None)
                if _had_client and len(_active_clients) == 0:
                    should_stop = True
            if should_stop:
                _perform_shutdown_now()
                return

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def get_lan_ips() -> list[str]:
    """Returns local IPv4 addresses suitable for LAN access, prioritizing the primary private interface."""
    candidates: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            primary_ip = s.getsockname()[0]
            if primary_ip and not primary_ip.startswith("127."):
                candidates.append(primary_ip)
    except OSError:
        pass

    try:
        _, _, ips = socket.gethostbyname_ex(socket.gethostname())
        for ip in ips:
            if ip not in candidates:
                candidates.append(ip)
    except OSError:
        pass

    filtered: list[str] = []
    for ip in candidates:
        try:
            addr = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if addr.version != 4 or addr.is_loopback or addr.is_link_local or addr.is_unspecified:
            continue
        filtered.append(ip)

    # Sort so standard RFC1918 private LAN addresses (192.168.*, 10.*, 172.16-31.*) come first
    filtered.sort(key=lambda x: (0 if ipaddress.ip_address(x).is_private else 1))
    return filtered


@app.middleware("http")
async def request_lifecycle_and_cache(request: Request, call_next):
    global _inflight_requests, _last_http_activity, _shutdown_timer
    path = request.url.path
    is_exit_signal = path in ("/api/client/bye", "/api/shutdown")

    with _clients_lock:
        _inflight_requests += 1
        if not is_exit_signal:
            _last_http_activity = time.monotonic()
            if _shutdown_timer is not None:
                _shutdown_timer.cancel()
                _shutdown_timer = None
    try:
        response = await call_next(request)
    finally:
        with _clients_lock:
            _inflight_requests = max(0, _inflight_requests - 1)
            if not is_exit_signal:
                _last_http_activity = time.monotonic()

    if path == "/" or path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@lru_cache(maxsize=96)
def _arrow_icon_data_url(arrow_id: str, style: str = "modern") -> str:
    img = render_arrow_image(arrow_id, 100, 72, style=style, expand=False)  # type: ignore[arg-type]
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/network-info")
async def get_network_info(request: Request) -> JSONResponse:
    port = getattr(app.state, "bound_port", None) or request.url.port or 49029
    lan_enabled = bool(getattr(app.state, "lan_enabled", False))
    ips = get_lan_ips() if lan_enabled else []
    urls = [f"http://{ip}:{port}" for ip in ips] if lan_enabled else []
    return JSONResponse(
        {
            "lan_enabled": lan_enabled,
            "port": port,
            "ips": ips,
            "urls": urls,
            "primary_url": urls[0] if urls else f"http://127.0.0.1:{port}",
        }
    )


async def _read_tab_id(request: Request) -> str:
    try:
        raw = await request.body()
        if raw:
            data = json.loads(raw.decode("utf-8"))
            if isinstance(data, dict) and data.get("tab_id"):
                return str(data["tab_id"])
    except Exception:
        pass
    return ""


@app.post("/api/client/ping")
async def client_ping(request: Request) -> JSONResponse:
    global _had_client, _shutdown_timer, _last_http_activity
    tab_id = await _read_tab_id(request) or f"anon-{request.client.host if request.client else 'local'}"
    with _clients_lock:
        now = time.monotonic()
        _active_clients[tab_id] = now
        _last_http_activity = now
        _had_client = True
        if _shutdown_timer is not None:
            _shutdown_timer.cancel()
            _shutdown_timer = None
    return JSONResponse({"ok": True})


@app.post("/api/client/bye")
async def client_bye(request: Request) -> JSONResponse:
    tab_id = await _read_tab_id(request)
    empty_now = False
    with _clients_lock:
        if tab_id:
            _active_clients.pop(tab_id, None)
        empty_now = _had_client and len(_active_clients) == 0
    if empty_now:
        _schedule_grace_shutdown(2.6)
    return JSONResponse({"ok": True})


@app.post("/api/shutdown")
async def shutdown_app() -> JSONResponse:
    if getattr(app.state, "auto_shutdown_enabled", False):
        t = threading.Timer(0.35, _perform_shutdown_now)
        t.daemon = True
        t.start()
    return JSONResponse({"ok": True})


@app.get("/api/arrows")
def get_arrows(style: VisualStyle = Query("modern")) -> JSONResponse:
    items = []
    for item in ARROW_CATALOG:
        items.append(
            {
                **item,
                "icon": _arrow_icon_data_url(item["id"], style),
            }
        )
    return JSONResponse({"arrows": items})


@lru_cache(maxsize=64)
def _template_icon_data_url(sheet_json: str) -> str:
    """
    Renders a crisp 148x104 schematic pictogram (mini card with bars representing text
    and real mini arrows) for the templates dropdown.
    """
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

        # Directional fork/dual arrows with branch labels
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

        # Side blocks (e.g. Stairs + 2 stacked class blocks with divider)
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
            # Top block (sub + main)
            draw_bars(tx0, y0 + 3, txt_w, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(tx0, y0 + 5 + blk_h // 3, txt_w, max(8, (blk_h * 2) // 3 - 4), lines=2, kind="main")
            # Horizontal divider
            div_y = y0 + h // 2
            draw.line([(tx0 + 4, div_y), (tx0 + txt_w - 4, div_y)], fill=(15, 23, 42, 255), width=2)
            # Bottom block (sub + main)
            draw_bars(tx0, div_y + 4, txt_w, max(4, blk_h // 3), lines=1, kind="sub")
            draw_bars(tx0, div_y + 6 + blk_h // 3, txt_w, max(8, (blk_h * 2) // 3 - 4), lines=1, kind="main")
            return

        # Stacked 2 blocks + bottom/top arrow (e.g. split columns with 2 class groups)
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

        # Resolve auto placement similarly to renderer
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

        # Left / Right / Both sides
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

        # Vertical layouts (none, top, bottom, between)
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
        else:  # bottom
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

    # Subtle outer frame
    draw.rectangle([0, 0, W - 1, H - 1], outline=(203, 213, 225, 255), width=1)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


@app.get("/api/templates")
def get_templates() -> JSONResponse:
    templates = [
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
    for tpl in templates:
        tpl["icon"] = _template_icon_data_url(json.dumps(tpl["sheet"], sort_keys=True, ensure_ascii=False))
    return JSONResponse({"templates": templates})


@app.post("/api/preview")
def preview_sheet(sheet: SheetConfig) -> Response:
    try:
        png_bytes = render_sheet_png_bytes(sheet, mode="preview")
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка генерации предпросмотра: {exc}") from exc
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/export/docx")
def export_docx(req: ExportRequest) -> Response:
    fmt: PageFormat = req.format_filter or "A4"
    matching = [s for s in req.sheets if s.format == fmt]
    if not matching:
        raise HTTPException(status_code=400, detail=f"Нет листов формата {fmt} для экспорта.")

    try:
        docx_bytes = build_docx_bytes(req.sheets, fmt)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка сборки DOCX: {exc}") from exc

    utf8_name = f"указатели_{fmt}.docx"
    ascii_name = f"ykazateli_{fmt}.docx"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(utf8_name)}"

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": disposition},
    )


@app.post("/api/export/pdf")
def export_pdf(req: ExportRequest) -> Response:
    fmt: PageFormat = req.format_filter or "A4"
    matching = [s for s in req.sheets if s.format == fmt]
    if not matching:
        raise HTTPException(status_code=400, detail=f"Нет листов формата {fmt} для экспорта.")

    try:
        pdf_bytes = build_pdf_bytes(req.sheets, fmt)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ошибка сборки PDF: {exc}") from exc

    utf8_name = f"указатели_{fmt}.pdf"
    ascii_name = f"ykazateli_{fmt}.pdf"
    disposition = f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(utf8_name)}"

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": disposition},
    )
