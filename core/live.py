"""The drawings that are open in a browser now, and the one proposal each may have. Plain state in memory: no file
is read or written, no knowledge of the drawing format.

A browser page (session) publishes its document after each change and waits for news (wait). A proposal goes
waiting -> shown -> accepted | rejected (the person decides), or ends as failed | cancelled."""
import secrets,threading,time
ALIVE=45      # seconds without a sign of life after which a page counts as closed (it asks again every WAIT)
WAIT=20
FORGET=3600
OPEN=('waiting','shown')
MOVES={'waiting':{'shown','rejected','failed','cancelled'},'shown':{'accepted','rejected','failed','cancelled'}}

class Live:
 def __init__(s,clock=time.monotonic):s.clock=clock;s.cond=threading.Condition();s.pages={}
 def _alive(s,p):return s.clock()-p['seen']<ALIVE
 def publish(s,session,doc):
  """doc: text, page, scenario, file (path, None: not saved), selection ({page, ids}, opaque here). The page published last is the current one."""
  if not isinstance(session,str) or not session or not isinstance(doc.get('text'),str):raise ValueError('session and text required')
  with s.cond:
   now=s.clock();s.pages={k:p for k,p in s.pages.items() if now-p['seen']<FORGET}
   p=s.pages.setdefault(session,{'version':0,'proposal':None});p.update(doc=dict(doc),seen=now,changed=now);s.cond.notify_all()
 def current(s):
  """{'session', 'doc', 'proposal'} of the drawing edited last; None if no browser has one open."""
  with s.cond:
   live=[(p['changed'],k) for k,p in s.pages.items() if s._alive(p)]
   if not live:return None
   k=max(live)[1];p=s.pages[k];return {'session':k,'doc':dict(p['doc']),'proposal':p['proposal'] and dict(p['proposal'])}
 def listen(s,session,known,timeout=WAIT):
  """For the browser: returns when the proposal is not the one of version `known`, or after the timeout."""
  end=time.monotonic()+timeout
  with s.cond:
   while True:
    p=s.pages.get(session)
    if p is None:return {'unknown':True}
    p['seen']=s.clock();left=end-time.monotonic()
    if p['version']!=known or left<=0:return {'version':p['version'],'proposal':p['proposal'] and dict(p['proposal'])}
    s.cond.wait(left)
 def propose(s,session,data):
  """A waiting proposal is replaced; one that is being looked at is not."""
  with s.cond:
   p=s.pages.get(session)
   if p is None or not s._alive(p):raise ValueError('the drawing is no longer open')
   old=p['proposal']
   if old and old['state']=='shown':raise ValueError('a proposal is being shown: wait until the person has accepted or rejected it')
   p['proposal']={**data,'id':secrets.token_hex(4),'state':'waiting','comment':''};p['version']+=1;s.cond.notify_all()
   return p['proposal']['id']
 def _find(s,pid):return next((p for p in s.pages.values() if p['proposal'] and p['proposal']['id']==pid),None)
 def move(s,pid,state,comment=''):
  with s.cond:
   p=s._find(pid);q=p and p['proposal']
   if not q or state not in MOVES.get(q['state'],()):raise ValueError('この提案はもう有効ではありません')
   p['proposal']={**q,'state':state,'comment':str(comment or '')[:4000]};p['version']+=1;s.cond.notify_all()
   return dict(p['proposal'])
 def proposal(s,pid):
  with s.cond:p=s._find(pid);return p and dict(p['proposal'])
 def decided(s,pid,timeout=WAIT):
  """State of proposal pid ({'state','comment'}), as soon as it is decided or after the timeout. 'closed': the
  page was closed; 'replaced': a newer proposal took its place."""
  end=time.monotonic()+timeout
  with s.cond:
   while True:
    p=s._find(pid)
    if p is None:return {'state':'replaced','comment':''}
    q=p['proposal'];left=end-time.monotonic()
    if q['state'] in OPEN and not s._alive(p):return {'state':'closed','comment':''}
    if q['state'] not in OPEN or left<=0:return {'state':q['state'],'comment':q['comment']}
    s.cond.wait(min(left,5))
