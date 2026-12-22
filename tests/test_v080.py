"""v0.8.0: ANSI (IEEE Std 91) schematic conventions - stub pins, pins named inside the body, clock at the
bottom-most left slot with the dynamic-input triangle, inversion bubbles, gate shapes, port flags,
net names at the driver, bus marks, junction dots, mirrored parts, parameter lines; new gate components."""
import unittest,json,shutil,subprocess,tempfile,itertools,xml.etree.ElementTree as E
from pathlib import Path
from core.ir import ROOT,library,validate
from adapters import drawio,symbols

def demo():return json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
def ripple():return json.loads((ROOT/'examples/ripple.json').read_text(encoding='utf-8'))
def objs(x):return list(drawio.root(x))
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def style(x,id):return obj(x,id).find('mxCell').get('style')
def kids(x,parent,kind=None):return [o for o in objs(x) if o.find('mxCell') is not None and o.find('mxCell').get('parent')==parent and (kind is None or o.get('rtl_kind')==kind)]
def edit(x,fn):
 f=E.fromstring(x);fn(f.find('diagram/mxGraphModel/root'));return E.tostring(f,encoding='unicode')
GATES={'and2':('and',0,lambda a,b:a&b),'or2':('or',0,lambda a,b:a|b),'xor2':('xor',0,lambda a,b:a^b),
       'nand2':('and',1,lambda a,b:1-(a&b)),'nor2':('or',1,lambda a,b:1-(a|b)),'xnor2':('xor',1,lambda a,b:1-(a^b))}

