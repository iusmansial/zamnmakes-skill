# zamnmakes-skill — Red Thread Studio v3

A public, portable AI filmmaking skill for the **02 + 04** investigative cutout and screen print house style. Give any compatible coding agent a topic, and it directs the clue-driven story, writes the script, stages transparent photographic cutouts with synchronized Foley, renders on CPU with FFmpeg, and verifies the final cut.

[![Watch The Reply](references/showcase/the-reply-preview.gif)](references/the-reply.mp4)

[Open Studio](studio.html) · [Directing Skill](SKILL.md) · [Watch *The Reply* (MP4)](references/the-reply.mp4) · [Watch *Downline* (MP4)](references/downline.mp4) · [Foley Library](assets/foley/index.html) · [Motion Gallery](assets/motion/index.html) · [Cutout Tool](assets/cut.html)

---

## House Style Palette & Grammar

| Role | Color | Hex | Usage |
| --- | --- | --- | --- |
| Ink Black | Black | `#151414` | Heavy silhouettes, shadows, halftone ink, typography |
| Signal | Vermilion | `#ED3222` | The single clue, directional thread, emphasis |
| Light / Paper | Warm Ivory | `#F3E6CA` | Negative space, torn borders, light beams, highlights |

- **02 (Human Detail):** High-contrast monochrome photographic cutouts, coarse halftone dots, rough torn paper edges, tight crops.
- **04 (Consequence):** Monumental black silhouettes, flat vermilion geometry, generous ivory negative space.
- **Pacing:** Plant one physical clue early, link shots by position/line/sound, leave a quiet beat before the reveal, and pay off the same object in a new context.

---

## Art Style Gallery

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

### *Twelve Seconds of Rain* (style study)

Additional frames showing how the exact same `#151414` / `#ED3222` / `#F3E6CA` grammar scales across intimate portraits, objects, titles, and landscapes:

![Twelve Seconds of Rain art style sheet](references/rain.jpg)

---

## Install (Public Skill)

### Requirements

