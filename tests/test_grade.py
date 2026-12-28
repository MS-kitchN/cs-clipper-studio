"""The live color preview (web/grade.js) must look like FFmpeg's result (effects.py). Run: python tests/test_grade.py"""
import base64, io, json, shutil, subprocess, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import effects, recorder                                                          # noqa: E402

GRADE = ROOT / "web" / "grade.js"
META = {"grade_neutral": effects.NEUTRAL, "grade_values": {k: v[1] for k, v in effects.GRADE_PRESETS.items()},
        "world_values": {k: v[1] for k, v in effects.WORLD_TINTS.items()}}
NEW = effects.default_grade()
LOOKS = ([{**NEW, "preset": k, "grain": -v[1].get("grain", 0)} for k, v in effects.GRADE_PRESETS.items()]      # grain is random: left out
         + [{**NEW, "world": k} for k in effects.WORLD_TINTS]
         + [{**NEW, k: v} for k in ("brightness", "contrast", "saturation", "gamma", "temperature", "tint") for v in (-100, 60)]
         + [{**NEW, "sharpness": 80}, {**NEW, "vignette": 80}, {**NEW, "preset": "warm", "strength": 52, "world": "night", "world_strength": 15, "tint": 9}])
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


class Numbers(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_same_sums_as_the_app(self):
        js = GRADE.read_text(encoding="utf-8") + f"\nconsole.log(JSON.stringify({json.dumps(LOOKS)}.map(g => gradeNumbers(g, {json.dumps(META)}))));"
        got = json.loads(subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8").stdout)
        for g, a in zip(LOOKS, got):
            b = effects.grade_params({"grade": g})
            for k in b:
                self.assertAlmostEqual(a[k], b[k], places=6, msg=(g, k))


@unittest.skipUnless(sync_playwright and shutil.which("ffmpeg"), "needs Playwright and FFmpeg (optional, for developers)")
class Picture(unittest.TestCase):
    def test_looks_like_ffmpeg(self):
        import numpy as np
        from PIL import Image
        src = str(ROOT / "web" / "assets" / "maps" / "de_anubis.webp")
        real = lambda g: effects.preview_png(recorder.full_style({"grade": g, "dof": {"on": False}}), "ffmpeg", source=src)
        pixels = lambda b: np.asarray(Image.open(io.BytesIO(b)).convert("RGB")).astype(int)
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
            page = browser.new_page()
            page.set_content("<canvas id=c></canvas>")
            page.add_script_tag(path=str(GRADE))
            page.evaluate("u => { window.v = gradeView(document.querySelector('#c')); return v.load(u); }", "data:image/png;base64," + base64.b64encode(real(NEW)).decode())
            for g in LOOKS:
                url = page.evaluate("([g, m]) => { v.draw(gradeNumbers(g, m)); return document.querySelector('#c').toDataURL(); }", [g, META])
                self.assertLess(abs(pixels(base64.b64decode(url.split(",")[1])) - pixels(real(g))).mean(), 2.5, g)
            browser.close()


if __name__ == "__main__":
    unittest.main()
