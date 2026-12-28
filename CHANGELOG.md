# Change notes

Shown inside the app (app icon > What's new, and once after an update). For a new version: add a "## number (date)" block at the
top, "### titles" are optional, every note is one line that starts with "- ". Paste the same lines into the GitHub release.

## 3.20 (December 28, 2026)
### New
- Effects at one kill: press "+ Effect" next to a kill in the sequence editor. X-ray, slow motion, zoom, color look, hide the HUD, or your own console commands. They also work for a whole clip or for every kill at once.
- Effects and camera shots show as thin bars under the clip in the timeline. Click one to change it, drag its ends to make it longer or shorter.
- Cinematic shots are picked in the sequence editor now, also "around" one certain kill. Settings > Appearance and layout brings the separate Cinematic tab back.
### Fixed
- X-ray did nothing together with the live-player HUD, because CS2 only draws it for spectators. The X-ray parts are now recorded in a second CS2 session and blended into the clip, with the kill feed only, the spectator HUD or no HUD.

## 3.19 (December 28, 2026)
### Better
- Color correction: the preview now follows the sliders while you drag them.
- "Export diagnostics" now includes the shot and tweaks of every clip, and keeps the logs of the last 20 jobs even if you delete the recording.
### Fixed
- "Bolted to his head" and "Floats with him" could not find the head on CS2's player models and used the normal camera path. They now use a point that these models do have.
- The cinematic camera check was missing from the job log.

## 3.18 (December 27, 2026)
### Cinematic cameras
- New camera "Bolted to his head": the camera hangs on the player's head, so his lean, recoil, peeks and crouches move the whole picture. "Low front, tilted" uses it now.
- New camera "Floats with him": travels with his body, hardly turns, and his head moves around in the picture. "Head follow" uses it now.
- Both work with every shot except the Kill cam (Camera column on the Cinematic tab).
- Wider lens on the front shots, so movement looks stronger.
- New tweaks for these cameras: Head motion and Turn with him.
- The job log says whether the camera was really attached. If it couldn't be, the shot still records with a normal camera path.

## 3.17 (December 27, 2026)
### New
- Themes: Black (much darker), Navy, Violet, Forest, Wine, Coffee, Sand and Ice, next to Dark and Light. You can also make your own from one color.
- Layouts: Classic, Compact, Mirrored, Top bar and Kills first, or choose each part yourself (navigation, demo list, radar, spacing).
- Drag the edge of the demo list, or the gap between the kills and the radar, to resize them. Double-click to reset.
- The radar can be hidden with one click to give the kills more room.
- After an update, the app shows what changed.
### Better
- The Players tab now fits the window. Only the kill list scrolls, and "Add to sequence" is always visible.
- The tabs stay at the top while you scroll the Video generator and Cinematic pages.
- The app icon opens one page with the guide, the change notes and the about text. The separate info button is gone.
- Settings are split into General, Appearance and layout, and Advanced.
- The settings icon now looks like a cog.
- The light/dark button is gone from the side bar. Themes are in Settings > Appearance and layout.

## 3.16 (December 27, 2026)
- The app can check GitHub for a newer version and install it.

## 3.15 (December 27, 2026)
- Open several demos at once.
- Choose between the same settings for every demo and separate settings for each demo.
- Sharper taskbar icon.
- A damaged demo no longer keeps the app loading forever.

## 3.14 (December 26, 2026)
- The killfeed can highlight only the watched player's kills, or hide all other kills.

## 3.13 (December 26, 2026)
- Cinematic cameras no longer turn with the player. New fixed cameras and straight camera tracks.
- New camera tweaks: angle around the player and looseness.
