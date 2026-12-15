"""v0.9.0: constants and more parts (3/4-input gates, buffer, DFF with enable, DFF with synchronous reset,
adder), and Icarus unit tests for every component on its versioned RTL."""
import unittest,json,shutil,random,itertools,xml.etree.ElementTree as E
from functools import reduce
from core.ir import library,validate,width_of
from adapters import drawio,symbols,rtl
from simulation.run import run
import comptest

ICARUS=shutil.which('iverilog') and shutil.which('vvp')
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def kids(x,parent,kind=None):return [o for o in drawio.root(x) if o.find('mxCell') is not None and o.find('mxCell').get('parent')==parent and (kind is None or o.get('rtl_kind')==kind)]
def edit(x,fn):
 f=E.fromstring(x);fn(f.find('diagram/mxGraphModel/root'));return E.tostring(f,encoding='unicode')
def one(module,params=None,**extra):return {'version':1,'ports':[],'instances':[{'name':'u','module':module,'parameters':params or {},'x':100,'y':100,**extra}],'nets':[]}

# ---------------------------------------------------------------- reference functions (test oracles)
OPS={'and':lambda a,b:a&b,'or':lambda a,b:a|b,'xor':lambda a,b:a^b}
def comb_model(module,ps):
 m=library()[module];W=ps.get('WIDTH',1);mask=(1<<W)-1;ins=[p['name'] for p in m['ports'] if p['direction']=='input']
 if m.get('symbol')=='gate':
  g=m['gate']
  if len(ins)==1:return lambda v:{'y':reduce(OPS[g['operation']],[(v['a']>>i)&1 for i in range(W)])}   # reduction of all bits
  f=lambda v:reduce(OPS[g['operation']],[v[n] for n in ins]);return lambda v:{'y':(~f(v)&mask) if g['negating'] else f(v)}
 return {'inv':lambda v:{'y':~v['a']&mask},'buffer':lambda v:{'y':v['a']},'mux':lambda v:{'q':v['b'] if v['sel'] else v['a']},
         'comparator':lambda v:{'hit':int(v['a']==ps['VALUE'])},'add':lambda v:{'s':(v['a']+v['b'])&mask,'co':(v['a']+v['b'])>>W},
         'constant':lambda v:{'y':ps['VALUE']},
         'compare':lambda v:{'eq':int(v['a']==v['b']),'lt':int(v['a']<v['b']),'gt':int(v['a']>v['b'])},
         'sub':lambda v:{'d':(v['a']-v['b'])&mask,'bo':int(v['a']<v['b'])},
         'slice':lambda v:{'y':(v['a']>>ps['LSB'])&mask},'concat':lambda v:{'y':(v['hi']<<ps['LO_WIDTH'])|v['lo']}}[module]
def seq_model(module,ps):
 W=ps.get('WIDTH',1);mask=(1<<W)-1
 def step(q,v,edge):
  init=ps.get('INIT',0);top=ps.get('MAX',0) or mask
  if module=='sdff':return (init if not v['rst_n'] else v['d']) if edge else q
  if not v['rst_n']:return init                             # asynchronous reset (to INIT; a counter to 0)
  if not edge:return q
  return {'dff':v.get('d'),'dffe':v.get('d') if v.get('en') else q,'counter':(0 if q==top else q+1) if v.get('en') else q}[module]
 return step
SEQUENTIAL={'dff','dffe','sdff','counter'}

def configs(module):
 """Configurations under test (parameter sets) for each component."""
 m=library()[module]
 if module=='constant':return [{'WIDTH':1,'VALUE':0},{'WIDTH':1,'VALUE':1},{'WIDTH':8,'VALUE':0xA5},{'WIDTH':40,'VALUE':2**39+5},{'WIDTH':64,'VALUE':2**64-1}]
 if module=='comparator':return [{'WIDTH':3,'VALUE':3},{'WIDTH':8,'VALUE':200},{'WIDTH':40,'VALUE':2**39+5}]
 if module=='counter':return [{'WIDTH':3},{'WIDTH':8},{'WIDTH':4,'MAX':9},{'WIDTH':3,'MAX':2},{'WIDTH':40,'MAX':2**33+3}]
 if module in ('dff','dffe','sdff'):return [{'WIDTH':1},{'WIDTH':1,'INIT':1},{'WIDTH':4,'INIT':10},{'WIDTH':64},{'WIDTH':64,'INIT':2**64-2}]
 if module=='slice':return [{'IN_WIDTH':1,'LSB':0,'WIDTH':1},{'IN_WIDTH':8,'LSB':0,'WIDTH':1},{'IN_WIDTH':8,'LSB':7,'WIDTH':1},{'IN_WIDTH':8,'LSB':3,'WIDTH':4},{'IN_WIDTH':64,'LSB':40,'WIDTH':24}]
 if module=='concat':return [{'HI_WIDTH':1,'LO_WIDTH':1},{'HI_WIDTH':3,'LO_WIDTH':5},{'HI_WIDTH':32,'LO_WIDTH':32}]
 return [{'WIDTH':1},{'WIDTH':4},{'WIDTH':64}] if 'WIDTH' in m['parameters'] else [{}]

