---
name: red-thread
version: 6.0.0
description: Direct narrated paper-cut videos with black-and-white characters, custom accent colors, voice-timed animation, risograph print, layered cameras and verified audio. Use for shorts, explainers, documentaries, trailers, fiction and Red Thread / 02+04 cinema.
---

# Red Thread Studio 6

Run `uv run --frozen python scripts/direct.py brief` here first. Below, `direct.py` means the same runner. Keep each film in its own folder outside the checkout.

## Before each new film

Ask both missing choices together and wait for the user's answer before choosing the story or art. Skip choices already given or delegated, including when revising an existing film.

- What theme or mood do you want for this video? For example, a family memory, a mystery or a playful surprise.
- Which accent colors should I add? Keep green like *The Green Bag*, choose another color, or pick a pair.

If the user leaves it to you, choose a theme that fits the subject and use fern green. Keep every character neutral black and white. Put color on signals, props and scenery. Record the theme in `story.md` and set `palette` and optional `"accents":["295CDC","FFB634"]` in `story.json`.

## Voice first, like The Green Bag

1. Start with `direct.py new ../story --from signal`. Replace the example script, shots, art and sound. For the core bundle supply your own plates and story.json.
2. Include spoken narration by default in every film. Write one natural phrase per line in `../story/script.txt`, in the requested language. Give the narrator a point of view. Leave room for reactions and the last image.
3. Use a supplied recording first. Otherwise generate a neural read with `direct.py narrate ../story/script.txt --project ../story --target 60` for English, or use host TTS. For recorded or host audio run `direct.py align raw.wav --project ../story --target 60 --script ../story/script.txt --update-mix`. Replace 60 with the agreed seconds. Keep playback at 1.0x. Shorten and rerecord an overlong script.
4. Listen and check the actual cue times and captions. Match each action to its line, let a reaction occupy a pause, and land the reveal on its word. Run `direct.py compose --project ../story` after alignment and after every new take. Shots follow phrases automatically. To cut 0.2 seconds before line 3 use `"cue":3,"cue_offset":-0.2`. For hand-coded films use the same mix.json timings. See [voice direction](references/v6-system.md#voice-direction).
5. Duck score and effects under speech. Listen to the exported MP4 at the opening, turning point and ending. Check the voice, captions and picture together. If speech generation fails, try another available voice source or report the blocker. Use `--allow-no-voice` only when the user explicitly requests no narration.

## Picture direction

Pair **02** photographic halftone cutouts with **04** Swiss screen-print geometry, paper grain and 3–5 depth planes. Use 2–4 colors per beat. Set `"aspect_ratio":"9:16"` for smooth portrait at 30 fps. Landscape keeps authored motion.

- Start with `{"id":"find","hero":"eye","focus":[0.61,0.48],"target":"tower","aim":[0.17,0.23]}`. Focus and aim are fractions of cropped PNGs. Add `dur` for untimed previews. Directed subjects are monochrome. Use `["character","face",800,450,620]` for manual actors. Avoid global color casts.
- Plant a detail, follow it, dive through it, then return to it with new meaning. Vary `beat` across setup, clue, impact, reveal and return. Inspect both sides of cuts, faces and edges on light and dark. Use `isolate raw.png plate.png --hole 0.7 0.4` for enclosed white gaps.
- Keep foreground props above the eyeline (landscape y <= 215). Inspect the silhouette, hands and feet. Re-isolate or replace dirty cutouts.
- Use `direct.py find` for sounds. Never read `assets/foley/catalog.js`. Use `direct.py cheat workflow` for commands and `cheat composer` for shot controls.

## Delivery

With `--project ../story` on each command, run `check`, `qa`, then `board --labels`. Inspect build/board.jpg and correct framing before `render --stems --compact` and `verify`. Review the 1080p master and the 720p sharing copy. Keep `LOCAL_EDITS = True` and build/reel/ for incremental edits.
