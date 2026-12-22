"""v1.11.0: combinational loops are found by Check (also through pages and parts), and RTL is not written for them."""
import json,random,shutil,subprocess,tempfile,unittest
from pathlib import Path
from core import ir,loops,parts
from adapters import drawio as D,rtl
ROOT=Path(__file__).resolve().parent.parent

def port(n,direction='input',width=1,**k):return {'name':n,'direction':direction,'width':width,**k}
def inst(n,m,**ps):return {'name':n,'module':m,'parameters':ps}
def net(n,driver,*sinks):return {'name':n,'driver':driver,'sinks':list(sinks)}
def loops_of(d):return [e for e in ir.validate(d)[0] if 'Combinational loop' in e]
CLK=[port('clk',role='clock'),port('rst_n',role='reset',active='low')]

# a gate fed back through an inverter: y -> a -> y
LOOP={'ports':[port('a'),port('z','output')],'instances':[inst('u1','and2'),inst('u2','inv')],
 'nets':[net('n0','top.a','u1.a'),net('n1','u1.y','u2.a','top.z'),net('n2','u2.y','u1.b')]}

class Find(unittest.TestCase):
 def test_gate_loop(self):self.assertEqual(loops_of(LOOP),['Combinational loop: u1.y -> u2.a -> u2.y -> u1.b -> u1.y'])
 def test_no_rtl(self):
  with self.assertRaises(Exception) as e:rtl.generate(LOOP)
  self.assertIn('Combinational loop',str(e.exception))
 def test_flip_flop_breaks_it(self):
  d={'ports':CLK+[port('z','output')],'instances':[inst('u1','dff'),inst('u2','inv')],
     'nets':[net('n1','u1.q','u2.a','top.z'),net('n2','u2.y','u1.d')]}
  self.assertEqual(ir.validate(d)[0],[])
 def test_counter_feedback_is_no_loop(self):
  d={'ports':CLK+[port('z','output',3)],'instances':[inst('u1','counter'),inst('u2','reduce_and',WIDTH=3)],
     'nets':[net('n1','u1.q','u2.a','top.z'),net('n2','u2.y','u1.en')]}
  self.assertEqual(loops_of(d),[])
 def test_own_output_to_own_input(self):
  d={'ports':[port('z','output')],'instances':[inst('u1','inv')],'nets':[net('n1','u1.y','u1.a','top.z')]}
  self.assertEqual(loops_of(d),['Combinational loop: u1.y -> u1.a -> u1.y'])
 def test_two_loops(self):
  d={'ports':[],'instances':[inst('u1','inv'),inst('u2','buffer')],'nets':[net('n1','u1.y','u1.a'),net('n2','u2.y','u2.a')]}
  self.assertEqual(len(loops_of(d)),2)
 def test_wire_to_output_only(self):
  d={'ports':[port('a'),port('z','output')],'instances':[inst('u1','inv'),inst('u2','inv')],'nets':[net('n0','top.a','u1.a'),net('n1','u1.y','u2.a'),net('n2','u2.y','top.z')]}
  self.assertEqual(loops_of(d),[])

class Pages(unittest.TestCase):
 COMB={'ports':[port('a'),port('y','output')],'instances':[inst('u','inv')],'nets':[net('n0','top.a','u.a'),net('n1','u.y','top.y')]}
 REG={'ports':CLK+[port('a'),port('y','output')],'instances':[inst('u','dff')],'nets':[net('n0','top.a','u.d'),net('n1','u.q','top.y')]}
 def top(self,module):
  return {'ports':[],'instances':[inst('m1',module),inst('g','buffer')],'nets':[net('n1','m1.y','g.a'),net('n2','g.y','m1.a')],'modules':{'comb_pg':self.COMB,'reg_pg':self.REG}}
 def test_through_a_page(self):self.assertEqual(loops_of(self.top('comb_pg')),['Combinational loop: g.y -> m1.a -> m1.y -> g.a -> g.y'])
 def test_page_with_flip_flop(self):
  d=self.top('reg_pg');d['ports']=CLK;self.assertEqual(loops_of(d),[])
 def test_through_two_pages(self):
  outer={'ports':[port('a'),port('y','output')],'instances':[inst('c','comb_pg')],'nets':[net('n0','top.a','c.a'),net('n1','c.y','top.y')]}
  d=self.top('outer_pg');d['modules']['outer_pg']=outer;self.assertEqual(len(loops_of(d)),1)
 def test_loop_inside_a_page_is_named_by_it(self):
  d={'ports':[],'instances':[inst('m','lp')],'nets':[],'modules':{'lp':{**LOOP,'ports':[port('a'),port('z','output')]}}}
  self.assertEqual(loops_of(d),['lp: Combinational loop: u1.y -> u2.a -> u2.y -> u1.b -> u1.y'])
 def test_summary(self):
  self.assertEqual(loops.summary(self.COMB,ir.library()),{'y':{'a'}});self.assertEqual(loops.summary(self.REG,ir.library()),{'y':set()})

