#!/usr/bin/env python3
"""LogicQuill from the command line, for an AI (or a script) that works on the drawing open in the browser.
Guide: docs/ai-guide.md. The output is JSON; exit code 0: done, 1: refused (reason on stderr), 2: wrong usage,
3: the proposal was not accepted."""
import argparse,json,os,shlex,sys,time,urllib.error,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent  # also when called through the link that install.sh --command makes
WINDOWS=os.name=='nt'
START='start.bat' if WINDOWS else './start.sh'

def call(port,body,timeout=90):
 q=urllib.request.Request(f'http://127.0.0.1:{port}/api/assist',json.dumps(body).encode(),{'Content-Type':'application/json'})
 try:
  with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(q,timeout=timeout) as r:return json.loads(r.read())
 except urllib.error.HTTPError as e:
  try:text=json.loads(e.read())['error']
  except Exception:text=str(e)
  raise SystemExit(refuse(text))
 except OSError as e:raise SystemExit(refuse(f'LogicQuill does not answer on port {port} ({e}): ask the person to run {START}, or give --port'))
def guide(windows=WINDOWS):
 """The guide, headed by how this command is called, so an AI working in another folder can call it. On Windows the
 command logicquill is logicquill.cmd, which says so in LOGICQUILL_COMMAND; the call is quoted for cmd, PowerShell and
 Git Bash alike."""
 me=Path(sys.argv[0]);linked=me.name=='logicquill' and me.resolve()==HERE/'logicquill.py' or os.environ.get('LOGICQUILL_COMMAND')=='logicquill'
 call='logicquill' if linked else f'"{sys.executable}" "{HERE/"logicquill.py"}"' if windows else 'python3 '+shlex.quote(str(HERE/'logicquill.py'))
 return f'(This command: `{call}`. Where the guide writes `python3 logicquill.py`, use that.)\n\n'+(HERE/'docs'/'ai-guide.md').read_text(encoding='utf-8')
def utf8():
 """Read and write UTF-8 also where Python's default is another code page (Windows: cp932 when piped to an AI)."""
 for f in (sys.stdin,sys.stdout,sys.stderr):
  if hasattr(f,'reconfigure'):f.reconfigure(encoding='utf-8')
def refuse(text):print(text,file=sys.stderr);return 1

def rows(v,depth=0):
 """JSON with one line per part, net or signal: short, and easy to compare."""
 pad=' '*(depth+1)
 if isinstance(v,dict) and v and depth<2:return '{\n'+',\n'.join(pad+json.dumps(k,ensure_ascii=False)+': '+rows(x,depth+1) for k,x in v.items())+'\n'+pad[:-1]+'}'
 if isinstance(v,list) and any(isinstance(x,(dict,str)) for x in v) and depth<3:return '[\n'+',\n'.join(pad+json.dumps(x,ensure_ascii=False) for x in v)+'\n'+pad[:-1]+']'
 return json.dumps(v,ensure_ascii=False)

def main(argv=None):
 a=argparse.ArgumentParser(description='Read the drawing open in LogicQuill and propose changes to it (guide: docs/ai-guide.md)')
 a.add_argument('--port',type=int,default=int(os.environ.get('LOGICQUILL_PORT',8765)))
 c=a.add_subparsers(dest='do',required=True)
 c.add_parser('guide',help='the guide for an AI (docs/ai-guide.md); needs no server')
 c.add_parser('status',help='is a drawing open, which one, state of the last proposal')
 for n,h in (('read','circuit and scenario of the open drawing'),('check','errors and warnings'),('sim','simulate with the scenario: expected values, values per cycle')):c.add_parser(n,help=h).add_argument('--page',help='name of a page (default: the selected one)')
 c.add_parser('parts',help='parts that can be placed; with names: also their RTL').add_argument('names',nargs='*')
 c.add_parser('try',help='carry out a proposal on a copy, check and simulate it').add_argument('file',help='JSON file, - for stdin')
 p=c.add_parser('propose',help='send a proposal to the person');p.add_argument('file',help='JSON file, - for stdin');p.add_argument('--wait',action='store_true',help='until the person has decided')
 w=c.add_parser('wait',help='wait for the decision on a proposal');w.add_argument('id')
 for q in (p,w):q.add_argument('--timeout',type=float,default=600,help='seconds to wait (default 600)')
 c.add_parser('cancel',help='withdraw the waiting proposal')
 o=a.parse_args(argv);body={'do':o.do}
 if o.do=='guide':print(guide());return 0
 if o.do in ('read','check','sim'):body['page']=o.page
 if o.do=='parts':body['names']=o.names
 if o.do in ('try','propose'):
  try:body['proposal']=json.loads(sys.stdin.read() if o.file=='-' else open(o.file,encoding='utf-8').read())
  except (OSError,ValueError) as e:return refuse(f'{o.file}: {e}')
 if o.do!='wait':
  r=call(o.port,body);print(rows(r),flush=True)
  if o.do!='propose' or not o.wait:return 0
 pid=o.id if o.do=='wait' else r['id'];end=time.monotonic()+o.timeout
 while True:
  r=call(o.port,{'do':'wait','id':pid,'seconds':max(0,min(20,end-time.monotonic()))})
  if r['state'] not in ('waiting','shown') or time.monotonic()>=end:break
 print(rows(r));return 0 if r['state']=='accepted' else 3
if __name__=='__main__':utf8();sys.exit(main())
