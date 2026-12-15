import unittest,json
from core.ir import ROOT,validate
from adapters import drawio,rtl
from simulation.run import parse
class Core(unittest.TestCase):
 def setUp(self):self.d=json.loads((ROOT/'examples/demo.json').read_text())
 def test_valid(self):self.assertEqual(validate(self.d)[0],[])
 def test_roundtrip(self):self.assertEqual(drawio.load(drawio.export(self.d)),self.d)
 def test_rtl(self):self.assertIn('counter #(.WIDTH(3), .MAX(0)) u_cnt',rtl.generate(self.d))
 def test_width(self):self.d['instances'][1]['parameters']['WIDTH']=4;self.assertTrue(any('Width mismatch' in e for e in validate(self.d)[0]))
 def test_vcd(self):self.assertEqual(parse('$scope module dut $end\n$var wire 1 ! clk $end\n$upscope $end\n#0\n0!\n#5\n1!')[0]['events'],[[0,'0'],[5,'1']])
