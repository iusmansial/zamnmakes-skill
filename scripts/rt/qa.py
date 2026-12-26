"""Deterministic pre-vision QA telemetry: alpha halos, eyeline occlusion, contrast, 3-act arc, save-stack & pacing."""
from __future__ import annotations

import ast
import json
import time
from fnmatch import fnmatch
from pathlib import Path

import numpy as np
import skia as sk

from .core import ASSETS, FPS, ROOT, load
from .diorama import SAFE_FRAME
from .draw import Stage
from .isolate import _clean_corner_watermark
from .picture import episode, frame_height
from .pipeline import union_transition_deps, validate_project

_FG_PATTERNS = ('fg_*', 'fg-*', '*frame*', '*gate*', '*doorway*', '*window*')
ALL_CHECKS = ('preflight', 'plates', 'eyeline', 'frames', 'pacing')


def _load_rgba(path: Path) -> np.ndarray:
    im = sk.Image.open(str(path))
    if im is None:
        raise ValueError(f'Unreadable image: {path}')
    return im.toarray(colorType=sk.kRGBA_8888_ColorType, alphaType=sk.kUnpremul_AlphaType)


def _issue(sev: str, code: str, target: str, detail: str, fix: str) -> dict:
    return {'sev': sev, 'code': code, 'target': target, 'detail': detail, 'fix': fix}


def _detect_fg_plates_from_ast(film_path: Path) -> set[str]:
    """Identify plates passed to cam.frame(...) or p_cut(..., z>=1.3 / Z_FORE)."""
    found: set[str] = set()
    if not film_path.is_file():
        return found
    try:
        tree = ast.parse(film_path.read_text(encoding='utf-8'))
    except Exception:
        return found
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else (
            node.func.id if isinstance(node.func, ast.Name) else None
        )
        if name == 'frame':
            if len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, str):
                found.add(node.args[1].value)
        elif name in ('p_cut', 'cut'):
            plate_idx = 2 if name == 'p_cut' else 1
            plate_name = None
            if len(node.args) > plate_idx and isinstance(node.args[plate_idx], ast.Constant) and isinstance(node.args[plate_idx].value, str):
                plate_name = node.args[plate_idx].value
            is_fg_z = False
            for kw in node.keywords:
                if kw.arg == 'z':
                    if isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, (int, float)) and kw.value.value >= 1.3:
                        is_fg_z = True
                    elif isinstance(kw.value, ast.Name) and kw.value.id in ('Z_FORE',):
                        is_fg_z = True
                    elif isinstance(kw.value, ast.Attribute) and kw.value.attr in ('Z_FORE',):
                        is_fg_z = True
            if plate_name and is_fg_z:
                found.add(plate_name)
    return found


