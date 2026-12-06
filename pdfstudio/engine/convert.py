"""Conversion tools: PDF <-> Office, images, HTML, PDF/A and Markdown."""

import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import pymupdf

from .common import (NO_WINDOW, ToolError, as_bool, as_int, find_chrome, find_ghostscript, find_soffice,
                     install_hint, out_path, run, stem, zip_outputs)
from .registry import Result, opt, tool

OFFICE_EXT = ".doc,.docx,.odt,.rtf,.txt,.xls,.xlsx,.ods,.csv,.ppt,.pptx,.odp"
IMAGE_EXT = ".jpg,.jpeg,.png,.gif,.bmp,.tif,.tiff,.webp,.heic"


def _open(path, password=None):
    try:
        doc = pymupdf.open(path)
    except Exception as e:
        raise ToolError(f"Could not open {Path(path).name}: {e}. Try Repair PDF first.")
    if doc.needs_pass:
        if not password or not doc.authenticate(password):
            raise ToolError(f"{Path(path).name} is password-protected. Use Unlock PDF first.")
    return doc


# ---------------------------------------------------------------------------
# PDF -> Office
# ---------------------------------------------------------------------------

@tool("pdf-to-word", "PDF to Word", "convert",
      "Convert a PDF into an editable Word document (DOCX), keeping layout, tables and images.",
      icon="word", multiple=True)
def pdf_to_word(files, opts, workdir):
    from pdf2docx import Converter
    outs = []
    for f in files:
        _open(f).close()
        dst = out_path(workdir, f"{stem(f)}.docx")
        cv = Converter(str(f))
        try:
            cv.convert(str(dst))
        finally:
            cv.close()
        outs.append(dst)
    return Result(files=outs)


@tool("pdf-to-excel", "PDF to Excel", "convert",
      "Pull tables out of a PDF into an Excel spreadsheet (XLSX), one sheet per table.",
      icon="excel", multiple=True,
      options=[opt("mode", "What to extract", "select", "tables",
                   [("tables", "Detected tables"), ("text", "All text, one line per row")])])
def pdf_to_excel(files, opts, workdir):
    from openpyxl import Workbook
    from openpyxl.utils import get_column_letter
    outs = []
    for f in files:
        doc = _open(f)
        wb = Workbook()
        wb.remove(wb.active)
        count = 0
        for pno, page in enumerate(doc, 1):
            if opts.get("mode") == "text":
                rows = [[ln] for ln in page.get_text().splitlines() if ln.strip()]
                tables = [rows] if rows else []
            else:
                tables = [t.extract() for t in page.find_tables().tables]
            for ti, rows in enumerate(tables, 1):
                count += 1
                ws = wb.create_sheet(f"Page {pno}" + (f" ({ti})" if len(tables) > 1 else ""))
                for row in rows:
                    ws.append([_cell(v) for v in row])
                for ci in range(1, ws.max_column + 1):
                    width = max((len(str(c.value or "")) for c in ws[get_column_letter(ci)]), default=8)
                    ws.column_dimensions[get_column_letter(ci)].width = min(max(width + 2, 8), 60)
        if count == 0:
            # No tables found: fall back to text so the user still gets something.
            ws = wb.create_sheet("Text")
            for page in doc:
                for ln in page.get_text().splitlines():
                    if ln.strip():
                        ws.append([ln])
        dst = out_path(workdir, f"{stem(f)}.xlsx")
        wb.save(dst)
        outs.append(dst)
    msg = "" if count else "No tables were detected, so the text was exported line by line."
    return Result(files=outs, message=msg)


def _cell(v):
    if v is None:
        return None
    s = str(v).replace("\n", " ").strip()
    try:
        cleaned = s.replace(",", "")
        if cleaned and cleaned.lstrip("-").replace(".", "", 1).isdigit():
            return float(cleaned) if "." in cleaned else int(cleaned)
    except ValueError:
        pass
    return s


@tool("pdf-to-powerpoint", "PDF to PowerPoint", "convert",
      "Turn every PDF page into a PowerPoint slide (PPTX). Page text is copied into the speaker notes.",
      icon="ppt", multiple=True,
      options=[opt("dpi", "Image quality (DPI)", "select", "150", ["100", "150", "200", "300"])])
