import xml.etree.ElementTree as E,json,base64,zlib,urllib.parse,re
from core.ir import library
from adapters import symbols

def export(d):
 f=E.Element('mxfile'); diagram=E.SubElement(f,'diagram',name='RTL',id='rtl'); model=E.SubElement(diagram,'mxGraphModel'); r=E.SubElement(model,'root'); E.SubElement(r,'mxCell',id='0'); E.SubElement(r,'mxCell',id='1',parent='0'); lib=library()
 def cell(id,label,x,y,w,h,style,parent='1',relative=False,**attrs):
  o=E.SubElement(r,'object',id=id,label=label,**attrs); c=E.SubElement(o,'mxCell',vertex='1',parent=parent,style=style); g=E.SubElement(c,'mxGeometry',x=str(x),y=str(y),width=str(w),height=str(h),**{'as':'geometry'});
  if relative:g.set('relative','1');E.SubElement(g,'mxPoint',x='-5',y='-5',**{'as':'offset'})
 for p in d['ports']: cell('top.'+p['name'],p['name'],p['x'],p['y'],90,24,'rounded=0;whiteSpace=wrap;html=0;',rtl_kind='port',rtl_data=json.dumps(p))
 for i in d['instances']:
  m=lib[i['module']]; name=i['name']; cell(name,m['label']+'\n'+name,i['x'],i['y'],*symbols.dimensions(m),symbols.style(m),rtl_kind='instance',rtl_data=json.dumps(i)); groups={}
  for p in m['ports']:
   side='bottom' if p.get('role') in ('clock','reset','select') or p['name']=='sel' else p['direction'];groups.setdefault(side,[]).append(p)
  for side,ps in groups.items():
   for j,p in enumerate(ps):
    t=(j+1)/(len(ps)+1);x,y=(t,1) if side=='bottom' else (0 if side=='input' else 1,t)
    cell(name+'.'+p['name'],p['name'],x,y,10,10,'shape=ellipse;perimeter=ellipsePerimeter;fillColor=#ffffff;strokeColor=#000000;fontSize=10;verticalLabelPosition=bottom;verticalAlign=top;resizable=0;movable=0;',parent=name,relative=True,rtl_kind='pin',rtl_pin=p['name'])
  symbols.apply(r,i['module'],name)
  o=r.find("object[@id='"+name+"']"); o.attrib.update(rtl_module=i['module'],rtl_instance=name,symbol_sync='manual',symbol_version=symbols.version(i['module']),placeholders='1'); o.set('label',m['label']+'\n%rtl_instance%'); o.attrib.update({'param_'+k:str(v) for k,v in i['parameters'].items()})
 for n in d['nets']:
  for j,b in enumerate(n['sinks']):
   o=E.SubElement(r,'object',id='edge_'+n['name']+'_'+str(j),label=n['name'],rtl_kind='net',rtl_name=n['name']); c=E.SubElement(o,'mxCell',edge='1',parent='1',source=n['driver'],target=b,style='edgeStyle=orthogonalEdgeStyle;endArrow=none;rounded=0;');E.SubElement(c,'mxGeometry',relative='1',**{'as':'geometry'})
 return E.tostring(f,encoding='unicode')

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

def load(s,page=None):
 r=root(s,page);d={'version':1,'ports':[],'instances':[],'nets':[]}; endpoints={}; owners={}; used=set(); edges=[];nets={}
 for o in r:
  c=o if o.tag=='mxCell' else o.find('mxCell')
  if c is None:continue
  k=o.get('rtl_kind');id=o.get('id');g=c.find('mxGeometry')
  if k in ('port','instance'):
   p=json.loads(o.get('rtl_data','{}'));p.update(x=float(g.get('x','0')),y=float(g.get('y','0')));n=p['name']
   if k=='instance':
    p['module']=o.get('rtl_module',p['module']);n=o.get('rtl_instance',n);p['parameters'].update({k[6:]:int(v) for k,v in o.attrib.items() if k.startswith('param_')});
    base=n;j=2
    while n in used:n=f'{base}_{j}';j+=1
    used.add(n);p['name']=n;owners[id]=n;d['instances'].append(p)
   else:endpoints[id]='top.'+n;d['ports'].append(p)
  if c.get('edge')=='1':edges.append((o,c))
 for o in r:
  c=o.find('mxCell')
  if c is not None and c.get('parent') in owners:
   pin=o.get('rtl_pin')
   if pin:endpoints[o.get('id')]=owners[c.get('parent')]+'.'+pin
 for o,c in edges:
  a,b=c.get('source'),c.get('target'); ea,eb=endpoints.get(a),endpoints.get(b)
  if not ea and not eb and o.get('rtl_kind')!='net':continue
  if not ea or not eb:raise ValueError('Wire must connect two RTL ports: '+str(o.get('id')))
  if ea not in nets:
   n=o.get('rtl_name') or o.get('label') or c.get('value') or 'net_'+str(len(nets)+1)
   nets[ea]={'name':n,'driver':ea,'sinks':[]}
  nets[ea]['sinks'].append(eb)
 d['nets']=list(nets.values());return d

