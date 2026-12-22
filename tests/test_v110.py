"""v1.1.0 project parts: parts/<name>/ with the same files as components/<name>/."""
import unittest,json,re,shutil,tempfile,threading,urllib.request,urllib.error
from pathlib import Path
from http.server import ThreadingHTTPServer
import server
from core import parts
from core.ir import ROOT,components,library,validate,width_of
from adapters import drawio,rtl,verilog
from simulation.run import run
ICARUS=unittest.skipUnless(shutil.which('iverilog'),'iverilog not installed')

ALU='''// my_alu: registered add / subtract
module my_alu #(parameter WIDTH=4) (
  input  wire clk, rst_n,
  input  wire [WIDTH-1:0] a, b,
  input  wire sub,
  output reg  [WIDTH:0] y
);
  wire [WIDTH:0] s; addsub #(.WIDTH(WIDTH)) u(.a(a),.b(b),.sub(sub),.y(s));
  always @(posedge clk or negedge rst_n) if(!rst_n) y<=0; else y<=s;
endmodule
'''
ADDSUB='module addsub #(parameter WIDTH=1)(input [WIDTH-1:0] a,b,input sub,output [WIDTH:0] y); assign y=sub?{1\'b0,a}-{1\'b0,b}:a+b; endmodule\n'
def port(n,d='input',w=1,**k):return {'name':n,'direction':d,'width':w,**k}
JSON={'label':'ALU','description':'add / subtract','parameters':{'WIDTH':4},'ports':[port('clk',role='clock'),port('rst_n',role='reset',active='low'),port('a',w='WIDTH'),port('b',w='WIDTH'),port('sub'),port('y','output','WIDTH+1')]}

def make(folder,name='my_alu',sv=ALU,meta=JSON,extra=None):
 d=Path(folder)/name;d.mkdir(parents=True,exist_ok=True);(d/(name+'.sv')).write_text(sv,encoding='utf-8')
 if meta is not None:(d/'component.json').write_text(json.dumps(meta),encoding='utf-8')
 for n,t in (extra if extra is not None else {'addsub.sv':ADDSUB} if sv==ALU else {}).items():(d/n).write_text(t,encoding='utf-8')
 return d
def design():
 """Two ALUs of different widths; clock and reset implicit."""
 P=lambda n,d,w,y,**k:{'name':n,'direction':d,'width':w,'x':0,'y':y,**k};I=lambda n,y,**p:{'name':n,'module':'my_alu','parameters':p,'x':300,'y':y}
 nets=[('top.a4','u4.a'),('top.b4','u4.b'),('top.sub','u4.sub','u9.sub'),('top.a9','u9.a'),('top.b9','u9.b'),('u4.y','top.y4'),('u9.y','top.y9')]
 return {'version':1,'ports':[P('clk','input',1,0,role='clock'),P('rst_n','input',1,40,role='reset'),P('a4','input',4,80),P('b4','input',4,120),P('sub','input',1,160),P('a9','input',9,200),P('b9','input',9,240),P('y4','output',5,80),P('y9','output',10,200)],
  'instances':[I('u4',80),I('u9',300,WIDTH=9)],'nets':[{'name':f'n{k}','driver':n[0],'sinks':list(n[1:])} for k,n in enumerate(nets)]}

class Case(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name)/'parts';self.dir.mkdir()

