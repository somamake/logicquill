"""Operations of a proposal on a timing chart page (docs/timing-chart-decisions.md, section 4): set_wave, add_arrow, and
rename, remove, set_text for signals and arrows. Called by edit.apply.

Only the parts of the given interval change; other parts, arrows, notes and frames stay as they are. An arrow follows the change
of level it is fixed to. The drawing is read back and compared with the same operations carried out on the rows (core/timing.py)."""
import copy,html,math,re,unicodedata,xml.etree.ElementTree as E
from adapters import drawio as D,sketch,timing as T
from core import timing
OPS=('set_wave','add_arrow');SIZE=1000  # grid units of a row, parts of a clock
PITCH,HEIGHT=40,D.WAVE_HEIGHT
ARROW='endArrow=classic;html=0;strokeColor=#000000;fontSize=11;labelBackgroundColor=#ffffff;'
SPAN='startSize=4;endSize=4;orthogonalLoop=1;'  # orthogonalLoop: a straight line also when both ends are on one part

def number(v):return type(v) in (int,float) and math.isfinite(v) and timing.position(v)==v
def form(o):
 """Why the fields of a set_wave or add_arrow cannot be right (None: they can)."""
 if o['op']=='set_wave':
  n=o['name'];a,b=o['from'],o['to']
  if not isinstance(n,str) or not n.strip() or '\n' in n or '->' in n or '@' in n:return 'name must be one line of text without "@" and "->"'
  if not number(a) or not number(b) or not 0<=a<b<=SIZE:return f'from and to are positions in grid units (multiples of 0.25, 0 <= from < to <= {SIZE})'
  if ('value' in o)==('clock' in o):return 'give either "value" or "clock"'
  if 'clock' in o:
   c=o['clock']
   if not number(c) or c<=0 or not number(c/2):return 'clock is the period in grid units (a multiple of 0.5)'
   if (b-a)/c*2>SIZE:return f'more than {SIZE} changes of the clock'
  else:
   v=o['value']
   if not (v is None or type(v)==int and v in (0,1) or isinstance(v,str) and v.strip() and '\n' not in v):return 'value must be 0, 1, one line of text, or null (left open)'
  return None
 for k in ('from','to'):
  v=o[k]
  if not (isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and number(v[1])):return f'{k} must be [signal, position]'
 if not isinstance(o.get('text',''),str) or type(o.get('both',False))!=bool:return 'text must be text, both true or false'
 return None

def words(t):return '\n'.join(x for x in (' '.join(l.split()) for l in t.split('\n')) if x)
def told(v):return '未規定' if v is None else str(v)
def wide(t):return max((sum(11 if unicodedata.east_asian_width(c) in 'WFA' else 6.5 for c in l) for l in t.split('\n')),default=0)

