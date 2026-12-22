"""What a person has drawn that is not (yet) circuit: plain draw.io boxes, arrows and texts, in names instead of XML,
so that an AI can talk about a drawing from the first sketch on. Only reads. What counts as circuit, and the errors
that stop RTL generation, stay with adapters/drawio.py."""
import html,math,re,xml.etree.ElementTree as E
from html.parser import HTMLParser
from adapters import drawio as D
NEAR=10      # an arrow end this close to something probably belongs to it (draw.io units)
BESIDE=60    # the same for a text beside something
SAME=20      # a text is beside each thing at most this much farther than the nearest one
MANY=3       # and beside at most this many things

class _Text(HTMLParser):
 def __init__(s):super().__init__();s.out=[]
 def handle_data(s,d):s.out.append(d)
 def handle_starttag(s,t,a):
  if t in ('br','div','p','li','tr','hr'):s.out.append('\n')
 def handle_endtag(s,t):
  if t in ('div','p','li','tr'):s.out.append('\n')
  if t in ('td','th'):s.out.append(' ')
def plain(v):
 """Text of a label (draw.io stores formatted labels as HTML)."""
 if '<' in v:p=_Text();p.feed(v);p.close();v=''.join(p.out)
 else:v=html.unescape(v)
 return '\n'.join(x for x in (' '.join(l.split()) for l in v.split('\n')) if x)
def label(o):
 v=(D.cell_of(o).get('value') if o.tag=='mxCell' else o.get('label')) or ''
 # html=0: draw.io shows the characters as they are ("a<b").
 return '\n'.join(x for x in (' '.join(l.split()) for l in v.split('\n')) if x) if D.style_value(D.cell_of(o),'html')=='0' else plain(v)
def shape(style):
 m=re.search(r'(?:^|;)shape=([^;(]+)',style);first=style.split(';',1)[0]
 return m[1] if m else first if first and '=' not in first else None
def number(g,k):
 try:v=float(g.get(k) or 0)
 except (TypeError,ValueError):return 0.0
 return v if math.isfinite(v) else 0.0

def loose(o,endpoints):
 """An edge of the circuit's kind that does not connect two pins: it would stop drawio.load."""
 c=D.cell_of(o)
 if c is None or c.get('edge')!='1':return False
 a,b=c.get('source') in endpoints,c.get('target') in endpoints
 return not (a and b) and (a or b or o.get('rtl_kind')=='net')

def unwired(s,page):
 """Check's warnings for the wires of a page that are not circuit (docs/sketch-wire-decisions.md), named by what they join."""
 from adapters import timing
 r=timing.page_root(s,page);ends=D.index(r)[1];bad=[o.get('id') for o in r if loose(o,ends)]
 if not bad:return []
 p=Page(r)
 def say(k,which):
  c=D.cell_of(p.cells[k]);t=c.get(which);n=p.name(t) if t else None
  return 'どこにもつながっていない端' if n is None else f'「{n}」' if t in p.names else n
 return [f'回路に入れていない線: {say(k,"source")} → {say(k,"target")}（回路にするなら、両端をピンかポートにつなぎます）' for k in bad]

def finished(s):
 """The document without the loose wires of any page, so that the rest of the circuit can be read."""
 f=E.fromstring(s)
 for t in D.page_table(f):
  r=t['root']
  if r is None:continue
  ends=D.index(r)[1];bad=[o for o in r if loose(o,ends)]
  if bad:
   for o in bad:r.remove(o)
   D.replace_page(f,t['index'],r)
 return E.tostring(f,encoding='unicode')

