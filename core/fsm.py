"""State machines (v1.13.0): a page with states is one module, written as a textbook state diagram.

IR of such a page (design d): the ports as on any page, no parts, and
 d['fsm'] = {'states': [{'name', 'outputs': text}], 'initial': name or None, 'initials': n,
             'transitions': [{'from', 'to', 'label'}], 'default': text or None, 'problems': [text],
             'frames': [{'name', 'states': [names], 'depth': frames around it, 'transitions': [{'to', 'label'}]}]}  (v1.14.0)
- a state: its first line is the name, the other lines are its outputs (`busy = 1`), as long as it is in it;
- a transition: `condition / outputs` (both may be left out), outputs only while the condition holds;
- the default box: outputs before anything else; an output written nowhere is 0;
- a frame around states: its arrows leave from any state in it; they come before the arrows of the states,
  the outer frame first (one if / else if chain: a transition that is not taken gives no outputs);
- outputs are worked out in the order written: default, state, the transition taken (a later one wins);
- arrows that leave the same state or the same frame must not hold at once (checked on Icarus, adapters/verilog.py).
Expressions are Verilog, as in an expression box (core/exprs.py); the functions of the page may be called.
The RTL is a case statement over named states, binary codes in the order the states were drawn.
Knows nothing about draw.io."""
import re
from core import exprs,ir

STATE,NEXT='state','state_next'  # the registers of the module

def assignments(text):
 """[(name, expression)] of output lines; problems as text."""
 out=[];bad=[]
 for s in exprs.statements(text or ''):
  lr=exprs.split(s)
  m=re.fullmatch(r'\s*(?:assign\s+)?([A-Za-z_][A-Za-z0-9_$]*)\s*',lr[0]) if lr else None
  if not m or not lr[1].strip():bad.append(f'not an output "name = expression": {s}');continue
  out.append((m.group(1),lr[1].strip()))
 return out,bad

def label(text):
 """(condition, outputs text) of a transition label: split at the first '/' outside brackets."""
 depth=0
 for m in exprs.TOKEN.finditer(text or ''):
  t=m.group(0)
  if m.lastgroup=='op' and t in exprs.OPEN:depth+=1
  elif m.lastgroup=='op' and t in exprs.CLOSE:depth-=1
  elif depth==0 and m.lastgroup=='op' and t=='/':return text[:m.start()].strip(),text[m.end():].strip()
 return (text or '').strip(),''

def single_equal(cond):
 """A lone '=' in a condition (meant '==')."""
 ts=[m.group(0) for m in exprs.TOKEN.finditer(cond) if m.lastgroup]
 return any(t=='=' and (k==0 or ts[k-1] not in '=<>!') and (k+1==len(ts) or ts[k+1]!='=') for k,t in enumerate(ts))

def state_name(text):
 lines=(text or '').split('\n');return lines[0].strip(),'\n'.join(lines[1:])

def names_in(expr):
 """Names an expression reads, and the functions it calls."""
 ts=exprs.tokens(expr);reads=[];calls=[]
 for k,(kind,t) in enumerate(ts):
  if kind!='id':continue
  nxt=next((x for x in ts[k+1:] if x[0]!='nl'),('',''))[1]
  (calls if nxt=='(' else reads).append(t)
 return reads,calls

