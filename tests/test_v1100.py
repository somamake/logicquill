"""v1.10.0: an AI can work in the folder of the drawing: logicquill.py guide, install.sh --command (a link logicquill)."""
import contextlib,io,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
import install
from platforms import POSIX,CAN_LINK
ROOT=Path(__file__).resolve().parent.parent
GUIDE=(ROOT/'docs/ai-guide.md').read_text(encoding='utf-8')

class Guide(unittest.TestCase):
 def setUp(s):s.t=Path(tempfile.mkdtemp())
 def tearDown(s):shutil.rmtree(s.t)
 def run_(s,cmd):return subprocess.run(cmd,cwd=s.t,capture_output=True,text=True,encoding='utf-8',timeout=30,env={**os.environ,'LOGICQUILL_PORT':'1'})
 @unittest.skipUnless(POSIX,'the call on Windows: tests/test_windows.py')
 def test_from_another_folder(s):
  r=s.run_([sys.executable,str(ROOT/'logicquill.py'),'guide'])  # no server: port 1 is never asked
  s.assertEqual(r.returncode,0,r.stderr);s.assertTrue(r.stdout.endswith(GUIDE+'\n'))
  s.assertIn(f'`python3 {ROOT/"logicquill.py"}`',r.stdout.splitlines()[0])
 @unittest.skipUnless(POSIX and CAN_LINK,'a link on Linux and macOS (Windows: logicquill.cmd, tests/test_windows.py), made only where this user may')
 def test_through_the_link(s):
  b=s.t/'bin';install.link(b,str(b))
  r=s.run_([str(b/'logicquill'),'guide']);s.assertEqual(r.returncode,0,r.stderr)
  s.assertIn('(This command: `logicquill`.',r.stdout.splitlines()[0]);s.assertIn(GUIDE,r.stdout)
 def test_guide_names_the_ways(s):
  for w in ('logicquill.py guide','./install.sh --command','stdin'):s.assertIn(w,GUIDE)

@unittest.skipUnless(POSIX and CAN_LINK,'a link on Linux and macOS (Windows: logicquill.cmd, tests/test_windows.py), made only where this user may')
class Link(unittest.TestCase):
 def setUp(s):s.t=Path(tempfile.mkdtemp());s.b=s.t/'bin'
 def tearDown(s):shutil.rmtree(s.t)
 def test_made_and_on_path(s):
  out=install.link(s.b,str(s.b));to=s.b/'logicquill'
  s.assertEqual(to.resolve(),ROOT/'logicquill.py');s.assertNotIn('not on PATH',out)
  s.assertTrue(os.access(ROOT/'logicquill.py',os.X_OK))
 def test_not_on_path(s):s.assertIn('not on PATH',install.link(s.b,'/usr/bin'))
 def test_replaces_a_link_to_another_copy(s):
  other=s.t/'old'/'logicquill.py';other.parent.mkdir();other.write_text('',encoding='utf-8');s.b.mkdir();(s.b/'logicquill').symlink_to(other)
  install.link(s.b,str(s.b));s.assertEqual((s.b/'logicquill').resolve(),ROOT/'logicquill.py')
 def test_keeps_anything_else(s):
  s.b.mkdir()
  for make in (lambda p:p.write_text('mine',encoding='utf-8'),lambda p:p.symlink_to('/usr/bin/env')):
   p=s.b/'logicquill';make(p)
   with s.assertRaises(SystemExit):install.link(s.b,str(s.b))
   s.assertTrue(p.is_symlink() or p.read_text(encoding='utf-8')=='mine');p.unlink()
 def test_only_with_the_option(s):
  war=s.t/'d.war';import zipfile
  with zipfile.ZipFile(war,'w') as z:z.writestr('index.html','x')
  sha=__import__('hashlib').sha256(war.read_bytes()).hexdigest()
  run=lambda *a:install.main(['--war',str(war),*a],sha=sha,version='1',dest=s.t/'drawio',bin_dir=s.b)
  with contextlib.redirect_stdout(io.StringIO()):
   run();s.assertFalse(s.b.exists())
   run('--command');s.assertTrue((s.b/'logicquill').is_symlink())

if __name__=='__main__':unittest.main()
