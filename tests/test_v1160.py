"""v1.16.0: timing charts are read from a page of palette parts, checked, and told to the AI; they are no circuit."""
import json,unittest,xml.etree.ElementTree as E
from pathlib import Path
import assist
from adapters import drawio as D,edit,sketch,timing
from core import timing as core
ROOT=Path(__file__).resolve().parents[1]
SAMPLE=(ROOT/'docs'/'timing-chart-sample.drawio').read_text(encoding='utf-8')
W={'H':'wave_high','L':'wave_low','?':'wave_any'}

def page(rows,box='timing\ngrid = 1 cycle',x0=160,more=()):
 """A file with a circuit page and a chart page. rows: {name: [(from, to, 'H' | 'L' | '?' | value[, text])]}, in grid units."""
 f=E.fromstring(D.export({'ports':[{'name':'a','direction':'input','width':1,'x':0,'y':0}],'instances':[],'nets':[]}));r=D.new_page(f,'chart','chart')
 def put(i,k,text,style,x,y,w,h=D.WAVE_HEIGHT):
  o,c=D.obj(r,i,text,style,rtl_kind=k);D.geometry(c,x,y,w,h)
 if box is not None:put('box','timing',box,D.TIMING_STYLE,40,20,160,40)
 for j,(n,segs) in enumerate(rows):
  y=100+40*j;put(f'n{j}','wave_name',n,D.WAVE_NAME_STYLE,40,y,120)
  for q,(a,b,v,*t) in enumerate(segs):k=W.get(v,'wave_value');put(f's{j}_{q}',k,t[0] if t else v if k=='wave_value' else '',D.WAVE_STYLES[k],x0+40*a,y,40*(b-a))
 for x in more:r.append(E.fromstring(x))
 return E.tostring(f,encoding='unicode')
def chart(*a,**k):return timing.read(page(*a,**k),1)

class Read(unittest.TestCase):
 def test_rows(self):
  c=chart([('req',[(0,2,'L'),(2,3,'H'),(3,6,'L')]),('data',[(0,3,'?'),(3,5,'DATA_A'),(5,6,"8'h1F")])])
  self.assertEqual(c['signals'],{'req':[[0,0],[2,1],[3,0]],'data':[[0,None],[3,'DATA_A'],[5,"8'h1F"]]})
  self.assertEqual((c['grid'],c['end'],c['errors'],c['warnings']),('1 cycle',6,[],[]));self.assertNotIn('ends',c)
 def test_inaccurate_drawing_and_quarters(self):
  # a few pixels do not matter; a change inside a grid unit is read; the first wave starts at 0 wherever it stands
  c=chart([('a',[(0,2.05,'L'),(1.95,4,'H')]),('b',[(0.06,2.5,'L'),(2.5,4.04,'H')])],x0=210)
  self.assertEqual(c['signals'],{'a':[[0,0],[2,1]],'b':[[0,0],[2.5,1]]});self.assertEqual((c['end'],c['errors'],c['warnings']),(4,[],[]))
 def test_pieces(self):
  # levels drawn in pieces are one; equal bus values side by side are two values; a text on a level is kept
  c=chart([('a',[(0,1,'H'),(1,2,'H'),(2,3,'H','Write')]),('d',[(0,1,'D'),(1,2,'D'),(2,2.5,'?'),(2.5,3,'?')])])
  self.assertEqual(c['signals'],{'a':[[0,1],[2,1,'Write']],'d':[[0,'D'],[1,'D'],[2,None]]})
 def test_order_of_cells_does_not_matter(self):
  self.assertEqual(chart([('a',[(3,4,'L'),(0,1,'L'),(1,3,'H')])])['signals'],{'a':[[0,0],[1,1],[3,0]]})
 def test_in_a_group_and_formatted(self):
  f=E.fromstring(page([('a',[(0,1,'L'),(1,2,'V')]),('b',[(0,2,'H')])]));r=D.page_root(f.findall('diagram')[1]);c={o.get('id'):o for o in r}
  E.SubElement(r,'mxCell',id='grp',value='',style='group',vertex='1',parent='1').append(E.Element('mxGeometry',x='100',y='90',width='10',height='10',**{'as':'geometry'}))
  for k in ('n0','s0_0','s0_1'):
   o=c[k].find('mxCell');o.set('parent','grp');g=o.find('mxGeometry');g.set('x',str(float(g.get('x'))-100));g.set('y',str(float(g.get('y'))-90))
  D.set_style(c['s0_1'].find('mxCell'),{'html':'1'});D.set_style(c['box'].find('mxCell'),{'html':'1'});c['s0_1'].set('label','<b>V</b>&nbsp;1');c['box'].set('label','timing<br>grid = 5 ns')
  x=timing.read(E.tostring(f,encoding='unicode'),1);self.assertEqual(x['signals'],{'a':[[0,0],[1,'V 1']],'b':[[0,1]]});self.assertEqual((x['grid'],x['errors']),('5 ns',[]))
 def test_sample(self):
  # the chart of the decision sheet: values, the free arrows and the break mark
  c=assist.drawn(SAMPLE,0);t=c['timing'];self.assertEqual((t['errors'],t['warnings']),([],[]))
  self.assertEqual(t['signals']['busy'],[[0,0],[3,1],[8,0]]);self.assertEqual(t['signals']['state'],[[0,'IDLE'],[3,'RUN'],[8,'IDLE']])
  a=c['sketch']['arrows'];self.assertIn({'from':'req@2.5','to':'state@3','text':'req を受けて開始'},a);self.assertIn({'from':'done@7.5','to':'busy@8','text':'done で終了'},a)  # fixed inside a part, and at its end
  self.assertIn([[280,390],[480,390]],[x.get('points') for x in a])  # a span that touches nothing: from 3 to 8
  self.assertTrue(any(b['name']=='数サイクル' for b in c['sketch']['boxes']))
  self.assertEqual(timing.read(SAMPLE,1)['signals']['busy'],[[0,0],[2.5,1],[6,0]])
  self.assertIsNone(timing.read(SAMPLE,2))  # the list of the parts is a plain drawing

