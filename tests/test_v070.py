"""v0.7.0: implicit clock/reset, clock triangles, clock-domain colors and labels stored in the file."""
import unittest,json,copy,shutil,tempfile,xml.etree.ElementTree as E
from pathlib import Path
from unittest.mock import patch
from core.ir import ROOT,validate,resolve
from core import clocks
from adapters import drawio,rtl,symbols

def demo():return json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
def ripple():return json.loads((ROOT/'examples/ripple.json').read_text(encoding='utf-8'))
def obj(x,id):return drawio.root(x).find(f"*[@id='{id}']")
def style(x,id):return obj(x,id).find('mxCell').get('style')
def dyn(x,inst,pin='clk'):return next(o for o in drawio.root(x) if o.get('rtl_kind')=='decor' and o.get('rtl_decor')=='dyn' and o.find('mxCell').get('parent')==inst and o.get('rtl_for_pin')==pin)
def clock_color(x,inst,pin='clk'):
 # v0.8.0: the clock pin is a stub (stroke) plus the dynamic-input triangle inside the body (fill).
 st=dyn(x,inst,pin).find('mxCell').get('style');stub=style(x,inst+'.'+pin)
 fill=drawio.style_value(dyn(x,inst,pin).find('mxCell'),'fillColor');assert ('strokeColor='+fill) in stub,(fill,stub);return fill
def tags_of(x):return {o.find('mxCell').get('parent')+'.'+o.get('rtl_for_pin'):o for o in drawio.root(x) if o.get('rtl_kind')=='domain_tag'}

class Implicit(unittest.TestCase):
 def test_demo_resolves_clock_and_reset(self):
  r,errors=resolve(demo());self.assertEqual(errors,[])
  nets={n['name']:n for n in r['nets']}
  self.assertEqual(nets['clk_net']['sinks'],['u_cnt.clk','u_ff.clk']);self.assertEqual(nets['clk_net']['implicit'],['u_cnt.clk','u_ff.clk'])
  self.assertEqual(nets['rst_n_net']['sinks'],['u_cnt.rst_n','u_ff.rst_n'])
  self.assertEqual(validate(demo())[0],[])
  self.assertIn('counter #(.WIDTH(3), .MAX(0)) u_cnt (.clk(clk_net), .rst_n(rst_n_net)',rtl.generate(demo()))
 def test_explicit_wire_wins(self):
  r,errors=resolve(ripple());self.assertEqual(errors,[])
  nets={n['name']:n for n in r['nets']}
  self.assertEqual(nets['clk_net']['sinks'],['u_ff0.clk'])
  self.assertIn('u_ff1.clk',nets['s0']['sinks']);self.assertNotIn('implicit',nets['s0'])
  self.assertEqual(validate(ripple())[0],[])
 def test_joins_existing_clock_net(self):
  d=demo();d['nets'].append({'name':'clock_net','driver':'top.clk','sinks':['u_cnt.clk']})
  nets={n['name']:n for n in resolve(d)[0]['nets']}
  self.assertEqual(nets['clock_net']['sinks'],['u_cnt.clk','u_ff.clk']);self.assertEqual(nets['clock_net']['implicit'],['u_ff.clk']);self.assertNotIn('clk_net',nets)
 def test_none_ambiguous_named_missing(self):
  d=demo();d['instances'][0]['clock']='none';self.assertIn('Unconnected u_cnt.clk',validate(d)[0])
  d=demo();d['ports'].append({'name':'clk2','direction':'input','width':1,'role':'clock','x':0,'y':0})
  self.assertTrue(any('several clock ports' in e for e in validate(d)[0]))
  d['instances'][0]['clock']='clk';d['instances'][2]['clock']='clk2';errors,_=validate(d)
  self.assertFalse(any('clock' in e for e in errors),errors)
  self.assertEqual({n['driver'] for n in resolve(d)[0]['nets'] if 'implicit' in n and 'u_ff.clk' in n['sinks']},{'top.clk2'})
  d=demo();d['instances'][0]['clock']='nosuch';self.assertTrue(any('source port nosuch not found' in e for e in validate(d)[0]))
  d=demo();del d['ports'][0]['role'];self.assertTrue(any('no top input port with role clock' in e for e in validate(d)[0]))
 def test_reset_polarity(self):
  d=demo();d['ports'][1]['active']='high';errors=validate(d)[0]
  self.assertTrue(any('reset polarity mismatch' in e for e in errors),errors);self.assertFalse(any(e.startswith('Unconnected u_cnt.rst_n') for e in errors))

