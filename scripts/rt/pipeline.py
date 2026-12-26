"""Environment-native multimodal pipeline helpers, pre-flight validator, and dual delivery export."""
import ast
import inspect
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import av
import numpy as np
import skia as sk
import soundfile as sf
from .align import to_pcm48
from .chapters import cues
from .core import ASSETS, FPS, RATE, checksum, digest, load
from .delivery import ff
from .diorama import ARCHETYPES
from .draw import Stage
from .printshop import PALETTES, palette
from .type import tracked_text


# ---------------------------------------------------------------------------
# 1. Native Host Generation Prompt Builders (Voice, 3-Act Score, 3-Archetype Cutouts)
# ---------------------------------------------------------------------------

def voice_spec(script_tone='warm, unhurried, intimate documentary narrator', voice='Charon',
               target_seconds=180.0):
    """Structured prompt specification for native host neural TTS generation."""
    return {
        'voice': voice,
        'target_seconds': float(target_seconds),
        'delivery': script_tone,
        'guidance': (
            'Record one continuous take in a single consistent realistic neural voice at 1.0x natural cadence. '
            'Pause naturally between sentences and leave slightly longer breaths before emotional turns. '
            'Align with rt.align.align_narration() to convert to 48 kHz 24-bit PCM and insert 1.4-2.2 s reveal pauses.'
        ),
    }


def score_prompt(treatment, mood, seconds=180.0, climax_at=None, instruments=None):
    """Generate a 3-act original instrumental score prompt for native music generation (e.g., Lyria)."""
    climax = round(seconds * 0.72 if climax_at is None else float(climax_at), 1)
    inst = instruments or 'warm felt piano, soft acoustic strings, subtle upright bass, restrained brass swells'
    return (
        f'Original instrumental film score ({int(round(seconds))}s, {treatment} / {mood}), no vocals. '
        f'Instrumentation: {inst}. '
        f'3-act emotional arc: '
        f'(1) 0s-{int(seconds * 0.35)}s warm intimate opening establishing motif; '
        f'(2) {int(seconds * 0.35)}s-{int(climax)}s restless, tense, quietly building momentum; '
        f'(3) hush and drop out cleanly around {climax}s for a quiet breathing beat before the emotional reveal; '
        f'(4) {int(climax + 2)}s-{int(seconds)}s soaring cathartic resolution tapering to a gentle held decay.'
    )


def cutout_prompt(archetype, subject, palette_name='mesa'):
    """Generate a solid-#FFFFFF Nano Banana cutout prompt matching one of the 3 v5 diorama archetypes."""
    if archetype not in ARCHETYPES:
        raise KeyError(f'Unknown archetype {archetype!r}; choose from {list(ARCHETYPES)}')
    inks = palette(palette_name)
    hex_str = ', '.join(f'#{c}' for c in inks[:5])
    treatment = ('Neutral black and white photographic print, no colored inks or color cast'
                 if archetype == 'hero_prop' else f'Printshop palette ({palette_name}: {hex_str})')
    base = (
        f'Risograph screen-print and tactile photographic paper-cutout illustration of {subject}. '
        f'Coarse halftone ink grain, hand-cut scissor edges. {treatment}. '
        f'Strictly isolated on a flat, pure solid #FFFFFF white background. '
        f'No cast shadows on the backdrop, no text, no watermark, no background scenery.'
    )
    if archetype == 'foreground_frame':
        return (
            f'16:9 widescreen foreground architectural/environmental framing cutout of {subject} '
            f'arranged strictly around the outer edges with a wide, completely empty solid #FFFFFF center opening '
            f'(central 55% clear and top hanging elements above the upper 24% line so faces stay unobstructed). '
            + base
        )
    if archetype == 'hero_prop':
        return (
            f'1:1 centered hero subject cutout of {subject} with a crisp continuous dark contour, no white border, no loose specks, '
            f'and rich halftone ink detail, generous pure #FFFFFF margin on all four sides. '
            + base
        )
    return (
        f'1:1 midground/background silhouette cutout of {subject} with clean paper-cut edges and screen-print mass, '
        f'generous pure #FFFFFF margin on all four sides. '
        + base
    )


