import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import checkpoint_install as checkpoint
import harness


class Checkpoint(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="test wrapper ")
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.base = self.home / checkpoint.BASE
        self.rev = "a" * 40
        self.env = self.base / self.rev
        self.remote = self.enterContext(patch("checkpoint_install.subprocess.check_output",
                                              return_value=self.rev + "\tHEAD\n"))
        self.enterContext(patch.dict(os.environ, HOME=tmp.name, ZDOTDIR=str(self.home / "zsh")))
        self.original = self.home / "codex"
        self.original.write_text('#!/bin/sh\necho original "$@"\n')
        self.original.chmod(0o700)
        os.environ["PATH"] = tmp.name + os.pathsep + os.environ["PATH"]

    def test_dry_run_and_failed_install(self):
        with patch("subprocess.run", side_effect=OSError("pip unavailable")) as run:
            checkpoint.prepare("bash", True)
            run.assert_not_called()
            self.remote.assert_not_called()
            self.assertFalse(self.base.exists())
            with self.assertRaises(OSError):
                checkpoint.prepare("bash", False)
        self.assertFalse(self.env.exists())
        self.assertFalse((self.home / ".bashrc").exists())

    def test_git_update(self):
        current = self.base / "current"
        old = self.base / ("b" * 40)
        old.mkdir(parents=True)
        (old / ".installed").touch()
        current.symlink_to(old.name)
        with patch("subprocess.run", side_effect=OSError("install failed")):
            with self.assertRaises(OSError):
                harness.apply({}, checkpoint="standalone")
        self.assertTrue(current.samefile(old))
        self.assertFalse(self.env.exists())
        with patch("subprocess.run") as run:
            harness.apply({}, checkpoint="standalone")
            self.assertTrue(current.samefile(self.env))
            self.assertTrue(old.exists())
            harness.apply({}, checkpoint="standalone")
            installs = [call.args[0][-1] for call in run.call_args_list if "pip" in call.args[0]]
            self.assertEqual(installs, [f"git+{checkpoint.REPO}@{self.rev}"])
        self.remote.return_value = "invalid"
        with self.assertRaises(ValueError):
            harness.apply({}, checkpoint="standalone")
        self.assertTrue(current.samefile(self.env))

    def test_concurrent_changes(self):
        self.env.mkdir(parents=True)
        (self.env / ".installed").touch()
        current = self.base / "current"
        with patch("subprocess.run"):
            pending = checkpoint.prepare("bash", False)
        current.write_bytes(b"custom")
        with self.assertRaises(ValueError):
            checkpoint.activate(*pending, harness.read, harness.write)
        self.assertEqual(current.read_bytes(), b"custom")
        self.assertFalse((self.home / ".bashrc").exists())

    def test_concurrent_profile(self):
        self.env.mkdir(parents=True)
        (self.env / ".installed").touch()
        current = self.base / "current"
        current.symlink_to("b" * 40)
        with patch("subprocess.run"):
            pending = checkpoint.prepare("bash", False)
        (self.home / ".bashrc").write_bytes(b"custom")
        with self.assertRaises(ValueError):
            checkpoint.activate(*pending, harness.read, harness.write)
        self.assertEqual(os.readlink(current), "b" * 40)

    def test_offline(self):
        self.remote.side_effect = subprocess.CalledProcessError(128, "git ls-remote")
        with self.assertRaises(subprocess.CalledProcessError):
            harness.apply({}, checkpoint="standalone")
        self.remote.assert_called_once_with(
            ["git", "ls-remote", "--exit-code", checkpoint.REPO, "HEAD"], text=True)
        self.assertFalse(self.base.exists())

    def test_profiles(self):
        wrapper = self.env / "bin/codex-checkpoint"
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text('#!/bin/sh\necho wrapped "$@"\n')
        wrapper.chmod(0o700)
        (self.env / ".installed").touch()
        for shell, name in [("bash", ".bashrc"), ("zsh", "zsh/.zshrc")]:
            if not shutil.which(shell):
                continue
            with self.subTest(shell=shell):
                rc = self.home / name
                rc.parent.mkdir(exist_ok=True)
                rc.write_bytes(b"# custom")
                for _ in range(2):
                    checkpoint.activate(*checkpoint.prepare(shell, False), harness.read, harness.write)
                block = checkpoint.BLOCK
                self.assertEqual(rc.read_bytes(), b"# custom\n" + block)
                self.assertEqual(len(list(rc.parent.glob(rc.name + ".gpt-harness-*"))), 1)
                cmd = ["bash", "--norc", "-O", "expand_aliases"] if shell == "bash" else ["zsh", "-f"]
                for before, expected in [("", "wrapped"), ("alias codex='echo custom'", "custom"),
                                         ("codex() { echo custom \"$@\"; }", "custom")]:
                    script = before + '\n. "$1"\neval "codex resume --last"\neval "command codex --version"'
                    out = subprocess.run([*cmd, "-c", script, "test", rc], text=True, check=True, stdout=subprocess.PIPE).stdout
                    self.assertEqual(out.splitlines(), [expected + " resume --last", "original --version"])

    def test_refuse_modified_profile(self):
        rc = self.home / ".bashrc"
        rc.write_bytes(b"# gpt-harness checkpoint begin\ncustom")
        with self.assertRaises(ValueError):
            checkpoint.prepare("bash", False)
        self.assertFalse(self.base.exists())

    def test_bash_later_function(self):
        rc = self.home / ".bashrc"
        rc.write_bytes(checkpoint.BLOCK)
        launcher = self.base / "current/bin/codex-checkpoint"
        launcher.parent.mkdir(parents=True)
        launcher.symlink_to(self.original)
        output = subprocess.run(
            ["bash", "--norc", "-O", "expand_aliases", "-c",
             '. "$1"\ncodex() { echo custom; }\ncodex', "test", rc], text=True, check=True, stdout=subprocess.PIPE).stdout
        self.assertEqual(output.strip(), "custom")

    @unittest.skipUnless(shutil.which("zsh"), "requires zsh")
    def test_zsh_later_function(self):
        rc = checkpoint.profile("zsh")
        rc.parent.mkdir()
        rc.write_bytes(checkpoint.LEGACY_BLOCK)
        _, _, _, edit = checkpoint.prepare("zsh", True)
        rc.write_bytes(edit[2])
        launcher = self.base / "current/bin/codex-checkpoint"
        launcher.parent.mkdir(parents=True)
        launcher.symlink_to(self.original)
        (rc.parent / ".zlogin").write_text("codex() { echo custom; }\necho complete\n")
        result = subprocess.run(["zsh", "-lic", "codex"], capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(), ["complete", "custom"], result.stderr)

    def test_activation_rollback(self):
        target = self.home / "config.toml"
        with patch("harness.BACKUPS", self.home / "backups"), patch("subprocess.run"), \
             patch.object(checkpoint, "activate", side_effect=ValueError("profile changed")):
            with self.assertRaisesRegex(ValueError, "profile changed"):
                harness.apply({target: b"new"}, checkpoint="bash")
        self.assertFalse(target.exists())

    def test_conflict_before_install(self):
        with patch("sys.argv", ["harness.py", "install", "--checkpoint"]), \
             patch("harness.targets", return_value={self.original: b"change"}), \
             patch("harness.BACKUPS", self.home / "backups"), patch("subprocess.run"):
            with self.assertRaises(ValueError):
                harness.main()
        self.assertFalse(self.base.exists())

    def test_interrupted_install(self):
        import sys
        script = """import os, signal, checkpoint_install as c
c.subprocess.check_output = lambda *a, **k: "a"*40 + "\\tHEAD\\n"
c.subprocess.run = lambda *a, **k: os.kill(os.getpid(), signal.SIGTERM)
c.prepare("standalone", False)
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=harness.ROOT)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.env.exists())

    def test_default_install_and_opt_out(self):
        with patch("harness.targets", return_value={}), patch("subprocess.run"), patch("rtk_install.install") as rtk:
            with patch("sys.argv", ["harness.py", "install"]):
                harness.main()
            rtk.assert_called_once_with(False)
            current = self.base / "current"
            self.assertTrue(current.samefile(self.env))
            self.assertFalse((self.home / ".bashrc").exists())
            self.assertFalse((self.home / "zsh/.zshrc").exists())
            with patch("sys.argv", ["harness.py", "install", "--no-checkpoint", "--no-rtk"]), \
                    patch.object(checkpoint, "prepare") as prepare:
                harness.main()
                prepare.assert_not_called()
                rtk.assert_called_once_with(False)
            self.assertTrue(current.samefile(self.env))
