"""v1.9.0: install.sh puts draw.io into drawio/, start.sh starts and opens the browser, AGENTS.md leads an AI to its guide."""
import contextlib,hashlib,io,os,shutil,socket,subprocess,sys,tempfile,threading,time,unittest,urllib.request,zipfile
from pathlib import Path
import install,server
from platforms import POSIX,CAN_LINK
ROOT=Path(__file__).resolve().parent.parent

def war(path,files=None):
 with zipfile.ZipFile(path,'w') as z:
  for n,t in (files or {'index.html':'<html>draw.io</html>','js/app.min.js':'//'}).items():z.writestr(n,t)
 return hashlib.sha256(Path(path).read_bytes()).hexdigest()

class Install(unittest.TestCase):
 def setUp(s):
  s.t=Path(tempfile.mkdtemp());s.dest=s.t/'drawio';s.war=s.t/'draw.war';s.sha=war(s.war)
 def tearDown(s):shutil.rmtree(s.t)
 def run_(s,*args,url=None,sha=None):
  out=io.StringIO()
  with contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):install.main(list(args),url=url or s.war.as_uri(),sha=sha or s.sha,version='9.9.9',dest=s.dest)
  return out.getvalue()
 def test_download_check_unpack(s):
  out=s.run_()  # file:// goes through the same download code as https://
  s.assertIn('draw.io 9.9.9 is in',out);s.assertEqual((s.dest/'js/app.min.js').read_text(encoding='utf-8'),'//');s.assertEqual(install.installed(s.dest),'9.9.9')
  s.assertEqual(sorted(p.name for p in s.t.iterdir()),['draw.war','drawio'])  # nothing left over
 def test_second_run_downloads_nothing(s):
  s.run_();s.assertIn('already',s.run_(url='file:///nothing/here'))
 def test_wrong_file_installs_nothing(s):
  s.run_();(s.dest/'mine').write_text('kept',encoding='utf-8')
  with s.assertRaises(SystemExit) as e:s.run_('--force',sha='0'*64)
  s.assertIn('checksum differs',str(e.exception));s.assertEqual((s.dest/'mine').read_text(encoding='utf-8'),'kept')
 def test_not_drawio(s):
  other=s.t/'other.war';sha=war(other,{'readme.txt':'x'})
  with s.assertRaises(SystemExit) as e:s.run_('--war',str(other),sha=sha)
  s.assertIn('no index.html',str(e.exception));s.assertFalse(s.dest.exists());s.assertEqual([p.name for p in s.t.iterdir() if p.name.startswith('.')],[])
 def test_local_file_and_force(s):
  s.run_('--war',str(s.war),url='file:///nothing/here');s.assertTrue((s.dest/'index.html').is_file())
  s.assertIn('is in',s.run_('--force'))
 def test_download_fails(s):
  with s.assertRaises(SystemExit) as e:s.run_(url='file:///nothing/here')
  s.assertIn('--war',str(e.exception))
 def test_paths_outside_are_not_written(s):
  bad=s.t/'bad.war';sha=war(bad,{'index.html':'x','../escaped.txt':'x','/abs.txt':'x'});s.run_('--war',str(bad),sha=sha)
  s.assertFalse((s.t/'escaped.txt').exists());s.assertTrue((s.dest/'escaped.txt').is_file())  # kept inside drawio/
 def test_icarus_hint(s):
  s.assertEqual(install.icarus_hint('apt'),'sudo apt install iverilog');s.assertEqual(install.icarus_hint('mac'),'brew install icarus-verilog');s.assertIn('http',install.icarus_hint(None))
 def test_pinned_release(s):
  s.assertEqual(install.URL,f'https://github.com/jgraph/drawio/releases/download/v{install.VERSION}/draw.war');s.assertRegex(install.SHA256,'^[0-9a-f]{64}$')