# ---------------------------------------------------------------------------
# 2. Native Original Score Preparation & Silence-Split Mixing
# ---------------------------------------------------------------------------

def prepare_score(src_audio, project_dir, name='score-original'):
    """Convert a native stereo film score to 48 kHz 24-bit stereo WAV in project/foley/."""
    dest = Path(project_dir) / 'foley' / f'{name}.wav'
    to_pcm48(src_audio, dest, channels=2)
    info = sf.info(dest)
    return {'file': name, 'path': str(dest), 'duration': round(info.duration, 4), 'channels': info.channels}


def split_score_events(score_name, score_duration, total_seconds, *,
                       quiet_windows=(), db=-17.0, fade_in=1.2, fade_out=1.8,
                       crossfade=1.6, post_reveal_db=None, timeline_sync=None):
    """Split a 48 kHz stereo score across climax quiet beats with smooth fades and strict trim bounds.

    When the score WAV covers total_seconds (e.g. a full 3-act Lyria score), active spans align
    directly to their timeline timestamps so the post-silence soaring resolution lands on cue.
    Shorter cues advance and crossfade cleanly without exceeding the WAV's actual duration.
    """
    score_duration = float(score_duration)
    total_seconds = float(total_seconds)
    if score_duration <= 0.1 or total_seconds <= 0:
        raise ValueError('score_duration and total_seconds must be positive')

    # Merge and clamp quiet windows inside [0, total_seconds].
    windows = []
    for a, b in sorted((float(lo), float(hi)) for lo, hi in quiet_windows):
        a = max(0.0, min(total_seconds, a))
        b = max(a, min(total_seconds, b))
        if b - a < 0.05:
            continue
        if windows and a <= windows[-1][1]:
            windows[-1] = (windows[-1][0], max(windows[-1][1], b))
        else:
            windows.append((a, b))

    # Derive active music spans around the silence windows.
    spans = []
    cursor = 0.0
    for qa, qb in windows:
        if qa - cursor >= 0.25:
            spans.append((cursor, qa))
        cursor = qb
    if total_seconds - cursor >= 0.25:
        spans.append((cursor, total_seconds))

    events = []
    max_safe = max(0.05, math.floor((score_duration - 0.002) * 1000.0) / 1000.0)
    sync_mode = (max_safe >= total_seconds - 0.05) if timeline_sync is None else bool(timeline_sync)
    src_cursor = 0.0

    for idx, (s_start, s_end) in enumerate(spans):
        is_post = bool(windows) and idx == len(spans) - 1
        span_db = float(post_reveal_db) if (is_post and post_reveal_db is not None) else float(db)
        if sync_mode and s_end <= max_safe + 0.001:
            t0 = round(s_start, 3)
            t1 = min(max_safe, round(s_end, 3))
            actual_len = t1 - t0
            if actual_len >= 0.05:
                fi = min(fade_in, actual_len * 0.4)
                fo = min(fade_out, actual_len * 0.4)
                events.append({
                    'file': score_name,
                    'bus': 'score',
                    'at': round(s_start, 3),
                    'trim': [t0, t1],
                    'db': span_db,
                    'fade': [round(fi, 3), round(fo, 3)],
                })
            continue

        pos = s_start
        while pos < s_end - 0.05:
            if src_cursor >= max_safe - 0.25:
                src_cursor = 0.0
            want = s_end - pos
            avail = max_safe - src_cursor
            seg_len = min(want, avail)
            if seg_len < 0.1:
                src_cursor = 0.0
                avail = max_safe
                seg_len = min(want, avail)
            t0 = round(src_cursor, 3)
            t1 = min(max_safe, round(src_cursor + seg_len, 3))
            actual_len = t1 - t0
            if actual_len < 0.05:
                break
            fi = min(fade_in if pos == s_start else crossfade, actual_len * 0.4)
            fo = min(fade_out if (pos + actual_len >= s_end - 0.05) else crossfade, actual_len * 0.4)
            events.append({
                'file': score_name,
                'bus': 'score',
                'at': round(pos, 3),
                'trim': [t0, t1],
                'db': span_db,
                'fade': [round(fi, 3), round(fo, 3)],
            })
            src_cursor = t1
            if pos + actual_len >= s_end - 0.05:
                break
            pos += max(0.1, actual_len - min(crossfade, actual_len * 0.35))

    return events


