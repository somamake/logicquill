"""Wire routing for 図面を整える: wires that draw.io's automatic routing (or a moved part) leaves on top of a part
or of another net are led around on the grid.

Only wires without waypoints, and wires this module routed before, are ever changed. The latter carry the
style key rtlRoute (draw.io keeps unknown keys and ignores them); once a person bends such a wire it no longer
matches its mark and is left alone. The result is ordinary draw.io waypoints.
"""
import heapq,xml.etree.ElementTree as E
from adapters import symbols
G=symbols.GRID
OUT={'R':(1,0),'L':(-1,0),'T':(0,-1),'B':(0,1)}
BEND,CROSS,TEXT,ALONG=4*G,25,15,3  # costs: a bend, crossing another net, running over a text; bonus per step along the own net

NEAR=600
LIMIT,WASTE=40000,150000  # grid points looked at before one wire is given up, and in all given-up wires of a run (Check must stay quick)

def _box(c):
 g=c.find('mxGeometry');x,y,w,h=[float(g.get(k,'0')) for k in ('x','y','width','height')];return x,y,x+w,y+h

def waypoints(c):
 g=c.find('mxGeometry');a=g.find("Array[@as='points']") if g is not None else None
 return [(float(p.get('x','0')),float(p.get('y','0'))) for p in a] if a is not None else []

def _set_waypoints(c,pts):
 g=c.find('mxGeometry')
 for a in g.findall("Array[@as='points']"):g.remove(a)
 if pts:
  a=E.SubElement(g,'Array',**{'as':'points'})
  for x,y in pts:E.SubElement(a,'mxPoint',x=str(x),y=str(y))

def _mark(tip,pts,end):return '|'.join(f'{x:g},{y:g}' for x,y in [tip,*pts,end])

def _routed_here(c,tip,end,mark):
 """None: the waypoints are not those written by route(), a person bent the wire. Else 'same' if both ends are
 where they were (possibly the whole drawing was moved, waypoints included), 'moved' if not."""
 try:old=[tuple(float(v) for v in p.split(',')) for p in mark.split('|')]
 except ValueError:return None
 now=waypoints(c);rel=lambda t,ps:[(round(x-t[0],2),round(y-t[1],2)) for x,y in ps]
 if not now or len(old)<3:return None
 if rel(tip,[*now,end])==rel(old[0],old[1:]):return 'same'
 return 'moved' if now==old[1:-1] else None

def _corners(p):
 """Path without repeated and collinear points."""
 out=[]
 for q in p:
  q=(round(q[0]),round(q[1]))
  if out and out[-1]==q:continue
  if len(out)>1 and (out[-2][0]==out[-1][0]==q[0] or out[-2][1]==out[-1][1]==q[1]):out[-1]=q
  else:out.append(q)
 return out

