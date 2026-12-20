"""v1.14.0: frames around states (arrows that leave any state in them; the outer frame first) and the check,
on Icarus, that arrows leaving the same state or frame cannot be taken at once."""
import shutil,unittest,xml.etree.ElementTree as E
import assist
from core import ir,fsm
from adapters import drawio as D,rtl,verilog,sketch
from simulation.run import run
from test_v1130 import port,ports
ICARUS=bool(shutil.which('iverilog') and shutil.which('vvp'))

def frame(name,states,*arrows,depth=0):return {'name':name,'states':list(states),'depth':depth,'transitions':[{'to':t,'label':l} for t,l in arrows]}
def design(states,transitions,frames=(),ins=('start','done','abort','halt'),outs=('load','fin','err','off'),default=None,extra=()):
 d={'ports':ports(ins,outs)+list(extra),'instances':[],'nets':[],
    'fsm':{'states':[{'name':n,'outputs':o} for n,o in states],'initial':states[0][0],'initials':1,'transitions':[{'from':a,'to':b,'label':l} for a,b,l in transitions],
           'default':default,'problems':[],'frames':list(frames)}}
 for i,p in enumerate(d['ports']):p['y']=40*i
 return d
STATES=[('IDLE',''),('RUN',''),('ERR','err = 1'),('OFF','')]
ARROWS=[('IDLE','RUN','start / load = 1'),('RUN','IDLE','done / fin = 1'),('OFF','IDLE','start')]
FRAMES=[frame('all',['IDLE','RUN','ERR'],('OFF','halt / off = 1')),frame('work',['IDLE','RUN'],('ERR','abort / err = 1'),depth=1)]
def nested():return design(STATES,ARROWS,FRAMES)
def errors(d):return fsm.plan(d)['errors']

class Plan(unittest.TestCase):
 def test_valid(self):
  p=fsm.plan(nested());self.assertEqual(p['errors'],[]);self.assertEqual(p['warnings'],[]);self.assertEqual([f['name'] for f in p['frames']],['all','work'])  # outer first
 def test_errors(self):
  for fr,want in ((frame('f',[]),'frame f: no state in it'),(frame('f',['RUN'],('NOPE','abort')),'no state NOPE'),(frame('f',['RUN'],('ERR','abort = 1')),'write "=="'),
                  (frame('f',['RUN'],('ERR',''),('OFF','halt')),'frame f: a transition without a condition'),(frame('f',['RUN'],('ERR','abort / start = 1')),'start is an input'),
                  (frame('f',['RUN'],('ERR','zap')),'no input or output zap')):
   self.assertTrue(any(want in e for e in errors(design(STATES,ARROWS,[fr]))),(want,errors(design(STATES,ARROWS,[fr]))))
 def test_warnings(self):
  self.assertIn('frame f: its arrow has no condition, so every state in it is left at once',fsm.plan(design(STATES,ARROWS,[frame('f',['RUN'],('ERR',''))]))['warnings'])
  self.assertIn('state ERR: no way leads to it from the initial state',fsm.plan(design(STATES,ARROWS))['warnings'])
  self.assertFalse(any('ERR' in w for w in fsm.plan(nested())['warnings']))  # reached through the frame
  # a frame condition reads an output written in every state of the frame: no warning; written in some only: a warning
  ok=design([('IDLE','load = 1'),('RUN','load = 1'),('ERR','')],[('IDLE','RUN','start')],[frame('f',['IDLE','RUN'],('ERR','load && abort'))])
  self.assertEqual(fsm.plan(ok)['warnings'],[])
  ok['fsm']['states'][1]['outputs']='';self.assertIn('frame f -> ERR: load is read before it is written here (it is 0 or its default at this point)',fsm.plan(ok)['warnings'])
 def test_comb_paths(self):self.assertEqual(fsm.comb_paths(nested()),{'load':{'start'},'fin':{'done'},'err':{'abort'},'off':{'halt'}})

class Rtl(unittest.TestCase):
 def test_priority_chain(self):
  t=rtl.generate(nested())
  self.assertIn("    if ((state == IDLE || state == RUN || state == ERR) && (halt)) begin state_next = OFF; off = 1; end\n"
                "    else if ((state == IDLE || state == RUN) && (abort)) begin state_next = ERR; err = 1; end\n"
                "    else case (state)\n      IDLE: begin\n        if (start) begin state_next = RUN; load = 1; end\n      end",t)
  self.assertNotIn('__g',t)
 def test_else_if_without_frames(self):
  t=rtl.generate(design(STATES,[('RUN','IDLE','done'),('RUN','ERR','abort && !done')]))
  self.assertIn("        if (done) begin state_next = IDLE; end\n        else if (abort && !done) begin state_next = ERR; end",t)

