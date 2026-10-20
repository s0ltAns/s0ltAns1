"""Editing: visual editor, forms, watermark, page numbers, rotate, crop."""

import base64
import io
import json
import re

import pymupdf

from .common import (ToolError, as_bool, as_float, as_int, hex_to_rgb, out_path, parse_ranges,
                     stem)
from .convert import IMAGE_EXT, _open
from .registry import Result, opt, tool

SAVE = dict(garbage=3, deflate=True)
FONTS = {"helv": "helv", "times": "tiro", "courier": "cour"}
BOLD = {"helv": "hebo", "tiro": "tibo", "cour": "cobo"}

PAGES_OPT = opt("pages", "Pages (blank = all)", "text", "", placeholder="e.g. 1-3, 5")


# ---------------------------------------------------------------------------
# Visual editor (shared by Edit, Sign, Redact and Forms)
# ---------------------------------------------------------------------------

def _data_url_bytes(url):
    if not url or "," not in url:
        raise ToolError("Missing image data.")
    return base64.b64decode(url.split(",", 1)[1])


def _rect(page, it):
    """Editor items use fractions (0-1) of the page as displayed; convert to PDF units."""
    r = page.rect
    rect = pymupdf.Rect(r.x0 + it["x"] * r.width, r.y0 + it["y"] * r.height,
                        r.x0 + (it["x"] + it["w"]) * r.width, r.y0 + (it["y"] + it["h"]) * r.height)
    return rect * page.derotation_matrix


def _point(page, xy):
    r = page.rect
    return pymupdf.Point(r.x0 + xy[0] * r.width, r.y0 + xy[1] * r.height) * page.derotation_matrix


def _fit_text(page, rect, text, size, font, color, align=0, opacity=1):
    """Insert text into rect, shrinking the font if it would overflow."""
    size = max(size, 4)
    while size >= 4:
        shape = page.new_shape()
        rc = shape.insert_textbox(rect, text, fontsize=size, fontname=font, color=color,
                                  align=align, rotate=page.rotation, fill_opacity=opacity)
        if rc >= 0:
            shape.commit()
            return
        size -= 0.5
    # Still too long: let it overflow downward rather than drop the text.
    big = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y1 + 2000)
    page.insert_textbox(big, text, fontsize=4, fontname=font, color=color, rotate=page.rotation)


def apply_items(doc, items):
    """Draw editor items onto the document. Returns counts per type."""
    counts = {}
    redact_pages = set()
    for it in items:
        kind = it.get("type")
        page = doc[int(it.get("page", 0))]
        color = hex_to_rgb(it.get("color"), (0, 0, 0))
        opacity = as_float(it.get("opacity"), 1)
        counts[kind] = counts.get(kind, 0) + 1

        if kind == "text":
            font = FONTS.get(it.get("font"), "helv")
            if it.get("bold"):
                font = BOLD[font]
            align = {"left": 0, "center": 1, "right": 2}.get(it.get("align"), 0)
            _fit_text(page, _rect(page, it), it.get("text", ""), as_float(it.get("size"), 12),
                      font, color, align, opacity)

        elif kind == "replace":
            # Edit existing text: remove what's under the box, then write the new text.
            rect = _rect(page, it)
            page.add_redact_annot(rect, fill=False)
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                  graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
            font = BOLD["helv"] if it.get("bold") else "helv"
            _fit_text(page, rect, it.get("text", ""), as_float(it.get("size"), 11), font, color)

        elif kind in ("rect", "ellipse", "highlight", "whiteout", "line"):
            rect = _rect(page, it)
            fill = hex_to_rgb(it.get("fill")) if it.get("fill") else None
            stroke = color if as_float(it.get("width"), 2) > 0 else None
            width = as_float(it.get("width"), 2)
            if kind == "highlight":
                fill, stroke, opacity = hex_to_rgb(it.get("color"), (1, 0.92, 0.23)), None, 0.4
            elif kind == "whiteout":
                fill, stroke, opacity = (1, 1, 1), None, 1
            shape = page.new_shape()
            if kind == "ellipse":
                shape.draw_oval(rect)
            elif kind == "line":
                p1 = _point(page, (it["x"], it["y"]))
                p2 = _point(page, (it["x"] + it["w"], it["y"] + it["h"]))
                shape.draw_line(p1, p2)
                fill = None
            else:
                shape.draw_rect(rect)
            shape.finish(color=stroke, fill=fill, width=width, fill_opacity=opacity,
                         stroke_opacity=opacity)
            shape.commit()

        elif kind == "draw":
            pts = [_point(page, p) for p in it.get("points", [])]
            if len(pts) > 1:
                shape = page.new_shape()
                shape.draw_polyline(pts)
                shape.finish(color=color, width=as_float(it.get("width"), 2), closePath=False,
                             lineCap=1, lineJoin=1, stroke_opacity=opacity)
                shape.commit()

        elif kind in ("image", "signature"):
            page.insert_image(_rect(page, it), stream=_data_url_bytes(it.get("src")),
                              keep_proportion=True, rotate=page.rotation)

        elif kind == "redact":
            page.add_redact_annot(_rect(page, it), fill=hex_to_rgb(it.get("fill"), (0, 0, 0)))
            redact_pages.add(page.number)

        elif kind in ("field-text", "field-check"):
            w = pymupdf.Widget()
            w.rect = _rect(page, it)
            w.field_name = it.get("name") or f"field_{page.number + 1}_{counts[kind]}"
            if kind == "field-check":
                w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
            else:
                w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
                w.text_fontsize = 0  # auto size
            page.add_widget(w)

    for pno in redact_pages:
        doc[pno].apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS)
    return counts


