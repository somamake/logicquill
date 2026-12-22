"""Apply a list of small design operations to a drawing (used for the proposals of an AI, see assist.py).

Everything the operations do not mention keeps its place: parts, ports, wire paths and net names. The result is
checked against the same operations carried out on the plain netlist (on_netlist) and against the old geometry;
on a mismatch an error is raised and nothing is changed.

Operations ({"op": ...}); pins are written part.pin, ports of the drawing top.name:
 add        name, module, parameters?, clock?, reset?     add_port    name, direction, width?, role?, active?
 set        name, parameters                              set_port    name, width?, role?, active?
 replace    name, module, pins? {old: new}                rename      name (or top.x), to
 connect    from, to                                      disconnect  to
 name_net   from, name                                    remove      name (or top.x)
In connect and disconnect, to is one pin or a list of pins.

State machines (v1.15.0; the page then holds only ports, states and function boxes, see core/fsm.py):
 add_state       name, outputs?, initial?                  add_transition  from (a state or a frame), to, label?
 add_frame       name, states                              set_initial     name
 set_text        name, text: the outputs of a state, the label of an arrow ("A -> B", "A -> B #2" for the second
                 arrow from A to B), the default box ("default"), the text of an expression box, a function box
                 (named by a function in it)
 add_expr        name, text (an expression box; its pins come from the text)
 add_function    text (a function box)
remove and rename also take a state, a frame or an arrow ("A -> B"); remove also "default" and a function.

Timing charts (v1.17.0; carried out by adapters/chartedit.py, on a page that is a chart):
 set_wave   name, from, to, value (0, 1, text, null) or clock (period)     add_arrow  from [signal, position], to, text?, both?
 rename and remove take a signal, set_text and remove an arrow ("req@2 -> busy@3").
No coordinates: LogicQuill places new things where there is room; the person moves them afterwards.
"""
import xml.etree.ElementTree as E
import copy,re
from adapters import chartedit,drawio as D,routing,symbols
from core import exprs,fsm
from core.ir import library,module_meta,ident,KEYWORDS,lib_for
G=symbols.GRID
GAP_X,GAP_Y=8*G,3*G
FIELDS={'add':({'name','module'},{'parameters','clock','reset'}),'add_port':({'name','direction'},{'width','role','active'}),
 'set':({'name','parameters'},set()),'set_port':({'name'},{'width','role','active'}),'replace':({'name','module'},{'pins'}),
 'rename':({'name','to'},set()),'connect':({'from','to'},set()),'disconnect':({'to'},set()),'name_net':({'from','name'},set()),'remove':({'name'},set()),
 'add_state':({'name'},{'outputs','initial'}),'add_transition':({'from','to'},{'label'}),'add_frame':({'name','states'},set()),'set_initial':({'name'},set()),
 'set_text':({'name','text'},set()),'add_expr':({'name','text'},set()),'add_function':({'text'},set()),
 'set_wave':({'name','from','to'},{'value','clock'}),'add_arrow':({'from','to'},{'text','both'})}
ARROW=re.compile(r'^\s*(.+?)\s*->\s*(.+?)\s*(?:#(\d+))?\s*$')

class OpError(ValueError):pass
def many(v):return v if isinstance(v,list) else [v]
def bare(n):return n[4:] if n.startswith('top.') else n
def owner(ep):return ep.split('.',1)[0]

def checked(ops):
 """The operations have the right form (names and fields); their meaning is checked by on_netlist."""
 if not isinstance(ops,list) or not ops:raise OpError('ops must be a non-empty list of operations')
 for k,o in enumerate(ops):
  if not isinstance(o,dict) or o.get('op') not in FIELDS:raise OpError(f'operation {k}: "op" must be one of {", ".join(FIELDS)}')
  w=f'operation {k} ({o["op"]}): ';need,may=FIELDS[o['op']];have=set(o)-{'op'}
  if need-have:raise OpError(w+'missing '+', '.join(sorted(need-have)))
  if have-need-may:raise OpError(w+'unknown field '+', '.join(sorted(have-need-may)))
  if o['op'] in chartedit.OPS:
   bad=chartedit.form(o)
   if bad:raise OpError(w+bad)
   continue
  texts=[o[f] for f in ('name','module','from','direction','clock','reset') if f in o]+(many(o['to']) if 'to' in o else [])
  if not all(isinstance(t,str) for t in texts) or o['op']=='rename' and not isinstance(o['to'],str):raise OpError(w+'names and pins must be text')
  if not isinstance(o.get('parameters',{}),dict) or any(type(v)!=int for v in o.get('parameters',{}).values()):raise OpError(w+'parameters must be {"NAME": integer}')
  if not isinstance(o.get('pins',{}),dict) or not all(isinstance(v,str) for v in o.get('pins',{}).values()):raise OpError(w+'pins must be {"old pin": "new pin"}')
  if any(not isinstance(o[f],str) for f in ('outputs','label','text') if f in o):raise OpError(w+'outputs, label and text must be text')
  if 'initial' in o and type(o['initial'])!=bool:raise OpError(w+'initial must be true or false')
  if 'states' in o and (not isinstance(o['states'],list) or not o['states'] or not all(isinstance(x,str) for x in o['states'])):raise OpError(w+'states must be a non-empty list of state names')
  if o['op']=='add_frame' and (not o['name'].strip() or '\n' in o['name'] or '->' in o['name']):raise OpError(w+'the name of a frame is one line of text without "->"')
  if 'width' in o and (type(o['width'])!=int or not 1<=o['width']<=64):raise OpError(w+'width must be 1..64')
  if o.get('role') not in (None,'clock','reset') or o.get('active') not in (None,'low','high'):raise OpError(w+'role is clock, reset or null; active is low, high or null')
  if o.get('direction','input') not in ('input','output'):raise OpError(w+'direction must be input or output')
  new={'add':o.get('name'),'add_expr':o.get('name'),'add_state':o.get('name'),'name_net':o.get('name'),'add_port':bare(o.get('name','')),}.get(o['op'])  # rename: checked where it is carried out (a frame may have any one-line name)
  if new is not None and (not ident(new) or new in KEYWORDS or new=='top' and o['op'] in ('add','rename')):raise OpError(w+f'{new!r} cannot be used as a name')
 return ops

