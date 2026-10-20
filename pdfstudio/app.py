"""PDF Studio - a local web app with 40+ PDF and image tools.

Run:  python -m pdfstudio            (opens http://127.0.0.1:8765 in your browser)
"""

import argparse
import io
import ipaddress
import json
import os
import secrets
import shutil
import socket
import tempfile
import threading
import time
import traceback
import webbrowser
from pathlib import Path

import pymupdf
from flask import Flask, abort, jsonify, render_template, request, send_file
from werkzeug.utils import secure_filename

from . import engine
from .engine import common, config
from .engine.edit import form_fields, page_spans

HERE = Path(__file__).parent
JOBS = Path(tempfile.gettempdir()) / "pdfstudio-jobs"
JOB_TTL = 2 * 3600  # seconds before finished jobs are deleted

app = Flask(__name__, template_folder=str(HERE / "templates"), static_folder=str(HERE / "static"))
app.config["MAX_CONTENT_LENGTH"] = 1024 * 1024 * 1024  # 1 GB per request

# Phone scanning: phones on the same Wi-Fi may only reach the /scan pages, with an unguessable token.
SCAN_TOKEN = secrets.token_urlsafe(16)


def _is_local(addr):
    try:
        return ipaddress.ip_address(addr).is_loopback
    except ValueError:
        return False


@app.before_request
def only_local_except_scan():
    if _is_local(request.remote_addr or ""):
        return None
    path = request.path
    if path.startswith(f"/scan/{SCAN_TOKEN}") or path.startswith(f"/api/scan/{SCAN_TOKEN}/upload") \
            or path.startswith("/static/"):
        return None
    abort(403)


def _new_job():
    _cleanup()
    job = secrets.token_hex(8)
    d = JOBS / job
    (d / "in").mkdir(parents=True)
    (d / "out").mkdir()
    return job, d


def _cleanup():
    if not JOBS.exists():
        return
    cutoff = time.time() - JOB_TTL
    for d in JOBS.iterdir():
        try:
            if d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


def _job_dir(job):
    if not job.isalnum():
        abort(404)
    d = JOBS / job
    if not d.is_dir():
        abort(404)
    return d


def _save_upload(fs, folder, index):
    name = secure_filename(fs.filename or "") or f"file-{index}"
    dst = common.out_path(folder, name)
    fs.save(dst)
    return dst


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return render_template("index.html")


@app.get(f"/scan/{SCAN_TOKEN}")
def phone_scan():
    return render_template("phone.html", token=SCAN_TOKEN)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@app.get("/api/tools")
def tools():
    key = config.get("anthropic_api_key")
    return jsonify({
        "categories": engine.CATEGORIES,
        "tools": engine.public_tools(),
        "capabilities": {
            "LibreOffice": bool(common.find_soffice()),
            "Ghostscript": bool(common.find_ghostscript()),
            "Tesseract": bool(common.find_tesseract()),
            "Chrome": bool(common.find_chrome()),
            "Claude": bool(key or os.environ.get("ANTHROPIC_API_KEY")),
        },
    })


@app.post("/api/run/<tool_id>")
def run_tool(tool_id):
    t = engine.TOOLS.get(tool_id)
    if not t:
        abort(404)
    job, d = _new_job()
    files = [_save_upload(fs, d / "in", i) for i, fs in enumerate(request.files.getlist("files"))]
    # Files that were already uploaded for a preview (so big files aren't sent twice).
    for token in request.form.getlist("uploaded"):
        src = _job_dir(token.split("/")[0]) / "in"
        for p in sorted(src.iterdir()):
            files.append(p)
    # Images captured on a phone.
    if request.form.get("scan_session"):
        scan_dir = _scan_dir()
        names = json.loads(request.form.get("scan_files") or "[]")
        files += [scan_dir / secure_filename(n) for n in names if (scan_dir / secure_filename(n)).exists()]
    opts = {}
    for k in request.form:
        if k in ("uploaded", "scan_session", "scan_files"):
            continue
        vals = request.form.getlist(k)
        opts[k] = vals if k in _multi_opts(t) else vals[-1]
    for k in request.files:
        if k != "files":
            opts[k] = str(_save_upload(request.files[k], d, 0))
    if len(files) < t["min_files"]:
        return jsonify({"error": f"Please add at least {t['min_files']} file(s)."}), 400
    try:
        res = t["fn"](files, opts, d / "out")
    except common.ToolError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"Something went wrong: {e}"}), 500
    out = []
    for p in res.files:
        p = Path(p)
        if p.parent != d / "out":
            shutil.move(p, d / "out" / p.name)
            p = d / "out" / p.name
        out.append({"name": p.name, "size": p.stat().st_size, "url": f"/api/download/{job}/{p.name}"})
    return jsonify({"files": out, "text": res.text, "html": res.html, "message": res.message})


def _multi_opts(t):
    return {o["name"] for o in t["options"] if o["kind"] == "multicheck"}


@app.get("/api/download/<job>/<name>")
def download(job, name):
    p = _job_dir(job) / "out" / secure_filename(name)
    if not p.is_file():
        abort(404)
    inline = request.args.get("inline") == "1"
    return send_file(p, as_attachment=not inline, download_name=p.name)


