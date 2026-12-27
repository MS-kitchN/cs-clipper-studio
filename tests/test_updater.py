"""Updates (updater.py): version compare, only GitHub, checksum, safe unpacking, swap with rollback, and the hand-over."""
import hashlib, io, json, os, subprocess, sys, tempfile, time, unittest, urllib.error, zipfile
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import updater as U


def make_zip(extra=(), exe=True):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        if exe:
            z.writestr(U.EXE, "new program")
        z.writestr("_internal/lib.txt", "new lib")
        z.writestr("README.md", "new readme")
        for name, text in extra:
            z.writestr(name, text)
    return b.getvalue()


class Answer(io.BytesIO):
    def __init__(self, data):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        p = mock.patch.object(U, "FOLDER", self.tmp / "updates")
        p.start(); self.addCleanup(p.stop)

    def github(self, files):
        """Pretend answers of GitHub: {part of the address: bytes or an exception}"""
        def opened(url, timeout=0):
            for part, data in files.items():
                if part in url:
                    if isinstance(data, Exception):
                        raise data
                    return Answer(data)
            raise AssertionError(url)
        return mock.patch.object(U, "_open", opened)


class Versions(unittest.TestCase):
    def test_numbers_not_text(self):
        self.assertGreater(U.number("v3.10"), U.number("3.9"))
        self.assertGreater(U.number("v4.0"), U.number("3.99"))
        self.assertEqual(U.number("3.10.0"), U.number("3.10"))
        self.assertEqual(U.number("nightly"), ())


class Check(Base):
    def ask(self, tag, assets=(U.ZIP, U.SUMS), current="3.16"):
        rel = {"tag_name": tag, "body": "notes", "assets": [{"name": a, "browser_download_url": "https://github.com/x/" + a} for a in assets]}
        with self.github({"api.github.com": json.dumps(rel).encode()}):
            return U.check(current)

    def test_newer_same_older_and_odd_tags(self):
        self.assertTrue(self.ask("v3.17")["newer"])
        for tag in ("v3.16", "v3.9", "test-build"):
            self.assertFalse(self.ask(tag)["newer"], tag)

    def test_not_ready_until_both_files_are_attached(self):
        self.assertTrue(self.ask("v3.17")["ready"])
        self.assertFalse(self.ask("v3.17", [U.ZIP])["ready"])
        self.assertFalse(self.ask("v3.17", [])["ready"])

    def test_readable_errors(self):
        for err, word in ((urllib.error.HTTPError("u", 404, "", {}, None), "private"), (urllib.error.HTTPError("u", 403, "", {}, None), "hour"),
                          (urllib.error.URLError("x"), "internet")):
            with self.github({"api": err}), self.assertRaisesRegex(RuntimeError, word):
                U.check("3.16")

    def test_only_github_over_https(self):
        for bad in ("http://github.com/x", "https://github.com.evil.net/x", "https://evil.net/github.com", "file:///etc/passwd", "https://github.com:8443/x",
                    "https://github.com@evil.net/x"):
            self.assertFalse(U._allowed(bad), bad)
            with self.assertRaises(RuntimeError):
                U._open(bad)
        self.assertTrue(U._allowed(U.API))
        with self.assertRaises(RuntimeError):
            U._OnlyGitHub().redirect_request(None, None, 302, "", {}, "https://evil.net/x.zip")


class Download(Base):
    info = {"newer": True, "ready": True, "files": {U.ZIP: "https://github.com/a/zip", U.SUMS: "https://github.com/a/sums"}}

    def get(self, data, text=None):
        text = text if text is not None else f"{hashlib.sha256(data).hexdigest().upper()}  {U.ZIP}\r\n"
        with self.github({"/zip": data, "/sums": text.encode()}):
            return U.download(self.info)

    def test_good_download(self):
        new = self.get(make_zip())
        self.assertEqual((new / U.EXE).read_text(), "new program")
        self.assertFalse((U.FOLDER / U.ZIP).exists())

    def test_windows_zip_with_backslashes(self):
        self.assertTrue((self.get(make_zip([("_internal\\web\\a.js", "x")])) / "_internal" / "web" / "a.js").is_file())

    def test_refused_and_nothing_left_behind(self):
        good = make_zip()
        for data, text, word in ((good, "0" * 64 + "  " + U.ZIP, "checksum is wrong"), (good, "", "no checksum"),
                                 (good, hashlib.sha256(good).hexdigest() + "  other.zip", "no checksum"), (make_zip(exe=False), None, "does not look like")):
            with self.assertRaisesRegex(RuntimeError, word):
                self.get(data, text)
            self.assertFalse(U.FOLDER.exists(), word)

    def test_files_can_not_escape_the_folder(self):
        for name in ("../evil.txt", "..\\evil.txt", "/abs.txt", "C:/evil.txt", "a/../../evil.txt"):
            with self.assertRaisesRegex(RuntimeError, "unsafe"):
                self.get(make_zip([(name, "x")]))
        self.assertEqual([p.name for p in self.tmp.iterdir()], [])


