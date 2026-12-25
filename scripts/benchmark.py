"""Time equivalent local full builds. Keep results independent from the episode and each other."""
from pathlib import Path
from rt.core import ROOT,checksum,load
from rt.queue import temperature
import argparse,os,sys,time,json,signal,statistics,subprocess as sp

def run(cmd,log,ceiling):
    samples=[];pauses=0;rest=0
    started=time.monotonic()
    with log.open('wb') as f:
        p=sp.Popen(cmd,stdout=f,stderr=sp.STDOUT,start_new_session=os.name!='nt',
                   env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1'})
        try:
            while p.poll() is None:
                t=temperature()
                if t is not None:
                    samples.append(t)
                    if os.name!='nt' and t>=ceiling:
                        pauses+=1
                        start=time.monotonic()
                        try:os.killpg(p.pid,signal.SIGSTOP)
                        except ProcessLookupError:break
                        try:
                            for _ in range(24):
                                time.sleep(.5)
                                if (temperature() or 0)<ceiling-9:break
                        finally:
                            os.killpg(p.pid,signal.SIGCONT)
                            rest+=time.monotonic()-start
                try:p.wait(timeout=.65)
                except sp.TimeoutExpired:pass
        except BaseException:
            if os.name!='nt' and p.poll() is None:
                os.killpg(p.pid,signal.SIGCONT)
                os.killpg(p.pid,signal.SIGTERM)
            elif p.poll() is None:p.terminate()
            p.wait()
            raise
        if p.wait():raise SystemExit('Failed. See '+str(log))
    stats=dict(seconds=round(time.monotonic()-started,3),pauses=pauses,cooling_seconds=round(rest,2))
    if samples:stats.update(start_c=samples[0],mean_c=round(statistics.mean(samples),1),peak_c=max(samples))
    return stats

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('project',type=Path)
    p.add_argument('--base',required=True,type=Path,help='Path to a trusted v2 checkout')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--ceiling',type=int,default=94)
    args=p.parse_args()
    if not 50<=args.ceiling<=98:raise SystemExit('Invalid thermal threshold')
    out=args.out.resolve();out.mkdir(parents=True)
    results={'ceiling':args.ceiling}
    for phase in ('render','verify','watch','repeat'):
        for tag,version in [('base',args.base),('studio',ROOT)]:
            dest=out/tag
            dest.mkdir(exist_ok=True)
            entry=[sys.executable,'-u',str(version/'scripts/direct.py')]
            cmd=entry+['verify' if phase=='verify' else 'render','--project',str(args.project),'--out',str(dest)]
            if phase in ('render','repeat'):cmd+=['--stems']
            if phase=='watch':
                cmd=entry+['watch',str(dest/'film.mp4')] if tag=='studio' else [
                    'ffmpeg','-nostdin','-nostats','-hide_banner','-loglevel','error','-threads','1','-filter_threads','1',
                    '-i',str(dest/'film.mp4'),'-map','0:v','-map','0:a','-map','0:s?','-vf','scale=960:540:flags=fast_bilinear',
                    '-c:v','libx264','-preset','veryfast','-threads','1','-crf','20','-pix_fmt','yuv420p',
                    '-c:a','copy','-c:s','copy','-movflags','+faststart','-y',str(dest/'watch.mp4')]
            for _ in range(20):
                if (temperature() or 0)<args.ceiling-9:break
                time.sleep(2)
            results.setdefault(tag,{})[phase]=run(cmd,dest/(phase+'.log'),args.ceiling)
            print(tag,phase,results[tag][phase],flush=True)
            if phase=='verify':results[tag]['master']=load(dest/'verify.json')
            if phase=='repeat' and checksum(dest/'film.mp4')!=results[tag]['master']['sha256']:
                raise SystemExit('The repeat changed the movie')
            (out/'results.json').write_text(json.dumps(results,indent=2))
    files=['film.mp4','picture.mp4','mix.wav','voice.wav','score.wav','fx.wav','air.wav']
    if (args.project/'voice/captions.srt').is_file():files.append('film.srt')
    def fingerprint(path):
        if path.name!='mix.wav':return checksum(path)
        # libsndfile includes a variable PEAK chunk timestamp in float WAVs.
        import soundfile as sf,hashlib
        with sf.SoundFile(path) as stream:
            key=hashlib.sha256(str((stream.samplerate,stream.channels,len(stream))).encode())
            for block in stream.blocks(blocksize=65536,dtype='float32'):key.update(block.tobytes())
            return key.hexdigest()
    results['identical']={f:fingerprint(out/'base'/f)==fingerprint(out/'studio'/f) for f in files}
    (out/'results.json').write_text(json.dumps(results,indent=2))
    if not all(results['identical'].values()):raise SystemExit('Inspect differences in results.json')
    print('Matched all master outputs.')
if __name__=='__main__':main()
