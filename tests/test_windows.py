"""Windows without WSL (docs/windows-decisions.md). Stage 1: files are read and written as UTF-8 whatever the code
page, the browser gets paths separated by /, the command writes UTF-8, text files stay LF. Stage 2: start.bat,
install.bat and the command logicquill as logicquill.cmd; the .bat files themselves are run on Windows only.
Stage 4: the download of draw.io when Python cannot check the certificate."""
import ast,contextlib,io,json,os,shutil,socket,ssl,subprocess,sys,tempfile,time,unittest,urllib.error,urllib.request
from unittest import mock
from pathlib import Path,PureWindowsPath
import install,logicquill,server
from core import files
ROOT=Path(__file__).resolve().parent.parent

def calls_without_encoding(path):
 """Lines of read_text, write_text and open in text mode that leave the encoding to the code page."""
 out=[]
 for n in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
  if not isinstance(n,ast.Call):continue
  f=n.func;name=f.attr if isinstance(f,ast.Attribute) else f.id if isinstance(f,ast.Name) else None
  keys={k.arg for k in n.keywords}
  if name in ('read_text','write_text') and 'encoding' not in keys:out.append(n.lineno)
  if name=='open' and isinstance(f,ast.Name) and 'encoding' not in keys:
   mode=n.args[1].value if len(n.args)>1 and isinstance(n.args[1],ast.Constant) else next((k.value.value for k in n.keywords if k.arg=='mode' and isinstance(k.value,ast.Constant)),'r')
   if 'b' not in mode:out.append(n.lineno)
 return out

class Encoding(unittest.TestCase):
 def test_every_file_names_its_encoding(self):
  # Japanese Windows reads cp932 by default: a drawing with Japanese text could not be opened
  found={str(p.relative_to(ROOT)):calls_without_encoding(p) for p in sorted(ROOT.glob('**/*.py')) if 'drawio' not in p.relative_to(ROOT).parts[:1]}
  known={'server.py':[l for l in found.get('server.py',[]) if 'osrelease' in (ROOT/'server.py').read_text(encoding='utf-8').splitlines()[l-1]]}  # /proc: Linux only
  self.assertEqual({k:v for k,v in found.items() if v and v!=known.get(k)},{})
 def test_command_writes_utf8(self):
  r=subprocess.run([sys.executable,str(ROOT/'logicquill.py'),'guide'],capture_output=True,timeout=30)
  self.assertEqual(r.returncode,0);text=r.stdout.decode('utf-8')
  self.assertIn('回路に入れていない線',text)
 def test_command_reads_utf8_from_stdin(self):
  # a proposal with Japanese text piped in; with no server the command stops after reading it
  with socket.socket() as k:k.bind(('127.0.0.1',0));port=k.getsockname()[1]  # nothing listens there
  r=subprocess.run([sys.executable,str(ROOT/'logicquill.py'),'--port',str(port),'try','-'],input=json.dumps({'message':'シフトレジスタ','ops':[]},ensure_ascii=False).encode('utf-8'),capture_output=True,timeout=30)
  self.assertEqual(r.returncode,1);self.assertIn('does not answer',r.stderr.decode('utf-8'));self.assertNotIn('-:',r.stderr.decode('utf-8'))