def parts_for(s,page):
 """(parts that can be placed on the page, {module of the file: page id}): the library and the file's other pages."""
 f=E.fromstring(s);lib=dict(library());ids={}
 if f.tag=='mxfile':
  table=D.page_table(f)
  for t in table:
   if t['rtl'] and t['index']!=page and t['name'] not in lib and D.module_status(t['name']) is None:lib[t['name']]=module_meta(t['name'],D.load_root(t['root'],table)[0]);ids[t['name']]=t['id']
 # The expression boxes already drawn on the page: their pins can be wired (a new one cannot be added yet).
 try:lib.update({k:v for k,v in lib_for(D.load(s,page)).items() if v.get('symbol')=='expr'})
 except (ValueError,KeyError):pass
 return lib,ids

# --- what the operations mean, on the plain netlist ---------------------------------------------
def netlist(d,lib):
 """What the operations change, without coordinates: parts, ports, wires, and the state machine, the functions and the
 texts of expression boxes."""
 return {'parts':{i['name']:{'module':i['module'],'parameters':D.listed(lib.get(i['module']),i['parameters']),'clock':i.get('clock','auto'),'reset':i.get('reset','auto'),'mirror':bool(i.get('mirror')),**({'expr':i['expr']} if 'expr' in i else {})} for i in d['instances']},
  'ports':{p['name']:{k:p.get(k) for k in ('direction','width','role','active')} for p in d['ports']},
  'driver':{b:n['driver'] for n in d['nets'] for b in n['sinks']},'fsm':machine(d.get('fsm')),'functions':list(d.get('functions',[]))}

def machine(m):
 """A state machine as the operations see it: what the drawing says, without the problems found in it and the depth of frames
 (both follow from where things are drawn)."""
 if m is None:return None
 m=copy.deepcopy(m);m.pop('problems',None)
 for f in m.get('frames',[]):f.pop('depth',None)
 return m
EMPTY={'states':[],'initial':None,'initials':0,'transitions':[],'default':None,'frames':[]}

def arrow_of(m,name):
 """(index in m['transitions'] or ('frame', frame index, index)), for "A -> B" or "A -> B #k"; None if name is not an arrow."""
 g=ARROW.match(name)
 if not g or m is None:return None
 a,b,k=g.group(1),g.group(2),int(g.group(3) or 1)
 hits=[j for j,t in enumerate(m['transitions']) if t['from']==a and t['to']==b]
 for fi,f in enumerate(m['frames']):
  if f['name']==a:hits+=[('frame',fi,j) for j,t in enumerate(f['transitions']) if t['to']==b]
 if not hits:raise OpError(f'no arrow {a} -> {b}')
 if k>len(hits):raise OpError(f'there are {len(hits)} arrows {a} -> {b}, not {k}')
 return hits[k-1]

def function_box(fs,name):
 """Index of the function box that defines function `name`."""
 return next((k for k,t in enumerate(fs) if name in exprs.function_names(t)),None)

def machine_op(n,o):
 """Does operation o belong to the state machine and boxes side (on_machine) rather than to parts and wires?"""
 op=o['op'];m=n.get('fsm');x=o.get('name','')
 if op in ('add_state','add_transition','add_frame','set_initial','add_function'):return True
 if op in ('set_text','remove','rename'):
  if x.startswith('top.') or x in n['parts'] and op!='set_text':return False
  if m is not None:return True  # a state machine page has no parts: the name is of the machine (or unknown there)
  if op=='set_text' and x in n['parts']:return False
  return bool(ARROW.match(x)) or x=='default' or function_box(n['functions'],x) is not None or m is not None and (x in [s['name'] for s in m['states']] or x in [f['name'] for f in m['frames']])
 return False

def on_machine(n,o,w,text):
 """Carry out one state machine or function operation on the model n (in place)."""
 op=o['op'];x=o.get('name');fs=n['functions']
 if op=='add_function':
  names=exprs.function_names(o['text'])
  if not names:raise OpError(w+'the text has no "function name ... endfunction"')
  clash=[k for k in names if function_box(fs,k) is not None]
  if clash:raise OpError(w+f'there is already a function {", ".join(clash)}')
  fs.append(o['text']);text.append(f'関数を追加: {", ".join(names)}');return
 if op in ('set_text','remove') and function_box(fs,x) is not None and not ARROW.match(x):
  k=function_box(fs,x)
  if op=='remove':text.append(f'関数の箱を削除: {", ".join(exprs.function_names(fs[k]))}');del fs[k]
  else:
   if x not in exprs.function_names(o['text']):raise OpError(w+f'the new text must still define {x}')
   text.append(f'関数を変更: {x}');fs[k]=o['text']
  return
 if n['fsm'] is None:
  if n['parts']:raise OpError(w+'a state machine is drawn on a page of its own, without parts: add it on a new page (new_pages)')
  n['fsm']=copy.deepcopy(EMPTY)
 m=n['fsm'];states=[s['name'] for s in m['states']];frames=[f['name'] for f in m['frames']]
 def state(v):
  if v not in states:raise OpError(w+f'no state {v} (states: {", ".join(states) or "none"})')
 if op=='add_state':
  if x in states or x in frames or x in n['ports']:raise OpError(w+f'the name {x} is already used')
  m['states'].append({'name':x,'outputs':o.get('outputs','')});text.append(f'状態を追加: {x}'+(f'（{o["outputs"]}）' if o.get('outputs') else ''))
  if o.get('initial'):
   if m['initials']:raise OpError(w+'there is already an initial state: use set_initial')
   m['initial']=x;m['initials']=1;text.append(f'初期状態: {x}')
 elif op=='add_transition':
  state(o['to']);lab=o.get('label','')
  if o['from'] in frames:m['frames'][frames.index(o['from'])]['transitions'].append({'to':o['to'],'label':lab})
  else:state(o['from']);m['transitions'].append({'from':o['from'],'to':o['to'],'label':lab})
  text.append(f'遷移を追加: {o["from"]} → {o["to"]}'+(f'（{lab}）' if lab else ''))
 elif op=='add_frame':
  if x in states or x in frames:raise OpError(w+f'the name {x} is already used')
  for v in o['states']:state(v)
  m['frames'].append({'name':x,'states':[v for v in states if v in o['states']],'transitions':[]});text.append(f'枠を追加: {x}（{", ".join(o["states"])}）')
 elif op=='set_initial':
  state(x);text.append(f'初期状態: {m["initial"] or "なし"} → {x}');m['initial']=x;m['initials']=1
 elif op=='set_text':
  a=arrow_of(m,x)
  if a is not None:
   t=m['transitions'][a] if not isinstance(a,tuple) else m['frames'][a[1]]['transitions'][a[2]];text.append(f'矢印の文字を変更: {x}: {t["label"] or "（なし）"} → {o["text"] or "（なし）"}');t['label']=o['text']
  elif x=='default':text.append(f'default を変更: {o["text"] or "（なし）"}');m['default']=o['text'] if o['text'] else None
  elif x in states:
   s=m['states'][states.index(x)];text.append(f'状態の出力を変更: {x}: {s["outputs"] or "（なし）"} → {o["text"] or "（なし）"}');s['outputs']=o['text']
  else:raise OpError(w+f'no state, arrow, default box, expression box or function {x}')
 elif op=='rename':
  new=o['to']
  if new in states or new in frames or new in n['ports']:raise OpError(w+f'the name {new} is already used')
  if x in states:
   if not ident(new) or new in KEYWORDS:raise OpError(w+f'{new!r} cannot be the name of a state')
   m['states'][states.index(x)]['name']=new
   for t in m['transitions']:
    for e in ('from','to'):
     if t[e]==x:t[e]=new
   for f in m['frames']:
    f['states']=[new if v==x else v for v in f['states']]
    for t in f['transitions']:
     if t['to']==x:t['to']=new
   if m['initial']==x:m['initial']=new
  elif x in frames:
   if not new.strip() or '\n' in new or '->' in new:raise OpError(w+'the name of a frame is one line of text without "->"')
   m['frames'][frames.index(x)]['name']=new
  else:raise OpError(w+f'no state or frame {x}')
  text.append(f'名前を変更: {x} → {new}')
 elif op=='remove':
  a=arrow_of(m,x)
  if a is not None:
   if isinstance(a,tuple):del m['frames'][a[1]]['transitions'][a[2]]
   else:del m['transitions'][a]
   text.append(f'矢印を削除: {x}')
  elif x=='default':
   if m['default'] is None:raise OpError(w+'there is no default box')
   m['default']=None;text.append('default の箱を削除')
  elif x in frames:del m['frames'][frames.index(x)];text.append(f'枠を削除: {x}（枠から出る矢印も）')
  elif x in states:
   del m['states'][states.index(x)];k=len(m['transitions'])
   m['transitions']=[t for t in m['transitions'] if x not in (t['from'],t['to'])]
   for f in m['frames']:f['states']=[v for v in f['states'] if v!=x];f['transitions']=[t for t in f['transitions'] if t['to']!=x]
   if m['initial']==x:m['initial']=None;m['initials']=0
   text.append(f'状態を削除: {x}（つながる矢印も）')
  else:raise OpError(w+f'no state, frame, arrow or default box {x}')

