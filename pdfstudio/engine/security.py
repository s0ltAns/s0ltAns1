"""Security & e-signatures: sign, protect, unlock, redact, compare."""

import datetime
import difflib
import hashlib
import html
import io
import json
import re
from pathlib import Path

import pymupdf

from .common import ToolError, as_bool, out_path, stem
from .convert import _open
from .edit import apply_items
from .registry import Result, opt, tool

SAVE = dict(garbage=3, deflate=True)


# ---------------------------------------------------------------------------
# Sign
# ---------------------------------------------------------------------------

@tool("sign", "Sign PDF", "security",
      "Draw, type or upload your signature and initials, place them on the page, and add the date. "
      "Optionally append an audit-trail page.",
      editor="sign", icon="sign",
      options=[opt("name", "Signer name", "text", ""),
               opt("email", "Signer email (for the audit trail)", "text", ""),
               opt("reason", "Reason (optional)", "text", ""),
               opt("audit", "Append an audit-trail page", "checkbox", True),
               opt("flatten", "Lock the document after signing (flatten)", "checkbox", True)])
def sign(files, opts, workdir):
    f = files[0]
    original = Path(f).read_bytes()
    doc = _open(f)
    items = json.loads(opts.get("items") or "[]")
    if not any(i.get("type") == "signature" for i in items):
        raise ToolError("Place your signature on the document first.")
    apply_items(doc, items)
    now = datetime.datetime.now().astimezone()
    name = opts.get("name") or "Signer"
    if as_bool(opts.get("audit", True)):
        ref = doc[-1].rect
        page = doc.new_page(width=ref.width, height=ref.height)
        rows = [
            ("Document", Path(f).name),
            ("Original SHA-256", hashlib.sha256(original).hexdigest()),
            ("Pages signed", ", ".join(sorted({str(i["page"] + 1) for i in items if i.get("type") == "signature"},
                                              key=int))),
            ("Signer", name),
            ("Email", opts.get("email") or "-"),
            ("Reason", opts.get("reason") or "-"),
            ("Signed at", now.strftime("%Y-%m-%d %H:%M:%S %Z (UTC%z)")),
            ("Method", "Electronic signature applied locally with PDF Studio"),
        ]
        body = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(v)}</td></tr>" for k, v in rows)
        page.insert_htmlbox(
            pymupdf.Rect(50, 50, ref.width - 50, ref.height - 50),
            f"<h2>Signature audit trail</h2><table>{body}</table>"
            "<p style='color:#666;font-size:9px'>Compare the SHA-256 above with the hash of the original file "
            "to confirm which document was signed.</p>",
            css="h2{font-family:sans-serif;font-size:18px} table{font-family:sans-serif;font-size:10px;"
                "border-collapse:collapse;width:100%} th{text-align:left;width:30%;padding:6px;"
                "border-bottom:1px solid #ddd;color:#555} td{padding:6px;border-bottom:1px solid #ddd;"
                "word-break:break-all}")
    doc.set_metadata({**doc.metadata, "modDate": pymupdf.get_pdf_now(),
                      "subject": f"Signed by {name} on {now:%Y-%m-%d}"})
    if as_bool(opts.get("flatten", True)):
        doc.bake()
    dst = out_path(workdir, f"{stem(f)}-signed.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst], message=f"Signed by {name}")


# ---------------------------------------------------------------------------
# Protect / unlock
# ---------------------------------------------------------------------------

@tool("protect", "Protect PDF", "security",
      "Encrypt a PDF with a password (AES-256) and control printing, copying and editing.",
      multiple=True, icon="lock",
      options=[opt("password", "Password to open the file", "password", ""),
               opt("confirm", "Repeat password", "password", ""),
               opt("owner", "Owner password for changing permissions (optional)", "password", ""),
               opt("allow_print", "Allow printing", "checkbox", True),
               opt("allow_copy", "Allow copying text and images", "checkbox", True),
               opt("allow_edit", "Allow editing, comments and form filling", "checkbox", True)])
def protect(files, opts, workdir):
    import pikepdf
    pw = opts.get("password") or ""
    if not pw:
        raise ToolError("Enter a password.")
    if pw != (opts.get("confirm") or ""):
        raise ToolError("The passwords don't match.")
    allow = pikepdf.Permissions(
        print_lowres=as_bool(opts.get("allow_print")), print_highres=as_bool(opts.get("allow_print")),
        extract=as_bool(opts.get("allow_copy")), accessibility=True,
        modify_annotation=as_bool(opts.get("allow_edit")), modify_form=as_bool(opts.get("allow_edit")),
        modify_other=as_bool(opts.get("allow_edit")), modify_assembly=as_bool(opts.get("allow_edit")))
    outs = []
    for f in files:
        dst = out_path(workdir, f"{stem(f)}-protected.pdf")
        with pikepdf.open(f) as pdf:
            pdf.save(dst, encryption=pikepdf.Encryption(user=pw, owner=opts.get("owner") or pw,
                                                         R=6, allow=allow))
        outs.append(dst)
    return Result(files=outs)


@tool("unlock", "Unlock PDF", "security",
      "Remove the password and printing/copying restrictions from a PDF you have the password for.",
      multiple=True, icon="unlock",
      options=[opt("password", "Current password (leave blank if it only has restrictions)", "password", "")])
def unlock(files, opts, workdir):
    import pikepdf
    outs = []
    for f in files:
        try:
            pdf = pikepdf.open(f, password=opts.get("password") or "")
        except pikepdf.PasswordError:
            raise ToolError(f"Wrong password for {Path(f).name}.")
        dst = out_path(workdir, f"{stem(f)}-unlocked.pdf")
        with pdf:
            pdf.save(dst)  # pikepdf drops encryption unless asked to keep it
        outs.append(dst)
    return Result(files=outs)


# ---------------------------------------------------------------------------
# Redact
# ---------------------------------------------------------------------------

PRESETS = {
    "emails": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "phones": r"\+?\d[\d\s().-]{7,}\d",
    "cards": r"\b(?:\d[ -]?){13,19}\b",
    "ibans": r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b",
    "dates": r"\b\d{1,4}[/.-]\d{1,2}[/.-]\d{1,4}\b",
    "urls": r"https?://\S+|www\.\S+",
}


def _find_regex(page, pattern, flags):
    """Return rectangles of regex matches on a page (matches may span several words)."""
    rects = []
    text = page.get_text("text")
    for m in re.finditer(pattern, text, flags):
        s = m.group(0).strip()
        if s:
            rects.extend(page.search_for(s))
    return rects


@tool("redact", "Redact PDF", "security",
      "Permanently remove sensitive text and graphics: search for words or patterns, or draw boxes.",
      editor="redact", icon="redact",
      options=[opt("terms", "Words or phrases to remove (one per line)", "textarea", ""),
               opt("presets", "Also find", "multicheck", [],
                   [("emails", "Email addresses"), ("phones", "Phone numbers"),
                    ("cards", "Card numbers"), ("ibans", "IBANs"), ("dates", "Dates"), ("urls", "Links / URLs")]),
               opt("regex", "Treat lines above as regular expressions", "checkbox", False),
               opt("case", "Match case", "checkbox", False),
               opt("fill", "Box color", "color", "#000000"),
               opt("label", "Label inside boxes (optional, e.g. REDACTED)", "text", ""),
               opt("metadata", "Also remove metadata, comments, attachments and hidden data", "checkbox", True)])
def redact(files, opts, workdir):
    from .common import hex_to_rgb
    f = files[0]
    doc = _open(f)
    fill = hex_to_rgb(opts.get("fill"), (0, 0, 0))
    label = opts.get("label") or None
    flags = 0 if as_bool(opts.get("case")) else re.IGNORECASE
    terms = [t.strip() for t in (opts.get("terms") or "").splitlines() if t.strip()]
    presets = opts.get("presets") or []
    if isinstance(presets, str):
        presets = [p for p in presets.split(",") if p]
    patterns = [PRESETS[p] for p in presets if p in PRESETS]
    if as_bool(opts.get("regex")):
        patterns += terms
        terms = []
    found = 0
    for page in doc:
        rects = []
        for t in terms:
            hits = page.search_for(t)
            if as_bool(opts.get("case")):
                hits = [r for r in hits if t in page.get_textbox(r + (-1, -1, 1, 1))]
            rects += hits
        for pat in patterns:
            try:
                rects += _find_regex(page, pat, flags)
            except re.error as e:
                raise ToolError(f"Invalid pattern '{pat}': {e}")
        for r in rects:
            page.add_redact_annot(r, text=label, fill=fill, text_color=(1, 1, 1), fontsize=7)
        found += len(rects)
    items = json.loads(opts.get("items") or "[]")
    for it in items:
        it["type"], it["fill"] = "redact", opts.get("fill") or "#000000"
    apply_items(doc, items)
    found += len(items)
    if not found:
        raise ToolError("Nothing to redact: no matches found and no boxes drawn.")
    for page in doc:
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_TOUCHED)
    if as_bool(opts.get("metadata", True)):
        doc.scrub()
    dst = out_path(workdir, f"{stem(f)}-redacted.pdf")
    doc.save(dst, garbage=4, deflate=True, clean=True)
    return Result(files=[dst], message=f"{found} area(s) redacted")