def audit_plates(
    folder: Path | str,
    *,
    halo_luma: int = 244,
    max_halo_ratio: float = 0.015,
    watermark_corner_frac: float = 0.11,
    plate_names: list[str] | set[str] | None = None,
) -> dict:
    """Audit plate PNGs for unisolated white boxes, alpha halos, corner watermarks, and resolution."""
    folder = Path(folder).resolve()
    plates_dir = folder / 'plates'
    issues: list[dict] = []
    checked = 0
    passed = 0

    if not plates_dir.is_dir():
        return {'checked': 0, 'passed': 0, 'issues': []}

    paths = sorted(plates_dir.glob('*.png'))
    if plate_names is not None:
        allow = set(plate_names)
        paths = [p for p in paths if p.stem in allow]

    for p in paths:
        checked += 1
        plate_ok = True
        try:
            arr = _load_rgba(p)
        except Exception as exc:
            issues.append(_issue('fail', 'PLATE_READ', p.stem, str(exc), 're-save valid RGBA PNG'))
            continue

        h, w = arr.shape[:2]
        rgb = arr[:, :, :3]
        alpha = arr[:, :, 3]
        total = max(1, h * w)
        transp_ratio = float((alpha < 16).mean())

        # 1. Unisolated solid #FFFFFF backdrop box check
        corners_a = [int(alpha[0, 0]), int(alpha[0, w - 1]), int(alpha[h - 1, 0]), int(alpha[h - 1, w - 1])]
        corners_min = [
            int(rgb[0, 0].min()), int(rgb[0, w - 1].min()),
            int(rgb[h - 1, 0].min()), int(rgb[h - 1, w - 1].min()),
        ]
        if transp_ratio < 0.01 and all(a > 240 for a in corners_a) and all(c >= 242 for c in corners_min):
            issues.append(_issue(
                'fail', 'WHITE_BOX', p.stem,
                'opaque #FFFFFF corners (unisolated)',
                f'run direct.py isolate plates/{p.name} plates/{p.name}',
            ))
            plate_ok = False

        # 2. Pure-white semi-transparent alpha halo check (distinguishes pure white fringe from warm ivory sticker borders)
        semi = (alpha > 8) & (alpha < 245)
        semi_count = int(semi.sum())
        if semi_count > 32 and transp_ratio > 0.02:
            min_ch = rgb.min(axis=2)
            max_ch = rgb.max(axis=2)
            bright_neutral = semi & (min_ch >= halo_luma) & ((max_ch - min_ch) <= 14)
            halo_px = int(bright_neutral.sum())
            halo_of_semi = halo_px / semi_count
            halo_of_img = halo_px / total
            if halo_of_img > max_halo_ratio or (halo_of_semi > 0.42 and halo_px > 220):
                issues.append(_issue(
                    'warn', 'ALPHA_HALO', p.stem,
                    f'{halo_px}px bright fringe ({halo_of_semi:.0%} of rim)',
                    're-run isolate with --tolerance 32 --feather 1.0',
                ))
                plate_ok = False

        # 3. Stray floating bottom-right corner watermark island
        if transp_ratio > 0.05 and h >= 64 and w >= 64:
            fg_mask = alpha >= 16
            _, wm_found = _clean_corner_watermark(fg_mask, corner_frac=watermark_corner_frac)
            if wm_found:
                issues.append(_issue(
                    'warn', 'CORNER_WM', p.stem,
                    'isolated bottom-right corner mark',
                    're-run direct.py isolate (watermark cleanup enabled)',
                ))
                plate_ok = False

        # 4. Resolution sanity
        if min(w, h) < 96:
            issues.append(_issue('warn', 'LOW_RES', p.stem, f'{w}x{h}px (<96)', 'regenerate at >=512px'))
            plate_ok = False
        elif max(w, h) > 4096:
            issues.append(_issue('warn', 'OVERSIZED', p.stem, f'{w}x{h}px (>4096)', 'downscale to <=2048px'))
            plate_ok = False

        if plate_ok:
            passed += 1

    return {'checked': checked, 'passed': passed, 'issues': issues}


