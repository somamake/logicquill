"""Projects on disk: <dir>/<name>.drawio (the drawing) and <dir>/<name>.scenario.json (simulation input).
Independent of the drawing format: both files are plain text here."""
import hashlib,json,os,re,tempfile
from pathlib import Path
DRAWING='.drawio';SCENARIO='.scenario.json'

def check_name(name):
 if not isinstance(name,str) or not name.strip() or len(name.encode())>200:raise ValueError('プロジェクト名を入力してください（長すぎる名前は使えません）')
 if re.search(r'[/\\:*?"<>|\x00-\x1f]',name) or name[0] in '. ' or name[-1] in '. ':raise ValueError('プロジェクト名に使えない文字があります: / \\ : * ? " < > | と、先頭・末尾の . や空白')
 return name
def paths(folder,name):check_name(name);return Path(folder)/(name+DRAWING),Path(folder)/(name+SCENARIO)
def read(p):
 try:return p.read_bytes().decode('utf-8')
 except FileNotFoundError:return None
def revision(folder,name):
 """Identifies the contents of both files (None: no such project), to notice changes made outside the tool."""
 texts=[read(p) for p in paths(folder,name)]
 return None if texts[0] is None else hashlib.sha256(json.dumps(texts).encode()).hexdigest()
def listing(folder):
 """[{name, modified}], the last saved first."""
 fs=[f for f in Path(folder).glob('*'+DRAWING) if f.is_file() and not f.name.startswith('.')]
 return [{'name':f.name[:-len(DRAWING)],'modified':f.stat().st_mtime} for f in sorted(fs,key=lambda f:-f.stat().st_mtime)]
def load(folder,name):
 d,s=paths(folder,name);text=read(d)
 if text is None:raise ValueError(f'プロジェクト {name} がありません')
 return {'name':name,'text':text,'scenario':read(s),'revision':revision(folder,name),'path':str(d)}
def write(p,text):
 """Replace p in one step: a crash or a full disk leaves the previous contents."""
 p=p.resolve();fd,tmp=tempfile.mkstemp(dir=p.parent,prefix='.'+p.name[:20]+'.',suffix='.tmp')
 try:
  with os.fdopen(fd,'wb') as f:f.write(text.encode('utf-8'));f.flush();os.fsync(f.fileno())
  os.chmod(tmp,p.stat().st_mode&0o777 if p.exists() else 0o644);os.replace(tmp,p)
 except BaseException:
  if os.path.exists(tmp):os.unlink(tmp)
  raise
def save(folder,name,text,scenario,known=None,force=False):
 """known: the revision the caller opened or last saved (None: a new project). If the files on disk are
 something else, nothing is written and {'conflict': True} is returned, unless force. A scenario that is not
 valid JSON is not written (an existing file is kept): 'scenario_error' tells why."""
 d,s=paths(folder,name);now=revision(folder,name)
 if now is not None and now!=known and not force:return {'conflict':True,'new':known is None}
 error=None
 try:
  if not isinstance(json.loads(scenario),dict):error='{ } で囲まれた JSON ではありません'
 except ValueError as e:error=str(e)
 Path(folder).mkdir(parents=True,exist_ok=True)
 write(d,text)
 if error is None:write(s,scenario)
 return {'name':name,'revision':revision(folder,name),'path':str(d),'scenario_error':error}
