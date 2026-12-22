"""v1.0.2 files on disk (by path since v1.4.0): conflict detection, target page in the file, who may call the API."""
import unittest,json,tempfile,threading,urllib.request,urllib.error,stat
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock
import server
from platforms import POSIX,CAN_LINK
from core import files
from core.ir import ROOT
from adapters import drawio

class Files(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.top=Path(t.name).resolve();self.dir=self.top/'new'/'folder';self.roots=[self.top]
 def names(self):return sorted(p.name for p in self.dir.iterdir())
 def save(self,name,text,known=None,**k):f=self.dir/name;return files.save(self.roots,str(f),text,f.suffix,known,**k)
 def test_save_and_load(self):
  text='<mxfile>図\r\n</mxfile>';sc='{\n  "cycles": 3 }';r=self.save('回路 1.drawio',text);self.save('回路 1.json',sc)
  l=files.load(self.roots,r['path'],'.drawio');self.assertEqual((l['text'],l['revision']),(text,r['revision']));self.assertEqual(files.load(self.roots,str(self.dir/'回路 1.json'),'.json')['text'],sc)
  with self.assertRaisesRegex(ValueError,'ありません'):files.load(self.roots,str(self.dir/'b.drawio'),'.drawio')
 def test_conflicts(self):
  for n,a in (('a.drawio',['<a1/>','<a2/>','<a3/>']),('a.json',['{"cycles":1}','{"cycles":2}','{"cycles":3}'])):
   r=self.save(n,a[0]);self.assertEqual(self.save(n,a[1]),{'conflict':True,'new':True});r=self.save(n,a[1],r['revision']);self.assertNotIn('conflict',r)
   (self.dir/n).write_text('{"cycles":9}',encoding='utf-8');self.assertEqual(self.save(n,a[2],r['revision']),{'conflict':True,'new':False});self.assertEqual((self.dir/n).read_text(encoding='utf-8'),'{"cycles":9}')
   r=self.save(n,a[2],r['revision'],force=True);self.assertEqual((self.dir/n).read_text(encoding='utf-8'),a[2]);(self.dir/n).unlink();self.assertNotIn('conflict',self.save(n,a[0],r['revision']))
 def test_invalid_scenario_keeps_the_old_one(self):
  r=self.save('a.json','{"cycles":1}')
  for bad in ('{"cycles":','[1]',''):
   with self.assertRaisesRegex(ValueError,'JSON が不正'):self.save('a.json',bad,r['revision'])
   self.assertEqual((self.dir/'a.json').read_text(encoding='utf-8'),'{"cycles":1}')
  (self.dir/'a.json').write_text('{"cycles":',encoding='utf-8');self.save('a.json','{"cycles":2}',force=True)   # a typing error made outside can be replaced
 def test_failed_write_keeps_the_old_file(self):
  r=self.save('a.drawio','<a1/>')
  with mock.patch('core.files.os.fsync',side_effect=OSError('disk full')):
   with self.assertRaises(OSError):self.save('a.drawio','<a2/>',r['revision'])
  self.assertEqual((self.dir/'a.drawio').read_text(encoding='utf-8'),'<a1/>');self.assertEqual(self.names(),['a.drawio'])
 @unittest.skipUnless(POSIX,'file permissions and symbolic links of Linux and macOS')
 def test_permissions_and_links_kept(self):
  r=self.save('a.drawio','<a1/>');f=self.dir/'a.drawio';f.chmod(0o600);r=self.save('a.drawio','<a2/>',r['revision']);self.assertEqual(stat.S_IMODE(f.stat().st_mode),0o600)
  other=self.top/'real.drawio';f.rename(other);f.symlink_to(other);self.save('a.drawio','<a3/>',r['revision']);self.assertTrue(f.is_symlink());self.assertEqual(other.read_text(encoding='utf-8'),'<a3/>')

class TopPage(unittest.TestCase):
 def test_recorded_page_is_the_default(self):
  s=drawio.export(json.loads((ROOT/'examples/hier_adder.json').read_text(encoding='utf-8')))
  self.assertFalse(any(p['top'] for p in drawio.pages(s)));self.assertEqual(drawio.load(s),drawio.load(s,0))
  t=drawio.set_top(drawio.set_top(s,'mod_adder4'),'mod_reg4')  # one page only
  self.assertEqual([p['name'] for p in drawio.pages(t) if p['top']],['reg4'])
  k=next(p['index'] for p in drawio.pages(t) if p['top']);self.assertEqual(drawio.load(t),drawio.load(s,k));self.assertEqual(drawio.load(t,0),drawio.load(s,0))
  self.assertEqual(drawio.set_top(s,'no such page'),s);self.assertEqual(drawio.set_top(s,None),s)

class Api(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name).resolve()
  h=type('H',(server.Handler,),{'projects_dir':self.dir,'log_message':lambda *a:None});s=ThreadingHTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start()
  self.addCleanup(s.server_close);self.addCleanup(s.shutdown);self.port=s.server_address[1]
 def call(self,path,body=None,**headers):
  q=urllib.request.Request(f'http://127.0.0.1:{self.port}/api/{path}',None if body is None else json.dumps(body).encode(),headers)
  try:
   with urllib.request.urlopen(q) as r:return r.status,json.loads(r.read())
  except urllib.error.HTTPError as e:return e.code,json.loads(e.read())
 def test_save_list_open(self):
  s=drawio.export(json.loads((ROOT/'examples/hier_adder.json').read_text(encoding='utf-8')))
  p=files.shown(self.dir/'回路.drawio');st,r=self.call('save-drawing',{'path':p,'text':s,'top':'mod_reg4'});self.assertEqual(st,200)
  st,l=self.call('files',{'dir':None,'kind':'drawing'});self.assertEqual((l['dir'],[f['path'] for f in l['files']]),(files.shown(self.dir),[p]))
  st,o=self.call('open-drawing',{'path':p});self.assertEqual((st,o['revision']),(200,r['revision']));self.assertIn('rtl_top="1"',o['text'])
  for bad in (str(self.dir/'../../x.drawio'),'x',str(self.dir/'x.drawio'),'/etc/passwd'):self.assertEqual(self.call('open-drawing',{'path':bad})[0],400)
 def test_other_sites_are_refused(self):
  b={'path':str(self.dir/'a.drawio'),'text':'<mxfile/>'};l={'dir':None,'kind':'drawing'}
  for h in ({'Origin':'https://example.com'},{'Origin':'null'},{'Host':'evil.example:%d'%self.port}):
   self.assertEqual(self.call('save-drawing',b,**h)[0],403,h);self.assertEqual(self.call('files',l,**h)[0],403,h)
  self.assertEqual(list(self.dir.iterdir()),[])
  for o in ('http://127.0.0.1:%d'%self.port,):self.assertEqual(self.call('save-drawing',b,Origin=o)[0],200)
  self.assertEqual(self.call('files',l,Host='localhost:%d'%self.port,Origin='http://localhost:%d'%self.port)[0],200)
