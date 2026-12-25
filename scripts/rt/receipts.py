"""Reuse a completed audio delivery only when the edit and every output still match."""
from .core import checksum,digest,ASSETS,ROOT,load
from pathlib import Path
import shutil,sys

def inputs(folder,picture,stems):
    cfg=load(folder/'mix.json')
    take=[folder/'mix.json',folder/'voice/captions.srt']
    if cfg.get('narration'):take.append(folder/'voice/voice.wav')
    for name in sorted(set(e['file'] for e in cfg['events'])):
        local=folder/'foley'/(name+'.wav')
        take.append(local if local.exists() else ASSETS/'foley'/(name+'.wav'))
    import numpy,soundfile
    take.extend([Path(__file__).with_name(s+'.py') for s in ('delivery','audio','receipts')])
    take.append(Path(shutil.which('ffmpeg') or 'ffmpeg'))
    return digest([load(picture.with_suffix('.cache.json'))['sha256'],stems,sys.version,numpy.__version__,
        soundfile.__version__,[checksum(p) if p.is_file() else None for p in take]])

def outputs(folder,movie,stems):
    files=[movie,movie.parent/'mix.wav']
    if stems:files.extend(movie.parent/(k+'.wav') for k in ['voice','fx','score','air'])
    if (folder/'voice/captions.srt').exists():files.append(movie.with_suffix('.srt'))
    return {p.name:checksum(p) for p in files}

def reuse(folder,picture,movie,stems,deliver):
    import json
    from tempfile import TemporaryDirectory
    receipt=movie.with_suffix('.receipt.json')
    key=inputs(folder,picture,stems)
    try:
        old=load(receipt)
        if old['key']==key and old['files']==outputs(folder,movie,stems):
            return dict(old['report'],delivery_reused=True)
    except (OSError,KeyError,TypeError,ValueError):pass
    result=deliver()
    if not (folder/'voice/captions.srt').exists() and movie.with_suffix('.srt').is_file():
        movie.with_suffix('.srt').unlink()
    if key!=inputs(folder,picture,stems):
        raise RuntimeError('Sound inputs changed during delivery. Run again after saving the edit.')
    with TemporaryDirectory(dir=movie.parent) as temp:
        path=Path(temp)/'receipt'
        path.write_text(json.dumps(dict(key=key,files=outputs(folder,movie,stems),report=result)))
        path.replace(receipt)
    return dict(result,delivery_reused=False)
