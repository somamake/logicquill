"""v1.0.0: hierarchy, one draw.io page = one module. IR (modules, checks), draw.io pages (load across pages,
page links, renamed pages, placing a module, 外観更新 after port changes), RTL and Icarus."""
import unittest,json,shutil,copy,re,xml.etree.ElementTree as E
from core.ir import ROOT,validate,module_meta,lib_for,module_order,cycles,resolve
from core import clocks
from adapters import drawio,rtl,symbols
from simulation.run import run

ICARUS=shutil.which('iverilog') and shutil.which('vvp')
def sample():return json.loads((ROOT/'examples'/'hier_adder.json').read_text(encoding='utf-8'))
def P(name,d,w,x=0,y=0,**k):return {'name':name,'direction':d,'width':w,'x':x,'y':y,**k}
def I(name,m,x=0,y=0,**ps):return {'name':name,'module':m,'parameters':ps,'x':x,'y':y}
def N(name,drv,*sinks):return {'name':name,'driver':drv,'sinks':list(sinks)}
# inv module (1 level) used twice in a chain: y = ~~a
INV={'ports':[P('a','input',1,20,40),P('y','output',1,300,40)],'instances':[I('u_n','inv',140,30)],'nets':[N('a_net','top.a','u_n.a'),N('y_net','u_n.y','top.y')]}
def chain():return {'version':1,'ports':[P('x','input',1,20,40),P('z','output',1,600,40)],'instances':[I('u_1','neg',160,20),I('u_2','neg',360,20)],
 'nets':[N('x_net','top.x','u_1.a'),N('m','u_1.y','u_2.a'),N('z_net','u_2.y','top.z')],'modules':{'neg':copy.deepcopy(INV)}}
def diagrams(s):return E.fromstring(s).findall('diagram')
def objs(s,k):return list(drawio.page_root(diagrams(s)[k]))
def rename_page(s,old,new):
 f=E.fromstring(s);next(p for p in f.findall('diagram') if p.get('name')==old).set('name',new);return E.tostring(f,encoding='unicode')
def page_of(s,name):return next(i for i,p in enumerate(diagrams(s)) if p.get('name')==name)

class IR(unittest.TestCase):
 def test_module_meta_is_a_component_description(self):
  m=module_meta('reg4',sample()['modules']['reg4'])
  self.assertEqual(m['symbol'],'block');self.assertEqual(m['parameters'],{});self.assertTrue(m['hier'])
  self.assertEqual([(p['name'],p['direction'],p['width'],p['role']) for p in m['ports']],[('clk','input',1,'clock'),('rst_n','input',1,'reset'),('d','input',4,'data'),('q','output',4,'data')])
  self.assertEqual(m['ports'][1]['active'],'low')
  self.assertIn('reg4',lib_for(sample()));self.assertIn('dff',lib_for(sample()))
 def test_sample_is_valid_and_order_is_bottom_up(self):
  d=sample();self.assertEqual(validate(d)[0],[])
  o=module_order(d);self.assertLess(o.index('half_adder'),o.index('full_adder'));self.assertLess(o.index('full_adder'),o.index('adder4'))
  self.assertEqual(sorted(o),['adder4','full_adder','half_adder','reg4'])
 def test_unused_module_is_not_written(self):
  d=chain();d['modules']['spare']=copy.deepcopy(INV);self.assertEqual(module_order(d),['neg'])
  self.assertNotIn('module spare',rtl.generate(d))
 def test_recursion(self):
  d=chain();d['modules']['neg']['instances'].append(I('u_self','neg'))
  self.assertEqual(cycles(d),['neg -> neg']);self.assertTrue(any(e.startswith('Recursive module: neg -> neg') for e in validate(d)[0]))
  d=chain();d['modules']['neg']['instances'].append(I('u_b','other'));d['modules']['other']={'ports':[],'instances':[I('u_a','neg')],'nets':[]}
  self.assertTrue(any(e.startswith('Recursive module:') and 'other' in e for e in validate(d)[0]),validate(d)[0])
  with self.assertRaises(ValueError):rtl.generate(d)
 def test_unknown_module(self):
  d=chain();del d['modules']['neg'];self.assertIn('Unknown module neg',validate(d)[0])
 def test_module_names(self):
  for bad,msg in (('Page-1','Invalid module name'),('dff','already a component name'),('top','reserved'),('module','Invalid module name')):
   d=chain();d['modules'][bad]=d['modules'].pop('neg')
   for i in d['instances']:i['module']=bad
   with self.subTest(bad):self.assertTrue(any(msg in e for e in validate(d)[0]),validate(d)[0])
  # a page named like a component never replaces the component for the other instances
  d=chain();d['modules']['dff']=copy.deepcopy(INV);self.assertNotIn('hier',lib_for(d)['dff']);self.assertEqual(lib_for(d)['dff']['label'],'DFF')
 def test_errors_inside_a_module_name_the_module(self):
  d=chain();d['modules']['neg']['nets'].pop()  # y left undriven inside neg
  self.assertIn('neg: Unconnected top.y',validate(d)[0])
 def test_width_mismatch_at_a_module_pin(self):
  d=chain();d['ports'][0]['width']=2;self.assertIn('Width mismatch top.x -> u_1.a',validate(d)[0])
 def test_implicit_clock_reaches_module_pins(self):
  r,errs=resolve(sample());self.assertEqual(errs,[])
  imp={b for n in r['nets'] for b in n.get('implicit',[])};self.assertEqual(imp,{'u_reg.clk','u_reg.rst_n'})
  a=clocks.analyze(sample());self.assertEqual(a['pins']['u_reg.clk']['domain'],'clk')

