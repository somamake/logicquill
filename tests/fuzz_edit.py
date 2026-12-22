"""Random operation lists on the samples: shared by tests/test_v130.py (a few) and by hand (many):
python3 tests/fuzz_edit.py [count] [seed]"""
import json,random,sys
from pathlib import Path
ROOT=Path(__file__).parents[1];sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from adapters import drawio as D,edit
from test_v120 import straight

def samples():
 out={}
 for f in sorted((ROOT/'examples').glob('*')):
  if f.suffix in ('.json','.drawio'):s=f.read_text(encoding='utf-8');out[f.stem]=D.export(json.loads(s)) if f.suffix=='.json' else s
 return out

def random_ops(rnd,s,count):
 """A list of valid operations: each candidate is tried on the netlist and kept if it means something."""
 lib,_=edit.parts_for(s,0);n=edit.netlist(D.load(s,0),lib);ops=[];mods=[m for m in lib]
 def candidate(k):
  parts,ports,drv=n['parts'],n['ports'],n['driver'];kind=rnd.choice(['add','add','add_port','connect','connect','connect','connect','disconnect','set','replace','rename','remove','name_net','set_port'])
  some=lambda v:rnd.choice(sorted(v)) if v else 'none';pins=lambda out:[f'{i}.{p["name"]}' for i,q in parts.items() for p in lib[q['module']]['ports'] if (p['direction']=='output')==out]+['top.'+p for p,q in ports.items() if (q['direction']=='input')==out]
  if kind=='add':return {'op':'add','name':f'n{k}','module':rnd.choice(mods)}
  if kind=='add_port':return {'op':'add_port','name':f'p{k}','direction':rnd.choice(['input','output']),'width':rnd.choice([1,1,4])}
  if kind=='connect':return {'op':'connect','from':some(pins(True)),'to':[some([p for p in pins(False) if p not in drv])]}
  if kind=='disconnect':return {'op':'disconnect','to':some(drv)}
  if kind=='set':i=some(parts);ps=lib[parts[i]['module']]['parameters'] if i in parts else {};return {'op':'set','name':i,'parameters':{some(ps):rnd.choice([1,2,4])}}
  if kind=='replace':return {'op':'replace','name':some(parts),'module':rnd.choice(mods)}
  if kind=='rename':a=rnd.random()<.5;return {'op':'rename','name':'top.'+some(ports) if a else some(parts),'to':f'r{k}'}
  if kind=='remove':return {'op':'remove','name':'top.'+some(ports) if rnd.random()<.3 else some(parts)}
  if kind=='name_net':return {'op':'name_net','from':some(set(drv.values())),'name':f'w{k}'}
  return {'op':'set_port','name':some(ports),'width':rnd.choice([1,2,8])}
 for k in range(200):
  if len(ops)==count:break
  o=candidate(k);trial=json.loads(json.dumps(n))
  try:edit.checked([o]);edit.on_netlist(trial,[o],lib)
  except edit.OpError:continue
  n=trial;ops.append(o)
 return ops

def run(rnd,name,s,rounds):
 """edit.apply checks the logic and the layout itself (RuntimeError); here also: repeated edits and 図面を整える keep the circuit."""
 for k in range(rounds):
  ops=random_ops(rnd,s,rnd.randint(1,6))
  try:x=edit.apply(s,ops,0,straight(s))
  except Exception as e:raise AssertionError(f'{name} round {k}: {type(e).__name__} {e}\n{json.dumps(ops)}') from e
  t=x['text'];net=lambda q:edit.netlist(D.load(q,0),edit.parts_for(q,0)[0]);once=D.tidy(t,0,straight(t))['text']
  if net(once)!=net(t):raise AssertionError(f'{name} round {k}: tidy changed the circuit\n{json.dumps(ops)}')
  twice=D.tidy(once,0,straight(once))['changes']
  if [c for c in twice if 'led around' not in c and 'junction' not in c]:raise AssertionError(f'{name} round {k}: not tidy {twice[:3]}\n{json.dumps(ops)}')
  s=t if rnd.random()<.5 else once

if __name__=='__main__':
 n=int(sys.argv[1]) if len(sys.argv)>1 else 20;seed=int(sys.argv[2]) if len(sys.argv)>2 else 0;bad=0
 for i in range(seed,seed+n):
  for name,s in samples().items():
   try:run(random.Random(f'{i}{name}'),name,s,5)
   except AssertionError as e:bad+=1;print(e)
   if bad>5:sys.exit(1)
 print('done,',bad,'failures')
