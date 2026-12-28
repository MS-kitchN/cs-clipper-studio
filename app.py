"""
app.py - cs-clipper Studio.

A small local web server + the app window. Start it with run_studio.bat (or `python app.py`).
It only listens on your own computer (127.0.0.1); nothing is uploaded anywhere.

  app.py          this file: the server, the render queue
  web/            the interface (index.html, style.css, app.js)
  demo_loader.py  opens demos (unpack, parse, radar picture, cache)
  recorder.py     CS2 script + HLAE + FFmpeg
  effects.py      color / tint / motion blur / edge blur / camera + weapon commands
  input_overlay.py  the key-press overlay
"""

import io
import json
import re
import mimetypes
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
import traceback
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import quiet  # noqa: F401  (must come first: no flashing console windows on Windows)
import avatars
import cinematic
import paths
import demo_loader
import effects
import input_overlay
import moments
import weather
import radar
import recorder
import skins
import talking
import taskbar_icon
import updater

HERE = paths.DATA_DIR
mimetypes.add_type("image/webp", ".webp")
WEB = paths.RES_DIR / "web"
STATE_FILE = HERE / "studio_state.json"
QUEUE_FILE = HERE / "queue.json"
PORT = 8765
VERSION = "3.20"
DIAG_DIR = paths.DATA_DIR / "cache" / "job_logs"
DIAG_FILES = ("cs_clipper_run.cfg", "cinematic_p1.xml", "head_camera_p1.js", "head_camera_p2.js", "selection.json", "settings.json", "console.log", "mirv_pov_console.txt")

LOCK = threading.RLock()


# ================================================================== small helpers

def load_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1), encoding="utf-8")
    tmp.replace(path)