def audit_eyeline(folder: Path | str, mod=None, *, max_occlusion: float = 0.18) -> dict:
    """Check foreground framing plates against SAFE_FRAME top_fg_max_y (215) and central eyeline band (250..430)."""
    folder = Path(folder).resolve()
    plates_dir = folder / 'plates'
    issues: list[dict] = []
    checked = 0
    passed = 0

    if not plates_dir.is_dir():
        return {'checked': 0, 'passed': 0, 'issues': []}

    fg_ast = _detect_fg_plates_from_ast(folder / 'film.py')
    top_fg_max = SAFE_FRAME['top_fg_max_y']
    eye_top, eye_bot = SAFE_FRAME['eyeline_band']
    hx0, _, hx1, _ = SAFE_FRAME['hero_window']

    for p in sorted(plates_dir.glob('*.png')):
        stem_l = p.stem.lower()
        is_fg = (p.stem in fg_ast) or any(fnmatch(stem_l, pat) for pat in _FG_PATTERNS)
        if not is_fg:
            continue
        checked += 1
        try:
            arr = _load_rgba(p)
        except Exception:
            continue
        h, w = arr.shape[:2]
        alpha = arr[:, :, 3]
        # Map stage SAFE_FRAME coords (1600x900) onto plate dimensions.
        x0 = max(0, int(round(w * hx0 / 1600.0)))
        x1 = min(w, int(round(w * hx1 / 1600.0)))
        y_eye0 = max(0, int(round(h * eye_top / 900.0)))
        y_eye1 = min(h, int(round(h * eye_bot / 900.0)))
        if x1 <= x0 or y_eye1 <= y_eye0:
            passed += 1
            continue

        eye_zone = alpha[y_eye0:y_eye1, x0:x1] > 128
        occ = float(eye_zone.mean())

        # Measure deepest top-connected overhang inside the central hero x-span.
        top_zone = alpha[:y_eye1, x0:x1] > 128
        row_dense = top_zone.mean(axis=1) > 0.12
        intrusion_y = 0
        if row_dense.any() and row_dense[0]:
            for r_idx, flag in enumerate(row_dense):
                if flag:
                    intrusion_y = int(round((r_idx + 1) * 900.0 / h))
                else:
                    break

        if occ > max_occlusion:
            issues.append(_issue(
                'fail', 'EYELINE_OCCLUDE', p.stem,
                f'{occ:.0%} central eyeline occluded' + (f' (top reaches y={intrusion_y})' if intrusion_y > top_fg_max else ''),
                'widen open center or raise top elements above y=215 (safe_top_prop_y)',
            ))
        elif intrusion_y > top_fg_max or occ > 0.08:
            issues.append(_issue(
                'warn', 'EYELINE_TIGHT', p.stem,
                f'{occ:.0%} eyeline overlap, top overhang y={intrusion_y} (limit {top_fg_max})',
                'keep top hanging FG props <= y=215',
            ))
        else:
            passed += 1

    return {'checked': checked, 'passed': passed, 'issues': issues}


