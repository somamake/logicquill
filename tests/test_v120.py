"""v1.2.0: wires led around parts and other nets (図面を整える), expected values in the scenario."""
import json,shutil,unittest,xml.etree.ElementTree as E
from pathlib import Path
from adapters import drawio,routing
from simulation import expect
from simulation.run import run
ROOT=Path(__file__).parents[1]
P=lambda n,dr,x,y,w=1,**k:{'name':n,'direction':dr,'width':w,'x':x,'y':y,**k}
I=lambda n,m,x,y,**p:{'name':n,'module':m,'parameters':p,'x':x,'y':y}
N=lambda n,a,*b:{'name':n,'driver':a,'sinks':list(b)}
def design():
 """a -> u1 -> u2 -> y, and a second wire from u1 that must pass u2 to reach z."""
 return {'version':1,'ports':[P('a','input',0,100),P('y','output',600,100),P('z','output',600,200)],
  'instances':[I('u1','inv',160,90),I('u2','inv',360,90)],'nets':[N('n1','top.a','u1.a'),N('n2','u1.y','u2.a','top.z'),N('n3','u2.y','top.y')]}
def straight(s,**given):
 """Routes as simple as possible (one vertical piece in the middle), through whatever is there; waypoints are followed."""
 r=drawio.root(s,0);pg=routing.Page(r);out={}
 for i,(o,c,ea,eb) in pg.wires.items():
  a,b=pg.tips[ea],pg.tips[eb];w=routing.waypoints(c);m=(a[0]+b[0])/2
  out[i]=given.get(i) or [list(q) for q in ([a,*w,b] if w else [a,(m,a[1]),(m,b[1]),b])]
 return out
def wire(s,ea,eb):
 r=drawio.root(s,0);return next((i,o,c) for i,(o,c,x,y) in routing.Page(r).wires.items() if (x,y)==(ea,eb))
def edit(s,fn):f=E.fromstring(s);fn(f.find('diagram/mxGraphModel/root'));return E.tostring(f,encoding='unicode')
def move(s,cid,dx,dy):
 def go(r):
  for o in r:
   if o.get('id')==cid:g=drawio.cell_of(o).find('mxGeometry');g.set('x',str(float(g.get('x'))+dx));g.set('y',str(float(g.get('y'))+dy))
 return edit(s,go)
def problems(s):r=drawio.root(s,0);return routing.Page(r).problems({i:[tuple(q) for q in p] for i,p in straight(s).items()})

class Routing(unittest.TestCase):
 def setUp(self):
  self.s=drawio.export(design());i=wire(self.s,'u1.y','top.z')[0];pg=routing.Page(drawio.root(self.s,0));a,b=pg.tips['u1.y'],pg.tips['top.z']
  self.id=i;self.through={i:[list(a),[560,a[1]],[560,b[1]],list(b)]}      # over u2 and along n3
  self.out=drawio.tidy(self.s,0,straight(self.s,**self.through))
 def test_led_around(self):
  bad=routing.Page(drawio.root(self.s,0)).problems({k:[tuple(q) for q in p] for k,p in straight(self.s,**self.through).items()});self.assertTrue(any('部品 u2' in w for w in bad[self.id]),bad)
  self.assertTrue(any('led around' in c for c in self.out['changes']));self.assertEqual(self.out['unclear'],[]);self.assertEqual(problems(self.out['text']),{})
  self.assertEqual(drawio.load(self.out['text']),drawio.load(self.s))                      # same circuit
  pts=routing.waypoints(wire(self.out['text'],'u1.y','top.z')[2]);self.assertTrue(pts and all(v%10==0 for p in pts for v in p))
 def test_good_wires_stay_automatic(self):
  for a,b in (('top.a','u1.a'),('u2.y','top.y')):self.assertEqual(routing.waypoints(wire(self.out['text'],a,b)[2]),[])
 def test_again_changes_nothing(self):
  t=self.out['text'];self.assertEqual(drawio.tidy(t,0,straight(t))['changes'],[]);self.assertEqual(drawio.tidy(t,0)['changes'],[])
 def test_follows_a_moved_part(self):
  t=move(self.out['text'],'u2',0,60);t=drawio.tidy(t,0,straight(t))['text'];self.assertEqual(problems(t),{});self.assertEqual(drawio.tidy(t,0,straight(t))['changes'],[])
 def test_whole_drawing_moved(self):
  """draw.io moves the waypoints along: the wire is still the tool's."""
  t=self.out['text']
  for i in ('u1','u2','top.a','top.y','top.z'):t=move(t,i,200,100)
  def shift(r):
   for p in r.iter('mxPoint'):
    if p.get('as') is None:p.set('x',str(float(p.get('x'))+200));p.set('y',str(float(p.get('y'))+100))
  t=edit(t,shift);c=wire(t,'u1.y','top.z')[2];tips=routing.Page(drawio.root(t,0)).tips
  self.assertEqual(routing._routed_here(c,tips['u1.y'],tips['top.z'],drawio.style_value(c,'rtlRoute')),'same');self.assertFalse([c for c in drawio.tidy(t,0,straight(t))['changes'] if 'led around' in c])  # (the dots were not moved here)
 def bent(self,t,pts):
  def go(r):
   o=next(o for o in r if o.get('id')==self.id);routing._set_waypoints(drawio.cell_of(o),pts)
  return edit(t,go)
 def test_bent_by_a_person_is_kept(self):
  for start in (self.s,self.out['text']):
   t=self.bent(start,[(560,110),(560,210)]);x=drawio.tidy(t,0,straight(t));self.assertEqual(routing.waypoints(wire(x['text'],'u1.y','top.z')[2]),[(560,110),(560,210)])
   self.assertTrue(any(u.startswith('u1.y の線') and '部品 u2 の上' in u for u in x['unclear']),x['unclear'])
   self.assertTrue(any(w.startswith('読みにくい線: u1.y') for w in drawio.check(t,0,straight(t))['warnings']))
 def test_off_grid_part_is_left_alone(self):
  t=move(self.s,'u1',3,3);x=drawio.tidy(t,0,straight(t,**self.through));self.assertEqual(routing.waypoints(wire(x['text'],'u1.y','top.z')[2]),[]);self.assertTrue(x['unclear'])
 def test_without_routes_nothing_is_led(self):self.assertEqual(drawio.tidy(self.s,0)['changes'],[])
 def test_overlapping_nets_are_separated(self):
  d={'version':1,'ports':[P('a','input',0,100),P('b','input',0,140),P('y','output',400,200),P('z','output',400,240)],'instances':[],'nets':[N('n1','top.a','top.y'),N('n2','top.b','top.z')]}
  s=drawio.export(d);self.assertTrue(problems(s));t=drawio.tidy(s,0,straight(s))['text'];self.assertEqual(problems(t),{})
 def test_samples(self):
  for f in sorted((ROOT/'examples').glob('*.json')):
   with self.subTest(f.stem):
    s=drawio.export(json.loads(f.read_text(encoding='utf-8')));t=drawio.tidy(s,0,straight(s))['text'];self.assertEqual(problems(t),{});self.assertEqual(drawio.load(t,0),drawio.load(s,0));self.assertEqual(drawio.tidy(t,0,straight(t))['changes'],[])