def on_netlist(n,ops,lib,sides=None):
 """Carry out ops on the netlist n (in place). Returns one Japanese line per change, for the person who decides.
 sides: gets, for each operation, whether it belongs to the state machine and boxes side."""
 sides=[] if sides is None else sides
 parts,ports,drv=n['parts'],n['ports'],n['driver'];text=[];names=lambda v:', '.join(v) or 'none'
 def pins(m):return {p['name']:p['direction'] for p in lib.get(m,{}).get('ports',[])}
 def part(x,w):
  if x not in parts:raise OpError(w+f'no part {x} (parts: {names(parts)})')
 def port(x,w):
  if x not in ports:raise OpError(w+f'no port {x} (ports: {names(ports)})')
 def module(m,w):
  if m not in lib:raise OpError(w+f'unknown module {m}')
 def values(m,ps,w):
  bad=[k for k in ps if k not in lib[m]['parameters']]
  if bad:raise OpError(w+f'{m} has no parameter {names(bad)} (it has: {names(lib[m]["parameters"])})')
 def pin(ep,source,w):
  a,_,b=ep.partition('.')
  if a=='top':port(b,w);drives=ports[b]['direction']=='input'
  else:
   part(a,w);ps=pins(parts[a]['module'])
   if b not in ps:raise OpError(w+f'{a} ({parts[a]["module"]}) has no pin {b} (pins: {names(ps)})')
   drives=ps[b]=='output'
  if drives!=source:raise OpError(w+f'{ep} '+('drives a net and cannot be in "to"' if drives else 'receives a net and cannot be "from"')+' (nets are driven by part outputs and top inputs)')
 def rewire(go):
  new={go(b):go(a) for b,a in drv.items()};drv.clear();drv.update(new)
 def forget(x):
  for b,a in list(drv.items()):
   if x in (b,a) or x in (owner(b),owner(a)):del drv[b]
 fmt=lambda ps:''.join(f'、{k}={v}' for k,v in ps.items());word={'width':'幅','role':'役割','active':'極性'}
 for k,o in enumerate(ops):
  op=o['op'];w=f'operation {k} ({op}): ';x=o.get('name')
  sides.append(machine_op(n,o))
  if sides[-1]:
   try:on_machine(n,o,w,text)
   except OpError as e:raise OpError(str(e) if str(e).startswith(w) else w+str(e))
   continue
  if n.get('fsm') is not None and op in ('add','add_expr'):raise OpError(w+'parts cannot be placed on a state machine page')
  if op=='add_expr':
   if x in parts:raise OpError(w+f'there is already a part {x}')
   mod=exprs.name('top',x);meta=exprs.meta(mod,o['text'],n['functions'])
   if meta['errors']:raise OpError(w+'; '.join(meta['errors']))
   lib[mod]=meta;parts[x]={'module':mod,'parameters':D.listed(meta,{}),'clock':'auto','reset':'auto','mirror':False,'expr':o['text']}
   text.append(f'式の箱を追加: {x}（{o["text"]}）');continue
  if op=='set_text':
   part(x,w)
   if 'expr' not in parts[x]:raise OpError(w+f'{x} is a part, not an expression box')
   mod=parts[x]['module'];meta=exprs.meta(mod,o['text'],n['functions'])
   if meta['errors']:raise OpError(w+'; '.join(meta['errors']))
   ps={p['name']:p['direction'] for p in meta['ports']};lost=sorted({e.split('.',1)[1] for e in [*drv,*drv.values()] if owner(e)==x and pins(mod).get(e.split('.',1)[1])!=ps.get(e.split('.',1)[1])})
   if lost:raise OpError(w+f'the new text has no pin {", ".join(lost)} that is wired now: disconnect it first')
   lib[mod]=meta;parts[x]={**parts[x],'expr':o['text'],'parameters':D.listed(meta,{})};text.append(f'式を変更: {x}: {o["text"]}');continue
  if op=='add':
   module(o['module'],w);values(o['module'],o.get('parameters',{}),w)
   if x in parts:raise OpError(w+f'there is already a part {x}')
   parts[x]={'module':o['module'],'parameters':D.listed(lib[o['module']],o.get('parameters',{})),'clock':o.get('clock','auto'),'reset':o.get('reset','auto'),'mirror':False}
   text.append(f'部品を追加: {x}（{o["module"]}{fmt(o.get("parameters",{}))}）')
  elif op=='add_port':
   x=bare(x)
   if x in ports:raise OpError(w+f'there is already a port {x}')
   ports[x]={'direction':o['direction'],'width':o.get('width',1),'role':o.get('role'),'active':o.get('active')}
   text.append(('入力' if o['direction']=='input' else '出力')+f'ポートを追加: {x}'+(f'[{ports[x]["width"]-1}:0]' if ports[x]['width']>1 else ''))
  elif op=='set':
   part(x,w);module(parts[x]['module'],w);values(parts[x]['module'],o['parameters'],w);now=parts[x]['parameters']
   text+=[f'値を変更: {x} の {q}: {now.get(q,"自動")} → {v}' for q,v in o['parameters'].items()];parts[x]['parameters']={**now,**o['parameters']}
  elif op=='set_port':
   x=bare(x);port(x,w);new={q:o[q] for q in word if q in o};text+=[f'ポートを変更: {x} の{word[q]}: {ports[x][q] or "なし"} → {v or "なし"}' for q,v in new.items()];ports[x]={**ports[x],**new}
  elif op=='replace':
   part(x,w);module(o['module'],w);old=parts[x]['module'];a,b=pins(old),pins(o['module']);given=o.get('pins',{})
   for p,q in given.items():
    if p not in a or q not in b:raise OpError(w+f'pins: there is no {p} on {old} or no {q} on {o["module"]}')
   used={e.split('.',1)[1] for e in [*drv,*drv.values()] if owner(e)==x};to={p:given.get(p,p) for p in used};lost=[p for p in sorted(used) if b.get(to[p])!=a.get(p)]
   if lost:raise OpError(w+f'{o["module"]} has no matching pin for {names(lost)}: map it with "pins" or disconnect it first (pins: {names(b)})')
   if len(set(to.values()))<len(to):raise OpError(w+'two connected pins would become the same pin')
   rewire(lambda e:x+'.'+to[e.split('.',1)[1]] if owner(e)==x else e)
   parts[x]={**parts[x],'module':o['module'],'parameters':D.listed(lib[o['module']],{q:v for q,v in parts[x]['parameters'].items() if q in lib[o['module']]['parameters'] and q not in lib[o['module']].get('derived',{})})}
   text.append(f'部品を交換: {x}（{old} → {o["module"]}）')
  elif op=='rename':
   new=bare(o['to'])
   if not ident(new) or new in KEYWORDS or new=='top' and not x.startswith('top.'):raise OpError(w+f'{new!r} cannot be used as a name')
   if x.startswith('top.'):
    old=bare(x);port(old,w)
    if new in ports:raise OpError(w+f'there is already a port {new}')
    ports[new]=ports.pop(old);rewire(lambda e:'top.'+new if e==x else e)
    for p in parts.values():
     for role in ('clock','reset'):
      if p[role]==old:p[role]=new
   else:
    part(x,w)
    if new in parts:raise OpError(w+f'there is already a part {new}')
    parts[new]=parts.pop(x);rewire(lambda e:new+'.'+e.split('.',1)[1] if owner(e)==x else e)
   text.append(f'名前を変更: {bare(x)} → {new}')
  elif op=='connect':
   pin(o['from'],True,w)
   for b in many(o['to']):
    pin(b,False,w)
    if b in drv:raise OpError(w+f'{b} is already driven by {drv[b]}: disconnect it first')
    drv[b]=o['from']
   text.append(f'接続: {o["from"]} → {", ".join(many(o["to"]))}')
  elif op=='disconnect':
   for b in many(o['to']):
    if b not in drv:raise OpError(w+f'{b} has no wire (pins on the automatic clock / reset have none)')
    text.append(f'切断: {drv.pop(b)} → {b}')
  elif op=='name_net':
   pin(o['from'],True,w)
   if o['from'] not in drv.values():raise OpError(w+f'{o["from"]} has no wire to name')
   text.append(f'ネット名: {o["from"]} を {x} に')
  elif op=='remove':
   if x.startswith('top.'):port(bare(x),w);forget(x);del ports[bare(x)];text.append(f'ポートを削除: {bare(x)}')
   else:part(x,w);forget(x);del parts[x];text.append(f'部品を削除: {x}')
 return text