# ---------------------------------------------------------------------------
# Compare
# ---------------------------------------------------------------------------

@tool("compare", "Compare PDF", "security",
      "Compare two versions of a document side by side, with additions and deletions highlighted.",
      multiple=True, min_files=2, icon="compare",
      options=[opt("mode", "Comparison", "select", "text",
                   [("text", "Text changes (words added / removed)"),
                    ("visual", "Visual differences (pixel overlay)")])])
def compare(files, opts, workdir):
    if len(files) != 2:
        raise ToolError("Upload exactly two PDFs: the original first, then the new version.")
    a, b = _open(files[0]), _open(files[1])
    if opts.get("mode") == "visual":
        return _compare_visual(a, b, files, workdir)

    def words(doc):
        out = []
        for page in doc:
            for w in page.get_text("words", sort=True):
                out.append((w[4], page.number, pymupdf.Rect(w[:4])))
        return out

    wa, wb = words(a), words(b)
    sm = difflib.SequenceMatcher(None, [w[0] for w in wa], [w[0] for w in wb], autojunk=False)
    red, green = (1, 0.35, 0.35), (0.3, 0.85, 0.4)
    added = removed = 0
    report = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        old = " ".join(w[0] for w in wa[i1:i2])
        new = " ".join(w[0] for w in wb[j1:j2])
        for doc, chunk, color in ((a, wa[i1:i2], red), (b, wb[j1:j2], green)):
            for _, pno, r in chunk:
                page = doc[pno]  # keep a reference: the annotation needs its page alive
                annot = page.add_highlight_annot(r)
                annot.set_colors(stroke=color)
                annot.update()
        removed += i2 - i1
        added += j2 - j1
        where = f"p.{(wb[j1][1] if j1 < len(wb) else wa[i1][1]) + 1}"
        report.append(f"<tr><td>{where}</td><td class='del'>{html.escape(old)}</td>"
                      f"<td class='ins'>{html.escape(new)}</td></tr>")
    # show_pdf_page doesn't carry annotations, so bake them into the page content first.
    a.bake(widgets=False)
    b.bake(widgets=False)
    dst = _side_by_side(a, b, files, workdir)
    summary = (f"{len(report)} change(s): {added} word(s) added, {removed} word(s) removed."
               if report else "No text differences found.")
    table = ("<table class='diff'><tr><th>Where</th><th>Original</th><th>New version</th></tr>"
             + "".join(report[:500]) + "</table>") if report else ""
    return Result(files=[dst], message=summary, html=table)


