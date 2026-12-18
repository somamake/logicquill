"""Combinational loops: a path from a part's output back to itself through wires and parts without a flip-flop.

Which outputs of a part follow which inputs without a clock edge ("comb paths"):
- component.json 'comb': {"output": ["input", ...]} says it exactly ([] = registered);
- else a part with a clock input is taken as registered (true for every standard component), and a part
  without one as combinational from every input to every output;
- a page module is worked out from its own drawing, so loops through several pages are found as well.
Knows nothing about draw.io."""

def paths(meta):
 """{output: set of inputs} of a component description."""
 if 'comb' in meta:return {o:set(v) for o,v in meta['comb'].items()}
 ports=meta.get('ports',[]);ins={p['name'] for p in ports if p['direction']=='input' and p.get('role') not in ('clock','reset')}
 clocked=any(p['direction']=='input' and p.get('role')=='clock' for p in ports)
 return {p['name']:set() if clocked else set(ins) for p in ports if p['direction']=='output'}

def graph(d,lib):
 """endpoint -> endpoints it drives at once: along nets (driver -> sinks) and through parts (input -> output)."""
 g={}
 for n in d.get('nets',[]):
  for s in n.get('sinks',[]):g.setdefault(n['driver'],[]).append(s)
 for i in d.get('instances',[]):
  m=lib.get(i['module'])
  if not m:continue
  for o,ins in sorted(paths(m).items()):
   for a in sorted(ins):g.setdefault(i['name']+'.'+a,[]).append(i['name']+'.'+o)
 return g

def components(g):
 """Strongly connected parts of graph g that contain a loop, each as a sorted list (iterative Tarjan)."""
 index={};low={};stack=[];on=set();out=[];k=0
 nodes=sorted(set(g)|{b for v in g.values() for b in v})
 for root in nodes:
  if root in index:continue
  work=[(root,iter(g.get(root,[])))];index[root]=low[root]=k;k+=1;stack.append(root);on.add(root)
  while work:
   v,it=work[-1];nxt=next(it,None)
   if nxt is not None:
    if nxt not in index:index[nxt]=low[nxt]=k;k+=1;stack.append(nxt);on.add(nxt);work.append((nxt,iter(g.get(nxt,[]))))
    elif nxt in on:low[v]=min(low[v],index[nxt])
    continue
   work.pop()
   if work:low[work[-1][0]]=min(low[work[-1][0]],low[v])
   if low[v]==index[v]:
    c=[]
    while True:
     w=stack.pop();on.discard(w);c.append(w)
     if w==v:break
    if len(c)>1 or v in g.get(v,[]):out.append(sorted(c))
 return out

def cycle(g,part,start):
 """One loop inside a strongly connected part, from `start` back to it: the shortest way (breadth first)."""
 inside=set(part)
 if start in g.get(start,[]):return [start,start]
 prev={};todo=[]
 for w in g.get(start,[]):
  if w in inside and w not in prev:prev[w]=start;todo.append(w)
 while todo:
  v=todo.pop(0)
  for w in g.get(v,[]):
   if w==start:
    path=[v]
    while path[-1]!=start:path.append(prev[path[-1]])
    return path[::-1]+[start]
   if w in inside and w not in prev:prev[w]=v;todo.append(w)
 raise AssertionError('not a loop: '+', '.join(part))

def find(d,lib):
 """Loops of one design (top or a page module): ['u1.y -> u2.a -> u2.y -> u1.a -> u1.y', ...]."""
 g=graph(d,lib);out=[];starts={n['driver'] for n in d.get('nets',[])}
 for part in components(g):
  drivers=[x for x in part if x in starts]  # begin at an output that drives a wire: reads like the drawing
  out.append(' -> '.join(cycle(g,part,(drivers or part)[0])))
 return out

def summary(d,lib):
 """Comb paths of a page module from its drawing: {output port: set of input ports}."""
 g=graph(d,lib);out={}
 for p in d.get('ports',[]):
  if p['direction']!='input' or p.get('role') in ('clock','reset'):continue
  seen={'top.'+p['name']};todo=['top.'+p['name']]
  while todo:
   for w in g.get(todo.pop(),[]):
    if w not in seen:seen.add(w);todo.append(w)
  for q in d.get('ports',[]):
   if q['direction']=='output' and 'top.'+q['name'] in seen:out.setdefault(q['name'],set()).add(p['name'])
 return {q['name']:out.get(q['name'],set()) for q in d.get('ports',[]) if q['direction']=='output'}
