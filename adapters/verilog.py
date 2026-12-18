"""Reads module interfaces with Icarus Verilog: does a project part's component.json agree with its RTL, and a
first component.json for a part that has none. Icarus only compiles here (no code of the part runs); the ports and
parameters are taken from its compiled output (.port_info / .param lines, checked with Icarus 12.0)."""
import json,re,shutil,subprocess,tempfile,threading
from pathlib import Path
from core import ir,parts,exprs,fsm

def search(folder):
 """iverilog options so that parts may use other parts, the standard components and `include their own files."""
 dirs=[p for p in sorted(Path(folder).iterdir()) if p.is_dir() and not p.name.startswith('.')] if Path(folder).is_dir() else []
 std=sorted(p.parent for p in (ir.ROOT/'components').glob('*/component.json'))
 return ['-Y','.sv','-Y','.v',*(x for p in dirs for x in ('-y',str(p),'-I',str(p))),*(x for p in std for x in ('-y',str(p)))]

_cache={};_lock=threading.Lock()
def signature(folder):
 return tuple((str(p),s.st_mtime_ns,s.st_size) for p in sorted(Path(folder).rglob('*')) if p.is_file() for s in [p.stat()])

def interface(source,params=None):
 """{'ports': {name: (direction, width)}, 'parameters': {name: int, or None if not an integer}} of the module
 named like the file, with parameter values `params`. ValueError: what Icarus says."""
 if not shutil.which('iverilog'):raise ValueError('Icarus Verilog (iverilog) がないので .sv を確認できません')
 source=Path(source);folder=source.parent.parent;key=(str(source),tuple(sorted((params or {}).items())));sig=signature(folder)
 with _lock:
  hit=_cache.get(key)
  if hit and hit[0]==sig:out=hit[1]
  else:
   out=_read(source,folder,params or {});_cache[key]=(sig,out)
   while len(_cache)>500:_cache.pop(next(iter(_cache)))
 if isinstance(out,str):raise ValueError(out)
 return out

def _read(source,folder,params):
 name=source.stem
 with tempfile.TemporaryDirectory() as tmp:
  o=Path(tmp)/'out'
  cmd=['iverilog','-g2012',*search(folder),'-s',name,*(f'-P{name}.{k}={v}' for k,v in params.items()),'-o',str(o),str(source)]
  try:r=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,errors='replace',timeout=15)
  except subprocess.TimeoutExpired:return 'Icarus での読み取りが 15 秒で終わりませんでした'
  if r.returncode:return (r.stderr or r.stdout).replace(str(source.parent)+'/','').strip()
  text=o.read_text(errors='replace')
 ports,prms,inside={},{},False
 for line in text.splitlines():
  if '.scope ' in line and line.startswith('S_'):
   if inside:break
   inside=f'.scope module, "{name}" "{name}"' in line;continue
  if not inside:continue
  m=re.match(r'\s+\.port_info \d+ /(\w+) (\d+) "(.*)"',line)
  if m:ports[m.group(3)]=(m.group(1).lower(),int(m.group(2)));continue
  m=re.match(r'P_\w+ \.param/(\w+) "(\w+)" (\d)[^,]*, (.*);',line)
  if m and m.group(3)=='0':  # 1: localparam
   v=re.fullmatch(r"(\+?)C4<([01]+)>",m.group(4)) if m.group(1)=='l' else None
   prms[m.group(2)]=None if not v else int(v.group(2),2)-(2**len(v.group(2)) if v.group(1) and v.group(2)[0]=='1' else 0)
 if not inside and not ports:return 'Icarus の出力からポートを読み取れませんでした（Icarus の版が違う可能性があります）'
 return {'ports':ports,'parameters':prms}

