"""v1.4.0: drawings and scenarios are opened and saved by path; a scenario file per page; what an AI is told."""
import json,tempfile,unittest
from pathlib import Path
import server
from platforms import POSIX,CAN_LINK
from core import files
from adapters import drawio
TWO='<mxfile>'+''.join(f'<diagram name="{n}" id="{n}"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel></diagram>' for n in('RTL','Sub'))+'</mxfile>'
SC='{"cycles": 3, "patterns": {}}'
class Base(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.top=Path(t.name).resolve();self.dir=self.top/'work';self.dir.mkdir();self.roots=[self.dir]
 def put(self,name,text):p=self.dir/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text,encoding='utf-8');return files.shown(p)

class Paths(Base):
 def test_listing(self):
  self.put('b.drawio','<x/>');self.put('A/x.drawio','<x/>');self.put('.hidden/x.drawio','<x/>');self.put('s.json',SC);self.put('package.json','{"name":"x"}');self.put('broken.json','{')
  d=files.listing(self.roots,str(self.dir),'.drawio');self.assertEqual(([f['name'] for f in d['folders']],[f['name'] for f in d['files']],d['up']),(['A'],['b.drawio'],None))
  self.assertEqual([f['name'] for f in files.listing(self.roots,str(self.dir),'.json')['files']],['s.json'])   # only scenarios
  self.assertEqual(files.listing(self.roots,d['folders'][0]['path'],'.drawio')['up'],files.shown(self.dir))
  self.assertEqual(files.listing(self.roots,str(self.dir/'new'),'.drawio')['files'],[])
  self.assertEqual([f['path'] for f in files.listing([self.dir,self.top/'other',self.dir/'A'],'','.drawio')['folders']],[files.shown(self.dir),files.shown(self.top/'other')])
 @unittest.skipUnless(CAN_LINK,'this user may not make symbolic links')
 def test_only_inside_the_folders(self):
  (self.top/'secret.json').write_text(SC,encoding='utf-8');(self.dir/'link.json').symlink_to(self.top/'secret.json');(self.dir/'out').symlink_to(self.top,target_is_directory=True)
  for p in (self.top/'secret.json',self.dir/'../secret.json',self.dir/'link.json',self.dir/'out/secret.json'):
   for go in (lambda:files.load(self.roots,str(p),'.json'),lambda:files.save(self.roots,str(p),'{}','.json',force=True)):
    with self.assertRaisesRegex(ValueError,'使えない場所'):go()
  self.assertEqual((self.top/'secret.json').read_text(encoding='utf-8'),SC);self.assertEqual(files.listing(self.roots,str(self.dir),'.json')['files'],[])
  with self.assertRaises(ValueError):files.save(self.roots,str(self.dir/'x.sv'),'x','.drawio')
 def test_typed_names(self):
  j=lambda n:files.join(self.roots,str(self.dir),n,'.drawio');self.assertEqual(j('i2c/回路 1'),files.shown(self.dir/'i2c/回路 1.drawio'));self.assertEqual(j('a.drawio'),files.shown(self.dir/'a.drawio'));self.assertEqual(j(str(self.dir/'q/a')),files.shown(self.dir/'q/a.drawio'))
  self.put('f','x');(self.dir/'d.drawio').mkdir()
  for n in ('','  ','a/','../a','a:b','.x','a./b','x'*201,'/a','f/a','d'):
   with self.assertRaises(ValueError,msg=n):j(n)
 def test_other_json_is_safe(self):
  p=self.put('package.json','{"name":"x"}')
  with self.assertRaisesRegex(ValueError,'シナリオではない'):files.save(self.roots,p,SC,'.json',force=True)
  with self.assertRaisesRegex(ValueError,'シナリオの JSON ではありません'):files.load(self.roots,p,'.json')

class Drawings(Base):
 def save(self,path,scenarios,**k):return server.save_drawing(self.roots,{'path':path,'text':TWO,'scenarios':scenarios,**k})
 def test_scenario_of_each_page(self):
  a,b=self.put('fifo.json',SC),self.put('sub/i2c.json','{"cycles": 9}');p=str(self.dir/'d.drawio');r=self.save(p,{'RTL':a,'Sub':b},top='Sub')
  self.assertIn('rtl_scenario="sub/i2c.json"',Path(p).read_text(encoding='utf-8'));o=server.open_drawing(self.roots,p);self.assertEqual(o['revision'],r['revision']);self.assertEqual({k:v['text'] for k,v in o['scenarios'].items()},{'RTL':SC,'Sub':'{"cycles": 9}'});self.assertIsNone(o['legacy'])
  self.dir.rename(self.top/'moved');self.roots=[self.top/'moved'];o=server.open_drawing(self.roots,str(self.top/'moved/d.drawio'));self.assertEqual(o['scenarios']['Sub']['text'],'{"cycles": 9}')   # the folder can be moved
  (self.top/'moved/fifo.json').unlink();o=server.open_drawing(self.roots,str(self.top/'moved/d.drawio'));self.assertIn('ありません',o['scenarios']['RTL']['error'])
  self.save(str(self.top/'moved/d.drawio'),{k:v['path'] for k,v in o['scenarios'].items()},revision=o['revision']);self.assertIn('rtl_scenario="fifo.json"',(self.top/'moved/d.drawio').read_text(encoding='utf-8'))   # a missing file stays recorded
 def test_a_drawing_cannot_show_other_files(self):
  (self.top/'key.json').write_text('{"private":1}',encoding='utf-8');self.put('component.json','{"ports":[]}')
  p=self.put('d.drawio',drawio.set_scenarios(TWO,{'RTL':'../key.json','Sub':'component.json'}));o=server.open_drawing(self.roots,p)
  self.assertTrue(all('error' in v and 'text' not in v for v in o['scenarios'].values()))
 def test_files_of_earlier_versions(self):
  p=self.put('fifo.drawio',TWO);s=self.put('fifo.scenario.json',SC);o=server.open_drawing(self.roots,p);self.assertEqual((o['legacy']['path'],o['legacy']['text'],o['scenarios']),(s,SC,{}))
  self.save(p,{'RTL':s},revision=o['revision']);o=server.open_drawing(self.roots,p);self.assertIsNone(o['legacy']);self.assertEqual(o['scenarios']['RTL']['path'],s)