class Check(unittest.TestCase):
 def both(self,*a,**k):c=assist.check(page(*a,**k),1);return c['errors'],c['warnings']
 def test_shape_of_the_answer(self):
  s=page([('a',[(0,2,'H')])]);c=assist.check(s,1);self.assertEqual(set(c),set(assist.check(s,0))|{'timing'});self.assertEqual(c['timing']['signals'],{'a':[[0,1]]})
 def test_overlap_and_gap(self):
  e,_=self.both([('a',[(0,3,'L'),(2,4,'H')]),('b',[(0,1,'L'),(2,4,'H')])])
  self.assertEqual(len(e),2);self.assertIn('a: 位置 2〜3 で区間が重なっています',e);self.assertTrue(e[1].startswith('b: 位置 1〜2 に何も描かれていません'))
  e,_=self.both([('a',[(0,4,'L'),(1,2,'H')])]);self.assertEqual(e,['a: 位置 1〜2 で区間が重なっています'])  # one inside another
 def test_names(self):
  e,_=self.both([('a',[(0,1,'L')]),('a',[(0,1,'H')])]);self.assertEqual(e,['a: 同じ名前の行が 2 つ以上あります'])
  self.assertEqual(chart([('a',[(0,1,'L')]),('a',[(0,1,'H')])])['signals'],{'a':[[0,0]],'a (2)':[[0,1]]})  # nothing is lost
  e,_=self.both([('',[(0,1,'L')])]);self.assertEqual(e,['空の信号名があります'])
  f=E.fromstring(page([('a',[(0,1,'L')]),('b',[(0,1,'H')])]));r=D.page_root(f.findall('diagram')[1]);r.remove(next(o for o in r if o.get('id')=='n1'))
  e=assist.check(E.tostring(f,encoding='unicode'),1)['errors'];self.assertEqual(len(e),1);self.assertIn('信号名がありません',e[0])
 def test_ends(self):
  e,w=self.both([('a',[(0,4,'L')]),('b',[(1,3,'H')]),('c',[])]);self.assertEqual(e,[])
  self.assertEqual([x for x in w if not x.startswith('要整理')],['c: 波形が描かれていません','b: 位置 3 で終わっています（チャートの右端は 4）','b: 位置 1 から始まっています（ほかの行は 0 から）'])
  self.assertEqual(chart([('a',[(0,4,'L')]),('b',[(0,3,'H')])])['ends'],{'b':3})
 def test_values(self):
  e,_=self.both([('a',[(0,1,'')])]);self.assertEqual(e,['a: 位置 0 の値が空です'])
  e,_=self.both([('a',[(0,0.05,'L'),(0.05,1,'H')])]);self.assertEqual(e,['a: 位置 0 の区間が短すぎて読めません'])
 def test_box(self):
  rows=[('a',[(0,1,'L')])]
  for box,want in (('chart\ngrid = 1 cycle','1 行目は timing'),('timing\ngrid = fast','「grid = fast」を読めません'),('timing\ngrid = 0 ns','読めません'),('timing\nsize = 3','「size = 3」を読めません')):
   e,_=self.both(rows,box);self.assertEqual(len(e),1,e);self.assertIn(want,e[0])
  self.assertEqual(self.both(rows,'timing'),([],[]));self.assertIsNone(chart(rows,'timing')['grid'])
  second='<object label="timing" id="b2" rtl_kind="timing"><mxCell style="" vertex="1" parent="1"><mxGeometry x="0" y="400" width="80" height="40" as="geometry"/></mxCell></object>'
  self.assertIn('2 つ以上',self.both(rows,more=[second])[0][0])
 def test_empty_chart(self):self.assertEqual(self.both([]),([],[]));self.assertEqual(chart([])['end'],0)
 def test_parts_without_a_box(self):
  s=page([('a',[(0,1,'L')])],None);self.assertIsNone(timing.read(s,1));self.assertTrue(any('見出しの箱' in w for w in assist.check(s,1)['warnings']))

