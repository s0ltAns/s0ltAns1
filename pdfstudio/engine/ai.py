"""AI & scanning: OCR, scan to PDF, summarize, translate.

Summarize and Translate call Claude through the Anthropic API. Set ANTHROPIC_API_KEY (or paste a key in
Settings). Summarize falls back to an offline extractive summary when no key is configured.
"""

import base64
import html
import json
import os
import re
from collections import Counter
from pathlib import Path

import pymupdf

from . import config
from .common import (NO_WINDOW, ToolError, as_bool, as_int, find_tesseract, install_hint, out_path, stem,
                     tesseract_tessdata)
from .convert import IMAGE_EXT, _open, images_to_pdf
from .registry import Result, opt, tool

MODEL = os.environ.get("PDFSTUDIO_MODEL", "claude-opus-5-5")

OCR_LANGS = [("eng", "English"), ("ara", "Arabic"), ("fra", "French"), ("deu", "German"),
             ("spa", "Spanish"), ("ita", "Italian"), ("por", "Portuguese"), ("rus", "Russian"),
             ("tur", "Turkish"), ("hin", "Hindi"), ("urd", "Urdu"), ("fas", "Persian"),
             ("chi_sim", "Chinese (simplified)"), ("jpn", "Japanese"), ("kor", "Korean"),
             ("eng+ara", "English + Arabic")]

LANGUAGES = ["English", "Arabic", "French", "Spanish", "German", "Italian", "Portuguese", "Russian",
             "Turkish", "Chinese (Simplified)", "Japanese", "Korean", "Hindi", "Urdu", "Persian",
             "Indonesian", "Malay", "Dutch", "Swedish", "Polish", "Greek", "Hebrew"]
RTL = {"Arabic", "Urdu", "Persian", "Hebrew"}


# ---------------------------------------------------------------------------
# OCR
# ---------------------------------------------------------------------------

def _tesseract_langs():
    import subprocess
    exe = find_tesseract()
    if not exe:
        return set()
    out = subprocess.run([exe, "--list-langs"], capture_output=True, text=True, **NO_WINDOW)
    return {ln.strip() for ln in out.stdout.splitlines()[1:] if ln.strip()}


def ocr_document(doc, lang="eng", dpi=300, skip_text=True):
    """Return a new PDF where scanned pages get an invisible, searchable text layer."""
    tessdata = tesseract_tessdata()
    if not find_tesseract() or not tessdata:
        raise ToolError(install_hint("Tesseract"))
    missing = set(lang.split("+")) - _tesseract_langs()
    if missing:
        raise ToolError(f"Tesseract language data not installed: {', '.join(sorted(missing))}. "
                        "Install the matching tesseract language pack (e.g. tesseract-ocr-ara).")
    out = pymupdf.open()
    ocred = 0
    for page in doc:
        has_text = len(page.get_text().strip()) > 20
        if skip_text and has_text:
            out.insert_pdf(doc, from_page=page.number, to_page=page.number)
            continue
        pix = page.get_pixmap(dpi=dpi)
        one = pymupdf.open("pdf", pix.pdfocr_tobytes(language=lang, tessdata=tessdata))
        # Keep the original page size.
        newp = out.new_page(width=page.rect.width, height=page.rect.height)
        newp.show_pdf_page(newp.rect, one, 0)
        ocred += 1
    return out, ocred


@tool("ocr", "OCR PDF", "ai",
      "Make scanned PDFs and images searchable and selectable with optical character recognition.",
      accept=".pdf," + IMAGE_EXT, multiple=True, icon="ocr", needs="Tesseract",
      options=[opt("lang", "Document language", "select", "eng", OCR_LANGS),
               opt("dpi", "Scan resolution", "select", "300", [("200", "Fast (200 DPI)"),
                                                              ("300", "Recommended (300 DPI)"),
                                                              ("400", "Small text (400 DPI)")]),
               opt("skip_text", "Skip pages that already have text", "checkbox", True),
               opt("txt", "Also save the recognized text as .txt", "checkbox", False)])