def pdf_to_powerpoint(files, opts, workdir):
    from pptx import Presentation
    from pptx.util import Emu
    outs = []
    dpi = as_int(opts.get("dpi"), 150)
    for f in files:
        doc = _open(f)
        prs = Presentation()
        first = doc[0].rect
        prs.slide_width = Emu(int(first.width * 12700))
        prs.slide_height = Emu(int(first.height * 12700))
        blank = prs.slide_layouts[6]
        for page in doc:
            slide = prs.slides.add_slide(blank)
            png = page.get_pixmap(dpi=dpi).tobytes("png")
            slide.shapes.add_picture(io.BytesIO(png), 0, 0, prs.slide_width, prs.slide_height)
            text = page.get_text().strip()
            if text:
                slide.notes_slide.notes_text_frame.text = text
        dst = out_path(workdir, f"{stem(f)}.pptx")
        prs.save(dst)
        outs.append(dst)
    return Result(files=outs)


# ---------------------------------------------------------------------------
# Office -> PDF (LibreOffice)
# ---------------------------------------------------------------------------

def libreoffice_convert(src, workdir, target="pdf"):
    soffice = find_soffice()
    if not soffice:
        raise ToolError(install_hint("LibreOffice"))
    outdir = Path(tempfile.mkdtemp(dir=workdir))
    # A private profile lets conversions run even while LibreOffice is open on the desktop.
    profile = Path(tempfile.mkdtemp(dir=workdir)).as_uri()
    run([soffice, f"-env:UserInstallation={profile}", "--headless", "--convert-to", target,
         "--outdir", str(outdir), str(src)], timeout=300)
    produced = list(outdir.iterdir())
    if not produced:
        raise ToolError(f"LibreOffice could not convert {Path(src).name}.")
    return produced[0]


@tool("office-to-pdf", "Office to PDF", "convert",
      "Convert Word, Excel, PowerPoint (and OpenDocument, RTF, TXT, CSV) files to PDF.",
      accept=OFFICE_EXT, multiple=True, icon="office", needs="LibreOffice",
      options=[opt("merge", "Merge all results into one PDF", "checkbox", False)])
def office_to_pdf(files, opts, workdir):
    outs = []
    for f in files:
        pdf = libreoffice_convert(f, workdir)
        dst = out_path(workdir, f"{stem(f)}.pdf")
        shutil.move(pdf, dst)
        outs.append(dst)
    if as_bool(opts.get("merge")) and len(outs) > 1:
        merged = pymupdf.open()
        for p in outs:
            merged.insert_pdf(pymupdf.open(p))
        dst = out_path(workdir, "merged.pdf")
        merged.save(dst, garbage=3, deflate=True)
        return Result(files=[dst])
    return Result(files=outs)


# ---------------------------------------------------------------------------
# PDF <-> images
# ---------------------------------------------------------------------------

@tool("pdf-to-jpg", "PDF to JPG", "convert",
      "Convert every page into a JPG/PNG image, or extract the images embedded in the PDF.",
      icon="image",
      options=[opt("mode", "Mode", "select", "pages",
                   [("pages", "Convert each page to an image"), ("extract", "Extract embedded images")]),
               opt("format", "Image format", "select", "jpg", [("jpg", "JPG"), ("png", "PNG")],
                   show_if={"mode": ["pages"]}),
               opt("dpi", "Resolution (DPI)", "select", "150", ["72", "150", "200", "300", "600"],
                   show_if={"mode": ["pages"]}),
               opt("pages", "Pages (e.g. 1-3, 5; blank = all)", "text", "",
                   show_if={"mode": ["pages"]})])
def pdf_to_jpg(files, opts, workdir):
    from .common import parse_ranges
    f = files[0]
    doc = _open(f)
    outs = []
    if opts.get("mode") == "extract":
        seen = set()
        for pno, page in enumerate(doc, 1):
            for img in page.get_images(full=True):
                xref = img[0]
                if xref in seen:
                    continue
                seen.add(xref)
                info = doc.extract_image(xref)
                if not info or info.get("width", 0) < 16:
                    continue
                dst = out_path(workdir, f"{stem(f)}-p{pno}-img{len(outs) + 1}.{info['ext']}")
                dst.write_bytes(info["image"])
                outs.append(dst)
        if not outs:
            raise ToolError("This PDF has no embedded images.")
    else:
        fmt = "png" if opts.get("format") == "png" else "jpg"
        dpi = as_int(opts.get("dpi"), 150)
        for i in parse_ranges(opts.get("pages"), doc.page_count):
            pix = doc[i].get_pixmap(dpi=dpi, alpha=False)
            dst = out_path(workdir, f"{stem(f)}-page-{i + 1}.{fmt}")
            if fmt == "jpg":
                dst.write_bytes(pix.tobytes("jpg", jpg_quality=90))
            else:
                pix.save(dst)
            outs.append(dst)
    if len(outs) == 1:
        return Result(files=outs)
    return Result(files=[zip_outputs(outs, workdir, f"{stem(f)}-images.zip")],
                  message=f"{len(outs)} images")


