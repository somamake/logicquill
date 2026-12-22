"""v1.17.0: operations of a proposal on timing charts: set_wave, add_arrow, rename, remove, set_text; new charts."""
import json,random,re,sys,unittest,xml.etree.ElementTree as E
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'tests'))
import assist
from adapters import chartedit,drawio as D,edit,sketch,timing
from core import timing as core
from test_v1160 import SAMPLE,page
def wave(n,a,b,v):return {'op':'set_wave','name':n,'from':a,'to':b,'value':v}
def clock(n,a,b,c=1):return {'op':'set_wave','name':n,'from':a,'to':b,'clock':c}
def arrow(a,b,text='',**k):return {'op':'add_arrow','from':list(a),'to':list(b),**({'text':text} if text else {}),**k}
def do(s,*ops,at=1):return edit.apply(s,list(ops),at)
def sig(s,at=1):return timing.read(s,at)['signals']
def arrows(s,at=1):return (sketch.read(s,at) or {'arrows':[]})['arrows']
def cells(s,at=1):return {o.get('id'):E.tostring(o,encoding='unicode').strip() for o in D.root(s,at)}
def sample(signals,end):
 """Value of each signal in every quarter."""
 out={}
 for n,l in signals.items():out[n]=[next(x[1] for x in reversed(l) if x[0]<=q/4) for q in range(int(end*4))]
 return out
ROWS=[('req',[(0,2,'L'),(2,3,'H'),(3,10,'L')]),('busy',[(0,3,'L'),(3,8,'H'),(8,10,'L')]),('data',[(0,3,'?'),(3,8,'DATA_A'),(8,10,'?')])]