def open_path(path: Path) -> None:
    """Show a file or folder in the file manager."""
    try:
        if sys.platform == "win32":
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                os.startfile(str(path))  # noqa: S606 - a folder the user asked for
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)] if path.is_file() else ["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path if path.is_dir() else path.parent)])
    except Exception:
        pass


BROWSE_SCRIPT = r"""
import sys, json, tkinter as tk
from tkinter import filedialog
kind, title, types = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
if kind == "folder":
    p = filedialog.askdirectory(title=title)
elif kind == "files":                                    # several at once (Ctrl or Shift + click), one per line
    p = "\n".join(filedialog.askopenfilenames(title=title, filetypes=[tuple(t) for t in types] + [("All files", "*.*")]))
else:
    p = filedialog.askopenfilename(title=title, filetypes=[tuple(t) for t in types] + [("All files", "*.*")])
print(p or "")
"""


def browse_main(argv: list) -> None:
    """Entry point of the file-dialog helper process:  app --browse <file|files|folder> <title> <types-json> <result-file>
    The answer goes through a file because a windowed .exe has no console to print to."""
    import contextlib
    kind, title, types, outfile = argv[:4]
    sys.argv = ["browse", kind, title, types]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        exec(BROWSE_SCRIPT, {"__name__": "__browse__"})
    Path(outfile).write_text(buf.getvalue().strip(), encoding="utf-8")


def browse(kind: str, title: str, types: list) -> str:
    """Native file dialog (run in its own process: Tk wants the main thread)."""
    if paths.FROZEN:                       # the .exe starts a copy of itself in dialog mode
        import tempfile
        out = Path(tempfile.mkdtemp(prefix="csc_dlg_")) / "result.txt"
        r = subprocess.run([sys.executable, "--browse", kind, title, json.dumps(types), str(out)],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0 or not out.is_file():
            raise RuntimeError("Could not open a file dialog here - type the path instead.")
        return out.read_text(encoding="utf-8").strip()
    r = subprocess.run([sys.executable, "-c", BROWSE_SCRIPT, kind, title, json.dumps(types)],
                       capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise RuntimeError("Could not open a file dialog here - type the path instead.")
    return r.stdout.strip()


# ================================================================== background tasks (opening demos)

TASKS: dict[str, dict] = {}
DEMOS: dict[str, dict] = {}       # demo id -> parsed data (kept in memory once opened)


def start_load(path: str) -> str:
    tid = uuid.uuid4().hex[:8]
    TASKS[tid] = {"progress": 0.0, "text": "Starting", "done": False, "error": None, "result": None}

    def work():
        t = TASKS[tid]
        try:
            data = demo_loader.load_demo(
                path, progress=lambda f, s: t.update(progress=f, text=s),
                log=lambda s: t.update(text=s))
            DEMOS[data["id"]] = data
            t["result"] = demo_brief(data)
        except BaseException as e:                         # noqa: BLE001 - the demo parser "panics" on a damaged file, and that is not an Exception
            traceback.print_exc()
            t["error"] = ("This file is damaged or is not a CS2 demo. Try downloading it again." if "Panic" in type(e).__name__
                          else str(e) or e.__class__.__name__)
        t["done"] = True

    threading.Thread(target=work, daemon=True).start()
    return tid


# ------------------------------------------------------------------ updates (updater.py)
UPDATE = {"info": None, "at": 0.0, "folder": None, "quit": False}


def update_check(force: bool) -> dict:
    """What GitHub says about the newest version; asked at most once an hour unless you press the button."""
    if force or not UPDATE["info"] or time.time() - UPDATE["at"] > 3600:
        UPDATE["info"], UPDATE["at"] = updater.check(VERSION), time.time()
    return {k: v for k, v in UPDATE["info"].items() if k != "files"}


def update_install() -> str:
    """Download and verify the update in the background. Nothing is replaced yet."""
    if not updater.can_install():
        raise RuntimeError("Only the installed app can update itself. Use the download page.")
    if QUEUE.running:
        raise RuntimeError("A video is being recorded. Install the update when it is finished.")
    if not updater.writable(Path(sys.executable).parent):
        raise RuntimeError("The app's folder is write-protected. Move it out of Program Files, or use the download page.")
    if any(t.get("update") and not t["done"] for t in TASKS.values()):
        raise RuntimeError("The update is already being downloaded.")
    update_check(False)
    tid = uuid.uuid4().hex[:8]
    t = TASKS[tid] = {"progress": 0.0, "text": "Starting", "done": False, "error": None, "result": None, "update": True}

    def work():
        try:
            UPDATE["folder"] = updater.download(UPDATE["info"], lambda f, s: t.update(progress=f, text=s))
            t["result"] = UPDATE["info"]["latest"]
        except Exception as e:                               # noqa: BLE001 - shown in the UI
            traceback.print_exc()
            t["error"] = str(e) or e.__class__.__name__
        t["done"] = True

    threading.Thread(target=work, daemon=True).start()
    return tid


def update_restart() -> None:
    """Hand over to the downloaded version and quit (main() sees UPDATE["quit"])."""
    if not UPDATE["folder"]:
        raise RuntimeError("There is no downloaded update.")
    if QUEUE.running:
        raise RuntimeError("A video is being recorded. Install the update when it is finished.")
    updater.restart(UPDATE["folder"], Path(sys.executable).parent)
    UPDATE["quit"] = True


def demo_brief(d: dict) -> dict:
    return {
        "id": d["id"], "name": d.get("file_name", ""), "map": d.get("map"), "rounds": len(d["rounds"]),
        "kills": len(d["kills"]), "duration_s": d.get("duration_s", 0), "size": d.get("file_size", 0),
        "card_url": d.get("card_url"), "path": d.get("demo_path"), "source_path": d.get("source_path"),
    }


def library() -> list[dict]:
    """Every demo that has been opened before (read from the cache folders)."""
    out = []
    for f in sorted(demo_loader.CACHE_DIR.glob("*/demo.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        try:
            d = json.loads(f.read_text())
            if Path(d.get("demo_path", "")).exists():
                out.append(demo_brief(d))
        except Exception:
            continue
    return out[:30]


def get_demo(did: str) -> dict:
    if did in DEMOS:
        return DEMOS[did]
    f = demo_loader.CACHE_DIR / did / "demo.json"
    if f.exists():
        DEMOS[did] = json.loads(f.read_text())
        return DEMOS[did]
    raise KeyError("Demo not loaded")


# ================================================================== render queue

class Queue:
    """Jobs run one after another in a background thread. Persisted in queue.json."""

    def __init__(self):
        self.jobs: list[dict] = load_json(QUEUE_FILE, [])
        for j in self.jobs:                      # a job that was running when the app closed
            if j["status"] in ("running", "validating"):
                j["status"] = "stopped"
                j["step"] = "Interrupted (the app was closed)"
        self.running = False
        self.stop_flag = False
        self.thread = None

    # ---- bookkeeping
    def save(self):
        with LOCK:
            keep = []
            for j in self.jobs:
                k = dict(j)
                k["log"] = j["log"][-400:]
                keep.append(k)
            save_json(QUEUE_FILE, keep)

    def find(self, jid: str) -> dict:
        for j in self.jobs:
            if j["id"] == jid:
                return j
        raise KeyError("No such job")

    def brief(self, j: dict, log_from=None) -> dict:
        b = {k: v for k, v in j.items() if k not in ("log", "sel")}
        b["log_len"] = len(j["log"])
        if log_from is not None:
            b["log"] = j["log"][log_from:]
        return b

    def log(self, j, text: str):
        for line in str(text).splitlines() or [""]:
            j["log"].append(f"{time.strftime('%H:%M:%S')}  {line}")

    # ---- adding
    def add(self, name, demo: dict, sel: dict, style: dict, kind="render") -> dict:
        cfg = recorder.load_config()
        run = recorder.make_run(cfg, style)
        clips, warnings = recorder.prepare_clips(sel["clips"], sel.get("tickrate", 64), run["preroll_seconds"])
        if not clips:
            raise RuntimeError("The sequence is empty - add some clips first.")
        tr = sel.get("tickrate", 64)
        sel = {**sel, "players": [{"steamid": str(p.get("steamid", "")), "name": p.get("name", "")}
                                  for p in demo.get("players", [])]}
        seconds = sum(c["end_tick"] - c["start_tick"] for c in clips) / tr
        n = run["record_fps"] // run["fps"]
        fps_text = f"{run['fps']} FPS" + (f" ({run['record_fps']} \u2192 {run['fps']} motion blur)" if n > 1 else "")
        job = {
            "id": uuid.uuid4().hex[:10], "name": name or demo.get("file_name", "Job"), "kind": kind,
            "status": "ready", "step": "Ready. Press Start job.", "progress": 0.0,
            "created": time.strftime("%Y-%m-%d %H:%M"),
            "demo": {"id": demo["id"], "name": demo.get("file_name", ""), "map": demo.get("map"),
                     "card_url": demo.get("card_url"), "path": demo.get("demo_path")},
            "sel": sel, "style": style, "warnings": warnings,
            "info": {
                "seconds": round(seconds, 1), "est_bytes": recorder.estimate_bytes(run, seconds),
                "resolution": f"{run['width']}x{run['height']}", "fps_text": fps_text,
                "hud": run["hud_style"], "clips": len(clips),
            },
            "fragments": [{"n": i + 1, "id": c["id"], "start": c["start_tick"], "end": c["end_tick"],
                           "seconds": round((c["end_tick"] - c["start_tick"]) / tr, 1), "player": c["player"],
                           "label": c.get("label", ""), "status": "Waiting"} for i, c in enumerate(clips)],
            "out_dir": "", "result": "", "log": [],
        }
        with LOCK:
            self.jobs.insert(0, job)
            self.save()
        return job

    def remove(self, jid):
        with LOCK:
            j = self.find(jid)
            if j["status"] == "running":
                raise RuntimeError("Stop the job before removing it.")
            self.jobs.remove(j)
            self.save()

    # ---- running
    def start(self, only: str | None = None):
        with LOCK:
            if only:
                j = self.find(only)
                if j["status"] in ("done", "error", "stopped", "ready"):
                    j.update(status="waiting", step="Waiting in the queue", progress=0.0)
            else:
                for j in self.jobs:
                    if j["status"] == "ready":
                        j.update(status="waiting", step="Waiting in the queue")
            self.save()
            if not self.running:
                self.running = True
                self.stop_flag = False
                self.thread = threading.Thread(target=self._worker, daemon=True)
                self.thread.start()

    def stop(self):
        self.stop_flag = True

    def _worker(self):
        try:
            while not self.stop_flag:
                with LOCK:
                    j = next((x for x in reversed(self.jobs) if x["status"] == "waiting"), None)
                if not j:
                    break
                self._run(j)
        finally:
            with LOCK:
                self.running = False
                for x in self.jobs:
                    if x["status"] == "waiting" and self.stop_flag:
                        x.update(status="ready", step="Ready. Press Start job.")
                self.save()

    def _run(self, j: dict):
        def say(frac, text):
            j["progress"], j["step"] = round(frac, 3), text

        def frag(status_by_index):
            for f in j["fragments"]:
                f["status"] = status_by_index(f)

        j.update(status="validating", step="Validating: checking demo path, tools and output folder.", progress=0.02, log=[])
        self.save()
        try:
            cfg = recorder.load_config()
            sel = j["sel"]
            plan = recorder.plan_job(sel, cfg, j["style"], lambda s: self.log(j, s))
            for w in plan["warnings"]:
                self.log(j, "Warning: " + w)
            self.log(j, f"{len(plan['clips'])} clips, ~{plan['seconds']:.0f}s of footage")
            j["out_dir"] = str(Path(plan["run"]["output_dir"]) / plan["out_name"])
            j["status"] = "running"
            say(0.05, "Starting CS2")
            frag(lambda f: "Waiting")

            def progress(frac, text):
                say(frac, text)
                n = None
                if text.startswith("Recording clip"):
                    n = int(text.split()[2])
                elif text.startswith("Encoding clip"):
                    n = int(text.split()[2]) + 1000
                for f in j["fragments"]:
                    if n is None:
                        continue
                    if n >= 1000:
                        f["status"] = "Done" if f["n"] < n - 1000 else ("Encoding" if f["n"] == n - 1000 else f["status"])
                    else:
                        f["status"] = "Recorded" if f["n"] < n else ("Recording" if f["n"] == n else "Waiting")

            out = recorder.execute_job(plan, lambda s: self.log(j, s), lambda: self.stop_flag, progress,
                                       safety=j.setdefault("safety", {}))
            hl = Path(out) / "highlight.mp4" if out else None
            j["out_dir"] = str(out) if out else j["out_dir"]
            j["result"] = str(hl) if hl and hl.exists() else ""
            if self.stop_flag:
                j.update(status="stopped", step="Stopped")
            else:
                frag(lambda f: "Done" if j["result"] or (Path(j["out_dir"]) / "clips").exists() else f["status"])
                j.update(status="done", step="Finished", progress=1.0)
        except BaseException as e:                        # noqa: BLE001 - also the demo parser's "panic", see start_load
            traceback.print_exc()
            self.log(j, "ERROR: " + (str(e) or e.__class__.__name__))
            j.update(status="error", step=str(e).splitlines()[0][:200] if str(e) else "Error")
        self.keep_diagnostics(j)
        self.save()

    def refinalize(self, jid):
        j = self.find(jid)
        if not j["out_dir"]:
            raise RuntimeError("This job has not recorded anything yet.")

        def work():
            j.update(status="running", step="Encoding", progress=0.8)
            try:
                recorder.finalize(Path(j["out_dir"]), recorder.load_config(), lambda s: self.log(j, s),
                                  lambda f, t: j.update(progress=f, step=t))
                hl = Path(j["out_dir"]) / "highlight.mp4"
                j["result"] = str(hl) if hl.exists() else ""
                j.update(status="done", step="Finished", progress=1.0)
            except Exception as e:
                self.log(j, "ERROR: " + str(e))
                j.update(status="error", step=str(e).splitlines()[0][:200])
            self.save()

        threading.Thread(target=work, daemon=True).start()

    @staticmethod
    def keep_diagnostics(j) -> None:
        """Copies the small text files of a job, so "Export diagnostics" still has them after you delete or move the recording."""
        try:
            to = DIAG_DIR / j["id"]
            for name in DIAG_FILES:
                src = Path(j["out_dir"]) / name
                if j["out_dir"] and src.is_file():
                    to.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src, to / name)
            for old in sorted(DIAG_DIR.iterdir(), key=lambda p: p.stat().st_mtime)[:-20]:      # the last 20 jobs are enough
                shutil.rmtree(old, ignore_errors=True)
        except OSError:
            pass

    def diagnostics(self, jid) -> bytes:
        j = self.find(jid)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("job_log.txt", "\n".join(j["log"]))
            info = {"app": VERSION, "python": sys.version, "platform": platform.platform(),
                    "check": recorder.check_setup(recorder.load_config()),
                    "job": {k: v for k, v in j.items() if k not in ("log", "sel")},
                    # the shot and tweaks of every clip; the clips' names, times and kills are in "fragments" above
                    "cinematic": [c.get("cine") for c in (j.get("sel") or {}).get("clips", [])],
                    "effects": [c.get("fx") for c in (j.get("sel") or {}).get("clips", [])]}
            z.writestr("info.json", json.dumps(info, indent=2))
            d = Path(j["out_dir"]) if j["out_dir"] else None
            for name in DIAG_FILES:                       # from the recording folder, or the copy kept when the job ended
                for place in filter(None, (d, DIAG_DIR / jid)):
                    if (place / name).is_file():
                        z.write(place / name, name)
                        break
        return buf.getvalue()


QUEUE = Queue()


# ================================================================== HTTP

def changelog() -> list:
    """CHANGELOG.md as [{version, date, parts: [{title, items}]}], newest first (the "What's new" page)."""
    out = []
    try:
        lines = (paths.RES_DIR / "CHANGELOG.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    for line in lines:
        if m := re.match(r"## (\d+(?:\.\d+)+)(?:\s*\((.+)\))?\s*$", line):
            out.append({"version": m[1], "date": m[2] or "", "parts": []})
        elif out and line.startswith("### "):
            out[-1]["parts"].append({"title": line[4:].strip(), "items": []})
        elif out and line.startswith("- "):
            if not out[-1]["parts"]:
                out[-1]["parts"].append({"title": "", "items": []})
            out[-1]["parts"][-1]["items"].append(line[2:].strip())
    return out


class Handler(BaseHTTPRequestHandler):
    server_version = "cs-clipper"
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):  # quiet
        pass

    # ---- plumbing
    def _send(self, code, body: bytes, ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if "Cache-Control" not in (extra or {}):
            self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj).encode())

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        return json.loads(self.rfile.read(n) or b"{}")

    # ---- routing
    def do_GET(self):
        if not self._host_ok():
            return self._send(403, b"forbidden", "text/plain")
        u = urlparse(self.path)
        path, q = u.path, parse_qs(u.query)
        try:
            if path == "/":                                       # the version goes into the window title and icon address
                page = (WEB / "index.html").read_text(encoding="utf-8").replace("{{VERSION}}", VERSION)
                return self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if path.startswith("/web/"):
                return self._file(WEB / path[5:], base=WEB)
            if path.startswith("/map_images/"):
                return self._file(radar.MAP_IMAGES / path[12:], base=radar.MAP_IMAGES)
            if path == "/api/maps":
                radar.MAP_IMAGES.mkdir(exist_ok=True)
                return self._json({"maps": radar.map_pictures(), "folder": str(radar.MAP_IMAGES)})
            if path.startswith("/api/avatar/"):
                if not recorder.load_config().get("steam_avatars", True):
                    return self._send(404, b"off", "text/plain")
                img = avatars.get_avatar(path.split("/")[3])
                if not img:
                    return self._send(404, b"none", "text/plain")
                return self._send(200, img, "image/jpeg", {"Cache-Control": "max-age=86400"})
            if path.startswith("/cache/"):
                return self._file(demo_loader.CACHE_DIR / path[7:], base=demo_loader.CACHE_DIR)
            if path == "/api/state":
                return self._json(self.api_state())
            if path == "/api/queue":
                return self._json({"jobs": [QUEUE.brief(j) for j in QUEUE.jobs], "running": QUEUE.running,
                                   "cine_sync": bool(recorder.load_config().get("cine_sync"))})
            if path.startswith("/api/queue/") and path.count("/") == 3:
                j = QUEUE.find(path.split("/")[3])
                return self._json(QUEUE.brief(j, int(q.get("log_from", ["0"])[0])))
            if path.startswith("/api/queue/") and path.endswith("/diagnostics.zip"):
                data = QUEUE.diagnostics(path.split("/")[3])
                return self._send(200, data, "application/zip",
                                  {"Content-Disposition": 'attachment; filename="cs-clipper-diagnostics.zip"'})
            if path.startswith("/api/task/"):
                return self._json(TASKS.get(path.split("/")[3], {"error": "unknown task", "done": True}))
            if path.startswith("/api/demo/"):
                return self._json(get_demo(path.split("/")[3]))
            if path == "/api/ping":
                return self._json({"ok": True, "app": "cs-clipper-studio", "version": VERSION})
            if path == "/api/alive":
                PRESENCE["last"], PRESENCE["seen"] = time.time(), True
                return self._json({"ok": True})
            return self._send(404, b"not found", "text/plain")
        except KeyError as e:
            return self._json({"error": str(e)}, 404)
        except Exception as e:
            traceback.print_exc()
            return self._json({"error": str(e)}, 500)

    def do_POST(self):
        if not self._host_ok() or "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._send(403, b"forbidden", "text/plain")
        path = urlparse(self.path).path
        try:
            data = self._body()
            r = self.api_post(path, data)
            if isinstance(r, tuple):                       # (bytes, content-type)
                return self._send(200, r[0], r[1])
            return self._json(r if r is not None else {"ok": True})
        except KeyError as e:
            return self._json({"error": str(e)}, 404)
        except Exception as e:
            traceback.print_exc()
            return self._json({"error": str(e) or e.__class__.__name__}, 400)

    def _file(self, p: Path, base: Path | None = None):
        p = p.resolve()
        if base is not None and base.resolve() not in p.parents:
            return self._send(403, b"forbidden", "text/plain")
        if not p.is_file():
            return self._send(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        if p.suffix in (".js", ".css", ".html"):
            ctype += "; charset=utf-8"
        static = p.suffix.lower() in (".png", ".webp", ".jpg", ".jpeg", ".svg")
        self._send(200, p.read_bytes(), ctype, {"Cache-Control": "max-age=600"} if static else None)

    # ---- API
    def api_state(self):
        cfg = recorder.load_config()
        return {
            "state": load_json(STATE_FILE, {}),
            "config": cfg,
            "check": recorder.check_setup(cfg),
            "library": library(),
            "defaults": recorder.DEFAULT_STYLE,
            "encoders": {k: v[0] for k, v in recorder.ENCODERS.items()},
            "grade_presets": {k: v[0] for k, v in effects.GRADE_PRESETS.items()},
            "world_tints": {k: v[0] for k, v in effects.WORLD_TINTS.items()},
            "grade_values": {k: v[1] for k, v in effects.GRADE_PRESETS.items()}, "world_values": {k: v[1] for k, v in effects.WORLD_TINTS.items()},
            "fx": moments.for_page(),                     # effects at one kill (sequence editor)
            "grade_neutral": effects.NEUTRAL,             # for the live preview (web/grade.js)
            "sky_presets": recorder.SKY_PRESETS,
            "corners": list(input_overlay.CORNERS),
            "cinematic_shots": cinematic.shot_list(), "cinematic_where": cinematic.WHERE, "cinematic_camera": cinematic.CAMERA, "cinematic_on_model": cinematic.ON_MODEL,
            "talking_positions": talking.POSITIONS,
            "version": VERSION, "platform": sys.platform, "changelog": changelog(),
        }

    def api_post(self, path: str, d: dict):
        if path == "/api/bye":                                   # the window is closing
            PRESENCE["bye"] = time.time()
            return None
        if path == "/api/state":
            with LOCK:
                cur = load_json(STATE_FILE, {})
                cur.update(d)
                save_json(STATE_FILE, cur)
            return None
        if path == "/api/config":
            cfg = recorder.load_config()
            cfg.update({k: v for k, v in d.items() if k in recorder.DEFAULT_CONFIG})
            cfg["hlae_path"] = recorder._fix_hlae_path(cfg["hlae_path"])
            recorder.save_config(cfg)
            return {"config": cfg, "check": recorder.check_setup(cfg)}
        if path == "/api/browse":
            picked = browse(d.get("kind", "file"), d.get("title", "Choose"), d.get("types", []))
            return {"path": picked, "paths": [p.strip() for p in picked.splitlines() if p.strip()]}
        if path == "/api/load":
            return {"task": start_load(d["path"])}
        if path == "/api/demo/remove":
            did = d["id"]
            DEMOS.pop(did, None)
            shutil.rmtree(demo_loader.CACHE_DIR / did, ignore_errors=True)
            return None
        if path == "/api/suggest":
            from parse_demo import build_clips
            demo = get_demo(d["demo"])
            kills = [k for k in demo["kills"] if k["attacker_steamid"] == d["steamid"]]
            if d.get("kill_ids"):
                ids = set(d["kill_ids"])
                kills = [k for k in kills if k["id"] in ids]
            clips = build_clips(kills, demo["rounds"], float(d.get("pad", 3.0)), float(d.get("gap", 12.0)), float(d.get("tail", 2.0)))
            if d.get("multi_only"):
                clips = [c for c in clips if c["kills"] > 1]
            return {"clips": clips}
        if path == "/api/preview/grade":
            _cfg = recorder.load_config()
            if not recorder.ffmpeg_ok(_cfg):
                raise RuntimeError(recorder.FFMPEG_HELP)
            ff = recorder.find_ffmpeg(_cfg)
            src = d.get("source") or None
            if src and src.startswith(("/web/assets/maps/", "/map_images/")):      # a bundled / user map picture
                base, rel = ((paths.RES_DIR / "web" / "assets" / "maps", src.split("/maps/", 1)[1]) if src.startswith("/web/")
                             else (radar.MAP_IMAGES, src.split("/map_images/", 1)[1]))
                f = (base / Path(rel).name)                  # name only: no folder tricks
                src = str(f) if f.is_file() else None
            return effects.preview_png(recorder.full_style(d.get("style")), ff, source=src), "image/png"
        if path == "/api/skins/preview":                         # the DemoTools2.cfg text a render of this demo would write
            return {"text": skins.preview(d.get("skin") or {}, d.get("players") or [])}
        if path == "/api/preview/weather":
            from PIL import Image, ImageOps
            src, W, H = d.get("source") or None, 960, 540
            if src and src.startswith(("/web/assets/maps/", "/map_images/")):
                base, rel = ((paths.RES_DIR / "web" / "assets" / "maps", src.split("/maps/", 1)[1]) if src.startswith("/web/")
                             else (radar.MAP_IMAGES, src.split("/map_images/", 1)[1]))
                f = base / Path(rel).name
                src = str(f) if f.is_file() else None
            im = (ImageOps.fit(Image.open(src).convert("RGB"), (W, H), Image.LANCZOS) if src else effects.sample_scene(W, H))
            out = weather.preview_image(d.get("weather") or {}, im, float(d.get("t", 4.0)))
            buf = io.BytesIO()
            out.save(buf, "PNG")
            return buf.getvalue(), "image/png"
        if path == "/api/preview/talking":                       # the "who is talking" list on a dark scene
            from PIL import Image
            im, _ = talking.preview(d.get("talking") or {}, 1080)
            bg = Image.new("RGBA", (max(380, im.width + 40), im.height + 40), (22, 26, 34, 255))
            bg.alpha_composite(im, (20, 20))
            buf = io.BytesIO()
            bg.save(buf, "PNG")
            return buf.getvalue(), "image/png"
        if path == "/api/cinematic/preview":                     # top-down sketch of a camera shot
            shot = d.get("shot")
            if shot not in cinematic.SHOTS:
                raise ValueError("unknown shot")
            return cinematic.preview(shot, min(2.5, max(0.4, float(d.get("distance") or 1.0))), d.get("camera"))
        if path == "/api/preview/inputs":
            h = min(4320, max(540, int(d.get("height") or 1080)))               # the close-up asks for a bigger picture
            im = input_overlay.draw(set(d.get("pressed") if d.get("pressed") is not None else ["W", "A", "M1"]), d.get("inputs") or {}, h)
            buf = io.BytesIO()
            im.save(buf, "PNG")
            return buf.getvalue(), "image/png"
        if path == "/api/queue/add":
            demo = get_demo(d["demo"])
            for c in d["clips"]:                                  # the last kill inside each clip (Cinematic: "around the last kill", kill cam)
                ks = sorted((k for k in demo.get("kills", []) if k.get("attacker_steamid") == c.get("steamid") and k.get("round") == c.get("round")
                             and c["start_tick"] <= k["tick"] <= c["end_tick"]), key=lambda k: k["tick"])
                if ks:
                    c["last_tick"], c["last_victim"] = ks[-1]["tick"], ks[-1].get("victim_steamid") or c.get("last_victim")
            sel = {"demo": demo["demo_path"], "map": demo.get("map"), "tickrate": demo.get("tickrate", 64),
                   "clips": d["clips"], "sequence": d.get("sequence") or [c["id"] for c in d["clips"]]}
            if d.get("map_pic"):
                demo = {**demo, "card_url": d["map_pic"]}
            job = QUEUE.add(d.get("name"), demo, sel, d.get("style") or {})
            return QUEUE.brief(job)
        if path == "/api/queue/hudtest":
            demo = get_demo(d["demo"])
            clip = {**d["clip"], "demo": demo["demo_path"], "map": demo.get("map")}
            sel = recorder.make_hud_test(clip, demo.get("tickrate", 64))
            style = {**(d.get("style") or {}), "hud_style": "live", "concat": False, "close_cs2": True,
                     "motion_blur": 0, "preroll_seconds": 0.5, "grade": effects.default_grade(),
                     "dof": effects.default_dof(), "inputs": {"on": False}, "width": 1280, "height": 720, "fps": 30}
            job = QUEUE.add("HUD test (4 s)", demo, sel, style, kind="hudtest")
            return QUEUE.brief(job)
        if path == "/api/queue/start":
            QUEUE.start(d.get("id"))
            return None
        if path == "/api/queue/stop":
            QUEUE.stop()
            return None
        if path.startswith("/api/queue/"):
            parts = path.split("/")
            jid, action = parts[3], parts[4]
            j = QUEUE.find(jid)
            if action == "remove":
                QUEUE.remove(jid)
                return None
            if action == "script":
                plan = recorder.plan_job(j["sel"], recorder.load_config(), j["style"])
                hook, cs2_exe, cmdline = recorder.launch_settings(plan["run"])
                return {"cfg": plan["cfg_text"], "warnings": plan["warnings"],
                        "launch": {"hook": str(hook), "program": str(cs2_exe), "cmdline": cmdline}}
            if action == "finalize":
                QUEUE.refinalize(jid)
                return None
            if action == "mappic":
                url = str(d.get("url") or "")
                if not url.startswith(("/web/assets/maps/", "/map_images/", "/cache/")):
                    raise RuntimeError("Unknown picture.")
                j["demo"]["card_url"] = url
                QUEUE.save()
                return None
            if action == "reveal":
                what = d.get("what", "out")
                target = Path(j["result"] or j["out_dir"]) if what == "out" else Path(j["demo"]["path"])
                if what == "out" and j["out_dir"]:
                    target = Path(j["result"]) if j["result"] and Path(j["result"]).exists() else Path(j["out_dir"])
                if not target.exists():
                    raise RuntimeError("Nothing there yet.")
                open_path(target)
                return None
        if path == "/api/update/check":
            return update_check(bool(d.get("force")))
        if path == "/api/update/install":
            return {"task": update_install()}
        if path == "/api/update/restart":
            update_restart()
            return None
        if path == "/api/open":
            p = Path(d["path"])
            if p.exists():
                open_path(p)
            return None
        raise KeyError("unknown endpoint " + path)


# ================================================================== start

def find_app_browser():
    """Edge or Chrome, to show the interface in its own window (no tabs or address bar)."""
    cands = []
    if sys.platform == "win32":
        roots = [os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""), os.environ.get("LocalAppData", "")]
        for r in roots:
            cands += [Path(r) / "Microsoft/Edge/Application/msedge.exe", Path(r) / "Google/Chrome/Application/chrome.exe"]
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            if shutil.which(name):
                cands.append(Path(shutil.which(name)))
    return next((str(c) for c in cands if c.is_file()), None)


# The window tells the server it is open ("alive" every few seconds) and when it closes ("bye").
# The app quits when its window is gone. This replaces "wait for the browser process to exit", which is
# unreliable: Edge/Chrome can hand the window to another process and exit at once (first start with a new
# profile), which used to shut the server down under a window that was still open.
PRESENCE = {"last": 0.0, "bye": 0.0, "seen": False}


def window_gone(now: float, started: float) -> bool:
    if PRESENCE["seen"]:
        if PRESENCE["bye"] > PRESENCE["last"] and now - PRESENCE["bye"] > 4:      # closed, and no reload followed
            return True
        return now - PRESENCE["last"] > 180                                      # silent for 3 minutes
    return now - started > 900                                                   # a window never connected


def _already_running() -> int | None:
    """Port of another cs-clipper Studio that is already running, or None."""
    import urllib.request
    for port in range(PORT, PORT + 21):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.6) as r:
                if json.loads(r.read()).get("app") == "cs-clipper-studio":
                    return port
        except Exception:
            continue
    return None


def open_window(url: str):
    exe = find_app_browser()
    if exe:
        try:
            return subprocess.Popen([exe, f"--app={url}", "--window-size=1360,860",
                                     f"--user-data-dir={HERE / 'browser_profile'}", "--no-first-run",
                                     "--no-default-browser-check"])
        except OSError:
            pass
    webbrowser.open(url)
    return None


def selftest() -> int:
    """Used by the build: start the server, fetch the page and the API, check the key libraries, exit."""
    import urllib.request
    problems = []
    for mod in ("demoparser2", "pandas", "numpy", "polars", "pyarrow", "PIL", "zstandard", "tkinter"):
        try:
            __import__(mod)
        except Exception as e:                       # noqa: BLE001
            problems.append(f"import {mod}: {e}")
    try:                                             # the Rust parser calls back into polars/pandas
        import polars, pandas
        polars.DataFrame({"a": [1]}).to_pandas()
        pandas.DataFrame({"a": [1]})
    except Exception as e:                           # noqa: BLE001
        problems.append(f"polars/pandas conversion: {e}")
    try:                                             # the weather layer needs OpenCV inside the build
        import weather
        f = weather.Layer({"particles": "snow", "fog": {"on": True}}, 160, 90).frame(1.0)
        if f.shape != (90, 160, 4):
            problems.append("weather layer: wrong frame shape")
    except Exception as e:                           # noqa: BLE001
        problems.append(f"weather layer: {e}")
    try:                                             # the skin picker needs its item list inside the build
        import skins
        c = skins.catalogue()
        if len(c["weapons"]) < 60 or len(c["agents"]) < 60 or not skins.loadout_lines(
                {"t": {"knife": {"def": 507, "paint": 38}}, "ct": {}}):
            problems.append("skin item list: looks empty or broken")
    except Exception as e:                           # noqa: BLE001
        problems.append(f"skin item list: {e}")
    try:                                             # the -insecure lock must be intact in every build
        sys.path.insert(0, str(paths.RES_DIR))
        from tests import test_quiet, test_safety
        failed = test_safety.run() + test_quiet.run()
        if failed:
            problems.append("safety tests: " + "; ".join(failed))
    except Exception as e:                           # noqa: BLE001
        problems.append(f"safety tests could not run: {e}")
    if not (paths.RES_DIR / "head_camera.js").is_file():
        problems.append("head_camera.js is missing in the build (cinematic shots attached to the player's head)")
    if VERSION not in [c["version"] for c in changelog()]:
        problems.append(f"CHANGELOG.md has no notes for {VERSION} (or is missing in the build)")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    for url in ("/", "/web/app.js", "/web/look.js", "/web/grade.js", "/web/moments.js", "/web/skins.js", "/web/assets/items.json", "/web/assets/weapons/manifest.json", "/web/assets/radars/de_inferno.png",
                "/web/assets/maps/de_inferno.webp", "/api/state", "/api/maps"):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{url}", timeout=10) as r:
                if r.status != 200:
                    problems.append(f"{url}: HTTP {r.status}")
        except Exception as e:                       # noqa: BLE001
            problems.append(f"{url}: {e}")
    httpd.shutdown()
    text = "SELFTEST " + ("FAILED\n  " + "\n  ".join(problems) if problems else "OK")
    print(text)
    for a in sys.argv:                               # a windowed .exe prints nowhere: also write the result to a file
        if a.startswith("--selftest-out="):
            Path(a.split("=", 1)[1]).write_text(text, encoding="utf-8")
    return 1 if problems else 0


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--browse":
        return browse_main(sys.argv[2:])
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    if paths.FROZEN:                                 # windowed exe has no console: keep a log file instead
        log = open(HERE / "app.log", "a", buffering=1, encoding="utf-8")
        sys.stdout = sys.stderr = log
    if len(sys.argv) > 3 and sys.argv[1] == "--apply-update":      # this is the new version, finishing the update
        updater.apply(Path(sys.executable).parent, Path(sys.argv[2]), int(sys.argv[3]))
        return
    after_update = "--updated" in sys.argv or "--update-failed" in sys.argv
    if after_update:
        threading.Thread(target=updater.clean_up, daemon=True).start()
    other = _already_running()
    if other and "--no-window" not in sys.argv:
        print(f"Already running on port {other}; opening a window for it.")
        open_window(f"http://127.0.0.1:{other}/")
        return
    port = PORT
    while True:
        try:
            httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            port += 1
            if port > PORT + 20:
                sys.exit("No free port found.")
    url = f"http://127.0.0.1:{port}/"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"cs-clipper Studio is running at {url}")
    print("Close this window (or press Ctrl+C) to quit.")

    started = time.time()
    if "--no-window" not in sys.argv and "--watch" not in sys.argv:
        for _ in range(40 if after_update else 0):             # the window from before the update is still there and reconnects
            if PRESENCE["seen"]:
                break
            time.sleep(0.25)
        if not PRESENCE["seen"]:
            open_window(url)
        taskbar_icon.keep(f"cs-clipper Studio v{VERSION}", WEB / "assets" / "icon.ico")
    try:
        if "--no-window" in sys.argv:
            while True:
                time.sleep(3600)
        warned = False
        while True:                                  # quit when the window is gone (but never during a render)
            time.sleep(1)
            if UPDATE["quit"]:
                break
            if not window_gone(time.time(), started):
                continue
            if QUEUE.running:
                if not warned:
                    print("Window closed, but a render is still running - leaving it to finish.")
                    warned = True
                continue
            break
    except KeyboardInterrupt:
        pass
    httpd.shutdown()


if __name__ == "__main__":
    main()
