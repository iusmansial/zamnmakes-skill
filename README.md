# Red Thread Studio v3

A portable film skill for the 02 + 04 house style. The example is **The Reply**, an original 16-second fictional story about two brothers during a blackout.

[Open Studio](studio.html) · [Watch the cut](references/the-reply.mp4) · [Find a sound](assets/foley/index.html) · [Trace a cutout](assets/cut.html) · [Open the directing brief](SKILL.md)

![Frames from The Reply](references/contact.jpg)

[Motion gallery](assets/motion/index.html) · [Chapter workflow](references/studio.md) · [Rain benchmark](references/benchmark.md) · [Sound credits](references/sound-bank.md)

Use `plan` for a timed script or one aligned performance. Direct the hero shots, queue finished chapters while editing the next one, then assemble the verified master. All drawing, mixing, cache checks and assembly run locally. The planner produces editable timing studies. New illustration, narration and final art direction are separate creative steps.

## Install

Extract the ZIP into a folder named red-thread, or clone the local Git bundle. Run this from your chosen workspace, replacing the bundle path with your own. Choose an unused destination. This is a local repository with no hosted remote.

```sh
git clone "/path/to/Red-Thread-v3.bundle" .agents/skills/red-thread
cd .agents/skills/red-thread
uv sync --frozen
uv run --frozen python scripts/direct.py brief
uv run --frozen python scripts/direct.py board
uv run --frozen python scripts/direct.py draft
```

Use [uv](https://docs.astral.sh/uv/) with Python 3.11 or 3.12 and [FFmpeg](https://ffmpeg.org/) on PATH with AAC, mov_text, ebur128 and alimiter. The first sync may download Python and packages. The reference and the starter render locally on CPU without API keys. The real example includes ready-to-mix audio. A speech model and image generator for new subjects are separate choices. Open the HTML tools locally after extracting the whole folder.

- **Antigravity** can discover the workspace skill under [.agents/skills](https://antigravity.google/docs/skills/).
- **Codex** can use the same SKILL.md. For a personal installation point your Codex skills folder at this checkout, or copy red-thread into ~/.codex/skills. Reload the host to pick up a new skill.
- **Other agents** can read SKILL.md directly. File access and command execution are needed to produce a movie. For hosts without command access, transfer the episode files to the machine with the renderer.

Try this instruction in a new session.

> Use $red-thread. Make a 20-second mystery about a missing train ticket. Read the current brief, choose a new visual clue, keep one voice and let me see the board before the final render.

See [render.md](references/render.md) for project creation, output paths, custom assets, timing, sound mixing and quality checks. Run `uv run --frozen python -m unittest discover -s tests` for a smoke test.

## Start an editable copy

Use an absolute path outside the skill for your project. The default is a small timing sketch. The two other templates are The Reply and [Downline](references/downline.mp4), a four-second experiment where a clock hand tells us where to find the train. Both pull effects from the shared library. Drop project-specific WAVs with the same names into the new foley folder to override them.

```sh
uv run --frozen python scripts/direct.py new ../my-film --from reply
uv run --frozen python scripts/direct.py board --project ../my-film
uv run --frozen python scripts/direct.py new ../my-train --from downline
uv run --frozen python scripts/direct.py draft --project ../my-train
```

When you add takes to the shared bank, run `uv run --frozen python scripts/catalog.py` to rebuild the local waveforms. Add a descriptive label to that script and put the sound's origin in the provenance record.

## Keep the style across revisions

Share one working checkout between tools. Each new episode gets a snapshot called direction.json. The latest approved preference under each key is what future agents see in `brief`. Use stable keys for changes to the same preference. The ledger is local. Independent copies only see changes once you sync them.

```sh
uv run --frozen python scripts/direct.py remember pacing "Try a longer pause before the answer." --why "Testing the reveal"
uv run --frozen python scripts/direct.py brief
```

The example records a trial. After explicit approval, repeat with the confirmed wording and `--approved`. Preserve earlier rows. Update any affected code, tests and references together. Commit the changed files in the canonical checkout to track an increment, then update other installations through Git or distribute a fresh archive. A Git bundle is a snapshot. It does not receive later commits. A ZIP contains no Git history.

## Source notes

[Art and sound records](references/provenance.json) identify the media and prompts. The reference uses illustrated fictional characters, generated sound effects, an original generated score and the existing synthetic local narration. The included Manrope font retains its [OFL license](assets/OFL.txt). Keep attribution and permissions with any new material. No publishing action is part of the renderer.
