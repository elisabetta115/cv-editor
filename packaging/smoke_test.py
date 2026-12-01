#!/usr/bin/env python3
"""Tries the app that packaging/build.py made, as a person would use it: it starts, shows the editor, makes the PDF of
the example CV, keeps the CV in Documents/CV Editor, and closes by itself once no page of it is open.

    python3 packaging/smoke_test.py                           # the app in dist/ (Windows: installs it, then removes it)
    python3 packaging/smoke_test.py --app PROGRAM --data DIR  # a program, with the CVs in another folder

GitHub runs it on every app it builds (.github/workflows/apps.yml). When something fails, the message and the end of
the app's log appear on the page of the build.
"""
import argparse
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.dont_write_bytecode = True
from cv_editor.workspace import cache_folder, documents_folder  # noqa: E402  (the same folders as the app)

DIST = REPO / "dist"


class Failed(Exception):
    pass


STEP = ["getting the app"]   # what the test is doing: said when something fails


def step(text):
    STEP[0] = text
    print(f"- {text}", flush=True)


def check(condition, message):
    if not condition:
        raise Failed(message)


def report(title, text):
    print(f"{title}\n{text}", flush=True)
    if os.environ.get("GITHUB_ACTIONS"):
        text = text[-6000:].replace("%", "%25").replace("\r", "").replace("\n", "%0A")
        print(f"::error title={title}::{text}", flush=True)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Editor:
    """Requests to the app, as its page makes them."""

    def __init__(self, port):
        self.port, self.token = port, ""

    def request(self, method, path, body=None, timeout=120):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)
        headers = {"Host": f"127.0.0.1:{self.port}", "X-Token": self.token}
        if body is not None:
            body, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        try:
            connection.request(method, path, body=body, headers=headers)
            r = connection.getresponse()
            return r.status, r.getheader("Content-Type") or "", r.read()
        finally:
            connection.close()

    def api(self, path, body=None):
        status, _, content = self.request("POST" if body is not None else "GET", path, body)
        check(status == 200, f"{path}: {status} {content[:300]!r}")
        return json.loads(content)

    def running(self):
        try:
            return json.loads(self.request("GET", "/api/ping", timeout=3)[2]).get("editor") == "curriculum"
        except (OSError, ValueError):
            return False


# ---------------------------------------------------------------------
#  Getting the app as a person gets it
# ---------------------------------------------------------------------
def install_windows(setup):
    """Runs the installer without questions, as one person (no administrator). Returns the program."""
    subprocess.run([str(setup), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/TASKS=desktopicon"],
                   check=True, timeout=300)
    program = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "CV Editor" / "CV Editor.exe"
    check(program.is_file(), f"Not installed: {program}")
    menu = Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "CV Editor.lnk"
    check(menu.is_file(), f"No Start menu entry: {menu}")
    return program


def uninstall_windows(program):
    subprocess.run([str(program.parent / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                   check=True, timeout=300)
    for _ in range(120):            # the uninstaller goes on in a copy of itself
        if not program.exists():
            return
        time.sleep(1)
    raise Failed(f"Still there after uninstalling: {program}")


def copy_from_dmg(dmg, folder):
    """Opens the disk image and drags the app out of it (into a folder here, instead of Applications)."""
    mount = Path(tempfile.mkdtemp(prefix="cv-editor-dmg-"))
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-mountpoint", str(mount), str(dmg)],
                   check=True, timeout=300, stdout=subprocess.DEVNULL)
    try:
        check((mount / "Applications").is_symlink(), "The disk image has no shortcut to Applications")
        subprocess.run(["ditto", str(mount / "CV Editor.app"), str(folder / "CV Editor.app")], check=True, timeout=300)
    finally:
        subprocess.run(["hdiutil", "detach", str(mount)], check=True, timeout=300, stdout=subprocess.DEVNULL)
    app = folder / "CV Editor.app"
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(app)], check=True, timeout=300)
    return app / "Contents" / "MacOS" / "CV Editor"


def program_in_dist(folder):
    if sys.platform == "win32":
        return install_windows(next(DIST.glob("CV-Editor-Windows-Setup.exe")))
    if sys.platform == "darwin":
        return copy_from_dmg(next(DIST.glob("CV-Editor-Mac-*.dmg")), folder)
    return next(DIST.glob("CV-Editor-Linux-*.AppImage"))