# ---------------------------------------------------------------------------
# 3. Pre-Flight Audio & Transition-Boundary Dependency Validator
# ---------------------------------------------------------------------------

_PLATE_CALL_NAMES = {'cut', 'p_cut', 'memory_echo', 'frame', 'plate', 'ink_cut', 'rim_light_cut'}
_TRANSITION_CALL_NAMES = {
    'transition', 'reveal', 'wipe', 'door_part', 'card_flip', 'page_unfold',
    'match_cut', 'split_screen', 'pip',
    'ink_bleed', 'watercolor_wash', 'origami_fold', 'burn_through', 'whip_pan',
    'cinema_transition', 'split_diopter', 'ink_ghost',
}


def _parse_film_graph(source):
    """Extract top-level function call graph and static plate literals from film.py."""
    tree = ast.parse(source)
    funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    calls = {name: set() for name in funcs}
    transition_calls = {name: set() for name in funcs}
    plates = {name: set() for name in funcs}

    for fname, fnode in funcs.items():
        for node in ast.walk(fnode):
            if not isinstance(node, ast.Call):
                continue
            target_name = None
            if isinstance(node.func, ast.Name):
                target_name = node.func.id
            elif isinstance(node.func, ast.Attribute):
                target_name = node.func.attr

            if target_name in funcs:
                calls[fname].add(target_name)

            # Detect functions invoked inside transition/reveal callbacks (including lambdas).
            if target_name in _TRANSITION_CALL_NAMES:
                for arg in list(node.args) + [kw.value for kw in node.keywords]:
                    for sub in ast.walk(arg):
                        if isinstance(sub, ast.Call):
                            sub_name = sub.func.id if isinstance(sub.func, ast.Name) else (
                                sub.func.attr if isinstance(sub.func, ast.Attribute) else None
                            )
                            if sub_name in funcs:
                                transition_calls[fname].add(sub_name)
                        elif isinstance(sub, ast.Name) and sub.id in funcs:
                            transition_calls[fname].add(sub.id)

            # Collect static plate string literals passed to cut / p_cut / cam.cut / memory_echo / cam.frame.
            if target_name in _PLATE_CALL_NAMES:
                lit_idx = 2 if target_name == 'p_cut' else (0 if target_name == 'plate' else 1)
                if len(node.args) > lit_idx and isinstance(node.args[lit_idx], ast.Constant) and isinstance(node.args[lit_idx].value, str):
                    plates[fname].add(node.args[lit_idx].value)
                for kw in node.keywords:
                    if kw.arg in ('file', 'plate') and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                        plates[fname].add(kw.value.value)

    return funcs, calls, transition_calls, plates


def _reachable(start_names, graph):
    seen = set()
    stack = list(start_names)
    while stack:
        cur = stack.pop()
        if cur in seen:
            continue
        seen.add(cur)
        for nxt in graph.get(cur, ()):
            if nxt not in seen:
                stack.append(nxt)
    return seen