class Describe(Case):
 def problem(self,name='my_alu',**change):
  shutil.rmtree(self.dir);make(self.dir,name,meta={**JSON,**change});good,bad=parts.scan(self.dir);self.assertFalse(good,change);return bad[name]
 def test_same_format_as_components(self):
  """Every standard part, copied under another name, is a valid project part that agrees with its RTL; the
  draft written from its .sv has the same ports, widths, roles and parameters as the hand-written file."""
  for n,m in components().items():
   d=self.dir/('my_'+n);shutil.copytree(ROOT/'components'/n,d);(d/(n+'.sv')).rename(d/f'my_{n}.sv');f=d/f'my_{n}.sv';f.write_text(re.sub(rf'\bmodule\s+{n}\b',f'module my_{n}',f.read_text(encoding='utf-8')),encoding='utf-8')
   (d/'component.json').write_text(json.dumps({**m,'module':'my_'+n}),encoding='utf-8')
  good,bad=parts.scan(self.dir);self.assertEqual(bad,{});self.assertEqual(len(good),len(components()))
  if not shutil.which('iverilog'):return
  for n,m in good.items():
   with self.subTest(n):
    self.assertEqual(verilog.mismatch(m),[]);f=self.dir/n/'component.json';f.unlink();verilog.draft(self.dir/n);q=json.loads(f.read_text(encoding='utf-8'))
    key=lambda x:[(p['name'],p['direction'],p['width'],p.get('role'),p.get('active')) for p in x['ports']]
    self.assertEqual(key(q),key(m));self.assertEqual(q['parameters'],m['parameters'])
 def test_defaults(self):
  make(self.dir,meta={'ports':[port('a')]});m=parts.scan(self.dir)[0]['my_alu'];self.assertEqual((m['label'],m['qualifier'],m['symbol'],m['ports'][0]['role']),('my_alu','my_alu','block','data'))
 def test_problems_are_explained(self):
  for text,change in (('module は',{'module':'x'}),('ports が',{'ports':[]}),('direction',{'ports':[port('a','inout')]}),('重複',{'ports':[port('a'),port('a')]}),('width',{'ports':[port('a',w='N')]}),('width',{'ports':[port('a',w=65)]}),
    ('role',{'ports':[port('a',role='clk')]}),('1 ビット',{'ports':[port('a',w=2,role='clock')]}),('parameters',{'parameters':{'WIDTH':'4'}}),('symbol',{'symbol':'round'}),('制約',{'constraints':['WIDTH<3']}),('読めません',{'constraints':['WIDTH?']}),('pin_labels',{'pin_labels':{'zz':'Z'}}),('derived',{'derived':{'WIDTH':'y'}}),('palette',{'palette':[{'title':'x'}]})):
   with self.subTest(change):self.assertIn(text,self.problem(**change))
  self.assertIn('標準の部品',self.problem('dff'));self.assertIn('予約',self.problem('top'));self.assertIn('識別子',self.problem('a-b'))
 def test_missing_files(self):
  d=make(self.dir,meta=None);self.assertIn('component.json がありません',parts.scan(self.dir)[1]['my_alu'])
  (d/'component.json').write_text('{',encoding='utf-8');self.assertIn('JSON として不正',parts.scan(self.dir)[1]['my_alu'])
  (d/'component.json').write_text(json.dumps(JSON),encoding='utf-8');(d/'my_alu.v').write_text(ALU,encoding='utf-8');self.assertIn('両方',parts.scan(self.dir)[1]['my_alu'])
  (d/'my_alu.v').unlink();(d/'my_alu.sv').unlink();self.assertIn('my_alu.sv がありません',parts.scan(self.dir)[1]['my_alu'])
  (self.dir/'loose.sv').write_text('',encoding='utf-8');self.assertIn('parts/loose/',parts.scan(self.dir)[1]['loose.sv']);self.assertEqual(parts.scan(self.dir/'none'),({},{}))
 def test_only_inside_the_project(self):
  make(self.dir)
  with parts.use(self.dir):self.assertIn('my_alu',library());self.assertNotIn('my_alu',components())
  self.assertNotIn('my_alu',library())

class Design(Case):
 def test_drawing(self):
  d=design();make(self.dir)
  with parts.use(self.dir):
   self.assertEqual(validate(d)[0],[]);s=drawio.export(d);self.assertEqual(drawio.load(s),d);self.assertEqual(drawio.check(s,0)['errors'],[])
   self.assertFalse([w for w in drawio.check(s,0)['warnings'] if '外観更新' in w or '要整理' in w]);self.assertEqual(drawio.load(drawio.insert(s,0,'my_alu'))['instances'][-1]['module'],'my_alu')
   bad=design();bad['instances'][0]['parameters']={'DEPTH':1};self.assertIn('Invalid parameters u4: my_alu has no DEPTH (it has WIDTH)',validate(bad)[0]);drawio.load(drawio.export(bad))
  # Without the part the drawing still loads; only the part itself is reported, not each of its wires.
  with parts.use(self.dir/'elsewhere'):
   self.assertEqual(drawio.load(s),d);e=drawio.check(s,0)['errors'];self.assertEqual(len(e),2);self.assertTrue(all('parts/my_alu/' in x for x in e),e);drawio.tidy(s,0)
  (self.dir/'my_alu'/'component.json').write_text('{',encoding='utf-8')
  with parts.use(self.dir):self.assertIn('JSON として不正',validate(d)[0][0])
 def test_changed_ports_are_updated_in_the_drawing(self):
  d=design();make(self.dir)
  with parts.use(self.dir):s=drawio.export(d)
  make(self.dir,meta={**JSON,'ports':[p for p in JSON['ports'] if p['name']!='sub']+[port('mode',w=2)]})
  with parts.use(self.dir):
   self.assertTrue(any('外観更新で反映: u4（部品 my_alu' in w for w in drawio.check(s,0)['warnings']))
   r=drawio.sync(s,0);self.assertEqual((r['count'],r['removed']),(2,['u4.sub','u9.sub']));self.assertIn('Unconnected u4.mode',drawio.check(r['text'],0)['errors']);self.assertEqual(drawio.sync(r['text'],0)['count'],0)
 def test_without_icarus(self):
  from unittest import mock
  make(self.dir)
  with parts.use(self.dir),mock.patch('shutil.which',return_value=None):
   self.assertEqual(verilog.part_errors(design()),[]);self.assertIn('my_alu',server.generate(design())['text']);self.assertIn('iverilog',server.project_parts(self.dir)['parts'][0]['error'])
 def test_symbol(self):
  from adapters import symbols
  make(self.dir)
  with parts.use(self.dir):
   s=drawio.export(design());sym=drawio.symbol_design('my_alu');self.assertTrue(symbols.register('my_alu',sym)['saved']);self.assertTrue((self.dir/'my_alu'/'symbol.xml').exists());self.assertFalse((ROOT/'components'/'my_alu').exists())
   self.assertEqual(drawio.sync(s,0)['count'],2)
  make(self.dir,meta={**JSON,'ports':JSON['ports']+[port('z')]})  # symbol.xml lacks the new port: the generated block is used
  with parts.use(self.dir):self.assertIn('z',[p['pin'] for p in symbols.spec_for(library()['my_alu'],'my_alu')['pins']])

