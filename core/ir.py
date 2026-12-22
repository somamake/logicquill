import json,re,copy
from contextvars import ContextVar
from pathlib import Path
from core import loops,exprs,fsm
ROOT=Path(__file__).resolve().parents[1]
def components():
 """The standard parts (components/)."""
 return {p.parent.name:json.loads(p.read_text(encoding='utf-8')) for p in sorted((ROOT/'components').glob('*/component.json'))}

# Parts of the project being worked on: ({name: description}, {name: problem}), set per request by
# core.parts.use; None outside a project.
PROJECT=ContextVar('project',default=None)
def library():
 """Standard components plus the current project's parts (which never replace a component)."""
 own=PROJECT.get()
 return {**({n:{**m,'project':True} for n,m in own[0].items()} if own else {}),**components()}

def part_dir(name):
 """Folder with the files of a part: <name>.sv, component.json, symbol.xml."""
 own=PROJECT.get();return Path(own[0][name]['dir']) if own and name in own[0] else ROOT/'components'/name

def unknown(name):
 own=PROJECT.get();text='Unknown module '+str(name)
 if not own:return text
 return f'{text}（部品 {name} は使えません: {own[1][name]}）' if name in own[1] else f'{text}（部品がありません。プロジェクトの parts/{name}/ に置いてください）'

# Hierarchy (v1.0): a design may carry the modules it uses, d['modules'] = {name: design without
# 'modules'}. Each module is a flat design like the top one; an instance names a module by its name.
# A module is described to its users exactly like a component (component.json form, see module_meta),
# so resolve / validate / RTL generation treat component and module instances the same way.
KEYWORDS=set("""always and assign automatic begin buf bufif0 bufif1 case casex casez cell cmos config deassign default defparam
design disable edge else end endcase endconfig endfunction endgenerate endmodule endprimitive endspecify endtable endtask event for
force forever fork function generate genvar highz0 highz1 if ifnone incdir include initial inout input instance integer join large
liblist library localparam macromodule medium module nand negedge nmos nor noshowcancelled not notif0 notif1 or output parameter
pmos posedge primitive pull0 pull1 pulldown pullup pulsestyle_ondetect pulsestyle_onevent rcmos real realtime reg release repeat
rnmos rpmos rtran rtranif0 rtranif1 scalared showcancelled signed small specify specparam strong0 strong1 supply0 supply1 table task
time tran tranif0 tranif1 tri tri0 tri1 triand trior trireg unsigned use uwire vectored wait wand weak0 weak1 while wire wor xnor xor
alias always_comb always_ff always_latch assert assume before bind bins binsof bit break byte chandle class clocking const constraint
context continue cover covergroup coverpoint cross dist do endclass endclocking endgroup endinterface endpackage endprogram
endproperty endsequence enum expect export extends extern final first_match foreach forkjoin iff ignore_bins illegal_bins import
inside int interface intersect join_any join_none local logic longint matches modport new null package packed priority program
property protected pure rand randc randcase randsequence ref return sequence shortint shortreal solve static string struct super
tagged this throughout timeprecision timeunit type typedef union unique var virtual void wait_order wildcard with within""".split())
# Names the generated RTL uses itself: the top module and the testbench.
RESERVED={'top','tb'}

def ident(n):return isinstance(n,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n) is not None

def module_meta(name,sd):
 """component.json-style description of module `name` (design sd) for the designs that instantiate it:
 a block symbol with the module name in it, pins = the module's top ports (roles and reset polarity kept),
 no parameters. Ports that are not well formed are left out (validate reports them inside the module)."""
 ports=[]
 for p in sd.get('ports',[]):
  if not ident(p.get('name')) or p.get('direction') not in ('input','output') or type(p.get('width'))!=int:continue
  q={'name':p['name'],'direction':p['direction'],'width':p['width'],'role':p.get('role') or 'data'}
  if p.get('active'):q['active']=p['active']
  ports.append(q)
 return {'module':name,'label':name,'symbol':'block','qualifier':name,'parameters':{},'ports':ports,'hier':True}

def lib_for(d,lib=None):
 """Components plus the modules of design d (a module never replaces a component of the same name;
 validate reports the clash), plus one module per expression box (core/exprs.py), with the functions of its page."""
 lib=lib if lib is not None else library()
 out={**{n:module_meta(n,sd) for n,sd in d.get('modules',{}).items()},**lib}
 for x in [d,*d.get('modules',{}).values()]:
  for i in x.get('instances',[]):
   if 'expr' in i and i['module'] not in lib:out[i['module']]=exprs.meta(i['module'],i['expr'],x.get('functions',[]))
 return out

def module_order(d):
 """Modules used by the top design, callees before callers (the order RTL is written in). Modules on a
 cycle are left out; see cycles()."""
 mods=d.get('modules',{});out=[];state={}
 def visit(n):
  if state.get(n):return
  state[n]=1
  for i in mods[n]['instances']:
   if i['module'] in mods:visit(i['module'])
  out.append(n)
 for i in d['instances']:
  if i['module'] in mods:visit(i['module'])
 return out