class Start(unittest.TestCase):
 def test_browser_command(s):
  w=lambda have:(lambda n:'/x/'+n if n in have else None)
  s.assertEqual(server.opener('u','5.15-microsoft-standard-WSL2',w({'wslview','explorer.exe'})),['wslview','u'])
  s.assertEqual(server.opener('u','6.18-microsoft-standard-WSL2',w({'explorer.exe'})),['explorer.exe','u'])
  s.assertIsNone(server.opener('u','6.8.0-generic',w({'explorer.exe'})))  # not WSL: Python's webbrowser
 def test_no_drawio(s):
  t=tempfile.mkdtemp()
  try:
   err=io.StringIO()
   with contextlib.redirect_stderr(err),s.assertRaises(SystemExit):server.main(['--drawio',t])
   s.assertIn(install.script('install'),err.getvalue())
  finally:shutil.rmtree(t)
 def test_default_drawio_folder(s):
  e={k:v for k,v in os.environ.items() if k!='RTL_DRAWIO_DIR'}
  r=subprocess.run([sys.executable,'-c','import server,sys;sys.argv=["server.py","--help"];server.main()'],cwd=ROOT,capture_output=True,text=True,encoding='utf-8',env=e)
  s.assertIn('install.sh',r.stdout)
 def test_port_taken(s):
  t=Path(tempfile.mkdtemp());(t/'index.html').write_text('x',encoding='utf-8')
  try:
   with socket.socket() as k:
    k.bind(('127.0.0.1',0));k.listen();p=k.getsockname()[1]
    with s.assertRaises(SystemExit) as e:server.main(['--drawio',str(t),'--port',str(p)])
   s.assertIn('may be running already',str(e.exception))
  finally:shutil.rmtree(t)
 @unittest.skipUnless(POSIX,'start.sh and install.sh are for Linux and macOS')
 def test_start_sh(s):
  for f in ('start.sh','install.sh'):
   s.assertTrue(os.access(ROOT/f,os.X_OK),f);s.assertEqual(subprocess.run(['sh','-n',str(ROOT/f)]).returncode,0,f)
  t=Path(tempfile.mkdtemp())
  try:
   shutil.copy(ROOT/'start.sh',t)  # a folder without drawio/
   r=subprocess.run(['sh',str(t/'start.sh')],capture_output=True,text=True,env={k:v for k,v in os.environ.items() if k!='RTL_DRAWIO_DIR'})
   s.assertEqual(r.returncode,1);s.assertIn('./install.sh',r.stderr)
  finally:shutil.rmtree(t)
 @unittest.skipUnless(POSIX,'start.sh and install.sh are for Linux and macOS')
 def test_start_sh_serves(s):
  t=Path(tempfile.mkdtemp());(t/'index.html').write_text('drawio here',encoding='utf-8')
  with socket.socket() as k:k.bind(('127.0.0.1',0));p=k.getsockname()[1]
  q=subprocess.Popen(['sh',str(ROOT/'start.sh'),'--port',str(p),'--no-open'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,env={**os.environ,'RTL_DRAWIO_DIR':str(t)})
  try:
   for _ in range(50):
    try:
     with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f'http://127.0.0.1:{p}/drawio/index.html',timeout=2) as r:s.assertEqual(r.read(),b'drawio here');break
    except OSError:time.sleep(0.1)
   else:s.fail('start.sh did not serve')
  finally:q.terminate();q.wait(10);q.stdout.close();shutil.rmtree(t)
 @unittest.skipUnless(POSIX,'start.sh and install.sh are for Linux and macOS')
 def test_install_sh_help(s):
  r=subprocess.run(['sh',str(ROOT/'install.sh'),'--help'],capture_output=True,text=True);s.assertEqual(r.returncode,0);s.assertIn('--war',r.stdout)

class Agents(unittest.TestCase):
 def test_agents_md_leads_to_the_guide(s):
  t=(ROOT/'AGENTS.md').read_text(encoding='utf-8');first=t[:t.index('# Development rules')]
  for w in ('docs/ai-guide.md','logicquill.py','./start.sh','docs/usage-ja.md'):s.assertIn(w,first)
  s.assertIn('@AGENTS.md',(ROOT/'CLAUDE.md').read_text(encoding='utf-8'))
 def test_drawio_not_in_git(s):
  r=subprocess.run(['git','check-ignore','-q','drawio/index.html'],cwd=ROOT)
  if r.returncode==128:s.skipTest('not a git checkout')
  s.assertEqual(r.returncode,0)

if __name__=='__main__':unittest.main()
