"""Shared helpers for every tool: page ranges, external binaries, output naming."""

import os
import platform
import re
import shutil
import subprocess
import zipfile
from pathlib import Path


# On Windows, don't flash a console window for every helper program the desktop app runs.
NO_WINDOW = {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW


class ToolError(Exception):
    """An error whose message is safe and useful to show the user."""


def stem(path):
    return Path(path).stem


def out_path(workdir, name):
    """A unique output path inside workdir."""
    p = Path(workdir) / name
    i = 2
    while p.exists():
        p = p.with_name(f"{Path(name).stem}-{i}{Path(name).suffix}")
        i += 1
    return p


def parse_ranges(spec, page_count):
    """Parse '1-3, 5, 8-' into a list of 0-based page indexes (keeps order and duplicates).

    Supports 'end' / 'last' and open ranges like '5-' or '-3'.
    """
    spec = (spec or "").strip().lower()
    if not spec or spec == "all":
        return list(range(page_count))
    pages = []
    for part in re.split(r"[,\s;]+", spec):
        if not part:
            continue
        part = part.replace("end", str(page_count)).replace("last", str(page_count))
        if "-" in part:
            a, b = part.split("-", 1)
            a = int(a) if a else 1
            b = int(b) if b else page_count
        else:
            a = b = int(part)
        if a < 1 or b < 1 or a > page_count or b > page_count:
            raise ToolError(f"Page range '{part}' is outside 1-{page_count}.")
        step = 1 if b >= a else -1
        pages.extend(range(a - 1, b - 1 + step, step))
    return pages


def parse_groups(spec, page_count):
    """Parse '1-3, 4-6' into a list of page-index lists, one per comma group."""
    return [parse_ranges(g, page_count) for g in re.split(r"[,;]+", spec or "") if g.strip()]


def zip_outputs(paths, workdir, name):
    z = out_path(workdir, name)
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, Path(p).name)
    return z


def hex_to_rgb(value, default=(0, 0, 0)):
    value = (value or "").lstrip("#")
    if len(value) != 6:
        return default
    return tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))


def as_bool(v):
    return str(v).lower() in ("1", "true", "on", "yes")


def as_float(v, default):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def as_int(v, default):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# External programs (LibreOffice, Ghostscript, Tesseract, Chrome)
# ---------------------------------------------------------------------------

_WIN_PF = [os.environ.get("ProgramFiles", r"C:\Program Files"),
           os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
           os.environ.get("LOCALAPPDATA", "")]


def _first_existing(candidates):
    for c in candidates:
        if not c:
            continue
        found = shutil.which(c)
        if found:
            return found
        if os.path.isfile(c):
            return c
    return None


def find_soffice():
    cands = ["soffice", "libreoffice",
             "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    cands += [os.path.join(pf, "LibreOffice", "program", "soffice.exe") for pf in _WIN_PF]
    return _first_existing(cands)


def find_ghostscript():
    cands = ["gs", "gswin64c", "gswin32c"]
    for pf in _WIN_PF:
        gsdir = Path(pf or "/nonexistent") / "gs"
        if gsdir.is_dir():
            cands += [str(p) for p in sorted(gsdir.glob("*/bin/gswin64c.exe"), reverse=True)]
    return _first_existing(cands)


def find_tesseract():
    cands = ["tesseract", "/opt/homebrew/bin/tesseract", "/usr/local/bin/tesseract"]
    cands += [os.path.join(pf, "Tesseract-OCR", "tesseract.exe") for pf in _WIN_PF]
    return _first_existing(cands)


def find_chrome():
    cands = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
             "chrome", "msedge", "microsoft-edge",
             "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/opt/pw-browsers/chromium"]
    for pf in _WIN_PF:
        cands += [os.path.join(pf, "Google", "Chrome", "Application", "chrome.exe"),
                  os.path.join(pf, "Microsoft", "Edge", "Application", "msedge.exe")]
    found = _first_existing(cands)
    if found:
        return found
    # Playwright's bundled Chromium, if present
    root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if root and Path(root).is_dir():
        for p in Path(root).glob("chromium-*/chrome-linux*/chrome"):
            return str(p)
    return None


def tesseract_tessdata():
    """Point PyMuPDF at Tesseract's language data (it needs TESSDATA_PREFIX)."""
    if os.environ.get("TESSDATA_PREFIX"):
        return os.environ["TESSDATA_PREFIX"]
    exe = find_tesseract()
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, timeout=20,
                             **NO_WINDOW)
        m = re.search(r'"(.+?)"', out.stdout + out.stderr)
        if m:
            return m.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    for guess in [Path(exe).parent / "tessdata", Path("/usr/share/tesseract-ocr/5/tessdata"),
                  Path("/usr/share/tesseract-ocr/4.00/tessdata"), Path("/usr/share/tessdata"),
                  Path("/opt/homebrew/share/tessdata"), Path("/usr/local/share/tessdata")]:
        if guess.is_dir():
            return str(guess)
    return None


def install_hint(program):
    system = platform.system()
    hints = {
        "LibreOffice": {"Windows": "download it from https://www.libreoffice.org/download",
                        "Darwin": "run: brew install --cask libreoffice",
                        "Linux": "run: sudo apt install libreoffice"},
        "Ghostscript": {"Windows": "download it from https://ghostscript.com/releases/gsdnld.html",
                        "Darwin": "run: brew install ghostscript",
                        "Linux": "run: sudo apt install ghostscript"},
        "Tesseract": {"Windows": "install it from https://github.com/UB-Mannheim/tesseract/wiki",
                      "Darwin": "run: brew install tesseract tesseract-lang",
                      "Linux": "run: sudo apt install tesseract-ocr"},
        "Chrome": {"Windows": "install Google Chrome or Microsoft Edge",
                   "Darwin": "install Google Chrome",
                   "Linux": "run: sudo apt install chromium"},
    }
    how = hints.get(program, {}).get(system, "install it and restart PDF Studio")
    return f"{program} is required for this tool. To install it, {how}."


def run(cmd, timeout=300):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ToolError(f"{Path(cmd[0]).name} took too long and was stopped.")
    if res.returncode != 0:
        msg = (res.stderr or res.stdout or "").strip().splitlines()
        raise ToolError(f"{Path(cmd[0]).name} failed: {msg[-1] if msg else 'unknown error'}")
    return res