- [uv](https://docs.astral.sh/uv/) with Python 3.11 or 3.12
- [FFmpeg](https://ffmpeg.org/) on `PATH` (with `aac`, `mov_text`, `ebur128`, and `alimiter`)
- Runs locally on CPU with **no API keys** for the reference films, starter templates, mixing, and assembly. (Bring your own image generator / TTS only when generating brand-new subjects or narration.)

### Clone directly into your agent skills folder

```sh
# Workspace-level (Antigravity / generic agents)
git clone https://github.com/iusmansial/zamnmakes-skill.git .agents/skills/red-thread

# Or personal Codex install
# git clone https://github.com/iusmansial/zamnmakes-skill.git ~/.codex/skills/red-thread

cd .agents/skills/red-thread
uv sync --frozen
uv run --frozen python scripts/direct.py brief
```

Reload your agent host to discover the skill (`SKILL.md`).

- **Antigravity:** auto-discovers skills under `.agents/skills/`.
- **Codex / Claude Code:** reads `SKILL.md` directly (personal folder `~/.codex/skills/red-thread` or workspace `.agents/skills/red-thread`).
- **Other agents:** point the agent at `SKILL.md` and grant file + command execution access.

---

## How It Works — Example Walkthrough

### 1. Ask your agent to direct a film

Start a session with:

```text
Use $red-thread. Make a 20-second mystery about a missing train ticket.
Read the current brief, choose a new visual clue, keep one voice,
and let me see the board before the final render.
```

### 2. Run the local studio pipeline

All commands run from the skill directory. Projects live outside the skill folder so the skill stays clean and reusable.

```sh
# Read the current approved house-style brief (revision, palette, motion & audio rules)
uv run --frozen python scripts/direct.py brief

# Render the included reference storyboard and fast draft
uv run --frozen python scripts/direct.py board
uv run --frozen python scripts/direct.py draft

# Create your own editable copy from a template ("starter", "reply", or "downline")
uv run --frozen python scripts/direct.py new ../my-film --from reply
uv run --frozen python scripts/direct.py board --project ../my-film
uv run --frozen python scripts/direct.py draft --project ../my-film

# Full render with separated audio stems + automated verification
uv run --frozen python scripts/direct.py render --stems --project ../my-film
uv run --frozen python scripts/direct.py verify --project ../my-film

# Sound-only revision without re-rendering video frames
uv run --frozen python scripts/direct.py mix --project ../my-film
```

### 3. Example sound cue sheet (`mix.json`)

Every movement and transition is timed to real samples from the bundled 48 kHz Foley library (override any file by placing a matching WAV in your project's `foley/` folder):

```json
{
 "narration": [],
 "events": [
    {"file":"city","at":0,"trim":[1,5],"db":-29,"bus":"air","fade":[0.15,0.6]},
    {"file":"thread","at":0.98,"sync":0.436,"db":-17,"pan":0.38,"echo":0.19},
    {"file":"pencil","at":1.12,"trim":[0.64,1.26],"db":-20,"pan":0.5},
    {"file":"paper","at":2.20,"trim":[1.67,2.79],"sync":2.197,"db":-12},
    {"file":"boom","at":2.32,"sync":0.082,"db":-13,"rate":1.12,"echo":0.18}
 ]
}
```

### 4. Example story handoff (`story.md`)

From [*Downline*](assets/downline/story.md):

- **0–1.1 s:** A passenger watches a station clock. Two clicks at `0.23 s` and `0.90 s` turn its vermilion hand straight down.
- **1.1–2.3 s:** Keep the clock center still in the cut to a wide shot of Platform 1. Sound drops out. Dip through the pavement on a paper sweep at `1.98 s`.
- **2.3–4.0 s:** An ivory beam precedes the red express on the lower level. Axles clatter in pairs every `0.4 s`, left to right.

### 5. Long-form films & chapter queue

For multi-minute explainers, use `plan` on an aligned SRT + edited WAV (or text script for estimated timing), direct chapters individually, queue finished chapters in the background, and assemble the verified master. See [references/studio.md](references/studio.md) for full details.

```sh
uv run --frozen python scripts/direct.py status
uv run --frozen python scripts/direct.py enqueue ../chapter-01
uv run --frozen python scripts/direct.py work
uv run --frozen python scripts/direct.py assemble ../chapter-01 ../chapter-02 --out ../master.mp4
```

### 6. Persist style decisions across sessions

Log trials or lasting preferences into `references/decisions.jsonl`:

```sh
# Record a trial (does not override approved brief)
uv run --frozen python scripts/direct.py remember pacing "Try a longer pause before the answer." --why "Testing the reveal"

# Promote an explicit lasting preference
uv run --frozen python scripts/direct.py remember pacing "Hold a 0.6s quiet beat before the reveal." --why "User approved" --approved
uv run --frozen python scripts/direct.py brief
```

### 7. Smoke test

```sh
uv run --frozen python -m unittest discover -s tests
```

---

## What's Inside

| Path | Description |
| --- | --- |
| `SKILL.md` | Agent directing instructions and workflow contract |
| `studio.html` | Local studio index linking tools, references, and galleries |
| `scripts/direct.py` | Main CLI (`brief`, `new`, `board`, `draft`, `render`, `mix`, `verify`, `plan`, `enqueue`, `work`, `assemble`, `remember`, `watch`) |
| `scripts/rt/` | CPU compositor, audio mixer, chapter planner, queue worker, ledger, and verification modules |
| `assets/plates/` | Transparent monochrome halftone cutout plates for *The Reply* |
| `assets/foley/` | Bundled 48 kHz Foley library + interactive browser listening room (`index.html`) |
| `assets/motion/` | Motion & reveal gallery (`index.html`) |
| `assets/starter/`, `assets/downline/` | Ready-to-copy film templates |
| `references/` | Style config (`style.json`), decision ledger, benchmark notes, studio/render guides, MP4 cuts, contact sheets, and `showcase/` stills |
| `tests/` | Automated unit and studio smoke tests |

When adding new WAVs to `assets/foley/`, rebuild waveforms with:

```sh
uv run --frozen python scripts/catalog.py
```

---

## Guides & Source Credits

- [Rendering & asset guide](references/render.md)
- [Chapter & long-film guide](references/studio.md)
- [Rain benchmark notes](references/benchmark.md)
- [Sound bank & licenses](references/sound-bank.md)
- [Art & sound provenance](references/provenance.json)

The reference films use fictional illustrated characters, generated sound effects, an original generated score, and local synthetic narration. The bundled **Manrope** typeface retains its [OFL license](assets/OFL.txt). Bundled **Kenney** impact, machine, and interface sound effects are [CC0](assets/foley/CC0.txt) (see [Interface license](assets/foley/Interface-license.txt)). No publishing action runs automatically.
