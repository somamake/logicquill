"""Expression boxes and function boxes (v1.12.0): what is written in them, as plain Verilog.

An expression box holds assignments `name = expression;` (separated by ';' or a line break, the last ';' may
be left out; `name[7:0] = ...` gives an output 8 bits wide). Each assignment is one output; every other name
that the expressions read is an input, as wide as the wire that drives it. A function box holds Verilog
`function ... endfunction` text; the expression boxes of the same page may call those functions.

In RTL an expression box is a small module of its own, with the text written into it unchanged, so the names
in the RTL are the names in the drawing. Knows nothing about draw.io."""
import re
from core import ir

TOKEN=re.compile(r"""\s+|//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"
 |(?P<num>\d[\d_]*\s*'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ_?]+|'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ_?]+|'[01xXzZ]|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?)
 |(?P<sys>\$[A-Za-z_][A-Za-z0-9_$]*)|(?P<id>[A-Za-z_][A-Za-z0-9_$]*)|(?P<op>.)""",re.S|re.X)
LHS=re.compile(r'\s*([A-Za-z_][A-Za-z0-9_$]*)\s*(?:\[\s*(\d+)\s*:\s*0\s*\])?\s*')
FUNCTION=re.compile(r'\bfunction\s+(?:automatic\s+)?(?:(?:reg|logic|bit|integer|int|signed|unsigned)\s+)*(?:\[[^\]]*\]\s*)?([A-Za-z_][A-Za-z0-9_$]*)')
OPEN,CLOSE='([{','}])'

def tokens(text):
 """(kind, text) of a piece of Verilog; comments and blanks dropped, 'nl' for a line break outside of them."""
 out=[]
 for m in TOKEN.finditer(text):
  t=m.group(0)
  if m.lastgroup:out.append((m.lastgroup,t))
  elif t.strip()=='' and '\n' in t:out.append(('nl','\n'))
 return out

def statements(text):
 """The assignments as texts: split at ';' and line breaks that are outside brackets (a long expression may
 go on in the next line inside parentheses)."""
 out=[];cur='';depth=0
 for m in TOKEN.finditer(text):
  t=m.group(0)
  if m.lastgroup=='op' and t in OPEN:depth+=1
  elif m.lastgroup=='op' and t in CLOSE:depth=max(0,depth-1)
  if depth==0 and (m.lastgroup=='op' and t==';' or not m.lastgroup and '\n' in t and t.strip()==''):
   out.append(cur);cur='';continue
  if not m.lastgroup and t.strip()=='':cur+=' ';continue
  if not m.lastgroup and t.startswith(('//','/*')):continue
  cur+=t
 out.append(cur)
 return [s.strip() for s in out if s.strip()]

def split(stmt):
 """(left, right) of 'left = right', at the first '=' that is not part of ==, <=, >=, != or ===."""
 depth=0;ts=list(TOKEN.finditer(stmt))
 for k,m in enumerate(ts):
  t=m.group(0)
  if m.lastgroup=='op' and t in OPEN:depth+=1
  elif m.lastgroup=='op' and t in CLOSE:depth-=1
  elif depth==0 and t=='=':
   before=ts[k-1].group(0) if k else '';after=ts[k+1].group(0) if k+1<len(ts) else ''
   if before not in ('=','<','>','!') and after!='=':return stmt[:m.start()],stmt[m.end():]
 return None

def function_names(text):return FUNCTION.findall(re.sub(r'//[^\n]*|/\*.*?\*/','',text,flags=re.S))

