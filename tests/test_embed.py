import unittest,json,xml.etree.ElementTree as E,base64,zlib,urllib.parse
from adapters import drawio
from core.ir import ROOT,validate,library
class Embed(unittest.TestCase):
 def setUp(self):self.d=json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'));self.xml=drawio.export(self.d)
 def test_geometry(self):
  f=E.fromstring(self.xml);r=f.find('diagram/mxGraphModel/root');r.find("object[@id='u_cnt']/mxCell/mxGeometry").set('width','70');g=r.find("object[@rtl_kind='net']/mxCell/mxGeometry");E.SubElement(g,'Array',{'as':'points'});self.assertEqual(drawio.load(E.tostring(f))['nets'],self.d['nets'])
 def test_plain_edge(self):
  f=E.fromstring(self.xml);r=f.find('diagram/mxGraphModel/root');o=r.find("object[@rtl_name='hit']");c=o.find('mxCell');c.set('id','new');c.set('value','hit');r.remove(o);r.append(c);self.assertFalse(validate(drawio.load(E.tostring(f)))[0])
 def test_compressed(self):
  f=E.fromstring(self.xml);p=f.find('diagram');m=p[0];co=zlib.compressobj(wbits=-15);p.remove(m);p.text=base64.b64encode(co.compress(urllib.parse.quote(E.tostring(m,encoding='unicode'),safe='').encode())+co.flush()).decode();self.assertEqual(drawio.load(E.tostring(f))['nets'],self.d['nets'])
 def test_library(self):self.assertEqual(len(json.loads(E.fromstring(drawio.custom_library()).text)),sum(len(m.get('palette',[0])) for m in library().values())+14)  # + ports, expression box, function box (v1.12.0), state, initial mark, default box (v1.13.0), frame (v1.14.0)
