# cs-clipper Studio

**Turn Counter-Strike 2 demos into first-person highlight videos.** Open a demo, tick the kills you want, and the app plays it back in CS2 through [HLAE](https://www.advancedfx.org/), records at up to 4K / 60+ fps and joins the clips with FFmpeg. Everything runs on your own PC. Nothing is uploaded.

[![Build Windows app](https://github.com/MS-kitchN/cs-clipper-studio/actions/workflows/build.yml/badge.svg)](https://github.com/MS-kitchN/cs-clipper-studio/actions/workflows/build.yml)
[**Download the latest release**](https://github.com/MS-kitchN/cs-clipper-studio/releases/latest)

<!-- Add screenshots here: drag an image into this file's editor on github.com -->

> [!WARNING]
> **Read this before you use it**
> - **For demos only. Never use it for matchmaking, FACEIT or any online play.** The app always starts CS2 with `-insecure` (VAC off), so CS2 cannot join protected servers while it runs. Close CS2 afterwards and start it from Steam as usual to play.
> - **Close FACEIT / other anti-cheat clients while recording.** They do not like HLAE.
> - **Unofficial and unsupported by Valve.** This is a fan-made tool, not affiliated with or endorsed by Valve, Steam, FACEIT or HLAE. Use it at your own risk.
> - **Windows SmartScreen / antivirus may warn.** The app is not code-signed, and programs packaged this way are sometimes flagged by mistake. Every release is built in public on GitHub (see the *Actions* tab) and comes with a `SHA256SUMS.txt` so you can verify your download.
> - **CS2 takes over your screen while recording.** Don't click in the game window until it closes by itself.
> - I am not responsible for Bans, always take precaution especially my fellow competitors, for reference, when i make a render, i use an alternate steam account with FACEIT or any AC CLOSED and i restart my computer before playing FACEIT/MM, if you are concerned i implore you to use this on another device or closed environment.
>
> **Checklist before FACEIT or ESEA**
>
> 1. Close CS2, HLAE and the app completely. Check Task Manager.
> 2. Look in `game/csgo/cfg` in your CS2 folder: `cs_clipper_run.cfg` and `cs_clipper_cine.cfg` should not be there. Since 3.12 the app keeps them in its own folder and deletes copies left by older versions the next time it records; if you see them, delete them. Also delete `game/csgo/console.log` if it is still there, and remove ReShade if you installed it.
> 3. In Steam, right-click CS2, open Properties > Installed Files, and click Verify integrity. This repairs modified game files, but it won't delete extra files like ReShade.
> 4. Restart the PC. FACEIT's anti-cheat driver loads when the PC boots, and [FACEIT's support page](https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work) says that to re-enable it and play Counter-Strike on FACEIT, you just restart your PC.
> 5. Launch CS2 through Steam, not a shortcut.
>
> **Strongest option:** keep the playing install untouched. Put a second copy of CS2 in a different Steam library folder, or use a separate Windows user account, just for rendering, with the alt Steam account. FACEIT also lists [using the Anti-Cheat on a virtual machine](https://support.faceit.com/hc/en-us/articles/360015788779-What-is-deemed-to-be-a-cheat) as a bannable offence, so use a VM only for rendering, if at all. If you want certainty about ESEA or FACEIT policy, ask their support directly whether recording demos with HLAE on the same PC is allowed. No public statement from either was found when this was written.

## What you need

| | Needed? | Notes |
|---|---|---|
| Windows 10 / 11, 64-bit | Yes | Windows only |
| **Counter-Strike 2** on Steam | Yes | Steam must be running and logged in |
| **[HLAE](https://www.advancedfx.org/)** | Yes, **separate download** | Unzip it anywhere (the default `C:\Program Files (x86)\HLAE` works out of the box). Use the **latest version**; the live-player HUD needs 2.194.0 or newer. Its own releases: <https://github.com/advancedfx/advancedfx/releases> |
| FFmpeg | **Maybe** | The app looks for HLAE's copy, one on PATH, or a winget install. If Settings shows a red cross next to FFmpeg, run `winget install Gyan.FFmpeg` (then restart the app) or pick `ffmpeg.exe` yourself under Settings. Without it the video cannot be encoded and the colour preview stays empty |
| Python | **No** | Built into the app |
| A GPU that can run CS2 at your target resolution | Yes | 4K recording is demanding; start with 1080p to test |
| Free disk space | Yes | Raw takes are large. Keep tens of GB free for long 4K jobs |
| Internet | Optional | Only for player profile pictures (public Steam profiles) and the item pictures in the skin picker |
| **[DemoTools2.dll](https://github.com/janglijoshi/DemoTools2/releases)** | **Only for the skin changer**, separate download | **Required for skins to work.** Without it the skin picker does nothing. Download `DemoTools2.dll` from the Releases page of [janglijoshi/DemoTools2](https://github.com/janglijoshi/DemoTools2) (free, MIT), put it in a folder of its own and choose it in the skin changer dialog. Everything else in this app works without it |

HLAE is not bundled on purpose: it must match the current CS2 version, and you should get it from its official source. The same goes for DemoTools2.dll: it is someone else's software, it is not included in this app, and a DLL runs inside the game with full access, so only download it from its author's page. This app always starts CS2 with `-insecure`, which DemoTools2 also requires.

## Install

1. Download `cs-clipper-studio.zip` from the [latest release](https://github.com/MS-kitchN/cs-clipper-studio/releases/latest) and **extract it** (right-click, Extract All). Don't run it from inside the zip.
2. Open the extracted folder and double-click **`cs-clipper-studio.exe`**. If Windows says *"Windows protected your PC"*, click **More info, then Run anyway**.
3. Open **Settings** and check that HLAE is found (it shows the HLAE version). If not, point it to `HLAE.exe`.

Keep the folder together: the exe needs the files next to it. Your settings and cache are stored in `%LOCALAPPDATA%\cs-clipper-studio`. To remove the app, delete the folder and that data folder.

## Use it

1. **Open demo**: one or more `.dem` / `.dem.zst` files (for example FACEIT demos). Hold Ctrl or Shift in the file window to pick several; they are read one after the other. *Settings > Working with several demos* chooses whether all demos share the same video settings or each demo keeps its own.
2. Pick a player at the top, then tick kills or whole rounds.
3. **Video generator**: set resolution, FPS and the extras, then **Add to queue**.
4. **Render queue**, then **Start job**. You will see a short *-insecure* confirmation, then CS2 opens, plays the demo, records and closes by itself.
5. Use **Open job folder** to get your videos.

Tip: do a short test first with **Settings, Run HUD test**.

## Features

- Kill list with weapon icons and flags (headshot, wallbang, through smoke, flash assist), grouped by team side with player avatars
- Radar of the kills using the real CS2 radars. Maps with two floors (Nuke, Vertigo, Train) show both with an Upper / Lower switch
- **Live-player HUD** (health, ammo, money) through HLAE's `mirv_pov`
- Custom **skybox** (HLAE `mirv_sky`), **Stretch 4:3** rendering (CS2 draws 4:3, e.g. 1440x1080, and the video is stretched to 16:9), colour correction with a preview on real map pictures that follows the sliders as you drag (`web/grade.js`), motion blur, depth of field, film grain, vignette
- **Sequence editor**: a timeline per round with draggable clip blocks (move, trim by the edges), kill markers that show which kills are inside each clip, exact start/end steppers, reorderable video order, undo/redo (Ctrl+Z / Ctrl+Y) and a confirmation for every change
- **Effects at a kill** (3.20): in the sequence editor, *+ Effect* next to a kill adds X-ray, slow motion, a zoom, a color look, no HUD or your own console commands, just for that moment. The kinds are in `moments.py` (one line per kind), the page part is `web/moments.js`.
- **Crossfades are safe**: with a crossfade on, every clip is recorded a little longer on both sides, so kills near a clip edge are not lost in the blend
- **Look and layout** (3.17): 10 themes plus one you make from a color, accent colors, five layouts, and panels you can resize. The code is `web/look.js`; theme colors are at the top of `web/style.css`.
- **Updates** (3.16): the app can check GitHub for a newer version when it starts (switch in Settings) and install it. The download is compared with the release's SHA-256 checksum, and the old version is put back if anything fails.
- **In-game elements** (like the reference tools): change the sky and cloud colours, killfeed colours and look, smoke, grenade-trail and team-marker colours, and reduce the flashbang effect. The killfeed can also single out the watched player: a colored box around his kills only, or his kills only with the others hidden (HLAE has one name color per side, so one player can't have his own name color). Every row is off until ticked
- **X-Ray**: CS2's spectator outline through walls, recolourable per team. (CS2 and HLAE offer no solid-fill or skeleton X-ray, so none is faked.) CS2 only draws it for spectators, so with the live-player HUD the X-ray parts are recorded in a second CS2 session and blended in
- **Who is talking (new in 3.9)**: a small list of the players who are talking, like the one in CS2 (speaker icon + name, T/CT colour strip). The demo stores every voice packet with its speaker and tick, so the list is drawn from that and laid over the finished video. It can follow the voice choice: with *Whose voices you hear* set to your team, only your team's names appear.
- **Whose voices you hear** (Player voices, in the render preset card): everyone, only the watched player's team, only the enemy team, or only the watched player.
- **Cinematic shots** (in the sequence editor; *Settings > Appearance and layout* can bring back the separate Cinematic tab): give any clip a third-person camera shot instead of the player's eyes. 25 shots: *Low front, tilted*, *Head follow*, *Low front, cut to head*, *Tripod*, *Floor cam*, *Slider*, *Track alongside*, *Hero low angle*, *POV pull-out*, *Reveal pull-back*, *Face close-up*, *Dolly zoom*, *Orbit*, *Full spin*, *Spiral rise*, *Front sweep*, *Fly-by*, *Chase cam*, *Over the shoulder*, *Side track*, *Ground skim*, *Crane up*, *Drone circle*, *Top-down follow* and *Kill cam*. Pick the shot, when it happens (first seconds, last seconds, around the first or last kill, whole clip) and how long.
  - **How the camera moves** (for all shots or per clip): *Bolted to his head* (3.18: hangs on the head of the player's model, so lean, recoil, peeks and crouches move the picture), *Floats with him* (3.18: travels with his body, hardly turns), *Follow, no turning* (it travels with him but keeps its own direction, lined up with where he looks at the kill), *Straight track*, *Fixed, pans to him*, *Fixed, no movement*, or *Turns with him* (how it worked before 3.13).
  - **Tweaks** per clip: camera angle around him, looseness, lens, height, tilt, sway or head motion, how much it turns with him, mirror, smooth or constant speed. Clips with a shot can have their own motion blur.
  - The shots are made from the player's real movement in the demo and played back with HLAE's camera path (`mirv_campath`). The source is `cinematic.py`: one small function per shot, one table for the camera types. The two cameras on the player's model are played by `head_camera.js` through HLAE's scripting (`mirv_script_load`), because a demo does not store how his head moves.
- **Player voices**: plays the voice chat if the demo contains it (needs *Record audio*). Choose whose: everyone, your team (the player the clip follows), the enemy team, or only that player
- **Environment**: falling snow, blizzard, rain, embers or dust motes, plus fog and lightning flashes, with a live preview on map pictures. These are drawn over the finished video by the app itself (they also cover the HUD and do not hide behind walls)
- **Killfeed colours** by team, or by the watched player against the enemy; **viewmodel** editor with presets, hand and no value limits (the sliders start at a normal range and any number you type is accepted); slider values can be typed in; colour changes show live in the overlay preview; a slim, long mouse shape
- **Skin changer**: pick knife, gloves, agents and gun finishes (wear, pattern, StatTrak, name tag) per player in the app. It writes them into the free DemoTools2 DLL's config before each render, so you never open its menu (the DLL is not included, you download it yourself)
- **Input overlay** (keyboard keys and mouse buttons) drawn from the demo data, with presets and custom colours, border thickness, corner rounding and mouse shape. A preview shows how big it is on a 16:9 and a 4:3 picture (with a rough HUD guide), you can drag it anywhere on the video (it snaps to the edges and the middle) or pick one of the position presets
- **Camera and weapon**: weapon bob and recoil, viewmodel, hand, the classic AWP / scout scope (`cl_sniper_show_inaccuracy 0`) and first-person bullet tracers on/off (`r_drawtracers_firstperson`)
- **Kills at the end of a round are not cut off**: a round ends the moment the last enemy dies, so those clips now run past the round end (at least 2 seconds after it, and never into the next round)
- Render queue with progress, per-job diagnostics export, music and transitions
- Dark and light themes

## How the safety lock works

Recording can't cost you a ban because VAC is switched off for the session, and the app refuses to do anything else:

- `-insecure` is hard-coded in the launch command. Extra launch options can't remove it, and any VAC/secure switch you type there is dropped.
- One launch function is the only way the app starts CS2. It checks the final command and refuses to start anything without `-insecure`.
- The app won't start a job if CS2 is already running (a normal, VAC-secured CS2 would otherwise be reused).
- After launch it asks Windows for the real command line of `cs2.exe` and shows **verified**; if the flag is missing it closes CS2 at once.
- Automated tests (`tests/test_safety.py`) run on every build. A change that removes the lock fails the build.

Since the source is open, anyone can edit their own copy. The guarantee covers the released app only.

## Not tested yet

These features are built but I have not been able to check them in a real CS2 + HLAE session, so treat them as experimental and expect some rough edges:

- Player voices, including the choice of everyone / my team / enemy team / only the watched player (it works out each player's slot number and team from the demo and sets `tv_listen_voice_indices`; I could not check that the slot numbers match the game's voice slots)
- TrueView
- ReShade presets
- X-Ray and X-Ray colours. 3.20 records X-ray in its own session because it did not show under the live-player HUD in a real render; the new way is tested with simulated recordings, not in the game yet
- Effects at a kill (3.20): slow motion, color look and the X-ray blend are tested with FFmpeg on simulated recordings; zoom and *Keep the live HUD (experiment)* only against a stand-in for HLAE
- Killfeed colours "watched player vs the enemy": the setting applies to every player in the job (each clip uses the player it follows as the "watched" one)
- Killfeed appearance
- Skybox presets: not all of them have been tested
- The 4K preset and frame rates above 120 FPS
- HUD modes: only the live-player HUD has been tested
- Background music
- Depth of field (DOF)
- Who is talking list (3.9): checked on a real demo with FFmpeg here (names, team filter, position), not yet in a real render on Windows. It only exists for demos that contain voice. Also unconfirmed: that a player's demo slot number is the same number CS2 uses for its voice bitfield (team-only voices depend on it)
- Head camera on other agents (3.18, `head_camera.js`). Confirmed in the game on 3.19: the script found the point `clip_limit` and the shot followed his head. Both agent models seen so far have that point; others may not. If it finds none, the shot uses the plain camera path and the job log says so.
- Cinematic cameras (rebuilt in 3.13): not run in the game since the rebuild. Fixed cameras can end up inside a wall (they are not checked against the map; use *Tweak > Angle* or the distance). After each recording the job log says whether the camera path was really running (*Cinematic camera check*); if the clocks of the game and the path disagree, the app switches on *Sync camera to game clock* for the next recording. *Follow timing* is there in case he slips sideways in the picture when he starts or stops. The per-shot motion blur (`mirv_streams record fps` per clip) and the Kill cam are untested too.
- The sharp taskbar icon (3.15, `taskbar_icon.py`): written from the Windows documentation, not tried on Windows yet.
- Installing an update from inside the app (3.16, `updater.py`): tested with stand-in programs, not with a real release on Windows yet.
- Killfeed for the watched player only (3.14): written from HLAE's source code (`mirv_deathmsg filter ... attackerIsLocal` and `block`), not seen in the game yet.
- Recording scripts outside the CS2 folder (3.12): HLAE documents this (`USRLOCALCSGO`, its "moviemaking config parent folder"), but this app's use of it has not been run in the game. If CS2 can't open the script, the app closes it and tries once more with the CS2 cfg folder. If your video suddenly has different graphics settings, turn off *Settings > Keep recording scripts out of the CS2 folder*.
- New in 3.5 (written from public documentation, not run in the game): the classic AWP / scout scope, the first-person tracers option, the extra recording time after a round-ending kill, and the free input overlay position

## Known limitations

- **Early project.** Developed and tested on Windows 11 with CS2 and HLAE 2.194.0. Other setups may need adjustments. CS2 or HLAE updates can break recording until the app is updated.
- **Live HUD needs one CS2 session per player.** A job with kills from three players starts CS2 three times.
- **Radar calibration** was verified against real demos on Inferno; other maps use published values and are checked automatically against the demo (a generated radar is used if one doesn't fit). Overpass, Vertigo and a few maps have no map picture, so they use a generated card.
- **Skybox presets:** only the Italy sky path is confirmed in HLAE's documentation. Other presets may need a custom path (see the Skybox dialog).
- **Skins** are done by DemoTools2, a third-party DLL that is not included. This app only chooses the skins and writes DemoTools2's config file (`DemoTools2.cfg`, next to the DLL, original backed up) before CS2 starts; the file format was taken from the DLL's own documentation text, and I could not run the DLL itself. If a skin does not show, read `DemoTools2.log` next to the DLL, and try *Allow models nobody in the demo has* off/on. Picking a knife, glove or agent model that nobody in the demo has is the least reliable part of DemoTools2 and can crash CS2 on some demo versions. A DLL runs inside the game with full access, so only use files you trust.
- **Steam avatars** come from public Steam profiles (demos only hold Steam IDs). Private profiles or no internet show initials instead. Can be switched off in Settings.
- Windows only.

## Troubleshooting

- **Something went wrong in a job:** open the job card and press **Export diagnostics**. The zip holds the job log, settings and CS2 console log. It contains file paths (which may include your Windows username), so look through it before posting it publicly.
- **"CS2 never appeared" / HLAE not found:** check the paths in Settings and that Steam is running.
- **Skins do not appear:** the skin changer needs `DemoTools2.dll` (see *What you need*), chosen in the dialog and *Use these skins in renders* ticked. Then check `DemoTools2.log` next to the DLL.
- **No video / empty job:** make sure CS2 was not already open before you pressed Start.
- The app's own log is `app.log` in `%LOCALAPPDATA%\cs-clipper-studio`.

## Run from source (developers)

```
pip install -r requirements.txt     # Python 3.12 or 3.13
python app.py
python tests/test_safety.py         # the -insecure tests
python tools/build_exe.py           # build the Windows app into dist/
```

The `.github/workflows/build.yml` workflow builds the exe on a Windows runner. Run it from the *Actions* tab, or push a tag like `v3.1` to publish a release. More in [RELEASING.md](RELEASING.md).

| What | Where |
|---|---|
| Interface | `web/index.html`, `web/style.css`, `web/app.js` |
| Server and API | `app.py` |
| CS2 script generation, safety lock | `recorder.py` |
| Demo parsing | `parse_demo.py`, `demo_loader.py` |
| Radars / map pictures | `radar.py`, `tools/prepare_assets.py` |
| Effects, input overlay | `effects.py`, `input_overlay.py` |

## Credits and legal

- Skins: [DemoTools2](https://github.com/janglijoshi/DemoTools2) by janglijoshi (MIT). It is not bundled; you download and load it yourself.

- Built on [HLAE](https://www.advancedfx.org/) (Half-Life Advanced Effects), [demoparser2](https://github.com/LaihoE/demoparser) and [FFmpeg](https://ffmpeg.org/).
- Source code: [MIT License](LICENSE).
- **Counter-Strike, CS2 and related artwork belong to Valve Corporation.** The weapon icons, map pictures and radars in `web/assets` are Valve artwork and are *not* covered by the MIT license (see `web/assets/NOTICE.md`). This project is not affiliated with or endorsed by Valve.
- Provided "as is", without warranty of any kind.
