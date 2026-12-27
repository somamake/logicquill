#!/usr/bin/env python3
"""Puts the draw.io web app into drawio/ next to this file (run through install.sh, on Windows install.bat), and says what else is missing.
draw.io is not part of this repository: its release file draw.war is downloaded from GitHub and checked against
the checksum below, so the version is the one LogicQuill is tested with. Python packages are not needed."""
import argparse,hashlib,os,platform,shutil,ssl,subprocess,sys,tempfile,urllib.error,urllib.request,zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parent
VERSION='32.8.3'
URL=f'https://github.com/jgraph/drawio/releases/download/v{VERSION}/draw.war'
SHA256='2aaaa5f736f2db4ab25c24ded49869d00a631856bc7f54bb23a22478fbf65470'  # as published with the release
MARK='.logicquill-version'  # in drawio/: which version was put there

def say(*a):print(*a,flush=True)

def script(name,windows=None):
 """How the person runs start or install here: ./start.sh, or start.bat on Windows (docs/windows-decisions.md)."""
 return f'{name}.bat' if (os.name=='nt' if windows is None else windows) else f'./{name}.sh'

def system():
 """'mac', 'windows', 'apt', 'dnf' or None: how this machine installs programs."""
 if platform.system()=='Darwin':return 'mac'
 if os.name=='nt':return 'windows'
 for name in ('apt','dnf'):
  if shutil.which(name):return name
 return None

# Where winget install Icarus.Verilog puts it (the installer of bleyer.org); winget does not add it to PATH
WINDOWS_ICARUS=Path('C:/iverilog/bin')
def add_to_path(folder):return f'add {folder} to Path of your user (Windows settings: search for "environment variables"), then open a new terminal'

def icarus_hint(how):
 if how=='windows':return 'winget install Icarus.Verilog\n  then '+add_to_path(WINDOWS_ICARUS)
 return {'apt':'sudo apt install iverilog','dnf':'sudo dnf install iverilog','mac':'brew install icarus-verilog'}.get(how,'see https://steveicarus.github.io/iverilog/usage/installation.html')

def icarus(how,which=shutil.which,installed=None):
 """What to tell about Icarus Verilog."""
 if which('iverilog') and which('vvp'):return 'Icarus Verilog: found'
 if how=='windows' and (installed if installed is not None else (WINDOWS_ICARUS/'iverilog.exe').is_file()):return f'Icarus Verilog is in {WINDOWS_ICARUS} but not on PATH: simulation does not work until you '+add_to_path(WINDOWS_ICARUS)
 return f'Icarus Verilog is missing: drawing works, simulation does not. Install it with:\n  {icarus_hint(how)}'

def installed(dest):
 m=dest/MARK
 return m.read_text(encoding='utf-8').strip() if (dest/'index.html').is_file() and m.is_file() else None

def fetch(url,to,windows=None):
 say(f'Downloading draw.io {VERSION} (about 55 MB) from {url}')
 try:get(url,to)
 except urllib.error.URLError as e:
  # Python on Windows sees only the root certificates that Windows has fetched already, and Windows fetches one when
  # it is first needed by its own programs: then curl.exe of Windows can download. The checksum is checked as before.
  curl=shutil.which('curl.exe')
  if not (isinstance(e.reason,ssl.SSLCertVerificationError) and (os.name=='nt' if windows is None else windows) and curl):raise
  say('Python could not check the certificate of the download site; downloading with curl.exe of Windows instead')
  r=subprocess.run([curl,'-fL','--retry','2','-o',str(to),url])
  if r.returncode:raise OSError(f'curl.exe failed too (exit code {r.returncode})') from e

def get(url,to):
 with urllib.request.urlopen(url,timeout=60) as r,open(to,'wb') as f:
  total=int(r.headers.get('Content-Length') or 0);got=0;shown=-1
  while True:
   b=r.read(1<<20)
   if not b:break
   f.write(b);got+=len(b)
   if total and got*10//total!=shown:shown=got*10//total;print(f'\r  {got*100//total}%',end='',file=sys.stderr,flush=True)
 if total:print(file=sys.stderr)

