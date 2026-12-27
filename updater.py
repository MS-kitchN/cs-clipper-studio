"""
updater.py - "is there a newer version?" and "install it".

check()     asks GitHub for the newest release of this project (nothing about you or your demos is sent).
download()  downloads its zip, compares it with SHA256SUMS.txt of the same release, unpacks it next to your settings.
restart()   starts the NEW program with --apply-update and lets this one quit. The new program (apply) waits until the old one
            is gone, swaps the program files and starts the app again. If anything goes wrong, the old files are put back.

Only the installed .exe can replace itself. When the app runs from source, the page offers the download page instead.
Your settings, recordings and demos are in another folder (see paths.py) and are never touched.
The version of a release is its tag (v3.16), which must be the same as VERSION in app.py; the build checks that.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

import paths

REPO = "MS-kitchN/cs-clipper-studio"
PAGE = f"https://github.com/{REPO}/releases/latest"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
ZIP, SUMS = "cs-clipper-studio.zip", "SHA256SUMS.txt"
EXE = "cs-clipper-studio" + (".exe" if sys.platform == "win32" else "")
HOSTS = ("github.com", "api.github.com", "objects.githubusercontent.com", "release-assets.githubusercontent.com")
MAX_BYTES = 1_500_000_000                             # a zip bigger than this is not ours
FOLDER = paths.DATA_DIR / "updates"


# ------------------------------------------------------------ versions
def number(text) -> tuple:
    """"v3.10" -> (3, 10), so 3.10 is newer than 3.9. () if it is not a plain version."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+){1,3})", str(text or "").strip())
    if not m:
        return ()
    n = [int(x) for x in m.group(1).split(".")]
    while len(n) > 2 and n[-1] == 0:                  # 3.10.0 is 3.10
        n.pop()
    return tuple(n)


# ------------------------------------------------------------ GitHub
def _allowed(url: str) -> bool:
    u = urlsplit(url)
    return u.scheme == "https" and u.hostname in HOSTS and u.port in (None, 443)


