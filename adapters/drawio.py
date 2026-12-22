import xml.etree.ElementTree as E,json,base64,zlib,urllib.parse,re,copy
from core.ir import library,components,lib_for,module_meta,validate,resolve,width_of,ident,KEYWORDS,RESERVED
from core import clocks,exprs,fsm
from adapters import symbols

# Legacy (builtin-1/2) pin styles: kept so older diagrams still load and migrate.
PIN_STYLE='fillColor=#ffffff;strokeColor=#000000;fontSize=10;verticalLabelPosition=bottom;verticalAlign=top;resizable=0;movable=0;'
CLOCK_PIN_STYLE='shape=triangle;direction=north;perimeter=trianglePerimeter;'+PIN_STYLE
DATA_PIN_STYLE='shape=ellipse;perimeter=ellipsePerimeter;'+PIN_STYLE
TAG_STYLE='text;html=0;fontSize=8;align=center;verticalAlign=middle;resizable=0;movable=0;connectable=0;editable=0;strokeColor=none;'
# Top ports: pentagon flags pointing in the signal direction (both point east: inputs feed the circuit
# from the left, outputs leave it to the right). Inputs connect at the tip, outputs at the flat end.
PORT_STYLE='shape=mxgraph.arrows2.arrow;dy=0;dx=10;notch=0;direction=east;whiteSpace=wrap;html=0;fontSize=11;fillColor=#ffffff;strokeColor=#000000;'
PORT_POINTS={'input':'points=[[1,0.5,0,0,0]];','output':'points=[[0,0.5,0,0,0]];'}
WIRE_STYLE='edgeStyle=orthogonalEdgeStyle;endArrow=none;rounded=0;html=0;'
DECO=symbols.DECO
NET_LABEL_STYLE='text;html=0;fontSize=10;labelBackgroundColor=none;verticalAlign=bottom;resizable=0;'+'connectable=0;'
# A function box (v1.12.0): Verilog function text, monospace, no pins.
FUNCTION_STYLE='rounded=0;whiteSpace=nowrap;html=0;connectable=0;fillColor=#f5f5f5;strokeColor=#000000;fontSize=11;fontFamily=Courier New;align=left;verticalAlign=top;spacingLeft=6;spacingTop=4;'
# State machine (v1.13.0): a state is an ellipse (label: name, then its outputs), the initial mark a black dot
# with an arrow to the state that reset enters, the default box a rectangle starting with "default".
STATE_STYLE='ellipse;whiteSpace=nowrap;html=0;fillColor=#ffffff;strokeColor=#000000;fontSize=11;fontFamily=Courier New;align=center;verticalAlign=middle;perimeter=ellipsePerimeter;'
INITIAL_STYLE='ellipse;html=0;fillColor=#000000;strokeColor=#000000;resizable=0;perimeter=ellipsePerimeter;'
DEFAULT_STYLE='rounded=0;whiteSpace=nowrap;html=0;fillColor=#ffffff;strokeColor=#000000;fontSize=11;fontFamily=Courier New;align=left;verticalAlign=top;spacingLeft=6;spacingTop=4;'
TRANSITION_STYLE='endArrow=classic;html=0;curved=1;fontSize=11;fontFamily=Courier New;labelBackgroundColor=#ffffff;'
FRAME_STYLE='rounded=1;arcSize=6;whiteSpace=nowrap;html=0;fillColor=none;strokeColor=#000000;fontSize=11;fontFamily=Courier New;align=left;verticalAlign=top;spacingLeft=8;spacingTop=2;pointerEvents=0;'
FSM_KINDS=('state','initial','fsm_default','fsm_frame')
# Timing chart (v1.16.0, adapters/timing.py): the box with the first line "timing" makes a page a chart; a signal name per row; the
# parts of a row are as wide as they last. Plain draw.io shapes: High has a line on top, Low one at the bottom.
TIMING_STYLE=DEFAULT_STYLE
WAVE_TEXT='whiteSpace=nowrap;html=0;strokeColor=#000000;fontSize=11;fontFamily=Courier New;'
WAVE_NAME_STYLE='text;html=0;fontSize=11;fontFamily=Courier New;align=right;verticalAlign=middle;spacingRight=8;'
WAVE_STYLES={'wave_high':'shape=partialRectangle;top=1;bottom=0;left=1;right=1;fillColor=none;pointerEvents=1;'+WAVE_TEXT,'wave_low':'shape=partialRectangle;top=0;bottom=1;left=0;right=0;fillColor=none;pointerEvents=1;'+WAVE_TEXT,
 'wave_value':'shape=hexagon;perimeter=hexagonPerimeter2;fixedSize=1;size=4;fillColor=#ffffff;'+WAVE_TEXT,'wave_any':'rounded=0;fillColor=#d9d9d9;'+WAVE_TEXT}
TIMING_KINDS=('timing','wave_name',*WAVE_STYLES)
WAVE_HEIGHT=20  # two grid lines, so that the lines of High and Low both lie on the grid (24 up to v1.17.0)
EXPR='expr'  # rtl_module of an expression box; its IR module name is exprs.name(page module, instance)
JUNCTION_STYLE='ellipse;connectable=0;movable=0;resizable=0;rotatable=0;editable=0;html=0;'
AUTO_NET=re.compile(r'net_\d+$')

def num(v):return str(int(v)) if float(v)==int(v) else str(round(float(v),3))
def geometry(c,x,y,w,h,**extra):return E.SubElement(c,'mxGeometry',x=num(x),y=num(y),width=num(w),height=num(h),**extra,**{'as':'geometry'})
def obj(r,id,label,style,parent='1',vertex=True,**attrs):
 o=E.SubElement(r,'object',id=id,label=label,**{k:str(v) for k,v in attrs.items()});c=E.SubElement(o,'mxCell',parent=parent,style=style)
 c.set('vertex' if vertex else 'edge','1');return o,c

def intish(v):
 """int for integer text; anything else is kept as is so validate() reports it."""
 try:return int(v)
 except (TypeError,ValueError):return v

def legacy(o):
 """rtl_data JSON written by v0.8.0 and earlier (now only read, as a fallback for the attributes)."""
 try:return json.loads(o.get('rtl_data') or '{}')
 except ValueError:return {}

def port_of(o):
 """Top port fields of a port object: rtl_name / rtl_direction / rtl_width / rtl_role / rtl_active."""
 old=legacy(o);p={}
 for a,k in (('rtl_name','name'),('rtl_direction','direction'),('rtl_width','width'),('rtl_role','role'),('rtl_active','active')):
  v=o.get(a,old.get(k))
  if v not in (None,'') or k in ('name','direction'):p[k]=v if v is not None else ''
 p['width']=intish(p.get('width',1))
 return p

def instance_name(o):return o.get('rtl_instance') or legacy(o).get('name')
def instance_module(o):return o.get('rtl_module') or legacy(o).get('module')
def instance_params(o):
 return {**legacy(o).get('parameters',{}),**{k[6:]:intish(v) for k,v in o.attrib.items() if k.startswith('param_')}}

def port_label(p):
 w=p['width'];return p['name']+(f'[{w-1}:0]' if isinstance(w,int) and w>1 else '')

def add_symbol(r,name,spec,at=None):
 """Create pins and decorations of instance `name` (the body object must exist) from a symbol spec."""
 for p in spec['pins']:
  o,c=obj(r,f'{name}.{p["pin"]}',p['label'],p['style'],parent=name,rtl_kind='pin',rtl_pin=p['pin'])
  if p.get('template'):o.set('rtl_label',p['template'])
  if p.get('geometry') is not None:c.append(copy.deepcopy(p['geometry']))
  else:geometry(c,p['x'],p['y'],p['w'],p['h'])
 for d in spec['decors']:add_decor(r,name,d)
 raw=spec.get('raw',[]);ids={o.get('id'):f'{name}.decor{j}' for j,o in enumerate(raw)};ids[spec.get('bid')]=name
 for o in raw:  # decorations of a registered symbol.xml
  q=copy.deepcopy(o);c=q if q.tag=='mxCell' else q.find('mxCell')
  q.set('id',ids[o.get('id')]);c.set('parent',ids.get(c.get('parent'),name));c.set('connectable','0')
  if q.tag=='object' and not q.get('rtl_kind'):q.set('rtl_kind','decor');q.set('rtl_decor','custom')
  r.append(q)

def add_decor(r,name,d):
 attrs={'rtl_kind':'decor','rtl_decor':d['decor']}
 if d.get('pin'):attrs['rtl_for_pin']=d['pin']
 if d.get('placeholders'):attrs['placeholders']=d['placeholders']
 o,c=obj(r,f'{name}.decor-{d["decor"]}'+(f'-{d["pin"]}' if d.get('pin') else ''),d['label'],d['style'],parent=name,**attrs);c.set('connectable','0')
 geometry(c,d['x'],d['y'],d['w'],d['h']);return o

