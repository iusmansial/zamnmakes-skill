# Sound sources

[Open the listening room](../assets/foley/index.html) to audition takes, search by material, scrub, and copy a timed mix cue. Search for wood, glass, door, footstep or paper. Judge the sound against the action and the voice. A light paper snap can describe a quick cut more clearly than another impact.

The studio's existing 16 effects and separate reference score are documented in [the original provenance](provenance.json). The seven rain-prefixed cues come from the original sound design of Twelve Seconds of Rain. See [the sound generation notes](../assets/foley/rain.json). The story soundtrack is separate.

The following Kenney recordings are [CC0](../assets/foley/CC0.txt). These are sound effects. No external song or music track is included. Files are converted to 48 kHz PCM WAV with channel layout preserved. The [take list](../assets/foley/takes.json) contains local names and groups. Prefixes distinguish files that share a source name.

| Group | Source | Snapshot |
| --- | --- | --- |
| Impact | [Kenney Impact Sounds](https://kenney.nl/assets/impact-sounds) | [Godot mirror](https://github.com/Boyquotes/kenney-impact-sounds-for-godot/tree/999dd1684873f8b020a3aa5b26e713da21688924) |
| Machine | [Kenney Sci-fi Sounds](https://kenney.nl/assets/sci-fi-sounds) | [Godot mirror](https://github.com/Boyquotes/kenney-sci-fi-sounds-for-godot/tree/c094967fe930c57ddb376f67c75f8aa0296690b7) |
| Interface | [Kenney Interface Sounds](https://kenney.nl/assets/interface-sounds) | [Godot mirror](https://github.com/Calinou/kenney-interface-sounds/tree/4596a49eaf5a533948d49a47467f606bcdea70ff) · [license](../assets/foley/Interface-license.txt) |

Use the sound's full key without the file extension in mix.json. The red line in the viewer is the sync point. New samples get an estimated onset marker. Audition and adjust it if the strongest transient comes later. Keep metadata with your own additions and regenerate the browser index with `uv run --frozen python scripts/catalog.py`.
