---
name: red-thread
description: Direct, plan, queue, assemble and refine Red Thread Studio v3 films such as The Reply. Use for the 02 + 04 investigative cutout and screen print look, clue-driven visual stories, synchronized Foley, fast local picture edits, or saving feedback about this house style.
---

# Red Thread Studio v3

Use the user's current direction first. Keep this style distinct from other studio looks. Start with `uv run --frozen python scripts/direct.py brief` in the skill directory and look at [the visual reference](references/contact.jpg). Both are small. See [The Reply](references/the-reply.mp4) for pacing. Consult [the setup guide](README.md) once per new environment. Use [the rendering notes](references/render.md) only when making or editing a film.

## Find the story

- For a new brief, ask together for missing essentials such as topic, angle and duration. Use the discretion the creator gives you. On a revision, preserve the prior story, speaker and approved art unless asked to change them.
- Write one concrete question, one visible clue and the moment the clue changes meaning. Consider three possible payoffs. Prefer the one a viewer can work out a beat before the narrator says it. Start inside the event.
- Check factual work against current primary sources. Save links, dates, permissions and reconstruction notes in the episode. Distinguish generated illustrations from evidence.
- Choose a new object for each story. A punched ticket might first tell us where a train went, then reveal who never boarded. A child's chalk line could become a flood level. Invent the transformation that belongs to this particular story.

## Direct the cut

Use [style.json](references/style.json) for ink, palette and art prompts. Compose with **02** for the human detail, a rough photographic edge, a real texture and a tight crop. Open into **04** for the consequence, a bold silhouette with generous space. Use vermilion to guide attention, ivory for light and black for mass. Show meaning with shape and rhythm as well as color. Use the host's available art tool or licensed assets. Prepare separate transparent plates. Build geometry, shadows, marks and type in code.

Place a near edge, an action plane and a far silhouette. Move them at different speeds around the clue. Carry its screen position, direction or sound into the next shot. Let a foreground object conceal a cut. Spend intricate motion on the turn in the story. Leave the rest still enough to read. Keep the paper physical and the subjects anatomically intact.

Lock one calm local narration take before timing shots. Leave room to infer the answer. Choose a particular material for each meaningful action. Let distance change its timbre and position. Use a quiet gap before the payoff and make the score follow the change in meaning. Audition [the sound library](assets/foley/index.html) only as needed.

## Build a long film

Use [the studio guide](references/studio.md) for timed planning, queue controls, the shared performance and chapter assembly. Run `plan` on aligned SRT and the edited WAV. Text-only plans have estimated timing. Read only the current chapter brief and the adjacent handoff. Replace every study label and illustrative graph with original directed scenes. Use the [motion gallery](assets/motion/index.html) for moves and [listening room](assets/foley/index.html) for material cues. Keep the clue, lighting and screen direction consistent across boundaries. Check the first and last frames together. Use one background worker. Assemble verified chapters in order and review the joins on the final master. Use `watch` for a light viewing copy.

## Produce and hand off

1. Create a separate project with `new` or `plan`. Keep the reference film intact. Write the script, cue times and asset notes in that project's story.md. Replace the starter composition. Use short linked sequences for long stories.
2. Run `board`, then `draft`. Watch muted for the clue, listen without pictures for the story and then check them together. Remove effects that compete with the words. Compare the frames against the reference at phone size.
3. Run `render --stems` and `verify`. Use `mix` alone for sound-only revisions. Deliver the actual movie, captions if spoken, and requested extras. Distinguish tested outputs from plans. Preserve the source project.
4. After meaningful feedback, append one concise decision with `remember` and a reason. Only use `--approved` for an explicit lasting user preference. Save a one-off experiment in story.md or as a trial. Review `brief` before handoff. Keep the [decision history](references/decisions.jsonl) with the same checkout as the renderer and examples. Record any implementation change alongside its decision. A preference by itself does not change code.
