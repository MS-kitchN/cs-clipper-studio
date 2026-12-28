"""Themes (readable text in every one), the theme list, and the change notes."""
import re, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CSS = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
LOOK = (ROOT / "web" / "look.js").read_text(encoding="utf-8")


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def contrast(a, b):
    """WCAG contrast ratio of two colors (1 = same, 21 = black on white)."""
    def light(c):
        v = [x / 255 / 12.92 if x / 255 <= 0.03928 else ((x / 255 + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]
    x, y = sorted((light(a), light(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def themes():
    out = {}
    for name, block in re.findall(r':root\[data-theme="(\w+)"\], \.tsw[^{]*\{(.*?)\n\}', CSS, re.S):
        out[name] = dict(re.findall(r"--([\w-]+): (#[0-9a-fA-F]{6})\b", block))
        out[name]["light"] = "color-scheme: light" in block
    return out


LIST = re.findall(r"\['(\w+)', '([^']+)', ([01]), '(#\w+)?'\]", LOOK)


class Themes(unittest.TestCase):
    def test_every_theme_in_the_list_has_colors_and_the_other_way_round(self):
        t = themes()
        self.assertEqual({x[0] for x in LIST}, set(t))
        for name, _title, light, _accent in LIST:
            self.assertEqual(t[name]["light"], light == "1", name)

    def test_text_is_readable(self):
        base = themes()["dark"]
        for name, _title, _light, accent in LIST:
            if name == "custom":
                continue
            t = {**base, **{k: v for k, v in themes()[name].items() if k != "light"}}
            for ink, ground, least in (("text", "bg", 7), ("text", "panel", 7), ("text", "raised", 6), ("muted", "bg", 4.5), ("muted", "panel", 4.5), ("muted", "panel2", 4.2),
                                       ("t", "panel", 4.5), ("ct", "panel", 4.5), ("ok", "rail", 4), ("bad", "panel", 4.2), ("primary-ink", "primary", 7)):
                self.assertGreaterEqual(contrast(rgb(t[ink]), rgb(t[ground])), least, f"{name}: {ink} on {ground}")
            self.assertGreaterEqual(contrast(rgb(accent), rgb(t["panel"])), 3.5, f"{name}: accent")

    def test_black_is_darker_than_dark(self):
        t = themes()
        self.assertEqual(t["black"]["bg"], "#000000")
        self.assertLess(sum(rgb(t["black"]["panel"])), sum(rgb(t["dark"]["panel"])) / 2)

    def test_own_theme_is_readable_with_any_color(self):
        block = re.search(r'data-theme="custom"\], \.tsw[^{]*\{(.*?)\n\}', CSS, re.S)[1]
        mixes = dict((n, (int(p) / 100, rgb(c))) for n, p, c in re.findall(r"--(\w+): color-mix\(in srgb, var\(--base\) (\d+)%, (#\w+)\)", block))
        text, muted = (rgb(re.search(rf"--{n}: (#\w+)", block)[1]) for n in ("text", "muted"))
        for base in ("#ffffff", "#ffff00", "#00ffff", "#ff0000", "#000000"):
            for ground in ("bg", "panel", "panel2"):
                p, c = mixes[ground]
                mixed = [p * b + (1 - p) * x for b, x in zip(rgb(base), c)]
                self.assertGreaterEqual(contrast(text, mixed), 7, (base, ground))
                self.assertGreaterEqual(contrast(muted, mixed), 4.5, (base, ground))


class Notes(unittest.TestCase):
    def test_this_version_has_notes_and_they_are_first(self):
        import app
        log = app.changelog()
        self.assertEqual(log[0]["version"], app.VERSION)
        self.assertTrue(all(p["items"] for v in log for p in v["parts"]))
        self.assertEqual([v["version"] for v in log], sorted((v["version"] for v in log), key=lambda s: [int(x) for x in s.split(".")], reverse=True))


if __name__ == "__main__":
    unittest.main()
