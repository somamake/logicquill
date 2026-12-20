// LogicQuill v1.17.0 front end. draw.io (iframe) is the editor; this page only adds the RTL commands
// around it. Parts are placed from draw.io's own "RTL 部品" palette, registered with the embed "configure" action.
const $=id=>document.getElementById(id), frame=$('editor');
let drawing=null,xml='',ready=false,symbolModule=null,circuitXML='',lastVcd=null,lastRTL=null,paletteEntries=[],lib={};

// Every request names the file of the open drawing, so the server knows which parts/ folder applies.
async function api(path,b){const r=await fetch('/api/'+path,b===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:drawing?.path,...b})});const j=await r.json();if(!r.ok)throw Error(j.error);return j}
function status(s){$('status').textContent=s;$('status').title=s}
function message(text,info=false){const m=$('message');m.classList.toggle('info',info);if(!text){m.hidden=true;return}m.querySelector('span').textContent=text;m.hidden=false}
$('message').querySelector('button').onclick=()=>message(null);
function bind(id,fn){$(id).onclick=async()=>{try{message(null);await fn()}catch(e){status('エラー');message(e.message)}}}
function download(name,text){const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([text],{type:'text/plain'}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}
function el(tag,attrs={},...kids){const n=document.createElement(tag);for(const [k,v] of Object.entries(attrs)){if(k==='class')n.className=v;else if(k==='text')n.textContent=v;else n.setAttribute(k,v)}n.append(...kids);return n}

// --- editor URL ---------------------------------------------------------------------------
// draw.io is always the local copy served by server.py --drawio. stealth: no online services.
const url=new URL('/drawio/?'+new URLSearchParams({embed:'1',proto:'json',spin:'1',libraries:'1',configure:'1',saveAndExit:'0',noExitBtn:'1',stealth:'1'}),location.href);
function post(o){frame.contentWindow.postMessage(JSON.stringify(o),location.origin)}
// Answer to draw.io's "configure" event: the RTL parts become a normal draw.io palette.
function paletteConfig(){return {libraries:[{title:{main:'RTL'},entries:[{id:'rtl',title:{main:'RTL 部品'},desc:{main:'LogicQuill の部品'},libs:[{title:{main:'RTL 部品'},expand:1,data:paletteEntries}]}]}],defaultLibraries:'general;rtl',
 // Schematic wires: orthogonal, no arrowheads (ANSI); applies to wires the user draws.
 defaultEdgeStyle:{edgeStyle:'orthogonalEdgeStyle',rounded:'0',endArrow:'none',html:'0'}}}

// fresh: another document (its recorded target page is selected, and it counts as saved); else the page is kept.
// scenarios: {byId: {page id: scenario}, top: scenario of the page that will be selected}.
function load(s,fresh=false,scenarios={}){xml=s;selection=null;if(fresh){freshPages=true;saved=null;dropProposal();scen=new Map(Object.entries(scenarios.byId||{}));topScenario=scenarios.top||null;onScreen=null}refreshPages();if(ready){awaitLoad=fresh;post({action:'load',xml,autosave:1})}}
// A sample brings its own simulation scenario (examples/scenarios/<name>.json) into the シナリオ tab, and
// those of its other pages (<name>/<page id>.json).
async function sample(){const r=await api('example-file?name='+encodeURIComponent($('example').value||'demo'));suggested=$('example').value||'design';setDrawing(null);load(r.text,true,{byId:Object.fromEntries(Object.entries(r.scenarios||{}).map(([id,s])=>[id,newScenario(JSON.stringify(s))])),top:r.scenario&&newScenario(JSON.stringify(r.scenario))})}
api('examples').then(names=>{for(const n of names)$('example').append(el('option',{value:n,text:n}));$('example').value='demo'}).catch(()=>{});

// --- draw.io bridge -----------------------------------------------------------------------
// The RTL bridge plugin (drawio-plugin.js) runs in the frame: edits are undoable, wire routes can be read and
// the file's modules are shown as a palette. Nothing is editable before it has reported 'ready'.
const PLUGIN=7;  // VERSION in drawio-plugin.js
let seq=0,pluginTimer=null;const pending=new Map();
function injectPlugin(){const failed=()=>{status('エラー');message('draw.io に plugin を組み込めませんでした。draw.io の版を確認してください（動作確認は v32.8.3）')};
 pluginTimer=setTimeout(failed,30000);
 const s=frame.contentDocument.createElement('script');s.src=new URL('drawio-plugin.js?v='+PLUGIN,location.href).href;s.onerror=()=>{clearTimeout(pluginTimer);failed()};frame.contentDocument.head.appendChild(s)}
function call(op,args={}){return new Promise((resolve,reject)=>{const id=++seq,timer=setTimeout(()=>{pending.delete(id);reject(Error('draw.io plugin timeout: '+op))},15000);pending.set(id,{resolve,reject,timer});frame.contentWindow.postMessage({rtl:{...args,id,op}},location.origin)})}
function onBridge(m){
 if(m.event==='ready'){clearTimeout(pluginTimer);if(m.version!==PLUGIN){startError=true;status('エラー');message(`ブラウザに古いファイルが残っています（plugin ${m.version}、必要な版 ${PLUGIN}）。ページを再読み込みしてください。直らないときは、ブラウザのキャッシュを消してください`);return}ready=awaitLoad=true;frame.contentWindow.addEventListener('focus',returned);palettes={};projectParts='';loadParts();if(!startError)message(null);post({action:'load',xml,autosave:1});status('draw.io 準備完了');if(xml)refreshPages();return}
 if(m.event==='selection'){if(!symbolModule){selection={page:m.page,index:m.index,ids:m.ids};publishSoon()}return}
 const p=pending.get(m.id);if(!p)return;pending.delete(m.id);clearTimeout(p.timer);m.ok?p.resolve(m.result):p.reject(Error(m.error))}
window.addEventListener('message',e=>{
 if(e.source!==frame.contentWindow||e.origin!==location.origin)return;
 let m;try{m=typeof e.data==='string'?JSON.parse(e.data):e.data}catch{return}if(!m)return;
 if(m.rtl){onBridge(m.rtl);return}
 if(m.event==='configure')post({action:'configure',config:paletteConfig()});
 if(m.event==='init')injectPlugin();
 if(m.event==='load'&&awaitLoad){awaitLoad=false;markLoaded()}
 if(['save','autosave'].includes(m.event)&&typeof m.xml==='string'){xml=m.xml;refreshPages();status('編集内容同期済み');scheduleCheck();showDirty();if(m.event==='save')saveAll().catch(saveFailed)}});

// Connectivity view of the IR (layout coordinates excluded), or the waves of a timing chart, used to confirm an applied edit.
async function logicalIR(text){const d=await api('logic',{text,page:page()});for(const o of [...d.ports||[],...d.instances||[]]){delete o.x;delete o.y}return JSON.stringify(d)}
// Apply a server-side transform without reloading the document. compute(base) returns the new XML or null.
// Edits are serialized so each one reads the result of the previous one.
let editChain=Promise.resolve();
function applyEdit(compute,opts={}){const r=editChain.then(()=>applyEditNow(compute,opts));editChain=r.catch(()=>{});return r}
async function applyEditNow(compute,opts){
 if(!ready||symbolModule)throw Error('エディタの準備ができていません');
 const {xml:base}=await call('getXml');
 const next=await compute(base);if(next==null)return false;
 const r=await call('apply',{base,next,merge:!!opts.merge,addPages:!!opts.addPages});if(!r.changed)return false;opts.done?.({base,next},r);xml=r.xml;refreshPages();showDirty();
 if(await logicalIR(xml)!==await logicalIR(next))message('警告: 適用後の論理接続がサーバー結果と一致しません（同時編集の可能性）');
 return true}

function page(){return Number($('page').value||0)}
// Wire paths as draw.io drew them, used to place junction dots; null if the page is not displayed (select: show it).
async function routes(select){return ready?(await call('routes',{page:page(),select})).routes:null}
// The selected page is kept by page id (a renamed page stays selected), else by name. A newly opened document:
// the page recorded in the file (rtl_top), else "RTL", else the first.
let freshPages=true;
async function refreshPages(){if(symbolModule)return;const snapshot=xml;try{const ps=await api('pages',{text:snapshot});if(snapshot!==xml)return;const sel=$('page').selectedOptions[0],oldId=sel?.dataset.id,old=sel?.textContent;
 $('page').replaceChildren(...ps.map(p=>el('option',{value:p.index,text:p.name,'data-id':p.id||''})));const wasFresh=freshPages;const match=(freshPages?ps.find(p=>p.top):ps.find(p=>oldId&&p.id===oldId)||ps.find(p=>p.name===old))||ps.find(p=>p.name==='RTL')||ps[0];freshPages=false;if(match)$('page').value=match.index;
 const id=pageKey();if(wasFresh&&topScenario){scen.set(id,topScenario);topScenario=null}else if(!wasFresh&&oldId===''&&id&&scen.has('')&&!scen.has(id)){scen.set(id,scen.get(''));scen.delete('')}showScenario();await renderModules(snapshot)}catch(e){status(e.message)}}
$('page').onchange=()=>{showScenario();showDirty();renderModules(xml).catch(()=>{});scheduleCheck()};
async function design(){if(symbolModule)throw Error('回路に戻ってから実行してください');if(!ready)throw Error('エディタの準備ができていません');return api('import',{text:xml,page:page()})}

// --- scenarios ---------------------------------------------------------------------------
// Each page has the scenario used last on it: {path, revision, text, saved}; path null: not saved yet. saved: the text
// on disk. Two pages that use the same file share one object. The text on screen is in the input field.
const NO_SCENARIO='{"cycles":16,"period":10,"patterns":{}}';
let scen=new Map(),topScenario=null,onScreen=null;
const newScenario=(text,suggest='')=>({path:null,revision:null,text,saved:text,suggest,declined:null});
const fromFile=f=>f.error?{...newScenario(NO_SCENARIO),path:f.path,error:f.error}:{...newScenario(f.text),path:f.path,revision:f.revision};
const topId=()=>$('page').selectedOptions[0]?.dataset.id||null,pageKey=()=>topId()||'';
const inDrawing=()=>{const ids=new Set([...$('page').options].map(o=>o.dataset.id||''));return [...scen].filter(([id])=>ids.has(id))};
function keepScenario(){if(onScreen)onScreen.text=$('scenario').value}
function setScenario(s){keepScenario();scen.set(pageKey(),s);showScenario()}
function showScenario(){keepScenario();if(!$('page').options.length)return;let s=scen.get(pageKey());if(!s){s=newScenario(NO_SCENARIO);scen.set(pageKey(),s)}
 if(s!==onScreen){onScreen=s;$('scenario').value=s.text}nameScenario()}
const base=p=>p.slice(p.lastIndexOf('/')+1),folderOf=p=>p.slice(0,p.lastIndexOf('/'))||'/';
// A path is shown from the folder of the drawing.
const shortPath=p=>drawing&&p.startsWith(folderOf(drawing.path)+'/')?p.slice(folderOf(drawing.path).length+1):p;
const unsavedScenario=s=>s.text!==s.saved;
function nameScenario(){const s=onScreen;if(!s)return;const page=$('page').selectedOptions[0]?.textContent||'';
 $('scenarioPage').textContent=page;$('scenarioPath').textContent=s.path?shortPath(s.path)+(s.error?'（見つかりません）':''):'（まだ保存していません）';$('scenarioPath').title=s.error||s.path||'';$('scenarioPath').classList.toggle('dirty',unsavedScenario(s))}
bind('scenarioOpen',async()=>{keepScenario();const path=await chooseFile('scenario',false,onScreen?.path||'');if(!path)return;keepScenario();
 const same=[...scen.values()].find(s=>s.path===path&&!s.error);if(same&&same===onScreen&&!unsavedScenario(same))return;
 if(onScreen&&unsavedScenario(onScreen)&&!confirm('いまのシナリオに保存していない変更があります。破棄してよいですか？'))return;
 const f=await api('open-scenario',{path});
 if(same&&same!==onScreen)setScenario(same);else{const n=fromFile(f);if(same)for(const [k,v] of scen)if(v===same)scen.set(k,n);setScenario(n)}
 showDirty();status('シナリオを開きました: '+shortPath(path))});
bind('scenarioSaveAs',async()=>{keepScenario();const s=onScreen,path=await chooseFile('scenario',true,scenarioName(s));if(!path)return;keepScenario();
 // Another page that uses the same file keeps it.
 const shared=inDrawing().filter(([,v])=>v===s).length>1,n=shared?{...s}:s;if(!await writeScenario(n,path))return;
 if(shared){s.text=s.saved;onScreen=null;scen.set(pageKey(),n);showScenario()}showDirty();status('シナリオを保存しました: '+shortPath(path))});
const scenarioName=s=>s.path||s.suggest||(($('page').options.length>1?$('page').selectedOptions[0].textContent:drawing?base(drawing.path).replace(/\.drawio$/,''):suggested)+'.json');
// false: the person did not want to overwrite.
async function writeScenario(s,path){const text=s.text,b={path,text,revision:s.path===path?s.revision:null};let r=await api('save-scenario',b);
 if(r.conflict){if(!askOverwrite(r,path))return false;r=await api('save-scenario',{...b,force:true})}
 Object.assign(s,{path:r.path,revision:r.revision,saved:text,error:undefined,declined:null});
 for(const [k,v] of scen)if(v!==s&&v.path===s.path){scen.set(k,s);if(v===onScreen)onScreen=null}
 showScenario();return true}
const askOverwrite=(r,path)=>confirm(r.new?`「${base(path)}」は既にあります。上書きしますか？`:`「${base(path)}」は、開いた後にほかで変更されています。上書きしますか？\n（キャンセルして「開く」で読み直すこともできます）`);

// --- drawing file: saving, opening, unsaved changes ------------------------------------------
// drawing: {path, revision} of the open file, null: not saved yet.
// saved: what is on disk (or was opened): {doc, top, paths}; null while a document is loading.
let saved=null,awaitLoad=false,startError=false,suggested='design';
const usedPaths=()=>Object.fromEntries(inDrawing().filter(([id,s])=>id&&s.path).map(([id,s])=>[id,s.path]).sort());
// A document without what draw.io changes by merely showing a page: scroll position, attribute order, page defaults, x/y = 0, cells listed by parent.
const PAGE_DEFAULTS={grid:'1',gridSize:'10',guides:'1',tooltips:'1',connect:'1',arrows:'1',fold:'1',page:'1',pageScale:'1',pageWidth:'850',pageHeight:'1100',math:'0',shadow:'0'};
function canonical(text){const walk=n=>{if(n.nodeType!==1)return n.nodeValue.trim();const a={};for(const {name,value} of n.attributes)a[name]=value;
  if(n.tagName==='mxfile')for(const k in a)delete a[k];if(n.tagName==='diagram')delete a.rtl_top;
  if(n.tagName==='mxGeometry'||n.tagName==='mxPoint')for(const k of ['x','y'])if(Number(a[k])===0)delete a[k];
  if(n.tagName==='mxGraphModel'){delete a.dx;delete a.dy;for(const k in PAGE_DEFAULTS)if(a[k]===PAGE_DEFAULTS[k])delete a[k]}
  let kids=[...n.childNodes];
  // Cells are grouped by parent; the order of siblings (stacking) counts.
  if(n.tagName==='root'){const parent=c=>(c.tagName==='mxCell'?c:c.querySelector('mxCell'))?.getAttribute('parent')||'';kids=kids.filter(c=>c.nodeType===1).map(c=>[parent(c),c]).sort((x,y)=>x[0]<y[0]?-1:x[0]>y[0]?1:0).map(x=>x[1])}
  return [n.tagName,Object.entries(a).sort((x,y)=>x[0]<y[0]?-1:1),kids.map(walk).filter(c=>c!=='')]};
 return JSON.stringify(walk(new DOMParser().parseFromString(text,'text/xml').documentElement))}
function dirty(){keepScenario();return !!saved&&(inDrawing().some(([,s])=>unsavedScenario(s))||JSON.stringify(usedPaths())!==saved.paths||topId()!==saved.top||canonical(symbolModule?circuitXML:xml)!==saved.doc)}
function showDirty(){if(symbolModule)return;publishSoon();nameScenario();const d=dirty(),name=drawing?base(drawing.path):'（無題）';$('project').textContent=name;$('project').classList.toggle('dirty',d);$('project').title=(drawing?.path||'まだ保存されていません')+(d?'\n未保存の変更があります':'');document.title=(d?'● ':'')+name+' - LogicQuill'}
async function markLoaded(){const r=await call('getXml');xml=r.xml;await refreshPages();saved={doc:canonical(r.xml),top:topId(),paths:JSON.stringify(usedPaths())};showDirty()}
function setDrawing(p){const moved=p?.path!==drawing?.path;drawing=p;if(moved)loadParts();const u=new URL(location.href);u.searchParams.delete('project');p?u.searchParams.set('file',p.path):u.searchParams.delete('file');history.replaceState(null,'',u)}
function discardOk(){return !dirty()||confirm('保存していない変更があります。破棄してよいですか？')}
addEventListener('beforeunload',e=>{if(dirty())e.preventDefault()});
$('scenario').addEventListener('input',showDirty);

function saveFailed(e){status('保存できませんでした');message('保存できませんでした: '+e.message)}
let saveChain=Promise.resolve();
function saveAll(as=false){const r=saveChain.then(()=>saveNow(as));saveChain=r.catch(()=>{});return r}
// The drawing and every changed scenario of its pages. Scenarios first: the drawing records where they are.
async function saveNow(as){
 if(symbolModule)throw Error('部品形状の編集中です。「形状を登録」か「回路に戻る」の後に保存してください');
 if(!ready||!saved)throw Error('エディタの準備ができていません');
 const path=as||!drawing?await chooseFile('drawing',true,drawing?.path||suggested+'.drawio'):drawing.path;if(!path){status('保存を中止しました');return}
 keepScenario();const problems=[],near=drawing?.path||path;
 for(const [id,s] of inDrawing()){const isNew=!s.path&&s.text!==NO_SCENARIO;if(!isNew&&!unsavedScenario(s)||s.declined===s.text)continue;
  const page=[...$('page').options].find(o=>(o.dataset.id||'')===id)?.textContent||'';
  // Saved under another name: a changed scenario is not written into the file of the first drawing without asking.
  try{let to=as?null:s.path;if(!to){JSON.parse(s.text);const name=s.path||s.suggest||($('page').options.length>1?page:base(path).replace(/\.drawio$/,''))+'.json';
    to=await chooseFile('scenario',true,name,name.includes('/')?null:folderOf(path),page);if(!to){s.declined=s.text;problems.push(`ページ ${page} のシナリオは保存していません`);continue}}
   if(!await writeScenario(s,to))problems.push(`ページ ${page} のシナリオは保存していません`)}
  catch(e){problems.push(`ページ ${page} のシナリオは保存していません: ${e.message}`)}}
 const {xml:text}=await call('getXml'),top=topId(),scenarios=usedPaths(),body={path,text,top,scenarios,revision:drawing?.path===path?drawing.revision:null};
 let r=await api('save-drawing',body);
 if(r.conflict){if(!askOverwrite(r,path)){status('保存を中止しました');showDirty();return}r=await api('save-drawing',{...body,force:true})}
 setDrawing({path:r.path,revision:r.revision});saved={doc:canonical(text),top,paths:JSON.stringify(scenarios)};showDirty();
 post({action:'status',message:'',modified:false});
 if(problems.length)message('図面は保存しました。'+problems.join('\n'));
 status('保存しました: '+base(path))}

// --- choosing a file ------------------------------------------------------------------------
// One dialog for drawings and scenarios. Resolves to a path, or null when closed. A new name may contain folders.
let choosing=null;
function chooseFile(kind,save,name='',dir=null,page=''){choosing?.done(null);
 const at=name.lastIndexOf('/');dir=dir??(at>=0?folderOf(name):drawing?folderOf(drawing.path):localStorage.getItem('folder'));
 const what=kind==='drawing'?'図面':'シナリオ'+(page?`（ページ ${page}）`:'');$('fileTitle').textContent=save?what+'に名前を付けて保存':what+'を開く';
 $('fileNameRow').hidden=$('fileSave').hidden=!save;$('fileName').value=name.slice(at+1);$('downloadFile').hidden=!(save&&kind==='drawing');$('openFile').hidden=save||kind!=='drawing';$('fileError').textContent='';
 return new Promise((resolve,reject)=>{choosing={kind,save,dir:null,done:p=>{choosing=null;if(p)localStorage.setItem('folder',folderOf(p));if($('fileDialog').open)$('fileDialog').close();resolve(p)}};
  showFolder(dir).catch(()=>showFolder(null)).then(()=>{if(!$('fileDialog').open)$('fileDialog').showModal();if(save){const n=$('fileName');n.focus();n.setSelectionRange(0,n.value.replace(/\.\w+$/,'').length)}}).catch(e=>{choosing=null;reject(e)})})}
async function showFolder(dir){const c=choosing,r=await api('files',{dir,kind:c.kind});if(c!==choosing)return;c.dir=r.dir;$('fileDir').textContent=r.dir||'使える場所';$('fileUp').disabled=r.up===null;$('fileUp').onclick=()=>go(r.up);$('fileError').textContent='';
 const row=(attrs,icon,f,when,click)=>{const b=el('button',{type:'button',...attrs},el('span',{text:icon+' '+f.name}),el('span',{class:'muted small',text:when}));b.onclick=click;return el('li',{},b)};
 $('files').replaceChildren(...r.folders.map(f=>row({'data-folder':f.name},'📁',f,'',()=>go(f.path))),...r.files.map(f=>row({'data-file':f.name},'📄',f,new Date(f.modified*1000).toLocaleString('ja-JP'),()=>{if(c.save){$('fileName').value=f.name;$('fileName').focus()}else c.done(f.path)})),
  ...(r.folders.length||r.files.length?[]:[el('li',{class:'muted',text:'何もありません'})]))}
const go=dir=>showFolder(dir).catch(e=>{$('fileError').textContent=e.message});
$('fileForm').onsubmit=async e=>{e.preventDefault();const c=choosing;if(!c?.save)return;try{const r=await api('file-path',{dir:c.dir||'',name:$('fileName').value,kind:c.kind});c.done(r.path)}catch(x){$('fileError').textContent=x.message}};
$('fileDialog').oncancel=()=>choosing?.done(null);
$('fileDialog').querySelector('[data-close]').onclick=()=>choosing?.done(null);
async function openDrawing(path){const r=await api('open-drawing',{path}),pages=await api('pages',{text:r.text}),byFile=new Map(),use=f=>{const k=f.path;if(!byFile.has(k))byFile.set(k,fromFile(f));return byFile.get(k)};
 setDrawing({path:r.path,revision:r.revision});load(r.text,true,{byId:Object.fromEntries(Object.entries(r.scenarios).map(([id,f])=>[id,use(f)])),top:r.legacy&&use(r.legacy)});status('開きました: '+base(r.path));
 const lost=pages.filter(p=>r.scenarios[p.id]?.error);if(lost.length)message(lost.map(p=>`ページ ${p.name} のシナリオを開けません: ${r.scenarios[p.id].error}`).join('\n')+'\n「シナリオ」タブの「開く」で選び直してください');return lost.length>0}
addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&!e.shiftKey&&!e.altKey&&e.key.toLowerCase()==='s'){e.preventDefault();if(!document.querySelector('dialog[open]'))$('save').click()}});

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
// Modules of this file (other pages with RTL ports/parts): a list with 置く buttons, and the same parts as a
// draw.io palette below "RTL 部品" (and the project's parts). The palettes use draw.io internals: if it fails, 置く still works.
let palettes={};  // what each palette shows now: {id: entries as JSON}
async function showPalette(id,title,below,entries){const key=JSON.stringify(entries);if(!ready||key===(palettes[id]||'[]'))return;palettes[id]=key;
 try{await call('palette',{key:id,title,below,entries})}catch(e){console.warn('palette '+id+': '+e.message)}}

