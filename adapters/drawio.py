import xml.etree.ElementTree as E,json,base64,zlib,urllib.parse,re,copy
from core.ir import library,validate,resolve
from core import clocks
from adapters import symbols

PIN_STYLE='fillColor=#ffffff;strokeColor=#000000;fontSize=10;verticalLabelPosition=bottom;verticalAlign=top;resizable=0;movable=0;'
# Clock inputs use the dynamic-input triangle (IEC 60617), pointing into the block from its bottom edge.
CLOCK_PIN_STYLE='shape=triangle;direction=north;perimeter=trianglePerimeter;'+PIN_STYLE
DATA_PIN_STYLE='shape=ellipse;perimeter=ellipsePerimeter;'+PIN_STYLE
TAG_STYLE='text;html=0;fontSize=8;rounded=1;align=center;verticalAlign=middle;resizable=0;movable=0;connectable=0;editable=0;'

def pin_style(port):return CLOCK_PIN_STYLE if port.get('role')=='clock' else DATA_PIN_STYLE

def export(d):
 f=E.Element('mxfile'); diagram=E.SubElement(f,'diagram',name='RTL',id='rtl'); model=E.SubElement(diagram,'mxGraphModel'); r=E.SubElement(model,'root'); E.SubElement(r,'mxCell',id='0'); E.SubElement(r,'mxCell',id='1',parent='0'); lib=library()
 def cell(id,label,x,y,w,h,style,parent='1',relative=False,**attrs):
  o=E.SubElement(r,'object',id=id,label=label,**attrs); c=E.SubElement(o,'mxCell',vertex='1',parent=parent,style=style); g=E.SubElement(c,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),**{'as':'geometry'});
  if relative:g.set('relative','1');E.SubElement(g,'mxPoint',x='-5',y='-5',**{'as':'offset'})
 for p in d['ports']:
  extra={k:p[v] for k,v in (('rtl_role','role'),('rtl_active','active')) if p.get(v)}
  cell('top.'+p['name'],p['name'],p['x'],p['y'],90,24,'rounded=0;whiteSpace=wrap;html=0;',rtl_kind='port',rtl_data=json.dumps(p),**extra)
 for i in d['instances']:
  m=lib[i['module']]; name=i['name']; cell(name,m['label']+'\n'+name,i['x'],i['y'],*symbols.dimensions(m),symbols.style(m),rtl_kind='instance',rtl_data=json.dumps(i)); groups={}
  for p in m['ports']:
   side='bottom' if p.get('role') in ('clock','reset','select') or p['name']=='sel' else p['direction'];groups.setdefault(side,[]).append(p)
  for side,ps in groups.items():
   for j,p in enumerate(ps):
    t=(j+1)/(len(ps)+1);x,y=(t,1) if side=='bottom' else (0 if side=='input' else 1,t)
    cell(name+'.'+p['name'],p['name'],x,y,10,10,pin_style(p),parent=name,relative=True,rtl_kind='pin',rtl_pin=p['name'])
  symbols.apply(r,i['module'],name)
  o=r.find("object[@id='"+name+"']"); o.attrib.update(rtl_module=i['module'],rtl_instance=name,rtl_clock=i.get('clock','auto'),rtl_reset=i.get('reset','auto'),symbol_sync='manual',symbol_version=symbols.version(i['module']),placeholders='1'); o.set('label',m['label']+'\n%rtl_instance%'); o.attrib.update({'param_'+k:str(v) for k,v in i['parameters'].items()})
 for n in d['nets']:
  for j,b in enumerate(n['sinks']):
   if b in n.get('implicit',[]):continue
   o=E.SubElement(r,'object',id='edge_'+n['name']+'_'+str(j),label=n['name'],rtl_kind='net',rtl_name=n['name']); c=E.SubElement(o,'mxCell',edge='1',parent='1',source=n['driver'],target=b,style='edgeStyle=orthogonalEdgeStyle;endArrow=none;rounded=0;');E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
 return color_clocks(E.tostring(f,encoding='unicode'),0)['text']

