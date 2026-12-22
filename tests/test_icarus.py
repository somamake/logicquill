"""Integration test: runs the real Icarus Verilog on the versioned component RTL (no behavioral models)."""
import unittest,json,shutil
from core.ir import ROOT
from simulation.run import run

@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog not installed')
class Icarus(unittest.TestCase):
 def test_demo_counter_compare_dff(self):
  d=json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
  r=run(d,{'cycles':16,'period':10,'clock':'clk','patterns':{'rst_n':[0,1],'en':[0,1]}})
  s={x['name']:x['events'] for x in r['signals']}
  self.assertIn('$dumpvars',r['vcd'])
  # Reset released and enabled at 10 ns; counter (WIDTH=3) increments on each posedge from 15 ns and wraps.
  self.assertEqual(s['tb.dut.u_cnt.q'][:5],[[0,'0'],[15000,'1'],[25000,'10'],[35000,'11'],[45000,'100']])
  self.assertEqual(s['tb.dut.u_cnt.q'][8],[85000,'0'])
  # comparator VALUE=3 -> hit while q==3; dff registers it one clock later.
  self.assertEqual(s['tb.dut.u_cmp.hit'],[[0,'0'],[35000,'1'],[45000,'0'],[115000,'1'],[125000,'0']])
  self.assertEqual(s['tb.dut.out'],[[0,'0'],[45000,'1'],[55000,'0'],[125000,'1'],[135000,'0']])
 def test_invalid_clock_rejected(self):
  d=json.loads((ROOT/'examples/demo.json').read_text(encoding='utf-8'))
  with self.assertRaises(ValueError):run(d,{'cycles':2,'period':10,'clock':'nosuch','patterns':{}})