def export_root(r,d,lib,page_ids):
 """Cells of the flat design d. page_ids: {module of the file: page id}; their instances link to that page."""
 for p in d['ports']:
  extra={k:p[v] for k,v in (('rtl_role','role'),('rtl_active','active')) if p.get(v)}
  o,c=obj(r,'top.'+p['name'],port_label(p),PORT_STYLE+PORT_POINTS[p['direction']],rtl_kind='port',rtl_name=p['name'],rtl_direction=p['direction'],rtl_width=p['width'],**extra);geometry(c,p['x'],p['y'],80,20)
 for i in d['instances']:
  m=lib[i['module']]; name=i['name']; spec=symbols.spec_for(m,i['module'],i['parameters'],i.get('mirror',False))
  o,c=obj(r,name,spec['body']['label'] if spec['body']['label'] is not None else m['label'],spec['body']['style'],rtl_kind='instance',rtl_module=EXPR if 'expr' in i else i['module'],rtl_instance=name,
          rtl_clock=i.get('clock','auto'),rtl_reset=i.get('reset','auto'),symbol_sync='manual',symbol_version=symbols.version(i['module'],i.get('mirror',False),m))
  if i['module'] in page_ids:module_link(o,page_ids[i['module']])
  if i.get('mirror'):o.set('rtl_mirror','1')
  o.attrib.update({'param_'+k:str(v) for k,v in i['parameters'].items()});geometry(c,i['x'],i['y'],spec['body']['w'],spec['body']['h'])
  add_symbol(r,name,spec)
 if d.get('fsm'):export_fsm(r,d['fsm'])
 for k,t in enumerate(d.get('functions',[])):
  lines=t.split('\n');o,c=obj(r,f'function_{k+1}',t,FUNCTION_STYLE,rtl_kind='function')
  geometry(c,0,-40-(14*len(lines)+20)*(k+1),max(200,7*max(len(x) for x in lines)+20),14*len(lines)+12)
 for n in d['nets']:
  for j,b in enumerate(n['sinks']):
   if b in n.get('implicit',[]):continue
   # The name is typed on the first wire; 図面を整える (below) turns it into one label at the driver.
   o,c=obj(r,'edge_'+n['name']+'_'+str(j),n['name'] if j==0 and not AUTO_NET.match(n['name']) else '',WIRE_STYLE,vertex=False,rtl_kind='net',rtl_name=n['name']);c.set('source',n['driver']);c.set('target',b);E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})

