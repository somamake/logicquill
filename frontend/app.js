// RTL Playground v1.0.0 front end. draw.io (iframe) is the editor; this page only adds the RTL commands
// around it. Parts are placed from draw.io's own "RTL 部品" palette, registered with the embed "configure" action.
const $=id=>document.getElementById(id), frame=$('editor');
let xml='',ready=false,url=null,symbolModule=null,circuitXML='',lastVcd=null,lastRTL=null,paletteEntries=[],lib={};

async function api(path,b){const r=await fetch('/api/'+path,b===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});const j=await r.json();if(!r.ok)throw Error(j.error);return j}
function status(s){$('status').textContent=s;$('status').title=s}
function message(text){const m=$('message');if(!text){m.hidden=true;return}m.querySelector('span').textContent=text;m.hidden=false}
$('message').querySelector('button').onclick=()=>message(null);
function bind(id,fn){$(id).onclick=async()=>{try{message(null);await fn()}catch(e){status('エラー');message(e.message)}}}
function download(name,text){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
function el(tag,attrs={},...kids){const n=document.createElement(tag);for(const [k,v] of Object.entries(attrs)){if(k==='class')n.className=v;else if(k==='text')n.textContent=v;else n.setAttribute(k,v)}n.append(...kids);return n}

// --- editor URL ---------------------------------------------------------------------------
// ?editor=URL, else the same-origin draw.io served by server.py --drawio, else hosted embed.diagrams.net.
async function editorURL(){let base=new URLSearchParams(location.search).get('editor');if(!base){try{base=(await api('config')).drawio}catch(e){}}
 const u=new URL(base||'https://embed.diagrams.net/',location.href);
 for(const [k,v] of Object.entries({embed:'1',proto:'json',spin:'1',libraries:'1',configure:'1',saveAndExit:'0',noExitBtn:'1'}))u.searchParams.set(k,v);return u}
function post(o){frame.contentWindow.postMessage(JSON.stringify(o),url.origin)}
// Answer to draw.io's "configure" event: the RTL parts become a normal draw.io palette.
function paletteConfig(){return {libraries:[{title:{main:'RTL'},entries:[{id:'rtl',title:{main:'RTL 部品'},desc:{main:'RTL Playground の部品'},libs:[{title:{main:'RTL 部品'},expand:1,data:paletteEntries}]}]}],defaultLibraries:'general;rtl',
 // Schematic wires: orthogonal, no arrowheads (ANSI); applies to wires the user draws.
 defaultEdgeStyle:{edgeStyle:'orthogonalEdgeStyle',rounded:'0',endArrow:'none',html:'0'}}}

function load(s){xml=s;refreshPages();if(ready)post({action:'load',xml,autosave:1})}
// A sample brings its own simulation scenario (examples/scenarios/<name>.json) into the シナリオ tab.
async function sample(){const r=await api('example-file?name='+encodeURIComponent($('example').value||'demo'));load(r.text);if(r.scenario)$('scenario').value=JSON.stringify(r.scenario)}
api('examples').then(names=>{for(const n of names)$('example').append(el('option',{value:n,text:n}));$('example').value='demo'}).catch(()=>{});

// --- draw.io bridge -----------------------------------------------------------------------
// bridge=true: the RTL bridge plugin (drawio-plugin.js) runs in the frame and edits are undoable.
// Otherwise edits use the official "merge" action: earlier undo history and view are kept,
// but draw.io does not record the merged change itself as undoable.
let bridge=false,seq=0;const pending=new Map(),waiters=[];
function sameOrigin(){return url&&url.origin===location.origin}
function setMode(){const m=$('mode');m.textContent=bridge?'Undo対応 (RTL plugin)':sameOrigin()?'plugin 読込中…':'互換モード: 整える・外観更新はUndo不可';m.classList.toggle('compat',!bridge);m.title=bridge?'図面を整える・外観更新を draw.io の Undo/Redo で戻せます':'server.py --drawio DIR で draw.io を同一オリジン配信すると Undo 対応になります'}
function injectPlugin(){try{const s=frame.contentDocument.createElement('script');s.src=new URL('drawio-plugin.js',location.href).href;s.onerror=()=>status('draw.io plugin の読込に失敗');frame.contentDocument.head.appendChild(s)}catch(e){status('draw.io plugin の組込に失敗: '+e.message)}}
function call(op,args={}){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error('draw.io plugin timeout: '+op))},15000);pending.set(id,{resolve,reject,timer});frame.contentWindow.postMessage({rtl:{...args,id,op}},location.origin)})}
function onBridge(m){if(m.event==='ready'){bridge=true;setMode();return}const p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.ok?p.resolve(m.result):p.reject(Error(m.error))}
function once(event){return new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('draw.io timeout: '+event)),15000);waiters.push({event,resolve:m=>{clearTimeout(timer);m.error?reject(Error(String(m.error))):resolve(m)}})})}
window.addEventListener('message',e=>{
 if(!url||e.source!==frame.contentWindow||e.origin!==url.origin)return;
 let m;try{m=typeof e.data==='string'?JSON.parse(e.data):e.data}catch{return}if(!m)return;
 if(m.rtl){if(e.origin===location.origin)onBridge(m.rtl);return}
 for(let i=waiters.length-1;i>=0;i--)if(waiters[i].event===m.event){waiters[i].resolve(m);waiters.splice(i,1)}
 if(m.event==='configure')post({action:'configure',config:paletteConfig()});
 if(m.event==='init'){ready=true;post({action:'load',xml,autosave:1});status('draw.io 準備完了');if(sameOrigin())injectPlugin()}
 if(['save','autosave'].includes(m.event)&&typeof m.xml==='string'){xml=m.xml;refreshPages();status('編集内容同期済み');scheduleCheck()}});

