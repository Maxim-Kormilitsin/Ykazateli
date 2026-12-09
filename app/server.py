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

from app.arrows import render_arrow_image
from app.docx_builder import build_docx_bytes
from app.models import ARROW_CATALOG, ArrowType, ExportRequest, PageFormat, SheetConfig, VisualStyle
from app.pdf_builder import build_pdf_bytes
from app.renderer import render_sheet_png_bytes
from app.templates import get_templates_list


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


@app.get("/api/templates")
def get_templates() -> JSONResponse:
    return JSONResponse({"templates": get_templates_list(include_data_url=True)})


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