def _side_by_side(a, b, files, workdir):
    out = pymupdf.open()
    gap = 20
    for i in range(max(a.page_count, b.page_count)):
        ra = a[i].rect if i < a.page_count else b[i].rect
        rb = b[i].rect if i < b.page_count else ra
        page = out.new_page(width=ra.width + rb.width + gap, height=max(ra.height, rb.height) + 30)
        page.insert_text((10, 18), f"Original - {Path(files[0]).name}", fontsize=9, color=(0.6, 0, 0))
        page.insert_text((ra.width + gap + 10, 18), f"New - {Path(files[1]).name}", fontsize=9,
                         color=(0, 0.45, 0))
        if i < a.page_count:
            page.show_pdf_page(pymupdf.Rect(0, 30, ra.width, 30 + ra.height), a, i, keep_proportion=True)
        if i < b.page_count:
            page.show_pdf_page(pymupdf.Rect(ra.width + gap, 30, ra.width + gap + rb.width, 30 + rb.height),
                               b, i, keep_proportion=True)
    dst = out_path(workdir, f"compare-{stem(files[0])}-vs-{stem(files[1])}.pdf")
    out.save(dst, **SAVE)
    return dst


def _compare_visual(a, b, files, workdir):
    from PIL import Image, ImageChops
    out = pymupdf.open()
    changed_pages = []
    for i in range(max(a.page_count, b.page_count)):
        pa = a[i].get_pixmap(dpi=100) if i < a.page_count else None
        pb = b[i].get_pixmap(dpi=100) if i < b.page_count else None
        ia = Image.frombytes("RGB", (pa.width, pa.height), pa.samples) if pa else None
        ib = Image.frombytes("RGB", (pb.width, pb.height), pb.samples) if pb else None
        base = ib or ia
        if ia is None or ib is None:
            changed_pages.append(i + 1)
            overlay = base
        else:
            if ia.size != ib.size:
                ia = ia.resize(ib.size)
            diff = ImageChops.difference(ia, ib).convert("L").point(lambda v: 255 if v > 40 else 0)
            if diff.getbbox():
                changed_pages.append(i + 1)
            faded = Image.blend(ib, Image.new("RGB", ib.size, "white"), 0.55)
            red = Image.new("RGB", ib.size, (230, 30, 30))
            overlay = Image.composite(red, faded, diff)
        buf = io.BytesIO()
        overlay.save(buf, "PNG")
        page = out.new_page(width=base.width * 0.72, height=base.height * 0.72)
        page.insert_image(page.rect, stream=buf.getvalue())
    dst = out_path(workdir, f"visual-diff-{stem(files[0])}-vs-{stem(files[1])}.pdf")
    out.save(dst, **SAVE)
    msg = (f"Differences on page(s): {', '.join(map(str, changed_pages))} (shown in red)."
           if changed_pages else "The documents look identical.")
    return Result(files=[dst], message=msg)
