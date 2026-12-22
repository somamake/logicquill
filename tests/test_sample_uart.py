"""The sample uart_tx: a design specification with every kind of page. The circuit, its scenarios and its timing charts are compared
with the specification as it is written on the page 仕様, put down here independently of the drawing."""
import json,random,re,shutil,sys,unittest,xml.etree.ElementTree as E
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
import assist
from adapters import drawio as D,sketch,timing
from simulation.run import run
TEXT=(ROOT/'examples'/'uart_tx.drawio').read_text(encoding='utf-8');PAGES={p['name']:p for p in D.pages(TEXT)};SC=ROOT/'examples'/'scenarios'
BIT=4
def spec(n,valid,data,abort):
 """Per cycle, just before the clock edge: state, ready, done, tx. 1 bit = 4 cycles; start 0, 8 bits from the lowest, even parity,
 stop 1; tx is one cycle behind the state; abort passes two flip-flops; cycle 0 is reset."""
 at=lambda p,k:p[k] if k<len(p) else p[-1]
 out=[];left=0;bits=[];line=1
 for k in range(n):
  slot=(11*BIT-left)//BIT if left else None;stop=k>2 and at(abort,k-2)
  out.append({'state':'IDLE' if not left else 'START' if slot==0 else 'DATA' if slot<9 else 'PARITY' if slot==9 else 'STOP','ready':int(not left),'done':int(left==1 and not stop),'tx':line})
  if k==0:continue
  line=bits[slot] if left else 1
  if left:left=0 if stop else left-1
  elif at(valid,k):b=[at(data,k)>>i&1 for i in range(8)];bits=[0,*b,sum(b)%2,1];left=11*BIT
 return out
def scenario(name):
 p=PAGES[name];return json.loads((SC/'uart_tx.json' if p['top'] else SC/'uart_tx'/(p['id']+'.json')).read_text(encoding='utf-8'))
def at(row,p):return next(v[1] for v in reversed(row) if v[0]<=p)

class Document(unittest.TestCase):
 def test_pages(self):
  self.assertEqual(list(PAGES),['仕様','構成図','uart_tx','tx_ctrl','bit_timer','bit_count','tx_data','波形 1 フレーム','波形 受け付け','波形 中止','確認']);self.assertEqual([n for n,p in PAGES.items() if p['top']],['uart_tx'])
  for n,p in PAGES.items():
   with self.subTest(n):c=assist.check(TEXT,p['index']);self.assertEqual((c['errors'],c['warnings']),([],[]))
 def test_links(self):
  ids={p['id'] for p in PAGES.values()};found=re.findall(r'data:page/id,([^"&]+)',TEXT);self.assertTrue(set(found)<=ids);self.assertEqual(set(found),ids)
 def test_files_of_scenarios(self):self.assertEqual({p.stem for p in (SC/'uart_tx').glob('*.json')},{PAGES[n]['id'] for n in ('tx_ctrl','bit_timer','bit_count','tx_data')})
 def test_told_to_the_ai(self):
  b=assist.drawn(TEXT,PAGES['構成図']['index'])['sketch'];self.assertTrue(any(a.get('text')=='data[7:0]' and a['from']=='送る側の回路' and a['to'].endswith('tx_data') for a in b['arrows']))
  ports=next(x['text'] for x in sketch.read(TEXT,0)['boxes'] if 'rst_n' in x.get('text',''));self.assertIn('valid 入力 1 送りたいデータがある',ports)  # cells of a table stay apart
 def test_table_of_ports(self):
  t=next(x['text'] for x in sketch.read(TEXT,0)['boxes'] if 'rst_n' in x.get('text',''));rows=[l.split()[:3] for l in t.split('\n')[1:]]
  self.assertEqual(sorted(rows),sorted([p['name'],'入力' if p['direction']=='input' else '出力',str(p['width'])] for p in D.load(TEXT)['ports']))

@unittest.skipUnless(shutil.which('iverilog'),'Icarus Verilog not installed')
class Circuit(unittest.TestCase):
 def test_scenarios(self):
  for n in ('uart_tx','tx_ctrl','bit_timer','bit_count','tx_data'):
   with self.subTest(n):
    sc=scenario(n);e=run(D.load(TEXT,PAGES[n]['index']),sc)['expect'];self.assertEqual((e['failures'],e['unknown']),([],[]));self.assertEqual(e['checked'],sum(v is not None for l in sc['expect'].values() for v in l))
 def test_scenario_of_the_top_follows_the_specification(self):
  sc=scenario('uart_tx');p=sc['patterns'];w=spec(sc['cycles'],p['valid'],p['data'],p['abort'])
  for n,v in sc['expect'].items():self.assertEqual(v,[x[n] for x in w],n)
  self.assertEqual(sum(sc['expect']['done']),3)  # two frames, one aborted, one more
 def test_random(self):
  d=D.load(TEXT);rnd=random.Random(3)
  for t in range(8):
   n=200;v=[int(rnd.random()<.3) for _ in range(n)];b=[rnd.randrange(256) for _ in range(n)];a=[int(rnd.random()<.02*(t%2)) for _ in range(n)];w=spec(n,v,b,a)
   e=run(d,{'cycles':n,'period':10,'patterns':{'valid':v,'data':b,'abort':a},'expect':{k:[x[k] for x in w] for k in ('ready','done','tx')}})['expect'];self.assertEqual((e['checked'],e['failures']),(3*n,[]),t)

class Charts(unittest.TestCase):
 """Each position of a chart is a cycle of the specification."""
 def compare(self,name,w,cycle,rows,step=1):
  t=timing.read(TEXT,PAGES[name]['index']);s=t['signals'];self.assertIsInstance(w,list)
  for k in range(round(t['end']/step)):
   for r in rows:self.assertEqual(at(s[r],k*step),w[cycle(k)][r],(name,r,k*step))
  return s,t
 def test_frame(self):
  s,t=self.compare('波形 1 フレーム',spec(54,[0]*4+[1,0],[0xA5],[0]),lambda k:k+1,('ready','done','state','tx'),.25);self.assertEqual(t['grid'],'1 bit')
  bits=[[p,v] for p,v in s['内容'] if v];self.assertEqual(bits,[[1.25+i,v] for i,v in enumerate(['S',*[f'D{i}' for i in range(8)],'P','E'])])
 def test_accept(self):
  v=[0,0,1]+[0]*42+[1]*3+[0];w=spec(60,v,[0xA5]*10+[0x3C],[0]);c=lambda k:k if k<9 else k+36
  for k,x in enumerate(w):x['valid']=v[k] if k<len(v) else 0;x['load']=x['valid']&x['ready']
  s,_=self.compare('波形 受け付け',w,c,('valid','ready','load','state','done','tx'));self.assertEqual([at(s['data'],k) for k in range(15) if at(s['load'],k)],['A5','3C'])
 def test_abort(self):
  w=spec(40,[0,0,1,0],[0],[0]*12+[1,1,0]);s,_=self.compare('波形 中止',w,lambda k:k+10,('state','ready','done','tx'));self.assertEqual(s['abort_s'],[[0,0],[4,1],[6,0]])
if __name__=='__main__':unittest.main()
