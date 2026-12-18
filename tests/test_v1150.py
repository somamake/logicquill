"""v1.15.0: the AI writes state machines, expression boxes and function boxes with operations (no coordinates),
and scenarios may expect state names."""
import json,shutil,unittest,xml.etree.ElementTree as E
import assist
from core import fsm
from adapters import drawio as D,edit
from simulation.run import run
from test_v1140 import nested
ICARUS=bool(shutil.which('iverilog') and shutil.which('vvp'))

PORTS=[{'op':'add_port','name':'clk','direction':'input','role':'clock'},{'op':'add_port','name':'rst_n','direction':'input','role':'reset','active':'low'},
       {'op':'add_port','name':'start','direction':'input'},{'op':'add_port','name':'done','direction':'input'},{'op':'add_port','name':'abort','direction':'input'},
       {'op':'add_port','name':'busy','direction':'output'},{'op':'add_port','name':'err','direction':'output'}]
MACHINE=PORTS+[{'op':'add_state','name':'IDLE','initial':True},{'op':'add_state','name':'RUN','outputs':'busy = 1'},{'op':'add_state','name':'ERR','outputs':'err = 1'},
       {'op':'add_transition','from':'IDLE','to':'RUN','label':'start'},{'op':'add_transition','from':'RUN','to':'IDLE','label':'done'},
       {'op':'add_frame','name':'work','states':['IDLE','RUN']},{'op':'add_transition','from':'work','to':'ERR','label':'abort'},{'op':'add_transition','from':'ERR','to':'IDLE','label':'start'}]
def blank():return D.add_page(D.export({'ports':[],'instances':[],'nets':[]}),'ctl')
def built():return edit.apply(blank(),MACHINE,1)['text']
def fsm_of(s,page=1):return D.load(s,page)['fsm']
def rects(s,page=1):
 r=D.root(s,page);cells={o.get('id'):o for o in r}
 return {o.get('id'):D.absolute_rect(cells,o.get('id')) for o in r if D.cell_of(o) is not None and D.cell_of(o).get('vertex')=='1' and D.cell_of(o).get('parent')=='1' and o.get('rtl_kind')!='fsm_frame'}

class Form(unittest.TestCase):
 def test_fields(self):
  for o,want in (({'op':'add_state','name':'1x'},'cannot be used as a name'),({'op':'add_state','name':'S','initial':1},'initial must be true or false'),
                 ({'op':'add_frame','name':'f','states':[]},'non-empty list'),({'op':'add_frame','name':'a -> b','states':['S']},'one line of text'),
                 ({'op':'set_text','name':'S','text':3},'must be text'),({'op':'add_transition','from':'A'},'missing to')):
   with self.assertRaises(edit.OpError) as e:edit.checked([o])
   self.assertIn(want,str(e.exception))

class Build(unittest.TestCase):
 def test_new_page(self):
  x=edit.apply(blank(),MACHINE,1);m=fsm_of(x['text'])
  self.assertEqual([s['name'] for s in m['states']],['IDLE','RUN','ERR']);self.assertEqual(m['initial'],'IDLE')
  self.assertEqual(m['frames'],[{'name':'work','states':['IDLE','RUN'],'depth':0,'transitions':[{'to':'ERR','label':'abort'}]}])
  self.assertIn('状態を追加: RUN（busy = 1）',x['lines']);self.assertIn('枠を追加: work（IDLE, RUN）',x['lines'])
  c=D.check(x['text'],1);self.assertEqual(c['errors'],[]);self.assertEqual(c['warnings'],[])  # arrows have their heads
 def test_nothing_overlaps(self):
  rs=list(rects(built()).values())
  for i,a in enumerate(rs):
   for b in rs[i+1:]:self.assertFalse(a[0]<b[0]+b[2] and b[0]<a[0]+a[2] and a[1]<b[1]+b[3] and b[1]<a[1]+a[3],(a,b))
  r=rects(built());states=[v for k,v in r.items() if k.startswith('state_')]
  self.assertTrue(all(v[0]>max(s[0]+s[2] for s in states) for k,v in r.items() if k in ('top.busy','top.err')))  # outputs right of the states
 def test_proposal_on_a_new_page(self):
  p=assist.given({'message':'m','new_pages':[{'name':'ctl','ops':MACHINE}],'page':'ctl'})
  done,f=assist.outcome(D.export({'ports':[],'instances':[],'nets':[]}),0,lambda page:assist.NO_SCENARIO,p)
  self.assertEqual(f['errors'],[]);self.assertEqual(done['page_name'],'ctl')
  self.assertEqual(assist.circuit(done['text'],done['page'])['state_machine']['frames'][0]['states'],['IDLE','RUN'])
 def test_refused(self):
  s=built()
  for ops,want in (([{'op':'add','name':'u','module':'inv'}],'parts cannot be placed on a state machine page'),([{'op':'remove','name':'NOPE'}],'no state, frame, arrow or default box NOPE'),
                   ([{'op':'add_transition','from':'IDLE','to':'NOPE'}],'no state NOPE'),([{'op':'add_state','name':'busy'}],'already used'),
                   ([{'op':'add_state','name':'S','initial':True}],'use set_initial'),([{'op':'set_text','name':'IDLE -> ERR','text':''}],'no arrow IDLE -> ERR'),
                   ([{'op':'set_text','name':'IDLE -> RUN #2','text':''}],'there are 1 arrows IDLE -> RUN, not 2'),([{'op':'add_frame','name':'f','states':['IDLE','ERR']}],'it would also hold RUN'),
                   ([{'op':'add_function','text':'wire x;'}],'no "function name')):
   with self.assertRaises(ValueError) as e:edit.apply(s,ops,1)
   self.assertIn(want,str(e.exception),ops)
  with self.assertRaises(edit.OpError) as e:edit.apply(D.export({'ports':[],'instances':[{'name':'g','module':'inv','parameters':{},'x':0,'y':0}],'nets':[]}),[{'op':'add_state','name':'S'}],0)
  self.assertIn('on a page of its own',str(e.exception))

