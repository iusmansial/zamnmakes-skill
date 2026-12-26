# Red Thread Studio 6 — System Architecture & Token-Efficiency Guide

Studio 6 (`v6.0.0`) builds directly on Studio 4/5 with **zero new third-party dependencies** (pure Python 3.11+ + `skia-python` + `numpy` + `soundfile` + `av` + FFmpeg), preserving 100% backwards compatibility with all v4/v5 projects while adding six modular engines in `scripts/rt/`:

| Module | CLI Entry | Role |
| --- | --- | --- |
| `rt.grade` | — | Printshop optical & look engine: Skia risograph overprint blend modes (`multiply`/`screen`/`overlay`), CMYK/riso ink misregistration, cached procedural halftone screens, 3-act color grading & split-toning, filmic halation, tactile paper stocks (`cotton`, `newsprint`, `coldpress`, `kraft`, `archival`), stop-motion stepped-fps ("on twos") + `paper_boil`, directional raking/rim light, film gate weave, and drop-in `printshop_finish(d)` |
| `rt.vfx` | — | Cinema VFX & audio-reactive engine: cached `AudioEnvelope` (`rms`, `onset`, `low`/`mid`/`high`) driving blooms/ripples/ink pulses/camera breath; organic transitions (`ink_bleed`, `watercolor_wash`, `origami_fold`, `burn_through`, `whip_pan`); directional `motion_blur`, `parallax_fog`, `weather_storm` (`embers`/`ash`/`snow`), `lightning_flash`, `bokeh_field`, `split_diopter`, and `rack_focus` integrated with `DioramaCam.focus_z` |
| `rt.edit` | — | Non-linear editorial & camera choreography: expressive curves (`cubic_bezier`, `spring`, `overshoot`, `anticipation`, `bounce`, `stepped`, `hold_beat`), `speed_ramp`, `freeze_frame`, multi-keyframe `CameraRig` (Catmull-Rom splines, handheld breath, SFX impact shake, rack focus, whip-pan), `match_cut`, `split_screen`, `pip`, beat/onset montage timing, J/L-cut audio builders, room-tone beds, constant-power pan sweeps, and pure-NumPy memory/radio voice filters |
| `rt.composer` | `compose`, `patch` | Ultra-compact declarative `story.json` (`"schema": "red-thread/6"`) compiler outputting clean, inspectable, editable `film.py` (`LOCAL_EDITS = True`) + `mix.json` with custom Python escape hatches (`custom_shots.py`) and surgical shot-level/audio patching |
| `rt.index` | `find`, `cheat`, `inspect`, `package` | Unified <100 ms CLI search across 363 audio clips (stripping 200 KB of waveform UI bars), 12 palettes, 12 treatments, 24 vignettes, 242 motion/printshop presets, and all v5/v6 APIs; live-introspected on-demand micro-cheatsheets (<=380 tok/topic); single-call workspace inspector; portable skill bundler |
| `rt.qa` | `qa` | Deterministic pre-vision CPU QA telemetry (<2 s, <=150 tok): unisolated `#FFFFFF` white-box check, alpha halo detection, stray corner watermark check, foreground eyeline occlusion (`y <= 215`), Skia save-stack balance, dead/frozen frames, contrast/subtitle legibility, 3-act color-temperature arc, and pacing |

---

## 1. Progressive-Disclosure Context Protocol

Agents never need to read `assets/foley/catalog.js` (275 KB / ~69k tok) or browse `scripts/rt/*.py` (217 KB) upfront:

```sh
# 1. Always-loaded router: SKILL.md (~800 tok) + current approved direction (~330 tok)
uv run --frozen python scripts/direct.py brief

# 2. On-demand micro-cheatsheets (~150-380 tok per topic, auto-introspected signatures)
uv run --frozen python scripts/direct.py cheat
uv run --frozen python scripts/direct.py cheat grade
uv run --frozen python scripts/direct.py cheat composer

# 3. Fast unified asset/effect/API search (<200 tok per query)
uv run --frozen python scripts/direct.py find "paper tear" --kind foley --max-sec 2.0
uv run --frozen python scripts/direct.py find warm --kind palette
uv run --frozen python scripts/direct.py find origami --kind transition

# 4. Single-call project snapshot (~110 tok)
uv run --frozen python scripts/direct.py inspect --project ../my-film
```

---

## 2. Two-Tier QA & Surgical Shot Iteration

Catch mechanical bugs deterministically before spending vision tokens on `board.jpg`:

