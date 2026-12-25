# Red Thread Studio 5

Keep one story, one recording and one timing reference. Build a long film as a sequence of short chapters. Everything below runs from the skill folder after `uv sync --frozen`. The live checkout is shared between agents. The CPU path runs without an API key or network once the environment is installed. For multi-plane 3D diorama staging, environment-native voice/score alignment, and visual QA, see [v5-cinema.md](v5-cinema.md).

## Direct the story

1. Write the payoff first. Name the object that changes meaning. Plant it in a human action and repeat the action with one missing detail. A 10–12 minute story needs smaller answers along the way. Each chapter should change what the viewer expects next.
2. In each chapter reserve one shot for the hardest animation, such as the mechanism behind a claim. Stage a reaction, a source and a consequence around it. Make the precise action happen on the word or the breath that earns it. Reuse the camera code, then change the blocking and the point of view.
3. Rehearse the ending against the opening early. Carry a sound, angle or trajectory between chapters. Record the same speaker on one edited timeline. On a hot laptop, finish local speech before starting a long picture queue.
4. Run `brief`. Read [the colour guide](colour.md) and the current chapter's story.md. Use the visual and sound libraries on demand. The full plan, effect index and ledger stay on disk. Ask for missing creative decisions together unless the user has delegated them.

## Set up the timeline

```sh
uv run --frozen python scripts/direct.py plan ../narration.srt --voice ../aligned.wav --out ../film --motif "a brass bell" --chapter 60
uv run --frozen python scripts/direct.py board --project ../film/ch001
uv run --frozen python scripts/direct.py draft --project ../film/ch001 --stems
```

Use a fresh folder. SRT cues must be ordered and non-overlapping. Use the actual edited voice, with the pauses included, at 48 kHz mono or stereo. Each chapter gets a lossless slice, one common gain and frame-based timing. Preserve the generated continuous_gain setting while those slices are intact. When re-recording, recalculate it for the whole recording. Check that a chapter break really falls in a pause. Keep a little room for effects to decay near a join.

A reading script also works. For example, `plan ../script.txt --seconds 660 --motif "a brass bell" --out ../study` allocates an estimated 11 minutes by word count. Replace that provisional timing with a fresh SRT plan before finishing the animation. Chapter lengths are targets. A long subtitle without a cut point stays whole. Use `--seconds` for intentional headroom at the end of a timed edit.

The planner groups lines using their timing and uses English sentence cues for an initial shot list. It suggests shot roles, transitions, sound hits and compositions. **The result is a timing study.** Words, diagrams and circles in the study are stand-ins. Check sources and replace the examples with bespoke artwork and measured values before release. The planner cannot infer a licensed visual, research a claim or judge the payoff.

- `plan.json` is a snapshot for scheduling. `direction.json` freezes the current preferences. Use the chapter's film.py and mix.json as the live edit.
- Drop a transparent PNG such as `plates/s0001.png` or a stack such as `plates/s0001-01.png` and `plates/s0001-02.png` beside the first chapter's film.py to replace an abstract symbol. Change the matching camera function to recompose, animate and remove the timing labels. Keep the camera dependency list accurate. See [rendering](render.md).
- Use one composition function per shot. The generated LOCAL_EDITS setting assumes local time and explicit shot dependencies. A shared helper change still repaints its chapter. Include files used by all cameras in SHARED_INPUTS. Keep custom drawing logic in film.py or declare the module file as an input.

See [Fridays](../assets/fridays/README.md) for two worked chapters that carry a red ticket stripe into a railway signal.

## Direct a move

[Audition the presets](../assets/motion/index.html) and copy a call into a shot. There are 266 previews, including 24 illustrated scenes and 20 new transitions, 16 atmosphere effects and 16 prop motions in rt.printshop. Use progress q from 0 to 1. The camera and actor functions are rigid transforms. For a hand or instrument, choose a real joint as the pivot. Move the near and far planes separately. Keep the incoming composition fully painted when the mask opens.