def audit_frames(
    mod,
    folder: Path | str,
    *,
    width: int = 320,
    shot_filter: list[str] | set[str] | None = None,
    shots: list[dict] | None = None,
) -> dict:
    """Sample start/mid/end frames per shot at low res to verify save-stack, motion, contrast & 3-act color arc."""
    folder = Path(folder).resolve()
    if shots is None:
        shots, _, _ = union_transition_deps(mod, folder)
    total_frames = sum(s['frames'] for s in shots)
    total_s = total_frames / FPS
    has_srt = (folder / 'voice' / 'captions.srt').is_file()

    allow = set(shot_filter) if shot_filter else None
    target_shots = [s for s in shots if allow is None or s['kind'] in allow]

    stage = Stage(width, frame_height(mod, width))
    issues: list[dict] = []
    passed = 0
    sampled = 0
    act_samples: dict[str, list[tuple[float, float]]] = {'a1': [], 'a2': [], 'a3': []}

    sub_row = max(1, int(round(stage.h * SAFE_FRAME['subtitle_y'] / 900.0)))

    for s in target_shots:
        kind = s['kind']
        n_f = s['frames']
        stage.plates = set(s['art'])
        f_lo = min(n_f - 1, max(0, round((n_f - 1) * 0.15)))
        f_mid = min(n_f - 1, max(0, round((n_f - 1) * 0.50)))
        f_hi = min(n_f - 1, max(0, round((n_f - 1) * 0.85)))
        f_tr = min(n_f - 1, max(0, round((n_f - 1) * 0.94)))

        shot_ok = True
        captures: dict[int, np.ndarray] = {}

        for local_i in (f_lo, f_mid, f_hi, f_tr):
            if local_i in captures:
                continue
            sampled += 1
            base_saves = stage.c.getSaveCount()
            try:
                mod.draw(stage, None, s, local_i)
            except Exception as exc:
                issues.append(_issue(
                    'fail', 'RENDER_ERR', kind,
                    f'frame {local_i}: {type(exc).__name__}: {str(exc)[:60]}',
                    'fix camera draw() error before board/render',
                ))
                shot_ok = False
                break
            after_saves = stage.c.getSaveCount()
            if after_saves != base_saves:
                issues.append(_issue(
                    'fail', 'SAVE_LEAK', kind,
                    f'Skia saveCount {base_saves}->{after_saves} at local frame {local_i}',
                    'wrap canvas save/saveLayer in try/finally: restore()',
                ))
                while stage.c.getSaveCount() > base_saves:
                    stage.c.restore()
                shot_ok = False
            captures[local_i] = stage.pix[:, :, :3].copy()  # BGRA -> BGR

        if f_mid not in captures:
            continue

        bgr = captures[f_mid].astype(np.float32)
        b, g, r = bgr[:, :, 0], bgr[:, :, 1], bgr[:, :, 2]
        luma = 0.2126 * r + 0.7152 * g + 0.0722 * b
        mid_t = (s['start'] + f_mid) / FPS

        # 1. Dead / blank frame check (skip intentional <0.45s fade-in/out bookends)
        std_rgb = float(bgr.std())
        mean_luma = float(luma.mean())
        at_bookend = (mid_t < 0.45) or (total_s - mid_t < 0.45)
        if std_rgb < 2.0 and not at_bookend:
            issues.append(_issue(
                'fail', 'DEAD_FRAME', kind,
                f'blank/uniform frame at {mid_t:.2f}s (std={std_rgb:.1f}, luma={mean_luma:.0f})',
                'ensure shot paints active art/camera at midpoint',
            ))
            shot_ok = False

        # 2. Frozen / static shot check for shots >= 1.5 s
        if n_f >= 45 and f_lo in captures and f_hi in captures and f_hi > f_lo:
            mae = float(np.abs(captures[f_hi].astype(np.float32) - captures[f_lo].astype(np.float32)).mean())
            if mae < 0.55:
                issues.append(_issue(
                    'warn', 'STATIC_SHOT', kind,
                    f'MAE={mae:.2f} across {n_f / FPS:.1f}s (no visible motion)',
                    'add subtle DioramaCam dolly, atmosphere, or prop motion',
                ))
                shot_ok = False

        # 3. Contrast & subtitle band check (1st-99th percentile respects Swiss negative-space cards)
        p01, p99 = float(np.percentile(luma, 1)), float(np.percentile(luma, 99))
        if (p99 - p01) < 36.0 and std_rgb >= 2.0:
            issues.append(_issue(
                'warn', 'LOW_CONTRAST', kind,
                f'dynamic range {p99 - p01:.0f} at {mid_t:.2f}s',
                'increase ink/paper value separation or contrast grade',
            ))
            shot_ok = False

        if has_srt and sub_row < stage.h:
            sub_luma = luma[sub_row:, :]
            if float(sub_luma.mean()) > 215.0 and float(sub_luma.std()) > 55.0:
                issues.append(_issue(
                    'warn', 'SUB_CLUTTER', kind,
                    'bright high-clutter bottom subtitle band',
                    'darken lower third or simplify foreground under y=785',
                ))
                shot_ok = False

        # 4. Track 3-act color warmth & luminance
        warmth = float(((r - b) / 255.0).mean())
        frac = mid_t / max(0.001, total_s)
        bucket = 'a1' if frac < (1.0 / 3.0) else ('a2' if frac < (2.0 / 3.0) else 'a3')
        act_samples[bucket].append((warmth, mean_luma))

        if shot_ok:
            passed += 1

    arc: dict[str, list[float]] = {}
    for k, vals in act_samples.items():
        if vals:
            arc[k] = [round(sum(v[0] for v in vals) / len(vals), 3), round(sum(v[1] for v in vals) / len(vals), 1)]

    # Check 3-act visual temperature arc on full-film checks >= 18s and >= 3 shots.
    if allow is None and len(shots) >= 3 and total_s >= 18.0 and len(arc) >= 2:
        warmths = [v[0] for v in arc.values()]
        lumas = [v[1] for v in arc.values()]
        if (max(warmths) - min(warmths)) < 0.025 and (max(lumas) - min(lumas)) < 12.0:
            issues.append(_issue(
                'warn', 'FLAT_ARC', '3-act',
                f'flat temp/luma across acts ({arc})',
                'shift palette or rt.grade.color_grade preset across acts',
            ))

    return {
        'sampled': sampled,
        'shots': len(target_shots),
        'passed': passed,
        'arc': arc,
        'issues': issues,
    }


