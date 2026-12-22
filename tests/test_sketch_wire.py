"""Wires that do not join two pins or ports are ideas, not circuit (docs/sketch-wire-decisions.md): they stay in the drawing,
Check names them, and Check, RTL, simulation, 図面を整える and proposals work on the rest."""
import json,shutil,unittest,xml.etree.ElementTree as E
import assist
from adapters import drawio as D,edit,rtl
from test_v150 import EMPTY
from test_v170 import ask,arrow,box,more
from test_v160 import end,part

# As drawn in trial1.drawio: a DFFE, its output to a plain box, the box to the output port.
BASE=edit.apply(EMPTY,[{'op':'add_port','name':'clk','direction':'input','role':'clock'},{'op':'add_port','name':'rst_n','direction':'input','role':'reset','active':'low'},
 {'op':'add_port','name':'en','direction':'input'},{'op':'add_port','name':'dat','direction':'input'},{'op':'add_port','name':'out','direction':'output'},
 {'op':'add','name':'u_dffe','module':'dffe'},{'op':'connect','from':'top.dat','to':'u_dffe.d'},{'op':'connect','from':'top.en','to':'u_dffe.en'}],0)['text']
IDEA=more(BASE,box('b','8bitシフトレジスタを追加する',900,0),arrow('w1',end(BASE,'u_dffe.q'),'b'),arrow('w2','b',end(BASE,'top.out')))
SAID=['回路に入れていない線: u_dffe.q → 「8bitシフトレジスタを追加する」（回路にするなら、両端をピンかポートにつなぎます）',
 '回路に入れていない線: 「8bitシフトレジスタを追加する」 → top.out（回路にするなら、両端をピンかポートにつなぎます）']
SHIFT=[{'op':'add','name':'u_sr','module':'dff','parameters':{'WIDTH':8}},{'op':'add','name':'u_low','module':'slice','parameters':{'LSB':0,'WIDTH':7}},
 {'op':'add','name':'u_cat','module':'concat'},{'op':'add','name':'u_msb','module':'slice','parameters':{'LSB':7,'WIDTH':1}},
 {'op':'connect','from':'u_sr.q','to':['u_low.a','u_msb.a']},{'op':'connect','from':'u_low.y','to':'u_cat.hi'},{'op':'connect','from':'u_dffe.q','to':'u_cat.lo'},
 {'op':'connect','from':'u_cat.y','to':'u_sr.d'},{'op':'connect','from':'u_msb.y','to':'top.out'}]
def cell(s,i):return E.tostring(next(o for o in D.root(s,0) if o.get('id')==i),encoding='unicode')
def kept(self,s):
 for i in ('b','w1','w2'):self.assertEqual(cell(s,i),cell(IDEA,i))

class SketchWire(unittest.TestCase):
 def test_check_names_the_wires(self):
  c=assist.check(IDEA,0);self.assertEqual([w for w in c['warnings'] if w.startswith('回路に入れていない線')],SAID)
  self.assertEqual(assist.check(BASE,0)['errors'],c['errors']);self.assertEqual([w for w in c['warnings'] if w not in SAID],assist.check(BASE,0)['warnings'])
 def test_end_that_joins_nothing(self):
  s=more(BASE,arrow('w',end(BASE,'u_dffe.q')));self.assertEqual([w for w in assist.check(s,0)['warnings'] if w.startswith('回路')],['回路に入れていない線: u_dffe.q → どこにもつながっていない端（回路にするなら、両端をピンかポートにつなぎます）'])
 def test_rtl_and_simulation_without_them(self):
  self.assertEqual(D.load(IDEA,0),D.load(BASE,0))
  # as for the circuit without them: here out is driven by nothing, so there is no RTL
  for t in (IDEA,BASE):
   with self.assertRaisesRegex(ValueError,'Unconnected top.out'):rtl.generate(D.load(t,0))
  t=edit.apply(IDEA,SHIFT,0)['text'];self.assertIn('module',rtl.generate(D.load(t,0)));self.assertNotIn('8bit',rtl.generate(D.load(t,0)))
 def test_tidy_keeps_them(self):
  t=D.tidy(IDEA,0)['text'];kept(self,t);self.assertEqual(D.load(t,0),D.load(BASE,0))
 def test_proposal_beside_them(self):
  # a shift register after the DFFE: out is dat nine clocks later (one in the DFFE, eight in the register); cycle 0 is
  # in reset (docs/usage-ja.md, scenarios), so its dat is not taken and cycle 9 shows the value after reset, 0
  dat=[1,0,1,1,0,0,1,0,1,1,1,0,0,0,1,0,0,1,1,0,1,0,0,0];sc={'cycles':len(dat),'period':10,'patterns':{'en':[1],'dat':dat},'expect':{'out':[None]*9+[0]+dat[1:-9]}}
  done,f=assist.outcome(IDEA,0,lambda p:json.dumps(sc),assist.given({'message':'シフトレジスタ','ops':SHIFT}))
  kept(self,done['text']);self.assertEqual(f['errors'],[]);self.assertEqual([w for w in f['warnings'] if w.startswith('回路')],SAID)
  if not (shutil.which('iverilog') and shutil.which('vvp')):self.skipTest('Icarus Verilog not installed: the rest of the proposal was checked')
  e=f['simulation']['expect'];self.assertEqual((e['checked'],e['failures']),(15,[]))
 def test_removed_part_takes_its_idea_wire_along(self):
  s=edit.apply(IDEA,[{'op':'remove','name':'u_dffe'}],0)['text'];ids={o.get('id') for o in D.root(s,0)}
  self.assertNotIn('w1',ids);self.assertLessEqual({'b','w2'},ids)
 def test_read_is_as_before(self):
  r=ask(IDEA);self.assertEqual([p['name'] for p in r['parts']],['u_dffe']);self.assertEqual(r['sketch']['arrows'],[{'from':'u_dffe.q','to':'8bitシフトレジスタを追加する'},{'from':'8bitシフトレジスタを追加する','to':'top.out'}])

if __name__=='__main__':unittest.main()
