"""Native Windows Desktop App wrapping the JBL iOS-styled Web UI inside WebView2.

Runs the local BLE + Windows CoreAudio bridge in-process on 127.0.0.1 and
displays web_ui/index.html inside a native branded desktop window so Windows
looks and works identically to the JBL iPhone UI.
"""

from __future__ import annotations

import ctypes
from http.server import ThreadingHTTPServer
from pathlib import Path
import sys
import threading

import webview

from jbl_web_server import BridgeRuntime, make_handler


def _asset_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("JBL.EONOneCompact.Desktop")
    except Exception:
        pass

    runtime = BridgeRuntime(start_workers=True)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(runtime))
    port = server.server_address[1]
    srv_thread = threading.Thread(target=server.serve_forever, daemon=True)
    srv_thread.start()

    ico = _asset_path("assets/jbl_brand.ico")
    win = webview.create_window(
        "JBL EON ONE Compact",
        f"http://127.0.0.1:{port}/",
        width=920,
        height=820,
        min_size=(460, 680),
        background_color="#000000",
    )

    try:
        webview.start(icon=str(ico) if ico.exists() else None)
    finally:
        server.shutdown()
        server.server_close()
        runtime.stop()


if __name__ == "__main__":
    main()
