"""Organize & optimize: merge, split, compress, reorder, remove/extract pages, repair."""

import json
import shutil
from pathlib import Path

import pymupdf

from .common import (ToolError, as_bool, as_int, find_ghostscript, out_path, parse_groups,
                     parse_ranges, run, stem, zip_outputs)
from .convert import _open
from .registry import Result, opt, tool

SAVE = dict(garbage=3, deflate=True)


def _fmt_size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024


@tool("merge", "Merge PDF", "organize",
      "Combine several PDFs into one document, in the order you choose (drag the files to reorder).",
      multiple=True, min_files=2, icon="merge",
      options=[opt("bookmarks", "Add a bookmark for each file", "checkbox", True)])
def merge(files, opts, workdir):
    out = pymupdf.open()
    toc = []
    for f in files:
        src = _open(f)
        start = out.page_count
        out.insert_pdf(src)
        if as_bool(opts.get("bookmarks", True)):
            toc.append([1, stem(f), start + 1])
            toc.extend([lvl + 1, title, pno + start] for lvl, title, pno, *_ in src.get_toc())
    if toc:
        out.set_toc(toc)
    dst = out_path(workdir, "merged.pdf")
    out.save(dst, **SAVE)
    return Result(files=[dst], message=f"{out.page_count} pages")


@tool("split", "Split PDF", "organize",
      "Split a PDF into several files: by page ranges, every N pages, or one file per page.",
      icon="split",
      options=[opt("mode", "Split mode", "select", "ranges",
                   [("ranges", "Custom ranges"), ("every", "Every N pages"), ("each", "Every page")]),
               opt("ranges", "Ranges (each comma group becomes a file)", "text", "1-3, 4-6",
                   show_if={"mode": ["ranges"]}),
               opt("n", "Pages per file", "number", 1, show_if={"mode": ["every"]}, min=1),
               opt("merge", "Merge all ranges into a single PDF", "checkbox", False,
                   show_if={"mode": ["ranges"]})])