class Chart:
 def __init__(s,r):
  s.r=r;s.used={o.get('id') for o in r};s.changed=set();s.rows_changed=set()
  rows,x0,_=T.rows_of(r);s.x0=x0 if any(n['segments'] for n in rows) else max([s.rect(n['cell'])[0]+s.rect(n['cell'])[2] for n in rows],default=s.box()[0]+120)
 # --- the drawing ---
 def cells(s):return {o.get('id'):o for o in s.r}
 def rect(s,i):return D.absolute_rect(s.cells(),i)
 def box(s):return s.rect(next(o.get('id') for o in s.r if o.get('rtl_kind')=='timing'))
 def rows(s):return T.rows_of(s.r,s.x0)[0]
 def new_id(s,base):
  i=base;k=2
  while i in s.used:i=f'{base}_{k}';k+=1
  s.used.add(i);s.changed.add(i);return i
 def label(s,o,t):
  if D.style_value(D.cell_of(o),'html')=='1':t=html.escape(t,quote=False).replace('\n','<br>')
  o.set('label',t) if o.tag=='object' else o.set('value',t);s.changed.add(o.get('id'))
 def part(s,kind,text,like,x,y,w,h,base):
  """A new part of a chart at (x, y) on the page, in the group of the cell `like`, behind what is drawn on top of the chart."""
  i=s.new_id(base);by=s.cells();up=D.cell_of(by[like]).get('parent') or '1';px,py=D.absolute_rect(by,up)[:2]
  o,c=D.obj(s.r,i,text,D.WAVE_NAME_STYLE if kind=='wave_name' else D.WAVE_STYLES[kind],parent=up,rtl_kind=kind);D.geometry(c,x-px,y-py,w,h)
  s.r.remove(o);s.r.insert(max(k for k,q in enumerate(s.r) if q.get('rtl_kind') in D.TIMING_KINDS)+1,o);return i
 def widen(s,i,a=None,b=None):
  """Move the left end of a part to position a, the right end to b (None: stays)."""
  x,_,w,_=s.rect(i);g=D.cell_of(s.cells()[i]).find('mxGeometry');l=x if a is None else s.x0+a*T.UNIT;r=x+w if b is None else s.x0+b*T.UNIT
  g.set('x',D.num(float(g.get('x',0) or 0)+l-x));g.set('width',D.num(r-l));s.changed.add(i)
 def drop(s,ids):
  ids=set(ids)
  while True:
   more={o.get('id') for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('parent') in ids}-ids
   if not more:break
   ids|=more
  for o in list(s.r):
   if o.get('id') in ids:s.r.remove(o)
  s.changed|=ids
 def edges(s):return [o for o in s.r if D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1']
 def ends(s,o):
  """Ends and bends of an arrow on the page."""
  c=D.cell_of(o);g=c.find('mxGeometry');by=s.cells();px,py=D.absolute_rect(by,c.get('parent'))[:2];out=[]
  def free(q):return px+sketch.number(q,'x'),py+sketch.number(q,'y')
  for which,w in (('source','exit'),('target','entry')):
   if c.get(which) in by:
    x,y,m,h=s.rect(c.get(which));v=lambda k,d:float(D.style_value(c,w+k) or d)
    try:out.append((x+v('X',.5)*m+v('Dx',0),y+v('Y',.5)*h+v('Dy',0)))
    except ValueError:out.append((x+m/2,y+h/2))
   else:out+=[free(q) for q in (g.findall('mxPoint') if g is not None else []) if q.get('as')==which+'Point']
  return out+[free(q) for a in (g.findall('Array') if g is not None else []) for q in a]
 def occupied(s,rows=False):
  """Rectangles [left, top, right, bottom] of everything drawn besides the rows (and box): notes, frames, arrows and their texts."""
  out=[]
  for o in s.r:
   c=D.cell_of(o)
   if c is None or o.get('id') in ('0','1'):continue
   if c.get('edge')=='1':
    pts=s.ends(o)
    if not pts:continue
    xs,ys=zip(*pts);t=sketch.label(o);n=max(1,round(math.dist(pts[0],pts[min(1,len(pts)-1)])/10))
    # the line in short pieces: a sloping arrow does not fill the rectangle around it
    out+=[(x-1,y-1,x+1,y+1) for x,y in ((pts[0][0]+(pts[min(1,len(pts)-1)][0]-pts[0][0])*k/n,pts[0][1]+(pts[min(1,len(pts)-1)][1]-pts[0][1])*k/n) for k in range(n+1))] if len(pts)<3 else [(min(xs),min(ys),max(xs),max(ys))]
    if t:
     g=c.find('mxGeometry');q=next((q for q in g.findall('mxPoint') if q.get('as')=='offset'),None);m=[sum(v)/len(v) for v in (xs[:2],ys[:2])];x,y=m[0]+(sketch.number(q,'x') if q is not None else 0),m[1]+(sketch.number(q,'y') if q is not None else 0);w,h=wide(t)/2,7*len(t.split('\n'));out.append((x-w,y-h,x+w,y+h))
   elif c.get('vertex')=='1' and c.find('mxGeometry') is not None and c.find('mxGeometry').get('relative')!='1' and not (c.get('style') or '').startswith('group'):
    if o.get('rtl_kind') in D.TIMING_KINDS and not rows:continue
    x,y,w,h=s.rect(o.get('id'));out.append((x,y,x+w,y+h))
  return out
 def room(s,l,t,r,b,taken):return not any(l<q[2] and r>q[0] and t<q[3] and b>q[1] for q in taken)

 # --- signals ---
 def row(s,name):
  hits=[n for n in s.rows() if n['name']==words(name)]
  if len(hits)>1:raise ValueError(f'there are {len(hits)} rows {name}: ask the person to name them apart')
  return hits[0] if hits else None
 def known(s,name):
  n=s.row(name)
  if n is None:raise ValueError(f'no signal {name} (signals: {", ".join(x["name"] for x in s.rows()) or "none"})')
  return n
 def add_row(s,name,end):
  """Below the last row and as high as it, clear of notes and arrows."""
  rows=s.rows();h=HEIGHT
  if rows:x,_,w,h=s.rect(rows[-1]['cell']);y=rows[-1]['y']+PITCH;like=rows[-1]['cell']
  else:
   x,by,_,bh=s.box();w=s.x0-x;y=by+bh+40+HEIGHT/2;like=next(o.get('id') for o in s.r if o.get('rtl_kind')=='timing')
  taken=s.occupied();y=10*round((y-HEIGHT/2)/10)+HEIGHT/2 if not rows else y
  while not s.room(x,y-h/2,s.x0+end*T.UNIT,y+h/2,taken):y+=10
  s.part('wave_name',words(name),like,x,y-h/2,w,h,'signal_'+re.sub(r'\W','_',name));return s.row(name)
 def set_wave(s,o):
  name,a,b=words(o['name']),o['from'],o['to'];row=s.row(name);new=row is None
  if new:row=s.add_row(name,b)
  pieces=timing.clock(a,b,o['clock']) if 'clock' in o else [(a,b,words(o['value']) if isinstance(o['value'],str) else o['value'])]
  old={i:(timing.position(p),timing.position(q),v,t) for p,q,v,t,i in row['segments']};now,moved=timing.change([(*v,i) for i,v in old.items()],a,b,pieces)
  tied=s.tied(old);base=row['cell']
  # a new part stands level with the rest of its row
  if old:_,y,_,h=s.rect(next(iter(old)));base=next(iter(old))
  else:_,y,_,h=s.rect(base)
  for p,q,v,t,i in now:
   if i is None:s.part({0:'wave_low',1:'wave_high',None:'wave_any'}.get(v,'wave_value') if not isinstance(v,str) else 'wave_value',v if isinstance(v,str) else t,base,s.x0+p*T.UNIT,y,(q-p)*T.UNIT,h,'wave_'+re.sub(r'\W','_',name))
   else:
    if (p,q)!=old[i][:2]:s.widen(i,None if p==old[i][0] else p,None if q==old[i][1] else q)
    if isinstance(v,str) and v!=old[i][2]:s.label(s.cells()[i],v)
  s.drop(set(old)-{i for *_,i in now});s.rows_changed.add(name);s.retie(name,tied,old,moved)
  lost=[t for _,_,v,t in old.values() if t and t not in [x[3] for x in now]]
  return ([f'信号を追加: {name}'] if new else [])+[f'波形: {name} の {a}〜{b} を '+(f'周期 {o["clock"]} のクロック' if 'clock' in o else told(pieces[0][2]))+' に'+(f'（消える文字: {", ".join(lost)}）' if lost else '')]
 def tied(s,ids):
  """Arrow ends on these parts: [(arrow, 'source' | 'target', part, fraction of its width or None)]"""
  out=[]
  for o in s.edges():
   for which,w in (('source','exit'),('target','entry')):
    c=D.cell_of(o)
    if c.get(which) in ids:
     x=D.style_value(c,w+'X')
     try:out.append((o,which,c.get(which),None if x is None else float(x)))
     except ValueError:out.append((o,which,c.get(which),None))
  return out
 def part_at(s,segments,p):
  """The part of a row that an arrow at position p is fixed to: the one that starts there, else the one around it, else the one that ends there."""
  g=[(timing.position(a),timing.position(b),i) for a,b,_,_,i in segments]
  hit=next((x for x in g if x[0]==p),None) or next((x for x in g if x[0]<p<x[1]),None) or next((x for x in g if x[1]==p),None)
  return hit and (hit[2],(p-hit[0])/(hit[1]-hit[0]))
 def retie(s,name,tied,old,moved):
  """After a change of the row: arrows stay at the change of level they were fixed to, or at their position."""
  by=s.cells();g=s.row(name)['segments'];now={i:(timing.position(a),timing.position(b)) for a,b,_,_,i in g}
  for o,which,i,x in tied:
   a,b=old[i][:2]
   if x is None and i in by:continue  # tied to the part as a whole
   p=a if x is None else moved[i,0] if x==0 else moved[i,1] if x==1 else a+x*(b-a)
   if i in now and (now[i][int(x)]==p if x in (0,1) else x is not None and now[i]==(a,b)):continue
   hit=s.part_at(g,timing.position(p)) or min(((i,0.0 if timing.position(p)<now[i][0] else 1.0) for i in now),key=lambda v:abs(now[v[0]][int(v[1])]-p))
   c=D.cell_of(o);c.set(which,hit[0]);s.changed.add(o.get('id'))
   if x is not None:
    if x not in (0,1) and hit[0] in now and now[hit[0]][0]<p<now[hit[0]][1]:hit=(hit[0],(p-now[hit[0]][0])/(now[hit[0]][1]-now[hit[0]][0]))
    D.set_style(c,{('exit' if which=='source' else 'entry')+'X':f'{hit[1]:.6g}'})

 # --- arrows ---
 def arrows(s):
  """{cell id: what the arrow is in words (as read gives it)}"""
  return sketch.Page(s.r).arrows
 def arrow(s,name):
  m=re.match(r'^\s*(.+?)\s*->\s*(.+?)\s*(?:#(\d+))?\s*$',name);k=int(m[3] or 1) if m else 0
  hits=[i for i,e in s.arrows().items() if m and (e['from'],e['to'])==(m[1],m[2])]
  if not m or not 1<=k<=len(hits):raise ValueError(f'no arrow {name} (arrows: '+(', '.join(f'{e["from"]} -> {e["to"]}' for e in s.arrows().values() if e['from'] and e['to']) or 'none')+')')
  return hits[k-1]
 def add_arrow(s,o):
  ends=[];text=words(o.get('text',''));both=o.get('both',False)
  for k in ('from','to'):
   n=s.known(o[k][0]);hit=s.part_at(n['segments'],o[k][1])
   if not hit:raise ValueError(f'{k}: nothing is drawn at position {o[k][1]} of {n["name"]}')
   ends.append((n,*hit,s.x0+o[k][1]*T.UNIT,s.rect(hit[0])))
  (n,i,fx,x1,r1),(m,j,gx,x2,r2)=ends;offset=None
  if n['cell']==m['cell']:
   if x1==x2:raise ValueError('from and to are the same place')
   # along the row, just below it; if that is taken, below the chart
   taken=s.occupied(True);low=r1[1]+r1[3];last=max(s.rect(g[4])[1]+s.rect(g[4])[3] for q in s.rows() for g in q['segments']);l,r=min(x1,x2),max(x1,x2);inside=wide(text)+24<=r-l
   right=r if inside or not text else r+8+wide(text);h=7 if text else 4;y=low+8
   if not s.room(l+1,y-h,right-1,y+h,taken):
    y=last+8
    while not s.room(l+1,y-h,right-1,y+h,taken):y+=10
   style=(ARROW+'startArrow=classic;' if both else ARROW)+SPAN+f'exitX={fx:.6g};exitY=1;exitDx=0;exitDy={D.num(y-low)};exitPerimeter=0;entryX={gx:.6g};entryY=1;entryDx=0;entryDy={D.num(y-r2[1]-r2[3])};entryPerimeter=0;'
   if text and not inside:offset=(right-wide(text)/2-(l+r)/2,0)
  else:
   down=n['y']<m['y'];style=(ARROW+'startArrow=classic;' if both else ARROW)+f'exitX={fx:.6g};exitY={int(down)};exitDx=0;exitDy=0;exitPerimeter=0;entryX={gx:.6g};entryY={int(not down)};entryDx=0;entryDy=0;entryPerimeter=0;'
   if text:
    # the text goes into a gap between two rows, beside the line
    y1,y2=r1[1]+(r1[3] if down else 0),r2[1]+(0 if down else r2[3]);top,bottom=min(y1,y2),max(y1,y2);taken=s.occupied(True);w=wide(text);h=7*len(text.split('\n'))
    mids=sorted({g for q in s.rows() for g in (q['y']-PITCH/2,q['y']+PITCH/2) if top<=g<=bottom},key=lambda g:abs(g-y2)) or [(top+bottom)/2];spots=[]
    for g in mids:
     at=[x1+(x2-x1)*min(1,max(0,(v-y1)/(y2-y1))) if y2!=y1 else x1 for v in (g-h,g+h)]
     spots+=[(max(at)+8+w/2,g),(min(at)-8-w/2,g)]
    x,g=next((p for p in spots if s.room(p[0]-w/2,p[1]-h+1,p[0]+w/2,p[1]+h-1,taken)),spots[0]);offset=(x-(x1+x2)/2,g-(y1+y2)/2)
  q=E.SubElement(s.r,'mxCell',id=s.new_id('arrow'),value=text,style=style,edge='1',parent='1',source=i,target=j);g=E.SubElement(q,'mxGeometry',relative='1',**{'as':'geometry'})
  if offset:E.SubElement(g,'mxPoint',x=D.num(round(offset[0])),y=D.num(round(offset[1])),**{'as':'offset'})
  name=[f'{e[0]["name"]}@{timing.position(o[k][1])}' for e,k in zip(ends,('from','to'))]
  want={'from':name[0],'to':name[1],**({'text':text} if text else {}),**({'heads':'both'} if both else {})}
  if s.arrows().get(q.get('id'))!=want:raise RuntimeError('the arrow does not read back as asked; nothing was changed')
  return [('寸法' if both and n is not m and n['cell']==m['cell'] else '矢印')+f'を追加: {name[0]} {"↔" if both else "→"} {name[1]}'+(f'（{text}）' if text else '')]

 def apply(s,o):
  op=o['op'];x=o.get('name')
  if op=='set_wave':return s.set_wave(o)
  if op=='add_arrow':return s.add_arrow(o)
  if op=='rename':
   n=s.known(x);new=words(o['to'])
   if form({'op':'set_wave','name':o['to'],'from':0,'to':1,'value':0}):raise ValueError('"to" must be one line of text without "@" and "->"')
   if s.row(new):raise ValueError(f'there is already a signal {new}')
   s.label(s.cells()[n['cell']],new);s.rows_changed.discard(n['name']);s.rows_changed.add(new);return [f'名前を変更: {n["name"]} → {new}']
  if op=='remove' and '->' not in x:
   n=s.known(x);ids={n['cell'],*(g[4] for g in n['segments'])};gone=[e for e in s.edges() if {D.cell_of(e).get('source'),D.cell_of(e).get('target')}&ids]
   s.drop(ids|{e.get('id') for e in gone});return [f'信号を削除: {n["name"]}'+(f'（つながる矢印 {len(gone)} 本も）' if gone else '')]
  if op=='remove':s.drop([s.arrow(x)]);return [f'矢印を削除: {x}']
  if op=='set_text':
   i=s.arrow(x);by=s.cells();was=s.arrows()[i].get('text','');text=words(o['text'])
   # a text typed on the line in draw.io is a cell of its own
   kids=[q for q in s.r if D.cell_of(q) is not None and D.cell_of(q).get('parent')==i and D.cell_of(q).get('vertex')=='1'];keep=kids[0] if kids and text and not sketch.label(by[i]) else None
   s.drop(q.get('id') for q in kids if q is not keep);s.label(keep if keep is not None else by[i],text);s.changed.add(i)
   if s.arrows()[i].get('text','')!=text:raise RuntimeError('the text does not read back as asked; nothing was changed')
   return [f'矢印の文字を変更: {x}: {was or "（なし）"} → {text or "（なし）"}']
  raise ValueError('a timing chart takes only set_wave, add_arrow, rename, remove and set_text; circuits are drawn on pages of their own')

def on_rows(rows,o):
 """The same operation on {signal: parts}, without a drawing."""
 op=o['op'];x=words(o.get('name',''))
 if op=='set_wave':
  a,b=o['from'],o['to'];v=o.get('value');k=len(rows.get(x,[]))
  rows[x]=[(*g[:4],j) for j,g in enumerate(timing.change([(*g[:4],j) for j,g in enumerate(rows.get(x,[]))],a,b,timing.clock(a,b,o['clock']) if 'clock' in o else [(a,b,words(v) if isinstance(v,str) else v)])[0])]
 elif op=='rename':
  for n in list(rows):rows[words(o['to']) if n==x else n]=rows.pop(n)
 elif op=='remove' and '->' not in x:rows.pop(x)

def new_page(s,name,grid):
 """Document s with a page for a new chart: only its box."""
 g=T.grid_of(grid)
 if not g:raise ValueError(f'page {name!r}: grid must be a number and a unit, e.g. "1 cycle" or "5 ns"')
 s=D.add_page(s,name,chart=True);f=E.fromstring(s);k=len(f.findall('diagram'))-1;r=D.root(s,k)
 o,c=D.obj(r,'timing','timing\ngrid = '+g,D.TIMING_STYLE,rtl_kind='timing');D.geometry(c,40,20,160,40);return D.replace_page(f,k,r)

def apply(s,ops,page):
 """As edit.apply."""
 f=E.fromstring(s);r=D.root(s,page);before=copy.deepcopy(r);c=Chart(r);start=c.rows()
 rows={n['name']:[(timing.position(a),timing.position(b),v,t,k) for k,(a,b,v,t,_) in enumerate(n['segments'])] for n in start};double=len(rows)<len(start);was=c.arrows();lines=[]
 for k,o in enumerate(ops):
  try:lines+=c.apply(o)
  except ValueError as e:raise ValueError(f'operation {k} ({o["op"]}): {e}')
  on_rows(rows,o)
 first=min((g[0] for v in rows.values() for g in v),default=0)
 if first!=0:raise ValueError(f'no signal would begin at position 0 (the first one begins at {first}): positions are counted from the leftmost wave')
 T.lines(r,c.rows_changed)
 for i,e in c.arrows().items():
  if i in was and (was[i]['from'],was[i]['to'])!=(e['from'],e['to']) and not any(o['op']=='rename' for o in ops):lines.append(f'矢印の位置が変わる: {was[i]["from"]} → {was[i]["to"]} を {e["from"]} → {e["to"]} に')
 text=D.replace_page(f,page or 0,r);got=T.read(text,page);old=T.read(s,page)
 want=timing.chart([{'name':n,'segments':[g[:4] for g in v]} for n,v in rows.items()])
 if not double and (got['signals']!=want[0] or got['end']!=want[1]):raise RuntimeError('the drawing does not match the operations; nothing was changed')
 # What the operations do not mention is as it was (only the vertical lines of High may change in a changed row).
 now={o.get('id'):o for o in D.root(text,page)};parts={g[4] for n in c.rows() if n['name'] in c.rows_changed for g in n['segments']};plain=lambda o:E.tostring(o,encoding='unicode').strip()
 if any(o.get('id') not in c.changed|parts and (o.get('id') not in now or plain(now[o.get('id')])!=plain(o)) for o in before):raise RuntimeError('the edit would disturb the existing drawing; nothing was changed')
 return {'text':text,'lines':lines,'cells':sorted(i for i in c.changed if i in now),'nets':[]}
