"""Checks for the setup helper's argument handling and the Debian package build."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from helpers import ROOT, SRC

SETUP = SRC / "cleartranslate-offline-setup.sh"


class OfflineSetupArguments(unittest.TestCase):
    """Only bad arguments are tested: they stop the script before it installs anything."""

    def run_setup(self, *args):
        return subprocess.run(["sh", str(SETUP), *args], capture_output=True, text=True, timeout=10)

    def test_unknown_option_is_refused(self):
        result = self.run_setup("--everything")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Usage", result.stderr)

    def test_extra_arguments_are_refused(self):
        result = self.run_setup("--all", "--all")
        self.assertEqual(result.returncode, 2)

    def test_service_listens_on_localhost_only(self):
        script = SETUP.read_text(encoding="utf-8")
        self.assertIn("--host 127.0.0.1", script)
        self.assertNotIn("0.0.0.0", script)
        self.assertIn("--disable-web-ui", script)
        self.assertRegex(script, r"libretranslate==\d+\.\d+\.\d+", "pin the LibreTranslate version")


@unittest.skipUnless(shutil.which("dpkg-deb"), "dpkg-deb is not installed")
class DebianPackage(unittest.TestCase):
    def test_build_contains_the_apps_and_the_license(self):
        with tempfile.TemporaryDirectory() as out:
            subprocess.run([str(ROOT / "build-deb.sh"), out], check=True, capture_output=True, timeout=60)
            debs = list(Path(out).glob("cleartranslate-desktop_*_all.deb"))
            self.assertEqual(len(debs), 1)
            listing = subprocess.run(["dpkg-deb", "-c", str(debs[0])], check=True,
                                     capture_output=True, text=True).stdout
            for path in ("usr/bin/cleartranslate", "usr/bin/cleartranslate-shortcuts",
                         "usr/bin/cleartranslate-offline-setup",
                         "usr/share/doc/cleartranslate-desktop/copyright"):
                with self.subTest(path=path):
                    self.assertIn("./" + path, listing)
            self.assertIn("-rwxr-xr-x root/root", next(l for l in listing.splitlines()
                                                       if l.endswith("usr/bin/cleartranslate")))


if __name__ == "__main__":
    unittest.main()
