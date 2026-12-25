# About the pictures in this folder

`weapons/`, `maps/` and `radars/` hold Counter-Strike 2 artwork (weapon icons, map screenshots, radar
overviews). That artwork belongs to Valve, it is not covered by this project's MIT license, and it was added
by the app's author for personal use.

If you publish this project in a public repository, check Valve's content rules first, or leave these three
folders out of the repository. The app still runs without them: map cards fall back to generated pictures,
the radar is drawn from player movement, and weapon icons fall back to the weapon's name.
`tools/prepare_assets.py` turns raw picture folders into this layout again.