def cycles(d):
 """Modules that (directly or indirectly) instantiate themselves, as 'a -> b -> a' paths."""
 mods=d.get('modules',{});found=[];done=set()
 def walk(n,path):
  if n in path:
   c=path[path.index(n):]+[n];key=frozenset(c)
   if key not in done:done.add(key);found.append(' -> '.join(c))
   return
  for i in mods[n]['instances']:
   if i['module'] in mods:walk(i['module'],path+[n])
 for n in mods:walk(n,[])
 return found

def active(port):
 """Reset polarity: explicit 'active' ('low'|'high'), else inferred from a trailing _n."""
 return port.get('active') or ('low' if port['name'].endswith('_n') else 'high')

def width_of(w,ps):
 """Port width from component.json: an int, a parameter name, or a sum such as 'HI_WIDTH+LO_WIDTH'.
 Terms may be powers ('2**WIDTH', for constraints such as 'INIT<2**WIDTH')."""
 if isinstance(w,int):return w
 def term(t):
  if '**' in t:a,b=t.split('**',1);return term(a)**term(b)
  t=t.strip();return int(t) if t.isdigit() else ps[t]
 return sum(term(t) for t in w.split('+'))

def holds(rule,ps):
 """component.json constraint such as 'LSB+WIDTH<=IN_WIDTH' (sums of parameters/integers compared)."""
 m=re.fullmatch(r'\s*(.+?)\s*(<=|>=|<|>|==)\s*(.+?)\s*',rule);a,op,b=width_of(m.group(1),ps),m.group(2),width_of(m.group(3),ps)
 return {'<=':a<=b,'>=':a>=b,'<':a<b,'>':a>b,'==':a==b}[op]

def derive(r,lib):
 """Parameters a component takes from its connections (component.json 'derived': {PARAM: pin}), e.g. a
 slice's IN_WIDTH is the width of the net driving its input. A parameter set on the instance wins."""
 drv={b:n['driver'] for n in r['nets'] for b in n['sinks']};ports={'top.'+p['name']:p['width'] for p in r['ports']}
 explicit={i['name']:set(i['parameters']) for i in r['instances']}
 for _ in range(len(r['instances'])+1):  # chains (slice -> concat -> slice) settle in a few rounds
  widths=dict(ports);changed=False
  for i in r['instances']:
   m=lib.get(i['module']);ps={**(m or {}).get('parameters',{}),**i['parameters']}
   if not m or any(type(v)!=int for v in ps.values()):continue
   for p in m['ports']:
    try:widths[i['name']+'.'+p['name']]=width_of(p['width'],ps)
    except KeyError:pass
  for i in r['instances']:
   m=lib.get(i['module'])
   for prm,pin in (m or {}).get('derived',{}).items():
    w=widths.get(drv.get(i['name']+'.'+pin))
    if prm not in explicit[i['name']] and type(w)==int and i['parameters'].get(prm)!=w:i['parameters'][prm]=w;changed=True
  if not changed:break

def resolve(d,lib=None):
 """Expand implicit clock/reset connections into explicit nets.

 An instance pin with role clock/reset that no wire drives is connected to a top input port:
 instance field 'clock'/'reset' names the port; absent (auto) means the single top input port
 with that role; 'none' disables the implicit connection. Explicit wires always win.
 Derived parameters (see derive) are filled in as well.
 Returns (resolved design, errors). Implicit sinks are listed in net['implicit'].
 """
 lib=lib or lib_for(d);r=copy.deepcopy(d);errors=[]
 sinks={b for n in r['nets'] for b in n['sinks']}
 ports={p['name']:p for p in r['ports']}
 sources={role:[p['name'] for p in r['ports'] if p.get('role')==role and p['direction']=='input'] for role in ('clock','reset')}
 for i in r['instances']:
  m=lib.get(i['module'])
  if not m:continue
  for p in m['ports']:
   role=p.get('role');ep=i['name']+'.'+p['name']
   if role not in ('clock','reset') or p['direction']!='input' or ep in sinks:continue
   want=i.get(role,'auto')
   if want=='none':continue
   if want!='auto':
    if want not in ports or ports[want]['direction']!='input':errors.append(f'{ep}: {role} source port {want} not found');continue
    src=want
   elif len(sources[role])==1:src=sources[role][0]
   elif not sources[role]:errors.append(f'{ep}: unconnected and no top input port with role {role}');continue
   else:errors.append(f'{ep}: several {role} ports ({", ".join(sources[role])}); set {role} on the instance');continue
   if role=='reset' and active(ports[src])!=active(p):errors.append(f'{ep}: reset polarity mismatch (port {src} active-{active(ports[src])}, pin active-{active(p)})');continue
   net=next((n for n in r['nets'] if n['driver']=='top.'+src),None)
   if net is None:
    taken={n['name'] for n in r['nets']}|set(ports);name=src+'_net';j=2
    while name in taken:name=f'{src}_net{j}';j+=1
    net={'name':name,'driver':'top.'+src,'sinks':[]};r['nets'].append(net)
   net['sinks'].append(ep);net.setdefault('implicit',[]).append(ep);sinks.add(ep)
 derive(r,lib)
 return r,errors

