const $=id=>document.getElementById(id), frame=$('editor');let xml='',ready=false, symbolModule=null, circuitXML='',lastVcd=null,lastRTL=null;
let url=null;
// Editor: ?editor=URL, else the same-origin draw.io served by server.py --drawio, else hosted embed.diagrams.net.
async function editorURL(){let base=new URLSearchParams(location.search).get('editor');if(!base){try{base=(await api('config')).drawio}catch(e){}}const u=new URL(base||'https://embed.diagrams.net/',location.href);for(const [k,v] of Object.entries({embed:'1',proto:'json',spin:'1',libraries:'1',saveAndExit:'0',noExitBtn:'1'}))u.searchParams.set(k,v);return u}
function post(o){frame.contentWindow.postMessage(JSON.stringify(o),url.origin)}
async function api(path,b){let r=await fetch('/api/'+path,b===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});let j=await r.json();if(!r.ok)throw Error(j.error);return j}
function status(s){$('status').textContent=s}function show(x){$('result').textContent=typeof x==='string'?x:JSON.stringify(x,null,2)}
function load(s){xml=s;refreshPages();if(ready)post({action:'load',xml,autosave:1})}
async function sample(){load((await api('export',{design:await api('example?name='+encodeURIComponent($('example').value||'demo'))})).text)}
api('examples').then(names=>{for(const n of names){const o=document.createElement('option');o.value=o.textContent=n;$('example').append(o)}$('example').value='demo'}).catch(()=>{});

// --- draw.io bridge -------------------------------------------------------------------------
// bridge=true: RTL bridge plugin (drawio-plugin.js) is running in the frame; edits are undoable.
// Otherwise edits use the official "merge" action: earlier undo history and view are kept,
// but draw.io does not record the merged change itself as undoable.
let bridge=false,seq=0;const pending=new Map(),waiters=[];
function sameOrigin(){return url&&url.origin===location.origin}
function setMode(){$('mode').textContent=bridge?'Undo対応 (RTL plugin)':sameOrigin()?'plugin 読込中…':'互換モード: 部品追加・外観更新はUndo不可';$('mode').title=bridge?'部品追加・外観更新を draw.io の Undo/Redo で戻せます':'server.py --drawio DIR で draw.io を同一オリジン配信すると Undo 対応になります'}
function injectPlugin(){try{const s=frame.contentDocument.createElement('script');s.src=new URL('drawio-plugin.js',location.href).href;s.onerror=()=>status('draw.io plugin load failed');frame.contentDocument.head.appendChild(s)}catch(e){status('draw.io plugin injection failed: '+e.message)}}
function call(op,args={}){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error('draw.io plugin timeout: '+op))},15000);pending.set(id,{resolve,reject,timer});frame.contentWindow.postMessage({rtl:{...args,id,op}},location.origin)})}
function onBridge(m){if(m.event==='ready'){bridge=true;setMode();return}const p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.ok?p.resolve(m.result):p.reject(Error(m.error))}
function once(event){return new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('draw.io timeout: '+event)),15000);waiters.push({event,resolve:m=>{clearTimeout(timer);m.error?reject(Error(String(m.error))):resolve(m)}})})}
window.addEventListener('message',e=>{if(!url||e.source!==frame.contentWindow||e.origin!==url.origin)return;let m;try{m=typeof e.data==='string'?JSON.parse(e.data):e.data}catch{return}if(!m)return;if(m.rtl){if(e.origin===location.origin)onBridge(m.rtl);return}
 for(let i=waiters.length-1;i>=0;i--)if(waiters[i].event===m.event){waiters[i].resolve(m);waiters.splice(i,1)}
 if(m.event==='init'){ready=true;post({action:'load',xml,autosave:1});status('draw.io ready');if(sameOrigin())injectPlugin()}if(['save','autosave'].includes(m.event)&&typeof m.xml==='string'){xml=m.xml;refreshPages();status('編集内容同期済み')}});
// Connectivity view of the IR (layout coordinates excluded) used to confirm an applied edit.
async function logicalIR(text){const d=await api('import',{text,page:page()});for(const o of [...d.ports,...d.instances]){delete o.x;delete o.y}return JSON.stringify(d)}
// Apply a server-side transform without reloading the document. compute(base) returns the new XML or null.
// Edits are serialized so each one reads the result of the previous one.
let editChain=Promise.resolve();
function applyEdit(compute){const r=editChain.then(()=>applyEditNow(compute));editChain=r.catch(()=>{});return r}
async function applyEditNow(compute){
 if(!ready||symbolModule)throw Error('Editor not ready');
 const base=bridge?(await call('getXml')).xml:xml;
 const next=await compute(base);if(next==null)return false;
 if(bridge){const r=await call('apply',{base,next});if(!r.changed)return false;xml=r.xml;refreshPages()}
 else{if(xml!==base)throw Error('Diagram changed; retry');const done=once('merge');post({action:'merge',xml:next});await done;xml=next;refreshPages()}
 if(await logicalIR(xml)!==await logicalIR(next))status('警告: 適用後の論理接続がサーバー結果と一致しません（同時編集の可能性）');
 return true}