def union_transition_deps(mod, folder=None):
    """Auto-union SHOTS art dependencies and CAMERAS function lists across transition boundaries.

    Only unions plates already declared on reachable target shots so genuinely undeclared
    plates still raise the v4 missing-dependency error during rendering.
    """
    src_path = Path(folder) / 'film.py' if folder else Path(inspect.getsourcefile(mod))
    source = src_path.read_text(encoding='utf-8')
    funcs, calls, trans_calls, static_plates = _parse_film_graph(source)

    # Combine direct calls and transition callback references into one reachability graph.
    graph = {fn: calls[fn] | trans_calls[fn] for fn in funcs}

    shots = []
    last = 0
    for kind, a, b, assets in mod.SHOTS:
        if a != last or b <= a or not isinstance(b, int):
            raise ValueError(f'Check edit at frame {a}')
        shots.append({'kind': kind, 'start': a, 'frames': b - a, 'art': list(assets)})
        last = b
    if not shots:
        raise ValueError('No shots')

    raw_cameras = getattr(mod, 'CAMERAS', None)
    effective_cameras = {k: list(v) for k, v in raw_cameras.items()} if raw_cameras else None

    # Map each shot -> its full reachable function set, and collect all plates declared anywhere in SHOTS.
    shot_roots = {}
    shot_reach = {}
    all_declared_plates = set()
    for s in shots:
        kind = s['kind']
        all_declared_plates.update(s['art'])
        if raw_cameras and kind in raw_cameras:
            roots = [fn.__name__ for fn in raw_cameras[kind] if fn.__name__ in funcs]
        elif kind in funcs:
            roots = [kind]
        else:
            roots = []
        shot_roots[kind] = roots
        shot_reach[kind] = _reachable(roots, graph)

    # Map each module function name -> shot kinds that own it as primary camera.
    fn_to_kinds = {}
    if raw_cameras:
        for kind, fn_list in raw_cameras.items():
            if fn_list:
                fn_to_kinds.setdefault(fn_list[0].__name__, []).append(kind)
    else:
        for s in shots:
            if s['kind'] in funcs:
                fn_to_kinds.setdefault(s['kind'], []).append(s['kind'])

    declared_by_kind = {s['kind']: list(s['art']) for s in shots}
    auto_unioned = {}
    static_refs_by_kind = {}

    for s in shots:
        kind = s['kind']
        reach = shot_reach[kind]
        trans_targets = set()
        for fn_name in reach:
            trans_targets |= trans_calls.get(fn_name, set())
        trans_reach = _reachable(trans_targets, graph)

        added_plates = []
        added_cams = []

        # 1. Union plates declared on any reachable shot camera.
        for fn_name in sorted(reach):
            for target_kind in fn_to_kinds.get(fn_name, ()):
                if target_kind == kind:
                    continue
                for plate_name in declared_by_kind.get(target_kind, ()):
                    if plate_name not in s['art']:
                        s['art'].append(plate_name)
                        added_plates.append(plate_name)
            if effective_cameras is not None and kind in effective_cameras:
                fn_obj = getattr(mod, fn_name, None)
                if callable(fn_obj) and fn_obj not in effective_cameras[kind]:
                    if fn_name in fn_to_kinds or fn_name in trans_reach:
                        effective_cameras[kind].append(fn_obj)
                        added_cams.append(fn_name)

        # 2. For functions reached across transition callbacks (e.g. fx.transition(..., lambda: helper())),
        #    also union any statically referenced plates that are declared on another shot in SHOTS.
        for fn_name in sorted(trans_reach):
            for plate_name in sorted(static_plates.get(fn_name, ())):
                if plate_name in all_declared_plates and plate_name not in s['art']:
                    s['art'].append(plate_name)
                    added_plates.append(plate_name)

        # Track static plate literals used across reachable functions for pre-flight diagnostics.
        refs = set()
        for fn_name in reach:
            refs |= static_plates.get(fn_name, set())
        static_refs_by_kind[kind] = sorted(refs)

        if added_plates or added_cams:
            auto_unioned[kind] = {'plates': added_plates, 'cameras': added_cams}

    return shots, effective_cameras, {
        'auto_unioned': auto_unioned,
        'static_plate_refs': static_refs_by_kind,
    }