def mismatch(meta,params=None):
 """Differences between component.json (meta) and the RTL for these parameter values: [text]."""
 ps={**meta['parameters'],**(params or {})}
 try:real=interface(meta['source'],ps)['ports']
 except ValueError as e:return [str(e)]
 want={p['name']:(p['direction'],ir.width_of(p['width'],ps)) for p in meta['ports']};out=[]
 for n in want:
  if n not in real:out.append(f'ポート {n} が .sv にありません')
  elif want[n][0]!=real[n][0]:out.append(f'ポート {n} の向きが違います（JSON: {want[n][0]}、.sv: {real[n][0]}）')
  elif want[n][1]!=real[n][1]:out.append(f'ポート {n} の幅が違います（JSON: {want[n][1]}、.sv: {real[n][1]}）')
 return out+[f'ポート {n} が component.json にありません' for n in real if n not in want]

_compiled={}
def compile_errors(text,params=None,top=None):
 """What Icarus says about a piece of Verilog (elaborated with these parameters), with the line it points at."""
 key=(text,tuple(sorted((params or {}).items())),top)
 with _lock:
  if key in _compiled:return _compiled[key]
 with tempfile.TemporaryDirectory() as tmp:
  f=Path(tmp)/'box.sv';f.write_text(text);lines=text.splitlines()
  cmd=['iverilog','-g2012','-t','null',*([f'-s',top] if top else []),*(f'-P{top}.{k}={v}' for k,v in (params or {}).items()),str(f)]
  try:r=subprocess.run(cmd,cwd=tmp,capture_output=True,text=True,errors='replace',timeout=15);out=[]
  except subprocess.TimeoutExpired:out=['Icarus did not finish in 15 s']
  else:
   seen=set()
   for m in re.finditer(r'^.*?box\.sv:(\d+):\s*(.*)$',r.stdout+r.stderr,re.M):
    k=int(m.group(1))
    if m.group(2).lower().startswith('warning') or k in seen:continue  # the first message of a line says it
    seen.add(k);out.append(m.group(2).strip()+(f' ({lines[k-1].strip()})' if 0<k<=len(lines) else ''))
   if r.returncode and not out:out=[(r.stderr or r.stdout).strip() or 'Icarus could not compile it']
 out=list(dict.fromkeys(out))
 with _lock:_compiled[key]=out
 return out

def box_errors(d):
 """Expression boxes and function boxes of design d (and its modules) that Icarus does not accept, with the
 widths the boxes really get. Without Icarus nothing is compiled; RTL generation reports the rest."""
 if not shutil.which('iverilog'):return []
 lib=ir.lib_for(d);mods=d.get('modules',{});out=[]
 for owner,x in [('',d)]+[(n+': ',mods[n]) for n in ir.module_order(d)]:
  bad=set()
  for t in x.get('functions',[]):
   names=exprs.function_names(t)
   if not names:out.append(f'{owner}function box: no "function name ... endfunction" in it');bad.add(t);continue
   e=compile_errors(f'module __functions;\n{t}\nendmodule\n');out+=[f'{owner}function {names[0]}: {x}' for x in e]
   if e:bad.add(t)
  if x.get('fsm') and not bad and not fsm.plan(x)['errors']:
   # The whole machine is one module; Icarus finds what the plan cannot (syntax, unknown widths of functions).
   out+=[f'{owner}state machine: {e}' for e in compile_errors(fsm.module_text('__fsm',x),None,'__fsm')]
  for i in ir.resolve(x,lib)[0]['instances']:
   m=lib.get(i['module'])
   if not m or m.get('symbol')!='expr' or m['errors'] or bad&set(m['functions']):continue  # a broken function is reported once
   ps={k:v for k,v in i['parameters'].items() if type(v)==int}
   out+=[f'{owner}{i["name"]}: {e}' for e in compile_errors(exprs.module_text(m),ps,m['module'])]
 return out

