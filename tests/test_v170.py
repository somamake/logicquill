"""v1.7.0: an AI can read any drawing: sketches of boxes and arrows, unfinished circuits."""
import html,unittest,xml.etree.ElementTree as E
import assist
from adapters import drawio as D,sketch
from core.live import Live
from test_v150 import COUNTER
from test_v160 import added,end,part
def box(i,text,x=0,y=0,w=120,h=60,style='rounded=0;html=1;',parent='1'):return f'<mxCell id="{i}" value="{html.escape(text,True)}" style="{style}" vertex="1" parent="{parent}"><mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>'
def arrow(i,a=None,b=None,text='',style='',points=''):
 return f'<mxCell id="{i}" value="{text}" style="{style}" edge="1" parent="1"'+(f' source="{a}"' if a else '')+(f' target="{b}"' if b else '')+f'><mxGeometry relative="1" as="geometry">{points}</mxGeometry></mxCell>'
def point(which,x,y):return f'<mxPoint x="{x}" y="{y}" as="{which}Point"/>'
def page(*cells):return '<mxfile><diagram name="idea" id="idea"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'+''.join(cells)+'</root></mxGraphModel></diagram></mxfile>'
def more(s,*cells):
 for c in cells:s=added(s,c)
 return s
def ask(text,do='read'):
 old=assist.LIVE;assist.LIVE=Live()
 try:assist.publish({'session':'s','text':text,'page':0,'scenario':assist.NO_SCENARIO});return assist.ask({'do':do},[])
 finally:assist.LIVE=old
def by(s):r=sketch.read(s,0);return {b['name']:b for b in r['boxes']},r['arrows']
IDEA=page(box('a','UART 受信'),box('b','<div>FIFO</div><b>深さは未定</b>&nbsp;',200),box('c','解析',400),arrow('e1','a','b','8bit'),arrow('e2','b','c'))

class Sketch(unittest.TestCase):
 def test_boxes_and_arrows(self):
  r=ask(IDEA);self.assertEqual((r['ports'],r['parts'],r['nets']),([],[],[]));self.assertNotIn('problem',r)
  self.assertEqual(r['sketch'],{'boxes':[{'name':'UART 受信','at':[0,0,120,60]},{'name':'FIFO 深さは未定','text':'FIFO\n深さは未定','at':[200,0,120,60]},{'name':'解析','at':[400,0,120,60]}],
   'arrows':[{'from':'UART 受信','to':'FIFO 深さは未定','text':'8bit'},{'from':'FIFO 深さは未定','to':'解析'}]})
 def test_same_or_no_text(self):
  b,_=by(page(box('a','FIFO'),box('b','FIFO',200),box('c','',400),box('d','x'*60,600)));self.assertEqual(list(b),['FIFO','FIFO (2)','(no text)','x'*40+'…']);self.assertEqual(b['x'*40+'…']['text'],'x'*60)
 def test_heads(self):
  a=by(page(box('a','A'),box('b','B',200),arrow('e','a','b',style='endArrow=none;'),arrow('g','a','b',style='startArrow=classic;endArrow=none;'),arrow('h','a','b',style='startArrow=classic;')))[1]
  self.assertEqual(a,[{'from':'A','to':'B','heads':'none'},{'from':'B','to':'A'},{'from':'A','to':'B','heads':'both'}])
 def test_text_on_an_arrow(self):
  s=page(box('a','A'),box('b','B',200),arrow('e','a','b'),'<mxCell id="l" value="valid" style="edgeLabel;" vertex="1" connectable="0" parent="e"><mxGeometry relative="1" as="geometry"/></mxCell>')
  self.assertEqual(by(s),({'A':{'name':'A','at':[0,0,120,60]},'B':{'name':'B','at':[200,0,120,60]}},[{'from':'A','to':'B','text':'valid'}]))
 def test_ends_that_only_touch(self):
  a=by(page(box('a','A'),box('b','B',200),arrow('e',points=point('source',125,30)+point('target',196,30)),arrow('f','a',points=point('target',160,300))))[1]
  self.assertEqual(a,[{'from':None,'from_near':'A','to':None,'to_near':'B'},{'from':'A','to':None}])
 def test_frames(self):
  b,_=by(page(box('f','受信側',0,0,500,300),box('a','A',20,40),box('c','列',600,0,200,200,'swimlane;'),box('d','D',10,40,parent='c'),box('t','そと',600,400)))
  self.assertEqual((b['受信側']['contains'],b['列']['contains'],b['D']['at']),(['A'],['D'],[610,40,120,60]));self.assertNotIn('contains',b['A'])
 def test_every_page_form(self):
  import base64,urllib.parse,zlib
  f=E.fromstring(IDEA);d=f[0];m=d[0];z=zlib.compressobj(wbits=-15);d.remove(m);d.text=base64.b64encode(z.compress(urllib.parse.quote(E.tostring(m,encoding='unicode')).encode())+z.flush()).decode()
  self.assertEqual(sketch.read(E.tostring(f,encoding='unicode'),0),sketch.read(IDEA,0));self.assertEqual(sketch.read(E.tostring(m,encoding='unicode'),0),sketch.read(IDEA,0))
 def test_strange_cells(self):
  s=page(box('a','a < b &amp; c'),'<mxCell id="p" value="P" vertex="1" parent="q"/><mxCell id="q" value="Q" vertex="1" parent="p"/>',arrow('e','gone','a'),arrow('g','e','a'),'<UserObject id="u" label="リンク" link="x"><mxCell vertex="1" parent="1"><mxGeometry x="nan" y="" as="geometry"/></mxCell></UserObject>')
  b,a=by(s);self.assertLessEqual({'P','Q','リンク'},set(b));self.assertEqual(len(a),2)