def digest(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def unpack(war,dest,version):
 """Unpacks into a new folder beside dest and swaps it in only when complete: a broken download leaves the old one."""
 new=Path(tempfile.mkdtemp(prefix='.drawio-',dir=dest.parent))
 try:
  with zipfile.ZipFile(war) as z:z.extractall(new)  # extractall drops absolute paths and '..'
  if not (new/'index.html').is_file():raise SystemExit(f'{war} is not the draw.io web app: it has no index.html')
  (new/MARK).write_text(version+'\n',encoding='utf-8')
  if dest.exists():
   old=dest.with_name(dest.name+'.old');shutil.rmtree(old,ignore_errors=True);dest.rename(old);new.rename(dest);shutil.rmtree(old,ignore_errors=True)
  else:new.rename(dest)
 finally:shutil.rmtree(new,ignore_errors=True)

CMD_MARK='rem Made by LogicQuill (install.py --command)'

def link(bin_dir,path=None,windows=None):
 """bin_dir/logicquill -> logicquill.py of this folder, so an AI can call it from any folder. Replaces only a link
 to logicquill.py (e.g. of another copy of LogicQuill), nothing else. Returns what to tell the person.
 On Windows, where only some users may make links, it is bin_dir/logicquill.cmd that calls logicquill.py."""
 if os.name=='nt' if windows is None else windows:return command_file(Path(bin_dir),path)
 bin_dir=Path(bin_dir);to=bin_dir/'logicquill';me=ROOT/'logicquill.py'
 if to.is_symlink() and Path(os.readlink(to)).name!='logicquill.py' or to.exists() and not to.is_symlink():raise SystemExit(f'{to} exists and is not a link to logicquill.py: remove it yourself first, or skip --command')
 bin_dir.mkdir(parents=True,exist_ok=True)
 if to.is_symlink():to.unlink()
 to.symlink_to(me)
 dirs=[Path(p).expanduser().resolve() for p in (path if path is not None else os.environ.get('PATH','')).split(os.pathsep) if p]
 out=f'The command logicquill is {to} -> {me}'
 if bin_dir.resolve() not in dirs:out+=f'\n{bin_dir} is not on PATH: add it (e.g. in ~/.profile: export PATH="{bin_dir}:$PATH") and open a new terminal'
 return out

def command_file(bin_dir,path=None):
 """bin_dir/logicquill.cmd, which runs logicquill.py of this folder with this Python. Replaces only one made here."""
 to=bin_dir/'logicquill.cmd';me=ROOT/'logicquill.py'
 if to.exists() and (not to.is_file() or CMD_MARK not in to.read_text(encoding='utf-8',errors='replace')):raise SystemExit(f'{to} exists and was not made by LogicQuill: remove it yourself first, or skip --command')
 bin_dir.mkdir(parents=True,exist_ok=True)
 # LOGICQUILL_COMMAND tells logicquill.py guide that it was called as logicquill
 to.write_bytes(f'@echo off\r\n{CMD_MARK}\r\nsetlocal\r\nset LOGICQUILL_COMMAND=logicquill\r\n"{sys.executable}" "{me}" %*\r\n'.encode('utf-8'))
 dirs=[os.path.normcase(str(Path(p).expanduser().resolve())) for p in (path if path is not None else os.environ.get('PATH','')).split(os.pathsep) if p]
 out=f'The command logicquill is {to}, which runs {me}'
 if os.path.normcase(str(bin_dir.resolve())) not in dirs:out+=f'\n{bin_dir} is not on PATH: '+add_to_path(bin_dir)
 return out

def main(argv=None,url=URL,sha=SHA256,version=VERSION,dest=None,bin_dir=None):
 a=argparse.ArgumentParser(description=f'Put draw.io {VERSION} into drawio/ and check what else LogicQuill needs.')
 a.add_argument('--war',metavar='FILE',help='use this draw.war instead of downloading it (it must be the same version)')
 a.add_argument('--force',action='store_true',help='install draw.io again even if it is there')
 a.add_argument('--command',action='store_true',help='also make the command logicquill (a link in ~/.local/bin; on Windows logicquill.cmd there), for an AI that works in the folder of a drawing')
 o=a.parse_args(argv);dest=Path(dest or ROOT/'drawio')
 if not o.force and installed(dest)==version:say(f'draw.io {version} is already in {dest}')
 else:
  with tempfile.TemporaryDirectory(dir=dest.parent) as t:
   war=Path(o.war).expanduser() if o.war else Path(t)/'draw.war'
   if not o.war:
    try:fetch(url,war)
    except OSError as e:raise SystemExit(f'Could not download draw.io: {e}\nDownload {url} yourself and run: {script("install")} --war draw.war')
   if digest(war)!=sha:raise SystemExit(f'{war} is not draw.io {version} as released (checksum differs): nothing was installed')
   unpack(war,dest,version)
  say(f'draw.io {version} is in {dest}')
 say(icarus(system()))
 if o.command:say(link(bin_dir or Path.home()/'.local'/'bin'))
 say(f'Start LogicQuill with: {script("start")}')
 return 0

if __name__=='__main__':sys.exit(main())
