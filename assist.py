"""What an AI can ask of the running tool (command: logicquill.py, guide: docs/ai-guide.md): read the open drawing, try
operations on a copy, propose them. A proposal only reaches the person; the browser shows it (view) and the person
accepts or rejects it there. Nothing here writes a file or calls an AI."""
import hashlib,json
from pathlib import Path
from adapters import chartedit,drawio,edit,sketch,timing,verilog
from core import files,parts
from core.ir import library,part_dir
from core.live import Live
from simulation import expect
from simulation.run import run
LIVE=Live()
MAX_OPS=200;MAX_PAGES=10
NO_SCENARIO='{"cycles":16,"period":10,"patterns":{}}'

def check(text,page,routes=None):
 chart=timing.check(text,page)
 if chart:return chart
 r=drawio.check(text,page,routes);r['warnings']+=timing.stray(text,page)+sketch.unwired(text,page)
 try:d=drawio.load(text,page);r['errors']+=verilog.part_errors(d);r['warnings']+=verilog.part_warnings(d)
 except ValueError as e:r['errors'].append(str(e))
 return r

def logic(text,page):
 """What a page means, to compare the drawing in the browser with the one calculated here: the circuit, or the chart."""
 return timing.read(text,page) or drawio.load(text,page)

def page_of(text,name,default):
 """Index of the page called name; default when no name is given."""
 ps=drawio.pages(text)
 if name is None:return default
 found=[p['index'] for p in ps if p['name']==name]
 if len(found)!=1:raise ValueError(f'no page {name!r} (pages: {", ".join(p["name"] for p in ps)})')
 return found[0]

def pointed(doc):
 """What the person has selected in the open drawing, in the names of the circuit; None: nothing."""
 q=doc.get('selection')
 return sketch.selected(doc['text'],q.get('page'),q['ids'],q.get('index')) if isinstance(q,dict) and isinstance(q.get('ids'),list) and q['ids'] else None

def publish(b):
 """The browser sends its document; the answer is what an AI is told about the selection, to show it to the person."""
 doc={k:b.get(k) for k in ('text','page','scenario','scenarios','file','selection')};LIVE.publish(b['session'],doc)
 try:return {'selected':pointed(doc)}
 except (ValueError,SyntaxError):return {'selected':None}  # not a drawing: the commands say so

def above(old,new,page):
 """(errors, warnings) that a change of page `page` brings to the existing pages that use it: what Check of these pages
 says after the change and did not say before."""
 def state(text,k):
  try:c=check(text,k)
  except ValueError as e:return [str(e)],[]
  return c['errors'],[w for w in c['warnings'] if not w.startswith('要整理')]
 out=([],[]);ps=drawio.pages(new)
 for k in drawio.users(old,page):
  for into,was,now in zip(out,state(old,k),state(new,k)):into+=[f'{ps[k]["name"]}: {x}' for x in now if x not in was]
 return out

def scenario_of(text):
 try:v=json.loads(text)
 except (TypeError,ValueError) as e:return None,f'scenario is not valid JSON: {e}'
 return (v,None) if isinstance(v,dict) else (None,'scenario must be a JSON object')

def scenario_for(doc,page):
 """Scenario of a page of the live document: each page has its own."""
 return doc['scenario'] if page==doc['page'] else (doc.get('scenarios') or {}).get(str(page),NO_SCENARIO)

def circuit(text,page):
 """The circuit of a page in the words of the operations, without coordinates."""
 d=drawio.load(text,page);lib,_=edit.parts_for(text,page);n=edit.netlist(d,lib)
 ports=[{'name':k,**{a:v for a,v in p.items() if v is not None}} for k,p in n['ports'].items()]
 boxes={i['name']:i['expr'] for i in d['instances'] if 'expr' in i}
 made=[{'name':k,**({'module':'expr','expr':boxes[k]} if k in boxes else {'module':p['module'],'parameters':p['parameters']}),**{a:p[a] for a in ('clock','reset') if p[a]!='auto'}} for k,p in n['parts'].items()]
 return {'ports':ports,'parts':made,'nets':[{'name':x['name'],'from':x['driver'],'to':x['sinks']} for x in d['nets']],**({'functions':d['functions']} if d.get('functions') else {}),**({'state_machine':machine(d['fsm'])} if d.get('fsm') else {})}

def machine(m):
 """A state diagram in words: states with their Moore outputs, the initial state, the arrows with their labels, the default box,
 the frames (the states in each, and the arrows that leave it)."""
 return {'states':[{'name':s['name'],**({'outputs':s['outputs']} if s.get('outputs') else {})} for s in m['states']],'initial':m.get('initial'),
  'transitions':[{'from':t['from'],'to':t['to'],**({'label':t['label']} if t.get('label') else {})} for t in m['transitions']],**({'default':m['default']} if m.get('default') else {}),
  **({'frames':[{'name':f['name'],'states':f['states'],'transitions':[{'to':t['to'],**({'label':t['label']} if t.get('label') else {})} for t in f['transitions']]} for f in m['frames']]} if m.get('frames') else {})}