def voice_issue(folder, mod, *, allow_no_voice=False):
    """Catch an unvoiced project or stale picture timing before rendering frames."""
    if not (folder / 'mix.json').is_file():
        return 'Missing mix.json. Prepare the soundtrack before rendering.'
    mix = load(folder / 'mix.json')
    cues = mix.get('narration')
    if not cues:
        if allow_no_voice:
            return None
        return ('Missing voiceover. Run narrate or align --update-mix, then compose for story.json projects. '
                'Use --allow-no-voice only for an intentionally unvoiced film.')
    if not (folder / 'voice/voice.wav').is_file():
        return 'Missing voice/voice.wav. Record or generate the narration first.'
    if (folder / 'story.json').is_file() and ('voice_target' in mix or hasattr(mod, 'VOICE_TIMING')):
        if digest([mix.get('voice_target'), cues]) != getattr(mod, 'VOICE_TIMING', None):
            return 'Narration timing changed. Run compose again to synchronize the animation.'
    return None


def validate_audio(folder, seconds=None):
    """Verify every mix.json audio clip exists, is 48 kHz mono/stereo, and has strictly valid trim/sync bounds."""
    folder = Path(folder)
    errors = []
    warnings = []
    events_checked = 0
    mix_path = folder / 'mix.json'
    if not mix_path.is_file():
        return {'ok': False, 'errors': [f'Missing {mix_path}'], 'warnings': [], 'events_checked': 0}

    cfg = load(mix_path)
    narration = cfg.get('narration') or []
    if narration:
        voice_path = folder / 'voice' / 'voice.wav'
        if not voice_path.is_file():
            errors.append(f'Missing narration WAV: {voice_path}')
        else:
            info = sf.info(voice_path)
            if info.samplerate != RATE or info.channels not in (1, 2):
                errors.append(f'voice/voice.wav must be 48 kHz mono or stereo (got {info.samplerate} Hz, {info.channels} ch)')
            for idx, seg in enumerate(narration):
                if not isinstance(seg, (list, tuple)) or len(seg) != 3:
                    errors.append(f'narration[{idx}] must be [src_start, src_end, timeline_at]')
                    continue
                lo, hi, at = map(float, seg)
                if not (0.0 <= lo < hi <= info.duration + 0.0001):
                    errors.append(
                        f'narration[{idx}] trim [{lo}, {hi}] out of bounds for voice.wav ({info.duration:.3f}s)'
                    )
                if at < 0.0 or (seconds is not None and at + (hi - lo) > seconds + 0.001):
                    errors.append(
                        f'narration[{idx}] placement at={at:.3f}s (end {at + hi - lo:.3f}s) exceeds timeline ({seconds}s)'
                    )

    srt_path = folder / 'voice' / 'captions.srt'
    if srt_path.is_file():
        try:
            rows = list(cues(srt_path))
            if seconds is not None and rows and rows[-1][1] > round(seconds * 1000) + 20:
                errors.append(
                    f'captions.srt ends at {rows[-1][1] / 1000:.3f}s, exceeding timeline ({seconds:.3f}s)'
                )
        except Exception as exc:
            errors.append(f'Invalid captions.srt: {exc}')

    for idx, ev in enumerate(cfg.get('events', [])):
        events_checked += 1
        fname = ev.get('file')
        if not fname:
            errors.append(f'events[{idx}] missing "file" key')
            continue
        wav = folder / 'foley' / f'{fname}.wav'
        if not wav.is_file():
            wav = ASSETS / 'foley' / f'{fname}.wav'
        if not wav.is_file():
            errors.append(f'events[{idx}] audio clip not found: {fname}.wav (checked project foley/ and bank)')
            continue
        try:
            info = sf.info(wav)
        except Exception as exc:
            errors.append(f'events[{idx}] unreadable WAV {wav.name}: {exc}')
            continue
        if info.samplerate != RATE or info.channels not in (1, 2):
            errors.append(f'events[{idx}] {fname}.wav must be 48 kHz mono/stereo (got {info.samplerate} Hz, {info.channels} ch)')
        trim = ev.get('trim')
        if trim is not None:
            if not isinstance(trim, (list, tuple)) or len(trim) != 2:
                errors.append(f'events[{idx}] {fname}: trim must be [start, end]')
                continue
            start, end = float(trim[0]), float(trim[1])
            if not (0.0 <= start < end <= info.duration + 0.0001):
                errors.append(
                    f'events[{idx}] {fname}: trim [{start}, {end}] exceeds actual WAV duration ({info.duration:.3f}s)'
                )
        else:
            start, end = 0.0, info.duration
        sync = ev.get('sync')
        if sync is not None:
            sync = float(sync)
            if not (start <= sync < end):
                errors.append(f'events[{idx}] {fname}: sync {sync} outside trim [{start}, {end})')
        rate = float(ev.get('rate', 1.0))
        pan = float(ev.get('pan', 0.0))
        pan_to = ev.get('pan_to')
        bus = ev.get('bus', 'fx')
        if rate <= 0:
            errors.append(f'events[{idx}] {fname}: rate must be > 0')
        if abs(pan) > 1.0:
            errors.append(f'events[{idx}] {fname}: pan {pan} must be in [-1, 1]')
        if pan_to is not None:
            try:
                if abs(float(pan_to)) > 1.0:
                    errors.append(f'events[{idx}] {fname}: pan_to {pan_to} must be in [-1, 1]')
            except (TypeError, ValueError):
                errors.append(f'events[{idx}] {fname}: invalid pan_to {pan_to!r}')
        ev_fx = ev.get('fx')
        if ev_fx is not None:
            from .edit import AUDIO_FX_PRESETS
            fx_items = ev_fx if isinstance(ev_fx, (list, tuple)) else [ev_fx]
            valid_types = set(AUDIO_FX_PRESETS) | {'memory', 'radio', 'highpass', 'tilt'}
            for item in fx_items:
                if isinstance(item, str):
                    if item.strip().lower() not in AUDIO_FX_PRESETS:
                        errors.append(f'events[{idx}] {fname}: unknown fx preset {item!r}')
                elif isinstance(item, dict):
                    ft = str(item.get('type', item.get('preset', ''))).strip().lower()
                    if ft not in valid_types:
                        errors.append(f'events[{idx}] {fname}: unknown fx type {ft!r}')
                else:
                    errors.append(f'events[{idx}] {fname}: invalid fx spec {item!r}')
        if bus not in ('voice', 'air', 'fx', 'score'):
            errors.append(f'events[{idx}] {fname}: unknown bus {bus!r}')

    for idx, win in enumerate(cfg.get('swells') or []):
        try:
            s0 = float(win['start']) if isinstance(win, dict) else float(win[0])
            s1 = float(win['end']) if isinstance(win, dict) else float(win[1])
            if s0 < 0 or s1 <= s0:
                errors.append(f'swells[{idx}] must satisfy 0 <= start < end (got [{s0}, {s1}])')
        except (TypeError, ValueError, KeyError, IndexError):
            errors.append(f'swells[{idx}] malformed: {win!r}')

    return {
        'ok': not errors,
        'errors': errors,
        'warnings': warnings,
        'events_checked': events_checked,
    }