```python
from rt import motion
from rt.press import cut, INK, IVORY, RED

def station(d, q):
    d.rect(0, 0, 1600, 900, IVORY)
    with motion.move(d, 'track-far', q, depth=.45):
        cut(d, 'roofs', 800, 610, 1860, tint=INK)
    d.dot(932, 326, 270, RED)
    with motion.move(d, 'track-near', q):
        with motion.actor(d, 'lean-soft', q, pivot=(740, 752)):
            cut(d, 'witness', 740, 464, 553, shadow=12)
    motion.atmosphere(d, 'dust-ivory', q)

# Paint the outgoing shot first. Expose station over the first 10 frames.
# motion.reveal(d, 'tear-east', min(1, i / 9), lambda: station(d, q))
```

List both plates in the shot. Finish once after the composite. [The listening room](../assets/foley/index.html) filters by file or material. Set cue.at to the contact frame divided by 30. Keep a short lead-in for the attack and audition in context. [The source list](sound-bank.md) travels with the media.

## Background builds

```sh
uv run --frozen python scripts/direct.py doctor
uv run --frozen python scripts/direct.py enqueue ../film/ch*
uv run --frozen python scripts/direct.py work --background --idle 90
uv run --frozen python scripts/direct.py status
uv run --frozen python scripts/direct.py assemble ../film/ch* --out ../master
uv run --frozen python scripts/direct.py watch ../master/film.mp4
```

Enqueue approved chapters as they become ready. Use zero-padded names and verify the order. Run assemble once the queue is done. Use a dedicated output folder. The assembler checks each chapter's live inputs, receipt, master, frame count and verification. It copies compressed video packets, shifts captions, streams the float mixes and masters the whole program once. It checks every frame and writes chapter offsets into verify.json. Listen across the joins. Re-enqueue a changed chapter and assemble again.

- The worker runs serially. Render and mix include stems and verification. Use `enqueue --action draft` for a light review or `--action mix` after changing only the soundtrack. Use `pause`, `resume` and `retry ID`. Restart `work` if the worker has exited. Failed jobs remain visible. A new worker recovers interrupted jobs and reuses intact clips. Use the same `--queue PATH` on each command to isolate a project. Avoid two queues editing the same output.
- The default queue, per-job logs and background service log live in .studio/. With a Linux user systemd service, background work uses low priority and a 72% quota of **one** logical CPU. The foreground worker and systems without user services have no quota. `--quota` controls the background service only. The worker samples available Linux CPU package sensors and pauses its process group at 94°C. It restarts below 86°C, or after 12 seconds with two consecutive readings below 92°C. Manual pauses remain in force. Use `--ceiling` to change the threshold. Sensor polling cannot guarantee a maximum temperature. Without a sensor it cannot thermally pause. Windows honors a manual pause between jobs.
- Drafting after a master keeps separate stems in build/draft-bus/ and keeps draft.mp4 at its normal path. Use `mix` alone for a change to levels or subtitles. Intact masters and every requested stem are verified by content before reuse. Retain build/reel. Cache validation still reads the files. A long film takes substantial disk space. Clean old scratch builds only after preserving the source and final deliverables.
- Use one trusted checkout. A film.py is executable code. Store decisions with `remember KEY "wording" --why "context" --state trial|approved|rejected|success --source "episode/shot"`. Pass one state. Trials stay out of brief. Only explicit user preferences belong in approved. A success is a reference, never a new house rule. Independent checkouts need Git sync.

## Hardware

The local test machine uses an Intel UHD 620. The release master remains 1080p30, x264 CRF 17. VAAPI can accelerate full-frame decode checks and optional 960 × 540 viewing copies. The latter are lossy proxies. Add `--compact` to watch to choose the smaller CPU review format and write compact.mp4 beside the master. For the Rain test the two viewing copies were 73.1 MB on Intel and 17.1 MB on CPU. Keep the master for publication. Hardware failure falls back to software. Set RT_GPU=0 for CPU-only work. RT_DEVICE overrides the render node and RT_FFMPEG selects a VAAPI-capable binary. The master uses FFmpeg on PATH. Run doctor after moving machines.

On the tested Ubuntu 25.04 x86-64 setup only, an optional `uv run --frozen python scripts/install_intel.py --install` extracts packages into .local-media, including the Ubuntu non-free Intel media driver. It uses the machine's APT indexes and checks package hashes. No system package or global driver settings change. Availability depends on the archives and existing shared libraries. Drivers and private caches stay out of the portable release. Other laptops can use their system FFmpeg or the CPU fallback.

See [the measured comparison](benchmark.md) for the Rain run and repeat instructions.
