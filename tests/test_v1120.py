"""v1.12.0: expression boxes (`y = a & b;`, a small module each) and function boxes (Verilog functions of a page)."""
import shutil,unittest,xml.etree.ElementTree as E
import assist
from core import ir,exprs
from adapters import drawio as D,rtl,verilog
from simulation.run import run
ICARUS=bool(shutil.which('iverilog') and shutil.which('vvp'))
INC="function [3:0] inc(input [3:0] v);\n  inc = v + 4'd1;\nendfunction"

def port(n,direction='input',width=1,**k):return {'name':n,'direction':direction,'width':width,'x':0,'y':0,**k}
def box(n,text,owner='top'):return {'name':n,'module':exprs.name(owner,n),'parameters':{},'expr':text,'x':150,'y':0}
def net(n,driver,*sinks):return {'name':n,'driver':driver,'sinks':list(sinks)}
def design(text,ins=(('a',4),('b',4)),outs=(('y',4),),functions=()):
 d={'ports':[port(n,'input',w) for n,w in ins]+[port(n,'output',w) for n,w in outs],'instances':[box('u_e',text)],
    'nets':[net('n_'+n,'top.'+n,'u_e.'+n) for n,_ in ins]+[net('o_'+n,'u_e.'+n,'top.'+n) for n,_ in outs]}
 if functions:d['functions']=list(functions)
 return d
def text_of(s,id,text):
 f=E.fromstring(s)
 for o in f.iter('object'):
  if o.get('id')==id:o.set('label',text)
 return E.tostring(f,encoding='unicode')

class Read(unittest.TestCase):
 def test_assignments(self):
  r=exprs.read("y = (a & b) | c;\nsum[3:0] = x + {3'd0, c}")
  self.assertEqual(r['inputs'],['a','b','c','x']);self.assertEqual([(n,w) for n,w,_ in r['outputs']],[('y',1),('sum',4)]);self.assertEqual(r['errors'],[])
 def test_separators(self):
  for t in ('y = a; z = b','y = a\nz = b','y = a;\n\nz = b;','assign y = a; assign z = b'):self.assertEqual([o[0] for o in exprs.read(t)['outputs']],['y','z'],t)
  self.assertEqual(exprs.read('y = (a +\n b)')['inputs'],['a','b'])  # inside parentheses a line break does not end it
 def test_not_inputs(self):
  r=exprs.read("y = $signed(a) > 8'sd3 ? 4'hF : f(b) // note\n/* c */",['f'])
  self.assertEqual(r['inputs'],['a','b']);self.assertEqual(r['calls'],{'f'});self.assertEqual(r['errors'],[])
 def test_outputs_read_outputs(self):
  r=exprs.read('x = a\ny = x & b');self.assertEqual(r['inputs'],['a','b']);self.assertEqual(r['errors'],[])
 def test_errors(self):
  for t,want in (('y == a','not an assignment'),('y = ','expression is missing'),('y = a\ny = b','assigned twice'),('y[3:1] = a','left side'),('y = foo(a)','no function foo'),
                 ('y = z\nz = y','depends on itself'),('',"no assignment"),('wire = a','keyword'),('y[64:0] = a','1 to 64')):
   self.assertTrue(any(want in e for e in exprs.read(t)['errors']),(t,exprs.read(t)['errors']))
 def test_function_names_and_needed(self):
  g="function g(input v); g = ~v; endfunction";h="function automatic [7:0] h(input [7:0] v); h = {inc(v[3:0]), 4'd0}; endfunction"
  self.assertEqual(exprs.function_names(INC+'\n'+g),['inc','g'])
  self.assertEqual(exprs.needed({'h'},[INC,g,h]),[INC,h])  # h calls inc; g is not used
 def test_module_text(self):
  m=exprs.meta('top__u_e','y[3:0] = inc(a) ^ b',[INC])
  self.assertEqual(m['derived'],{'W_a':'a','W_b':'b'})
  self.assertEqual(exprs.module_text(m),"module top__u_e #(parameter integer W_a = 1, parameter integer W_b = 1) (\n  input wire [W_a-1:0] a,\n  input wire [W_b-1:0] b,\n  output wire [3:0] y\n);\n"
   "  function [3:0] inc(input [3:0] v);\n    inc = v + 4'd1;\n  endfunction\n  assign y = inc(a) ^ b;\nendmodule\n")

