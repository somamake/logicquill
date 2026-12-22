import unittest, json, tempfile, xml.etree.ElementTree as E
from pathlib import Path
from unittest.mock import patch
from adapters import drawio,symbols
from core.ir import ROOT
class Update(unittest.TestCase):
 def setUp(self):self.d=json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'));self.x=drawio.export(self.d)
 def test_pages(self):
  f=E.fromstring(self.x);p=E.SubElement(f,'diagram',name='Memo');p.text='untouched';x=E.tostring(f);self.assertEqual(drawio.load(x)['nets'],self.d['nets']);out=drawio.insert(x,0,'dff');self.assertEqual(E.fromstring(out).find("diagram[@name='Memo']").text,'untouched');self.assertEqual(len(drawio.load(out)['instances']),len(self.d['instances'])+1)
 def test_properties(self):
  f=E.fromstring(self.x);o=f.find("diagram/mxGraphModel/root/object[@id='u_cnt']");o.set('param_WIDTH','16');self.assertEqual(drawio.load(E.tostring(f))['instances'][0]['parameters']['WIDTH'],16)
 def test_sync(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(symbols,'custom_path',side_effect=lambda m:Path(tmp)/(m+'.xml')):
   f=E.fromstring(drawio.symbol_design('counter'));o=f.find("diagram/mxGraphModel/root/object[@rtl_kind='instance']/mxCell");o.set('style','rounded=1;');symbols.register('counter',E.tostring(f));out=drawio.sync(self.x,0);self.assertEqual(out['count'],1);self.assertEqual(drawio.load(out['text']),drawio.load(drawio.list_all_params(self.x)));self.assertEqual(drawio.sync(out['text'],0)['count'],0)