// Parts of the project: parts/<name>/ next to the drawing, same files as components/<name>/. Read again when the
// window gets the focus (the user edits them in another program) and with 再読込.
let projectParts='';
async function loadParts(){try{const r=await api('parts',{}),key=JSON.stringify(r);if(key===projectParts)return false;projectParts=key;renderProjectParts(r);
  await showPalette('rtlparts','プロジェクトの部品','RTL 部品',r.parts.flatMap(p=>p.entries));scheduleCheck();return true}catch(e){message('部品を読めませんでした: '+e.message);return false}}
function returned(){if(ready&&drawing&&!symbolModule)loadParts()}
addEventListener('focus',returned);
function renderProjectParts(r){$('partsDir').textContent=r.dir||'図面を保存すると、同じフォルダの parts/ の部品を使えます';$('partsDir').title=r.dir||'';$('reloadParts').disabled=!r.dir;
 $('projectParts').replaceChildren(...(r.parts.length?r.parts.map(p=>{const ps=Object.entries(p.parameters).map(([k,v])=>k+'='+v).join(' ');
  const b=p.draft?el('button',{class:'btn sm',title:'.sv を読んで component.json の下書きを作る',text:'JSON 作成'}):p.entries.length?el('button',{class:'btn sm',title:'部品形状を draw.io で編集',text:'形状'}):'';
  if(b)b.onclick=async()=>{try{message(null);if(!p.draft)return await editSymbol(p.name,p.label);const d=await api('part-draft',{name:p.name});await loadParts();message([d.path+' を作りました。',...d.notes].join('\n'),true)}catch(e){message(e.message)}};
  return el('li',{'data-part':p.name},el('div',{class:'info'},el('div',{text:p.label+(p.label!==p.name?'  ':''),title:p.description},p.label!==p.name?el('span',{class:'muted small',text:p.name}):''),
   p.description?el('div',{class:'small muted',text:p.description}):'',p.ports.length?el('div',{class:'ports',title:portsSummary(p),text:portsSummary(p)}):'',ps?el('div',{class:'ports',title:ps,text:ps}):'',p.error?el('div',{class:'problem',text:p.error}):''),b)}):
  r.dir?[el('li',{class:'muted small',text:'部品はありません。parts/<部品名>/ に <部品名>.sv と component.json を置きます'})]:[]))}