def read(text,functions=()):
 """{'outputs': [(name, width, expression)], 'inputs': [name], 'calls': {function names}, 'errors': [text]}.
 functions: names of the functions of the page."""
 outs=[];errors=[];reads=[];calls=set();known=set(functions)
 for s in statements(text):
  lr=split(s)
  if lr is None:errors.append(f'not an assignment "name = expression": {s} (a line break ends an assignment: break a long expression inside parentheses)');continue
  m=LHS.fullmatch(re.sub(r'^\s*assign\s+','',lr[0]))  # `assign` may be written, as in Verilog
  if not m:errors.append(f'the left side must be a name, or a name with [N:0]: {lr[0].strip()}');continue
  name,hi=m.group(1),m.group(2);w=int(hi)+1 if hi else 1
  if name in ir.KEYWORDS:errors.append(f'{name} is a Verilog keyword');continue
  if not 1<=w<=64:errors.append(f'{name}: 1 to 64 bits');continue
  if any(o[0]==name for o in outs):errors.append(f'{name} is assigned twice');continue
  if not lr[1].strip():errors.append(f'{name}: the expression is missing');continue
  ts=tokens(lr[1]);used=[]
  for k,(kind,t) in enumerate(ts):
   if kind!='id':continue
   nxt=next((x for x in ts[k+1:] if x[0]!='nl'),('',''))[1]
   if nxt=='(':
    calls.add(t)
    if t not in known:errors.append(f'{name}: no function {t} on this page')
   elif t in ir.KEYWORDS:errors.append(f'{name}: {t} is a Verilog keyword')
   else:used.append(t)
  outs.append((name,w,lr[1].strip()));reads.append(used)
 if not outs and not errors:errors.append('no assignment "name = expression;"')
 names={o[0] for o in outs};inputs=list(dict.fromkeys(t for u in reads for t in u if t not in names))
 # An output that reads itself through other outputs would be a loop inside the box.
 deps={o[0]:{t for t in u if t in names} for o,u in zip(outs,reads)}
 for n in deps:
  seen=set();todo=list(deps[n])
  while todo:
   x=todo.pop()
   if x==n:errors.append(f'{n} depends on itself: a loop inside the box');break
   if x not in seen:seen.add(x);todo+=deps.get(x,[])
 return {'outputs':outs,'inputs':inputs,'calls':calls,'errors':errors}

def needed(calls,functions):
 """The function texts that the calls need, also through other functions, in the order of the page."""
 by={};out=[]
 for t in functions:
  for n in function_names(t):by.setdefault(n,t)
 todo=list(calls);want=set()
 while todo:
  n=todo.pop()
  if n in want or n not in by:continue
  want.add(n);body=by[n]
  todo+=[t for k,(kind,t) in enumerate(tokens(body)) if kind=='id' and t!=n]
 return [t for t in functions if any(n in want for n in function_names(t))]

def param(name):return 'W_'+name

def meta(module,text,functions=()):
 """component.json-like description of the expression box `module` (a name unique in the design)."""
 names=[n for t in functions for n in function_names(t)];r=read(text,names)
 ports=[{'name':n,'direction':'input','width':param(n),'role':'data'} for n in r['inputs']]+[{'name':n,'direction':'output','width':w,'role':'data'} for n,w,_ in r['outputs']]
 return {'module':module,'label':module,'symbol':'expr','qualifier':'','expr':text,'parameters':{param(n):1 for n in r['inputs']},
         'derived':{param(n):n for n in r['inputs']},'ports':ports,'errors':r['errors'],'functions':needed(r['calls'],list(functions)),'outputs':r['outputs']}

def module_text(m):
 """The Verilog module of an expression box: its functions and one assign per output, as written."""
 ins=[p for p in m['ports'] if p['direction']=='input'];head=[f'module {m["module"]}']
 if ins:head[0]+=' #('+', '.join(f'parameter integer {p["width"]} = 1' for p in ins)+')'
 ports=[f'  input wire [{p["width"]}-1:0] {p["name"]}' for p in ins]+[f'  output wire {"[%d:0] " % (w-1) if w>1 else ""}{n}' for n,w,_ in m['outputs']]
 body=[]
 for t in m['functions']:body+=['  '+x for x in t.strip().splitlines()]
 body+=[f'  assign {n} = {e};' for n,_,e in m['outputs']]
 return '\n'.join([head[0]+' (',',\n'.join(ports),');',*body,'endmodule',''])

def name(owner,instance):
 """Module name of the expression box `instance` on the page of module `owner` ('top' for the top design)."""
 return f'{owner}__{instance}'