function download(name,text){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
async function design(){if(symbolModule)throw Error('回路に戻ってから実行してください');if(!ready)throw Error('Editor not ready');return api('import',{text:xml,page:page()})}
function bind(id,fn){$(id).onclick=async()=>{try{await fn()}catch(e){status('Error');show(e.message)}}}
bind('sample',()=>{if(symbolModule)throw Error('回路に戻ってください');return sample()});bind('open',()=>{if(symbolModule)throw Error('回路に戻ってください');$('file').click()});$('file').onchange=async()=>{if($('file').files[0])load(await $('file').files[0].text())};bind('save',()=>download('design.drawio',xml));bind('lib',async()=>{download('rtl-library.xml',(await api('custom-library')).text);status('draw.io の File → Open Library から読み込む')});bind('check',async()=>{let d=await design();let c=await api('check',{text:xml,page:page()});show({errors:c.errors,warnings:c.warnings,clock_domains:c.clock_domains,implicit:c.implicit,ir:d});status(c.errors.length?'Check: エラー '+c.errors.length:c.warnings.length?'Check: 警告 '+c.warnings.length:'Check: OK')});bind('rtl',async()=>{let r=await api('rtl',{design:await design()});show(r.text);lastRTL=r.text;$('sv').disabled=false});bind('run',async()=>{lastVcd=null;$('vcd').disabled=true;let r=await api('simulate',{design:await design(),scenario:JSON.parse($('scenario').value)});show(r.tb);wave(r.signals);lastVcd=r.vcd;$('vcd').disabled=false;status('Run 完了')});
function wave(signals){let max=Math.max(1,...signals.flatMap(s=>s.events.map(e=>e[0]))),ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');svg.setAttribute('width',1000);svg.setAttribute('height',signals.length*32+20);function el(tag,attrs,text){let n=document.createElementNS(ns,tag);for(let k in attrs)n.setAttribute(k,attrs[k]);if(text!==undefined)n.textContent=text;svg.append(n)}signals.forEach((s,i)=>{let y=i*32+20;el('text',{x:5,y},s.name);s.events.forEach(([t,v],j)=>{let x=240+740*t/max,x2=240+740*(s.events[j+1]?.[0]??max)/max;let yy=y+(v==='1'?-10:v==='0'?8:0);el('line',{x1:x,x2,y1:yy,y2:yy,stroke:'#174d82','stroke-width':2});if(j){let p=s.events[j-1][1];el('line',{x1:x,x2:x,y1:y+(p==='1'?-10:p==='0'?8:0),y2:yy,stroke:'#174d82'})}if(v.length>1||/[xz]/i.test(v))el('text',{x:x+2,y:yy-3,'font-size':10},v)})});$('wave').replaceChildren(svg)}
Promise.all([editorURL(),sample()]).then(([u])=>{url=u;setMode();frame.src=url.href}).catch(e=>show(e.message));

api('library').then(lib=>{for(const [key,m] of Object.entries(lib)){let o=document.createElement('option');o.value=key;o.textContent=m.label;$('module').append(o)}}).catch(e=>show(e.message));
function mode(active){for(const id of ['sample','example','open','check','rtl','run','editSymbol','module','insert','page','sync','colors'])$(id).disabled=active;for(const id of ['saveSymbol','back'])$(id).disabled=!active}
bind('editSymbol',async()=>{if(!ready||symbolModule)throw Error('Editor not ready');let m=$('module').value;let result=await api('symbol',{module:m});circuitXML=xml;symbolModule=m;mode(true);load(result.text);show('部品本体のスタイル・サイズ・ピン位置を編集。元のRTLピンは削除しないでください。編集同期後に形状登録を押してください。')});
bind('saveSymbol',async()=>{if(!symbolModule)return;show(await api('register-symbol',{module:symbolModule,text:xml}));status('形状登録済み。RTL部品ライブラリを再取得してください')});
bind('back',()=>{if(!symbolModule)return;symbolModule=null;mode(false);load(circuitXML);status('回路編集に復帰')});

function page(){return Number($('page').value||0)}
async function refreshPages(){let snapshot=xml;try{let ps=await api('pages',{text:snapshot});if(snapshot!==xml)return;let old=$('page').selectedOptions[0]?.textContent; $('page').replaceChildren(...ps.map(p=>{let o=document.createElement('option');o.value=p.index;o.textContent=p.name;return o}));let match=ps.find(p=>p.name===old)||ps.find(p=>p.name==='RTL')||ps[0];if(match)$('page').value=match.index}catch(e){status(e.message)}}
bind('vcd',()=>{if(lastVcd!==null)download('wave.vcd',lastVcd)});bind('sv',()=>{if(lastRTL!==null)download('top.sv',lastRTL)});
bind('insert',async()=>{const m=$('module').value;const changed=await applyEdit(async base=>(await api('insert',{text:base,page:page(),module:m})).text);status(changed?'部品追加: '+m:'部品追加: 変更なし')});
bind('colors',async()=>{let r=null;await applyEdit(async base=>{r=await api('clock-colors',{text:base,page:page()});return r.count?r.text:null});status('クロック色分け: '+r.count+' 箇所');if(r.count)show(r.changes)});
bind('sync',async()=>{let count=0;await applyEdit(async base=>{const r=await api('sync',{text:base,page:page()});count=r.count;return r.count?r.text:null});status('外観更新: '+count)});