class Page:
 """The drawing on one page. names: cell id -> name of a box; boxes, arrows: cell id -> entry for the AI."""
 def __init__(s,r):
  s.cells={o.get('id'):o for o in r if D.cell_of(o) is not None};s.owners,s.ends,_=D.index(r);s.abs={};s.names={};s.boxes={};s.arrows={}
  from adapters import timing
  s.waves=timing.cells(r)  # parts of a timing chart: known by name, not things of the sketch
  s.spans=timing.spans(r);s.at=timing.at
  s.kids={}
  for k,o in s.cells.items():s.kids.setdefault(D.cell_of(o).get('parent'),[]).append(k)
  s.edges={k for k,o in s.cells.items() if D.cell_of(o).get('edge')=='1'}
  s.wires={k for k in s.edges if s.end(k,'source') in s.ends and s.end(k,'target') in s.ends}
  used={**dict.fromkeys(s.owners.values()),**dict.fromkeys(s.ends.values())};notes=[]
  for k,o in s.cells.items():
   if D.cell_of(o).get('vertex')!='1' or s.rtl(k):continue
   up=D.cell_of(o).get('parent');text=label(o);style=D.cell_of(o).get('style') or ''
   if up in s.edges and up not in s.wires:notes.append((up,text));continue
   if not text and style.split(';')[0]=='group' and k not in s.kids:continue
   line=' '.join(text.split('\n'));base=line if len(line)<=40 else line[:40]+'…'
   base=base or ('(group)' if style.split(';')[0]=='group' else '(no text)');n=base;j=2
   while n in used:n=f'{base} ({j})';j+=1
   used[n]=None;s.names[k]=n;e={'name':n}
   if text not in ('',n):e['text']=text
   if shape(style) not in (None,'group','rect','rectangle'):e['shape']=shape(style)
   e['at']=[round(v) for v in s.rect(k)]
   if up in s.wires:e['on']=s.ends[s.end(up,'source')]
   s.boxes[k]=e
  fsm={k for k,o in s.cells.items() if o.get('rtl_kind') in D.FSM_KINDS}  # transitions of a state machine are circuit, not sketch
  for k in s.edges-s.wires:
   if s.end(k,'source') not in fsm and s.end(k,'target') not in fsm:s.arrows[k]=None
  for k in s.cells:
   if k in s.arrows:s.arrows[k]=s.arrow(k,[t for u,t in notes if u==k and t])
  s.arrows={k:s.arrows[k] for k in s.cells if k in s.arrows}
  s.contents();s.beside()
 def end(s,k,which):return D.cell_of(s.cells[k]).get(which)
 def parent(s,k):return D.cell_of(s.cells[k]).get('parent')
 def rtl(s,k):
  """Part of a symbol, a port, a net name, a dot: not a thing of the sketch."""
  seen=set()
  while k in s.cells and k not in seen:
   if s.cells[k].get('rtl_kind') and k not in s.edges or k in s.owners or k in s.ends:return True
   if k in s.edges:return False
   seen.add(k);k=s.parent(k)
  return False
 def rect(s,k):
  """Position on the page: x, y, width, height."""
  if k in s.abs:return s.abs[k]
  s.abs[k]=(0.0,0.0,0.0,0.0)  # also ends a loop of parents
  g=D.cell_of(s.cells[k]).find('mxGeometry');up=s.parent(k);px,py,pw,ph=s.rect(up) if up in s.cells else (0.0,0.0,0.0,0.0)
  if g is None or k in s.edges:s.abs[k]=(px,py,0.0,0.0);return s.abs[k]
  x,y=number(g,'x'),number(g,'y')
  if g.get('relative')=='1':
   q=next((q for q in g.findall('mxPoint') if q.get('as')=='offset'),None);x=x*pw+(number(q,'x') if q is not None else 0);y=y*ph+(number(q,'y') if q is not None else 0)
  s.abs[k]=(px+x,py+y,number(g,'width'),number(g,'height'));return s.abs[k]
 def name(s,k):
  """What an arrow that ends at cell k points to: a box, part, pin or port; a wire stands for its driver."""
  seen=set()
  while k in s.cells and k not in seen:
   if k in s.names:return s.names[k]
   if k in s.waves:return s.waves[k]
   if k in s.ends:return s.ends[k]
   if k in s.owners:return s.owners[k]
   if k in s.wires:return s.ends[s.end(k,'source')]
   seen.add(k);k=s.parent(k)
  return None
 def around(s,x,y,w,h,limit,own=None,texts=True):
  """(gap, area, name) of each box, part, port or pin within `limit`, nearest first, the smaller first if as near."""
  out=[]
  for k in [*s.names,*s.owners,*s.ends,*s.waves]:
   if k==own or not texts and s.boxes.get(k,{}).get('shape')=='text':continue
   a,b,c,d=s.rect(k);gap=math.hypot(max(a-x-w,x-a-c,0),max(b-y-h,y-b-d,0))
   if gap<=limit:out.append((gap,c*d,s.name(k)))
  return sorted(out)
 def closest(s,x,y,w,h,limit,own=None,texts=True):
  """Name of the nearest box, part, port or pin within `limit`, the smallest one if several are as near."""
  out=s.around(x,y,w,h,limit,own,texts);return out[0][2] if out else None
 def arrow(s,k,notes):
  c=D.cell_of(s.cells[k]);g=c.find('mxGeometry');up=s.parent(k);px,py=s.rect(up)[:2] if up in s.cells else (0.0,0.0);e={}
  for side,which in (('from','source'),('to','target')):
   e[side]=s.name(c.get(which));x=D.style_value(c,('exit' if which=='source' else 'entry')+'X')
   if c.get(which) in s.spans and x:  # fixed on a part of a timing chart: the position is what is meant
    try:e[side]=s.at(s.spans[c.get(which)],x)
    except ValueError:pass
   q=None if g is None else next((q for q in g.findall('mxPoint') if q.get('as')==which+'Point'),None)
   if e[side] is None and q is not None:
    n=s.closest(px+number(q,'x'),py+number(q,'y'),0,0,NEAR)
    if n:e[side+'_near']=n
  text='\n'.join(t for t in [label(s.cells[k]),*notes] if t)
  if text:e['text']=text
  style=c.get('style') or '';head=lambda w,d:(re.findall(r'(?:^|;)'+w+'=([^;]*)',style) or [d])[-1] not in ('none','')
  a,b=head('startArrow','none'),head('endArrow','classic')
  if a and not b:e={{'from':'to','to':'from','from_near':'to_near','to_near':'from_near'}.get(x,x):v for x,v in e.items()}
  elif a:e['heads']='both'
  elif not b:e['heads']='none'
  # On a timing chart the position of a loose line is its meaning (a span of time, a wave drawn by hand).
  if s.waves and g is not None and None in (e['from'],e['to']):
   ends={q.get('as'):q for q in g.findall('mxPoint')};pts=[ends.get('sourcePoint'),*(q for a in g.findall('Array') if a.get('as')=='points' for q in a),ends.get('targetPoint')]
   e['points']=[[round(px+number(q,'x')),round(py+number(q,'y'))] for q in pts if q is not None]
  return {x:e[x] for x in ('from','from_near','to','to_near','text','heads','points') if x in e}
 def contents(s):
  """Which box is drawn around what: draw.io's own containers, else the smallest box that encloses the thing."""
  frames=[k for k in s.names if s.boxes[k].get('shape')!='text' and 'on' not in s.boxes[k]];order={k:j for j,k in enumerate(s.cells)};s.inside={}
  for k in [*s.names,*s.owners,*[k for k,v in s.ends.items() if v.startswith('top.')],*s.waves]:
   if s.parent(k) in s.names:s.inside[k]=s.parent(k);continue
   x,y,w,h=s.rect(k);best=None
   for f in frames:
    a,b,c,d=s.rect(f)
    if f!=k and a<=x+1 and b<=y+1 and a+c>=x+w-1 and b+d>=y+h-1 and (c*d>w*h or c*d==w*h and order[f]<order[k]) and (best is None or c*d<best[0]):best=(c*d,f)
   if best:s.inside[k]=best[1]
  for k,f in s.inside.items():s.boxes[f].setdefault('contains',[]).append(s.name(k))
 def beside(s):
  """A text that nothing connects: what it stands next to, nearest first (a note between two boxes names both). Only a guess."""
  tied={n for a in s.arrows.values() for n in (a.get('from'),a.get('to'),a.get('from_near'),a.get('to_near'))}
  for k,e in s.boxes.items():
   if e.get('shape')=='text' and k not in s.inside and 'on' not in e and e['name'] not in tied:
    near=[];found=s.around(*s.rect(k),BESIDE,k,False)
    for gap,_,n in found:
     n=n.split('.')[0] if '.' in n and not n.startswith('top.') and n in s.ends.values() else n  # a pin: its part
     if gap<=found[0][0]+SAME and n not in near:near.append(n)
    if near:e['near']=near[:MANY]

