import hashlib
import io
import os
from pathlib import Path
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import rtk_install as rtk


class RTK(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.target = self.home / ".local/bin/rtk"
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.system = self.enterContext(patch("platform.system", return_value="Linux"))
        self.which = self.enterContext(patch("shutil.which", return_value=None))
        self.download = self.enterContext(patch("rtk_install.urlopen"))
        self.enterContext(patch("platform.machine", return_value="arm64"))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))
        self.log = self.enterContext(redirect_stdout(io.StringIO()))

    def test_preview_and_existing(self):
        with patch("subprocess.run") as run:
            rtk.install(dry=True)
            run.assert_not_called()
            self.assertFalse(self.target.exists())
            self.which.return_value = "/existing/rtk"
            run.return_value.stdout = "unrelated program"
            rtk.install()
            self.assertEqual(run.call_count, 1)
            self.assertIn("left untouched", self.errors.getvalue())
        self.download.assert_not_called()

    def test_unsupported_arch_preview(self):
        with patch("platform.machine", return_value="riscv64"):
            rtk.install(dry=True)
        self.assertIn("No pinned RTK build", self.errors.getvalue())
        self.download.assert_not_called()

    def test_managers_and_missing_manager(self):
        for system, name in (("Darwin", "brew"), ("Windows", "winget")):
            self.system.return_value = system
            self.which.side_effect = [None, "installed"]
            with patch("subprocess.run") as run, patch("rtk_install.check", return_value="rtk 1.3.0") as check:
                rtk.install()
                self.assertEqual(run.call_args.args[0][0], name)
                check.assert_called_once_with("installed")
                if system == "Windows":
                    self.assertIn("--no-upgrade", run.call_args.args[0])
                else:
                    self.assertEqual(run.call_args.kwargs.get("env", {}).get("HOMEBREW_NO_INSTALL_UPGRADE"), "1")
        self.which.side_effect = None
        with patch("subprocess.run", side_effect=FileNotFoundError("missing manager")):
            rtk.install()
        self.assertIn("missing manager", self.errors.getvalue())
        self.download.assert_not_called()

    def test_bad_digest_never_executes(self):
        self.download.return_value = io.BytesIO(b"corrupt")
        with patch("subprocess.run") as run:
            rtk.install()
            run.assert_not_called()
        self.assertFalse(self.target.exists())
        self.assertIn("SHA-256", self.errors.getvalue())

    @unittest.skipUnless(os.name == "posix", "uses a shell fixture")
    def test_verified_install_and_reuse_outside_path(self):
        body = b'''#!/bin/sh
[ "$RTK_TELEMETRY_DISABLED" = 1 ] || exit 1
case "$*" in
--version) echo 'rtk 1.4.0' ;;
'pipe --help') echo '--filter' ;;
*) exit 1 ;;
esac
'''
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as package:
            member = tarfile.TarInfo("rtk")
            member.size = len(body)
            package.addfile(member, io.BytesIO(body))
        archive.seek(0)
        self.download.return_value = archive
        with patch.dict(rtk.LINUX, aarch64=hashlib.sha256(archive.getvalue()).hexdigest()):
            rtk.install()
            self.assertEqual(self.target.read_bytes(), body)
            rtk.install()
        self.assertEqual(self.errors.getvalue(), "")
        self.download.assert_called_once()
        self.assertIn("aarch64-unknown-linux-musl", self.download.call_args.args[0])
        self.assertEqual(self.log.getvalue().count("rtk 1.4.0"), 2)
