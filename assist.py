"""What an AI can ask of the running tool (command: logicink.py, guide: docs/ai-guide.md): read the open drawing, try
operations on a copy, propose them. A proposal only reaches the person; the browser shows it (view) and the person
accepts or rejects it there. Nothing here writes a file or calls an AI."""
import hashlib,json
from pathlib import Path
from adapters import drawio,edit,verilog
from core import files,parts
from core.ir import library,part_dir
from core.live import Live
from simulation import expect
from simulation.run import run
LIVE=Live()
MAX_OPS=200

def check(text,page,routes=None):
 r=drawio.check(text,page,routes)
 try:r['errors']+=verilog.part_errors(drawio.load(text,page))
 except ValueError as e:r['errors'].append(str(e))
 return r

def page_of(text,name,default):
 """Index of the page called name; default when no name is given."""
 ps=drawio.pages(text)
 if name is None:return default
 found=[p['index'] for p in ps if p['name']==name]
 if len(found)!=1:raise ValueError(f'no page {name!r} (pages: {", ".join(p["name"] for p in ps)})')
 return found[0]

def scenario_of(text):
 try:v=json.loads(text)
 except (TypeError,ValueError) as e:return None,f'scenario is not valid JSON: {e}'
 return (v,None) if isinstance(v,dict) else (None,'scenario must be a JSON object')

def scenario_for(doc,page):
 """Scenario of a page of the live document: each page has its own."""
 return doc['scenario'] if page==doc['page'] else (doc.get('scenarios') or {}).get(str(page),'{"cycles":16,"period":10,"patterns":{}}')

def circuit(text,page):
 """The circuit of a page in the words of the operations, without coordinates."""
 d=drawio.load(text,page);lib,_=edit.parts_for(text,page);n=edit.netlist(d,lib)
 ports=[{'name':k,**{a:v for a,v in p.items() if v is not None}} for k,p in n['ports'].items()]
 made=[{'name':k,'module':p['module'],'parameters':p['parameters'],**{a:p[a] for a in ('clock','reset') if p[a]!='auto'}} for k,p in n['parts'].items()]
 return {'ports':ports,'parts':made,'nets':[{'name':x['name'],'from':x['driver'],'to':x['sinks']} for x in d['nets']]}

def table(r,scenario):
 """Values of ports and nets in each cycle, taken where expect compares them (just before the clock edge)."""
 cycles=int(scenario.get('cycles',16));out={}
 for w in r['waves']:
  if w['group'] not in ('port','net'):continue
  vals=[]
  for c in range(cycles):
   v=expect.before(w['events'],(c*r['period']+r['period']/2)*1000/r['timescale_ps']);vals.append(int(v,2) if v and set(v)<={'0','1'} else None)
  out[w['name']]=vals
 return out

def simulate(text,page,scenario):
 sc,bad=scenario_of(scenario)
 if bad:return {'error':bad}
 try:r=run(drawio.load(text,page),sc)
 except Exception as e:return {'error':str(e)}
 return {'expect':r['expect'],'values':table(r,sc)}

def given(b):
 """The proposal {message, ops, scenario?, page?} of the AI, with its form checked."""
 if not isinstance(b,dict):raise ValueError('the proposal must be a JSON object')
 bad=set(b)-{'message','ops','scenario','page'}
 if bad:raise ValueError('unknown field '+', '.join(sorted(bad))+' (known: message, ops, scenario, page)')
 ops=b.get('ops',[])
 if not isinstance(ops,list) or not ops and 'scenario' not in b:raise ValueError('ops must be a list of operations')
 if len(ops)>MAX_OPS:raise ValueError(f'at most {MAX_OPS} operations in one proposal: make smaller steps')
 if ops:edit.checked(ops)
 if not isinstance(b.get('message',''),str) or len(b.get('message',''))>4000:raise ValueError('message must be text (at most 4000 characters)')
 if 'scenario' in b and not isinstance(b['scenario'],dict):raise ValueError('scenario must be a JSON object')
 if not isinstance(b.get('page'),(str,type(None))):raise ValueError('page must be the name of a page')
 return {'message':b.get('message',''),'ops':ops,'scenario':b.get('scenario'),'page':b.get('page')}

def outcome(text,page,scenario,p,routes=None):
 """Carry out proposal p on document text. (result of edit.apply, findings: Check and simulation)"""
 done=edit.apply(text,p['ops'],page,routes) if p['ops'] else {'text':text,'lines':[],'cells':[],'nets':[]}
 sc=json.dumps(p['scenario'],ensure_ascii=False) if p['scenario'] is not None else scenario
 if p['scenario'] is not None and scenario_of(scenario)[0]!=p['scenario']:done['lines']=[*done['lines'],'新しい入力シナリオ（保存するときに場所と名前を選びます）']
 c=check(done['text'],page);sim=simulate(done['text'],page,sc) if not c['errors'] else {'error':'not simulated: Check has errors'}
 return done,{'errors':c['errors'],'warnings':[w for w in c['warnings'] if not w.startswith('要整理')],'simulation':sim}