def drawn(text,page):
 """Everything on a page that can be told, also of an unfinished drawing or a mere sketch: the circuit without loose wires,
 and the boxes and arrows that are not circuit. 'problem': why the circuit could not be read. A timing chart page: the chart instead."""
 chart=timing.read(text,page)
 if chart:return {'timing':chart,'sketch':sketch.read(text,page)}
 try:rest=sketch.finished(text);out={**circuit(rest,page),'implicit':check(rest,page)['implicit']}
 except (ValueError,KeyError,TypeError,AttributeError) as e:out={'ports':[],'parts':[],'nets':[],'implicit':[],'problem':str(e)}
 return {**out,'sketch':sketch.read(text,page)}

def table(r,scenario):
 """Values of ports and nets in each cycle, taken where expect compares them (just before the clock edge)."""
 cycles=int(scenario.get('cycles',16));out={}
 for w in r['waves']:
  if w['group'] not in ('port','state','net'):continue
  vals=[]
  for c in range(cycles):
   v=expect.before(w['events'],(c*r['period']+r['period']/2)*1000/r['timescale_ps']);vals.append((w.get('names') or {}).get(v.zfill(w['width']),int(v,2)) if v and set(v)<={'0','1'} else None)
  out[w['name']]=vals
 return out

def simulate(text,page,scenario):
 sc,bad=scenario_of(scenario)
 if bad:return {'error':bad}
 try:r=run(drawio.load(text,page),sc)
 except Exception as e:return {'error':str(e)}
 return {'expect':r['expect'],'values':table(r,sc)}

def given(b):
 """The proposal {message, ops, scenario?, page?, new_pages?} of the AI, with its form checked."""
 known=('message','ops','scenario','page','new_pages')
 if not isinstance(b,dict):raise ValueError('the proposal must be a JSON object')
 bad=set(b)-set(known)
 if bad:raise ValueError('unknown field '+', '.join(sorted(bad))+f' (known: {", ".join(known)})')
 ops=b.get('ops',[]);new=b.get('new_pages',[])
 if not isinstance(new,list) or not all(isinstance(q,dict) and {'name','ops'}<=set(q)<={'name','ops','grid'} and isinstance(q['name'],str) and isinstance(q.get('grid',''),str) and isinstance(q['ops'],list) for q in new):raise ValueError('new_pages must be [{"name": "...", "ops": [...]}], with "grid" for a timing chart')
 if len(new)>MAX_PAGES:raise ValueError(f'at most {MAX_PAGES} new pages in one proposal')
 if not isinstance(ops,list) or not ops and not new and 'scenario' not in b:raise ValueError('ops must be a list of operations')
 for name,o in [(None,ops),*((q['name'],q['ops']) for q in new)]:
  w='' if name is None else f'page {name}: '
  if len(o)>MAX_OPS:raise ValueError(w+f'at most {MAX_OPS} operations on one page: make smaller steps')
  if o or name is not None:
   try:edit.checked(o)
   except ValueError as e:raise ValueError(w+str(e))
 if not isinstance(b.get('message',''),str) or len(b.get('message',''))>4000:raise ValueError('message must be text (at most 4000 characters)')
 if 'scenario' in b and not isinstance(b['scenario'],dict):raise ValueError('scenario must be a JSON object')
 if not isinstance(b.get('page'),(str,type(None))):raise ValueError('page must be the name of a page')
 return {'message':b.get('message',''),'ops':ops,'scenario':b.get('scenario'),'page':b.get('page'),'new_pages':new}