def audit_pacing(mod, folder: Path | str, *, shots: list[dict] | None = None) -> dict:
    """Audit shot duration pacing and audio/foley density from mix.json."""
    folder = Path(folder).resolve()
    if shots is None:
        shots, _, _ = union_transition_deps(mod, folder)
    issues: list[dict] = []
    passed = 0
    total_s = sum(s['frames'] for s in shots) / FPS

    for s in shots:
        dur = s['frames'] / FPS
        if dur < 0.35:
            issues.append(_issue('warn', 'FLASH_CUT', s['kind'], f'{dur:.2f}s (<0.35s)', 'extend shot or merge'))
        elif dur > 22.0:
            issues.append(_issue('warn', 'LONG_SHOT', s['kind'], f'{dur:.1f}s (>22s)', 'split beat or add visual turn'))
        else:
            passed += 1

    mix_path = folder / 'mix.json'
    audio_stats = {}
    if mix_path.is_file():
        cfg = load(mix_path)
        evs = cfg.get('events') or []
        nar = cfg.get('narration') or []
        by_bus: dict[str, int] = {}
        for ev in evs:
            b = ev.get('bus', 'fx')
            by_bus[b] = by_bus.get(b, 0) + 1
        spoken = sum(max(0.0, float(hi) - float(lo)) for lo, hi, _ in nar)
        audio_stats = {
            'spoken_ratio': round(spoken / max(0.001, total_s), 2),
            'score': by_bus.get('score', 0),
            'air': by_bus.get('air', 0),
            'fx': by_bus.get('fx', 0),
        }
        if total_s >= 10.0 and by_bus.get('score', 0) == 0 and by_bus.get('air', 0) == 0:
            issues.append(_issue('warn', 'NO_BED', 'mix.json', 'no score or air ambience bed', 'add score or room-tone bed'))
        else:
            passed += 1
        if total_s >= 15.0 and by_bus.get('fx', 0) == 0:
            issues.append(_issue('warn', 'NO_FOLEY', 'mix.json', '0 foley events', 'use direct.py find --kind foley'))
        else:
            passed += 1

    return {'seconds': round(total_s, 2), 'audio': audio_stats, 'passed': passed, 'issues': issues}


def audit_project(
    folder: Path | str,
    *,
    width: int = 320,
    checks: tuple[str, ...] = ALL_CHECKS,
    shot_filter: list[str] | set[str] | None = None,
) -> dict:
    """Run deterministic pre-vision QA telemetry and return compact report dict."""
    t0 = time.perf_counter()
    folder = Path(folder).resolve()
    check_set = set(checks)
    issues: list[dict] = []
    pass_count = 0
    arc: dict = {}

    if 'preflight' in check_set:
        pf = validate_project(folder)
        if pf['ok']:
            pass_count += 1
        for err in pf['errors']:
            issues.append(_issue('fail', 'PREFLIGHT', 'project', err, 'fix error shown by direct.py check'))
        for warn in pf['warnings']:
            issues.append(_issue('warn', 'PREFLIGHT', 'project', warn, 'check project config'))

    mod = None
    shots = None
    if (folder / 'film.py').is_file():
        try:
            mod = episode(folder)
            shots, _, _ = union_transition_deps(mod, folder)
        except Exception as exc:
            if not any(i['code'] == 'PREFLIGHT' for i in issues):
                issues.append(_issue('fail', 'LOAD_ERR', 'film.py', str(exc)[:80], 'fix film.py syntax/SHOTS'))

    if 'plates' in check_set:
        used_plates = None
        if shots is not None:
            allow = set(shot_filter) if shot_filter else None
            used_plates = {a for s in shots if allow is None or s['kind'] in allow for a in s['art']}
        res_p = audit_plates(folder, plate_names=used_plates)
        pass_count += res_p['passed']
        issues.extend(res_p['issues'])

    if 'eyeline' in check_set:
        res_e = audit_eyeline(folder, mod=mod)
        pass_count += res_e['passed']
        issues.extend(res_e['issues'])

    if 'frames' in check_set and mod is not None and shots is not None:
        res_f = audit_frames(mod, folder, width=width, shot_filter=shot_filter, shots=shots)
        pass_count += res_f['passed']
        arc = res_f['arc']
        issues.extend(res_f['issues'])

    if 'pacing' in check_set and mod is not None and shots is not None:
        res_pac = audit_pacing(mod, folder, shots=shots)
        pass_count += res_pac['passed']
        issues.extend(res_pac['issues'])

    n_fail = sum(1 for i in issues if i['sev'] == 'fail')
    n_warn = sum(1 for i in issues if i['sev'] == 'warn')
    score = max(0, 100 - 20 * n_fail - 5 * n_warn)

    return {
        'ok': n_fail == 0,
        'score': score,
        'counts': {'fail': n_fail, 'warn': n_warn, 'pass': pass_count},
        'arc': arc,
        'issues': issues,
        'elapsed_s': round(time.perf_counter() - t0, 2),
    }


