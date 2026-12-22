"""v1.3.0: proposals of an AI: operations applied to a drawing, the live session, the command logicquill.py."""
import json,random,shutil,subprocess,sys,tempfile,threading,unittest,urllib.error,urllib.request,xml.etree.ElementTree as E
from http.server import ThreadingHTTPServer
from pathlib import Path
import assist,server
from adapters import drawio as D,edit,routing
from core.live import Live
import fuzz_edit
ROOT=Path(__file__).parents[1]
EMPTY=next(l.split("'")[1] for l in (ROOT/'frontend'/'app.js').read_text(encoding='utf-8').splitlines() if l.startswith("const EMPTY='"))
# A 2-bit counter with a comparator, as an AI would build it on an empty page.
FIRST=[{'op':'add_port','name':'clk','direction':'input','role':'clock'},{'op':'add_port','name':'rst_n','direction':'input','role':'reset','active':'low'},
 {'op':'add_port','name':'en','direction':'input'},{'op':'add_port','name':'q','direction':'output','width':2},
 {'op':'add','name':'u_cnt','module':'counter','parameters':{'WIDTH':2}},{'op':'connect','from':'top.en','to':'u_cnt.en'},{'op':'connect','from':'u_cnt.q','to':['top.q']}]
COUNTS={'cycles':6,'period':10,'patterns':{'en':[0,1]},'expect':{'q':[0,0,1,2,3,0]}}
demo=lambda:fuzz_edit.samples()['demo']
def circuit(s,page=0):return edit.netlist(D.load(s,page),edit.parts_for(s,page)[0])
def places(s):return edit._arranged(D.root(s,0))

