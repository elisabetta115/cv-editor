"""Printing to PDF with Chrome: when Chrome fails or does not answer, the message says so, with what Chrome said."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support  # noqa: F401  (finds the editor's code)
from cv_editor import pdf


class PrintPdfTest(unittest.TestCase):
    def print_with(self, error):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(pdf.subprocess, "run", side_effect=error) as run:
            with self.assertRaises(RuntimeError) as caught:
                pdf.print_pdf("chrome", Path(folder) / "cv.html", Path(folder) / "cv.pdf", timeout=7)
        command = run.call_args.args[0]
        self.assertIn("--use-mock-keychain", command)          # nothing that waits for a person (see CHROME_QUIET)
        return str(caught.exception)

    def test_no_answer(self):
        error = subprocess.TimeoutExpired("chrome", 7, stderr=b"line 1\nwaiting for the keychain\n")
        self.assertEqual(self.print_with(error),
                         "Chrome did not make the PDF within 7 seconds. Chrome said: line 1 / waiting for the keychain")

    def test_failed(self):
        error = subprocess.CalledProcessError(3, "chrome", stderr=b"")
        self.assertEqual(self.print_with(error), "Chrome could not make the PDF (exit code 3).")


if __name__ == "__main__":
    unittest.main()
