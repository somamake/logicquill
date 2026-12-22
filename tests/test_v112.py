"""v1.1.2: Edit Data lists the parameters of a part (param_VALUE, param_INIT, ...)."""
import unittest,xml.etree.ElementTree as E
from adapters import drawio
from core.ir import library,components,validate,resolve
import server

def params(o):return {k[6:]:v for k,v in o.attrib.items() if k.startswith('param_')}
def inst(r):return [o for o in r.iter('object') if o.get('rtl_kind')=='instance']
DESIGN={'version':1,'ports':[{'name':'a','direction':'input','width':3,'x':0,'y':0},{'name':'h','direction':'output','width':1,'x':400,'y':0},{'name':'p','direction':'output','width':1,'x':400,'y':100}],
 'instances':[{'name':'u','module':'comparator','parameters':{},'x':200,'y':0},{'name':'x','module':'reduce_xor','parameters':{},'x':200,'y':100}],
 'nets':[{'name':'n','driver':'top.a','sinks':['u.a','x.a']},{'name':'m','driver':'u.hit','sinks':['top.h']},{'name':'k','driver':'x.y','sinks':['top.p']}]}

class Listed(unittest.TestCase):
 def test_palette(self):
  for m,meta in components().items():
   for item,e in zip(meta.get('palette',[{'parameters':{}}]),drawio.part_entries(m,meta)):
    with self.subTest(m):
     want={k:str(v) for k,v in {**meta['parameters'],**item['parameters']}.items() if k not in meta.get('derived',{})}
     self.assertEqual(params(inst(E.fromstring(e['xml']))[0]),want)
 def test_update_adds_rows_once(self):
  s=drawio.export(DESIGN);r=drawio.sync(s,0);self.assertEqual((r['count'],r['params']),(0,1));o={q.get('id'):q for q in inst(E.fromstring(r['text']))}
  self.assertEqual(params(o['u']),{'WIDTH':'3','VALUE':'3'});self.assertEqual(params(o['x']),{})  # its width still follows the wire
  d=drawio.load(r['text']);self.assertEqual(validate(d)[0],[]);self.assertEqual({i['name']:i['parameters'] for i in resolve(d)[0]['instances']}['x'],{'WIDTH':3})
  self.assertEqual(drawio.sync(r['text'],0)['params'],0)
 def test_set_value_is_kept(self):
  d={**DESIGN,'instances':[{**DESIGN['instances'][0],'parameters':{'VALUE':5}},DESIGN['instances'][1]]};r=drawio.sync(drawio.export(d),0)
  self.assertEqual(params(inst(E.fromstring(r['text']))[0]),{'VALUE':'5','WIDTH':'3'})
 def test_locked_part_untouched(self):
  s=drawio.export(DESIGN).replace('symbol_sync="manual"','symbol_sync="locked"');self.assertEqual(drawio.sync(s,0)['params'],0)
 def test_samples(self):
  lib=library()
  for n,f in server.examples().items():
   with self.subTest(n):
    s=drawio.export(server.example_design(f)) if f.suffix=='.json' else f.read_text(encoding='utf-8');t=drawio.list_all_params(s)
    for o in inst(E.fromstring(t)):
     m=lib.get(o.get('rtl_module'))
     if m:self.assertLessEqual(set(m['parameters'])-set(m.get('derived',{})),set(params(o)))
    self.assertEqual(validate(drawio.load(t))[0],validate(drawio.load(s))[0]);self.assertEqual(drawio.load(t)['nets'],drawio.load(s)['nets'])
