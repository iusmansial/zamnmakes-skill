# Making a film

Work from the skill folder. Substitute an absolute, writable project path for `../story`. Only run a trusted project. Its film.py is executable Python. Setup requires uv and FFmpeg. For Studio 5 multi-plane 3D diorama, native voice/score alignment, and alpha isolation see [v5-cinema.md](v5-cinema.md). For project discovery and the portable bundle see [the guide](../README.md).

```sh
uv run --frozen python scripts/direct.py new ../story
uv run --frozen python scripts/direct.py board --project ../story --labels
uv run --frozen python scripts/direct.py check --project ../story
uv run --frozen python scripts/direct.py draft --project ../story
uv run --frozen python scripts/direct.py render --project ../story --stems --compact
uv run --frozen python scripts/direct.py verify --project ../story
```

The starter is a runnable four-second timing sketch. Replace the sketch in the project. For an editable copy of a supplied example, add `--from tide`, `--from reply` or `--from downline` to the new command. Omit `--project` to rebuild the 16-second reference. Outputs go to build/ under the project, or under the skill for the reference. Use the same `--out DIR` throughout to move the build elsewhere. Add `--compact` on `render` to also output a Drive-ready 720p H.264 MP4 under 8 MB (`compact.mp4`, `+faststart`) and a bespoke 16:9 hero thumbnail (`poster.jpg`).

## Picture

- [Starter](../assets/starter/film.py) shows the minimum. [The Reply](../assets/film.py) shows the full shot list. Draw on a 1600 × 900 logical stage. A draft is 640 × 360 and a master is 1920 × 1080. Both run at 30 fps.
- Define consecutive `SHOTS` tuples of name, first frame, exclusive end frame and plate names. List every plate visible during a transition on both sides that use it. Put representative preview times in `MOMENTS` in seconds, strictly before the end.
- `draw(d, _, shot, i)` gets a zero-based local frame. Use `t = (i + shot['start']) / 30` for global seconds. Fully paint the background each frame. Draw distant shapes, main action, foreground, then `finish(d)` once to bind the print. Use deterministic motion.
- [Stage](../scripts/rt/draw.py) provides rect, dot, path, glow, line, text and group. Use rt.printshop.palette for colour or rt.press for the classic inks. [Effects](../scripts/rt/press.py) include camera, cut, ramp, pulse, thread, circle, wire, wipe, motes, beam and bloom. For Studio 5 multi-plane 3D shadowboxes, 3D flips/unfolds/doors, optical metaphors, and printshop typography, import [diorama](../scripts/rt/diorama.py), [cinema](../scripts/rt/cinema.py), and [type](../scripts/rt/type.py). Angles are degrees. A ramp goes from 0 to 1. Keep beam endpoints distinct.
- `cut(d,'hand',625,490,780,pin=(.62,.32),shadow=12,nominal=840)` puts that fraction of plates/hand.png at the target position. For multi-plane 3D perspective cutouts, use `diorama.p_cut(d, cam, 'hand', 625, 490, 780, z=1.0)`. Keep nominal width, blur, shadow and tint fixed while moving to reuse cached plates. Check bright and dark edges. Use `direct.py isolate` ([isolate.py](../scripts/rt/isolate.py)) for automatic alpha extraction from solid `#FFFFFF` plates, or [the cutout table](../assets/cut.html) for manual polygons.
- With `CAMERAS`, list the functions each shot uses. Studio 5's `direct.py check` and `render` automatically union declared `SHOTS` plates and `CAMERAS` functions across `fx.transition` / `wipe` / `reveal` / `door_part` boundaries so transition-target plates never fail with missing-dependency errors. Omitting CAMERAS safely hashes the entire film.py. Put external drawing logic inside the project file. For untracked dependencies choose a fresh output directory.
- The renderer validates the cached clips, updates changed shots and joins packets without an extra video encode. Keep build/reel between passes. Use `REEL_OVERLAP=0` to disable concurrent encoding on a hot laptop. Draft before rendering. For long-form work, split at natural chapter boundaries to limit RAM for the uncompressed audio buses. Finish and check continuity in the parent timeline.

## Sound

Use 48 kHz mono or stereo WAV. For example, `ffmpeg -i input.wav -ar 48000 -c:a pcm_s24le voice/voice.wav` from the episode. Use a single speaker or a continuous approved local recording. Add timed English voice/captions.srt on the **edited** clock. Keep the line breaks readable.

Each narration entry in [mix.json](../assets/mix.json) is a triple of source in, source out and timeline start in seconds. Each event names a WAV stem. The mixer checks the project's foley/ first and falls back to the skill's foley/. Audition and copy example cues from the [sound library](../assets/foley/index.html).

```json
{"file":"click","trim":[0.12,0.61],"sync":0.233,"at":8.13,"db":-8,"pan":-0.39,"echo":0.23}
```

- `sync` is a time inside the source trim. Place that instant on timeline time `at`. Omit sync to align the trim start. Keep it within the source. `rate` changes speed and pitch together while keeping sync aligned.
- `db` sets the event peak before pan, ducking and mastering. Pan goes from −1 on the left to +1 on the right. `soft` is an integer smoothing width in samples. `echo` is the level of the reflected tail. `fade` gives attack and release seconds. Use bus fx, air or score. The voice controls ducking.
- Use `mix --project ../story --stems` after a full render to replace just sound and subtitles. It refuses a stale picture. Four optional stereo stems are pre-master, with ducking. The master aims near −16 LUFS with headroom. Listen to the actual AAC on headphones and in mono.
- `verify` decodes the master, checks frame order, dimensions, rate, A/V duration, subtitle track presence when supplied, true peak and mono loudness change. Review story, intelligibility and subtitle sync yourself. After any revision inspect the fresh film.mp4, film.srt when supplied and verify.json. A file hash identifies that export, not the quality of the writing.
