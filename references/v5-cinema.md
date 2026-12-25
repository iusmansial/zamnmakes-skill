# Red Thread Studio 5 — Multi-Plane 3D Cinema Reference

Studio 5 (`v5.0.0`) preserves all Studio 4 (`v4.0.0`) risograph palettes, paper grain, incremental reel caching, chapter queuing, and broadcast mastering while adding six modular production libraries in `scripts/rt/`:

| Module | Role |
| --- | --- |
| `rt.align` | 48 kHz 24-bit PCM voice conversion, RMS phrase slicing at 1.0x cadence, 1.4–2.2 s reveal pauses, and auto-SRT generation |
| `rt.isolate` | Fast scanline flood-fill alpha isolation from 4 edges + center-opening seeding, corner watermark cleanup, 1 px edge feathering + matte decontamination, and tight cropping |
| `rt.diorama` | True 3D perspective shadowbox camera (`DioramaCam`, `p_cut`), explicit depth planes (`z = 0.25..1.45`), depth-scaled shadows, optional DOF blur, and eyeline safe-framing guides |
| `rt.cinema` | 3D flips/unfolds/door reveals (`card_flip`, `page_unfold`, `door_part`), optical metaphors (`iris_tunnel`, `viewfinder_hud`, `memory_echo`, `receding_time`), and stratified atmosphere (`p_rain`, `p_steam`, `p_hills`, `light_shafts`, `memory_lanterns`, `warm_bloom`) |
| `rt.type` | Swiss printshop typography (`handwritten`, `ledger_sheet`, `rubber_stamp`, `strikethrough`, `counter`, `title_whisper`, `closing_lockup`, `tracked_text`) |
| `rt.pipeline` | Native host prompt builders (voice, 3-act score, 3 cutout archetypes), silence-split score mixing, pre-flight audio & transition-boundary validator (`direct.py check`), and dual delivery (`compact.mp4` 720p `< 8 MB` + `poster.jpg`) |

---

## 1. Environment-Native Production Workflow

### Step A — Voice Narration (`rt.align`)
Generate a single continuous take with your host's native neural TTS (e.g., `Charon`), keeping natural 1.0x delivery with calm phrasing. Then slice and align without altering speech speed:

```sh
uv run --frozen python scripts/direct.py align raw/narration.wav \
  --project ../my-film --target 180.0 --script ../my-film/script.txt \
  --pause 1.8 --update-mix
```

Python API:
- `to_pcm48(src, dest, *, channels=None)` — converts any FFmpeg-readable format to 48 kHz 24-bit `pcm_s24le` WAV.
- `detect_phrases(wav_path, *, threshold_db=-38.0, min_silence=0.28, min_phrase=0.22, pad=0.04)` — returns `[(src_start, src_end), ...]`.
- `slice_timeline(phrases, target_seconds, *, lead_in=0.6, tail_out=2.0, reveal_indices=None, reveal_pause=1.8)` — returns `[[src_start, src_end, timeline_at], ...]` preserving 100% of spoken audio at 1.0x cadence.
- `build_captions(narration, script, *, max_chars=46)` — generates monotonic non-overlapping SRT mapped to exact narration windows.
- `align_narration(src_audio, project_dir, target_seconds, *, script=None, reveal_indices=None, reveal_pause=1.8, update_mix=False)` — end-to-end helper.

### Step B — Native 3-Act Original Score (`rt.pipeline`)
Prompt native music generation (e.g., Lyria) with `pipeline.score_prompt(treatment, mood, seconds, climax_at)`:
- **Act 1**: warm, intimate opening establishing the melodic motif.
- **Act 2**: restless, tense, quietly escalating middle.
- **Climax Silence**: hush cleanly across `(quiet_start, quiet_end)` right before the emotional turn.
- **Act 3**: soaring cathartic resolution with held decay.

Split into `mix.json` events:
```python
from rt.pipeline import prepare_score, split_score_events
score = prepare_score('raw/lyria_score.wav', '../my-film', name='score-original')
events = split_score_events(
    'score-original', score['duration'], 180.0,
    quiet_windows=[(128.5, 131.5)],
    db=-17.0, post_reveal_db=-15.5, fade_in=1.2, fade_out=1.8,
)
```

### Step C — 14–16+ Layered Cutouts & Alpha Isolation (`rt.isolate`)
Generate plates on pure solid `#FFFFFF` using `pipeline.cutout_prompt(archetype, subject, palette_name)`:

| Archetype | Aspect | Plane `z` | Isolation mode | Examples |
| --- | --- | --- | --- | --- |
| `foreground_frame` | `16:9` | `1.35–1.50` | `--frame` (4 edges + center opening, no crop) | Wrought-iron gate, kitchen shelves & curtains, doorway, skyscrapers, overhanging branches, window sill |
| `hero_prop` | `1:1` | `0.95–1.10` | default (4 edges, tight crop, optional `--sticker-border`) | Hero character, hands holding photo/ticket, vintage camera, teacup |
| `midground_echo` | `1:1` | `0.35–0.75` | default (4 edges, tight crop) | Secondary furniture, station clock, distant silhouette, past-self echo |

CLI batch or single isolation:
```sh
uv run --frozen python scripts/direct.py isolate raw/fg_kitchen.png ../my-film/plates/fg_kitchen.png --frame
uv run --frozen python scripts/direct.py isolate raw/hero_cup.png ../my-film/plates/hero_cup.png --feather 1.0
uv run --frozen python scripts/direct.py isolate raw_plates/ ../my-film/plates/
```

