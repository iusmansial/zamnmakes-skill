"""Pure-stdlib fast asset/effect index, live micro-cheatsheets, project inspector, and portable skill packager."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
import tarfile
import tempfile
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from .core import ASSETS, FPS, ROOT, load

CHEAT_TOPICS = (
    'workflow',
    'diorama',
    'cinema',
    'type',
    'grade',
    'vfx',
    'edit',
    'composer',
    'audio',
    'isolate',
    'palettes',
    'qa',
    'cli',
)

_SCORE_USE = {
    'score': 'mystery blackout tension, The Reply (16s)',
    'score-tide': 'child memory, private wonder, gentle acoustic',
    'score-current': 'science, research, technology, mechanism',
    'score-bulletin': 'report, news opening, policy in motion',
    'score-mischief': 'play, playful misdirection, lighthearted',
    'score-lantern': 'change, hopeful ending, breakthrough',
    'score-ink': 'archive, history, ledger, changing era',
    'score-dusk': 'loss, grief, absence, slow reflection',
    'score-fault': 'mystery, unanswered question, mounting tension',
    'score-pond': 'natural, wildlife, landscape, observation',
    'score-relay': 'sport, transport, machinery at speed',
    'score-saffron': 'journey, market, travel, food, warmth',
    'score-strata': 'scale, deep water, space, shift in perspective',
}

_PALETTE_MOOD = {
    'lagoon': 'cool coastal teal warm paper coral accent',
    'mesa': 'warm desert sunset ochre rust plum nostalgia',
    'orchard': 'natural botanical forest green warm cream',
    'violet': 'mystery twilight indigo coral gold night',
    'arctic': 'cold crisp ice science cyan orange contrast',
    'brass': 'archival sepia warm vintage ink patina',
    'afterhours': 'neon midnight electric magenta cyan night',
    'clay': 'earthy terracotta ochre loss muted olive',
    'marine': 'deep ocean navy aqua coral underwater',
    'news': 'editorial report navy vermilion paper crisp',
    'fern': 'green mint signal black and white photographic characters monochrome paper',
    'carbon': 'classic 3-ink black vermilion ivory noir',
    'fig': 'intimate memory plum crimson sage warm dusk',
}

_SYNONYMS = {
    'sfx': ('foley', 'sound', 'impact', 'prop', 'scene'),
    'music': ('score', 'melody', 'track', 'instrumental'),
    'water': ('ocean', 'sea', 'shore', 'wave', 'bubbles', 'caustics', 'rain', 'marine', 'tide', 'deep', 'ripples'),
    'rain': ('water', 'drop', 'p_rain', 'storm', 'wet', 'puddles', 'weather'),
    'door': ('latch', 'door_part', 'hinge', 'open', 'wood', 'curtain', 'portal'),
    'paper': ('page', 'pages', 'book', 'tear', 'origami', 'ledger', 'letter', 'card', 'deckle', 'grain', 'stock'),
    'footstep': ('step', 'walk', 'carpet', 'concrete', 'grass', 'wood', 'snow'),
    'camera': ('diorama', 'dolly', 'rig', 'lens', 'focus', 'shutter', 'viewfinder', 'whip', 'pan', 'zoom', 'rack'),
    'warm': ('gold', 'amber', 'sunset', 'mesa', 'brass', 'bloom', 'ember', 'candle', 'nostalgia', 'cathartic'),
    'cold': ('cool', 'arctic', 'marine', 'night', 'slate', 'tension', 'indigo', 'snow', 'ice'),
    'dark': ('night', 'shadow', 'midnight', 'blackout', 'afterhours', 'carbon', 'ink', 'noir'),
    'fire': ('ember', 'embers', 'spark', 'sparks', 'burn', 'flame', 'candle', 'ash'),
    'text': ('type', 'title', 'handwritten', 'ledger', 'stamp', 'counter', 'headline', 'caption', 'closing'),
    'transition': ('wipe', 'reveal', 'cut', 'match_cut', 'ink_bleed', 'watercolor', 'origami', 'burn_through', 'whip_pan'),
    'blur': ('dof', 'focus', 'rack_focus', 'bokeh', 'motion_blur', 'halation', 'whip_pan'),
    'riso': ('risograph', 'overprint', 'misregister', 'halftone', 'ink', 'grain', 'printshop', 'screen'),
    'stopmotion': ('stepped', 'twos', 'boil', 'paper_boil', 'stepped_t', 'stepped_q', 'quantize'),
    'audio': ('sound', 'voice', 'score', 'envelope', 'reactive', 'j_cut', 'l_cut', 'duck', 'radio', 'memory'),
    'split': ('diptych', 'triptych', 'pip', 'split_screen', 'split_diopter'),
    'shake': ('trauma', 'impact', 'jolt', 'tremor', 'breath', 'weave', 'handheld'),
    'beat': ('bpm', 'rhythm', 'montage', 'onset', 'sync', 'pulse'),
}

_KIND_ALIASES = {
    'sfx': 'foley',
    'sound': 'foley',
    'music': 'score',
    'action': 'motion',
    'reveal': 'transition',
    'move': 'motion',
    'actor': 'motion',
    'atmosphere': 'effect',
    'illustration': 'vignette',
    'color': 'palette',
    'colour': 'palette',
    'look': 'effect',
}

_RT_DIR = ROOT / 'scripts' / 'rt'
_V5_API_MODULES = ('diorama', 'cinema', 'type', 'press', 'align', 'isolate', 'pipeline')
_V6_API_MODULES = ('grade', 'vfx', 'edit', 'composer', 'qa')


def _tokens(text: str) -> set[str]:
    return set(re.findall(r'[a-z0-9]+', text.lower()))


@lru_cache(maxsize=32)
def _parse_rt_ast(mod_name: str) -> ast.Module | None:
    path = _RT_DIR / f'{mod_name}.py'
    if not path.is_file():
        return None
    try:
        return ast.parse(path.read_text(encoding='utf-8'))
    except SyntaxError:
        return None


def _extract_const(tree: ast.Module | None, var_name: str):
    """Safely extract a top-level literal constant (dict/list/tuple) from an AST."""
    if tree is None:
        return None
    for node in tree.body:
        target_name = None
        value_node = None
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            target_name = node.targets[0].id
            value_node = node.value
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target_name = node.target.id
            value_node = node.value
        if target_name == var_name and value_node is not None:
            try:
                return ast.literal_eval(value_node)
            except Exception:
                # Fallback for dict keys only when values hold runtime objects (e.g. sk.BlendMode).
                if isinstance(value_node, ast.Dict):
                    keys = []
                    for k in value_node.keys:
                        if isinstance(k, ast.Constant) and isinstance(k.value, str):
                            keys.append(k.value)
                    return keys
                if isinstance(value_node, (ast.Tuple, ast.List)):
                    vals = []
                    for elt in value_node.elts:
                        if isinstance(elt, ast.Constant):
                            vals.append(elt.value)
                    return vals
    return None


def _extract_motion_bank() -> dict[str, list[str]]:
    tree = _parse_rt_ast('motion')
    if tree is None:
        return {}
    out: dict[str, list[str]] = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == 'BANK' and isinstance(node.value, ast.Dict):
                for k_node, v_node in zip(node.value.keys, node.value.values):
                    if isinstance(k_node, ast.Constant) and isinstance(v_node, ast.Call) and len(v_node.args) == 2:
                        try:
                            names = ast.literal_eval(v_node.args[0]).split()
                            variants = ast.literal_eval(v_node.args[1]).split()
                            out[str(k_node.value)] = [f'{n}-{v}' for n in names for v in variants]
                        except Exception:
                            pass
    return out


def _unparse_default(node: ast.AST) -> str:
    try:
        s = ast.unparse(node)
    except Exception:
        return '...'
    return s if len(s) <= 14 else '...'


def _format_ast_sig(args: ast.arguments, *, max_len: int = 58) -> str:
    """Format a compact annotation-free Python signature from an AST FunctionDef."""
    pos = list(args.posonlyargs) + list(args.args)
    n_def = len(args.defaults)
    pos_offset = len(pos) - n_def
    parts: list[str] = []
    for i, a in enumerate(pos):
        if i == 0 and a.arg in ('self', 'cls'):
            continue
        if i >= pos_offset:
            parts.append(f'{a.arg}={_unparse_default(args.defaults[i - pos_offset])}')
        else:
            parts.append(a.arg)
    if args.vararg:
        parts.append(f'*{args.vararg.arg}')
    if args.kwonlyargs:
        if not args.vararg:
            parts.append('*')
        for kw, kw_def in zip(args.kwonlyargs, args.kw_defaults):
            if kw_def is not None:
                parts.append(f'{kw.arg}={_unparse_default(kw_def)}')
            else:
                parts.append(kw.arg)
    if args.kwarg:
        parts.append(f'**{args.kwarg.arg}')
    sig = '(' + ', '.join(parts) + ')'
    if len(sig) > max_len:
        sig = sig[: max_len - 4].rstrip(', *') + ',...)'
    return sig


def _extract_module_apis(mod_name: str, *, max_sig: int = 58) -> list[tuple[str, str, str]]:
    """Extract (name, compact_sig, first_doc_line) for all public functions/classes in scripts/rt/<mod>.py."""
    tree = _parse_rt_ast(mod_name)
    if tree is None:
        return []
    out: list[tuple[str, str, str]] = []
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and not node.name.startswith('_'):
            sig = _format_ast_sig(node.args, max_len=max_sig)
            doc = (ast.get_docstring(node) or '').splitlines()
            first = doc[0].strip()[:80] if doc else ''
            out.append((node.name, sig, first))
        elif isinstance(node, ast.ClassDef) and not node.name.startswith('_'):
            init_sig = '()'
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == '__init__':
                    init_sig = _format_ast_sig(item.args, max_len=max_sig)
                    break
            doc = (ast.get_docstring(node) or '').splitlines()
            first = doc[0].strip()[:80] if doc else ''
            out.append((node.name, init_sig, first))
    return out


def _load_foley_catalog() -> list[dict]:
    cat_path = ASSETS / 'foley' / 'catalog.js'
    if not cat_path.is_file():
        return []
    raw = cat_path.read_text(encoding='utf-8')
    payload = raw.split('=', 1)[1].strip().rstrip(';')
    items = json.loads(payload)
    out = []
    for row in items:
        key = row['key']
        title = row.get('title', key)
        group = row.get('group', 'Other')
        secs = round(float(row.get('seconds', 0.0)), 3)
        cue = dict(row.get('cue') or {})
        kind = 'score' if group == 'Score' else 'foley'
        if kind == 'score':
            cue_snippet = json.dumps(
                {'file': key, 'bus': 'score', 'at': 0, 'db': cue.get('db', -18), 'fade': cue.get('fade', [0.5, 1.4])},
                separators=(',', ':'),
            )
            mood = _SCORE_USE.get(key, '')
            summary = f'{title} ({secs}s){" - " + mood if mood else ""}'
            tags = f'{key} {title} {group} score music {mood}'
            sync = 0.0
        else:
            sync = round(float(cue.get('sync', 0.0)), 3)
            mini = {'file': key, 'at': 0.0, 'db': cue.get('db', -20)}
            if sync > 0:
                mini['sync'] = sync
            if 'trim' in cue:
                mini['trim'] = cue['trim']
            cue_snippet = json.dumps(mini, separators=(',', ':'))
            summary = f'{title} [{group},{secs}s,s={sync}]'
            tags = f'{key} {title} {group} foley sfx'
        out.append({
            'id': f'{kind}:{key}',
            'kind': kind,
            'name': key,
            'group': group,
            'tags': tags,
            'summary': summary,
            'meta': {'seconds': secs, 'sync': sync, 'bus': 'score' if kind == 'score' else 'fx'},
            'snippet': cue_snippet,
        })
    return out


def _index_cache_path(include_v6: bool) -> Path:
    root_tag = hashlib.sha256(str(ROOT).encode('utf-8')).hexdigest()[:12]
    return Path(tempfile.gettempdir()) / f'rt-index-v6-{root_tag}-{"v6" if include_v6 else "v5"}.json'


def _source_fingerprint(include_v6: bool) -> str:
    """Fast mtime+size fingerprint of catalog.js and scripts/rt/*.py (~0.3 ms)."""
    parts: list[str] = ['v6-idx-1']
    cat = ASSETS / 'foley' / 'catalog.js'
    if cat.is_file():
        st = cat.stat()
        parts.append(f'cat:{st.st_mtime_ns}:{st.st_size}')
    mods = ('printshop', 'direction', 'motion', 'vignettes') + _V5_API_MODULES + (_V6_API_MODULES if include_v6 else ())
    for m in mods:
        p = _RT_DIR / f'{m}.py'
        if p.is_file():
            st = p.stat()
            parts.append(f'{m}:{st.st_mtime_ns}:{st.st_size}')
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()[:20]


@lru_cache(maxsize=2)
def build_index(*, include_v6: bool = True) -> list[dict]:
    """Build unified pure-stdlib index across foley, scores, palettes, presets, vignettes, and APIs."""
    fp = _source_fingerprint(include_v6)
    cache_path = _index_cache_path(include_v6)
    try:
        cached = json.loads(cache_path.read_text(encoding='utf-8'))
        if cached.get('fp') == fp and isinstance(cached.get('records'), list):
            return cached['records']
    except Exception:
        pass

    records: list[dict] = []

    # 1. Foley & Scores (363 entries, waveform bars stripped)
    records.extend(_load_foley_catalog())

    # 2. Palettes (12) & Treatments (12) & Staging (12)
    ps_tree = _parse_rt_ast('printshop')
    dir_tree = _parse_rt_ast('direction')
    palettes = _extract_const(ps_tree, 'PALETTES') or {}
    treatments = _extract_const(dir_tree, 'TREATMENTS') or {}
    staging = _extract_const(dir_tree, 'STAGING') or {}

    treatment_by_pal: dict[str, list[str]] = {}
    for tname, row in treatments.items():
        treatment_by_pal.setdefault(row[0], []).append(tname)
        treatment_by_pal.setdefault(row[1], []).append(tname)
    for pname, hex_str in palettes.items():
        inks = hex_str.split()
        mood = _PALETTE_MOOD.get(pname, '')
        tr_list = ','.join(sorted(set(treatment_by_pal.get(pname, []))))
        records.append({
            'id': f'palette:{pname}',
            'kind': 'palette',
            'name': pname,
            'group': 'Palette',
            'tags': f'{pname} palette colour color {mood} {tr_list}',
            'summary': f"{' '.join(inks)} ({tr_list or 'classic'})",
            'meta': {'inks': inks},
            'snippet': f"fx.palette('{pname}')",
        })

    for tname, (p1, p2, sc, vocab, idea) in treatments.items():
        records.append({
            'id': f'treatment:{tname}',
            'kind': 'treatment',
            'name': tname,
            'group': 'Treatment',
            'tags': f'{tname} treatment {p1} {p2} {sc} {vocab}',
            'summary': f'{p1}->{p2}, score={sc}: {idea[:52]}',
            'meta': {'palettes': [p1, p2], 'score': sc},
            'snippet': f'--treatment {tname} --score {sc}',
        })
    for sname, desc in staging.items():
        records.append({
            'id': f'treatment:stage-{sname}',
            'kind': 'treatment',
            'name': sname,
            'group': 'Staging',
            'tags': f'{sname} staging layout composition {desc}',
            'summary': desc[:68],
            'meta': {'staging': sname},
            'snippet': f"layout='{sname}'",
        })

    # 3. Printshop presets (20 transitions, 16 effects, 16 actions)
    for name in (_extract_const(ps_tree, 'TRANSITIONS') or ()):
        records.append({
            'id': f'transition:ps-{name}',
            'kind': 'transition',
            'name': name,
            'group': 'Printshop',
            'tags': f'{name} transition wipe mask printshop',
            'summary': f'Printshop wipe {name}',
            'meta': {'module': 'rt.printshop'},
            'snippet': f"fx.transition(d,'{name}',q,fn,edge=red)",
        })
    for name in (_extract_const(ps_tree, 'EFFECTS') or ()):
        records.append({
            'id': f'effect:ps-{name}',
            'kind': 'effect',
            'name': name,
            'group': 'Printshop',
            'tags': f'{name} effect atmosphere particle printshop',
            'summary': f'Printshop effect {name}',
            'meta': {'module': 'rt.printshop'},
            'snippet': f"fx.effect(d,'{name}',q,colors='mesa')",
        })
    for name in (_extract_const(ps_tree, 'ACTIONS') or ()):
        records.append({
            'id': f'motion:ps-{name}',
            'kind': 'motion',
            'name': name,
            'group': 'Action',
            'tags': f'{name} action prop gesture motion printshop',
            'summary': f'Rigid prop action {name}',
            'meta': {'module': 'rt.printshop'},
            'snippet': f"with fx.action(d,'{name}',q):",
        })

    # 4. Motion presets (190)
    motion_bank = _extract_motion_bank()
    motion_map = {
        'move': ('motion', 'Move', "with motion.move(d,'{n}',q):"),
        'actor': ('motion', 'Actor', "with motion.actor(d,'{n}',q):"),
        'reveal': ('transition', 'Reveal', "motion.reveal(d,'{n}',q,fn)"),
        'atmosphere': ('effect', 'Atmosphere', "motion.atmosphere(d,'{n}',q)"),
        'diagram': ('effect', 'Diagram', "motion.diagram(d,'{n}',q)"),
        'headline': ('effect', 'Headline', "motion.headline(d,'{n}',q,'TEXT')"),
    }
    for sec, (kind, grp, tmpl) in motion_map.items():
        for name in motion_bank.get(sec, ()):
            records.append({
                'id': f'{kind}:m-{sec}-{name}',
                'kind': kind,
                'name': name,
                'group': grp,
                'tags': f'{name} {sec} {grp} motion',
                'summary': f'Motion {sec} {name}',
                'meta': {'module': 'rt.motion', 'section': sec},
                'snippet': tmpl.format(n=name),
            })

    # 5. Procedural vignettes (24)
    vig_tree = _parse_rt_ast('vignettes')
    vig_words = _extract_const(vig_tree, 'WORDS') or {}
    for vname, words in vig_words.items():
        records.append({
            'id': f'vignette:{vname}',
            'kind': 'vignette',
            'name': vname,
            'group': 'Vignette',
            'tags': f'{vname} vignette illustration sketch {words}',
            'summary': f'Sketch ({", ".join(words.split()[:5])})',
            'meta': {'module': 'rt.vignettes'},
            'snippet': f"vignettes.draw(d,'{vname}',q,colors='mesa')",
        })

    # 6. Python APIs + v6 named presets via AST (zero heavy imports)
    mod_names = list(_V5_API_MODULES) + (list(_V6_API_MODULES) if include_v6 else [])
    for mname in mod_names:
        apis = _extract_module_apis(mname, max_sig=52)
        for fname, sig, doc in apis:
            records.append({
                'id': f'api:{mname}.{fname}',
                'kind': 'api',
                'name': f'{mname}.{fname}',
                'group': f'rt.{mname}',
                'tags': f'{mname} {fname} api {doc}',
                'summary': doc or f'rt.{mname}.{fname}',
                'meta': {'module': f'rt.{mname}', 'sig': sig},
                'snippet': f'{mname}.{fname}{sig}',
            })
        tree = _parse_rt_ast(mname)
        if mname == 'grade':
            gp_list = _extract_const(tree, 'GRADE_PRESETS') or ()
            if isinstance(gp_list, dict):
                gp_list = list(gp_list.keys())
            for gp in gp_list:
                records.append({
                    'id': f'effect:grade-{gp}',
                    'kind': 'effect',
                    'name': gp,
                    'group': 'GradePreset',
                    'tags': f'{gp} grade color_grade preset look act tone riso',
                    'summary': f'3-act printshop grade {gp}',
                    'meta': {'module': 'rt.grade'},
                    'snippet': f"grade.color_grade(d,preset='{gp}')",
                })
            for st in (_extract_const(tree, 'PAPER_STOCKS') or ()):
                records.append({
                    'id': f'effect:stock-{st}',
                    'kind': 'effect',
                    'name': st,
                    'group': 'PaperStock',
                    'tags': f'{st} paper stock grain texture fiber printshop',
                    'summary': f'Paper stock texture {st}',
                    'meta': {'module': 'rt.grade'},
                    'snippet': f"grade.paper_stock(d,stock='{st}')",
                })
        elif mname == 'vfx':
            for vt in (_extract_const(tree, 'VFX_TRANSITIONS') or ()):
                records.append({
                    'id': f'transition:vfx-{vt}',
                    'kind': 'transition',
                    'name': vt,
                    'group': 'VFXTransition',
                    'tags': f'{vt} vfx transition organic cinema',
                    'summary': f'Organic v6 transition {vt}',
                    'meta': {'module': 'rt.vfx'},
                    'snippet': f"vfx.cinema_transition(d,'{vt}',q,fn)",
                })
        elif mname == 'edit':
            curves = _extract_const(tree, 'CURVES') or ()
            if isinstance(curves, dict):
                curves = list(curves.keys())
            for cname in curves:
                records.append({
                    'id': f'motion:curve-{cname}',
                    'kind': 'motion',
                    'name': cname,
                    'group': 'Curve',
                    'tags': f'{cname} curve easing timing edit motion',
                    'summary': f'Expressive motion curve {cname}',
                    'meta': {'module': 'rt.edit'},
                    'snippet': f"edit.curve(q,'{cname}')",
                })

    try:
        tmp = cache_path.with_suffix('.tmp')
        tmp.write_text(json.dumps({'fp': fp, 'records': records}, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        tmp.replace(cache_path)
    except Exception:
        pass
    return records


def search(
    query: str = '',
    *,
    kind: str = 'all',
    group: str | None = None,
    min_sec: float | None = None,
    max_sec: float | None = None,
    limit: int = 6,
    include_v6: bool = True,
) -> list[dict]:
    """Query the unified Red Thread index and return top-ranked records."""
    idx = build_index(include_v6=include_v6)
    req_kind = _KIND_ALIASES.get(kind.lower(), kind.lower()) if kind else 'all'
    group_l = group.lower() if group else None
    q_clean = (query or '').strip().lower()
    q_toks = _tokens(q_clean)

    expanded: set[str] = set()
    for tok in q_toks:
        for syn in _SYNONYMS.get(tok, ()):
            expanded.update(_tokens(syn))
    expanded -= q_toks

    scored: list[tuple[float, str, dict]] = []
    for item in idx:
        if req_kind != 'all' and item['kind'] != req_kind:
            continue
        if group_l and group_l not in item['group'].lower():
            continue
        secs = item['meta'].get('seconds')
        if min_sec is not None and (secs is None or secs < min_sec):
            continue
        if max_sec is not None and (secs is None or secs > max_sec):
            continue

        if not q_clean:
            scored.append((1.0, item['name'], item))
            continue

        name_l = item['name'].lower()
        name_toks = _tokens(name_l)
        tag_toks = _tokens(item['tags'])
        grp_l = item['group'].lower()

        score = 0.0
        if name_l == q_clean:
            score += 40.0
        elif name_l.startswith(q_clean):
            score += 24.0
        elif q_clean in name_l:
            score += 15.0

        exact_name_hits = len(q_toks & name_toks)
        exact_tag_hits = len(q_toks & tag_toks)
        syn_hits = len(expanded & tag_toks)
        prefix_hits = sum(
            1 for qt in q_toks
            if len(qt) >= 3 and qt not in tag_toks and any(tt.startswith(qt) for tt in tag_toks)
        )

        score += exact_name_hits * 11.0
        score += exact_tag_hits * 5.0
        score += prefix_hits * 3.0
        score += syn_hits * 2.2
        if q_clean in grp_l:
            score += 6.0
        if q_toks and exact_tag_hits == len(q_toks):
            score += 6.0
        if score <= 0.0:
            continue
        score -= len(name_l) * 0.02
        scored.append((score, name_l, item))

    scored.sort(key=lambda r: (-r[0], r[1]))
    return [item for _, _, item in scored[: max(1, int(limit))]]


def format_results(hits: list[dict], *, compact: bool = True, query: str = '') -> str:
    """Render search hits in token-minimal copy-paste format (<=220 tokens for default limit=6)."""
    if not hits:
        return f'0 hits for {query!r}. Try --kind all|foley|score|transition|effect|motion|palette|treatment|vignette|api.'
    header = f'{len(hits)} hits' + (f' ({query})' if query else '') + ':'
    lines = [header]
    for h in hits:
        if compact:
            snip = h['snippet']
            if len(snip) > 72:
                snip = snip[:69] + '...'
            summ = h['summary']
            if len(summ) > 42:
                summ = summ[:39] + '...'
            lines.append(f"[{h['kind']}] {h['name']} | {summ} | {snip}")
        else:
            lines.append(f"[{h['kind']}/{h['group']}] {h['name']}: {h['summary']}\n  {h['snippet']}")
    return '\n'.join(lines)


def _api_lines(mod_name: str, names: tuple[str, ...], *, max_sig: int = 48) -> list[str]:
    prefix = f'{mod_name}.'
    by_name = {
        r['name'][len(prefix):]: r['meta'].get('sig', '()')
        for r in build_index(include_v6=True)
        if r['kind'] == 'api' and r['name'].startswith(prefix)
    }
    if not by_name:
        by_name = {n: sig for n, sig, _ in _extract_module_apis(mod_name, max_sig=max_sig)}
    if not by_name:
        return [f'(rt.{mod_name} unavailable)']
    out = []
    for n in names:
        if n in by_name:
            sig = by_name[n]
            if len(sig) > max_sig:
                sig = sig[: max_sig - 4].rstrip(', *') + ',...)'
            out.append(f'- `{mod_name}.{n}{sig}`')
    return out


def cheat(topic: str | None = None, *, as_json: bool = False) -> str | dict:
    """Return an on-demand micro-cheatsheet (<=380 tokens) with live AST-introspected rt.* signatures."""
    topic_index = {
        'workflow': '7-step Studio 6 pipeline from story.json to verified dual export',
        'diorama': '3D shadowbox planes Z_*, DioramaCam, p_cut, rack focus, SAFE_FRAME',
        'cinema': '3D card_flip/page_unfold/door_part, optics, stratified atmosphere',
        'type': 'Swiss printshop typography: title_whisper, handwritten, ledger, stamp',
        'grade': 'v6 riso overprint, misregistration, halftones, 3-act grade, on-twos',
        'vfx': 'v6 audio-reactive envelopes, organic transitions, fog/storms/bokeh',
        'edit': 'v6 curves, CameraRig splines, J/L-cuts, match-cut, split/PiP, audio DSP',
        'composer': 'v6 declarative story.json schema, custom escapes, compose & patch',
        'audio': '1.0x align, 3-act score split, mix.json schema, buses & ducking',
        'isolate': '3 cutout archetypes, cutout_prompt, flood-fill alpha isolation flags',
        'palettes': 'All 6-ink palettes (hex codes) + 12 treatments & scores',
        'qa': 'Pre-vision telemetry (direct.py qa), targeted board --shot, verify',
        'cli': 'All direct.py subcommands & high-leverage flags',
    }
    if not topic:
        if as_json:
            return {'topics': topic_index}
        lines = ['Topics (`direct.py cheat <topic>`):']
        lines.extend(f'- `{k}`: {v}' for k, v in topic_index.items())
        return '\n'.join(lines)

    key = topic.strip().lower()
    if key not in topic_index:
        raise KeyError(f"Unknown topic {topic!r}; choose from {', '.join(CHEAT_TOPICS)}")

    if key == 'workflow':
        text = (
            "# Studio 6 Workflow\n"
            "1. Ask for missing theme and accent colors together. Keep people black and white. `direct.py new ../story --from signal`\n"
            "2. Voice first. One line per beat. `direct.py narrate ../story/script.txt --project ../story --target 60` or `direct.py align raw.wav --project ../story --target 60 --script s.txt --update-mix`. Listen.\n"
            "3. Replace plates and story.json. `direct.py compose --project ../story` follows the read. Use cue (1-based) and cue_offset (seconds) to refine cuts.\n"
            "4. Gate 1 (<2s): `direct.py check --project ../story && direct.py qa --project ../story`\n"
            "5. Gate 2: `direct.py board --project ../story --labels` (surgical edits: `patch --project ../story --shot S1 --set ...` + `board --shot S1`)\n"
            "6. Deliver: `direct.py render --project ../story --stems --compact && direct.py verify --project ../story`"
        )
    elif key == 'diorama':
        sigs = '\n'.join(_api_lines('diorama', ('DioramaCam', 'p_cut', 'safe_top_prop_y', 'check_eyeline_clearance', 'qa_moments')))
        text = (
            "# 3D Paper-Cut Diorama (`rt.diorama`)\n"
            "Planes: `Z_SKY=0.25`, `Z_BACK=0.40`, `Z_MID=0.58`, `Z_HERO=1.0`, `Z_NEAR=1.24`, `Z_FORE=1.45`\n"
            "Safe 1600x900: `top_fg_max_y=215`, `eyeline_band=(250,430)`, `hero_window=(240,220,1360,760)`, `subtitle_y=785`\n"
            f"{sigs}\n"
            "Idiom: `cam = dio.DioramaCam.dolly(q, push=(0,.24), pan_x=(-30,30), dof=0.7, focus_z=(1.0,0.58))`\n"
            "`dio.p_cut(d, cam, 'hero', 780, 500, 640, z=dio.Z_HERO); cam.frame(d, 'fg_gate', z=dio.Z_FORE)`"
        )
    elif key == 'cinema':
        sigs = '\n'.join(_api_lines('cinema', (
            'card_flip', 'page_unfold', 'door_part', 'iris_tunnel', 'viewfinder_hud',
            'memory_echo', 'receding_time', 'p_rain', 'p_steam', 'p_hills',
            'light_shafts', 'memory_lanterns', 'warm_bloom',
        ), max_sig=44))
        text = f"# v5 3D Props & Atmosphere (`rt.cinema`)\n{sigs}"
    elif key == 'type':
        sigs = '\n'.join(_api_lines('type', (
            'title_whisper', 'handwritten', 'ledger_sheet', 'rubber_stamp',
            'strikethrough', 'counter', 'closing_lockup', 'tracked_text',
        ), max_sig=46))
        text = (
            f"# Printshop Typography (`rt.type`)\n{sigs}\n"
            "Match type to diegetic object (notes, ledger, telemetry); avoid generic caption bars."
        )
    elif key == 'grade':
        sigs = '\n'.join(_api_lines('grade', (
            'overprint', 'ink_cut', 'ink_ghost', 'misregister', 'halftone_screen',
            'halftone_gradient', 'color_grade', 'grade_lerp', 'halation',
            'paper_stock', 'deckle_frame', 'stepped_t', 'paper_boil',
            'raking_light', 'rim_light_cut', 'gate_weave', 'printshop_finish',
        ), max_sig=42))
        text = (
            "# v6 Printshop Optics (`rt.grade`)\n"
            "Presets: `neutral`, `warm_nostalgia`, `cool_tension`, `cathartic_gold`, `midnight_riso`, `archival_sepia`, `overcast_slate`, `vermilion_dream`\n"
            "Stocks: `cotton`, `newsprint`, `coldpress`, `kraft`, `archival` | Modes: `multiply`, `screen`, `overlay`, `soft_light`, `plus`\n"
            f"{sigs}"
        )
    elif key == 'vfx':
        sigs = '\n'.join(_api_lines('vfx', (
            'audio_envelope', 'audio_bloom', 'audio_ripples', 'audio_ink_pulse', 'audio_camera_breath',
            'cinema_transition', 'ink_bleed', 'watercolor_wash', 'origami_fold', 'burn_through', 'whip_pan',
            'motion_blur', 'parallax_fog', 'weather_storm', 'lightning_flash', 'bokeh_field', 'split_diopter', 'rack_focus',
        ), max_sig=42))
        text = (
            "# v6 Cinema VFX & Audio-Reactive (`rt.vfx`)\n"
            "Transitions: `ink_bleed`, `watercolor_wash`, `origami_fold`, `burn_through`, `whip_pan` | Storms: `embers`, `ash`, `snow`\n"
            f"{sigs}"
        )
    elif key == 'edit':
        sigs = '\n'.join(_api_lines('edit', (
            'curve', 'ramp_curve', 'spring', 'overshoot', 'anticipation', 'bounce',
            'stepped', 'hold_beat', 'speed_ramp', 'freeze_frame', 'CameraRig',
            'match_cut', 'split_screen', 'pip', 'beat_grid', 'montage_cuts',
            'j_cut', 'l_cut', 'room_tone_bed', 'apply_fx_chain', 'sidechain_swell',
        ), max_sig=40))
        text = (
            "# v6 Editorial & Camera Rigs (`rt.edit`)\n"
            "Curves: `linear`, `ease`, `snap`, `whip`, `dramatic`, `gentle`, `punch_in` | Audio FX: `memory`, `radio`, `telephone`, `underwater`, `distant`, `warm`\n"
            f"{sigs}"
        )
    elif key == 'composer':
        sigs = '\n'.join(_api_lines('composer', (
            'compile_project', 'compile_spec', 'validate_spec', 'patch_spec', 'patch_mix', 'scaffold_spec',
        ), max_sig=44))
        text = (
            "# v6 Declarative Cinema (`story.json` -> `film.py` + `mix.json`)\n"
            "Schema: `{\"schema\":\"red-thread/6\",\"title\":\"...\",\"palette\":\"fern\",\"look\":{...},\"audio\":{...},\"shots\":[...]}`\n"
            "Directed shot: `{\"id\":\"find\",\"dur\":2,\"hero\":\"eye\",\"focus\":[0.61,0.48],\"target\":\"tower\",\"aim\":[0.17,0.23]}`. Use 0..1 coordinates on cropped art. Optional place, beat (setup/clue/impact/reveal/return), colors (2..4), tr (dive/cut). Omit cam and bg. Directed subjects print black and white. For manual actors use [\"character\",\"face\",800,450,620].\n"
            "Shot keys: `id, cue, cue_offset, dur|frames, palette, accents, bg, cam, time, layers[], split, pip, transition, audio[], grade, vfx, custom, plates[]`\n"
            "Shortcuts: palette slots (`ink/paper/signal/second/highlight/shadow`), depths (`sky/back/mid/hero/near/fore`), animated `[a,b]` or `[[q,v],...]`, escapes `\"custom\":\"fn\"` in `custom_shots.py`.\n"
            f"{sigs}\n"
            "CLI: `direct.py compose --project ../story` | `direct.py patch --project ../story --shot s1 --set palette=marine`"
        )
    elif key == 'audio':
        sigs = '\n'.join(_api_lines('align', ('align_narration', 'detect_phrases', 'slice_timeline'), max_sig=46))
        psigs = '\n'.join(_api_lines('pipeline', ('score_prompt', 'prepare_score', 'split_score_events'), max_sig=46))
        text = (
            "# Audio, Alignment & Mix (`rt.align`, `rt.pipeline`, `rt.audio`)\n"
            "Default: `direct.py narrate script.txt --project ../story --target 60`, then compose. One phrase per line.\n"
            "Recorded voice (1.0x, 48kHz 24-bit): `direct.py align raw.wav --project ../story --target 180 --script s.txt --pause 1.8 --update-mix`\n"
            f"{sigs}\n{psigs}\n"
            "Event: `{\"file\":\"key\",\"at\":8.1,\"trim\":[0,1.2],\"sync\":0.23,\"db\":-16,\"pan\":-0.3,\"pan_to\":0.3,\"fx\":\"memory\",\"bus\":\"fx|air|score\"}`"
        )
    elif key == 'isolate':
        sigs = '\n'.join(_api_lines('isolate', ('isolate_image', 'isolate_dir'), max_sig=46))
        text = (
            "# Cutout Archetypes & Alpha Isolation (`rt.isolate`)\n"
            "Generate on pure `#FFFFFF` via `pipeline.cutout_prompt(archetype, subject, palette)`:\n"
            "1. `foreground_frame` (16:9, z=1.35-1.50): open center, top y<=215 -> `--frame`\n"
            "2. `hero_prop` (1:1, z=0.95-1.10): dark contour, no sticker halo -> tight crop. Open enclosed white gaps with --hole X Y (0..1 source fractions, single file)\n"
            "3. `midground_echo` (1:1, z=0.35-0.75): silhouette/memory echo -> default tight crop\n"
            f"{sigs}\n"
            "CLI: `direct.py isolate raw/ ../story/plates/` (auto-detects `fg_*`/`*frame*`/`*gate*`)"
        )
    elif key == 'palettes':
        ps_tree = _parse_rt_ast('printshop')
        dir_tree = _parse_rt_ast('direction')
        palettes = _extract_const(ps_tree, 'PALETTES') or {}
        treatments = _extract_const(dir_tree, 'TREATMENTS') or {}
        lines = [f'# {len(palettes)} Printshop Palettes [ink, paper, signal, second, highlight, shadow]']
        for p, inks in palettes.items():
            lines.append(f'- `{p}`: `{inks}`')
        lines.append('Treatments: ' + ', '.join(f'{k}({v[0]}->{v[1]}/{v[2]})' for k, v in treatments.items()))
        text = '\n'.join(lines)
    elif key == 'qa':
        text = (
            "# Two-Tier QA Gate (`rt.qa` + `board` + `verify`)\n"
            "1. Static pre-flight: `direct.py check --project ../story`\n"
            "2. Pre-vision CPU telemetry (<2s, <=150 tok): `direct.py qa --project ../story [--shot S1] [--strict] [--json]`\n"
            "   Flags: white-boxes, alpha halos, corner marks, eyeline occlusion (y<=215), Skia save leaks, dead/frozen frames, contrast, 3-act arc, pacing.\n"
            "3. Surgical visual check (<0.6s): `direct.py board --project ../story --shot S1 --guides --labels --width 384`\n"
            "4. Full sheet & final master check: `direct.py board --project ../story --labels` | `direct.py verify --project ../story`"
        )
    else:  # cli
        text = (
            "# `direct.py` CLI Reference\n"
            "- Discovery: `brief` | `cheat [topic]` | `find [q] [--kind K] [--max-sec S]` | `inspect --project P`\n"
            "- Authoring: `new DIR [--from signal|starter|tide|reply|downline|v6-diorama]` | `plan SRT/TXT --out DIR --motif M` | `compose --project P` | `patch --project P --shot S --set K=V`\n"
            "- Media prep: `narrate SCRIPT --project P --target S` | `align WAV --project P --target S --script TXT --update-mix` | `isolate SRC DEST [--frame]`\n"
            "- QA & Preview: `check --project P` | `qa --project P [--shot S]` | `board --project P [--shot S] [--times T] [--width W] [--guides] [--labels]` | `draft --project P`\n"
            "- Delivery: `render --project P --stems --compact` | `mix --project P --stems` | `poster --project P` | `verify --project P` | `assemble ch* --out DIR`\n"
            "- Queue/Pkg: `enqueue/work/status/pause/resume/retry` | `remember KEY TEXT --why W` | `doctor` | `package --out PATH [--tier core|standard|full]`"
        )

    return {'topic': key, 'content': text} if as_json else text


def _ast_shot_summary(film_path: Path):
    """Best-effort static extraction of SHOTS/MOMENTS without executing film.py."""
    try:
        tree = ast.parse(film_path.read_text(encoding='utf-8'))
    except Exception:
        return None, None
    shots = None
    moments = None
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name == 'SHOTS':
                try:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, (list, tuple)):
                        shots = [
                            {'kind': str(k), 'start': int(a), 'frames': int(b) - int(a), 'art': list(art)}
                            for k, a, b, art in val
                        ]
                except Exception:
                    pass
            elif name == 'MOMENTS':
                try:
                    val = ast.literal_eval(node.value)
                    if isinstance(val, (list, tuple)):
                        moments = len(val)
                except Exception:
                    if isinstance(node.value, ast.Call):
                        for kw in node.value.keywords:
                            if kw.arg == 'target' and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, int):
                                moments = kw.value.value
                                break
    return shots, moments


def inspect_project(folder: Path | str) -> dict:
    """Return a single-call compact workspace status snapshot for an episode folder."""
    proj = Path(folder).resolve()
    if not proj.exists():
        raise FileNotFoundError(proj)
    spec_path = proj / 'story.json'
    film_path = proj / 'film.py'
    mix_path = proj / 'mix.json'
    plates_dir = proj / 'plates'
    build_dir = ROOT / 'build' if proj == ASSETS else proj / 'build'

    mode = 'declarative' if spec_path.is_file() else ('imperative' if film_path.is_file() else 'empty')
    shots, moments_n = (_ast_shot_summary(film_path) if film_path.is_file() else (None, None))
    if shots is None and film_path.is_file():
        try:
            from .picture import episode, timeline
            m = episode(proj)
            shots = timeline(m)
            moments_n = len(getattr(m, 'MOMENTS', ()))
        except Exception:
            shots = []

    shots = shots or []
    total_frames = sum(s['frames'] for s in shots)
    seconds = round(total_frames / FPS, 2)

    disk_plates = sorted(p.stem for p in plates_dir.glob('*.png')) if plates_dir.is_dir() else []
    declared_plates = sorted({a for s in shots for a in s.get('art', ())})
    missing_plates = sorted(set(declared_plates) - set(disk_plates))
    unused_plates = sorted(set(disk_plates) - set(declared_plates))

    audio = {'narration': 0, 'score': 0, 'air': 0, 'fx': 0, 'srt': (proj / 'voice' / 'captions.srt').is_file()}
    if mix_path.is_file():
        try:
            cfg = load(mix_path)
            audio['narration'] = len(cfg.get('narration') or [])
            for ev in cfg.get('events') or []:
                b = ev.get('bus', 'fx')
                audio[b] = audio.get(b, 0) + 1
        except Exception:
            audio['error'] = 'invalid mix.json'

    artifacts = []
    if build_dir.is_dir():
        for name in ('qa.json', 'board.jpg', 'draft.mp4', 'film.mp4', 'compact.mp4', 'poster.jpg', 'verify.json'):
            if (build_dir / name).is_file():
                artifacts.append(name)

    if not audio['narration']:
        nxt = 'Write script.txt, run narrate or align --update-mix, then compose for story.json projects'
    elif not film_path.is_file() and spec_path.is_file():
        nxt = f'direct.py compose --project {proj}'
    elif missing_plates:
        nxt = f'add/isolate missing plates: {", ".join(missing_plates[:4])}'
    elif 'board.jpg' not in artifacts:
        nxt = f'direct.py qa --project {proj} && direct.py board --project {proj} --labels'
    elif 'film.mp4' not in artifacts:
        nxt = f'direct.py check --project {proj} && direct.py render --project {proj} --stems --compact'
    elif 'verify.json' not in artifacts:
        nxt = f'direct.py verify --project {proj}'
    else:
        nxt = 'ready for handoff'

    return {
        'project': str(proj),
        'mode': mode,
        'shots': [
            {
                'kind': s['kind'],
                'span': f"{s['start']/FPS:.1f}-{(s['start']+s['frames'])/FPS:.1f}s",
                'art': s['art'],
            }
            for s in shots
        ],
        'frames': total_frames,
        'seconds': seconds,
        'moments': moments_n,
        'plates': {'disk': len(disk_plates), 'used': len(declared_plates), 'missing': missing_plates, 'unused': unused_plates},
        'audio': audio,
        'build': artifacts,
        'next': nxt,
    }


def format_inspect(info: dict) -> str:
    """Format workspace snapshot in ~90-140 tokens."""
    p = info['plates']
    a = info['audio']
    shots_str = ', '.join(f"{s['kind']}({s['span']})" for s in info['shots'][:12])
    if len(info['shots']) > 12:
        shots_str += f", +{len(info['shots']) - 12} more"
    lines = [
        f"project: {Path(info['project']).name} | mode={info['mode']} | {len(info['shots'])} shots, {info['seconds']}s ({info['frames']}f), moments={info['moments']}",
        f"shots: {shots_str or '(none)'}",
        f"plates: {p['disk']} on disk, {p['used']} used"
        + (f", MISSING={p['missing']}" if p['missing'] else '')
        + (f", unused={p['unused'][:5]}" if p['unused'] else ''),
        f"audio: nar={a.get('narration',0)} score={a.get('score',0)} air={a.get('air',0)} fx={a.get('fx',0)} srt={'yes' if a.get('srt') else 'no'}",
        f"build: {', '.join(info['build']) or '(empty)'}",
        f"next: {info['next']}",
    ]
    return '\n'.join(lines)


_EXCLUDE_DIRS = {'.git', '.local-media', '.venv', '.studio', 'build', '__pycache__', '.pytest_cache'}
_EXCLUDE_SUFFIXES = {'.pyc', '.pyo'}


def _iter_package_files(root: Path, tier: str) -> list[Path]:
    root = root.resolve()
    files: list[Path] = []
    for path in sorted(root.rglob('*')):
        if path.is_dir():
            continue
        rel = path.relative_to(root)
        parts = rel.parts
        if any(p in _EXCLUDE_DIRS for p in parts) or path.suffix in _EXCLUDE_SUFFIXES or path.name == '.DS_Store':
            continue
        top = parts[0]
        if tier == 'core':
            if top in ('tests',):
                continue
            if top == 'references' and path.suffix.lower() not in ('.md', '.json', '.jsonl'):
                continue
            if top == 'assets':
                sub = parts[1] if len(parts) > 1 else ''
                if sub not in ('Manrope.ttf', 'OFL.txt', 'starter', 'v6-diorama'):
                    continue
            if path.name == 'studio.html':
                continue
        elif tier == 'standard':
            if top == 'references' and path.suffix.lower() not in ('.md', '.json', '.jsonl'):
                continue
            if top == 'assets':
                sub = parts[1] if len(parts) > 1 else ''
                if sub not in ('Manrope.ttf', 'OFL.txt', 'starter', 'v6-diorama', 'signal', 'plates', 'foley', 'cut.html'):
                    continue
        files.append(rel)
    return files


def package_skill(out: Path | str, *, tier: str = 'standard', root: Path = ROOT) -> dict:
    """Export a clean portable Red Thread skill bundle (dir or .tar.gz) in core|standard|full tier."""
    if tier not in ('core', 'standard', 'full'):
        raise ValueError(f'Unknown tier {tier!r}; choose core, standard, or full')
    root = Path(root).resolve()
    dest = Path(out).resolve()
    rels = _iter_package_files(root, tier)
    total_bytes = 0
    is_tar = dest.name.endswith('.tar.gz') or dest.name.endswith('.tgz')

    if is_tar:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=dest.parent) as td:
            tmp = Path(td) / dest.name
            with tarfile.open(tmp, 'w:gz') as tf:
                for rel in rels:
                    src = root / rel
                    total_bytes += src.stat().st_size
                    tf.add(src, arcname=str(Path('red-thread') / rel))
            tmp.replace(dest)
        out_bytes = dest.stat().st_size
    else:
        if dest.exists():
            raise FileExistsError(f'Target directory already exists: {dest}')
        dest.mkdir(parents=True, exist_ok=False)
        for rel in rels:
            src = root / rel
            dst = dest / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            total_bytes += src.stat().st_size
        out_bytes = total_bytes

    return {
        'tier': tier,
        'out': str(dest),
        'archive': is_tar,
        'files': len(rels),
        'raw_bytes': total_bytes,
        'size_mb': round(out_bytes / (1024 * 1024), 3),
    }


def _cmd_find(args):
    q = ' '.join(args.query).strip()
    hits = search(
        q,
        kind=args.kind,
        group=args.group,
        min_sec=args.min_sec,
        max_sec=args.max_sec,
        limit=args.limit,
    )
    if args.json:
        compact = [
            {
                'kind': h['kind'],
                'name': h['name'],
                'summary': h['summary'][:34],
                'snippet': h['snippet'][:58],
            }
            for h in hits
        ]
        print(json.dumps(compact, ensure_ascii=False, separators=(',', ':')))
    else:
        print(format_results(hits, compact=not args.verbose, query=q))


def _cmd_cheat(args):
    try:
        res = cheat(args.topic, as_json=args.json)
    except KeyError as exc:
        raise SystemExit(str(exc))
    if args.json:
        print(json.dumps(res, ensure_ascii=False, separators=(',', ':')))
    else:
        print(res)


def _cmd_inspect(args):
    info = inspect_project(args.project)
    if args.json:
        print(json.dumps(info, ensure_ascii=False, separators=(',', ':')))
    else:
        print(format_inspect(info))


def _cmd_package(args):
    report = package_skill(args.out, tier=args.tier)
    print(json.dumps(report, ensure_ascii=False, separators=(',', ':')))


def cmdline(cmd):
    """Attach find, cheat, inspect, and package subcommands to direct.py."""
    f = cmd.add_parser('find', help='Query foley, scores, palettes, transitions, effects, vignettes, and APIs (<220 tok)')
    f.add_argument('query', nargs='*', help='Search terms (e.g. "door latch", "warm palette", "origami")')
    f.add_argument('--kind', default='all',
                   choices=['all', 'foley', 'score', 'transition', 'effect', 'motion', 'palette', 'treatment', 'vignette', 'api', 'sfx', 'music'])
    f.add_argument('--group', help='Filter by group (e.g. Paper, Impact, Cinema, GradePreset)')
    f.add_argument('--min-sec', type=float, help='Minimum clip duration in seconds')
    f.add_argument('--max-sec', type=float, help='Maximum clip duration in seconds')
    f.add_argument('--limit', type=int, default=6)
    f.add_argument('--json', action='store_true')
    f.add_argument('--verbose', action='store_true')
    f.set_defaults(dispatch=_cmd_find)

    c = cmd.add_parser('cheat', help='Print an on-demand micro-cheatsheet (<=380 tok) with live rt.* signatures')
    c.add_argument('topic', nargs='?', help=f"Topic: {', '.join(CHEAT_TOPICS)}")
    c.add_argument('--json', action='store_true')
    c.set_defaults(dispatch=_cmd_cheat)

    ins = cmd.add_parser('inspect', help='Single-call compact project workspace summary (~110 tok)')
    ins.add_argument('--project', type=Path, default=ASSETS)
    ins.add_argument('--json', action='store_true')
    ins.set_defaults(dispatch=_cmd_inspect)

    pkg = cmd.add_parser('package', help='Export a portable Red Thread skill bundle (dir or .tar.gz)')
    pkg.add_argument('--out', type=Path, required=True)
    pkg.add_argument('--tier', choices=['core', 'standard', 'full'], default='standard')
    pkg.set_defaults(dispatch=_cmd_package)