class Design(unittest.TestCase):
 def test_valid(self):self.assertEqual(ir.validate(design('y[3:0] = a ^ b'))[0],[])
 def test_widths_follow_the_wires(self):
  self.assertEqual(ir.validate(design('y = a ^ b'))[0],['Width mismatch u_e.y -> top.y'])
  self.assertEqual(ir.validate(design('y[3:0] = a',ins=(('a',2),)))[0],[])  # Verilog widens a; Icarus may warn, LogicQuill does not
 def test_errors_of_the_text(self):self.assertIn('u_e: y: no function f on this page',ir.validate(design('y[3:0] = f(a) ^ b'))[0])
 def test_loop_through_a_box(self):
  d={'ports':[],'instances':[box('u_e','y = a'),{'name':'g','module':'inv','parameters':{},'x':0,'y':0}],'nets':[net('n1','u_e.y','g.a'),net('n2','g.y','u_e.a')]}
  self.assertEqual([e for e in ir.validate(d)[0] if 'loop' in e],['Combinational loop: g.y -> u_e.a -> u_e.y -> g.a -> g.y'])
 def test_rtl_has_the_text(self):
  t=rtl.generate(design('y[3:0] = inc(a) ^ b',functions=[INC]))
  self.assertIn('  assign y = inc(a) ^ b;',t);self.assertIn('top__u_e #(.W_a(4), .W_b(4)) u_e (.a(n_a), .b(n_b), .y(o_y));',t);self.assertTrue(t.index('module top__u_e')<t.index('module top ('))
 def test_box_on_a_page_module(self):
  sub={'ports':[port('a','input',4),port('y','output',4)],'instances':[box('u_e','y[3:0] = inc(a)','part_x')],'nets':[net('n','top.a','u_e.a'),net('o','u_e.y','top.y')],'functions':[INC]}
  d={'ports':[port('a','input',4),port('y','output',4)],'instances':[{'name':'s','module':'part_x','parameters':{},'x':0,'y':0},box('u_e','y[3:0] = a')],
     'nets':[net('n','top.a','s.a'),net('m','s.y','u_e.a'),net('o','u_e.y','top.y')],'modules':{'part_x':sub}}
  self.assertEqual(ir.validate(d)[0],[]);t=rtl.generate(d)
  self.assertIn('module part_x__u_e',t);self.assertIn('module top__u_e',t);self.assertEqual(t.count('function [3:0] inc'),1)  # only the box that calls it
 @unittest.skipUnless(ICARUS,'Icarus Verilog is needed')
 def test_simulated_on_icarus(self):
  d=design('y[3:0] = inc(a) ^ b',functions=[INC]);d['ports'].insert(0,port('clk',role='clock'))
  r=run(d,{'cycles':3,'period':10,'patterns':{'a':[1,2,9],'b':[0,15,1]},'expect':{'y':[2,12,11]}})  # (1+1)^0, (2+1)^15, (9+1)^1
  self.assertEqual((r['expect']['checked'],r['expect']['failures']),(3,[]))
  y=next(w for w in r['waves'] if w['name']=='y');self.assertEqual([int(v,2) for _,v in y['events']],[2,12,11])
 @unittest.skipUnless(ICARUS,'Icarus Verilog is needed')
 def test_icarus_errors(self):
  d=design('y[3:0] = inc(a) +* b',functions=["function [3:0] inc(input [3:0] v);\n  inc = v + ;\nendfunction"])
  d['instances'].append(box('u_f','z = a +* 1'));d['nets'][0]['sinks'].append('u_f.a')
  self.assertEqual(verilog.part_errors(d),['function inc: syntax error (inc = v + ;)','u_f: syntax error (assign z = a +* 1;)'])
  self.assertEqual(verilog.part_errors({**design('y[3:0] = a'),'functions':['wire x;']}),['function box: no "function name ... endfunction" in it'])