class Drawing(unittest.TestCase):
 def test_roundtrip_and_attributes(self):
  for d in (demo(),ripple()):self.assertEqual(drawio.load(drawio.export(d)),d)
  x=drawio.export(demo());self.assertEqual(obj(x,'u_cnt').get('rtl_clock'),'auto')
  f=E.fromstring(x);f.find(".//object[@id='u_cnt']").set('rtl_clock','none');self.assertEqual(drawio.load(E.tostring(f))['instances'][0]['clock'],'none')
  f=E.fromstring(x);f.find(".//object[@id='top.clk']").set('rtl_role','');self.assertNotIn('role',drawio.load(E.tostring(f))['ports'][0])
 def test_clock_pins_are_triangles(self):
  # ANSI (v0.8.0): pins are stubs; the clock carries the dynamic-input triangle inside the body,
  # an active-low reset carries an inversion bubble. No pin is drawn as a circle.
  x=drawio.export(demo())
  self.assertIn('shape=triangle',dyn(x,'u_cnt').find('mxCell').get('style'));self.assertIn('direction=east',dyn(x,'u_cnt').find('mxCell').get('style'))
  for p in ('clk','en','rst_n'):self.assertIn('shape=line',style(x,'u_cnt.'+p));self.assertNotIn('ellipse',style(x,'u_cnt.'+p))
  self.assertTrue(any(o.get('rtl_decor')=='neg' and o.get('rtl_for_pin')=='rst_n' for o in drawio.root(x) if o.find('mxCell') is not None and o.find('mxCell').get('parent')=='u_cnt'))
 def test_colors_and_labels_written_to_file(self):
  x=drawio.export(demo());blue=clocks.PALETTE[0]
  self.assertEqual(clock_color(x,'u_cnt'),blue);self.assertEqual(clock_color(x,'u_ff'),blue)
  tags=tags_of(x)
  self.assertEqual({k:v.get('label') for k,v in tags.items()},{'u_cnt.clk':'clk','u_ff.clk':'clk','u_cnt.rst_n':'rst_n','u_ff.rst_n':'rst_n'})
  self.assertEqual(tags['u_cnt.clk'].find('mxCell').get('parent'),'u_cnt')
  self.assertEqual(drawio.color_clocks(x,0)['count'],0)  # idempotent
 def test_ripple_domains(self):
  x=drawio.export(ripple());a=clocks.analyze(ripple())
  self.assertEqual(a['pins']['u_ff1.clk'],{'domain':'u_ff0.q','derived':True,'implicit':False})
  self.assertNotEqual(a['colors']['clk'],a['colors']['u_ff0.q'])
  self.assertIn('strokeColor='+a['colors']['u_ff0.q'],style(x,'edge_s0_2'))  # s0 -> u_ff1.clk wire
  self.assertEqual(clock_color(x,'u_ff2'),a['colors']['u_ff1.q'])
  tags=set(tags_of(x))
  self.assertIn('u_ff0.clk',tags);self.assertNotIn('u_ff1.clk',tags)
  self.assertTrue(any('派生クロック: u_ff1.clk <- u_ff0.q' in w for w in drawio.check(x,0)['warnings']))
 def test_user_color_change_is_reported_not_overwritten(self):
  f=E.fromstring(drawio.export(demo()));c=f.find(".//object[@id='u_cnt.clk']/mxCell");drawio.set_style(c,{'strokeColor':'#ff0000'});x=E.tostring(f,encoding='unicode')
  self.assertTrue(any('u_cnt.clk' in w for w in drawio.check(x,0)['warnings']))
  out=drawio.color_clocks(x,0);self.assertEqual(out['count'],1);self.assertEqual(clock_color(out['text'],'u_cnt'),clocks.PALETTE[0])
  f.find(".//object[@id='u_cnt.clk']").set('rtl_color','manual');x=E.tostring(f,encoding='unicode')
  self.assertEqual(drawio.color_clocks(x,0)['count'],0);self.assertFalse(drawio.check(x,0)['warnings'])
 def test_user_domain_color(self):
  f=E.fromstring(drawio.export(demo()));f.find(".//object[@id='top.clk']").set('rtl_domain_color','#123456')
  out=drawio.color_clocks(E.tostring(f,encoding='unicode'),0)['text'];self.assertEqual(clock_color(out,'u_ff'),'#123456')
 def test_explicit_wire_removes_label(self):
  f=E.fromstring(drawio.export(demo()));r=f.find('diagram/mxGraphModel/root')
  o=E.SubElement(r,'object',id='w',label='clock_net',rtl_kind='net',rtl_name='clock_net');c=E.SubElement(o,'mxCell',edge='1',parent='1',source='top.clk',target='u_ff.clk',style='');E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
  x=E.tostring(f,encoding='unicode');out=drawio.color_clocks(x,0)
  self.assertTrue(any('u_ff.clk: domain label removed' in c for c in out['changes']),out['changes'])
  self.assertIsNone(obj(out['text'],'u_ff.clk.domain'));self.assertIsNotNone(obj(out['text'],'u_cnt.clk.domain'))
  self.assertEqual(drawio.load(out['text']),drawio.load(x))
 def test_insert_is_painted_for_its_domain(self):
  out=drawio.insert(drawio.export(demo()),0,'dff')
  self.assertIn('shape=line',style(out,'u_dff.clk'));self.assertEqual(clock_color(out,'u_dff'),clocks.PALETTE[0])
  self.assertEqual(obj(out,'u_dff.clk.domain').get('label'),'clk');self.assertEqual(obj(out,'u_dff.rst_n.domain').get('label'),'rst_n')
  self.assertEqual(drawio.color_clocks(out,0)['count'],0)
 def test_sync_migrates_builtin_pins_to_triangle(self):
  # Simulate a builtin-2 diagram: circle/triangle pins with relative geometry, no decorations.
  f=E.fromstring(drawio.export(demo()));r=f.find('diagram/mxGraphModel/root')
  for o in list(r):
   if o.get('rtl_kind')=='instance':o.set('symbol_version','builtin-2')
   if o.get('rtl_kind') in ('decor','domain_tag'):r.remove(o)
   if o.get('rtl_kind')=='pin':
    c=o.find('mxCell');c.set('style',drawio.CLOCK_PIN_STYLE if o.get('rtl_pin')=='clk' else drawio.DATA_PIN_STYLE);c.remove(c.find('mxGeometry'))
    g=E.SubElement(c,'mxGeometry',x='0.5',y='1',width='10',height='10',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x='-5',y='-5',**{'as':'offset'})
  for c in r.iter('mxCell'):
   if c.get('edge')=='1':c.set('style','edgeStyle=orthogonalEdgeStyle;endArrow=none;rounded=0;')
  x=E.tostring(f,encoding='unicode');out=drawio.sync(x,0)
  self.assertEqual(out['count'],3);self.assertIn('shape=line',style(out['text'],'u_cnt.clk'));self.assertEqual(clock_color(out['text'],'u_cnt'),clocks.PALETTE[0])
  self.assertIn('entryX=0;',style(out['text'],'edge_enable_net_0'))  # wires re-attached to the new pin tips
  self.assertEqual(drawio.load(out['text']),drawio.load(drawio.list_all_params(x)));self.assertEqual(drawio.sync(out['text'],0)['count'],0)
 def test_register_warns_non_triangle_clock(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(symbols,'custom_path',side_effect=lambda m:Path(tmp)/(m+'.xml')):
   f=E.fromstring(drawio.symbol_design('dff'));self.assertEqual(symbols.register('dff',E.tostring(f))['warnings'],[])
   f.find(".//object[@rtl_pin='d']/mxCell").set('style',drawio.DATA_PIN_STYLE)
   w=symbols.register('dff',E.tostring(f))['warnings'];self.assertEqual(len(w),2,w);self.assertIn('inversion',w[0])
   r=f.find('diagram/mxGraphModel/root');r.remove(next(o for o in r if o.get('rtl_decor')=='dyn'))
   self.assertTrue(any('dynamic-input triangle' in x for x in symbols.register('dff',E.tostring(f))['warnings']))

@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog not installed')
class Simulation(unittest.TestCase):
 def test_implicit_demo_with_automatic_reset(self):
  from simulation.run import run
  s={x['name']:x['events'] for x in run(demo(),{'cycles':16,'period':10,'patterns':{'en':[0,1]}})['signals']}
  self.assertEqual(s['tb.dut.out'],[[0,'0'],[45000,'1'],[55000,'0'],[125000,'1'],[135000,'0']])
 def test_ripple_counter(self):
  from simulation.run import run
  s={x['name']:x['events'] for x in run(ripple(),{'cycles':16,'period':10})['signals']}
  rises=lambda ev:[t for (t,v),(_,p) in zip(ev[1:],ev) if v=='1' and p=='0']
  q0,q1,q2=s['tb.dut.q0'],s['tb.dut.q1'],s['tb.dut.q2']
  # Stage 0 toggles on every clock edge after reset; each later stage toggles on the previous stage's rising edge.
  self.assertEqual([t for t,_ in q0[1:]],list(range(15000,165000,10000)))
  self.assertEqual([t for t,_ in q1[1:]],rises(q0));self.assertEqual([t for t,_ in q2[1:]],rises(q1))
  self.assertTrue(q2[1:])