class Symbols(unittest.TestCase):
 def test_pins_are_stubs_with_tips_on_grid(self):
  for m,meta in library().items():
   for mirror in (False,True):
    x=drawio.export({'ports':[],'instances':[{'name':'u','module':m,'parameters':{},'x':100,'y':100,**({'mirror':True} if mirror else {})}],'nets':[]})
    pins=kids(x,'u','pin');self.assertEqual(sorted(p.get('rtl_pin') for p in pins),sorted(p['name'] for p in meta['ports']))
    for p in pins:
     c=p.find('mxCell');g=c.find('mxGeometry');st=c.get('style')
     self.assertIn('shape=line',st,(m,p.get('rtl_pin')));self.assertNotIn('ellipse',st)
     tx,ty=drawio.drawn_tip(p);   # as draw.io draws it (v0.9.4)
     x0=100+float(g.get('x'))+tx*float(g.get('width'));y0=100+float(g.get('y'))+ty*float(g.get('height'))
     self.assertEqual((x0%10,y0%10),(0,0),(m,mirror,p.get('rtl_pin'),x0,y0))
 def test_sides_clock_bottom_most_left_reset_bottom(self):
  for m in ('dff','counter'):
   x=drawio.export({'ports':[],'instances':[{'name':'u','module':m,'parameters':{},'x':0,'y':0}],'nets':[]})
   g=lambda p:obj(x,'u.'+p).find('mxCell/mxGeometry');h=float(obj(x,'u').find('mxCell/mxGeometry').get('height'))
   self.assertEqual(drawio.side_of(obj(x,'u.clk')),'L');self.assertEqual(float(g('clk').get('y'))+5,h-20)
   self.assertTrue(all(float(g(p).get('y'))<float(g('clk').get('y')) for p in ('d','en') if obj(x,'u.'+p) is not None))
   self.assertEqual(drawio.side_of(obj(x,'u.rst_n')),'B');self.assertEqual(drawio.side_of(obj(x,'u.q')),'R')
   self.assertEqual(obj(x,'u.rst_n').get('label'),'R');self.assertEqual(obj(x,'u.clk').get('label'),'C')
   decor={(o.get('rtl_decor'),o.get('rtl_for_pin')) for o in kids(x,'u','decor')}
   self.assertIn(('dyn','clk'),decor);self.assertIn(('neg','rst_n'),decor);self.assertIn(('name',None),decor)
 def test_gate_shapes_and_not_and_mux(self):
  for m,(op,neg,_) in GATES.items():
   st=style(drawio.symbol_design(m),'u_'+m);self.assertIn('shape=mxgraph.electrical.logic_gates.logic_gate',st);self.assertIn(f'operation={op};',st);self.assertIn(f'negating={neg};',st)
  x=drawio.symbol_design('inv');self.assertIn('shape=triangle',style(x,'u_inv'));self.assertTrue(any(o.get('rtl_decor')=='bubble' for o in kids(x,'u_inv','decor')))
  x=drawio.symbol_design('mux');self.assertIn('trapezoid',style(x,'u_mux'));self.assertEqual(drawio.side_of(obj(x,'u_mux.sel')),'B')
  self.assertEqual([obj(x,'u_mux.'+p).get('label') for p in ('a','b','q')],['0','1',''])
 def test_name_and_parameter_lines(self):
  x=drawio.export(demo())
  name=[o for o in kids(x,'u_cnt','decor') if o.get('rtl_decor')=='name'][0];self.assertEqual((name.get('label'),name.get('placeholders')),('%rtl_instance%','1'))
  params=lambda x,i:[o.get('label') for o in kids(x,i,'decor') if o.get('rtl_decor')=='params']
  self.assertEqual(params(x,'u_ff'),[]);self.assertEqual(params(x,'u_cnt'),[])  # defaults are not shown
  self.assertEqual(params(x,'u_cmp'),['VALUE=3']);self.assertEqual(obj(x,'u_cmp.hit').get('label'),'A=3')  # VALUE defines what it does
  y=edit(x,lambda r:(r.find("object[@id='u_cnt']").set('param_WIDTH','8'),r.find("object[@id='u_cmp']").set('param_VALUE','5')))
  out=drawio.tidy(y,0);self.assertEqual(params(out['text'],'u_cnt'),['WIDTH=8']);self.assertEqual(params(out['text'],'u_cmp'),['VALUE=5'])
  self.assertEqual(obj(out['text'],'u_cmp.hit').get('label'),'A=5');self.assertEqual(drawio.tidy(out['text'],0)['count'],0)
 def test_mirror(self):
  x=drawio.export(ripple());self.assertEqual(drawio.load(x),ripple())
  self.assertEqual(obj(x,'u_inv0').get('rtl_mirror'),'1');self.assertIn('direction=west',style(x,'u_inv0'))
  self.assertEqual(drawio.side_of(obj(x,'u_inv0.a')),'R');self.assertEqual(drawio.side_of(obj(x,'u_inv0.y')),'L')
  # Toggling rtl_mirror is an appearance change: Check asks for 外観更新, which redraws without changing the IR.
  y=edit(x,lambda r:r.find("object[@id='u_inv0']").attrib.pop('rtl_mirror'))
  self.assertTrue(any('外観更新で反映: u_inv0' in w for w in drawio.check(y,0)['warnings']))
  out=drawio.sync(y,0);self.assertEqual(out['count'],1);self.assertEqual(drawio.side_of(obj(out['text'],'u_inv0.a')),'L')
  self.assertIn('direction=east',style(out['text'],'u_inv0'));self.assertIn('exitX=1;',style(out['text'],'edge_nd0_0'))
  self.assertEqual(drawio.load(out['text']),drawio.load(drawio.list_all_params(y)))
 def test_mirror_style(self):
  self.assertEqual(symbols.mirror_style('shape=line;points=[[0,0.5,0,0,0]];labelPosition=right;align=left;spacingLeft=3;'),'shape=line;points=[[1,0.5,0,0,0]];labelPosition=left;align=right;spacingRight=3;')
  self.assertIn('flipH=1',symbols.mirror_style('shape=trapezoid;',body=True));self.assertIn('direction=west',symbols.mirror_style('shape=triangle;direction=east;',body=True))

class Ports(unittest.TestCase):
 def test_flags(self):
  x=drawio.export(demo())
  for p,pts in (('clk','[[1,0.5,0,0,0]]'),('out','[[0,0.5,0,0,0]]')):
   st=style(x,'top.'+p);self.assertIn('shape=mxgraph.arrows2.arrow',st);self.assertIn('direction=east',st);self.assertIn('points='+pts,st)
  self.assertEqual(drawio.port_label({'name':'d','width':8}),'d[7:0]');self.assertEqual(drawio.port_label({'name':'d','width':1}),'d')
  y=edit(x,lambda r:r.find("object[@id='top.en']").set('rtl_width','4'))
  self.assertEqual(obj(drawio.tidy(y,0)['text'],'top.en').get('label'),'en[3:0]')

