"""Portable entry point. Run 'uv run --frozen python scripts/direct.py --help' from the skill directory."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import sys,argparse,json,shutil,subprocess
from pathlib import Path
from rt.core import ROOT,ASSETS,checksum

def _fast_dispatch():
    if len(sys.argv) < 2 or sys.argv[1] not in ('find', 'cheat', 'inspect', 'package'):
        return False
    from rt import index
    fp = argparse.ArgumentParser(prog=Path(sys.argv[0]).name)
    fcmd = fp.add_subparsers(dest='op', required=True)
    index.cmdline(fcmd)
    fargs = fp.parse_args()
    fargs.dispatch(fargs)
    return True

def main():
    if _fast_dispatch():
        return
    from rt.ledger import context,record
    p=argparse.ArgumentParser(description='Red Thread v6 • multi-plane 3D paper-cut cinema, printshop optics & token-efficient studio.')
    cmd=p.add_subparsers(dest='op',required=True)
    cmd.add_parser('brief')
    cmd.add_parser('doctor')
    chk=cmd.add_parser('check',help='Pre-flight validator for mix.json clips/trims, plates, MOMENTS, and transition deps')
    chk.add_argument('--project',type=Path,default=ASSETS)
    aln=cmd.add_parser('align',help='Convert raw narration to 48 kHz 24-bit PCM, slice phrases, insert reveal pauses, and generate SRT')
    aln.add_argument('audio',type=Path)
    aln.add_argument('--script',type=Path,help='Optional script text file for automatic captions.srt generation')
    nar=cmd.add_parser('narrate',help='Synthesize one local voice take per script line and align captions and shots')
    nar.add_argument('script',type=Path)
    nar.add_argument('--voice',default='af_heart')
    nar.add_argument('--lang',default='en-us')
    for op in (aln,nar):
        op.add_argument('--project',type=Path,required=True)
        op.add_argument('--target',type=float,required=True,help='Target film runtime in seconds (e.g. 180.0)')
        op.add_argument('--reveals',help='Optional comma-separated 0-based phrase indices before which reveal pauses land')
        op.add_argument('--pause',type=float,default=1.8,help='Quiet reveal pause length in seconds (1.4-2.2)')
        op.add_argument('--lead-in',type=float,default=0.6)
        op.add_argument('--tail-out',type=float,default=2.0)
    aln.add_argument('--channels',type=int,choices=[1,2],default=1)
    aln.add_argument('--update-mix',action='store_true',help='Write computed narration array into project mix.json')
    iso=cmd.add_parser('isolate',help='Flood-fill transparent PNG cutout extraction with watermark cleanup and edge feathering')
    iso.add_argument('src',type=Path)
    iso.add_argument('dest',type=Path)
    iso.add_argument('--frame',action='store_true',default=None,help='Seed center opening and keep 16:9 framing (no tight crop)')
    iso.add_argument('--tolerance',type=int,default=26)
    iso.add_argument('--feather',type=float,default=1.0)
    iso.add_argument('--hole',nargs=2,type=float,action='append',metavar=('X','Y'),
                     help='Open one enclosed background area at source fractions 0..1 (repeatable, single file)')
    iso.add_argument('--no-crop',action='store_true')
    iso.add_argument('--no-watermark-clean',action='store_true')
    iso.add_argument('--sticker-border',type=int,default=0)
    pst=cmd.add_parser('poster',help='Export a bespoke 16:9 poster thumbnail from the film')
    pst.add_argument('--project',type=Path,default=ASSETS)
    pst.add_argument('--out',type=Path)
    pst.add_argument('--time',type=float,help='Hero moment timestamp in seconds (auto-selected if omitted)')
    pst.add_argument('--title',help='Optional Swiss title lockup overlay')
    pst.add_argument('--subtitle',help='Optional accent sub-label overlay')
    light=cmd.add_parser('watch')
    light.add_argument('movie',type=Path)
    light.add_argument('--out',type=Path)
    light.add_argument('--compact',action='store_true',help='Use the smaller CPU review encode')
    note=cmd.add_parser('remember')
    note.add_argument('key')
    note.add_argument('decision')
    note.add_argument('--why',required=True)
    mode=note.add_mutually_exclusive_group()
    mode.add_argument('--approved',action='store_true')
    mode.add_argument('--state',choices=['trial','approved','rejected','success'])
    note.add_argument('--source')
    assemble=cmd.add_parser('assemble')
    assemble.add_argument('projects',nargs='+',type=Path)
    assemble.add_argument('--out',type=Path,required=True)
    assemble.add_argument('--repeats',action='store_true')
    assemble.add_argument('--compact',action='store_true',help='Also export Drive-ready 720p H.264 MP4 under 8 MB')
    assemble.add_argument('--max-mb',type=float,default=8.0)
    from rt.chapters import assemble as join_chapters
    assemble.set_defaults(dispatch=join_chapters)
    new=cmd.add_parser('new')
    new.add_argument('folder',type=Path)
    new.add_argument('--from',dest='template',choices=['starter','reply','downline','tide','v6-diorama','signal'],default='starter')
    for op in ('board','draft','render','mix','verify'):
        q=cmd.add_parser(op)
        q.add_argument('--project',type=Path,default=ASSETS)
        q.add_argument('--out',type=Path)
        if op=='board':
            q.add_argument('--guides',action='store_true',help='Overlay safe-framing eyeline and title guides')
            q.add_argument('--labels',action='store_true',help='Stamp shot name and timestamp onto each panel')
            q.add_argument('--cols',type=int,help='Override panel column count (default 3, or 4 for >18 panels)')
            q.add_argument('--shot',help='Render 3 keyframes for specific comma-separated shot kind(s) only')
            q.add_argument('--times',help='Render exact comma-separated timestamps in seconds (e.g. 1.2,4.5,8.0)')
            q.add_argument('--width',type=int,default=544,help='Panel tile width in px (default 544; use 384 for compact QA)')
        if op in ('render','mix','draft'):q.add_argument('--stems',action='store_true')
        if op in ('render','mix','draft','verify'):
            q.add_argument('--allow-no-voice',action='store_true',help='Allow an intentionally unvoiced project')
        if op=='render':
            q.add_argument('--compact',action='store_true',help='Also export 720p <8 MB Drive-ready MP4 (+faststart) and 16:9 poster')
            q.add_argument('--max-mb',type=float,default=8.0)
            q.add_argument('--poster',action='store_true',help='Export bespoke 16:9 poster thumbnail')
            q.add_argument('--poster-time',type=float)
            q.add_argument('--poster-title')
            q.add_argument('--poster-subtitle')
    from rt import plan,queue,index,qa
    plan.cmdline(cmd)
    queue.cmdline(cmd)
    index.cmdline(cmd)
    qa.cmdline(cmd)
    try:
        from rt import composer
        composer.cmdline(cmd)
    except ImportError:
        pass
    args=p.parse_args()
    if hasattr(args,'dispatch'):return args.dispatch(args)
    if args.op=='doctor':
        from rt.accelerate import doctor
        print(json.dumps(doctor(),indent=2))
        return
    if args.op=='check':
        from rt.pipeline import validate_project
        report=validate_project(args.project)
        print(json.dumps(report,indent=2,ensure_ascii=False))
        if not report['ok']:raise SystemExit(1)
        return
    if args.op in ('align','narrate'):
        args.reveals=[int(v.strip()) for v in args.reveals.split(',') if v.strip()] if args.reveals else None
    if args.op=='narrate':
        from rt.narrate import narrate
        print(json.dumps(narrate(args),indent=2))
        return
    if args.op=='align':
        from rt.align import align_narration
        report=align_narration(
            args.audio,args.project,args.target,
            script=args.script,reveal_indices=args.reveals,reveal_pause=args.pause,
            lead_in=args.lead_in,tail_out=args.tail_out,
            update_mix=args.update_mix,channels=args.channels,
        )
        print(json.dumps(report,indent=2,ensure_ascii=False))
        return
    if args.op=='isolate':
        from rt.isolate import isolate_dir,isolate_image
        opts=dict(tolerance=args.tolerance,feather=args.feather,
                  clean_watermark=not args.no_watermark_clean,
                  sticker_border=args.sticker_border)
        if args.hole:
            if args.src.is_dir() or any(not 0 <= v <= 1 for point in args.hole for v in point):
                p.error('--hole needs one input file and X Y fractions between 0 and 1')
            opts['extra_seeds']=args.hole
        if args.no_crop:opts['crop']=False
        if args.src.is_dir():
            if args.frame is not None:opts['frame']=args.frame
            report=isolate_dir(args.src,args.dest,**opts)
        else:
            opts['frame']=bool(args.frame)
            report=isolate_image(args.src,args.dest,**opts)
        print(json.dumps(report,indent=2,ensure_ascii=False))
        return
    if args.op=='poster':
        from rt.picture import episode
        from rt.pipeline import export_poster
        folder=args.project.resolve()
        out_path=args.out.resolve() if args.out else ((ROOT/'build' if folder==ASSETS else folder/'build')/'poster.jpg')
        report=export_poster(episode(folder),out_path,time_s=args.time,title=args.title,subtitle=args.subtitle)
        print(json.dumps(report,indent=2,ensure_ascii=False))
        return
    if args.op=='watch':
        from rt.accelerate import light
        if args.compact:os.environ['RT_GPU']='0'
        name='compact.mp4' if args.compact else 'watch.mp4'
        print(json.dumps(light(args.movie,args.out or args.movie.with_name(name)),indent=2))
        return
    if args.op=='remember':
        record(args.key,args.decision,args.why,args.approved,state=args.state,source=args.source)
    if args.op in ('brief','remember'):
        print(json.dumps(context(),ensure_ascii=False,indent=2))
        return
    if args.op=='new':
        if args.template=='signal' and not (ASSETS/'signal/story.json').is_file():
            p.error('Signal needs the standard or full bundle. In core, use your own plates and story.json.')
        out=args.folder.resolve()
        out.mkdir(exist_ok=False,parents=True)
        for n in ('plates','voice','foley'): (out/n).mkdir()
        src=ASSETS if args.template=='reply' else ASSETS/args.template
        files = ('story.md','script.txt') if args.template=='signal' else ('film.py','mix.json','story.md')
        for name in files:
            shutil.copyfile(src/name,out/name)
        for opt_name in ('art-prompts.json','story.json','custom_shots.py'):
            if (src/opt_name).exists():
                shutil.copyfile(src/opt_name,out/opt_name)
        if args.template in ('reply','tide'):
            for sub in ('plates','voice'):
                shutil.copytree(src/sub,out/sub,dirs_exist_ok=True)
        elif args.template=='signal':
            from rt.composer import compile_project
            from rt.isolate import isolate_image
            # Keep the original coordinate system for the template's focus points.
            for name in compile_project(out/'story.json')['plates']:
                isolate_image(ASSETS/'plates'/f'{name}.png',out/'plates'/f'{name}.png',crop=False)
        elif args.template=='downline':
            for name in ('eye.png','roofs.png'):
                shutil.copyfile(ASSETS/'plates'/name,out/'plates'/name)
        (out/'direction.json').write_text(json.dumps(context(),indent=2,ensure_ascii=False),encoding='utf8')
        print(out)
        return
    from rt.picture import episode,board,timeline,render,portrait,frame_height
    from rt.delivery import deliver,check
    folder=args.project.resolve()
    out=(args.out or (ROOT/'build' if folder==ASSETS else folder/'build')).resolve()
    out.mkdir(exist_ok=True,parents=True)
    m=episode(folder)
    if args.op=='board':
        times=[float(v.strip()) for v in args.times.split(',') if v.strip()] if args.times else None
        board(m,out/'board.jpg',w=args.width,cols=args.cols,guides=args.guides,labels=args.labels,shots_filter=args.shot,times=times)
        return
    from rt.pipeline import voice_issue
    issue=voice_issue(folder,m,allow_no_voice=args.allow_no_voice)
    if issue:p.error(issue)
    draft=args.op=='draft'
    w=(360 if draft else 1080) if portrait(m) else (640 if draft else 1920)
    h=frame_height(m,w)
    # Keep draft buses away from a verified master. Retain the same review file path.
    isolated=draft and (out/'film.mp4').exists()
    location=out/'draft-bus' if isolated else out
    location.mkdir(exist_ok=True)
    path=location/('preview.mp4' if draft else 'picture.mp4')
    movie=location/('draft.mp4' if draft else 'film.mp4')
    n=sum(s['frames'] for s in timeline(m))
    report={}
    if args.op=='verify':
        report=check(movie,n,w,(folder/'voice/captions.srt').exists(),True,height=h)
    else:
        if args.op=='mix' and not path.exists():raise SystemExit('Render picture first.')
        report=render(m,folder,path,w,reuse_only=(args.op=='mix'))
        from rt.receipts import reuse
        report.update(reuse(folder,path,movie,args.stems,lambda:deliver(folder,path,movie,n,w,args.stems,height=h)))
    if isolated:
        # A hard link is safe because delivery publishes through atomic replacement.
        from tempfile import TemporaryDirectory
        with TemporaryDirectory(dir=out) as tmp:
            target=out/'draft.mp4'
            link=Path(tmp)/target.name
            try:link.hardlink_to(movie)
            except OSError:shutil.copyfile(movie,link)
            link.replace(target)
            subs=movie.with_suffix('.srt')
            if subs.exists():shutil.copyfile(subs,target.with_suffix('.srt'))
            else:target.with_suffix('.srt').unlink(missing_ok=True)
            movie=target
    if args.op=='render' and (getattr(args,'compact',False) or getattr(args,'poster',False)):
        from rt.pipeline import export_compact,export_poster
        if args.compact:
            report['compact']=export_compact(movie,out/'compact.mp4',max_mb=args.max_mb)
        report['poster']=export_poster(
            m,out/'poster.jpg',time_s=args.poster_time,
            title=args.poster_title,subtitle=args.poster_subtitle,
        )
    report['file']=movie.name
    report['style']=context()['look']
    report['version']=context()['version']
    report['revision']=context()['revision']
    report['sha256']=checksum(movie)
    data=json.dumps(report,indent=2)
    (out/(args.op+'.json')).write_text(data+'\n',encoding='utf-8')
    print(data)
    print(movie)
if __name__=='__main__':
    try:main()
    except subprocess.CalledProcessError as err:
        raise SystemExit(err.stderr or str(err))
