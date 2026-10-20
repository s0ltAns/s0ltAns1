"""Bulk image tools (the iLoveIMG side): compress, resize, convert, rotate, crop."""

from pathlib import Path

from .common import ToolError, as_bool, as_float, as_int, out_path, stem, zip_outputs
from .convert import IMAGE_EXT
from .registry import Result, opt, tool

FORMATS = {"jpg": ("JPEG", "jpg"), "png": ("PNG", "png"), "webp": ("WEBP", "webp"),
           "gif": ("GIF", "gif"), "bmp": ("BMP", "bmp"), "tiff": ("TIFF", "tif")}


def _load(path):
    from PIL import Image, ImageOps
    try:
        im = Image.open(path)
        return ImageOps.exif_transpose(im)
    except Exception:
        raise ToolError(f"{Path(path).name} is not a readable image.")


def _save(im, src, workdir, fmt=None, quality=90, suffix=""):
    fmt = fmt or (Path(src).suffix.lower().lstrip(".").replace("jpeg", "jpg").replace("tif", "tiff"))
    pil_fmt, ext = FORMATS.get(fmt, ("PNG", "png"))
    if pil_fmt in ("JPEG", "BMP") and im.mode not in ("RGB", "L"):
        from PIL import Image
        bg = Image.new("RGB", im.size, "white")
        bg.paste(im, mask=im.convert("RGBA").split()[-1])
        im = bg
    dst = out_path(workdir, f"{stem(src)}{suffix}.{ext}")
    kw = {}
    if pil_fmt in ("JPEG", "WEBP"):
        kw = {"quality": quality, "optimize": True}
        if pil_fmt == "JPEG":
            kw["progressive"] = True
    elif pil_fmt == "PNG":
        kw = {"optimize": True}
    im.save(dst, pil_fmt, **kw)
    return dst


def _bundle(outs, workdir, name, message=""):
    if len(outs) == 1:
        return Result(files=outs, message=message)
    return Result(files=[zip_outputs(outs, workdir, name)], message=message)


@tool("img-compress", "Compress images", "image",
      "Shrink JPG, PNG, WebP and GIF files in bulk while keeping them looking good.",
      accept=IMAGE_EXT, multiple=True, icon="compress",
      options=[opt("quality", "Quality", "select", "75",
                   [("85", "High (bigger files)"), ("75", "Recommended"), ("55", "Small files")]),
               opt("max_side", "Also limit the longest side to (px, 0 = keep)", "number", 0)])
def img_compress(files, opts, workdir):
    q = as_int(opts.get("quality"), 75)
    limit = as_int(opts.get("max_side"), 0)
    outs, before, after = [], 0, 0
    for f in files:
        im = _load(f)
        if limit:
            im.thumbnail((limit, limit))
        fmt = Path(f).suffix.lower().lstrip(".")
        if fmt == "png" and im.mode in ("RGBA", "P", "RGB"):
            # Quantizing to a palette is what makes PNGs small.
            im = im.convert("RGBA").quantize(colors=256 if q >= 75 else 128, method=2)
        dst = _save(im, f, workdir, quality=q, suffix="-compressed")
        b, a = Path(f).stat().st_size, dst.stat().st_size
        if a >= b:
            dst.write_bytes(Path(f).read_bytes())
            a = b
        before, after = before + b, after + a
        outs.append(dst)
    pct = 100 - after * 100 // max(before, 1)
    return _bundle(outs, workdir, "compressed-images.zip", f"Saved {pct}% ({before // 1024} KB → {after // 1024} KB)")


@tool("img-resize", "Resize images", "image",
      "Resize many images at once by pixels or percentage.",
      accept=IMAGE_EXT, multiple=True, icon="resize",
      options=[opt("mode", "Resize by", "select", "percent", [("percent", "Percentage"), ("pixels", "Pixels")]),
               opt("percent", "Percent", "number", 50, show_if={"mode": ["percent"]}),
               opt("width", "Width (px)", "number", 1280, show_if={"mode": ["pixels"]}),
               opt("height", "Height (px)", "number", 0, show_if={"mode": ["pixels"]},
                   help="Leave 0 to keep the aspect ratio."),
               opt("keep", "Keep aspect ratio", "checkbox", True, show_if={"mode": ["pixels"]}),
               opt("no_enlarge", "Don't enlarge smaller images", "checkbox", True)])