$('reloadParts').onclick=async()=>{status(await loadParts()?'部品を読み直しました':'部品に変更はありません')};
async function renderModules(snapshot){if(symbolModule)return;const ms=await api('file-modules',{text:snapshot,page:page()});if(snapshot!==xml)return;
 showPalette('rtlmodules','このファイルのモジュール','RTL 部品',ms.filter(m=>m.entry).map(m=>m.entry));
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
 const right=el('div',{},el('h3',{text:c.timing?'読み取った波形':'クロック系統'}));
 // A timing chart: what was read, so that the person can compare it with the drawing. Each value with the position it starts at.
 if(c.timing){right.append(el('div',{class:'item muted',text:`1 マス = ${c.timing.grid||'（指定なし）'}、長さ ${c.timing.end} マス`}));
  for(const [name,v] of Object.entries(c.timing.signals))right.append(el('div',{class:'item'},el('strong',{class:'mono',text:name+'  '}),el('span',{class:'mono muted',text:v.map(([at,x,t])=>`${at}:${x===null?'未規定':x}${t?`（${t}）`:''}`).join('  ')})))}
 for(const [name,v] of Object.entries(c.clock_domains))right.append(el('div',{class:'item'},swatch(v.color),el('strong',{class:'mono',text:' '+name}),el('span',{class:'muted',text:(v.derived?'（派生）':'')+'  '+v.pins.join(', ')})));
 for(const [name,pins] of Object.entries(c.resets))right.append(el('div',{class:'item'},el('strong',{class:'mono',text:'リセット '+name}),el('span',{class:'muted',text:'  '+pins.join(', ')})));
 if(c.implicit.length)right.append(el('p',{class:'small muted',text:'暗黙接続: '+c.implicit.join(', ')}));
 $('checkView').replaceChildren(left,right);renderDomains(c)}