class Swap(Base):
    def setUp(self):
        super().setUp()
        self.new, self.app = self.tmp / "new", self.tmp / "app"
        for d, word in ((self.new, "new"), (self.app, "old")):
            (d / "_internal").mkdir(parents=True)
            (d / U.EXE).write_text(word)
            (d / "_internal" / f"{word}.txt").write_text(word)
        (self.new / "LICENSE").write_text("new")
        (self.app / "my notes.txt").write_text("mine")

    def files(self):
        return {str(p.relative_to(self.app)).replace("\\", "/"): p.read_text() for p in self.app.rglob("*") if p.is_file()}

    def test_program_files_are_replaced_and_yours_stay(self):
        U.swap(self.new, self.app)
        self.assertEqual(self.files(), {U.EXE: "new", "_internal/new.txt": "new", "LICENSE": "new", "my notes.txt": "mine"})

    def test_everything_is_put_back_when_copying_fails(self):
        before = self.files()
        for broken in ("copytree", "copy2"):
            with mock.patch.object(U.shutil, broken, side_effect=OSError("disk full")), self.assertRaises(OSError):
                U.swap(self.new, self.app)
            self.assertEqual(self.files(), before, broken)

    def test_apply_starts_the_app_again_either_way(self):
        for error, flag in ((None, "--updated"), (OSError("x"), "--update-failed")):
            with mock.patch.object(U, "running", return_value=False), mock.patch.object(U, "swap", side_effect=error), mock.patch.object(U.subprocess, "Popen") as run:
                self.assertEqual(U.apply(self.new, self.app, 1, lambda *_: None), error is None)
            self.assertEqual(run.call_args[0][0], [str(self.app / U.EXE), flag])

    def test_running(self):
        self.assertTrue(U.running(os.getpid()))
        p = subprocess.Popen([sys.executable, "-c", ""])
        p.wait()
        self.assertFalse(U.running(p.pid))


@unittest.skipIf(sys.platform == "win32", "uses small shell programs as stand-ins")
class HandOver(Base):
    """Two real programs: "old" asks for the update and quits, "new" waits for it, swaps and starts the installed one."""
    def test_whole_update(self):
        def program(folder, word):
            (folder / "_internal").mkdir(parents=True)
            f = folder / U.EXE
            f.write_text(f'#!/bin/sh\nif [ "$1" = "--apply-update" ]; then exec "{sys.executable}" -c "import sys; sys.path.insert(0, \'{ROOT}\'); import updater; '
                         f'from pathlib import Path; updater.apply(Path(\'{folder}\'), Path(sys.argv[2]), int(sys.argv[3]))" "$@"; fi\necho "{word} $1" > "{self.tmp}/started.txt"\n')
            f.chmod(0o755)
        app, new, started = self.tmp / "app", self.tmp / "new", self.tmp / "started.txt"
        program(app, "old")
        program(new, "new")
        old = subprocess.Popen([sys.executable, "-c", f"import sys, time; sys.path.insert(0, {str(ROOT)!r}); import updater; from pathlib import Path; "
                                f"updater.restart(Path({str(new)!r}), Path({str(app)!r})); time.sleep(1.5)"])
        time.sleep(1)
        self.assertFalse(started.exists())                      # it waits while the old program is still open
        self.assertIn("old", (app / U.EXE).read_text().splitlines()[-1])
        old.wait()
        for _ in range(100):
            if started.exists() and started.read_text():
                break
            time.sleep(0.1)
        self.assertEqual(started.read_text().strip(), "new --updated")
        self.assertFalse((app / ".old-version").exists())


if __name__ == "__main__":
    unittest.main()
