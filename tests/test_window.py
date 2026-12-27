"""The app window: taskbar icon (taskbar_icon.py) and picking several demos at once."""
import struct, sys, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import taskbar_icon as T

ICO = ROOT / "web" / "assets" / "icon.ico"


class FakeWindows:
    """Just enough of user32: windows with a DPI and icons."""
    def __init__(self, **dpi):
        self.dpi, self.icons, self.loads = dpi, {}, []

    def GetDpiForWindow(self, h):
        return self.dpi[h]

    def LoadImageW(self, _inst, _path, _kind, w, _h, _flags):
        self.loads.append(w)
        return 1000 + w


class Icon(unittest.TestCase):
    def run_once(self, u, loaded):
        def send(u, h, msg, which, value=0):
            if msg == T.WM_SETICON:
                u.icons[h, which] = value
            return u.icons.get((h, which), 0)
        with mock.patch.object(T, "find_windows", lambda u, title: list(u.dpi)), mock.patch.object(T, "send", send):
            return T.apply(u, "x", ICO, loaded)

    def test_exact_size_for_the_screen_scaling(self):
        self.assertEqual(T.sizes(96), {T.ICON_BIG: 24, T.ICON_SMALL: 16})
        self.assertEqual(T.sizes(144), {T.ICON_BIG: 36, T.ICON_SMALL: 24})
        self.assertEqual(T.sizes(0)[T.ICON_BIG], 24)

    def test_the_file_has_every_size_the_taskbar_asks_for(self):
        data = ICO.read_bytes()
        have = {data[6 + 16 * i] or 256 for i in range(struct.unpack_from("<H", data, 4)[0])}
        for percent in (100, 125, 150, 175, 200, 250, 300):
            for px in T.sizes(96 * percent // 100).values():
                self.assertIn(px, have | {42}, percent)                 # 175 %: 42 is made from the next size

    def test_set_once_and_again_when_the_browser_replaces_it(self):
        u, loaded = FakeWindows(a=96), {}
        self.assertEqual(self.run_once(u, loaded), 2)
        self.assertEqual(u.icons["a", T.ICON_BIG], 1024)
        self.assertEqual(self.run_once(u, loaded), 0)
        u.icons["a", T.ICON_BIG] = 7
        self.assertEqual(self.run_once(u, loaded), 1)
        self.assertEqual(sorted(u.loads), [16, 24])                     # each size is loaded once

    @unittest.skipUnless(sys.platform == "win32", "Windows only")
    def test_windows_can_read_the_icon_file(self):
        u = T._user32()
        for px in (16, 24, 32, 36, 48):
            self.assertTrue(u.LoadImageW(None, str(ICO), T.IMAGE_ICON, px, px, T.LR_LOADFROMFILE), px)
        self.assertEqual(T.find_windows(u, "no window has this title 4711"), [])


class SeveralDemos(unittest.TestCase):
    def ask(self, answer):
        import app
        with mock.patch.object(app, "browse", return_value=answer):
            return app.Handler.api_post(mock.Mock(), "/api/browse", {"kind": "files"})

    def test_every_picked_file_comes_back(self):
        self.assertEqual(self.ask("C:/d/a b.dem\r\nC:/d/c.dem.zst\n")["paths"], ["C:/d/a b.dem", "C:/d/c.dem.zst"])

    def test_a_parser_crash_ends_the_loading_with_a_message(self):
        import app

        class PanicException(BaseException):
            """what the Rust demo parser raises"""
        with mock.patch.object(app.demo_loader, "load_demo", side_effect=PanicException("range end index")), mock.patch.object(app.traceback, "print_exc"):
            tid = app.start_load("x.dem")
            for _ in range(100):
                if app.TASKS[tid]["done"]:
                    break
                time.sleep(0.02)
        self.assertTrue(app.TASKS[tid]["done"])
        self.assertIn("damaged", app.TASKS[tid]["error"])

    def test_cancel_and_single_file(self):
        self.assertEqual(self.ask("")["paths"], [])
        r = self.ask("C:/HLAE/HLAE.exe")
        self.assertEqual((r["path"], r["paths"]), ("C:/HLAE/HLAE.exe", ["C:/HLAE/HLAE.exe"]))


if __name__ == "__main__":
    unittest.main()
