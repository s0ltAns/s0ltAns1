# PyInstaller spec for the PDF Studio desktop app.
# Build from the repository root:  pyinstaller packaging/windows/pdfstudio.spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

ROOT = Path(SPECPATH).parents[1]

datas = [(str(ROOT / "pdfstudio" / "templates"), "pdfstudio/templates"),
         (str(ROOT / "pdfstudio" / "static"), "pdfstudio/static")]
binaries, hiddenimports = [], []
# Packages with data files, native libraries or lazily imported modules PyInstaller can't see.
for pkg in ("pymupdf", "pymupdf4llm", "pdf2docx", "pikepdf", "pillow_heif", "docx", "pptx", "webview"):
    d, b, h = collect_all(pkg)
    datas, binaries, hiddenimports = datas + d, binaries + b, hiddenimports + h
datas += collect_data_files("anthropic")
hiddenimports += ["pdfstudio.engine." + m for m in ("ai", "convert", "edit", "images", "organize", "security")]

a = Analysis([str(ROOT / "packaging" / "windows" / "launcher.py")],
             pathex=[str(ROOT)], datas=datas, binaries=binaries, hiddenimports=hiddenimports,
             excludes=["tkinter", "matplotlib", "IPython", "pytest", "playwright"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="PDFStudio",
          icon=str(ROOT / "packaging" / "windows" / "pdfstudio.ico"),
          console=False)  # a real windowed app: no black console window
coll = COLLECT(exe, a.binaries, a.datas, name="PDFStudio")
