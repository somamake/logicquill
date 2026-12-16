"""Expected values of a scenario: {"expect": {"hit": [0, 0, null, 1]}} - one entry per cycle, null or a missing
entry is not checked.

A value is compared just before the active clock edge of its cycle: the inputs of the cycle have settled and
registers still hold what earlier cycles wrote. That is what the next register would capture."""

def check(d,scenario,cycles):
 """Validated expectations: ([(signal, cycle, value)], [names that the drawing does not have]); None without
 "expect". ValueError with the reason if the values cannot be meant. Unknown names do not stop the simulation
 (a sample's scenario stays while another circuit is drawn), but they are reported, never silently skipped."""
 exp=scenario.get('expect')
 if exp is None:return None
 if not isinstance(exp,dict):raise ValueError('expect は {"信号名": [サイクルごとの値]} の形で書いてください')
 known={p['name'] for p in d['ports']}|{n['name'] for n in d['nets']};unknown=[];width={p['name']:p['width'] for p in d['ports']};out=[]
 for n,vals in exp.items():
  if n not in known:unknown.append(n);continue
  if not isinstance(vals,list):raise ValueError(f'expect の {n} は、サイクルごとの値のリストにしてください')
  if len(vals)>cycles:raise ValueError(f'expect の {n} は {len(vals)} 個ありますが、シミュレーションは {cycles} サイクルです')
  for c,v in enumerate(vals):
   if v is None:continue
   if type(v)!=int or v<0 or n in width and v>=2**width[n]:raise ValueError(f'expect の {n}（サイクル {c}）の値 {v!r} は使えません'+(f'（{width[n]} ビット）' if n in width else ''))
   out.append((n,c,v))
 return out,unknown

def _before(events,t):
 v=None
 for a,b in events:
  if a>=t:break
  v=b
 return v

def judge(wanted,waves,period,timescale_ps):
 """{'checked': n, 'failures': [{signal, cycle, time, expected, got}], 'unknown': [names]}; time in ns, got is null for x / z."""
 wanted,unknown=wanted;by={w['name']:w for w in waves if w['group'] in ('port','net','alias')};bad=[]
 for n,c,want in wanted:
  t=c*period+period/2;v=_before(by[n]['events'],t*1000/timescale_ps);got=int(v,2) if v and set(v)<={'0','1'} else None
  if got!=want:bad.append({'signal':n,'cycle':c,'time':t,'expected':want,'got':got})
 return {'checked':len(wanted),'failures':sorted(bad,key=lambda f:(f['cycle'],f['signal'])),'unknown':unknown}
