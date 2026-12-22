"""Runs the Playwright acceptance test (tests/browser/undo.test.mjs) when its prerequisites exist.
Prerequisites: RTL_DRAWIO_DIR (unpacked draw.io webapp), node, and `npm install --prefix tests/browser`
plus `npx --prefix tests/browser playwright install chromium`."""
import unittest,os,shutil,subprocess
from core.ir import ROOT
B=ROOT/'tests'/'browser'
@unittest.skipUnless(os.environ.get('RTL_DRAWIO_DIR') and shutil.which('node') and (B/'node_modules'/'playwright').exists(),'browser test prerequisites missing (see tests/browser/undo.test.mjs)')
class Browser(unittest.TestCase):
 def test_undo_acceptance(self):
  r=subprocess.run(['node',str(B/'undo.test.mjs')],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',timeout=900)
  self.assertEqual(r.returncode,0,r.stdout[-4000:]+r.stderr[-2000:])
  self.assertIn('ALL PASSED',r.stdout)