class Mixed(unittest.TestCase):
 """Circuit and sketch on one page."""
 def circuit(self,r):return {k:r[k] for k in ('ports','parts','nets','implicit')}
 def test_plain_circuit_has_no_sketch(self):self.assertIsNone(ask(COUNTER)['sketch'])
 def test_loose_wires_do_not_hide_the_circuit(self):
  want=self.circuit(ask(COUNTER));u,q=part(COUNTER,'u_cnt'),end(COUNTER,'u_cnt.q')
  for cells,arrows in (((arrow('e',q),),[{'from':'u_cnt.q','to':None}]),((box('b','FIFO',900,0),arrow('e',q,'b')),[{'from':'u_cnt.q','to':'FIFO'}]),((box('b','深さ 4 にする',900,0),arrow('e','b',u)),[{'from':'深さ 4 にする','to':'u_cnt'}])):
   s=more(COUNTER,*cells)
   with self.subTest(arrows):
    r=ask(s);self.assertEqual(self.circuit(r),want);self.assertEqual(r['sketch']['arrows'],arrows)
    if q in cells[-1]:
     # v1.18.0: also Check, RTL and proposals leave the wire out and name it (tests/test_sketch_wire.py)
     self.assertEqual(ask(s,'check')['errors'],[]);self.assertEqual(len([w for w in ask(s,'check')['warnings'] if w.startswith('回路に入れていない線')]),1)
 def test_loose_wire_on_another_page(self):
  from test_v160 import BOTH
  f=E.fromstring(BOTH);r=f[1].find('mxGraphModel/root');pin=next(o.get('id') for o in r if o.get('rtl_kind')=='port');r.append(E.fromstring(arrow('e',pin)));s=E.tostring(f,encoding='unicode')
  self.assertEqual(self.circuit(ask(s)),self.circuit(ask(BOTH)))
 def test_circuit_that_cannot_be_read(self):
  from test_v160 import BOTH
  f=E.fromstring(BOTH);f.append(E.fromstring(E.tostring(f[1])));f[2].set('id','copy');r=ask(more(E.tostring(f,encoding='unicode'),box('b','memo',900)))
  self.assertIn('is_three',r['problem']);self.assertEqual([b['name'] for b in r['sketch']['boxes']],['memo'])
 def test_memo_beside_a_part(self):
  x,y,w,h=sketch.Page(D.root(COUNTER,0)).rect(part(COUNTER,'u_cnt'))
  for dy,near in ((-40,['u_cnt']),(-900,None)):self.assertEqual(ask(more(COUNTER,box('m','3 ビットにする',x,y+dy,80,20,'text;html=1;')))['sketch']['boxes'][0].get('near'),near)
 def test_note_between_boxes(self):
  # v1.7.1: a note between two boxes is beside both, nearest first; a box much farther away is not named
  n=lambda x,y:by(page(box('a','RX Buffer'),box('b','Serializer',200),box('c','遠い箱',200,300),box('n','転送中の更新を禁止する？',x,y,40,20,'text;html=1;')))[0]['転送中の更新を禁止する？'].get('near')
  self.assertEqual(n(135,20),['RX Buffer','Serializer'])     # 15 from RX Buffer, 25 from Serializer
  self.assertEqual(n(145,20),['Serializer','RX Buffer'])     # 25 and 15: nearer first
  self.assertEqual(n(122,20),['RX Buffer'])                  # 2 and 38: Serializer is much farther
  self.assertEqual(n(0,75),['RX Buffer'])                    # just below RX Buffer only
  self.assertIsNone(n(800,800))
 def test_note_beside_many(self):
  boxes=[box(f'b{j}',f'B{j}',j*70,0,60,60) for j in range(6)]
  r=by(page(*boxes,box('n','全部？',0,70,410,20,'text;html=1;')))[0]['全部？']['near'];self.assertEqual(len(r),sketch.MANY)
 def test_frame_around_parts(self):
  x,y,w,h=sketch.Page(D.root(COUNTER,0)).rect(part(COUNTER,'u_cnt'));b=ask(more(COUNTER,box('f','数える側',x-10,y-10,w+20,h+20)))['sketch']['boxes'][0];self.assertEqual(b['contains'],['u_cnt'])
 def test_reading_changes_nothing(self):
  s=more(COUNTER,arrow('e',end(COUNTER,'u_cnt.q')));self.assertNotIn('id="e"',sketch.finished(s));self.assertIn('id="e"',s);self.assertEqual(D.load(sketch.finished(COUNTER),0),D.load(COUNTER,0))

if __name__=='__main__':unittest.main()
