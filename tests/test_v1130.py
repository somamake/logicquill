"""v1.13.0: state machines. A page with states is one module: states, the initial mark, transitions
`condition / outputs`, the default box; Moore and Mealy outputs; RTL as a case statement; state names in the waveform."""
import shutil,unittest,xml.etree.ElementTree as E
import assist
from core import ir,fsm
from adapters import drawio as D,rtl,verilog,sketch
from simulation.run import run,state_names
ICARUS=bool(shutil.which('iverilog') and shutil.which('vvp'))

def port(n,direction='input',width=1,**k):return {'name':n,'direction':direction,'width':width,'x':0 if direction=='input' else 900,'y':40*len(n)+(hash(n)%7)*0,**k}
def ports(ins=('start','done','valid'),outs=('busy','load','ack','ready')):
 return [port('clk',role='clock'),port('rst_n',role='reset',active='low')]+[port(n) for n in ins]+[port(n,'output') for n in outs]
def machine(states,transitions,initial=None,default=None,initials=None,problems=()):
 return {'states':[{'name':n,'outputs':o} for n,o in states],'initial':initial or (states[0][0] if states else None),'initials':1 if initials is None else initials,
         'transitions':[{'from':a,'to':b,'label':l} for a,b,l in transitions],'default':default,'problems':list(problems),'frames':[]}
def design(**k):
 d={'ports':k.pop('ports',None) or ports(),'instances':[],'nets':[],
    'fsm':machine(k.pop('states',[('IDLE',''),('RUN','busy = 1\nack = busy && valid')]),k.pop('transitions',[('IDLE','RUN','start / load = 1'),('RUN','IDLE','done')]),**k)}
 for i,p in enumerate(d['ports']):p['y']=40*i
 return d
def errors(d):return fsm.plan(d)['errors']

class Parse(unittest.TestCase):
 def test_label(self):
  self.assertEqual(fsm.label('start / load = 1; ack = 1'),('start','load = 1; ack = 1'))
  self.assertEqual(fsm.label('a[3:0] == 4\'d2'),("a[3:0] == 4'd2",''))
  self.assertEqual(fsm.label('(a / 2) > b / y = 1'),('(a / 2) > b','y = 1'))  # a '/' in brackets divides
  self.assertEqual(fsm.label('/ y = 1'),('','y = 1'));self.assertEqual(fsm.label(''),('',''))
 def test_assignments(self):
  self.assertEqual(fsm.assignments('a = 1; b = c ? 2 : 3\nd = 4'),([('a','1'),('b','c ? 2 : 3'),('d','4')],[]))
  self.assertEqual(fsm.assignments('a == 1')[1],['not an output "name = expression": a == 1'])
 def test_single_equal(self):
  self.assertTrue(fsm.single_equal('a = 1'));self.assertFalse(fsm.single_equal('a == 1'));self.assertFalse(fsm.single_equal('a <= 1 && b != 2 && c >= 0'))

class Plan(unittest.TestCase):
 def test_valid(self):
  p=fsm.plan(design());self.assertEqual(p['errors'],[]);self.assertEqual(p['warnings'],[]);self.assertEqual(p['codes'],{'IDLE':0,'RUN':1});self.assertEqual(p['width'],1)
  self.assertEqual(fsm.plan(design(states=[(f'S{k}','') for k in range(5)],transitions=[]))['width'],3)
 def test_errors(self):
  cases=[(design(ports=ports()[1:]),'one clock input'),(design(ports=[ports()[0]]+ports()[2:]),'one reset input'),
   (design(states=[('IDLE',''),('IDLE','')],transitions=[]),'two states have this name'),(design(states=[('1x','')],transitions=[]),'must be a name'),
   (design(states=[('busy','')],transitions=[]),'used by a port'),(design(states=[('state','')],transitions=[]),'used by a port'),
   (design(states=[],transitions=[]),'no state'),(design(initials=0),'no initial state'),(design(initials=2),'several initial marks'),
   (design(transitions=[('IDLE','RUN','start = 1')]),'write "==" to compare'),(design(transitions=[('IDLE','RUN','go')]),'no input or output go'),
   (design(transitions=[('IDLE','RUN','f(start)')]),'no function f'),(design(transitions=[('IDLE','RUN','start / start = 1')]),'start is an input'),
   (design(transitions=[('IDLE','RUN','RUN')]),'RUN is a state'),(design(transitions=[('IDLE','RUN',''),('IDLE','IDLE','start')]),'leaves no room'),
   (design(default='zap = 1'),'zap is not an output port'),(design(states=[('IDLE','busy')],transitions=[]),'not an output')]
  for d,want in cases:self.assertTrue(any(want in e for e in errors(d)),(want,errors(d)))
  d=design();d['instances']=[{'name':'g','module':'inv','parameters':{},'x':0,'y':0}];self.assertTrue(any('parts cannot be placed' in e for e in errors(d)))
 def test_warnings(self):
  w=fsm.plan(design(states=[('IDLE','ack = busy'),('RUN',''),('LOST','')]))['warnings']
  self.assertIn('state IDLE: busy is read before it is written here (it is 0 or its default at this point)',w)
  self.assertIn('state LOST: no way leads to it from the initial state',w)
  self.assertEqual(fsm.plan(design(default='busy = 0',states=[('IDLE','ack = busy'),('RUN','')]))['warnings'],[])  # written by default
 def test_comb_paths(self):
  self.assertEqual(fsm.comb_paths(design(default='ready = 1')),{'busy':set(),'load':{'start'},'ack':{'valid'},'ready':set()})

