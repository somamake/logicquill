from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,json,os,shutil,subprocess,sys,threading,urllib.parse,webbrowser
import assist
from install import script
from core import ir
from core.ir import ROOT,library,validate
from core import files,parts
from adapters import rtl,drawio,edit,symbols,verilog
from simulation.run import run
DRAWIO_PREFIX='/drawio'
EXT={'drawing':files.DRAWING,'scenario':files.SCENARIO}
# Everything is served from this machine; the browser is told to refuse any other host (draw.io has menu
# items that use online services, and a drawing may contain image URLs).
CSP="default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; form-action 'self'"
def examples():
 """Samples in examples/: a design (.json, laid out by export) or a drawing (.drawio, kept as drawn, e.g.
 with waypoints on feedback wires). examples/scenarios/<name>.json is the matching simulation scenario."""
 return {p.stem:p for p in sorted((ROOT/'examples').glob('*.drawio'))+sorted((ROOT/'examples').glob('*.json'))}
def example_design(f):return json.loads(f.read_text(encoding='utf-8')) if f.suffix=='.json' else drawio.load(f.read_text(encoding='utf-8'))
def generate(d):
 text=rtl.generate(d);bad=verilog.part_errors(d)
 if bad:raise ValueError('\n'.join(bad))
 return {'text':text}
def project_parts(folder):
 """Parts of the current project for the side panel and the palette."""
 own=ir.PROJECT.get();out=[]
 if own is None:return {'dir':None,'parts':[]}
 for n,m in own[0].items():
  try:entries=drawio.part_entries(n,m);err=None
  except Exception as e:entries=[];err=f'component.json: 記号を作れません（{e}）'
  out.append({'name':n,'label':m['label'],'description':str(m.get('description','')),'ports':m['ports'],'parameters':m['parameters'],'error':err or ' / '.join(verilog.mismatch(m)) or None,'entries':entries,'draft':False})
 for n,e in own[1].items():out.append({'name':n,'label':n,'description':'','ports':[],'parameters':{},'error':e,'entries':[],'draft':bool(parts.sources(folder/n,n)) and not (folder/n/'component.json').exists()})
 return {'dir':files.shown(folder),'parts':out}
def draft(folder,name):
 if folder is None or name not in ir.PROJECT.get()[1]:raise ValueError('部品がありません')
 return verilog.draft(folder/name)
def open_drawing(roots,path):
 """A drawing with the scenarios of its pages: {page id: {path, text, revision} | {path, error}}. Without any record
 (v1.3.0 and before) the scenario is <drawing>.scenario.json, for the target page ('legacy')."""
 r=files.load(roots,path,files.DRAWING);at=Path(r['path']).parent;out={};ps=drawio.pages(r['text'])
 def one(p):
  try:return files.load(roots,p,files.SCENARIO)
  except (ValueError,OSError) as e:return {'path':files.shown(os.path.normpath(p)),'error':str(e)}
 for p in ps:
  if p['scenario'] and p['id']:out[p['id']]=one(at/p['scenario'])
 old=Path(r['path']).with_suffix('.scenario.json')
 return {**r,'scenarios':out,'legacy':one(old) if not out and old.is_file() else None}
def save_drawing(roots,b):
 """Scenario paths are recorded relative to the drawing, so that the folder can be moved."""
 p=files.file(roots,b['path'],files.DRAWING);rel={k:Path(os.path.relpath(v,p.parent)).as_posix() for k,v in (b.get('scenarios') or {}).items()}
 return files.save(roots,p,drawio.set_scenarios(drawio.set_top(b['text'],b.get('top')),rel),files.DRAWING,b.get('revision'),b.get('force',False))