@unittest.skipUnless(ICARUS,'Icarus Verilog is not installed')
class Simulate(unittest.TestCase):
 def test_outer_frame_then_inner_then_the_state(self):
  d=nested();self.assertEqual(verilog.part_errors(d),[])
  sc={'cycles':5,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0],'done':[0,0,1,0],'abort':[0,0,1,0],'halt':[0,0,0,1,0]},
      'expect':{'load':[0,1,0,0,0],'fin':[0,0,0,0,0],'err':[0,0,1,1,0],'off':[0,0,0,1,0]}}
  r=run(d,sc);self.assertEqual(r['expect']['failures'],[],r['expect'])  # in RUN, done and abort: the frame wins and fin is not given
  self.assertEqual(assist.table(r,sc)['state'],['IDLE','IDLE','RUN','ERR','OFF'])
  sc={'cycles':4,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0],'done':[0,0,1,0],'abort':[0,0,0,1],'halt':[0,0,1,1]},'expect':{'fin':[0,0,0,0],'off':[0,0,1,0]}}
  r=run(d,sc);self.assertEqual(r['expect']['failures'],[],r['expect']);self.assertEqual(assist.table(r,sc)['state'],['IDLE','IDLE','RUN','OFF'])
  sc={'cycles':4,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0],'done':[0,0,1,0]},'expect':{'fin':[0,0,1,0]}}
  self.assertEqual(run(d,sc)['expect']['failures'],[])  # no frame arrow: the state's own

@unittest.skipUnless(ICARUS,'Icarus Verilog is not installed')
class Overlap(unittest.TestCase):
 def test_state(self):
  d=design(STATES,[('RUN','IDLE','done'),('RUN','ERR','abort')]+ARROWS[:1])
  want='state RUN: the arrows RUN -> IDLE (done) and RUN -> ERR (abort) can be taken at once, e.g. with done = 1, abort = 1; make their conditions exclusive'
  self.assertEqual(verilog.overlaps(d),([want],[]));self.assertIn(want,verilog.part_errors(d));self.assertIn(want,assist.check(D.export(d),0)['errors'])
  with self.assertRaises(ValueError):run(d,{'cycles':2,'period':10,'patterns':{}})
  self.assertEqual(verilog.overlaps(design(STATES,[('RUN','IDLE','done'),('RUN','ERR','abort && !done')]+ARROWS[:1])),([],[]))
 def test_frame(self):
  d=design(STATES,ARROWS,[frame('f',['IDLE','RUN'],('ERR','abort'),('OFF','halt && !start'))])
  self.assertEqual(verilog.overlaps(d)[0],['frame f: the arrows f -> ERR (abort) and f -> OFF (halt && !start) can be taken at once in state IDLE, e.g. with start = 0, abort = 1, halt = 1; make their conditions exclusive'])
  self.assertEqual(verilog.overlaps(nested()),([],[]))  # frames and the arrows inside are not compared: the frame wins
 def test_conditions_that_read_outputs(self):
  # load is 1 in IDLE only, so `load && abort` and `abort && !load` never hold together; in RUN neither reads the same value twice
  d=design([('IDLE','load = 1'),('RUN',''),('ERR',''),('OFF','')],[('IDLE','RUN','start')],[frame('f',['IDLE','RUN'],('ERR','load && abort'),('OFF','abort && !load'))])
  self.assertEqual(verilog.overlaps(d),([],[]))
  d['fsm']['frames'][0]['transitions'][1]['label']='abort'
  self.assertEqual(verilog.overlaps(d)[0],['frame f: the arrows f -> ERR (load && abort) and f -> OFF (abort) can be taken at once in state IDLE, e.g. with abort = 1; make their conditions exclusive'])
 def test_too_many_bits(self):
  d=design(STATES,[('RUN','IDLE','a == b'),('RUN','ERR','c == 0')],extra=[port('a','input',8),port('b','input',8),port('c','input',2)])
  self.assertEqual(verilog.overlaps(d),([],['state RUN: not checked whether its arrows can be taken at once: their conditions depend on 18 input bits (at most 131072 cases are tried)']))
  self.assertIn(verilog.overlaps(d)[1][0],assist.check(D.export(d),0)['warnings'])
 def test_in_a_module(self):
  d=design(STATES,[('RUN','IDLE','done'),('RUN','ERR','abort')]+ARROWS[:1])
  top={'ports':[port('clk',role='clock'),port('rst_n',role='reset',active='low')],'instances':[{'name':'u','module':'ctl','parameters':{},'x':0,'y':0}],
       'nets':[{'name':'n_clk','driver':'top.clk','sinks':['u.clk']},{'name':'n_rst','driver':'top.rst_n','sinks':['u.rst_n']}],'modules':{'ctl':d}}
  self.assertTrue(any(e.startswith('ctl: state RUN: the arrows') for e in verilog.part_errors(top)),verilog.part_errors(top))