def export_fsm(r,m):
 """Cells of a state diagram: the states in a row, the initial mark left of the first, the default box above,
 each frame around its states (behind them), its arrows bent below it."""
 ids={};box={};rect={};first=len(r)
 for k,s in enumerate(m['states']):
  t=s['name']+('\n'+s['outputs'] if s.get('outputs') else '');lines=t.split('\n')
  o,c=obj(r,f'state_{s["name"]}',t,STATE_STYLE,rtl_kind='state');ids[s['name']]=o.get('id')
  w,h=max(100,8*max(len(x) for x in lines)+30),max(60,16*len(lines)+30);box[s['name']]=(200+220*k+w/2,200+h/2,h);rect[s['name']]=(200+220*k,200,w,h);geometry(c,200+220*k,200,w,h)
 if m.get('initial'):
  o,c=obj(r,'initial',' ',INITIAL_STYLE,rtl_kind='initial');geometry(c,120,225,20,20)
  o,c=obj(r,'initial_arrow','',TRANSITION_STYLE,vertex=False);c.set('source','initial');c.set('target',ids[m['initial']]);E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
 for k,t in enumerate(m['transitions']):
  o,c=obj(r,f'transition_{k+1}',t['label'],TRANSITION_STYLE,vertex=False);c.set('source',ids[t['from']]);c.set('target',ids[t['to']]);g=E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
  (x1,y1,h1),(x2,y2,_)=box[t['from']],box[t['to']]
  # Arrows that would lie on one line are bent apart: below to the right, above to the left; a loop goes over its state.
  if t['from']==t['to']:pts=[(x1-30,y1-h1/2-50),(x1+30,y1-h1/2-50)]
  else:pts=[((x1+x2)/2,(y1+y2)/2+(60 if x2>x1 else -60)*(1+abs(list(box).index(t['to'])-list(box).index(t['from']))//2))]
  a=E.SubElement(g,'Array',**{'as':'points'})
  for x,y in pts:E.SubElement(a,'mxPoint',x=str(round(x)),y=str(round(y)))
 frames=m.get('frames',[]);deepest=max([f['depth'] for f in frames],default=0)
 for k,f in enumerate(frames):
  inside=[rect[n] for n in f['states'] if n in rect]
  if not inside:continue
  e=20+25*(deepest-f['depth']);x=min(a for a,_,_,_ in inside)-e;y=min(b for _,b,_,_ in inside)-e-16;x2=max(a+c for a,_,c,_ in inside)+e;y2=max(b+d for _,b,_,d in inside)+e
  o,c=obj(r,f'frame_{k+1}',f['name'],FRAME_STYLE,rtl_kind='fsm_frame');geometry(c,x,y,x2-x,y2-y);r.remove(o);r.insert(first,o);first+=1
  for j,t in enumerate(f['transitions']):
   o,c=obj(r,f'frame_{k+1}_transition_{j+1}',t['label'],TRANSITION_STYLE,vertex=False);c.set('source',f'frame_{k+1}');c.set('target',ids[t['to']]);g=E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
   a=E.SubElement(g,'Array',**{'as':'points'});E.SubElement(a,'mxPoint',x=str(round(box[t['to']][0])),y=str(round(y2+40+30*j)))
 if m.get('default') is not None:
  t='default\n'+m['default'];lines=t.split('\n');o,c=obj(r,'fsm_default',t,DEFAULT_STYLE,rtl_kind='fsm_default')
  geometry(c,200,40,max(160,8*max(len(x) for x in lines)+20),16*len(lines)+16)

def module_link(o,page_id):
 """An instance of a module of the file names its page (rtl_page, so renaming the page is followed) and
 links to it: clicking the link (plain draw.io too) opens the module's page."""
 o.set('rtl_page',page_id);o.set('link','data:page/id,'+page_id)

def new_page(f,name,pid):
 diagram=E.SubElement(f,'diagram',name=name,id=pid);model=E.SubElement(diagram,'mxGraphModel',grid='1',gridSize=str(symbols.GRID));r=E.SubElement(model,'root')
 E.SubElement(r,'mxCell',id='0');E.SubElement(r,'mxCell',id='1',parent='0');return r

def add_page(s,name,chart=False):
 """Document s with an empty page for the module name after the other pages. chart: for a timing chart, which is no module
 and may have any name of one line."""
 f=E.fromstring(s)
 if f.tag!='mxfile':raise ValueError('pages cannot be added to this file')
 ps=f.findall('diagram');bad=(None if name.strip()==name!='' and '\n' not in name and len(name)<=80 else 'ページ名は 1 行の文字（80 文字まで）にしてください') if chart else module_status(name)
 if bad:raise ValueError(f'page {name!r}: {bad}')
 if name in [p.get('name') for p in ps]:raise ValueError(f'there is already a page {name}')
 used={p.get('id') for p in ps};i=base='chart' if chart else 'mod_'+name;k=2
 while i in used:i=f'{base}_{k}';k+=1
 new_page(f,name,i);return E.tostring(f,encoding='unicode')

def export(d):
 """draw.io file: page "RTL" is the top design, then one page per module of d (named after the module)."""
 f=E.Element('mxfile');lib=lib_for(d);mods=d.get('modules',{});ids={n:'mod_'+n for n in mods}
 export_root(new_page(f,'RTL','rtl'),d,lib,ids)
 for n,sd in mods.items():export_root(new_page(f,n,ids[n]),sd,lib,ids)
 # Connection constraints, net names (once, at the driver), bus marks and colors: the same code 図面を整える uses.
 s=E.tostring(f,encoding='unicode')
 for k in range(1+len(mods)):s=tidy(s,k)['text']
 return s

def pages(s):
 f=E.fromstring(s)
 if f.tag=='mxGraphModel':return [{'index':0,'name':'RTL','id':None,'top':False,'scenario':None}]
 return [{'index':i,'name':p.get('name','Page '+str(i+1)),'id':p.get('id'),'top':p.get('rtl_top')=='1','scenario':p.get('rtl_scenario')} for i,p in enumerate(f.findall('diagram'))]

def set_top(s,page_id):
 """Record the target page (対象ページ) in the file: rtl_top="1" on its <diagram> (draw.io keeps the attribute)."""
 f=E.fromstring(s);ps=f.findall('diagram')
 if page_id is None or page_id not in [p.get('id') for p in ps]:return s
 for p in ps:
  p.attrib.pop('rtl_top',None)
  if p.get('id')==page_id:p.set('rtl_top','1')
 return E.tostring(f,encoding='unicode')

def set_scenarios(s,paths):
 """Record the scenario used last on each page ({page id: relative path}): rtl_scenario on its <diagram>."""
 f=E.fromstring(s)
 for p in f.findall('diagram'):
  p.attrib.pop('rtl_scenario',None)
  if paths.get(p.get('id')):p.set('rtl_scenario',paths[p.get('id')])
 return E.tostring(f,encoding='unicode')

def page_root(p):
 r=p.find('mxGraphModel/root')
 if r is None and p.text:r=E.fromstring(urllib.parse.unquote(zlib.decompress(base64.b64decode(p.text),-15).decode())).find('root')
 if r is None:raise ValueError('Invalid diagram')
 return r

def is_chart(r):
 """The page is a timing chart (adapters/timing.py), not a circuit."""
 return any(o.get('rtl_kind')=='timing' for o in r)

def page_table(f):
 """Pages of a parsed file: [{index, id, name, root, rtl}]; rtl: the page has RTL ports or parts, so it can
 be used as a module (named after the page). Pages without them (notes, drawings) are ignored."""
 if f.tag=='mxGraphModel':return [{'index':0,'id':None,'name':'RTL','root':f.find('root'),'rtl':True}]
 out=[]
 for i,p in enumerate(f.findall('diagram')):
  try:r=page_root(p)
  except Exception:r=None
  out.append({'index':i,'id':p.get('id'),'name':p.get('name','Page '+str(i+1)),'root':r,'rtl':r is not None and not is_chart(r) and any(o.get('rtl_kind') in ('port','instance') for o in r)})
 return out

def module_status(name):
 """Why a page name cannot be a module name (None if it can)."""
 if not ident(name) or name in KEYWORDS:return 'ページ名が Verilog の識別子ではありません'
 if name in library():return '部品と同じ名前です'
 if name in RESERVED:return f'{name} は予約された名前です'
 return None

def file_modules(s,page):
 """Pages that can be placed as modules on page `page` (side panel list): [{name, index, id, ports,
 error, entry}]. entry is the draw.io palette entry (None if the page cannot be a module)."""
 f=E.fromstring(s);out=[]
 for t in page_table(f):
  if not t['rtl'] or t['index']==page:continue
  sd,_=load_root(t['root'],page_table(f));meta=module_meta(t['name'],sd);err=module_status(t['name'])
  out.append({'name':t['name'],'index':t['index'],'id':t['id'],'ports':meta['ports'],'error':err,
   'entry':None if err else library_entry(symbol_doc(t['name'],meta,t['id']),t['name'])})
 return out

def users(s,page):
 """Indexes of the other pages whose circuit contains page `page`, directly or through further pages. A page that
 cannot be read is left out."""
 table=page_table(E.fromstring(s));name=next(t['name'] for t in table if t['index']==page);out=[]
 for t in table:
  if not t['rtl'] or t['index']==page:continue
  try:
   if name in load(s,t['index']).get('modules',{}):out.append(t['index'])
  except ValueError:pass
 return out

def page_index(f,page=None):
 ps=f.findall('diagram')
 if page is None:page=next((i for i,p in enumerate(ps) if p.get('rtl_top')=='1'),next((i for i,p in enumerate(ps) if p.get('name')=='RTL'),0))
 if not 0<=page<len(ps):raise ValueError('Select an RTL page')
 return page

def root(s,page=None):
 f=E.fromstring(s)
 if f.tag=='mxGraphModel':return f.find('root')
 return page_root(f.findall('diagram')[page_index(f,page)])

def cell_of(o):return o if o.tag=='mxCell' else o.find('mxCell')

def index(r):
 """Map draw.io cells to IR names: instance id -> instance name (copies get unique names),
 endpoint cell id -> 'top.port' / 'instance.pin', and endpoint -> pin/port object."""
 owners={};used=set();ports=set();endpoints={};objects={}
 def unique(n,seen):
  base=n;j=2
  while n in seen:n=f'{base}_{j}';j+=1
  seen.add(n);return n
 for o in r:
  k=o.get('rtl_kind')
  if k=='instance':owners[o.get('id')]=unique(instance_name(o),used)
  elif k=='port':
   ep='top.'+unique(port_of(o)['name'],ports);endpoints[o.get('id')]=ep;objects[ep]=o
 for o in r:
  c=o.find('mxCell')
  if c is not None and c.get('parent') in owners and o.get('rtl_pin'):
   ep=owners[c.get('parent')]+'.'+o.get('rtl_pin');endpoints[o.get('id')]=ep;objects[ep]=o
 return owners,endpoints,objects

def label_of(o):
 c=cell_of(o);return (o.get('label') if o.tag=='object' else c.get('value')) or ''

def wires(r):
 """Wires grouped by net (driver endpoint): {driver_ep: [(object, mxCell, sink_ep)]} in document order."""
 _,endpoints,_=index(r);nets={}
 for o in r:
  c=cell_of(o)
  if c is None or c.get('edge')!='1':continue
  a,b=c.get('source'),c.get('target'); ea,eb=endpoints.get(a),endpoints.get(b)
  # A wire that does not connect two pins or ports (to a plain box, or to nothing) is an idea, not circuit: it stays in
  # the drawing, Check names it (sketch.unwired, docs/sketch-wire-decisions.md).
  if not ea or not eb:continue
  nets.setdefault(ea,[]).append((o,c,eb))
 return nets

def net_names(r,nets=None):
 """Visible names of each net: net-name labels on its wires, then text typed on a wire.
 Returns {driver_ep: [names in document order, duplicates removed]}."""
 nets=nets if nets is not None else wires(r);labels={}
 for o in r:
  if o.get('rtl_kind')=='net_label':labels.setdefault(cell_of(o).get('parent'),[]).append(label_of(o).strip())
 out={}
 for ea,ws in nets.items():
  names=[]
  for o,c,_ in ws:names+=labels.get(o.get('id'),[])
  names+=[label_of(o).strip() for o,c,_ in ws]
  out[ea]=list(dict.fromkeys(n for n in names if n))
 return out

def load(s,page=None):
 """IR of page `page` (default: the page named RTL, else the first). Modules it uses (pages of the file,
 found through the instances' rtl_page, else by name) are loaded too, into d['modules']."""
 f=E.fromstring(s);table=page_table(f)
 if f.tag=='mxGraphModel':return named(load_root(f.find('root'),table)[0],'top')
 k=page_index(f,page)
 if table[k]['root'] is not None and is_chart(table[k]['root']):raise ValueError(f'ページ {table[k]["name"]} はタイミングチャートです。回路の操作は、回路のページを対象にしてください')
 d,refs=load_root(table[k]['root'],table);mods={};comps=library();named(d,'top')
 def find(name,ids):
  cands={t['index']:t for t in table if t['rtl'] and (t['name']==name or t['id'] in ids)}
  if len(cands)>1:raise ValueError(f'ページ名 {name} が重複しています。どちらかの名前を変えてください')
  return next(iter(cands.values()),None)
 def collect(refs):
  for name,ids in refs.items():
   if name in mods or (name in comps and not ids):continue
   t=find(name,ids)
   if t is None:continue
   sd,more=load_root(t['root'],table);del sd['version'];mods[name]=named(sd,name);collect(more)
 collect(refs)
 if mods:d['modules']=mods
 return d

def named(d,owner):
 """Expression boxes get module names of their own, after the module of their page (top__u_e1)."""
 for i in d['instances']:
  if 'expr' in i:i['module']=exprs.name(owner,i['name'])
 return d

def absolute_rect(cells,k):
 """x, y, width, height of a vertex on the page (inside groups and containers too)."""
 x=y=0.0;w=h=0.0;first=True;seen=set()
 while k in cells and k not in seen:
  seen.add(k);c=cell_of(cells[k]);g=c.find('mxGeometry') if c is not None else None
  if g is not None and c.get('vertex')=='1' and g.get('relative')!='1':
   x+=float(g.get('x',0) or 0);y+=float(g.get('y',0) or 0)
   if first:w,h=float(g.get('width',0) or 0),float(g.get('height',0) or 0)
  first=False;k=c.get('parent') if c is not None else None
 return x,y,w,h

def state_machine(r):
 """The state diagram of a page (core/fsm.py), or None if it has no state, initial mark or default box."""
 kind={o.get('id'):o.get('rtl_kind') for o in r if o.get('rtl_kind') in FSM_KINDS}
 if not kind:return None
 text=lambda o:label_of(o).replace('\r\n','\n')
 # Text typed by double-clicking an arrow in draw.io goes into a child cell of the arrow (an edgeLabel), not into the
 # arrow: it is read after the arrow's own text, as plain characters.
 from adapters.sketch import label
 kids={}
 for o in r:
  c=cell_of(o)
  if c is not None and c.get('vertex')=='1':kids.setdefault(c.get('parent'),[]).append(o)
 said=lambda o:'\n'.join(t for t in [text(o),*(label(k) for k in kids.get(o.get('id'),[]))] if t.strip())
 states={o.get('id'):fsm.state_name(text(o)) for o in r if o.get('rtl_kind')=='state'}
 out={'states':[{'name':n,'outputs':rest} for n,rest in states.values()],'initial':None,'initials':0,'transitions':[],'default':None,'problems':[],'frames':[]}
 defaults=[text(o) for o in r if o.get('rtl_kind')=='fsm_default']
 if len(defaults)>1:out['problems'].append('several default boxes: write all defaults into one')
 if defaults:
  first,_,rest=defaults[0].partition('\n')
  if first.strip()!='default':out['problems'].append('the default box must start with the line "default"')
  out['default']=rest
 # Frames: a state is in a frame when its centre is; a frame inside another is nearer to the states.
 cells={o.get('id'):o for o in r};box=lambda k:absolute_rect(cells,k);frames={}
 for k,o in enumerate(x for x in r if x.get('rtl_kind')=='fsm_frame'):
  name=text(o).split('\n')[0].strip() or f'frame{k+1}'
  if any(f['name']==name for f in frames.values()):out['problems'].append(f'two frames are named {name}')
  x,y,w,h=box(o.get('id'));inside=[]
  for i,(n,_) in states.items():
   a,b,c,e=box(i)
   if x<=a+c/2<=x+w and y<=b+e/2<=y+h:inside.append(n)
  frames[o.get('id')]={'name':name,'states':inside,'depth':0,'transitions':[]}
 for i,f in frames.items():
  x,y,w,h=box(i)
  for j,g in frames.items():
   a,b,c,e=box(j)
   if i==j:continue
   if a<=x and b<=y and a+c>=x+w and b+e>=y+h and (a,b,c,e)!=(x,y,w,h):f['depth']+=1
   elif not (x<=a and y<=b and x+w>=a+c and y+h>=b+e) and set(f['states'])&set(g['states']) and i<j:out['problems'].append(f'frames {f["name"]} and {g["name"]} overlap: draw one inside the other')
 for o in r:
  c=cell_of(o)
  if c is None or c.get('edge')!='1':continue
  a,b=c.get('source'),c.get('target')
  if a not in kind and b not in kind:continue
  if kind.get(a)=='initial':
   out['initials']+=1
   if b in states:out['initial']=states[b][0]
   else:out['problems'].append('the arrow of the initial mark must end on a state')
  elif a in states and b in states:out['transitions'].append({'from':states[a][0],'to':states[b][0],'label':said(o)})
  elif a in frames and b in states:frames[a]['transitions'].append({'to':states[b][0],'label':said(o)})
  elif b in frames:out['problems'].append(f'an arrow ends on frame {frames[b]["name"]}: arrows leave a frame and end on a state')
  else:out['problems'].append(f'an arrow of {states[a][0] if a in states else states[b][0] if b in states else "the default box"} must go from a state to a state')
 out['frames']=list(frames.values())
 marks=sum(1 for v in kind.values() if v=='initial')
 if marks>out['initials']:out['problems'].append('an initial mark has no arrow to a state')
 out['initials']=max(out['initials'],marks)
 return out

def load_root(r,table):
 """Flat IR of one page, and the modules its instances refer to: {module name: {page ids}}. An instance
 with rtl_page uses the current name of that page (a renamed page is followed)."""
 d={'version':1,'ports':[],'instances':[],'nets':[]}; owners,endpoints,_=index(r);refs={};byid={t['id']:t for t in table if t['id']}
 for o in r:
  c=cell_of(o)
  if c is None:continue
  k=o.get('rtl_kind');id=o.get('id');g=c.find('mxGeometry')
  xy=dict(x=float(g.get('x','0')),y=float(g.get('y','0'))) if g is not None else dict(x=0.0,y=0.0)
  if k=='instance':
   mod=instance_module(o);t=byid.get(o.get('rtl_page'))
   if t is not None:mod=t['name'];refs.setdefault(mod,set()).add(t['id'])
   elif mod!=EXPR:refs.setdefault(mod,set())
   p={'name':owners[id],'module':mod,'parameters':instance_params(o),**xy}
   if mod==EXPR and o.get('rtl_page') is None:p['expr']=label_of(o).replace('\r\n','\n')
   for role in ('clock','reset'):
    v=o.get('rtl_'+role,legacy(o).get(role,'auto')) or 'auto'
    if v!='auto':p[role]=v
   if o.get('rtl_mirror')=='1':p['mirror']=True
   d['instances'].append(p)
  elif k=='port':d['ports'].append({**port_of(o),'name':endpoints[id][4:],**xy})
  elif k=='function':d.setdefault('functions',[]).append(label_of(o).replace('\r\n','\n'))
 machine=state_machine(r)
 if machine:d['fsm']=machine
 nets=wires(r);names=net_names(r,nets)
 for j,(ea,ws) in enumerate(nets.items()):
  n=(names[ea][0] if names[ea] else None) or ws[0][0].get('rtl_name') or 'net_'+str(j+1)
  d['nets'].append({'name':n,'driver':ea,'sinks':[eb for _,_,eb in ws]})
 return d,refs

def set_style(c,values):
 """Set style keys on an mxCell (value None removes the key); returns True if the style changed."""
 if all(style_value(c,k)==(None if v is None else str(v)) for k,v in values.items()):return False
 old=c.get('style','');parts=[x for x in old.split(';') if x and x.split('=',1)[0] not in values]
 new=';'.join(parts+[f'{k}={v}' for k,v in values.items() if v is not None])+';'
 if new==old or (new==';' and not old):return False
 c.set('style',new);return True

def style_value(c,key):
 return next((x.split('=',1)[1] for x in (c.get('style') or '').split(';') if x.startswith(key+'=')),None)

def tip(o):
 """The single fixed connection point of a pin/port (from its points=[[x,y,..]] style), else None."""
 v=style_value(cell_of(o),'points')
 try:pts=json.loads(v) if v else None
 except ValueError:return None
 return (pts[0][0],pts[0][1]) if pts and len(pts)==1 else None

def drawn_tip(o):
 """Where draw.io draws the connection point (relative to the cell): a direction=south shape has its
 points rotated, (x, y) -> (1-y, x) (see symbols.STUB_STYLES); direction=north: (y, 1-x)."""
 t=tip(o)
 if t is None:return None
 d=style_value(cell_of(o),'direction')
 return (1-t[1],t[0]) if d=='south' else (t[1],1-t[0]) if d=='north' else t

def side_of(o):
 t=drawn_tip(o)
 if t is None:return None
 return {(0,0.5):'L',(1,0.5):'R',(0.5,1):'B',(0.5,0):'T'}.get((t[0],t[1]))

def color_clocks(s,page,instances=None):
 """Paint clock pins/wires by clock domain and write domain labels next to implicitly connected
 clock/reset pins. Cells with rtl_color="manual" are left alone. With instances, only those
 instances' pins and labels are touched. Returns {'text','count','changes'}; text is s if unchanged."""
 f=E.fromstring(s);r=root(s,page);d=load(s,page);owners,endpoints,objects=index(r)
 port_colors={endpoints[o.get('id')][4:]:o.get('rtl_domain_color') for o in r if o.get('rtl_kind')=='port' and o.get('rtl_domain_color')}
 a=clocks.analyze(d,port_colors=port_colors);changes=[]
 inst_of=lambda ep:ep.split('.',1)[0]
 def scoped(ep):return instances is None or inst_of(ep) in instances
 def manual(o):return o.get('rtl_color')=='manual'
 inst_ids={v:k for k,v in owners.items()}
 dyn={(cell_of(o).get('parent'),o.get('rtl_for_pin')):o for o in r if o.get('rtl_kind')=='decor' and o.get('rtl_decor')=='dyn'}
 for ep,info in a['pins'].items():
  o=objects.get(ep);color=a['colors'].get(info['domain'])
  if o is None or not color or manual(o) or not scoped(ep):continue
  c=o.find('mxCell');stub=style_value(c,'shape')=='line'
  changed=set_style(c,{'strokeColor':color} if stub else {'fillColor':color,'strokeColor':color})
  t=dyn.get((inst_ids[inst_of(ep)],ep.split('.',1)[1]))
  if t is not None and not manual(t):changed=set_style(t.find('mxCell'),{'fillColor':color,'strokeColor':color}) or changed
  if changed:changes.append(f'{ep}: clock pin color -> {color} ({info["domain"]})')
 # Domain labels ("global labels") for implicit connections, stored in the file. A label is a child
 # of the instance and names its pin (rtl_for_pin), so copy/paste and palette drops keep it valid.
 want={}
 for group,color_for in ((a['pins'],lambda dom:a['colors'].get(dom)),(a['resets'],lambda dom:clocks.RESET_COLOR)):
  for ep,info in group.items():
   if info['implicit'] and ep in objects and scoped(ep):want[(inst_ids[inst_of(ep)],ep.split('.',1)[1])]=(ep,info['domain'],color_for(info['domain']))
 tags={}
 for o in list(r):
  if o.get('rtl_kind')!='domain_tag':continue
  c=o.find('mxCell');parent=c.get('parent') if c is not None else None;key=(parent,o.get('rtl_for_pin'))
  name=owners.get(parent);ep=f'{name}.{key[1]}' if name else None
  if name is not None and not scoped(ep):continue
  if key not in want or key in tags:r.remove(o);changes.append(f'{ep or o.get("id")}: domain label removed')
  else:tags[key]=o
 used={o.get('id') for o in r}
 for key,(ep,dom,color) in want.items():
  t=tags.get(key)
  if t is None:
   pin=objects[ep];pc=pin.find('mxCell');pg=pc.find('mxGeometry');tid=pin.get('id')+'.domain';j=2
   while tid in used:tid=f'{pin.get("id")}.domain{j}';j+=1
   used.add(tid)
   t=E.SubElement(r,'object',id=tid,label=dom,rtl_kind='domain_tag',rtl_for_pin=key[1]);c=E.SubElement(t,'mxCell',vertex='1',parent=key[0],style=TAG_STYLE)
   x,y,w,h=(float(pg.get(k,'0')) for k in ('x','y','width','height'))
   if pg.get('relative')=='1':  # legacy pins (builtin-1/2)
    g=E.SubElement(c,'mxGeometry',x=pg.get('x','0'),y=pg.get('y','0'),width='30',height='11',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x='-15',y='22',**{'as':'offset'})
   else:
    # Beyond the pin tip: left of a left pin, below a bottom pin, right of a right pin.
    side=side_of(pin) or 'B';tw=40
    tx,ty,al={'L':(x-tw-2,y+h/2-6,'right'),'R':(x+w+2,y+h/2-6,'left'),'B':(x+w/2-tw/2,y+h+1,'center'),'T':(x+w/2-tw/2,y-13,'center')}[side]
    geometry(c,tx,ty,tw,12);set_style(c,{'align':al})
   set_style(c,{'fontColor':color});changes.append(f'{ep}: domain label {dom} added')
  else:
   c=t.find('mxCell');changed=t.get('label')!=dom
   t.set('label',dom)
   if not manual(t):changed=set_style(c,{'fontColor':color}) or changed
   if changed:changes.append(f'{ep}: domain label -> {dom}')
 if instances is None:
  for o in r:
   c=cell_of(o)
   if c is None or manual(o):continue
   if c.get('edge')=='1':
    dom=a['drivers'].get(endpoints.get(c.get('source')))
    if dom and set_style(c,{'strokeColor':a['colors'][dom]}):changes.append(f'wire {o.get("id")}: color -> {a["colors"][dom]} ({dom})')
   elif o.get('rtl_kind')=='port':
    name=endpoints[o.get('id')][4:]
    if name in a['colors'] and (o.get('rtl_role')=='clock' or name in a['drivers'].values()) and set_style(c,{'strokeColor':a['colors'][name]}):changes.append(f'top.{name}: clock port color')
 return {'text':replace_page(f,page,r) if changes else s,'count':len(changes),'changes':changes}

def rename_duplicates(s,page):
 """Give copies (paste, palette drops) the unique names the IR already uses (u_dff -> u_dff_2, in -> in_2),
 by writing rtl_instance / rtl_name; instance labels use the %rtl_instance% placeholder. Legacy rtl_data
 JSON is turned into the attributes it stood for. The IR does not change."""
 f=E.fromstring(s);r=root(s,page);owners,endpoints,_=index(r);changes=[]
 for o in r:
  k=o.get('rtl_kind')
  if k not in ('instance','port'):continue
  if o.get('rtl_data') is not None:
   if k=='port':
    p=port_of(o)
    for a,key in (('rtl_name','name'),('rtl_direction','direction'),('rtl_width','width'),('rtl_role','role'),('rtl_active','active')):
     if key in p and o.get(a) is None:o.set(a,str(p[key]))
   else:
    for a,v in (('rtl_instance',instance_name(o)),('rtl_module',instance_module(o)),*(('param_'+n,v) for n,v in instance_params(o).items())):
     if o.get(a) is None and v is not None:o.set(a,str(v))
    for role in ('clock','reset'):
     if o.get('rtl_'+role) is None:o.set('rtl_'+role,legacy(o).get(role,'auto'))
   del o.attrib['rtl_data'];changes.append(f'{o.get("id")}: rtl_data converted to attributes')
  if k=='instance':
   name=owners[o.get('id')];old=instance_name(o)
   if name==old:continue
   o.set('rtl_instance',name);changes.append(f'{old} -> {name}: duplicate instance name renamed')
  else:
   name=endpoints[o.get('id')][4:];old=port_of(o)['name']
   if name==old:continue
   o.set('rtl_name',name);changes.append(f'top.{old} -> top.{name}: duplicate port name renamed')
 return {'text':replace_page(f,page,r) if changes else s,'count':len(changes),'changes':changes}

def snap_wires(r,only=None):
 """Attach wire ends to pin tips: a wire dropped on the middle of a stub (entryX=0.6) or drawn before
 the pin had a fixed tip gets the pin's connection point. only: limit to these pin/port cell ids."""
 ids={o.get('id'):o for o in r if o.get('rtl_kind') in ('pin','port')};changes=[]
 for o in r:
  c=cell_of(o)
  # only wires of the circuit: a line from a pin to a plain box stays as drawn (docs/sketch-wire-decisions.md)
  if c is None or c.get('edge')!='1' or c.get('source') not in ids or c.get('target') not in ids:continue
  for end,key in (('source','exit'),('target','entry')):
   p=ids.get(c.get(end))
   if p is None or (only is not None and p.get('id') not in only):continue
   t=tip(p)
   if t is None:continue
   want={key+'X':num(t[0]),key+'Y':num(t[1]),key+'Dx':'0',key+'Dy':'0',key+'Perimeter':'0'}
   if any(style_value(c,k)!=v for k,v in want.items()):set_style(c,want);changes.append(f'wire {o.get("id")}: {end} attached to the tip of {p.get("id")}')
 return changes

def _first_wire(ws):return ws[0][0],ws[0][1]

def tidy_nets(r,widths,only=None):
 """Net names once at the driver end, just above the wire (not on it); text typed on other wires of the
 same net is merged there. Buses: thick wire plus a slash with the bit width near the driver.
 only: limit to the nets with these drivers."""
 changes=[];nets=wires(r);names=net_names(r,nets);_,endpoints,objects=index(r)
 labels={};marks={}
 for o in list(r):
  k=o.get('rtl_kind')
  if k=='net_label':labels.setdefault(cell_of(o).get('parent'),[]).append(o)
  elif k=='bus_mark':marks.setdefault(cell_of(o).get('parent'),[]).append(o)
 used={o.get('id') for o in r}
 def new_id(base):
  i=base;j=2
  while i in used:i=f'{base}{j}';j+=1
  used.add(i);return i
 wire_ids=set()
 for ea,ws in nets.items():
  if only is not None and ea not in only:wire_ids|={o.get('id') for o,_,_ in ws};continue
  first,fc=_first_wire(ws);visible=names[ea];name=visible[0] if visible else None
  src=objects.get(ea);left=src is not None and side_of(src)=='L'
  for o,c,_ in ws:
   wire_ids.add(o.get('id'))
   if label_of(o):
    if o.tag=='object':o.set('label','')
    else:c.set('value','')
    changes.append(f'net {name}: name moved off the wire {o.get("id")}')
   if name and o.tag=='object' and o.get('rtl_name')!=name:o.set('rtl_name',name)
  keep=None
  for o,c,_ in ws:
   for l in labels.get(o.get('id'),[]):
    if keep is None and o is first:keep=l
    else:r.remove(l);changes.append(f'net {name}: duplicate name label removed')
  if name:
   if keep is None:
    keep,kc=obj(r,new_id(first.get('id')+'.name'),name,NET_LABEL_STYLE,parent=first.get('id'),rtl_kind='net_label');kc.set('vertex','1');kc.set('connectable','0')
    g=E.SubElement(kc,'mxGeometry',x='-1',y='0',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x='0',y='0',**{'as':'offset'})
    changes.append(f'net {name}: name label placed at the driver')
   kc=cell_of(keep);g=kc.find('mxGeometry');off=g.find("mxPoint[@as='offset']")
   if off is None:off=E.SubElement(g,'mxPoint',**{'as':'offset'})
   want_off=('-4' if left else '4','-1');want_style={'align':'right' if left else 'left'}
   # draw.io omits zero coordinates when it saves, so compare numerically with 0 as the default.
   moved=(num(g.get('x','0')),num(g.get('y','0')),g.get('relative'))!=('-1','0','1') or (num(off.get('x','0')),num(off.get('y','0')))!=want_off
   g.set('x','-1');g.set('y','0');g.set('relative','1');off.set('x',want_off[0]);off.set('y',want_off[1])
   if not (kc.get('style') or '').startswith('text;'):kc.set('style',NET_LABEL_STYLE)
   restyled=set_style(kc,want_style)
   if label_of(keep)!=name:keep.set('label',name);changes.append(f'net {name}: name label text')
   elif moved or restyled:changes.append(f'net {name}: name label moved to the driver')
  elif keep is not None:
   r.remove(keep)
  # Bus: thick wires + slash with the width on the first wire.
  w=widths.get(ea,1);bus=isinstance(w,int) and w>1
  for o,c,_ in ws:
   if bus:
    if set_style(c,{'strokeWidth':'2'}) or o.get('rtl_bus')!='1':o.set('rtl_bus','1');changes.append(f'net {name or ea}: bus wire {o.get("id")} drawn thick')
   elif o.get('rtl_bus')=='1':
    set_style(c,{'strokeWidth':None});del o.attrib['rtl_bus'];changes.append(f'net {name or ea}: wire {o.get("id")} no longer a bus')
  have=[m for o,c,_ in ws for m in marks.get(o.get('id'),[])]
  ok=bus and len(have)==2 and all(cell_of(m).get('parent')==first.get('id') for m in have) and any(m.get('rtl_part')=='width' and label_of(m)==str(w) for m in have)
  if not ok:
   for m in have:r.remove(m)
   if bus:
    dx=-30 if left else 30
    m,mc=obj(r,new_id(first.get('id')+'.bus'),'','shape=line;direction=south;rotation=30;fillColor=none;'+DECO,parent=first.get('id'),rtl_kind='bus_mark',rtl_part='slash')
    g=E.SubElement(mc,'mxGeometry',x='-1',y='0',width='2',height='12',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x=num(dx-1),y='-6',**{'as':'offset'})
    m,mc=obj(r,new_id(first.get('id')+'.busw'),str(w),'text;fontSize=9;align=left;verticalAlign=bottom;labelBackgroundColor=none;'+DECO,parent=first.get('id'),rtl_kind='bus_mark',rtl_part='width')
    g=E.SubElement(mc,'mxGeometry',x='-1',y='0',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x=num(dx+3),y='-3',**{'as':'offset'})
    changes.append(f'net {name or ea}: bus width mark {w}')
 # Labels/marks left on wires that no longer exist or belong to no net.
 for parent,ls in list(labels.items())+list(marks.items()):
  if parent not in wire_ids:
   for l in ls:
    if l in list(r):r.remove(l);changes.append(f'{l.get("id")}: orphan net label removed')
 return changes

def refresh_labels(r,only=None):
 """Generated texts that depend on data: port names (with width), parameter lines under parts and
 parameter-dependent pin labels (e.g. the comparator's A=3). only: ids of the parts and ports to look at."""
 lib=library();owners,_,_=index(r);changes=[]
 for o in r:
  if only is not None and o.get('id') not in only:continue
  k=o.get('rtl_kind')
  if k=='port':
   p=port_of(o);c=cell_of(o)
   if p['name'] and label_of(o)!=port_label(p) and o.get('rtl_label')!='manual':o.set('label',port_label(p));changes.append(f'top.{p["name"]}: port label')
   want=PORT_POINTS.get(p['direction'])
   want=want and want[len('points='):-1]
   if want and style_value(c,'shape')=='mxgraph.arrows2.arrow' and style_value(c,'points')!=want and set_style(c,{'points':want}):changes.append(f'top.{p["name"]}: connection point for {p["direction"]}')
  elif k=='pin':
   # Before v0.9.4 a bottom stub (reset, MUX select) had its point at (0.5,1), which draw.io draws at the
   # stub's left side (direction=south rotates it): wires ended beside the stub. Move it to the tip.
   c=cell_of(o)
   if style_value(c,'shape')=='line' and style_value(c,'direction')=='south' and style_value(c,'points')=='[[0.5,1,0,0,0]]' and set_style(c,{'points':'[[1,0.5,0,0,0]]'}):
    changes.append(f'{o.get("id")}: connection point at the tip of the stub')
 for o in list(r):
  if o.get('rtl_kind')!='instance' or only is not None and o.get('id') not in only:continue
  m=lib.get(instance_module(o));ps=instance_params(o)
  if not m or any(type(v)!=int for v in ps.values()):continue
  bt=symbols.body_text(m,ps)
  if bt is not None and label_of(o)!=bt:o.set('label',bt);changes.append(f'{owners[o.get("id")]}: value -> {bt}')
  iid=o.get('id');kids=[q for q in r if cell_of(q) is not None and cell_of(q).get('parent')==iid]
  for q in kids:
   if q.get('rtl_kind')=='pin' and q.get('rtl_label'):
    t=re.sub(r'%([A-Za-z_][A-Za-z0-9_]*)%',lambda x:str({**m['parameters'],**ps}.get(x.group(1),x.group(0))),q.get('rtl_label'))
    if label_of(q)!=t:q.set('label',t);changes.append(f'{owners[iid]}.{q.get("rtl_pin")}: pin label -> {t}')
  want=symbols.params_text(m,ps);have=[q for q in kids if q.get('rtl_kind')=='decor' and q.get('rtl_decor')=='params']
  if want and not have:
   g=cell_of(o).find('mxGeometry');d=symbols.params_decor(m,ps,float(g.get('height','60')),float(g.get('width','80')));x=add_decor(r,iid,d);r.remove(x);r.insert(list(r).index(o)+1,x);changes.append(f'{owners[iid]}: parameters shown ({want})')
  for q in have:
   if not want:r.remove(q);changes.append(f'{owners[iid]}: parameter line removed')
   elif label_of(q)!=want:q.set('label',want);changes.append(f'{owners[iid]}: parameters -> {want}')
 return changes

def junctions(r,routes,only=None):
 """Junction dots where wires of one net meet in a T (three or more directions at a point), from the
 wire routes draw.io actually drew (routes: {wire id: [[x,y],...]}). Nets whose routes are unknown are left as they are.
 only: limit to the nets with these drivers."""
 nets=wires(r);changes=[];want={}
 for ea,ws in nets.items():
  if only is not None and ea not in only:continue
  ls=[routes.get(o.get('id')) for o,_,_ in ws]
  if not ls or any(not l for l in ls):continue
  want[ea]=set()
  if len(ls)<2:continue
  segs=[((round(a[0]),round(a[1])),(round(b[0]),round(b[1]))) for l in ls for a,b in zip(l,l[1:])]
  pts={p for s in segs for p in s}
  for p in pts:
   dirs=set()
   for a,b in segs:
    if a[1]==b[1]==p[1] and min(a[0],b[0])<=p[0]<=max(a[0],b[0]):
     if min(a[0],b[0])<p[0]:dirs.add('W')
     if max(a[0],b[0])>p[0]:dirs.add('E')
    if a[0]==b[0]==p[0] and min(a[1],b[1])<=p[1]<=max(a[1],b[1]):
     if min(a[1],b[1])<p[1]:dirs.add('N')
     if max(a[1],b[1])>p[1]:dirs.add('S')
   if len(dirs)>=3:want[ea].add(p)
 have={}
 for o in list(r):
  if o.get('rtl_kind')!='junction':continue
  ea=o.get('rtl_net');g=cell_of(o).find('mxGeometry');p=(round(float(g.get('x'))+3),round(float(g.get('y'))+3))
  if routes and ea not in nets:r.remove(o);changes.append(f'junction {p}: removed (net gone)');continue
  if ea not in want:continue
  if p not in want[ea] or (ea,p) in have:r.remove(o);changes.append(f'net {ea}: junction dot at {p} removed')
  else:have[(ea,p)]=o
 used={o.get('id') for o in r}
 for ea,ps in want.items():
  color=next((style_value(c,'strokeColor') for _,c,_ in nets[ea] if style_value(c,'strokeColor')),None) or '#000000'
  for p in sorted(ps):
   o=have.get((ea,p))
   if o is None:
    i=f'junction_{ea}_{p[0]}_{p[1]}'
    o,c=obj(r,i,'',JUNCTION_STYLE+f'fillColor={color};strokeColor={color};',rtl_kind='junction',rtl_net=ea);geometry(c,p[0]-3,p[1]-3,6,6)
    changes.append(f'net {ea}: junction dot at {p}')
   elif set_style(cell_of(o),{'fillColor':color,'strokeColor':color}):changes.append(f'net {ea}: junction dot color')
 return changes

def endpoint_widths(d):
 """Endpoint -> bit width, for well-formed ports/instances (the rest is left to validate()). Derived
 parameters (a slice's input width) come from the connections."""
 lib=lib_for(d);out={};d=resolve(d,lib)[0]
 for p in d['ports']:
  if type(p['width'])==int:out['top.'+p['name']]=p['width']
 for i in d['instances']:
  m=lib.get(i['module']);ps={**(m or {}).get('parameters',{}),**i['parameters']}
  if not m or any(type(v)!=int for v in ps.values()):continue
  for p in m['ports']:out[i['name']+'.'+p['name']]=width_of(p['width'],ps)
 return out

def follow_pages(s,page):
 """Instances of a module of the file follow its page: the page's current name (after a rename) is written
 to rtl_module and the instance body, and the page link is kept pointing at the page."""
 f=E.fromstring(s)
 if f.tag!='mxfile':return {'text':s,'count':0,'changes':[]}
 table=page_table(f);byid={t['id']:t for t in table if t['id'] and t['rtl']};r=page_root(f.findall('diagram')[page_index(f,page)]);owners=index(r)[0];changes=[]
 for o in r:
  if o.get('rtl_kind')!='instance':continue
  t=byid.get(o.get('rtl_page'))
  if t is None:continue
  old=instance_module(o)
  if old!=t['name']:
   o.set('rtl_module',t['name']);changes.append(f'{owners[o.get("id")]}: module {old} -> {t["name"]} (page renamed)')
   if label_of(o)==old:o.set('label',t['name'])
  if o.get('link')!='data:page/id,'+t['id']:module_link(o,t['id']);changes.append(f'{owners[o.get("id")]}: link to page {t["name"]}')
 return {'text':replace_page(f,page_index(f,page),r) if changes else s,'count':len(changes),'changes':changes}

def arrowheads(r):
 """Arrows of a state diagram get an arrowhead: wires have none (the style new lines get in LogicQuill), but a
 transition without one cannot be read."""
 kind={o.get('id'):o.get('rtl_kind') for o in r if o.get('rtl_kind') in FSM_KINDS};out=[]
 if not kind:return out
 names={k:(label_of(o).split('\n')[0].strip() if kind[k] in ('state','fsm_frame') else '●') for o in r for k in [o.get('id')] if k in kind}
 for o in r:
  c=cell_of(o)
  if c is None or c.get('edge')!='1' or not (c.get('source') in kind or c.get('target') in kind):continue
  if (style_value(c,'endArrow') or 'classic') in ('none','') and set_style(c,{'endArrow':'classic','endFill':'1'}):
   out.append(f'arrow {names.get(c.get("source"),"?")} -> {names.get(c.get("target"),"?")}: arrowhead added')
 return out

def tidy(s,page,routes=None):
 """図面を整える: unique instance names, wire ends on pin tips, net names at the driver, bus marks,
 generated labels, clock colors and domain labels, and (with draw.io's routes) wires led around parts
 (adapters/routing.py) and junction dots - one transform.
 Returns {'text','count','changes','junctions','unclear'}; junctions is False when routes were not given;
 unclear: wires that are still hard to read (bent by a person, or no way around)."""
 from adapters import routing
 routes=None if routes is None else dict(routes);unclear=[]
 if is_chart(root(s,page)):
  from adapters import timing
  return timing.tidy(s,page)
 fp=follow_pages(s,page);s=fp['text']
 a=rename_duplicates(s,page);s=a['text'];a['changes']=fp['changes']+a['changes']
 f=E.fromstring(s);r=root(s,page);d=load(s,page)
 ch=refresh_labels(r)  # first: a port's connection point follows rtl_direction before wires are snapped
 ch+=snap_wires(r)+tidy_nets(r,endpoint_widths(d))+arrowheads(r)
 if routes is not None:led,unclear=routing.route(r,routes);ch+=led+junctions(r,routes)
 s2=replace_page(f,page,r) if ch else s
 b=color_clocks(s2,page)
 if routes is not None and b['count']:  # junction dot colors follow the (re)painted wires
  f=E.fromstring(b['text']);r=root(b['text'],page);extra=junctions(r,routes)
  if extra:b={'text':replace_page(f,page,r),'count':b['count']+len(extra),'changes':b['changes']+extra}
 changes=a['changes']+ch+b['changes']
 return {'text':b['text'],'count':len(changes),'changes':changes,'junctions':routes is not None,'unclear':unclear}

def check(s,page,routes=None):
 """Validation errors, things 図面を整える would change (warnings) and the clock-domain summary."""
 d=load(s,page);errors=validate(d)[0];a=clocks.analyze(d);resolved=resolve(d)[0];r=root(s,page)
 t=tidy(s,page,routes);warnings=['要整理: '+c for c in t['changes']]+['読みにくい線: '+c for c in t['unclear']]
 warnings+=[f'ネット名の食い違い: {", ".join(n)}（採用: {n[0]}）' for n in net_names(r).values() if len(n)>1]
 lib=lib_for(d);owners=index(r)[0];mod_of={i['name']:i['module'] for i in d['instances']}
 for o in r:
  if o.get('rtl_kind')=='instance' and o.get('symbol_sync')!='locked':
   name=owners[o.get('id')];m=mod_of.get(name)
   if m in lib and o.get('symbol_version')!=symbols.version(m,o.get('rtl_mirror')=='1',lib[m]):
    warnings.append(f'外観更新で反映: {name}（'+('式と入出力のピンが合っていません' if lib[m].get('symbol')=='expr' else 'モジュール '+m+' のポートが変わりました' if lib[m].get('hier') else '部品 '+m+' の形かポートが変わりました' if lib[m].get('project') else '部品形状が新しい版です')+'）')
 warnings+=[f'派生クロック: {ep} <- {v["domain"]}' for ep,v in a['pins'].items() if v['derived']]
 if d.get('fsm'):warnings+=['状態機械: '+w for w in fsm.plan(d)['warnings']]
 domains={}
 for ep,v in a['pins'].items():
  if v['domain']:domains.setdefault(v['domain'],{'color':a['colors'].get(v['domain']),'derived':v['derived'],'pins':[]})['pins'].append(ep)
 resets={}
 for ep,v in a['resets'].items():
  if v['domain']:resets.setdefault(v['domain'],[]).append(ep)
 return {'errors':errors,'warnings':warnings,'clock_domains':domains,'resets':resets,'implicit':sorted(b for n in resolved['nets'] for b in n.get('implicit',[])),'junctions':routes is not None}

def insert(s,page,module):
 """Place a component, or a module of the file (a page, by name), on page `page`."""
 f=E.fromstring(s)
 if module in library():src=root(symbol_design(module));pid=None
 else:
  cands=[t for t in page_table(f) if t['rtl'] and t['name']==module]
  if not cands:raise ValueError('Unknown component or module '+module)
  if len(cands)>1:raise ValueError(f'ページ名 {module} が重複しています')
  t=cands[0];pid=t['id']
  if f.tag!='mxfile' or t['index']==page_index(f,page):raise ValueError('ページを自分自身の中には置けません')
  err=module_status(module)
  if err:raise ValueError(f'{module}: {err}')
  src=root(symbol_doc(module,module_meta(module,load_root(t['root'],page_table(f))[0]),pid))
 r=root(s,page);used={o.get('id') for o in r};base='u_'+module;name=base;j=2
 while name in used or any(o.get('rtl_instance')==name for o in r):name=base+'_'+str(j);j+=1
 mapping={o.get('id'):name+o.get('id')[len(base):] for o in src if o.get('id') not in ('0','1')}
 if set(mapping.values()) & used:raise ValueError('Cell ID collision')
 for o in src:
  if o.get('id') not in mapping:continue
  q=copy.deepcopy(o);q.set('id',mapping[o.get('id')]);c=cell_of(q);c.set('parent',mapping.get(c.get('parent'),c.get('parent')))
  if q.get('rtl_kind')=='instance':
   q.set('rtl_instance',name);g=c.find('mxGeometry');g.set('x',str(100+30*(j-2)));g.set('y',str(100+30*(j-2)))
  r.append(q)
 # New parts are placed already painted/labelled for the clock domain they will implicitly join.
 return color_clocks(replace_page(f,page,r),page,instances={name})['text']

def replace_page(f,page,r):
 if f.tag=='mxGraphModel':
  f.remove(f.find('root'));f.append(r)
 else:
  p=f.findall('diagram')[page];m=p.find('mxGraphModel')
  if m is None:
   m=E.fromstring(urllib.parse.unquote(zlib.decompress(base64.b64decode(p.text),-15).decode()));p.text=None;p.append(m)
  m.remove(m.find('root'));m.append(r)
 return E.tostring(f,encoding='unicode')

def apply_symbol(r,o,module,meta,removed=None):
 """Re-draw instance object o with the current symbol (custom symbol.xml, else built-in; mirrored when
 rtl_mirror=1), keeping its cell ids, position and wires. Returns the ids of its pins."""
 bid=o.get('id');c=o.find('mxCell');g=c.find('mxGeometry')
 ps={k:v for k,v in instance_params(o).items() if type(v)==int}
 spec=symbols.spec_for(meta,module,ps,o.get('rtl_mirror')=='1')
 rotation=style_value(c,'rotation');c.set('style',spec['body']['style']+(f'rotation={rotation};' if rotation else ''))
 if spec['body']['label'] is not None:o.set('label',spec['body']['label'])
 o.attrib.pop('placeholders',None);g.set('width',num(spec['body']['w']));g.set('height',num(spec['body']['h']))
 kids={q.get('id'):q for q in r if cell_of(q) is not None and cell_of(q).get('parent')==bid}
 # Generated decorations (and legacy .decorN cells) are rebuilt; domain labels are re-placed by color_clocks.
 for q in list(r):
  if q.get('id') in kids and (q.get('rtl_kind') in ('decor','domain_tag') or (q.get('id') or '').startswith(bid+'.decor')):r.remove(q)
 pins={q.get('rtl_pin'):q for q in kids.values() if q.get('rtl_kind')=='pin'}
 # A module of the file may have gained or lost ports: new pins are added, pins of removed ports are
 # deleted together with their wires (Check then reports what is left unconnected).
 want={p['pin'] for p in spec['pins']}
 for n,q in list(pins.items()):
  if n in want:continue
  pid=q.get('id');gone={pid}
  for w in list(r):
   wc=cell_of(w)
   if wc is not None and wc.get('edge')=='1' and (wc.get('source')==pid or wc.get('target')==pid):gone.add(w.get('id'));r.remove(w)
  for x in list(r):
   xc=cell_of(x)
   if xc is not None and xc.get('parent') in gone:r.remove(x)
  r.remove(q);del pins[n]
  if removed is not None:removed.append(n)
 used={q.get('id') for q in r}
 for p in spec['pins']:
  q=pins.get(p['pin'])
  if q is None:
   qid=f'{bid}.{p["pin"]}';j=2
   while qid in used:qid=f'{bid}.{p["pin"]}_{j}';j+=1
   used.add(qid);q,_=obj(r,qid,'','',parent=bid,rtl_kind='pin',rtl_pin=p['pin']);pins[p['pin']]=q
  qc=q.find('mxCell');qc.set('style',p['style']);q.set('label',p['label'])
  if p.get('template'):q.set('rtl_label',p['template'])
  else:q.attrib.pop('rtl_label',None)
  old=qc.find('mxGeometry')
  if old is not None:qc.remove(old)
  if p.get('geometry') is not None:qc.append(copy.deepcopy(p['geometry']))
  else:geometry(qc,p['x'],p['y'],p['w'],p['h'])
 tmp=E.Element('root');add_symbol(tmp,bid,{'pins':[],'decors':spec['decors'],'raw':spec.get('raw',[]),'bid':spec.get('bid')})
 at=list(r).index(o)+1
 for q in tmp:
  if q.get('rtl_kind')!='pin':r.insert(at,q);at+=1
 return {q.get('id') for q in pins.values()}

def listed(meta,ps):
 """ps completed with the defaults of meta, so that Edit Data shows every parameter that can be set. Parameters
 taken from the connected wires (component.json 'derived') stay out: a value on the instance would fix them."""
 return {**{k:v for k,v in (meta or {}).get('parameters',{}).items() if k not in (meta or {}).get('derived',{})},**ps}

def list_params(o,meta):
 """Write the missing param_ attributes of instance object o (same meaning as before). True if any was added."""
 new={'param_'+k:str(v) for k,v in listed(meta,instance_params(o)).items() if 'param_'+k not in o.attrib}
 o.attrib.update(new);return bool(new)

def list_all_params(s):
 """Document s with the parameters of all parts on all pages listed (samples)."""
 f=E.fromstring(s);lib=library()
 for n in range(len(f.findall('diagram'))):
  r=root(s,n)
  for o in r:
   if o.get('rtl_kind')=='instance' and instance_module(o) in lib:list_params(o,lib[instance_module(o)])
  replace_page(f,n,r)
 return E.tostring(f,encoding='unicode')

def connections(d):
 return sorted((n['driver'],b) for n in d['nets'] for b in n['sinks'])

def sync(s,page,auto=False):
 """外観更新: re-draw instances whose symbol (or mirror setting) changed. Wires follow the pins (their
 ends are re-attached to the new pin tips); the logical IR must not change, except that the wires of
 pins whose module port was removed are gone. Parameters missing in Edit Data are listed with their
 defaults (params: number of such parts)."""
 if is_chart(root(s,page)):return {'text':s,'count':0,'params':0,'removed':[]}
 f=E.fromstring(s);r=root(s,page);before=load(s,page);count=params=0;owners=index(r)[0];updated=set();moved=set();lib=lib_for(before)
 mod_of={i['name']:i['module'] for i in before['instances']};removed=[]
 for o in list(r):
  if o.get('rtl_kind')!='instance':continue
  name=owners[o.get('id')];module=mod_of[name];mode=o.get('symbol_sync','manual')
  if module not in lib:continue
  v=symbols.version(module,o.get('rtl_mirror')=='1',lib[module])
  if mode=='locked' or (auto and mode!='auto'):continue
  params+=list_params(o,lib[module])
  if o.get('symbol_version')==v:continue
  gone=[];moved|=apply_symbol(r,o,module,lib[module],gone);removed+=[name+'.'+n for n in gone]
  o.set('symbol_version',v);count+=1;updated.add(name)
 if moved:snap_wires(r,moved);refresh_labels(r)
 out=replace_page(f,page_index(f,page) if f.tag=='mxfile' else page,r)
 if updated:out=color_clocks(out,page,instances=updated)['text']
 after=load(out,page)
 for i in before['instances']+after['instances']:i['parameters']=listed(lib.get(i['module']),i['parameters'])
 if removed:
  keep=lambda d:{**d,'nets':[]};ok=keep(after)==keep(before) and connections(after)==[c for c in connections(before) if c[0] not in removed and c[1] not in removed]
 else:ok=after==before
 if not ok:raise ValueError('Symbol update changed logical IR')
 return {'text':out,'count':count,'params':params,'removed':removed}

def library_entry(s,title):
 """Palette entry of the first part on the first page of s."""
 r=root(s);model=E.Element('mxGraphModel');model.append(r);g=r.find("object[@rtl_kind]/mxCell/mxGeometry")
 return {'xml':E.tostring(model,encoding='unicode'),'w':float(g.get('width')),'h':float(g.get('height')),'title':title}

def part_entries(m,meta):
  """Palette entries of one part."""
  entries=[]
  # component.json "palette" gives several entries with preset parameters (a constant: 0 and 1)
  for item in meta.get('palette',[{'title':meta['label'],'parameters':{}}]):
   d={'ports':[],'instances':[{'name':'u_'+m,'module':m,'parameters':listed(meta,item['parameters']),'x':0,'y':0}],'nets':[]};entries.append(library_entry(export(d),item['title']))
  return entries

def library_entries():
 """draw.io library entries of the standard parts, for the palette and the downloadable library."""
 entries=[e for m,meta in components().items() for e in part_entries(m,meta)]
 # Top ports last (palette indexes of the parts stay as before). Copies are renamed in -> in_2 by 図面を整える.
 for name,direction,title in (('in','input','入力ポート'),('out','output','出力ポート')):
  entries.append(library_entry(export({'ports':[{'name':name,'direction':direction,'width':1,'x':0,'y':0}],'instances':[],'nets':[]}),title))
 # Expression box and function box (v1.12.0), after the ports for the same reason.
 entries.append(library_entry(export({'ports':[],'instances':[{'name':'u_expr','module':'top__u_expr','expr':EXAMPLE_EXPR,'parameters':{},'x':0,'y':0}],'nets':[]}),'式'))
 f=E.Element('mxfile');r=new_page(f,'RTL','rtl');o,c=obj(r,'function_1',EXAMPLE_FUNCTION,FUNCTION_STYLE,rtl_kind='function')
 lines=EXAMPLE_FUNCTION.split('\n');geometry(c,0,0,max(200,7*max(len(x) for x in lines)+20),14*len(lines)+12)
 entries.append(library_entry(E.tostring(f,encoding='unicode'),'関数'))
 # State machine (v1.13.0): a state, the initial mark, the default box. Transitions are drawn as lines between states.
 for kind,text,style,w,h,title in (('state','S0',STATE_STYLE,100,60,'状態'),('initial',' ',INITIAL_STYLE,20,20,'初期状態'),('fsm_default','default\nready = 1',DEFAULT_STYLE,160,48,'既定値（default）'),('fsm_frame','frame',FRAME_STYLE,320,160,'枠'),
  # Timing chart (v1.16.0): the box that makes the page a chart, a signal name, what a signal does for one or two grid units.
  ('timing','timing\ngrid = 1 cycle',TIMING_STYLE,160,40,'タイミングチャート'),('wave_name','signal',WAVE_NAME_STYLE,120,WAVE_HEIGHT,'信号名'),('wave_high','',WAVE_STYLES['wave_high'],40,WAVE_HEIGHT,'High'),('wave_low','',WAVE_STYLES['wave_low'],40,WAVE_HEIGHT,'Low'),
  ('wave_value','DATA',WAVE_STYLES['wave_value'],80,WAVE_HEIGHT,'値'),('wave_any','',WAVE_STYLES['wave_any'],80,WAVE_HEIGHT,'未規定')):
  f=E.Element('mxfile');r=new_page(f,'RTL','rtl');o,c=obj(r,kind,text,style,rtl_kind=kind);geometry(c,0,0,w,h)
  entries.append(library_entry(E.tostring(f,encoding='unicode'),title))
 return entries
EXAMPLE_EXPR='y = a & b;'
EXAMPLE_FUNCTION="function [3:0] inc(input [3:0] v);\n  inc = v + 4'd1;\nendfunction"

def custom_library():
 return '<mxlibrary>'+json.dumps(library_entries()).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')+'</mxlibrary>'

def symbol_design(module):
 if module not in library():raise ValueError("Unknown module")
 return export({"ports":[],"instances":[{"name":"u_"+module,"module":module,"parameters":{},"x":100,"y":100}],"nets":[]})

def symbol_doc(module,meta,page_id):
 """One-page document with instance u_<module> of a module of the file (linked to page page_id)."""
 f=E.Element('mxfile');r=new_page(f,'RTL','_symbol')
 export_root(r,{'ports':[],'instances':[{'name':'u_'+module,'module':module,'parameters':{},'x':100,'y':100}],'nets':[]},{**library(),module:meta},{module:page_id})
 return tidy(E.tostring(f,encoding='unicode'),0)['text']