def vectors(module,ps,rnd):
 m=library()[module];w={p['name']:width_of(p['width'],{**m['parameters'],**ps}) for p in m['ports'] if p['direction']=='input'}
 if module=='comparator':V=ps['VALUE'];W=ps['WIDTH'];return [{'a':a} for a in sorted({V,V-1,(V+1)%2**W,V^(1<<(W-1)),0,2**W-1}|({V^(1<<32)} if W>33 else set()))] if W>8 else [{'a':a} for a in range(2**W)]
 if not w:return [{}]
 if sum(w.values())<=12:return [dict(zip(w,v)) for v in itertools.product(*[range(2**x) for x in w.values()])]
 return [{n:rnd.randrange(2**x) for n,x in w.items()} for _ in range(300)]

def steps(module,ps,rnd):
 W=ps.get('WIDTH',1);out=[{'rst_n':0,'_edge':module=='sdff'}]
 for i in range(60):
  st={'rst_n':int(rnd.random()>0.1),'d':rnd.randrange(2**W),'en':rnd.randrange(2)}
  if module=='counter':st.pop('d');st['en']=int(rnd.random()>0.2)
  if module in ('dff','sdff'):st.pop('en')
  if rnd.random()<0.1:st['_edge']=False          # reset (or nothing) between clock edges
  out.append(st)
 return out

class Components(unittest.TestCase):
 def test_new_parts_exist(self):
  lib=library()
  for m in ('constant','and3','or3','nand3','nor3','and4','or4','nand4','nor4','buffer','dffe','sdff','add'):self.assertIn(m,lib)
  for m in lib:self.assertNotIn(m,('buf','const'),'Verilog keywords cannot be module names')
 @unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
 def test_every_component_on_icarus(self):
  """Unit test of every component and configuration on its versioned RTL (evidence per configuration)."""
  rnd=random.Random(91);evidence=[]
  for module in library():
   for ps in configs(module):
    with self.subTest(module=module,params=ps):
     full={**library()[module]['parameters'],**ps}
     if module in SEQUENTIAL:
      sts=steps(module,full,rnd);got=comptest.sequential(module,ps,sts);model=seq_model(module,full);q=None;want=[]
      for st in sts:q=model(q,st,st.get('_edge',True));want.append({'q':q})
     else:
      vs=vectors(module,full,rnd);got=comptest.combinational(module,ps,vs);f=comb_model(module,full);want=[f(v) for v in vs]
     self.assertEqual(len(got),len(want));self.assertEqual(got,want)
     evidence.append((module,ps,len(want)))
  self.assertEqual({m for m,_,_ in evidence},set(library()))
 @unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
 def test_sync_reset_waits_for_the_clock(self):
  got=comptest.sequential('sdff',{},[{'rst_n':1,'d':1},{'rst_n':0,'_edge':False},{'rst_n':0}])
  self.assertEqual([g['q'] for g in got],[1,1,0])
  got=comptest.sequential('dff',{},[{'rst_n':1,'d':1},{'rst_n':0,'_edge':False}])
  self.assertEqual([g['q'] for g in got],[1,0])

class Constant(unittest.TestCase):
 def test_flag_and_value(self):
  x=drawio.export(one('constant',{'VALUE':1}));o=obj(x,'u');st=o.find('mxCell').get('style')
  self.assertIn('shape=mxgraph.arrows2.arrow',st);self.assertEqual(o.get('label'),'1')
  self.assertEqual([q.get('rtl_decor') for q in kids(x,'u','decor')],[])   # no name, no parameter line: the value says it all
  self.assertEqual(obj(drawio.export(one('constant',{'WIDTH':8,'VALUE':0xA5})),'u').get('label'),"8'hA5")
  w=float(obj(drawio.export(one('constant',{'WIDTH':64,'VALUE':0})),'u').find('mxCell/mxGeometry').get('width'))
  self.assertGreaterEqual(w,7*len("64'hFFFFFFFFFFFFFFFF"))
 def test_value_edit_refreshed_by_tidy(self):
  x=drawio.export(one('constant',{'WIDTH':4,'VALUE':3}))
  y=edit(x,lambda r:r.find("object[@id='u']").set('param_VALUE','10'))
  self.assertIn('要整理: u: value -> 4\'hA',drawio.check(y,0)['warnings'])
  t=drawio.tidy(y,0)['text'];self.assertEqual(obj(t,'u').get('label'),"4'hA");self.assertEqual(drawio.tidy(t,0)['count'],0)
  y=edit(x,lambda r:r.find("object[@id='u']").set('param_VALUE','16'))
  self.assertIn('Invalid parameters u',validate(drawio.load(y))[0])
 def test_palette_zero_and_one(self):
  e={x['title']:x for x in drawio.library_entries()}
  for t,v in (('定数 0',None),('定数 1','1')):
   o=E.fromstring(e[t]['xml']).find("root/object[@rtl_kind='instance']");self.assertEqual((o.get('rtl_module'),o.get('param_VALUE')),('constant',v))
   self.assertEqual(o.get('label'),v or '0')
 def test_large_parameters_in_rtl(self):
  self.assertEqual(rtl.literal(5),'5');self.assertEqual(rtl.literal(2**31),"64'd2147483648")

