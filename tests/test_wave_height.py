"""The parts of a timing chart lie on draw.io's grid at the top and at the bottom."""
import sys,unittest,xml.etree.ElementTree as E
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from adapters import chartedit,drawio as D,timing as T
KINDS=set(D.TIMING_KINDS)-{'timing'}
SAMPLE=(ROOT/'docs'/'timing-chart-sample.drawio').read_text(encoding='utf-8')

def rects(s,page):
 r=T.page_root(s,page);c={o.get('id'):o for o in r};return {o.get('id'):D.absolute_rect(c,o.get('id')) for o in r if o.get('rtl_kind') in KINDS}
def old(s):
 """As drawn with the parts of v1.17.0."""
 f=E.fromstring(s)
 for o in f.iter('object'):
  if o.get('rtl_kind') in KINDS:o.find('mxCell/mxGeometry').set('height','24')
 return E.tostring(f,encoding='unicode')

class WaveHeight(unittest.TestCase):
 def on_grid(self,s,page):
  g=rects(s,page);self.assertTrue(g)
  for i,(_,y,_,h) in g.items():self.assertEqual((y%10,(y+h)%10),(0,0),i)
 def test_samples(self):
  for page in (0,1):self.on_grid(SAMPLE,page);self.assertEqual(T.tidy(SAMPLE,page)['count'],0)
  s=(ROOT/'examples'/'uart_tx.drawio').read_text(encoding='utf-8')
  charts=[k for k in range(len(E.fromstring(s).findall('diagram'))) if D.is_chart(T.page_root(s,k))];self.assertEqual(len(charts),3)
  for k in charts:self.on_grid(s,k);self.assertEqual(T.tidy(s,k)['count'],0)
 def test_new_chart(self):
  s=chartedit.new_page(SAMPLE,'new','1 cycle');k=len(E.fromstring(s).findall('diagram'))-1
  s=chartedit.apply(s,[{'op':'set_wave','name':n,'from':0,'to':4,'value':v} for n,v in (('a',1),('b',0),('c','X'),('d',None))],k)['text']
  self.assertEqual(len(rects(s,k)),8);self.on_grid(s,k)
 def test_tidy_changes_old_parts_only_in_height(self):
  s=old(SAMPLE);self.assertTrue(any('24 から 20' in w for w in T.check(s,0)['warnings']))
  x=T.tidy(s,0);a,b=rects(s,0),rects(x['text'],0);self.assertEqual(x['count'],1);self.on_grid(x['text'],0)
  self.assertEqual({i:v[:3] for i,v in a.items()},{i:v[:3] for i,v in b.items()})
  self.assertEqual(T.read(x['text'],0),T.read(s,0));self.assertEqual(T.tidy(x['text'],0)['count'],0)
 def test_row_added_to_an_old_chart(self):
  s=old(SAMPLE);was=set(rects(s,0));x=chartedit.apply(s,[{'op':'set_wave','name':'err','from':0,'to':10,'value':0}],0)['text'];new=[v for i,v in rects(x,0).items() if i not in was]
  self.assertEqual({(y%10,h) for _,y,_,h in new},{(0,24)});self.on_grid(T.tidy(x,0)['text'],0)

if __name__=='__main__':unittest.main()
