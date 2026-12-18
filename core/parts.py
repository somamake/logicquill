"""Parts of a project: <project>/parts/<name>/ with the same files as components/<name>/:
<name>.sv (or .v), component.json and optionally symbol.xml. component.json is written by the user, so it is
checked here; whether it agrees with the RTL is checked by adapters/verilog.py."""
import json
from contextlib import contextmanager
from pathlib import Path
from core import ir

SYMBOLS={'block','mux','gate','not','buf','const','slice','concat'}
ROLES={'data','clock','reset'}

def sources(folder,name):return [p for p in (Path(folder)/(name+e) for e in ('.sv','.v')) if p.is_file()]

def describe(folder):
 """component.json of part folder `folder`, checked and with the optional fields filled in. ValueError tells
 what is wrong. Required: ports (name, direction; width defaults to 1)."""
 folder=Path(folder);name=folder.name
 if not ir.ident(name) or name in ir.KEYWORDS:raise ValueError('フォルダ名が Verilog の識別子ではありません')
 if name in ir.components():raise ValueError('標準の部品と同じ名前です')
 if name in ir.RESERVED:raise ValueError(f'{name} は予約された名前です')
 src=sources(folder,name)
 if not src:raise ValueError(f'{name}.sv がありません')
 if len(src)>1:raise ValueError(f'{name}.sv と {name}.v の両方があります')
 try:m=json.loads((folder/'component.json').read_text(encoding='utf-8'))
 except FileNotFoundError:raise ValueError('component.json がありません')
 except ValueError as e:raise ValueError(f'component.json が JSON として不正です: {e}')
 def need(ok,text):
  if not ok:raise ValueError('component.json: '+text)
 need(isinstance(m,dict),'{ } で囲んでください')
 need(m.get('module',name)==name,f'module はフォルダ名と同じ {name} にしてください')
 m={'label':name,'symbol':'block','parameters':{},**m,'module':name};m.setdefault('qualifier',m['label'])
 need(isinstance(m['label'],str) and isinstance(m['qualifier'],str),'label と qualifier は文字列にしてください')
 need(m['symbol'] in SYMBOLS,f'symbol は {", ".join(sorted(SYMBOLS))} のどれかです')
 ps=m['parameters'];need(isinstance(ps,dict) and all(ir.ident(k) and type(v)==int for k,v in ps.items()),'parameters は {"名前": 整数} です')
 need(isinstance(m.get('ports'),list) and m['ports'],'ports がありません')
 seen=set();ports=[]
 for p in m['ports']:
  need(isinstance(p,dict) and ir.ident(p.get('name')),f'ポートの name が不正です: {p}')
  p={'width':1,'role':'data',**p};n=p['name'];ports.append(p)
  need(n not in seen,f'ポート {n} が重複しています');seen.add(n)
  need(p['direction'] in ('input','output') if 'direction' in p else False,f'ポート {n} の direction は input か output です')
  need(p['role'] in ROLES,f'ポート {n} の role は {", ".join(sorted(ROLES))} のどれかです')
  need(p.get('active') in (None,'low','high'),f'ポート {n} の active は low か high です')
  try:w=ir.width_of(p['width'],ps)
  except Exception:w=None
  need(type(w)==int and 1<=w<=64,f'ポート {n} の width は 1〜64、またはパラメータの式（WIDTH、A+B など）です')
  need(p['role'] not in ('clock','reset') or (p['direction']=='input' and w==1),f'ポート {n}: クロックとリセットは 1 ビットの入力です')
 m['ports']=ports;inputs={p['name'] for p in ports if p['direction']=='input'}
 need(isinstance(m.get('constraints',[]),list),'constraints は配列です')
 for c in m.get('constraints',[]):
  try:ok=ir.holds(c,ps)
  except Exception:ok=None
  need(ok is not None,f'constraints の式が読めません: {c}');need(ok,f'既定値が制約を満たしません: {c}')
 need(isinstance(m.get('derived',{}),dict) and all(k in ps and v in inputs for k,v in m.get('derived',{}).items()),'derived は {"パラメータ": "入力ポート"} です')
 outputs={p['name'] for p in ports if p['direction']=='output'};data={p['name'] for p in ports if p['direction']=='input' and p['role'] not in ('clock','reset')}
 need(isinstance(m.get('comb',{}),dict) and all(k in outputs and isinstance(v,list) and all(x in data for x in v) for k,v in m.get('comb',{}).items()),'comb は {"出力ポート": ["入力ポート", …]} です（クロックとリセットは書きません）')
 for k in ('pin_labels','pin_sides'):need(isinstance(m.get(k,{}),dict) and all(x in seen and isinstance(v,str) for x,v in m.get(k,{}).items()),f'{k} は {{"ポート": "文字列"}} です')
 for k in ('display_parameters','label_parameters'):need(isinstance(m.get(k,[]),list) and all(x in ps for x in m.get(k,[])),f'{k} はパラメータ名の配列です')
 need(isinstance(m.get('palette',[0]),list) and m.get('palette',[0]) and all(isinstance(i,dict) and isinstance(i.get('title'),str) and isinstance(i.get('parameters'),dict) and all(k in ps and type(v)==int for k,v in i['parameters'].items()) for i in m.get('palette',[])),'palette は [{"title": "…", "parameters": {…}}] です')
 m['dir']=str(folder);m['source']=str(src[0]);return m

def scan(folder):
 """({name: description}, {name: why it cannot be used}) of a parts folder (None or missing: none)."""
 good,bad={},{}
 for f in sorted(Path(folder).iterdir()) if folder and Path(folder).is_dir() else []:
  if f.name.startswith('.'):continue
  if f.is_file():
   if f.suffix in ('.sv','.v'):bad[f.name]=f'parts/{f.stem}/ フォルダの中に置いてください'
   continue
  try:good[f.name]=describe(f)
  except (ValueError,OSError) as e:bad[f.name]=str(e)
 return good,bad

@contextmanager
def use(folder):
 """Within the block (one request), core.ir.library() includes the parts of `folder`."""
 token=ir.PROJECT.set(scan(folder) if folder else None)
 try:yield
 finally:ir.PROJECT.reset(token)
