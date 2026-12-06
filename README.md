# PDF Studio

A free, local alternative to online PDF sites: **36 tools** for converting, organizing, editing, signing,
securing, OCR-ing, summarizing and translating PDFs, plus bulk image tools. It runs on your own computer as a
small web app in your browser, so your files are never uploaded to anyone's server. The two AI tools are the
exception: they send the document to Claude.

## Windows app

Download **PDFStudio-Setup.exe** from the
[PDF Studio for Windows release](https://github.com/s0ltAns/s0ltAns1/releases/tag/windows-latest) and run it.
No Python needed. It installs for your user only (no admin rights) and adds PDF Studio to the Start menu,
plus a desktop shortcut if you tick it. The app opens in its own window.

Windows may show "Windows protected your PC" because the app isn't code-signed: click **More info → Run anyway**.
There's also **PDFStudio-portable.zip** if you'd rather unzip and run `PDFStudio.exe` without installing.

The installer is built automatically on a Windows machine by `.github/workflows/windows.yml`
(PyInstaller + Inno Setup, see `packaging/windows/`). The build runs a self-test before publishing.

## Start it from source (Windows, macOS, Linux)

1. Install **Python 3.10+** from <https://www.python.org/downloads/> (on Windows, tick "Add Python to PATH").
2. Download this repository (green **Code** button → **Download ZIP**, then unzip), or `git clone` it.
3. Double-click the launcher:
   - **Windows:** `start.bat`
   - **macOS:** `start.command` (the first time, right-click → Open)
   - **Linux:** `./start.sh`

The first run installs everything into a private `.venv` folder (about a minute). After that PDF Studio opens
in your browser at <http://127.0.0.1:8765>. Keep the terminal window open while you use it; close it to stop.

Options: `--port 9000`, `--no-browser`, and `--local-only` (turns off phone scanning so only this computer can connect).

## Tools

| Convert | Organize & optimize | Edit | Security & signing | AI & scanning | Image tools |
|---|---|---|---|---|---|
| PDF to Word | Merge PDF | Edit PDF (text, images, shapes, freehand, highlight, white-out, **edit existing text**) | Sign PDF (draw / type / upload, initials, date, audit trail) | OCR PDF | Compress images |
| PDF to Excel | Split PDF | PDF Forms (fill, or create fillable fields) | Protect PDF (AES-256) | Scan to PDF (from your phone) | Resize images |
| PDF to PowerPoint | Compress PDF | Add watermark | Unlock PDF | AI Summarizer | Convert images |
| Office to PDF | Organize pages (drag & drop) | Add page numbers | Redact PDF | Translate PDF (keeps layout) | Rotate images |
| PDF to JPG / extract images | Remove pages | Rotate PDF | Compare PDF | | Crop images |
| Image to PDF | Extract pages | Crop PDF | | | |
| HTML / URL to PDF | Repair PDF | | | | |
| PDF to PDF/A | | | | | |
| PDF to Markdown | | | | | |

## Optional helpers

Most tools work right away. A few rely on free programs; the home page shows which ones were found.

| Program | Used by | Install |
|---|---|---|
| **LibreOffice** | Office to PDF | <https://www.libreoffice.org/download> · `brew install --cask libreoffice` · `sudo apt install libreoffice` |
| **Tesseract** | OCR PDF, OCR in Scan to PDF | Windows: <https://github.com/UB-Mannheim/tesseract/wiki> · `brew install tesseract tesseract-lang` · `sudo apt install tesseract-ocr tesseract-ocr-ara` |
| **Ghostscript** | PDF to PDF/A (also improves Compress and Repair) | <https://ghostscript.com/releases/gsdnld.html> · `brew install ghostscript` · `sudo apt install ghostscript` |
| **Chrome / Edge / Chromium** | HTML to PDF | Usually already installed |
| **Claude API key** | AI Summarizer, Translate PDF | Create one at <https://console.anthropic.com>, then paste it in **Settings** (gear icon) |

Without a key, the AI Summarizer falls back to a basic offline summary that picks out the key sentences.
Translate PDF needs a key.

## Scanning with your phone

Open **Scan to PDF**, then scan the QR code with your phone (it must be on the same Wi-Fi network). Each photo
you take shows up on the computer right away. Pages are auto-cropped, shadows are flattened and the result is
sharpened, and you can make the PDF searchable with OCR. Phones can only reach the scanner page, which is
protected by a random link; every other part of the app accepts connections from this computer only.

## Notes

- Uploaded and generated files go into a temporary folder and are deleted after 2 hours.
- Sign PDF creates an electronic signature (an image of your signature plus an optional audit-trail page with the
  original file's SHA-256 hash). It is not a certificate-based digital signature, and it doesn't email signing
  requests to other people.
- Redact PDF really removes the text, images and drawings under each box. They can't be recovered.

## Development

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m pytest          # runs every tool on generated sample files
.venv/bin/python -m pdfstudio       # start the app
```

Each tool is a Python function registered with `@tool(...)` in `pdfstudio/engine/`. The web UI builds the
upload box and option fields from that registration, so adding a tool usually means adding one function.