def img_resize(files, opts, workdir):
    from PIL import Image
    outs = []
    for f in files:
        im = _load(f)
        w, h = im.size
        if opts.get("mode") == "pixels":
            tw, th = as_int(opts.get("width"), 0), as_int(opts.get("height"), 0)
            if not tw and not th:
                raise ToolError("Enter a width or a height.")
            if as_bool(opts.get("keep", True)) or not (tw and th):
                scale = min(tw / w if tw else 1e9, th / h if th else 1e9)
                tw, th = round(w * scale), round(h * scale)
        else:
            p = as_float(opts.get("percent"), 50) / 100
            tw, th = round(w * p), round(h * p)
        if as_bool(opts.get("no_enlarge", True)) and (tw > w or th > h):
            tw, th = w, h
        im = im.resize((max(tw, 1), max(th, 1)), Image.LANCZOS)
        outs.append(_save(im, f, workdir, suffix=f"-{tw}x{th}"))
    return _bundle(outs, workdir, "resized-images.zip")


@tool("img-convert", "Convert images", "image",
      "Convert images between JPG, PNG, WebP, GIF, BMP and TIFF (HEIC from iPhone too, if supported).",
      accept=IMAGE_EXT, multiple=True, icon="image",
      options=[opt("format", "Convert to", "select", "jpg", [(k, k.upper()) for k in FORMATS]),
               opt("quality", "Quality (JPG/WebP)", "number", 90)])
def img_convert(files, opts, workdir):
    outs = [_save(_load(f), f, workdir, fmt=opts.get("format", "jpg"),
                  quality=as_int(opts.get("quality"), 90)) for f in files]
    return _bundle(outs, workdir, "converted-images.zip")


@tool("img-rotate", "Rotate images", "image",
      "Rotate or flip many images at once.",
      accept=IMAGE_EXT, multiple=True, icon="rotate",
      options=[opt("angle", "Rotate", "select", "90",
                   [("0", "Don't rotate"), ("90", "90° clockwise"), ("180", "180°"), ("270", "90° counter-clockwise")]),
               opt("flip", "Flip", "select", "none",
                   [("none", "No flip"), ("h", "Horizontal (mirror)"), ("v", "Vertical")])])
def img_rotate(files, opts, workdir):
    from PIL import ImageOps
    outs = []
    for f in files:
        im = _load(f)
        angle = as_int(opts.get("angle"), 90)
        if angle:
            im = im.rotate(-angle, expand=True)
        if opts.get("flip") == "h":
            im = ImageOps.mirror(im)
        elif opts.get("flip") == "v":
            im = ImageOps.flip(im)
        outs.append(_save(im, f, workdir, suffix="-rotated"))
    return _bundle(outs, workdir, "rotated-images.zip")


@tool("img-crop", "Crop images", "image",
      "Crop images to an aspect ratio (centered) - handy for profile pictures, posts and thumbnails.",
      accept=IMAGE_EXT, multiple=True, icon="crop",
      options=[opt("ratio", "Aspect ratio", "select", "1:1",
                   ["1:1", "4:3", "3:2", "16:9", "9:16", "4:5", "A4"]),
               opt("anchor", "Keep", "select", "center",
                   [("center", "Center"), ("top", "Top / left"), ("bottom", "Bottom / right")])])
def img_crop(files, opts, workdir):
    ratio = opts.get("ratio", "1:1")
    rw, rh = (210, 297) if ratio == "A4" else map(float, ratio.split(":"))
    outs = []
    for f in files:
        im = _load(f)
        w, h = im.size
        target = rw / rh
        if w / h > target:
            nw, nh = round(h * target), h
        else:
            nw, nh = w, round(w / target)
        frac = {"center": 0.5, "top": 0.0, "bottom": 1.0}.get(opts.get("anchor"), 0.5)
        x0, y0 = round((w - nw) * frac), round((h - nh) * frac)
        outs.append(_save(im.crop((x0, y0, x0 + nw, y0 + nh)), f, workdir, suffix="-cropped"))
    return _bundle(outs, workdir, "cropped-images.zip")