class Paths(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.dir=Path(t.name).resolve();self.roots=[self.dir]
 def test_shown_with_slashes(self):
  self.assertEqual(files.shown(PureWindowsPath(r'C:\Users\名前\rtl-projects\a.drawio')),'C:/Users/名前/rtl-projects/a.drawio')
  self.assertEqual(files.shown(Path('/home/a/b.drawio')),'/home/a/b.drawio')
 def test_what_the_browser_gets(self):
  (self.dir/'sub').mkdir();(self.dir/'a.drawio').write_text('<mxfile/>',encoding='utf-8')
  l=files.listing(self.roots,str(self.dir),files.DRAWING);got=[l['dir'],*(x['path'] for x in l['folders']+l['files'])]
  got+=[files.load(self.roots,str(self.dir/'a.drawio'),files.DRAWING)['path'],files.save(self.roots,str(self.dir/'b.drawio'),'<mxfile/>',files.DRAWING)['path'],files.join(self.roots,str(self.dir),'sub/c',files.DRAWING)]
  got.append(server.open_drawing(self.roots,str(self.dir/'a.drawio'))['path'])
  self.assertEqual([p for p in got if '\\' in p],[]);self.assertTrue(all(p.startswith(self.dir.as_posix()) for p in got))
 def test_paths_with_slashes_come_back(self):
  # what the browser sends back is the shown path
  p=files.save(self.roots,files.shown(self.dir/'x.drawio'),'<mxfile/>',files.DRAWING)['path']
  self.assertEqual(files.load(self.roots,p,files.DRAWING)['text'],'<mxfile/>')
 @unittest.skipUnless(os.name=='nt','a drive in a typed name: Windows only')
 def test_a_drive_in_a_typed_name(self):
  # "a:b" is drive a: on Windows; it is refused for its character, as elsewhere
  for n in ('a:b','\\x'):
   with self.assertRaisesRegex(ValueError,'使えない文字'):files.join(self.roots,str(self.dir),n,files.DRAWING)
 def test_a_name_ending_in_a_separator_is_no_name(self):
  for n in ('sub/','sub\\'):
   with self.assertRaisesRegex(ValueError,'名前'):files.join(self.roots,str(self.dir),n,files.DRAWING)

class LineEnds(unittest.TestCase):
 def test_text_files_stay_lf(self):
  a=(ROOT/'.gitattributes').read_text(encoding='utf-8')
  self.assertIn('* text=auto eol=lf',a);self.assertIn('*.bat text eol=crlf',a)
 def test_saved_drawing_is_lf(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t).resolve()/'a.drawio';files.save([p.parent],str(p),'<mxfile>\n</mxfile>\n',files.DRAWING)
   self.assertEqual(p.read_bytes(),b'<mxfile>\n</mxfile>\n')

@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus Verilog not installed')
class DataFiles(unittest.TestCase):
 """Data files of a part are copied for the simulation: Windows may not allow links, and a part that writes its file
 must not change it in the part's folder."""
 def test_written_file_stays_in_the_copy(self):
  from test_v110 import make,port
  from core import parts
  from simulation.run import run
  with tempfile.TemporaryDirectory() as t:
   d=Path(t)/'parts'
   make(d,'wr','module wr(input clk,input [3:0] a,output [3:0] q);\nreg [3:0] m[0:1]; initial begin $readmemh("m.hex",m); m[0]=4\'h9; $writememh("m.hex",m); end\nassign q=m[0]^a;\nendmodule',{'ports':[port('clk',role='clock'),port('a',w=4),port('q','output',4)]},{'m.hex':'1 2\n'})
   g={'version':1,'ports':[{**port('clk',role='clock'),'x':0,'y':0},{**port('a',w=4),'x':0,'y':40},{**port('q','output',4),'x':0,'y':0}],'instances':[{'name':'u','module':'wr','parameters':{},'x':0,'y':0}],'nets':[{'name':'n','driver':'top.a','sinks':['u.a']},{'name':'m','driver':'u.q','sinks':['top.q']}]}
   with parts.use(d):r=run(g,{'cycles':2,'patterns':{'a':[0,1]}})
   q=next(w for w in r['waves'] if w['name']=='q')['events'];self.assertIn('1001',[v for _,v in q])
   self.assertEqual((d/'wr'/'m.hex').read_text(encoding='utf-8'),'1 2\n')

def free_port():
 with socket.socket() as k:k.bind(('127.0.0.1',0));return k.getsockname()[1]

class Scripts(unittest.TestCase):
 def test_names_told_to_the_person(self):
  self.assertEqual((install.script('start',True),install.script('install',True)),('start.bat','install.bat'))
  self.assertEqual((install.script('start',False),install.script('install',False)),('./start.sh','./install.sh'))
  self.assertEqual(install.script('start'),'start.bat' if os.name=='nt' else './start.sh')
 def test_bat_files_are_crlf_and_find_python(self):
  for n,goes in (('start.bat','server.py" --open %*'),('install.bat','install.py" %*')):
   b=(ROOT/n).read_bytes();self.assertNotIn(b'\n',b.replace(b'\r\n',b''),n);t=b.decode('ascii')
   self.assertIn('py -3 -c',t);self.assertIn('sys.version_info < (3, 9)',t);self.assertIn(goes,t)
  self.assertIn('run install.bat first',(ROOT/'start.bat').read_text(encoding='ascii'))
  self.assertIn('winget install Python',(ROOT/'install.bat').read_text(encoding='ascii'))

class IcarusHint(unittest.TestCase):
 def test_windows(self):
  none=lambda n:None
  self.assertIn('winget install Icarus.Verilog',install.icarus('windows',none,False))
  for got in (install.icarus('windows',none,False),install.icarus('windows',none,True)):self.assertIn(f'add {install.WINDOWS_ICARUS} to Path',got)  # winget does not
  self.assertIn('but not on PATH',install.icarus('windows',none,True));self.assertEqual(install.icarus('windows',lambda n:n),'Icarus Verilog: found')
  self.assertEqual(install.icarus('apt',none,True),'Icarus Verilog is missing: drawing works, simulation does not. Install it with:\n  sudo apt install iverilog')

class CommandFile(unittest.TestCase):
 def setUp(self):t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.t=Path(t.name);self.b=self.t/'bin'
 def test_made_and_on_path(self):
  out=install.link(self.b,str(self.b),windows=True);f=self.b/'logicquill.cmd'
  self.assertNotIn('not on PATH',out);self.assertIn(str(f),out)
  b=f.read_bytes();self.assertNotIn(b'\n',b.replace(b'\r\n',b''));t=b.decode('utf-8')
  self.assertIn(install.CMD_MARK,t);self.assertIn('set LOGICQUILL_COMMAND=logicquill',t)
  self.assertIn(f'"{sys.executable}" "{install.ROOT/"logicquill.py"}" %*',t)
 def test_not_on_path(self):self.assertIn('environment variables',install.link(self.b,str(self.t/'other'),windows=True))
 def test_made_again_but_nothing_else_replaced(self):
  install.link(self.b,'',windows=True);install.link(self.b,'',windows=True)
  (self.b/'logicquill.cmd').write_text('@echo off\r\nmine\r\n',encoding='utf-8')
  with self.assertRaisesRegex(SystemExit,'not made by LogicQuill'):install.link(self.b,'',windows=True)
  self.assertIn('mine',(self.b/'logicquill.cmd').read_text(encoding='utf-8'))

class GuideCall(unittest.TestCase):
 def head(self,**env):
  old={k:os.environ.get(k) for k in env};os.environ.update(env)
  try:return logicquill.guide(windows=True).splitlines()[0]
  finally:
   for k,v in old.items():
    if v is None:os.environ.pop(k,None)
    else:os.environ[k]=v
 def test_quoted_for_every_shell_of_windows(self):
  self.assertIn(f'`"{sys.executable}" "{logicquill.HERE/"logicquill.py"}"`',self.head(LOGICQUILL_COMMAND=''))
 def test_through_logicquill_cmd(self):self.assertIn('`logicquill`',self.head(LOGICQUILL_COMMAND='logicquill'))

class Download(unittest.TestCase):
 """Stage 4: Python on Windows could not check the certificate of GitHub's download site (its root was not yet
 fetched by Windows), curl.exe of Windows could: then install.py downloads with curl.exe; the checksum stays."""
 def run_fetch(self,error,windows,curl_code=0):
  ran=[]
  def get(url,to):raise error
  def run(cmd):ran.append(cmd);Path(cmd[-2]).write_bytes(b'war');return subprocess.CompletedProcess(cmd,curl_code)
  with tempfile.TemporaryDirectory() as t,mock.patch.object(install,'get',get),mock.patch.object(install.shutil,'which',lambda n:'C:/Windows/System32/curl.exe'),\
    mock.patch.object(install.subprocess,'run',run),contextlib.redirect_stdout(io.StringIO()):
   to=Path(t)/'draw.war';install.fetch('https://example.org/draw.war',to,windows=windows)
   return ran,to.read_bytes()
 def cert(self):return urllib.error.URLError(ssl.SSLCertVerificationError(1,'certificate verify failed'))
 def test_curl_after_a_certificate_error_on_windows(self):
  ran,got=self.run_fetch(self.cert(),True)
  self.assertEqual(ran,[['C:/Windows/System32/curl.exe','-fL','--retry','2','-o',ran[0][-2],'https://example.org/draw.war']]);self.assertEqual(got,b'war')
 def test_not_elsewhere_or_for_other_errors(self):
  with self.assertRaises(urllib.error.URLError):self.run_fetch(self.cert(),False)
  with self.assertRaises(urllib.error.URLError):self.run_fetch(urllib.error.URLError('no network'),True)
 def test_curl_failing_is_told(self):
  with self.assertRaisesRegex(OSError,'curl.exe failed'):self.run_fetch(self.cert(),True,curl_code=60)
 def test_the_checksum_is_still_checked(self):
  with tempfile.TemporaryDirectory() as t,mock.patch.object(install,'fetch',lambda u,to:Path(to).write_bytes(b'not draw.io')),\
    contextlib.redirect_stdout(io.StringIO()),self.assertRaisesRegex(SystemExit,'checksum differs'):
   install.main([],dest=Path(t)/'drawio')

@unittest.skipUnless(os.name=='nt','the .bat files run on Windows')
class OnWindows(unittest.TestCase):
 def run_bat(self,bat,*args,env=None):
  return subprocess.run(['cmd','/c',str(bat),*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=60,env=env)
 def test_install_bat_help(self):
  r=self.run_bat(ROOT/'install.bat','--help');self.assertEqual(r.returncode,0,r.stderr);self.assertIn('--war',r.stdout)
 def test_start_bat_unprepared(self):
  with tempfile.TemporaryDirectory() as t:
   shutil.copy(ROOT/'start.bat',t)  # a folder without drawio/
   r=self.run_bat(Path(t)/'start.bat',env={k:v for k,v in os.environ.items() if k!='RTL_DRAWIO_DIR'})
   self.assertEqual(r.returncode,1);self.assertIn('install.bat',r.stderr)
 def test_start_bat_serves(self):
  t=Path(tempfile.mkdtemp());(t/'index.html').write_text('drawio here',encoding='utf-8');p=free_port()
  q=subprocess.Popen(['cmd','/c',str(ROOT/'start.bat'),'--port',str(p),'--no-open'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env={**os.environ,'RTL_DRAWIO_DIR':str(t)})
  try:
   for _ in range(100):
    try:
     with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f'http://127.0.0.1:{p}/drawio/index.html',timeout=2) as r:self.assertEqual(r.read(),b'drawio here');break
    except OSError:time.sleep(0.1)
   else:self.fail('start.bat did not serve')
  finally:subprocess.run(['taskkill','/F','/T','/PID',str(q.pid)],capture_output=True);q.wait(10);shutil.rmtree(t,ignore_errors=True)
 def test_logicquill_cmd(self):
  with tempfile.TemporaryDirectory() as t:
   b=Path(t)/'bin';install.link(b,'')
   r=subprocess.run(['cmd','/c',str(b/'logicquill.cmd'),'guide'],cwd=t,capture_output=True,timeout=60)
   self.assertEqual(r.returncode,0,r.stderr);out=r.stdout.decode('utf-8')
   self.assertTrue(out.startswith('(This command: `logicquill`'),out[:200]);self.assertIn('回路に入れていない線',out)
   with socket.socket() as k:k.bind(('127.0.0.1',0));port=k.getsockname()[1]
   r=subprocess.run(['cmd','/c',str(b/'logicquill.cmd'),'--port',str(port),'status'],cwd=t,capture_output=True,timeout=60)
   self.assertEqual(r.returncode,1);self.assertIn('start.bat',r.stderr.decode('utf-8'))

if __name__=='__main__':unittest.main()
