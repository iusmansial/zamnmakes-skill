---
name: red-thread
description: Direct and render cinematic paper-cut films with story-specific colour, layered motion, a consistent narrator and synchronized sound. Use for a short, documentary, explainer, trailer, fiction, long-form chapter edit, Red Thread or 02 + 04 style, or a revision of this studio's direction.
---

# Red Thread Studio 4

Work from this directory. Read the [setup](README.md) once, run `uv run --frozen python scripts/direct.py brief` and look at the [colour reel](references/showcase/tide.jpg). The current brief and the creator's latest request lead. Use [the colour guide](references/colour.md) for visual planning or [the studio guide](references/studio.md) for long edits. Open only the current chapter and the adjacent handoff. Keep the full catalogues and media on disk.

## Choose the idea before the effect

1. Ask together for any essential missing topic, angle, audience or duration. If given creative freedom, choose and proceed. For a revision keep the approved facts, narrator, art and timing unless the request changes them.
2. Write the promise in one sentence. Identify what the audience thinks at the opening, what they can discover on their own, and what the final image leaves them feeling. For reporting, check primary sources and save dates, URLs, permissions and reconstruction notes. Label illustrative scenes honestly.
3. Sketch three **different ways of seeing** the subject. Try a character's physical action, a change of scale, and a surprising relationship between two places or moments. Pick the clearest and most surprising. Invent one animation or transition that would make little sense in another story. The included films demonstrate craft. Let their actual props stay in those films.
4. Plan the soundtrack and visuals on the same clock. Set the action, point of focus, colour change, motion, cut and sound for each beat in the project's story.md. Vary the density with the story. Add reaction shots, short inserts or an uninterrupted reveal wherever they earn attention. There is no required shot count or quota of effects.

## Direct the image

Keep the **02** photographic texture, fine scissor edge and human detail. Use **04** screen-print mass, strong silhouettes and space to explain a consequence. Pick inks for this story and change one relationship when meaning changes. Guide attention with size, contrast and motion as well as colour. A literal thread, eye, diagram or red accent needs a reason in this scene. The three-ink prompt in style.json belongs to the classic reference only.

Use your own host's available image tools, licensed materials or original illustration. Prepare independent transparent plates and record provenance. Draw geometry, lighting, shadows, type, mechanisms and particles in code. Stage a foreground obstruction, main action and distant reference when depth helps. Keep anatomy, contact points, perspective and scale believable. Combine a large move with smaller secondary motion, then give the viewer a clean hold. Bridge cuts with a gesture, shape, material, sound or change of viewpoint. Sometimes cut directly.

## Direct the ear

Write for one listener. Read it aloud. Lock one soothing local voice and audition the emotional turn. Cut words before speeding up speech. Time edits to the actual take and keep a breath on both sides of the discovery. Choose the musical arc by ear from the [listening room](assets/foley/index.html) or bring new licensed music. Give each important contact a specific material, distance and position. Make a sound lead us into a scene. Let a sound disappear when the story turns. Check that every word survives on a phone.

## Produce and review

- Follow [rendering](references/render.md). Start a separate project with `new` or `plan`. For timed work use the edited 48 kHz WAV and aligned SRT. Text plans estimate duration. The generated layouts, keywords, score and gestures are proposals. Replace all placeholders, labels and invented diagrams. Write your own camera functions and sound cues when a better idea occurs. Extend the project first, keeping shared code small.
- Run `board`, then `draft`. Check the opening, turn and ending together at thumbnail size. Watch muted. Can someone explain the change? Listen without pictures. Is the voice natural and the story clear? Then check sync, edges, physical continuity, caption readability, repeated compositions and music joins. Fix weak beats before final rendering.
- For longer work keep one performance, direct each chapter and vary the scale and score across chapters. Run one background worker and assemble verified chapters in order. Watch the joins.
- Run `render --stems` and `verify`. Use `mix` for sound-only changes. Deliver the film, captions for speech and requested extras. Preserve editable sources. Distinguish tested results from planned work.
- Log enduring preferences with `remember` and a reason. Use `--approved` only for an explicit lasting user decision. Save trials separately. Record an effective technique as a success with its source. Keep the [ledger](references/decisions.jsonl) with the renderer. Check `brief` before handoff.
