"""Where the CVs are kept (the workspace in use) and the folders of the project."""
import os
import re
import sys
from pathlib import Path


SRC = Path(__file__).resolve().parents[1]   # the src/ folder (this file is in src/cv_editor/); in the app, its copy
ROOT = SRC.parent
STYLES_DIR = SRC / "styles"
# the packaged app (see packaging/), with Python inside: the editor's files and the example CV are inside it
APP = bool(getattr(sys, "frozen", False))
EXAMPLE_CV = (SRC if APP else ROOT) / "examples" / "example-cv.json"


class Workspace:
    """Where the CVs are kept, with their PDFs and generated pages, and what belongs to that place.

        cvs_dir    cvs/<person>/              the CVs
        pdf_dir    PDF/<person>/<language>/   the PDFs built from the terminal
        html_dir   html/<person>/             the generated pages (in the project folder: src/html/, not kept in git)

    Without a folder it is the project folder; with one (the editor's --data or --demo, the app), that folder.
    html: another place for the generated pages (the app keeps them with what the computer may clean up).
    One workspace is in use at a time: workspace() gives it, use_workspace() changes it."""

    def __init__(self, folder=None, demo=False, html=None):
        if folder is None:
            self.cvs_dir, self.pdf_dir, self.html_dir = ROOT / "cvs", ROOT / "PDF", SRC / "html"
        else:
            folder = Path(folder).resolve()
            self.cvs_dir, self.pdf_dir, self.html_dir = folder / "cvs", folder / "PDF", folder / "html"
        if html is not None:
            self.html_dir = Path(html).resolve()
        self.demo = demo                                # the editor's demo: an empty temporary folder
        self.translator_memory = {} if demo else None   # the demo keeps a translator key in memory, not in a file
        self.photo_src = {}                             # CV name -> {photo file name -> path used in the HTML}


_workspace = Workspace()


def workspace():
    """The workspace in use."""
    return _workspace


def use_workspace(new):
    """Keeps the CVs, the PDFs and the generated pages in another place from now on (--data, --demo, the tests)."""
    global _workspace
    _workspace = new
    return new


def short_path(path):
    """A path in a message: from the project folder when it is inside it, in full otherwise."""
    path = Path(path)
    return path.relative_to(ROOT) if path.is_relative_to(ROOT) else path


# ---------------------------------------------------------------------
#  The app's folders: the CVs in Documents, the rest where each system keeps what apps can make again
# ---------------------------------------------------------------------
def app_workspace():
    """The workspace of the app: Documents/CV Editor/cvs/, and the generated pages in the cache folder."""
    return Workspace(documents_folder() / "CV Editor", html=cache_folder() / "html")


def documents_folder():
    """The user's Documents folder, where it really is: it may have been moved (into OneDrive, say) or, on Linux,
    have the name of the computer's language (Documenti...)."""
    if sys.platform == "win32":
        try:
            return _windows_documents()
        except (OSError, AttributeError, ValueError):
            pass
    elif sys.platform != "darwin":
        user_dirs = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
        try:
            found = re.search(r'^XDG_DOCUMENTS_DIR="(.+)"', user_dirs.read_text(encoding="utf-8"), re.M)
        except (OSError, UnicodeError):
            found = None
        if found:
            folder = Path(found.group(1).replace("$HOME", str(Path.home())))
            if folder.resolve() != Path.home().resolve():  # set to the home folder itself: no Documents folder
                return folder
    return Path.home() / "Documents"


def _windows_documents():
    import ctypes
    import uuid

    class GUID(ctypes.Structure):
        _fields_ = [("data1", ctypes.c_uint32), ("data2", ctypes.c_uint16), ("data3", ctypes.c_uint16),
                    ("data4", ctypes.c_ubyte * 8)]

    u = uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7")  # FOLDERID_Documents
    folder_id = GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))
    path = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None, ctypes.byref(path)) != 0:
        raise OSError("The Documents folder was not found.")
    try:
        return Path(path.value)
    finally:
        ctypes.windll.ole32.CoTaskMemFree(path)


def cache_folder():
    """Where the app keeps what it can make again (the generated pages) and its log."""
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "CV Editor"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "CV Editor"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "cv-editor"