class Handler(SimpleHTTPRequestHandler):
 # Directory of a separately obtained draw.io webapp, served same-origin under /drawio/
 # so the RTL bridge plugin can be injected (undoable edits, module palette).
 drawio_dir=None
 projects_dir=None  # where the file dialog starts (--projects)
 allow=()           # more folders that may be used (--allow)
 @property
 def roots(self):return [Path.home(),self.projects_dir,*self.allow]
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'frontend'),**kw)
 def translate_path(self,path):
  p=path.split('?',1)[0].split('#',1)[0]
  if self.drawio_dir and (p==DRAWIO_PREFIX or p.startswith(DRAWIO_PREFIX+'/')):
   saved=self.directory;self.directory=str(self.drawio_dir)
   try:return super().translate_path(path[len(DRAWIO_PREFIX):] or '/')
   finally:self.directory=saved
  return super().translate_path(path)
 # no-cache: the browser asks each time whether a file has changed (304 if not), so that a new version is used at once.
 def end_headers(self):self.send_header('Content-Security-Policy',CSP);self.send_header('Cache-Control','no-cache');super().end_headers()
 def send_json(self,data,status=200):
  b=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 # The API reads and writes files of the user: only pages served by this server may call it (no other web
 # site through the browser: Origin; nor through a name that resolves to 127.0.0.1: Host).
 def allowed(self):
  host=self.headers.get('Host','');origin=self.headers.get('Origin')
  if host.rsplit(':',1)[0] in ('127.0.0.1','localhost') and origin in (None,'http://'+host):return True
  self.send_json({'error':'Forbidden'},403);return False
 def do_GET(self):
  if not self.allowed():return
  if self.path=='/api/library':self.send_json(library())
  elif self.path=='/api/custom-library':self.send_json({'text':drawio.custom_library()})
  elif self.path=='/api/library-entries':self.send_json(drawio.library_entries())
  elif self.path=='/api/examples':self.send_json(sorted(examples()))
  elif self.path.split('?')[0] in ('/api/example','/api/example-file'):
   name=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name',['demo'])[0];f=examples().get(name)
   if f is None:self.send_json({'error':'Unknown example'},404)
   elif self.path.split('?')[0]=='/api/example':self.send_json(example_design(f))
   else:
    sc=ROOT/'examples'/'scenarios'/(name+'.json')
    # scenarios: of the other pages, <name>/<page id>.json
    self.send_json({'scenarios':{q.stem:json.loads(q.read_text(encoding='utf-8')) for q in sorted((ROOT/'examples'/'scenarios'/name).glob('*.json'))},'text':drawio.list_all_params(drawio.export(example_design(f)) if f.suffix=='.json' else f.read_text(encoding='utf-8')),'scenario':json.loads(sc.read_text(encoding='utf-8')) if sc.is_file() else None})
  else:super().do_GET()
 def do_POST(self):
  if not self.allowed():return
  try:
   b=json.loads(self.rfile.read(int(self.headers['Content-Length'])));d=b.get('design')
   # 'file': path of the saved drawing being edited; the parts next to it are available to every action.
   folder=files.parts_dir(self.roots,b['file']) if b.get('file') else None
   actions={'/api/symbol':lambda:{'text':symbols.editable(drawio.symbol_design(b['module']))},'/api/register-symbol':lambda:symbols.register(b['module'],b['text']),'/api/validate':lambda:{'errors':validate(d)[0]},'/api/parts':lambda:project_parts(folder),'/api/part-draft':lambda:draft(folder,b['name']),'/api/rtl':lambda:generate(d),'/api/export':lambda:{'text':drawio.export(d)},'/api/files':lambda:files.listing(self.roots,self.projects_dir if b.get('dir') is None else b['dir'],EXT[b['kind']]),'/api/file-path':lambda:{'path':files.join(self.roots,b['dir'],b['name'],EXT[b['kind']])},
    '/api/open-drawing':lambda:open_drawing(self.roots,b['path']),'/api/save-drawing':lambda:save_drawing(self.roots,b),'/api/open-scenario':lambda:files.load(self.roots,b['path'],files.SCENARIO),'/api/save-scenario':lambda:files.save(self.roots,b['path'],b['text'],files.SCENARIO,b.get('revision'),b.get('force',False)),
    '/api/set-top':lambda:{'text':drawio.set_top(b['text'],b.get('top'))},'/api/logic':lambda:assist.logic(b['text'],b['page']),'/api/pages':lambda:drawio.pages(b['text']),'/api/file-modules':lambda:drawio.file_modules(b['text'],b['page']),'/api/insert':lambda:{'text':drawio.insert(b['text'],b['page'],b['module'])},'/api/clock-colors':lambda:drawio.color_clocks(b['text'],b['page']),'/api/tidy':lambda:drawio.tidy(b['text'],b['page'],b.get('routes')),'/api/check':lambda:assist.check(b['text'],b['page'],b.get('routes')),'/api/sync':lambda:drawio.sync(b['text'],b['page'],b.get('auto',False)),'/api/import':lambda:drawio.load(b['text'],b.get('page')),'/api/simulate':lambda:run(d,b["scenario"]),
    # The drawing open in the browser and proposals of an AI (assist.py; the command is logicquill.py).
    '/api/live':lambda:assist.publish(b),'/api/live-wait':lambda:assist.LIVE.listen(b['session'],b.get('known')),
    '/api/proposal-view':lambda:assist.view(b),'/api/proposal-dots':lambda:edit.dots(b['text'],b['page'],b['routes'],b['nets']),'/api/proposal-state':lambda:assist.LIVE.move(b['id'],b['state'],b.get('comment')),'/api/assist':lambda:assist.ask(b,self.roots)}
   with parts.use(folder):out=actions[self.path]()
   self.send_json(out)
  except Exception as e:self.send_json({'error':str(e)},400)