class Lines(unittest.TestCase):
 def lines(self,s):
  return {o.get('id'):(D.style_value(D.cell_of(o),'left'),D.style_value(D.cell_of(o),'right')) for o in D.root(s,1) if o.get('rtl_kind')=='wave_high'}
 def test_high_from_the_start(self):
  # XRST: high, low for a while, high until the end: no line where nothing changes
  s=page([('XRST',[(0,1,'H'),(1,3,'L'),(3,6,'H')]),('d',[(0,2,'?'),(2,4,'H'),(4,5,'H'),(5,6,'V')])]);c=assist.check(s,1)
  self.assertEqual(c['errors'],[]);self.assertEqual(len(c['warnings']),4);self.assertTrue(c['warnings'][0].startswith('要整理: XRST: 位置 0 の High'))
  x=D.tidy(s,1);self.assertEqual(self.lines(x['text']),{'s0_0':('0','1'),'s0_2':('1','0'),'s1_1':('1','0'),'s1_2':('0','1')})
  self.assertEqual(timing.read(x['text'],1)['signals'],timing.read(s,1)['signals']);self.assertEqual(timing.read(x['text'],1)['signals']['XRST'],[[0,1],[1,0],[3,1]])
  self.assertEqual(D.tidy(x['text'],1)['count'],0);self.assertEqual(assist.check(x['text'],1)['warnings'],[])
 def test_lines_come_back(self):
  # what was the start is now in the middle: the line is drawn again
  s=D.tidy(page([('a',[(1,2,'H')])]),1)['text'];self.assertEqual(self.lines(s),{'s0_0':('0','0')})
  f=E.fromstring(s);r=D.page_root(f.findall('diagram')[1]);o,c=D.obj(r,'new','',D.WAVE_STYLES['wave_low'],rtl_kind='wave_low');D.geometry(c,160,100,40,20)
  self.assertEqual(self.lines(D.tidy(E.tostring(f,encoding='unicode'),1)['text']),{'s0_0':('1','0')})