// Connectivity view of the IR (layout coordinates excluded) used to confirm an applied edit.
async function logicalIR(text){const d=await api('import',{text,page:page()});for(const o of [...d.ports,...d.instances]){delete o.x;delete o.y}return JSON.stringify(d)}
// Apply a server-side transform without reloading the document. compute(base) returns the new XML or null.
// Edits are serialized so each one reads the result of the previous one.
let editChain=Promise.resolve();
function applyEdit(compute,opts={}){const r=editChain.then(()=>applyEditNow(compute,opts));editChain=r.catch(()=>{});return r}
async function applyEditNow(compute,opts){
 if(!ready||symbolModule)throw Error('エディタの準備ができていません');
 const base=bridge?(await call('getXml')).xml:xml;
 const next=await compute(base);if(next==null)return false;
 if(bridge){const r=await call('apply',{base,next,merge:!!opts.merge});if(!r.changed)return false;xml=r.xml;refreshPages()}
 else{if(xml!==base)throw Error('図面が変更されました。もう一度実行してください');
  // draw.io's merge diffs against its "shadow" copy (the last loaded/merged document), not the live model,
  // so changes to cells added since then (e.g. parts placed from the palette) would be dropped.
  // Merging the current document first brings the shadow up to date without changing the model.
  for(const m of [base,next]){const done=once('merge');post({action:'merge',xml:m});await done}
  xml=next;refreshPages()}
 if(await logicalIR(xml)!==await logicalIR(next))message('警告: 適用後の論理接続がサーバー結果と一致しません（同時編集の可能性）');
 return true}

function page(){return Number($('page').value||0)}
// Wire paths as draw.io drew them (bridge mode only): used to place junction dots. select: show the page if needed.
async function routes(select){if(!bridge)return null;try{return (await call('routes',{page:page(),select})).routes}catch(e){return null}}
// The selected page is kept by page id (a renamed page stays selected), else by name.
async function refreshPages(){const snapshot=xml;try{const ps=await api('pages',{text:snapshot});if(snapshot!==xml)return;const sel=$('page').selectedOptions[0],oldId=sel?.dataset.id,old=sel?.textContent;
 $('page').replaceChildren(...ps.map(p=>el('option',{value:p.index,text:p.name,'data-id':p.id||''})));const match=ps.find(p=>oldId&&p.id===oldId)||ps.find(p=>p.name===old)||ps.find(p=>p.name==='RTL')||ps[0];if(match)$('page').value=match.index;await renderModules(snapshot)}catch(e){status(e.message)}}
