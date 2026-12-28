# Publishing cs-clipper Studio on GitHub (and getting the .exe)

You do this once; after that a new version is "commit, then tag".

## 1. Put the project on GitHub (easiest way: GitHub Desktop)
1. Make a free account at github.com and install **GitHub Desktop** (desktop.github.com). Sign in.
2. Unzip `cs-clipper-studio.zip`. You get a folder called `cs-clipper`.
3. GitHub Desktop: **File > Add local repository**, pick that folder. It says "not a Git repository": click **create a repository**.
   Name: `cs-clipper-studio`. Leave "License" on None (the project already has one). Click **Create repository**.
4. In the Changes list you should NOT see `config.json`, `dist`, `cache` or `recordings` (they are ignored on purpose).
5. Summary box: `Initial commit`, click **Commit to main**, then **Publish repository**.
   Tip: leave **Keep this code private** ticked for now. You can make it public after you have tested the .exe (step 5).

## 2. Build the .exe (GitHub does it for you, on a Windows machine)
1. On github.com open your repository, tab **Actions**. If it asks to enable workflows, accept.
2. Left side: **Build Windows app**, then **Run workflow** (green button), **Run workflow** again.
3. Wait 5 to 15 minutes. A green tick means it worked (the build includes a self-test of the finished app and the `-insecure` safety tests).
4. Click the finished run, scroll to **Artifacts**, download `cs-clipper-studio`. Unzip it, run `cs-clipper-studio.exe`.
   Windows SmartScreen will say "unknown publisher" (the app is not code-signed): **More info > Run anyway**.
5. If the run is red: open it, click the red step, copy the last 50 lines of the log and send them to Claude.

## 3. Publish a release people can download
1. Repository > **Releases** > **Draft a new release**.
2. **Choose a tag**, type `v3.20`, click **Create new tag: v3.20 on publish**. Title: `cs-clipper Studio 3.20`. For the notes, paste the block of this version from `CHANGELOG.md`.
3. **Publish release.** The build starts by itself and, after 5 to 15 minutes, attaches `cs-clipper-studio.zip` and `SHA256SUMS.txt` to the release.
4. Next version: change code, raise `VERSION` in `app.py`, add a block to `CHANGELOG.md` (the build stops if it is missing), commit and push in GitHub Desktop, make a new release with tag `v3.21`.

## The app's updater
People who have version 3.16 or newer get "Update to v..." in the app as soon as a release has `cs-clipper-studio.zip` and `SHA256SUMS.txt` attached.
- The repository must be **public**. The app can't see releases of a private one.
- The tag must be the version in `app.py` (`VERSION`), with a `v` in front. The build stops with an error if they differ.
- The notes you write for the release are shown in the app. A release marked as **pre-release** or draft is not offered, so you can test one first.
- Protect your GitHub account with two-factor login: whoever can publish a release here can send a program to everyone who updates.

## 4. Make it public and presentable
- Settings > General > bottom: **Change visibility > Public** (do this after step 2 worked).
- On the repository page click the gear next to **About**: add a description and topics (`counter-strike`, `cs2`, `hlae`, `demo`, `python`).
- Add 2 or 3 screenshots to the README (drag an image into the editor on github.com).

## Things to know
- **Artwork:** `web/assets/weapons`, `maps` and `radars` are Valve's Counter-Strike artwork (see `web/assets/NOTICE.md`). Check Valve's content rules before going public.
  To keep them out of the repository, add these lines to `.gitignore` before the first commit: `web/assets/weapons/`, `web/assets/maps/`, `web/assets/radars/`.
  The app still works without them, but the .exe GitHub builds then has no icons or radars either.
- **Antivirus:** unsigned PyInstaller programs are sometimes flagged by mistake. The checksum file and the public build log let people verify what they downloaded.
- **Never** commit `config.json` (it holds your PC's paths); it is already in `.gitignore`.