class Operations(unittest.TestCase):
 def test_from_an_empty_page(self):
  x=edit.apply(EMPTY,FIRST,0);n=circuit(x['text']);self.assertEqual(n['driver'],{'u_cnt.en':'top.en','top.q':'u_cnt.q'});self.assertEqual(n['ports']['q']['width'],2)
  self.assertEqual(len(x['lines']),7);self.assertEqual(assist.check(x['text'],0)['errors'],[])
  r=D.root(x['text'],0);sheet=edit.Sheet(r,*edit.parts_for(x['text'],0));at=lambda n:edit._xywh(sheet.node(n))
  self.assertLess(at('top.en')[0],at('u_cnt')[0]);self.assertLess(at('u_cnt')[0],at('top.q')[0])   # left to right
 def test_the_rest_stays(self):
  s=demo();x=edit.apply(s,[{'op':'add','name':'u_n','module':'inv'},{'op':'add_port','name':'no','direction':'output'},{'op':'connect','from':'u_ff.q','to':'u_n.a'},{'op':'connect','from':'u_n.y','to':'top.no'}],0)
  a,b=places(s),places(x['text']);self.assertEqual({k:b[k] for k in a},a);self.assertTrue(set(x['cells'])>=set(b)-set(a))
 def test_every_operation(self):
  s=edit.apply(EMPTY,FIRST,0)['text']
  def after(*ops):return circuit(edit.apply(s,list(ops),0)['text'])
  self.assertEqual(after({'op':'set','name':'u_cnt','parameters':{'MAX':2}})['parts']['u_cnt']['parameters']['MAX'],2)
  self.assertEqual(after({'op':'set_port','name':'q','width':4})['ports']['q']['width'],4)
  self.assertEqual(after({'op':'rename','name':'u_cnt','to':'u_c'})['driver'],{'u_c.en':'top.en','top.q':'u_c.q'})
  self.assertEqual(after({'op':'rename','name':'top.q','to':'count'})['driver']['top.count'],'u_cnt.q')
  self.assertNotIn('top.q',after({'op':'disconnect','to':'top.q'})['driver'])
  self.assertEqual(after({'op':'remove','name':'u_cnt'})['driver'],{})
  self.assertEqual(after({'op':'replace','name':'u_cnt','module':'dffe','pins':{'en':'en'}})['parts']['u_cnt']['module'],'dffe')
  named=edit.apply(s,[{'op':'name_net','from':'u_cnt.q','name':'state'}],0)['text'];self.assertIn('state',[n['name'] for n in D.load(named,0)['nets']])
 def test_same_name_again(self):
  s=edit.apply(EMPTY,FIRST,0)['text'];x=edit.apply(s,[{'op':'remove','name':'u_cnt'},{'op':'add','name':'u_cnt','module':'sub'}],0);self.assertEqual(circuit(x['text'])['parts']['u_cnt']['module'],'sub')
  x=edit.apply(s,[{'op':'replace','name':'u_cnt','module':'dffe'},{'op':'rename','name':'u_cnt','to':'u_r'}],0);self.assertEqual(circuit(x['text'])['parts']['u_r']['module'],'dffe')
 def test_replace_keeps_values(self):
  """A value that was only the old part's default (not written in the file) is kept too."""
  f=E.fromstring(edit.apply(EMPTY,FIRST[3:5],0)['text'])
  for o in f.iter('object'):
   if o.get('rtl_kind')=='instance':o.attrib={k:v for k,v in o.attrib.items() if not k.startswith('param_')}
  s=E.tostring(f,encoding='unicode');self.assertEqual(circuit(edit.apply(s,[{'op':'replace','name':'u_cnt','module':'dffe'}],0)['text'])['parts']['u_cnt']['parameters']['WIDTH'],3)
 def test_refused(self):
  s=demo()
  for ops,word in (([],'non-empty'),([{'op':'draw'}],'must be one of'),([{'op':'add','name':'x'}],'missing module'),([{'op':'add','name':'x','module':'nope'}],'unknown module'),([{'op':'add','name':'u_ff','module':'inv'}],'already a part'),
    ([{'op':'add','name':'wire','module':'inv'}],'cannot be used'),([{'op':'connect','from':'top.en','to':'u_ff.d'}],'already driven'),([{'op':'connect','from':'u_ff.d','to':'u_cnt.en'}],'receives a net'),([{'op':'connect','from':'top.en','to':'u_ff.zz'}],'has no pin zz'),
    ([{'op':'set','name':'u_cnt','parameters':{'DEPTH':2}}],'no parameter DEPTH'),([{'op':'disconnect','to':'u_ff.clk'}],'no wire'),([{'op':'add','name':'x','module':'inv','at':3}],'unknown field at')):
   with self.subTest(ops=ops),self.assertRaises(edit.OpError) as e:edit.apply(s,ops,0)
   self.assertIn(word,str(e.exception))
 def test_random(self):
  for name,s in fuzz_edit.samples().items():
   with self.subTest(name):fuzz_edit.run(random.Random('v130'+name),name,s,3)
 def test_dots_only_on_touched_nets(self):
  s=edit.apply(EMPTY,[*FIRST,{'op':'add','name':'u_n','module':'inv'},{'op':'connect','from':'top.en','to':'u_n.a'}],0)['text']
  r=D.root(s,0);ws={eb:i for i,(o,c,ea,eb) in routing.Page(r).wires.items()};rt={ws['u_cnt.en']:[[0,0],[50,0],[50,50],[90,50]],ws['u_n.a']:[[0,0],[90,0]],ws['top.q']:[[200,0],[300,0]]}
  count=lambda t:sum(o.get('rtl_kind')=='junction' and round(float(D.cell_of(o).find('mxGeometry').get('x'))+3)==50 for o in D.root(t,0))
  self.assertEqual(count(edit.dots(s,0,rt,['top.en'])['text']),1);self.assertEqual(edit.dots(s,0,rt,['u_cnt.q'])['count'],0)

class Guide(unittest.TestCase):
 def test_example_and_operations(self):
  t=(ROOT/'docs'/'ai-guide.md').read_text(encoding='utf-8');p=assist.given(json.loads(t.split('```json')[1].split('```')[0]))
  self.assertEqual(p['ops'],FIRST);self.assertEqual(p['scenario'],COUNTS)
  for op,(need,may) in edit.FIELDS.items():
   row=next(l for l in t.splitlines() if l.startswith(f'| `{op}`'))
   for f in need|may:self.assertIn(f'`{f}`',row)