async function runCheck(){const c=await api('check',{text:xml,page:page(),routes:await routes(false)});renderCheck(c);return c}
let checkTimer=null;
function scheduleCheck(){clearTimeout(checkTimer);checkTimer=setTimeout(()=>{if(!symbolModule&&xml)runCheck().catch(()=>{})},800)}

// --- commands ----------------------------------------------------------------------------
bind('sample',()=>{if(symbolModule)throw Error('回路に戻ってください');if(discardOk())return sample()});
const EMPTY='<mxfile><diagram name="RTL" id="rtl"><mxGraphModel grid="1" gridSize="10" guides="1" page="1" pageWidth="850" pageHeight="1100"><root><mxCell id="0"/><mxCell id="1" parent="0"/></root></mxGraphModel></diagram></mxfile>';
bind('new',()=>{if(symbolModule)throw Error('回路に戻ってください');if(!discardOk())return;suggested='design';setDrawing(null);load(EMPTY,true)});
bind('open',async()=>{if(symbolModule)throw Error('回路に戻ってください');const path=await chooseFile('drawing',false);if(path&&discardOk())await openDrawing(path)});
$('openFile').onclick=()=>$('file').click();
$('file').onchange=async()=>{const f=$('file').files[0];$('file').value='';if(!f||!discardOk())return;choosing?.done(null);try{const text=await f.text();await api('pages',{text});suggested=f.name.replace(/\.(drawio|xml)$/i,'');setDrawing(null);load(text,true)}catch(e){message('読み込めませんでした: '+e.message)}};
bind('save',()=>saveAll());
bind('saveAs',()=>saveAll(true));
$('downloadFile').onclick=async()=>{try{const name=$('fileName').value.trim().replace(/\.drawio$/,'')||'design';download(base(name)+'.drawio',(await api('set-top',{text:xml,top:topId()})).text);choosing?.done(null)}catch(e){message(e.message)}};
bind('lib',async()=>{download('rtl-library.xml',(await api('custom-library')).text);status('draw.io の ファイル → ライブラリを開く で読み込めます')});
bind('check',async()=>{await design();const c=await runCheck();tab('check');status(c.errors.length?'Check: エラー '+c.errors.length:c.warnings.length?'Check: 警告 '+c.warnings.length:'Check: OK')});
bind('rtl',async()=>{const r=await api('rtl',{design:await design()});lastRTL=r.text;$('rtlText').textContent=r.text;$('sv').disabled=false;tab('rtlview');status('RTL 生成完了')});
bind('tidy',async()=>{let r=null;await applyEdit(async base=>{r=await api('tidy',{text:base,page:page(),routes:await routes(true)});return r.count?r.text:null});
 let count=r.count;
 // Junction dots depend on how draw.io routes the wires after the edit: a second pass, folded into the same undo step.
 if(count){await applyEdit(async base=>{const r2=await api('tidy',{text:base,page:page(),routes:await routes(true)});count+=r2.count;return r2.count?r2.text:null},{merge:true})}
 status(count?'図面を整える: '+count+' 件':'図面を整える: 変更なし');await runCheck().catch(()=>{})});
