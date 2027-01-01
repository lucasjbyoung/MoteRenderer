"""Exercise review isolation and stale evidence without any external services."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import phase_review as review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(review, "ROOT", self.root))
        self.stack.enter_context(redirect_stdout(io.StringIO()))
        # Construct Git objects in the fixture without requiring a configured identity or hooks.
        self.git("init", "-q")
        (self.root / "src").mkdir()
        (self.root / "src/old.h").write_text("remove this")
        (self.root / "src/test.h").write_text("original")
        self.git("add", "src")
        tree = self.git("write-tree")
        commit = self.git("hash-object", "-t", "commit", "-w", "--stdin",
                          data=(f"tree {tree}\nauthor Fixture <fixture@example.org> 1 +0000\n"
                                "committer Fixture <fixture@example.org> 1 +0000\n\nBase\n").encode())
        self.git("update-ref", "HEAD", commit)
        (self.root / "src/old.h").unlink()
        (self.root / "src/test.h").write_text("staged")
        (self.root / "src/private.bin").write_bytes(b"unrelated")
        (self.root / "src/link.h").symlink_to("private.bin")
        (self.root / ".private").mkdir()
        (self.root / ".private/file.py").write_text("unrelated")
        self.git("add", "-f", ".private", "src")
        (self.root / "src/test.h").write_text("unstaged")
        self.info = review.candidate(0, "HEAD", True)

    def git(self, *args, data=None):
        return review.git(*args, data=data).decode().strip()

    def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            omitted = review.export(folder, self.info)
            self.assertEqual(omitted, [".private/file.py", "src/link.h", "src/private.bin"])
            self.assertEqual(sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()),
                             ["changes.patch", "src/test.h"])
            self.assertEqual((folder / "src/test.h").read_text(), "staged")
            delta = (folder / "changes.patch").read_text()
            self.assertIn("-remove this", delta)
            for marker in ("unrelated", ".private", "link.h", "unstaged"):
                self.assertNotIn(marker, delta)
        self.assertNotEqual(review.candidate(0, "HEAD", False), self.info)
        self.assertEqual(review.CLAUDE[review.CLAUDE.index("--tools")+1], "Read,Glob,Grep")
        for flag in ("--restricted", "--safe-mode", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, review.CLAUDE)

    def test_failed_review(self):
        with patch.object(review, "export"), patch.object(subprocess, "check_output") as call:
            for reply in (dict(is_error=True, result="failed"), dict(is_error=False, result=" ")):
                call.return_value = json.dumps(reply).encode()
                with self.assertRaises(ValueError):
                    review.review(self.info)

    def test_isolation(self):
        def inspect(args, *, cwd, input, env, timeout):
            self.assertEqual(args, review.CLAUDE)
            self.assertNotIn("GIT_DIR", env)
            self.assertNotIn("GH_TOKEN", env)
            self.assertNotIn(b"private", input)
            self.assertIn(b"3 changed paths excluded", input)
            self.assertNotEqual(0, subprocess.run(["git","rev-parse","--show-toplevel"], cwd=cwd,
                                                  env=env, capture_output=True).returncode)
            return b'{"is_error":false,"result":"Reviewed"}'

        original = subprocess.check_output
        def run(args, **kwargs):
            return inspect(args, **kwargs) if args[0]=="claude" else original(args, **kwargs)

        with patch.object(subprocess, "check_output", side_effect=run):
            self.assertEqual(review.review(self.info), b"Reviewed")
            with patch.object(tempfile, "tempdir", str(self.root)):
                with self.assertRaisesRegex(ValueError, "outside all Git"):
                    review.review(self.info)

    def exercise(self, decision):
        run = dict(runId="fixture", status="waiting", detail="audit", result=None)
        def t3(*args):
            if args[0] == "start":
                self.assertEqual(json.loads(args[args.index("--input")+1]), self.info)
            elif args[0] == "signal":
                self.assertEqual(args[args.index("--wait")+1], run["detail"])
                if run["detail"] == "audit":
                    self.assertEqual(json.loads(args[1]), review.digest(b"Test findings"))
                    run["detail"] = "verification"
                else:
                    value = json.loads(args[1])
                    self.assertEqual(value["decision"], decision)
                    self.assertNotIn("local details", args[1])
                    run.update(detail=None, status="completed" if decision == "pass" else "stopped",
                               result=dict(self.info, **value))
            else:
                self.assertEqual(args, ("show", "fixture", "--json"))
            return json.dumps(dict(run=run)).encode()

        self.stack.enter_context(patch.object(review, "t3", side_effect=t3))
        auditor = self.stack.enter_context(patch.object(review, "review", return_value=b"Test findings"))
        review.execute("audit", self.info)
        review.execute("audit", self.info)
        auditor.assert_called_once()
        with self.assertRaises(ValueError):
            review.execute("pass", self.info)
        proof = self.root / "evidence.md"
        proof.write_text("local details")
        review.execute(decision, self.info, proof)

    def test_verified(self):
        self.exercise("pass")
        review.execute("check", self.info)
        self.git("add", "src/test.h")
        with self.assertRaises(FileNotFoundError):
            review.execute("check", review.candidate(0, "HEAD", True))
        for name in ("report.md", "verification.md"):
            file = next((self.root / "build").rglob(name))
            old = file.read_bytes()
            file.write_text("changed")
            with self.assertRaises(ValueError):
                review.execute("check", self.info)
            file.write_bytes(old)

    def test_phase_boundary(self):
        self.exercise("pass")
        review.execute("check", self.info)
        accepted = self.root / "build/reviews/phase-0.accepted"
        self.assertFalse(accepted.exists())
        def commit():
            tree, parent = self.git("write-tree"), self.git("rev-parse", "HEAD")
            data = (f"tree {tree}\nparent {parent}\nauthor Fixture <fixture@example.org> 2 +0000\n"
                    "committer Fixture <fixture@example.org> 2 +0000\n\nFixture\n").encode()
            sha = self.git("hash-object", "-t", "commit", "-w", "--stdin", data=data)
            self.git("update-ref", "HEAD", sha)
            return sha
        base = commit()
        review.execute("check", self.info)
        self.assertEqual(accepted.read_text().strip(), base)
        self.git("add", "src/test.h")
        commit()
        with self.assertRaisesRegex(ValueError, "last verified commit"):
            review.execute("audit", review.candidate(1, "HEAD", True))

    def test_revise(self):
        self.exercise("revise")
        with self.assertRaises(ValueError):
            review.execute("check", self.info)
        with self.assertRaisesRegex(ValueError, "original phase base"):
            review.execute("audit", dict(self.info, base="0"*40))


if __name__ == "__main__":
    unittest.main()