class RTL(unittest.TestCase):
 def test_text(self):
  t=rtl.generate(chain())
  self.assertEqual(re.findall(r'^module (\w+)',t,re.M),['neg','top'])
  self.assertIn('  neg u_1 (.a(x_net), .y(m));',t);self.assertIn('inv #(.WIDTH(1)) u_n (.a(a_net), .y(y_net));',t)
  self.assertEqual(rtl.components_used(sample()),['and2','concat','dff','or2','slice','xor2'])
 @unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
 def test_module_used_twice_on_icarus(self):
  d=chain();d['ports'].append(P('clk','input',1,role='clock'))   # the testbench drives a clock
  r=run(d,{'cycles':4,'period':10,'patterns':{'x':[0,1,1,0]}});s={v['name']:v['events'] for v in r['signals']}
  at=lambda ev,t:int([v for tt,v in ev if tt<=t][-1],2)
  for k,x in enumerate([0,1,1,0]):
   self.assertEqual(at(s['tb.dut.z'],(10*k+8)*1000),x);self.assertEqual(at(s['tb.dut.m'],(10*k+8)*1000),1-x)
   self.assertEqual(at(s['tb.dut.u_2.u_n.y'],(10*k+8)*1000),x)   # inside the second instance
  g={w['name']:w for w in r['waves']}
  self.assertEqual(g['u_2.u_n.y']['group'],'hier');self.assertEqual(g['u_1.a']['group'],'hier');self.assertEqual(g['u_1.a']['alias_of'],'x')
  self.assertEqual(g['m']['group'],'net')