@ICARUS
class Icarus(Case):
 def test_two_widths(self):
  """Implicit clock/reset, a helper module in its own file, two parameter sets; against a Python model."""
  d=design();make(self.dir);pat={'a4':[3,15,7,0,9],'b4':[4,15,9,1,9],'sub':[0,0,1,1,0],'a9':[500,511,1,0,300],'b9':[11,511,2,1,300]}
  with parts.use(self.dir):
   self.assertEqual(verilog.part_errors(d),[]);r=run(drawio.load(drawio.export(d)),{'cycles':5,'period':10,'patterns':pat});self.assertIn('my_alu #(.WIDTH(9)) u9',rtl.generate(d))
  sig={w['name']:w for w in r['waves']}
  def at(n,t):return int([v for et,v in sig[n]['events'] if et<=t][-1],2)
  for out,a,b,w in (('y4','a4','b4',5),('y9','a9','b9',10)):
   got=[at(out,(10*k+8)*1000) for k in range(5)];want=[0]+[((pat[a][k]-pat[b][k]) if pat['sub'][k] else pat[a][k]+pat[b][k])%2**w for k in range(1,5)];self.assertEqual(got,want,out)
 def test_json_and_rtl_disagree(self):
  for text,ports in (('幅が違います（JSON: 4、.sv: 5）',[*JSON['ports'][:-1],port('y','output','WIDTH')]),('向きが違います',[*JSON['ports'][:-2],port('sub','output'),JSON['ports'][-1]]),('ポート sub が component.json にありません',[p for p in JSON['ports'] if p['name']!='sub']),('ポート q が .sv にありません',JSON['ports']+[port('q')])):
   make(self.dir,meta={**JSON,'ports':ports});self.assertIn(text,' '.join(verilog.mismatch(parts.scan(self.dir)[0]['my_alu'])))
  # A width that agrees only for the default parameters is found where another value is used.
  make(self.dir,meta={**JSON,'ports':[*JSON['ports'][:-1],port('y','output',5)]});d=design();d['ports'][-1]['width']=5
  with parts.use(self.dir):
   self.assertEqual(validate(d)[0],[]);self.assertEqual(verilog.part_errors(d),['部品 my_alu: ポート y の幅が違います（JSON: 5、.sv: 10）'])
   with self.assertRaisesRegex(ValueError,'幅が違います'):run(d,{'cycles':2})
 def test_changes_are_noticed(self):
  d=make(self.dir);m=parts.scan(self.dir)[0]['my_alu'];self.assertEqual(verilog.mismatch(m),[])
  (d/'my_alu.sv').write_text(ALU.replace('input  wire sub,','input wire sub; oops'),encoding='utf-8');e=verilog.mismatch(m);self.assertIn('my_alu.sv:5: syntax error',e[0]);self.assertNotIn(str(self.dir),e[0])
  (d/'my_alu.sv').write_text(ALU,encoding='utf-8');self.assertEqual(verilog.mismatch(m),[]);(d/'addsub.sv').unlink();self.assertIn('addsub',verilog.mismatch(m)[0])
 def test_uses_other_parts_components_and_data_files(self):
  make(self.dir,'rom','module rom(input clk,input [1:0] a,output [3:0] q);\nreg [3:0] m[0:3]; initial $readmemh("rom.hex",m);\n`include "w.svh"\nwire [3:0] t; inv2 i(.a(m[a]),.y(t)); dff #(.WIDTH(4)) f(.clk(clk),.rst_n(1\'b1),.d(t),.q(q));\nendmodule',{'ports':[port('clk',role='clock'),port('a',w=2),port('q','output',4)]},{'rom.hex':'1 2 4 8','w.svh':'wire unused;'})
  make(self.dir,'inv2','module inv2(input [3:0] a,output [3:0] y); assign y=~a; endmodule',{'ports':[port('a',w=4),port('y','output',4)]})
  d={'version':1,'ports':[{**port('clk',role='clock'),'x':0,'y':0},{**port('a',w=2),'x':0,'y':40},{**port('q','output',4),'x':0,'y':0}],'instances':[{'name':'u','module':'rom','parameters':{},'x':0,'y':0}],'nets':[{'name':'n','driver':'top.a','sinks':['u.a']},{'name':'m','driver':'u.q','sinks':['top.q']}]}
  with parts.use(self.dir):r=run(d,{'cycles':4,'patterns':{'a':[0,1,2,3]}})
  q=next(w for w in r['waves'] if w['name']=='q')['events'];self.assertEqual([int(v,2) for _,v in q if 'x' not in v],[14,13,11,7])
 def test_draft(self):
  make(self.dir,'t','module t #(parameter W=4,parameter A=2,parameter real R=1.5,parameter D=8)(input i_clk,clk_en,nrst,input [W+A-1:0] s,input [$clog2(D)-1:0] k,input [W-1:0] a,output [W:0] y); endmodule',None);r=verilog.draft(self.dir/'t');m=json.loads(Path(r['path']).read_text(encoding='utf-8'));p={x['name']:x for x in m['ports']}
  self.assertEqual(m['parameters'],{'W':4,'A':2,'D':8});self.assertEqual([p[n]['width'] for n in ('s','k','a','y')],['W+A',3,'W','W+1'])
  self.assertEqual((p['i_clk']['role'],p['clk_en']['role'],p['nrst']['role'],p['nrst']['active']),('clock','data','reset','low'));self.assertTrue(any('R は整数ではない' in n for n in r['notes']) and any('ポート k' in n for n in r['notes']),r['notes'])
  with self.assertRaisesRegex(ValueError,'既にあります'):verilog.draft(self.dir/'t')
  self.assertEqual(list(parts.scan(self.dir)[0]),['t'])
  make(self.dir,'io','module io(inout a); endmodule',None)
  with self.assertRaisesRegex(ValueError,'inout'):verilog.draft(self.dir/'io')
  self.assertFalse((self.dir/'io'/'component.json').exists())
 def test_endless_part_is_stopped(self):
  from unittest import mock;import subprocess
  real=subprocess.run
  def fake(cmd,**k):
   if cmd[0]=='vvp':raise subprocess.TimeoutExpired(cmd,15)
   return real(cmd,**k)
  make(self.dir)
  with parts.use(self.dir),mock.patch('subprocess.run',fake),self.assertRaisesRegex(ValueError,'止めました'):run(design(),{'cycles':2})