class Paths(unittest.TestCase):
 def test_rules(self):
  lib=ir.library()
  self.assertEqual(loops.paths(lib['mux']),{'q':{'a','b','sel'}})
  self.assertEqual(loops.paths(lib['dff']),{'q':set()})
  self.assertEqual(loops.paths({'ports':[port('clk',role='clock'),port('a'),port('y','output'),port('r','output')],'comb':{'y':['a']}}),{'y':{'a'}})
 def test_project_part_comb_field(self):
  t=Path(tempfile.mkdtemp())
  try:
   (t/'p').mkdir();(t/'p'/'p.sv').write_text('module p(input wire clk, input wire a, output wire y); assign y=a; endmodule\n',encoding='utf-8')
   meta={'ports':[port('clk',role='clock'),port('a'),port('y','output')]}
   for comb,ok in (({'y':['a']},True),({'y':['clk']},False),({'a':['a']},False),({'y':'a'},False)):
    (t/'p'/'component.json').write_text(json.dumps({**meta,'comb':comb}),encoding='utf-8')
    if ok:self.assertEqual(parts.describe(t/'p')['comb'],comb)
    else:
     with self.assertRaises(ValueError) as e:parts.describe(t/'p')
     self.assertIn('comb',str(e.exception))
  finally:shutil.rmtree(t)

class Drawing(unittest.TestCase):
 def test_check_of_a_drawing(self):
  d={**LOOP,'ports':[{**q,'x':0,'y':40*k} for k,q in enumerate(LOOP['ports'])],'instances':[{**i,'x':200+150*k,'y':0} for k,i in enumerate(LOOP['instances'])]}
  s=D.export(d);c=D.check(s,0);self.assertIn('Combinational loop: u1.y -> u2.a -> u2.y -> u1.b -> u1.y',c['errors'])
  self.assertEqual(loops_of(D.load(s,0)),loops_of(LOOP))

@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog is needed')
class ClockedPartsAreRegistered(unittest.TestCase):
 """The rule 'a part with a clock input has no comb path' is what Check relies on: for every standard part with
 a clock, its outputs must not move while the clock stands still and reset is inactive, whatever the inputs do."""
 def test_standard_parts(self):
  lib=ir.library();tested=[]
  for name,m in sorted(lib.items()):
   if 'comb' in m or not any(p['direction']=='input' and p.get('role')=='clock' for p in m['ports']):continue
   ps=m['parameters'];w=lambda p:ir.width_of(p['width'],ps)
   ins=[p for p in m['ports'] if p['direction']=='input' and p.get('role') not in ('clock','reset')]
   outs=[p for p in m['ports'] if p['direction']=='output']
   rst=[p for p in m['ports'] if p.get('role')=='reset']
   inactive=lambda p:"1'b1" if ir.active(p)=='low' else "1'b0"
   rnd=random.Random(name);vectors=[[rnd.getrandbits(w(p)) for p in ins] for _ in range(64)]
   tb=['`timescale 1ns/1ps','module tb;','reg clk=0;',*[f'reg {p["name"]}={inactive(p)};' for p in rst],*[f'reg [{w(p)-1}:0] {p["name"]}=0;' for p in ins],
       *[f'wire [{w(p)-1}:0] {p["name"]};' for p in outs],*[f'reg [{w(p)-1}:0] {p["name"]}_was;' for p in outs],'integer bad=0;',
       f'{name} dut('+', '.join(f'.{p["name"]}({p["name"]})' for p in m['ports'])+');','initial begin']
   for p in rst:tb+=[f'{p["name"]}=~{inactive(p)}; #1 {p["name"]}={inactive(p)}; #1;']
   tb+=['#1 clk=1; #1 clk=0; #1;']  # one edge so the outputs leave their reset value
   tb+=[f'{p["name"]}_was={p["name"]};' for p in outs]
   for v in vectors:
    tb+=[' '.join(f'{p["name"]}={w(p)}\'d{x};' for p,x in zip(ins,v))+' #1;']
    tb+=[f'if ({p["name"]}!=={p["name"]}_was) bad=bad+1;' for p in outs]
   tb+=['$display("BAD %0d",bad); $finish;','end','endmodule']
   with tempfile.TemporaryDirectory() as t:
    (Path(t)/'tb.sv').write_text('\n'.join(tb)+'\n',encoding='utf-8')
    r=subprocess.run(['iverilog','-g2012','-o',f'{t}/a',f'{t}/tb.sv',str(ROOT/'components'/name/f'{name}.sv')],capture_output=True,text=True)
    self.assertEqual(r.returncode,0,name+': '+r.stderr)
    out=subprocess.run(['vvp','-n',f'{t}/a'],capture_output=True,text=True,timeout=30).stdout
   self.assertIn('BAD 0',out,name);tested.append(name)
  self.assertGreaterEqual(set(tested),{'dff','dffe','sdff','counter','counter_clr'})

if __name__=='__main__':unittest.main()
