"""Presentation-only symbol templates and user-authored draw.io geometry."""
import json, re, copy, xml.etree.ElementTree as E
from core.ir import ROOT, library
STYLES={'rectangle':'rounded=0;', 'counter':'rounded=0;', 'dff':'rounded=0;', 'comparator':'rounded=0;', 'mux':'shape=trapezoid;direction=south;perimeter=trapezoidPerimeter;', 'and':'shape=mxgraph.electrical.logic_gates.and;', 'or':'shape=mxgraph.electrical.logic_gates.or;', 'not':'shape=triangle;'}
def style(meta):
 return STYLES.get(meta.get('symbol'),STYLES['rectangle'])+'whiteSpace=wrap;html=0;connectable=0;'
def dimensions(meta):
 return (140,max(70,24*(max(sum(p['direction']==s and p.get('role') not in ('clock','reset','select') and p['name']!='sel' for p in meta['ports']) for s in ('input','output'))+1)))
def custom_path(module):
 if module not in library():raise ValueError('Unknown component')
 return ROOT/'components'/module/'symbol.xml'
def register(module,xml):
 from adapters.drawio import root
 r=root(xml); meta=library()[module]; objects={o.get('id'):o for o in r if o.tag=='object'}
 bodies=[o for o in objects.values() if o.get('rtl_kind')=='instance']
 if len(bodies)!=1 or json.loads(bodies[0].get('rtl_data'))['module']!=module:raise ValueError('Use the generated symbol editor: exactly one matching component required')
 body=bodies[0]; bid=body.get('id'); pins=[]; allowed={bid}
 for o in r:
  c=o.find('mxCell') if o.tag!='mxCell' else o
  if c is None:continue
  if c.get('edge')=='1':raise ValueError('Symbol must not contain wires')
  if c.get('parent')==bid and o.get('rtl_kind')=='pin':pins.append(o.get('rtl_pin'));allowed.add(o.get('id'))
 if sorted(pins)!=sorted(p['name'] for p in meta['ports']):raise ValueError('All original RTL pins must be retained exactly once')
 # Keep only body and its descendants; reject unrelated shapes instead of silently dropping them.
 changed=True
 while changed:
  changed=False
  for o in r:
   c=o if o.tag=='mxCell' else o.find('mxCell')
   if c is not None and c.get('parent') in allowed and o.get('id') not in allowed:allowed.add(o.get('id'));changed=True
 if any(o.get('id') not in allowed|{'0','1'} for o in r):raise ValueError('Group decorations inside the component, not beside it')
 # Convention (IEC 60617): clock inputs are drawn as a dynamic-input triangle.
 roles={p['name']:p.get('role') for p in meta['ports']}
 warnings=[f"clock pin {o.get('rtl_pin')} is not a triangle (shape=triangle)" for o in r if o.get('rtl_kind')=='pin' and roles.get(o.get('rtl_pin'))=='clock' and 'shape=triangle' not in (o.find('mxCell').get('style') or '')]
 model=E.Element('mxGraphModel');model.append(copy.deepcopy(r));custom_path(module).write_text(E.tostring(model,encoding='unicode'));return {'module':module,'saved':True,'warnings':warnings}
def apply(r,module,name,src=None):
 """Apply symbol geometry/styles to instance `name` in root r. src: symbol root (default: custom symbol.xml)."""
 if src is None:
  path=custom_path(module)
  if not path.exists():return
  src=E.parse(path).getroot().find('root')
 source=src; body=next(o for o in source if o.get('rtl_kind')=='instance'); bid=body.get('id'); dest=next(o for o in r if o.get('id')==name); dc=dest.find('mxCell'); sc=body.find('mxCell');dc.set('style',sc.get('style',''));dg=dc.find('mxGeometry');sg=sc.find('mxGeometry')
 for k in ('width','height'):dg.set(k,sg.get(k,'100'))
 mapping={bid:name}; existing={o.get('rtl_pin'):o for o in r if o.get('rtl_kind')=='pin' and o.find('mxCell').get('parent')==name}
 for o in source:
  if o.get('rtl_kind')=='pin' and o.get('rtl_pin') in existing:
   target=existing[o.get('rtl_pin')];mapping[o.get('id')]=target.get('id');tc=target.find('mxCell');oc=o.find('mxCell');tc.set('style',oc.get('style',''));tc.remove(tc.find('mxGeometry'));tc.append(copy.deepcopy(oc.find('mxGeometry')))
 for j,o in enumerate(source):
  if o.get('id') not in mapping and o.get('id') not in ('0','1'):mapping[o.get('id')]=name+'.decor'+str(j)
 for o in source:
  if o.get('id') in ('0','1',bid) or o.get('rtl_kind') in ('pin','domain_tag'):continue
  q=copy.deepcopy(o);q.set('id',mapping[o.get('id')]);c=q if q.tag=='mxCell' else q.find('mxCell');c.set('parent',mapping[c.get('parent')]);c.set('connectable','0');r.append(q)


def version(module):
 import hashlib
 p=custom_path(module)
 return hashlib.sha256(p.read_bytes()).hexdigest()[:12] if p.exists() else "builtin-2"
