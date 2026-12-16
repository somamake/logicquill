"""v1.1.1 shape editor: pins can be moved, also to another side of the body."""
import unittest,tempfile,shutil,xml.etree.ElementTree as E
from pathlib import Path
from unittest import mock
from adapters import drawio,symbols
from core.ir import library

class Pins(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name);p=mock.patch('adapters.symbols.part_dir',lambda m:self.dir);p.start();self.addCleanup(p.stop)
 def edit(self,module='dffe'):
  self.f=E.fromstring(symbols.editable(drawio.symbol_design(module)));self.r=drawio.page_root(self.f.find('diagram'));self.W,self.H=[float(self.geo("object[@rtl_kind='instance']").get(k)) for k in ('width','height')]
 def geo(self,path):return self.r.find(path+'/mxCell/mxGeometry')
 def move(self,pin,x,y):  # x, y as in the body; in the editor pins lie on the page
  g=self.geo(f"object[@rtl_pin='{pin}']");b=self.geo("object[@rtl_kind='instance']");g.set('x',str(x+float(b.get('x'))));g.set('y',str(y+float(b.get('y'))))
 def registered(self,module='dffe'):
  r=symbols.register(module,E.tostring(self.f,encoding='unicode'));self.assertEqual(r['warnings'],[]);s=symbols.custom_spec(module)
  return {p['pin']:p for p in s['pins']},{(o.get('rtl_decor'),o.get('rtl_for_pin')):o for o in s['raw']}
 def box(self,o):g=o.find('mxCell/mxGeometry');return tuple(float(g.get(k,'0')) for k in ('x','y','width','height'))
 def test_every_part_unchanged(self):
  """Opening and registering without an edit draws every part exactly as before."""
  for m in library():
   with self.subTest(m):
    before=symbols.builtin(library()[m]);self.edit(m)
    for o in self.r.findall("object[@rtl_kind='pin']"):self.assertNotIn('movable=0',o.find('mxCell').get('style'))
    pins,dec=self.registered(m);(self.dir/'symbol.xml').unlink()
    for p in before['pins']:q=pins[p['pin']];self.assertEqual((q['x'],q['y'],q['w'],q['h']),(p['x'],p['y'],p['w'],p['h']));self.assertEqual(sorted(q['style'].split(';')),sorted(p['style'].split(';')))
    for d in before['decors']:
     if d['pin']:self.assertEqual(self.box(dec[d['decor'],d['pin']]),(d['x'],d['y'],d['w'],d['h']))
 def test_move_along_the_side(self):
  self.edit();y=float(self.geo("object[@rtl_pin='clk']").get('y'))-float(self.geo("object[@rtl_kind='instance']").get('y'));self.move('clk',-20,y-20);pins,dec=self.registered()
  self.assertEqual((pins['clk']['x'],pins['clk']['y']),(-20,y-20));self.assertEqual(self.box(dec['dyn','clk']),(0,y-21,8,12));self.assertIn('movable=0',pins['clk']['style'])
 def test_move_to_another_side(self):
  for side,x,y,tri,deg in (('R',lambda s:s.W,lambda s:15,lambda s:(s.W-8,14,8,12),'west'),('B',lambda s:20,lambda s:s.H+5,lambda s:(24,s.H-8,12,8),'north'),('T',lambda s:20,lambda s:-15,lambda s:(24,0,12,8),'south')):
   with self.subTest(side):
    (self.dir/'symbol.xml').unlink(missing_ok=True)
    self.edit();self.move('clk',x(self),y(self));self.move('rst_n',-20,25);pins,dec=self.registered()
    def sideof(n):o=E.Element('object');E.SubElement(o,'mxCell',style=pins[n]['style']);return drawio.side_of(o)
    self.assertEqual((sideof('clk'),sideof('rst_n')),(side,'L'));self.assertEqual(self.box(dec['dyn','clk']),tri(self));self.assertIn(f'direction={deg}',dec['dyn','clk'].find('mxCell').get('style'))
    self.assertEqual(self.box(dec['neg','rst_n']),(-8,36,8,8))
    p=pins['clk'];tip={'R':(p['x']+p['w'],p['y']+p['h']/2),'B':(p['x']+p['w']/2,p['y']+p['h']),'T':(p['x']+p['w']/2,p['y'])}[side];self.assertTrue(all(v%10==0 for v in tip),tip)
    m=symbols.mirror_spec(symbols.custom_spec('dffe'));o=E.Element('object');E.SubElement(o,'mxCell',style=next(p for p in m['pins'] if p['pin']=='clk')['style']);self.assertEqual(drawio.side_of(o),{'R':'L'}.get(side,side))
 def test_larger_body(self):
  self.edit();g=self.geo("object[@rtl_kind='instance']");g.set('width','200');g.set('height','160')
  self.move('q',200,35)
  pins,_=self.registered();self.assertEqual((pins['q']['x'],pins['q']['y']),(200,35));self.assertIn('labelPosition=left',pins['q']['style'])
 def test_tip_returns_to_the_grid(self):
  self.edit();self.move('rst_n',22,self.H);pins,dec=self.registered();self.assertEqual((pins['rst_n']['x'],pins['rst_n']['y']),(25,self.H));self.assertEqual(self.box(dec['neg','rst_n'])[0],26)
 def test_pin_dropped_on_another_shape(self):
  """Whatever draw.io made its parent, the pin returns to the body at the place where it was drawn."""
  self.edit();b=self.geo("object[@rtl_kind='instance']");o=self.r.find("object[@rtl_pin='q']");o.find('mxCell').set('parent',self.r.find("object[@rtl_pin='clk']").get('id'))
  c=self.geo("object[@rtl_pin='clk']");g=self.geo("object[@rtl_pin='q']")
  for k,v in (('x',self.W),('y',35)):g.set(k,str(v+float(b.get(k))-float(c.get(k))))
  pins,_=self.registered();self.assertEqual((pins['q']['x'],pins['q']['y']),(self.W,35))
 def test_drawing_follows(self):
  d={'version':1,'ports':[{'name':'clk','direction':'input','width':1,'role':'clock','x':0,'y':0},{'name':'d','direction':'input','width':1,'x':0,'y':60},{'name':'q','direction':'output','width':1,'x':400,'y':60}],'instances':[{'name':'u','module':'dff','parameters':{},'x':200,'y':60,'reset':'none'}],'nets':[{'name':'a','driver':'top.d','sinks':['u.d']},{'name':'b','driver':'u.q','sinks':['top.q']}]}
  s=drawio.export(d);self.edit('dff');self.move('d',30,-15);self.registered('dff');r=drawio.sync(s,0);self.assertEqual(r['count'],1);self.assertEqual(drawio.load(r['text'])['nets'],d['nets']);self.assertEqual(drawio.sync(r['text'],0)['count'],0)
  self.assertFalse([c for c in drawio.tidy(r['text'],0)['changes'] if 'tip' in c])