def ocr(files, opts, workdir):
    outs, preview, total = [], "", 0
    for f in files:
        doc = _open(f) if Path(f).suffix.lower() == ".pdf" else images_to_pdf([f], page_size="fit")
        result, n = ocr_document(doc, opts.get("lang", "eng"), as_int(opts.get("dpi"), 300),
                                 as_bool(opts.get("skip_text", True)))
        total += n
        dst = out_path(workdir, f"{stem(f)}-ocr.pdf")
        result.save(dst, garbage=3, deflate=True)
        outs.append(dst)
        text = "\n\n".join(p.get_text() for p in result)
        preview = preview or text
        if as_bool(opts.get("txt")):
            t = out_path(workdir, f"{stem(f)}.txt")
            t.write_text(text, encoding="utf-8")
            outs.append(t)
    msg = f"Recognized text on {total} page(s)." if total else \
        "Every page already had text. Untick 'Skip pages that already have text' to force OCR."
    return Result(files=outs, text=preview[:20000], message=msg)


# ---------------------------------------------------------------------------
# Scan to PDF
# ---------------------------------------------------------------------------

@tool("scan", "Scan to PDF", "ai",
      "Use your phone's camera to scan paper documents straight into this computer. "
      "Pages are auto-cropped and enhanced, then saved as one PDF.",
      accept=IMAGE_EXT, multiple=True, min_files=1, editor="scan", icon="scan",
      options=[opt("enhance", "Enhance", "select", "document",
                   [("document", "Document (sharp, white background)"), ("bw", "Black & white"),
                    ("photo", "Original colors")]),
               opt("page_size", "Page size", "select", "a4",
                   [("a4", "A4"), ("letter", "US Letter"), ("fit", "Fit to photo")]),
               opt("ocr", "Make it searchable (OCR)", "checkbox", False),
               opt("lang", "OCR language", "select", "eng", OCR_LANGS, show_if={"ocr": [True]})])
def scan(files, opts, workdir):
    from PIL import Image, ImageFilter, ImageOps
    prepared = []
    for f in files:
        im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
        im = _autocrop_paper(im)
        mode = opts.get("enhance", "document")
        im.thumbnail((2400, 2400))  # ~280 DPI on A4: plenty for documents, keeps files small
        if mode in ("document", "bw"):
            import numpy as np
            g = ImageOps.grayscale(im)
            # Flatten uneven lighting and shadows: divide by a blurred copy (background estimate).
            bg = g.filter(ImageFilter.GaussianBlur(radius=max(g.size) // 40 or 1))
            arr = np.asarray(g, dtype=np.float32) * 255 / np.maximum(np.asarray(bg, dtype=np.float32), 1)
            flat = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
            im = ImageOps.autocontrast(flat, cutoff=1)
            if mode == "bw":
                im = im.point(lambda v: 255 if v > 170 else 0, "1").convert("L")
            else:
                im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=80))
        p = Path(workdir) / f"scan-{len(prepared) + 1}.jpg"
        im.save(p, "JPEG", quality=85)
        prepared.append(p)
    doc = images_to_pdf(prepared, page_size=opts.get("page_size", "a4"), margin=0)
    if as_bool(opts.get("ocr")):
        doc, _ = ocr_document(doc, opts.get("lang", "eng"), 300, skip_text=False)
    dst = out_path(workdir, "scan.pdf")
    doc.save(dst, garbage=3, deflate=True)
    return Result(files=[dst], message=f"{len(prepared)} page(s) scanned")