class Pages(unittest.TestCase):
 def setUp(self):self.s=drawio.export(sample())
 def test_export_writes_one_page_per_module(self):
  self.assertEqual([p.get('name') for p in diagrams(self.s)],['RTL','half_adder','full_adder','adder4','reg4'])
  u=next(o for o in objs(self.s,0) if o.get('rtl_instance')=='u_reg')
  self.assertEqual(u.get('rtl_page'),'mod_reg4');self.assertEqual(u.get('link'),'data:page/id,mod_reg4')
  self.assertEqual(u.get('symbol_version'),symbols.version('reg4',False,module_meta('reg4',sample()['modules']['reg4'])))
  pins=sorted(o.get('rtl_pin') for o in objs(self.s,0) if o.get('rtl_kind')=='pin' and o.find('mxCell').get('parent')=='u_reg')
  self.assertEqual(pins,['clk','d','q','rst_n'])
  for k in range(5):self.assertEqual(drawio.tidy(self.s,k)['changes'],[],k)
  self.assertEqual(drawio.check(self.s,0)['errors'],[])
 def test_load_a_module_page_as_top(self):
  k=page_of(self.s,'adder4');d=drawio.load(self.s,k)
  self.assertEqual(sorted(d['modules']),['full_adder','half_adder']);self.assertEqual(validate(d)[0],[])
  self.assertNotIn('modules',drawio.load(self.s,page_of(self.s,'half_adder')))
 def test_renamed_page_is_followed(self):
  s=rename_page(self.s,'full_adder','fa')
  d=drawio.load(s,page_of(s,'adder4'));self.assertEqual(sorted(d['modules']),['fa','half_adder'])
  self.assertEqual({i['module'] for i in d['instances'] if i['name'].startswith('u_fa')},{'fa'})
  k=page_of(s,'adder4');c=drawio.check(s,k)
  self.assertEqual(c['errors'],[]);self.assertTrue(any(w.startswith('要整理: u_fa0: module full_adder -> fa') for w in c['warnings']),c['warnings'])
  t=drawio.tidy(s,k)['text'];u=next(o for o in objs(t,k) if o.get('rtl_instance')=='u_fa0')
  self.assertEqual(u.get('rtl_module'),'fa');self.assertEqual(u.get('label'),'fa');self.assertEqual(drawio.tidy(t,k)['changes'],[])
  self.assertEqual(drawio.load(t,k),d)
  self.assertIn('module fa (',rtl.generate(drawio.load(t,0)))
 def test_deleted_page_is_an_unknown_module(self):
  f=E.fromstring(self.s);f.remove(f.findall('diagram')[page_of(self.s,'reg4')]);s=E.tostring(f,encoding='unicode')
  self.assertIn('Unknown module reg4',drawio.check(s,0)['errors'])
 def test_duplicate_page_names(self):
  s=rename_page(self.s,'reg4','adder4')
  with self.assertRaisesRegex(ValueError,'ページ名 adder4 が重複'):drawio.load(s,0)
 def test_page_without_rtl_is_not_a_module(self):
  f=E.fromstring(self.s);m=E.SubElement(f,'diagram',name='notes',id='notes');E.SubElement(E.SubElement(m,'mxGraphModel'),'root')
  s=E.tostring(f,encoding='unicode');self.assertNotIn('notes',[x['name'] for x in drawio.file_modules(s,0)])
  self.assertEqual(drawio.load(s,0),drawio.load(self.s,0))
 def test_recursion_through_the_top_page(self):
  k=page_of(self.s,'reg4');s=drawio.insert(self.s,k,'RTL')
  self.assertTrue(any(e.startswith('Recursive module:') for e in drawio.check(s,0)['errors']),drawio.check(s,0)['errors'])
 def test_file_modules(self):
  ms={m['name']:m for m in drawio.file_modules(self.s,0)}
  self.assertEqual(sorted(ms),['adder4','full_adder','half_adder','reg4']);self.assertIsNone(ms['reg4']['error'])
  self.assertEqual([p['name'] for p in ms['reg4']['ports']],['clk','rst_n','d','q'])
  s=rename_page(self.s,'reg4','reg-4');self.assertIn('識別子',{m['name']:m for m in drawio.file_modules(s,0)}['reg-4']['error'])
  self.assertNotIn('RTL',ms)
 def test_palette_entries(self):
  """v1.0.1: the palette entry of a module is the part 置く places: same IR when dropped, linked to its page."""
  ms={m['name']:m for m in drawio.file_modules(self.s,0)}
  for name,m in ms.items():
   e=m['entry'];self.assertEqual(e['title'],name);r=E.fromstring(e['xml']).find('root')
   o=r.find("object[@rtl_kind='instance']");self.assertEqual((o.get('rtl_module'),o.get('link')),(name,'data:page/id,'+m['id']))
   self.assertEqual(sorted(p.get('rtl_pin') for p in r.findall("object[@rtl_kind='pin']")),sorted(p['name'] for p in m['ports']))
   g=o.find('mxCell/mxGeometry');self.assertEqual((e['w'],e['h']),(float(g.get('width')),float(g.get('height'))))
  # Dropped on the page (draw.io appends the cells): the same design as with 置く, nothing for Check to update.
  f=E.fromstring(self.s);top=f.find('diagram/mxGraphModel/root')
  for o in E.fromstring(ms['adder4']['entry']['xml']).find('root'):
   if o.get('id') not in ('0','1'):top.append(o)
  dropped=E.tostring(f,encoding='unicode');strip=lambda d:[{k:v for k,v in i.items() if k not in 'xy'} for i in d['instances']]
  self.assertEqual(strip(drawio.load(dropped,0)),strip(drawio.load(drawio.insert(self.s,0,'adder4'),0)))
  self.assertFalse([w for w in drawio.check(dropped,0)['warnings'] if '外観更新' in w])
  bad=rename_page(self.s,'reg4','reg-4');self.assertIsNone({m['name']:m for m in drawio.file_modules(bad,0)}['reg-4']['entry'])