def chrome_alone():
    """When the app makes no PDF: does Chrome work on this computer at all, without the app?"""
    from cv_editor.pdf import CHROME_QUIET, find_chrome
    try:
        chrome = find_chrome()
    except SystemExit as e:
        return f"Chrome alone: {e}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
        started = time.monotonic()
        try:
            r = subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--no-first-run", *CHROME_QUIET,
                                f"--user-data-dir={profile}", "--dump-dom", "data:text/html,<p>hello"],
                               capture_output=True, timeout=120)
            what = f"exit code {r.returncode}, {'the page came' if b'hello' in r.stdout else 'no page'}"
            said = r.stderr
        except subprocess.TimeoutExpired as e:
            what, said = "no answer within 120 seconds", e.stderr
    lines = (said or b"").decode("utf-8", "replace").strip().splitlines()[-8:]
    return (f"Chrome alone ({chrome}): {what}, after {time.monotonic() - started:.0f} s. It said:\n"
            + "\n".join(lines))


# ---------------------------------------------------------------------
#  Using it
# ---------------------------------------------------------------------
def try_the_app(program, data):
    """Starts the app and uses it. Returns what was seen."""
    port, seen = free_port(), {}
    step("starting the app")
    command = [str(program), "--no-browser", "--port", str(port)] + (["--data", str(data)] if data else [])
    # APPIMAGE_EXTRACT_AND_RUN: an AppImage that runs without FUSE (missing on some build machines)
    subprocess.Popen(command, env={**os.environ, "APPIMAGE_EXTRACT_AND_RUN": "1"},
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    editor, started = Editor(port), time.monotonic()
    while not editor.running():
        check(time.monotonic() - started < 120, "The app did not start within two minutes.")
        time.sleep(0.5)
    seen["start seconds"] = round(time.monotonic() - started, 1)

    step("opening the editor's page")
    status, _, page = editor.request("GET", "/")
    page = page.decode()
    check(status == 200 and "<title>CV Editor</title>" in page, "The editor's page did not come")
    editor.token = re.search(r'name="cv-editor-token" content="([^"]+)"', page).group(1)
    check('name="cv-editor-closes-with-browser" content="yes"' in page, "The page does not know that the app closes by itself")
    for path in ("/web/editor.css", "/web/js/main.js", "/styles/formal.css", "/fonts/OFL.txt"):
        check(editor.request("GET", path)[0] == 200, f"Missing from the app: {path}")

    step("importing the example CV")
    name = editor.api("/api/import", {"data": editor.api("/api/example"), "mode": "copy"})["profiles"][0]
    cv_folder = (Path(data) if data else documents_folder() / "CV Editor") / "cvs" / name
    check(cv_folder.is_dir(), f"The CV is not in {cv_folder}")
    seen["cv folder"] = str(cv_folder)
    content = editor.api(f"/api/data?cv={quote(name)}")["languages"]["en"]["data"]
    for style in ("formal", "modern"):
        step(f"making the PDF ({style})")
        status, kind, pdf = editor.request("POST", "/api/pdf", {"profile": name, "language": "en", "style": style,
                                                                "data": content})
        if not (status == 200 and kind == "application/pdf" and pdf.startswith(b"%PDF")):
            raise Failed(f"No PDF ({style}): {status} {pdf[:3000].decode('utf-8', 'replace')}\n\n{chrome_alone()}")
        pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", pdf))
        seen[f"pdf {style}"] = f"{pages} pages, {len(pdf) // 1000} kB"
    if not data:
        shutil.rmtree(cv_folder, ignore_errors=True)

    # a page opens and is closed: the app ends by itself about a minute later
    step("waiting for the app to close by itself")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    connection.request("GET", "/api/alive", headers={"Host": f"127.0.0.1:{port}", "X-Token": editor.token})
    answer = connection.getresponse()
    check(answer.read(1) == b".", "/api/alive did not answer")
    time.sleep(2)
    answer.close()
    closed = time.monotonic()
    while editor.running():
        check(time.monotonic() - closed < 150, "The app is still running 150 seconds after its page was closed.")
        time.sleep(1)
    seen["closed by itself after seconds"] = round(time.monotonic() - closed)
    return seen


def main():
    ap = argparse.ArgumentParser(description="Tries the app made by packaging/build.py.")
    ap.add_argument("--app", help="the program to start (instead of the app in dist/)")
    ap.add_argument("--data", help="keep the example CV in this folder instead of Documents/CV Editor")
    args = ap.parse_args()
    folder = Path(tempfile.mkdtemp(prefix="cv-editor-try-"))
    program = None
    try:
        program = Path(args.app) if args.app else program_in_dist(folder)
        seen = try_the_app(program, args.data)
        if sys.platform == "win32" and not args.app:
            step("uninstalling the app")
            uninstall_windows(program)
            seen["uninstalled"] = True
        print(json.dumps(seen, indent=1))
        print("The app works.")
    except (Failed, OSError, subprocess.SubprocessError, StopIteration, AttributeError) as e:
        log = cache_folder() / "cv-editor.log"
        tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-40:]) if log.is_file() else "(no log)"
        report(f"The app does not work: {type(e).__name__} while {STEP[0]}",
               f"{e}\n\nThe end of the app's log ({log}):\n{tail}")
        sys.exit(1)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    main()