def pages(s):
 f=E.fromstring(s)
 if f.tag=='mxGraphModel':return [{'index':0,'name':'RTL'}]
 return [{'index':i,'name':p.get('name','Page '+str(i+1))} for i,p in enumerate(f.findall('diagram'))]

def root(s,page=None):
 f=E.fromstring(s)
 if f.tag=='mxGraphModel':return f.find('root')
 ps=f.findall('diagram')
 if page is None:page=next((i for i,p in enumerate(ps) if p.get('name')=='RTL'),0)
 if not 0<=page<len(ps):raise ValueError('Select an RTL page')
 p=ps[page];r=p.find('mxGraphModel/root')
 if r is None and p.text:r=E.fromstring(urllib.parse.unquote(zlib.decompress(base64.b64decode(p.text),-15).decode())).find('root')
 if r is None:raise ValueError('Invalid diagram')
 return r

def cell_of(o):return o if o.tag=='mxCell' else o.find('mxCell')

def index(r):
 """Map draw.io cells to IR names: instance id -> instance name (copies get unique names),
 endpoint cell id -> 'top.port' / 'instance.pin', and endpoint -> pin/port object."""
 owners={};used=set();endpoints={};objects={}
 for o in r:
  k=o.get('rtl_kind')
  if k=='instance':
   n=o.get('rtl_instance') or json.loads(o.get('rtl_data','{}')).get('name');base=n;j=2
   while n in used:n=f'{base}_{j}';j+=1
   used.add(n);owners[o.get('id')]=n
  elif k=='port':
   ep='top.'+json.loads(o.get('rtl_data','{}'))['name'];endpoints[o.get('id')]=ep;objects[ep]=o
 for o in r:
  c=o.find('mxCell')
  if c is not None and c.get('parent') in owners and o.get('rtl_pin'):
   ep=owners[c.get('parent')]+'.'+o.get('rtl_pin');endpoints[o.get('id')]=ep;objects[ep]=o
 return owners,endpoints,objects

def load(s,page=None):
 r=root(s,page);d={'version':1,'ports':[],'instances':[],'nets':[]}; owners,endpoints,_=index(r); edges=[];nets={}
 for o in r:
  c=cell_of(o)
  if c is None:continue
  k=o.get('rtl_kind');id=o.get('id');g=c.find('mxGeometry')
  if k in ('port','instance'):
   p=json.loads(o.get('rtl_data','{}'));p.update(x=float(g.get('x','0')),y=float(g.get('y','0')))
   if k=='instance':
    p['module']=o.get('rtl_module',p['module']);p['parameters'].update({k[6:]:int(v) for k,v in o.attrib.items() if k.startswith('param_')});p['name']=owners[id]
    for role in ('clock','reset'):
     v=o.get('rtl_'+role,p.get(role,'auto')) or 'auto';p.pop(role,None)
     if v!='auto':p[role]=v
    d['instances'].append(p)
   else:
    for a,key in (('rtl_role','role'),('rtl_active','active')):
     if o.get(a) is not None:
      p.pop(key,None)
      if o.get(a):p[key]=o.get(a)
    d['ports'].append(p)
  if c.get('edge')=='1':edges.append((o,c))
 for o,c in edges:
  a,b=c.get('source'),c.get('target'); ea,eb=endpoints.get(a),endpoints.get(b)
  if not ea and not eb and o.get('rtl_kind')!='net':continue
  if not ea or not eb:raise ValueError('Wire must connect two RTL ports: '+str(o.get('id')))
  if ea not in nets:
   n=o.get('rtl_name') or o.get('label') or c.get('value') or 'net_'+str(len(nets)+1)
   nets[ea]={'name':n,'driver':ea,'sinks':[]}
  nets[ea]['sinks'].append(eb)
 d['nets']=list(nets.values());return d

