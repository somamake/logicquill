"""Text typed on a transition arrow by double-clicking it in draw.io is a child cell of the arrow (an edgeLabel, HTML).
It is read as the arrow's text (docs/fsm-function-decisions.md; Graph.prototype.addText of draw.io)."""
import unittest,xml.etree.ElementTree as E
import assist
from adapters import drawio as D,edit,rtl
from test_v1150 import built,fsm_of
def arrow_id(s,a,b,page=1):
 r=D.root(s,page);name={o.get('id'):D.label_of(o).split('\n')[0] for o in r if o.get('rtl_kind') in ('state','fsm_frame')}
 return next(o.get('id') for o in r if D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1' and (name.get(D.cell_of(o).get('source')),name.get(D.cell_of(o).get('target')))==(a,b))
def typed(s,a,b,html,own=''):
 """As draw.io does it: the arrow keeps its own text (here own), the typed text is a child cell with HTML."""
 f=E.fromstring(s);r=D.page_root(f.findall('diagram')[1]);i=arrow_id(s,a,b);e=next(o for o in r if o.get('id')==i);D.cell_of(e).set('value',own) if e.tag=='mxCell' else e.set('label',own)
 c=E.SubElement(r,'mxCell',id='typed_'+a+b,value=html,style='edgeLabel;html=1;align=center;verticalAlign=middle;resizable=0;points=[];',vertex='1',connectable='0',parent=i)
 g=E.SubElement(c,'mxGeometry',x='-0.2',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',**{'as':'offset'})
 return D.replace_page(f,1,r)
def label(s,a,b):
 m=fsm_of(s);return next(t['label'] for t in m['transitions'] if (t['from'],t['to'])==(a,b))

class TypedLabel(unittest.TestCase):
 def test_read_as_the_condition(self):
  s=typed(built(),'IDLE','RUN','start &amp;&amp; !abort');self.assertEqual(label(s,'IDLE','RUN'),'start && !abort')
  self.assertEqual(assist.check(s,1)['errors'],[]);self.assertIn('start && !abort',rtl.generate(D.load(s,1)))
 def test_lines_and_own_text(self):
  s=typed(built(),'RUN','IDLE','done<div>/ err = 0</div>');self.assertEqual(label(s,'RUN','IDLE'),'done\n/ err = 0')
  s=typed(built(),'RUN','IDLE','/ err = 0',own='done');self.assertEqual(label(s,'RUN','IDLE'),'done\n/ err = 0')
 def test_arrow_of_a_frame(self):
  s=typed(built(),'work','ERR','abort');m=fsm_of(s);self.assertEqual(m['frames'][0]['transitions'],[{'to':'ERR','label':'abort'}])
 def test_without_text_as_before(self):
  s=built();self.assertEqual(label(s,'IDLE','RUN'),'start');self.assertEqual(label(typed(s,'IDLE','RUN','',own='start'),'IDLE','RUN'),'start')
 def test_not_a_sketch(self):
  s=typed(built(),'IDLE','RUN','start');self.assertIsNone(assist.drawn(s,1)['sketch'])
 def test_ai_rewrites_into_the_arrow(self):
  s=typed(built(),'IDLE','RUN','start &amp;&amp; !abort');x=edit.apply(s,[{'op':'set_text','name':'IDLE -> RUN','text':'start'}],1)
  self.assertEqual(label(x['text'],'IDLE','RUN'),'start');self.assertNotIn('typed_IDLERUN',{o.get('id') for o in D.root(x['text'],1)})
  self.assertEqual(D.label_of(next(o for o in D.root(x['text'],1) if o.get('id')==arrow_id(x['text'],'IDLE','RUN'))),'start')

if __name__=='__main__':unittest.main()