def _autocrop_paper(im):
    """Crop to the bright paper area if the photo has a clearly darker background around it."""
    from PIL import ImageOps
    small = ImageOps.grayscale(im)
    small.thumbnail((400, 400))
    hist = small.histogram()
    total = sum(hist)
    # Otsu threshold
    sum_all = sum(i * h for i, h in enumerate(hist))
    wb = sb = 0
    best, thresh = 0, 128
    for t in range(256):
        wb += hist[t]
        if wb == 0 or wb == total:
            continue
        sb += t * hist[t]
        mb, mf = sb / wb, (sum_all - sb) / (total - wb)
        between = wb * (total - wb) * (mb - mf) ** 2
        if between > best:
            best, thresh = between, t
    mask = small.point(lambda v: 255 if v > thresh else 0)
    box = mask.getbbox()
    if not box:
        return im
    sx, sy = im.width / small.width, im.height / small.height
    x0, y0, x1, y1 = box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy
    area = (x1 - x0) * (y1 - y0) / (im.width * im.height)
    if area < 0.3 or area > 0.97:
        return im  # no obvious paper edge; keep the full photo
    return im.crop((int(x0), int(y0), int(x1), int(y1)))


# ---------------------------------------------------------------------------
# Claude helpers
# ---------------------------------------------------------------------------

def _client():
    try:
        import anthropic
    except ImportError:
        raise ToolError("The 'anthropic' package is missing. Run: pip install anthropic")
    key = config.get("anthropic_api_key") or os.environ.get("ANTHROPIC_API_KEY")
    if not key and not os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        raise ToolError("This AI tool needs a Claude API key. Open Settings (top right) and paste your key "
                        "from https://console.anthropic.com, or set the ANTHROPIC_API_KEY environment variable.")
    return anthropic.Anthropic(api_key=key) if key else anthropic.Anthropic()


def ask_claude(content, system, schema=None, effort="medium", max_tokens=64000):
    """One Claude call. Returns text, or parsed JSON when a schema is given."""
    import anthropic
    client = _client()
    kwargs = dict(model=MODEL, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": content}],
                  output_config={"effort": effort},
                  # On a policy decline, let the API retry on a fallback model automatically.
                  betas=["server-side-fallback-2026-07-01"], fallbacks="default")
    if schema:
        kwargs["output_config"]["format"] = {"type": "json_schema", "schema": schema}
    try:
        with client.beta.messages.stream(**kwargs) as stream:
            msg = stream.get_final_message()
    except anthropic.AuthenticationError:
        raise ToolError("Your Claude API key was rejected. Check it in Settings.")
    except anthropic.RateLimitError:
        raise ToolError("Claude API rate limit reached. Wait a minute and try again.")
    except anthropic.APIStatusError as e:
        raise ToolError(f"Claude API error ({e.status_code}): {e.message}")
    except anthropic.APIConnectionError:
        raise ToolError("Couldn't reach the Claude API. Check your internet connection.")
    if msg.stop_reason == "refusal":
        raise ToolError("Claude declined to process this document.")
    text = "".join(b.text for b in msg.content if b.type == "text")
    if msg.stop_reason == "max_tokens":
        raise ToolError("The response was too long and got cut off. Try fewer pages.")
    return json.loads(text) if schema else text


def _pdf_content(path, doc, pages=None):
    """Content blocks for a PDF: the PDF itself when small enough (Claude sees layout, charts, scans)."""
    size = Path(path).stat().st_size
    if pages is None and size < 30 * 1024 * 1024 and doc.page_count <= 600:
        data = base64.standard_b64encode(Path(path).read_bytes()).decode()
        return [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                "data": data}}]
    idx = pages if pages is not None else range(doc.page_count)
    text = "\n\n".join(f"--- Page {i + 1} ---\n{doc[i].get_text()}" for i in idx)
    return [{"type": "text", "text": f"<document>\n{text}\n</document>"}]


# ---------------------------------------------------------------------------
# Summarize
# ---------------------------------------------------------------------------

