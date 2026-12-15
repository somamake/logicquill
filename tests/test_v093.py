"""v0.9.3: FF reset value (INIT), counter that returns to 0 after MAX, comparison of two values, reduction
gates (all bits AND/OR/XOR) and a subtractor."""
import unittest,shutil,xml.etree.ElementTree as E
from functools import reduce
from core.ir import library,validate,resolve,width_of,holds
from adapters import drawio,rtl
from simulation.run import run
import comptest

ICARUS=shutil.which('iverilog') and shutil.which('vvp')
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def kids(x,parent,kind=None):return [o for o in drawio.root(x) if o.find('mxCell') is not None and o.find('mxCell').get('parent')==parent and (kind is None or o.get('rtl_kind')==kind)]
def geo(o):g=o.find('mxCell/mxGeometry');return {k:float(g.get(k,0)) for k in ('x','y','width','height')}
def one(module,params=None,**extra):return {'version':1,'ports':[],'instances':[{'name':'u','module':module,'parameters':params or {},'x':100,'y':100,**extra}],'nets':[]}
def P(n,d,w,x,y,**k):return {'name':n,'direction':d,'width':w,'x':x,'y':y,**k}
def I(n,m,x,y,ps=None):return {'name':n,'module':m,'parameters':ps or {},'x':x,'y':y}
def N(n,a,*b):return {'name':n,'driver':a,'sinks':list(b)}

def design():
 """Decimal counter q (0..9); parity = ^q; {bo,d} = q - 3; eq/lt/gt = q vs 5; t toggles from reset value 1."""
 return {'version':1,'ports':[P('en','input',1,20,90),P('clk','input',1,20,300,role='clock'),P('rst_n','input',1,20,340,role='reset',active='low'),
   P('parity','output',1,760,50),P('d','output',4,760,130),P('bo','output',1,760,170),P('eq','output',1,760,230),P('lt','output',1,760,270),P('gt','output',1,760,310),P('t','output',1,760,400)],
  'instances':[I('u_cnt','counter',200,80,{'WIDTH':4,'MAX':9}),I('u_par','reduce_xor',420,30),I('u_three','constant',360,160,{'WIDTH':4,'VALUE':3}),I('u_sub','sub',520,120),
   I('u_five','constant',360,260,{'WIDTH':4,'VALUE':5}),I('u_cmp','compare',520,220),I('u_t','dff',420,380,{'INIT':1}),I('u_inv','inv',580,380)],
  'nets':[N('en_net','top.en','u_cnt.en'),N('count','u_cnt.q','u_par.a','u_sub.a','u_cmp.a'),N('p','u_par.y','top.parity'),N('three','u_three.y','u_sub.b'),N('dn','u_sub.d','top.d'),N('bon','u_sub.bo','top.bo'),
   N('five','u_five.y','u_cmp.b'),N('eqn','u_cmp.eq','top.eq'),N('ltn','u_cmp.lt','top.lt'),N('gtn','u_cmp.gt','top.gt'),N('tq','u_t.q','u_inv.a','top.t'),N('nt','u_inv.y','u_t.d')]}

class Parameters(unittest.TestCase):
 def test_power_in_constraints(self):
  self.assertEqual(width_of('2**WIDTH',{'WIDTH':4}),16);self.assertTrue(holds('INIT<2**WIDTH',{'INIT':15,'WIDTH':4}));self.assertFalse(holds('INIT<2**WIDTH',{'INIT':16,'WIDTH':4}))
 def test_ranges(self):
  ok=lambda m,ps:'Invalid parameters u' not in validate(one(m,ps))[0]   # (the lone part is unconnected; only its parameters matter here)
  for m in ('dff','dffe','sdff'):
   self.assertTrue(ok(m,{'INIT':1}));self.assertFalse(ok(m,{'INIT':2}));self.assertFalse(ok(m,{'INIT':-1}));self.assertTrue(ok(m,{'WIDTH':64,'INIT':2**64-1}))
  self.assertTrue(ok('counter',{'MAX':7}));self.assertFalse(ok('counter',{'MAX':8}));self.assertTrue(ok('counter',{'WIDTH':4,'MAX':9}))
 def test_defaults_keep_old_drawings(self):
  # A drawing made before v0.9.3 has no param_INIT / param_MAX: the defaults (reset to 0, full range) apply.
  x=drawio.export(one('dff'));self.assertIsNone(obj(x,'u').get('param_INIT'));self.assertNotIn('Invalid parameters u',validate(drawio.load(x))[0])
 def test_reduction_width_from_net(self):
  d={'version':1,'ports':[P('a','input',8,0,0),P('y','output',1,300,0)],'instances':[I('r','reduce_xor',100,0)],'nets':[N('n','top.a','r.a'),N('o','r.y','top.y')]}
  self.assertEqual(validate(d)[0],[]);self.assertEqual(resolve(d)[0]['instances'][0]['parameters'],{'WIDTH':8})
  self.assertIn('reduce_xor #(.WIDTH(8)) r',rtl.generate(d))