def outcome(text,selected,scenario,p,routes=None):
 """Carry out proposal p on document text. (result of edit.apply, findings: Check and simulation). The new pages
 come first, in their order, so that later pages can place them. scenario(page index): the present one of a page.
 'changes': [{page, new, lines}] with only pages that change; 'page': index of the page of the proposal."""
 changes=[];made=[];before=len(drawio.pages(text));old=text
 for q in p['new_pages']:
  text=chartedit.new_page(text,q['name'],q['grid']) if 'grid' in q else drawio.add_page(text,q['name']);at=len(drawio.pages(text))-1
  try:x=edit.apply(text,q['ops'],at)
  except ValueError as e:raise ValueError(f'page {q["name"]}: {e}')
  text=x['text'];made.append((q['name'],at));changes.append({'page':q['name'],'new':True,'lines':x['lines']})
 page=page_of(text,p['page'],selected);name=drawio.pages(text)[page]['name']
 done=edit.apply(text,p['ops'],page,routes) if p['ops'] else {'text':text,'lines':[],'cells':[],'nets':[]};lines=done.pop('lines')
 chart=drawio.is_chart(drawio.root(text,page))
 if chart and p['scenario'] is not None:raise ValueError(f'page {name} is a timing chart: it has no scenario')
 now=scenario(page);sc=json.dumps(p['scenario'],ensure_ascii=False) if p['scenario'] is not None else now
 if p['scenario'] is not None and scenario_of(now)[0]!=p['scenario']:lines=[*lines,'新しい入力シナリオ（保存するときに場所と名前を選びます）']
 own=next((c for c in changes if c['page']==name),None)
 if own:own['lines']=[*own['lines'],*lines]
 elif lines:changes.append({'page':name,'new':False,'lines':lines})
 errors=[];warnings=[]
 for n,at in [(n,at) for n,at in made if at!=page]+[(None,page)]:
  c=check(done['text'],at);w='' if n is None else f'{n}: ';errors+=[w+e for e in c['errors']];warnings+=[w+x for x in c['warnings'] if not x.startswith('要整理')]
 sim=None if chart else simulate(done['text'],page,sc) if not errors else {'error':'not simulated: Check has errors'}
 if p['ops'] and page<before:
  e,w=above(old,done['text'],page);errors+=e;warnings+=w
 return {**done,'changes':changes,'page':page,'page_name':name},{'errors':errors,'warnings':warnings,'simulation':sim}

def brief(f):
 """Findings for the person, one line. A timing chart is not simulated."""
 if f['simulation'] is None:return {'errors':f['errors'],'chart':True}
 e=f['simulation'].get('expect');sim=f['simulation'].get('error')
 return {'errors':f['errors'],'simulated':sim is None,'sim_error':None if sim is None or f['errors'] else sim,'expect':e and {'checked':e['checked'],'failed':len(e['failures']),'unknown':e['unknown']}}

def view(b):
 """For the browser (which has marked the proposal as shown): the proposal carried out on the document as it is now (b: text, page, scenario, routes)."""
 p=LIVE.proposal(b['id'])
 if not p or p['state']!='shown':raise ValueError('この提案はもう有効ではありません')
 # b['page'] None: the proposal is for a page that it adds.
 new=b['page'] is None
 done,f=outcome(b['text'],b['page'],lambda page:NO_SCENARIO if new else b['scenario'],p,b.get('routes'))
 return {**done,'scenario':None if p['scenario'] is None or not new and p['scenario']==scenario_of(b['scenario'])[0] else json.dumps(p['scenario'],ensure_ascii=False),'brief':brief(f)}

def ask(b,roots):
 """One request of logicquill.py: {'do': ..., ...}."""
 do=b.get('do')
 if do=='wait':return LIVE.decided(b['id'],max(0,min(20,float(b.get('seconds',20)))))
 now=LIVE.current()
 if now is None:
  if do=='status':return {'open':False}
  raise ValueError('no drawing is open: ask the person to open LogicQuill in the browser')
 d,q=now['doc'],now['proposal'];text,name=d['text'],d.get('file')
 folder=files.parts_dir(roots,name) if name else None
 with parts.use(folder):
  ps=drawio.pages(text);state=q and {k:q[k] for k in ('id','state','comment','message')}
  if do=='status':
   # An AI writes own parts only into this folder; None: the drawing has not been saved yet.
   return {'open':True,'file':name,'parts':files.shown(folder) if folder else None,'page':ps[d['page']]['name'],'pages':[p['name'] for p in ps],'selected':pointed(d),'revision':hashlib.sha256((text+'\0'+d['scenario']).encode()).hexdigest()[:12],'proposal':state}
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
   if do=='check':
    try:c=check(text,page)
    except ValueError as e:return {'errors':[str(e)],'warnings':[],'clock_domains':{},'implicit':[]}
    return {'errors':c['errors'],'warnings':c['warnings'],'clock_domains':{k:v['pins'] for k,v in c['clock_domains'].items()},'implicit':c['implicit'],**({'timing':c['timing']} if 'timing' in c else {})}
   if do=='sim':return simulate(text,page,scenario_for(d,page))
   sc,bad=scenario_of(scenario_for(d,page))
   return {'file':name,'page':ps[page]['name'],'selected':pointed(d),**drawn(text,page),'scenario':sc if bad is None else {'error':bad},'proposal':state}
  if do in ('try','propose'):
   p=given(b.get('proposal'));done,f=outcome(text,d['page'],lambda page:scenario_for(d,page),p);out={'changes':{c['page']+(' (new page)' if c['new'] else ''):c['lines'] for c in done['changes']},**f}
   if do=='try':return {**out,'page':done['page_name'],**(drawn if f['simulation'] is None else circuit)(done['text'],done['page'])}
   # The page is named, so that the person may look at another one when the proposal arrives.
   return {'id':LIVE.propose(now['session'],{**p,'page':done['page_name'],'changes':done['changes'],'brief':brief(f)}),**out}
 raise ValueError('unknown request '+repr(do))