# --- the drawing -----------------------------------------------------------------------------
def _xywh(o):g=D.cell_of(o).find('mxGeometry');return [float(g.get(k,'0')) for k in ('x','y','width','height')]
def _put(o,x,y):g=D.cell_of(o).find('mxGeometry');g.set('x',D.num(x));g.set('y',D.num(y))
def _snap(v):return G*round(v/G)

class Sheet:
 """The cells of one page, addressed by netlist names."""
 def __init__(s,r,lib,ids):  # taken: ids of removed cells are not used again
  s.r,s.lib,s.ids=r,lib,ids;s.taken=set(s.cells());s.swapped=set();s.changed=set();s.added=[];s.nets=set()
 def cells(s):return {o.get('id'):o for o in s.r}
 def part(s,n):i=next(i for i,m in D.index(s.r)[0].items() if m==n);return s.cells()[i]
 def pin(s,ep):return D.index(s.r)[2][ep]
 def node(s,n):return s.pin(n) if n.startswith('top.') else s.part(n)
 def wires(s):return [(o,ea,eb) for ea,ws in D.wires(s.r).items() for o,_,eb in ws]
 def drop(s,ids):
  """Remove cells and everything attached to them (pins, labels on wires), and lines that end at them, as draw.io does
  (a wire that is not circuit, from a pin of a removed part: docs/sketch-wire-decisions.md)."""
  ids=set(ids);more=True
  while more:
   more={o.get('id') for o in s.r if D.cell_of(o) is not None and (D.cell_of(o).get('parent') in ids or D.cell_of(o).get('edge')=='1' and (D.cell_of(o).get('source') in ids or D.cell_of(o).get('target') in ids))}-ids;ids|=more
  for o in list(s.r):
   if o.get('id') in ids:s.r.remove(o)
 def cut(s,test):
  """Remove the wires with test(driver, sink); a name on a removed wire moves to another wire of its net."""
  names={ea:n[0] for ea,n in D.net_names(s.r).items() if n};gone=[(o.get('id'),ea) for o,ea,eb in s.wires() if test(ea,eb)];s.drop(i for i,_ in gone);left=D.wires(s.r)
  for ea in {ea for _,ea in gone}:
   s.nets.add(ea)
   if ea in names and ea in left and not D.net_names(s.r).get(ea):s.name(ea,names[ea])
 def name(s,ea,n):
  o,c,_=D.wires(s.r)[ea][0]
  for w,_,_ in D.wires(s.r)[ea]:
   s.drop([q.get('id') for q in s.r if q.get('rtl_kind')=='net_label' and D.cell_of(q).get('parent')==w.get('id')]);w.set('label','') if w.tag=='object' else w.set('value','')
  o.set('label',n) if o.tag=='object' else c.set('value',n)
  s.nets.add(ea)
 def connect(s,a,b):
  used=s.taken|set(s.cells());i=base='edge_'+a.replace('.','_')+'__'+b.replace('.','_');j=2
  while i in used:i=f'{base}_{j}';j+=1
  o,c=D.obj(s.r,i,'',D.WIRE_STYLE,vertex=False,rtl_kind='net');c.set('source',s.pin(a).get('id'));c.set('target',s.pin(b).get('id'));E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'});s.nets.add(a)
 def add(s,d,n):
  tmp=E.Element('root');D.export_root(tmp,{'ports':[],'instances':[],'nets':[],**d},s.lib,s.ids);used=s.taken|set(s.cells());new={o.get('id') for o in tmp};tail='';j=2
  while any(i+tail in used for i in new):tail=f'_{j}';j+=1
  for o in tmp:
   o.set('id',o.get('id')+tail);c=D.cell_of(o)
   if c.get('parent') in new:c.set('parent',c.get('parent')+tail)
   s.r.append(o)
  s.added.append(n)
 def apply(s,o,machine_side):
  op=o['op'];x=o.get('name')
  if machine_side:return s.machine_apply(o)
  if op=='add_expr':s.add({'instances':[{'name':x,'module':exprs.name('top',x),'parameters':{},'expr':o['text'],'x':0,'y':0}]},x);return
  if op=='set_text':
   q=s.part(x);m=s.lib[q.get('rtl_module') if q.get('rtl_module')!=D.EXPR else exprs.name('top',x)]
   q.set('label',o['text']);D.apply_symbol(s.r,q,exprs.name('top',x),m,[]);q.set('symbol_version',symbols.version(exprs.name('top',x),q.get('rtl_mirror')=='1',m))
   s.changed.add(q.get('id'));s.swapped.add(q.get('id'));s.nets|={ea for _,ea,eb in s.wires() if x in (owner(ea),owner(eb))};return
  if op=='add':s.add({'instances':[{'name':x,'module':o['module'],'parameters':D.listed(s.lib[o['module']],o.get('parameters',{})),'x':0,'y':0,**{k:o[k] for k in ('clock','reset') if k in o}}]},x)
  elif op=='add_port':s.add({'ports':[{'name':bare(x),'direction':o['direction'],'width':o.get('width',1),'x':0,'y':0,**{k:o[k] for k in ('role','active') if o.get(k)}}]},'top.'+bare(x))
  elif op=='set':q=s.part(x);q.attrib.update({'param_'+k:str(v) for k,v in o['parameters'].items()});s.changed.add(q.get('id'));s.nets|={ea for _,ea,eb in s.wires() if x in (owner(ea),owner(eb))}
  elif op=='set_port':
   ep='top.'+bare(x);q=s.pin(ep);s.changed.add(q.get('id'));s.nets|={ea for _,ea,eb in s.wires() if ep in (ea,eb)}
   for k,a in (('width','rtl_width'),('role','rtl_role'),('active','rtl_active')):
    if k in o:q.set(a,str(o[k])) if o[k] is not None else q.attrib.pop(a,None)
  elif op=='replace':
   q=s.part(x);m=s.lib[o['module']];to=o.get('pins',{});pid=q.get('id')
   D.list_params(q,s.lib.get(q.get('rtl_module')))  # values that were defaults of the old part are kept as well
   for k in [k for k in q.attrib if k.startswith('param_') and (k[6:] not in m['parameters'] or k[6:] in m.get('derived',{}))]+['rtl_page','link']:q.attrib.pop(k,None)
   q.set('rtl_module',o['module']);q.set('label',m['label'])
   if o['module'] in s.ids:D.module_link(q,s.ids[o['module']])
   for p in [p for p in s.r if D.cell_of(p) is not None and D.cell_of(p).get('parent')==pid and p.get('rtl_kind')=='pin']:p.set('rtl_pin',to.get(p.get('rtl_pin'),p.get('rtl_pin')))
   # Pins that are not mapped but whose name another pin now takes: they carry no wire (checked), drop them.
   wired={D.cell_of(w).get(e) for w,_,_ in s._raw_wires() for e in ('source','target')};seen={}
   for p in [p for p in s.r if D.cell_of(p) is not None and D.cell_of(p).get('parent')==pid and p.get('rtl_kind')=='pin']:
    n=p.get('rtl_pin')
    if n in seen:
     loser=p if p.get('id') not in wired else seen[n];s.drop([loser.get('id')])
     if loser is p:continue
    seen[n]=p
   D.list_params(q,m);D.apply_symbol(s.r,q,o['module'],m,[]);q.set('symbol_version',symbols.version(o['module'],q.get('rtl_mirror')=='1',m));s.changed.add(pid);s.swapped.add(pid);s.nets|={ea for _,ea,eb in s.wires() if x in (owner(ea),owner(eb))}
  elif op=='rename':
   new=bare(o['to']);q=s.node(x)
   if x.startswith('top.'):
    q.set('rtl_name',new);go=lambda e:'top.'+new if e==x else e
    for p in s.r:
     for a in ('rtl_clock','rtl_reset'):
      if p.get('rtl_kind')=='instance' and p.get(a)==bare(x):p.set(a,new)
   else:q.set('rtl_instance',new);go=lambda e:new+'.'+e.split('.',1)[1] if owner(e)==x else e
   for j in s.r:
    if j.get('rtl_kind')=='junction':j.set('rtl_net',go(j.get('rtl_net','')))
   s.nets={go(e) for e in s.nets};s.added=['top.'+new if x.startswith('top.') and n==x else new if n==x else n for n in s.added];s.changed.add(q.get('id'))
  elif op=='connect':[s.connect(o['from'],b) for b in many(o['to'])]
  elif op=='disconnect':bs=set(many(o['to']));s.cut(lambda a,b:b in bs)
  elif op=='name_net':s.name(o['from'],x)
  elif op=='remove':
   s.cut(lambda a,b:x in (a,b) or x in (owner(a),owner(b)));s.drop([s.node(x).get('id')]);s.added=[n for n in s.added if n!=x]
 def _raw_wires(s):return [(o,None,None) for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1']

 # --- state machines, expression and function boxes ---
 def new_id(s,base):
  used=s.taken|set(s.cells());i=base;j=2
  while i in used:i=f'{base}_{j}';j+=1
  return i
 def kind(s,k):return [o for o in s.r if o.get('rtl_kind')==k]
 def text(s,o):return D.label_of(o).replace('\r\n','\n')
 def set_text(s,o,t):
  o.set('label',t) if o.tag=='object' else D.cell_of(o).set('value',t);s.changed.add(o.get('id'))
 def rect(s,o):return D.absolute_rect(s.cells(),o.get('id'))
 def state(s,name):return next(o for o in s.kind('state') if fsm.state_name(s.text(o))[0]==name)
 def frame(s,name):return next(o for k,o in enumerate(s.kind('fsm_frame')) if (s.text(o).split('\n')[0].strip() or f'frame{k+1}')==name)
 def edges(s):return [o for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1']
 def ends(s,o):c=D.cell_of(o);return c.get('source'),c.get('target')
 def arrow(s,name):
  """The arrow cell "A -> B #k", in the order the drawing is read (arrows of states, then of frames)."""
  g=ARROW.match(name);a,b,k=g.group(1),g.group(2),int(g.group(3) or 1);ids={o.get('id'):fsm.state_name(s.text(o))[0] for o in s.kind('state')}
  fr={o.get('id'):s.frame_name(o) for o in s.kind('fsm_frame')}
  hits=[o for o in s.edges() if ids.get(s.ends(o)[0])==a and ids.get(s.ends(o)[1])==b]+[o for o in s.edges() if fr.get(s.ends(o)[0])==a and ids.get(s.ends(o)[1])==b]
  return hits[k-1]
 def frame_name(s,o):
  k=s.kind('fsm_frame').index(o);return s.text(o).split('\n')[0].strip() or f'frame{k+1}'
 def vertex(s,id,text,style,kind,w,h,x,y):
  """A new box of the state machine or a function box at (x, y), moved right until it is clear of everything."""
  boxes=[s.rect(o) for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('vertex')=='1' and D.cell_of(o).get('parent')=='1' and o.get('rtl_kind')!='fsm_frame']
  x,y=_snap(x),_snap(y)
  while any(x<a+c+2*G and x+w>a-2*G and y<b+e+2*G and y+h>b-2*G for a,b,c,e in boxes):x+=2*G
  o,c=D.obj(s.r,s.new_id(id),text,style,rtl_kind=kind);D.geometry(c,x,y,w,h);s.changed.add(o.get('id'));return o
 def size(s,o):
  t=s.text(o).split('\n');g=D.cell_of(o).find('mxGeometry')
  if o.get('rtl_kind')=='state':w,h=max(100,8*max(len(x) for x in t)+30),max(60,16*len(t)+30)
  else:w,h=max(160,8*max(len(x) for x in t)+20),16*len(t)+16
  g.set('width',D.num(max(w,float(g.get('width',0))) if o.get('rtl_kind')=='state' else w));g.set('height',D.num(max(h,float(g.get('height',0))) if o.get('rtl_kind')=='state' else h))
 def link(s,a,b,label,points=()):
  o,c=D.obj(s.r,s.new_id('arrow_'+a.get('id')+'__'+b.get('id')),label,D.TRANSITION_STYLE,vertex=False);c.set('source',a.get('id'));c.set('target',b.get('id'))
  g=E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
  if points:
   q=E.SubElement(g,'Array',**{'as':'points'})
   for x,y in points:E.SubElement(q,'mxPoint',x=D.num(_snap(x)),y=D.num(_snap(y)))
  s.changed.add(o.get('id'));return o
 def bend(s,a,b):
  """Waypoints of a new arrow between states a and b: a loop over the state, or a bow beside the arrows already there."""
  (x1,y1,w1,h1),(x2,y2,w2,h2)=s.rect(a),s.rect(b);cx1,cy1,cx2,cy2=x1+w1/2,y1+h1/2,x2+w2/2,y2+h2/2
  same=[o for o in s.edges() if set(s.ends(o))=={a.get('id'),b.get('id')}]
  if a is b:k=len(same);return [(cx1-30,y1-50-30*k),(cx1+30,y1-50-30*k)]
  dx,dy=cx2-cx1,cy2-cy1;n=max(1.0,(dx*dx+dy*dy)**.5)
  # States the straight line would cross: bow around them (on the left of the direction of travel: below when going right).
  def crosses(q):
   x,y,w,h=s.rect(q)
   return any(x<cx1+dx*t<x+w and y<cy1+dy*t<y+h for t in (j/40 for j in range(1,40)))
  hit=[s.rect(q) for q in s.kind('state') if q is not a and q is not b and crosses(q)]
  if not same and not hit:return []
  off=max([60*len(same)]+[h/2+60 for _,_,_,h in hit])
  return [((cx1+cx2)/2-dy/n*off,(cy1+cy2)/2+dx/n*off)]
 def fsm_place(s):
  """Where a new state goes: right of the states and frames, level with the first state."""
  rs=[s.rect(o) for o in s.kind('state')+s.kind('fsm_frame')+s.kind('initial')]
  return (max(a+c for a,_,c,_ in rs)+160 if rs else 24*G,s.rect(s.kind('state')[0])[1] if s.kind('state') else 20*G)
 def initial_to(s,o):
  marks=s.kind('initial')
  for e in s.edges():
   if s.ends(e)[0] in {m.get('id') for m in marks}:s.drop([e.get('id')])
  if not marks:x,y,w,h=s.rect(o);marks=[s.vertex('initial',' ',D.INITIAL_STYLE,'initial',20,20,x-80,y+h/2-10)]
  for m in marks[1:]:s.drop([m.get('id')])
  s.link(marks[0],o,'')
 def machine_apply(s,o):
  op=o['op'];x=o.get('name')
  if op=='add_function':
   t=o['text'];lines=t.split('\n');w,h=max(200,7*max(len(v) for v in lines)+20),14*len(lines)+12
   top=min([s.rect(q)[1] for q in s.r if D.cell_of(q) is not None and D.cell_of(q).get('vertex')=='1' and D.cell_of(q).get('parent')=='1'],default=4*G)
   s.vertex('function_box',t,D.FUNCTION_STYLE,'function',w,h,2*G,top-h-3*G);return
  fbox=[q for q in s.kind('function') if x in exprs.function_names(s.text(q))] if op in ('set_text','remove') and not ARROW.match(x or '') else []
  if fbox:
   if op=='remove':s.drop([fbox[0].get('id')])
   else:
    s.set_text(fbox[0],o['text']);lines=o['text'].split('\n');g=D.cell_of(fbox[0]).find('mxGeometry');g.set('width',D.num(max(200,7*max(len(v) for v in lines)+20)));g.set('height',D.num(14*len(lines)+12))
   return
  if op=='add_state':
   t=x+('\n'+o['outputs'] if o.get('outputs') else '');lines=t.split('\n');w,h=max(100,8*max(len(v) for v in lines)+30),max(60,16*len(lines)+30)
   q=s.vertex('state_'+x,t,D.STATE_STYLE,'state',w,h,*s.fsm_place())
   if o.get('initial'):s.initial_to(q)
  elif op=='add_transition':
   b=s.state(o['to'])
   try:a=s.state(o['from']);pts=s.bend(a,b)
   except StopIteration:a=s.frame(o['from']);pts=[]
   s.link(a,b,o.get('label',''),pts)
  elif op=='add_frame':
   want=set(o['states']);inner=[s.rect(q) for q in s.kind('fsm_frame') if s.members(q) and s.members(q)<=want]
   rs=[s.rect(s.state(v)) for v in o['states']]+inner;m=2*G
   x0,y0=min(a for a,_,_,_ in rs)-m,min(b for _,b,_,_ in rs)-m-G;x1,y1=max(a+c for a,_,c,_ in rs)+m,max(b+e for _,b,_,e in rs)+m
   q,c=D.obj(s.r,s.new_id('frame_'+re.sub(r'\W','_',x)),x,D.FRAME_STYLE,rtl_kind='fsm_frame');D.geometry(c,x0,y0,x1-x0,y1-y0);s.changed.add(q.get('id'))
   if s.members(q)!=want:raise OpError(f'frame {x} cannot be drawn around just {", ".join(sorted(want))}: it would also hold {", ".join(sorted(s.members(q)-want))}; ask the person to move the states first')
   for f in s.kind('fsm_frame'):
    if f is q:continue
    a,b,c2,e=s.rect(f);inside=lambda p,r:p[0]>=r[0] and p[1]>=r[1] and p[0]+p[2]<=r[0]+r[2] and p[1]+p[3]<=r[1]+r[3]
    me=s.rect(q);apart=me[0]+me[2]<a or a+c2<me[0] or me[1]+me[3]<b or b+e<me[1]
    if not (apart or inside(me,(a,b,c2,e)) or inside((a,b,c2,e),me)):raise OpError(f'frame {x} would cross frame {s.frame_name(f)}; ask the person to move the states or frames first')
  elif op=='set_initial':s.initial_to(s.state(x))
  elif op=='set_text':
   if ARROW.match(x):
    # into the arrow's own text; a text typed on the arrow in draw.io (a child cell) is replaced by it
    q=s.arrow(x);s.drop([k.get('id') for k in s.r if D.cell_of(k) is not None and D.cell_of(k).get('parent')==q.get('id') and D.cell_of(k).get('vertex')=='1']);s.set_text(q,o['text'])
   elif x=='default':
    q=(s.kind('fsm_default') or [None])[0]
    if q is None and o['text']:
     sts=[s.rect(v) for v in s.kind('state')];lines=('default\n'+o['text']).split('\n');h=16*len(lines)+16
     s.vertex('fsm_default','default\n'+o['text'],D.DEFAULT_STYLE,'fsm_default',max(160,8*max(len(v) for v in lines)+20),h,min([a for a,_,_,_ in sts],default=24*G),min([b for _,b,_,_ in sts],default=20*G)-h-4*G)
    elif q is not None and not o['text']:s.drop([q.get('id')])
    elif q is not None:s.set_text(q,'default\n'+o['text']);s.size(q)
   else:q=s.state(x);s.set_text(q,x+('\n'+o['text'] if o['text'] else ''));s.size(q)
  elif op=='rename':
   try:q=s.state(x);s.set_text(q,'\n'.join([o['to'],*s.text(q).split('\n')[1:]]))
   except StopIteration:q=s.frame(x);s.set_text(q,'\n'.join([o['to'],*s.text(q).split('\n')[1:]]))
  elif op=='remove':
   if ARROW.match(x):s.drop([s.arrow(x).get('id')])
   elif x=='default':s.drop([q.get('id') for q in s.kind('fsm_default')])
   else:
    try:q=s.state(x)
    except StopIteration:q=s.frame(x)
    gone={q.get('id')};marks={m.get('id') for m in s.kind('initial')}
    for e in s.edges():
     a,b=s.ends(e)
     if q.get('id') in (a,b):gone.add(e.get('id'));gone|={a} if a in marks else set()
    s.drop(gone)
 def members(s,f):
  """States whose centre is in frame f, as the drawing is read."""
  a,b,c,e=s.rect(f);out=set()
  for q in s.kind('state'):
   x,y,w,h=s.rect(q)
   if a<=x+w/2<=a+c and b<=y+h/2<=b+e:out.add(fsm.state_name(s.text(q))[0])
  return out

 def extent(s,o):
  """Space a part takes: body, pins, name and parameter line."""
  x,y,w,h=_xywh(o);L,T,R,B=x,y,x+w,y+h
  for q in s.r:
   c=D.cell_of(q)
   if c is not None and c.get('parent')==o.get('id') and c.get('vertex')=='1' and c.find('mxGeometry').get('relative')!='1':a,b,m,n=_xywh(q);L=min(L,x+a);T=min(T,y+b);R=max(R,x+a+m);B=max(B,y+b+n)
  return L,T,R,B

 def place(s,driver,routes):
  """Positions for the added parts and ports: right of what drives them and level with it, inputs in the left
  column, outputs in the right one, always clear of everything that is already there."""
  ow={m:i for i,m in D.index(s.r)[0].items()};tops=[e for e in D.index(s.r)[2] if e.startswith('top.')];nodes=[*ow,*tops];cell={n:s.node(n) for n in nodes}
  of=lambda ep:ep if ep.startswith('top.') else owner(ep);todo=[n for n in nodes if n in s.added];done=[n for n in nodes if n not in s.added]
  output=lambda n:n.startswith('top.') and cell[n].get('rtl_direction')=='output'
  into={n:[(a,b) for b,a in driver.items() if of(b)==n and of(a)!=n] for n in nodes};box={n:s.extent(cell[n]) for n in done};lines=[(min(a[0],b[0]),min(a[1],b[1]),max(a[0],b[0]),max(a[1],b[1])) for p in routes.values() for a,b in zip(p,p[1:])]
  others=[(lambda g:(g[0],g[1],g[0]+g[2],g[1]+g[3]))(_xywh(o)) for o in s.r if o.get('rtl_kind') in (None,'function',*D.FSM_KINDS) and D.cell_of(o) is not None and D.cell_of(o).get('vertex')=='1' and D.cell_of(o).get('parent')=='1' and D.cell_of(o).find('mxGeometry') is not None]
  def free(n,x,y):
   o=cell[n];x,y=_snap(x),_snap(y);_put(o,x,y);L,T,R,B=s.extent(o)
   clash=lambda d:any(L<b[2]+2*G and R>b[0]-2*G and T+d<b[3]+GAP_Y/2 and B+d>b[1]-GAP_Y/2 for b in [*box.values(),*others]) or any(L<l[2] and R>l[0] and T+d<=l[3] and B+d>=l[1] for l in lines)
   d=0
   while clash(d):d+=G
   _put(o,x,y+d);box[n]=(L,T+d,R,B+d);done.append(n);todo.remove(n)
  for n in [n for n in todo if n.startswith('top.') and not output(n)]:
   col=[m for m in done if m.startswith('top.') and not output(m)];free(n,min([_xywh(cell[m])[0] for m in col],default=40),max([box[m][3] for m in col],default=G)+GAP_Y)
  while todo:
   ready=[n for n in todo if not output(n) and all(of(a) in done for a,_ in into[n])] or [n for n in todo if not output(n)] or todo
   n=ready[0];o=cell[n];src=[(a,b) for a,b in into[n] if of(a) in done];_put(o,0,0);left=s.extent(o)[0]
   x=max([box[of(a)][2] for a,_ in src],default=200)+GAP_X-left
   if output(n):
    col=[_xywh(cell[m])[0] for m in done if output(m)];x=max([x,*col]) if col else max([x]+[b[2]+GAP_X for b in [*box.values(),*others]])
   tips=routing.Page(s.r).tips if src else {};a,b=src[0] if src else (None,None)
   free(n,x,tips[a][1]-tips[b][1] if src and a in tips and b in tips else 60)

def _arranged(r):
 """What a person arranged: positions and sizes of parts, ports and own shapes, ends and path of wires."""
 out={}
 for o in r:
  c=D.cell_of(o);g=c.find('mxGeometry') if c is not None else None
  if g is None or o.get('rtl_kind') not in ('instance','port','net',None):continue
  out[o.get('id')]=(c.get('source'),c.get('target'),tuple(routing.waypoints(c))) if c.get('edge')=='1' else (c.get('parent'),*_xywh(o))
 return out

def apply(s,ops,page=None,routes=None):
 """Returns {'text', 'lines': what changes (Japanese), 'cells': ids to highlight, 'nets': drivers of the nets touched}. routes: wire paths as draw.io draws
 them now ({id: points}); without them new wires are led around parts but not around existing wires."""
 checked(ops);f=E.fromstring(s);page=page if f.tag=='mxGraphModel' else D.page_index(f,page)
 if D.is_chart(D.root(s,page)):return chartedit.apply(s,ops,page)
 wave=next((k for k,o in enumerate(ops) if o['op'] in chartedit.OPS),None)
 if wave is not None:raise OpError(f'operation {wave} ({ops[wave]["op"]}): the page is not a timing chart; a new chart is a new page with "grid" (new_pages)')
 lib,ids=parts_for(s,page);before=D.load(s,page);r=D.root(s,page);want=netlist(before,lib)
 names={ea:n[0] for ea,n in D.net_names(r).items() if n};old=_arranged(r);was_ours={}
 sides=[];lines=on_netlist(want,ops,lib,sides);sheet=Sheet(r,lib,ids)
 for o,side in zip(ops,sides):
  try:sheet.apply(o,side)
  except StopIteration:raise RuntimeError(f'{o["op"]} {o.get("name","")}: not found in the drawing; nothing was changed')
 routes={i:p for i,p in (routes or {}).items()};here=set(sheet.cells());routes={i:p for i,p in routes.items() if i in here}
 sheet.place(want['driver'],routes)
 fsm_cells={o.get('id') for o in r if o.get('rtl_kind') in D.FSM_KINDS}
 new={o.get('id') for o in r if o.get('id') not in old and D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1' and not {D.cell_of(o).get('source'),D.cell_of(o).get('target')}&fsm_cells}
 # Wires on a part whose pins moved: lead them again, unless a person bent them.
 page_now=routing.Page(r);moved=set();swapped=sheet.swapped
 for i,(o,c,ea,eb) in page_now.wires.items():
  if i in new or not {page_now.owner[ea],page_now.owner[eb]}&swapped:continue
  mark=D.style_value(c,'rtlRoute')
  if not routing.waypoints(c) or mark and routing._routed_here(c,page_now.tips[ea],page_now.tips[eb],mark):moved.add(i)
 touched={page_now.all[i] for i in new|moved}|sheet.nets;pins={x for i in new|moved if i in page_now.wires for x in (D.cell_of(page_now.wires[i][0]).get('source'),D.cell_of(page_now.wires[i][0]).get('target'))}
 show=sheet.changed|{sheet.node(n).get('id') for n in sheet.added};arrows={i for i in sheet.changed if i in sheet.cells() and D.cell_of(sheet.cells()[i]).get('edge')=='1'}
 D.refresh_labels(r,show);D.snap_wires(r,pins);routing.route(r,routes,new|moved)
 out=lambda:D.replace_page(f,page or 0,r);d=D.load(out(),page);D.tidy_nets(r,D.endpoint_widths(d),touched);D.junctions(r,routes,touched)
 live=D.wires(r);sheet.drop([o.get('id') for o in r if o.get('rtl_kind')=='junction' and o.get('rtl_net') not in live])
 text=D.color_clocks(out(),page)['text']
 after=D.load(text,page);got=netlist(after,lib);r=D.root(text,page);now=_arranged(r)
 if got!=want:raise RuntimeError('the drawing does not match the operations; nothing was changed')
 bad=[i for i in old if i in now and i not in moved and i not in swapped and old[i]!=now[i]]
 kept={ea:n for ea,n in names.items() if ea not in touched};label={ea:n[0] for ea,n in D.net_names(r).items() if n}
 if bad or any(label.get(ea)!=n for ea,n in kept.items() if ea in {x['driver'] for x in after['nets']}):raise RuntimeError('the edit would disturb the existing drawing; nothing was changed')
 return {'text':text,'lines':lines,'cells':sorted(i for i in show|new|moved|arrows if i in now or i in {o.get('id') for o in r}),'nets':sorted(touched)}

def dots(s,page,routes,nets):
 """Junction dots of the nets an edit touched, once draw.io has drawn the new wires (routes). {'text','count'}"""
 r=D.root(s,page);ch=D.junctions(r,routes,set(nets))
 if not ch:return {'text':s,'count':0}
 f=E.fromstring(s);return {'text':D.color_clocks(D.replace_page(f,page,r),page)['text'],'count':len(ch)}