def validate(d):
 """Errors of the top design and of every module it uses (prefixed 'module name: '), and the top's
 endpoints {endpoint: (direction, width)}."""
 comps=library();mods=d.get('modules',{});errors=[]
 for n in mods:
  if not ident(n) or n in KEYWORDS:errors.append(f'Invalid module name {n!r} (page name must be a Verilog identifier)')
  elif n in comps:errors.append(f'Module name {n} is already a component name')
  elif n in RESERVED:errors.append(f'Module name {n} is reserved')
 errors+=[f'Recursive module: {c}' for c in cycles(d)]
 lib=lib_for(d,comps);errs,endpoints=flat(d,lib);errors+=errs
 if not any(e.startswith('Recursive') for e in errors):
  for n in module_order(d):  # callees first: a module's comb paths are known before it is used
   errors+=[f'{n}: {e}' for e in flat(mods[n],lib)[0]]
   sd=resolve(mods[n],lib)[0];errors+=[f'{n}: Combinational loop: {c}' for c in loops.find(sd,lib)]
   lib[n]={**lib[n],'comb':{k:sorted(v) for k,v in (fsm.comb_paths(sd) if 'fsm' in sd else loops.summary(sd,lib)).items()}}
  errors+=[f'Combinational loop: {c}' for c in loops.find(resolve(d,lib)[0],lib)]
 return errors,endpoints

def flat(d,lib):
 """validate_flat, or for a state machine page its own checks (core/fsm.py) and the endpoints of its ports."""
 if 'fsm' not in d:return validate_flat(d,lib)
 bad=[f'Invalid top port {p}' for p in d['ports'] if not ident(p['name']) or p['direction'] not in ('input','output') or type(p['width'])!=int or not 1<=p['width']<=64]
 return bad+fsm.plan(d)['errors'],{'top.'+p['name']:('output' if p['direction']=='input' else 'input',p['width']) for p in d['ports']}

def validate_flat(d,lib):
 d,resolve_errors=resolve(d,lib); endpoints={}; errors=[]; names=set(); lost=set()  # lost: instances of unknown modules
 def add(key,direction,width):
  if key in endpoints: errors.append('Duplicate endpoint '+key)
  endpoints[key]=(direction,width)
 for p in d['ports']:
  if not ident(p['name']) or p['direction'] not in ('input','output') or type(p['width'])!=int or not 1<=p['width']<=64 or p.get('role') not in (None,'clock','reset') or p.get('active') not in (None,'low','high'): errors.append('Invalid top port '+str(p))
  add('top.'+p['name'],'output' if p['direction']=='input' else 'input',p['width'])
 for i in d['instances']:
  n=i['name']; m=lib.get(i['module']);
  if not ident(n) or n=='top' or n in names: errors.append('Invalid instance '+n)
  names.add(n)
  if not m: errors.append(unknown(i['module']));lost.add(n);continue
  errors+=[f'{n}: {e}' for e in m.get('errors',[])]
  ps=m['parameters']|i['parameters'];extra=[k for k in i['parameters'] if k not in m['parameters']]
  if extra:errors.append(f'Invalid parameters {n}: {i["module"]} has no '+', '.join(extra)+(' (it has '+', '.join(m['parameters'])+')' if m['parameters'] else ''));continue
  if set(ps)!=set(m['parameters']) or any(type(v)!=int for v in ps.values()) or not 1<=ps.get('WIDTH',1)<=64 or not 0<=ps.get('VALUE',0)<2**ps.get('WIDTH',1) \
     or not all(holds(c,ps) for c in m.get('constraints',[])) or not all(1<=width_of(p['width'],ps)<=64 for p in m['ports']): errors.append('Invalid parameters '+n);continue
  for p in m['ports']: add(n+'.'+p['name'],p['direction'],width_of(p['width'],ps))
 used=set(); drivers=set(); netnames=set()
 for net in d['nets']:
  n=net['name']; a=net['driver'];
  if not ident(n) or n in netnames or n in {p['name'] for p in d['ports']}: errors.append('Invalid net name '+n)
  netnames.add(n)
  if a in drivers: errors.append('Duplicate driver net '+a)
  drivers.add(a)
  # The pins of an unknown module are not known: only the module itself is reported, not each of its wires.
  if a.split('.',1)[0] in lost: used.update(net['sinks']);continue
  if a not in endpoints or endpoints[a][0]!='output': errors.append('Invalid driver '+a);continue
  for b in net['sinks']:
   if b in used: errors.append('Multiple drivers '+b)
   used.add(b)
   if b.split('.',1)[0] in lost: continue
   if b not in endpoints or endpoints[b][0]!='input': errors.append('Invalid sink '+b)
   elif endpoints[a][1]!=endpoints[b][1]: errors.append('Width mismatch '+a+' -> '+b)
 reported={e.split(':',1)[0] for e in resolve_errors}
 for k,(direction,w) in endpoints.items():
  if direction=='input' and k not in used and k not in reported: errors.append('Unconnected '+k)
 return resolve_errors+errors,endpoints