def plan(d):
 """Everything the checks, the comb paths and the RTL need: {'states', 'codes', 'width', 'steps', 'errors', 'warnings'}.
 steps: per state [('out', name, expr) | ('go', condition, target, [(name, expr)])] in written order."""
 f=d['fsm'];errors=list(f.get('problems',[]));warnings=[]
 ins={p['name']:p for p in d['ports'] if p['direction']=='input'};outs={p['name']:p for p in d['ports'] if p['direction']=='output'}
 fnames=[n for t in d.get('functions',[]) for n in exprs.function_names(t)]
 clock=[p for p in ins.values() if p.get('role')=='clock'];reset=[p for p in ins.values() if p.get('role')=='reset']
 if len(clock)!=1:errors.append('a state machine needs one clock input (an input port with role clock)')
 if len(reset)!=1:errors.append('a state machine needs one reset input (an input port with role reset)')
 if d.get('instances'):errors.append('parts cannot be placed on a state machine page: '+', '.join(i['name'] for i in d['instances'])+' (place them on the page that uses this one)')
 states=[s['name'] for s in f['states']]
 for n in states:
  if not ir.ident(n) or n in ir.KEYWORDS:errors.append(f'state {n!r}: the first line must be a name (a Verilog identifier)')
  elif states.count(n)>1:errors.append(f'state {n}: two states have this name')
  elif n in ins or n in outs or n in (STATE,NEXT) or n in fnames:errors.append(f'state {n}: the name is used by a port, a function or the state register')
 for n in (STATE,NEXT):
  if n in ins or n in outs:errors.append(f'port {n}: the name is used by the state register; rename the port')
 if not f['states']:errors.append('no state')
 if f['initials']==0 and f['states']:errors.append('no initial state: draw an arrow from the initial mark to the state that reset enters')
 if f['initials']>1:errors.append('several initial marks: there is one initial state')
 def expr_ok(where,e,written):
  reads,calls=names_in(e)
  for c in calls:
   if c not in fnames and not c.startswith('$'):errors.append(f'{where}: no function {c} on this page')
  for n in reads:
   if n in states:errors.append(f'{where}: {n} is a state; use its outputs instead')
   elif n not in ins and n not in outs:errors.append(f'{where}: no input or output {n}')
   elif n in outs and n not in written:warnings.append(f'{where}: {n} is read before it is written here (it is 0 or its default at this point)')
 def out_ok(where,lines,written):
  for n,e in lines:
   if n not in outs:errors.append(f'{where}: {n} is not an output port' if n not in ins else f'{where}: {n} is an input; only outputs are written')
   expr_ok(where,e,written);written.add(n)
 written=set();default,bad=assignments(f.get('default'));errors+=[f'default: {b}' for b in bad];out_ok('default',default,written);base=set(written)
 steps={};moore={};out_of={s['name']:[] for s in f['states']}
 for t in f['transitions']:
  if t['from'] in out_of:out_of[t['from']].append(t)
 for s in f['states']:
  n=s['name'];lines,bad=assignments(s['outputs']);errors+=[f'state {n}: {b}' for b in bad];w=set(base);out_ok(f'state {n}',lines,w)
  st=[('out',a,e) for a,e in lines];free=[]
  for t in out_of.get(n,[]):
   cond,rest=label(t['label']);where=f'{n} -> {t["to"]}';go,bad=assignments(rest);errors+=[f'{where}: {b}' for b in bad]
   if single_equal(cond):errors.append(f'{where}: the condition has "=": write "==" to compare')
   elif cond:expr_ok(where,cond,w)
   out_ok(where,go,set(w))
   if not cond:free.append(t)
   st.append(('go',cond,t['to'],go))
  if free and len(out_of[n])>1:errors.append(f'state {n}: a transition without a condition leaves no room for the others')
  steps[n]=st;moore[n]=w
 frames=[]
 for fr in sorted(f.get('frames',[]),key=lambda x:x['depth']):
  where=f'frame {fr["name"]}';inside=[n for n in fr['states'] if n in steps]
  if fr['name'] in steps:errors.append(f'{where}: a state has this name; name the frame differently')
  if not inside:errors.append(f'{where}: no state in it')
  w=set.intersection(*[moore[n] for n in inside]) if inside else set(base);go=[];free=0
  for t in fr['transitions']:
   cond,rest=label(t['label']);at=f'{where} -> {t["to"]}';outs_,bad=assignments(rest);errors+=[f'{at}: {b}' for b in bad]
   if t['to'] not in steps:errors.append(f'{at}: no state {t["to"]}')
   if single_equal(cond):errors.append(f'{at}: the condition has "=": write "==" to compare')
   elif cond:expr_ok(at,cond,w)
   out_ok(at,outs_,set(w));free+=not cond;go.append(('go',cond,t['to'],outs_))
  if free and len(go)>1:errors.append(f'{where}: a transition without a condition leaves no room for the others')
  elif free:warnings.append(f'{where}: its arrow has no condition, so every state in it is left at once')
  frames.append({'name':fr['name'],'states':inside,'steps':go})
 reach={f['initial']} if f.get('initial') in steps else set();todo=list(reach)
 while todo:
  n=todo.pop()
  for t in [*out_of.get(n,[]),*(x for fr in f.get('frames',[]) if n in fr['states'] for x in fr['transitions'])]:
   if t['to'] in steps and t['to'] not in reach:reach.add(t['to']);todo.append(t['to'])
 if reach:warnings+=[f'state {n}: no way leads to it from the initial state' for n in states if n not in reach]
 width=max(1,(len(states)-1).bit_length())
 return {'states':states,'codes':{n:k for k,n in enumerate(states)},'width':width,'steps':steps,'frames':frames,'default':default,'errors':list(dict.fromkeys(errors)),'warnings':list(dict.fromkeys(warnings)),
         'clock':clock[0]['name'] if clock else None,'reset':reset[0] if reset else None}