class NoCircuit(unittest.TestCase):
 def test_actions_for_circuits(self):
  s=page([('a',[(0,1,'L')])])
  for f in (lambda:D.load(s,1),lambda:D.insert(s,1,'inv')):
   with self.assertRaises(ValueError) as e:f()
   self.assertIn('ページ chart はタイミングチャートです',str(e.exception))
  with self.assertRaises(ValueError) as e:edit.apply(s,[{'op':'add','name':'u','module':'inv'}],1)
  self.assertIn('a timing chart takes only',str(e.exception))
  self.assertEqual(D.tidy(s,1)['count'],0);self.assertEqual(D.tidy(s,1)['text'],s);self.assertEqual(D.sync(s,1)['text'],s)
  self.assertIn('タイミングチャート',assist.simulate(s,1,assist.NO_SCENARIO)['error'])
 def test_other_pages_are_untouched(self):
  s=page([('a',[(0,1,'L')])]);self.assertEqual([p['name'] for p in D.load(s,0)['ports']],['a']);self.assertEqual(D.file_modules(s,0),[])
 def test_circuit_parts_on_a_chart(self):
  port='<object label="p" id="p" rtl_kind="port" rtl_name="p" rtl_direction="input"><mxCell style="" vertex="1" parent="1"><mxGeometry x="0" y="300" width="60" height="30" as="geometry"/></mxCell></object>'
  s=page([('a',[(0,1,'L')])],more=[port]);self.assertEqual(len(assist.check(s,1)['errors']),1);self.assertEqual(D.file_modules(s,0),[])

class Told(unittest.TestCase):
 def free(self):
  cell=lambda i,v,style,geo,**k:f'<mxCell id="{i}" value="{v}" style="{style}" parent="1" '+' '.join(f'{a}="{b}"' for a,b in k.items())+f'>{geo}</mxCell>'
  box=lambda x,y,w,h:f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/>'
  return page([('req',[(0,2,'L'),(2,4,'H')]),('ack',[(0,3,'L'),(3,4,'H')])],more=[
   cell('t','2 cycles at most','text;',box(250,190,100,20),vertex=1),cell('fr','start','dashed=1;fillColor=none;',box(230,90,60,80),vertex=1),
   cell('e','why','endArrow=classic;','<mxGeometry relative="1" as="geometry"/>',edge=1,source='s0_1',target='s1_1')])
 def test_free_drawing(self):
  x=sketch.read(self.free(),1);self.assertEqual(x['arrows'],[{'from':'req@2','to':'ack@3','text':'why'}])
  b={q['name']:q for q in x['boxes']};self.assertEqual(set(b),{'2 cycles at most','start'})  # the parts of the chart are not repeated as boxes
  self.assertIn('ack@3',b['2 cycles at most']['near'])
 def test_selection(self):
  s=self.free();got=sketch.selected(s,'chart',['s0_1','n1','e']);self.assertEqual(got['waves'],['req@2','ack']);self.assertEqual(got['arrows'][0]['from'],'req@2')
  self.assertNotIn('waves',sketch.selected(s,D.pages(s)[0]['id'],[D.root(s,0)[2].get('id')]))
 def test_json(self):json.dumps(assist.drawn(self.free(),1))

class Files(unittest.TestCase):
 def test_palette(self):
  e={x['title']:x for x in D.library_entries()}
  for t,k in (('タイミングチャート','timing'),('信号名','wave_name'),('High','wave_high'),('Low','wave_low'),('値','wave_value'),('未規定','wave_any')):self.assertIn(f'rtl_kind="{k}"',e[t]['xml'])
  self.assertEqual((e['High']['w'],e['Low']['w']),(timing.UNIT,timing.UNIT))
 def test_visible_in_plain_drawio(self):
  # every part differs by its shape, not only by the mark: lines on top or at the bottom, a hexagon, a gray box
  v=D.WAVE_STYLES;self.assertIn('top=1;bottom=0',v['wave_high']);self.assertIn('top=0;bottom=1',v['wave_low']);self.assertIn('hexagon',v['wave_value']);self.assertIn('#d9d9d9',v['wave_any'])
 def test_core_knows_no_drawio(self):self.assertNotIn('import',(ROOT/'core'/'timing.py').read_text(encoding='utf-8').split('"""',2)[2])
 def test_position(self):self.assertEqual([core.position(v) for v in (2.04,1.96,2.5,2.26,-0.02)],[2,2,2.5,2.25,0])
if __name__=='__main__':unittest.main()