def split(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    n_pages = doc.page_count
    mode = opts.get("mode", "ranges")
    if mode == "each":
        groups = [[i] for i in range(n_pages)]
    elif mode == "every":
        n = max(1, as_int(opts.get("n"), 1))
        groups = [list(range(i, min(i + n, n_pages))) for i in range(0, n_pages, n)]
    else:
        groups = parse_groups(opts.get("ranges"), n_pages)
        if not groups:
            raise ToolError("Enter at least one page range, e.g. 1-3, 4-6.")
        if as_bool(opts.get("merge")):
            groups = [[p for g in groups for p in g]]
    outs = []
    for g in groups:
        part = pymupdf.open()
        for p in g:
            part.insert_pdf(doc, from_page=p, to_page=p)
        label = f"{g[0] + 1}" if len(g) == 1 else f"{g[0] + 1}-{g[-1] + 1}"
        dst = out_path(workdir, f"{stem(f)}-{label}.pdf")
        part.save(dst, **SAVE)
        outs.append(dst)
    if len(outs) == 1:
        return Result(files=outs)
    return Result(files=[zip_outputs(outs, workdir, f"{stem(f)}-split.zip")],
                  message=f"{len(outs)} files")


COMPRESS_LEVELS = {
    # level: (image dpi target, jpeg quality, ghostscript preset)
    "extreme": (72, 40, "/screen"),
    "recommended": (120, 60, "/ebook"),
    "low": (200, 80, "/printer"),
}


@tool("compress", "Compress PDF", "organize",
      "Reduce file size by downsampling and recompressing images and cleaning up unused data.",
      multiple=True, icon="compress",
      options=[opt("level", "Compression level", "select", "recommended",
                   [("extreme", "Extreme - smallest file, lower quality"),
                    ("recommended", "Recommended - good quality, good compression"),
                    ("low", "Low - high quality, less compression")]),
               opt("grayscale", "Convert images to grayscale", "checkbox", False)])
def compress(files, opts, workdir):
    dpi, quality, gs_preset = COMPRESS_LEVELS.get(opts.get("level"), COMPRESS_LEVELS["recommended"])
    outs, notes = [], []
    for f in files:
        before = Path(f).stat().st_size
        doc = _open(f)
        doc.rewrite_images(dpi_threshold=dpi + 10, dpi_target=dpi, quality=quality,
                           set_to_gray=as_bool(opts.get("grayscale")))
        try:
            doc.subset_fonts()
        except Exception:
            pass
        dst = out_path(workdir, f"{stem(f)}-compressed.pdf")
        doc.save(dst, garbage=4, deflate=True, deflate_images=True, deflate_fonts=True,
                 clean=True, use_objstms=1)
        # Ghostscript sometimes does better (e.g. on vector-heavy or badly built files).
        gs = find_ghostscript()
        if gs:
            alt = dst.with_name(dst.stem + "-gs.pdf")
            try:
                gray = ["-sColorConversionStrategy=Gray", "-dProcessColorModel=/DeviceGray"] \
                    if as_bool(opts.get("grayscale")) else []
                run([gs, "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.5", f"-dPDFSETTINGS={gs_preset}",
                     "-dNOPAUSE", "-dQUIET", "-dBATCH", *gray, f"-sOutputFile={alt}", str(f)], timeout=600)
                if alt.stat().st_size < dst.stat().st_size:
                    shutil.move(alt, dst)
            except ToolError:
                pass
            finally:
                alt.unlink(missing_ok=True)
        after = dst.stat().st_size
        if after >= before:
            shutil.copy(f, dst)
            after = before
            notes.append(f"{Path(f).name}: already optimized, kept the original")
        else:
            notes.append(f"{Path(f).name}: {_fmt_size(before)} → {_fmt_size(after)} "
                         f"(-{100 - after * 100 // before}%)")
        outs.append(dst)
    return Result(files=outs, message="; ".join(notes))


@tool("organize", "Organize pages", "organize",
      "Reorder pages by drag and drop, rotate or delete them, insert blank pages, and add pages from other PDFs.",
      multiple=True, editor="organize", icon="grid")
def organize(files, opts, workdir):
    """opts['layout'] is JSON: [{"file": 0, "page": 3, "rotate": 90} | {"blank": true}, ...]."""
    try:
        layout = json.loads(opts.get("layout") or "[]")
    except json.JSONDecodeError:
        raise ToolError("Invalid page layout.")
    docs = [_open(f) for f in files]
    if not layout:
        layout = [{"file": 0, "page": i} for i in range(docs[0].page_count)]
    out = pymupdf.open()
    for item in layout:
        if item.get("blank"):
            ref = out[-1].rect if out.page_count else docs[0][0].rect
            out.new_page(width=ref.width, height=ref.height)
            continue
        src = docs[int(item.get("file", 0))]
        p = int(item["page"])
        out.insert_pdf(src, from_page=p, to_page=p)
        rot = int(item.get("rotate", 0)) % 360
        if rot:
            pg = out[-1]
            pg.set_rotation((pg.rotation + rot) % 360)
    if out.page_count == 0:
        raise ToolError("You removed every page; at least one must remain.")
    dst = out_path(workdir, f"{stem(files[0])}-organized.pdf")
    out.save(dst, **SAVE)
    return Result(files=[dst], message=f"{out.page_count} pages")


@tool("remove-pages", "Remove pages", "organize",
      "Delete the pages you don't need. Click thumbnails to select them, or type page numbers.",
      editor="select-pages", icon="trash",
      options=[opt("pages", "Pages to remove (e.g. 2, 5-7)", "text", "")])
def remove_pages(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    drop = set(parse_ranges(opts.get("pages"), doc.page_count)) if opts.get("pages") else set()
    if not drop:
        raise ToolError("Choose at least one page to remove.")
    if len(drop) >= doc.page_count:
        raise ToolError("You can't remove every page.")
    doc.delete_pages(sorted(drop))
    dst = out_path(workdir, f"{stem(f)}-removed.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst], message=f"Removed {len(drop)} page(s); {doc.page_count} left")


@tool("extract-pages", "Extract pages", "organize",
      "Pick pages and save them as a new PDF (or as one PDF per page).",
      editor="select-pages", icon="extract",
      options=[opt("pages", "Pages to extract (e.g. 1, 3-5)", "text", ""),
               opt("separate", "Save each page as its own PDF", "checkbox", False)])
def extract_pages(files, opts, workdir):
    f = files[0]
    doc = _open(f)
    pages = parse_ranges(opts.get("pages"), doc.page_count) if opts.get("pages") else []
    if not pages:
        raise ToolError("Choose at least one page to extract.")
    if as_bool(opts.get("separate")):
        outs = []
        for p in pages:
            part = pymupdf.open()
            part.insert_pdf(doc, from_page=p, to_page=p)
            dst = out_path(workdir, f"{stem(f)}-page-{p + 1}.pdf")
            part.save(dst, **SAVE)
            outs.append(dst)
        if len(outs) == 1:
            return Result(files=outs)
        return Result(files=[zip_outputs(outs, workdir, f"{stem(f)}-pages.zip")])
    doc.select(pages)
    dst = out_path(workdir, f"{stem(f)}-extracted.pdf")
    doc.save(dst, **SAVE)
    return Result(files=[dst], message=f"{len(pages)} page(s)")


@tool("repair", "Repair PDF", "organize",
      "Try to recover a damaged or corrupt PDF by rebuilding its internal structure.",
      multiple=True, icon="repair")
def repair(files, opts, workdir):
    import pikepdf
    outs, notes = [], []
    for f in files:
        dst = out_path(workdir, f"{stem(f)}-repaired.pdf")
        try:
            # qpdf (via pikepdf) reconstructs broken cross-reference tables and streams.
            with pikepdf.open(f, attempt_recovery=True) as pdf:
                pdf.save(dst, fix_metadata_version=True, object_stream_mode=pikepdf.ObjectStreamMode.generate)
            check = pymupdf.open(dst)
            n = check.page_count
            check.close()
            notes.append(f"{Path(f).name}: rebuilt, {n} pages")
        except Exception:
            try:
                # MuPDF has its own, more aggressive recovery.
                doc = pymupdf.open(f)
                doc.save(dst, garbage=4, deflate=True, clean=True)
                notes.append(f"{Path(f).name}: recovered {doc.page_count} pages")
            except Exception as e:
                gs = find_ghostscript()
                if not gs:
                    raise ToolError(f"{Path(f).name} is too damaged to recover ({e}).")
                run([gs, "-o", str(dst), "-sDEVICE=pdfwrite", "-dPDFSETTINGS=/prepress", str(f)])
                notes.append(f"{Path(f).name}: re-rendered with Ghostscript")
        outs.append(dst)
    return Result(files=outs, message="; ".join(notes))
