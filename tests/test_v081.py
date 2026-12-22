"""v0.8.1: design data as plain draw.io attributes (no rtl_data JSON). Top ports carry rtl_name /
rtl_direction / rtl_width (editable with draw.io's Edit Data), the palette has input/output ports, and
legacy rtl_data diagrams still load and are converted by 図面を整える."""
import unittest,json,xml.etree.ElementTree as E
from core.ir import ROOT,validate
from adapters import drawio

def demo():return json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
def ripple():return json.loads((ROOT/'examples/ripple.json').read_text(encoding='utf-8'))
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def edit(x,fn):
 f=E.fromstring(x);fn(f.find('diagram/mxGraphModel/root'));return E.tostring(f,encoding='unicode')
def legacy(x,d):
 """The same diagram as v0.8.0 wrote it: rtl_data JSON on ports and instances, no port attributes."""
 def fn(r):
  for p in d['ports']:
   o=r.find(f"object[@id='top.{p['name']}']");o.set('rtl_data',json.dumps(p))
   for a in ('rtl_name','rtl_direction','rtl_width'):del o.attrib[a]
  for i in d['instances']:r.find(f"object[@id='{i['name']}']").set('rtl_data',json.dumps(i))
 return edit(x,fn)

class Attributes(unittest.TestCase):
 def test_no_rtl_data_and_roundtrip(self):
  for d in (demo(),ripple()):
   x=drawio.export(d);self.assertNotIn('rtl_data',x);self.assertEqual(drawio.load(x),d)
   self.assertEqual(drawio.tidy(x,0)['count'],0)
  o=obj(drawio.export(demo()),'top.out')
  self.assertEqual((o.get('rtl_name'),o.get('rtl_direction'),o.get('rtl_width')),('out','output',str(demo()['ports'][3]['width'])))
 def test_edit_port_attributes(self):
  x=drawio.export(demo())
  # rename, widen and turn an input into an output, as with draw.io's Edit Data
  def fn(r):o=r.find("object[@id='top.en']");o.set('rtl_name','go');o.set('rtl_width','2');o.set('rtl_direction','output')
  y=edit(x,fn);p=next(p for p in drawio.load(y)['ports'] if p['name']=='go')
  self.assertEqual((p['direction'],p['width']),('output',2))
  t=drawio.tidy(y,0)['text'];c=obj(t,'top.en').find('mxCell').get('style')
  self.assertEqual(obj(t,'top.en').get('label'),'go[1:0]');self.assertIn('points=[[0,0.5,0,0,0]]',c);self.assertNotIn('[[1,0.5',c)
  self.assertEqual(drawio.tidy(t,0)['count'],0)
 def test_bad_values_go_to_validate(self):
  y=edit(drawio.export(demo()),lambda r:r.find("object[@id='top.en']").set('rtl_width','x'))
  d=drawio.load(y);self.assertTrue(any(e.startswith('Invalid top port') for e in validate(d)[0]))
  drawio.tidy(y,0);drawio.check(y,0)  # no crash
  y=edit(drawio.export(demo()),lambda r:r.find("object[@id='u_cnt']").set('param_WIDTH','wide'))
  self.assertIn('Invalid parameters u_cnt',validate(drawio.load(y))[0]);drawio.check(y,0)

class Legacy(unittest.TestCase):
 def test_legacy_loads_and_converts(self):
  for d in (demo(),ripple()):
   x=legacy(drawio.export(d),d);self.assertIn('rtl_data',x);self.assertEqual(drawio.load(x),d)
   out=drawio.tidy(x,0);self.assertNotIn('rtl_data',out['text']);self.assertEqual(drawio.load(out['text']),d)
   self.assertTrue(all('rtl_data converted' in c for c in out['changes']),out['changes'])
   self.assertEqual(drawio.tidy(out['text'],0)['count'],0)
   self.assertTrue(any('rtl_data converted' in w for w in drawio.check(x,0)['warnings']))

class Palette(unittest.TestCase):
 def test_port_entries_and_copies(self):
  e={x['title']:x for x in drawio.library_entries()}
  for t,dirn in (('入力ポート','input'),('出力ポート','output')):
   o=E.fromstring(e[t]['xml']).find("root/object[@rtl_kind='port']");self.assertEqual(o.get('rtl_direction'),dirn)
  # two drops of the input port (draw.io gives the copies new cell ids)
  x=drawio.export({'ports':[],'instances':[],'nets':[]});src=E.fromstring(e['入力ポート']['xml']).find("root/object[@rtl_kind='port']")
  def fn(r):
   for j in (1,2):q=E.fromstring(E.tostring(src));q.set('id',f'p{j}');q.find('mxCell/mxGeometry').set('y',str(40*j));r.append(q)
  y=edit(x,fn);self.assertEqual(sorted(p['name'] for p in drawio.load(y)['ports']),['in','in_2'])
  out=drawio.tidy(y,0);self.assertIn('top.in -> top.in_2: duplicate port name renamed',out['changes'])
  self.assertEqual((obj(out['text'],'p2').get('rtl_name'),obj(out['text'],'p2').get('label')),('in_2','in_2'))
  self.assertEqual(drawio.tidy(out['text'],0)['count'],0)

if __name__=='__main__':unittest.main()