bind('sync',async()=>{let r={count:0};await applyEdit(async base=>{r=await api('sync',{text:base,page:page()});return r.count||r.params?r.text:null});status('外観更新: '+r.count+(r.params?'（パラメータの行を追加: '+r.params+'）':''))});
bind('vcd',()=>{if(lastVcd!==null)download('wave.vcd',lastVcd)});
bind('sv',()=>{if(lastRTL!==null)download('top.sv',lastRTL)});
bind('run',async()=>{
 let scenario;try{scenario=JSON.parse($('scenario').value)}catch(e){tab('scenario');throw Error('シナリオ JSON が不正です: '+e.message)}
 lastVcd=null;$('vcd').disabled=true;status('シミュレーション実行中…');
 const r=await api('simulate',{design:await design(),scenario});
 $('tbText').textContent=r.tb;lastVcd=r.vcd;$('vcd').disabled=false;
 sim={waves:r.waves,scale:r.timescale_ps/1000,end:r.end,cursor:null,period:r.period,failures:r.expect?.failures||[]};zoom=null;
 $('runInfo').textContent=`${scenario.cycles??''} サイクル · ${r.end} ns · ${r.waves.filter(w=>w.group==='port'||w.group==='net').length} 信号`+(r.expect?` · 期待値 ${r.expect.checked-r.expect.failures.length}/${r.expect.checked} 一致`:'');
 tab('wave');status('シミュレーション完了'+(!r.expect?'':r.expect.failures.length?'（不一致あり）':r.expect.unknown.length?'（期待値の一部は未確認）':r.expect.checked?'（期待値と一致）':''));
 const bad=r.expect?.failures||[],lost=r.expect?.unknown||[],show=v=>v===null?'不定':v,lostText=lost.length?`expect の ${lost.join(', ')} は図面にないので、確認していません`:'';
 if(!bad.length&&lostText)message(lostText,true);
 if(bad.length)message(`期待値と違う値が ${bad.length} 件あります\n`+bad.slice(0,5).map(f=>`サイクル ${f.cycle}（${f.time} ns）の ${f.signal}: 期待 ${show(f.expected)}、結果 ${show(f.got)}`).join('\n')+(bad.length>5?`\nほか ${bad.length-5} 件`:'')+(lostText&&'\n'+lostText))});

