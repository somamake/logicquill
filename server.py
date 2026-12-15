from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,json,os,urllib.parse
from core.ir import ROOT,library,validate
from adapters import rtl,drawio,symbols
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
class Handler(SimpleHTTPRequestHandler):
 # Directory of a separately obtained draw.io webapp, served same-origin under /drawio/
 # so the RTL bridge plugin can be injected (undoable edits, module palette).
 drawio_dir=None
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
 def do_GET(self):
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
    self.send_json({'text':drawio.export(example_design(f)) if f.suffix=='.json' else f.read_text(),'scenario':json.loads(sc.read_text()) if sc.is_file() else None})
  else:super().do_GET()
 def do_POST(self):
  try:
   b=json.loads(self.rfile.read(int(self.headers['Content-Length'])));d=b.get('design');actions={'/api/symbol':lambda:{'text':drawio.symbol_design(b['module'])},'/api/register-symbol':lambda:symbols.register(b['module'],b['text']),'/api/validate':lambda:{'errors':validate(d)[0]},'/api/rtl':lambda:{'text':rtl.generate(d)},'/api/export':lambda:{'text':drawio.export(d)},'/api/pages':lambda:drawio.pages(b['text']),'/api/file-modules':lambda:drawio.file_modules(b['text'],b['page']),'/api/insert':lambda:{'text':drawio.insert(b['text'],b['page'],b['module'])},'/api/clock-colors':lambda:drawio.color_clocks(b['text'],b['page']),'/api/tidy':lambda:drawio.tidy(b['text'],b['page'],b.get('routes')),'/api/check':lambda:drawio.check(b['text'],b['page'],b.get('routes')),'/api/sync':lambda:drawio.sync(b['text'],b['page'],b.get('auto',False)),'/api/import':lambda:drawio.load(b['text'],b.get('page')),'/api/simulate':lambda:run(d,b['scenario'])};self.send_json(actions[self.path]())
  except Exception as e:self.send_json({'error':str(e)},400)
def main(argv=None):
 a=argparse.ArgumentParser(description='RTL Playground server')
 a.add_argument('--port',type=int,default=8765)
 a.add_argument('--drawio',metavar='DIR',default=os.environ.get('RTL_DRAWIO_DIR'),help='unpacked draw.io webapp (draw.war of https://github.com/jgraph/drawio/releases), served at /drawio/; required (or set RTL_DRAWIO_DIR)')
 o=a.parse_args(argv)
 if not o.drawio:a.error('--drawio DIR (or RTL_DRAWIO_DIR) is required: the unpacked draw.war of https://github.com/jgraph/drawio/releases')
 d=Path(o.drawio).expanduser().resolve()
 if not (d/'index.html').is_file():a.error(f'--drawio must contain index.html of the draw.io webapp: {d}')
 Handler.drawio_dir=d
 print(f'Open http://127.0.0.1:{o.port}  (draw.io: {d})',flush=True)
 ThreadingHTTPServer(('127.0.0.1',o.port),Handler).serve_forever()
if __name__=='__main__':main()