```sh
# Tier 1 — Static pre-flight + CPU pixel/eyeline/contrast/arc/save-stack telemetry (<2s, <=150 tok)
uv run --frozen python scripts/direct.py check --project ../my-film
uv run --frozen python scripts/direct.py qa --project ../my-film

# Patch a single shot or audio cue without regenerating the whole film
uv run --frozen python scripts/direct.py patch --project ../my-film --shot Opening --set palette=marine

# Re-verify ONLY the patched shot (<0.4s CPU + <0.6s 3-panel strip)
uv run --frozen python scripts/direct.py qa --project ../my-film --shot Opening
uv run --frozen python scripts/direct.py board --project ../my-film --shot Opening --guides --labels

# Tier 2 — Full contact sheet visual sign-off + broadcast dual delivery
uv run --frozen python scripts/direct.py board --project ../my-film --labels
uv run --frozen python scripts/direct.py render --project ../my-film --stems --compact
uv run --frozen python scripts/direct.py verify --project ../my-film
```

---

## 3. Compact Workspace Protocol & Portable Skill Packaging

Every episode workspace outside the checkout uses a uniform, version-controllable layout:

```text
../my-film/
├── story.json        # Optional compact declarative cinema spec (schema: red-thread/6)
├── custom_shots.py   # Optional custom-Python shot/layer escape hatches
├── film.py           # Compiled or hand-authored editable Skia scene script (LOCAL_EDITS=True)
├── mix.json          # Sample-accurate 48 kHz audio mix & J/L-cut events
├── story.md          # Visual score, treatment & provenance notes
├── plates/           # Isolated transparent PNG cutouts (foreground_frame, hero_prop, midground_echo)
├── voice/            # 48 kHz 24-bit voice.wav + aligned captions.srt
├── foley/            # Project-local scores & custom 48 kHz WAVs
└── build/            # Cached reel clips + board.jpg, film.mp4, compact.mp4, poster.jpg, film.srt, verify.json
```

Export a clean drop-in skill bundle for `.agents/skills/red-thread`, `~/.codex/skills/red-thread`, `~/.claude/skills/red-thread`, or remote agent containers (stripping `.git/`, `.venv/`, `.studio/`, and `build/`):

```sh
# Core tier (~1.2 MB): scripts, SKILL.md, manifests, font, starter & v6-diorama templates
uv run --frozen python scripts/direct.py package --out /tmp/red-thread-core.tar.gz --tier core

# Standard tier (~145 MB): core + 363 48 kHz foley & score WAVs + cutout table
uv run --frozen python scripts/direct.py package --out /tmp/red-thread-standard --tier standard

# Full tier (~225 MB): complete checkout bundle including demo films & motion strips
uv run --frozen python scripts/direct.py package --out /tmp/red-thread-full.tar.gz --tier full
```

## Motion and vertical delivery

Choose the aspect ratio at the top level of `story.json` and run `direct.py compose` again after changes.

| Aspect ratio | Default motion | Draft | Master and poster | Compact |
| --- | --- | --- | --- | --- |
| `"9:16"` | `smooth` | 360 × 640 | 1080 × 1920 | 720 × 1280 |
| `"16:9"` or omitted | `authored` | 640 × 360 | 1920 × 1080 | 1280 × 720 |

The optional `look.motion` field overrides either default. Use `"authored"` for intentional stop motion, or `"smooth"` for continuous camera and actor timing. Smooth mode bypasses shot and layer time steps, cutout boil, paper flipping, gate weave and focus steps. It retains the ink, grain, easing and edit timing. To disable a single registration effect in authored mode, use `paper_boil(..., fps=0)`.

In custom shots use the same continuous progress for the camera and moving paper actors. Use the provided floating-point `q`. Manually rounding progress or adding random offsets in the shot can still cause jitter. A hand-written `film.py` can declare `ASPECT_RATIO = '9:16'` for the portrait default or also declare `MOTION = 'authored'` to keep its own timing.

The renderer preserves the legacy 1600 by 900 drawing space for transitions. For a portrait custom shot, call `d.c.save()`, then `d.c.scale(1600/900,900/1600)`, draw in 900 by 1600 logical coordinates with a camera center of (450,800) and finish with `d.c.restore()` in a finally block. Recompose the layout for the taller frame. The aspect setting does not rearrange a landscape composition.

For temporal QA follow one recognizable feature across successive encoded frames. If the feature repeatedly reverses direction between cuts, check for stepped actor time or a registration transform competing with the continuous camera. Start, middle and end stills cannot detect this kind of jitter.