class Drawing(unittest.TestCase):
 def drawing(self):return D.export(design('y[3:0] = inc(a) ^ b',functions=[INC]))
 def test_round_trip(self):
  d=D.load(self.drawing(),0);self.assertEqual(d['instances'][0]['expr'],'y[3:0] = inc(a) ^ b');self.assertEqual(d['functions'],[INC])
  self.assertEqual(rtl.generate(d),rtl.generate(design('y[3:0] = inc(a) ^ b',functions=[INC])))
  c=D.check(self.drawing(),0);self.assertEqual((c['errors'],c['warnings']),([],[]))
 def test_box_is_drawn_with_its_text(self):
  r=D.root(self.drawing(),0);o=next(o for o in r if o.get('rtl_kind')=='instance')
  self.assertEqual((o.get('rtl_module'),o.get('label')),('expr','y[3:0] = inc(a) ^ b'));self.assertIn('fontFamily=Courier New',o.find('mxCell').get('style'))
  self.assertEqual(sorted(q.get('rtl_pin') for q in r if q.get('rtl_kind')=='pin'),['a','b','y'])
 def test_new_text_asks_for_sync_and_sync_makes_pins(self):
  s=text_of(self.drawing(),'u_e','y[3:0] = inc(a) ^ b ^ c\nz = a[0]');c=D.check(s,0)
  self.assertEqual(c['warnings'],['外観更新で反映: u_e（式と入出力のピンが合っていません）']);self.assertEqual(c['errors'],['Unconnected u_e.c'])
  r=D.sync(s,0);self.assertEqual(r['count'],1);self.assertEqual(D.check(r['text'],0)['warnings'],[])
  self.assertEqual(sorted(q.get('rtl_pin') for q in D.root(r['text'],0) if q.get('rtl_kind')=='pin'),['a','b','c','y','z'])
  r2=D.sync(text_of(r['text'],'u_e','y[3:0] = a'),0);self.assertEqual(r2['removed'],['u_e.b','u_e.c','u_e.z'])  # their wires go too
  self.assertEqual(D.check(r2['text'],0)['errors'],[])
 def test_a_page_named_expr_is_not_taken(self):
  s=self.drawing();f=E.fromstring(s);E.SubElement(f,'diagram',name='expr',id='x').append(E.fromstring('<mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel>'))
  self.assertNotIn('modules',D.load(E.tostring(f,encoding='unicode'),0))
 def test_palette(self):
  e=D.library_entries();k=[x['title'] for x in e].index('式');e=e[:k+2];self.assertEqual([x['title'] for x in e[-2:]],['式','関数'])  # the state machine entries follow (v1.13.0)
  self.assertIn('rtl_module="expr"',e[-2]['xml']);self.assertIn('rtl_kind="function"',e[-1]['xml'])

class AI(unittest.TestCase):
 def test_read(self):
  s=D.export(design('y[3:0] = inc(a) ^ b',functions=[INC]));r=assist.drawn(s,0)
  self.assertEqual(r['parts'],[{'name':'u_e','module':'expr','expr':'y[3:0] = inc(a) ^ b'}]);self.assertEqual(r['functions'],[INC]);self.assertIsNone(r['sketch'])
 def test_pins_of_a_box_can_be_wired(self):
  from adapters import edit
  s=text_of(D.export(design('y[3:0] = a',ins=(('a',4),))),'u_e','y[3:0] = a ^ b');s=D.sync(s,0)['text']
  lib,_=edit.parts_for(s,0);self.assertEqual([p['name'] for p in lib['top__u_e']['ports']],['a','b','y'])

if __name__=='__main__':unittest.main()
