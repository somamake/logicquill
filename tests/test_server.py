import unittest,json,os,subprocess,sys,tempfile,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
import server,install
from core.ir import ROOT

class Server(unittest.TestCase):
 def start(self,drawio_dir):
  handler=type('H',(server.Handler,),{'drawio_dir':drawio_dir,'log_message':lambda *a:None})
  httpd=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=httpd.serve_forever,daemon=True).start()
  self.addCleanup(httpd.server_close);self.addCleanup(httpd.shutdown)
  return f'http://127.0.0.1:{httpd.server_address[1]}'
 def get(self,url):
  try:
   with urllib.request.urlopen(url) as r:return r.status,r.read()
  except urllib.error.HTTPError as e:return e.code,b''
 def test_drawio_same_origin(self):
  with tempfile.TemporaryDirectory() as tmp:
   Path(tmp,'index.html').write_text('drawio-index',encoding='utf-8');Path(tmp,'js').mkdir();Path(tmp,'js','a.js').write_text('A',encoding='utf-8')
   base=self.start(Path(tmp))
   self.assertEqual(self.get(base+'/drawio/?embed=1&proto=json'),(200,b'drawio-index'))
   self.assertEqual(self.get(base+'/drawio/js/a.js'),(200,b'A'))
   # Frontend (and the bridge plugin) are still served from frontend/.
   status,body=self.get(base+'/drawio-plugin.js');self.assertEqual(status,200);self.assertIn(b'Draw.loadPlugin',body)
   # No escape from the draw.io directory.
   self.assertEqual(self.get(base+'/drawio/../server.py')[0],404)
   self.assertEqual(self.get(base+'/drawio/%2e%2e/%2e%2e/server.py')[0],404)
 def test_drawio_is_required(self):
  # v1.9.0: without --drawio, RTL_DRAWIO_DIR or else drawio/ of install.sh is used; here both name a folder without draw.io
  with tempfile.TemporaryDirectory() as tmp:
   for args,env in (([],{**os.environ,'RTL_DRAWIO_DIR':tmp}),(['--drawio',tmp],{k:v for k,v in os.environ.items() if k!='RTL_DRAWIO_DIR'})):
    r=subprocess.run([sys.executable,'server.py',*args],cwd=ROOT,env=env,capture_output=True,text=True,encoding='utf-8',timeout=20)
    self.assertEqual(r.returncode,2);self.assertIn('--drawio',r.stderr.splitlines()[-1]);self.assertIn(install.script('install'),r.stderr)
 def test_other_hosts_are_refused(self):
  with tempfile.TemporaryDirectory() as tmp:
   Path(tmp,'index.html').write_text('x',encoding='utf-8');base=self.start(Path(tmp))
   for p in ('/','/drawio/','/api/library'):
    with urllib.request.urlopen(base+p) as r:csp=r.headers['Content-Security-Policy']
    self.assertTrue(csp.startswith("default-src 'self'"));self.assertNotIn('http',csp)
  for f in ('app.js','index.html','drawio-plugin.js','style.css'):
   t=(ROOT/'frontend'/f).read_text(encoding='utf-8');self.assertNotIn('https://',t);self.assertNotIn('diagrams.net',t)

 def test_examples(self):
  base=self.start(None)
  self.assertIn('ripple',json.loads(self.get(base+'/api/examples')[1]))
  self.assertEqual(json.loads(self.get(base+'/api/example?name=ripple')[1])['instances'][0]['module'],'dff')
  self.assertEqual(self.get(base+'/api/example?name=../server')[0],404)
