"""Ultra-compact declarative cinema spec (story.json) -> clean, editable film.py + mix.json compiler.

Also provides surgical shot-level declarative patching (`patch_spec`, `direct.py patch`) that
invalidates only the edited shot in `reel.py`'s incremental cache, plus direct `mix.json` patching
for imperative v4/v5 projects without a `story.json`.
"""
from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import soundfile as sf

from .core import ASSETS, FPS, digest, load
from .diorama import Z_BACK, Z_FORE, Z_HERO, Z_MID, Z_NEAR, Z_SKY
from .edit import AUDIO_FX_PRESETS, CURVES, j_cut, l_cut, montage_cuts, room_tone_bed
from .pipeline import split_score_events, validate_audio
from .printshop import EFFECTS, PALETTES, TRANSITIONS


SCHEMA_VERSION = 'red-thread/6'

DEPTH_ALIASES: dict[str, float] = {
    'sky': Z_SKY,
    'back': Z_BACK,
    'mid': Z_MID,
    'hero': Z_HERO,
    'near': Z_NEAR,
    'fore': Z_FORE,
    'fg': Z_FORE,
}

PALETTE_SLOTS = ('ink', 'paper', 'signal', 'second', 'highlight', 'shadow')

VFX_TRANSITION_NAMES = ('ink_bleed', 'watercolor_wash', 'origami_fold', 'burn_through', 'whip_pan')
ALL_TRANSITION_NAMES = set(TRANSITIONS) | set(VFX_TRANSITION_NAMES) | {'dive', 'wipe', 'match', 'door_part', 'cut'}
ALL_CURVE_NAMES = set(CURVES) | {'smoothstep', 'spring', 'overshoot', 'anticipation', 'bounce', 'stepped', 'hold_beat'}

_IDENT_RE = re.compile(r'[^a-zA-Z0-9_]+')


# ---------------------------------------------------------------------------
# 1. Helpers: Atomic I/O, Normalization, Value / Color / Depth Resolution
# ---------------------------------------------------------------------------

def _atomic_write(path: Path, text: str) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as td:
        tmp = Path(td) / path.name
        tmp.write_text(text, encoding='utf-8')
        tmp.replace(path)


def _safe_fn_name(shot_id: str) -> str:
    slug = _IDENT_RE.sub('_', str(shot_id).strip()).strip('_').lower()
    if not slug or slug[0].isdigit():
        slug = 's_' + slug
    return f'shot_{slug}'


def _depth_val(z, default: float = 1.0) -> float:
    if z is None:
        return float(default)
    if isinstance(z, (int, float)):
        return float(z)
    key = str(z).strip().lower()
    if key in DEPTH_ALIASES:
        return DEPTH_ALIASES[key]
    raise ValueError(f'Unknown depth plane {z!r}; use a float or one of {sorted(DEPTH_ALIASES)}')


def _color_expr(val, default: str = 'paper') -> str:
    """Resolve a semantic palette slot ('ink', 'paper', 'signal', ...) or hex string into a Python expr."""
    if val is None:
        return default if default in PALETTE_SLOTS else repr(default)
    s = str(val).strip()
    low = s.lower()
    if low in PALETTE_SLOTS:
        return low
    if s.startswith('#'):
        s = s[1:]
    return repr(s)


def _audio_duration(file_stem: str, project_dir: Path | None) -> float | None:
    if not file_stem:
        return None
    candidates = []
    if project_dir is not None:
        candidates.append(Path(project_dir) / 'foley' / f'{file_stem}.wav')
    candidates.append(ASSETS / 'foley' / f'{file_stem}.wav')
    for p in candidates:
        if p.is_file():
            try:
                return float(sf.info(p).duration)
            except Exception:
                return None
    return None


def _scalar_expr(val, *, q_var: str = 'q', curve_name: str = 'ease',
                 span: list[float] | tuple[float, float] | None = None) -> str:
    """Emit Python expression for constant, [start, end] pair, or [[q, v], ...] keyframes."""
    if isinstance(val, (int, float)):
        return repr(round(float(val), 4) if isinstance(val, float) else val)
    if isinstance(val, (list, tuple)):
        if len(val) == 2 and all(isinstance(v, (int, float)) for v in val):
            a, b = val[0], val[1]
            if a == b:
                return repr(a)
            if span and len(span) == 2:
                u_expr = f'ed.ramp_curve({q_var}, {span[0]!r}, {span[1]!r}, {curve_name!r})'
            elif curve_name == 'linear':
                u_expr = q_var
            elif curve_name in ('ease', 'smoothstep'):
                u_expr = f'ease({q_var})'
            else:
                u_expr = f'ed.curve({q_var}, {curve_name!r})'
            return f'lerp({a!r}, {b!r}, {u_expr})'
        if val and all(isinstance(p, (list, tuple)) and len(p) == 2 for p in val):
            pts = sorted((float(p[0]), float(p[1])) for p in val)
            return f'_kf({q_var}, {pts!r}, {curve_name!r})'
    return repr(val)


CAM_PRESETS: dict[str, dict] = {
    'static': {},
    'dolly_in': {'push': [0.0, 0.24], 'pan_x': [-24, 24], 'dof': 0.65},
    'dolly_out': {'push': [0.26, 0.0], 'pan_x': [24, -24], 'dof': 0.65},
    'dolly_breath': {
        'keys': [
            {'q': 0.0, 'x': -30, 'push': 0.0, 'focus_z': 1.4, 'dof': 0.7},
            {'q': 0.5, 'x': 0, 'push': 0.14, 'focus_z': 1.0, 'dof': 0.7},
            {'q': 1.0, 'x': 30, 'push': 0.24, 'focus_z': 1.0, 'dof': 0.6},
        ],
        'breath': True,
    },
    'rack_fg_hero': {'push': [0.0, 0.18], 'pan_x': [-16, 16], 'rack_focus': [1.45, 1.0, 0.15, 0.65, 0.85], 'breath': True},
    'rack_hero_back': {'push': [0.16, 0.0], 'pan_x': [14, -14], 'rack_focus': [1.0, 0.42, 0.2, 0.75, 0.85], 'breath': True},
    'drift_right': {'push': [0.06, 0.12], 'pan_x': [-55, 55], 'dof': 0.55, 'breath': True},
    'drift_left': {'push': [0.06, 0.12], 'pan_x': [55, -55], 'dof': 0.55, 'breath': True},
    'whip_right': {'whip': 'right', 'distance': 960.0, 'q_start': 0.72},
    'whip_left': {'whip': 'left', 'distance': 960.0, 'q_start': 0.72},
}


def _normalize_bg(bg):
    if isinstance(bg, str) and '->' in bg:
        d_spec = 'v'
        body = bg
        if ':' in bg and bg.split(':', 1)[0].strip().lower() in ('v', 'h', 'diag'):
            d_spec, body = bg.split(':', 1)
            d_spec = d_spec.strip().lower()
        cols = [c.strip() for c in body.split('->') if c.strip()]
        if len(cols) >= 2:
            return {'grad': cols, 'dir': d_spec}
    return bg


def _normalize_cam(cam):
    if cam is None:
        return None
    if isinstance(cam, str):
        key = cam.strip().lower()
        if key in CAM_PRESETS:
            return copy.deepcopy(CAM_PRESETS[key])
        raise ValueError(f'Unknown camera preset {cam!r}; choose from {sorted(CAM_PRESETS)}')
    if isinstance(cam, dict) and 'preset' in cam:
        key = str(cam['preset']).strip().lower()
        if key not in CAM_PRESETS:
            raise ValueError(f'Unknown camera preset {cam["preset"]!r}; choose from {sorted(CAM_PRESETS)}')
        merged = copy.deepcopy(CAM_PRESETS[key])
        for k, v in cam.items():
            if k != 'preset':
                merged[k] = copy.deepcopy(v)
        return merged
    return cam


def _normalize_transition(tr):
    if tr is None:
        return None
    if isinstance(tr, str):
        parts = [p.strip() for p in tr.split(':') if p.strip()]
        if not parts:
            return None
        kind = parts[0].lower()
        if kind == 'cut':
            return {'kind': 'cut'}
        if kind == 'match':
            out: dict = {'kind': 'match', 'mode': parts[1] if len(parts) > 1 else 'morph'}
            if len(parts) > 2:
                out['dur'] = float(parts[2])
            if len(parts) > 3:
                out['edge'] = parts[3]
            return out
        out = {'kind': kind}
        if len(parts) > 1:
            try:
                out['dur'] = float(parts[1])
            except ValueError:
                out['edge'] = parts[1]
        if len(parts) > 2:
            out['edge'] = parts[2]
        return out
    return tr


def _normalize_layer(item):
    if isinstance(item, dict):
        out = copy.deepcopy(item)
        if out.get('type') == 'pip' and isinstance(out.get('layers'), list):
            out['layers'] = [_normalize_layer(sub) for sub in out['layers']]
        if out.get('type') == 'pip' and 'bg' in out:
            out['bg'] = _normalize_bg(out['bg'])
        return out
    if isinstance(item, str):
        return {'type': 'atmo', 'name': item.strip()}
    if isinstance(item, list) and item:
        tag = str(item[0]).strip().lower()
        extra = copy.deepcopy(item[-1]) if len(item) > 1 and isinstance(item[-1], dict) else {}
        args = item[1:-1] if extra else item[1:]
        if tag in ('cut', 'character'):
            d = {'type': tag, 'plate': args[0]}
            for k, v in zip(('x', 'y', 'w', 'z'), args[1:]):
                d[k] = v
        elif tag == 'frame':
            d = {'type': 'frame', 'plate': args[0]}
            if len(args) > 1:
                d['z'] = args[1]
        elif tag == 'echo':
            d = {'type': 'echo', 'plate': args[0]}
            for k, v in zip(('x', 'y', 'w', 'alpha'), args[1:]):
                d[k] = v
        elif tag == 'hills':
            d = {'type': 'hills'}
            for k, v in zip(('z', 'y', 'amp', 'layers'), args):
                d[k] = v
        elif tag == 'atmo':
            d = {'type': 'atmo', 'name': args[0]}
            if len(args) > 1:
                d['z'] = args[1]
            if len(args) > 2:
                d['alpha'] = args[2]
        elif tag == 'title':
            d = {'type': 'type', 'kind': 'title_whisper', 'text': args[0]}
            if len(args) > 1:
                d['sub'] = args[1]
        elif tag == 'closing':
            d = {'type': 'type', 'kind': 'closing_lockup', 'text': args[0]}
            if len(args) > 1:
                d['sub'] = args[1]
        elif tag == 'counter':
            d = {'type': 'type', 'kind': 'counter'}
            for k, v in zip(('from', 'to', 'corner', 'prefix'), args):
                d[k] = v
        elif tag == 'handwritten':
            d = {'type': 'type', 'kind': 'handwritten', 'lines': args[0]}
        elif tag == 'stamp':
            d = {'type': 'type', 'kind': 'rubber_stamp', 'text': args[0]}
            for k, v in zip(('x', 'y', 'angle'), args[1:]):
                d[k] = v
        elif tag in ('grade', 'vfx', 'prop', 'shape', 'type'):
            d = {'type': tag, 'kind': args[0]}
        elif tag == 'custom':
            d = {'type': 'custom', 'fn': args[0]}
            if len(args) > 1:
                d['z'] = args[1]
        else:
            d = {'type': tag}
        d.update(extra)
        return d
    return item


def _normalize_audio_cue(cue):
    if isinstance(cue, dict):
        c = copy.deepcopy(cue)
        if 'j' in c and 'j_cut' not in c:
            c['j_cut'] = c.pop('j')
        if 'l' in c and 'l_cut' not in c:
            c['l_cut'] = c.pop('l')
        return c
    if isinstance(cue, list) and cue:
        extra = copy.deepcopy(cue[-1]) if len(cue) > 1 and isinstance(cue[-1], dict) else {}
        args = cue[1:-1] if extra else cue[1:]
        c = {'file': cue[0]}
        for k, v in zip(('at', 'db', 'pan', 'bus'), args):
            c[k] = v
        c.update(extra)
        return c
    return cue