PAGE_SIZES = {"a4": pymupdf.paper_rect("a4"), "letter": pymupdf.paper_rect("letter"),
              "legal": pymupdf.paper_rect("legal"), "a3": pymupdf.paper_rect("a3")}


def images_to_pdf(paths, page_size="fit", orientation="auto", margin=0, quality=None):
    """Build a PDF from image paths. Used by Image to PDF and Scan to PDF."""
    from PIL import Image, ImageOps
    doc = pymupdf.open()
    for p in paths:
        try:
            im = Image.open(p)
        except Exception:
            raise ToolError(f"{Path(p).name} is not a readable image.")
        im = ImageOps.exif_transpose(im)
        if im.mode not in ("RGB", "L"):
            bg = Image.new("RGB", im.size, "white")
            bg.paste(im, mask=im.convert("RGBA").split()[-1])
            im = bg
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality or 92)
        w, h = im.size
        if page_size == "fit":
            # 1 px = 0.75 pt (96 DPI)
            rect = pymupdf.Rect(0, 0, w * 0.75 + 2 * margin, h * 0.75 + 2 * margin)
        else:
            rect = PAGE_SIZES.get(page_size, PAGE_SIZES["a4"])
            landscape = orientation == "landscape" or (orientation == "auto" and w > h)
            if landscape:
                rect = pymupdf.Rect(0, 0, rect.height, rect.width)
        page = doc.new_page(width=rect.width, height=rect.height)
        box = pymupdf.Rect(margin, margin, rect.width - margin, rect.height - margin)
        page.insert_image(box, stream=buf.getvalue(), keep_proportion=True)
    return doc


@tool("image-to-pdf", "Image to PDF", "convert",
      "Combine JPG, PNG, WebP, TIFF and other images into one PDF. Drag to reorder before converting.",
      accept=IMAGE_EXT, multiple=True, icon="image",
      options=[opt("page_size", "Page size", "select", "a4",
                   [("fit", "Fit to image"), ("a4", "A4"), ("letter", "US Letter"),
                    ("legal", "US Legal"), ("a3", "A3")]),
               opt("orientation", "Orientation", "select", "auto",
                   [("auto", "Auto"), ("portrait", "Portrait"), ("landscape", "Landscape")]),
               opt("margin", "Margin", "select", "0",
                   [("0", "None"), ("18", "Small"), ("36", "Big")]),
               opt("separate", "One PDF per image", "checkbox", False)])
def image_to_pdf(files, opts, workdir):
    kw = dict(page_size=opts.get("page_size", "a4"), orientation=opts.get("orientation", "auto"),
              margin=as_int(opts.get("margin"), 0))
    if as_bool(opts.get("separate")):
        outs = []
        for f in files:
            dst = out_path(workdir, f"{stem(f)}.pdf")
            images_to_pdf([f], **kw).save(dst, garbage=3, deflate=True)
            outs.append(dst)
        return Result(files=outs)
    dst = out_path(workdir, f"{stem(files[0])}.pdf" if len(files) == 1 else "images.pdf")
    images_to_pdf(files, **kw).save(dst, garbage=3, deflate=True)
    return Result(files=[dst])


# ---------------------------------------------------------------------------
# HTML -> PDF
# ---------------------------------------------------------------------------

@tool("html-to-pdf", "HTML to PDF", "convert",
      "Convert a web page (URL) or an HTML file into a PDF, as a browser would print it.",
      accept=".html,.htm", min_files=0, icon="web", needs="Chrome, Edge or Chromium",
      options=[opt("url", "Web page URL (or upload an HTML file instead)", "text", "",
                   placeholder="https://example.com"),
               opt("page_size", "Page size", "select", "A4", ["A4", "Letter", "Legal", "A3"]),
               opt("landscape", "Landscape", "checkbox", False),
               opt("background", "Print backgrounds", "checkbox", True)])