class Change(unittest.TestCase):
 def test_texts_and_names(self):
  s=built();before=rects(s)
  x=edit.apply(s,[{'op':'rename','name':'RUN','to':'BUSY'},{'op':'set_text','name':'BUSY -> IDLE','text':'done / err = 0'},{'op':'set_text','name':'BUSY','text':'busy = 1\nerr = 0'},
                  {'op':'set_text','name':'default','text':'busy = 0'},{'op':'rename','name':'work','to':'all work'}],1);m=fsm_of(x['text'])
  self.assertEqual(m['states'][1],{'name':'BUSY','outputs':'busy = 1\nerr = 0'});self.assertEqual(m['transitions'][1],{'from':'BUSY','to':'IDLE','label':'done / err = 0'})
  self.assertEqual(m['frames'][0]['name'],'all work');self.assertEqual(m['frames'][0]['states'],['IDLE','BUSY']);self.assertEqual(m['default'],'busy = 0')
  after=rects(x['text']);self.assertTrue(all(after[k][:2]==v[:2] for k,v in before.items()))  # nothing moved
  self.assertIn('state_RUN',x['cells'])
 def test_arrows(self):
  x=edit.apply(built(),[{'op':'add_transition','from':'IDLE','to':'RUN','label':'abort && start'},{'op':'add_transition','from':'RUN','to':'RUN','label':'!done'}],1);m=fsm_of(x['text'])
  self.assertEqual(m['transitions'][-2:],[{'from':'IDLE','to':'RUN','label':'abort && start'},{'from':'RUN','to':'RUN','label':'!done'}])
  f=E.fromstring(x['text']);pts={(o.find('mxCell').get('source'),o.find('mxCell').get('target'),o.get('label')):len(o.findall('.//Array/mxPoint')) for o in f.iter('object') if o.find('mxCell').get('edge')=='1'}
  self.assertEqual([pts[('state_IDLE','state_RUN','start')],pts[('state_IDLE','state_RUN','abort && start')],pts[('state_RUN','state_RUN','!done')],pts[('state_ERR','state_IDLE','start')]],[0,1,2,1])
  # a second arrow between two states bows, a loop goes over its state, an arrow that would cross RUN bows around it
  y=edit.apply(x['text'],[{'op':'remove','name':'IDLE -> RUN #2'},{'op':'set_text','name':'IDLE -> RUN','text':'start && !abort'}],1)
  self.assertEqual([t['label'] for t in fsm_of(y['text'])['transitions'] if t['from']=='IDLE'],['start && !abort'])
 def test_remove_and_initial(self):
  x=edit.apply(built(),[{'op':'set_initial','name':'ERR'}],1);m=fsm_of(x['text']);self.assertEqual((m['initial'],m['initials']),('ERR',1))
  x=edit.apply(x['text'],[{'op':'remove','name':'ERR'}],1);m=fsm_of(x['text'])
  self.assertEqual((m['initial'],m['initials'],[t['to'] for t in m['transitions']]),(None,0,['RUN','IDLE']));self.assertEqual(m['frames'][0]['transitions'],[])
  self.assertNotIn('rtl_kind="initial"',x['text'])  # the mark went with its state
  x=edit.apply(x['text'],[{'op':'remove','name':'work'},{'op':'set_initial','name':'RUN'}],1);m=fsm_of(x['text'])
  self.assertEqual((m['frames'],m['initial']),([],'RUN'));self.assertEqual(D.check(x['text'],1)['errors'],[])
 def test_existing_drawing(self):
  s=D.export(nested());x=edit.apply(s,[{'op':'add_state','name':'WAIT','outputs':'load = 1'},{'op':'add_transition','from':'RUN','to':'WAIT','label':'!done && !abort'},{'op':'add_transition','from':'all','to':'WAIT','label':'start && !halt'}],0)
  m=fsm_of(x['text'],0);self.assertEqual(m['states'][-1],{'name':'WAIT','outputs':'load = 1'});self.assertEqual(m['frames'][0]['transitions'][-1],{'to':'WAIT','label':'start && !halt'})
  self.assertEqual([f['states'] for f in m['frames']],[['IDLE','RUN','ERR'],['IDLE','RUN']])  # placed outside the frames