// --- symbol editing ----------------------------------------------------------------------
function symbolMode(active){for(const id of ['scenarioOpen','scenarioSaveAs','new','proposalView','proposalReject','sample','example','open','save','saveAs','check','rtl','run','page','sync','tidy','lib'])$(id).disabled=active;
 for(const b of $('parts').querySelectorAll('button'))b.disabled=active;for(const id of ['modules','projectParts'])for(const b of $(id).querySelectorAll('button'))b.disabled=active;$('symbolBar').hidden=!active}
async function editSymbol(m,label){if(!ready||symbolModule)throw Error('エディタの準備ができていません');const r=await api('symbol',{module:m});circuitXML=xml;symbolModule=m;$('symbolName').textContent=label||lib[m]?.label||m;symbolMode(true);load(r.text);status('部品形状編集中: '+m)}
bind('saveSymbol',async()=>{if(!symbolModule)return;const own=!lib[symbolModule],r=await api('register-symbol',{module:symbolModule,text:(await call('getXml')).xml});
 status('形状登録済み');message(['形状を登録しました。置いてある部品には「外観更新」で反映します。'+(own?'':'パレットにはページの再読み込みで反映します。'),...(r.warnings||[])].join('\n'),!r.warnings?.length)});
bind('back',()=>{if(!symbolModule)return;symbolModule=null;symbolMode(false);load(circuitXML);loadParts();status('回路編集に復帰')});

// --- proposals of an AI ------------------------------------------------------------------
// The server keeps a copy of the open drawing (nothing is saved by that) for logicquill.py, and tells this page when a
// proposal arrives (assist.py). The drawing changes only with 図面で見る, as one undo step; 採用 keeps it, 戻す takes
// it back and leaves what was edited meanwhile.
const session=crypto.randomUUID?.()||String(Math.random()).slice(2);
let selection=null,published='',publishTimer=null,listening=false,proposal=null,shown=null,busyProposal=false;
async function publish(){if(!ready||!xml||symbolModule||!$('page').options.length)return;keepScenario();const at=id=>[...$('page').options].find(o=>(o.dataset.id||'')===id).value,b={text:xml,page:page(),scenario:$('scenario').value,scenarios:Object.fromEntries(inDrawing().map(([id,s])=>[at(id),s.text])),selection},key=JSON.stringify([b,drawing?.path]);if(key===published)return;
 const r=await api('live',{session,...b});published=key;showSelection(r.selected);if(!listening){listening=true;listen()}}