def opener(url,osrelease=None,which=shutil.which):
 """Command that opens url in the person's browser, or None for Python's webbrowser. Under WSL that is the
 Windows browser, which Python does not know."""
 if osrelease is None:
  try:osrelease=Path('/proc/sys/kernel/osrelease').read_text()
  except OSError:osrelease=''
 if 'microsoft' not in osrelease.lower():return None
 if which('wslview'):return ['wslview',url]
 if which('explorer.exe'):return ['explorer.exe',url]
 return None
def open_browser(url):
 try:
  c=opener(url)
  if c:subprocess.Popen(c,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  elif not webbrowser.open(url):raise OSError
 except OSError:print(f'Could not open a browser: open {url} yourself',flush=True)
def main(argv=None):
 a=argparse.ArgumentParser(description='LogicQuill server')
 a.add_argument('--port',type=int,default=8765)
 a.add_argument('--drawio',metavar='DIR',default=os.environ.get('RTL_DRAWIO_DIR') or str(ROOT/'drawio'),help='unpacked draw.io webapp, served at /drawio/ (default: drawio/ made by install.sh or install.bat, or RTL_DRAWIO_DIR)')
 a.add_argument('--projects',metavar='DIR',default=os.environ.get('RTL_PROJECTS_DIR') or '~/rtl-projects',help='folder where the file dialog starts (default: ~/rtl-projects, or RTL_PROJECTS_DIR)')
 a.add_argument('--allow',metavar='DIR',action='append',default=[],help='another folder whose drawings and scenarios may be opened and saved, besides the home folder and --projects (can be repeated)')
 a.add_argument('--open',action=argparse.BooleanOptionalAction,default=False,help='open LogicQuill in the browser when it is ready (start.sh and start.bat do; --no-open: not)')
 o=a.parse_args(argv)
 d=Path(o.drawio).expanduser().resolve()
 if not (d/'index.html').is_file():a.error(f'no draw.io web app in {d}: run {script("install")}, or give --drawio DIR with the unpacked draw.war of https://github.com/jgraph/drawio/releases')
 Handler.drawio_dir=d;Handler.projects_dir=Path(o.projects).expanduser().resolve();Handler.allow=[Path(p).expanduser().resolve() for p in o.allow]
 if [p for p in Handler.allow if not p.is_dir()]:a.error('--allow: no such folder')
 if Handler.projects_dir.exists() and not Handler.projects_dir.is_dir():a.error(f'--projects is not a folder: {Handler.projects_dir}')
 url=f'http://127.0.0.1:{o.port}'
 try:server=ThreadingHTTPServer(('127.0.0.1',o.port),Handler)
 except OSError as e:raise SystemExit(f'Port {o.port} cannot be used ({e.strerror}): LogicQuill may be running already, then open {url}; or give --port')
 print(f'Open {url}  (draw.io: {d}, projects: {Handler.projects_dir})  Stop: Ctrl+C',flush=True)
 if o.open:threading.Thread(target=open_browser,args=(url,),daemon=True).start()
 try:server.serve_forever()
 except KeyboardInterrupt:print('LogicQuill stopped',flush=True)
if __name__=='__main__':
 for f in (sys.stdout,sys.stderr):f.reconfigure(encoding='utf-8')  # Windows: not the code page
 main()