class Symbols(unittest.TestCase):
 def test_reduction_gate_has_one_input(self):
  for op in ('and','or','xor'):
   x=drawio.export(one('reduce_'+op));st=obj(x,'u').find('mxCell').get('style')
   self.assertIn(f'operation={op};',st);self.assertIn('numInputs=1;',st);self.assertEqual(geo(obj(x,'u'))['height'],40)
   pins={q.get('rtl_pin'):geo(q) for q in kids(x,'u','pin')};self.assertEqual(set(pins),{'a','y'});self.assertEqual(pins['a']['y'],pins['y']['y'])  # input in the middle
 def test_labels(self):
  labels=lambda m:{q.get('rtl_pin'):q.get('label') for q in kids(drawio.export(one(m)),'u','pin')}
  self.assertEqual(labels('compare'),{'a':'A','b':'B','eq':'A=B','lt':'A<B','gt':'A>B'});self.assertEqual(obj(drawio.export(one('compare')),'u').get('label'),'COMP')
  self.assertEqual(labels('sub'),{'a':'A','b':'B','d':'D','bo':'BO'});self.assertEqual(obj(drawio.export(one('sub')),'u').get('label'),'A−B')
 def test_parameter_line_stays_left_of_the_reset(self):
  x=drawio.export(one('dffe',{'WIDTH':4,'INIT':10}));W=geo(obj(x,'u'))['width']
  pl=[q for q in kids(x,'u','decor') if q.get('rtl_decor')=='params'][0];rst=[q for q in kids(x,'u','pin') if q.get('rtl_pin')=='rst_n'][0]
  self.assertEqual(pl.get('label'),'WIDTH=4 INIT=10');self.assertIn('whiteSpace=wrap',pl.find('mxCell').get('style'));self.assertLessEqual(geo(pl)['x']+geo(pl)['width'],geo(rst)['x'])
  x=drawio.export(one('dffe',{'WIDTH':4,'INIT':10},mirror=True))         # mirrored: the reset is on the left, the line on the right
  pl=[q for q in kids(x,'u','decor') if q.get('rtl_decor')=='params'][0];rst=[q for q in kids(x,'u','pin') if q.get('rtl_pin')=='rst_n'][0]
  self.assertGreaterEqual(geo(pl)['x'],geo(rst)['x']+geo(rst)['width']);self.assertEqual(geo(pl)['x']+geo(pl)['width'],W)
  self.assertEqual(drawio.tidy(x,0)['count'],0)
 def test_palette(self):
  e={x['title']:x for x in drawio.library_entries()}
  for t in ('全ビット AND','全ビット OR','全ビット XOR（パリティ）','比較 (A, B)','SUB','Counter'):self.assertIn(t,e)
  o=E.fromstring(e['10 進カウンタ']['xml']).find("root/object[@rtl_kind='instance']")
  self.assertEqual((o.get('rtl_module'),o.get('param_WIDTH'),o.get('param_MAX')),('counter','4','9'))

@unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
class OnIcarus(unittest.TestCase):
 def test_counter_returns_to_zero_after_max(self):
  for ps,top in (({'WIDTH':4,'MAX':9},9),({'WIDTH':3},7),({'WIDTH':3,'MAX':0},7)):
   got=[g['q'] for g in comptest.sequential('counter',ps,[{'rst_n':0}]+[{'rst_n':1,'en':1}]*25)]
   self.assertEqual(got,[0]+[(k+1)%(top+1) for k in range(25)],ps)
 def test_reset_loads_init(self):
  for m in ('dff','dffe','sdff'):
   st={'rst_n':1,'d':3,**({'en':1} if m=='dffe' else {})}
   got=[g['q'] for g in comptest.sequential(m,{'WIDTH':4,'INIT':10},[{'rst_n':0},st,{'rst_n':0}])]
   self.assertEqual(got,[10,3,10],m)
 def test_design(self):
  d=drawio.load(drawio.export(design()));self.assertEqual(validate(d)[0],[])
  r=run(d,{'cycles':24,'period':10,'patterns':{'en':[0,1]}});s={v['name']:v['events'] for v in r['signals']}
  at=lambda n,k:int([v for tt,v in s['tb.dut.'+n] if tt<=(10*k+8)*1000][-1],2)
  q=0;t=1
  for k in range(24):
   if k:q=0 if q==9 else q+1;t^=1
   self.assertEqual([at(n,k) for n in ('parity','d','bo','eq','lt','gt','t')],
                    [bin(q).count('1')&1,(q-3)&15,int(q<3),int(q==5),int(q<5),int(q>5),t],k)

if __name__=='__main__':unittest.main()
