"""v1.0.2 projects: files on disk, conflict detection, target page in the file, who may call the API."""
import unittest,json,tempfile,threading,urllib.request,urllib.error,os,stat
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest import mock
import server
from core import projects
from core.ir import ROOT
from adapters import drawio

class Files(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)/'new'/'projects'
 def names(self):return sorted(p.name for p in self.dir.iterdir())
 def test_save_and_load(self):
  self.assertEqual(projects.listing(self.dir),[])  # the folder is created by the first save
  text='<mxfile>図\r\n</mxfile>';sc='{\n  "cycles": 3 }'
  r=projects.save(self.dir,'回路 1',text,sc);self.assertEqual(self.names(),['回路 1.drawio','回路 1.scenario.json'])
  l=projects.load(self.dir,'回路 1');self.assertEqual((l['text'],l['scenario'],l['revision']),(text,sc,r['revision']))
  projects.save(self.dir,'b','<b/>','{}');os.utime(self.dir/'回路 1.drawio',(1,1));self.assertEqual([p['name'] for p in projects.listing(self.dir)],['b','回路 1'])
 def test_drawing_without_scenario(self):
  self.dir.mkdir(parents=True);(self.dir/'a.drawio').write_text('<x/>');self.assertIsNone(projects.load(self.dir,'a')['scenario'])
  with self.assertRaisesRegex(ValueError,'ありません'):projects.load(self.dir,'b')
 def test_conflicts(self):
  r=projects.save(self.dir,'a','<a1/>','{}')
  self.assertEqual(projects.save(self.dir,'a','<a2/>','{}'),{'conflict':True,'new':True})  # a new project under an existing name
  r=projects.save(self.dir,'a','<a2/>','{}',r['revision']);self.assertNotIn('conflict',r)
  for f in ('a.drawio','a.scenario.json'):  # either file changed outside
   (self.dir/f).write_text('{"x":1}');self.assertEqual(projects.save(self.dir,'a','<a3/>','{}',r['revision']),{'conflict':True,'new':False})
   self.assertEqual((self.dir/f).read_text(),'{"x":1}')
   r=projects.save(self.dir,'a','<a3/>','{}',r['revision'],force=True);self.assertEqual((self.dir/'a.drawio').read_text(),'<a3/>')
  (self.dir/'a.drawio').unlink();self.assertNotIn('conflict',projects.save(self.dir,'a','<a4/>','{}',r['revision']))
 def test_invalid_scenario_keeps_the_old_one(self):
  r=projects.save(self.dir,'a','<a1/>','{"cycles":1}')
  for bad in ('{"cycles":','[1]',''):
   r=projects.save(self.dir,'a','<a2/>',bad,r['revision']);self.assertTrue(r['scenario_error']);self.assertEqual((self.dir/'a.scenario.json').read_text(),'{"cycles":1}')
  self.assertEqual((self.dir/'a.drawio').read_text(),'<a2/>')
 def test_failed_write_keeps_the_old_file(self):
  r=projects.save(self.dir,'a','<a1/>','{}')
  with mock.patch('core.projects.os.fsync',side_effect=OSError('disk full')):
   with self.assertRaises(OSError):projects.save(self.dir,'a','<a2/>','{}',r['revision'])
  self.assertEqual((self.dir/'a.drawio').read_text(),'<a1/>');self.assertEqual(self.names(),['a.drawio','a.scenario.json'])
 def test_permissions_and_links_kept(self):
  r=projects.save(self.dir,'a','<a1/>','{}');f=self.dir/'a.drawio';f.chmod(0o600);r=projects.save(self.dir,'a','<a2/>','{}',r['revision']);self.assertEqual(stat.S_IMODE(f.stat().st_mode),0o600)
  other=self.dir.parent/'real.drawio';f.rename(other);f.symlink_to(other);projects.save(self.dir,'a','<a3/>','{}',r['revision'])
  self.assertTrue(f.is_symlink());self.assertEqual(other.read_text(),'<a3/>')
 def test_names(self):
  for n in ('','  ','../a','a/b/c','/a','a/','.x/a','parts/a','a\\b','.hidden','a.','a ','a\n','x'*201,None):
   with self.assertRaises(ValueError,msg=repr(n)):projects.save(self.dir,n,'<a/>','{}')
  self.assertFalse(self.dir.exists())

class TopPage(unittest.TestCase):
 def test_recorded_page_is_the_default(self):
  s=drawio.export(json.loads((ROOT/'examples/hier_adder.json').read_text()))
  self.assertFalse(any(p['top'] for p in drawio.pages(s)));self.assertEqual(drawio.load(s),drawio.load(s,0))
  t=drawio.set_top(drawio.set_top(s,'mod_adder4'),'mod_reg4')  # one page only
  self.assertEqual([p['name'] for p in drawio.pages(t) if p['top']],['reg4'])
  k=next(p['index'] for p in drawio.pages(t) if p['top']);self.assertEqual(drawio.load(t),drawio.load(s,k));self.assertEqual(drawio.load(t,0),drawio.load(s,0))
  self.assertEqual(drawio.set_top(s,'no such page'),s);self.assertEqual(drawio.set_top(s,None),s)

class Api(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)
  h=type('H',(server.Handler,),{'projects_dir':self.dir,'log_message':lambda *a:None});s=ThreadingHTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start()
  self.addCleanup(s.server_close);self.addCleanup(s.shutdown);self.port=s.server_address[1]
 def call(self,path,body=None,**headers):
  q=urllib.request.Request(f'http://127.0.0.1:{self.port}/api/{path}',None if body is None else json.dumps(body).encode(),headers)
  try:
   with urllib.request.urlopen(q) as r:return r.status,json.loads(r.read())
  except urllib.error.HTTPError as e:return e.code,json.loads(e.read())
 def test_save_list_open(self):
  s=drawio.export(json.loads((ROOT/'examples/hier_adder.json').read_text()))
  st,r=self.call('project-save',{'name':'回路','text':s,'scenario':'{}','top':'mod_reg4'});self.assertEqual(st,200)
  self.assertEqual([p['name'] for p in self.call('projects')[1]['projects']],['回路'])
  st,p=self.call('project?name='+urllib.parse.quote('回路'));self.assertEqual((st,p['revision']),(200,r['revision']));self.assertIn('rtl_top="1"',p['text'])
  self.assertEqual(self.call('project?name=..%2Fx')[0],400);self.assertEqual(self.call('project?name=x')[0],400)
 def test_other_sites_are_refused(self):
  b={'name':'a','text':'<mxfile/>','scenario':'{}'}
  for h in ({'Origin':'https://example.com'},{'Origin':'null'},{'Host':'evil.example:%d'%self.port}):
   self.assertEqual(self.call('project-save',b,**h)[0],403,h);self.assertEqual(self.call('projects',**h)[0],403,h)
  self.assertEqual(list(self.dir.iterdir()),[])
  for o in ('http://127.0.0.1:%d'%self.port,):self.assertEqual(self.call('project-save',b,Origin=o)[0],200)
  self.assertEqual(self.call('projects',Host='localhost:%d'%self.port,Origin='http://localhost:%d'%self.port)[0],200)
