import json,re,copy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def library():
 return {p.parent.name:json.loads(p.read_text()) for p in sorted((ROOT/'components').glob('*/component.json'))}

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
 lib=lib or library();r=copy.deepcopy(d);errors=[]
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
 lib=library(); d,resolve_errors=resolve(d,lib); endpoints={}; errors=[]; names=set()
 def add(key,direction,width):
  if key in endpoints: errors.append('Duplicate endpoint '+key)
  endpoints[key]=(direction,width)
 def ident(n): return isinstance(n,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n)
 for p in d['ports']:
  if not ident(p['name']) or p['direction'] not in ('input','output') or type(p['width'])!=int or not 1<=p['width']<=64 or p.get('role') not in (None,'clock','reset') or p.get('active') not in (None,'low','high'): errors.append('Invalid top port '+str(p))
  add('top.'+p['name'],'output' if p['direction']=='input' else 'input',p['width'])
 for i in d['instances']:
  n=i['name']; m=lib.get(i['module']);
  if not ident(n) or n=='top' or n in names: errors.append('Invalid instance '+n)
  names.add(n)
  if not m: errors.append('Unknown module '+i['module']);continue
  ps=m['parameters']|i['parameters']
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
  if a not in endpoints or endpoints[a][0]!='output': errors.append('Invalid driver '+a);continue
  for b in net['sinks']:
   if b in used: errors.append('Multiple drivers '+b)
   used.add(b)
   if b not in endpoints or endpoints[b][0]!='input': errors.append('Invalid sink '+b)
   elif endpoints[a][1]!=endpoints[b][1]: errors.append('Width mismatch '+a+' -> '+b)
 reported={e.split(':',1)[0] for e in resolve_errors}
 for k,(direction,w) in endpoints.items():
  if direction=='input' and k not in used and k not in reported: errors.append('Unconnected '+k)
 return resolve_errors+errors,endpoints