class Rtl(unittest.TestCase):
 def test_text(self):
  t=rtl.generate(design(default='ready = 1'))
  for s in ("output reg busy","localparam IDLE = 1'd0, RUN = 1'd1;","always @(posedge clk or negedge rst_n)","if (!rst_n) state <= IDLE;","state_next = state;",
            "ready = 1;  // default","IDLE: begin","if (start) begin state_next = RUN; load = 1; end","busy = 1;","default: state_next = IDLE;"):self.assertIn(s,t)
 def test_validate(self):
  self.assertEqual(ir.validate(design())[0],[])
  self.assertTrue(any('no initial state' in e for e in ir.validate(design(initials=0))[0]))

@unittest.skipUnless(ICARUS,'Icarus Verilog is not installed')
class Simulate(unittest.TestCase):
 SC={'cycles':6,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0,0,0,0],'done':[0,0,0,1,0,0],'valid':[1]}}
 def test_moore_and_mealy(self):
  d=design(default='ready = 1');self.assertEqual(verilog.part_errors(d),[])
  r=run(d,{**self.SC,'expect':{'load':[0,1,0,0,0,0],'busy':[0,0,1,1,0,0],'ack':[0,0,1,1,0,0],'ready':[1,1,1,1,1,1]}})
  self.assertEqual(r['expect']['failures'],[],r['expect'])
  st=next(w for w in r['waves'] if w['name']=='state');self.assertEqual(st['group'],'state');self.assertEqual(st['names'],{'0':'IDLE','1':'RUN'})
  self.assertEqual(assist.table(r,self.SC)['state'],['IDLE','IDLE','RUN','RUN','IDLE','IDLE'])
 def test_later_output_wins(self):
  d=design(default='busy = 1',states=[('IDLE','busy = 0'),('RUN','')],transitions=[('IDLE','RUN','start / busy = 1')])
  r=run(d,{**self.SC,'expect':{'busy':[0,1,1,1,1,1]}});self.assertEqual(r['expect']['failures'],[],r['expect'])
 def test_function_and_icarus_errors(self):
  inc="function [3:0] inc(input [3:0] v);\n  inc = v + 4'd1;\nendfunction"
  d=design(ports=ports(ins=('start','done'),outs=())+[port('n','input',4),port('m','output',4)],states=[('IDLE','m = inc(n)'),('RUN','')],transitions=[]);d['functions']=[inc]
  self.assertEqual(verilog.part_errors(d),[])
  r=run(d,{'cycles':2,'period':10,'patterns':{'rst_n':[0,1],'n':[3,9]},'expect':{'m':[4,10]}});self.assertEqual(r['expect']['failures'],[])
  self.assertTrue(any(e.startswith('state machine: ') for e in verilog.part_errors(design(states=[('IDLE','busy = 1 +* 1'),('RUN','')]))))
 def test_as_a_module(self):
  top={'ports':[port('clk',role='clock'),port('rst_n',role='reset',active='low'),port('go'),port('b','output')],
       'instances':[{'name':'u_m','module':'ctl','parameters':{},'x':200,'y':0}],
       'nets':[{'name':'n_clk','driver':'top.clk','sinks':['u_m.clk']},{'name':'n_rst','driver':'top.rst_n','sinks':['u_m.rst_n']},{'name':'n_go','driver':'top.go','sinks':['u_m.start']},{'name':'n_b','driver':'u_m.busy','sinks':['top.b']}],
       'modules':{'ctl':design(ports=ports(ins=('start',),outs=('busy',)),states=[('IDLE',''),('RUN','busy = 1')],transitions=[('IDLE','RUN','start')])}}
  self.assertEqual(ir.validate(top)[0],[]);self.assertEqual(state_names(top),{'u_m.state':{'0':'IDLE','1':'RUN'},'u_m.state_next':{'0':'IDLE','1':'RUN'}})
  r=run(top,{'cycles':4,'period':10,'patterns':{'rst_n':[0,1],'go':[0,1,0]},'expect':{'b':[0,0,1,1]}});self.assertEqual(r['expect']['failures'],[])
  self.assertEqual(next(w for w in r['waves'] if w['name']=='u_m.state')['group'],'hier')

