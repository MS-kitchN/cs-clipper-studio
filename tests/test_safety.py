"""
Safety tests: CS2 must never be started without -insecure.
Run:  python tests/test_safety.py      (also runs in the build's self-test and in CI)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import recorder  # noqa: E402

CFG = {"hlae_path": r"C:\HLAE\HLAE.exe", "cs2_path": r"C:\Steam\steamapps\common\Counter-Strike Global Offensive",
       "width": 1920, "height": 1080}


def refused(fn, *a):
    try:
        fn(*a)
    except recorder.SafetyError:
        return True
    return False


def run() -> list[str]:
    fails = []

    def check(ok, name):
        if not ok:
            fails.append(name)

    # 1. default command line has the flag
    _, _, cmd = recorder.launch_settings(dict(CFG))
    check("-insecure" in cmd.split(), "default launch has -insecure")

    # 2. extra launch options cannot remove it or add VAC switches
    for extra in ("-secure", "-SECURE", "-insecure -secure", "-vac", "+vac_enabled 1", "-enablevac", "/secure", "-nosecure"):
        _, _, c = recorder.launch_settings({**CFG, "extra_launch_args": extra})
        toks = [t.lower() for t in c.split()]
        check("-insecure" in toks and "-secure" not in toks and not any("vac" in t or "nosecure" in t for t in toks),
              f"extra option {extra!r} is neutralised")
    _, _, c = recorder.launch_settings({**CFG, "extra_launch_args": "-high -threads 8"})
    check("-high" in c and "-threads" in c, "harmless extra options still pass")

    # 3. the final gate refuses a launch without the flag, whoever built the command
    prog = r"C:\Steam\cs2.exe"
    good = ["HLAE.exe", "-customLoader", "-programPath", prog, "-cmdLine", "-steam -insecure -novid"]
    check(not refused(recorder.check_launch, good), "good launch allowed")
    check(refused(recorder.check_launch, ["HLAE.exe", "-programPath", prog, "-cmdLine", "-steam -novid"]), "missing flag refused")
    check(refused(recorder.check_launch, ["HLAE.exe", "-programPath", prog, "-cmdLine", "-insecure -secure"]), "-secure refused")
    check(refused(recorder.check_launch, ["HLAE.exe", "-programPath", prog]), "no cmdline refused")
    check(refused(recorder.check_launch, ["HLAE.exe", "-programPath", r"C:\x\other.exe", "-cmdLine", "-insecure"]), "other program refused")

    # 4. start_hlae itself refuses before anything is spawned
    spawned = []
    real = recorder.subprocess.Popen
    recorder.subprocess.Popen = lambda *a, **k: spawned.append(a)
    try:
        refused(recorder.start_hlae, ["HLAE.exe", "-programPath", prog, "-cmdLine", "-steam -novid"], print)
        check(not spawned, "start_hlae spawns nothing without -insecure")
    finally:
        recorder.subprocess.Popen = real
    return fails


if __name__ == "__main__":
    f = run()
    print("SAFETY TESTS " + ("FAILED: " + "; ".join(f) if f else "OK"))
    sys.exit(1 if f else 0)