class _OnlyGitHub(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl):
            raise RuntimeError("The download was redirected away from GitHub, so it was stopped.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open(url: str, timeout=20):
    if not _allowed(url):
        raise RuntimeError("Updates are only downloaded from GitHub.")
    req = urllib.request.Request(url, headers={"User-Agent": "cs-clipper-studio", "Accept": "application/vnd.github+json, */*"})
    return urllib.request.build_opener(_OnlyGitHub).open(req, timeout=timeout)


def can_install() -> bool:
    return paths.FROZEN and sys.platform == "win32"


def check(current: str) -> dict:
    """{current, latest, newer, ready, can_install, notes, page}. Raises RuntimeError with a readable reason."""
    try:
        with _open(API) as r:
            rel = json.loads(r.read(2_000_000))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise RuntimeError("No public release was found. The GitHub repository is private or has no release yet.") from None
        if e.code in (403, 429):
            raise RuntimeError("GitHub is limiting requests from your connection. Try again in an hour.") from None
        raise RuntimeError(f"GitHub answered with an error ({e.code}). Try again later.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        raise RuntimeError("Could not reach GitHub. Check your internet connection.") from None
    except ValueError:
        raise RuntimeError("GitHub sent an answer the app could not read. Try again later.") from None
    latest = number(rel.get("tag_name"))
    files = {a.get("name"): a.get("browser_download_url") for a in rel.get("assets") or []}
    return {"current": current, "latest": ".".join(map(str, latest)), "newer": bool(latest) and latest > number(current),
            "ready": ZIP in files and SUMS in files,           # the build attaches them 5-15 minutes after publishing
            "can_install": can_install(), "notes": str(rel.get("body") or "")[:6000], "page": PAGE,
            "files": {k: files.get(k) for k in (ZIP, SUMS)}}


# ------------------------------------------------------------ download and unpack
def wanted_sum(text: str) -> str:
    """The checksum of our zip from SHA256SUMS.txt ("<64 hex>  <file name>")."""
    for line in text.splitlines():
        m = re.fullmatch(r"\s*([0-9a-fA-F]{64})\s+\*?(\S+)\s*", line)
        if m and m.group(2) == ZIP:
            return m.group(1).lower()
    raise RuntimeError("The release has no checksum for the download, so it was not installed.")


def unpack(zip_path: Path, dst: Path) -> None:
    """Unpack, refusing files that would land outside dst."""
    with zipfile.ZipFile(zip_path) as z:
        if sum(i.file_size for i in z.infolist()) > 3 * MAX_BYTES:
            raise RuntimeError("The download is far bigger than expected, so it was not installed.")
        for i in z.infolist():
            i.filename = i.filename.replace("\\", "/")
            p = PurePosixPath(i.filename)
            if p.is_absolute() or ".." in p.parts or ":" in i.filename:
                raise RuntimeError("The download contains an unsafe file name, so it was not installed.")
            z.extract(i, dst)
    if not (dst / EXE).is_file() or not (dst / "_internal").is_dir():
        raise RuntimeError("The download does not look like cs-clipper Studio, so it was not installed.")


def writable(folder: Path) -> bool:
    try:
        probe = folder / ".update-test"
        probe.write_text("x")
        probe.unlink()
        return True
    except OSError:
        return False


def download(info: dict, progress=lambda f, text: None) -> Path:
    """Download, verify and unpack the release described by check(). Returns the folder with the new program."""
    if not info.get("newer") or not info.get("ready"):
        raise RuntimeError("There is no update to install.")
    shutil.rmtree(FOLDER, ignore_errors=True)
    FOLDER.mkdir(parents=True, exist_ok=True)
    try:
        progress(0.01, "Reading the checksum")
        with _open(info["files"][SUMS]) as r:
            want = wanted_sum(r.read(10_000).decode("ascii", "replace"))
        zip_path, sha, got = FOLDER / ZIP, hashlib.sha256(), 0
        with _open(info["files"][ZIP], timeout=60) as r, open(zip_path, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            while chunk := r.read(1 << 20):
                got += len(chunk)
                if got > MAX_BYTES:
                    raise RuntimeError("The download is far bigger than expected, so it was stopped.")
                sha.update(chunk)
                f.write(chunk)
                progress(0.02 + 0.83 * (got / total if total else 0.5), f"Downloading {got >> 20} MB" + (f" of {total >> 20} MB" if total else ""))
        progress(0.86, "Checking the download")
        if sha.hexdigest() != want:
            raise RuntimeError("The download is damaged (its checksum is wrong), so it was not installed. Try again.")
        progress(0.88, "Unpacking")
        new = FOLDER / "new"
        unpack(zip_path, new)
        zip_path.unlink()
        progress(1.0, "Ready to install")
        return new
    except BaseException as e:
        shutil.rmtree(FOLDER, ignore_errors=True)
        if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
            raise RuntimeError("The download was interrupted. Check your internet connection and try again.") from None
        raise


# ------------------------------------------------------------ swapping the program files
def restart(new: Path, target: Path) -> None:
    """Start the new program in "apply" mode. The caller must quit right after this."""
    flags = 0x00000008 | 0x00000200 if sys.platform == "win32" else 0        # own process, survives this one
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI_", "_MEI"))}      # PyInstaller: a fresh start, not a child
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([str(new / EXE), "--apply-update", str(target), str(os.getpid())], cwd=str(new), env=env, creationflags=flags, close_fds=True)


def running(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.OpenProcess.restype = ctypes.c_void_p
        h = k.OpenProcess(0x00100000, False, pid)                            # SYNCHRONIZE
        if not h:
            return False
        try:
            return k.WaitForSingleObject(ctypes.c_void_p(h), 0) == 0x102     # still running
        finally:
            k.CloseHandle(ctypes.c_void_p(h))
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _retry(action, tries=40):
    """Windows and virus scanners keep files locked for a moment after a program ends."""
    for n in range(tries):
        try:
            return action()
        except OSError:
            if n == tries - 1:
                raise
            time.sleep(0.25)


def swap(new: Path, target: Path) -> None:
    """Replace the program files in target by those in new. Other files in that folder stay. All or nothing."""
    old = target / ".old-version"
    shutil.rmtree(old, ignore_errors=True)
    old.mkdir()
    moved, copied = [], []
    try:
        for item in sorted(new.iterdir()):
            here = target / item.name
            if here.exists():
                _retry(lambda: here.rename(old / item.name))
                moved.append(item.name)
            copied.append(item.name)
            shutil.copytree(item, here) if item.is_dir() else shutil.copy2(item, here)
    except BaseException:
        for name in copied:                                                  # put everything back
            here = target / name
            shutil.rmtree(here, ignore_errors=True) if here.is_dir() else here.unlink(missing_ok=True)
        for name in moved:
            _retry(lambda: (old / name).rename(target / name))
        shutil.rmtree(old, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)


def apply(new: Path, target: Path, pid: int, log=print) -> bool:
    """Runs inside the new program: wait for the old one, swap, start the app again. True = updated."""
    end = time.time() + 60
    while running(pid) and time.time() < end:
        time.sleep(0.25)
    ok = False
    try:
        if running(pid):
            raise RuntimeError("the old version did not close")
        swap(new, target)
        ok = True
        log(f"Update installed in {target}")
    except Exception as e:                                                   # noqa: BLE001
        log(f"Update failed, the old version was kept: {e}")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("_PYI_", "_MEI"))}
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen([str(target / EXE), "--updated" if ok else "--update-failed"], cwd=str(target), env=env, close_fds=True)
    return ok


def clean_up() -> None:
    """After an update: remove the downloaded files (the program that did the swap needs a moment to end)."""
    for _ in range(20):
        shutil.rmtree(FOLDER, ignore_errors=True)
        if not FOLDER.exists():
            return
        time.sleep(0.5)
