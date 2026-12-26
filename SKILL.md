---
name: red-thread
version: 6.0.0
description: Direct and render multi-plane 3D risograph paper-cut films with printshop optics, audio-reactive VFX, non-linear editing, declarative story.json, native voice/score, pre-vision QA, and dual delivery. Use for shorts, explainers, docs, trailers, fiction, or Red Thread / 02+04 cinema.
---

# Red Thread Studio 6 — 3D Risograph Paper-Cut Cinema

Run commands from this skill dir via `uv run --frozen python scripts/direct.py <cmd>` (`direct.py` below). Start with `direct.py brief`. Keep new work in a separate project folder outside this checkout.

## Visual Identity (Non-Negotiable)
Preserve **02** photographic halftone paper-cutouts + **04** Swiss risograph screen-print geometry, tactile paper stock (`grade.printshop_finish` / `press.finish`), and story-specific 6-ink palettes (`rt.printshop.palette`) staged across 3–5 3D shadowbox planes (`z=0.25` sky to `z=1.45` open-center foreground frames).

Set `"aspect_ratio": "9:16"` in `story.json` for portrait and animate camera and cutouts continuously at 30 fps. Portrait defaults to smooth motion. Landscape (16:9) keeps authored timing by default. Use `look.motion` to override with `"smooth"` or `"authored"`. See [portrait staging](references/v6-system.md#motion-and-vertical-delivery).

## Golden Workflow
| Stage | Command | Outcome |
| --- | --- | --- |
| 1. Init | `direct.py new ../story --from v6-diorama` | Workspace: `story.json`, `film.py`, `mix.json`, `plates/`, `voice/`, `foley/` |
| 2. Find | `direct.py find "<query>" [--kind ...]` | Search 363 audio clips, palettes, presets & APIs in <200 tok |
| 3. Media | `direct.py align raw.wav --project ../story --target 180 --script s.txt --update-mix` · `direct.py isolate raw/ ../story/plates/` | 1.0x 48 kHz voice + SRT + reveal pauses; `#FFFFFF` alpha cutouts (`--frame` for 16:9 FG) |
| 4. Author | Write compact `story.json` -> `direct.py compose --project ../story` | 80–150L spec compiles to editable `film.py` + `mix.json` (`custom_shots.py` escapes) |
| 5. CPU QA | `direct.py check --project ../story && direct.py qa --project ../story` | Pre-flight deps/trims + <2s telemetry (halos, eyeline, save-stack, contrast, 3-act arc) |
| 6. Visual | `direct.py board --project ../story --labels` (`--shot S1 --guides` on edits) | Inspect `build/board.jpg`; patch via `direct.py patch --project ../story --shot S1 --set ...` |
| 7. Export | `direct.py render --project ../story --stems --compact && direct.py verify --project ../story` | 1080p master (`-16 LUFS`, `<= -2 dBTP`, `0.0s` drift) + 720p `<8 MB` `compact.mp4` + `poster.jpg` + `film.srt` |

## On-Demand Micro-Cheatsheets (Progressive Disclosure)
Fetch concise topic cards (150–380 tok) instead of reading references or `scripts/rt/*.py`:
- **Look/VFX**: `cheat diorama` · `cheat cinema` · `cheat type` · `cheat grade` · `cheat vfx` · `cheat palettes`
- **Edit/Audio**: `cheat edit` · `cheat composer` · `cheat audio` · `cheat isolate`
- **Ops/QA**: `cheat workflow` · `cheat qa` · `cheat cli` · `direct.py inspect --project ../story`
- Deep docs (optional): [v6-system](references/v6-system.md), [v5-cinema](references/v5-cinema.md), [colour](references/colour.md), [render](references/render.md), [studio](references/studio.md).

## Guardrails
- **Never read `assets/foley/catalog.js`** (275 KB / ~69k tok) — always query via `direct.py find`.
- **Native host multimodal tools**: realistic neural TTS (**100% spoken audio at 1.0x**), 3-act score (`pipeline.score_prompt`), 14–16+ `#FFFFFF` plates (`pipeline.cutout_prompt`).
- **Safe framing**: top-edge FG props `y <= 215` (clear of eyeline `y = 250–430`, `safe_top_prop_y`).
- **Two-tier QA**: clear `check` + `qa` before `board.jpg`; verify visually before full `render`. Keep `LOCAL_EDITS = True` + `build/reel/` for 1-shot incremental rebuilds.