def comb_paths(d):
 """{output: inputs it follows without a clock edge}: the inputs read where it is written, in a condition that
 writes it, and through the outputs it reads (for the loop Check)."""
 p=plan(d);ins={x['name'] for x in d['ports'] if x['direction']=='input' and x.get('role') not in ('clock','reset')}
 outs=[x['name'] for x in d['ports'] if x['direction']=='output'];direct={o:set() for o in outs};via={o:set() for o in outs}
 def add(o,e,extra=()):
  if o not in direct:return
  reads,_=names_in(e);direct[o]|={n for n in reads if n in ins}|set(extra);via[o]|={n for n in reads if n in direct}
 for o,e in p['default']:add(o,e)
 for st in [*p['steps'].values(),*(fr['steps'] for fr in p['frames'])]:
  for x in st:
   if x[0]=='out':add(x[1],x[2])
   else:
    cr={n for n in names_in(x[1])[0] if n in ins}
    for o,e in x[3]:add(o,e,cr)
    for n in names_in(x[1])[0]:  # a condition that reads an output passes that output on to what it writes
     for o,_ in x[3]:
      if n in via:via[o].add(n)
 out={}
 for o in outs:
  seen=set();todo=[o];acc=set()
  while todo:
   x=todo.pop()
   if x in seen:continue
   seen.add(x);acc|=direct[x];todo+=list(via[x])
  out[o]=acc
 return out

def groups(p):
 """Arrows that must not hold at once: [(where, states it is checked in, [(condition, target)])], two or more each."""
 out=[(f'state {n}',[n],[(x[1],x[2]) for x in st if x[0]=='go']) for n,st in p['steps'].items()]
 out+=[(f'frame {fr["name"]}',fr['states'],[(x[1],x[2]) for x in fr['steps']]) for fr in p['frames']]
 return [g for g in out if len(g[2])>1 and all(c for c,_ in g[2])]

