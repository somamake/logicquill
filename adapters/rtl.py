from core.ir import validate,library,resolve

def literal(v):
 """Parameter value: sized when it does not fit an unsized (32-bit) literal."""
 return f"64'd{v}" if v>=2**31 else str(v)

def rng(w): return f'[{w-1}:0] ' if w>1 else ''
def generate(d):
 errors,ep=validate(d)
 if errors: raise ValueError('\n'.join(errors))
 d=resolve(d)[0]
 lines=['module top (',',\n'.join(f"  {p['direction']} wire {rng(p['width'])}{p['name']}" for p in d['ports']),');']; connections={}
 for n in d['nets']:
  a=n['driver']; name=n['name']; lines.append(f'  wire {rng(ep[a][1])}{name};'); connections[a]=name
  if a.startswith('top.'): lines.append(f'  assign {name} = {a[4:]};')
  for b in n['sinks']:
   connections[b]=name
   if b.startswith('top.'): lines.append(f'  assign {b[4:]} = {name};')
 for i in d['instances']:
  m=library()[i['module']]; params=m['parameters']|i['parameters']; n=i['name']; lines.append(f"  {i['module']} #("+', '.join(f'.{k}({literal(v)})' for k,v in params.items())+f') {n} ('+', '.join(f".{p['name']}({connections.get(n+'.'+p['name'],'')})" for p in m['ports'])+');')
 return '\n'.join(lines+['endmodule',''])
