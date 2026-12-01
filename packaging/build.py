#!/usr/bin/env python3
"""Builds the app for the system of this computer: the editor with Python inside, nothing else to install.

    python3 -m pip install pyinstaller pillow
    python3 packaging/build.py

It makes, in dist/:
    Windows   CV-Editor-Windows-Setup.exe        an installer (needs Inno Setup: https://jrsoftware.org/isinfo.php)
    macOS     CV-Editor-Mac-AppleChip.dmg        for Macs with an Apple chip (built on one; on an Intel Mac: -Intel)
    Linux     CV-Editor-Linux-x86_64.AppImage    one file to double-click (downloads appimagetool the first time)

GitHub builds all of them, tries them (packaging/smoke_test.py) and, for a release, adds them to its downloads:
see .github/workflows/apps.yml.
"""
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import sysconfig
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PACKAGING = REPO / "packaging"
BUILD = REPO / "build" / "app"      # everything made on the way
DIST = REPO / "dist"                # the result
VERSION = re.search(r'__version__ = "(.+?)"',
                    (REPO / "src" / "cv_editor" / "__init__.py").read_text(encoding="utf-8")).group(1)
APPIMAGETOOL = "https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-{arch}.AppImage"
APPIMAGETOOL_SHA256 = {
    "x86_64": "ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0",
    "aarch64": "f0837e7448a0c1e4e650a93bb3e85802546e60654ef287576f46c71c126a9158",
}


