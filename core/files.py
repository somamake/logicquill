"""Drawings (.drawio) and scenarios (.json) on disk, opened and saved by path. The parts a drawing may use are in
parts/ next to it (core/parts.py). Independent of the drawing format: both are plain text here.

Only files with these two endings inside the given root folders are read or written, and a .json only if it is a
scenario: a path can come from a drawing that somebody else made."""
import hashlib,json,os,re,tempfile
from pathlib import Path,PurePath
DRAWING='.drawio';SCENARIO='.json';PARTS='parts';MAX_LISTED=1<<20
KEYS={'cycles','period','patterns','expect','clock'}

def check_name(name):
 """One folder or file name that is about to be created."""
 if not name.strip() or len(name.encode())>200:raise ValueError('名前を入力してください（長すぎる名前は使えません）')
 if re.search(r'[\\:*?"<>|\x00-\x1f]',name) or name[0] in '. ' or name[-1] in '. ':raise ValueError('名前に使えない文字があります: \\ : * ? " < > | と、先頭・末尾の . や空白')
def shown(p):
 """A path as the browser gets it: separated by / also on Windows (C:/Users/...), which Windows accepts back."""
 return (p if isinstance(p,PurePath) else Path(p)).as_posix()
def within(p,roots):return any(p==r or r in p.parents for r in roots)
def place(roots,path):
 """Absolute path with links resolved; ValueError outside the roots."""
 if not isinstance(path,(str,Path)) or not str(path) or '\0' in str(path):raise ValueError('ファイルのパスがありません')
 p=Path(path).expanduser()
 if not p.is_absolute():raise ValueError(f'{path}: 絶対パスではありません')
 p=p.resolve();roots=[Path(r).resolve() for r in roots]
 if not within(p,roots):raise ValueError(f'{p} は使えない場所です（使えるのは {", ".join(map(str,roots))} の中です。ほかの場所は、server.py を --allow フォルダ を付けて起動すると使えます）')
 return p
def file(roots,path,ext):
 p=place(roots,path)
 if p.suffix!=ext:raise ValueError(f'{p.name}: {ext} のファイルではありません')
 return p
def join(roots,folder,name,ext):
 """Path for a name typed in folder: may hold folders, or be a whole path; the ending is added."""
 name=str(name or '').strip()
 if not name or name.endswith(('/','\\')):raise ValueError('名前を入力してください')
 if not name.endswith(ext):name+=ext
 p=Path(name).expanduser()
 if not p.is_absolute() and (p.drive or p.root):check_name(name)  # Windows: a:b or \\x would leave the folder
 p=place(roots,p if p.is_absolute() else Path(folder)/p);q=p
 while not q.exists():check_name(q.name);q=q.parent
 if not q.is_dir() and q!=p or p.is_dir():raise ValueError(f'{q} には保存できません')
 return shown(p)
def is_scenario(text):
 try:v=json.loads(text)
 except ValueError:return False
 return isinstance(v,dict) and (not v or bool(KEYS&set(v)))
def listing(roots,folder,ext):
 """{'dir', 'up', 'folders': [{name, path}], 'files': [{name, path, modified}]}; a folder that does not exist yet is
 empty. dir '' lists the root folders, if there are several."""
 roots=list(dict.fromkeys(Path(r).resolve() for r in roots));tops=[r for r in roots if not any(o in r.parents for o in roots)]
 if not folder:return {'dir':'','up':None,'folders':[{'name':shown(r),'path':shown(r)} for r in tops],'files':[]}
 d=place(roots,folder);out={'dir':shown(d),'up':shown(d.parent) if within(d.parent,roots) else '' if len(tops)>1 else None,'folders':[],'files':[]}
 try:entries=sorted(d.iterdir(),key=lambda p:p.name.lower()) if d.is_dir() else []
 except PermissionError:raise ValueError(f'{d} を開く権限がありません')
 for p in entries:
  try:
   if p.name.startswith('.') or not within(p.resolve(),roots):continue
   if p.is_dir():out['folders'].append({'name':p.name,'path':shown(p)})
   elif p.suffix==ext and p.is_file():
    if ext==SCENARIO and (p.stat().st_size>MAX_LISTED or not is_scenario(read(p))):continue
    out['files'].append({'name':p.name,'path':shown(p),'modified':p.stat().st_mtime})
  except (OSError,ValueError):continue
 return out
def read(p):
 try:return p.read_bytes().decode('utf-8')
 except FileNotFoundError:return None
def revision(text):
 """Identifies the contents (None: no such file), to notice changes made outside the tool."""
 return None if text is None else hashlib.sha256(text.encode()).hexdigest()
def load(roots,path,ext):
 p=file(roots,path,ext);text=read(p)
 if text is None:raise ValueError(f'{p} がありません')
 if ext==SCENARIO and not is_scenario(text):raise ValueError(f'{p} はシナリオの JSON ではありません')
 return {'path':shown(p),'text':text,'revision':revision(text)}
def write(p,text):
 """Replace p in one step: a crash or a full disk leaves the previous contents."""
 p=p.resolve();fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.'+p.name[:20]+'.',suffix='.tmp')
 try:
  with os.fdopen(fd,'wb') as f:f.write(text.encode('utf-8'));f.flush();os.fsync(f.fileno())
  os.chmod(tmp,p.stat().st_mode&0o777 if p.exists() else 0o644);os.replace(tmp,p)
 except BaseException:
  if os.path.exists(tmp):os.unlink(tmp)
  raise
def save(roots,path,text,ext,known=None,force=False):
 """known: the revision the caller opened or last saved (None: a new file). If the file on disk is something else,
 nothing is written and {'conflict': True} is returned, unless force."""
 p=file(roots,path,ext);old=read(p)
 if ext==SCENARIO:
  try:ok=isinstance(json.loads(text),dict);why='{ } で囲まれた JSON ではありません'
  except ValueError as e:ok=False;why=str(e)
  if not ok:raise ValueError('JSON が不正です: '+why)
  # Another tool's .json is never replaced; one that is not readable as JSON may be a scenario with a typing error.
  if old is not None:
   try:other=json.loads(old) is not None and not is_scenario(old)
   except ValueError:other=False
   if other:raise ValueError(f'{p} はシナリオではない JSON なので、上書きしません')
 if old is not None and revision(old)!=known and not force:return {'conflict':True,'new':known is None}
 p.parent.mkdir(parents=True,exist_ok=True);write(p,text)
 return {'path':shown(p),'revision':revision(text)}
def parts_dir(roots,path):
 """The parts a drawing may use: parts/ in its own folder."""
 return file(roots,path,DRAWING).parent/PARTS
