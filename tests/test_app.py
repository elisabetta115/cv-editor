"""The app (with Python inside, see packaging/): it keeps the CVs in Documents/CV Editor and, having no terminal
window, closes a while after its last page in the browser is closed."""
import http.client
import os
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from support import DataDirTestCase
from cv_editor import server, workspace
from cv_editor.server import TOKEN, Handler, OpenPages, Route


class OpenPagesTest(DataDirTestCase):
    def setUp(self):
        super().setUp()
        self.pages = OpenPages()
        for patch in (mock.patch.object(server, "PAGES", self.pages), mock.patch.object(server, "ALIVE_EVERY", 0.05)):
            patch.start()
            self.addCleanup(patch.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        self.serving = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.serving.start()
        self.addCleanup(self.server.server_close)

    def open_page(self, token=TOKEN):
        """What an open page does: it asks /api/alive and keeps the answer coming. The page is open until the answer
        is closed (it holds the connection)."""
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("GET", "/api/alive", headers={"X-Token": token})
        answer = connection.getresponse()
        self.addCleanup(answer.close)
        if answer.status == 200:
            self.assertEqual(answer.read(1), b".")
        return answer

    def wait_for(self, condition, seconds=5):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if condition():
                return True
            time.sleep(0.02)
        return False

    def test_pages_are_counted_while_open(self):
        first = self.open_page()
        second = self.open_page()
        self.assertTrue(self.wait_for(lambda: self.pages.count == 2))
        self.assertEqual(self.pages.idle(), 0)
        first.close()
        self.assertTrue(self.wait_for(lambda: self.pages.count == 1))
        second.close()
        self.assertTrue(self.wait_for(lambda: self.pages.count == 0))
        self.assertGreater(self.pages.idle(), 0)
        self.server.shutdown()

    def test_needs_the_token(self):
        self.assertEqual(self.open_page(token="wrong").status, 403)
        self.assertTrue(self.wait_for(lambda: self.pages.count == 0))
        self.server.shutdown()

    def test_closes_once_no_page_is_open(self):
        self.pages.close_with_browser(self.server, after=0.3, check=0.05)
        page = self.open_page()
        time.sleep(0.8)
        self.assertTrue(self.serving.is_alive(), "closed while a page was open")
        page.close()
        self.serving.join(5)
        self.assertFalse(self.serving.is_alive(), "still running with no page open")

    def test_open_while_answering(self):
        """A request that takes a while (a PDF, an import, a translation) keeps it open, even with no page open;
        asking whether it is running does not."""
        slow = {("GET", "/api/slow"): Route(lambda r: time.sleep(1) or {"done": True}, lock=False)}
        with mock.patch.dict(server.ROUTES, slow):
            self.pages.close_with_browser(self.server, after=0.3, check=0.05)
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", "/api/slow", headers={"Host": f"127.0.0.1:{self.port}", "X-Token": TOKEN})
            self.assertEqual(connection.getresponse().read(), b'{"done": true}')
            self.assertTrue(self.serving.is_alive(), "closed while answering")
            # asked again and again (by a second editor, or the test of the app): it still closes
            end = time.monotonic() + 5
            while self.serving.is_alive() and time.monotonic() < end:
                try:
                    ping = http.client.HTTPConnection("127.0.0.1", self.port, timeout=0.5)
                    ping.request("GET", "/api/ping")
                    ping.getresponse().read()
                    ping.close()
                except OSError:
                    pass          # closed meanwhile
                time.sleep(0.05)
            self.assertFalse(self.serving.is_alive(), "kept open by the pings")

    def test_closes_if_no_page_ever_opens(self):
        self.pages.close_with_browser(self.server, after=0.2, check=0.05)
        self.serving.join(5)
        self.assertFalse(self.serving.is_alive())

    def test_the_page_knows(self):
        """The page keeps /api/alive open only when the editor closes with the browser."""
        def page():
            connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
            self.addCleanup(connection.close)
            connection.request("GET", "/", headers={"Host": f"127.0.0.1:{self.port}"})
            return connection.getresponse().read().decode()
        self.assertIn('name="cv-editor-closes-with-browser" content="no"', page())
        self.pages.watched = True
        self.assertIn('name="cv-editor-closes-with-browser" content="yes"', page())
        self.server.shutdown()


class AppFoldersTest(unittest.TestCase):
    def test_cvs_in_documents_and_pages_in_the_cache(self):
        place = workspace.app_workspace()
        self.assertEqual(place.cvs_dir, (workspace.documents_folder() / "CV Editor" / "cvs").resolve())
        self.assertEqual(place.html_dir, (workspace.cache_folder() / "html").resolve())
        self.assertFalse(place.demo)

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_windows_documents(self):
        """The Documents folder that Windows knows (maybe moved into OneDrive), not just the home folder + Documents."""
        self.assertTrue(workspace._windows_documents().is_dir())

    @unittest.skipIf(sys.platform in ("win32", "darwin"), "Linux only")
    def test_linux_documents_in_the_language_of_the_computer(self):
        with tempfile.TemporaryDirectory() as config:
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": config}):
                self.assertEqual(workspace.documents_folder(), Path.home() / "Documents")   # no user-dirs.dirs
                (Path(config) / "user-dirs.dirs").write_text(
                    '# written by xdg-user-dirs-update\nXDG_DESKTOP_DIR="$HOME/Scrivania"\n'
                    'XDG_DOCUMENTS_DIR="$HOME/Documenti"\n', encoding="utf-8")
                self.assertEqual(workspace.documents_folder(), Path.home() / "Documenti")
                (Path(config) / "user-dirs.dirs").write_text('XDG_DOCUMENTS_DIR="$HOME/"\n', encoding="utf-8")
                self.assertEqual(workspace.documents_folder(), Path.home() / "Documents")   # turned off

    def test_example_cv_is_found(self):
        self.assertTrue(workspace.EXAMPLE_CV.is_file())


if __name__ == "__main__":
    unittest.main()