$('page').onchange=()=>{renderModules(xml).catch(()=>{});scheduleCheck()};
async function design(){if(symbolModule)throw Error('回路に戻ってから実行してください');if(!ready)throw Error('エディタの準備ができていません');return api('import',{text:xml,page:page()})}

// --- tabs and splitter --------------------------------------------------------------------
function tab(name){for(const b of document.querySelectorAll('[role=tab]'))b.setAttribute('aria-selected',String(b.dataset.tab===name));for(const p of document.querySelectorAll('[data-panel]'))p.hidden=p.dataset.panel!==name;if(name==='wave')drawWave()}
for(const b of document.querySelectorAll('[role=tab]'))b.onclick=()=>tab(b.dataset.tab);
function dockHeight(h){const max=document.querySelector('.main').clientHeight-160;$('dock').style.height=Math.max(80,Math.min(max,h))+'px'}
$('splitter').onpointerdown=e=>{e.preventDefault();$('dragShield').hidden=false;const bottom=document.querySelector('.main').getBoundingClientRect().bottom;
 const move=ev=>dockHeight(bottom-ev.clientY),up=()=>{$('dragShield').hidden=true;removeEventListener('pointermove',move);removeEventListener('pointerup',up);drawWave()};
 addEventListener('pointermove',move);addEventListener('pointerup',up)};
$('splitter').onkeydown=e=>{const d={ArrowUp:24,ArrowDown:-24}[e.key];if(d){e.preventDefault();dockHeight($('dock').clientHeight+d)}};

// --- side panel: parts and clock domains ---------------------------------------------------
function portsSummary(m){const pin=p=>(p.role==='clock'?'▷':'')+p.name+(p.width!==1?'['+p.width+']':'');
 return m.ports.filter(p=>p.direction==='input').map(pin).join(' ')+' → '+m.ports.filter(p=>p.direction!=='input').map(pin).join(' ')}
function renderParts(){$('parts').replaceChildren(...Object.entries(lib).map(([key,m])=>{
 const verified=m.verification==='pass';
 const edit=el('button',{class:'btn sm',title:'部品形状を draw.io で編集','data-module':key,text:'形状'});
 edit.onclick=async()=>{try{message(null);await editSymbol(key)}catch(e){message(e.message)}};
 return el('li',{'data-module':key},el('div',{class:'info'},el('div',{text:m.label+'  '},el('span',{class:'muted small',text:key})),el('div',{class:'ports',title:portsSummary(m),text:portsSummary(m)}),el('span',{class:'tag'+(verified?' ok':''),text:verified?'検証済み':'未検証'})),edit)}))}
// Modules of this file (other pages with RTL ports/parts), placed on the selected page with 置く.
async function renderModules(snapshot){if(symbolModule)return;const ms=await api('file-modules',{text:snapshot,page:page()});if(snapshot!==xml)return;
 $('modules').replaceChildren(...(ms.length?ms.map(m=>{const put=el('button',{class:'btn sm',title:m.error||'選択中のページに置く','data-module':m.name,text:'置く'});put.disabled=!!m.error;
  put.onclick=async()=>{try{message(null);if(!await applyEdit(async base=>(await api('insert',{text:base,page:page(),module:m.name})).text))return;status('置きました: '+m.name);await runCheck().catch(()=>{})}catch(e){message(e.message)}};
  return el('li',{'data-module':m.name},el('div',{class:'info'},el('div',{text:m.name}),el('div',{class:'ports',title:portsSummary(m),text:m.error||portsSummary(m)})),put)}):[el('li',{class:'muted small',text:'ほかのページに回路を描くとモジュールとして置けます'})]))}
