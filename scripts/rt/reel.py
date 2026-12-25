"""Reusable, restartable picture pass. See references/render.md for the dependency contract."""
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
import inspect
import json
import os
import time

import av
import numpy as np
import skia

from .core import FPS, ROOT, checksum, digest
from .draw import Stage

OPTIONS = {'preset':'superfast','crf':'17','bf':'0','g':'60','profile':'high'}


def valid(path, key):
    """Detect interrupted writes and damaged cached clips, even at the original size."""
    try:
        rec = json.loads(path.with_suffix('.cache.json').read_text())
        return rec['key'] == key and rec['sha256'] == checksum(path)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def publish(tmp, path, key):
    # The marker is committed last. Partial work can never become a cache hit.
    stamp = tmp.with_suffix('.cache.json')
    stamp.write_text(json.dumps(dict(key=key, sha256=checksum(tmp))))
    tmp.replace(path)
    stamp.replace(path.with_suffix('.cache.json'))


def _encode(path, stage, scene, shot, draw, fps, pool):
    tb = Fraction(1, fps)
    with av.open(str(path), 'w', options={'video_track_timescale':str(fps*1000)}) as out:
        stream = out.add_stream('libx264', rate=fps)
        stream.width, stream.height = stage.w, stage.h
        stream.thread_count = 1
        stream.pix_fmt = 'yuv420p'
        stream.options = dict(OPTIONS)
        raw = av.VideoFrame.from_numpy_buffer(stage.pix, format='bgra')

        def write(frame):
            for packet in stream.encode(frame):
                out.mux(packet)

        reformat=av.video.reformatter.VideoReformatter()
        pending = None
        stage.plates = set(shot['art']) if 'art' in shot else None
        try:
            for i in range(shot['frames']):
                draw(stage, scene, shot, i)
                # Reformat makes an independent YUV copy.
                frame = reformat.reformat(raw,format='yuv420p')
                frame.pts, frame.time_base = i, tb
                if pending is not None:
                    pending.result()
                if pool is None:
                    write(frame)
                else:
                    pending = pool.submit(write, frame)
        finally:
            if pending is not None:
                pending.result()
        write(None)


def _join(path, clips, fps):
    """Retimestamp each packet by integer frame index. No decode or re-encode."""
    tb = Fraction(1, fps)
    n = 0
    with av.open(str(path), 'w', options={'video_track_timescale':str(fps*1000)}) as out:
        stream = None
        for clip, frames in clips:
            with av.open(str(clip)) as src:
                track = src.streams.video[0]
                if stream is None:
                    stream = out.add_stream_from_template(track)
                start = n
                for pkt in src.demux(track):
                    if not pkt.size:
                        continue
                    if pkt.pts != pkt.dts or (n == start and not pkt.is_keyframe):
                        raise ValueError(f'Expected a closed, B-frame-free clip: {clip}')
                    pkt.stream = stream
                    pkt.time_base = tb
                    pkt.pts = pkt.dts = n
                    pkt.duration = 1
                    out.mux(pkt)
                    n += 1
                if n - start != frames:
                    raise ValueError(f'Incorrect frame count in {clip}')


def render_reel(dest, shots, draw, make_scene, *, shared=(), inputs=None,
                width=1920, height=1080, fps=FPS, cache=None, reuse_only=False):
    """Draw only changed shots. draw(stage, scene, shot, local_frame) fills stage.pix.

    Every shot is an independent JSON-compatible record with a positive frames field.
    List shared files and supply any extra shot-specific dependencies via inputs(shot).
    Use the same cache folder for independent films that share identical shots.
    """
    dest = Path(dest)
    shots = list(shots)
    if not shots or any(s['frames'] < 1 for s in shots):
        raise ValueError('At least one frame per shot is required')
    if width % 2 or height % 2 or min(width, height, fps) <= 0:
        raise ValueError('Expected even dimensions and positive frame rate')
    dest.parent.mkdir(parents=True, exist_ok=True)
    cache = Path(cache) if cache else dest.parent/'reel'
    cache.mkdir(parents=True, exist_ok=True)
    files = [Path(__file__), ROOT/'scripts/rt/draw.py', ROOT/'assets/Manrope.ttf', *shared]
    common = digest([width, height, fps, OPTIONS, av.__version__, av.library_versions,
                     np.__version__, skia.__version__, inspect.getsource(draw),
                     [checksum(Path(f)) for f in files]])
    keys = [digest([common, s, inputs(s) if inputs else None]) for s in shots]
    reel_key = digest(keys)
    start = time.perf_counter()
    if valid(dest, reel_key):
        print(f'Reusing complete picture ({len(shots)} shots). No encoding needed.')
        return 0
    if reuse_only:
        raise SystemExit('Picture is missing or out of date. Run render before changing the mix.')
    scene = stage = None
    clips = []
    changed = 0
    overlap = os.getenv('REEL_OVERLAP', '1') != '0'
    with TemporaryDirectory(dir=cache) as work, ThreadPoolExecutor(max_workers=1) as pool:
        for j, (s, key) in enumerate(zip(shots, keys), 1):
            clip = cache/(key+'.mp4')
            clips.append((clip, s['frames']))
            if valid(clip, key):
                continue
            if stage is None:
                scene = make_scene(width, height)
                stage = Stage(width, height)
            tick = time.perf_counter()
            print(f"Rendering {j}/{len(shots)}  {s.get('kind','')}  {s['frames']} frames", flush=True)
            tmp = Path(work)/'shot.mp4'
            _encode(tmp, stage, scene, s, draw, fps, pool if overlap else None)
            publish(tmp, clip, key)
            changed += 1
            print(f'  {time.perf_counter()-tick:.2f}s', flush=True)
    with TemporaryDirectory(dir=dest.parent) as work:
        tmp = Path(work)/'picture.mp4'
        _join(tmp, clips, fps)
        publish(tmp, dest, reel_key)
    print(f'Rendered {changed}, reused {len(shots)-changed} in {time.perf_counter()-start:.2f}s')
    return changed


def camera_keys(module, cameras):
    """Fingerprint shared module code separately from independent camera functions."""
    import ast
    tree = ast.parse(inspect.getsource(module))
    names = {camera.__name__ for camera in cameras}
    tree.body = [node for node in tree.body if not (
        isinstance(node, ast.FunctionDef) and node.name in names)]
    # Edit-list metadata is already part of every shot record. A timing change
    # shouldn't invalidate earlier scenes when the author opts into local edits.
    if getattr(module, 'LOCAL_EDITS', False):
        tree.body=[n for n in tree.body if not (isinstance(n,ast.Assign)
                   and len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
                   and n.targets[0].id in ('MOMENTS','SHOTS'))]
    shared = digest(ast.dump(tree))
    return [digest([shared, inspect.getsource(camera)]) for camera in cameras]
