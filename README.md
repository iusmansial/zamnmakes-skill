# Red Thread Studio 6

Direct a narrated paper-cut film with black-and-white characters, risograph textures and layered camera moves. The skill asks for the theme and accent colors, records the voiceover, then times the animation to the read. Choose a palette or leave the accents to the default fern green.

[![Play A Thousand Miles. A girl holds a seashell against an orange desert sky.](references/showcase/tide.webp)](https://raw.githubusercontent.com/iusmansial/zamnmakes-skill/main/references/showcase/tide.mp4)

**A Thousand Miles** · 20 seconds · One voice, six illustrated plates and a room with a secret. The preview above is silent.

[Watch with sound](https://raw.githubusercontent.com/iusmansial/zamnmakes-skill/main/references/showcase/tide.mp4) · [Full HD and captions](https://github.com/iusmansial/zamnmakes-skill/releases/tag/v4.0.0) · [Read the script](assets/tide/story.md) · [See the art prompts](assets/tide/art-prompts.json) · [Inspect the cameras](assets/tide/film.py) · [Explore the mix](assets/tide/mix.json)

## What Studio 6 gives you

| Tool | What it gives you |
| --- | --- |
| [Studio 6 System Guide](references/v6-system.md) | Printshop optics (`rt.grade`: overprint inks, misregistration, halftones, 3-act color grade, halation, paper stocks, stepped on-twos), audio-reactive VFX & organic transitions (`rt.vfx`), non-linear editor & splines (`rt.edit`), declarative `story.json` compiler & shot patcher (`rt.composer`), fast CLI discovery (`find`/`cheat`/`inspect`), pre-vision QA (`qa`), targeted `board --shot`, and portable `package` bundles. |
| [Studio 5 Cinema Guide](references/v5-cinema.md) | Multi-plane 3D diorama camera (`DioramaCam`, `p_cut`, animated rack focus `focus_z`), 3D flips/unfolds/doors (`cinema.py`), Swiss printshop typography (`type.py`), alpha isolation (`isolate.py`), 1.0x voice alignment (`align.py`), pre-flight validation (`check`), and `< 8 MB` 720p + 16:9 poster dual delivery. |
| [Art direction](references/colour.md) | 13 palettes, 12 story treatments, alternate staging for each beat and editable camera functions. |
| [Motion gallery](assets/motion/index.html) | 266 animated previews. Explore 24 procedural illustrations, 20 transitions, 16 effects and 16 prop movements alongside the original 190 presets (or query instantly via `direct.py find`). |
| [Listening room](assets/foley/index.html) | 350 effects and 13 scores at 48 kHz. Search visually in the browser or via `direct.py find --kind foley`. |
| [Cutout table](assets/cut.html) | Prepare separate transparent foreground, subject and background plates. |
| [Local studio](studio.html) | Play the short, audition the 12 treatments, change inks and copy matching planner flags. |

The shared style pairs photographic halftone cutouts and torn edges **(02)** with strong silhouettes, risograph overprint inks and Swiss screen-print negative space **(04)** across 3–5 depth planes. Invent a visual device for each subject. Keep the audience oriented through a gesture, a sound or a match in shape.

## Run it locally

Install [uv](https://docs.astral.sh/uv/) and [FFmpeg](https://ffmpeg.org/) with AAC, `mov_text`, `ebur128` and `alimiter`. Use Python 3.11 or 3.12. The supplied films render locally on CPU without a service key. Use a supplied recording, the local Kokoro narrator or your host's voice tools. The first local narration downloads about 338 MiB of model files plus the optional runtime. Your script stays local.

```sh
git clone --depth 1 https://github.com/iusmansial/zamnmakes-skill.git .agents/skills/red-thread
cd .agents/skills/red-thread
uv sync --frozen
uv run --frozen python scripts/direct.py brief
```

Point an agent with file and command access at [SKILL.md](SKILL.md). For Codex or Claude installations, drop the checkout (or a portable export from `direct.py package --out ... --tier standard`) into `~/.codex/skills/red-thread` or `~/.claude/skills/red-thread`.

### Quick discovery & cheatsheets (agent-first, <200 tokens)

```sh
uv run --frozen python scripts/direct.py cheat              # list 13 on-demand micro-cheatsheets
uv run --frozen python scripts/direct.py cheat grade        # printshop optics API card
uv run --frozen python scripts/direct.py find "paper" --kind foley --max-sec 2.0
uv run --frozen python scripts/direct.py inspect --project assets/tide
```

### Start with a narrated story

Follow the [voice direction guide](references/v6-system.md#voice-direction) for a recorded voice, custom colors or cuts on specific words. This example includes six sample lines and six shots. Replace the script, art and shots for each new story. Use a fresh destination outside the checkout. Only run trusted episodes because `film.py` is executable Python.

```sh
uv run --frozen python scripts/direct.py new ../my-film --from signal
uv run --frozen python scripts/direct.py narrate ../my-film/script.txt --project ../my-film --target 15
uv run --frozen python scripts/direct.py compose --project ../my-film
uv run --frozen python scripts/direct.py check --project ../my-film
uv run --frozen python scripts/direct.py qa --project ../my-film
uv run --frozen python scripts/direct.py board --project ../my-film --labels
uv run --frozen python scripts/direct.py render --project ../my-film --stems --compact
uv run --frozen python scripts/direct.py verify --project ../my-film
```

Patch one shot and review the framing.

```sh
uv run --frozen python scripts/direct.py patch --project ../my-film --shot notice --set palette=marine
uv run --frozen python scripts/direct.py qa --project ../my-film --shot notice
uv run --frozen python scripts/direct.py board --project ../my-film --shot notice --guides --labels
```

Recompose after each new take. Drafts and final exports require a voiceover by default. For an explicitly unvoiced film, use `--allow-no-voice` on draft, render, mix and verify.

For an editable copy of the bundled showcase demo, pass `--from tide` (or `--from starter`, `--from reply`, `--from downline`). Outputs land in `../my-film/build/` (`film.mp4`, Drive-ready 720p `< 8 MB` `compact.mp4`, matching `poster.jpg`, `film.srt`, and four stereo stems: `voice`, `air`, `fx`, `score`).

### Portrait and landscape motion

Set `"aspect_ratio": "9:16"` at the top level of `story.json` and run `direct.py compose` for a 1080 × 1920 portrait master. The camera and cutouts move continuously at 30 fps by default. Landscape stories keep their original timing when the aspect ratio is omitted or set to `"16:9"`.

For stop motion in portrait, set `look.motion` to `"authored"` to honor the story’s step and paper-boil settings. To opt into smooth landscape motion, use `"smooth"`. Recompose after changing these fields. See [staging a vertical shot](references/v6-system.md#motion-and-vertical-delivery) for custom layouts.

### Plan an original long-form film

Supply aligned captions and a 48 kHz voice recording. Use plain text with `--seconds` for an estimated timing study only.

```sh
uv run --frozen python scripts/direct.py plan ../wheel.srt --voice ../wheel.wav --out ../wheel --motif "one yellow spoke" --treatment science --score mischief --pace detail --variation 2
uv run --frozen python scripts/direct.py qa --project ../wheel/ch001
uv run --frozen python scripts/direct.py board --project ../wheel/ch001 --labels
```

For 10–12 minute films, split into chapters, direct each chapter, and queue background builds:

```sh
uv run --frozen python scripts/direct.py enqueue ../wheel/ch*
uv run --frozen python scripts/direct.py work
uv run --frozen python scripts/direct.py status
uv run --frozen python scripts/direct.py assemble ../wheel/ch* --out ../master --compact
```

See [studio.md](references/studio.md) for background queuing, thermal gating and verified assembly, [render.md](references/render.md) for camera dependencies and audio specs, and [benchmark.md](references/benchmark.md) for the *Twelve Seconds of Rain* laptop benchmark.

### Share creative decisions & package portable skills

```sh
uv run --frozen python scripts/direct.py remember pacing "Test a longer pause before the answer." --why "Leave space for the viewer to guess"
uv run --frozen python scripts/direct.py brief
uv run --frozen python scripts/direct.py package --out ../red-thread-standard.tar.gz --tier standard
uv run --frozen python -m unittest discover -s tests
```

Regenerate the browser sound catalogue with `uv run --frozen python scripts/catalog.py` and motion preview strips with `uv run --frozen python scripts/gallery.py` after extending the libraries.

## The classic three-ink films

[The Reply](references/the-reply.mp4) · [Downline](references/downline.mp4) · [Original art and sound notes](references/provenance.json)

### *The Reply* (16 s reference film)

An original fictional mystery about two brothers during a citywide blackout: one window stays lit at 02:17 AM, turning an electrical anomaly into a childhood flashlight code.

| 01 · Blackout Opener (04 geometry) | 02 · Eye & Red Thread Clue (02 → 04) | 03 · Macro Torch Cutout |
| :---: | :---: | :---: |
| ![02:17 AM blackout opener](references/showcase/reply-01-blackout.jpg) | ![Eye cutout with red thread line to lit window](references/showcase/reply-02-eye-clue.jpg) | ![Macro halftone flashlight cutout](references/showcase/reply-03-torch-macro.jpg) |

| 04 · Rooftop Signal Beam | 05 · Opposite Window Reply | 06 · Photograph Payoff |
| :---: | :---: | :---: |
| ![Rooftop silhouette sending flashlight beam](references/showcase/reply-04-signal-beam.jpg) | ![Opposite window silhouette replying with flashlight](references/showcase/reply-05-window-reply.jpg) | ![Vintage brothers photo cutout with red circled flashlight](references/showcase/reply-06-photograph.jpg) |

Full 15-frame contact sheet:

![Frames from The Reply](references/contact.jpg)

### *Downline* (4 s silent experiment)

A clock hand doubles as a directional arrow pointing down to an underground express train—no narrator, music, or spoken captions needed.

![Downline animated preview](references/showcase/downline-preview.gif)

| Station Clock Clue | Underground Express Reveal |
| :---: | :---: |
| ![Downline clock hand arrow clue](references/showcase/downline-01-clock.jpg) | ![Downline underground express cross-section](references/showcase/downline-02-express.jpg) |

## Credits

The shorts feature illustrated fictional characters, original generated sound designs, music and local synthetic narration. See [A Thousand Miles production notes](assets/tide/story.md) and [sound credits](references/sound-bank.md) for sources. The bundled Manrope typeface retains its [OFL license](assets/OFL.txt). The Kenney effects are [CC0](assets/foley/CC0.txt). Keep the [Interface license](assets/foley/Interface-license.txt) with its assets.