class Wires(unittest.TestCase):
 def test_wire_ends_are_pin_tips(self):
  x=drawio.export(demo());st=style(x,'edge_count_0')
  for k in ('exitX=1;','exitY=0.5;','entryX=0;','entryY=0.5;','endArrow=none'):self.assertIn(k,st)
  y=edit(x,lambda r:drawio.set_style(r.find("object[@id='edge_count_0']/mxCell"),{'entryX':'0.6'}))  # dropped on the middle of the stub
  self.assertTrue(any('attached to the tip' in w for w in drawio.check(y,0)['warnings']))
  self.assertIn('entryX=0;',style(drawio.tidy(y,0)['text'],'edge_count_0'))
 def test_net_name_once_at_driver_above_wire(self):
  x=drawio.export(ripple())
  for n,count in (('s0',3),('nd0',1)):
   ws=[o for o in objs(x) if o.get('rtl_kind')=='net' and o.get('rtl_name')==n];self.assertEqual(len(ws),count)
   self.assertTrue(all(o.get('label')=='' for o in ws))  # never on the wire itself
   labels=[o for w in ws for o in kids(x,w.get('id'),'net_label')];self.assertEqual([l.get('label') for l in labels],[n])
   g=labels[0].find('mxCell/mxGeometry');self.assertEqual((g.get('x'),g.get('relative')),('-1','1'))  # at the driver end
  nd=[o for o in kids(x,'edge_nd0_0','net_label')][0];self.assertIn('align=right',nd.find('mxCell').get('style'))  # mirrored inverter drives leftwards
  self.assertEqual(drawio.tidy(x,0)['count'],0)
 def test_legacy_and_user_names(self):
  x=drawio.export(ripple())
  # v0.7 files: the name written on every branch; tidy keeps one label at the driver.
  def legacy(r):
   for o in list(r):
    if o.get('rtl_kind') in ('net_label','bus_mark'):r.remove(o)
    elif o.get('rtl_kind')=='net':o.set('label',o.get('rtl_name'))
  y=edit(x,legacy);self.assertEqual(drawio.load(y),drawio.load(x))
  out=drawio.tidy(y,0)['text'];self.assertEqual(sum(1 for o in objs(out) if o.get('rtl_kind')=='net_label'),len(ripple()['nets']))
  self.assertEqual(drawio.load(out),drawio.load(x))
  # A name typed on another branch conflicts: Check reports it, the first one is used.
  z=edit(x,lambda r:r.find("object[@id='edge_s0_1']").set('label','other'))
  self.assertTrue(any(w.startswith('ネット名の食い違い: s0, other') for w in drawio.check(z,0)['warnings']));self.assertIn('s0',[n['name'] for n in drawio.load(z)['nets']])
  # An unnamed user wire gets no visible name (auto names are not drawn).
  def unnamed(r):
   for o in list(r):
    if o.get('rtl_kind')=='net_label' and o.find('mxCell').get('parent')=='edge_nd0_0':r.remove(o)
   w=r.find("object[@id='edge_nd0_0']");w.attrib.pop('rtl_name')
  u=edit(x,unnamed);out=drawio.tidy(u,0)['text']
  self.assertEqual(kids(out,'edge_nd0_0','net_label'),[]);self.assertTrue(any(n['name'].startswith('net_') for n in drawio.load(out)['nets']))
 def test_bus_marks(self):
  x=drawio.export(demo())
  self.assertIn('strokeWidth=2',style(x,'edge_count_0'));self.assertNotIn('strokeWidth',style(x,'edge_hit_0'))
  marks=kids(x,'edge_count_0','bus_mark');self.assertEqual(sorted(m.get('rtl_part') for m in marks),['slash','width'])
  self.assertEqual([m.get('label') for m in marks if m.get('rtl_part')=='width'],['3'])
  y=edit(x,lambda r:r.find("object[@id='u_cnt']").set('param_WIDTH','4'))
  y=edit(y,lambda r:r.find("object[@id='u_cmp']").set('param_WIDTH','4'));out=drawio.tidy(y,0)['text']
  self.assertEqual([m.get('label') for m in kids(out,'edge_count_0','bus_mark') if m.get('rtl_part')=='width'],['4'])