def compact_qa_dict(report: dict, *, max_issues: int = 8) -> dict:
    """Compact JSON payload targeting <=150 tokens for low-overhead agent loops."""
    out = {
        'ok': report['ok'],
        'score': report['score'],
        'counts': report['counts'],
        's': report['elapsed_s'],
    }
    if report.get('arc'):
        out['arc'] = report['arc']
    if report['issues']:
        out['issues'] = [
            f"{i['sev'][0].upper()}:{i['code']}@{i['target']}:{i['detail']}"
            for i in report['issues'][:max_issues]
        ]
        if len(report['issues']) > max_issues:
            out['more'] = len(report['issues']) - max_issues
    return out


def format_qa(report: dict, *, verbose: bool = False) -> str:
    """Format QA telemetry in ~40-130 tokens with exact actionable fix hints."""
    c = report['counts']
    status = 'PASS' if report['ok'] else 'FAIL'
    arc_str = ''
    if report.get('arc'):
        parts = [f"{k}=w{v[0]:+.2f}/L{int(round(v[1]))}" for k, v in report['arc'].items()]
        arc_str = ' | arc ' + ' '.join(parts)
    lines = [
        f"QA {status} score={report['score']}/100 (fail={c['fail']} warn={c['warn']} pass={c['pass']}, {report['elapsed_s']:.2f}s){arc_str}"
    ]
    if not report['issues']:
        lines.append('No issues detected. Ready for visual board sign-off.')
        return '\n'.join(lines)
    limit = len(report['issues']) if verbose else 8
    for i in report['issues'][:limit]:
        lines.append(f"- [{i['sev'].upper()}] {i['code']} ({i['target']}): {i['detail']} -> {i['fix']}")
    if len(report['issues']) > limit:
        lines.append(f"... +{len(report['issues']) - limit} more (pass --verbose)")
    return '\n'.join(lines)


def _cmd_qa(args):
    checks = tuple(c.strip() for c in args.checks.split(',') if c.strip()) if args.checks else ALL_CHECKS
    shot_filter = [s.strip() for s in args.shot.split(',') if s.strip()] if args.shot else None
    report = audit_project(args.project, width=args.width, checks=checks, shot_filter=shot_filter)
    if args.json:
        payload = report if args.verbose else compact_qa_dict(report)
        print(json.dumps(payload, ensure_ascii=False, separators=(',', ':')))
    else:
        print(format_qa(report, verbose=args.verbose))
    failed = (not report['ok']) or (args.strict and report['counts']['warn'] > 0)
    if failed:
        raise SystemExit(1)


def cmdline(cmd):
    """Register `direct.py qa` subcommand."""
    q = cmd.add_parser('qa', help='Deterministic pre-vision QA telemetry (<2s, <=150 tok)')
    q.add_argument('--project', type=Path, default=ASSETS)
    q.add_argument('--shot', help='Optional comma-separated shot kind(s) to audit (e.g. Opening,Reveal)')
    q.add_argument('--checks', help=f"Comma-separated subset of: {','.join(ALL_CHECKS)}")
    q.add_argument('--width', type=int, default=320, help='Probe render width (default 320)')
    q.add_argument('--strict', action='store_true', help='Exit non-zero on warnings as well as failures')
    q.add_argument('--json', action='store_true', help='Output compact machine-readable JSON')
    q.add_argument('--verbose', action='store_true', help='Include full unfiltered issue details')
    q.set_defaults(dispatch=_cmd_qa)
