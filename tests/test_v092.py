"""v0.9.2: more samples. Each sample (examples/*.json design or *.drawio drawing) has a scenario in
examples/scenarios/ and is simulated on Icarus and checked cycle by cycle against a Python model."""
import unittest,json,shutil,threading,urllib.request
from http.server import ThreadingHTTPServer
from core.ir import ROOT,validate
from adapters import drawio
from simulation.run import run
import server

ICARUS=shutil.which('iverilog') and shutil.which('vvp')
def pat(sc,n,k):v=sc.get('patterns',{}).get(n,[0]);return v[min(k,len(v)-1)]
# Models: state after the clock edge of cycle k (inputs of cycle k; reset is asserted in cycle 0).
def steps(sc,step,state):
 for k in range(sc['cycles']):
  if k:state=step(state,k)
  yield state
def shift(sc):
 for r in steps(sc,lambda r,k:[pat(sc,'din',k)]+r[:3],[0]*4):yield {'dout':r[3]}
def edge(sc):
 for s1,s2,p in steps(sc,lambda s,k:(pat(sc,'btn',k),s[0],s[1]),(0,0,0)):yield {'rise':s2&(1-p)}
def lfsr(sc):
 for q in steps(sc,lambda q,k:((q<<1)&14)|(1-(((q>>3)^(q>>2))&1)),0):yield {'q':q}
def accumulator(sc):
 for a in steps(sc,lambda a,k:0 if pat(sc,'clr',k) else (a+pat(sc,'a',k))&15,0):yield {'acc':a}
def bits(sc):
 for q in steps(sc,lambda q,k:(q+pat(sc,'en',k))&15,0):yield {'swap':((q&3)<<2)|(q>>2),'ge12':int(q>=12)}
def demo(sc):
 # counter (WIDTH 3) -> comparator (== 3) -> DFF
 def step(s,k):c,o=s;return ((c+pat(sc,'en',k))&7,int(c==3))
 for c,o in steps(sc,step,(0,0)):yield {'out':o}
def ripple(sc):
 # ripple counter: stage i toggles on the rising edge of stage i-1's output
 def step(q,k):
  q=list(q);q[0]^=1;i=0
  while i<2 and q[i]==1:i+=1;q[i]^=1     # previous stage went 0 -> 1
  return tuple(q)
 for q in steps(sc,step,(0,0,0)):yield {'q0':q[0],'q1':q[1],'q2':q[2]}
def hier_adder(sc):
 # top -> adder4 -> full_adder -> half_adder (combinational sum/cout), reg4 registers the sum
 def f(k):return pat(sc,'a',k)+pat(sc,'b',k)+pat(sc,'cin',k)
 for k in range(sc['cycles']):yield {'sum':f(k)&15,'cout':f(k)>>4,'q':0 if k==0 else f(k)&15}
MODELS={'hier_adder':hier_adder,'shift':shift,'edge':edge,'lfsr':lfsr,'accumulator':accumulator,'bits':bits,'demo':demo,'ripple':ripple}

def scenario(n):return json.loads((ROOT/'examples'/'scenarios'/(n+'.json')).read_text(encoding='utf-8'))

class Samples(unittest.TestCase):
 def test_every_sample_is_valid_and_roundtrips(self):
  names=server.examples();self.assertTrue({'shift','lfsr','edge','accumulator','bits','demo','ripple'}<=set(names))
  for n,f in names.items():
   with self.subTest(n):
    d=server.example_design(f);self.assertEqual(validate(d)[0],[])
    x=f.read_text(encoding='utf-8') if f.suffix=='.drawio' else drawio.export(d)
    self.assertEqual(drawio.load(x),d);self.assertEqual(drawio.load(drawio.export(d)),d)
    self.assertEqual(drawio.check(x,next((p['index'] for p in drawio.pages(x) if p['top']),0))['errors'],[])
    self.assertIsInstance(scenario(n),dict)
 def test_feedback_waypoints_survive_tidy(self):
  for n in ('lfsr','accumulator'):
   x=(ROOT/'examples'/(n+'.drawio')).read_text(encoding='utf-8');t=drawio.tidy(x,0)['text']
   self.assertEqual(drawio.tidy(x,0)['changes'],[],n);self.assertIn('as="points"',t,n);self.assertEqual(drawio.load(t),drawio.load(x))

 @unittest.skipUnless(ICARUS,'Icarus Verilog not installed')
 def test_samples_on_icarus(self):
  for n,f in server.examples().items():
   if n=='uart_tx':continue  # tests/test_sample_uart.py
   with self.subTest(n):
    self.assertIn(n,MODELS,'sample without a model: '+n)
    sc=scenario(n);r=run(server.example_design(f),sc);s={v['name']:v['events'] for v in r['signals']}
    def at(ev,t):return int([v for tt,v in ev if tt<=t][-1],2)
    for k,exp in enumerate(MODELS[n](sc)):
     for p,v in exp.items():self.assertEqual(at(s['tb.dut.'+p],(10*k+8)*1000),v,(n,k,p))

 def test_example_file_endpoint(self):
  handler=type('H',(server.Handler,),{'log_message':lambda *a:None})
  httpd=ThreadingHTTPServer(('127.0.0.1',0),handler);threading.Thread(target=httpd.serve_forever,daemon=True).start()
  self.addCleanup(httpd.server_close);self.addCleanup(httpd.shutdown);base=f'http://127.0.0.1:{httpd.server_address[1]}'
  get=lambda u:json.loads(urllib.request.urlopen(base+u).read())
  self.assertIn('lfsr',get('/api/examples'))
  r=get('/api/example-file?name=lfsr');self.assertEqual(r['scenario'],scenario('lfsr'));self.assertIn('as="points"',r['text'])
  r=get('/api/example-file?name=shift');self.assertEqual(drawio.load(r['text']),drawio.load(drawio.list_all_params(drawio.export(get('/api/example?name=shift')))))
  self.assertEqual(get('/api/example?name=lfsr'),drawio.load((ROOT/'examples'/'lfsr.drawio').read_text(encoding='utf-8')))
  with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(base+'/api/example-file?name=../server')

if __name__=='__main__':unittest.main()
