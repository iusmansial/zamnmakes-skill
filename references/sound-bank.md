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

## Edition 4 music

Twelve original instrumental cues generated with OpenAI Sound. Stored as 48 kHz stereo PCM WAV with short fades. Each link plays the source file. Use the short key after `--score`, or use the file stem including `score-` on the score bus in mix.json. The original 16-second score for The Reply is also available.

| Cue | Key | Length | Use |
| --- | --- | --- | --- |
| [A Thousand Miles](../assets/foley/score-tide.wav) | tide | 20 s | A child's memory, private wonder |
| [New Matter](../assets/foley/score-current.wav) | current | 32 s | Technology, research, a working mechanism |
| [Daybreak](../assets/foley/score-bulletin.wav) | bulletin | 32 s | A news opening, policy in motion |
| [Pocket Tricks](../assets/foley/score-mischief.wav) | mischief | 32 s | A playful misdirection |
| [Lanterns](../assets/foley/score-lantern.wav) | lantern | 32 s | A hopeful ending, a breakthrough |
| [Blue Ledger](../assets/foley/score-ink.wav) | ink | 32 s | History, archives, a changing era |
| [Letters Home](../assets/foley/score-dusk.wav) | dusk | 32 s | Grief, absence, a slower reflection |
| [Fault Line](../assets/foley/score-fault.wav) | fault | 32 s | An unanswered question, mounting tension |
| [Still Water](../assets/foley/score-pond.wav) | pond | 32 s | Wildlife, landscape, an observational passage |
| [Overtake](../assets/foley/score-relay.wav) | relay | 32 s | Sport, transport, machinery at speed |
| [Saffron](../assets/foley/score-saffron.wav) | saffron | 32 s | A market, travel or food story |
| [Strata](../assets/foley/score-strata.wav) | strata | 32 s | A shift in scale, deep water or space |

These are short cues. The timing study repeats a cue with overlapping tails. Rescore each finished chapter by ear. Change cue on a story turn, follow a noisy stretch with a dry voice and let the final note decay. Listen to musical joins in context. In [A Thousand Miles](../assets/tide/mix.json) the last ten seconds of Strata enter under Tide when the paint turns into water. The mixer automatically ducks both under speech.

## Edition 4 effects

The 14 original OpenAI Sound designs use the `scene-` prefix. Search for brush, shore, deep, lid, projector, filmstop, camera, pass, reverse, sub, crowd, train, glass and pigeons. These cover material contact, transitions, distances and location beds. They are illustrative designs.

Twelve additional CC0 effects use the `prop-` prefix. Source stems retain their names with underscores changed to hyphens. Converted to 48 kHz PCM and peak adjusted.

- [Kenney RPG Audio snapshot](https://github.com/Boyquotes/kenney-rpg-audio-for-godot/tree/22eb79bb843bbcadcaa6ed119353a33265ffad11) supplies chop, handle-coins, book-open, book-place-1, drop-leather, metal-pot-1, footstep-3 and metal-latch.
- [Kenney Digital Audio snapshot](https://github.com/Boyquotes/kenney-digital-audio-for-godot/tree/185a77e7c675341ad8d0805b3bbe4f20427c2481) supplies low-three-tone, power-up-4, phaser-down-1 and phase-jump-1.

To import other material without changing this library, put a licensed 48 kHz mono or stereo WAV in the project's foley directory. Set its file stem, level, timing and bus in the mix. Save the source and usage terms in story.md.
