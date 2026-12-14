import unittest,json,tempfile,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
import server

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
   Path(tmp,'index.html').write_text('drawio-index');Path(tmp,'js').mkdir();Path(tmp,'js','a.js').write_text('A')
   base=self.start(Path(tmp))
   self.assertEqual(json.loads(self.get(base+'/api/config')[1]),{'drawio':'/drawio/'})
   self.assertEqual(self.get(base+'/drawio/?embed=1&proto=json'),(200,b'drawio-index'))
   self.assertEqual(self.get(base+'/drawio/js/a.js'),(200,b'A'))
   # Frontend (and the bridge plugin) are still served from frontend/.
   status,body=self.get(base+'/drawio-plugin.js');self.assertEqual(status,200);self.assertIn(b'Draw.loadPlugin',body)
   # No escape from the draw.io directory.
   self.assertEqual(self.get(base+'/drawio/../server.py')[0],404)
   self.assertEqual(self.get(base+'/drawio/%2e%2e/%2e%2e/server.py')[0],404)
 def test_without_drawio(self):
  base=self.start(None)
  self.assertEqual(json.loads(self.get(base+'/api/config')[1]),{'drawio':None})
  self.assertEqual(self.get(base+'/drawio/index.html')[0],404)

 def test_examples(self):
  base=self.start(None)
  self.assertIn('ripple',json.loads(self.get(base+'/api/examples')[1]))
  self.assertEqual(json.loads(self.get(base+'/api/example?name=ripple')[1])['instances'][0]['module'],'dff')
  self.assertEqual(self.get(base+'/api/example?name=../server')[0],404)