---

## 2. Multi-Plane 3D Paper-Cut Diorama (`rt.diorama`)

### Depth Planes & Perspective Equation
Every plane `z` projects relative to vanishing center `(800, 450)`:
- Parallax displacement: `wx = x - cam_x * z`, `wy = y - cam_y * z`
- Perspective dolly scale: `scale(z) = 1 / (1 - push * z / focal)` with smooth pass-through fade as foreground layers glide past the lens.
- Depth-scaled shadows (`cam.shadow_for(z)`) and optional quantized shallow DOF (`cam.blur_for(z)` for `z < 0.60` and `z > 1.35`) keep Skia plate caches warm across frames.

### Safe-Framing Geometry (1600 × 900)
- `SAFE_FRAME['top_fg_max_y'] = 215`: Top-edge foreground props (hanging pans, branches, eaves) should terminate above `y = 215`.
- `SAFE_FRAME['eyeline_band'] = (250, 430)`: Keep character eyes completely clear of foreground edges.
- `SAFE_FRAME['hero_window'] = (240, 220, 1360, 760)`: Central open staging zone inside 16:9 frames.
- `SAFE_FRAME['subtitle_y'] = 785`: Bottom 115 px safe band for captions and credits.
- Use `safe_top_prop_y(prop_height)` to position top props and `direct.py board --guides` to inspect clearance visually.

---

## 3. Worked v5 Multi-Plane `film.py` Skeleton

```python
from rt.core import FPS
from rt.press import ramp, finish
from rt import printshop as fx, diorama as dio, cinema as cin, type as ty

LOCAL_EDITS = True
SHOTS = [
    ('Opening', 0, 180, ['fg_gate', 'hero_child', 'mid_house']),
    ('Reveal', 180, 360, ['hero_photo', 'echo_child']),
    ('Closing', 360, 450, []),
]
MOMENTS = dio.qa_moments(SHOTS, target=18, extras=[7.25])  # includes 3D flip midpoint

def opening(d, t):
    q = ramp(t, 0.0, 6.0)
    ink, paper, red, teal, gold, shadow = fx.palette('mesa')
    d.rect(0, 0, 1600, 900, paper)
    cam = dio.DioramaCam.dolly(q, push=(0.0, 0.24), pan_x=(-30, 30), dof=0.65)
    cin.p_hills(d, cam.x, dio.Z_SKY, y=580, amp=65, col=shadow)
    dio.p_cut(d, cam, 'mid_house', 1020, 500, 560, z=dio.Z_MID)
    dio.p_cut(d, cam, 'hero_child', 760, 510, 620, z=dio.Z_HERO)
    cin.p_rain(d, t, layer_z=1.35, puddles=True, cam_x=cam.x)
    cam.frame(d, 'fg_gate', z=dio.Z_FORE)
    ty.title_whisper(d, 'A QUIET STREET', q, subtitle='1999')
    if t > 5.4:
        fx.transition(d, 'pages', ramp(t, 5.4, 6.0), lambda: reveal(d, t), edge=red)

def reveal(d, t):
    q = ramp(t, 6.0, 12.0)
    ink, paper, red, teal, gold, shadow = fx.palette('marine')
    d.rect(0, 0, 1600, 900, ink)
    cin.memory_echo(d, 'echo_child', 420, 450, 500, alpha=0.32, blur=4.0, tint=gold)
    cin.card_flip(
        d, ramp(t, 6.5, 8.0),
        front_fn=lambda d: d.rect(-260, -170, 520, 340, teal),
        back_fn=lambda d: ty.handwritten(d, ['Meet me at four.', 'Bring the key.'], ramp(t, 7.6, 10.5), x=0, y=-50),
        tilt=-2.5,
    )
    ty.counter(d, 1999, 2014, q, corner='tr', digits=4)

def closing(d, t):
    ty.closing_lockup(d, 'A QUIET STREET', ramp(t, 12.0, 15.0), sublabel='RED THREAD STUDIO 5')

CAMERAS = {'Opening': [opening], 'Reveal': [reveal], 'Closing': [closing]}

def draw(d, _, shot, i):
    t = (shot['start'] + i) / FPS
    CAMERAS[shot['kind']][0](d, t)
    finish(d)
```

Notice `Opening` calls `fx.transition(..., lambda: reveal(d, t))`: `direct.py check` and `direct.py render` automatically union `Reveal`'s declared plates (`hero_photo`, `echo_child`) and `reveal` camera function into `Opening` so transition boundaries never throw missing-dependency errors.

---

## 4. Pre-Flight Check, Visual QA Gate & Dual Delivery

```sh
# 1. Generate 18-20 panel storyboard (~8-12 s) and visually inspect build/board.jpg
uv run --frozen python scripts/direct.py board --project ../my-film --labels
uv run --frozen python scripts/direct.py board --project ../my-film --guides --labels

# 2. Pre-flight check (audio files, strict trim bounds, plates, MOMENTS, transition auto-union)
uv run --frozen python scripts/direct.py check --project ../my-film

# 3. Render broadcast 1080p master + stems + Drive-ready 720p (<8 MB, +faststart) + 16:9 poster
uv run --frozen python scripts/direct.py render --project ../my-film --stems --compact

# 4. Full decode, loudness, peak and sync verification
uv run --frozen python scripts/direct.py verify --project ../my-film
```