class Session(unittest.TestCase):
 def setUp(self):self.now=0;self.l=Live(lambda:self.now);self.doc={'text':'<a/>','page':0,'scenario':'{}','file':None}
 def test_decision(self):
  l=self.l;self.assertIsNone(l.current());l.publish('a',self.doc);pid=l.propose('a',{'message':'m'});v=l.listen('a',0);self.assertEqual((v['proposal']['id'],v['proposal']['state']),(pid,'waiting'))
  self.assertEqual(l.decided(pid,0)['state'],'waiting');l.move(pid,'shown')
  with self.assertRaises(ValueError):l.propose('a',{'message':'other'})
  got=[];t=threading.Thread(target=lambda:got.append(l.decided(pid,10)));t.start();l.move(pid,'accepted','よい');t.join(5);self.assertEqual(got,[{'state':'accepted','comment':'よい'}])
  with self.assertRaises(ValueError):l.move(pid,'rejected')
 def test_replaced_and_closed(self):
  l=self.l;l.publish('a',self.doc);p=l.propose('a',{});q=l.propose('a',{});self.assertEqual(l.decided(p,0)['state'],'replaced')
  with self.assertRaises(ValueError):l.move(p,'shown')
  self.now=100;self.assertIsNone(l.current());self.assertEqual(l.decided(q,0)['state'],'closed')
  with self.assertRaises(ValueError):l.propose('a',{})
 def test_two_windows(self):
  l=self.l;l.publish('a',self.doc);self.now=1;l.publish('b',{**self.doc,'text':'<b/>'});self.now=2;l.listen('a',0,0);self.assertEqual(l.current()['session'],'b');self.now=3;l.publish('a',self.doc);self.assertEqual(l.current()['session'],'a')
 def test_unknown_page_is_told(self):self.assertEqual(self.l.listen('zz',0,0),{'unknown':True})

