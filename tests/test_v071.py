"""v0.7.1: palette library, 図面を整える (duplicate names + colors + labels), label identity, grouped waves."""
import unittest,json,copy,shutil,random,xml.etree.ElementTree as E
from core.ir import ROOT,library
from adapters import drawio
from simulation.run import timescale_ps

def demo():return json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
def tags(x):return sorted((o.find('mxCell').get('parent'),o.get('rtl_for_pin')) for o in drawio.root(x) if o.get('rtl_kind')=='domain_tag')

def paste(x,cells,dy=300):
 """Simulate draw.io inserting cells (copy/paste or palette drop): new random ids, attributes kept."""
 f=E.fromstring(x);r=f.find('diagram/mxGraphModel/root');ids={o.get('id'):'r'+str(random.randrange(10**9)) for o in cells}
 for o in cells:
  q=copy.deepcopy(o);q.set('id',ids[o.get('id')]);c=q.find('mxCell');c.set('parent',ids.get(c.get('parent'),c.get('parent')))
  if q.get('rtl_kind')=='instance':g=c.find('mxGeometry');g.set('y',str(float(g.get('y'))+dy))
  r.append(q)
 return E.tostring(f,encoding='unicode')

def subtree(x,root_id):
 r=drawio.root(x);keep={root_id};out=[]
 for o in r:
  c=o.find('mxCell')
  if o.get('id')==root_id or (c is not None and c.get('parent') in keep):keep.add(o.get('id'));out.append(o)
 return out

class Tidy(unittest.TestCase):
 def test_copy_paste_keeps_one_label_per_pin(self):
  x=drawio.export(demo());y=paste(x,subtree(x,'u_ff'))
  w=drawio.check(y,0)['warnings'];self.assertTrue(any('u_ff -> u_ff_2' in s for s in w),w)
  out=drawio.tidy(y,0);t=tags(out['text'])
  self.assertEqual(len(t),len(set(t)));self.assertEqual(len(t),6)  # 3 instances with clk+rst_n... u_cnt, u_ff, copy
  self.assertEqual(drawio.load(out['text']),drawio.load(y))  # names already unique in IR; tidy keeps IR
  self.assertEqual(drawio.tidy(out['text'],0)['count'],0);self.assertFalse([s for s in drawio.check(out['text'],0)['warnings'] if s.startswith('要整理')])
  self.assertIn('u_ff_2',[o.get('rtl_instance') for o in drawio.root(out['text']) if o.get('rtl_kind')=='instance'])
 def test_palette_drop_twice(self):
  entry={e['title']:e for e in drawio.library_entries()}['DFF'];lib=E.fromstring(entry['xml']).find('root')
  x=drawio.export(demo());cells=[o for o in lib if o.get('id') not in ('0','1')]
  y=paste(paste(x,cells,0),cells,100)
  names=[o.get('rtl_instance') for o in drawio.root(y) if o.get('rtl_kind')=='instance']
  self.assertEqual(names.count('u_dff'),2)
  out=drawio.tidy(y,0)['text']
  self.assertEqual([o.get('rtl_instance') for o in drawio.root(out) if o.get('rtl_kind')=='instance'][-2:],['u_dff','u_dff_2'])
  self.assertEqual(len([t for t in tags(out) if t[1] in ('clk','rst_n')]),8)
  self.assertEqual(drawio.load(out),drawio.load(y))
 def test_legacy_labels_are_rebuilt(self):
  f=E.fromstring(drawio.export(demo()))
  for o in f.iter('object'):
   if o.get('rtl_kind')=='domain_tag':o.set('rtl_for',o.get('id')[:-len('.domain')]);del o.attrib['rtl_for_pin']
  x=E.tostring(f,encoding='unicode');out=drawio.tidy(x,0)
  self.assertEqual(len(tags(out['text'])),4);self.assertTrue(all(p for _,p in tags(out['text'])));self.assertEqual(drawio.tidy(out['text'],0)['count'],0)
 def test_library_entries(self):
  e=drawio.library_entries();self.assertEqual([x['title'] for x in e],[t for m in library().values() for t in [x['title'] for x in m.get('palette',[{'title':m['label']}])]]+['入力ポート','出力ポート','式','関数','状態','初期状態','既定値（default）','枠','タイミングチャート','信号名','High','Low','値','未規定'])
  r=E.fromstring(e[0]['xml']).find('root');self.assertEqual(len(r.findall("object[@rtl_kind='instance']")),1)

class Waves(unittest.TestCase):
 def test_timescale(self):
  self.assertEqual(timescale_ps('$timescale\n\t1ps\n$end'),1);self.assertEqual(timescale_ps('$timescale 10ns $end'),10000)
 @unittest.skipUnless(shutil.which('iverilog'),'Icarus Verilog not installed')
 def test_grouped_waves(self):
  from simulation.run import run
  r=run(demo(),{'cycles':4,'period':10,'patterns':{'en':[0,1]}})
  shown=[(w['name'],w['group']) for w in r['waves'] if w['group'] in ('port','net')]
  self.assertEqual(shown,[('clk','port'),('rst_n','port'),('en','port'),('out','port'),('count','net'),('hit','net')])
  al={w['name']:w['alias_of'] for w in r['waves']}
  self.assertEqual((al['clk_net'],al['result'],al['u_cnt.q'],al['u_ff.d']),('clk','out','count','hit'))
  self.assertFalse(any('WIDTH' in w['name'] for w in r['waves']));self.assertEqual(r['end'],40)
