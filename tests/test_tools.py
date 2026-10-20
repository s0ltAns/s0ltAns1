"""Smoke tests: run every tool on generated sample files.

Run with:  python -m pytest tests -q
Tools that need software that isn't installed (LibreOffice, Tesseract, ...) or a Claude API key are skipped.
"""

import io
import json
import os
import zipfile
from pathlib import Path

import pymupdf
import pytest
from PIL import Image, ImageDraw

from pdfstudio import engine
from pdfstudio.engine import common

TEXT = ("Quarterly report. Revenue grew 12% to $4.2 million in Q3. Contact jane.doe@example.com "
        "or call +1 555 123 4567 for details. The board approved the new budget on 2024-05-01.")


def make_pdf(path, extra="", pages=3):
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_textbox(pymupdf.Rect(72, 72, 520, 300), f"Page {i + 1}. {TEXT} {extra}", fontsize=12)
        # a simple table
        y = 340
        for r, row in enumerate([["Item", "Qty", "Price"], ["Apples", "3", "1.50"], ["Pears", "10", "2.25"]]):
            for c, cell in enumerate(row):
                rect = pymupdf.Rect(72 + c * 120, y + r * 22, 192 + c * 120, y + 22 + r * 22)
                page.draw_rect(rect, color=(0, 0, 0), width=0.8)
                page.insert_text((rect.x0 + 4, rect.y1 - 6), cell, fontsize=10)
        page.insert_text((72, 470), "Name: ______________________", fontsize=11)
        img = Image.new("RGB", (400, 300), (30, 120, 200))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=95)
        page.insert_image(pymupdf.Rect(72, 500, 272, 650), stream=buf.getvalue())
    doc.save(path)
    return path


@pytest.fixture(scope="session")
def samples(tmp_path_factory):
    d = tmp_path_factory.mktemp("samples")
    s = {"pdf": make_pdf(d / "report.pdf"), "pdf2": make_pdf(d / "report-v2.pdf", extra="Profit doubled.")}
    im = Image.new("RGB", (1200, 1600), (90, 90, 90))  # "photo" of paper on a dark table
    ImageDraw.Draw(im).rectangle((150, 150, 1050, 1450), fill=(235, 232, 225))
    ImageDraw.Draw(im).text((250, 300), "Hello scanned world", fill=(20, 20, 20))
    im.save(d / "photo.jpg")
    s["jpg"] = d / "photo.jpg"
    Image.new("RGBA", (300, 200), (255, 0, 0, 128)).save(d / "logo.png")
    s["png"] = d / "logo.png"
    (d / "page.html").write_text("<h1>Hello HTML</h1><p>Converted locally.</p>")
    s["html"] = d / "page.html"
    from docx import Document
    docx = Document()
    docx.add_heading("Word file", 1)
    docx.add_paragraph("Converted by LibreOffice.")
    docx.save(d / "letter.docx")
    s["docx"] = d / "letter.docx"
    # A scanned page: text rendered to an image only
    scan = pymupdf.open()
    pg = scan.new_page()
    pix = pymupdf.open(s["pdf"])[0].get_pixmap(dpi=200)
    pg.insert_image(pg.rect, pixmap=pix)
    scan.save(d / "scanned.pdf")
    s["scanned"] = d / "scanned.pdf"
    return s


def run(tool_id, files, workdir, **opts):
    out = workdir / tool_id
    out.mkdir(exist_ok=True)
    res = engine.TOOLS[tool_id]["fn"]([Path(f) for f in files], {k: v for k, v in opts.items()}, out)
    for f in res.files:
        assert Path(f).exists() and Path(f).stat().st_size > 0, f
    return res


def pdf_text(path):
    return "".join(p.get_text() for p in pymupdf.open(path))


def needs(program):
    finder = {"LibreOffice": common.find_soffice, "Ghostscript": common.find_ghostscript,
              "Tesseract": common.find_tesseract, "Chrome": common.find_chrome}[program]
    return pytest.mark.skipif(not finder(), reason=f"{program} not installed")


# --- convert ---------------------------------------------------------------

def test_pdf_to_word(samples, tmp_path):
    from docx import Document
    res = run("pdf-to-word", [samples["pdf"]], tmp_path)
    assert "Quarterly report" in "\n".join(p.text for p in Document(res.files[0]).paragraphs) + \
        "".join(c.text for t in Document(res.files[0]).tables for r in t.rows for c in r.cells)


def test_pdf_to_excel(samples, tmp_path):
    from openpyxl import load_workbook
    res = run("pdf-to-excel", [samples["pdf"]], tmp_path, mode="tables")
    ws = load_workbook(res.files[0]).worksheets[0]
    values = [c.value for row in ws.iter_rows() for c in row]
    assert "Apples" in values and 10 in values


def test_pdf_to_powerpoint(samples, tmp_path):
    from pptx import Presentation
    res = run("pdf-to-powerpoint", [samples["pdf"]], tmp_path, dpi="100")
    assert len(Presentation(res.files[0]).slides) == 3