class Symbols(unittest.TestCase):
 def test_gate_inputs(self):
  for n in (3,4):
   for m in (f'and{n}',f'nor{n}'):
    x=drawio.export(one(m));st=obj(x,'u').find('mxCell').get('style')
    self.assertIn(f'numInputs={n};',st);self.assertEqual(float(obj(x,'u').find('mxCell/mxGeometry').get('height')),20*n)
    self.assertEqual(len(kids(x,'u','pin')),n+1)
  self.assertIn('negating=1',obj(drawio.export(one('nor3')),'u').find('mxCell').get('style'))
 def test_buffer_has_no_bubble(self):
  x=drawio.export(one('buffer'));self.assertIn('shape=triangle',obj(x,'u').find('mxCell').get('style'))
  self.assertEqual([q.get('rtl_decor') for q in kids(x,'u','decor')],['name'])
  self.assertIn('bubble',[q.get('rtl_decor') for q in kids(drawio.export(one('inv')),'u','decor')])
 def test_block_labels(self):
  labels=lambda m:{q.get('rtl_pin'):q.get('label') for q in kids(drawio.export(one(m)),'u','pin')}
  self.assertEqual(labels('dffe'),{'clk':'C','rst_n':'R','d':'D','en':'EN','q':'Q'})
  self.assertEqual(labels('sdff'),{'clk':'C1','rst_n':'1R','d':'1D','q':'Q'})
  self.assertEqual(labels('add'),{'a':'A','b':'B','s':'Σ','co':'CO'});self.assertEqual(obj(drawio.export(one('add')),'u').get('label'),'Σ')
 def test_mirrored_constant_roundtrip(self):
  d=one('constant',{'VALUE':1},mirror=True);x=drawio.export(d);self.assertEqual(drawio.load(x),d)
  self.assertIn('flipH=1',obj(x,'u').find('mxCell').get('style'));self.assertEqual(drawio.tidy(x,0)['count'],0)

@unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
class Integration(unittest.TestCase):
 def test_constant_adder_dffe(self):
  """a + 3 registered by a DFFE whose enable is tied to 1, through draw.io export/import and Icarus."""
  d={'version':1,'ports':[{'name':'clk','direction':'input','width':1,'role':'clock','x':0,'y':0},{'name':'rst_n','direction':'input','width':1,'role':'reset','active':'low','x':0,'y':40},
              {'name':'a','direction':'input','width':4,'x':0,'y':80},{'name':'q','direction':'output','width':4,'x':600,'y':80},{'name':'co','direction':'output','width':1,'x':600,'y':160}],
     'instances':[{'name':'u_k','module':'constant','parameters':{'WIDTH':4,'VALUE':3},'x':100,'y':160},{'name':'u_one','module':'constant','parameters':{'VALUE':1},'x':200,'y':240},
                  {'name':'u_add','module':'add','parameters':{},'x':200,'y':60},{'name':'u_ff','module':'dffe','parameters':{'WIDTH':4},'x':400,'y':60}],
     'nets':[{'name':'a_net','driver':'top.a','sinks':['u_add.a']},{'name':'k','driver':'u_k.y','sinks':['u_add.b']},{'name':'sum','driver':'u_add.s','sinks':['u_ff.d']},
             {'name':'carry','driver':'u_add.co','sinks':['top.co']},{'name':'one','driver':'u_one.y','sinks':['u_ff.en']},{'name':'q_net','driver':'u_ff.q','sinks':['top.q']}]}
  self.assertEqual(validate(d)[0],[]);x=drawio.export(d);self.assertEqual(drawio.load(x),d)
  r=run(drawio.load(x),{'cycles':6,'period':10,'patterns':{'a':[0,1,5,12,13,2]}})
  s={v['name']:v['events'] for v in r['signals']}
  # q follows a+3 one clock later (reset in cycle 0); co is combinational: 13+3 = 16 carries out.
  self.assertEqual([int(v,2) for _,v in s['tb.dut.q']],[0,4,8,15,0,5])
  self.assertEqual([(t,v) for t,v in s['tb.dut.co']],[(0,'0'),(40000,'1'),(50000,'0')])

if __name__=='__main__':unittest.main()