def module_text(name,d,probe=False):
 """The Verilog module of a state machine page. probe: for the overlap check, the state is set from outside
 (no clock) and each group of arrows (groups()) writes which conditions hold into __g<k>, one bit each."""
 p=plan(d);w=p['width'];rng=lambda n:f'[{n-1}:0] ' if n>1 else ''
 code=lambda n:f"{w}'d{p['codes'][n]}"
 ports=[f"  {'input wire' if x['direction']=='input' else 'output reg'} {rng(x['width'])}{x['name']}" for x in d['ports']]
 r=p['reset'];low=ir.active(r)=='low';first=p['states'][0] if p['states'] else None
 init=d['fsm'].get('initial') or first;gs=groups(p) if probe else [];gk={g[0]:k for k,g in enumerate(gs)}
 lines=[f'module {name} (',',\n'.join(ports),');',f"  localparam {rng(w)}"+', '.join(f'{n} = {code(n)}' for n in p['states'])+';',f'  reg {rng(w)}{STATE}, {NEXT};']
 lines+=[f'  reg [{len(g[2])-1}:0] __g{k};' for k,g in enumerate(gs)]
 for t in d.get('functions',[]):lines+=['  '+x for x in t.strip().splitlines()]
 if not probe:lines+=[f"  always @(posedge {p['clock']} or {'negedge' if low else 'posedge'} {r['name']})",f"    if ({'!' if low else ''}{r['name']}) {STATE} <= {init};",f'    else {STATE} <= {NEXT};']
 lines+=['  always @* begin',f'    {NEXT} = {STATE};']
 outs=[x for x in d['ports'] if x['direction']=='output']
 if outs:lines.append('    '+' '.join(f"{x['name']} = {x['width']}'d0;" for x in outs)+'  // an output written nowhere is 0')
 if gs:lines.append('    '+' '.join(f"__g{k} = 0;" for k in range(len(gs))))
 if p['default']:lines.append('    '+' '.join(f'{a} = {e};' for a,e in p['default'])+'  // default')
 def probe_line(where,go,pad):
  return [pad+f'__g{gk[where]} = {{'+', '.join(f'|({x[1]})' for x in reversed(go))+'};'] if where in gk else []
 def chain(go,pad,first=True,cond_of=lambda c:c):
  """Arrows of one state or frame as if / else if, in drawing order (they must not hold at once, so the order does not count)."""
  out=[]
  for j,x in enumerate(go):
   body=' '.join([f'{NEXT} = {x[2]};',*(f'{a} = {e};' for a,e in x[3])]);c=cond_of(x[1])
   out.append(pad+('' if first and not j else 'else ')+(f'if ({c}) begin {body} end' if c else f'begin {body} end'))
  return out
 go_of={n:[x for x in st if x[0]=='go'] for n,st in p['steps'].items()}
 frames=[fr for fr in p['frames'] if fr['steps'] and fr['states']]
 lines.append(f'    case ({STATE})')
 for n in p['states']:
  lines.append(f'      {n}: begin')
  lines+=[f'        {x[1]} = {x[2]};' for x in p['steps'][n] if x[0]=='out']
  lines+=probe_line(f'state {n}',go_of[n],'        ')  # also with frames: what the conditions see is the same here
  if not frames:lines+=chain(go_of[n],'        ')
  lines.append('      end')
 lines+=[f'      default: {NEXT} = {init};','    endcase']
 if frames:
  # The arrows of the frames come first, the outer frame first; the arrows of the state only when no frame arrow is taken.
  lines.append('    // arrows of the frames '+', '.join(fr['name'] for fr in frames)+' (the outer first), then those of the states')
  for fr in frames:lines+=probe_line(f'frame {fr["name"]}',fr['steps'],'    ')
  first=True
  for fr in frames:
   inside='('+' || '.join(f'{STATE} == {n}' for n in fr['states'])+')'
   lines+=chain(fr['steps'],'    ',first,lambda c,i=inside:f'{i} && ({c})' if c else i);first=False
  own=[n for n in p['states'] if go_of[n]]
  if own:
   lines.append(f'    else case ({STATE})')
   for n in own:lines+=[f'      {n}: begin',*chain(go_of[n],'        '),'      end']
   lines.append('      default: ;\n    endcase')
 lines+=['  end','endmodule','']
 return '\n'.join(lines)

def names_of_codes(d):
 """{binary code text: state name}, for the waveform."""
 p=plan(d);return {format(k,f'0{p["width"]}b'):n for n,k in p['codes'].items()}