# ---------------------------------------------------------------------------
# Previews for the visual editors
# ---------------------------------------------------------------------------

@app.post("/api/inspect")
def inspect():
    """Upload one PDF, get its page sizes. Pages are then fetched as images by index."""
    fs = request.files.get("file")
    if not fs:
        abort(400)
    job, d = _new_job()
    path = _save_upload(fs, d / "in", 0)
    try:
        doc = pymupdf.open(path)
    except Exception:
        return jsonify({"error": "This file isn't a readable PDF. Try Repair PDF."}), 400
    if doc.needs_pass:
        return jsonify({"error": "This PDF is password-protected. Unlock it first."}), 400
    pages = [{"w": p.rect.width, "h": p.rect.height, "rotation": p.rotation} for p in doc]
    return jsonify({"token": job, "name": path.name, "pages": pages})


def _inspected_doc(token):
    files = sorted((_job_dir(token) / "in").iterdir())
    if not files:
        abort(404)
    return pymupdf.open(files[0])


@app.get("/api/page/<token>/<int:pno>")
def page_image(token, pno):
    doc = _inspected_doc(token)
    if not 0 <= pno < doc.page_count:
        abort(404)
    width = min(max(int(request.args.get("w", 300)), 50), 2400)
    page = doc[pno]
    zoom = width / page.rect.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False, annots=True)
    resp = send_file(io.BytesIO(pix.tobytes("png")), mimetype="image/png")
    resp.headers["Cache-Control"] = "max-age=3600"
    return resp


@app.get("/api/spans/<token>/<int:pno>")
def spans(token, pno):
    return jsonify(page_spans(_inspected_doc(token), pno))


@app.get("/api/fields/<token>")
def fields(token):
    return jsonify(form_fields(_inspected_doc(token)))


# ---------------------------------------------------------------------------
# Phone scanning
# ---------------------------------------------------------------------------

def _scan_dir():
    d = JOBS / f"scan{SCAN_TOKEN.replace('-', '').replace('_', '')}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the outgoing interface
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


@app.get("/api/scan")
def scan_info():
    port = request.host.split(":")[-1] if ":" in request.host else "80"
    url = f"http://{lan_ip()}:{port}/scan/{SCAN_TOKEN}"
    files = sorted(_scan_dir().iterdir(), key=lambda p: p.stat().st_mtime)
    return jsonify({"url": url, "lan": app.config.get("LAN", False),
                    "files": [{"name": p.name, "url": f"/api/scan/file/{p.name}"} for p in files]})


@app.get("/api/scan/qr")
def scan_qr():
    import qrcode
    import qrcode.image.svg
    port = request.host.split(":")[-1] if ":" in request.host else "80"
    img = qrcode.make(f"http://{lan_ip()}:{port}/scan/{SCAN_TOKEN}",
                      image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    buf = io.BytesIO()
    img.save(buf)
    return app.response_class(buf.getvalue(), mimetype="image/svg+xml")


@app.post(f"/api/scan/{SCAN_TOKEN}/upload")
def scan_upload():
    saved = []
    for i, fs in enumerate(request.files.getlist("files")):
        name = f"{int(time.time() * 1000)}-{i}{Path(secure_filename(fs.filename or 'x.jpg')).suffix or '.jpg'}"
        fs.save(_scan_dir() / name)
        saved.append(name)
    return jsonify({"saved": saved})


@app.get("/api/scan/file/<name>")
def scan_file(name):
    p = _scan_dir() / secure_filename(name)
    if not p.is_file():
        abort(404)
    return send_file(p)


@app.delete("/api/scan/file/<name>")
def scan_delete(name):
    (_scan_dir() / secure_filename(name)).unlink(missing_ok=True)
    return jsonify({"ok": True})


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@app.get("/api/settings")
def get_settings():
    key = config.get("anthropic_api_key") or ""
    return jsonify({"anthropic_api_key": (key[:10] + "…" + key[-4:]) if key else "", "has_key": bool(key)})


@app.post("/api/settings")
def set_settings():
    data = request.get_json(force=True)
    if "anthropic_api_key" in data:
        config.update({"anthropic_api_key": (data["anthropic_api_key"] or "").strip()})
    return get_settings()


def main():
    ap = argparse.ArgumentParser(description="PDF Studio - local PDF tools")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="don't open a browser window")
    ap.add_argument("--local-only", action="store_true",
                    help="listen on 127.0.0.1 only (disables scanning from your phone)")
    args = ap.parse_args()
    host = "127.0.0.1" if args.local_only else "0.0.0.0"
    app.config["LAN"] = not args.local_only
    url = f"http://127.0.0.1:{args.port}"
    print(f"\n  PDF Studio is running at {url}\n  Press Ctrl+C to stop.\n")
    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    from waitress import serve
    serve(app, host=host, port=args.port, threads=8, max_request_body_size=app.config["MAX_CONTENT_LENGTH"])


if __name__ == "__main__":
    main()