def part_errors(d):
 """Project parts used by design d (and its modules) whose component.json and RTL disagree, and expression and
 function boxes that Icarus does not accept. Without Icarus nothing can be compared (the parts list says so);
 this does not stop checking or writing RTL."""
 if not shutil.which('iverilog'):return []
 boxes=box_errors(d)
 lib=ir.library();seen=set();out=[]
 for x in [d]+[d['modules'][n] for n in ir.module_order(d)]:
  for i in ir.resolve(x,ir.lib_for(d))[0]['instances']:
   m=lib.get(i['module']);ps=i['parameters'];key=(i['module'],json.dumps(ps,sort_keys=True))
   if not m or not m.get('project') or key in seen or set(ps)-set(m['parameters']) or any(type(v)!=int for v in ps.values()):continue
   seen.add(key);out+=[f'部品 {i["module"]}: {e}' for e in mismatch(m,ps)]
 return list(dict.fromkeys(out+boxes))

CLOCK=re.compile(r'(i_)?(clk|clock|ck)(_i)?|clk_\w+|\w+_clk',re.I);NOT_CLOCK=re.compile(r'_(en|ena|enable|sel|valid)(_i)?$',re.I)
RESET=re.compile(r'(i_)?(n?)[as]?(rst|reset)(_?n)?(_?i)?',re.I)
def draft(folder):
 """Write component.json for parts/<name>/<name>.sv that has none: ports and integer parameters as Icarus reads
 them, clock and reset guessed from the names. Returns {'path','notes'}; notes say what to look at."""
 folder=Path(folder);name=folder.name;target=folder/'component.json';src=parts.sources(folder,name)
 if target.exists():raise ValueError('component.json は既にあります')
 if len(src)!=1:raise ValueError(f'{name}.sv を parts/{name}/ に 1 つ置いてください')
 info=interface(src[0]);notes=[];text=src[0].read_text(errors='replace')
 ps={k:v for k,v in info['parameters'].items() if v is not None};ps={k:ps[k] for k in sorted(ps,key=lambda k:text.find(k))}
 for k,v in info['parameters'].items():
  if v is None:notes.append(f'パラメータ {k} は整数ではないので含めていません（.sv の既定値のまま使われます）')
 # Which parameters a width follows: raise each one and see.
 grows={n:{} for n in info['ports']}
 for k in ps:
  try:more=interface(src[0],{**ps,k:ps[k]+1})['ports']
  except ValueError:continue
  for n,(_,w) in info['ports'].items():
   if n in more and more[n][1]!=w:grows[n][k]=more[n][1]-w
 ports=[]
 for n,(direction,w) in info['ports'].items():
  if direction not in ('input','output'):raise ValueError(f'ポート {n} は {direction} です。input と output だけが使えます')
  width=w
  if grows[n]:
   rest=w-sum(ps[k] for k in grows[n])
   if all(v==1 for v in grows[n].values()) and rest>=0:width='+'.join([*grows[n],*([str(rest)] if rest else [])])
   else:notes.append(f'ポート {n} の幅は {", ".join(grows[n])} で変わりますが、式を作れませんでした。{w} 固定にしています')
  p={'name':n,'direction':direction,'width':width,'role':'data'};r=RESET.fullmatch(n)
  if direction=='input' and width==1 and CLOCK.fullmatch(n) and not NOT_CLOCK.search(n):p['role']='clock'
  elif direction=='input' and width==1 and r:p['role']='reset';p['active']='low' if r.group(2) or r.group(4) else 'high'
  ports.append(p)
 roles=[f'{p["name"]}={p["role"]}'+(f'({p["active"]})' if 'active' in p else '') for p in ports if p['role']!='data']
 notes.insert(0,'名前から判断した役割: '+(', '.join(roles) or 'なし')+'。違っていたら component.json を直してください')
 with open(target,'x',encoding='utf-8') as f:f.write(json.dumps({'module':name,'label':name,'description':'','parameters':ps,'ports':ports},ensure_ascii=False,indent=2)+'\n')
 return {'path':str(target),'notes':notes}