def set_style(c,values):
 """Set style keys on an mxCell; returns True if the style changed."""
 old=c.get('style','');parts=[x for x in old.split(';') if x and x.split('=',1)[0] not in values]
 new=';'.join(parts+[f'{k}={v}' for k,v in values.items()])+';'
 if new==old:return False
 c.set('style',new);return True

def style_value(c,key):
 return next((x.split('=',1)[1] for x in (c.get('style') or '').split(';') if x.startswith(key+'=')),None)

def color_clocks(s,page,instances=None):
 """Paint clock pins/wires by clock domain and write domain labels next to implicitly connected
 clock/reset pins. Cells with rtl_color="manual" are left alone. With instances, only those
 instances' pins and labels are touched. Returns {'text','count','changes'}; text is s if unchanged."""
 f=E.fromstring(s);r=root(s,page);d=load(s,page);owners,endpoints,objects=index(r)
 port_colors={json.loads(o.get('rtl_data'))['name']:o.get('rtl_domain_color') for o in r if o.get('rtl_kind')=='port' and o.get('rtl_domain_color')}
 a=clocks.analyze(d,port_colors=port_colors);changes=[]
 inst_of=lambda ep:ep.split('.',1)[0]
 def scoped(ep):return instances is None or inst_of(ep) in instances
 def manual(o):return o.get('rtl_color')=='manual'
 for ep,info in a['pins'].items():
  o=objects.get(ep);color=a['colors'].get(info['domain'])
  if o is None or not color or manual(o) or not scoped(ep):continue
  if set_style(o.find('mxCell'),{'fillColor':color,'strokeColor':color}):changes.append(f'{ep}: clock pin color -> {color} ({info["domain"]})')
 # Domain labels ("global labels") for implicit connections, stored in the file. A label is a child
 # of the instance and names its pin (rtl_for_pin), so copy/paste and palette drops keep it valid.
 inst_ids={v:k for k,v in owners.items()}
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
   if pg.get('relative')=='1':
    g=E.SubElement(c,'mxGeometry',x=pg.get('x','0'),y=pg.get('y','0'),width='30',height='11',relative='1',**{'as':'geometry'});E.SubElement(g,'mxPoint',x='-15',y='22',**{'as':'offset'})
   else:
    E.SubElement(c,'mxGeometry',x=str(float(pg.get('x','0'))+float(pg.get('width','10'))/2-15),y=str(float(pg.get('y','0'))+float(pg.get('height','10'))+17),width='30',height='11',**{'as':'geometry'})
   set_style(c,{'fontColor':color,'strokeColor':color});changes.append(f'{ep}: domain label {dom} added')
  else:
   c=t.find('mxCell');changed=t.get('label')!=dom
   t.set('label',dom)
   if not manual(t):changed=set_style(c,{'fontColor':color,'strokeColor':color}) or changed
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
 """Give copies (paste, palette drops) the unique names the IR already uses (u_dff -> u_dff_2),
 by writing rtl_instance; labels use the %rtl_instance% placeholder. The IR does not change."""
 f=E.fromstring(s);r=root(s,page);owners=index(r)[0];changes=[]
 for o in r:
  if o.get('rtl_kind')!='instance':continue
  name=owners[o.get('id')];old=o.get('rtl_instance') or json.loads(o.get('rtl_data','{}')).get('name')
  if name==old:continue
  o.set('rtl_instance',name);data=json.loads(o.get('rtl_data','{}'))
  if data:data['name']=name;o.set('rtl_data',json.dumps(data))
  changes.append(f'{old} -> {name}: duplicate instance name renamed')
 return {'text':replace_page(f,page,r) if changes else s,'count':len(changes),'changes':changes}

def tidy(s,page):
 """図面を整える: unique instance names, clock colors and domain labels, as one transform."""
 a=rename_duplicates(s,page);b=color_clocks(a['text'],page)
 return {'text':b['text'],'count':a['count']+b['count'],'changes':a['changes']+b['changes']}