def brief(f):
 """Findings for the person, one line."""
 e=f['simulation'].get('expect');sim=f['simulation'].get('error')
 return {'errors':f['errors'],'simulated':sim is None,'sim_error':None if sim is None or f['errors'] else sim,'expect':e and {'checked':e['checked'],'failed':len(e['failures']),'unknown':e['unknown']}}

def view(b):
 """For the browser (which has marked the proposal as shown): the proposal carried out on the document as it is now (b: text, page, scenario, routes)."""
 p=LIVE.proposal(b['id'])
 if not p or p['state']!='shown':raise ValueError('この提案はもう有効ではありません')
 done,f=outcome(b['text'],b['page'],b['scenario'],p,b.get('routes'))
 return {**done,'scenario':None if p['scenario'] is None or p['scenario']==scenario_of(b['scenario'])[0] else json.dumps(p['scenario'],ensure_ascii=False),'brief':brief(f)}

def ask(b,roots):
 """One request of logicink.py: {'do': ..., ...}."""
 do=b.get('do')
 if do=='wait':return LIVE.decided(b['id'],max(0,min(20,float(b.get('seconds',20)))))
 now=LIVE.current()
 if now is None:
  if do=='status':return {'open':False}
  raise ValueError('no drawing is open: ask the person to open LogicInk in the browser')
 d,q=now['doc'],now['proposal'];text,name=d['text'],d.get('file')
 folder=files.parts_dir(roots,name) if name else None
 with parts.use(folder):
  ps=drawio.pages(text);state=q and {k:q[k] for k in ('id','state','comment','message')}
  if do=='status':
   # An AI writes own parts only into this folder; None: the drawing has not been saved yet.
   return {'open':True,'file':name,'parts':str(folder) if folder else None,'page':ps[d['page']]['name'],'pages':[p['name'] for p in ps],'revision':hashlib.sha256((text+'\0'+d['scenario']).encode()).hexdigest()[:12],'proposal':state}
  if do=='parts':
   lib,_=edit.parts_for(text,d['page']);want=b.get('names') or []
   if [n for n in want if n not in lib]:raise ValueError('unknown part '+', '.join(n for n in want if n not in lib))
   row=lambda n,m:{'module':n,'label':m['label'],**({'description':m['description']} if m.get('description') else {}),'ports':[{k:p[k] for k in ('name','direction','width','role','active') if k in p and p[k] not in (None,'data')} for p in m['ports']],'parameters':{k:v for k,v in m['parameters'].items() if k not in m.get('derived',{})},**({'constraints':m['constraints']} if m.get('constraints') else {}),'from':'file' if m.get('hier') else 'project' if m.get('project') else 'standard'}
   def source(n):
    m=lib[n]
    if m.get('hier'):return {}
    return {'rtl':Path(m.get('source') or part_dir(n)/(n+'.sv')).read_text(encoding='utf-8')}
   return [{**row(n,lib[n]),**(source(n) if want else {})} for n in (want or lib)]
  if do=='cancel':
   if not q or q['state']!='waiting':raise ValueError('there is no waiting proposal')
   LIVE.move(q['id'],'cancelled');return {'cancelled':q['id']}
  if do in ('read','check','sim'):
   page=page_of(text,b.get('page'),d['page'])
   if do=='check':c=check(text,page);return {'errors':c['errors'],'warnings':c['warnings'],'clock_domains':{k:v['pins'] for k,v in c['clock_domains'].items()},'implicit':c['implicit']}
   if do=='sim':return simulate(text,page,scenario_for(d,page))
   sc,bad=scenario_of(scenario_for(d,page))
   return {'file':name,'page':ps[page]['name'],**circuit(text,page),'implicit':check(text,page)['implicit'],'scenario':sc if bad is None else {'error':bad},'proposal':state}
  if do in ('try','propose'):
   p=given(b.get('proposal'));page=page_of(text,p['page'],d['page'])
   done,f=outcome(text,page,scenario_for(d,page),p);out={'changes':done['lines'],**f}
   if do=='try':return {**out,**circuit(done['text'],page)}
   # The page is named, so that the person may look at another one when the proposal arrives.
   return {'id':LIVE.propose(now['session'],{**p,'page':ps[page]['name'],'lines':done['lines'],'brief':brief(f)}),**out}
 raise ValueError('unknown request '+repr(do))