// What an AI is told when the person says "this one": the names come from the server, as logicquill.py gives them.
function showSelection(s){const names=s?[...s.parts,...s.ports,...s.pins,...s.nets.map(n=>(n.name||'配線')+(n.from&&n.to.length?`（${n.from} → ${n.to.join(', ')}）`:'')),...(s.waves||[]),...s.boxes,...s.arrows.map(a=>(a.text||'矢印').split('\n')[0]+`（${a.from||a.from_near||'?'} → ${a.to||a.to_near||'?'}）`)]:[],t=names.join('、');
 $('selection').hidden=!t;$('selectionNames').textContent=t;$('selection').title=t&&`AI に「ここ」「これ」と言うと、この選択が伝わります（ページ ${s.page}）\n${names.join('\n')}`}
function publishSoon(){clearTimeout(publishTimer);publishTimer=setTimeout(()=>publish().catch(()=>{}),300)}
async function listen(){let known=0;for(;;)try{const r=await api('live-wait',{session,known});
  if(r.unknown){known=0;published='';await publish();await new Promise(ok=>setTimeout(ok,1000))}  // the server was restarted
  else{known=r.version;proposal=r.proposal;renderProposal()}}
 catch{await new Promise(ok=>setTimeout(ok,3000))}}
let proposalOnScreen=null;
function renderProposal(){const p=shown?shown.proposal:proposal&&['waiting','shown'].includes(proposal.state)?proposal:null;$('proposal').hidden=!p;if(!p){proposalOnScreen=null;return}
 if(proposalOnScreen!==p.id){proposalOnScreen=p.id;$('proposalComment').value='';$('proposalLines').parentNode.open=true}
 const b=p.brief,e=b.expect;$('proposalTitle').textContent=shown?'提案を図面に表示しています（枠の付いた所が変わりました）':'AI から提案が届きました';
 $('proposalMessage').textContent=p.message;const added=p.changes.filter(c=>c.new).length;
 $('proposalCount').textContent='変更 '+p.changes.reduce((n,c)=>n+c.lines.length,0)+' 件'+(added?`（新しいページ ${added} 枚）`:'');
 $('proposalLines').replaceChildren(...p.changes.map(c=>el('li',{},el('strong',{text:(c.new?'新しいページ ':'ページ ')+c.page}),el('ul',{},...c.lines.map(text=>el('li',{text}))))));
 const bad=b.errors.length||e?.failed;$('proposalBrief').classList.toggle('bad',!!bad);
 $('proposalBrief').textContent=b.chart?(b.errors.length?`このチャートの Check: エラー ${b.errors.length} 件（${b.errors.slice(0,3).join(' / ')}${b.errors.length>3?' …':''}）`:'このチャートの Check: エラーなし（チャートはシミュレーションしません）'):b.errors.length?`この回路の Check: エラー ${b.errors.length} 件（${b.errors.slice(0,3).join(' / ')}${b.errors.length>3?' …':''}）`:'この回路の Check: エラーなし。'+(!b.simulated?'シミュレーションできませんでした: '+b.sim_error:e?`シミュレーション: 期待値 ${e.checked-e.failed}/${e.checked} 一致`+(e.unknown.length?`（図面にない信号: ${e.unknown.join(', ')}）`:''):'シミュレーションは動きました（期待値の指定なし）');
 $('proposalView').hidden=!!shown;$('proposalAccept').hidden=!shown;$('proposalReject').textContent=shown?'戻す':'断る';for(const id of ['proposalView','proposalAccept','proposalReject'])$(id).disabled=busyProposal||!!symbolModule&&id!=='proposalAccept'}
async function answer(id,state){const comment=$('proposalComment').value.trim();proposal=null;shown=null;renderProposal();try{await api('proposal-state',{id,state,comment})}catch(e){console.warn('proposal: '+e.message)}}
function proposalButton(id,fn){bind(id,async()=>{if(busyProposal)return;busyProposal=true;renderProposal();try{await fn()}finally{busyProposal=false;renderProposal()}})}
// false: pages of the proposal have been edited, and the person wants to keep them.
async function takeBack({steps,edit}){const done=editChain.then(async()=>{let r=await call('revert',{edit,steps});
  if(r.edited){if(!confirm(`追加されたページ（${r.edited.join(', ')}）に、自分で行った編集があります。戻すと、その編集も一緒に消えます（Undo で元に戻せます）。戻してよいですか？`))return false;r=await call('revert',{edit,steps,force:true})}
  xml=r.xml;return true});editChain=done.catch(()=>{});if(!await done)return false;await refreshPages();return true}
proposalButton('proposalView',async()=>{const p=proposal;if(!p||shown)return;if(symbolModule)throw Error('回路に戻ってください');
 await api('proposal-state',{id:p.id,state:'shown'});  // from here on the AI cannot replace it
 const steps=[],choose=name=>{const o=[...$('page').options].find(o=>o.textContent===name);if(!o)throw Error('ページ '+name+' がありません');$('page').value=o.value;showScenario()};let r=null,edit=null;
 const isNew=p.new_pages.some(q=>q.name===p.page);  // the proposal is for a page that it adds
 try{if(!isNew)choose(p.page);
  await applyEdit(async base=>{r=await api('proposal-view',{id:p.id,text:base,page:isNew?null:page(),scenario:$('scenario').value,routes:isNew?{}:await routes(true)});return p.ops.length||p.new_pages.length?r.text:null},{addPages:true,done:(s,x)=>{steps.push(s);edit=x.edit}});
  if(isNew){for(let k=0;k<5&&![...$('page').options].some(o=>o.textContent===p.page);k++)await refreshPages();choose(p.page);await routes(true)}
 }catch(e){if(steps.length)await takeBack({steps,edit}).catch(()=>{});proposal=null;await api('proposal-state',{id:p.id,state:'failed',comment:e.message}).catch(()=>{});throw Error('提案は今の図面に当てはまらないため、表示できませんでした（AI にも伝わります）: '+e.message)}
 shown={proposal:{...p,changes:r.changes,brief:r.brief},steps,edit,scenario:null};
 if(r.scenario!==null){const before=onScreen,key=pageKey(),next={...newScenario(r.scenario,before.path||before.suggest),saved:null};shown.scenario={before,next,key,text:r.scenario};setScenario(next);showDirty()}
 $('proposalLines').parentNode.open=false;renderProposal();  // room for the drawing
 // Junction dots of the touched nets, from the wires as draw.io draws them: same undo step.
 if(steps.length&&!isNew)await applyEdit(async base=>{const d=await api('proposal-dots',{text:base,page:page(),routes:await routes(true),nets:r.nets});return d.count?d.text:null},{merge:true,done:s=>steps.push(s)});
 await call('highlight',{ids:r.cells});status('提案を表示しています');await runCheck().catch(()=>{})});
