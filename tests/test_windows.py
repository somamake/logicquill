"""Windows without WSL, stage 1 (docs/windows-decisions.md): files are read and written as UTF-8 whatever the code
page, the browser gets paths separated by /, the command writes UTF-8, text files stay LF."""
import ast,json,socket,subprocess,sys,tempfile,unittest
from pathlib import Path,PureWindowsPath
import server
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

if __name__=='__main__':unittest.main()