def insert(s,page,module):
 if module not in library():raise ValueError('Unknown component')
 f=E.fromstring(s);r=root(s,page);src=root(symbol_design(module));used={o.get('id') for o in r};base='u_'+module;name=base;j=2
 while name in used or any(o.get('rtl_instance')==name for o in r):name=base+'_'+str(j);j+=1
 import copy
 mapping={o.get('id'):name+o.get('id')[len(base):] for o in src if o.get('id') not in ('0','1')}
 if set(mapping.values()) & used:raise ValueError('Cell ID collision')
 for o in src:
  if o.get('id') not in mapping:continue
  q=copy.deepcopy(o);q.set('id',mapping[o.get('id')]);c=q if q.tag=='mxCell' else q.find('mxCell');c.set('parent',mapping.get(c.get('parent'),c.get('parent')))
  if q.get('rtl_kind')=='instance':
   q.set('rtl_instance',name);g=c.find('mxGeometry');g.set('x',str(100+30*(j-2)));g.set('y',str(100+30*(j-2)))
  r.append(q)
 return replace_page(f,page,r)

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
 f=E.fromstring(s);r=root(s,page);before=load(s,page);count=0
 for o in list(r):
  if o.get('rtl_kind')!='instance':continue
  mode=o.get('symbol_sync','manual');module=o.get('rtl_module') or json.loads(o.get('rtl_data'))['module'];v=symbols.version(module)
  if mode=='locked' or (auto and mode!='auto') or o.get('symbol_version')==v:continue
  if not symbols.custom_path(module).exists():continue
  bid=o.get('id');c=o.find('mxCell');g=c.find('mxGeometry');size={k:g.get(k) for k in ('width','height')};rotation=next((x for x in c.get('style','').split(';') if x.startswith('rotation=')),None)
  # Remove only decorations previously generated by the symbol adapter.
  for q in list(r):
   if (q.get('id') or '').startswith(bid+'.decor'):r.remove(q)
  symbols.apply(r,module,bid)
  for k,val in size.items():
   if val is not None:g.set(k,val)
  if rotation:c.set('style',';'.join(x for x in c.get('style','').split(';') if not x.startswith('rotation='))+';'+rotation+';')
  o.set('symbol_version',v);count+=1
 out=replace_page(f,page,r)
 if load(out,page)!=before:raise ValueError('Symbol update changed logical IR')
 return {'text':out,'count':count}

def custom_library():
 entries=[]
 for m,meta in library().items():
  d={'ports':[],'instances':[{'name':'u_'+m,'module':m,'parameters':{},'x':0,'y':0}],'nets':[]};r=root(export(d));model=E.Element('mxGraphModel');model.append(r);entries.append({'xml':E.tostring(model,encoding='unicode'),'w':float(r.find("object[@rtl_kind='instance']/mxCell/mxGeometry").get('width')),'h':float(r.find("object[@rtl_kind='instance']/mxCell/mxGeometry").get('height')),'title':meta['label']})
 return '<mxlibrary>'+json.dumps(entries).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;')+'</mxlibrary>'

def symbol_design(module):
 if module not in library():raise ValueError("Unknown module")
 return export({"ports":[],"instances":[{"name":"u_"+module,"module":module,"parameters":{},"x":100,"y":100}],"nets":[]})