def _extractive_summary(text, n_sentences):
    sentences = [s.strip() for s in re.split(r"(?<=[.!?؟])\s+", re.sub(r"\s+", " ", text)) if len(s.split()) > 5]
    sentences = list(dict.fromkeys(sentences))  # repeated headers/footers shouldn't win
    if not sentences:
        return "Not enough text to summarize."
    stop = set("the a an and or of to in on for is are was were be by with as that this it from at "
               "which these those has have had not but can will may".split())
    freq = Counter(w for w in re.findall(r"\w+", text.lower()) if w not in stop and len(w) > 2)
    scored = sorted(range(len(sentences)), key=lambda i: -sum(
        freq[w] for w in re.findall(r"\w+", sentences[i].lower())) / (len(sentences[i].split()) ** 0.7))
    keep = sorted(scored[:n_sentences])
    return "\n".join(f"- {sentences[i]}" for i in keep)


@tool("summarize", "AI Summarizer", "ai",
      "Get a quick summary of a long PDF: key points, decisions, numbers and action items.",
      icon="sparkle", needs="Claude API key (offline basic mode without one)",
      options=[opt("length", "Length", "select", "medium",
                   [("short", "Short (5 bullet points)"), ("medium", "Medium (one page)"),
                    ("detailed", "Detailed (section by section)")]),
               opt("language", "Summary language", "select", "same", [("same", "Same as document")] +
                   [(l, l) for l in LANGUAGES]),
               opt("focus", "Focus on (optional)", "text", "",
                   placeholder="e.g. deadlines and payment terms"),
               opt("pdf", "Also save the summary as PDF", "checkbox", True)])
