"""Optional user-local Ubuntu 25.04 Intel kit. Does not install packages on the system."""
import argparse,hashlib,platform,subprocess as sp,re,sys,os
from pathlib import Path
from tempfile import TemporaryDirectory
from rt.core import ROOT
PACKAGES='ffmpeg libavdevice61 libopenal1 libdc1394-25 libigdgmm12 vainfo intel-media-va-driver-non-free'.split()

def fetch(pkg,base):
    # Resolve archives only against the machine's authenticated APT metadata.
    for candidate in sp.check_output(['apt-cache','show',pkg],text=True).split('\n\n'):
        item=dict(re.findall(r'^([\w-]+): (.*)$',candidate,re.M))
        if not item.get('Filename','').startswith('pool/') or not item.get('SHA256'):continue
        dst=base/'pkg.deb'
        for site in ('old-releases','archive','security'):
            url=f'https://{site}.ubuntu.com/ubuntu/'+item['Filename']
            if sp.run(['curl','-fsSL','--proto','=https','--max-time','60',url,'-o',dst]).returncode:continue
            if hashlib.sha256(dst.read_bytes()).hexdigest()!=item['SHA256']:raise ValueError('Package hash mismatch')
            sp.run(['dpkg-deb','-x',dst,base/'kit'/('full' if pkg.endswith('non-free') else '.')],check=True)
            print(pkg,item['Version'])
            return
    raise SystemExit('Package unavailable. Keep the CPU fallback or use an existing VAAPI FFmpeg.')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--install',action='store_true',help='Include the Ubuntu non-free Intel media driver')
    target=ROOT/'.local-media'
    if not p.parse_args().install:
        print(target,*PACKAGES,sep='\n');return
    if target.exists():raise SystemExit('Existing kit kept. Run doctor.')
    if sys.platform!='linux' or platform.machine()!='x86_64' or platform.freedesktop_os_release().get('VERSION_CODENAME')!='plucky':
        raise SystemExit('Use the system VAAPI FFmpeg or CPU on other platforms.')
    with TemporaryDirectory(dir=ROOT) as tmp:
        for pkg in PACKAGES:fetch(pkg,Path(tmp))
        (Path(tmp)/'kit').rename(target)
    sp.run([sys.executable,ROOT/'scripts/direct.py','doctor'],check=True)
if __name__=='__main__':main()