class Drawing(unittest.TestCase):
 def test_round_trip(self):
  d=nested();s=D.export(d);back=D.load(s,0)
  self.assertEqual(back['fsm'],d['fsm']);self.assertEqual(rtl.generate(back),rtl.generate(d))
  self.assertEqual(D.check(s,0)['errors'],[]);self.assertIsNone(sketch.read(s,0))
 def cells(self,s):
  f=E.fromstring(s);return f,{o.get('id'):o for o in f.iter('object')}
 def move(self,s,id,dx,dy):
  f,c=self.cells(s);g=c[id].find('mxCell/mxGeometry');g.set('x',str(float(g.get('x'))+dx));g.set('y',str(float(g.get('y'))+dy));return E.tostring(f,encoding='unicode')
 def test_membership_follows_the_drawing(self):
  s=D.export(nested());moved=self.move(s,'state_ERR',2000,0)
  self.assertEqual([f['states'] for f in D.load(moved,0)['fsm']['frames']],[['IDLE','RUN'],['IDLE','RUN']])
 def test_problems(self):
  s=D.export(nested())
  f,c=self.cells(s);g=c['frame_2'].find('mxCell/mxGeometry');g.set('x',str(float(g.get('x'))+300))  # work now sticks out of all
  self.assertTrue(any('frames all and work overlap' in p for p in D.load(E.tostring(f,encoding='unicode'),0)['fsm']['problems']))
  f,c=self.cells(s);c['frame_1_transition_1'].find('mxCell').set('target','frame_2')
  self.assertIn('an arrow ends on frame work: arrows leave a frame and end on a state',D.load(E.tostring(f,encoding='unicode'),0)['fsm']['problems'])
  f,c=self.cells(s);c['frame_2'].set('label','all')
  self.assertIn('two frames are named all',D.load(E.tostring(f,encoding='unicode'),0)['fsm']['problems'])
  f,c=self.cells(s);c['frame_2'].set('label','')
  self.assertEqual([x['name'] for x in D.load(E.tostring(f,encoding='unicode'),0)['fsm']['frames']],['all','frame2'])
 def test_in_a_group(self):
  # draw.io groups keep the children's positions relative to the group
  f,c=self.cells(D.export(nested()));r=f.find('.//root')
  E.SubElement(r,'mxCell',id='grp',value='',style='group',vertex='1',connectable='0',parent='1').append(E.Element('mxGeometry',x='100',y='100',width='10',height='10',**{'as':'geometry'}))
  for k in ('state_IDLE','state_RUN'):
   o=c[k];o.find('mxCell').set('parent','grp');g=o.find('mxCell/mxGeometry');g.set('x',str(float(g.get('x'))-100));g.set('y',str(float(g.get('y'))-100))
  self.assertEqual([x['states'] for x in D.load(E.tostring(f,encoding='unicode'),0)['fsm']['frames']],[['IDLE','RUN','ERR'],['IDLE','RUN']])
 def test_arrowheads_and_palette(self):
  s=D.export(nested()).replace('endArrow=classic;','endArrow=none;')
  self.assertIn('要整理: arrow all -> OFF: arrowhead added',D.check(s,0)['warnings'])
  e=D.library_entries();t=[x['title'] for x in e];self.assertEqual(t[t.index('状態'):][:4],['状態','初期状態','既定値（default）','枠'])
  self.assertIn('rtl_kind="fsm_frame"',e[t.index('枠')]['xml'])
 def test_ai_reads_frames(self):
  c=assist.circuit(D.export(nested()),0)['state_machine']['frames']
  self.assertEqual(c,[{'name':'all','states':['IDLE','RUN','ERR'],'transitions':[{'to':'OFF','label':'halt / off = 1'}]},{'name':'work','states':['IDLE','RUN'],'transitions':[{'to':'ERR','label':'abort / err = 1'}]}])

class Loops(unittest.TestCase):
 def test_through_a_frame_arrow(self):
  m=nested()
  d={'ports':[port('clk',role='clock'),port('rst_n',role='reset',active='low')],'instances':[{'name':'u','module':'ctl','parameters':{},'x':0,'y':0},{'name':'g','module':'inv','parameters':{},'x':0,'y':0}],
     'nets':[{'name':'n_clk','driver':'top.clk','sinks':['u.clk']},{'name':'n_rst','driver':'top.rst_n','sinks':['u.rst_n']},{'name':'n1','driver':'u.off','sinks':['g.a']},{'name':'n2','driver':'g.y','sinks':['u.halt']}],'modules':{'ctl':m}}
  self.assertIn('Combinational loop: g.y -> u.halt -> u.off -> g.a -> g.y',ir.validate(d)[0])

if __name__=='__main__':unittest.main()