class Loops(unittest.TestCase):
 def test_mealy_output_closes_a_loop(self):
  m=design(ports=ports(ins=('start','done','valid'),outs=('ack','busy')))
  d={'ports':[port('clk',role='clock'),port('rst_n',role='reset',active='low')],'instances':[{'name':'u_m','module':'ctl','parameters':{},'x':0,'y':0},{'name':'g','module':'inv','parameters':{},'x':0,'y':0}],
     'nets':[{'name':'n_clk','driver':'top.clk','sinks':['u_m.clk']},{'name':'n_rst','driver':'top.rst_n','sinks':['u_m.rst_n']},{'name':'n1','driver':'u_m.ack','sinks':['g.a']},{'name':'n2','driver':'g.y','sinks':['u_m.valid']}],'modules':{'ctl':m}}
  self.assertIn('Combinational loop: g.y -> u_m.valid -> u_m.ack -> g.a -> g.y',ir.validate(d)[0])
  d['nets'][2]['driver']='u_m.busy';self.assertFalse(any('loop' in e for e in ir.validate(d)[0]))  # a Moore output follows the clock

class Drawing(unittest.TestCase):
 def test_round_trip(self):
  d=design(default='ready = 1');back=D.load(D.export(d),0)
  self.assertEqual(back['fsm'],d['fsm']);self.assertEqual(rtl.generate(back),rtl.generate(d))
 def test_problems_of_the_drawing(self):
  f=E.fromstring(D.export(design()))
  for o in f.iter('object'):
   if o.get('id')=='transition_2':o.find('mxCell').attrib.pop('target')
  m=D.load(E.tostring(f,encoding='unicode'),0)['fsm'];self.assertTrue(any('from a state to a state' in p for p in m['problems']),m['problems'])
 def test_tidy_gives_arrowheads(self):
  s=D.export(design()).replace('endArrow=classic;','endArrow=none;')
  self.assertIn('要整理: arrow IDLE -> RUN: arrowhead added',D.check(s,0)['warnings'])
  t=D.tidy(s,0);self.assertNotIn('endArrow=none',t['text']);self.assertEqual(D.check(t['text'],0)['warnings'],[])
 def test_check_warns(self):
  self.assertIn('状態機械: state LOST: no way leads to it from the initial state',D.check(D.export(design(states=[('IDLE',''),('RUN',''),('LOST','')])),0)['warnings'])
 def test_palette(self):
  titles=[e['title'] for e in D.library_entries()];k=titles.index('状態');self.assertEqual(titles[k:k+3],['状態','初期状態','既定値（default）'])
 def test_not_a_sketch(self):
  s=D.export(design(default='ready = 1'));self.assertIsNone(sketch.read(s,0));self.assertEqual(sketch.finished(s).count('transition_'),2)
 def test_ai_reads_it(self):
  c=assist.circuit(D.export(design(default='ready = 1')),0)['state_machine']
  self.assertEqual(c,{'states':[{'name':'IDLE'},{'name':'RUN','outputs':'busy = 1\nack = busy && valid'}],'initial':'IDLE',
                      'transitions':[{'from':'IDLE','to':'RUN','label':'start / load = 1'},{'from':'RUN','to':'IDLE','label':'done'}],'default':'ready = 1'})

if __name__=='__main__':unittest.main()