def report(title, text):
    """An error that GitHub shows on the page of the build (and that can be read without signing in)."""
    if os.environ.get("GITHUB_ACTIONS"):
        text = text[-6000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::error title={title}::{text}", flush=True)


def run(*command, **kw):
    print("$", " ".join(map(str, command)), flush=True)
    r = subprocess.run([str(c) for c in command], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       errors="replace", **kw)
    print(r.stdout, flush=True)
    if r.returncode:
        report(f"{Path(str(command[0])).name} failed", "\n".join(r.stdout.splitlines()[-40:]))
        sys.exit(f"Failed: {command[0]}")
    return r.stdout


# ---------------------------------------------------------------------
#  What every system needs
# ---------------------------------------------------------------------
def icons():
    """The icons of the app, from icon.png (icon.svg drawn at 1024 x 1024)."""
    from PIL import Image
    icon = Image.open(PACKAGING / "icon.png")
    icon.save(BUILD / "icon.icns")                      # macOS: the whole drawing (macOS icons keep a margin)
    square = icon.crop((100, 100, 924, 924))            # Windows and Linux: the blue square only
    square.save(BUILD / "icon.ico", sizes=[(s, s) for s in (16, 20, 24, 32, 40, 48, 64, 128, 256)])
    square.resize((256, 256), Image.LANCZOS).save(BUILD / "cv-editor.png")


def python_licence():
    """Python's licence, which goes with every copy of Python: the app brings one."""
    for folder in (Path(sysconfig.get_paths()["stdlib"]), Path(sys.base_prefix)):
        if (folder / "LICENSE.txt").is_file():
            return shutil.copyfile(folder / "LICENSE.txt", BUILD / "Python-LICENSE.txt")
    (BUILD / "Python-LICENSE.txt").write_text(
        f"This app includes Python {platform.python_version()}, under the Python Software Foundation License:\n"
        "https://docs.python.org/3/license.html\n", encoding="utf-8")


def windows_version_file():
    """The details Windows shows for the program (its properties, the Task Manager)."""
    numbers = tuple(int(n) for n in re.findall(r"\d+", VERSION)[:3]) + (0,)
    strings = {"CompanyName": "Elisabetta Russo", "FileDescription": "CV Editor", "FileVersion": VERSION,
               "InternalName": "CV Editor", "LegalCopyright": "Copyright (c) Elisabetta Russo. MIT licence.",
               "OriginalFilename": "CV Editor.exe", "ProductName": "CV Editor", "ProductVersion": VERSION}
    (BUILD / "version.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1,
                    subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [{', '.join(f'StringStruct({k!r}, {v!r})' for k, v in strings.items())}])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""", encoding="utf-8")


def pyinstaller():
    """The editor and Python, in build/app/dist/ (see cv-editor.spec)."""
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
        "--distpath", BUILD / "dist", "--workpath", BUILD / "work", PACKAGING / "cv-editor.spec")


# ---------------------------------------------------------------------
#  One way of handing the app out per system
# ---------------------------------------------------------------------
def windows():
    iscc = shutil.which("iscc") or next((p for p in (Path(os.environ.get(v, "")) / "Inno Setup 6" / "ISCC.exe"
                                                    for v in ("ProgramFiles(x86)", "ProgramFiles")) if p.is_file()), None)
    if not iscc:
        sys.exit("Inno Setup is needed to make the installer: https://jrsoftware.org/isinfo.php")
    run(iscc, "/Q", f"/DVersion={VERSION}", f"/DAppDir={BUILD / 'dist' / 'CV Editor'}", f"/DIcon={BUILD / 'icon.ico'}",
        f"/DOutDir={DIST}", PACKAGING / "windows-installer.iss")
    return DIST / "CV-Editor-Windows-Setup.exe"


def mac():
    app = BUILD / "dist" / "CV Editor.app"
    # signed "ad hoc" as a whole (Macs with an Apple chip run nothing unsigned); not by a registered developer,
    # so macOS asks the first time (README, Quick start)
    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)
    window = BUILD / "dmg"                               # what the disk image shows: the app and Applications
    window.mkdir()
    run("ditto", app, window / "CV Editor.app")
    (window / "Applications").symlink_to("/Applications")
    chip = "AppleChip" if platform.machine() == "arm64" else "Intel"
    dmg = DIST / f"CV-Editor-Mac-{chip}.dmg"
    run("hdiutil", "create", "-volname", "CV Editor", "-srcfolder", window, "-ov", "-format", "UDZO", dmg)
    return dmg


def linux():
    arch = platform.machine()
    appdir = BUILD / "AppDir"
    shutil.copytree(BUILD / "dist" / "cv-editor", appdir / "usr" / "lib" / "cv-editor", symlinks=True)
    (appdir / "AppRun").write_text('#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lib/cv-editor/cv-editor" "$@"\n',
                                   encoding="utf-8")
    (appdir / "AppRun").chmod(0o755)
    (appdir / "cv-editor.desktop").write_text("""[Desktop Entry]
Type=Application
Name=CV Editor
Comment=Edit CVs and build the PDFs
Exec=cv-editor
Icon=cv-editor
Terminal=false
Categories=Office;
""", encoding="utf-8")
    shutil.copyfile(BUILD / "cv-editor.png", appdir / "cv-editor.png")
    (appdir / ".DirIcon").symlink_to("cv-editor.png")
    tool = REPO / "build" / "tools" / f"appimagetool-{arch}-1.9.1.AppImage"
    if not tool.is_file():
        tool.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(APPIMAGETOOL.format(arch=arch), timeout=120) as r:
            content = r.read()
        if hashlib.sha256(content).hexdigest() != APPIMAGETOOL_SHA256.get(arch):
            sys.exit("appimagetool: the downloaded file is not the expected one.")
        tool.write_bytes(content)
        tool.chmod(0o755)
    image = DIST / f"CV-Editor-Linux-{arch}.AppImage"
    # APPIMAGE_EXTRACT_AND_RUN: appimagetool is itself an AppImage, and this way it needs no FUSE
    run(tool, "--no-appstream", appdir, image, env={**os.environ, "ARCH": arch, "APPIMAGE_EXTRACT_AND_RUN": "1"})
    return image


def main():
    tag = os.environ.get("GITHUB_REF_NAME") if os.environ.get("GITHUB_REF_TYPE") == "tag" else None
    if tag and tag != f"v{VERSION}":   # a release on GitHub: its name must be the version of the app
        report("Wrong version", f"The release is {tag}, the app is {VERSION} (src/cv_editor/__init__.py): "
                                f"call the release v{VERSION}, or change the version.")
        sys.exit(1)
    shutil.rmtree(BUILD, ignore_errors=True)
    BUILD.mkdir(parents=True)
    DIST.mkdir(exist_ok=True)
    print(f"CV Editor {VERSION}, Python {platform.python_version()}, {platform.system()} {platform.machine()}", flush=True)
    icons()
    python_licence()
    if sys.platform == "win32":
        windows_version_file()
    pyinstaller()
    made = {"win32": windows, "darwin": mac}.get(sys.platform, linux)()
    print(f"Made {made.relative_to(REPO)} ({made.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
