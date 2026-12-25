"""One local worker, crash recovery, serialized heat-aware chapter builds."""
from contextlib import contextmanager
import sys,os,time,sqlite3,subprocess as sp,json,signal,shutil,uuid,platform
from pathlib import Path
from .core import ROOT

ENTRY=ROOT/'scripts/direct.py'
def temperature():
    # Prefer the CPU package sensor. Never use a specific zone number.
    values=[]
    for f in Path('/sys/class/thermal').glob('thermal_zone*/type'):
        try:
            if f.read_text().strip() in ('x86_pkg_temp','cpu-thermal','cpu_thermal','soc_thermal'):
                values.append(int((f.parent/'temp').read_text())/1000)
        except (OSError,ValueError):pass
    return max(values,default=None)

def connect(folder):
    folder.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(folder/'queue.db',timeout=20,isolation_level=None)
    db.row_factory=sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS jobs(
        id INTEGER PRIMARY KEY, project TEXT, destination TEXT, action TEXT,
        state TEXT, updated REAL, detail TEXT, attempts INTEGER DEFAULT 0)""")
    return db

def cmdline(cmd):
    for act in ('enqueue','work','status','retry','pause','resume'):
        op=cmd.add_parser(act)
        op.add_argument('--queue',type=Path,default=ROOT/'.studio')
        if act=='enqueue':
            op.add_argument('projects',nargs='+',type=Path)
            op.add_argument('--action',choices=['draft','render','mix','verify','watch'],default='render')
            op.add_argument('--out',type=Path)
        elif act=='work':
            op.add_argument('--background',action='store_true')
            op.add_argument('--idle',type=int,default=0,help='Seconds to wait for more chapters')
            op.add_argument('--quota',type=int,default=72,help='Percent of one logical CPU on Linux with systemd')
            op.add_argument('--ceiling',type=int,default=94)
        elif act=='retry':op.add_argument('id',type=int)
        elif act=='status':op.add_argument('--limit',type=int,default=12)
        op.set_defaults(dispatch=run)

@contextmanager
def lock(folder):
    with (folder/'worker.lock').open('a+b') as f:
        try:
            if os.name=='nt':
                import msvcrt
                f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:raise SystemExit('A worker already owns this queue')
        yield

def launch(args,folder):
    if not 50<=args.ceiling<=98 or not 10<=args.quota<=400 or args.idle<0:
        raise SystemExit('Choose a valid CPU quota, idle time and package threshold')
    command=[sys.executable,str(ENTRY),'work','--queue',str(folder),'--idle',str(args.idle),
             '--quota',str(args.quota),'--ceiling',str(args.ceiling)]
    if sys.platform.startswith('linux') and shutil.which('systemd-run'):
        service='red-thread-'+uuid.uuid4().hex[:9]
        run=sp.run(['systemd-run','--user','--collect','--unit='+service,
                    '-p',f'CPUQuota={args.quota}%','-p','CPUQuotaPeriodSec=20ms','-p','Nice=12',
                    '-p','StandardOutput=append:'+str(folder/'worker.log'),
                    '-p','StandardError=inherit','--setenv=PATH='+os.environ['PATH'],
                    *['--setenv='+k+'='+os.environ[k] for k in ('RT_GPU','RT_FFMPEG','RT_DEVICE') if k in os.environ],
                    *command],capture_output=True)
        if run.returncode==0:
            print('Started',service,'at',args.quota,'% CPU');return
    kw=dict(start_new_session=True) if os.name!='nt' else dict(creationflags=sp.CREATE_NEW_PROCESS_GROUP|sp.DETACHED_PROCESS)
    with (folder/'worker.log').open('ab') as log:
        p=sp.Popen(command,stdin=sp.DEVNULL,stdout=log,stderr=log,**kw)
    print('Started',p.pid,'without a systemd CPU quota')

class ThermalGate:
    """A warm idle floor should not stall a chapter that can safely resume."""
    def __init__(self,ceiling):
        self.ceiling=ceiling
        self.since=None
        self.low=0

    def hold(self,heat,now):
        if heat is None or heat<self.ceiling-8:
            self.since=None
            self.low=0
            return False
        if heat>=self.ceiling and self.since is None:
            self.since=now
        if self.since is None:return False
        self.low=self.low+1 if heat<self.ceiling-2 else 0
        if now-self.since>=12 and self.low>=2:
            self.since=None
            self.low=0
            return False
        return True

def execute(row,args,folder,status):
    project,dest=Path(row['project']),Path(row['destination'])
    cmd=row['action']
    name=folder/('job-%04d.log'%row['id'])
    steps=[cmd,'verify'] if cmd in ('render','mix') else [cmd]
    with name.open('ab',buffering=0) as log:
        for step in steps:
            a=[sys.executable,'-u',str(ENTRY),step]
            if step=='watch':a.extend([str(dest/'film.mp4'),'--out',str(dest/'watch.mp4')])
            else:a.extend(['--project',str(project),'--out',str(dest)])
            if step in ('render','mix'):a.append('--stems')
            status('running',step)
            child=sp.Popen(a,stdout=log,stderr=log,start_new_session=os.name!='nt')
            paused=False
            gate=ThermalGate(args.ceiling)
            try:
                while child.poll() is None:
                    if os.name!='nt':
                        heat=temperature()
                        cool=gate.hold(heat,time.monotonic())
                        hold=cool or (folder/'paused').exists()
                        if hold!=paused:
                            try:os.killpg(child.pid,signal.SIGSTOP if hold else signal.SIGCONT)
                            except ProcessLookupError:break
                            paused=hold
                            status('paused' if hold else 'running',step+(' • cooling' if cool else ''))
                    try:child.wait(timeout=1)
                    except sp.TimeoutExpired:pass
            except BaseException:
                if os.name!='nt' and child.poll() is None:
                    os.killpg(child.pid,signal.SIGCONT)
                    os.killpg(child.pid,signal.SIGTERM)
                elif child.poll() is None:child.terminate()
                child.wait()
                raise
            if child.wait()!=0:raise RuntimeError(f'{step} failed • see {name.name}')

def worker(args,db,folder):
    if args.background:return launch(args,folder)
    if not 50<=args.ceiling<=98:raise SystemExit('Choose a temperature threshold from 50 to 98')
    failed=0
    with lock(folder):
        db.execute("UPDATE jobs SET state='pending',detail='resuming' WHERE state IN ('running','paused')")
        last=time.monotonic()
        while True:
            if (folder/'paused').exists():time.sleep(1);continue
            row=db.execute("SELECT * FROM jobs WHERE state='pending' ORDER BY id LIMIT 1").fetchone()
            if not row:
                if time.monotonic()-last>=args.idle:break
                time.sleep(1);continue
            def status(state,detail):
                db.execute('UPDATE jobs SET state=?,updated=?,detail=? WHERE id=?',(state,time.time(),detail,row['id']))
            db.execute("UPDATE jobs SET attempts=attempts+1 WHERE id=?",(row['id'],))
            try:
                execute(row,args,folder,status)
                status('done','checked' if row['action'] in ('render','mix','verify') else 'ready')
            except Exception as e:status('failed',str(e));failed+=1
            except BaseException:status('pending','interrupted');raise
            last=time.monotonic()
    if failed:raise SystemExit(f'{failed} job(s) failed. See status.')

def run(args):
    folder=args.queue.resolve()
    db=connect(folder)
    try:
        if args.op=='work':return worker(args,db,folder)
        if args.op=='pause':(folder/'paused').touch()
        if args.op=='resume':(folder/'paused').unlink(missing_ok=True)
        if args.op=='enqueue':
            if args.out and len(args.projects)>1:raise SystemExit('Use one output per chapter')
            for p in args.projects:
                p=p.resolve()
                if not (p/'film.py').is_file():raise SystemExit('Missing film.py in '+str(p))
                out=(args.out or p/'build').resolve()
                db.execute("INSERT INTO jobs(project,destination,action,state,updated,detail) VALUES (?,?,?,'pending',?,'ready')",
                           (str(p),str(out),args.action,time.time()))
        if args.op=='retry':
            if not db.execute("UPDATE jobs SET state='pending',updated=?,detail='retry' WHERE id=? AND state='failed'",(time.time(),args.id)).rowcount:
                raise SystemExit('No failed job with that number')
        rows=db.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?",(max(1,getattr(args,'limit',8)),))
        print(json.dumps(dict(paused=(folder/'paused').exists(),cpu_c=temperature(),jobs=[dict(r) for r in rows]),indent=2))
    finally:db.close()
