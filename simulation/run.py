import shutil,subprocess,tempfile,re
from pathlib import Path
from core.ir import ROOT,active
from adapters.rtl import generate,rng

def run(d,scenario):
 if not shutil.which('iverilog') or not shutil.which('vvp'): raise ValueError('Install Icarus Verilog (iverilog and vvp on PATH)')
 cycles=int(scenario.get('cycles',16)); period=int(scenario.get('period',10)); patterns=dict(scenario.get('patterns',{}))
 # Defaults: the clock is the top port with role clock; reset ports with no pattern are asserted for the first cycle.
 clock=scenario.get('clock') or next((p['name'] for p in d['ports'] if p.get('role')=='clock' and p['direction']=='input'),'clk')
 for p in d['ports']:
  if p.get('role')=='reset' and p['direction']=='input' and p['name'] not in patterns:patterns[p['name']]=[0,1] if active(p)=='low' else [1,0]
 if not 1<=cycles<=200 or period<2 or period%2: raise ValueError('cycles 1..200; even period >=2 ns')
 ports=d['ports']; inputs={p['name']:p for p in ports if p['direction']=='input'}
 if clock not in inputs or inputs[clock]['width']!=1: raise ValueError('Clock must be a 1-bit input')
 lines=['`timescale 1ns/1ps','module tb;']+[f"{'reg' if p['direction']=='input' else 'wire'} {rng(p['width'])}{p['name']};" for p in ports];lines+=['top dut ('+', '.join(f".{p['name']}({p['name']})" for p in ports)+');',f'initial {clock}=0;',f'always #{period//2} {clock}=~{clock};','initial begin','$dumpfile("wave.vcd"); $dumpvars(0,dut);']
 for cycle in range(cycles):
  for n,p in inputs.items():
   if n==clock: continue
   vals=patterns.get(n,[0]); v=vals[min(cycle,len(vals)-1)] if vals else 0
   if type(v)!=int or not 0<=v<2**p['width']: raise ValueError('Invalid stimulus '+n)
   lines.append(f'{n} = {p["width"]}\'d{v};')
  lines.append(f'#{period};')
 lines+=['$finish; end','endmodule'];tb='\n'.join(lines)
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);(p/'top.sv').write_text(generate(d));(p/'tb.sv').write_text(tb); files=[str(ROOT/'components'/m/(m+'.sv')) for m in sorted({i['module'] for i in d['instances']})]
  for cmd in [['iverilog','-g2012','-s','tb','-o','sim','top.sv','tb.sv',*files],['vvp','sim']]:
   result=subprocess.run(cmd,cwd=p,capture_output=True,text=True,timeout=15)
   if result.returncode: raise ValueError(result.stderr or result.stdout)
  vcd=(p/'wave.vcd').read_text();return {'vcd':vcd,'tb':tb,'signals':parse(vcd)}
def parse(vcd):
 scope=[]; names={}; events={}; t=0
 for line in vcd.splitlines():
  a=line.strip().split();
  if not a:continue
  if a[0]=='$scope':scope.append(a[2])
  elif a[0]=='$upscope':scope.pop()
  elif a[0]=='$var':names.setdefault(a[3],[]).append('.'.join(scope+[a[4]]));events.setdefault(a[3],[])
  elif a[0].startswith('#'):t=int(a[0][1:])
  elif a[0][0] in '01xz' and a[0][1:] in events:events[a[0][1:]].append([t,a[0][0]])
  elif a[0][0]=='b' and len(a)==2 and a[1] in events:events[a[1]].append([t,a[0][1:]])
 return [{'name':n,'events':events[k]} for k,ns in names.items() for n in ns]
