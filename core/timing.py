"""Timing charts as a design document (docs/timing-chart-decisions.md): what each signal does over time. Not a circuit:
nothing is generated or simulated from it. Knows nothing about draw.io.

A row is {'name', 'segments': [(from, to, value, text)]} with positions in grid units; value is 0, 1, a text, or None
(left open by the design); text is what else is written on it."""
STEP=4  # positions are read in quarters of a grid unit

def position(v):
 """Grid position, with the small inaccuracy of a drawing taken away."""
 q=round(v*STEP)/STEP;return int(q) if q==int(q) else q

def chart(rows):
 """(signals, end, ends, errors, warnings). signals: {name: [[position, value] or [position, value, text], ...]}, a value holds until
 the next one; end: where the longest row ends; ends: {name: end} of the rows that stop earlier."""
 signals={};stop={};start={};errors=[];warnings=[]
 for row in rows:
  name=row['name']
  if name in signals:
   errors.append(f'{name}: 同じ名前の行が 2 つ以上あります');k=2
   while f'{name} ({k})' in signals:k+=1
   name=f'{name} ({k})'
  out=signals[name]=[];at=None
  for a,b,value,text in sorted(((position(a),position(b),v,t) for a,b,v,t in row['segments']),key=lambda s:s[:2]):
   if a==b:errors.append(f'{name}: 位置 {a} の区間が短すぎて読めません');continue
   if at is None:start[name]=a
   elif a<at:errors.append(f'{name}: 位置 {a}〜{min(at,b)} で区間が重なっています')
   elif a>at:errors.append(f'{name}: 位置 {at}〜{a} に何も描かれていません（値を決めないなら「未規定」を置きます）')
   # 0, 1 and "open" go on when drawn in pieces; two equal bus values side by side are two values.
   if not (out and at==a and not text and len(out[-1])==2 and out[-1][1]==value and not isinstance(value,str)):out.append([a,value,text] if text else [a,value])
   at=b if at is None else max(at,b)
  if at is None:warnings.append(f'{name}: 波形が描かれていません')
  else:stop[name]=at
 end=max(stop.values(),default=0);ends={n:e for n,e in stop.items() if e<end}
 warnings+=[f'{n}: 位置 {e} で終わっています（チャートの右端は {end}）' for n,e in ends.items()]
 warnings+=[f'{n}: 位置 {a} から始まっています（ほかの行は {min(start.values())} から）' for n,a in start.items() if a>min(start.values())]
 return signals,end,ends,errors,warnings