def validate_project(folder):
    """Run full pre-flight validation on film.py, SHOTS/CAMERAS transitions, plates, MOMENTS, and mix.json."""
    from .picture import episode
    folder = Path(folder).resolve()
    errors = []
    warnings = []
    auto_unioned = {}
    plates_checked = 0
    total_frames = 0
    seconds = None
    shot_count = 0

    film_path = folder / 'film.py'
    if not film_path.is_file():
        errors.append(f'Missing {film_path}')
    else:
        try:
            mod = episode(folder)
            if (folder / 'mix.json').is_file():
                issue = voice_issue(folder, mod)
                if issue:
                    warnings.append(issue)
            shots, _, dep_info = union_transition_deps(mod, folder)
            auto_unioned = dep_info['auto_unioned']
            shot_count = len(shots)
            total_frames = sum(s['frames'] for s in shots)
            seconds = round(total_frames / FPS, 4)

            seen_plates = set()
            for s in shots:
                for name in s['art']:
                    seen_plates.add(name)
                    p = folder / 'plates' / f'{name}.png'
                    if not p.is_file():
                        errors.append(f'Shot {s["kind"]!r}: missing plate PNG {p}')
                # Check static cut/p_cut/memory_echo references against effective (unioned) shot art.
                for ref in dep_info['static_plate_refs'].get(s['kind'], ()):
                    if ref not in s['art']:
                        errors.append(
                            f'Shot {s["kind"]!r} references plate {ref!r} not listed in SHOTS (or its transition targets)'
                        )
            plates_checked = len(seen_plates)

            moments = getattr(mod, 'MOMENTS', [])
            if not moments:
                warnings.append('MOMENTS is empty; storyboard QA board will have no panels')
            for idx, mt in enumerate(moments):
                f_idx = round(float(mt) * FPS)
                if not (0 <= f_idx < total_frames):
                    errors.append(
                        f'MOMENTS[{idx}]={mt}s (frame {f_idx}) outside edit duration 0..{total_frames - 1} ({seconds:.3f}s)'
                    )
        except Exception as exc:
            errors.append(f'film.py check failed: {exc}')

    audio_report = validate_audio(folder, seconds=seconds)
    errors.extend(audio_report['errors'])
    warnings.extend(audio_report['warnings'])

    return {
        'ok': not errors,
        'project': str(folder),
        'shots': shot_count,
        'frames': total_frames,
        'seconds': seconds,
        'plates_checked': plates_checked,
        'events_checked': audio_report['events_checked'],
        'auto_unioned': auto_unioned,
        'warnings': warnings,
        'errors': errors,
    }