def _normalize_shot(sh: dict, defaults: dict, templates: dict, *, is_last: bool) -> dict:
    base: dict = {}
    # Apply film-level defaults (except default transition on the final shot).
    for k, v in defaults.items():
        if k in ('layers_pre', 'layers_post'):
            continue
        if k in ('tr', 'transition') and is_last:
            continue
        base[k] = copy.deepcopy(v)

    use_name = sh.get('use')
    if use_name:
        if use_name not in templates:
            raise KeyError(f'Unknown shot template {use_name!r}; available: {sorted(templates)}')
        tpl = copy.deepcopy(templates[use_name])
        for k, v in tpl.items():
            if k in ('tr', 'transition') and is_last:
                continue
            base[k] = v

    tpl_layers = list(base.pop('layers', []) or [])
    sh_copy = copy.deepcopy(sh)
    sh_copy.pop('use', None)
    replace_layers = bool(sh_copy.pop('replace_layers', False))
    own_layers = list(sh_copy.pop('layers', []) or [])

    if 'tr' in sh_copy and 'transition' not in sh_copy:
        sh_copy['transition'] = sh_copy.pop('tr')
    if 'tr' in base and 'transition' not in base:
        base['transition'] = base.pop('tr')

    merged = {**base, **sh_copy}
    if not merged.get('custom') and not merged.get('split'):
        pre = list(defaults.get('layers_pre') or []) if not replace_layers else []
        post = list(defaults.get('layers_post') or []) if not replace_layers else []
        combined = own_layers if replace_layers else (pre + tpl_layers + own_layers + post)
        merged['layers'] = [_normalize_layer(l) for l in combined]
    elif own_layers:
        merged['layers'] = [_normalize_layer(l) for l in own_layers]

    if 'bg' in merged:
        merged['bg'] = _normalize_bg(merged['bg'])
    if 'cam' in merged:
        merged['cam'] = _normalize_cam(merged['cam'])
    if 'transition' in merged:
        merged['transition'] = _normalize_transition(merged['transition'])
    if 'audio' in merged and isinstance(merged['audio'], list):
        merged['audio'] = [_normalize_audio_cue(c) for c in merged['audio']]
    if isinstance(merged.get('split'), dict):
        for panel in merged['split'].get('panels') or []:
            if isinstance(panel, dict):
                if 'bg' in panel:
                    panel['bg'] = _normalize_bg(panel['bg'])
                if 'cam' in panel:
                    panel['cam'] = _normalize_cam(panel['cam'])
                if isinstance(panel.get('layers'), list):
                    panel['layers'] = [_normalize_layer(l) for l in panel['layers']]
    return merged


def _voice_spec(spec, project_dir):
    """Read an aligned take before expanding shots. Older mixes retain authored timing."""
    audio = spec.get('audio') or {}
    voice = audio.get('voice') or {}
    if not project_dir or voice.get('narration'):
        return spec
    path = Path(project_dir) / 'mix.json'
    if not path.is_file():
        return spec
    mix = load(path)
    if 'voice_target' not in mix:
        return spec
    voice = dict(voice, narration=mix['narration'], target=mix['voice_target'])
    return dict(spec, audio=dict(audio, voice=voice))