class Api(unittest.TestCase):
 def test_parts_follow_the_drawing(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);top=Path(t.name)
  h=type('H',(server.Handler,),{'projects_dir':top,'log_message':lambda *a:None});s=ThreadingHTTPServer(('127.0.0.1',0),h);threading.Thread(target=s.serve_forever,daemon=True).start();self.addCleanup(s.server_close);self.addCleanup(s.shutdown)
  def call(path,body):
   try:
    with urllib.request.urlopen(f'http://127.0.0.1:{s.server_address[1]}/api/{path}',json.dumps(body).encode()) as r:return json.loads(r.read())
   except urllib.error.HTTPError as e:return json.loads(e.read())
  make(top/'cpu'/'parts');x=drawio.export(json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8')))
  at=lambda n:str(top/(n+'.drawio'))
  for n in ('cpu/main','cpu/test','other/main','flat'):self.assertIn('revision',call('save-drawing',{'path':at(n),'text':x}))
  names=lambda n:[p['name'] for p in call('parts',{'file':at(n)})['parts']]
  self.assertEqual((names('cpu/main'),names('cpu/test'),names('other/main'),names('flat')),(['my_alu'],['my_alu'],[],[]));self.assertEqual(call('parts',{}),{'dir':None,'parts':[]})
  self.assertEqual([i['module'] for i in drawio.load(call('insert',{'file':at('cpu/main'),'text':x,'page':0,'module':'my_alu'})['text'])['instances']][-1],'my_alu');self.assertIn('error',call('insert',{'file':at('other/main'),'text':x,'page':0,'module':'my_alu'}))
  self.assertIn('error',call('part-draft',{'file':at('cpu/main'),'name':'../x'}))
