"""v0.9.4: wires to bottom stubs (MUX select, reset) end at the stub's tip. draw.io rotates the connection
points of a direction=south shape, so the tip (0.5, 1) is written as (1, 0.5); 図面を整える migrates the old value."""
import unittest,re,xml.etree.ElementTree as E
from adapters import drawio,symbols

def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def style(x,id):return obj(x,id).find('mxCell').get('style')
def design(module,pin,mirror=False):
 return {'version':1,'ports':[{'name':'s','direction':'input','width':1,'x':0,'y':200}],
         'instances':[{'name':'m','module':module,'parameters':{},'x':200,'y':60,**({'mirror':True} if mirror else {})}],'nets':[{'name':'n','driver':'top.s','sinks':['m.'+pin]}]}
def old(x):
 """The same drawing as written before v0.9.4."""
 f=E.fromstring(x)
 for o in f.iter('object'):
  c=o.find('mxCell')
  if o.get('rtl_kind')=='pin' and 'direction=south' in c.get('style'):c.set('style',c.get('style').replace('points=[[1,0.5,0,0,0]]','points=[[0.5,1,0,0,0]]'))
  if o.get('rtl_kind')=='net':c.set('style',c.get('style').replace('entryX=1;entryY=0.5;','entryX=0.5;entryY=1;'))
 return E.tostring(f,encoding='unicode')

class BottomStubs(unittest.TestCase):
 def test_tip_point_and_side(self):
  for m,pin in (('mux','sel'),('dff','rst_n'),('counter','rst_n')):
   for mirror in (False,True):
    x=drawio.export(design(m,pin,mirror))
    self.assertIn('points=[[1,0.5,0,0,0]]',style(x,'m.'+pin),(m,mirror));self.assertEqual(drawio.side_of(obj(x,'m.'+pin)),'B',(m,mirror))
    self.assertIn('entryX=1;entryY=0.5;',style(x,'edge_n_0'),(m,mirror))
    self.assertEqual(drawio.tidy(x,0)['count'],0)
 def test_mirror_keeps_the_tip(self):
  self.assertEqual(symbols.mirror_style(symbols.STUB_STYLES['B']),symbols.STUB_STYLES['B'])
  self.assertIn('points=[[0,0.5,0,0,0]]',symbols.mirror_style(symbols.STUB_STYLES['R']))
 def test_tidy_migrates_old_drawings(self):
  x=old(drawio.export(design('mux','sel')))
  self.assertIn('要整理: m.sel: connection point at the tip of the stub',drawio.check(x,0)['warnings'])
  t=drawio.tidy(x,0);self.assertIn('wire edge_n_0: target attached to the tip of m.sel',t['changes'])
  self.assertIn('points=[[1,0.5,0,0,0]]',style(t['text'],'m.sel'));self.assertIn('entryX=1;entryY=0.5;',style(t['text'],'edge_n_0'))
  self.assertEqual(drawio.tidy(t['text'],0)['count'],0);self.assertEqual(drawio.load(t['text']),drawio.load(x))
 def test_samples_are_migrated(self):
  from core.ir import ROOT
  for n in ('lfsr','accumulator'):self.assertNotIn('points=[[0.5,1,0,0,0]]',(ROOT/'examples'/(n+'.drawio')).read_text())

if __name__=='__main__':unittest.main()