# ---------------------------------------------------------------------------
# 4. Dual Delivery Export (Drive-Ready 720p < 8 MB + Matching Poster Thumbnail)
# ---------------------------------------------------------------------------

def export_compact(master_mp4, dest=None, *, max_mb=8.0, width=None, height=None):
    """Export a crisp 720p H.264 MP4 strictly under max_mb (default 8 MB) with +faststart."""
    src = Path(master_mp4).resolve()
    out = Path(dest).resolve() if dest else src.with_name('compact.mp4')
    if src == out:
        raise ValueError('Compact export path must differ from master MP4')
    out.parent.mkdir(parents=True, exist_ok=True)

    with av.open(str(src)) as f:
        v = f.streams.video[0]
        frames = v.frames
        if not frames:
            raise ValueError('Master video has zero frames')
        duration = frames / FPS
        has_subs = bool(f.streams.subtitles)
        if width is None and height is None:
            width, height = (720, 1280) if v.height > v.width else (1280, 720)
        else:
            width = 1280 if width is None else width
            height = 720 if height is None else height

    limit_bytes = int(float(max_mb) * 1024 * 1024)
    target_bytes = int(limit_bytes * 0.94)
    audio_kbps = 96 if duration >= 140.0 else 128
    raw_v_kbps = int((target_bytes * 8.0) / (duration * 1000.0) - audio_kbps - 18)
    video_kbps = max(140, min(2800, raw_v_kbps))

    sub_map = ['-map', '0:s:0', '-c:s', 'copy'] if has_subs else []

    with TemporaryDirectory(dir=out.parent) as td:
        tmp = Path(td) / 'compact.mp4'
        for attempt in range(3):
            maxrate = max(160, int(video_kbps * 1.15))
            bufsize = max(320, video_kbps * 2)
            # Short films use crisp CRF capped by maxrate; longer films use tight VBV-constrained ABR.
            if attempt == 0 and video_kbps >= 1500:
                rate_args = ['-crf', '23', '-maxrate', f'{video_kbps}k', '-bufsize', f'{bufsize}k']
            else:
                rate_args = ['-b:v', f'{video_kbps}k', '-maxrate', f'{maxrate}k', '-bufsize', f'{bufsize}k']
            ff(
                '-i', src,
                '-map', '0:v:0', '-map', '0:a:0', *sub_map,
                '-vf', f'scale={width}:{height}:flags=lanczos',
                '-c:v', 'libx264', '-preset', 'medium', '-pix_fmt', 'yuv420p',
                *rate_args,
                '-c:a', 'aac', '-b:a', f'{audio_kbps}k', '-ac', '2', '-ar', str(RATE),
                '-movflags', '+faststart',
                tmp,
            )
            size = tmp.stat().st_size
            if size < limit_bytes:
                break
            ratio = (limit_bytes * 0.88) / max(1, size)
            video_kbps = max(120, int(video_kbps * ratio))
            if attempt == 1 and audio_kbps > 64:
                audio_kbps = 64

        size = tmp.stat().st_size
        if size >= limit_bytes:
            raise ValueError(f'Compact export ({size / 1048576:.2f} MB) exceeded {max_mb:.2f} MB ceiling')

        with av.open(str(tmp)) as vf:
            vs = vf.streams.video[0]
            if (vs.width, vs.height, vs.frames) != (width, height, frames):
                raise ValueError('Compact export failed dimension/frame checks')

        tmp.replace(out)

    return {
        'file': out.name,
        'path': str(out),
        'width': width,
        'height': height,
        'frames': frames,
        'size_bytes': out.stat().st_size,
        'size_mb': round(out.stat().st_size / (1024 * 1024), 3),
        'max_mb': float(max_mb),
        'faststart': True,
        'sha256': checksum(out),
    }