function swatch(color){const s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('width',12);s.setAttribute('height',12);s.innerHTML=`<path d="M6 1L11 11H1z" fill="${color||'#999'}"/>`;return s}
function renderDomains(c){const items=Object.entries(c.clock_domains).map(([name,v])=>el('li',{},swatch(v.color),el('span',{class:'mono',text:name+(v.derived?'（派生）':'')}),el('span',{class:'count',text:v.pins.length+' ピン'})));
 $('domains').replaceChildren(...(items.length?items:[el('li',{class:'muted',text:'クロックなし'})]))}

// --- Check -------------------------------------------------------------------------------
function renderCheck(c){
 const n=c.errors.length+c.warnings.length,b=$('checkBadge');b.hidden=!n;b.textContent=n;b.classList.toggle('err',c.errors.length>0);
 const left=el('div',{},el('h3',{text:'検証結果'}),...c.errors.map(t=>el('div',{class:'item err',text:t})),...c.warnings.map(t=>el('div',{class:'item warn',text:t})));
 if(!n)left.append(el('div',{class:'item ok',text:'問題はありません'}));
 if(c.warnings.some(t=>t.startsWith('要整理: ')))left.append(el('p',{class:'small muted',text:'「要整理」は「図面を整える」で解消できます（1 回の Undo で戻せます）。'}));
 const right=el('div',{},el('h3',{text:'クロック系統'}));
 for(const [name,v] of Object.entries(c.clock_domains))right.append(el('div',{class:'item'},swatch(v.color),el('strong',{class:'mono',text:' '+name}),el('span',{class:'muted',text:(v.derived?'（派生）':'')+'  '+v.pins.join(', ')})));
 for(const [name,pins] of Object.entries(c.resets))right.append(el('div',{class:'item'},el('strong',{class:'mono',text:'リセット '+name}),el('span',{class:'muted',text:'  '+pins.join(', ')})));
 if(c.implicit.length)right.append(el('p',{class:'small muted',text:'暗黙接続: '+c.implicit.join(', ')}));
 $('checkView').replaceChildren(left,right);renderDomains(c)}
async function runCheck(){const c=await api('check',{text:xml,page:page(),routes:await routes(false)});renderCheck(c);return c}
let checkTimer=null;
function scheduleCheck(){clearTimeout(checkTimer);checkTimer=setTimeout(()=>{if(!symbolModule&&xml)runCheck().catch(()=>{})},800)}

// --- commands ----------------------------------------------------------------------------
bind('sample',()=>{if(symbolModule)throw Error('回路に戻ってください');return sample()});
bind('open',()=>{if(symbolModule)throw Error('回路に戻ってください');$('file').click()});
$('file').onchange=async()=>{if($('file').files[0])load(await $('file').files[0].text())};
bind('save',()=>download('design.drawio',xml));
bind('lib',async()=>{download('rtl-library.xml',(await api('custom-library')).text);status('draw.io の ファイル → ライブラリを開く で読み込めます')});
bind('check',async()=>{await design();const c=await runCheck();tab('check');status(c.errors.length?'Check: エラー '+c.errors.length:c.warnings.length?'Check: 警告 '+c.warnings.length:'Check: OK')});
bind('rtl',async()=>{const r=await api('rtl',{design:await design()});lastRTL=r.text;$('rtlText').textContent=r.text;$('sv').disabled=false;tab('rtlview');status('RTL 生成完了')});
bind('tidy',async()=>{let r=null;await applyEdit(async base=>{r=await api('tidy',{text:base,page:page(),routes:await routes(true)});return r.count?r.text:null});
 let count=r.count;
 // Junction dots depend on how draw.io routes the wires after the edit: a second pass, folded into the same undo step.
 if(bridge&&count){await applyEdit(async base=>{const r2=await api('tidy',{text:base,page:page(),routes:await routes(true)});count+=r2.count;return r2.count?r2.text:null},{merge:true})}
 status((count?'図面を整える: '+count+' 件':'図面を整える: 変更なし')+(r.junctions?'':'（分岐点の黒丸は Undo 対応モードでのみ更新）'));await runCheck().catch(()=>{})});
