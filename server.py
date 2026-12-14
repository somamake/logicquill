from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
import json,os
from core.ir import ROOT,library,validate
from adapters import rtl,drawio,symbols
from simulation.run import run
class Handler(SimpleHTTPRequestHandler):
 def __init__(self,*a,**kw):super().__init__(*a,directory=str(ROOT/'frontend'),**kw)
 def send_json(self,data,status=200):
  b=json.dumps(data).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
 def do_GET(self):
  if self.path=='/api/library':self.send_json(library())
  elif self.path=='/api/custom-library':self.send_json({'text':drawio.custom_library()})
  elif self.path=='/api/example':self.send_json(json.loads((ROOT/'examples/demo.json').read_text()))
  else:super().do_GET()
 def do_POST(self):
  try:
   b=json.loads(self.rfile.read(int(self.headers['Content-Length'])));d=b.get('design');actions={'/api/symbol':lambda:{'text':drawio.symbol_design(b['module'])},'/api/register-symbol':lambda:symbols.register(b['module'],b['text']),'/api/validate':lambda:{'errors':validate(d)[0]},'/api/rtl':lambda:{'text':rtl.generate(d)},'/api/export':lambda:{'text':drawio.export(d)},'/api/pages':lambda:drawio.pages(b['text']),'/api/insert':lambda:{'text':drawio.insert(b['text'],b['page'],b['module'])},'/api/sync':lambda:drawio.sync(b['text'],b['page'],b.get('auto',False)),'/api/import':lambda:drawio.load(b['text'],b.get('page')),'/api/simulate':lambda:run(d,b['scenario'])};self.send_json(actions[self.path]())
  except Exception as e:self.send_json({'error':str(e)},400)
if __name__=='__main__':
 print('Open http://127.0.0.1:8765');ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
