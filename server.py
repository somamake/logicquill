from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import argparse,json,os,urllib.parse
from core.ir import ROOT,library,validate
from adapters import rtl,drawio,symbols
from simulation.run import run
DRAWIO_PREFIX='/drawio'
class Handler(SimpleHTTPRequestHandler):
 # Optional directory of a separately obtained draw.io webapp, served same-origin under /drawio/
 # so the RTL bridge plugin can be injected (required for undoable edits).
 drawio_dir=None
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'frontend'),**kw)
 def translate_path(self,path):
  p=path.split('?',1)[0].split('#',1)[0]
  if self.drawio_dir and (p==DRAWIO_PREFIX or p.startswith(DRAWIO_PREFIX+'/')):
   saved=self.directory;self.directory=str(self.drawio_dir)
   try:return super().translate_path(path[len(DRAWIO_PREFIX):] or '/')
   finally:self.directory=saved
  return super().translate_path(path)
 def send_json(self,data,status=200):
  b=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.path=='/api/library':self.send_json(library())
  elif self.path=='/api/config':self.send_json({'drawio':DRAWIO_PREFIX+'/' if self.drawio_dir else None})
  elif self.path=='/api/custom-library':self.send_json({'text':drawio.custom_library()})
  elif self.path=='/api/library-entries':self.send_json(drawio.library_entries())
  elif self.path=='/api/examples':self.send_json(sorted(p.stem for p in (ROOT/'examples').glob('*.json')))
  elif self.path.split('?')[0]=='/api/example':
   name=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name',['demo'])[0]
   if name not in {p.stem for p in (ROOT/'examples').glob('*.json')}:self.send_json({'error':'Unknown example'},404)
   else:self.send_json(json.loads((ROOT/'examples'/(name+'.json')).read_text()))
  else:super().do_GET()
 def do_POST(self):
  try:
   b=json.loads(self.rfile.read(int(self.headers['Content-Length'])));d=b.get('design');actions={'/api/symbol':lambda:{'text':drawio.symbol_design(b['module'])},'/api/register-symbol':lambda:symbols.register(b['module'],b['text']),'/api/validate':lambda:{'errors':validate(d)[0]},'/api/rtl':lambda:{'text':rtl.generate(d)},'/api/export':lambda:{'text':drawio.export(d)},'/api/pages':lambda:drawio.pages(b['text']),'/api/insert':lambda:{'text':drawio.insert(b['text'],b['page'],b['module'])},'/api/clock-colors':lambda:drawio.color_clocks(b['text'],b['page']),'/api/tidy':lambda:drawio.tidy(b['text'],b['page'],b.get('routes')),'/api/check':lambda:drawio.check(b['text'],b['page'],b.get('routes')),'/api/sync':lambda:drawio.sync(b['text'],b['page'],b.get('auto',False)),'/api/import':lambda:drawio.load(b['text'],b.get('page')),'/api/simulate':lambda:run(d,b['scenario'])};self.send_json(actions[self.path]())
  except Exception as e:self.send_json({'error':str(e)},400)
def main(argv=None):
 a=argparse.ArgumentParser(description='RTL Playground server')
 a.add_argument('--port',type=int,default=8765)
 a.add_argument('--drawio',metavar='DIR',default=os.environ.get('RTL_DRAWIO_DIR'),help='unpacked draw.io webapp (e.g. from draw.war) to serve same-origin at /drawio/; enables undoable edits')
 o=a.parse_args(argv)
 if o.drawio:
  d=Path(o.drawio).resolve()
  if not (d/'index.html').is_file():a.error('--drawio must contain index.html of the draw.io webapp')
  Handler.drawio_dir=d
 print(f'Open http://127.0.0.1:{o.port}'+(f'  (draw.io: {Handler.drawio_dir})' if Handler.drawio_dir else '  (hosted draw.io; undo-preserving fallback only)'),flush=True)
 ThreadingHTTPServer(('127.0.0.1',o.port),Handler).serve_forever()
if __name__=='__main__':main()