bind('sync',async()=>{let count=0;await applyEdit(async base=>{const r=await api('sync',{text:base,page:page()});count=r.count;return r.count?r.text:null});status('外観更新: '+count)});
bind('vcd',()=>{if(lastVcd!==null)download('wave.vcd',lastVcd)});
bind('sv',()=>{if(lastRTL!==null)download('top.sv',lastRTL)});
bind('run',async()=>{
 let scenario;try{scenario=JSON.parse($('scenario').value)}catch(e){tab('scenario');throw Error('シナリオ JSON が不正です: '+e.message)}
 lastVcd=null;$('vcd').disabled=true;status('シミュレーション実行中…');
 const r=await api('simulate',{design:await design(),scenario});
 $('tbText').textContent=r.tb;lastVcd=r.vcd;$('vcd').disabled=false;
 sim={waves:r.waves,scale:r.timescale_ps/1000,end:r.end,cursor:null};zoom=null;
 $('runInfo').textContent=`${scenario.cycles??''} サイクル · ${r.end} ns · ${r.waves.filter(w=>w.group==='port'||w.group==='net').length} 信号`;
 tab('wave');status('シミュレーション完了')});

// --- symbol editing ----------------------------------------------------------------------
function symbolMode(active){for(const id of ['sample','example','open','save','check','rtl','run','page','sync','tidy','lib'])$(id).disabled=active;
 for(const b of $('parts').querySelectorAll('button'))b.disabled=active;for(const b of $('modules').querySelectorAll('button'))b.disabled=active;$('symbolBar').hidden=!active}
async function editSymbol(m){if(!ready||symbolModule)throw Error('エディタの準備ができていません');const r=await api('symbol',{module:m});circuitXML=xml;symbolModule=m;$('symbolName').textContent=lib[m]?.label||m;symbolMode(true);load(r.text);status('部品形状編集中: '+m)}
bind('saveSymbol',async()=>{if(!symbolModule)return;const r=await api('register-symbol',{module:symbolModule,text:xml});
 status('形状登録済み');message(['形状を登録しました。既存の部品へは「外観更新」で反映、パレットへはページ再読み込みで反映されます。',...(r.warnings||[])].join('\n'))});
bind('back',()=>{if(!symbolModule)return;symbolModule=null;symbolMode(false);load(circuitXML);status('回路編集に復帰')});