class Place(unittest.TestCase):
 def setUp(self):self.s=drawio.export(sample())
 def test_insert_module(self):
  s=drawio.insert(self.s,0,'reg4');o=[x for x in objs(s,0) if x.get('rtl_instance')=='u_reg4']
  self.assertEqual(len(o),1);self.assertEqual(o[0].get('rtl_page'),'mod_reg4');self.assertEqual(o[0].get('link'),'data:page/id,mod_reg4')
  d=drawio.load(s,0);self.assertIn({'name':'u_reg4','module':'reg4','parameters':{}},[{k:i[k] for k in ('name','module','parameters')} for i in d['instances']])
  # placed already labelled for the clock/reset it joins implicitly
  tags={x.get('rtl_for_pin') for x in objs(s,0) if x.get('rtl_kind')=='domain_tag' and x.find('mxCell').get('parent')=='u_reg4'}
  self.assertEqual(tags,{'clk','rst_n'})
  errs=drawio.check(s,0)['errors'];self.assertIn('Unconnected u_reg4.d',errs);self.assertFalse(any('Unknown' in e for e in errs))
  for k in range(1,5):self.assertEqual(E.tostring(diagrams(s)[k]),E.tostring(diagrams(self.s)[k]))   # other pages untouched
 def test_insert_refuses_own_page_and_bad_names(self):
  with self.assertRaisesRegex(ValueError,'自分自身'):drawio.insert(self.s,page_of(self.s,'reg4'),'reg4')
  s=rename_page(self.s,'reg4','reg-4')
  with self.assertRaisesRegex(ValueError,'識別子'):drawio.insert(s,0,'reg-4')
  with self.assertRaises(ValueError):drawio.insert(self.s,0,'nothing')

class Appearance(unittest.TestCase):
 """5-1: a module's ports changed -> Check asks for 外観更新, which re-draws the instances on the selected page."""
 def edit_module(self,s,name,fn):
  k=page_of(s,name);d=drawio.load(s,k);d.pop('modules',None);fn(d)
  f=E.fromstring(s);new=E.fromstring(drawio.export(d)).find('diagram');old=f.findall('diagram')[k]
  old.remove(old.find('mxGraphModel'));old.append(new.find('mxGraphModel'));return E.tostring(f,encoding='unicode')
 def test_port_added_removed_and_resized(self):
  s=drawio.export(sample())
  def change(d):
   d['ports']=[p for p in d['ports'] if p['name']!='q']+[P('q2','output',4,360,120),P('en','input',1,20,100)]
   d['ports'][2]['width']=4
   d['nets']=[n for n in d['nets'] if n['name']!='q_net']+[N('q2_net','u_q.q','top.q2')]
  s=self_s=self.edit_module(s,'reg4',change)
  c=drawio.check(s,0);self.assertTrue(any(w.startswith('外観更新で反映: u_reg（モジュール reg4 のポートが変わりました）') for w in c['warnings']),c['warnings'])
  before=drawio.load(s,0);r=drawio.sync(s,0);self.assertEqual(r['count'],1);self.assertEqual(r['removed'],['u_reg.q'])
  pins=sorted(o.get('rtl_pin') for o in objs(r['text'],0) if o.get('rtl_kind')=='pin' and o.find('mxCell').get('parent')=='u_reg')
  self.assertEqual(pins,['clk','d','en','q2','rst_n'])
  after=drawio.load(r['text'],0)
  self.assertNotIn('q_net',[n['name'] for n in after['nets']]);self.assertEqual([n for n in after['nets'] if n['name']!='q_net'],[n for n in before['nets'] if n['name']!='q_net'])
  c=drawio.check(r['text'],0);self.assertFalse(any(w.startswith('外観更新で反映') for w in c['warnings']))
  self.assertIn('Unconnected top.q',c['errors']);self.assertIn('Unconnected u_reg.en',c['errors'])
  # no wire or label is left pointing at the removed pin
  ids={o.get('id') for o in objs(r['text'],0)}
  for o in objs(r['text'],0):
   c2=o.find('mxCell')
   if c2 is not None:self.assertIn(c2.get('parent'),ids|{'0',None});self.assertTrue(c2.get('source') in ids|{None} and c2.get('target') in ids|{None})
  self.assertEqual(drawio.sync(r['text'],0)['count'],0)

class Clocks(unittest.TestCase):
 def test_colors_per_page(self):
  s=drawio.export(sample());k=page_of(s,'reg4');c=drawio.check(s,k)
  self.assertEqual(list(c['clock_domains']),['clk']);self.assertEqual(c['clock_domains']['clk']['pins'],['u_q.clk'])
  c0=drawio.check(s,0);self.assertEqual(c0['clock_domains']['clk']['pins'],['u_reg.clk'])

if __name__=='__main__':unittest.main()