def read(s,page):
 """{'boxes': [{name, text?, shape?, at, contains?, near?, on?}], 'arrows': [{from, to, text?, heads?, from_near?, to_near?, points?}]}
 of a page; None if there is nothing but circuit on it."""
 t=D.page_table(E.fromstring(s))[page]
 if t['root'] is None:return None
 p=Page(t['root']);return {'boxes':list(p.boxes.values()),'arrows':list(p.arrows.values())} if p.boxes or p.arrows else None

def selected(s,page_id,ids,at=None):
 """What the cells `ids`, selected on the page with id page_id, are: {page, parts, ports, pins, nets, boxes, arrows};
 None if nothing of the page is selected. A label or triangle stands for its part, a name or dot for its net, a group
 without text for what is in it. nets: {name, from, to}, where `to` has only the selected branches. boxes, arrows: as
 read() gives them, boxes by name. at: index of the page, for a file whose pages have no ids yet."""
 f=E.fromstring(finished(s));t=next((t for t in D.page_table(f) if t['id']==page_id or t['id'] is None and t['index']==at),None)
 if t is None or t['root'] is None:return None
 try:nets={n['driver']:n for n in D.load_root(t['root'],D.page_table(f))[0]['nets']}
 except ValueError:nets={}
 p=Page(D.page_table(E.fromstring(s))[t['index']]['root']);cells=p.cells;out={k:[] for k in ('parts','ports','pins','boxes','arrows')};found={}
 def put(l,x):
  if x not in out[l]:out[l].append(x)
 def wire(ep,to):found.setdefault(ep,[]).extend(to)
 def known(k,whole=False):
  o=cells[k]
  if k in p.owners:put('parts',p.owners[k])
  elif k in p.waves:out.setdefault('waves',[]);put('waves',p.waves[k])
  elif k in p.ends:ep=p.ends[k];put('ports',ep[4:]) if o.get('rtl_kind')=='port' else put('pins',ep)
  elif o.get('rtl_kind')=='junction' and o.get('rtl_net') in nets:wire(o.get('rtl_net'),nets[o.get('rtl_net')]['sinks'])
  elif k in p.wires:
   # The name on a wire means the net, not only the branch that carries the name.
   ep=p.ends[p.end(k,'source')];wire(ep,nets[ep]['sinks'] if whole and ep in nets else [p.ends[p.end(k,'target')]])
  elif k in p.arrows:put('arrows',p.arrows[k])
  elif k in p.names and not p.names[k].startswith('(group)'):put('boxes',p.names[k])
  else:return False
  return True
 def inside(k):
  for q in p.kids.get(k,[]):known(q) or inside(q)
 for k in dict.fromkeys(ids):
  if k not in cells or k in ('0','1'):continue
  up=k;hit=known(k);seen={k}
  while not hit and k not in p.names and p.parent(up) in cells and p.parent(up) not in seen:
   name=cells[up].get('rtl_kind')=='net_label';up=p.parent(up);seen.add(up);hit=known(up,name)
  if not hit:inside(k)
 if not found and not any(out.values()):return None
 return {'page':t['name'],'parts':out['parts'],'ports':out['ports'],'pins':out['pins'],'nets':[{'name':nets[d]['name'] if d in nets else None,'from':d,'to':list(dict.fromkeys(to))} for d,to in found.items()],'boxes':out['boxes'],'arrows':out['arrows'],**({'waves':out['waves']} if 'waves' in out else {})}
