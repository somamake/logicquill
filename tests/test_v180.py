"""v1.8.0: the tool is called LogicQuill; the old name LogicInk is left only in the history of changes."""
import os,re,socket,subprocess,sys,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

class Name(unittest.TestCase):
 def files(self):
  out=subprocess.run(['git','ls-files'],cwd=ROOT,capture_output=True,text=True)
  if out.returncode:self.skipTest('not a git checkout')
  return [ROOT/f for f in out.stdout.split() if (ROOT/f).is_file()]
 def test_old_name_only_in_history(self):
  old=[f.relative_to(ROOT).as_posix() for f in self.files() if f.name!='CHANGELOG.md' and f.name!=Path(__file__).name and re.search(rb'(?i)logic[ _-]?ink',f.read_bytes())]
  self.assertEqual(old,[])
 def test_new_name_shown(self):
  self.assertIn('<title>LogicQuill v',(ROOT/'frontend/index.html').read_text(encoding='utf-8'))
  self.assertTrue((ROOT/'README.md').read_text(encoding='utf-8').startswith('# LogicQuill'))
 def test_command(self):
  self.assertFalse((ROOT/'logicink.py').exists())
  r=subprocess.run([sys.executable,str(ROOT/'logicquill.py'),'--help'],capture_output=True,text=True,encoding='utf-8',timeout=30)
  self.assertEqual(r.returncode,0,r.stderr)
 def test_port_variable(self):
  # a port nothing listens on: the command must take it from LOGICQUILL_PORT and say it cannot reach it
  with socket.socket() as k:k.bind(('127.0.0.1',0));port=k.getsockname()[1]
  r=subprocess.run([sys.executable,str(ROOT/'logicquill.py'),'status'],capture_output=True,text=True,encoding='utf-8',timeout=30,env={**os.environ,'LOGICQUILL_PORT':str(port)})
  self.assertEqual(r.returncode,1);self.assertIn(f'does not answer on port {port}',r.stderr)

if __name__=='__main__':unittest.main()