// --- waveform viewer ---------------------------------------------------------------------
// Times from the server are in timescale units; the viewer works in ns.
let sim=null,zoom=null;const ROW=28,GROUP=22,HEAD=22,NS='http://www.w3.org/2000/svg';
const GROUPS={port:'ポート',net:'内部ネット',alias:'別名（ポートと同じ信号）',internal:'部品内部',hier:'下位モジュール'};
function hex(v,width){if(/[xz]/i.test(v))return v.length===1?v:v.toUpperCase().includes('X')?'X':'Z';const n=BigInt('0b'+(v||'0'));return width>1?n.toString(16).toUpperCase():n.toString()}
function valueAt(w,t){let v=null;for(const [et,ev] of w.events){if(et*sim.scale<=t)v=ev;else break}return v===null?'':hex(v,w.width)}
function niceStep(raw){const p=10**Math.floor(Math.log10(raw));return [1,2,5,10].map(k=>k*p).find(s=>s>=raw)}
function drawWave(){
 const box=$('wave');if(!sim||box.closest('[hidden]'))return;
 const show=$('showInternal').checked,hier=$('showHier').checked,list=sim.waves.filter(w=>w.group==='port'||w.group==='net'||(w.group==='hier'?hier:show));
 const width=Math.max(200,box.clientWidth-224);if(zoom===null)zoom=width/Math.max(1,sim.end);
 const W=Math.ceil(sim.end*zoom)+20,names=el('div',{class:'names'},el('div',{class:'head'}));
 const svg=document.createElementNS(NS,'svg'),add=(tag,a,text)=>{const n=document.createElementNS(NS,tag);for(const k in a)n.setAttribute(k,a[k]);if(text!==undefined)n.textContent=text;svg.append(n);return n};
 const x=t=>4+t*zoom;let y=HEAD;
 const step=niceStep(70/zoom);for(let t=0;t<=sim.end;t+=step){add('line',{x1:x(t),x2:x(t),y1:HEAD-6,y2:9999,stroke:'#eef0f3'});add('text',{x:x(t)+2,y:14,'font-size':10,fill:'#5b6676'},t+' ns')}
 for(const g of Object.keys(GROUPS)){const ws=list.filter(w=>w.group===g);if(!ws.length)continue;
  names.append(el('div',{class:'group',text:GROUPS[g]}));y+=GROUP;
  for(const w of ws){
   const row=el('div',{class:'row','data-signal':w.name},el('span',{class:'n',title:w.name,text:w.name+(w.width>1?`[${w.width-1}:0]`:'')}));
   if(w.alias_of)row.append(el('span',{class:'alias',text:'= '+w.alias_of}));
   if(sim.cursor!==null)row.append(el('span',{class:'v',text:valueAt(w,sim.cursor)}));
   names.append(row);
   const hi=y+6,lo=y+ROW-6,mid=y+ROW/2,ev=w.events.map(([t,v])=>[t*sim.scale,v]);
   ev.forEach(([t,v],j)=>{const x1=x(t),x2=x(j+1<ev.length?ev[j+1][0]:sim.end),bad=/[xz]/i.test(v),col=bad?'#c0392b':'#0b5cad';
    if(w.width===1&&!bad){const yy=v==='1'?hi:lo;add('line',{x1,x2,y1:yy,y2:yy,stroke:col,'stroke-width':1.5});if(j){const p=ev[j-1][1];if(p!==v)add('line',{x1,x2:x1,y1:hi,y2:lo,stroke:col,'stroke-width':1.5})}}
    else{add('path',{d:`M${x1} ${mid}L${x1+3} ${hi}H${x2-3}L${x2} ${mid}L${x2-3} ${lo}H${x1+3}Z`,fill:bad?'#fdecec':'#eaf1fa',stroke:col});if(x2-x1>18)add('text',{x:x1+5,y:mid+4,'font-size':11,'font-family':'monospace',fill:'#1c2430'},hex(v,w.width))}});
   y+=ROW}}
 if(sim.cursor!==null)add('line',{x1:x(sim.cursor),x2:x(sim.cursor),y1:HEAD-6,y2:y,stroke:'#d35400','stroke-dasharray':'3 2'});
 svg.setAttribute('width',W);svg.setAttribute('height',y+4);
 svg.onclick=e=>{const r=svg.getBoundingClientRect();sim.cursor=Math.max(0,Math.min(sim.end,(e.clientX-r.left-4)/zoom));$('cursorTime').textContent=sim.cursor.toFixed(1)+' ns';drawWave()};
 const scroll=box.scrollLeft;box.replaceChildren(names,svg);box.scrollLeft=scroll}
$('zoomIn').onclick=()=>{if(sim){zoom*=1.5;drawWave()}};
$('zoomOut').onclick=()=>{if(sim){zoom/=1.5;drawWave()}};
$('zoomFit').onclick=()=>{if(sim){zoom=null;drawWave()}};
$('showInternal').onchange=drawWave;$('showHier').onchange=drawWave;
addEventListener('resize',()=>drawWave());

// --- start-up ----------------------------------------------------------------------------
// The palette entries must be known before draw.io asks for its configuration.
api('library').then(l=>{lib=l;renderParts()}).catch(e=>message(e.message));
Promise.all([editorURL(),sample(),api('library-entries').then(e=>{paletteEntries=e})]).then(([u])=>{url=u;setMode();frame.src=url.href}).catch(e=>message(e.message));
