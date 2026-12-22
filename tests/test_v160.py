"""v1.6.0: the selection of the person is told to an AI; a proposal is checked on the pages that use the changed one."""
import re,unittest,urllib.error,urllib.request,xml.etree.ElementTree as E
import assist
from pathlib import Path
from adapters import drawio as D,edit,sketch
from core.live import Live
from test_v150 import COUNTER,PAGE,USE,WRAP,carry,names
BOTH=carry(COUNTER,{'new_pages':[PAGE],'ops':USE})[0]['text'];TOP=names(BOTH)[0]
def cells(s,page=0):return {o.get('id'):o for o in D.root(s,page)}
def pid(s,page=0):return D.pages(s)[page]['id']
def pick(s,*ids,page=0):return sketch.selected(s,pid(s,page),list(ids))
def find(s,f,page=0):return next(k for k,o in cells(s,page).items() if f(o))
def wire(s,a,b):
 ends=D.index(D.root(s,0))[1];return find(s,lambda o:D.cell_of(o) is not None and D.cell_of(o).get('edge')=='1' and (ends.get(D.cell_of(o).get('source')),ends.get(D.cell_of(o).get('target')))==(a,b))
def part(s,n):return next(k for k,v in D.index(D.root(s,0))[0].items() if v==n)
def end(s,ep):return next(k for k,v in D.index(D.root(s,0))[1].items() if v==ep)
def added(s,xml,f=lambda r:None):
 """Page 0 with another cell."""
 t=E.fromstring(s);r=t.find('diagram').find('mxGraphModel/root');r.append(E.fromstring(xml));f(r);return E.tostring(t,encoding='unicode')
EMPTY={'page':TOP,'parts':[],'ports':[],'pins':[],'nets':[],'boxes':[],'arrows':[]}

class Selected(unittest.TestCase):
 def test_part_port_pin(self):
  self.assertEqual(pick(BOTH,part(BOTH,'u_cnt'),end(BOTH,'top.en'),end(BOTH,'u_hit.a')),{**EMPTY,'parts':['u_cnt'],'ports':['en'],'pins':['u_hit.a']})
 def test_label_stands_for_its_part(self):
  u=part(BOTH,'u_cnt');k=find(BOTH,lambda o:o.get('rtl_kind')=='decor' and D.cell_of(o).get('parent')==u);self.assertEqual(pick(BOTH,k,u),{**EMPTY,'parts':['u_cnt']})
 def test_wire_is_one_branch(self):
  n=next(n for n in D.load(BOTH,0)['nets'] if n['driver']=='u_cnt.q');self.assertEqual(len(n['sinks']),2)
  self.assertEqual(pick(BOTH,wire(BOTH,'u_cnt.q','u_hit.a')),{**EMPTY,'nets':[{'name':n['name'],'from':'u_cnt.q','to':['u_hit.a']}]})
  self.assertEqual(sorted(pick(BOTH,*[wire(BOTH,'u_cnt.q',x) for x in n['sinks']])['nets'][0]['to']),sorted(n['sinks']))
 def test_net_name_and_dot_are_the_whole_net(self):
  s=edit.apply(BOTH,[{'op':'name_net','from':'u_cnt.q','name':'count'}],0)['text'];sinks=D.load(s,0)['nets'];sinks=next(n['sinks'] for n in sinks if n['driver']=='u_cnt.q')
  w=wire(s,'u_cnt.q','top.q');label=added(s,f'<object id="lab" label="count" rtl_kind="net_label"><mxCell vertex="1" parent="{w}"/></object>')
  self.assertEqual(sorted(pick(label,'lab')['nets'][0]['to']),sorted(sinks));self.assertEqual(pick(label,'lab')['nets'][0]['name'],'count')
  dot=added(s,'<object id="dot" label="" rtl_kind="junction" rtl_net="u_cnt.q"><mxCell vertex="1" parent="1"/></object>');self.assertEqual(sorted(pick(dot,'dot')['nets'][0]['to']),sorted(sinks))
 def test_group_is_what_is_in_it(self):
  u=part(BOTH,'u_cnt')
  s=added(BOTH,'<mxCell id="grp" style="group" vertex="1" parent="1"/>',lambda r:D.cell_of(next(o for o in r if o.get('id')==u)).set('parent','grp'))
  self.assertEqual(pick(s,'grp'),{**EMPTY,'parts':['u_cnt']})
  s=added(s,'<mxCell id="txt" value="write side" vertex="1" parent="grp"/>');self.assertEqual(pick(s,'txt'),{**EMPTY,'boxes':['write side']})   # not the whole group
 def test_box_and_nothing(self):
  s=added(BOTH,'<mxCell id="txt" value="memo" vertex="1" parent="1"/>');self.assertEqual(pick(s,'txt'),{**EMPTY,'boxes':['memo']})
  self.assertIsNone(pick(BOTH));self.assertIsNone(pick(BOTH,'gone','0','1'));self.assertIsNone(sketch.selected(BOTH,'no page',[part(BOTH,'u_cnt')]))
 def test_drawing_with_errors(self):
  s=added(BOTH,f'<mxCell id="loose" edge="1" parent="1" source="{end(BOTH,"u_cnt.q")}"/>')
  self.assertEqual(D.load(s,0),D.load(BOTH,0))  # v1.18.0: the loose wire is left out of the circuit (docs/sketch-wire-decisions.md)
  self.assertEqual(pick(s,'loose',part(s,'u_hit')),{**EMPTY,'parts':['u_hit'],'arrows':[{'from':'u_cnt.q','to':None}]})
 def test_other_page_and_pages_without_id(self):
  u=next(k for k,v in D.index(D.root(BOTH,1))[0].items() if v=='u_and');self.assertEqual(pick(BOTH,u,page=1),{**EMPTY,'page':'is_three','parts':['u_and']})
  t=E.fromstring(BOTH)
  for d in t:d.attrib.pop('id',None)
  s=E.tostring(t,encoding='unicode');self.assertEqual(sketch.selected(s,'made by draw.io',[u],1)['parts'],['u_and']);self.assertIsNone(sketch.selected(BOTH,'other id',[u],1))