class Boxes(unittest.TestCase):
 OPS=[{'op':'add_port','name':'clk','direction':'input','role':'clock'},{'op':'add_port','name':'a','direction':'input','width':4},{'op':'add_port','name':'y','direction':'output','width':4},
      {'op':'add_function','text':"function [3:0] inc(input [3:0] v);\n  inc = v + 4'd1;\nendfunction"},{'op':'add_expr','name':'u_e','text':'y[3:0] = inc(a)'},
      {'op':'connect','from':'top.a','to':'u_e.a'},{'op':'connect','from':'u_e.y','to':'top.y'}]
 def test_add_and_change(self):
  x=edit.apply(D.export({'ports':[],'instances':[],'nets':[]}),self.OPS,0);d=D.load(x['text'],0)
  self.assertEqual(d['instances'][0]['expr'],'y[3:0] = inc(a)');self.assertEqual(len(d['functions']),1);self.assertEqual(D.check(x['text'],0)['errors'],[])
  with self.assertRaises(edit.OpError) as e:edit.apply(x['text'],[{'op':'set_text','name':'u_e','text':'z[3:0] = a'}],0)
  self.assertIn('no pin y that is wired now',str(e.exception))
  y=edit.apply(x['text'],[{'op':'set_text','name':'u_e','text':'y[3:0] = inc(a) ^ b'}],0);self.assertEqual(D.check(y['text'],0)['errors'],['Unconnected u_e.b'])
  self.assertIn('u_e.b',D.index(D.root(y['text'],0))[2])  # the pin is drawn
  z=edit.apply(x['text'],[{'op':'set_text','name':'inc','text':"function [3:0] inc(input [3:0] v);\n  inc = v + 4'd2;\nendfunction"}],0);self.assertIn("4'd2",D.load(z['text'],0)['functions'][0])
  with self.assertRaises(edit.OpError):edit.apply(x['text'],[{'op':'set_text','name':'inc','text':"function g(input v); g = v; endfunction"}],0)
  w=edit.apply(x['text'],[{'op':'remove','name':'u_e'},{'op':'remove','name':'inc'}],0);self.assertEqual((D.load(w['text'],0)['instances'],D.load(w['text'],0).get('functions',[])),([],[]))
 @unittest.skipUnless(ICARUS,'Icarus Verilog is not installed')
 def test_simulates(self):
  x=edit.apply(D.export({'ports':[],'instances':[],'nets':[]}),self.OPS,0)
  r=run(D.load(x['text'],0),{'cycles':2,'period':10,'patterns':{'a':[3,15]},'expect':{'y':[4,0]}});self.assertEqual(r['expect']['failures'],[])

@unittest.skipUnless(ICARUS,'Icarus Verilog is not installed')
class Expect(unittest.TestCase):
 def test_state_names(self):
  d=D.load(built(),1);sc={'cycles':5,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0],'abort':[0,0,0,1,0]}}
  r=run(d,{**sc,'expect':{'state':['IDLE','IDLE','RUN','RUN','ERR'],'busy':[0,0,1,1,0]}});self.assertEqual(r['expect']['failures'],[],r['expect']);self.assertEqual(r['expect']['checked'],10)
  r=run(d,{**sc,'expect':{'state':[None,None,'IDLE']}});self.assertEqual(r['expect']['failures'],[{'signal':'state','cycle':2,'time':25.0,'expected':'IDLE','got':'RUN'}])
  with self.assertRaises(ValueError) as e:run(d,{**sc,'expect':{'state':['NOPE']}})
  self.assertIn("'NOPE' は状態の名前ではありません（状態: IDLE, RUN, ERR）",str(e.exception))
 def test_proposal_with_a_scenario(self):
  p=assist.given({'message':'m','new_pages':[{'name':'ctl','ops':MACHINE}],'page':'ctl','scenario':{'cycles':4,'period':10,'patterns':{'rst_n':[0,1],'start':[0,1,0]},'expect':{'state':['IDLE','IDLE','RUN','RUN']}}})
  done,f=assist.outcome(D.export({'ports':[],'instances':[],'nets':[]}),0,lambda page:assist.NO_SCENARIO,p)
  self.assertEqual(f['errors'],[]);self.assertEqual(f['simulation']['expect']['failures'],[]);self.assertEqual(f['simulation']['values']['state'],['IDLE','IDLE','RUN','RUN'])

class Plan(unittest.TestCase):
 def test_frame_named_like_a_state(self):
  d=D.load(built(),1);d['fsm']['frames'][0]['name']='IDLE';self.assertIn('frame IDLE: a state has this name; name the frame differently',fsm.plan(d)['errors'])

if __name__=='__main__':unittest.main()
