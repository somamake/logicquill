import shutil,subprocess,tempfile,re
from pathlib import Path
from core.ir import active,library,part_dir,resolve,PROJECT
from adapters.rtl import generate,rng,components_used
from adapters import verilog
from simulation import expect
from core import fsm

def run(d,scenario):
 if not shutil.which('iverilog') or not shutil.which('vvp'): raise ValueError('Install Icarus Verilog (iverilog and vvp on PATH)')
 cycles=int(scenario.get('cycles',16)); period=int(scenario.get('period',10)); patterns=dict(scenario.get('patterns',{}))
 # Defaults: the clock is the top port with role clock; reset ports with no pattern are asserted for the first cycle.
 clock=scenario.get('clock') or next((p['name'] for p in d['ports'] if p.get('role')=='clock' and p['direction']=='input'),'clk')
 for p in d['ports']:
  if p.get('role')=='reset' and p['direction']=='input' and p['name'] not in patterns:patterns[p['name']]=[0,1] if active(p)=='low' else [1,0]
 if not 1<=cycles<=200 or period<2 or period%2: raise ValueError('cycles 1..200; even period >=2 ns')
 wanted=expect.check(d,scenario,cycles)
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
 bad=verilog.part_errors(d)
 if bad: raise ValueError('\n'.join(bad))
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp);(p/'top.sv').write_text(generate(d),encoding='utf-8');(p/'tb.sv').write_text(tb,encoding='utf-8'); lib=library();files=[lib[m].get('source') or str(part_dir(m)/(m+'.sv')) for m in components_used(d)]
  own=[Path(lib[m]['dir']) for m in components_used(d) if lib[m].get('project')];options=verilog.search(own[0].parent) if own else []
  for q in (q for f in own for q in f.iterdir()):  # data files of the parts ($readmemh("table.hex")): copies, which
   # Windows allows without rights to make links, and which a part writing its file cannot change in the part's folder
   if q.suffix not in ('.sv','.v') and q.name not in ('component.json','symbol.xml') and not (p/q.name).exists():
    if q.is_dir():shutil.copytree(q,p/q.name)
    else:shutil.copyfile(q,p/q.name)
  for cmd in [['iverilog','-g2012','-s','tb','-o','sim',*options,'top.sv','tb.sv',*files],['vvp','sim']]:
   try:result=subprocess.run(cmd,cwd=p,capture_output=True,text=True,errors='replace',timeout=15)
   except subprocess.TimeoutExpired:raise ValueError('シミュレーションが 15 秒で終わらなかったので止めました。部品の中に、時間の進まない繰り返しがないか確かめてください')
   if result.returncode: raise ValueError(result.stderr or result.stdout)
  vcd=(p/'wave.vcd').read_text(encoding='utf-8',errors='replace');signals=parse(vcd);shown=waves(d,signals);ts=timescale_ps(vcd)
  return {'vcd':vcd,'tb':tb,'signals':signals,'waves':shown,'timescale_ps':ts,'end':cycles*period,'period':period,'expect':None if wanted is None else expect.judge(wanted,shown,period,ts)}
def parse(vcd):
 """One entry per declared variable: name (dotted scope path), events [[time, value]], type, width."""
 scope=[]; decls=[]; events={}; t=0
 for line in vcd.splitlines():
  a=line.strip().split();
  if not a:continue
  if a[0]=='$scope':scope.append(a[2])
  elif a[0]=='$upscope':scope.pop()
  elif a[0]=='$var':decls.append(('.'.join(scope+[a[4]]),a[3],a[1],int(a[2])));events.setdefault(a[3],[])
  elif a[0].startswith('#'):t=int(a[0][1:])
  elif a[0][0] in '01xz' and a[0][1:] in events:events[a[0][1:]].append([t,a[0][0]])
  elif a[0][0]=='b' and len(a)==2 and a[1] in events:events[a[1]].append([t,a[0][1:]])
 return [{'name':n,'events':events[k],'type':ty,'width':w} for n,k,ty,w in decls]

def timescale_ps(vcd):
 m=re.search(r'\$timescale\s+(\d+)\s*(s|ms|us|ns|ps|fs)',vcd)
 if not m:return 1
 return int(m.group(1))*{'s':10**12,'ms':10**9,'us':10**6,'ns':10**3,'ps':1,'fs':10**-3}[m.group(2)]

def waves(d,signals,prefix='tb.dut.'):
 """Viewer-ready signals grouped with IR knowledge: top ports first, then internal nets.
 A net that only mirrors a top port (driven by an input port, or driving an output port) is an alias of
 that port; instance pins are aliases of the net/port they connect to; parameters are dropped.
 Signals inside instances of the file's own modules (u_sub.x, u_sub.u_fa.y) are grouped as 'hier'."""
 r=resolve(d)[0];hier={i['name'] for i in d['instances'] if i['module'] in d.get('modules',{})};by={s['name']:s for s in signals if s['type']!='parameter'};out=[];conn={}
 ports={p['name']:p for p in d['ports']}
 def alias_port(n):
  if n['driver'].startswith('top.'):return n['driver'][4:]
  return next((b[4:] for b in n['sinks'] if b.startswith('top.')),None)
 for n in r['nets']:
  shown=alias_port(n) or n['name']
  for ep in [n['driver']]+n['sinks']:conn[ep]=shown
 for p in d['ports']:
  s=by.get(prefix+p['name'])
  if s:out.append({'name':p['name'],'group':'port','width':s['width'],'events':s['events'],'alias_of':None})
 for n in r['nets']:
  s=by.get(prefix+n['name']);a=alias_port(n)
  if s:out.append({'name':n['name'],'group':'net' if a is None else 'alias','width':s['width'],'events':s['events'],'alias_of':a})
 known={prefix+x['name'] for x in out}
 for name,s in by.items():
  if name in known or not name.startswith(prefix):continue
  local=name[len(prefix):];out.append({'name':local,'group':'hier' if local.split('.',1)[0] in hier else 'internal','width':s['width'],'events':s['events'],'alias_of':conn.get(local)})
 # State registers of state machines show state names; the top page's own state is shown with the ports.
 names=state_names(d)
 for w in out:
  if w['name'] in names:
   w['names']=names[w['name']]
   if w['name']==fsm.STATE:w['group']='state'
 return out

def state_names(d,path='',seen=()):
 """{signal path below the DUT: {binary code: state name}} for the state registers of every state machine in the design."""
 out={}
 if d.get('fsm'):
  try:m=fsm.names_of_codes(d)
  except Exception:m=None
  if m:out[path+fsm.STATE]=m;out[path+fsm.NEXT]=m
 for i in d['instances']:
  sub=d.get('modules',{}).get(i['module'])
  if sub is not None and i['module'] not in seen:out.update(state_names({**sub,'modules':d.get('modules',{})},path+i['name']+'.',(*seen,i['module'])))
 return out
