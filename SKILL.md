---
name: red-thread
version: 6.0.0
description: Direct and render multi-plane 3D risograph paper-cut films with printshop optics, audio-reactive VFX, non-linear editing, declarative story.json, native voice/score, pre-vision QA, and dual delivery. Use for shorts, explainers, docs, trailers, fiction, or Red Thread / 02+04 cinema.
---

# Red Thread Studio 6 — 3D Risograph Paper-Cut Cinema

Run commands from this skill dir via `uv run --frozen python scripts/direct.py <cmd>` (`direct.py` below). Start with `direct.py brief`. Keep new work in a separate project folder outside this checkout.

## Visual identity
Preserve **02** photographic halftone paper-cutouts + **04** Swiss risograph screen-print geometry, tactile paper stock (`grade.printshop_finish` / `press.finish`), and 2–4 colors per beat from one palette staged across 3–5 3D shadowbox planes (`z=0.25` sky to `z=1.45` open-center foreground frames).

Print characters in neutral black and white. Keep green on signals and scenery. Directed hero and target are monochrome. Use `["character","face",800,450,620]` for manual actors. Avoid global color casts.

Use `"aspect_ratio":"9:16"` for smooth portrait motion at 30 fps. Landscape keeps authored motion. Override with `look.motion` (smooth/authored).

## Direct the eye first
Start with `signal`. Replace the story, art and sounds. Core bundle users can supply their own plates and story.json. Plant a detail, follow it, change scale, show the consequence, then return to that detail with new meaning. Make the story readable on mute.
- Example `{"id":"find","dur":2,"hero":"eye","focus":[0.61,0.48],"target":"tower","aim":[0.17,0.23]}`. Only id, dur and hero are required. Use fractions of the cropped PNG. Add a distant `place` or omit it. Omit cam and bg.
- Choose `beat` for intent. `setup` uses ink + stock, `clue` adds signal, `impact` pushes in, `reveal` can add a fourth color, `return` marks the detail. Use `"tr":"dive"` through a clue or `"tr":"cut"` on action. Inspect both sides of cuts, feet, faces and rims against dark and light. Re-isolate or replace bad plates. For an enclosed white gap use `isolate raw.png plate.png --hole 0.7 0.4` at the gap on the source.

## Golden Workflow
| Stage | Command | Outcome |
| --- | --- | --- |
| 1. Init | `direct.py new ../story --from signal` | Workspace: `story.json`, `film.py`, `mix.json`, `plates/`, `voice/`, `foley/` |
| 2. Find | `direct.py find "<query>" [--kind ...]` | Search 363 audio clips, palettes, presets & APIs in <200 tok |
| 3. Media | `direct.py align raw.wav --project ../story --target 180 --script s.txt --update-mix` · `direct.py isolate raw/ ../story/plates/` | 1.0x 48 kHz voice + SRT + reveal pauses; `#FFFFFF` alpha cutouts (`--frame` for 16:9 FG) |
| 4. Author | Write compact `story.json` -> `direct.py compose --project ../story` | Compiles to editable `film.py` + `mix.json` (`custom_shots.py` escapes) |
| 5. CPU QA | `direct.py check --project ../story && direct.py qa --project ../story` | Pre-flight deps/trims + <2s telemetry (halos, eyeline, save-stack, contrast, 3-act arc) |
| 6. Visual | `direct.py board --project ../story --labels` (`--shot S1 --guides` on edits) | Inspect `build/board.jpg`; patch via `direct.py patch --project ../story --shot S1 --set ...` |
| 7. Export | `direct.py render --project ../story --stems --compact && direct.py verify --project ../story` | 1080p master (`-16 LUFS`, `<= -2 dBTP`, `0.0s` drift) + 720p `<8 MB` `compact.mp4` + `poster.jpg` + `film.srt` |

## Topic cards
Fetch concise cards as needed.
- **Look/VFX**: `cheat diorama` · `cheat cinema` · `cheat type` · `cheat grade` · `cheat vfx` · `cheat palettes`
- **Edit/Audio**: `cheat edit` · `cheat composer` · `cheat audio` · `cheat isolate`
- **Ops/QA**: `cheat workflow` · `cheat qa` · `cheat cli` · `direct.py inspect --project ../story`
- Deep docs (optional): [v6-system](references/v6-system.md), [v5-cinema](references/v5-cinema.md), [colour](references/colour.md), [render](references/render.md), [studio](references/studio.md).

## Guardrails
- **Never read `assets/foley/catalog.js`** (275 KB / ~69k tok) — always query via `direct.py find`.
- **Native host multimodal tools**: realistic neural TTS (**100% spoken audio at 1.0x**), 3-act score (`pipeline.score_prompt`), only needed `#FFFFFF` plates (`pipeline.cutout_prompt`).
- **Safe framing**: top-edge FG props `y <= 215` (clear of eyeline `y = 250–430`, `safe_top_prop_y`).
- **Two-tier QA**: clear `check` + `qa` before `board.jpg`; verify visually before full `render`. Keep `LOCAL_EDITS = True` + `build/reel/` for 1-shot incremental rebuilds.
