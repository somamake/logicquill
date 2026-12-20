"""v1.5.0: pages added by proposals of an AI."""
import json,re,shutil,unittest,xml.etree.ElementTree as E
from pathlib import Path
import assist
from adapters import drawio as D,edit
from core.live import Live
from test_v130 import COUNTS,EMPTY,FIRST
ROOT=Path(__file__).parents[1]
AND3=[{'op':'add_port','name':'a','direction':'input','width':2},{'op':'add_port','name':'y','direction':'output'},{'op':'add','name':'u_and','module':'reduce_and'},{'op':'connect','from':'top.a','to':'u_and.a'},{'op':'connect','from':'u_and.y','to':'top.y'}]
WRAP=[*AND3[:2],{'op':'add','name':'u_in','module':'is_three'},{'op':'connect','from':'top.a','to':'u_in.a'},{'op':'connect','from':'u_in.y','to':'top.y'}]
USE=[{'op':'add_port','name':'hit','direction':'output'},{'op':'add','name':'u_hit','module':'is_three'},{'op':'connect','from':'u_cnt.q','to':'u_hit.a'},{'op':'connect','from':'u_hit.y','to':'top.hit'}]
PAGE={'name':'is_three','ops':AND3}
HIT={**COUNTS,'expect':{'hit':[0,0,0,0,1,0]}}
COUNTER=edit.apply(EMPTY,FIRST,0)['text']
NONE=lambda page:assist.NO_SCENARIO
def carry(text,b,page=0):return assist.outcome(text,page,NONE,assist.given(b))
def names(s):return [p['name'] for p in D.pages(s)]

class NewPages(unittest.TestCase):
 def test_page_and_its_use(self):
  done,f=carry(COUNTER,{'new_pages':[PAGE],'ops':USE,'scenario':HIT});s=done['text'];top=names(COUNTER)[0]
  self.assertEqual(names(s),[top,'is_three']);self.assertEqual(f['errors'],[])
  self.assertEqual([(c['page'],c['new'],len(c['lines'])) for c in done['changes']],[('is_three',True,5),(top,False,5)])
  ids=[d.get('id') for d in E.fromstring(s)];self.assertEqual(len(set(ids)),2)
  self.assertIn(f'data:page/id,{ids[1]}',s)   # the block links to its page in plain draw.io
 def test_existing_pages_stay(self):
  s=carry(COUNTER,{'new_pages':[PAGE]})[0]['text'];self.assertEqual(E.canonicalize(E.tostring(E.fromstring(s)[0],encoding='unicode')),E.canonicalize(E.tostring(E.fromstring(COUNTER)[0],encoding='unicode')))
 def test_later_pages_use_earlier_ones(self):
  done,f=carry(COUNTER,{'new_pages':[PAGE,{'name':'wrap','ops':WRAP}],'ops':[{**o,'module':'wrap'} if 'module' in o else o for o in USE]});self.assertEqual(f['errors'],[]);self.assertEqual(names(done['text'])[1:],['is_three','wrap'])
  with self.assertRaisesRegex(ValueError,'page wrap: '):carry(COUNTER,{'new_pages':[{'name':'wrap','ops':WRAP},PAGE]})
 def test_module_alone(self):
  done,f=carry(COUNTER,{'new_pages':[{'name':'count2','ops':FIRST}],'page':'count2','scenario':COUNTS});self.assertEqual((done['page'],done['page_name'],f['errors']),(1,'count2',[]));self.assertEqual([c['page'] for c in done['changes']],['count2'])
  if shutil.which('iverilog'):self.assertEqual((f['simulation']['expect']['checked'],f['simulation']['expect']['failures']),(6,[]))
 @unittest.skipUnless(shutil.which('iverilog'),'Icarus Verilog not installed')
 def test_simulated_with_icarus(self):
  e=carry(COUNTER,{'new_pages':[PAGE],'ops':USE,'scenario':HIT})[1]['simulation']['expect'];self.assertEqual((e['checked'],e['failures']),(6,[]))
 def test_findings_name_the_page(self):
  f=carry(COUNTER,{'new_pages':[{'name':'half','ops':AND3[:4]}]})[1];self.assertTrue(f['errors']);self.assertTrue(all(e.startswith('half: ') for e in f['errors']),f['errors']);self.assertIn('error',f['simulation'])
 def test_refused(self):
  for name in (names(COUNTER)[0],'mux','module','2x','a b',''):
   with self.assertRaises(ValueError,msg=name):carry(COUNTER,{'new_pages':[{'name':name,'ops':AND3}]})
  with self.assertRaises(ValueError):carry(COUNTER,{'new_pages':[PAGE,PAGE]})
  for bad in ({'new_pages':{}},{'new_pages':[]},{'new_pages':[{'name':'x'}]},{'new_pages':[{'name':'x','ops':[]}]},{'new_pages':[{**PAGE,'id':'1'}]},{'new_pages':[{'name':f'p{k}','ops':AND3} for k in range(11)]},{'new_pages':[{'name':'x','ops':AND3*41}]}):
   with self.assertRaises(ValueError,msg=str(bad)[:80]):assist.given(bad)
 def test_page_id_is_free(self):
  f=E.fromstring(COUNTER);f[0].set('id','mod_is_three');ids=[d.get('id') for d in E.fromstring(D.add_page(E.tostring(f,encoding='unicode'),'is_three'))];self.assertEqual(ids,['mod_is_three','mod_is_three_2'])
 def test_examples_of_the_guide(self):
  found=[json.loads(x) for x in re.findall(r'```json\n(.*?)```',(ROOT/'docs'/'ai-guide.md').read_text(encoding='utf-8'),re.S)];new=[b for b in found if 'new_pages' in b and not any('grid' in q for q in b['new_pages'])];self.assertEqual(len(new),1)
  self.assertEqual(carry(EMPTY,new[0])[1]['errors'],[])

class Session(unittest.TestCase):
 def setUp(self):
  self.old=assist.LIVE;assist.LIVE=Live();self.addCleanup(setattr,assist,'LIVE',self.old)
  assist.LIVE.publish('s',{'text':COUNTER,'page':0,'scenario':json.dumps(COUNTS),'file':None})
 def ask(self,do,b=None):return assist.ask({'do':do,'proposal':b},[])
 def view(self,i,page,scenario):
  assist.LIVE.move(i,'shown');return assist.view({'id':i,'text':COUNTER,'page':page,'scenario':scenario,'routes':{}})
 def test_try_propose_view(self):
  b={'message':'m','new_pages':[PAGE],'ops':USE,'scenario':HIT};t=self.ask('try',b);top=names(COUNTER)[0]
  self.assertEqual(list(t['changes']),['is_three (new page)',top]);self.assertIn('u_hit',[p['name'] for p in t['parts']])
  r=self.ask('propose',b);self.assertEqual(r['changes'],t['changes']);v=self.view(r['id'],0,json.dumps(COUNTS));self.assertEqual(names(v['text']),[top,'is_three']);self.assertEqual(json.loads(v['scenario']),HIT);self.assertEqual(v['brief']['errors'],[])
 def test_view_of_a_module_alone(self):
  r=self.ask('propose',{'new_pages':[{'name':'count2','ops':FIRST}],'page':'count2','scenario':COUNTS})
  v=self.view(r['id'],None,json.dumps(COUNTS))   # the same scenario as that of the page on screen still is a new one
  self.assertEqual(v['page'],1);self.assertEqual(json.loads(v['scenario']),COUNTS)

if __name__=='__main__':unittest.main()