@unittest.skipUnless(shutil.which('iverilog'),'Icarus Verilog required')
class Command(unittest.TestCase):
 """logicquill.py against a running server; the test plays the browser."""
 def setUp(self):
  old=assist.LIVE;assist.LIVE=Live();self.addCleanup(setattr,assist,'LIVE',old);self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  h=type('H',(server.Handler,),{'projects_dir':Path(self.tmp.name)/'projects','log_message':lambda *a:None});s=ThreadingHTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown);self.port=s.server_address[1]
 def post(self,path,**b):
  with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{self.port}/api/{path}',json.dumps(b).encode())) as r:return json.loads(r.read())
 def publish(self,text,scenario='{"cycles":6,"patterns":{}}',file=None):self.post('live',session='s',text=text,page=0,scenario=scenario,file=file)
 def cli(self,*args,proposal=None):
  if proposal is not None:f=Path(self.tmp.name)/'p.json';f.write_text(json.dumps(proposal),encoding='utf-8');args=(args[0],str(f),*args[1:])
  r=subprocess.run([sys.executable,str(ROOT/'logicquill.py'),'--port',str(self.port),*args],capture_output=True,text=True,encoding='utf-8',timeout=60);return r.returncode,json.loads(r.stdout) if r.stdout.startswith(('{','[')) and args[-1]!='--wait' else r.stdout,r.stderr
 def test_nothing_open(self):self.assertEqual(self.cli('status')[1],{'open':False});c,_,e=self.cli('read');self.assertEqual(c,1);self.assertIn('no drawing is open',e)
 def test_read_and_parts(self):
  self.publish(demo(),'{"cycles":4}');r=self.cli('read')[1];self.assertIn({'name':'en','direction':'input','width':1},r['ports']);self.assertTrue(any('u_ff.clk' in x for x in r['implicit']+[str(r['nets'])]));self.assertNotIn('"x"',json.dumps(r));self.assertEqual(r['scenario'],{'cycles':4})
  ps=self.cli('parts')[1];self.assertIn('counter',[p['module'] for p in ps]);self.assertIn('module mux',self.cli('parts','mux')[1][0]['rtl'])
  self.assertEqual(self.cli('check')[1]['errors'],[]);v=self.cli('sim')[1]['values'];self.assertEqual(len(v['out']),4)
 def test_try_changes_nothing(self):
  self.publish(EMPTY);r=self.cli('try',proposal={'ops':FIRST,'scenario':COUNTS})[1];self.assertEqual(r['simulation']['expect'],{'checked':6,'failures':[],'unknown':[]});self.assertEqual(r['simulation']['values']['q'],[0,0,1,2,3,0]);self.assertEqual(r['errors'],[])
  self.assertEqual(self.cli('read')[1]['parts'],[]);self.assertIsNone(self.cli('status')[1]['proposal'])
  wrong={**COUNTS,'expect':{'q':[0,1]}};self.assertEqual(len(self.cli('try',proposal={'ops':FIRST,'scenario':wrong})[1]['simulation']['expect']['failures']),1)
  c,_,e=self.cli('try',proposal={'ops':[{'op':'connect','from':'top.a','to':'top.b'}]});self.assertEqual(c,1);self.assertIn('no port a',e)
 def test_propose_show_accept(self):
  self.publish(EMPTY);_,r,_=self.cli('propose',proposal={'message':'カウンタ','ops':FIRST,'scenario':COUNTS});p=self.post('live-wait',session='s',known=0)['proposal'];self.assertEqual((p['id'],p['message'],p['page'],p['brief']['expect']['failed']),(r['id'],'カウンタ','RTL',0))
  self.post('proposal-state',id=p['id'],state='shown')
  # The person has added a port meanwhile: the proposal is carried out on the drawing as it is now.
  now=edit.apply(EMPTY,[{'op':'add_port','name':'mine','direction':'input'}],0)['text'];x=self.post('proposal-view',id=p['id'],text=now,page=0,scenario='{}',routes={});self.assertIn('mine',circuit(x['text'])['ports']);self.assertIn('u_cnt',circuit(x['text'])['parts'])
  self.assertEqual(json.loads(x['scenario']),COUNTS);self.post('proposal-state',id=p['id'],state='accepted',comment='次は比較器');c,out,_=self.cli('wait',p['id']);self.assertEqual((c,out),(0,{'state':'accepted','comment':'次は比較器'}))
 def test_wait_and_reject(self):
  self.publish(demo());got=[];t=threading.Thread(target=lambda:got.append(self.cli('propose','--wait',proposal={'message':'','ops':[{'op':'add','name':'n','module':'inv'}]})));t.start()
  pid=next(p['id'] for p in iter(lambda:self.post('live-wait',session='s',known=0)['proposal'],0) if p);self.post('proposal-state',id=pid,state='rejected',comment='不要');t.join(30);self.assertEqual(got[0][0],3);self.assertIn('不要',got[0][1])
 def test_project_parts(self):
  d=Path(self.tmp.name)/'projects'/'p'/'parts'/'my_inv';d.mkdir(parents=True);(d/'my_inv.sv').write_text('module my_inv(input wire a,output wire y);assign y=~a;endmodule\n',encoding='utf-8');(d/'component.json').write_text('{"ports":[{"name":"a","direction":"input"},{"name":"y","direction":"output"}]}',encoding='utf-8')
  self.publish(demo(),file=str(d.parents[1]/'x.drawio'));self.assertIn('my_inv',[p['module'] for p in self.cli('parts')[1]]);self.assertEqual(self.cli('try',proposal={'ops':[{'op':'add','name':'m','module':'my_inv'}]})[1]['parts'][-1]['module'],'my_inv')
  self.publish(demo());self.assertEqual(self.cli('parts','my_inv')[0],1)
 def test_what_the_ai_is_told(self):
  f=Path(self.tmp.name)/'projects'/'p'/'x.drawio';self.publish(demo());s=self.cli('status')[1];self.assertEqual((s['file'],s['parts']),(None,None))
  self.publish(demo(),file=str(f));s=self.cli('status')[1];self.assertEqual((s['file'],Path(s['parts'])),(str(f),f.resolve().parent/'parts'))
 def test_scenario_of_the_page(self):
  two=demo().replace('</mxfile>','<diagram name="Other" id="o"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel></diagram></mxfile>')
  self.post('live',session='s',text=two,page=0,scenario='{"cycles":4}',scenarios={'0':'{"cycles":4}','1':'{"cycles":7}'},file=None)
  self.assertEqual([self.cli('read','--page',p)[1]['scenario']['cycles'] for p in ('RTL','Other')] if 'name="RTL"' in two else [4,self.cli('read','--page','Other')[1]['scenario']['cycles']],[4,7])
 def test_bad_proposals(self):
  self.publish(demo())
  for p in ({'op':[]},{'ops':[]},{'ops':'x'},{'ops':[{'op':'add','name':'n','module':'inv'}],'scenario':'x'},{'ops':[{'op':'add','name':'n','module':'inv'}],'page':'nope'},[1]):
   with self.subTest(p=p):self.assertEqual(self.cli('propose',proposal=p)[0],1)
 def test_other_sites_are_refused(self):
  q=urllib.request.Request(f'http://127.0.0.1:{self.port}/api/assist',b'{"do":"read"}',{'Origin':'http://evil.example'})
  with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(q)
  self.assertEqual(e.exception.code,403)
