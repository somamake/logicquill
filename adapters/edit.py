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
"""
import xml.etree.ElementTree as E
from adapters import drawio as D,routing,symbols
from core.ir import library,module_meta,ident,KEYWORDS,lib_for
G=symbols.GRID
GAP_X,GAP_Y=8*G,3*G
FIELDS={'add':({'name','module'},{'parameters','clock','reset'}),'add_port':({'name','direction'},{'width','role','active'}),
 'set':({'name','parameters'},set()),'set_port':({'name'},{'width','role','active'}),'replace':({'name','module'},{'pins'}),
 'rename':({'name','to'},set()),'connect':({'from','to'},set()),'disconnect':({'to'},set()),'name_net':({'from','name'},set()),'remove':({'name'},set())}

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
  texts=[o[f] for f in ('name','module','from','direction','clock','reset') if f in o]+(many(o['to']) if 'to' in o else [])
  if not all(isinstance(t,str) for t in texts) or o['op']=='rename' and not isinstance(o['to'],str):raise OpError(w+'names and pins must be text')
  if not isinstance(o.get('parameters',{}),dict) or any(type(v)!=int for v in o.get('parameters',{}).values()):raise OpError(w+'parameters must be {"NAME": integer}')
  if not isinstance(o.get('pins',{}),dict) or not all(isinstance(v,str) for v in o.get('pins',{}).values()):raise OpError(w+'pins must be {"old pin": "new pin"}')
  if 'width' in o and (type(o['width'])!=int or not 1<=o['width']<=64):raise OpError(w+'width must be 1..64')
  if o.get('role') not in (None,'clock','reset') or o.get('active') not in (None,'low','high'):raise OpError(w+'role is clock, reset or null; active is low, high or null')
  if o.get('direction','input') not in ('input','output'):raise OpError(w+'direction must be input or output')
  new={'add':o.get('name'),'name_net':o.get('name'),'add_port':bare(o.get('name','')),'rename':bare(o['to']) if o['op']=='rename' else None}.get(o['op'])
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
 return {'parts':{i['name']:{'module':i['module'],'parameters':D.listed(lib.get(i['module']),i['parameters']),'clock':i.get('clock','auto'),'reset':i.get('reset','auto'),'mirror':bool(i.get('mirror'))} for i in d['instances']},
  'ports':{p['name']:{k:p.get(k) for k in ('direction','width','role','active')} for p in d['ports']},
  'driver':{b:n['driver'] for n in d['nets'] for b in n['sinks']}}

def on_netlist(n,ops,lib):
 """Carry out ops on the netlist n (in place). Returns one Japanese line per change, for the person who decides."""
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
  """Remove cells and everything attached to them (pins, labels on wires)."""
  ids=set(ids);more=True
  while more:
   more={o.get('id') for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('parent') in ids}-ids;ids|=more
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
 def apply(s,o):
  op=o['op'];x=o.get('name')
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
  others=[(lambda g:(g[0],g[1],g[0]+g[2],g[1]+g[3]))(_xywh(o)) for o in s.r if o.get('rtl_kind') is None and D.cell_of(o) is not None and D.cell_of(o).get('vertex')=='1' and D.cell_of(o).get('parent')=='1' and D.cell_of(o).find('mxGeometry') is not None]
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
    col=[_xywh(cell[m])[0] for m in done if output(m)];x=max([x,*col]) if col else max([x]+[b[2]+GAP_X for b in box.values()])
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
 checked(ops);f=E.fromstring(s);page=page if f.tag=='mxGraphModel' else D.page_index(f,page);lib,ids=parts_for(s,page);before=D.load(s,page);r=D.root(s,page);want=netlist(before,lib)
 names={ea:n[0] for ea,n in D.net_names(r).items() if n};old=_arranged(r);was_ours={}
 lines=on_netlist(want,ops,lib);sheet=Sheet(r,lib,ids)
 for o in ops:sheet.apply(o)
 routes={i:p for i,p in (routes or {}).items()};here=set(sheet.cells());routes={i:p for i,p in routes.items() if i in here}
 sheet.place(want['driver'],routes)
 new={o.get('id') for o in r if o.get('id') not in old and D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1'}
 # Wires on a part whose pins moved: lead them again, unless a person bent them.
 page_now=routing.Page(r);moved=set();swapped=sheet.swapped
 for i,(o,c,ea,eb) in page_now.wires.items():
  if i in new or not {page_now.owner[ea],page_now.owner[eb]}&swapped:continue
  mark=D.style_value(c,'rtlRoute')
  if not routing.waypoints(c) or mark and routing._routed_here(c,page_now.tips[ea],page_now.tips[eb],mark):moved.add(i)
 touched={page_now.all[i] for i in new|moved}|sheet.nets;pins={x for i in new|moved if i in page_now.wires for x in (D.cell_of(page_now.wires[i][0]).get('source'),D.cell_of(page_now.wires[i][0]).get('target'))}
 show=sheet.changed|{sheet.node(n).get('id') for n in sheet.added}
 D.refresh_labels(r,show);D.snap_wires(r,pins);routing.route(r,routes,new|moved)
 out=lambda:D.replace_page(f,page or 0,r);d=D.load(out(),page);D.tidy_nets(r,D.endpoint_widths(d),touched);D.junctions(r,routes,touched)
 live=D.wires(r);sheet.drop([o.get('id') for o in r if o.get('rtl_kind')=='junction' and o.get('rtl_net') not in live])
 text=D.color_clocks(out(),page)['text']
 after=D.load(text,page);got=netlist(after,lib);r=D.root(text,page);now=_arranged(r)
 if got!=want:raise RuntimeError('the drawing does not match the operations; nothing was changed')
 bad=[i for i in old if i in now and i not in moved and i not in swapped and old[i]!=now[i]]
 kept={ea:n for ea,n in names.items() if ea not in touched};label={ea:n[0] for ea,n in D.net_names(r).items() if n}
 if bad or any(label.get(ea)!=n for ea,n in kept.items() if ea in {x['driver'] for x in after['nets']}):raise RuntimeError('the edit would disturb the existing drawing; nothing was changed')
 return {'text':text,'lines':lines,'cells':sorted(i for i in show|new|moved if i in now),'nets':sorted(touched)}

def dots(s,page,routes,nets):
 """Junction dots of the nets an edit touched, once draw.io has drawn the new wires (routes). {'text','count'}"""
 r=D.root(s,page);ch=D.junctions(r,routes,set(nets))
 if not ch:return {'text':s,'count':0}
 f=E.fromstring(s);return {'text':D.color_clocks(D.replace_page(f,page,r),page)['text'],'count':len(ch)}
