# Directing in colour

![The two palettes in A Thousand Miles](showcase/tide.jpg)

The texture and the editing are the through line. Change the inks, setting, geometry, camera and even the way a scene is drawn when the story calls for it. The classic [style card](style.json) specifies the three inks for The Reply. Use [printshop.py](../scripts/rt/printshop.py) for the full set.

For new directed stories, start with `fern`. Keep people in neutral black and white. Use green to lead the eye between plates, reserving mint for the answer or a change in meaning. Keep the original motion and halftone shading when changing palettes.

## Design a visual score

Before generating art, write a row for each change in the audience's understanding. Use a small table in story.md with time, spoken thought, expected image, surprising action, colour or light, and sound. Draw a clear path for the viewer's gaze over the cut. Protect the spoken phrase even if several things happen inside it.

Try each idea as a thumbnail. A useful test is to substitute another subject. If the scene works just as well for it, find a more specific action. For a story about a late train you might track the tea trembling in a station cup. For rising sea levels keep the camera fixed on one family doorstep over decades. For a chip shortage move through the empty socket in an unfinished car to the queue outside a factory. Make the action observable. Diagrams in reporting must use checked data.

A visual passage can use one moving shot with several layers or a series of cuts. Plan detail, scale and silence in waves. Start close, go wide, turn around, or reverse that order. After a fast stretch, give a subject time to do one thing uninterrupted. Make foreground shadows and distant light respond to the same event. Carry a single colour across a radical change of scale. If one legible cut works, save the most elaborate transition for a better moment.

## Starting points

| Treatment | Opening → change | Music key | Try this particular construction |
| --- | --- | --- | --- |
| report | news → brass | bulletin | Unfold a dated receipt into a street scene. |
| science | arctic → lagoon | current | Lift off an outer plate. Move with a single working component. |
| archive | brass → clay | ink | Register two exposures to the same building corner across decades. |
| journey | mesa → lagoon | saffron | Follow an object past a foreground stall into the next location. |
| memory | fig → mesa | tide | Revisit a child's view of the room from adult height. |
| natural | orchard → marine | pond | Track a small animal, then pull back to its entire habitat. |
| mystery | violet → brass | fault | Let a moving shadow suggest one cause. Reveal another source. |
| scale | marine → afterhours | strata | Reuse a human-sized anchor through several scale jumps. |
| sport | afterhours → news | relay | Lock the camera to a wheel. Race the markers past it. |
| play | lagoon → fig | mischief | Repeat the action twice, wait, and change the third landing. |
| loss | clay → arctic | dusk | Replay the composition with an empty space where a person stood. |
| change | afterhours → orchard | lantern | Show the failed attempt and the first thing the solution changes. |

The planner uses English keywords in auto mode. Set a treatment explicitly for other languages or different readings. Pick `--palette carbon` to recall the original palette. A custom palette is six six-digit hex inks in order of dark, paper, signal, second colour, light and shadow. Use them directly in a shot or derive intermediate inks with `printshop.blend(a,b,q)`. The demo uses mesa → marine, overriding the memory defaults.

## Plan two cuts from one performance

Run after rendering the demo with stems, from the skill directory. Use fresh output paths.

```sh
uv run --frozen python scripts/direct.py plan assets/tide/voice/captions.srt --voice assets/tide/build/voice.wav --out ../quiet --motif "conch shell" --treatment memory --pace hold
uv run --frozen python scripts/direct.py plan assets/tide/voice/captions.srt --voice assets/tide/build/voice.wav --out ../detail --motif "conch shell" --treatment natural --variation 3 --pace detail --score strata
uv run --frozen python scripts/direct.py board --project ../detail/ch001
```

The variations are reproducible. Change only `--variation` to try new compositions and moves on the same cuts. Change `--pace` for fewer or more cuts with the same voice. The balanced default groups short lines. Detail can put inserts within a single caption. There is no fixed number of shots. Use `--score none` to start without music. Inspect each chapter's story.md for an alternate angle. Pick, combine or replace proposals. Edit the actual film.py and mix.json in the chapter.

To supply art, place `s0001.png` or numbered layers such as `s0001-01.png`, `s0001-02.png`, `s0001-03.png` in the chapter's plates directory. The single plate comes first and numbered plates follow in filename order. The study stacks them and moves the middle one. When a plate is missing, the planner chooses one of [24 animated illustrations](../scripts/rt/vignettes.py) by matching words and avoiding recent choices. Edit the illustration key directly in film.py or supply a PNG to take its place. For a bespoke scene, import vignettes from rt and call `vignettes.draw(d, 'wheel', q, center=(610,450), size=1.3, colors='arctic')` inside a camera. These are visual analogies. Check that they fit the actual story. For final art, set distinct positions, pivots and depth in the camera. Declare all used plates in SHOTS. Give the agent freedom to design new camera paths, masks and performances.

## Make an original shot

On a 1600 × 900 stage the following shot opens a painted sky across a desk. Supply a transparent kite plate, list it for the shot and replace the desk fill with the outgoing action. In the last shot of a chapter, consider continuing the foreground motion over the join.

```python
from rt import printshop as fx
from rt.press import cut, ramp

def kite_scene(d, shot, q):
    ink, paper, red, teal, light, blue = fx.palette('lagoon')
    d.rect(0, 0, 1600, 900, paper)
    def sky():
        d.rect(0, 0, 1600, 900, blue)
        d.dot(1100, 260, 207, light)
        fx.effect(d, 'sunbeams', q, colors='lagoon', alpha=.48)
        with fx.action(d, 'flutter', q, pivot=(725, 522), amount=.65):
            cut(d, 'kite', 725, 522, 510, pin=(.5, .85), shadow=8)
    fx.transition(d, 'bristles', ramp(q, 0, .24), sky, edge=teal)
```

Call finish once on the final composite as in the templates. For a complex continuous reveal, study the [ocean and room cameras](../assets/tide/film.py). The transition uses a live perspective projection so the moving world becomes the ceiling. The [motion gallery](../assets/motion/index.html) shows every mask, action and effect. Copy only the ones that serve this story.
