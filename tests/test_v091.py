"""v0.9.1: bit slices and concatenation as small parts (slice, concat). Their input widths are derived from
the connected nets (component.json "derived"), so only the bit position is set by the user."""
import unittest,json,shutil,xml.etree.ElementTree as E
from core.ir import library,validate,resolve
from adapters import drawio,rtl,symbols
from simulation.run import run

ICARUS=shutil.which('iverilog') and shutil.which('vvp')
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def kids(x,parent,kind=None):return [o for o in drawio.root(x) if o.find('mxCell') is not None and o.find('mxCell').get('parent')==parent and (kind is None or o.get('rtl_kind')==kind)]
def edit(x,fn):
 f=E.fromstring(x);fn(f.find('diagram/mxGraphModel/root'));return E.tostring(f,encoding='unicode')
def P(n,d,w,x,y,**k):return {'name':n,'direction':d,'width':w,'x':x,'y':y,**k}
def I(n,m,x,y,ps=None):return {'name':n,'module':m,'parameters':ps or {},'x':x,'y':y}
def N(n,a,*b):return {'name':n,'driver':a,'sinks':list(b)}

def design():
 """3-bit counter; y = q[0] & q[2]; pair = {q[2], q[0]}."""
 return {'version':1,'ports':[P('clk','input',1,20,200,role='clock'),P('rst_n','input',1,20,240,role='reset',active='low'),P('en','input',1,20,100),
                              P('y','output',1,640,100),P('pair','output',2,640,200)],
  'instances':[I('u_cnt','counter',180,80),I('s0','slice',340,80),I('s2','slice',340,140,{'LSB':2}),I('g','and2',440,80),I('c','concat',460,180)],
  'nets':[N('en_net','top.en','u_cnt.en'),N('count','u_cnt.q','s0.a','s2.a'),N('b0','s0.y','g.a','c.lo'),N('b2','s2.y','g.b','c.hi'),
          N('y_net','g.y','top.y'),N('pair_net','c.y','top.pair')]}

class Derived(unittest.TestCase):
 def test_input_widths_from_connections(self):
  d=design();self.assertEqual(validate(d)[0],[])
  ps={i['name']:i['parameters'] for i in resolve(d)[0]['instances']}
  self.assertEqual(ps['s0'],{'IN_WIDTH':3});self.assertEqual(ps['s2'],{'LSB':2,'IN_WIDTH':3});self.assertEqual(ps['c'],{'HI_WIDTH':1,'LO_WIDTH':1})
  self.assertEqual({i['name']:i['parameters'] for i in d['instances']}['s0'],{})   # the design itself is not changed
  t=rtl.generate(d);self.assertIn('slice #(.IN_WIDTH(3), .LSB(2), .WIDTH(1)) s2',t);self.assertIn('concat #(.HI_WIDTH(1), .LO_WIDTH(1)) c',t)
 def test_explicit_parameter_wins(self):
  d=design();d['instances'][1]['parameters']['IN_WIDTH']=8
  self.assertIn('Width mismatch u_cnt.q -> s0.a',validate(d)[0])
 def test_chain_settles(self):
  # 4-bit input -> slice [3:2] -> concat with itself -> slice [2:1] -> output
  d={'version':1,'ports':[P('a','input',4,0,0),P('o','output',2,400,0)],'instances':[I('s','slice',100,0,{'LSB':2,'WIDTH':2}),I('c','concat',200,0),I('t','slice',300,0,{'LSB':1,'WIDTH':2})],
     'nets':[N('n1','top.a','s.a'),N('n2','s.y','c.hi','c.lo'),N('n3','c.y','t.a'),N('n4','t.y','top.o')]}
  self.assertEqual(validate(d)[0],[]);ps={i['name']:i['parameters'] for i in resolve(d)[0]['instances']}
  self.assertEqual((ps['c']['HI_WIDTH'],ps['c']['LO_WIDTH'],ps['t']['IN_WIDTH']),(2,2,4))
 def test_constraints(self):
  d=design();d['instances'][2]['parameters']['LSB']=3          # bit 3 of a 3-bit bus
  self.assertIn('Invalid parameters s2',validate(d)[0])
  d=design();d['instances'][2]['parameters'].update(LSB=1,WIDTH=3)
  self.assertIn('Invalid parameters s2',validate(d)[0])
  d={'version':1,'ports':[P('a','input',40,0,0),P('b','input',40,0,40)],'instances':[I('c','concat',100,0)],'nets':[N('n1','top.a','c.hi'),N('n2','top.b','c.lo')]}
  self.assertIn('Invalid parameters c',validate(d)[0])         # 80 bits

class Symbols(unittest.TestCase):
 def test_small_bars(self):
  x=drawio.export(design())
  for n,h,label in (('s0',20,'[0]'),('s2',20,'[2]'),('c',40,'')):
   o=obj(x,n);g=o.find('mxCell/mxGeometry');st=o.find('mxCell').get('style')
   self.assertIn('shape=line;direction=south;strokeWidth=3',st);self.assertEqual((float(g.get('width')),float(g.get('height')),o.get('label')),(10,h,label))
   self.assertEqual(kids(x,n,'decor'),[])                     # no name, no parameter line
   self.assertTrue(all(float(p.find('mxCell/mxGeometry').get('width'))==15 for p in kids(x,n,'pin')))   # 10 outside + up to the bar
  self.assertEqual(obj(drawio.export({'version':1,'ports':[],'instances':[I('s','slice',0,0,{'LSB':1,'WIDTH':3})],'nets':[]}),'s').get('label'),'[3:1]')
  self.assertEqual(drawio.load(x),design());self.assertEqual(drawio.tidy(x,0)['count'],0)
 def test_concat_upper_pin_is_hi(self):
  x=drawio.export(design());y={p.get('rtl_pin'):float(p.find('mxCell/mxGeometry').get('y')) for p in kids(x,'c','pin')}
  self.assertLess(y['hi'],y['lo'])
 def test_range_edit_refreshed_by_tidy(self):
  x=drawio.export(design());y=edit(x,lambda r:r.find("object[@id='s0']").set('param_LSB','1'))
  self.assertTrue(any('s0' in w and '[1]' in w for w in drawio.check(y,0)['warnings']))
  t=drawio.tidy(y,0)['text'];self.assertEqual(obj(t,'s0').get('label'),'[1]');self.assertEqual(drawio.tidy(t,0)['count'],0)
 def test_bus_marks_use_derived_widths(self):
  x=drawio.export(design())
  marks={o.get('label') for o in drawio.root(x) if o.get('rtl_kind')=='bus_mark' and o.get('rtl_part')=='width'}
  self.assertEqual(marks,{'3','2'})                             # count[2:0] and pair[1:0]
 def test_palette(self):
  t=[e['title'] for e in drawio.library_entries()];self.assertIn('ビット取り出し',t);self.assertIn('ビット束ね（上が上位）',t)

@unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
class Integration(unittest.TestCase):
 def test_counter_bits(self):
  d=drawio.load(drawio.export(design()))
  r=run(d,{'cycles':12,'period':10,'patterns':{'en':[1]}});s={v['name']:v['events'] for v in r['signals']}
  def at(ev,t):return int([v for tt,v in ev if tt<=t][-1],2)
  for k in range(1,12):                                        # after the edge at 10k+5 ns the count is k (mod 8)
   q=k%8;t=(10*k+8)*1000
   self.assertEqual(at(s['tb.dut.y'],t),(q&1)&(q>>2),k);self.assertEqual(at(s['tb.dut.pair'],t),((q>>2)<<1)|(q&1),k)

if __name__=='__main__':unittest.main()