class Expect(unittest.TestCase):
 D={'ports':[P('y','output',0,0,2)],'nets':[N('mid','a.y','b.a')]}
 def test_sampled_just_before_the_edge(self):
  w=[{'name':'y','group':'port','events':[[0,'x'],[5000,'1'],[15000,'10']]}]        # changes exactly at the edges of cycles 0 and 1
  j=lambda e:expect.judge(expect.check(self.D,{'expect':{'y':e}},3),w,10,1)
  self.assertEqual(j([None,1,2]),{'checked':2,'failures':[],'unknown':[]})
  self.assertEqual(j([0,1,1])['failures'],[{'signal':'y','cycle':0,'time':5.0,'expected':0,'got':None},{'signal':'y','cycle':2,'time':25.0,'expected':1,'got':2}])
 def test_refused(self):
  self.assertIsNone(expect.check(self.D,{},4));self.assertEqual(expect.check(self.D,{'expect':{'mid':[None,1],'gone':[1]}},4),([('mid',1,1)],['gone']))
  for e,why in (({'y':1},'リスト'),({'y':[4]},'2 ビット'),({'y':[True]},'使えません'),({'y':[-1]},'使えません'),({'y':[0]*5},'4 サイクル'),([1],'の形')):
   with self.subTest(e),self.assertRaisesRegex(ValueError,why):expect.check(self.D,{'expect':e},4)

@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog not installed')
class Icarus(unittest.TestCase):
 def result(self,name,change=None):
  sc=json.loads((ROOT/'examples'/'scenarios'/(name+'.json')).read_text(encoding='utf-8'));(change or (lambda s:None))(sc);return sc,run(json.loads((ROOT/'examples'/(name+'.json')).read_text(encoding='utf-8')),sc)['expect']
 def test_samples_meet_independent_models(self):
  sc,r=self.result('demo');want=[int(c>=2 and (c-2)%8==3) for c in range(16)]   # counts from cycle 1; compared with 3; one register
  self.assertEqual(sc['expect']['out'],want);self.assertEqual(r,{'checked':16,'failures':[],'unknown':[]})
  sc,r=self.result('shift');din=sc['patterns']['din']+[0]*16;self.assertEqual(sc['expect']['dout'],[din[c-4] if c>=4 else 0 for c in range(16)]);self.assertEqual(r,{'checked':16,'failures':[],'unknown':[]})
 def test_wrong_value_is_found(self):
  r=self.result('demo',lambda s:s['expect']['out'].__setitem__(5,0))[1];self.assertEqual(r['failures'],[{'signal':'out','cycle':5,'time':55.0,'expected':0,'got':1}])
 def test_without_expectations(self):self.assertIsNone(self.result('demo',lambda s:s.pop('expect'))[1])