@tool("edit", "Edit PDF", "edit",
      "Add text, images, shapes, highlights and freehand drawings, white out content, or edit existing text.",
      editor="canvas", icon="edit")
def edit_pdf(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    items = json.loads(opts.get("items") or "[]")
    if not items:
        raise ToolError("Add something to the page first.")
    apply_items(doc, items)
    dst = out_path(workdir, f"{stem(f)}-edited.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst])


def page_spans(doc, pno):
    """Lines of existing text with their boxes, for the 'edit existing text' mode."""
    page = doc[pno]
    r = page.rect
    lines = []
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            spans = [s for s in line["spans"] if s["text"].strip()]
            if not spans:
                continue
            bbox = pymupdf.Rect(line["bbox"])
            for s in spans:
                bbox |= s["bbox"]
            s0 = spans[0]
            lines.append({
                "text": "".join(s["text"] for s in line["spans"]).strip(),
                "x": (bbox.x0 - r.x0) / r.width, "y": (bbox.y0 - r.y0) / r.height,
                "w": bbox.width / r.width, "h": bbox.height / r.height,
                "size": round(s0["size"], 1), "color": "#%06x" % s0["color"],
                "bold": bool(s0["flags"] & 16),
            })
    return lines


# ---------------------------------------------------------------------------
# Forms
# ---------------------------------------------------------------------------

def form_fields(doc):
    fields = []
    for page in doc:
        for w in page.widgets():
            fields.append({
                "page": page.number, "name": w.field_name, "label": w.field_label or w.field_name,
                "type": w.field_type_string, "value": w.field_value,
                "choices": w.choice_values or [], "on": w.on_state() if w.field_type in (
                    pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON) else None,
            })
    return fields


def detect_fields(doc):
    """Create fillable fields where a form *looks* fillable: underscores, empty boxes, dotted lines."""
    added = 0
    for page in doc:
        words = page.get_text("words")
        for x0, y0, x1, y1, word, *_ in words:
            if re.fullmatch(r"_{3,}|\.{6,}|…{3,}", word):
                rect = pymupdf.Rect(x0, y0 - 2, x1, y1 + 1)
            elif word in ("☐", "□", "❑", "❒", "▢", "◻"):
                w = pymupdf.Widget()
                w.rect = pymupdf.Rect(x0, y0, x1, y1)
                w.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
                w.field_name = f"check_{page.number + 1}_{added + 1}"
                page.add_widget(w)
                added += 1
                continue
            else:
                continue
            w = pymupdf.Widget()
            w.rect = rect
            w.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            w.field_name = f"text_{page.number + 1}_{added + 1}"
            w.text_fontsize = 0
            page.add_widget(w)
            added += 1
        # Empty drawn rectangles that look like input boxes.
        text_rects = [pymupdf.Rect(w[:4]) for w in words]
        for d in page.get_drawings():
            for item in d["items"]:
                if item[0] != "re":
                    continue
                r = pymupdf.Rect(item[1])
                if r.is_empty or any(r.intersects(t) for t in text_rects):
                    continue
                if 8 <= r.width <= 20 and 8 <= r.height <= 20 and abs(r.width - r.height) < 3:
                    ftype, name = pymupdf.PDF_WIDGET_TYPE_CHECKBOX, "check"
                elif r.width > 60 and 12 <= r.height <= 40:
                    ftype, name = pymupdf.PDF_WIDGET_TYPE_TEXT, "text"
                else:
                    continue
                w = pymupdf.Widget()
                w.rect = r
                w.field_type = ftype
                w.field_name = f"{name}_{page.number + 1}_{added + 1}"
                if ftype == pymupdf.PDF_WIDGET_TYPE_TEXT:
                    w.text_fontsize = 0
                page.add_widget(w)
                added += 1
    return added


@tool("forms", "PDF Forms", "edit",
      "Fill in interactive forms, or turn a flat PDF into a fillable form (auto-detect fields, or place them yourself).",
      editor="forms", icon="form",
      options=[opt("mode", "What do you want to do?", "select", "fill",
                   [("fill", "Fill in a form"), ("create", "Create a fillable form")]),
               opt("flatten", "Flatten (make the filled values permanent, not editable)", "checkbox",
                   False, show_if={"mode": ["fill"]}),
               opt("detect", "Auto-detect fields (underscores, boxes, check squares)", "checkbox", True,
                   show_if={"mode": ["create"]})])
def forms(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    if opts.get("mode") == "create":
        added = detect_fields(doc) if as_bool(opts.get("detect", True)) else 0
        items = json.loads(opts.get("items") or "[]")
        apply_items(doc, items)
        added += len(items)
        if not added:
            raise ToolError("No fields were detected. Place fields on the page with the field tools.")
        dst = out_path(workdir, f"{stem(f)}-fillable.pdf")
        doc.save(dst, **SAVE)
        return Result(files=[dst], message=f"{added} field(s) created")

    values = json.loads(opts.get("values") or "{}")
    filled = 0
    for page in doc:
        for w in page.widgets():
            if w.field_name not in values:
                continue
            v = values[w.field_name]
            if w.field_type in (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON):
                w.field_value = w.on_state() if v in (True, "true", "on", w.on_state()) else "Off"
            else:
                w.field_value = str(v)
            w.update()
            filled += 1
    if as_bool(opts.get("flatten")):
        doc.bake(annots=True, widgets=True)
    dst = out_path(workdir, f"{stem(f)}-filled.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst], message=f"{filled} field(s) filled")


# ---------------------------------------------------------------------------
# Watermark, page numbers, rotate, crop
# ---------------------------------------------------------------------------

POSITIONS = [("center", "Center"), ("tile", "Tiled (mosaic)"), ("top-left", "Top left"),
             ("top-center", "Top center"), ("top-right", "Top right"), ("bottom-left", "Bottom left"),
             ("bottom-center", "Bottom center"), ("bottom-right", "Bottom right")]


def _anchor(rect, pos, w, h, margin):
    """Top-left corner of a w x h box placed at a named position."""
    x = {"left": rect.x0 + margin, "right": rect.x1 - margin - w}.get(
        pos.split("-")[-1], rect.x0 + (rect.width - w) / 2)
    vert = pos.split("-")[0]
    y = {"top": rect.y0 + margin, "bottom": rect.y1 - margin - h}.get(vert, rect.y0 + (rect.height - h) / 2)
    return x, y


@tool("watermark", "Add watermark", "edit",
      "Stamp text or an image over (or under) your pages, with any angle, transparency and position.",
      accept=".pdf", icon="stamp",
      options=[opt("kind", "Watermark type", "select", "text", [("text", "Text"), ("image", "Image")]),
               opt("text", "Text", "text", "CONFIDENTIAL", show_if={"kind": ["text"]}),
               opt("image", "Image", "file", None, accept=IMAGE_EXT, show_if={"kind": ["image"]}),
               opt("font", "Font", "select", "helv",
                   [("helv", "Sans"), ("times", "Serif"), ("courier", "Mono")], show_if={"kind": ["text"]}),
               opt("size", "Font size", "number", 48, show_if={"kind": ["text"]}),
               opt("bold", "Bold", "checkbox", True, show_if={"kind": ["text"]}),
               opt("color", "Color", "color", "#d32f2f", show_if={"kind": ["text"]}),
               opt("scale", "Image size (% of page width)", "number", 40, show_if={"kind": ["image"]}),
               opt("position", "Position", "select", "center", POSITIONS),
               opt("rotation", "Rotation (degrees)", "number", 45),
               opt("opacity", "Transparency", "select", "0.3",
                   [("1", "None"), ("0.75", "25%"), ("0.5", "50%"), ("0.3", "70%"), ("0.15", "85%")]),
               opt("layer", "Layer", "select", "over",
                   [("over", "Over the page content"), ("under", "Under the page content")]),
               PAGES_OPT])
def watermark(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    pages = parse_ranges(opts.get("pages"), doc.page_count)
    opacity = as_float(opts.get("opacity"), 0.3)
    angle = as_float(opts.get("rotation"), 45)
    pos = opts.get("position", "center")
    overlay = opts.get("layer", "over") != "under"

    if opts.get("kind") == "image":
        img_path = opts.get("image")
        if not img_path:
            raise ToolError("Choose an image for the watermark.")
        from PIL import Image
        im = Image.open(img_path).convert("RGBA")
        if angle:
            im = im.rotate(angle, expand=True, resample=Image.BICUBIC)
        alpha = im.split()[-1].point(lambda a: int(a * opacity))
        im.putalpha(alpha)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        stamp = buf.getvalue()
        ratio = im.height / im.width
        for p in pages:
            page = doc[p]
            r = page.rect
            w = r.width * as_float(opts.get("scale"), 40) / 100
            h = w * ratio
            for x, y in _placements(r, pos, w, h):
                page.insert_image(pymupdf.Rect(x, y, x + w, y + h) * page.derotation_matrix,
                                  stream=stamp, overlay=overlay, rotate=page.rotation)
    else:
        text = opts.get("text") or "CONFIDENTIAL"
        font = FONTS.get(opts.get("font"), "helv")
        if as_bool(opts.get("bold", True)):
            font = BOLD[font]
        size = as_float(opts.get("size"), 48)
        color = hex_to_rgb(opts.get("color"), (0.8, 0.1, 0.1))
        tw = pymupdf.get_text_length(text, fontname=font, fontsize=size)
        for p in pages:
            page = doc[p]
            r = page.rect
            for x, y in _placements(r, pos, tw, size):
                # Rotate around the text's own center.
                center = pymupdf.Point(x + tw / 2, y + size / 2) * page.derotation_matrix
                start = pymupdf.Point(x, y + size * 0.8) * page.derotation_matrix
                mat = pymupdf.Matrix(angle)  # positive = counter-clockwise, like the image watermark
                page.insert_text(start, text, fontsize=size, fontname=font, color=color,
                                 fill_opacity=opacity, stroke_opacity=opacity,
                                 morph=(center, mat), overlay=overlay)
    dst = out_path(workdir, f"{stem(f)}-watermarked.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst])


def _placements(rect, pos, w, h):
    if pos == "tile":
        step_x, step_y = w * 1.6 + 40, max(h * 4, 120)
        y = rect.y0 - h
        while y < rect.y1:
            x = rect.x0 - w / 2 + ((y // step_y) % 2) * step_x / 2
            while x < rect.x1:
                yield x, y
                x += step_x
            y += step_y
    else:
        yield _anchor(rect, pos, w, h, 36)


@tool("page-numbers", "Add page numbers", "edit",
      "Number your pages: choose position, format, starting number, font and size.",
      icon="numbers",
      options=[opt("position", "Position", "select", "bottom-center",
                   [p for p in POSITIONS if p[0] not in ("center", "tile")]),
               opt("format", "Format", "select", "{n}",
                   [("{n}", "1"), ("Page {n}", "Page 1"), ("{n} / {total}", "1 / 10"),
                    ("Page {n} of {total}", "Page 1 of 10"), ("- {n} -", "- 1 -")]),
               opt("custom", "Custom format (overrides above; use {n} and {total})", "text", ""),
               opt("start", "First number", "number", 1),
               opt("skip_first", "Don't number the first page (cover)", "checkbox", False),
               opt("mirror", "Mirror left/right on facing pages", "checkbox", False),
               opt("font", "Font", "select", "helv", [("helv", "Sans"), ("times", "Serif"), ("courier", "Mono")]),
               opt("size", "Font size", "number", 11),
               opt("color", "Color", "color", "#000000"),
               opt("margin", "Margin", "select", "28", [("16", "Small"), ("28", "Recommended"), ("48", "Big")]),
               PAGES_OPT])
def page_numbers(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    pages = parse_ranges(opts.get("pages"), doc.page_count)
    if as_bool(opts.get("skip_first")) and pages and pages[0] == 0:
        pages = pages[1:]
    fmt = opts.get("custom") or opts.get("format") or "{n}"
    start = as_int(opts.get("start"), 1)
    font = FONTS.get(opts.get("font"), "helv")
    size = as_float(opts.get("size"), 11)
    color = hex_to_rgb(opts.get("color"))
    margin = as_float(opts.get("margin"), 28)
    total = start + len(pages) - 1
    for i, p in enumerate(pages):
        page = doc[p]
        text = fmt.replace("{n}", str(start + i)).replace("{total}", str(total))
        pos = opts.get("position", "bottom-center")
        if as_bool(opts.get("mirror")) and (start + i) % 2 == 0:
            pos = pos.replace("right", "@").replace("left", "right").replace("@", "left")
        tw = pymupdf.get_text_length(text, fontname=font, fontsize=size)
        x, y = _anchor(page.rect, pos, tw, size, margin)
        page.insert_text(pymupdf.Point(x, y + size * 0.8) * page.derotation_matrix, text,
                         fontsize=size, fontname=font, color=color, rotate=page.rotation)
    dst = out_path(workdir, f"{stem(f)}-numbered.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst])


@tool("rotate", "Rotate PDF", "edit",
      "Rotate all pages, or only some, of one or more PDFs.",
      multiple=True, editor="select-pages", icon="rotate",
      options=[opt("angle", "Rotate by", "select", "90",
                   [("90", "90° clockwise"), ("180", "180°"), ("270", "90° counter-clockwise")]),
               opt("pages", "Pages (blank = all; with several files, applies to every file)", "text", ""),
               opt("only", "Only pages that are", "select", "all",
                   [("all", "Any orientation"), ("portrait", "Portrait"), ("landscape", "Landscape")])])
def rotate(files, opts, workdir):
    angle = as_int(opts.get("angle"), 90)
    outs = []
    for f in files:
        doc = _open(f)
        for p in parse_ranges(opts.get("pages"), doc.page_count):
            page = doc[p]
            landscape = page.rect.width > page.rect.height
            if opts.get("only") == "portrait" and landscape or opts.get("only") == "landscape" and not landscape:
                continue
            page.set_rotation((page.rotation + angle) % 360)
        dst = out_path(workdir, f"{stem(f)}-rotated.pdf")
        doc.save(dst, **SAVE)
        outs.append(dst)
    return Result(files=outs)


def _content_bbox(page):
    box = pymupdf.Rect()
    for item in page.get_bboxlog():
        r = pymupdf.Rect(item[1])
        if item[0] == "fill-path" and r.width >= page.rect.width * 0.98 and r.height >= page.rect.height * 0.98:
            continue  # full-page background
        if r.is_valid and not r.is_empty:
            box |= r
    return box


@tool("crop", "Crop PDF", "edit",
      "Trim page margins: draw the crop area, set margins, or auto-trim the white space.",
      editor="crop", icon="crop",
      options=[opt("mode", "Mode", "select", "auto",
                   [("auto", "Auto-trim white margins"), ("box", "Use the box I drew"),
                    ("margins", "Cut fixed margins")]),
               opt("padding", "Padding to keep (mm)", "number", 5, show_if={"mode": ["auto"]}),
               opt("top", "Top (mm)", "number", 10, show_if={"mode": ["margins"]}),
               opt("bottom", "Bottom (mm)", "number", 10, show_if={"mode": ["margins"]}),
               opt("left", "Left (mm)", "number", 10, show_if={"mode": ["margins"]}),
               opt("right", "Right (mm)", "number", 10, show_if={"mode": ["margins"]}),
               PAGES_OPT])
def crop(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    mm = 72 / 25.4
    mode = opts.get("mode", "auto")
    box = json.loads(opts.get("box") or "null")
    if mode == "box" and not box:
        raise ToolError("Draw the crop area on the page preview first.")
    for p in parse_ranges(opts.get("pages"), doc.page_count):
        page = doc[p]
        r = page.rect
        if mode == "auto":
            b = _content_bbox(page)
            if b.is_empty:
                continue
            pad = as_float(opts.get("padding"), 5) * mm
            target = pymupdf.Rect(b.x0 - pad, b.y0 - pad, b.x1 + pad, b.y1 + pad) & r
        elif mode == "box":
            target = pymupdf.Rect(r.x0 + box["x"] * r.width, r.y0 + box["y"] * r.height,
                                  r.x0 + (box["x"] + box["w"]) * r.width,
                                  r.y0 + (box["y"] + box["h"]) * r.height)
        else:
            target = pymupdf.Rect(r.x0 + as_float(opts.get("left"), 0) * mm,
                                  r.y0 + as_float(opts.get("top"), 0) * mm,
                                  r.x1 - as_float(opts.get("right"), 0) * mm,
                                  r.y1 - as_float(opts.get("bottom"), 0) * mm)
        if target.width < 10 or target.height < 10:
            raise ToolError(f"The crop area on page {p + 1} is too small.")
        # Crop box is expressed in unrotated coordinates, offset by the current crop box.
        t = target * page.derotation_matrix
        cb = page.cropbox
        page.set_cropbox(pymupdf.Rect(cb.x0 + t.x0, cb.y0 + t.y0, cb.x0 + t.x1, cb.y0 + t.y1)
                         & page.mediabox)
    dst = out_path(workdir, f"{stem(f)}-cropped.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst])
