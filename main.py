from __future__ import annotations

import multiprocessing
import os
import socket
import sys
import threading
import time
import webbrowser

import tempfile
import traceback

# In PyInstaller --noconsole mode on Windows, sys.stdout/stderr are None.
# Redirect them to devnull so uvicorn / starlette never fail on stream writes.
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8", errors="replace")
elif hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8", errors="replace")
elif hasattr(sys.stderr, "reconfigure"):
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import uvicorn

from app.server import app, get_lan_ips, start_client_watchdog


def find_free_port(preferred: int = 49029, host: str = "127.0.0.1") -> int:
    for port in range(preferred, preferred + 30):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as chk:
            chk.settimeout(0.15)
            if chk.connect_ex(("127.0.0.1", port)) == 0:
                continue
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port
            except OSError:
                continue
    return preferred


def open_browser_when_ready(host: str, port: int, url: str) -> None:
    if os.environ.get("YKAZATELI_NO_BROWSER") == "1":
        return
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.settimeout(0.2)
                s.connect(("127.0.0.1", port))
                break
            except OSError:
                time.sleep(0.1)
    webbrowser.open(url)


def run_app(lan_mode: bool = False) -> None:
    if "--lan" in sys.argv or os.environ.get("YKAZATELI_LAN") == "1":
        lan_mode = True

    bind_host = "0.0.0.0" if lan_mode else "127.0.0.1"
    port = find_free_port(49029, host=bind_host)

    app.state.bound_port = port
    app.state.lan_enabled = lan_mode
    app.state.auto_shutdown_enabled = os.environ.get("YKAZATELI_NO_AUTO_SHUTDOWN") != "1"

    local_url = f"http://127.0.0.1:{port}"

    if lan_mode:
        lan_ips = get_lan_ips()
        print("=" * 62)
        print("  Конструктор указателей МЭИ (Сетевой режим)")
        print(f"  На этом компьютере:  {local_url}")
        if lan_ips:
            for ip in lan_ips:
                print(f"  В локальной сети:    http://{ip}:{port}")
        else:
            print("  Локальная сеть:      IP-адрес не определён (доступ по 0.0.0.0)")
        print("  Сессии разных устройств независимы.")
        print("  При закрытии окна браузера сервер завершит работу автоматически.")
        print("  Если другие ПК не открывают ссылку — разрешите доступ в Брандмауэре.")
        print("=" * 62)

    start_client_watchdog()

    config = uvicorn.Config(
        app,
        host=bind_host,
        port=port,
        log_level="warning",
        timeout_keep_alive=30,
        log_config=None if not lan_mode else uvicorn.config.LOGGING_CONFIG,
    )
    server = uvicorn.Server(config)
    app.state.server_ref = server

    threading.Thread(
        target=open_browser_when_ready,
        args=(bind_host, port, local_url),
        daemon=True,
    ).start()

    try:
        server.run()
    except Exception:
        try:
            log_path = os.path.join(tempfile.gettempdir(), "ykazateli_error.log")
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(traceback.format_exc() + "\n")
        except Exception:
            pass
        raise


def main() -> None:
    run_app(lan_mode=False)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
