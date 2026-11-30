# PyInstaller's recipe for the app: the editor with Python inside (packaging/build.py runs it, after making the icons).
import re
import sys
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

REPO = Path(SPECPATH).parent
SRC = REPO / "src"
BUILD = REPO / "build" / "app"
VERSION = re.search(r'__version__ = "(.+?)"', (SRC / "cv_editor" / "__init__.py").read_text(encoding="utf-8")).group(1)
NAME = "cv-editor" if sys.platform == "linux" else "CV Editor"

# the editor's own files, the example CV, and the licences of what the app brings (see THIRD-PARTY-NOTICES.md)
datas = [(str(SRC / "editor.html"), "."), (str(SRC / "web"), "web"), (str(SRC / "styles"), "styles"),
         (str(SRC / "fonts"), "fonts"), (str(REPO / "examples" / "example-cv.json"), "examples"),
         (str(REPO / "LICENSE"), "."), (str(REPO / "THIRD-PARTY-NOTICES.md"), "."),
         (str(BUILD / "Python-LICENSE.txt"), ".")]
try:
    datas += copy_metadata("pillow")   # with the licences of Pillow and of the libraries it brings
except Exception:
    pass                               # built without Pillow: the editor works without it

a = Analysis([str(SRC / "editor.py")], pathex=[str(SRC)], datas=datas, excludes=["tkinter", "_tkinter"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name=NAME, console=False,
          icon={"darwin": str(BUILD / "icon.icns"), "win32": str(BUILD / "icon.ico")}.get(sys.platform),  # Linux: in the AppImage
          version=str(BUILD / "version.txt") if sys.platform == "win32" else None)
coll = COLLECT(exe, a.binaries, a.datas, name=NAME)
if sys.platform == "darwin":
    app = BUNDLE(coll, name=f"{NAME}.app", icon=str(BUILD / "icon.icns"), version=VERSION,
                 bundle_identifier="io.github.elisabetta115.cv-editor",
                 info_plist={
                     "CFBundleShortVersionString": VERSION,
                     "NSHumanReadableCopyright": "Copyright (c) Elisabetta Russo. MIT licence.",
                     # no icon in the Dock: the app starts the editor and ends at once (see editor.py)
                     "LSUIElement": True,
                     "NSDocumentsFolderUsageDescription": "CV Editor keeps your CVs in Documents, in the CV Editor folder.",
                 })