def export_poster(m, dest, *, time_s=None, title=None, subtitle=None,
                  accent='ED3222', ink='F5F1E9', width=None):
    """Render a poster in the film's aspect ratio from a hero moment with optional Swiss title badge."""
    from .picture import timeline, frame_height, portrait
    if width is None:
        width = 1080 if portrait(m) else 1920
    dest = Path(dest).resolve()
    dest.parent.mkdir(parents=True, exist_ok=True)
    shots = timeline(m)
    total_frames = sum(s['frames'] for s in shots)
    d = Stage(width, frame_height(m, width))

    if time_s is not None:
        pick_t = float(time_s)
    elif hasattr(m, 'POSTER_TIME'):
        pick_t = float(m.POSTER_TIME)
    else:
        # Auto-pick the highest visual contrast interior hero moment from MOMENTS.
        candidates = list(getattr(m, 'MOMENTS', [])) or [round((total_frames * 0.35) / FPS, 3)]
        inner = candidates[1:-1] if len(candidates) >= 4 else candidates
        probe = Stage(180, 320) if portrait(m) else Stage(320, 180)
        best_score = -1.0
        pick_t = inner[0]
        for mt in inner:
            f_idx = max(0, min(total_frames - 1, round(float(mt) * FPS)))
            s = next(s for s in shots if s['start'] <= f_idx < s['start'] + s['frames'])
            m.draw(probe, None, s, f_idx - s['start'])
            score = float(probe.pix[:, :, :3].std())
            if score > best_score:
                best_score = score
                pick_t = float(mt)

    f_idx = max(0, min(total_frames - 1, round(pick_t * FPS)))
    shot = next(s for s in shots if s['start'] <= f_idx < s['start'] + s['frames'])
    m.draw(d, None, shot, f_idx - shot['start'])

    if title:
        # Subtle lower-third dark printshop gradient band for poster title legibility.
        from .draw import color
        band = sk.GradientShader.MakeLinear(
            [(0, 620), (0, 900)],
            [color('0B0B0F', 0.0), color('0B0B0F', 0.78)],
            [0.0, 1.0],
        )
        d.rect(0, 620, 1600, 280, band)
        tracked_text(d, str(title).upper(), 800, 774, 72, ink, weight=800,
                     tracking=0.08, align='center', limit=1340, alpha=0.96)
        d.line(720, 822, 880, 822, accent, 3.5, 0.92)
        if subtitle:
            tracked_text(d, str(subtitle).upper(), 800, 852, 24, accent, weight=700,
                         tracking=0.16, align='center', limit=1120, alpha=0.92)

    d.surface.makeImageSnapshot().save(str(dest), sk.kJPEG, 94)
    return {
        'file': dest.name,
        'path': str(dest),
        'width': d.w,
        'height': d.h,
        'time_s': round(f_idx / FPS, 3),
        'shot': shot['kind'],
        'size_bytes': dest.stat().st_size,
    }