def html_to_pdf(files, opts, workdir):
    url = (opts.get("url") or "").strip()
    if files:
        url = Path(files[0]).resolve().as_uri()
        name = stem(files[0])
    elif url:
        if "://" not in url:
            url = "https://" + url
        name = url.split("://", 1)[1].split("/")[0].replace(":", "_") or "page"
    else:
        raise ToolError("Enter a URL or upload an HTML file.")
    dst = out_path(workdir, f"{name}.pdf")
    landscape = as_bool(opts.get("landscape"))
    background = as_bool(opts.get("background", True))

    # 1) Playwright gives the best control (page size, orientation) if installed.
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            kw = {}
            chrome = find_chrome()
            if chrome:
                kw["executable_path"] = chrome
            browser = p.chromium.launch(**kw)
            page = browser.new_page()
            page.goto(url, wait_until="networkidle", timeout=60000)
            page.pdf(path=str(dst), format=opts.get("page_size", "A4"), landscape=landscape,
                     print_background=background)
            browser.close()
        return Result(files=[dst])
    except ImportError:
        pass
    except Exception as e:
        if not find_chrome():
            raise ToolError(f"Could not load the page: {e}")

    # 2) A locally installed Chrome / Edge / Chromium in headless mode.
    chrome = find_chrome()
    if chrome:
        with tempfile.TemporaryDirectory(dir=workdir) as prof:
            cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
                   f"--user-data-dir={prof}", "--no-pdf-header-footer",
                   "--virtual-time-budget=10000", f"--print-to-pdf={dst}", url]
            subprocess.run(cmd, capture_output=True, timeout=120, **NO_WINDOW)
        if dst.exists() and dst.stat().st_size > 0:
            return Result(files=[dst], message="Converted with your browser's print engine.")

    # 3) LibreOffice as a last resort for local HTML files.
    if files and find_soffice():
        pdf = libreoffice_convert(files[0], workdir, "pdf:writer_web_pdf_Export")
        shutil.move(pdf, dst)
        return Result(files=[dst])
    raise ToolError(install_hint("Chrome"))


# ---------------------------------------------------------------------------
# PDF -> PDF/A
# ---------------------------------------------------------------------------

@tool("pdf-to-pdfa", "PDF to PDF/A", "convert",
      "Convert a PDF to PDF/A, the ISO standard for long-term archiving (fonts embedded, no encryption).",
      icon="archive", needs="Ghostscript", multiple=True,
      options=[opt("level", "Conformance", "select", "2",
                   [("1", "PDF/A-1b"), ("2", "PDF/A-2b (recommended)"), ("3", "PDF/A-3b")])])
def pdf_to_pdfa(files, opts, workdir):
    gs = find_ghostscript()
    if not gs:
        raise ToolError(install_hint("Ghostscript"))
    level = opts.get("level", "2")
    outs = []
    for f in files:
        _open(f).close()
        dst = out_path(workdir, f"{stem(f)}-pdfa.pdf")
        run([gs, f"-dPDFA={level}", "-dBATCH", "-dNOPAUSE", "-dNOSAFER", "-dQUIET",
             "-sColorConversionStrategy=RGB", "-sDEVICE=pdfwrite", "-dPDFACompatibilityPolicy=1",
             "-dEmbedAllFonts=true", f"-sOutputFile={dst}", str(f)], timeout=600)
        outs.append(dst)
    return Result(files=outs)


# ---------------------------------------------------------------------------
# PDF -> Markdown
# ---------------------------------------------------------------------------

@tool("pdf-to-markdown", "PDF to Markdown", "convert",
      "Convert a PDF into clean Markdown (headings, lists, tables) for notes, docs or feeding to an LLM.",
      icon="markdown", multiple=True,
      options=[opt("images", "Save images too (zipped with the .md)", "checkbox", False)])
def pdf_to_markdown(files, opts, workdir):
    import pymupdf4llm
    outs, preview = [], ""
    for f in files:
        doc = _open(f)
        if as_bool(opts.get("images")):
            imgdir = Path(tempfile.mkdtemp(dir=workdir)) / f"{stem(f)}_images"
            imgdir.mkdir()
            md = pymupdf4llm.to_markdown(doc, write_images=True, image_path=str(imgdir))
            # Images sit next to the .md in the zip, so link them by bare file name.
            md = md.replace(str(imgdir) + "\\", "").replace(str(imgdir) + "/", "")
            mdfile = imgdir.parent / f"{stem(f)}.md"
            mdfile.write_text(md, encoding="utf-8")
            outs.append(zip_outputs([mdfile, *imgdir.iterdir()], workdir, f"{stem(f)}-markdown.zip"))
        else:
            md = pymupdf4llm.to_markdown(doc)
            dst = out_path(workdir, f"{stem(f)}.md")
            dst.write_text(md, encoding="utf-8")
            outs.append(dst)
        preview = preview or md
    return Result(files=outs, text=preview[:20000])
