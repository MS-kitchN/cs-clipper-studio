"""
Build the Windows app (a folder with cs-clipper-studio.exe) with PyInstaller.

  pip install -r requirements.txt pyinstaller
  python tools/build_exe.py

Result: dist/cs-clipper-studio/  (zip that folder to share it). Runs a self-test on the finished app.
Also works on Linux/macOS (without the .exe icon), which is how the build is checked in CI.
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "cs-clipper-studio"


def main():
    sep = os.pathsep
    cmd = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--name", NAME,
        "--add-data", f"{ROOT / 'web'}{sep}web", "--add-data", f"{ROOT / 'tests'}{sep}tests", "--add-data", f"{ROOT / 'CHANGELOG.md'}{sep}.",
        "--add-data", f"{ROOT / 'head_camera.js'}{sep}.",
        "--collect-all", "demoparser2", "--collect-all", "polars", "--collect-all", "pyarrow", "--collect-all", "cv2",
        "--copy-metadata", "demoparser2", "--copy-metadata", "polars", "--copy-metadata", "pyarrow",
        "--hidden-import", "tkinter", "--hidden-import", "tkinter.filedialog",
        "--exclude-module", "matplotlib", "--exclude-module", "scipy", "--exclude-module", "IPython",
        "--exclude-module", "pytest", "--exclude-module", "numba",
        "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
    ]
    if sys.platform == "win32":
        cmd += ["--windowed", "--icon", str(ROOT / "web" / "assets" / "icon.ico")]
    cmd.append(str(ROOT / "app.py"))
    print(" ".join(cmd))
    subprocess.run(cmd, check=True, cwd=ROOT)

    out = ROOT / "dist" / NAME
    exe = out / (NAME + (".exe" if sys.platform == "win32" else ""))
    for extra in ("README.md", "LICENSE", "CHANGELOG.md"):
        if (ROOT / extra).exists():
            shutil.copy(ROOT / extra, out / extra)
    print("Self-test ...")
    env = dict(os.environ, CS_CLIPPER_DATA=str(ROOT / "build" / "selftest-data"))
    result = ROOT / "build" / "selftest-result.txt"
    result.unlink(missing_ok=True)
    r = subprocess.run([str(exe), "--selftest", f"--selftest-out={result}"], capture_output=True, text=True, timeout=300, env=env)
    text = result.read_text(encoding="utf-8") if result.exists() else (r.stdout + r.stderr)
    print(text)
    if "SELFTEST OK" not in text:
        sys.exit("Self-test failed: the built app is missing something.")
    print(f"Built: {out}")


if __name__ == "__main__":
    main()