def _steps(p):
 for (x1,y1),(x2,y2) in zip(p,p[1:]):
  if x1!=x2 and y1!=y2:continue
  n=int(max(abs(x2-x1),abs(y2-y1))//G);dx=(x2>x1)-(x2<x1);dy=(y2>y1)-(y2<y1)
  for k in range(n):a=(x1+dx*G*k,y1+dy*G*k);b=(a[0]+dx*G,a[1]+dy*G);yield (min(a,b),max(a,b))

class Page:
 """Parts, pins and wires of one page as the router sees them."""
 def __init__(s,r):
  from adapters import drawio as D
  s.D=D;s.wasted=0;_,eps,objs=D.index(r);cells={o.get('id'):D.cell_of(o) for o in r if D.cell_of(o) is not None}
  s.parts={o.get('id'):_box(cells[o.get('id')]) for o in r if o.get('rtl_kind') in ('instance','port')}
  s.names={i:(n[4:] if n.startswith('top.') else n) for i,n in [*D.index(r)[0].items(),*((i,e) for i,e in eps.items() if e.startswith('top.'))]}
  s.tips={};s.side={};s.owner={}
  for ep,o in objs.items():
   t=D.drawn_tip(o)
   if t is None:continue
   c=D.cell_of(o);x1,y1,x2,y2=_box(c);own=o.get('id')
   if c.get('parent') in s.parts:own=c.get('parent');b=s.parts[own];x1+=b[0];x2+=b[0];y1+=b[1];y2+=b[1]
   s.tips[ep]=(x1+(x2-x1)*t[0],y1+(y2-y1)*t[1]);s.side[ep]=D.side_of(o);s.owner[ep]=own
  s.texts=[]
  for o in r:
   c=cells.get(o.get('id'))
   if o.get('rtl_kind') not in ('decor','domain_tag') or c.get('parent') not in s.parts or not D.label_of(o) or c.find('mxGeometry').get('relative')=='1':continue
   b=s.parts[c.get('parent')];x1,y1,x2,y2=_box(c);width=min(x2-x1,6*len(D.label_of(o)))
   s.texts.append((b[0]+x1,b[1]+y1,b[0]+x1+width,b[1]+y2))
  s.wires={o.get('id'):(o,c,ea,eb) for ea,ws in D.wires(r).items() for o,c,eb in ws if eb in s.tips and ea in s.tips and s.D.style_value(c,'edgeStyle')=='orthogonalEdgeStyle'}
  s.all={o.get('id'):ea for ea,ws in D.wires(r).items() for o,_,_ in ws}

 def problems(s,paths):
  """{wire id: set of reasons} for wires drawn over a part, over a foreign pin tip, or along another net."""
  bad={};lines={}
  for i,p in paths.items():
   if i not in s.all:continue
   net=s.all[i];w=s.wires.get(i);inside=set()
   if w:
    for ep in w[2:4]:
     b=s.parts[s.owner[ep]];t=s.tips[ep]
     if b[0]<t[0]<b[2] and b[1]<t[1]<b[3]:inside.add(s.owner[ep])  # a pin drawn inside its part
   for (x1,y1),(x2,y2) in zip(p,p[1:]):
    l,rr,t,b=min(x1,x2),max(x1,x2),min(y1,y2),max(y1,y2)
    if rr-l>1 and b-t>1:continue   # a slanted wire is the person's own choice
    for k,q in s.parts.items():
     if k not in inside and l<q[2]-1 and rr>q[0]+1 and t<q[3]-1 and b>q[1]+1:bad.setdefault(i,set()).add('部品 '+s.names[k]+' の上')
    for ep,(x,y) in s.tips.items():
     if w and ep not in w[2:4] and ep!=net and l-1<=x<=rr+1 and t-1<=y<=b+1:bad.setdefault(i,set()).add('ピン '+ep+' に接触')
    if rr-l>1:lines.setdefault(('h',round(y1)),[]).append((l,rr,i,net))
    elif b-t>1:lines.setdefault(('v',round(x1)),[]).append((t,b,i,net))
  for run in lines.values():
   run.sort()
   for k,(a,b,i,n) in enumerate(run):
    for a2,b2,i2,n2 in run[k+1:]:
     if a2>=b-2:break
     if n!=n2 and min(b,b2)-a2>2:bad.setdefault(i,set()).add(n2+' の線と重なり');bad.setdefault(i2,set()).add(n+' の線と重なり')
  return bad

 def search(s,ea,eb,blocked,texts,use,at,limits):
  a,b=s.tips[ea],s.tips[eb]
  if s.wasted>=WASTE or any(v%G for v in a+b) or s.side[ea] is None or s.side[eb] is None:return None
  a=(int(a[0]),int(a[1]));b=(int(b[0]),int(b[1]));first=OUT[s.side[ea]];last=tuple(-v for v in OUT[s.side[eb]])
  foreign={t for e,t in s.tips.items() if e not in (ea,eb)};x0,y0,x1,y1=limits;none=frozenset()
  def closed(q,z):
   if not (x0<=z[0]<=x1 and y0<=z[1]<=y1) or z in foreign or z in blocked and z!=a and z!=b:return True
   nets=use.get((min(q,z),max(q,z)),none);return bool(nets) and (len(nets)>1 or ea not in nets)
  # Often the sink is walled in by other wires: look around it first, which is quick.
  z=(b[0]-last[0]*G,b[1]-last[1]*G)
  if closed(b,z):return None
  seen={b,z};todo=[z]
  while todo and len(seen)<NEAR:
   q=todo.pop(0)
   for e in OUT.values():
    z=(q[0]+e[0]*G,q[1]+e[1]*G)
    if z not in seen and not closed(q,z):seen.add(z);todo.append(z)
  if not todo and a not in seen:return None
  heap=[(0,0,a,first)];best={(a,first):0};prev={};left=LIMIT
  while heap and left:
   left-=1
   _,cost,q,d=heapq.heappop(heap)
   if best[q,d]<cost:continue
   if q==b:
    path=[(q,d)]
    while path[-1] in prev:path.append(prev[path[-1]])
    return _corners([p for p,_ in path][::-1])
   for e in OUT.values():
    if e==(-d[0],-d[1]) or (q==a and e!=first):continue
    z=(q[0]+e[0]*G,q[1]+e[1]*G)
    if z==b and e!=last or closed(q,z):continue
    nets=use.get((min(q,z),max(q,z)),none)
    k=cost+G+(BEND if e!=d else 0)-(ALONG if nets else 0)+(TEXT if z in texts else 0);others=at.get(z,none)
    if others and (len(others)>1 or ea not in others):
     if z==b:continue
     k+=CROSS
    if k<best.get((z,e),1e18):
     best[z,e]=k;prev[z,e]=(q,d);heapq.heappush(heap,(k+abs(z[0]-b[0])+abs(z[1]-b[1]),k,z,e))
  s.wasted+=LIMIT-left;return None

def _points(box,m):
 x1,y1,x2,y2=box
 for x in range(int(-(-(x1-m)//G))*G,int(x2+m)+1,G):
  for y in range(int(-(-(y1-m)//G))*G,int(y2+m)+1,G):yield (x,y)

def route(r,routes,new=None):
 """Lead the wires that need it around parts and other nets. routes: {wire id: points as draw.io draws them now};
 routes of re-routed wires are updated in place. Returns (changes, remaining problems).
 new: route exactly these wires (added, or on a part that changed) and leave all others alone."""
 page=Page(r);D=page.D;now={i:_corners(p) for i,p in routes.items() if i in page.all and p and i not in (new or ())};bad=page.problems(now);todo=set()
 if new is not None:todo={i for i in new if i in page.wires}
 for i,(o,c,ea,eb) in page.wires.items():
  if i not in now or new is not None:continue
  mark=D.style_value(c,'rtlRoute')
  state=mark and _routed_here(c,page.tips[ea],page.tips[eb],mark)
  if state=='moved' or i in bad and (state or not waypoints(c)):todo.add(i)
 changes=[]
 if todo:
  blocked=set()
  for b in page.parts.values():
   # Gates and ports contain their pin tips; blocks have stubs outside, which need a free strip.
   holds=any(b[0]<=x<=b[2] and b[1]<=y<=b[3] for x,y in page.tips.values());blocked.update(_points(b,0 if holds else G))
  texts={p for b in page.texts for p in _points(b,0)};use={};at={}
  def occupy(net,p):
   for u in _steps(p):
    use.setdefault(u,set()).add(net)
    for q in u:at.setdefault(q,set()).add(net)
  for i,p in now.items():
   if i not in todo:occupy(page.all[i],p)
  xs=[v for b in page.parts.values() for v in (b[0],b[2])];ys=[v for b in page.parts.values() for v in (b[1],b[3])]
  limits=(min(xs)-10*G,min(ys)-6*G,max(xs)+10*G,max(ys)+12*G)
  length=lambda i:sum(abs(p-q) for p,q in zip(page.tips[page.wires[i][2]],page.tips[page.wires[i][3]]))
  for i in sorted(todo,key=lambda i:(length(i),i)):
   o,c,ea,eb=page.wires[i];p=page.search(ea,eb,blocked,texts,use,at,limits)
   if p is None:
    if i in now:occupy(ea,now[i])
    continue
   occupy(ea,p)
   if not waypoints(c) and p==now.get(i):continue   # draw.io already draws it this way
   pts=p[1:-1]
   if pts==waypoints(c):now[i]=p;routes[i]=[list(q) for q in p];continue
   _set_waypoints(c,pts);D.set_style(c,{'rtlRoute':_mark(page.tips[ea],pts,page.tips[eb]) if pts else None})
   now[i]=p;routes[i]=[list(q) for q in p];changes.append(f'net {ea}: wire to {eb} led around parts and other wires')
 left=page.problems(now)
 return changes,[f'{page.all[i]} の線: '+'、'.join(sorted(left[i])) for i in now if i in left]
