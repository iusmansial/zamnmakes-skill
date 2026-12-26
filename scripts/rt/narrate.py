"""Optional local narrator. Script text stays on the machine."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import shutil
import subprocess
import sys
import urllib.request

import numpy as np
import soundfile as sf

from .align import align_narration
from .core import ROOT, checksum

RELEASE = 'https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'
FILES = {
    'kokoro-v1.0.onnx': '7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5',
    'voices-v1.0.bin': 'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d',
}


def models():
    cache = Path(os.environ.get('RT_KOKORO_DIR', ROOT / '.local-media' / 'kokoro'))
    cache.mkdir(parents=True, exist_ok=True)
    for name, expected in FILES.items():
        path = cache / name
        if not path.exists():
            with TemporaryDirectory(dir=cache) as tmp:
                part = Path(tmp) / name
                with urllib.request.urlopen(RELEASE + name, timeout=120) as src, part.open('wb') as dest:
                    shutil.copyfileobj(src, dest)
                if checksum(part) != expected:
                    raise ValueError(f'Unexpected download for {name}')
                part.replace(path)
        elif checksum(path) != expected:
            raise ValueError(f'Unexpected model file at {path}')
        yield str(path)


def record_lines(engine, lines, path, voice, lang):
    """Keep one cue per written line, even if the actor pauses within it."""
    spans = []
    with sf.SoundFile(path, 'w', 24000, 1, subtype='PCM_24') as wav:
        for index, line in enumerate(lines, 1):
            samples, rate = engine.create(line, voice=voice, lang=lang, speed=.86)
            active = np.flatnonzero(np.abs(samples) > .006)
            if rate != wav.samplerate or not len(active):
                raise ValueError(f'Check narration line {index} for missing speech or invalid sample rate')
            samples = samples[max(0, active[0]-2400):active[-1]+3600]
            # Pad to full milliseconds so the aligner never rounds into another take.
            samples = np.pad(samples, (0, -len(samples) % 24))
            start = wav.tell()
            wav.write(samples)
            spans.append((start / rate, wav.tell() / rate))
    return spans


def narrate(args):
    lines = [s.strip() for s in args.script.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    if not lines:
        raise SystemExit('Write one spoken phrase per line before running narrate.')
    # Keep the optional neural runtime out of the renderer and the portable bundle.
    try:
        from kokoro_onnx import Kokoro
    except ModuleNotFoundError as exc:
        if exc.name != 'kokoro_onnx' or os.environ.get('RT_NARRATOR_CHILD'):
            raise
        run = subprocess.run(['uv', 'run', '--project', str(ROOT), '--frozen', '--with',
                              'kokoro-onnx==0.7.0', 'python', str(ROOT / 'scripts/direct.py'),
                              *sys.argv[1:]], env=dict(os.environ, RT_NARRATOR_CHILD='1'))
        raise SystemExit(run.returncode)
    with TemporaryDirectory() as tmp:
        raw = Path(tmp) / 'read.wav'
        phrases = record_lines(Kokoro(*models()), lines, raw, args.voice, args.lang)
        return align_narration(raw, args.project, args.target, script=lines, phrases=phrases,
                               reveal_indices=args.reveals, reveal_pause=args.pause,
                               lead_in=args.lead_in, tail_out=args.tail_out, update_mix=True)
