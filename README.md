# Red Thread Studio 4

**A portable filmmaking skill for cinematic cutouts, screen print and sound.** Direct a story with your agent, then render it locally. The same tools can make a quiet family memory, a fast science explainer or a long documentary.

[![Play A Thousand Miles. A girl holds a seashell against an orange desert sky.](references/showcase/tide.webp)](https://raw.githubusercontent.com/iusmansial/zamnmakes-skill/main/references/showcase/tide.mp4)

**A Thousand Miles** · 20 seconds · One voice, six illustrated plates and a room with a secret. The preview above is silent.

[Watch with sound](https://raw.githubusercontent.com/iusmansial/zamnmakes-skill/main/references/showcase/tide.mp4) · [Full HD and captions](https://github.com/iusmansial/zamnmakes-skill/releases/tag/v4.0.0) · [Read the script](assets/tide/story.md) · [See the art prompts](assets/tide/art-prompts.json) · [Inspect the cameras](assets/tide/film.py) · [Explore the mix](assets/tide/mix.json)

## What you can change

| Tool | What it gives you |
| --- | --- |
| [Art direction](references/colour.md) | 12 palettes, 12 story treatments, alternate staging for each beat and editable camera functions |
| [Motion gallery](assets/motion/index.html) | 266 animated previews. Explore 24 procedural illustrations, 20 new transitions, 16 new effects and 16 new prop movements alongside the original 190 presets. |
| [Listening room](assets/foley/index.html) | 350 effects and 13 scores at 48 kHz. Includes 12 new instrumental cues and 26 new effects. Search, listen and copy a timed cue. |
| [Cutout table](assets/cut.html) | Prepare separate transparent foreground, subject and background plates. |
| [Local studio](studio.html) | Play the short, audition the 12 treatments, change inks and copy the matching planner flags. Open the HTML files locally after cloning. |

The shared style pairs photographic detail and torn edges **(02)** with the strong silhouettes and negative space of a screen print **(04)**. Invent a visual device for each subject. Keep the audience oriented through a gesture, a sound or a match in shape. Choose the shot count to fit the story. A model can discard any preset and draw its own sequence.

## Run it locally

Install [uv](https://docs.astral.sh/uv/) and [FFmpeg](https://ffmpeg.org/) with AAC, mov_text, ebur128 and alimiter. Use Python 3.11 or 3.12. The supplied films include their art, performance, music and sound. They render on CPU without a service key. New images or voices can come from the tools in your own environment.

```sh
git clone --depth 1 https://github.com/iusmansial/zamnmakes-skill.git .agents/skills/red-thread
cd .agents/skills/red-thread
uv sync --frozen
uv run --frozen python scripts/direct.py brief
```

Point an agent with file and command access at [SKILL.md](SKILL.md). For a personal Codex installation, the same checkout can live at `~/.codex/skills/red-thread`. Reload the host after adding a skill. Agents without skill discovery can read the Markdown directly.

Try this request with your agent.

> Use Red Thread. Make a one-minute explainer about why a spinning wheel seems to turn backwards on camera. Check the science, sketch three approaches and choose the strongest. Let me predict the answer. Use one relaxed voice, show the mechanism in motion and invent a transition from the spokes. Keep the script, captions and editable source with the film.

### Make a copy of the demo

Run from the skill directory. Use fresh project paths outside the checkout. Only run trusted projects because film.py is executable Python.

```sh
uv run --frozen python scripts/direct.py new ../my-film --from tide
uv run --frozen python scripts/direct.py board --project ../my-film
uv run --frozen python scripts/direct.py draft --project ../my-film
uv run --frozen python scripts/direct.py render --project ../my-film --stems
uv run --frozen python scripts/direct.py verify --project ../my-film
```

Open `../my-film/build/film.mp4` and `film.srt`. The four audio stems are voice, air, fx and score. Change an event in mix.json and run `mix --project ../my-film --stems` to reuse the picture. For a new story, start with `--from starter` or use the planner.

### Plan an original film

Supply your own aligned captions and 48 kHz voice recording. This example makes a detailed cut with a playful score. Change `--variation` for another composition pass. Use a fresh output folder for each pass.

```sh
uv run --frozen python scripts/direct.py plan ../wheel.srt --voice ../wheel.wav --out ../wheel --motif "one yellow spoke" --treatment science --score mischief --pace detail --variation 2
uv run --frozen python scripts/direct.py board --project ../wheel/ch001
```

For estimated timing, try a plain text script with `--seconds 60` in place of the SRT and voice options. The planner produces an **editable timing study**. Read the current chapter's story.md, supply plates and replace study labels and temporary diagrams in film.py. Use your own judgment for framing, original animation and music edits. The [colour guide](references/colour.md) includes a runnable example using the demo voice.

For 10–12 minutes, split a continuous performance into chapters at caption gaps. Give each chapter a change of perspective and an audible turn. The included music cues last 20–32 seconds. Arrange them in passages, leave quiet spaces, and listen across chapter boundaries. After directing and reviewing the individual chapters, run the queue.

```sh
uv run --frozen python scripts/direct.py enqueue ../wheel/ch*
uv run --frozen python scripts/direct.py work
uv run --frozen python scripts/direct.py status
uv run --frozen python scripts/direct.py assemble ../wheel/ch* --out ../master
```

See the [chapter guide](references/studio.md) for background jobs, cooling and verified assembly. Use [rendering notes](references/render.md) for camera dependencies, captions and local sound. For an earlier laptop benchmark, see [Twelve Seconds of Rain](references/benchmark.md).

### Share creative decisions

Keep the same checkout and [decision ledger](references/decisions.jsonl) across agents. A trial stays out of the approved brief until you explicitly promote it with `--approved`.

```sh
uv run --frozen python scripts/direct.py remember pacing "Test a longer pause before the answer." --why "Leave space for the viewer to guess"
uv run --frozen python scripts/direct.py brief
uv run --frozen python -m unittest discover -s tests
```

Regenerate the sound catalogue with `uv run --frozen python scripts/catalog.py` and motion preview strips with `uv run --frozen python scripts/gallery.py` after extending the library.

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