def check(s,page):
 """Validation errors, things 図面を整える would change (warnings) and the clock-domain summary."""
 d=load(s,page);errors=validate(d)[0];a=clocks.analyze(d);resolved=resolve(d)[0]
 warnings=['要整理: '+c for c in tidy(s,page)['changes']]
 warnings+=[f'派生クロック: {ep} <- {v["domain"]}' for ep,v in a['pins'].items() if v['derived']]
 domains={}
 for ep,v in a['pins'].items():
  if v['domain']:domains.setdefault(v['domain'],{'color':a['colors'].get(v['domain']),'derived':v['derived'],'pins':[]})['pins'].append(ep)
 resets={}
 for ep,v in a['resets'].items():
  if v['domain']:resets.setdefault(v['domain'],[]).append(ep)
 return {'errors':errors,'warnings':warnings,'clock_domains':domains,'resets':resets,'implicit':sorted(b for n in resolved['nets'] for b in n.get('implicit',[]))}

def insert(s,page,module):
 if module not in library():raise ValueError('Unknown component')
 f=E.fromstring(s);r=root(s,page);src=root(symbol_design(module));used={o.get('id') for o in r};base='u_'+module;name=base;j=2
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

def sync(s,page,auto=False):
 f=E.fromstring(s);r=root(s,page);before=load(s,page);count=0;owners=index(r)[0];updated=set()
 for o in list(r):
  if o.get('rtl_kind')!='instance':continue
  mode=o.get('symbol_sync','manual');module=o.get('rtl_module') or json.loads(o.get('rtl_data'))['module'];v=symbols.version(module)
  if mode=='locked' or (auto and mode!='auto') or o.get('symbol_version')==v:continue
  bid=o.get('id');c=o.find('mxCell');g=c.find('mxGeometry');size={k:g.get(k) for k in ('width','height')};rotation=next((x for x in c.get('style','').split(';') if x.startswith('rotation=')),None)
  # Remove only decorations previously generated by the symbol adapter.
  for q in list(r):
   if (q.get('id') or '').startswith(bid+'.decor'):r.remove(q)
  # Source is the current symbol (custom symbol.xml, else the built-in one), so built-in
  # appearance changes (e.g. clock triangles) migrate existing diagrams too.
  symbols.apply(r,module,bid,src=root(symbol_design(module)))
  for k,val in size.items():
   if val is not None:g.set(k,val)
  if rotation:c.set('style',';'.join(x for x in c.get('style','').split(';') if not x.startswith('rotation='))+';'+rotation+';')
  o.set('symbol_version',v);count+=1;updated.add(owners[bid])
 out=replace_page(f,page,r)
 if updated:out=color_clocks(out,page,instances=updated)['text']
 if load(out,page)!=before:raise ValueError('Symbol update changed logical IR')
 return {'text':out,'count':count}

def library_entries():
 """draw.io library entries (one per component), for the palette and the downloadable library."""
 entries=[]
 for m,meta in library().items():
  d={'ports':[],'instances':[{'name':'u_'+m,'module':m,'parameters':{},'x':0,'y':0}],'nets':[]};r=root(export(d));model=E.Element('mxGraphModel');model.append(r)
  g=r.find("object[@rtl_kind='instance']/mxCell/mxGeometry")
  entries.append({'xml':E.tostring(model,encoding='unicode'),'w':float(g.get('width')),'h':float(g.get('height')),'title':meta['label']})
 return entries

def custom_library():
 return '<mxlibrary>'+json.dumps(library_entries()).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')+'</mxlibrary>'

def symbol_design(module):
 if module not in library():raise ValueError("Unknown module")
 return export({"ports":[],"instances":[{"name":"u_"+module,"module":module,"parameters":{},"x":100,"y":100}],"nets":[]})
