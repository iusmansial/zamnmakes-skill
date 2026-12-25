# Fridays · A two-chapter study

A line of print becomes a signal. The [three-line read](read.txt) uses estimated timing over twelve seconds. The ticket, platform number, departure time and cancellation are fictional. These are editable boards with provisional sound cues. Narration and final sound design are open.

![A ticket slides onto the piano keys](ch001/board.jpg)

[First chapter](ch001/film.py) · [Direction](ch001/story.md) · [Timing](ch001/voice/captions.srt)

![The ticket flips and its stripe becomes a stop signal](ch002/board.jpg)

[Second chapter](ch002/film.py) · [Direction](ch002/story.md) · [Timing](ch002/voice/captions.srt)

## Try the handoff

From the skill folder, run the following commands using fresh paths.

```sh
uv run --frozen python scripts/direct.py plan assets/fridays/read.txt --seconds 12 --chapter 6 --motif "Vermilion stop line on the ticket" --out ../timing
uv run --frozen python scripts/direct.py board --project ../timing/ch001
uv run --frozen python scripts/direct.py board --project ../timing/ch002
```

Compare the symbolic study with the authored boards above. Copy the two supplied film.py files into their corresponding working chapters to see how the line carries the cut. Keep the camera functions and their dependencies together. Use `board` again. For a release, plan a fresh timeline from the edited recording and timed captions. Check the breath after “piano” before retiming each performance. Try a close paper slide, a paper turn and a beat of silence before the stamp.