@needs("LibreOffice")
def test_office_to_pdf(samples, tmp_path):
    res = run("office-to-pdf", [samples["docx"]], tmp_path)
    assert "Word file" in pdf_text(res.files[0])


def test_pdf_to_jpg(samples, tmp_path):
    res = run("pdf-to-jpg", [samples["pdf"]], tmp_path, mode="pages", format="jpg", dpi="72", pages="")
    assert len(zipfile.ZipFile(res.files[0]).namelist()) == 3
    res = run("pdf-to-jpg", [samples["pdf"]], tmp_path, mode="extract")
    assert res.files


def test_image_to_pdf(samples, tmp_path):
    res = run("image-to-pdf", [samples["jpg"], samples["png"]], tmp_path, page_size="a4", orientation="auto", margin="18")
    assert pymupdf.open(res.files[0]).page_count == 2


@needs("Chrome")
def test_html_to_pdf(samples, tmp_path):
    res = run("html-to-pdf", [samples["html"]], tmp_path, page_size="A4")
    assert "Hello HTML" in pdf_text(res.files[0])


@needs("Ghostscript")
def test_pdf_to_pdfa(samples, tmp_path):
    res = run("pdf-to-pdfa", [samples["pdf"]], tmp_path, level="2")
    assert b"pdfaid" in Path(res.files[0]).read_bytes()


def test_pdf_to_markdown(samples, tmp_path):
    res = run("pdf-to-markdown", [samples["pdf"]], tmp_path)
    assert "Quarterly report" in res.text


# --- organize --------------------------------------------------------------

def test_merge(samples, tmp_path):
    res = run("merge", [samples["pdf"], samples["pdf2"]], tmp_path, bookmarks="true")
    doc = pymupdf.open(res.files[0])
    assert doc.page_count == 6 and len(doc.get_toc()) == 2


def test_split(samples, tmp_path):
    res = run("split", [samples["pdf"]], tmp_path, mode="ranges", ranges="1, 2-3")
    assert len(zipfile.ZipFile(res.files[0]).namelist()) == 2
    res = run("split", [samples["pdf"]], tmp_path, mode="each")
    assert len(zipfile.ZipFile(res.files[0]).namelist()) == 3


def test_compress(samples, tmp_path):
    res = run("compress", [samples["pdf"]], tmp_path, level="extreme")
    assert Path(res.files[0]).stat().st_size <= Path(samples["pdf"]).stat().st_size


def test_organize(samples, tmp_path):
    layout = [{"file": 0, "page": 2, "rotate": 90}, {"blank": True}, {"file": 0, "page": 0}]
    res = run("organize", [samples["pdf"]], tmp_path, layout=json.dumps(layout))
    doc = pymupdf.open(res.files[0])
    assert doc.page_count == 3 and doc[0].rotation == 90 and "Page 3" in doc[0].get_text()


def test_remove_and_extract(samples, tmp_path):
    assert pymupdf.open(run("remove-pages", [samples["pdf"]], tmp_path, pages="2").files[0]).page_count == 2
    assert pymupdf.open(run("extract-pages", [samples["pdf"]], tmp_path, pages="1,3").files[0]).page_count == 2


def test_repair(samples, tmp_path):
    broken = tmp_path / "broken.pdf"
    data = Path(samples["pdf"]).read_bytes()
    broken.write_bytes(data[: data.rfind(b"xref")])  # chop off the cross-reference table
    res = run("repair", [broken], tmp_path)
    assert pymupdf.open(res.files[0]).page_count == 3


# --- edit ------------------------------------------------------------------

def test_edit(samples, tmp_path):
    items = [
        {"type": "text", "page": 0, "x": .1, "y": .05, "w": .5, "h": .05, "text": "ADDED TEXT", "size": 14, "color": "#ff0000"},
        {"type": "rect", "page": 0, "x": .5, "y": .5, "w": .2, "h": .1, "color": "#0000ff", "width": 2},
        {"type": "draw", "page": 1, "points": [[.1, .1], [.2, .2], [.3, .1]], "color": "#00aa00", "width": 3},
        {"type": "highlight", "page": 0, "x": .1, "y": .1, "w": .3, "h": .03},
        {"type": "replace", "page": 2, "x": 72 / 595, "y": 70 / 842, "w": .6, "h": .03, "text": "REPLACED", "size": 12},
        {"type": "image", "page": 0, "x": .6, "y": .8, "w": .2, "h": .1,
         "src": "data:image/png;base64," + __import__("base64").b64encode(Path(samples["png"]).read_bytes()).decode()},
    ]
    res = run("edit", [samples["pdf"]], tmp_path, items=json.dumps(items))
    doc = pymupdf.open(res.files[0])
    assert "ADDED TEXT" in doc[0].get_text() and "REPLACED" in doc[2].get_text()


def test_forms(samples, tmp_path):
    res = run("forms", [samples["pdf"]], tmp_path, mode="create", detect="true")
    fillable = res.files[0]
    names = [w.field_name for p in pymupdf.open(fillable) for w in p.widgets()]
    assert names
    res = run("forms", [fillable], tmp_path, mode="fill", values=json.dumps({names[0]: "Sultan"}), flatten="true")
    assert "Sultan" in pdf_text(res.files[0])


