from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,json,os,urllib.parse
import assist
from core import ir
from core.ir import ROOT,library,validate
from core import parts,projects
from adapters import rtl,drawio,edit,symbols,verilog
from simulation.run import run
DRAWIO_PREFIX='/drawio'
# Everything is served from this machine; the browser is told to refuse any other host (draw.io has menu
# items that use online services, and a drawing may contain image URLs).
CSP="default-src 'self' 'unsafe-inline' 'unsafe-eval' data: blob:; form-action 'self'"
def examples():
 """Samples in examples/: a design (.json, laid out by export) or a drawing (.drawio, kept as drawn, e.g.
 with waypoints on feedback wires). examples/scenarios/<name>.json is the matching simulation scenario."""
 return {p.stem:p for p in sorted((ROOT/'examples').glob('*.drawio'))+sorted((ROOT/'examples').glob('*.json'))}
def example_design(f):return json.loads(f.read_text()) if f.suffix=='.json' else drawio.load(f.read_text())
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
 return {'dir':str(folder),'parts':out}
def draft(folder,name):
 if folder is None or name not in ir.PROJECT.get()[1]:raise ValueError('部品がありません')
 return verilog.draft(folder/name)
class Handler(SimpleHTTPRequestHandler):
 # Directory of a separately obtained draw.io webapp, served same-origin under /drawio/
 # so the RTL bridge plugin can be injected (undoable edits, module palette).
 drawio_dir=None
 projects_dir=None  # where 保存 writes (--projects)
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'frontend'),**kw)
 def translate_path(self,path):
  p=path.split('?',1)[0].split('#',1)[0]
  if self.drawio_dir and (p==DRAWIO_PREFIX or p.startswith(DRAWIO_PREFIX+'/')):
   saved=self.directory;self.directory=str(self.drawio_dir)
   try:return super().translate_path(path[len(DRAWIO_PREFIX):] or '/')
   finally:self.directory=saved
  return super().translate_path(path)
 def end_headers(self):self.send_header('Content-Security-Policy',CSP);super().end_headers()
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
  elif self.path=='/api/projects':self.send_json({'dir':str(self.projects_dir),'projects':projects.listing(self.projects_dir)})
  elif self.path.split('?')[0]=='/api/project':
   try:self.send_json(projects.load(self.projects_dir,urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name',[''])[0]))
   except Exception as e:self.send_json({'error':str(e)},400)
  elif self.path=='/api/custom-library':self.send_json({'text':drawio.custom_library()})
  elif self.path=='/api/library-entries':self.send_json(drawio.library_entries())
  elif self.path=='/api/examples':self.send_json(sorted(examples()))
  elif self.path.split('?')[0] in ('/api/example','/api/example-file'):
   name=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name',['demo'])[0];f=examples().get(name)
   if f is None:self.send_json({'error':'Unknown example'},404)
   elif self.path.split('?')[0]=='/api/example':self.send_json(example_design(f))
   else:
    sc=ROOT/'examples'/'scenarios'/(name+'.json')
    self.send_json({'text':drawio.list_all_params(drawio.export(example_design(f)) if f.suffix=='.json' else f.read_text()),'scenario':json.loads(sc.read_text()) if sc.is_file() else None})
  else:super().do_GET()
 def do_POST(self):
  if not self.allowed():return
  try:
   b=json.loads(self.rfile.read(int(self.headers['Content-Length'])));d=b.get('design')
   # 'project': the saved drawing being edited; its project's parts are available to every action.
   folder=projects.parts_dir(self.projects_dir,b['project']) if b.get('project') else None
   actions={'/api/symbol':lambda:{'text':symbols.editable(drawio.symbol_design(b['module']))},'/api/register-symbol':lambda:symbols.register(b['module'],b['text']),'/api/validate':lambda:{'errors':validate(d)[0]},'/api/parts':lambda:project_parts(folder),'/api/part-draft':lambda:draft(folder,b['name']),'/api/rtl':lambda:generate(d),'/api/export':lambda:{'text':drawio.export(d)},'/api/project-save':lambda:projects.save(self.projects_dir,b['name'],drawio.set_top(b['text'],b.get('top')),b['scenario'],b.get('revision'),b.get('force',False)),'/api/set-top':lambda:{'text':drawio.set_top(b['text'],b.get('top'))},'/api/pages':lambda:drawio.pages(b['text']),'/api/file-modules':lambda:drawio.file_modules(b['text'],b['page']),'/api/insert':lambda:{'text':drawio.insert(b['text'],b['page'],b['module'])},'/api/clock-colors':lambda:drawio.color_clocks(b['text'],b['page']),'/api/tidy':lambda:drawio.tidy(b['text'],b['page'],b.get('routes')),'/api/check':lambda:assist.check(b['text'],b['page'],b.get('routes')),'/api/sync':lambda:drawio.sync(b['text'],b['page'],b.get('auto',False)),'/api/import':lambda:drawio.load(b['text'],b.get('page')),'/api/simulate':lambda:run(d,b["scenario"]),
    # The drawing open in the browser and proposals of an AI (assist.py; the command is logicink.py).
    '/api/live':lambda:assist.LIVE.publish(b['session'],{k:b.get(k) for k in ('text','page','scenario','project')}) or {},'/api/live-wait':lambda:assist.LIVE.listen(b['session'],b.get('known')),
    '/api/proposal-view':lambda:assist.view(b),'/api/proposal-dots':lambda:edit.dots(b['text'],b['page'],b['routes'],b['nets']),'/api/proposal-state':lambda:assist.LIVE.move(b['id'],b['state'],b.get('comment')),'/api/assist':lambda:assist.ask(b,self.projects_dir)}
   with parts.use(folder):out=actions[self.path]()
   self.send_json(out)
  except Exception as e:self.send_json({'error':str(e)},400)
def main(argv=None):
 a=argparse.ArgumentParser(description='LogicInk server')
 a.add_argument('--port',type=int,default=8765)
 a.add_argument('--drawio',metavar='DIR',default=os.environ.get('RTL_DRAWIO_DIR'),help='unpacked draw.io webapp (draw.war of https://github.com/jgraph/drawio/releases), served at /drawio/; required (or set RTL_DRAWIO_DIR)')
 a.add_argument('--projects',metavar='DIR',default=os.environ.get('RTL_PROJECTS_DIR') or '~/rtl-projects',help='folder for saved projects (default: ~/rtl-projects, or RTL_PROJECTS_DIR); created at the first save')
 o=a.parse_args(argv)
 if not o.drawio:a.error('--drawio DIR (or RTL_DRAWIO_DIR) is required: the unpacked draw.war of https://github.com/jgraph/drawio/releases')
 d=Path(o.drawio).expanduser().resolve()
 if not (d/'index.html').is_file():a.error(f'--drawio must contain index.html of the draw.io webapp: {d}')
 Handler.drawio_dir=d;Handler.projects_dir=Path(o.projects).expanduser().resolve()
 if Handler.projects_dir.exists() and not Handler.projects_dir.is_dir():a.error(f'--projects is not a folder: {Handler.projects_dir}')
 print(f'Open http://127.0.0.1:{o.port}  (draw.io: {d}, projects: {Handler.projects_dir})',flush=True)
 ThreadingHTTPServer(('127.0.0.1',o.port),Handler).serve_forever()
if __name__=='__main__':main()
