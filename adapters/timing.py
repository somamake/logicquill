"""Reads a timing chart page: a box whose first line is "timing", signal names at the left, and the parts of the palette
(High, Low, value, open) to their right. Everything else on the page is free drawing (adapters/sketch.py)."""
import re,xml.etree.ElementTree as E
from adapters import drawio as D
from adapters.sketch import label
from core import timing
UNIT=40    # width of one grid unit in draw.io units (draw.io's thicker grid lines)
REACH=20   # a part belongs to the signal name at its height, at most this far above or below
VALUES={'wave_high':1,'wave_low':0,'wave_any':None}

def page_root(s,page):
 f=E.fromstring(s);return f.find('root') if f.tag=='mxGraphModel' else D.page_root(f.findall('diagram')[D.page_index(f,page)])

def rows_of(r,x0=None):
 """(rows for core.timing with the cell of each segment as a fifth item, x of position 0, errors). x0: if it is known already."""
 cells={o.get('id'):o for o in r};names=[];parts=[];errors=[]
 for o in r:
  k=o.get('rtl_kind')
  if k not in D.TIMING_KINDS or k=='timing' or D.cell_of(o) is None:continue
  x,y,w,h=D.absolute_rect(cells,o.get('id'));text=' '.join(label(o).split('\n'));(names if k=='wave_name' else parts).append((o.get('id'),k,text,x,y+h/2,w))
 x0=min((p[3] for p in parts),default=0) if x0 is None else x0;rows={n[0]:{'name':n[2],'y':n[4],'segments':[],'cell':n[0]} for n in names}
 for i,k,text,x,y,w in parts:
  a,b=(x-x0)/UNIT,(x+w-x0)/UNIT;near=min(rows.values(),key=lambda n:abs(n['y']-y),default=None)
  if near is None or abs(near['y']-y)>REACH:errors.append(f'位置 {timing.position(a)} の波形（上から {round(y)}px）の左に、信号名がありません');continue
  if k=='wave_value' and not text:errors.append(f'{near["name"]}: 位置 {timing.position(a)} の値が空です')
  near['segments'].append((a,b,text if k=='wave_value' else VALUES[k],'' if k=='wave_value' else text,i))
 if any(not n['name'] for n in rows.values()):errors.append('空の信号名があります')
 return sorted(rows.values(),key=lambda n:n['y']),x0,errors

def cells(r):
 """{cell id: what it is called} of the parts of a chart: a name "req", a segment "req@2" (signal and position), the box "timing"."""
 if not D.is_chart(r):return {}
 out={o.get('id'):'timing' for o in r if o.get('rtl_kind')=='timing'}
 for n in rows_of(r)[0]:
  out[n['cell']]=n['name'];out.update({i:f'{n["name"]}@{timing.position(a)}' for a,_,_,_,i in n['segments']})
 return out

def spans(r):
 """{cell id: (signal, from, to)} of the parts of the rows."""
 return {i:(n['name'],a,b) for n in rows_of(r)[0] for a,b,_,_,i in n['segments']} if D.is_chart(r) else {}

def at(span,style_x):
 """What an arrow end fixed at the fraction style_x of a part's width is called: signal and position."""
 return f'{span[0]}@{timing.position(span[1]+float(style_x)*(span[2]-span[1]))}'

def grid_of(line):
 m=re.fullmatch(r'(\d+(?:\.\d+)?)\s*(\S+)',line.strip());return f'{m[1]} {m[2]}' if m and float(m[1])>0 else None

def read(s,page):
 """The chart of a page, or None: {'grid', 'end', 'signals', 'ends'?, 'scale', 'errors', 'warnings'}."""
 r=page_root(s,page)
 if not D.is_chart(r):return None
 rows,x0,errors=rows_of(r);boxes=[label(o).split('\n') for o in r if o.get('rtl_kind')=='timing'];grid=None;warnings=[]
 if len(boxes)>1:errors.append('見出しの箱が 2 つ以上あります。1 ページに 1 つのチャートを描きます')
 if boxes[0][0]!='timing':errors.append('見出しの箱の 1 行目は timing にしてください')
 for line in boxes[0][1:]:
  m=re.fullmatch(r'grid\s*=(.*)',line)
  if m and grid_of(m[1]):grid=grid_of(m[1])
  else:errors.append(f'見出しの箱の「{line}」を読めません（例: grid = 1 cycle、grid = 5 ns）')
 if any(o.get('rtl_kind') in ('port','instance','function','net',*D.FSM_KINDS) for o in r):errors.append('タイミングチャートのページに、回路の部品は置けません。別のページに描いてください')
 signals,end,ends,e,w=timing.chart([{'name':n['name'],'segments':[g[:4] for g in n['segments']]} for n in rows if n['name']])
 return {'grid':grid,'end':end,'signals':signals,**({'ends':ends} if ends else {}),'scale':{'x0':round(x0),'px_per_grid':UNIT},'errors':errors+e,'warnings':warnings+w}

def lines(r,only=None):
 """Give each High a vertical line only where the level changes, not where its row begins or ends (a reset that is high from the
 start) nor beside another High. only: names of rows. Returns what was changed."""
 by={o.get('id'):o for o in r};changes=[]
 for n in rows_of(r)[0]:
  if only is not None and n['name'] not in only:continue
  g=sorted(n['segments'],key=lambda v:(v[0],v[1]))
  for k,(a,b,v,_,i) in enumerate(g):
   if v!=1:continue
   line=lambda q:'0' if not 0<=q<len(g) or g[q][2]==1 else '1'
   if D.set_style(D.cell_of(by[i]),{'left':line(k-1),'right':line(k+1)}):changes.append(f'{n["name"]}: 位置 {timing.position(a)} の High の縦線を、変化のある所だけにする')
 return changes

def heights(r):
 """Parts as high as the palette gave them up to v1.17.0 (24): the lines at the bottom lay between the grid lines."""
 old=[g for o in r if o.get('rtl_kind') in D.TIMING_KINDS and o.get('rtl_kind')!='timing' and D.cell_of(o) is not None and (g:=D.cell_of(o).find('mxGeometry')) is not None and g.get('height')=='24']
 for g in old:g.set('height',str(D.WAVE_HEIGHT))
 return [f'波形の部品 {len(old)} 個の高さを 24 から {D.WAVE_HEIGHT} にして、下の線を方眼に合わせる'] if old else []

def tidy(s,page):
 """図面を整える on a chart: see lines() and heights(). Same answer as drawio.tidy."""
 f=E.fromstring(s);r=page_root(s,page);changes=heights(r)+lines(r)
 return {'text':D.replace_page(f,D.page_index(f,page) if f.tag=='mxfile' else page,r) if changes else s,'count':len(changes),'changes':changes,'junctions':True,'unclear':[]}

def check(s,page):
 """What drawio.check gives for a circuit, for a timing chart page (None: the page is none)."""
 c=read(s,page)
 return c and {'errors':c.pop('errors'),'warnings':c.pop('warnings')+['要整理: '+t for t in tidy(s,page)['changes']],'clock_domains':{},'resets':{},'implicit':[],'junctions':True,'timing':c}

def stray(s,page):
 """Parts of a chart on a page without the box of a chart: they are not read."""
 r=page_root(s,page)
 return [] if D.is_chart(r) or not any(o.get('rtl_kind') in D.TIMING_KINDS for o in r) else ['タイミングチャートの部品があります。チャートとして読むには、パレットの「タイミングチャート」（見出しの箱）を置いた、別のページに描いてください']
