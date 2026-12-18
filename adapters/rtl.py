from core.ir import validate,validate_flat,library,lib_for,resolve,module_order
from core import exprs,fsm

def literal(v):
 """Parameter value: sized when it does not fit an unsized (32-bit) literal."""
 return f"64'd{v}" if v>=2**31 else str(v)

def rng(w): return f'[{w-1}:0] ' if w>1 else ''

def module_text(name,d,lib):
 """One Verilog module for the flat design d (its top ports become the module ports); a state machine page
 becomes its case statement (core/fsm.py)."""
 if 'fsm' in d:return fsm.module_text(name,d)
 ep=validate_flat(d,lib)[1];d=resolve(d,lib)[0]
 lines=[f'module {name} (',',\n'.join(f"  {p['direction']} wire {rng(p['width'])}{p['name']}" for p in d['ports']),');']; connections={}
 for n in d['nets']:
  a=n['driver']; net=n['name']; lines.append(f'  wire {rng(ep[a][1])}{net};'); connections[a]=net
  if a.startswith('top.'): lines.append(f'  assign {net} = {a[4:]};')
  for b in n['sinks']:
   connections[b]=net
   if b.startswith('top.'): lines.append(f'  assign {b[4:]} = {net};')
 for i in d['instances']:
  m=lib[i['module']]; params=m['parameters']|i['parameters']; n=i['name']
  ps='#('+', '.join(f'.{k}({literal(v)})' for k,v in params.items())+') ' if params else ''
  lines.append(f"  {i['module']} {ps}{n} ("+', '.join(f".{p['name']}({connections.get(n+'.'+p['name'],'')})" for p in m['ports'])+');')
 return '\n'.join(lines+['endmodule',''])

def expr_modules(d,lib):
 """Names of the expression boxes' modules in design d and the modules it uses, in drawing order."""
 mods=d.get('modules',{})
 return [i['module'] for x in [d]+[mods[n] for n in module_order(d)] for i in x['instances'] if lib.get(i['module'],{}).get('symbol')=='expr']

def generate(d):
 """top.sv: the modules of the expression boxes, the modules of the file that the top design uses (callees
 first), then module top."""
 errors,_=validate(d)
 if errors: raise ValueError('\n'.join(errors))
 lib=lib_for(d);mods=d.get('modules',{})
 return '\n'.join([exprs.module_text(lib[n]) for n in expr_modules(d,lib)]+[module_text(n,mods[n],lib) for n in module_order(d)]+[module_text('top',d,lib)])

def components_used(d):
 """Component (not file module) names instantiated anywhere in the hierarchy."""
 comps=library();mods=d.get('modules',{})
 return sorted({i['module'] for x in [d]+[mods[n] for n in module_order(d)] for i in x['instances'] if i['module'] in comps})