proposalButton('proposalAccept',async()=>{if(!shown)return;
 if(shown.steps.length&&!(await call('applied',{edit:shown.edit})).applied)throw Error('提案の変更は Undo で取り消されています。Redo で表示し直してから採用するか、「戻す」を押してください');
 await publish().catch(()=>{});await call('highlight',{ids:[]});await answer(shown.proposal.id,'accepted');status('提案を採用しました（まだ保存していません）')});
proposalButton('proposalReject',async()=>{const p=shown?.proposal||proposal;if(!p)return;
 if(shown){const s=shown;if(s.steps.length&&!await takeBack(s)){return}
  await call('highlight',{ids:[]});keepScenario();if(s.scenario&&scen.get(s.scenario.key)===s.scenario.next&&s.scenario.next.text===s.scenario.text){scen.set(s.scenario.key,s.scenario.before);showScenario()}showDirty();await publish().catch(()=>{})}
 await answer(p.id,'rejected');status('提案を断りました');await runCheck().catch(()=>{})});
// Another document is loaded: a proposal for the old one makes no sense.
function dropProposal(){const p=shown?.proposal||proposal;proposal=shown=null;renderProposal();if(p&&['waiting','shown'].includes(p.state))api('proposal-state',{id:p.id,state:'cancelled',comment:'another drawing was opened'}).catch(()=>{})}

// --- waveform viewer ---------------------------------------------------------------------
// Times from the server are in timescale units; the viewer works in ns.
let sim=null,zoom=null;const ROW=28,GROUP=22,HEAD=22,NS='http://www.w3.org/2000/svg';
const GROUPS={port:'ポート',state:'状態',net:'内部ネット',alias:'別名（ポートと同じ信号）',internal:'部品内部',hier:'下位モジュール'};
function hex(v,width){if(/[xz]/i.test(v))return v.length===1?v:v.toUpperCase().includes('X')?'X':'Z';const n=BigInt('0b'+(v||'0'));return width>1?n.toString(16).toUpperCase():n.toString()}
// A state register shows the name of its state (w.names: binary code -> name), else the number.
function stateText(w,v){const n=w.names&&!/[xz]/i.test(v)&&w.names[v.padStart(w.width,'0').slice(-w.width)];return n||hex(v,w.width)}
function valueAt(w,t){let v=null;for(const [et,ev] of w.events){if(et*sim.scale<=t)v=ev;else break}return v===null?'':stateText(w,v)}
function niceStep(raw){const p=10**Math.floor(Math.log10(raw));return [1,2,5,10].map(k=>k*p).find(s=>s>=raw)}
function drawWave(){
 const box=$('wave');if(!sim||box.closest('[hidden]'))return;
 const show=$('showInternal').checked,hier=$('showHier').checked,list=sim.waves.filter(w=>w.group==='port'||w.group==='state'||w.group==='net'||(w.group==='hier'?hier:show));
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
    if(w.width===1&&!bad&&!w.names){const yy=v==='1'?hi:lo;add('line',{x1,x2,y1:yy,y2:yy,stroke:col,'stroke-width':1.5});if(j){const p=ev[j-1][1];if(p!==v)add('line',{x1,x2:x1,y1:hi,y2:lo,stroke:col,'stroke-width':1.5})}}
    else{add('path',{d:`M${x1} ${mid}L${x1+3} ${hi}H${x2-3}L${x2} ${mid}L${x2-3} ${lo}H${x1+3}Z`,fill:bad?'#fdecec':'#eaf1fa',stroke:col});if(x2-x1>18)add('text',{x:x1+5,y:mid+4,'font-size':11,'font-family':'monospace',fill:'#1c2430'},stateText(w,v))}});
   // Expected values that were not met: the cycle is shaded, the value is compared at the marked time (just before the clock edge).
   for(const f of sim.failures)if(f.signal===w.name&&w.group!=='internal'&&w.group!=='hier'){const from=f.cycle*sim.period;
    add('rect',{class:'mismatch',x:x(from),y:y+2,width:sim.period*zoom,height:ROW-4,fill:'#c0392b','fill-opacity':.18});add('line',{x1:x(f.time),x2:x(f.time),y1:y+2,y2:y+ROW-2,stroke:'#c0392b','stroke-dasharray':'2 2'});
    if(sim.period*zoom>44)add('text',{x:x(f.time)+3,y:y+ROW-5,'font-size':10,fill:'#8a1c1c'},'期待 '+(w.width>1?f.expected.toString(16).toUpperCase():f.expected))}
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
// ?file=<path> (kept in the address bar) reopens the drawing after a reload (?project=<name>: v1.3.0 and before).
async function start(){const q=new URLSearchParams(location.search),old=q.get('project'),path=q.get('file')||old&&(await api('files',{dir:null,kind:'drawing'})).dir+'/'+old+'.drawio';if(path)try{startError=await openDrawing(path);return}catch(e){startError=true;message(e.message)}return sample()}
Promise.all([start(),api('library-entries').then(e=>{paletteEntries=e})]).then(()=>{frame.src=url.href}).catch(e=>message(e.message));