def test_watermark(samples, tmp_path):
    res = run("watermark", [samples["pdf"]], tmp_path, kind="text", text="DRAFT", position="tile", rotation="30",
              opacity="0.3", size="40", color="#ff0000", layer="over", font="helv", bold="true")
    assert "DRAFT" in pdf_text(res.files[0])
    res = run("watermark", [samples["pdf"]], tmp_path, kind="image", image=str(samples["png"]), position="center",
              rotation="0", opacity="0.5", scale="30")


def test_page_numbers(samples, tmp_path):
    res = run("page-numbers", [samples["pdf"]], tmp_path, format="Page {n} of {total}", position="bottom-right", start="1")
    assert "Page 3 of 3" in pdf_text(res.files[0])


def test_rotate(samples, tmp_path):
    res = run("rotate", [samples["pdf"]], tmp_path, angle="90", pages="1")
    doc = pymupdf.open(res.files[0])
    assert doc[0].rotation == 90 and doc[1].rotation == 0


def test_crop(samples, tmp_path):
    res = run("crop", [samples["pdf"]], tmp_path, mode="auto", padding="5")
    assert pymupdf.open(res.files[0])[0].rect.width < 595
    res = run("crop", [samples["pdf"]], tmp_path, mode="margins", top="20", bottom="20", left="20", right="20")
    assert abs(pymupdf.open(res.files[0])[0].rect.width - (595 - 2 * 20 * 72 / 25.4)) < 1


# --- security --------------------------------------------------------------

def test_sign(samples, tmp_path):
    import base64
    sig = "data:image/png;base64," + base64.b64encode(Path(samples["png"]).read_bytes()).decode()
    items = [{"type": "signature", "page": 0, "x": .6, "y": .85, "w": .25, "h": .06, "src": sig},
             {"type": "text", "page": 0, "x": .6, "y": .92, "w": .25, "h": .03, "text": "2024-01-01", "size": 10}]
    res = run("sign", [samples["pdf"]], tmp_path, items=json.dumps(items), name="Sultan", audit="true")
    doc = pymupdf.open(res.files[0])
    assert doc.page_count == 4 and "audit trail" in doc[-1].get_text()


def test_protect_unlock(samples, tmp_path):
    res = run("protect", [samples["pdf"]], tmp_path, password="s3cret", confirm="s3cret", allow_print="true")
    assert pymupdf.open(res.files[0]).needs_pass
    with pytest.raises(common.ToolError):
        run("unlock", [res.files[0]], tmp_path, password="wrong")
    res2 = run("unlock", [res.files[0]], tmp_path, password="s3cret")
    assert not pymupdf.open(res2.files[0]).needs_pass


def test_redact(samples, tmp_path):
    res = run("redact", [samples["pdf"]], tmp_path, terms="Revenue", presets=["emails", "phones"], metadata="true")
    text = pdf_text(res.files[0])
    assert "Revenue" not in text and "jane.doe@example.com" not in text and "555" not in text
    assert "Quarterly" in text


def test_compare(samples, tmp_path):
    res = run("compare", [samples["pdf"], samples["pdf2"]], tmp_path, mode="text")
    assert "Profit" in res.html
    res = run("compare", [samples["pdf"], samples["pdf2"]], tmp_path, mode="visual")
    assert "page" in res.message.lower()


# --- AI & scanning ---------------------------------------------------------

@needs("Tesseract")
def test_ocr(samples, tmp_path):
    res = run("ocr", [samples["scanned"]], tmp_path, lang="eng", dpi="200", skip_text="true")
    assert "Quarterly" in pdf_text(res.files[0])


def test_scan(samples, tmp_path):
    res = run("scan", [samples["jpg"]], tmp_path, enhance="document", page_size="a4")
    assert pymupdf.open(res.files[0]).page_count == 1


def test_summarize_offline(samples, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(engine.config, "PATH", tmp_path / "none.json")
    res = run("summarize", [samples["pdf"]], tmp_path, length="short", pdf="true")
    assert "Key sentences" in res.text and len(res.files) == 2


@pytest.mark.skipif(not os.environ.get("ANTHROPIC_API_KEY"), reason="no Claude API key")
def test_translate(samples, tmp_path):
    res = run("translate", [samples["pdf"]], tmp_path, target="French", pages="1")
    assert "trimestriel" in pdf_text(res.files[0]).lower()


# --- images ----------------------------------------------------------------

@pytest.mark.parametrize("tool_id,opts", [
    ("img-compress", {"quality": "55"}),
    ("img-resize", {"mode": "percent", "percent": "50"}),
    ("img-convert", {"format": "webp"}),
    ("img-rotate", {"angle": "90", "flip": "h"}),
    ("img-crop", {"ratio": "1:1"}),
])
def test_images(samples, tmp_path, tool_id, opts):
    res = run(tool_id, [samples["jpg"], samples["png"]], tmp_path, **opts)
    assert res.files
