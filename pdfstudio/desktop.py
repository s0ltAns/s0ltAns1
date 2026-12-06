"""PDF Studio desktop app: the same tools in their own window instead of a browser tab.

The web server runs on a background thread; pywebview shows it in a native window
(Microsoft Edge WebView2 on Windows, WebKit on macOS, GTK/Qt on Linux).

Run:  python -m pdfstudio.desktop            or the packaged PDFStudio.exe
      PDFStudio.exe --self-test               checks the bundled app works, without opening a window
"""

import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP_NAME = "PDF Studio"


def _data_dir():
    base = os.environ.get("LOCALAPPDATA") or Path.home() / ".pdfstudio"
    d = Path(base) / "PDFStudio"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _redirect_output():
    """A windowed .exe has no console; keep a log file so problems can be diagnosed."""
    if sys.stdout is None or sys.stderr is None or getattr(sys, "frozen", False):
        log = open(_data_dir() / "pdfstudio.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
        print(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} starting {APP_NAME} ---")


def _free_port(preferred=8765):
    for port in (preferred, 0):
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise RuntimeError("No free port")


def _serve(app, port):
    from waitress import serve
    # 0.0.0.0 so a phone on the same Wi-Fi can reach the Scan to PDF page; everything else
    # refuses non-local requests (see app.only_local_except_scan).
    serve(app, host="0.0.0.0", port=port, threads=8,
          max_request_body_size=app.config["MAX_CONTENT_LENGTH"])


def _wait_until_up(url, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(url + "/api/tools", timeout=2).read()
            return True
        except OSError:
            time.sleep(0.2)
    return False


def self_test():
    """Exercise the packaged app end to end (used by the Windows build)."""
    import json
    import tempfile

    import pymupdf

    from .app import app
    from .engine import TOOLS

    port = _free_port(0)
    threading.Thread(target=_serve, args=(app, port), daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    assert _wait_until_up(url), "server did not start"
    for asset in ("/", "/static/app.js", "/static/style.css"):
        assert urllib.request.urlopen(url + asset).status == 200, asset
    info = json.loads(urllib.request.urlopen(url + "/api/tools").read())
    assert len(info["tools"]) == len(TOOLS) > 30, "tools missing"

    work = Path(tempfile.mkdtemp())
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "PDF Studio self-test", fontsize=14)
    src = work / "test.pdf"
    doc.save(src)
    out = work / "out"
    out.mkdir()
    # Tools that pull in the heavier bundled libraries (OpenCV, pdf2docx, pymupdf4llm, pikepdf, Pillow).
    checks = [("merge", [src, src], {}), ("pdf-to-word", [src], {}), ("pdf-to-markdown", [src], {}),
              ("protect", [src], {"password": "x", "confirm": "x"}), ("pdf-to-jpg", [src], {"mode": "pages"}),
              ("summarize", [src], {"length": "short", "pdf": "true"})]
    for tool_id, files, opts in checks:
        res = TOOLS[tool_id]["fn"](files, opts, out)
        assert res.files and all(Path(f).stat().st_size > 0 for f in res.files), tool_id
        print(f"ok  {tool_id}")
    import qrcode  # noqa: F401  (scan page QR code)
    print("self-test passed")
    return 0


def main():
    _redirect_output()
    if "--self-test" in sys.argv:
        sys.exit(self_test())

    from .app import app
    app.config["LAN"] = True
    port = _free_port()
    threading.Thread(target=_serve, args=(app, port), daemon=True).start()
    url = f"http://127.0.0.1:{port}"
    if not _wait_until_up(url):
        print("server did not start")

    try:
        import webview
    except ImportError:
        # No native window support installed: fall back to the browser.
        import webbrowser
        webbrowser.open(url)
        print(f"{APP_NAME} is running at {url}. Press Ctrl+C to stop.")
        threading.Event().wait()
        return

    webview.settings["ALLOW_DOWNLOADS"] = True
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    webview.create_window(APP_NAME, url, width=1280, height=860, min_size=(420, 600),
                          text_select=True, zoomable=True)
    webview.start(private_mode=False, storage_path=str(_data_dir() / "webview"))
    # Closing the window ends the app; the server thread is a daemon and stops with it.


if __name__ == "__main__":
    main()