def _voice_frames(shots, voice, fps):
    """Place cuts at absolute phrase boundaries, rounding each boundary only once."""
    cues = voice.get('narration') or []
    target = voice.get('target')
    if voice.get('timing', 'auto') not in ('auto', 'manual'):
        raise ValueError('audio.voice.timing must be auto or manual')
    if target is None or voice.get('timing') == 'manual':
        if any('cue' in shot or 'cue_offset' in shot for shot in shots):
            raise ValueError('Shot cues need narrate or align --update-mix before compose')
        return
    if not cues or fps != FPS:
        raise ValueError('Voice timing needs aligned narration and 30 fps')
    end = round(float(target) * fps)
    times = []
    for lo, hi, at in cues:
        if not (0 <= lo < hi and 0 <= at and at + hi - lo <= end / fps + .001):
            raise ValueError('Narration exceeds the edit. Check the target and speech duration')
        if times and at <= times[-1]:
            raise ValueError('Narration cues must be in playback order')
        times.append(at)
    times.append(end / fps)

    # When a line has two shots, subdivide its own time, including its reaction pause.
    # With fewer shots than lines, group whole phrases under the same camera.
    count = len(shots)
    if count <= len(cues):
        starts = [times[i * len(cues) // count] for i in range(count)]
    else:
        starts = []
        for i, (a, b) in enumerate(zip(times, times[1:])):
            # Keep every phrase entrance, even when the shot count is not a multiple.
            n = round((i+1)*count/len(cues)) - round(i*count/len(cues))
            starts.extend(a + (b-a)*j/n for j in range(n))
    cuts = [0]
    for i, shot in enumerate(shots):
        cue = shot.get('cue')
        offset = shot.get('cue_offset', 0)
        if type(offset) not in (float, int) or not math.isfinite(offset):
            raise ValueError('cue_offset must be a finite number of seconds')
        if 'cue' in shot:
            if type(cue) is not int or not 1 <= cue <= len(cues):
                raise ValueError(f"Shot {shot.get('id')}: cue must be 1..{len(cues)}")
            at = times[cue-1]
        else:
            at = starts[i]
        if i == 0:
            if cue not in (None, 1) or offset:
                raise ValueError('The opening shot starts at frame zero and includes the lead-in')
            continue
        cuts.append(round((at + float(offset)) * fps))
    cuts.append(end)
    for shot, a, b in zip(shots, cuts, cuts[1:]):
        if b <= a:
            raise ValueError(f"Check cue order and offsets near {shot.get('id')!r}")
        shot['frames'] = b - a


def _expand_shots(spec: dict) -> list[dict]:
    """Expand beat_montage macros, film defaults/templates, and terse shorthands into normalized shots."""
    fps = int(spec.get('fps', FPS))
    defaults = spec.get('defaults') or {}
    templates = spec.get('templates') or {}
    raw_shots = spec.get('shots') or []
    flat: list[dict] = []
    for idx, entry in enumerate(raw_shots):
        if isinstance(entry, dict) and entry.get('montage'):
            items = entry.get('items') or []
            if not items:
                continue
            base_id = str(entry.get('id', f'montage_{idx + 1}'))
            bpm = entry.get('bpm', 120.0)
            pattern = entry.get('pattern', [2.0, 2.0, 1.0, 1.0, 0.5, 0.5])
            durations = entry.get('durations')
            cuts = montage_cuts(0.0, len(items), bpm=bpm, pattern=pattern, durations=durations, fps=fps)
            shared_pal = entry.get('palette')
            shared_bg = entry.get('bg')
            for j, (item, (fa, fb)) in enumerate(zip(items, cuts)):
                sh = copy.deepcopy(item)
                sh.setdefault('id', f'{base_id}_{j + 1}')
                sh['frames'] = max(1, fb - fa)
                if shared_pal and 'palette' not in sh:
                    sh['palette'] = shared_pal
                if shared_bg and 'bg' not in sh:
                    sh['bg'] = shared_bg
                flat.append(sh)
        else:
            flat.append(copy.deepcopy(entry))

    shots = [
        _normalize_shot(sh, defaults, templates, is_last=(i == len(flat) - 1)) if isinstance(sh, dict) else sh
        for i, sh in enumerate(flat)
    ]

    if shots and all(isinstance(sh, dict) for sh in shots):
        _voice_frames(shots, (spec.get('audio') or {}).get('voice') or {}, fps)
    for i, shot in enumerate(shots):
        if not isinstance(shot, dict):
            continue
        if 'accents' in spec:
            shot.setdefault('accents', spec['accents'])
        if 'accents' in shot:
            inks = shot['accents']
            if (not isinstance(inks, list) or len(inks) not in (1, 2)
                    or not all(isinstance(c, str) and re.fullmatch('[0-9a-fA-F]{6}', c) for c in inks)):
                raise ValueError('accents must contain one or two six-digit RGB hex strings')
        if 'hero' in shot:
            from .storyboard import direct
            direct(shot, i, len(shots))
            shot.setdefault('palette', spec.get('palette', 'fern'))
    return shots


def _collect_plates_from_layers(layers: list[dict] | None) -> list[str]:
    plates: list[str] = []
    for layer in layers or []:
        if not isinstance(layer, dict):
            continue
        p = layer.get('plate') or layer.get('file')
        if p and isinstance(p, str) and p not in plates:
            plates.append(p)
        if layer.get('type') == 'pip':
            for sub_p in _collect_plates_from_layers(layer.get('layers')):
                if sub_p not in plates:
                    plates.append(sub_p)
        for side in ('front', 'back'):
            sub = layer.get(side)
            if isinstance(sub, dict):
                sp = sub.get('plate')
                if sp and isinstance(sp, str) and sp not in plates:
                    plates.append(sp)
                for nested in _collect_plates_from_layers(sub.get('layers')):
                    if nested not in plates:
                        plates.append(nested)
    return plates


def _collect_shot_plates(shot: dict) -> list[str]:
    plates: list[str] = []
    if 'hero' in shot:
        for key in ('hero', 'target', 'place'):
            if key in shot and shot[key] not in plates:
                plates.append(shot[key])
    for p in shot.get('plates') or []:
        if p not in plates:
            plates.append(str(p))
    for p in _collect_plates_from_layers(shot.get('layers')):
        if p not in plates:
            plates.append(p)
    split = shot.get('split')
    if isinstance(split, dict):
        for panel in split.get('panels') or []:
            if isinstance(panel, dict):
                for p in _collect_plates_from_layers(panel.get('layers')):
                    if p not in plates:
                        plates.append(p)
    return plates


def _uses_modules(spec: dict, shots: list[dict]) -> dict[str, bool]:
    """Detect optional modules used by this spec so generated film.py imports stay minimal & clean."""
    look = spec.get('look') or {}
    uses_grade = bool(
        look.get('preset') or look.get('stock') or look.get('misreg')
        or look.get('halation') or look.get('halftone') or look.get('gate_weave')
        or look.get('act_presets') or look.get('boil_fps')
    )
    uses_vfx = False
    uses_cinema = False
    uses_type = False
    uses_motion = False
    uses_kf = False

    def scan_layers(layers):
        nonlocal uses_grade, uses_vfx, uses_cinema, uses_type, uses_motion, uses_kf
        for layer in layers or []:
            if not isinstance(layer, dict):
                continue
            lt = str(layer.get('type', '')).lower()
            for k in ('x', 'y', 'w', 'width', 'angle', 'alpha', 'a', 'radius'):
                v = layer.get(k)
                if isinstance(v, list) and v and isinstance(v[0], list):
                    uses_kf = True
            if lt in ('hills', 'echo', 'prop'):
                uses_cinema = True
                if lt == 'prop':
                    for side in ('front', 'back'):
                        if isinstance(layer.get(side), dict) and 'handwritten' in layer[side]:
                            uses_type = True
                        if isinstance(layer.get(side), dict) and 'layers' in layer[side]:
                            scan_layers(layer[side]['layers'])
            elif lt == 'atmo':
                name = str(layer.get('name', '')).lower()
                if name in ('p_rain', 'p_steam', 'light_shafts', 'memory_lanterns', 'warm_bloom'):
                    uses_cinema = True
                elif name in ('fog', 'parallax_fog', 'storm', 'weather_storm', 'bokeh', 'bokeh_field', 'lightning', 'lightning_flash'):
                    uses_vfx = True
            elif lt == 'type':
                if str(layer.get('kind', '')).lower() == 'headline':
                    uses_motion = True
                else:
                    uses_type = True
            elif lt == 'grade':
                uses_grade = True
            elif lt == 'vfx':
                uses_vfx = True
            elif lt in ('cut', 'character'):
                if layer.get('blend') or layer.get('rim') or layer.get('boil') or layer.get('misreg'):
                    uses_grade = True
            elif lt == 'pip':
                scan_layers(layer.get('layers'))

    for sh in shots:
        if sh.get('grade'):
            uses_grade = True
        if sh.get('vfx'):
            uses_vfx = True
        scan_layers(sh.get('layers'))
        split = sh.get('split')
        if isinstance(split, dict):
            for panel in split.get('panels') or []:
                if isinstance(panel, dict):
                    scan_layers(panel.get('layers'))
        tr = sh.get('transition')
        if isinstance(tr, dict):
            tk = str(tr.get('kind', '')).lower()
            if tk in VFX_TRANSITION_NAMES:
                uses_vfx = True
            elif tk == 'door_part':
                uses_cinema = True

    return {
        'grade': uses_grade,
        'vfx': uses_vfx,
        'cinema': uses_cinema,
        'type': uses_type,
        'motion': uses_motion,
        'kf': uses_kf,
    }


# ---------------------------------------------------------------------------
# 2. Schema Validation
# ---------------------------------------------------------------------------

def _motion_mode(spec: dict) -> str:
    """Explicit motion wins. Only portrait stories default to continuous movement."""
    default = 'smooth' if spec.get('aspect_ratio') == '9:16' else 'authored'
    return (spec.get('look') or {}).get('motion', default)


def validate_spec(spec: dict, project_dir: Path | None = None) -> dict:
    """Validate a declarative story.json spec before compilation or write."""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(spec, dict):
        return {'ok': False, 'errors': ['Spec must be a JSON object'], 'warnings': [], 'shots': 0, 'frames': 0, 'seconds': 0.0}

    fps = int(spec.get('fps', FPS))
    if fps <= 0:
        errors.append(f'fps must be positive (got {fps})')

    if spec.get('aspect_ratio', '16:9') not in ('16:9', '9:16'):
        errors.append('aspect_ratio must be 16:9 or 9:16')
    if spec.get('look') is not None and not isinstance(spec['look'], dict):
        errors.append('look must be an object')
    elif _motion_mode(spec) not in ('authored', 'smooth'):
        errors.append('look.motion must be authored or smooth')
    default_pal = spec.get('palette', 'mesa')
    if default_pal not in PALETTES:
        errors.append(f'Unknown top-level palette {default_pal!r}; choose from {sorted(PALETTES)}')

    try:
        shots = _expand_shots(spec)
    except (KeyError, ValueError, TypeError) as exc:
        return {'ok': False, 'errors': [str(exc)], 'warnings': warnings, 'shots': 0, 'frames': 0, 'seconds': 0.0}
    if not shots:
        errors.append('shots array must contain at least one shot')

    seen_ids: set[str] = set()
    total_frames = 0
    for idx, sh in enumerate(shots):
        if not isinstance(sh, dict):
            errors.append(f'shots[{idx}] must be an object')
            continue
        sid = sh.get('id')
        if not sid or not isinstance(sid, str):
            errors.append(f'shots[{idx}] missing string "id"')
            sid = f'shot_{idx + 1}'
        elif sid in seen_ids:
            errors.append(f'Duplicate shot id {sid!r}')
        seen_ids.add(sid)

        if 'frames' in sh:
            nf = int(sh['frames'])
        elif 'dur' in sh or 'duration' in sh:
            dur = float(sh.get('dur', sh.get('duration', 0.0)))
            nf = round(dur * fps)
        else:
            errors.append(f'Shot {sid!r} must specify "dur" (seconds) or "frames"')
            nf = 0
        if nf < 1:
            errors.append(f'Shot {sid!r} must have positive duration/frames (got {nf})')
        else:
            total_frames += nf

        pal = sh.get('palette', default_pal)
        if pal not in PALETTES:
            errors.append(f'Shot {sid!r}: unknown palette {pal!r}')

        tr = sh.get('transition')
        if tr is not None:
            if not isinstance(tr, dict):
                errors.append(f'Shot {sid!r}: transition must be an object')
            else:
                tk = str(tr.get('kind', '')).lower()
                if tk == 'dive' and 'hero' not in sh:
                    errors.append(f'Shot {sid!r}: dive requires a hero')
                if tk and tk not in ALL_TRANSITION_NAMES:
                    errors.append(f'Shot {sid!r}: unknown transition kind {tk!r}')
                td = float(tr.get('dur', tr.get('duration', 0.6)))
                if td <= 0:
                    errors.append(f'Shot {sid!r}: transition dur must be > 0')
                if idx == len(shots) - 1 and tk not in ('', 'cut'):
                    warnings.append(f'Last shot {sid!r} declares outgoing transition {tk!r} with no following shot')

        # Validate depth aliases and curves inside layers.
        for li, layer in enumerate(sh.get('layers') or []):
            if not isinstance(layer, dict):
                errors.append(f'Shot {sid!r} layers[{li}] must be an object')
                continue
            if 'z' in layer and layer['z'] is not None:
                try:
                    _depth_val(layer['z'])
                except ValueError as exc:
                    errors.append(f'Shot {sid!r} layers[{li}]: {exc}')
            cname = layer.get('curve')
            if isinstance(cname, str) and cname.lower() not in ALL_CURVE_NAMES:
                errors.append(f'Shot {sid!r} layers[{li}]: unknown curve {cname!r}')

        # Validate audio cues on shot.
        for ai, cue in enumerate(sh.get('audio') or []):
            if not isinstance(cue, dict) or not cue.get('file'):
                errors.append(f'Shot {sid!r} audio[{ai}] missing "file"')
                continue
            if cue.get('fx') is not None:
                fx_val = cue['fx']
                items = fx_val if isinstance(fx_val, list) else [fx_val]
                valid_fx = set(AUDIO_FX_PRESETS) | {'memory', 'radio', 'highpass', 'tilt'}
                for item in items:
                    k = item.lower() if isinstance(item, str) else str((item or {}).get('type', '')).lower()
                    if k not in valid_fx:
                        errors.append(f'Shot {sid!r} audio[{ai}]: unknown fx {item!r}')

        if project_dir is not None:
            for plate in _collect_shot_plates(sh):
                p = Path(project_dir) / 'plates' / f'{plate}.png'
                if not p.is_file():
                    warnings.append(f'Shot {sid!r}: plate {plate}.png not found yet in {p.parent}')

    return {
        'ok': not errors,
        'errors': errors,
        'warnings': warnings,
        'shots': len(shots),
        'frames': total_frames,
        'seconds': round(total_frames / max(1, fps), 4),
    }


# ---------------------------------------------------------------------------
# 3. Code Generation Helpers (Clean, Idiomatic, Hand-Editable Python)
# ---------------------------------------------------------------------------

def _emit_bg(lines: list[str], bg, indent: str) -> None:
    if bg is None:
        lines.append(f'{indent}d.rect(0, 0, 1600, 900, paper)')
        return
    if isinstance(bg, dict) and 'grad' in bg:
        cols = [_color_expr(c) for c in bg['grad']]
        d_spec = bg.get('dir', 'v')
        if isinstance(d_spec, (list, tuple)) and len(d_spec) == 4:
            x0, y0, x1, y1 = d_spec
        elif d_spec == 'h':
            x0, y0, x1, y1 = 0, 0, 1600, 0
        elif d_spec == 'diag':
            x0, y0, x1, y1 = 0, 0, 1600, 900
        else:
            x0, y0, x1, y1 = 0, 0, 0, 900
        lines.append(f'{indent}d.rect(0, 0, 1600, 900, grad({x0}, {y0}, {x1}, {y1}, {", ".join(cols)}))')
        return
    lines.append(f'{indent}d.rect(0, 0, 1600, 900, {_color_expr(bg)})')


def _emit_camera(lines: list[str], cam_spec, indent: str, q_var: str = 'q', t_var: str = 'lt') -> bool:
    """Emit camera construction (`cam = ...`). Returns True if a camera variable `cam` was emitted."""
    if not cam_spec:
        lines.append(f'{indent}cam = dio.DioramaCam()')
        return True
    if not isinstance(cam_spec, dict):
        lines.append(f'{indent}cam = dio.DioramaCam()')
        return True

    if 'whip' in cam_spec:
        direction = cam_spec['whip']
        kw = []
        for key in ('distance', 'tilt', 'push', 'q_start', 'q_end'):
            if key in cam_spec:
                kw.append(f'{key}={cam_spec[key]!r}')
        kw_str = (', ' + ', '.join(kw)) if kw else ''
        lines.append(f'{indent}rig = ed.CameraRig.whip_pan({direction!r}{kw_str})')
        lines.append(f'{indent}cam = rig.at({q_var}, t={t_var})')
        return True

    if 'keys' in cam_spec or 'breath' in cam_spec or 'impacts' in cam_spec or 'rack_focus' in cam_spec:
        if 'keys' in cam_spec:
            k_items = []
            for k in cam_spec['keys']:
                parts = []
                for field in ('q', 'x', 'y', 'push', 'roll', 'focus_z', 'dof', 'focal', 'curve', 'hold'):
                    if field in k:
                        parts.append(f'{field}={k[field]!r}')
                k_items.append(f'ed.CamKeyframe({", ".join(parts)})')
            interp = cam_spec.get('interp', 'catmull_rom')
            extra = [f'interp={interp!r}']
            if 'tension' in cam_spec:
                extra.append(f'tension={cam_spec["tension"]!r}')
            lines.append(f'{indent}rig = ed.CameraRig([{", ".join(k_items)}], {", ".join(extra)})')
        else:
            # Build 2-keyframe rig from shorthand push/pan_x/pan_y/roll/dof/focus_z.
            def _pair(key, default):
                v = cam_spec.get(key, default)
                return (v[0], v[1]) if isinstance(v, (list, tuple)) else (v, v)
            x0, x1 = _pair('pan_x', cam_spec.get('x', (0.0, 0.0)))
            y0, y1 = _pair('pan_y', cam_spec.get('y', (0.0, 0.0)))
            p0, p1 = _pair('push', (0.0, 0.0))
            r0, r1 = _pair('roll', (0.0, 0.0))
            d0, d1 = _pair('dof', (0.0, 0.0))
            f0, f1 = _pair('focus_z', (1.0, 1.0))
            cn = cam_spec.get('curve', 'ease_in_out')
            lines.append(
                f'{indent}rig = ed.CameraRig(['
                f'ed.CamKeyframe(0.0, x={x0!r}, y={y0!r}, push={p0!r}, roll={r0!r}, focus_z={f0!r}, dof={d0!r}), '
                f'ed.CamKeyframe(1.0, x={x1!r}, y={y1!r}, push={p1!r}, roll={r1!r}, focus_z={f1!r}, dof={d1!r}, curve={cn!r})'
                f'], interp="piecewise")'
            )

        if 'rack_focus' in cam_spec:
            rf = cam_spec['rack_focus']
            if isinstance(rf, (list, tuple)):
                zf, zt = rf[0], rf[1]
                q0 = rf[2] if len(rf) > 2 else 0.2
                q1 = rf[3] if len(rf) > 3 else 0.75
                dof_v = rf[4] if len(rf) > 4 else cam_spec.get('dof', 0.85)
                lines.append(f'{indent}rig = rig.rack_focus({_depth_val(zf)!r}, {_depth_val(zt)!r}, q0={q0!r}, q1={q1!r}, dof={dof_v!r})')
            elif isinstance(rf, dict):
                zf = _depth_val(rf.get('from', 1.45))
                zt = _depth_val(rf.get('to', 1.0))
                lines.append(
                    f'{indent}rig = rig.rack_focus({zf!r}, {zt!r}, '
                    f'q0={rf.get("q0", 0.2)!r}, q1={rf.get("q1", 0.75)!r}, '
                    f'dof={rf.get("dof", 0.85)!r}, curve={rf.get("curve", "ease_in_out")!r})'
                )

        breath = cam_spec.get('breath')
        if breath:
            if isinstance(breath, dict):
                bkw = ', '.join(f'{k}={v!r}' for k, v in breath.items())
                lines.append(f'{indent}rig = rig.with_breath({bkw})')
            else:
                lines.append(f'{indent}rig = rig.with_breath()')

        impacts = cam_spec.get('impacts')
        if impacts:
            lines.append(f'{indent}rig = rig.with_impacts({impacts!r})')

        lines.append(f'{indent}cam = rig.at({q_var}, t={t_var})')
        return True

    # Simple 2-point dolly using DioramaCam.dolly (or curve-shaped progress).
    def _tup(key, default):
        v = cam_spec.get(key, default)
        return (v[0], v[1]) if isinstance(v, (list, tuple)) else (v, v)

    q_cam = q_var
    cname = cam_spec.get('curve')
    easing = True
    if cname and cname not in ('ease', 'smoothstep'):
        q_cam = f'ed.curve({q_var}, {cname!r})'
        easing = False

    args = [q_cam]
    for k, src_k, default in (
        ('push', 'push', (0.0, 0.0)),
        ('pan_x', 'pan_x', (0.0, 0.0)),
        ('pan_y', 'pan_y', (0.0, 0.0)),
        ('roll', 'roll', (0.0, 0.0)),
    ):
        val = cam_spec.get(src_k, cam_spec.get(k[4:] if k.startswith('pan_') else k))
        if val is not None:
            args.append(f'{k}={_tup(src_k, val) if src_k in cam_spec else (val if isinstance(val, tuple) else (val[0], val[1]) if isinstance(val, list) else (val, val))!r}')
    if 'dof' in cam_spec:
        dv = cam_spec['dof']
        args.append(f'dof={tuple(dv) if isinstance(dv, list) else dv!r}')
    if 'focus_z' in cam_spec:
        fv = cam_spec['focus_z']
        if isinstance(fv, (list, tuple)):
            args.append(f'focus_z={(_depth_val(fv[0]), _depth_val(fv[1]))!r}')
        else:
            args.append(f'focus_z={_depth_val(fv)!r}')
    if not easing:
        args.append('easing=False')
    lines.append(f'{indent}cam = dio.DioramaCam.dolly({", ".join(args)})')
    return True


def _bg_is_light(bg) -> bool:
    """Return True when the shot background (or top gradient stop) is light stock/highlight."""
    if bg is None:
        return True
    if isinstance(bg, dict) and bg.get('grad'):
        return _bg_is_light(bg['grad'][0])
    s = str(bg).strip().lower().lstrip('#')
    if s in ('paper', 'highlight'):
        return True
    if s in ('ink', 'shadow', 'signal', 'second'):
        return False
    if len(s) == 6:
        try:
            r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
            return (0.299 * r + 0.587 * g + 0.114 * b) > 155.0
        except ValueError:
            return False
    return False


def _emit_layer(lines: list[str], layer: dict, indent: str, *, q_var: str = 'q',
                t_var: str = 'st', dur: float = 3.0, bg_light: bool = False) -> None:
    lt = str(layer.get('type', '')).strip().lower()
    cname = layer.get('curve', 'ease')
    span = layer.get('span')

    lq = q_var
    if layer.get('stepped'):
        fps_step = float(layer['stepped'])
        steps = max(2, round(dur * fps_step))
        lq = f'ed.stepped({q_var}, {steps})'

    def expr(key, default):
        if key not in layer:
            return repr(default)
        return _scalar_expr(layer[key], q_var=lq, curve_name=cname, span=span)

    if lt in ('cut', 'character'):
        plate = layer['plate']
        z = _depth_val(layer.get('z', 'hero'))
        x_e = expr('x', 800)
        y_e = expr('y', 450)
        w_e = expr('w', layer.get('width', 620)) if 'w' in layer else expr('width', 620)
        kw = [f'z={z!r}']
        if 'pin' in layer:
            kw.append(f'pin={tuple(layer["pin"])!r}')
        if 'angle' in layer:
            kw.append(f'angle={expr("angle", 0.0)}')
        if 'alpha' in layer or 'a' in layer:
            ak = 'alpha' if 'alpha' in layer else 'a'
            kw.append(f'alpha={expr(ak, 1.0)}')
        if 'shadow' in layer:
            kw.append(f'shadow={layer["shadow"]!r}')
        if 'blur' in layer:
            kw.append(f'blur={layer["blur"]!r}')
        if lt == 'character':
            kw.append('character=True')
        elif 'tint' in layer:
            kw.append(f'tint={_color_expr(layer["tint"])}')
        if 'nominal' in layer:
            kw.append(f'nominal={layer["nominal"]!r}')

        inner_indent = indent
        boil = layer.get('boil')
        act = layer.get('action')
        if boil:
            bfps = float(boil) if isinstance(boil, (int, float)) and not isinstance(boil, bool) else 12.0
            lines.append(f'{inner_indent}with grade.paper_boil(d, {t_var}, fps={bfps!r}, pivot=({x_e}, {y_e})):')
            inner_indent += '    '
        if act:
            lines.append(f'{inner_indent}with fx.action(d, {act!r}, {lq}, pivot=({x_e}, {y_e})):')
            inner_indent += '    '

        # Characters keep the camera and action transforms without colored overprints.
        if lt == 'cut' and (layer.get('blend') or layer.get('misreg')):
            # Project through cam and draw via grade.ink_cut for risograph overprint.
            lines.append(f'{inner_indent}_sx, _sy, _sc, _vis = cam.project({x_e}, {y_e}, {z!r})')
            ikw = [f'mode={layer.get("blend", "multiply")!r}']
            if 'shadow' in layer:
                ikw.append(f'shadow=cam.shadow_for({z!r}, {layer["shadow"]!r})')
            if 'tint' in layer:
                ikw.append(f'tint={_color_expr(layer["tint"])}')
            if 'misreg' in layer:
                mr = layer['misreg']
                mrt = tuple(mr) if isinstance(mr, (list, tuple)) else (float(mr), float(mr) * 0.5)
                ikw.append(f'misreg={mrt!r}')
            if 'alpha' in layer or 'a' in layer:
                ak = 'alpha' if 'alpha' in layer else 'a'
                ikw.append(f'alpha={expr(ak, 1.0)} * _vis')
            else:
                ikw.append('alpha=_vis')
            lines.append(f'{inner_indent}grade.ink_cut(d, {plate!r}, _sx, _sy, ({w_e}) * _sc, {", ".join(ikw)})')
        elif lt == 'cut' and layer.get('rim'):
            rim = layer['rim'] if isinstance(layer['rim'], dict) else {}
            lines.append(f'{inner_indent}_sx, _sy, _sc, _vis = cam.project({x_e}, {y_e}, {z!r})')
            rkw = [
                f'rim_col={_color_expr(rim.get("col", "paper"))}',
                f'angle={rim.get("angle", -45.0)!r}',
                f'rim_px={rim.get("px", 3.0)!r}',
                f'rim_alpha={rim.get("alpha", 0.72)!r}',
                f'shadow=cam.shadow_for({z!r}, {layer.get("shadow", 10.0)!r})',
                'alpha=_vis',
            ]
            lines.append(f'{inner_indent}grade.rim_light_cut(d, {plate!r}, _sx, _sy, ({w_e}) * _sc, {", ".join(rkw)})')
        else:
            lines.append(f'{inner_indent}dio.p_cut(d, cam, {plate!r}, {x_e}, {y_e}, {w_e}, {", ".join(kw)})')
        return

    if lt == 'frame':
        plate = layer['plate']
        z = _depth_val(layer.get('z', 'fore'))
        kw = [f'z={z!r}']
        for k, dk in (('w', 'width'), ('width', 'width'), ('x', 'x'), ('y', 'y'), ('shadow', 'shadow'), ('alpha', 'alpha')):
            if k in layer:
                kw.append(f'{dk}={layer[k]!r}')
        lines.append(f'{indent}cam.frame(d, {plate!r}, {", ".join(kw)})')
        return

    if lt == 'echo':
        plate = layer['plate']
        x_e = expr('x', 540)
        y_e = expr('y', 450)
        w_e = expr('w', layer.get('width', 500)) if 'w' in layer else expr('width', 500)
        kw = [
            f'alpha={expr("alpha", 0.35)}',
            f'blur={layer.get("blur", 4.0)!r}',
            f'tint={_color_expr(layer.get("tint", "highlight"))}',
        ]
        if 'angle' in layer:
            kw.append(f'angle={expr("angle", 0.0)}')
        lines.append(f'{indent}cin.memory_echo(d, {plate!r}, {x_e}, {y_e}, {w_e}, {", ".join(kw)})')
        return

    if lt == 'hills':
        z = _depth_val(layer.get('z', 'sky'))
        kw = [
            f'y={layer.get("y", 580)!r}',
            f'amp={layer.get("amp", 70)!r}',
            f'col={_color_expr(layer.get("col", "shadow"))}',
            f'layers={layer.get("layers", 2)!r}',
        ]
        if 'cols' in layer:
            cols_s = ', '.join(_color_expr(c) for c in layer['cols'])
            kw.append(f'palette_cols=[{cols_s}]')
        if 'ridge' in layer:
            kw.append(f'ridge_line={_color_expr(layer["ridge"])}')
        if 'seed' in layer:
            kw.append(f'seed={layer["seed"]!r}')
        lines.append(f'{indent}cin.p_hills(d, cam.x, {z!r}, {", ".join(kw)})')
        return

    if lt == 'atmo':
        name = str(layer.get('name', 'p_rain')).lower()
        if name == 'p_rain':
            z = _depth_val(layer.get('z', 1.35))
            kw = [f'layer_z={z!r}', 'cam_x=cam.x']
            if 'puddles' in layer:
                kw.append(f'puddles={bool(layer["puddles"])!r}')
            if 'alpha' in layer:
                kw.append(f'alpha={layer["alpha"]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            if 'wind' in layer:
                kw.append(f'wind={layer["wind"]!r}')
            lines.append(f'{indent}cin.p_rain(d, {t_var}, {", ".join(kw)})')
        elif name == 'p_steam':
            kw = []
            for k in ('height', 'width', 'alpha', 'wisps', 'speed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            kw_s = (', ' + ', '.join(kw)) if kw else ''
            lines.append(f'{indent}cin.p_steam(d, {layer.get("x", 800)!r}, {layer.get("y", 540)!r}, {t_var}{kw_s})')
        elif name == 'light_shafts':
            kw = []
            for k in ('origin', 'count', 'spread', 'alpha', 'angle'):
                if k in layer:
                    kw.append(f'{k}={tuple(layer[k]) if k == "origin" else layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            kw_s = (', ' + ', '.join(kw)) if kw else ''
            lines.append(f'{indent}cin.light_shafts(d, {t_var}{kw_s})')
        elif name == 'memory_lanterns':
            kw = ['cam_x=cam.x']
            for k in ('count', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            lines.append(f'{indent}cin.memory_lanterns(d, {t_var}, {", ".join(kw)})')
        elif name == 'warm_bloom':
            kw = []
            for k in ('radius', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            kw_s = (', ' + ', '.join(kw)) if kw else ''
            lines.append(f'{indent}cin.warm_bloom(d, {layer.get("x", 800)!r}, {layer.get("y", 450)!r}, {lq}{kw_s})')
        elif name in ('fog', 'parallax_fog'):
            z = _depth_val(layer.get('z', 0.5))
            kw = [f'z={z!r}', 'cam_x=cam.x', 'cam_y=cam.y']
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            for k in ('alpha', 'speed', 'layers', 'mode', 'seed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}vfx.parallax_fog(d, {t_var}, {", ".join(kw)})')
        elif name in ('storm', 'weather_storm'):
            z = _depth_val(layer.get('z', 1.0))
            kw = [f'kind={layer.get("kind", "embers")!r}', f'z={z!r}', 'cam_x=cam.x', 'focus_z=cam.focus_z', 'dof=cam.dof']
            for k in ('count', 'wind', 'turbulence', 'alpha', 'seed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            lines.append(f'{indent}vfx.weather_storm(d, {t_var}, {", ".join(kw)})')
        elif name in ('bokeh', 'bokeh_field'):
            z = _depth_val(layer.get('z', 1.35))
            kw = [f'z={z!r}', 'focus_z=cam.focus_z', 'dof=max(0.6, cam.dof)', 'cam_x=cam.x']
            for k in ('count', 'shape', 'anamorphic', 'alpha', 'halftone', 'seed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            if 'col' in layer:
                kw.append(f'col={_color_expr(layer["col"])}')
            lines.append(f'{indent}vfx.bokeh_field(d, {t_var}, {", ".join(kw)})')
        elif name in ('lightning', 'lightning_flash'):
            at = layer.get('at', 0.5)
            kw = [f'duration={layer.get("duration", 0.45)!r}']
            for k in ('branches', 'exposure', 'seed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}vfx.lightning_flash(d, {t_var}, {at!r}, {", ".join(kw)})')
        elif name in EFFECTS:
            speed = layer.get('speed', 0.25)
            kw = [f'colors={layer.get("colors", "pal_name")}' if 'colors' not in layer else f'colors={layer["colors"]!r}']
            if 'density' in layer:
                kw.append(f'density={layer["density"]!r}')
            if 'alpha' in layer:
                kw.append(f'alpha={layer["alpha"]!r}')
            lines.append(f'{indent}fx.effect(d, {name!r}, {t_var} * {speed!r}, {", ".join(kw)})')
        return

    if lt == 'prop':
        kind = str(layer.get('kind', '')).lower()
        q_span = layer.get('q')
        pq = f'ed.ramp_curve({q_var}, {q_span[0]!r}, {q_span[1]!r}, {cname!r})' if isinstance(q_span, (list, tuple)) and len(q_span) == 2 else lq
        if kind == 'card_flip':
            def _face_fn(face_spec, default_col):
                if not face_spec:
                    return f'lambda d: d.rect(-240, -160, 480, 320, {default_col})'
                if isinstance(face_spec, dict):
                    if 'handwritten' in face_spec:
                        hw_lines = face_spec['handwritten']
                        return f'lambda d: ty.handwritten(d, {hw_lines!r}, {pq}, x=0, y=-50, size={face_spec.get("size", 32)!r}, ink=ink, accent=signal)'
                    if 'plate' in face_spec:
                        return f'lambda d: cut(d, {face_spec["plate"]!r}, 0, 0, {face_spec.get("w", 460)!r})'
                    if 'rect' in face_spec:
                        return f'lambda d: d.rect(-240, -160, 480, 320, {_color_expr(face_spec["rect"])})'
                return f'lambda d: d.rect(-240, -160, 480, 320, {_color_expr(face_spec)})'
            f_fn = _face_fn(layer.get('front'), 'second')
            b_fn = _face_fn(layer.get('back'), 'paper')
            kw = []
            for k in ('x', 'y', 'w', 'h', 'tilt', 'axis', 'shadow', 'border'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            kw_s = (', ' + ', '.join(kw)) if kw else ''
            lines.append(f'{indent}cin.card_flip(d, {pq}, front_fn={f_fn}, back_fn={b_fn}{kw_s})')
        elif kind == 'page_unfold':
            kw = [f'ink=ink', f'accent=signal']
            if 'lines' in layer:
                kw.append(f'lines={layer["lines"]!r}')
            for k in ('x', 'y', 'w', 'h', 'tilt'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}cin.page_unfold(d, {pq}, {", ".join(kw)})')
        elif kind == 'iris_tunnel':
            r_e = expr('radius', 280)
            cx_e = layer.get('center', [800, 450])
            lines.append(
                f'{indent}cin.iris_tunnel(d, {r_e}, center={tuple(cx_e)!r}, '
                f'col={_color_expr(layer.get("col", "ink"))}, feather={layer.get("feather", 65)!r}, '
                f'shape={layer.get("shape", "circle")!r})'
            )
        elif kind == 'viewfinder_hud':
            kw = [f't={t_var}']
            for k in ('frame_num', 'fstop', 'shutter', 'iso', 'rec', 'label', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}cin.viewfinder_hud(d, {", ".join(kw)})')
        elif kind == 'receding_time':
            kw = [f'mode={layer.get("mode", "windows")!r}', f'colors={layer.get("colors", "pal_name")}' if 'colors' not in layer else f'colors={layer["colors"]!r}']
            if 'items' in layer:
                kw.append(f'items={layer["items"]!r}')
            if 'count' in layer:
                kw.append(f'count={layer["count"]!r}')
            lines.append(f'{indent}cin.receding_time(d, {pq}, {", ".join(kw)})')
        return

    if lt == 'type':
        kind = str(layer.get('kind', 'title_whisper')).lower()
        q_span = layer.get('q')
        tq = f'ed.ramp_curve({q_var}, {q_span[0]!r}, {q_span[1]!r}, {cname!r})' if isinstance(q_span, (list, tuple)) and len(q_span) == 2 else lq
        default_fg = 'ink' if bg_light else 'paper'
        if kind == 'title_whisper':
            txt = layer.get('text', layer.get('title', ''))
            kw = [f'ink={_color_expr(layer.get("ink", default_fg))}', f'accent={_color_expr(layer.get("accent", "signal"))}']
            sub = layer.get('sub', layer.get('subtitle'))
            if sub:
                kw.append(f'subtitle={sub!r}')
            for k in ('x', 'y', 'size', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}ty.title_whisper(d, {txt!r}, {tq}, {", ".join(kw)})')
        elif kind == 'handwritten':
            kw = [f'ink={_color_expr(layer.get("ink", "ink"))}', f'accent={_color_expr(layer.get("accent", "signal"))}']
            for k in ('x', 'y', 'size', 'accent_line', 'align', 'alpha', 'stagger'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}ty.handwritten(d, {layer.get("lines", [])!r}, {tq}, {", ".join(kw)})')
        elif kind == 'ledger_sheet':
            kw = [f'ink={_color_expr(layer.get("ink", "ink"))}', f'accent={_color_expr(layer.get("accent", "signal"))}']
            for k in ('header', 'subheader', 'stamp_text', 'stamp_at', 'x', 'y', 'w', 'h'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}ty.ledger_sheet(d, {layer.get("entries", [])!r}, {tq}, {", ".join(kw)})')
        elif kind == 'counter':
            start_v = layer.get('from', layer.get('start', 0))
            end_v = layer.get('to', layer.get('end', 100))
            kw = [f'ink={_color_expr(layer.get("ink", default_fg))}', f'accent={_color_expr(layer.get("accent", "signal"))}']
            for k in ('prefix', 'suffix', 'corner', 'digits', 'step', 'size', 'x', 'y', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}ty.counter(d, {start_v!r}, {end_v!r}, {tq}, {", ".join(kw)})')
        elif kind == 'rubber_stamp':
            kw = [f'col={_color_expr(layer.get("col", "signal"))}']
            for k in ('angle', 'size', 'alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}ty.rubber_stamp(d, {layer.get("text", "")!r}, {layer.get("x", 800)!r}, {layer.get("y", 450)!r}, {tq}, {", ".join(kw)})')
        elif kind == 'closing_lockup':
            txt = layer.get('text', layer.get('title', ''))
            kw = [f'bg={_color_expr(layer.get("bg", "ink"))}', f'ink={_color_expr(layer.get("ink", "paper"))}', f'accent={_color_expr(layer.get("accent", "signal"))}']
            sub = layer.get('sub', layer.get('sublabel'))
            if sub:
                kw.append(f'sublabel={sub!r}')
            if 'credit' in layer:
                kw.append(f'credit={layer["credit"]!r}')
            if 'size' in layer:
                kw.append(f'size={layer["size"]!r}')
            lines.append(f'{indent}ty.closing_lockup(d, {txt!r}, {tq}, {", ".join(kw)})')
        elif kind == 'tracked':
            txt = layer.get('text', '')
            lines.append(
                f'{indent}ty.tracked_text(d, {txt!r}, {expr("x", 800)}, {expr("y", 450)}, '
                f'{layer.get("size", 48)!r}, {_color_expr(layer.get("col", default_fg))}, '
                f'weight={layer.get("weight", 700)!r}, tracking={layer.get("tracking", 0.08)!r}, '
                f'align={layer.get("align", "center")!r}, alpha={expr("alpha", 1.0)})'
            )
        elif kind == 'headline':
            lines.append(
                f'{indent}motion.headline(d, {layer.get("preset", "cut-bold")!r}, {tq}, {layer.get("text", "")!r}, '
                f'at=({layer.get("x", 800)!r}, {layer.get("y", 450)!r}), size={layer.get("size", 110)!r})'
            )
        return

    if lt == 'shape':
        kind = str(layer.get('kind', 'dot')).lower()
        col_e = _color_expr(layer.get('col', layer.get('color', 'signal')))
        a_e = expr('alpha', layer.get('a', 1.0)) if 'alpha' in layer else expr('a', 1.0)
        if kind == 'dot':
            lines.append(f'{indent}d.dot({expr("x", 800)}, {expr("y", 450)}, {expr("r", layer.get("radius", 120))}, {col_e}, a={a_e}, edge={layer.get("edge", 0)!r})')
        elif kind == 'glow':
            lines.append(f'{indent}d.glow({expr("x", 800)}, {expr("y", 450)}, {expr("r", layer.get("radius", 240))}, {col_e}, a={a_e})')
        elif kind == 'rect':
            lines.append(f'{indent}d.rect({expr("x", 0)}, {expr("y", 0)}, {expr("w", 200)}, {expr("h", 120)}, {col_e}, r={layer.get("r", 0)!r}, a={a_e}, edge={layer.get("edge", 0)!r})')
        elif kind == 'line':
            lines.append(f'{indent}d.line({expr("x0", 0)}, {expr("y0", 450)}, {expr("x1", 1600)}, {expr("y1", 450)}, {col_e}, w={layer.get("w", 3)!r}, a={a_e})')
        elif kind == 'thread':
            lines.append(f'{indent}thread(d, {tuple(layer.get("a", [350, 420]))!r}, {tuple(layer.get("b", [1200, 360]))!r}, {lq}, {layer.get("tension", 40)!r}, {layer.get("weight", 6)!r})')
        elif kind == 'circle':
            lines.append(f'{indent}circle(d, {expr("x", 800)}, {expr("y", 450)}, {expr("r", 140)}, {lq}, {col_e})')
        elif kind == 'wire':
            lines.append(f'{indent}wire(d, {tuple(layer.get("a", [-40, 220]))!r}, {tuple(layer.get("b", [1640, 240]))!r}, {layer.get("sag", 90)!r}, {layer.get("stroke", 4)!r}, {col_e})')
        return

    if lt == 'grade':
        kind = str(layer.get('kind', '')).lower()
        if kind == 'raking_light':
            kw = [f'col={_color_expr(layer.get("col", "highlight"))}', f'shadow_col={_color_expr(layer.get("shadow_col", "ink"))}']
            for k in ('angle', 'light_alpha', 'shadow_alpha'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}grade.raking_light(d, {", ".join(kw)})')
        elif kind == 'halftone':
            kw = [f'ink={_color_expr(layer.get("ink", "ink"))}']
            for k in ('style', 'pitch', 'angle', 'alpha', 'dot_scale', 'mode', 'shadow_only', 'threshold'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}grade.halftone_screen(d, {", ".join(kw)})')
        elif kind == 'deckle':
            kw = [f'col={_color_expr(layer.get("col", "ink"))}', f'rim_col={_color_expr(layer.get("rim_col", "paper"))}']
            for k in ('margin', 'roughness', 'shadow_alpha', 'rim_alpha', 'angle', 'seed'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}grade.deckle_frame(d, {", ".join(kw)})')
        elif kind == 'halation':
            kw = [f'col={_color_expr(layer.get("col", "signal"))}']
            for k in ('threshold', 'radius', 'strength', 'scale_div'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}grade.halation(d, {", ".join(kw)})')
        elif kind == 'misregister':
            lines.append(
                f'{indent}grade.misregister(d, dx={layer.get("dx", 2.0)!r}, dy={layer.get("dy", 1.0)!r}, '
                f'mode={layer.get("mode", "riso")!r}, strength={layer.get("strength", 0.65)!r})'
            )
        elif kind == 'color_grade':
            kw = []
            for k in ('preset', 'temp', 'tint', 'exposure', 'contrast', 'saturation', 'split_strength', 'black_lift'):
                if k in layer:
                    kw.append(f'{k}={layer[k]!r}')
            lines.append(f'{indent}grade.color_grade(d, {", ".join(kw)})')
        return

    if lt == 'vfx':
        kind = str(layer.get('kind', '')).lower()
        wav = layer.get('wav')
        env_expr = f'vfx.audio_envelope(Path(__file__).parent / {wav!r})' if wav else f'{layer.get("energy", 0.65)!r}'
        if kind == 'audio_bloom':
            lines.append(
                f'{indent}vfx.audio_bloom(d, {layer.get("x", 800)!r}, {layer.get("y", 450)!r}, {env_expr}, t, '
                f'band={layer.get("band", "rms")!r}, radius={layer.get("radius", 280.0)!r}, '
                f'col={_color_expr(layer.get("col", "highlight"))}, alpha={layer.get("alpha", 0.55)!r})'
            )
        elif kind == 'audio_ripples':
            lines.append(
                f'{indent}vfx.audio_ripples(d, {layer.get("x", 800)!r}, {layer.get("y", 450)!r}, {t_var}, {env_expr}, '
                f'band={layer.get("band", "rms")!r}, count={layer.get("count", 4)!r}, '
                f'col={_color_expr(layer.get("col", "paper"))}, accent={_color_expr(layer.get("accent", "signal"))})'
            )
        elif kind == 'audio_ink_pulse':
            lines.append(
                f'{indent}vfx.audio_ink_pulse(d, {t_var}, {env_expr}, band={layer.get("band", "onset")!r}, '
                f'col={_color_expr(layer.get("col", "signal"))}, style={layer.get("style", "ring")!r})'
            )
        return

    if lt == 'pip':
        sub_fn = f'_pip_{digest(layer)[:6]}'
        pip_bg = layer.get('bg', 'ink')
        lines.append(f'{indent}def {sub_fn}(d):')
        _emit_bg(lines, pip_bg, indent + '    ')
        _emit_camera(lines, layer.get('cam'), indent + '    ', q_var=q_var, t_var=t_var)
        for sub_layer in layer.get('layers') or []:
            _emit_layer(lines, sub_layer, indent + '    ', q_var=q_var, t_var=t_var, dur=dur, bg_light=_bg_is_light(pip_bg))
        kw = [
            f'rect={tuple(layer.get("rect", [1060, 56, 464, 261]))!r}',
            f'q={lq}',
            f'enter={layer.get("enter", "pop")!r}',
            f'border={layer.get("border", 6.0)!r}',
            f'border_col={_color_expr(layer.get("border_col", "paper"))}',
            f'accent={_color_expr(layer.get("accent", "signal"))}',
        ]
        if 'label' in layer:
            kw.append(f'label={layer["label"]!r}')
        if 'tilt' in layer:
            kw.append(f'tilt={layer["tilt"]!r}')
        lines.append(f'{indent}ed.pip(d, {sub_fn}, {", ".join(kw)})')
        return

    if lt == 'custom':
        fn_name = layer['fn']
        extra = layer.get('args') or {}
        kw = ', '.join(f'{k}={v!r}' for k, v in extra.items())
        call = f'_custom.{fn_name}(d, cam, {t_var}, {lq}' + (f', {kw}' if kw else '') + ')'
        if layer.get('z') is not None:
            z = _depth_val(layer['z'])
            lines.append(f'{indent}with cam.plane(d, {z!r}):')
            lines.append(f'{indent}    {call}')
        else:
            lines.append(f'{indent}{call}')


def _emit_shot_body(lines: list[str], sh: dict, default_pal: str, dur: float, indent: str) -> None:
    pal = sh.get('palette', default_pal)
    lines.append(f'{indent}pal_name = {pal!r}')
    lines.append(f'{indent}ink, paper, signal, second, highlight, shadow = fx.palette(pal_name)')

    if sh.get('accents'):
        inks = sh['accents']
        lines.append(f'{indent}signal, second = {inks[0]!r}, {inks[-1]!r}')

    # Shot-local time remapping (speed_ramp, freeze_frame, or stepped_fps).
    time_spec = sh.get('time') or {}
    lines.append(f'{indent}lt = q * {round(dur, 4)!r}')
    if 'speed_ramp' in time_spec:
        lines.append(f'{indent}st = ed.speed_ramp(lt, {round(dur, 4)!r}, {time_spec["speed_ramp"]!r})')
        lines.append(f'{indent}q_eff = st / {max(1e-6, round(dur, 4))!r}')
    elif 'freeze' in time_spec:
        fr = time_spec['freeze']
        lines.append(
            f'{indent}st, freeze_w = ed.freeze_frame(lt, {fr.get("at", dur * 0.5)!r}, {fr.get("hold", 0.6)!r}, '
            f'ease_in={fr.get("ease_in", fr.get("ease", 0.16))!r}, ease_out={fr.get("ease_out", fr.get("ease", 0.16))!r})'
        )
        lines.append(f'{indent}q_eff = clamp(st / {max(1e-6, round(dur, 4))!r})')
    elif 'stepped_fps' in time_spec:
        lines.append(f'{indent}st = ed.quantize_time(lt, fps={float(time_spec["stepped_fps"])!r})')
        lines.append(f'{indent}q_eff = q')
    else:
        lines.append(f'{indent}st = lt')
        lines.append(f'{indent}q_eff = q')

    # Whole-shot custom Python escape hatch.
    if sh.get('custom'):
        fn_name = sh['custom']
        extra = sh.get('args') or {}
        kw = ', '.join(f'{k}={v!r}' for k, v in extra.items())
        call = f'_custom.{fn_name}(d, shot, t, q_eff' + (f', {kw}' if kw else '') + ')'
        lines.append(f'{indent}{call}')
        return

    # Split-screen / diptych / triptych / quad / slant staging.
    if sh.get('split'):
        sp = sh['split']
        panels = sp.get('panels') or []
        p_names = []
        for pi, panel in enumerate(panels):
            pfn = f'_panel_{pi}'
            p_names.append(pfn)
            lines.append(f'{indent}def {pfn}(d):')
            ppal = panel.get('palette', pal)
            if ppal != pal:
                lines.append(f'{indent}    pal_name = {ppal!r}')
                lines.append(f'{indent}    ink, paper, signal, second, highlight, shadow = fx.palette(pal_name)')
            pbg = panel.get('bg', 'paper')
            _emit_bg(lines, pbg, indent + '    ')
            _emit_camera(lines, panel.get('cam'), indent + '    ', q_var='q_eff', t_var='st')
            for layer in panel.get('layers') or []:
                _emit_layer(lines, layer, indent + '    ', q_var='q_eff', t_var='st', dur=dur, bg_light=_bg_is_light(pbg))
        ratios_spec = sp.get('ratios')
        if isinstance(ratios_spec, list) and len(ratios_spec) == 2 and all(isinstance(r, list) for r in ratios_spec):
            r0, r1 = ratios_spec
            r_expr = '[' + ', '.join(f'lerp({a!r}, {b!r}, ease(q_eff))' for a, b in zip(r0, r1)) + ']'
        else:
            r_expr = repr(ratios_spec)
        kw = [
            f'layout={sp.get("layout", "diptych")!r}',
            f'ratios={r_expr}',
            f'gutter={sp.get("gutter", 14.0)!r}',
            f'gutter_col={_color_expr(sp.get("gutter_col", "ink"))}',
            f'border={sp.get("border", 0.0)!r}',
            f'border_col={_color_expr(sp.get("border_col", "paper"))}',
            f'fit={sp.get("fit", "cover")!r}',
            f'q=q_eff',
            f'animate={sp.get("animate", "none")!r}',
        ]
        lines.append(f'{indent}ed.split_screen(d, [{", ".join(p_names)}], {", ".join(kw)})')
    else:
        shot_bg = sh.get('bg')
        if 'hero' in sh:
            keys = ('hero', 'beat', 'colors', 'focus', 'target', 'aim', 'place', 'accents')
            args = ', '.join(f'{key}={sh[key]!r}' for key in keys if key in sh)
            lines.append(f'{indent}anchor = storyboard.scene(d, q_eff, pal_name, {args})')
        else:
            _emit_bg(lines, shot_bg, indent)
        _emit_camera(lines, sh.get('cam'), indent, q_var='q_eff', t_var='st')
        for layer in sh.get('layers') or []:
            _emit_layer(lines, layer, indent, q_var='q_eff', t_var='st', dur=dur, bg_light=_bg_is_light(shot_bg))

    # Inline Python escape hatch lines.
    if sh.get('py'):
        py_lines = sh['py'].splitlines() if isinstance(sh['py'], str) else list(sh['py'])
        for pl in py_lines:
            lines.append(f'{indent}{pl}')

    # Optional per-shot grade override.
    if sh.get('grade'):
        g = sh['grade']
        if isinstance(g, str):
            lines.append(f'{indent}grade.color_grade(d, preset={g!r})')
        elif isinstance(g, dict):
            gkw = ', '.join(f'{k}={v!r}' for k, v in g.items())
            lines.append(f'{indent}grade.color_grade(d, {gkw})')


# ---------------------------------------------------------------------------
# 4. Pure Deterministic Compiler: story.json -> (film.py, mix.json, manifest)
# ---------------------------------------------------------------------------

def compile_spec(spec: dict, project_dir: Path | None = None) -> tuple[str, dict, dict]:
    """Compile a declarative story.json dict deterministically into (film_py, mix_dict, manifest)."""
    val = validate_spec(spec, project_dir=project_dir)
    if not val['ok']:
        raise ValueError('Invalid story.json: ' + '; '.join(val['errors']))

    fps = int(spec.get('fps', FPS))
    default_pal = spec.get('palette', 'mesa')
    title = str(spec.get('title', 'UNTITLED'))
    shots = _expand_shots(spec)
    smooth = _motion_mode(spec) == 'smooth'
    if smooth:
        # Work on normalized copies. Do not alter the author's story or action timing.
        def continuous(node):
            if isinstance(node, list):
                for item in node:
                    continuous(item)
            elif isinstance(node, dict):
                node.pop('stepped', None)
                node.pop('boil', None)
                for key in ('layers', 'panels', 'front', 'back', 'split', 'pip'):
                    continuous(node.get(key))
        for shot in shots:
            (shot.get('time') or {}).pop('stepped_fps', None)
            continuous(shot)
    mods = _uses_modules(spec, shots)
    custom_mod = spec.get('custom_module')
    has_custom = any(sh.get('custom') or any(isinstance(l, dict) and l.get('type') == 'custom' for l in (sh.get('layers') or [])) for sh in shots)

    # Compute exact integer frame timeline first.
    timeline_meta = []
    cursor = 0
    for sh in shots:
        nf = int(sh['frames']) if 'frames' in sh else max(1, round(float(sh.get('dur', sh.get('duration', 3.0))) * fps))
        a, b = cursor, cursor + nf
        dur = nf / fps
        plates = _collect_shot_plates(sh)
        timeline_meta.append({
            'id': str(sh['id']),
            'fn': _safe_fn_name(sh['id']),
            'start_f': a,
            'end_f': b,
            'start_s': a / fps,
            'end_s': b / fps,
            'dur': dur,
            'plates': plates,
            'shot': sh,
        })
        cursor = b
    total_frames = cursor
    total_seconds = total_frames / fps

    # Collect automatic QA extra timestamps (prop midpoints, transition midpoints, explicit shot moments).
    extra_moments: list[float] = []
    for info in timeline_meta:
        sh = info['shot']
        for mf in sh.get('moments') or []:
            extra_moments.append(round(info['start_s'] + max(0.0, min(1.0, float(mf))) * info['dur'], 3))
        for layer in sh.get('layers') or []:
            if isinstance(layer, dict) and layer.get('type') == 'prop' and layer.get('kind') in ('card_flip', 'page_unfold'):
                qs = layer.get('q')
                mid_q = 0.5 * (float(qs[0]) + float(qs[1])) if isinstance(qs, (list, tuple)) and len(qs) == 2 else 0.5
                extra_moments.append(round(info['start_s'] + mid_q * info['dur'], 3))
        tr = sh.get('transition')
        if isinstance(tr, dict) and str(tr.get('kind', '')).lower() not in ('', 'cut'):
            td = min(info['dur'] * 0.9, float(tr.get('dur', tr.get('duration', 0.6))))
            extra_moments.append(round(info['end_s'] - td * 0.5, 3))
    extra_moments = sorted({t for t in extra_moments if 0.0 <= t < total_seconds})

    # Build clean, idiomatic, hand-editable film.py lines.
    lines: list[str] = [
        f'"""{title}. Compiled by rt.composer from story.json (edit story.json or customize directly)."""',
        'from pathlib import Path',
        'from rt.core import FPS',
        'from rt.draw import clamp, ease, grad, lerp',
        'from rt.press import cut, finish, ramp, thread, circle, wire',
        'from rt import diorama as dio, edit as ed, printshop as fx',
    ]
    if any('hero' in sh for sh in shots):
        lines.append('from rt import storyboard')
    if mods['cinema']:
        lines.append('from rt import cinema as cin')
    if mods['type']:
        lines.append('from rt import type as ty')
    if mods['motion']:
        lines.append('from rt import motion')
    if mods['grade'] or smooth:
        lines.append('from rt import grade')
    if mods['vfx']:
        lines.append('from rt import vfx')

    if has_custom:
        mod_file = custom_mod or 'custom_shots.py'
        lines.extend([
            'import importlib.util as _iu',
            f'_CUSTOM_PATH = Path(__file__).parent / {mod_file!r}',
            '_cspec = _iu.spec_from_file_location("_custom_shots", _CUSTOM_PATH)',
            '_custom = _iu.module_from_spec(_cspec)',
            '_cspec.loader.exec_module(_custom)',
            'SHARED_INPUTS = [_CUSTOM_PATH]',
        ])

    if mods['kf']:
        lines.extend([
            '',
            'def _kf(q, pts, cname="ease"):',
            '    if q <= pts[0][0]:',
            '        return pts[0][1]',
            '    for (q0, v0), (q1, v1) in zip(pts, pts[1:]):',
            '        if q <= q1:',
            '            return lerp(v0, v1, ed.ramp_curve(q, q0, q1, cname))',
            '    return pts[-1][1]',
        ])

    if spec.get('aspect_ratio') == '9:16':
        lines.append("ASPECT_RATIO = '9:16'")
        lines.append(f"MOTION = {_motion_mode(spec)!r}")
    voice_cfg = (spec.get('audio') or {}).get('voice') or {}
    if 'target' in voice_cfg:
        key = digest([voice_cfg['target'], voice_cfg['narration']])
        lines.append(f'VOICE_TIMING = {key!r}')
    lines.extend(['', 'LOCAL_EDITS = True', 'SHOTS = ['])
    for info in timeline_meta:
        lines.append(f"    ({info['id']!r}, {info['start_f']}, {info['end_f']}, {info['plates']!r}),")
    lines.append(']')
    m_target = int(spec.get('moments_target', 18))
    lines.append(f'MOMENTS = dio.qa_moments(SHOTS, target={m_target!r}, extras={extra_moments!r})')

    # Emit one clean, self-contained top-level function per shot.
    for idx, info in enumerate(timeline_meta):
        sh = info['shot']
        fn = info['fn']
        dur = info['dur']
        tr = sh.get('transition') if idx + 1 < len(timeline_meta) else None
        tk = str(tr.get('kind', '')).lower() if isinstance(tr, dict) else ''
        has_tr = bool(tk and tk != 'cut')
        next_fn = timeline_meta[idx + 1]['fn'] if has_tr else None

        lines.extend(['', f'def {fn}(d, shot, t, q):'])

        if has_tr and tk == 'match':
            td = min(dur * 0.9, float(tr.get('dur', tr.get('duration', 0.55))))
            t_start = round(max(0.0, dur - td), 4)
            lines.append('    def _body(d):')
            _emit_shot_body(lines, sh, default_pal, dur, '        ')
            lines.append(f'    lt = q * {round(dur, 4)!r}')
            lines.append(f'    if lt > {t_start!r}:')
            a_anc = tr.get('a', [800, 450, 1.0])
            b_anc = tr.get('b', [800, 450, 1.0])
            edge_e = _color_expr(tr.get('edge')) if tr.get('edge') else 'None'
            pal = sh.get('palette', default_pal)
            if tr.get('edge') and str(tr['edge']).lower() in PALETTE_SLOTS:
                lines.append(f'        ink, paper, signal, second, highlight, shadow = fx.palette({pal!r})')
            lines.append(
                f'        ed.match_cut(d, ed.ramp_curve(lt, {t_start!r}, {round(dur, 4)!r}, {tr.get("curve", "whip")!r}), '
                f'_body, lambda d: {next_fn}(d, shot, t, 0.0), '
                f'{a_anc!r}, {b_anc!r}, mode={tr.get("mode", "morph")!r}, '
                f'curve={tr.get("curve", "whip")!r}, edge_color={edge_e})'
            )
            lines.append('    else:')
            lines.append('        _body(d)')
            continue

        _emit_shot_body(lines, sh, default_pal, dur, '    ')

        if has_tr:
            td = min(dur * 0.9, float(tr.get('dur', tr.get('duration', 0.6))))
            t_start = round(max(0.0, dur - td), 4)
            tr_q = f'ed.ramp_curve(lt, {t_start!r}, {round(dur, 4)!r}, {tr.get("curve", "ease")!r})'
            lines.append(f'    if lt > {t_start!r}:')
            if tk == 'dive':
                lines.append(f'        storyboard.dive(d, {tr_q}, anchor, lambda: {next_fn}(d, shot, t, 0.0), paper)')
            elif tk == 'wipe':
                slant = tr.get('slant', -0.3)
                lines.append(f'        from rt.press import wipe')
                lines.append(f'        wipe(d, {tr_q}, lambda: {next_fn}(d, shot, t, 0.0), slant={slant!r})')
            elif tk == 'door_part':
                lines.append(
                    f'        cin.door_part(d, {tr_q}, lambda: {next_fn}(d, shot, t, 0.0), '
                    f'style={tr.get("style", "door")!r}, leaf_col={_color_expr(tr.get("col", "ink"))}, '
                    f'accent={_color_expr(tr.get("edge", "signal"))})'
                )
            elif tk in VFX_TRANSITION_NAMES:
                edge_target = {
                    'ink_bleed': 'edge_col',
                    'watercolor_wash': 'wash_col',
                    'burn_through': 'ember_col',
                    'origami_fold': 'paper',
                    'whip_pan': None,
                }.get(tk)
                color_keys = {'col', 'edge_col', 'wash_col', 'ember_col', 'core_col', 'char_col', 'paper'}
                mapped: dict = {}
                for k, v in tr.items():
                    if k in ('kind', 'dur', 'duration', 'curve'):
                        continue
                    if k == 'edge':
                        if edge_target and edge_target not in tr:
                            mapped[edge_target] = _color_expr(v)
                        continue
                    if k == 'col' and tk == 'watercolor_wash':
                        if 'wash_col' not in tr:
                            mapped['wash_col'] = _color_expr(v)
                        continue
                    mapped[k] = _color_expr(v) if k in color_keys else repr(v)
                kw_s = (', ' + ', '.join(f'{k}={val}' for k, val in mapped.items())) if mapped else ''
                lines.append(f'        vfx.cinema_transition(d, {tk!r}, {tr_q}, lambda: {next_fn}(d, shot, t, 0.0){kw_s})')
            else:
                edge_kw = f', edge={_color_expr(tr["edge"])}' if tr.get('edge') else ''
                rev_kw = f', reverse={bool(tr["reverse"])!r}' if tr.get('reverse') else ''
                lines.append(f'        fx.transition(d, {tk!r}, {tr_q}, lambda: {next_fn}(d, shot, t, 0.0){rev_kw}{edge_kw})')

    cam_entries = ', '.join(f"{info['id']!r}: [{info['fn']}]" for info in timeline_meta)
    lines.extend([
        '',
        f'CAMERAS = {{{cam_entries}}}',
        '',
        *(['@grade.smooth_draw'] if smooth else []),
        'def draw(d, _, shot, i):',
        '    t = (shot["start"] + i) / FPS',
        '    q = i / max(1, shot["frames"] - 1)',
    ])

    look = spec.get('look') or {}
    gw = look.get('gate_weave')
    if gw and not smooth:
        if isinstance(gw, dict):
            gkw = ', '.join(f'{k}={v!r}' for k, v in gw.items())
            lines.append(f'    with grade.gate_weave(d, t, {gkw}):')
        else:
            lines.append('    with grade.gate_weave(d, t):')
        lines.append('        CAMERAS[shot["kind"]][0](d, shot, t, q)')
    else:
        lines.append('    CAMERAS[shot["kind"]][0](d, shot, t, q)')

    if mods['grade'] and any(k in look for k in ('preset', 'stock', 'misreg', 'halation', 'halftone', 'boil_fps', 'act_presets')):
        fkw = []
        if 'act_presets' in look and isinstance(look['act_presets'], list) and len(look['act_presets']) == 3:
            p1, p2, p3 = look['act_presets']
            t_mid = round(total_seconds * 0.5, 4)
            t_end = round(max(0.1, total_seconds), 4)
            lines.append(
                f'    _gp = grade.grade_lerp({p1!r}, {p2!r}, clamp(t / {max(0.01, t_mid)!r})) '
                f'if t < {t_mid!r} else grade.grade_lerp({p2!r}, {p3!r}, clamp((t - {t_mid!r}) / {max(0.01, t_end - t_mid)!r}))'
            )
            fkw.append('preset=_gp')
        elif 'preset' in look:
            fkw.append(f'preset={look["preset"]!r}')
        if 'stock' in look:
            fkw.append(f'stock={look["stock"]!r}')
        if 'grain' in look and isinstance(look['grain'], (int, float)) and not isinstance(look['grain'], bool):
            fkw.append(f'grain={float(look["grain"])!r}')
        if 'vignette' in look:
            fkw.append(f'vignette={float(look["vignette"])!r}')
        if 'misreg' in look:
            mr = look['misreg']
            fkw.append(f'misreg={tuple(mr) if isinstance(mr, list) else float(mr)!r}')
        if 'halation' in look:
            fkw.append(f'halation_strength={float(look["halation"])!r}')
        if 'halftone' in look:
            fkw.append(f'halftone_alpha={float(look["halftone"])!r}')
        if 'boil_fps' in look and not smooth:
            fkw.append(f'boil_fps={float(look["boil_fps"])!r}')
        lines.append(f'    grade.printshop_finish(d, t, {", ".join(fkw)})')
    elif look.get('grain', True):
        lines.append('    finish(d)')

    film_py = '\n'.join(lines) + '\n'

    # Compile mix.json from top-level audio + shot-relative audio cues (with J-cut/L-cut resolution).
    audio_cfg = spec.get('audio') or {}
    mix_dict: dict = {
        'narration': list(voice_cfg.get('narration') or []),
        'events': [],
    }
    if 'target' in voice_cfg:
        mix_dict['voice_target'] = voice_cfg['target']
    if 'continuous_gain' in voice_cfg:
        mix_dict['continuous_gain'] = float(voice_cfg['continuous_gain'])
    if 'voice_fx' in voice_cfg and voice_cfg['voice_fx']:
        mix_dict['voice_fx'] = copy.deepcopy(voice_cfg['voice_fx'])
    if 'duck' in audio_cfg and audio_cfg['duck']:
        mix_dict['duck'] = copy.deepcopy(audio_cfg['duck'])

    swells: list = list(audio_cfg.get('swells') or [])

    # Score block -> silence-split score events.
    score_cfg = audio_cfg.get('score')
    if isinstance(score_cfg, dict) and score_cfg.get('file'):
        sfile = str(score_cfg['file'])
        sdur = score_cfg.get('duration') or _audio_duration(sfile, project_dir) or total_seconds
        qwins = score_cfg.get('quiet', score_cfg.get('quiet_windows', ()))
        mix_dict['events'].extend(split_score_events(
            sfile, float(sdur), total_seconds,
            quiet_windows=qwins,
            db=float(score_cfg.get('db', -17.0)),
            fade_in=float(score_cfg.get('fade_in', 1.2)),
            fade_out=float(score_cfg.get('fade_out', 1.8)),
            post_reveal_db=score_cfg.get('post_reveal_db'),
        ))
        if score_cfg.get('swells'):
            swells.extend(score_cfg['swells'])

    # Room-tone continuity bed.
    rt_cfg = audio_cfg.get('room_tone')
    if isinstance(rt_cfg, dict) and rt_cfg.get('file'):
        rfile = str(rt_cfg['file'])
        rdur = rt_cfg.get('duration') or _audio_duration(rfile, project_dir)
        mix_dict['events'].extend(room_tone_bed(
            rfile, total_seconds,
            db=float(rt_cfg.get('db', -34.0)),
            bus=str(rt_cfg.get('bus', 'air')),
            crossfade=float(rt_cfg.get('crossfade', 1.5)),
            src_duration=rdur,
        ))

    # Global extra events.
    for ev in audio_cfg.get('events') or []:
        mix_dict['events'].append(copy.deepcopy(ev))

    # Shot-relative audio cues (with automatic J-cut / L-cut & stereo pan-sweep compilation).
    for info in timeline_meta:
        sh = info['shot']
        for cue in sh.get('audio') or []:
            c = copy.deepcopy(cue)
            fname = str(c.pop('file'))
            src_dur = _audio_duration(fname, project_dir)
            j_lead = c.pop('j_cut', None)
            l_tail = c.pop('l_cut', None)
            local_at = float(c.pop('at', 0.0))

            # Normalize pan: [pan_from, pan_to] -> pan + pan_to.
            if 'pan' in c and isinstance(c['pan'], (list, tuple)) and len(c['pan']) == 2:
                c['pan_to'] = float(c['pan'][1])
                c['pan'] = float(c['pan'][0])

            if j_lead is not None:
                want_dur = c.pop('duration', info['dur'] + float(j_lead))
                if src_dur is not None:
                    want_dur = min(float(want_dur), max(0.05, src_dur - 0.002))
                ev = j_cut(
                    fname, info['start_s'], lead=float(j_lead),
                    duration=want_dur if 'trim' not in c else None,
                    db=float(c.pop('db', -20.0)),
                    bus=str(c.pop('bus', 'air')),
                    fade=tuple(c.pop('fade', (0.45, 0.6))),
                    **c,
                )
            elif l_tail is not None:
                ev = l_cut(
                    fname, info['end_s'], start=info['start_s'] + local_at,
                    tail=float(l_tail),
                    db=float(c.pop('db', -20.0)),
                    bus=str(c.pop('bus', 'air')),
                    fade=tuple(c.pop('fade', (0.25, 0.85))),
                    src_duration=src_dur,
                    **c,
                )
            else:
                ev = {'file': fname, 'at': round(max(0.0, info['start_s'] + local_at), 4), 'db': float(c.pop('db', -20.0))}
                if 'bus' in c:
                    ev['bus'] = str(c.pop('bus'))
                ev.update(c)
                if 'trim' in ev and src_dur is not None:
                    t0, t1 = float(ev['trim'][0]), min(float(ev['trim'][1]), max(0.05, src_dur - 0.002))
                    if t1 > t0:
                        ev['trim'] = [round(t0, 4), round(t1, 4)]
            mix_dict['events'].append(ev)

    if swells:
        mix_dict['swells'] = swells

    manifest = {
        'schema': SCHEMA_VERSION,
        'title': title,
        'fps': fps,
        'shots': len(timeline_meta),
        'frames': total_frames,
        'seconds': round(total_seconds, 4),
        'plates': sorted({p for info in timeline_meta for p in info['plates']}),
        'events': len(mix_dict['events']),
        'film_lines': len(film_py.splitlines()),
        'film_bytes': len(film_py.encode('utf-8')),
    }
    if 'target' in voice_cfg:
        manifest['shot_starts'] = {info['id']: info['start_s'] for info in timeline_meta}
    return film_py, mix_dict, manifest


def compile_project(spec_path: Path | str, project_dir: Path | None = None, *,
                    write_mix: bool = True, keep_narration: bool = True) -> dict:
    """Read story.json, compile deterministically, and write clean film.py + mix.json atomically."""
    sp = Path(spec_path).resolve()
    proj = Path(project_dir).resolve() if project_dir else sp.parent
    raw_text = sp.read_text(encoding='utf-8')
    spec = json.loads(raw_text)

    if keep_narration:
        spec = _voice_spec(spec, proj)
    film_py, mix_dict, manifest = compile_spec(spec, project_dir=proj)

    # Preserve aligned narration from existing mix.json when story.json omits audio.voice.
    mix_path = proj / 'mix.json'
    if write_mix and keep_narration and not mix_dict.get('narration') and mix_path.is_file():
        try:
            existing = load(mix_path)
            if existing.get('narration'):
                mix_dict['narration'] = existing['narration']
                if 'continuous_gain' in existing:
                    mix_dict['continuous_gain'] = existing['continuous_gain']
        except Exception:
            pass

    _atomic_write(proj / 'film.py', film_py)
    mix_text = json.dumps(mix_dict, indent=2, ensure_ascii=False) + '\n'
    if write_mix:
        _atomic_write(mix_path, mix_text)

    spec_bytes = len(raw_text.encode('utf-8'))
    out_bytes = len(film_py.encode('utf-8')) + (len(mix_text.encode('utf-8')) if write_mix else 0)
    manifest.update({
        'spec': str(sp),
        'project': str(proj),
        'spec_lines': len(raw_text.splitlines()),
        'spec_bytes': spec_bytes,
        'output_bytes': out_bytes,
        'token_ratio': round(spec_bytes / max(1, out_bytes), 3),
        'token_reduction_pct': round((1.0 - spec_bytes / max(1, out_bytes)) * 100.0, 1),
    })
    return manifest


# ---------------------------------------------------------------------------
# 5. Surgical Shot-Level Declarative Patching (story.json AND mix.json)
# ---------------------------------------------------------------------------

_PATH_TOKEN_RE = re.compile(r'([^.\[\]]+)|\[(\d+)\]')


def _parse_val(raw: str):
    s = raw.strip()
    try:
        return json.loads(s)
    except ValueError:
        return s


def _set_path(obj, path: str, value) -> None:
    tokens = []
    for m in _PATH_TOKEN_RE.finditer(path.strip()):
        tokens.append(int(m.group(2)) if m.group(2) is not None else m.group(1))
    if not tokens:
        raise ValueError(f'Empty patch path: {path!r}')
    cur = obj
    for tok, nxt in zip(tokens[:-1], tokens[1:]):
        if isinstance(tok, int):
            if not isinstance(cur, list) or not (0 <= tok < len(cur)):
                raise IndexError(f'List index {tok} out of range in path {path!r}')
            cur = cur[tok]
        else:
            if not isinstance(cur, dict):
                raise TypeError(f'Cannot traverse key {tok!r} into {type(cur).__name__} in {path!r}')
            if tok not in cur or cur[tok] is None:
                cur[tok] = [] if isinstance(nxt, int) else {}
            cur = cur[tok]
    last = tokens[-1]
    if isinstance(last, int):
        if not isinstance(cur, list) or not (0 <= last < len(cur)):
            raise IndexError(f'List index {last} out of range in path {path!r}')
        cur[last] = value
    else:
        if not isinstance(cur, dict):
            raise TypeError(f'Cannot set key {last!r} on {type(cur).__name__} in {path!r}')
        cur[last] = value


def _deep_merge(target: dict, patch: dict) -> dict:
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(target.get(k), dict):
            _deep_merge(target[k], v)
        else:
            target[k] = copy.deepcopy(v)
    return target


def patch_mix(mix_path: Path | str, *, sets: list[str] | tuple[str, ...] = (),
              patch_json: dict | None = None, add_event: dict | None = None,
              delete_event: int | None = None, validate: bool = True) -> dict:
    """Surgically patch mix.json cues on imperative projects without a story.json."""
    mp = Path(mix_path).resolve()
    cfg = load(mp)
    updated = copy.deepcopy(cfg)

    for assign in sets:
        if '=' not in assign:
            raise ValueError(f'Expected key=value in --set, got {assign!r}')
        k, v = assign.split('=', 1)
        _set_path(updated, k.strip(), _parse_val(v))

    if patch_json:
        _deep_merge(updated, patch_json)
    if add_event:
        updated.setdefault('events', []).append(copy.deepcopy(add_event))
    if delete_event is not None:
        evs = updated.get('events', [])
        if not (0 <= int(delete_event) < len(evs)):
            raise IndexError(f'Event index {delete_event} out of range (0..{len(evs) - 1})')
        evs.pop(int(delete_event))

    # Validate before atomic replace so broken audio never lands on disk.
    if validate:
        backup = mp.read_text(encoding='utf-8')
        try:
            _atomic_write(mp, json.dumps(updated, indent=2, ensure_ascii=False) + '\n')
            res = validate_audio(mp.parent)
            if not res['ok']:
                _atomic_write(mp, backup)
                raise ValueError('Patched mix.json failed validation: ' + '; '.join(res['errors']))
        except Exception:
            _atomic_write(mp, backup)
            raise
    else:
        _atomic_write(mp, json.dumps(updated, indent=2, ensure_ascii=False) + '\n')

    return {
        'ok': True,
        'target': 'mix.json',
        'path': str(mp),
        'events': len(updated.get('events', [])),
        'sets_applied': list(sets),
    }


def format_story_json(spec: dict, max_inline: int = 145) -> str:
    """Format story.json cleanly: structured at shot level, compact 1-line leaf layers/cues/keyframes."""
    def _dump(obj, depth: int = 0) -> str:
        compact = json.dumps(obj, ensure_ascii=False, separators=(', ', ': '))
        if depth >= 3 or (depth >= 1 and len(compact) <= max_inline):
            return compact
        pad = '  ' * depth
        child = '  ' * (depth + 1)
        if isinstance(obj, dict):
            if not obj:
                return '{}'
            items = [f'{child}{json.dumps(k, ensure_ascii=False)}: {_dump(v, depth + 1)}' for k, v in obj.items()]
            return '{\n' + ',\n'.join(items) + f'\n{pad}}}'
        if isinstance(obj, list):
            if not obj:
                return '[]'
            items = [f'{child}{_dump(v, depth + 1)}' for v in obj]
            return '[\n' + ',\n'.join(items) + f'\n{pad}]'
        return compact

    return _dump(spec, 0) + '\n'


def patch_spec(spec_path: Path | str, *, shot_id: str | None = None,
               sets: list[str] | tuple[str, ...] = (), patch_json: dict | None = None,
               insert_after: str | None = None, delete_shot: str | None = None,
               recompile: bool = True, project_dir: Path | None = None,
               write_mix: bool = True) -> dict:
    """Surgically patch a single shot (or film-level fields) in story.json, validate, and recompile.

    If `spec_path` is a project folder without `story.json` (or points to `mix.json`), falls back
    cleanly to `patch_mix()` for imperative v4/v5 projects.
    """
    p = Path(spec_path).resolve()
    if p.is_dir():
        proj = p
        if (p / 'story.json').is_file():
            sp = p / 'story.json'
        elif (p / 'mix.json').is_file():
            return patch_mix(p / 'mix.json', sets=sets, patch_json=patch_json)
        else:
            raise FileNotFoundError(f'Neither story.json nor mix.json found in {p}')
    elif p.name == 'mix.json':
        return patch_mix(p, sets=sets, patch_json=patch_json)
    else:
        sp = p
        proj = Path(project_dir).resolve() if project_dir else sp.parent

    spec = load(sp)
    updated = copy.deepcopy(spec)
    shots = updated.get('shots') or []
    changed_shots: list[str] = []

    if delete_shot is not None:
        before = len(shots)
        updated['shots'] = [s for s in shots if s.get('id') != delete_shot]
        if len(updated['shots']) == before:
            raise KeyError(f'Shot {delete_shot!r} not found in {sp}')
        changed_shots.append(f'deleted:{delete_shot}')
    elif insert_after is not None:
        if not isinstance(patch_json, dict) or not patch_json.get('id'):
            raise ValueError('insert_after requires patch_json with a new shot object containing "id"')
        pos = next((i for i, s in enumerate(shots) if s.get('id') == insert_after), None)
        if pos is None:
            raise KeyError(f'insert_after target shot {insert_after!r} not found')
        shots.insert(pos + 1, copy.deepcopy(patch_json))
        changed_shots.append(f'inserted:{patch_json["id"]}')
    else:
        target = updated
        if shot_id is not None:
            target = next((s for s in shots if s.get('id') == shot_id), None)
            if target is None:
                raise KeyError(f'Shot {shot_id!r} not found; available: {[s.get("id") for s in shots]}')
            changed_shots.append(shot_id)
        for assign in sets:
            if '=' not in assign:
                raise ValueError(f'Expected key=value in --set, got {assign!r}')
            k, v = assign.split('=', 1)
            _set_path(target, k.strip(), _parse_val(v))
        if patch_json:
            _deep_merge(target, patch_json)

    # Validate before touching disk.
    check_res = validate_spec(_voice_spec(updated, proj), project_dir=proj)
    if not check_res['ok']:
        raise ValueError('Patched story.json failed validation: ' + '; '.join(check_res['errors']))

    _atomic_write(sp, format_story_json(updated))

    report: dict = {
        'ok': True,
        'target': 'story.json',
        'spec': str(sp),
        'changed_shots': changed_shots,
        'sets_applied': list(sets),
    }
    if recompile:
        report['compile'] = compile_project(sp, proj, write_mix=write_mix)
    return report


def scaffold_spec(title: str, *, seconds: float = 18.0, palette: str = 'mesa', shots: int = 3) -> dict:
    """Create a compact starter red-thread/6 story.json template ready to compile and customize."""
    n = max(2, int(shots))
    sec_per = round(float(seconds) / n, 2)
    shot_list = []
    for i in range(n):
        if i == 0:
            shot_list.append({
                'id': 'opening', 'dur': sec_per, 'palette': palette, 'bg': 'paper->highlight',
                'cam': 'dolly_in',
                'layers': [['hills', 'sky', 580, 65, 2], ['title', title, 'STUDIO 6']],
                'tr': 'pages:0.6:signal',
            })
        elif i == n - 1:
            shot_list.append({
                'id': 'closing', 'dur': sec_per, 'palette': palette, 'bg': 'ink', 'cam': 'static',
                'layers': [['closing', title, 'RED THREAD STUDIO 6']],
            })
        else:
            shot_list.append({
                'id': f'beat_{i}', 'dur': sec_per,
                'palette': 'marine' if palette != 'marine' else 'mesa',
                'bg': 'ink->shadow', 'cam': 'dolly_breath',
                'layers': ['light_shafts', ['counter', 1, 10, 'tr']],
            })
    return {
        'schema': SCHEMA_VERSION,
        'title': title,
        'fps': FPS,
        'palette': palette,
        'look': {'grain': True},
        'shots': shot_list,
    }


# ---------------------------------------------------------------------------
# 6. CLI Integration (`direct.py compose` and `direct.py patch`)
# ---------------------------------------------------------------------------

def _cmd_compose(args) -> None:
    proj = args.project.resolve()
    spec_path = args.spec.resolve() if args.spec else (proj / 'story.json')
    if args.init:
        spec = scaffold_spec(args.title or proj.name.upper(), seconds=args.seconds, palette=args.palette)
        _atomic_write(spec_path, format_story_json(spec))
    if args.check_only:
        res = validate_spec(_voice_spec(load(spec_path), proj), project_dir=proj)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        if not res['ok']:
            raise SystemExit(1)
        return
    report = compile_project(spec_path, proj, write_mix=not args.no_mix)
    print(json.dumps(report, indent=2, ensure_ascii=False))


def _cmd_patch(args) -> None:
    proj = args.project.resolve()
    patch_obj = json.loads(args.patch_json) if args.patch_json else None
    add_ev = json.loads(args.add_event) if args.add_event else None
    if args.target == 'mix' or (args.target == 'auto' and not (proj / 'story.json').is_file()):
        report = patch_mix(
            proj / 'mix.json',
            sets=args.sets or (),
            patch_json=patch_obj,
            add_event=add_ev,
            delete_event=args.delete_event,
        )
    else:
        spec_path = args.spec.resolve() if args.spec else (proj / 'story.json')
        report = patch_spec(
            spec_path,
            shot_id=args.shot,
            sets=args.sets or (),
            patch_json=patch_obj,
            insert_after=args.insert_after,
            delete_shot=args.delete_shot,
            recompile=not args.no_compile,
            project_dir=proj,
            write_mix=not args.no_mix,
        )
    print(json.dumps(report, indent=2, ensure_ascii=False))


def cmdline(cmd) -> None:
    """Register `compose` and `patch` subcommands onto direct.py's ArgumentParser."""
    comp = cmd.add_parser('compose', help='Compile compact story.json into editable film.py + mix.json')
    comp.add_argument('--project', type=Path, default=ASSETS)
    comp.add_argument('--spec', type=Path, help='Optional path to story.json (default: <project>/story.json)')
    comp.add_argument('--check-only', action='store_true', help='Validate story.json without writing film.py')
    comp.add_argument('--no-mix', action='store_true', help='Compile film.py only; do not overwrite mix.json')
    comp.add_argument('--init', action='store_true', help='Scaffold a starter story.json before compiling')
    comp.add_argument('--title', help='Title when scaffolding with --init')
    comp.add_argument('--seconds', type=float, default=18.0, help='Duration when scaffolding with --init')
    comp.add_argument('--palette', choices=list(PALETTES), default='mesa')
    comp.set_defaults(dispatch=_cmd_compose)

    pt = cmd.add_parser('patch', help='Surgically patch one shot in story.json (or mix.json) and recompile')
    pt.add_argument('--project', type=Path, required=True)
    pt.add_argument('--spec', type=Path, help='Optional path to story.json')
    pt.add_argument('--target', choices=['auto', 'story', 'mix'], default='auto')
    pt.add_argument('--shot', help='Shot id to patch inside story.json')
    pt.add_argument('--set', dest='sets', action='append', help='Path assignment e.g. layers[1].y=520')
    pt.add_argument('--json', dest='patch_json', help='JSON object to deep-merge into shot/spec/mix')
    pt.add_argument('--insert-after', help='Insert the --json shot object after this shot id')
    pt.add_argument('--delete-shot', help='Delete a shot by id from story.json')
    pt.add_argument('--add-event', help='JSON event dict to append when patching mix.json')
    pt.add_argument('--delete-event', type=int, help='Event index to delete when patching mix.json')
    pt.add_argument('--no-compile', action='store_true', help='Update story.json only; skip recompiling film.py')
    pt.add_argument('--no-mix', action='store_true', help='Do not overwrite mix.json when recompiling')
    pt.set_defaults(dispatch=_cmd_patch)