class Told(unittest.TestCase):
 def setUp(self):self.old=assist.LIVE;assist.LIVE=Live();self.addCleanup(setattr,assist,'LIVE',self.old)
 def send(self,ids,text=BOTH):return assist.publish({'session':'s','text':text,'page':1,'scenario':assist.NO_SCENARIO,'selection':ids and {'page':pid(BOTH),'index':0,'ids':ids}})['selected']
 def test_status_and_read(self):
  want={**EMPTY,'parts':['u_cnt']};self.assertEqual(self.send([part(BOTH,'u_cnt')]),want)   # the browser shows the same
  for do in ('status','read'):
   r=assist.ask({'do':do},[]);self.assertEqual(r['selected'],want);self.assertEqual(r['page'],'is_three')   # the selection may be on another page than the target
  a=assist.ask({'do':'status'},[])['revision'];self.send(None);b=assist.ask({'do':'status'},[]);self.assertIsNone(b['selected']);self.assertEqual(a,b['revision'])
 def test_strange_input(self):
  for q in ({'ids':'x'},{'ids':[]},'x',None):self.assertIsNone(assist.publish({'session':'s','text':BOTH,'page':0,'selection':q})['selected'])
  self.assertIsNone(self.send(['a'],'no xml'))

class Above(unittest.TestCase):
 def f(self,text,ops,page='is_three'):return carry(text,{'page':page,'ops':ops})[1]
 def test_broken_use_is_found(self):
  for ops,part_of in (([{'op':'set_port','name':'a','width':3}],'Width mismatch'),([{'op':'rename','name':'top.y','to':'z'}],'u_hit.y'),([{'op':'add_port','name':'b','direction':'input'}],'Unconnected u_hit.b')):
   e=self.f(BOTH,ops)['errors'];self.assertTrue(any(x.startswith(TOP+': ') and part_of in x for x in e),e)
 def test_symbol_out_of_date_is_a_warning(self):
  r=self.f(BOTH,[{'op':'add_port','name':'o','direction':'output'},{'op':'connect','from':'u_and.y','to':'top.o'}]);self.assertEqual(r['errors'],[]);self.assertTrue(any(w.startswith(TOP+': ') and 'u_hit' in w for w in r['warnings']),r['warnings'])
 def test_change_inside_is_silent(self):
  r=self.f(BOTH,[{'op':'rename','name':'u_and','to':'u_all'}]);self.assertEqual((r['errors'],[w for w in r['warnings'] if w.startswith(TOP)]),([],[]))
 def test_errors_from_before_are_not_blamed(self):
  s=edit.apply(BOTH,[{'op':'disconnect','to':'u_cnt.en'}],0)['text'];self.assertTrue(assist.check(s,0)['errors']);self.assertEqual(self.f(s,[{'op':'rename','name':'u_and','to':'u_all'}])['errors'],[])
 def test_through_a_page_between(self):
  s=carry(COUNTER,{'new_pages':[PAGE,{'name':'wrap','ops':WRAP}],'ops':[{**o,'module':'wrap'} if 'module' in o else o for o in USE]})[0]['text'];k=names(s).index('is_three')
  self.assertEqual([names(s)[i] for i in D.users(s,k)],[TOP,'wrap']);self.assertEqual(D.users(s,0),[])
  self.assertTrue(any(x.startswith('wrap: ') for x in self.f(s,[{'op':'set_port','name':'a','width':3}])['errors']))

class Versions(unittest.TestCase):
 def test_one_version(self):
  F=Path(__file__).parents[1]/'frontend';a,p,h=((F/n).read_text(encoding='utf-8') for n in ('app.js','drawio-plugin.js','index.html'))
  self.assertEqual(re.search(r'const PLUGIN=(\d+)',a)[1],re.search(r'var VERSION = (\d+)',p)[1])
  self.assertEqual(len(set(re.findall(r'v(?:=)?(\d+\.\d+\.\d+)',h+a.splitlines()[0]))),1)
 def test_browser_asks_for_changed_files(self):
  from test_server import Server
  base=Server.start(self,None)
  with urllib.request.urlopen(base+'/drawio-plugin.js?v=7') as r:self.assertEqual(r.headers['Cache-Control'],'no-cache');last=r.headers['Last-Modified']
  with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(urllib.request.Request(base+'/drawio-plugin.js?v=7',headers={'If-Modified-Since':last}))
  self.assertEqual(e.exception.code,304);e.exception.close()

if __name__=='__main__':unittest.main()