class Junctions(unittest.TestCase):
 def routes(self,x):
  # Routes as draw.io draws them for ripple's s0 (q -> inverter above, port below, next clock right).
  return {'edge_s0_0':[[300,220],[330,220],[330,130],[320,130]],'edge_s0_1':[[300,220],[330,220],[330,330],[380,330]],
          'edge_s0_2':[[300,220],[340,220],[340,240],[500,240]]}
 def test_dots_from_routes(self):
  x=drawio.export(ripple());out=drawio.tidy(x,0,self.routes(x))
  dots=sorted((o.get('rtl_net'),o.find('mxCell/mxGeometry').get('x'),o.find('mxCell/mxGeometry').get('y')) for o in objs(out['text']) if o.get('rtl_kind')=='junction')
  self.assertEqual(dots,[('u_ff0.q','327','217')]);self.assertTrue(out['junctions'])
  j=[o for o in objs(out['text']) if o.get('rtl_kind')=='junction'][0];self.assertIn('fillColor='+drawio.style_value(obj(x,'edge_s0_0').find('mxCell'),'strokeColor'),j.find('mxCell').get('style'))
  self.assertEqual(drawio.tidy(out['text'],0,self.routes(x))['count'],0)
  self.assertEqual(drawio.tidy(out['text'],0)['count'],0)  # without routes dots are left alone
  self.assertEqual(drawio.load(out['text']),drawio.load(x))
  moved=dict(self.routes(x));moved['edge_s0_1']=[[300,220],[360,220],[360,330],[380,330]]
  # The port branch now runs on to x=360, so the clock branch at x=340 becomes a T as well.
  self.assertEqual(drawio.tidy(out['text'],0,moved)['changes'],['net u_ff0.q: junction dot at (340, 220)'])
  split={'edge_s0_0':[[300,220],[310,220],[310,130]],'edge_s0_1':[[300,220],[310,220],[310,330]],'edge_s0_2':[[300,220],[500,220]]}
  ch=drawio.junctions(drawio.root(out['text'],0),split);self.assertEqual(sorted(ch),['net u_ff0.q: junction dot at (310, 220)','net u_ff0.q: junction dot at (330, 220) removed'],ch)

class Components(unittest.TestCase):
 def test_library(self):
  lib=library();self.assertTrue(set(GATES)<=set(lib))
  self.assertEqual(len(drawio.library_entries()),sum(len(m.get('palette',[0])) for m in lib.values())+14)  # + input / output port, expression box, function box (v1.12.0), state, initial mark, default box (v1.13.0), frame (v1.14.0)
  for m in GATES:self.assertEqual(validate({'ports':[],'instances':[{'name':'u','module':m,'parameters':{},'x':0,'y':0}],'nets':[]})[0],['Unconnected u.a','Unconnected u.b'])
 @unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog not installed')
 def test_truth_tables(self):
  # Component unit tests: exhaustive 1-bit truth table and a 4-bit vector, run on the versioned RTL.
  cases={**{m:f for m,(_,_,f) in GATES.items()},'inv':None}
  for m,f in cases.items():
   with tempfile.TemporaryDirectory() as tmp:
    vecs=list(itertools.product((0,1),repeat=1 if f is None else 2));io='a' if f is None else 'a, b'
    tb=['module tb;',f'reg [3:0] a, b; wire [3:0] y4; wire y1;',
        f'{m} #(.WIDTH(1)) u1 (.a(a[0]),'+('' if f is None else '.b(b[0]),')+'.y(y1));',
        f'{m} #(.WIDTH(4)) u4 (.a(a),'+('' if f is None else '.b(b),')+'.y(y4));','initial begin']
    for v in vecs:tb.append(f'a=4\'d{v[0]};'+('' if f is None else f' b=4\'d{v[1]};')+' #1 $display("%b %b", y1, y4[0]);')
    tb+=['a=4\'b1100; b=4\'b1010; #1 $display("%b", y4);','end','endmodule']
    (Path(tmp)/'tb.sv').write_text('\n'.join(tb),encoding='utf-8')
    subprocess.run(['iverilog','-g2012','-o',tmp+'/sim',tmp+'/tb.sv',str(ROOT/'components'/m/(m+'.sv'))],check=True)
    out=subprocess.run(['vvp',tmp+'/sim'],capture_output=True,text=True,check=True).stdout.split('\n')
    for v,line in zip(vecs,out):
     want=1-v[0] if f is None else f(*v);self.assertEqual(line,f'{want} {want}',(m,v))
    a,b=0b1100,0b1010;want=(~a)&15 if f is None else int(''.join(str(f((a>>i)&1,(b>>i)&1)) for i in range(3,-1,-1)),2)
    self.assertEqual(out[len(vecs)],format(want,'04b'),m)

if __name__=='__main__':unittest.main()
