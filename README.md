# cs-clipper Studio

Turn a Counter-Strike 2 demo into first-person highlight videos. Pick a player, tick the kills you want, and
the app drives CS2 (through HLAE) to record them at up to 4K / 60+ fps, then joins the clips with FFmpeg.
Everything runs on your own PC, nothing is uploaded.

Built with Python (standard-library web server), vanilla JS/CSS, [demoparser2](https://github.com/LaihoE/demoparser),
[HLAE](https://www.advancedfx.org/) and FFmpeg. It is an original project and shares no code or art with other clippers.

## Get it

**Windows app (no Python needed):** download `cs-clipper-studio-windows.zip` from the GitHub *Releases* page (or from the
*Actions* tab, job "Build Windows app"), unzip, run `cs-clipper-studio.exe`.

**From source:**
```
setup.bat          (first time: installs the Python packages)
run_studio.bat     (starts the app)
```
Needs Python 3.12 or 3.13 (3.14+ has no demoparser2 build yet).

**Build the exe yourself:** `build_exe.bat` (or `python tools/build_exe.py`). It writes `dist/cs-clipper-studio/` and runs a
self-test on the result. The repository also contains `.github/workflows/build.yml`, which does the same on GitHub: run it
from the *Actions* tab, or push a tag such as `v3.0` to attach the zip to a release.

You also need HLAE (set its path under Settings) and FFmpeg on PATH.

## Use

1. **Open demo** (`.dem`, or `.dem.zst`). Pick a player at the top, tick kills or whole rounds.
2. **Video generator**: set resolution, FPS, overlays, then **Add to queue**.
3. **Render queue**: **Start job**. CS2 opens, plays the demo, records, closes by itself. Do not touch the game window.

Output goes to the job's folder (**Open job folder**). If something goes wrong use **Export diagnostics** on the job card
and send the zip along.

## Safe by design: always `-insecure`

CS2 is started by this app **only** with `-insecure`, which turns VAC off for that session, so recording cannot get an account
banned, and CS2 cannot join official servers until it is closed. This is not a setting:

- the flag is hard-coded, and any `-secure`/`-insecure` typed into extra launch options is stripped;
- before launch the app refuses to start if `cs2.exe` is already running (an already running, VAC-secured CS2 would be reused);
- if either check shows the flag missing, the app shows **missing** and **closes CS2 immediately**; if neither can be read it says so ("unverified") instead of claiming success;
- every launch goes through one function (`start_hlae` in `recorder.py`) that re-checks the final command and raises `SafetyError`
  without starting anything if `-insecure` is missing or a VAC/secure switch is present (explicit checks, not `assert`);
- after launch it asks Windows for cs2.exe's real command line (and reads CS2's own log as a second source);
- `tests/test_safety.py` covers all of this. It runs in CI before the build and inside the exe's self-test, so a change that removes the lock fails the build;
- the status bar always shows the shield, each job shows an `-insecure` tag, and a first-start dialog explains it.

Close FACEIT / other anti-cheat clients before recording, and never use this app for matchmaking.

## Features

- Kill list per player with real weapon icons (headshot, wallbang, smoke, flash flags), team-side chips with Steam avatars
- Radar of where the kills happened using the real CS2 radars. Bundled radars: Ancient, Anubis, Cache, Cobblestone, Dust2, Inferno, Mirage, Nuke, Overpass, Train, Vertigo. Maps with a lower floor (Nuke, Vertigo, Train) layer both floors; a
  **Both / Upper / Lower** switch and hollow markers show which floor a kill was on
- Map picture on cards and jobs; pick any bundled picture or drop your own (`map_images/de_<map>.jpg`)
- Dark and light theme, accent colour
- Input overlay (WASD, mouse, shift/ctrl/jump), colour correction, world tint, motion blur, camera/weapon bob
- **Stretch 4:3** option: CS2 renders at 4:3 (same height, e.g. 1440x1080 for a 1080p video) and FFmpeg stretches it to the output size
- Colour-correction preview on real map pictures (pick the map)
- Queue with progress, per-job diagnostics, FFmpeg join
- No flashing console windows on Windows: every helper program (FFmpeg, process checks) starts hidden (`quiet.py`)

## Live-player HUD (`mirv_pov`)

The HUD of the player you record (health, ammo, money) only appears when CS2 is told **before the demo loads** which
player to follow: `mirv_pov x<steamid64>`. Earlier versions sent it after loading, which does nothing. Now:

- each player in a sequence gets its own CS2 session ("pass"), so a job with kills from 3 players starts CS2 3 times;
- **Settings → Run HUD test** records a 4-second test clip so you can check the HUD works on your setup;
- if it does not, **Export diagnostics** on the job and send it. `console.log` in it shows what `mirv_pov` reported.

Turn "Live-player HUD" off to get one pass and the plain spectator view.

## Steam avatars

Demo files contain only players' Steam IDs, not pictures. Avatars are fetched from each player's public Steam profile
(`steamcommunity.com`), cached in `cache/avatars/`, and fall back to a coloured initial if offline or the profile is private.
Turn off under **Settings → Appearance → Steam avatars**.

## Skybox

**Additional → Skybox** uses HLAE's `mirv_sky` command (HLAE 2.187+): pick a sky material, override the sky colour, switch clouds
on/off or recolour them. It is applied once the demo has loaded, so it affects the recording only. Only the Italy sky path is confirmed
in HLAE's own documentation; the other presets follow the same `materials/skybox/<name>.vmat_c` pattern and may need correcting. If one does
nothing, the job's diagnostics (`console.log`) show what `mirv_sky` printed. Real names: open `pak01_dir.vpk` with Source2Viewer and
browse `materials/skybox`. Your own HDRI sky is possible too (HLAE wiki: *Source2:mirv_sky*).

## Skin changer / custom DLL

Demos already contain the skins players actually had, so they show up in recordings. HLAE has no built-in feature for swapping skins,
and this project does not ship one. **Additional → Custom DLL (advanced)** loads a DLL you choose with HLAE's official
`mirv_loadlibrary` command, nothing more. A DLL runs inside the game with full access, so only use files you built or fully trust, and
scan them first. The app always starts CS2 with `-insecure`.

## Customizing

| What | Where |
|---|---|
| Interface | `web/index.html`, `web/style.css`, `web/app.js` |
| Server and API | `app.py` |
| CS2 script generation | `recorder.py` (`build_cfg`, `plan_job`) |
| Demo parsing | `parse_demo.py`, `demo_loader.py` |
| Radars / map pictures | `radar.py`, `tools/prepare_assets.py` |
| Input overlay drawing | `input_overlay.py` |

User data (settings, cache, recordings) lives next to the source, or in `%LOCALAPPDATA%\cs-clipper-studio` for the exe.

## Artwork

`web/assets/{weapons,maps,radars}` are Counter-Strike artwork (Valve), not covered by the MIT licence. For a public repository
check Valve's content rules or leave those folders out; the app still works without them (generated cards and radars,
text weapon names). See `web/assets/NOTICE.md`.

## Tested / not tested

Tested here on a real FACEIT demo (Inferno): demo parsing, kill list, radar fit, script generation, multi-pass planning, the UI in
both themes, and a PyInstaller build of the app that parses a demo. **Not tested here:** an actual CS2/HLAE recording run (the
HUD fix, multi-pass, the `-insecure` check), live Steam avatar lookups, Nuke/Vertigo floors with a real demo, and the Windows exe itself.
Radar calibration for maps other than Inferno comes from published values and is checked at runtime against the demo's positions (a map that doesn't fit falls back to a radar generated from player movement).

**What this can't do:** it is open source, so someone who edits their own copy can remove the lock, and nothing in this app stops you from starting CS2 yourself. It guarantees that *this app, as released*, never launches CS2 with VAC on.
