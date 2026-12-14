import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def library():
 return {p.parent.name:json.loads(p.read_text()) for p in sorted((ROOT/'components').glob('*/component.json'))}
def validate(d):
 lib=library(); endpoints={}; errors=[]; names=set()
 def add(key,direction,width):
  if key in endpoints: errors.append('Duplicate endpoint '+key)
  endpoints[key]=(direction,width)
 def ident(n): return isinstance(n,str) and re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',n)
 for p in d['ports']:
  if not ident(p['name']) or p['direction'] not in ('input','output') or type(p['width'])!=int or not 1<=p['width']<=64: errors.append('Invalid top port '+str(p))
  add('top.'+p['name'],'output' if p['direction']=='input' else 'input',p['width'])
 for i in d['instances']:
  n=i['name']; m=lib.get(i['module']);
  if not ident(n) or n=='top' or n in names: errors.append('Invalid instance '+n)
  names.add(n)
  if not m: errors.append('Unknown module '+i['module']);continue
  ps=m['parameters']|i['parameters']
  if set(ps)!=set(m['parameters']) or any(type(v)!=int for v in ps.values()) or not 1<=ps.get('WIDTH',1)<=64 or not 0<=ps.get('VALUE',0)<2**ps.get('WIDTH',1): errors.append('Invalid parameters '+n);continue
  for p in m['ports']: add(n+'.'+p['name'],p['direction'],ps[p['width']] if isinstance(p['width'],str) else p['width'])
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
 for k,(direction,w) in endpoints.items():
  if direction=='input' and k not in used: errors.append('Unconnected '+k)
 return errors,endpoints