def summarize(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    length = opts.get("length", "medium")
    try:
        _client()
        offline = False
    except ToolError:
        offline = True
    if offline:
        text = "\n".join(p.get_text() for p in doc)
        n = {"short": 5, "medium": 12, "detailed": 25}.get(length, 12)
        summary = "## Key sentences\n\n" + _extractive_summary(text, n) + \
            "\n\n_Offline summary (most important sentences). Add a Claude API key in Settings " \
            "for a real AI summary._"
    else:
        guide = {"short": "at most 5 bullet points",
                 "medium": "a one-page summary: a 2-3 sentence overview, then key points as bullets",
                 "detailed": "a detailed summary organized by the document's own sections, with headings"}[length]
        lang = opts.get("language", "same")
        lang_rule = "Write in the same language as the document." if lang == "same" else f"Write in {lang}."
        focus = f" Pay particular attention to: {opts['focus']}." if opts.get("focus") else ""
        summary = ask_claude(
            _pdf_content(f, doc) + [{"type": "text", "text":
                                     f"Summarize this document as {guide}. Include concrete names, numbers, "
                                     f"dates and any action items or decisions.{focus} {lang_rule} "
                                     "Format the answer as Markdown. Start directly with the summary."}],
            system="You summarize documents accurately and concisely. Never invent facts that are not in "
                   "the document.")
    outs = []
    md = out_path(workdir, f"{stem(f)}-summary.md")
    md.write_text(summary, encoding="utf-8")
    outs.append(md)
    if as_bool(opts.get("pdf", True)):
        outs.append(markdown_to_pdf(summary, out_path(workdir, f"{stem(f)}-summary.pdf"),
                                    title=f"Summary of {Path(f).name}"))
    return Result(files=outs, text=summary)


def markdown_to_pdf(md, dst, title=""):
    import markdown as mdlib
    body = mdlib.markdown(md, extensions=["tables", "sane_lists"])
    rtl = bool(re.search(r"[֐-ࣿ]", md))
    css = ("body{font-family:sans-serif;font-size:11pt;line-height:1.45} h1{font-size:18pt} "
           "h2{font-size:14pt} h3{font-size:12pt} table{border-collapse:collapse} "
           "td,th{border:1px solid #bbb;padding:3px}")
    content = f"<h1>{html.escape(title)}</h1>{body}" if title else body
    if rtl:
        content = f"<div dir='rtl' style='text-align:right'>{content}</div>"
    story = pymupdf.Story(html=content, user_css=css)
    writer = pymupdf.DocumentWriter(str(dst))
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (54, 54, -54, -54)
    more = True
    while more:
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
    writer.close()
    return dst


# ---------------------------------------------------------------------------
# Translate
# ---------------------------------------------------------------------------

TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"items": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
        "required": ["id", "text"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False,
}


def _blocks(page):
    """Text blocks with their box, dominant size/color, and line structure."""
    out = []
    for b in page.get_text("dict", flags=pymupdf.TEXTFLAGS_TEXT)["blocks"]:
        lines = [" ".join(s["text"] for s in ln["spans"]).strip() for ln in b.get("lines", [])]
        lines = [ln for ln in lines if ln]
        if not lines:
            continue
        spans = [s for ln in b["lines"] for s in ln["spans"] if s["text"].strip()]
        main = max(spans, key=lambda s: len(s["text"]))
        out.append({"bbox": pymupdf.Rect(b["bbox"]), "text": "\n".join(lines),
                    "size": main["size"], "color": main["color"], "bold": bool(main["flags"] & 16),
                    "serif": bool(main["flags"] & 4)})
    return out


@tool("translate", "Translate PDF", "ai",
      "Translate a PDF into another language while keeping the original layout, images and formatting.",
      icon="translate", needs="Claude API key",
      options=[opt("target", "Translate to", "select", "Arabic", LANGUAGES),
               opt("pages", "Pages (blank = all)", "text", ""),
               opt("bilingual", "Bilingual output (original page followed by translation)", "checkbox", False)])
def translate(files, opts, workdir):
    from .common import parse_ranges
    f = files[0]
    doc = _open(f)
    target = opts.get("target", "English")
    pages = parse_ranges(opts.get("pages"), doc.page_count)
    rtl = target in RTL
    original = pymupdf.open(f) if as_bool(opts.get("bilingual")) else None
    translated_pages = 0
    for pno in pages:
        page = doc[pno]
        blocks = _blocks(page)
        if not blocks:
            continue
        payload = [{"id": i, "text": b["text"]} for i, b in enumerate(blocks)]
        result = ask_claude(
            [{"type": "text", "text":
              f"Translate each item's text into {target}. Keep numbers, names, codes, URLs and email "
              "addresses unchanged. Keep the line breaks where they make sense. Return every id.\n\n"
              + json.dumps(payload, ensure_ascii=False)}],
            system="You are a professional document translator. Translate faithfully and naturally; "
                   "do not add explanations.",
            schema=TRANSLATE_SCHEMA, effort="low")
        tr = {it["id"]: it["text"] for it in result.get("items", [])}
        # Remove the original text (keep images and drawings), then write the translation in place.
        for b in blocks:
            page.add_redact_annot(b["bbox"], fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
        for i, b in enumerate(blocks):
            text = tr.get(i, b["text"])
            body = html.escape(text).replace("\n", "<br>")
            weight = "bold" if b["bold"] else "normal"
            family = "serif" if b["serif"] else "sans-serif"
            align = "right" if rtl else "left"
            css = (f"* {{font-family:{family}; font-size:{b['size']:.1f}px; font-weight:{weight}; "
                   f"color:#{b['color']:06x}; text-align:{align}; margin:0; padding:0; line-height:1.15}}")
            box = b["bbox"] + (0, 0, 0, b["size"] * 0.3)  # a little room below for taller scripts
            page.insert_htmlbox(box, f"<div dir='{'rtl' if rtl else 'ltr'}'>{body}</div>", css=css,
                                rotate=page.rotation)
        translated_pages += 1
    if translated_pages == 0:
        raise ToolError("No text found to translate. If this is a scanned document, run OCR PDF first.")
    if original:
        out = pymupdf.open()
        for pno in pages:
            out.insert_pdf(original, from_page=pno, to_page=pno)
            out.insert_pdf(doc, from_page=pno, to_page=pno)
        doc = out
    elif len(pages) < doc.page_count:
        doc.select(pages)
    dst = out_path(workdir, f"{stem(f)}-{target.split(' ')[0].lower()}.pdf")
    doc.save(dst, garbage=3, deflate=True)
    return Result(files=[dst], message=f"Translated {translated_pages} page(s) into {target}")
