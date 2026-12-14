import unittest, tempfile, xml.etree.ElementTree as E
from pathlib import Path
from unittest.mock import patch
from adapters import drawio,symbols
class Symbols(unittest.TestCase):
 def test_mux(self):
  r=drawio.root(drawio.symbol_design('mux')); self.assertIn('trapezoid',r.find("object[@rtl_kind='instance']/mxCell").get('style'))
 def test_custom(self):
  with tempfile.TemporaryDirectory() as tmp, patch.object(symbols,'custom_path',return_value=Path(tmp)/'symbol.xml'):
   x=E.fromstring(drawio.symbol_design('dff'));r=x.find('diagram/mxGraphModel/root');r.find("object[@rtl_kind='instance']/mxCell/mxGeometry").set('width','85');symbols.register('dff',E.tostring(x));out=drawio.root(drawio.symbol_design('dff'));self.assertEqual(out.find("object[@rtl_kind='instance']/mxCell/mxGeometry").get('width'),'85');self.assertEqual(len(out.findall("object[@rtl_kind='pin']")),4)
 def test_missing_pin(self):
  x=E.fromstring(drawio.symbol_design('mux'));r=x.find('diagram/mxGraphModel/root');r.remove(r.find("object[@rtl_kind='pin']"));self.assertRaises(ValueError,symbols.register,'mux',E.tostring(x))
