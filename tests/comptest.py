"""Component unit-test harness: drives the versioned RTL in components/ on Icarus with vectors and returns
what the RTL produced. The expected values come from small Python reference functions in the tests
(test oracles only; simulation always runs the real RTL)."""
import subprocess,tempfile
from pathlib import Path
from core.ir import ROOT,library
from adapters.rtl import literal

def _widths(module,params):
 m=library()[module];ps={**m['parameters'],**params}
 return m,ps,{p['name']:(ps[p['width']] if isinstance(p['width'],str) else p['width']) for p in m['ports']}

def _bench(module,params,body):
 m,ps,w=_widths(module,params);ins=[p['name'] for p in m['ports'] if p['direction']=='input'];outs=[p['name'] for p in m['ports'] if p['direction']=='output']
 rng=lambda n:f'[{w[n]-1}:0] ' if w[n]>1 else ''
 lines=['module tb;',*[f'reg {rng(n)}{n};' for n in ins],*[f'wire {rng(n)}{n};' for n in outs],
        f'{module} #('+', '.join(f'.{k}({literal(v)})' for k,v in params.items())+') dut ('+', '.join(f'.{n}({n})' for n in ins+outs)+');',
        'initial begin',*body(ins,outs,w),'$finish;','end','endmodule']
 with tempfile.TemporaryDirectory() as tmp:
  (Path(tmp)/'tb.sv').write_text('\n'.join(lines))
  subprocess.run(['iverilog','-g2012','-o',tmp+'/sim',tmp+'/tb.sv',str(ROOT/'components'/module/(module+'.sv'))],check=True,capture_output=True,text=True)
  out=subprocess.run(['vvp',tmp+'/sim'],capture_output=True,text=True,check=True).stdout
 rows=[l.split() for l in out.splitlines() if l.startswith('@ ')]
 return [{n:int(v) for n,v in zip(outs,r[1:])} for r in rows]

def show(outs):return '$display("@ '+' '.join(['%0d']*len(outs))+'", '+', '.join(outs)+');'

def combinational(module,params,vectors):
 """vectors: [{input: value}] -> [{output: value}] after each vector settles."""
 def body(ins,outs,w):
  return [' '.join(f'{n} = {v};' for n,v in vec.items())+' #1 '+show(outs) for vec in vectors]
 return _bench(module,params,body)

def sequential(module,params,steps,clock='clk'):
 """steps: [{input: value, '_edge': False}] -> outputs after each step. A step sets its inputs while the
 clock is low, waits, then (unless _edge is False) gives one rising edge; outputs are sampled 1 ns later."""
 def body(ins,outs,w):
  b=[f'{clock} = 0;']
  for st in steps:
   sets=' '.join(f'{n} = {v};' for n,v in st.items() if not n.startswith('_'))
   b.append(f'{sets} #2 '+(f'{clock} = 1; #1 '+show(outs)+f' #2 {clock} = 0;' if st.get('_edge',True) else show(outs)))
  return b
 return _bench(module,params,body)
