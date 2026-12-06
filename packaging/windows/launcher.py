"""Entry point PyInstaller freezes into PDFStudio.exe."""

import multiprocessing

from pdfstudio.desktop import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