class Wave(unittest.TestCase):
 def test_interval(self):
  s=page(ROWS);x=do(s,wave('busy',5,6,0));self.assertEqual(sig(x['text'])['busy'],[[0,0],[3,1],[5,0],[6,1],[8,0]]);self.assertEqual(x['lines'],['波形: busy の 5〜6 を 0 に'])
  a,b=cells(s),cells(x['text']);self.assertEqual({k for k in a if a[k]!=b.get(k)},{'s1_1'});self.assertEqual(len(b),len(a)+2)  # the High is cut, two parts are new
  self.assertEqual(timing.read(x['text'],1)['errors'],[]);self.assertEqual(assist.check(x['text'],1)['warnings'],[w for w in assist.check(s,1)['warnings'] if 'busy' not in w])
 def test_clock(self):
  s=page([('clk',[(0,24,'L')])]);x=do(s,clock('clk',0,24),wave('clk',12,16,0));w=sig(x['text'])['clk']
  self.assertEqual([p for p,v in w if v==1],[*range(12),*range(16,24)]);self.assertEqual(w[23],[11.5,0]);self.assertEqual(w[24],[16,1])
  self.assertEqual(x['lines'],['波形: clk の 0〜24 を 周期 1 のクロック に','波形: clk の 12〜16 を 0 に']);self.assertNotIn('clock',json.dumps([o.attrib for o in D.root(x['text'],1)]))
  self.assertEqual(core.clock(1,3.5,2),[(1,2,1),(2,3,0),(3,3.5,1)])  # cut where the interval ends
 def test_grow_and_move(self):
  # the same level beside it becomes one part; the picture has no seam
  x=do(page(ROWS),wave('busy',8,9,1),wave('req',2,3,0),wave('req',4,5,1))['text'];self.assertEqual(sig(x)['busy'],[[0,0],[3,1],[9,0]]);self.assertEqual(sig(x)['req'],[[0,0],[4,1],[5,0]])
  self.assertEqual(sum(o.get('rtl_kind') in D.WAVE_STYLES for o in D.root(x,1)),9)
 def test_values(self):
  x=do(page(ROWS),wave('data',3,5,"8'h1F"),wave('data',8,9,'A<B & C'),wave('req',0,1,None))['text'];self.assertEqual(sig(x)['data'],[[0,None],[3,"8'h1F"],[5,'DATA_A'],[8,'A<B & C'],[9,None]]);self.assertEqual(sig(x)['req'][0],[0,None])
  # a value that gets longer is one value, not two
  self.assertEqual(sig(do(page(ROWS),wave('data',3,9,'DATA_A'))['text'])['data'],[[0,None],[3,'DATA_A'],[9,None]])
  self.assertEqual(sig(do(page(ROWS),wave('data',3,8,'0'))['text'])['data'][1],[3,'0'])
 def test_text_on_a_level(self):
  s=page([('a',[(0,4,'H','Write'),(4,6,'L')])]);self.assertEqual(do(s,wave('a',0,5,0))['lines'],['波形: a の 0〜5 を 0 に（消える文字: Write）'])
  self.assertEqual(sig(do(s,wave('a',1,2,0))['text'])['a'],[[0,1,'Write'],[1,0],[2,1],[4,0]]);self.assertEqual(sig(do(s,wave('a',0,4,1))['text'])['a'],[[0,1,'Write'],[4,0]])
 def test_new_row(self):
  note='<mxCell id="note" value="memo" style="text;" vertex="1" parent="1"><mxGeometry x="200" y="225" width="80" height="20" as="geometry"/></mxCell>'
  s=page(ROWS,more=[note]);x=do(s,wave('ack [1:0]',0,10,'2'));self.assertEqual(x['lines'][0],'信号を追加: ack [1:0]');self.assertEqual(list(sig(x['text'])),['req','busy','data','ack [1:0]'])
  r=D.root(x['text'],1);c={o.get('id'):o for o in r};n=next(o for o in r if o.get('label')=='ack [1:0]');self.assertEqual(D.absolute_rect(c,n.get('id')),(40,250,120,20))  # clear of the note
  for k,v in cells(s).items():self.assertEqual(cells(x['text'])[k],v)
 def test_lines_of_high(self):
  x=do(page([('rst_n',[(0,6,'H')])]),wave('rst_n',1,3,0))['text'];self.assertEqual([(D.style_value(D.cell_of(o),'left'),D.style_value(D.cell_of(o),'right')) for o in D.root(x,1) if o.get('rtl_kind')=='wave_high'],[('0','1'),('1','0')]);self.assertEqual(assist.check(x,1)['warnings'],[])
 def test_inaccurate_drawing_and_group(self):
  f=E.fromstring(page([('a',[(0,2.05,'L'),(1.95,4,'H')])],x0=213));r=D.page_root(f.findall('diagram')[1]);c={o.get('id'):o for o in r}
  E.SubElement(r,'mxCell',id='grp',value='',style='group',vertex='1',parent='1').append(E.Element('mxGeometry',x='100',y='90',width='10',height='10',**{'as':'geometry'}))
  for k in ('n0','s0_0','s0_1'):
   o=c[k].find('mxCell');o.set('parent','grp');g=o.find('mxGeometry');g.set('x',str(float(g.get('x'))-100));g.set('y',str(float(g.get('y'))-90))
  x=do(E.tostring(f,encoding='unicode'),wave('a',1,3,'V'),wave('b',0,4,1))['text'];t=timing.read(x,1);self.assertEqual((t['signals'],t['errors']),({'a':[[0,0],[1,'V'],[3,1]],'b':[[0,1]]},[]))
 def test_refused(self):
  s=page(ROWS)
  for o,want in ((wave('a',3,3,1),'from < to'),(wave('a',0,1.1,1),'0.25'),(wave('a',-1,1,1),'0 <= from'),(wave('a',0,True,1),'positions'),(wave('a',0,1,2),'value must be'),(wave('a',0,1,True),'value must be'),(wave('a',0,1,''),'value must be'),(wave('a@1',0,1,1),'name must'),
    (clock('a',0,4,.25),'multiple of 0.5'),({**wave('a',0,1,1),'clock':1},'either'),({'op':'set_wave','name':'a','from':0,'to':1},'either'),({**wave('a',0,1,1),'x':3},'unknown field'),(arrow(('req',2),('nix',3)),'no signal nix (signals: req, busy, data)'),
    (arrow(('req',2),('busy',11)),'position 11 of busy'),(arrow(('req',2),('req',2)),'same place'),({'op':'add_arrow','from':'req','to':['busy',3]},'[signal, position]'),({'op':'remove','name':'req@2 -> busy@3'},'no arrow'),({'op':'remove','name':'nix'},'no signal'),
    ({'op':'rename','name':'req','to':'busy'},'already'),({'op':'add_port','name':'p','direction':'input'},'timing chart takes only')):
   with self.assertRaises(ValueError,msg=str(o)) as e:do(s,o)
   self.assertIn(want,str(e.exception));self.assertIn('operation 0 (',str(e.exception))
  with self.assertRaises(ValueError) as e:do(s,wave('a',0,1,1),at=0)
  self.assertIn('not a timing chart',str(e.exception))
  with self.assertRaises(ValueError) as e:do(page([]),wave('a',2,3,1))
  self.assertIn('position 0',str(e.exception))
  with self.assertRaises(ValueError) as e:do(page([('a',[(0,1,'L')]),('a',[(0,1,'L')])]),wave('a',0,1,1))
  self.assertIn('2 rows a',str(e.exception))
 def test_random(self):
  """Many changes one after another against the plain meaning: in [from, to) the new value, elsewhere the old one."""
  rnd=random.Random(17);vals=[0,1,None,'A','B']
  for _ in range(25):
   s=page(ROWS);now=sample(sig(s),10);ops=[]
   for _ in range(8):
    n=rnd.choice(list(now));a,b=sorted(rnd.sample(range(41),2));v=rnd.choice(vals)
    if rnd.random()<.2:ops.append(clock(n,a/4,b/4));new=[1-(q-a)//2%2 for q in range(a,b)]
    else:ops.append(wave(n,a/4,b/4,v));new=[v]*(b-a)
    now[n][a:b]=new
   x=do(s,*ops);t=timing.read(x['text'],1);self.assertEqual(sample(t['signals'],10),now,ops);self.assertEqual(t['errors'],[])
   y=s
   for o in ops:y=do(y,o)['text']
   self.assertEqual(sig(y),t['signals'])

class Arrows(unittest.TestCase):
 A='req を受けて開始'
 def made(self,*more):return do(page(ROWS),arrow(('req',2),('busy',3),self.A),arrow(('data',3),('data',8),'この間は変えない',both=True),*more)
 def test_read_back(self):
  x=self.made();self.assertEqual(arrows(x['text']),[{'from':'req@2','to':'busy@3','text':self.A},{'from':'data@3','to':'data@8','text':'この間は変えない','heads':'both'}])
  self.assertEqual(x['lines'],[f'矢印を追加: req@2 → busy@3（{self.A}）','寸法を追加: data@3 ↔ data@8（この間は変えない）']);self.assertEqual(sig(x['text']),sig(page(ROWS)))
  for k,v in cells(page(ROWS)).items():self.assertEqual(cells(x['text'])[k],v)
  for o in list(D.root(x['text'],1))[-2:]:self.assertEqual((o.tag,[k for k in o.attrib if k.startswith('rtl')]),('mxCell',[]))  # plain draw.io arrows
 def test_inside_a_part(self):
  x=do(page(ROWS),arrow(('busy',5),('req',6.25)),arrow(('busy',4),('busy',6)))['text'];self.assertEqual(arrows(x),[{'from':'busy@5','to':'req@6.25'},{'from':'busy@4','to':'busy@6'}])
 def test_texts_do_not_lie_on_parts(self):
  x=self.made(arrow(('req',3),('data',8),'遠い行へ'),arrow(('data',4),('data',6),'二つ目',both=True),arrow(('busy',3),('busy',4),'短い所の長い説明',both=True))['text'];c=chartedit.Chart(D.root(x,1));parts=[c.rect(g[4]) for n in c.rows() for g in n['segments']];texts=[]
  for o in c.edges():
   p=c.ends(o);q=next((q for q in D.cell_of(o).iter('mxPoint') if q.get('as')=='offset'),None);x,y=(p[0][0]+p[1][0])/2+(float(q.get('x')) if q is not None else 0),(p[0][1]+p[1][1])/2+(float(q.get('y')) if q is not None else 0);w=chartedit.wide(sketch.label(o))/2;texts.append((x-w,y-6,x+w,y+6))
  hit=lambda a,b:a[0]<b[2] and a[2]>b[0] and a[1]<b[3] and a[3]>b[1]
  self.assertFalse([t for t in texts for a,b,w,h in parts if hit(t,(a,b,a+w,b+h))]);self.assertFalse([1 for i,t in enumerate(texts) for u in texts[:i] if hit(t,u)])
 def test_follow_the_change(self):
  s=self.made()['text'];x=do(s,wave('busy',3,4,0),wave('data',3,9,'DATA_A'))
  self.assertEqual([(a['from'],a['to']) for a in arrows(x['text'])],[('req@2','busy@4'),('data@3','data@9')]);self.assertIn('矢印の位置が変わる: req@2 → busy@3 を req@2 → busy@4 に',x['lines'])
  self.assertEqual(arrows(do(s,wave('busy',2,3,1))['text'])[0]['to'],'busy@2')  # earlier
 def test_stay(self):
  s=self.made()['text']
  for o in (wave('data',3,5,'B'),wave('data',4,5,'B'),wave('data',0,10,0),wave('busy',3,8,None),wave('busy',4,5,0),wave('busy',3,8,1)):self.assertEqual(arrows(do(s,o)['text']),arrows(s),o)
  # inside a part that is cut or grows: the same position
  s=do(page(ROWS),arrow(('busy',5),('req',5)))['text']
  for o in (wave('busy',3,4,0),wave('busy',6,7,0),wave('busy',8,10,1),wave('busy',4,6,0),wave('req',4,7,1)):self.assertEqual([(a['from'],a['to']) for a in arrows(do(s,o)['text'])],[('busy@5','req@5')],o)
 def test_edit(self):
  s=self.made(arrow(('req',2),('busy',3),'二本目'))['text'];x=do(s,{'op':'set_text','name':'req@2 -> busy@3 #2','text':'a < b\nif c<d'},{'op':'remove','name':'data@3 -> data@8'})
  self.assertEqual([a.get('text') for a in arrows(x['text'])],[self.A,'a < b\nif c<d']);self.assertEqual(x['lines'],['矢印の文字を変更: req@2 -> busy@3 #2: 二本目 → a < b\nif c<d','矢印を削除: data@3 -> data@8'])
  x=do(s,{'op':'rename','name':'busy','to':'running'},{'op':'remove','name':'data'});self.assertEqual(list(sig(x['text'])),['req','running']);self.assertEqual([a['to'] for a in arrows(x['text'])],['running@3']*2);self.assertEqual(x['lines'],['名前を変更: busy → running','信号を削除: data（つながる矢印 1 本も）'])
 def test_arrows_of_the_person(self):
  # html labels, and a text typed on the line (a cell of its own)
  more=['<mxCell id="e" value="" style="endArrow=classic;html=1;" edge="1" parent="1" source="s0_1" target="s1_1"><mxGeometry relative="1" as="geometry"/></mxCell>','<mxCell id="t" value="old&lt;br&gt;text" style="edgeLabel;html=1;" vertex="1" connectable="0" parent="e"><mxGeometry relative="1" as="geometry"/></mxCell>']
  s=page(ROWS,more=more);self.assertEqual(arrows(s),[{'from':'req@2','to':'busy@3','text':'old\ntext'}])
  x=do(s,{'op':'set_text','name':'req@2 -> busy@3','text':'a<b & c'})['text'];self.assertEqual(arrows(x)[0]['text'],'a<b & c');self.assertIn('t',cells(x))
  self.assertNotIn('text',arrows(do(s,{'op':'set_text','name':'req@2 -> busy@3','text':''})['text'])[0]);self.assertEqual(arrows(do(s,{'op':'remove','name':'req@2 -> busy@3'})['text']),[])
  self.assertEqual(arrows(do(s,wave('busy',3,4,0))['text'])[0]['to'],'busy@4')  # tied to the part as a whole: goes with it
 def test_sample(self):
  # a drawing with free arrows, notes and a break: only busy changes, the arrow to its end goes with it
  x=do(SAMPLE,wave('busy',8,9,1),wave('err',0,10,0),at=0);self.assertEqual(sig(x['text'],0)['busy'],[[0,0],[3,1],[9,0]]);self.assertEqual(arrows(x['text'],0)[1]['to'],'busy@9');b=cells(x['text'],0)
  self.assertEqual({k for k,v in cells(SAMPLE,0).items() if b.get(k)!=v},{'cycle_40','cycle_41'})  # the arrow is fixed to the end of the High

class Proposal(unittest.TestCase):
 def test_example_of_the_guide(self):
  found=[json.loads(x) for x in re.findall(r'```json\n(.*?)```',(ROOT/'docs'/'ai-guide.md').read_text(encoding='utf-8'),re.S)];p,=[b for b in found if any('grid' in q for q in b.get('new_pages',[]))]
  done,f=self.run_(page([]),p);self.assertEqual((f['errors'],f['warnings']),([],[]));self.assertEqual(sig(done['text'],2)['busy'],[[0,0],[3,1],[8,0]]);self.assertEqual(sum(v==1 for _,v in sig(done['text'],2)['clk']),20)
 def run_(self,s,p,at=0):return assist.outcome(s,at,lambda k:assist.NO_SCENARIO,assist.given(p))
 def test_new_chart(self):
  ops=[clock('clk',0,10),wave('req',0,10,0),wave('req',2,3,1),wave('data',0,10,None),wave('data',3,8,'DATA_A'),arrow(('req',2),('data',3),'受付')]
  p={'message':'m','page':'開始の順序','new_pages':[{'name':'開始の順序','grid':'5 ns','ops':ops}]}
  done,f=self.run_(page([]),p);self.assertEqual((f['errors'],f['warnings'],f['simulation']),([],[],None));self.assertEqual(assist.brief(f),{'errors':[],'chart':True});t=assist.drawn(done['text'],2)
  self.assertEqual((t['timing']['grid'],t['timing']['end'],t['timing']['signals']['data']),('5 ns',10,[[0,None],[3,'DATA_A'],[8,None]]));self.assertEqual(D.tidy(done['text'],2)['count'],0)
  # beside a change of the circuit that is open
  done,f=self.run_(page([]),{**p,'page':None,'ops':[{'op':'add_port','name':'b','direction':'input'}]});self.assertEqual([c['page'] for c in done['changes']][0],'開始の順序');self.assertEqual(len(D.load(done['text'],0)['ports']),2);self.assertIsNotNone(f['simulation'])
 def test_existing_chart(self):
  done,f=self.run_(page(ROWS),{'ops':[wave('busy',8,12,0)]},1);self.assertEqual(f['errors'],[]);self.assertTrue(any(w.startswith('req: 位置 10 で終わって') for w in f['warnings']));self.assertTrue(done['cells'])
  _,f=self.run_(page(ROWS),{'ops':[wave('busy',11,12,0)]},1);self.assertIn('busy: 位置 10〜11 に何も描かれていません',f['errors'][0])
 def test_compared_in_the_browser(self):
  # after every edit the browser compares what the page means: a chart by its waves, a circuit as before
  s=page(ROWS);self.assertEqual(assist.logic(s,1)['signals'],sig(s));self.assertEqual(assist.logic(s,0),D.load(s,0));self.assertNotEqual(assist.logic(s,1),assist.logic(do(s,wave('busy',3,4,0))['text'],1))
 def test_refused(self):
  ok=[wave('a',0,1,1)]
  for p,want in (({'new_pages':[{'name':'c','ops':ok}]},'not a timing chart'),({'new_pages':[{'name':'c','grid':'fast','ops':ok}]},'grid must be'),({'new_pages':[{'name':'chart','grid':'1 ns','ops':ok}]},'already'),({'new_pages':[{'name':'a\nb','grid':'1 ns','ops':ok}]},'1 行'),
    ({'page':'chart','ops':ok,'scenario':{'cycles':4}},'no scenario')):
   with self.assertRaises(ValueError,msg=str(p)) as e:self.run_(page(ROWS),p)
   self.assertIn(want,str(e.exception))
if __name__=='__main__':unittest.main()
