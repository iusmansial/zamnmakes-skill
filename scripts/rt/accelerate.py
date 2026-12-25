"""Optional Intel video engine for decoding, resizing and encoding viewing copies.
The reference master remains x264 CRF 17. No global driver configuration.
"""
import os,shutil,subprocess as sp,re,sys,json,time
from pathlib import Path
from tempfile import TemporaryDirectory
from .core import ROOT,FPS

def kit():
    base=ROOT/'.local-media'
    lib='usr/lib/x86_64-linux-gnu'
    env=os.environ.copy()
    exe=os.environ.get('RT_FFMPEG') or shutil.which('ffmpeg')
    if (base/'usr/bin/ffmpeg').exists() and not os.environ.get('RT_FFMPEG'):
        exe=str(base/'usr/bin/ffmpeg')
        env.update(LD_LIBRARY_PATH=str(base/lib)+(':'+env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else ''),
                   LIBVA_DRIVERS_PATH=str(base/'full'/lib/'dri'),LIBVA_DRIVER_NAME='iHD')
    device=Path(os.getenv('RT_DEVICE','/dev/dri/renderD128'))
    if not exe or not device.exists() or os.getenv('RT_GPU')=='0':
        return None
    return [exe,'-hide_banner','-nostdin','-nostats','-xerror','-hwaccel','vaapi',
            '-hwaccel_device',str(device),'-hwaccel_output_format','vaapi'],env

def hardware(path,frames,watch=None):
    """Check exact frame PTS at the decoder output on GPU surfaces."""
    options=kit()
    if not options:return False
    pre,env=options
    cmd=pre+['-copyts','-i',str(path),'-map','0:v:0']
    vf='showinfo=checksum=0'
    if watch:
        cmd+=['-map','0:a:0','-map','0:s?','-vf',vf+',scale_vaapi=w=960:h=540:format=nv12',
              '-c:v','h264_vaapi','-qp','17','-bf','0','-g','60','-fps_mode','passthrough',
              '-c:a','copy','-c:s','copy','-movflags','+faststart','-y',str(watch)]
    else:
        cmd+=['-vf',vf,'-an','-sn','-c:v','wrapped_avframe','-fps_mode','passthrough','-f','null','-']
    try:
        run=sp.run(cmd,stdout=sp.DEVNULL,stderr=sp.PIPE,env=env,timeout=max(45,frames/4))
    except (OSError,sp.TimeoutExpired):return False
    if run.returncode:return False
    tb=re.search(rb'config in time_base: (\d+)/(\d+)',run.stderr)
    if not tb:return False
    a,b=map(int,tb.groups())
    lines=re.findall(rb'n:\s*(\d+) pts:\s*(-?\d+) pts_time:[^\n]*?fmt:vaapi',run.stderr)
    if len(lines)!=frames:return False
    return all(int(n)==i and int(pts)*a*FPS==i*b for i,(n,pts) in enumerate(lines))

def light(path,out):
    import av
    with av.open(str(path)) as f:
        frames=f.streams.video[0].frames
        subs=len(f.streams.subtitles)
        if f.streams.video[0].average_rate!=FPS or not frames:raise ValueError('Expected 30 fps master')
    t=time.monotonic()
    out=Path(out)
    if Path(path).resolve()==out.resolve():raise ValueError('Use a separate viewing copy path')
    out.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=out.parent) as td:
        q=Path(td)/'small.mp4'
        gpu=hardware(path,frames,q)
        if not gpu:
            sp.run(['ffmpeg','-y','-v','error','-nostdin','-threads','1','-filter_threads','1','-i',str(path),
                    '-map','0:v:0','-map','0:a:0','-map','0:s?','-vf','scale=960:540:flags=fast_bilinear',
                    '-c:v','libx264','-preset','veryfast','-threads','1','-crf','20','-pix_fmt','yuv420p',
                    '-c:a','copy','-c:s','copy','-movflags','+faststart',str(q)],check=True)
        with av.open(str(q)) as f:
            v=f.streams.video[0]
            if (v.width,v.height,v.frames,v.average_rate,len(f.streams.subtitles))!=(960,540,frames,FPS,subs):
                raise ValueError('Viewing copy failed stream checks')
            if abs(f.streams.audio[0].duration*f.streams.audio[0].time_base-frames/FPS)>1/FPS:
                raise ValueError('Viewing copy audio duration')
        q.replace(out)
    report=dict(engine='vaapi' if gpu else 'cpu',frames=frames,elapsed=round(time.monotonic()-t,3),size=out.stat().st_size)
    out.with_suffix('.json').write_text(json.dumps(report,indent=2))
    return report

def doctor():
    import av
    report=dict(python=sys.version.split()[0],ffmpeg=shutil.which('ffmpeg'),gpu_decode=False,gpu_scale_encode=False,
                master='libx264 CRF 17',device=os.getenv('RT_DEVICE','/dev/dri/renderD128'))
    if kit():
        with TemporaryDirectory() as td:
            movie=ROOT/'references/downline.mp4'
            with av.open(str(movie)) as f:frames=f.streams.video[0].frames
            report['gpu_decode']=hardware(movie,frames)
            report['gpu_scale_encode']=hardware(movie,frames,Path(td)/'probe.mp4')
    return report
