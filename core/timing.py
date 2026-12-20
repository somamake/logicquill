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

def change(segments,a,b,pieces):
 """The parts of one row after [a, b] has become `pieces` [(from, to, value)], everything else as it was.
 segments: [(from, to, value, text, key)]. Returns (parts, moved): parts as [(from, to, value, text, key or None)], where an old
 part keeps its key if something of it is left or it is drawn again; moved: {(key, 0 or 1): position} where the start (0) or the
 end (1) of each old part is now: the same position while the signal still changes there, else where the change went."""
 items=[];gone=[]  # [from, to, value, text, key, keys of the old parts that start here, that end here]
 for p,q,v,t,k in segments:
  if q<=a or p>=b:items.append([p,q,v,t,k,[k],[k]]);continue
  left,right=p<a,q>b
  if left:items.append([p,a,v,t,k,[k],[] if right else [k]])
  if right:items.append([b,q,v,'' if left and not isinstance(v,str) else t,None if left else k,[] if left else [k],[k]])
  if not left and not right:gone.append((p,q,v,t,k))
 for p,q,v in pieces:
  same=[g for g in gone if p<=g[0] and g[1]<=q and (isinstance(v,str) and isinstance(g[2],str) or v==g[2] and type(v)==type(g[2]))]
  old=same[0] if len(same)==1 else None
  items.append([p,q,v,old[3] if old and not isinstance(v,str) else '',old[4] if old else None,[old[4]] if old else [],[old[4]] if old else []])
 out=[]
 for i in sorted(items,key=lambda i:(i[0],i[1])):
  o=out[-1] if out else None
  if o and o[1]==i[0] and a<=i[0]<=b and o[2]==i[2] and not isinstance(i[2],str) and not o[3] and not i[3]:
   o[1]=i[1];o[5]=o[5] or ([] if o[4] else i[5]);o[6]=i[6] or ([] if i[4] else o[6]);o[4]=o[4] or i[4]
  else:out.append(i)
 at={p for i in out for p in i[:2]};moved={(k,0):p for p,q,_,_,k in segments}|{(k,1):q for p,q,_,_,k in segments}
 now={(k,0):i[0] for i in out for k in i[5]}|{(k,1):i[1] for i in out for k in i[6]}
 return [tuple(i[:5]) for i in out],{e:p if p in at else now.get(e,p) for e,p in moved.items()}

def clock(a,b,period):
 """[a, b] as a clock: high for the first half of each period."""
 out=[];k=0
 while a+k*period/2<b:out.append((position(a+k*period/2),position(min(b,a+(k+1)*period/2)),1-k%2));k+=1
 return out
