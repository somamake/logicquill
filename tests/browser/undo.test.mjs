// Browser acceptance test (v0.6.2 undo preservation, v0.7.1 palette placement and 図面を整える,
// v0.8.0 ANSI symbols: stub pins, user-drawn wires, junction dots, placeholders, plain draw.io rendering,
// v1.0.0 hierarchy: module list, page link, 置く + undo, hierarchical waves,
// v1.0.1 module palette, offline only, v1.0.2 projects: save, open, unsaved changes,
// v1.1.0 project parts: palette, list, changed files, draft, shape editor, simulation,
// v1.3.0 proposals of an AI: command, view, accept, take back, v1.6.0 selection told to the AI, v1.7.0 sketches).
// Requires: RTL_DRAWIO_DIR = unpacked draw.io webapp (e.g. draw.war of jgraph/drawio), and
//   npm install --prefix tests/browser && npx --prefix tests/browser playwright install chromium
// Run: RTL_DRAWIO_DIR=/path/to/drawio node tests/browser/undo.test.mjs
// On Windows (cmd): set RTL_DRAWIO_DIR=C:\path\to\drawio && node tests\browser\undo.test.mjs (Python: python, or set PYTHON)
// The repository is copied to a temp dir so symbol registration does not touch the working tree.
import { chromium } from 'playwright';
import { spawn, spawnSync, execFileSync } from 'node:child_process';
import { cpSync, mkdirSync, mkdtempSync, rmSync, existsSync, readFileSync, writeFileSync, readdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve, dirname, basename } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const DRAWIO = process.env.RTL_DRAWIO_DIR;
if (!DRAWIO || !existsSync(join(DRAWIO, 'index.html'))) { console.log('SKIP: set RTL_DRAWIO_DIR to an unpacked draw.io webapp'); process.exit(0); }
// Python: python3, or python on Windows (docs/windows-decisions.md); PYTHON=... to choose another.
const PY = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const PORT = 8700 + Math.floor(Math.random() * 200);
const hasIcarus = (() => { try { execFileSync('iverilog', ['-V'], { stdio: 'ignore' }); return true; } catch { return false; } })();

let failures = 0;
function check(name, cond, detail = '') { console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${cond ? '' : '  ' + detail}`); if (!cond) failures++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const work = mkdtempSync(join(tmpdir(), 'rtlpg-'));
cpSync(REPO, work, { recursive: true, filter: s => !['.git', 'node_modules', '__pycache__'].includes(basename(s)) && !s.endsWith('symbol.xml') });
const PROJECTS = join(work, 'my projects');
const shown = p => p.replaceAll('\\', '/');  // paths as the browser and the AI get them: with / also on Windows
const srv = spawn(PY, ['server.py', '--port', String(PORT), '--drawio', resolve(DRAWIO), '--projects', PROJECTS], { cwd: work, stdio: ['ignore', 'pipe', 'ignore'] });
await new Promise((ok, ng) => { srv.stdout.on('data', d => String(d).includes('Open') && ok()); srv.on('exit', c => ng(Error('server exited ' + c))); });
const browser = await chromium.launch();

const MEMO = '<diagram name="Memo" id="memo"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="note" value="memo note" style="text;" vertex="1" parent="1"><mxGeometry x="10" y="10" width="100" height="30" as="geometry"/></mxCell></root></mxGraphModel></diagram>';
const ANNOT = '<mxCell id="annot1" value="annotation" style="text;" vertex="1" parent="1"><mxGeometry x="400" y="300" width="100" height="30" as="geometry"/></mxCell></root>';

const external = [];
async function newPage() {
  const page = await browser.newPage();
  page.on('request', r => { if (/^(https?|wss?):/.test(r.url()) && !r.url().startsWith(`http://127.0.0.1:${PORT}/`)) external.push(r.url()); });
  return page;
}
async function open() {
  const page = await newPage();
  const downloads = [];
  page.on('download', d => downloads.push(d.suggestedFilename()));
  page.on('pageerror', e => console.log('  pageerror:', e.message));
  await page.goto(`http://127.0.0.1:${PORT}/`);
  await page.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
  const frame = page.frames().find(f => f.url().includes('/drawio/'));
  await frame.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
  // Two pages + a free annotation on the RTL page.
  await page.evaluate(([memo, annot]) => load(xml.replace('</root>', annot).replace('</mxfile>', memo + '</mxfile>')), [MEMO, ANNOT]);
  await frame.waitForFunction(() => __ui.pages.length == 2 && __ui.editor.graph.model.getCell('annot1'), null, { timeout: 30000 });
  await page.waitForTimeout(500);
  // User edits recorded in draw.io history: move a block, add a waypoint to a wire, move the annotation, zoom and scroll.
  await frame.evaluate(() => {
    const g = __ui.editor.graph, m = g.model;
    g.moveCells([m.getCell('u_cnt')], 40, 0);
    const e = m.getCell('edge_count_0'), geo = e.geometry.clone(); geo.points = [new mxPoint(330, 60)]; m.setGeometry(e, geo);
    g.moveCells([m.getCell('annot1')], 0, 20);
    g.zoomTo(1.5); __ui.diagramContainer.scrollLeft = 120; __ui.diagramContainer.scrollTop = 80;
  });
  await page.waitForFunction(() => /id="u_cnt"[\s\S]*?x="220"/.test(xml) && xml.includes('x="330"') && xml.includes('y="320"'), null, { timeout: 30000 });
  return { page, frame, downloads };
}
const state = frame => frame.evaluate(() => {
  const ui = __ui, g = ui.editor.graph, m = g.model, um = ui.editor.undoManager, c = id => m.getCell(id);
  const geo = id => c(id) && [c(id).geometry.x, c(id).geometry.y, c(id).geometry.width, c(id).geometry.height];
  return { next: um.indexOfNextAdd, hist: um.history.length, page: ui.currentPage.getName(), pages: ui.pages.map(p => p.getName()),
    scale: g.view.scale, scroll: [ui.diagramContainer.scrollLeft, ui.diagramContainer.scrollTop], ucnt: geo('u_cnt'), annot: geo('annot1'),
    points: ((c('edge_count_0') && c('edge_count_0').geometry.points) || []).map(p => [p.x, p.y]), style: c('u_cnt') && c('u_cnt').style,
    pins: (c('u_cnt') ? m.getChildCells(c('u_cnt')) : []).map(x => x.id).sort(), insts: Object.values(m.cells).filter(x => x.value && x.value.getAttribute && x.value.getAttribute('rtl_kind') === 'instance').map(x => x.value.getAttribute('rtl_instance')).sort(),
    tags: Object.values(m.cells).filter(x => x.value && x.value.getAttribute && x.value.getAttribute('rtl_kind') === 'domain_tag').length };
});
const act = async (f, p, n, times = 1) => { for (let i = 0; i < times; i++) await f.evaluate(n => __ui.actions.get(n).funct(), n); await p.waitForTimeout(300); };
const ir = (page, logical) => page.evaluate(async logical => { const d = await api('import', { text: xml, page: page() }); if (logical) for (const o of [...d.ports, ...d.instances]) { delete o.x; delete o.y; } return d; }, logical);
// The RTL parts palette registered through the embed "configure" action (order = /api/library, alphabetical by module).
const paletteItems = frame => frame.evaluate(() => { const t = [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => /RTL 部品/.test(t.textContent)); return t ? t.nextElementSibling.querySelectorAll('.geItem').length : -1; });
async function clickPalette(frame, page, idx) {
  const h = await frame.evaluateHandle(i => { const t = [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => /RTL 部品/.test(t.textContent)); if (t.nextElementSibling.style.display == 'none') t.click(); return t.nextElementSibling.querySelectorAll('.geItem')[i]; }, idx);
  await h.asElement().click(); await page.waitForTimeout(800);
}
let DFF, EQ, INPORT, ZERO, ONE, SLICE, NPARTS, NENTRIES;  // palette indexes (from /api/library-entries) and counts
const tidy = async page => { await page.evaluate(() => { document.getElementById('status').textContent = ''; }); await page.click('#tidy'); await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('図面を整える'), null, { timeout: 30000 }); return page.textContent('#status'); };
const memoKept = page => page.evaluate(() => xml.includes('memo note') && xml.includes('annotation'));

try {
  console.log('# draw.io with RTL bridge plugin');
  const { page, frame, downloads } = await open();
  check('offline: a request to another host is refused by the page policy, in the tool and in draw.io', await Promise.all([page, frame].map(p => p.evaluate(() => new Promise(ok => { addEventListener('securitypolicyviolation', e => ok(e.effectiveDirective === 'connect-src'), { once: true }); fetch('http://example.invalid/').catch(() => {}); setTimeout(() => ok(false), 3000); })))).then(a => a.every(Boolean)));
  const mods = await page.evaluate(async () => Object.keys(await api('library')));
  const titles = await page.evaluate(async () => (await api('library-entries')).map(e => e.title));
  NPARTS = mods.length; NENTRIES = titles.length;
  const PRESETS = await page.evaluate(async () => Object.values(await api('library')).reduce((s, m) => s + (m.palette ? m.palette.length - 1 : 0), 0));  // extra palette entries (constant 0/1, counter/10 進)
  DFF = titles.indexOf('DFF'); EQ = titles.indexOf('EQ'); INPORT = titles.indexOf('入力ポート'); ZERO = titles.indexOf('定数 0'); ONE = titles.indexOf('定数 1'); SLICE = titles.indexOf('ビット取り出し');
  check('palette: every component (incl. gates), constants 0/1 and input/output ports', await paletteItems(frame) === NENTRIES && NENTRIES === NPARTS + PRESETS + 14 && titles.slice(-12).join() === '式,関数,状態,初期状態,既定値（default）,枠,タイミングチャート,信号名,High,Low,値,未規定' && mods.includes('nand2') && mods.includes('constant') && Math.min(DFF, EQ, INPORT, ZERO, ONE, SLICE) >= 0, JSON.stringify([await paletteItems(frame), titles]));
  check('outer add-part UI removed', await page.evaluate(n => !document.getElementById('insert') && !document.getElementById('module') && document.querySelectorAll('#parts li').length === n, NPARTS));
  const s0 = await state(frame), ir0 = await ir(page, false);

  // Palette placement is a native draw.io edit: one undo step, nothing else changes.
  await clickPalette(frame, page, DFF);
  const s1 = await state(frame);
  check('palette: one new undo step, earlier history kept', s1.hist === s0.hist + 1 && s1.next === s0.next + 1, JSON.stringify([s0.hist, s1.hist, s0.next, s1.next]));
  check('palette: dff instance added', eq(s1.insts, [...s0.insts, 'u_dff'].sort()), JSON.stringify(s1.insts));
  check('palette: layout, waypoint, page, zoom kept', eq(s1.ucnt, s0.ucnt) && eq(s1.points, s0.points) && s1.page === s0.page && s1.scale === s0.scale && eq(s1.annot, s0.annot) && await memoKept(page));
  await page.waitForFunction(() => (xml.match(/rtl_instance="u_dff"/g) || []).length === 1, null, { timeout: 10000 });
  const ir1 = await ir(page, false);
  check('palette: existing IR unchanged + new instance', eq(ir1.nets, ir0.nets) && ir1.instances.length === ir0.instances.length + 1);
  await act(frame, page, 'undo');
  let u = await state(frame);
  check('palette: undo removes only the placed part', eq(u.insts, s0.insts) && eq(u.ucnt, s0.ucnt) && eq(u.points, s0.points));
  await act(frame, page, 'undo', 3);
  u = await state(frame);
  check('palette: earlier user edits still undoable', u.next === s0.next - 3 && u.ucnt[0] === 180 && u.points.length === 0 && u.annot[1] === 300, JSON.stringify(u));
  await act(frame, page, 'redo', 4);
  u = await state(frame);
  check('palette: redo restores all', eq(u.insts, s1.insts) && eq(u.ucnt, s0.ucnt) && u.next === s1.next);

  // A second copy from the palette has the same instance name; Check reports it; 図面を整える fixes it in one undo step.
  await clickPalette(frame, page, DFF);
  await page.waitForFunction(() => (xml.match(/rtl_instance="u_dff"/g) || []).length === 2, null, { timeout: 10000 });
  const d0 = await state(frame);
  check('duplicate: two parts named u_dff', d0.insts.filter(n => n === 'u_dff').length === 2, JSON.stringify(d0.insts));
  await page.click('#check');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('Check'), null, { timeout: 10000 });
  const cv = await page.textContent('#checkView');
  check('duplicate: Check warns and suggests 図面を整える', cv.includes('u_dff -> u_dff_2') && cv.includes('図面を整える') && await page.isVisible('#checkBadge'), cv.slice(0, 300));
  const t1 = await tidy(page);
  const d1 = await state(frame);
  check('tidy: renamed in one undo step', eq(d1.insts, [...s0.insts, 'u_dff', 'u_dff_2'].sort()) && d1.next === d0.next + 1 && d1.hist === d0.hist + 1, JSON.stringify([t1, d1.insts, d0.next, d1.next]));
  check('tidy: domain labels added for the placed parts', d1.tags === d0.tags + 4, JSON.stringify([d0.tags, d1.tags]));
  check('tidy: layout kept', eq(d1.ucnt, d0.ucnt) && eq(d1.points, d0.points) && d1.page === d0.page && d1.scale === d0.scale && await memoKept(page));
  await act(frame, page, 'undo');
  u = await state(frame);
  check('tidy: undo restores duplicate names and labels', eq(u.insts, d0.insts) && u.tags === d0.tags);
  await act(frame, page, 'redo');
  check('tidy: redo re-applies', eq((await state(frame)).insts, d1.insts));
  await page.waitForTimeout(800);
  check('tidy: no-op adds no undo step', (await tidy(page)) === '図面を整える: 変更なし' && (await state(frame)).next === d1.next);
  await page.waitForFunction(() => !document.getElementById('checkView').textContent.includes('要整理'), null, { timeout: 10000 });
  check('tidy: Check has nothing left to tidy', true);
  // The instance-name label is a %rtl_instance% placeholder resolved from the part (draw.io looks up ancestors).
  const shownNames = await frame.evaluate(() => { const g = __ui.editor.graph; return Object.values(g.model.cells).filter(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_decor') === 'name').map(c => g.getLabel(c)).sort(); });
  check('placeholder: instance names rendered from the part', eq(shownNames, [...d1.insts].sort()), JSON.stringify(shownNames));

  // A wire the user draws: drag from the tip of u_dff.q to the tip of u_dff_2.d (real mouse events).
  const fbox = await page.locator('#editor').boundingBox();
  const scr = (x, y) => frame.evaluate(([x, y]) => { const g = __ui.editor.graph, r = g.container.getBoundingClientRect(), t = g.view.translate, sc = g.view.scale; return [r.left + (x + t.x) * sc - g.container.scrollLeft, r.top + (y + t.y) * sc - g.container.scrollTop]; }, [x, y]);
  const tipOf = name => frame.evaluate(n => { const g = __ui.editor.graph, m = g.model; const c = Object.values(m.cells).find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_pin') === n.split('.')[1] && c.parent.value && c.parent.value.getAttribute && c.parent.value.getAttribute('rtl_instance') === n.split('.')[0]);
    const p = c.parent.geometry, q = c.geometry, pt = JSON.parse(/points=([^;]+)/.exec(c.style)[1])[0]; return [p.x + q.x + pt[0] * q.width, p.y + q.y + pt[1] * q.height]; }, name);
  await frame.evaluate(() => { const g = __ui.editor.graph; g.zoomTo(1); const b = g.getGraphBounds(); g.container.scrollLeft = b.x - 40; g.container.scrollTop = b.y - 40; });
  await page.waitForTimeout(300);
  const [ax, ay] = await scr(...await tipOf('u_dff.q')), [bx, by] = await scr(...await tipOf('u_dff_2.d'));
  const w0 = await state(frame);
  await page.mouse.move(fbox.x + ax - 30, fbox.y + ay - 30); await page.mouse.move(fbox.x + ax, fbox.y + ay, { steps: 5 }); await page.waitForTimeout(400);
  await page.mouse.down(); await page.mouse.move(fbox.x + (ax + bx) / 2, fbox.y + (ay + by) / 2 + 15, { steps: 8 }); await page.mouse.move(fbox.x + bx, fbox.y + by, { steps: 8 }); await page.waitForTimeout(400); await page.mouse.up(); await page.waitForTimeout(800);
  const drawn = await frame.evaluate(() => { const m = __ui.editor.graph.model; const e = Object.values(m.cells).find(c => c.edge && !(c.value && c.value.getAttribute && c.value.getAttribute('rtl_kind'))); return e && { id: e.id, src: e.source && e.source.value.getAttribute('rtl_pin'), tgt: e.target && e.target.value.getAttribute('rtl_pin'), style: e.style }; });
  check('user wire: connects stub tips', drawn && drawn.src === 'q' && drawn.tgt === 'd' && /exitX=1;/.test(drawn.style) && /entryX=0;/.test(drawn.style), JSON.stringify(drawn));
  check('user wire: no arrowhead (configured default edge style)', drawn && /endArrow=none/.test(drawn.style), JSON.stringify(drawn));
  await page.waitForFunction(id => xml.includes('id="' + id + '"'), drawn && drawn.id, { timeout: 10000 });
  check('user wire: unnamed net gets no visible name', (await tidy(page)) === '図面を整える: 変更なし');
  await act(frame, page, 'undo');
  check('user wire: undo removes it', (await state(frame)).next === w0.next);

  // Symbol update: register a custom counter symbol on the (temp copy) server, then 外観更新.
  const reg = await page.evaluate(async () => {
    const doc = new DOMParser().parseFromString((await api('symbol', { module: 'counter' })).text, 'text/xml');
    const body = doc.querySelector('object[rtl_kind="instance"]'), cell = body.querySelector('mxCell');
    cell.setAttribute('style', 'rounded=1;fillColor=#ffeeaa;whiteSpace=wrap;html=0;connectable=0;');
    cell.querySelector('mxGeometry').setAttribute('width', '160');
    const deco = doc.createElement('mxCell'); for (const [k, v] of Object.entries({ id: 'deco', value: 'CNT', style: 'text;', vertex: '1', parent: body.getAttribute('id') })) deco.setAttribute(k, v);
    const g = doc.createElement('mxGeometry'); for (const [k, v] of Object.entries({ x: '5', y: '5', width: '30', height: '15', as: 'geometry' })) g.setAttribute(k, v);
    deco.append(g); doc.querySelector('root').append(deco);
    return api('register-symbol', { module: 'counter', text: new XMLSerializer().serializeToString(doc) });
  });
  check('symbol registered (temp copy)', reg.saved === true);
  await page.waitForTimeout(800);
  const s2 = await state(frame), irL2 = await ir(page, true), ir2 = await ir(page, false);
  await page.click('#sync');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('外観更新:'), null, { timeout: 30000 });
  check('sync: count', (await page.textContent('#status')) === '外観更新: 1', await page.textContent('#status'));
  const s3 = await state(frame);
  check('sync: one new undo step', s3.next === s2.next + 1 && s3.hist === s3.next, JSON.stringify([s2.hist, s2.next, s3.hist, s3.next]));
  check('sync: style updated', s3.style.includes('fillColor=#ffeeaa'));
  check('sync: instance position kept, size from the symbol', eq(s3.ucnt.slice(0, 2), s2.ucnt.slice(0, 2)) && s3.ucnt[2] === 160, JSON.stringify([s2.ucnt, s3.ucnt]));
  const plainIds = ps => ps.filter(p => !p.includes('.decor'));
  check('sync: port IDs kept (+ decoration)', eq(plainIds(s3.pins), plainIds(s2.pins)) && s3.pins.some(p => /\.decor\d/.test(p)), JSON.stringify([s2.pins, s3.pins]));
  check('sync: wire waypoint kept', eq(s3.points, s2.points));
  check('sync: page, zoom, scroll, other page kept', s3.page === s2.page && s3.scale === s2.scale && eq(s3.scroll, s2.scroll) && eq(s3.pages, s2.pages) && await memoKept(page));
  check('sync: IR identical before/after', eq(await ir(page, false), ir2));
  await act(frame, page, 'undo'); await page.waitForTimeout(800);
  u = await state(frame);
  check('sync: undo restores previous appearance', u.style === s2.style && eq(u.pins, s2.pins) && eq(u.insts, s2.insts));
  check('sync: IR identical after undo', eq(await ir(page, true), irL2));
  await act(frame, page, 'redo'); await page.waitForTimeout(800);
  u = await state(frame);
  check('sync: redo re-applies appearance', u.style === s3.style && eq(u.pins, s3.pins));
  await page.click('#sync');
  await page.waitForFunction(() => document.getElementById('status').textContent === '外観更新: 0', null, { timeout: 30000 });
  check('sync: no-op adds no undo step', (await state(frame)).hist === s3.hist);

  // Clock colors: a user recolors a clock pin while the Memo page is shown; Check reports it;
  // 図面を整える shows the RTL page and restores the color (page switch + one edit).
  const pinFill = () => frame.evaluate(() => { const s = __ui.editor.graph.model.getCell('u_ff.clk').style; return /strokeColor=([^;]+)/.exec(s)[1]; });
  const domainColor = await pinFill();
  await frame.evaluate(() => { const g = __ui.editor.graph; g.setCellStyles('strokeColor', '#ff0000', [g.model.getCell('u_ff.clk')]); });
  await page.waitForFunction(() => /id="u_ff.clk"[^>]*>\s*<mxCell[^>]*strokeColor=#ff0000/.test(xml), null, { timeout: 10000 });
  await page.click('#check');
  await page.waitForFunction(() => document.getElementById('checkView').textContent.includes('u_ff.clk: clock pin color'), null, { timeout: 10000 });
  check('colors: Check warns about stale clock color', true);
  await frame.evaluate(() => __ui.selectPage(__ui.pages[1]));
  const c0 = await state(frame);
  await tidy(page);
  const c1 = await state(frame);
  check('colors: from other page, RTL page shown and pin repainted', c0.page === 'Memo' && c1.page === 'RTL' && await pinFill() === domainColor && c1.hist === c0.hist + 2, JSON.stringify([c0.page, c1.page, await pinFill(), domainColor, c0.hist, c1.hist]));
  await act(frame, page, 'undo');
  check('colors: undo restores user color', await pinFill() === '#ff0000');
  await act(frame, page, 'redo');
  check('colors: redo repaints', await pinFill() === domainColor);

  // Junction dots (ripple counter): from draw.io's own routes; the whole of 図面を整える is one undo step,
  // including the second pass that follows the re-routed wires. Undo removes the dots again.
  await page.selectOption('#example', 'ripple'); await page.evaluate(() => sample());
  await frame.waitForFunction(() => __ui.editor.graph.model.getCell('u_inv2'), null, { timeout: 20000 }); await page.waitForTimeout(1500);
  const dots = () => frame.evaluate(() => Object.values(__ui.editor.graph.model.cells).filter(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_kind') === 'junction').length);
  // The user drops a wire end on the middle of a stub (entryX=0.6): pass 1 re-attaches it, pass 2 places the dots.
  await frame.evaluate(() => { const g = __ui.editor.graph; g.setCellStyles('entryX', '0.6', [g.model.getCell('edge_s0_1')]); });
  await page.waitForTimeout(800);
  const j0 = await state(frame);
  await tidy(page);
  const j1 = await state(frame);
  check('junctions: dots placed, one undo step', await dots() === 5 && j1.next === j0.next + 1 && j1.hist === j0.hist + 1, JSON.stringify([await dots(), j0.next, j1.next, await page.textContent('#status')]));
  const after = await page.evaluate(async () => (await api('check', { text: xml, page: page(), routes: await routes(false) })).warnings.filter(w => w.startsWith('要整理')));
  check('junctions: nothing left to tidy (dots match the routes)', after.length === 0, JSON.stringify(after));
  await act(frame, page, 'undo');
  check('junctions: undo removes dots and restores the wire end', await dots() === 0 && await frame.evaluate(() => /entryX=0.6/.test(__ui.editor.graph.model.getCell('edge_s0_1').style)));
  await act(frame, page, 'redo');
  check('junctions: redo restores them', await dots() === 5);
  check('samples: ripple brings its scenario', JSON.parse(await page.inputValue('#scenario')).cycles === 20, await page.inputValue('#scenario'));

  // A .drawio sample opens as drawn (feedback wire keeps its waypoints) with its own scenario.
  await page.selectOption('#example', 'lfsr'); await page.evaluate(() => sample());
  await frame.waitForFunction(() => __ui.editor.graph.model.getCell('c_next'), null, { timeout: 20000 }); await page.waitForTimeout(1000);
  const loopPoints = await frame.evaluate(() => { const e = Object.values(__ui.editor.graph.model.cells).find(c => c.edge && c.target && c.target.id === 'u_reg.d'); return e && e.geometry.points ? e.geometry.points.length : 0; });
  check('samples: lfsr feedback wire keeps its waypoints', loopPoints === 4, String(loopPoints));
  check('samples: lfsr brings its scenario', JSON.parse(await page.inputValue('#scenario')).cycles === 20 && !('en' in JSON.parse(await page.inputValue('#scenario')).patterns), await page.inputValue('#scenario'));
  // Wires to bottom stubs end at the tip, as draw.io draws it (direction=south rotates connection points).
  await page.selectOption('#example', 'accumulator'); await page.evaluate(() => sample());
  await frame.waitForFunction(() => __ui.editor.graph.model.getCell('u_mux.sel'), null, { timeout: 20000 }); await page.waitForTimeout(1000);
  const tipGap = await frame.evaluate(() => { const g = __ui.editor.graph, v = g.view, pin = v.getState(g.model.getCell('u_mux.sel'));
    const e = Object.values(g.model.cells).find(c => c.edge && c.target && c.target.id === 'u_mux.sel'), p = v.getState(e).absolutePoints.slice(-1)[0];
    return [Math.round((p.x - (pin.x + pin.width / 2)) / v.scale), Math.round((p.y - (pin.y + pin.height)) / v.scale)]; });
  check('bottom stub: MUX select wire ends at the stub tip', tipGap[0] === 0 && tipGap[1] === 0, JSON.stringify(tipGap));

  // v1.0.0 hierarchy (one page = one module): hier_adder = top -> adder4 -> full_adder -> half_adder, and reg4.
  await page.selectOption('#example', 'hier_adder'); await page.evaluate(() => sample());
  await frame.waitForFunction(() => __ui.pages.length === 5 && __ui.editor.graph.model.getCell('u_reg'), null, { timeout: 20000 });
  await page.waitForFunction(() => document.querySelectorAll('#modules li[data-module]').length === 4, null, { timeout: 20000 });
  const fileMods = await page.evaluate(() => [...document.querySelectorAll('#modules li')].map(l => l.dataset.module));
  check('hier: side panel lists the modules of the file', eq(fileMods, ['half_adder', 'full_adder', 'adder4', 'reg4']), JSON.stringify(fileMods));
  // The instance links to its page: draw.io shows the link under the selection; clicking it opens the page.
  await frame.evaluate(() => __ui.editor.graph.setSelectionCell(__ui.editor.graph.model.getCell('u_reg'))); await page.waitForTimeout(500);
  const link = await frame.evaluateHandle(() => [...document.querySelectorAll('a')].find(a => a.offsetParent && a.getAttribute('href') === 'data:page/id,mod_reg4'));
  check('hier: selected instance shows the link to its page', !!link.asElement());
  if (link.asElement()) { await link.asElement().click(); await page.waitForTimeout(500); }
  check('hier: clicking the link opens the module page', await frame.evaluate(() => __ui.currentPage.getName()) === 'reg4');
  await frame.evaluate(() => { __ui.editor.graph.clearSelection(); __ui.selectPage(__ui.pages[0]); }); await page.waitForTimeout(500);
  const h0 = await state(frame);
  await page.click('#modules li[data-module="reg4"] button');
  await frame.waitForFunction(() => __ui.editor.graph.model.getCell('u_reg4'), null, { timeout: 10000 });
  const h1 = await state(frame);
  check('hier: 置く places the module on the selected page, one undo step', h1.insts.includes('u_reg4') && h1.next === h0.next + 1 && h1.page === 'RTL', JSON.stringify([h0.next, h1.next, h1.insts, h1.page]));
  const placed = await frame.evaluate(() => { const m = __ui.editor.graph.model, c = m.getCell('u_reg4');
    return { link: c.value.getAttribute('link'), pins: m.getChildCells(c).filter(k => k.value && k.value.getAttribute && k.value.getAttribute('rtl_kind') === 'pin').map(k => k.value.getAttribute('rtl_pin')).sort(), label: c.value.getAttribute('label') }; });
  check('hier: placed block = module ports as pins, linked to the page', eq(placed, { link: 'data:page/id,mod_reg4', pins: ['clk', 'd', 'q', 'rst_n'], label: 'reg4' }), JSON.stringify(placed));
  await act(frame, page, 'undo');
  check('hier: undo removes the placed module', !(await state(frame)).insts.includes('u_reg4'));

  // v1.0.1: the same modules as a draw.io palette right below "RTL 部品".
  const modPalette = () => frame.evaluate(() => { const ts = [...document.querySelectorAll('.geSidebarContainer .geTitle')].filter(t => t.offsetParent || t.isConnected), i = ts.findIndex(t => t.textContent.includes('このファイルのモジュール'));
    return i < 0 ? null : { n: ts.filter(t => t.textContent.includes('このファイルのモジュール')).length, above: ts[i - 1].textContent.includes('RTL 部品'), items: ts[i].nextElementSibling.querySelectorAll('.geItem').length, open: ts[i].nextElementSibling.firstChild.style.display !== 'none' }; });
  const until = async (what, f) => { let v; for (let i = 0; i < 40; i++) { v = await f(); if (v) return true; await page.waitForTimeout(250); } console.log('  timeout: ' + what); return false; };
  const palIs = (n, open = true) => until('palette ' + n, async () => eq(await modPalette(), { n: 1, above: true, items: n, open }));
  const modItem = async i => (await frame.evaluateHandle(i => [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('このファイルのモジュール')).nextElementSibling.querySelectorAll('.geItem')[i], i)).asElement();
  check('module palette: 4 modules, right below RTL 部品', await palIs(4), JSON.stringify(await modPalette()));
  const m0 = await state(frame);
  await (await modItem(3)).click(); await page.waitForTimeout(800);
  const m1 = await state(frame);
  check('module palette: click places the module in one undo step', m1.next === m0.next + 1 && m1.insts.length === m0.insts.length + 1 && m1.insts.includes('u_reg4'), JSON.stringify([m0.next, m1.next, m1.insts]));
  await page.waitForFunction(() => xml.includes('u_reg4'), null, { timeout: 10000 });
  const mi = (await ir(page, true)).instances.find(i => i.name === 'u_reg4');
  check('module palette: placed part is the module, linked to its page', !!mi && mi.module === 'reg4' && await frame.evaluate(() => Object.values(__ui.editor.graph.model.cells).some(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_instance') === 'u_reg4' && c.value.getAttribute('link') === 'data:page/id,mod_reg4')), JSON.stringify(mi));
  await act(frame, page, 'undo');
  check('module palette: undo removes it', eq((await state(frame)).insts, m0.insts));
  // Drag and drop with the mouse.
  { const it = await (await modItem(3)).boundingBox(), cv = await frame.evaluate(() => { const r = __ui.diagramContainer.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }), fr = await (await page.$('#editor')).boundingBox();
    await page.mouse.move(it.x + it.width / 2, it.y + it.height / 2); await page.mouse.down();
    await page.mouse.move(fr.x + cv[0] - 20, fr.y + cv[1], { steps: 8 }); await page.mouse.move(fr.x + cv[0], fr.y + cv[1], { steps: 4 }); await page.mouse.up(); await page.waitForTimeout(800); }
  check('module palette: drag and drop places the module', (await state(frame)).insts.includes('u_reg4'));
  await act(frame, page, 'undo');
  await page.waitForFunction(() => !xml.includes('u_reg4'), null, { timeout: 10000 });
  const shows = name => frame.evaluate(n => [...[...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('このファイルのモジュール')).nextElementSibling.querySelectorAll('.geItem')].some(i => i.textContent.includes(n)), name);
  // It follows the file: page names and ports, the selected page, files without modules; a collapsed palette stays collapsed.
  await frame.evaluate(() => { const p = __ui.pages.find(p => p.getName() === 'reg4'); __ui.editor.graph.model.execute(new RenamePage(__ui, p, 'store4')); });
  const entryTitles = () => page.evaluate(() => JSON.parse(palettes.rtlmodules).map(e => e.title));
  check('module palette: follows a renamed page', await until('rename', async () => (await entryTitles()).includes('store4')) && await palIs(4) && await shows('store4') && !await shows('reg4'), JSON.stringify(await entryTitles()));
  await act(frame, page, 'undo');
  check('module palette: and its undo', await until('rename undo', async () => (await entryTitles()).includes('reg4')) && await palIs(4) && await shows('reg4') && !await shows('store4'));
  await frame.evaluate(() => [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('このファイルのモジュール')).click());
  await page.selectOption('#page', { label: 'adder4' });
  check('module palette: another target page: the list changes, stays collapsed', await until('page', async () => { const t = await entryTitles(); return t.includes('RTL') && !t.includes('adder4'); }) && await until('collapsed', async () => { const p = await modPalette(); return p && p.n === 1 && p.above && !p.open; }), JSON.stringify([await entryTitles(), await modPalette()]));
  await page.selectOption('#page', { label: 'RTL' });
  await frame.evaluate(() => [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('このファイルのモジュール')).click());
  check('module palette: opens again with the items', await palIs(4), JSON.stringify(await modPalette()));
  // If draw.io's internals changed, nothing is reported to the user and 置く still works.
  await frame.evaluate(() => { window.__add = __ui.sidebar.addPalette; __ui.sidebar.addPalette = () => { throw Error('changed'); }; });
  await page.evaluate(() => { palettes.rtlmodules = ''; return renderModules(xml); }); await page.waitForTimeout(500);
  const quiet = await page.evaluate(() => document.getElementById('message').hidden);
  await page.click('#modules li[data-module="reg4"] button');
  check('module palette: failure is quiet, 置く still works', quiet && await until('put', async () => (await state(frame)).insts.includes('u_reg4')));
  await act(frame, page, 'undo'); await frame.evaluate(() => { __ui.sidebar.addPalette = window.__add; });
  await page.evaluate(() => { palettes.rtlmodules = ''; return renderModules(xml); });
  if (hasIcarus) {
    await page.waitForFunction(() => !xml.includes('u_reg4'), null, { timeout: 10000 });
    await page.click('#run');
    await page.waitForFunction(() => ['シミュレーション完了', 'エラー'].includes(document.getElementById('status').textContent), null, { timeout: 60000 });
    check('hier: simulation of the hierarchy completed', (await page.textContent('#status')) === 'シミュレーション完了', await page.textContent('#message'));
    const rows = () => page.evaluate(() => [...document.querySelectorAll('#wave .row')].map(r => r.dataset.signal));
    const w0 = await rows();
    check('hier: module signals hidden by default', w0.includes('sum') && w0.includes('q') && !w0.some(n => n.startsWith('u_')), JSON.stringify(w0));
    await page.check('#showHier');
    const w1 = await rows();
    check('hier: 下位モジュールも表示 shows u_reg.u_q.q and u_add.u_fa3.u_ha2.s', w1.includes('u_reg.u_q.q') && w1.includes('u_add.u_fa3.u_ha2.s'), JSON.stringify(w1.slice(0, 40)));
    await page.uncheck('#showHier');
  } else console.log('SKIP hier run: iverilog not installed');
  await page.selectOption('#example', 'demo'); await page.evaluate(() => sample());
  check('module palette: removed for a file without modules', await until('no palette', async () => await modPalette() === null));

  // v1.2.0: wires led around parts, with the routes draw.io really draws.
  {
    const I = (name, module, x, y) => ({ name, module, parameters: {}, x, y }), chain = { version: 1,
      ports: [{ name: 'd', direction: 'input', width: 1, x: 40, y: 100 }, { name: 'clk', direction: 'input', width: 1, role: 'clock', x: 40, y: 200 }, { name: 'rst_n', direction: 'input', width: 1, role: 'reset', active: 'low', x: 40, y: 240 }, { name: 'hit', direction: 'output', width: 1, x: 1000, y: 110 }],
      instances: [I('u1', 'dff', 220, 90), I('u2', 'dff', 420, 90), I('u3', 'dff', 620, 90), I('ua', 'and3', 820, 90)],
      nets: [['top.d', ['u1.d']], ['u1.q', ['u2.d', 'ua.a']], ['u2.q', ['u3.d', 'ua.b']], ['u3.q', ['ua.c']], ['ua.y', ['top.hit']]].map(([driver, sinks], j) => ({ name: 'net_' + (j + 1), driver, sinks })) };
    await page.evaluate(async d => load((await api('export', { design: d })).text, true), chain); await page.waitForTimeout(1500);
    const report = () => page.evaluate(async () => { const t = (await call('getXml')).xml; return (await api('check', { text: t, page: page_(), routes: await routes(false) })).warnings; });
    await page.evaluate(() => { window.page_ = page; });
    const logic = () => page.evaluate(async () => logicalIR((await call('getXml')).xml)), l0 = await logic(), w0 = await report(), n0 = (await state(frame)).next;
    await tidy(page); const n1 = (await state(frame)).next, w1 = await report();
    check('routing: wires over parts are found and led around in one undo step', w0.some(w => w.includes('led around')) && w1.length === 0 && n1 === n0 + 1 && await logic() === l0, JSON.stringify([w0, w1, n0, n1]));
    // A moved part: the tool's own wires follow with 図面を整える; a wire bent by the person stays.
    const bend = await frame.evaluate(() => { const g = __ui.editor.graph, m = g.model, e = Object.values(m.cells).find(c => c.edge && c.target && c.target.id === 'top.hit'); m.beginUpdate(); try { const c = m.getCell('ua'), q = c.geometry.clone(); q.y += 100; m.setGeometry(c, q); const k = e.geometry.clone(); k.points = [new mxPoint(960, 220), new mxPoint(960, 120)]; m.setGeometry(e, k); } finally { m.endUpdate(); } return e.id; });
    await page.waitForTimeout(500); await tidy(page); const w2 = await report(), kept = await frame.evaluate(id => __ui.editor.graph.model.getCell(id).geometry.points.map(p => [p.x, p.y]), bend);
    check('routing: after moving a part the wires are led again, the bent one is kept', w2.length === 0 && eq(kept, [[960, 220], [960, 120]]) && await logic() === l0, JSON.stringify([w2, kept]));
    await frame.evaluate(() => __ui.editor.undoManager.undo()); await page.waitForTimeout(300);
    for (const name of ['bits', 'edge', 'lfsr', 'shift', 'ripple', 'accumulator', 'hier_adder']) {
      await page.selectOption('#example', name); await page.evaluate(() => sample()); await page.waitForTimeout(1500); await tidy(page); const w = await report();
      check('routing: sample ' + name + ' has no unclear wires and is tidy after one 図面を整える', w.filter(x => !x.startsWith('派生クロック')).length === 0, JSON.stringify(w));
    }
    await page.selectOption('#example', 'demo');
  }

  // Run Icarus: grouped waveform, no automatic download.
  if (hasIcarus) {
    // Use the original demo document (placed parts are unconnected and would fail validation).
    await page.evaluate(() => sample()); await page.waitForTimeout(1500);
    await page.click('#run');
    await page.waitForFunction(() => /^(シミュレーション完了|エラー)/.test(document.getElementById('status').textContent), null, { timeout: 60000 });
    await page.waitForTimeout(500);
    check('run: Icarus completed, expected values met', (await page.textContent('#status')) === 'シミュレーション完了（期待値と一致）' && (await page.textContent('#runInfo')).includes('期待値 16/16') && await page.locator('#wave .mismatch').count() === 0, await page.textContent('#message'));
    // v1.2.0: a wrong expectation is reported and marked in the waveform.
    await page.evaluate(() => { const s = JSON.parse($('scenario').value); s.expect.out[5] = 0; $('scenario').value = JSON.stringify(s); });
    await page.click('#run'); await page.waitForFunction(() => document.getElementById('status').textContent === 'シミュレーション完了（不一致あり）', null, { timeout: 60000 });
    check('run: a value that differs is listed and marked', (await page.textContent('#message')).includes('サイクル 5（55 ns）の out: 期待 0、結果 1') && await page.locator('#wave .mismatch').count() === 1, await page.textContent('#message'));
    await page.evaluate(() => { const s = JSON.parse($('scenario').value); s.expect = { gone: [1] }; $('scenario').value = JSON.stringify(s); });
    await page.click('#run'); await page.waitForFunction(() => document.getElementById('status').textContent === 'シミュレーション完了（期待値の一部は未確認）', null, { timeout: 60000 });
    check('run: expectation for a signal that is not in the drawing is reported, not skipped', (await page.textContent('#message')).includes('expect の gone は図面にない'));
    await page.evaluate(() => { const s = JSON.parse($('scenario').value); delete s.expect; $('scenario').value = JSON.stringify(s); });
    await page.click('#run'); await page.waitForFunction(() => document.getElementById('status').textContent === 'シミュレーション完了', null, { timeout: 60000 });
    check('run: without expectations as before', await page.locator('#message').isHidden() && await page.locator('#wave .mismatch').count() === 0);
    const rows = () => page.evaluate(() => [...document.querySelectorAll('#wave .row')].map(r => r.dataset.signal));
    const r0 = await rows();
    check('run: ports first, then internal nets', eq(r0.slice(0, 4), ['clk', 'rst_n', 'en', 'out']) && r0.includes('count') && !r0.includes('enable_net'), JSON.stringify(r0));
    await page.check('#showInternal');
    const r1 = await rows();
    check('run: internal/alias rows on request', r1.length > r0.length && r1.includes('enable_net'), JSON.stringify(r1));
    const box = await page.locator('#wave svg').boundingBox();
    await page.mouse.click(box.x + box.width * 0.5, box.y + 40);
    check('run: cursor shows values', (await page.textContent('#cursorTime')).endsWith('ns') && await page.evaluate(() => document.querySelectorAll('#wave .row .v').length > 0));
    check('run: no automatic VCD download', downloads.length === 0, JSON.stringify(downloads));
    check('run: VCD保存 enabled', await page.isEnabled('#vcd'));
  } else console.log('SKIP run: iverilog not installed');

  // Top ports from the palette (entries after the parts): plain attributes, copies renamed by 図面を整える.
  await clickPalette(frame, page, INPORT); await clickPalette(frame, page, INPORT);
  await page.waitForFunction(() => (xml.match(/rtl_name="in"/g) || []).length === 2, null, { timeout: 10000 });
  check('port palette: dropped input ports carry rtl_name/rtl_direction/rtl_width, no rtl_data', await page.evaluate(() => /rtl_direction="input"/.test(xml) && /rtl_width="1"/.test(xml) && !xml.includes('rtl_data')));
  const p0 = await state(frame), tp = await tidy(page);
  await page.waitForFunction(() => xml.includes('rtl_name="in_2"'), null, { timeout: 10000 });
  const pn = (await ir(page, true)).ports.map(p => p.name);
  const p1 = await state(frame);
  check('port palette: copy renamed in -> in_2 in one undo step', pn.includes('in') && pn.includes('in_2') && p1.next === p0.next + 1, JSON.stringify([tp, pn, p0.next, p1.next]));
  await clickPalette(frame, page, ONE);
  await page.waitForFunction(() => /rtl_module="constant"[^>]*param_VALUE="1"|param_VALUE="1"[^>]*rtl_module="constant"/.test(xml), null, { timeout: 10000 });
  check('constant palette: 定数 1 placed showing 1', await frame.evaluate(() => Object.values(__ui.editor.graph.model.cells).some(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'constant' && c.value.getAttribute('label') === '1')));
  await frame.evaluate(() => { const g = __ui.editor.graph, c = Object.values(g.model.cells).find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'constant'); const v = c.value.cloneNode(true); v.setAttribute('param_WIDTH', '4'); v.setAttribute('param_VALUE', '10'); g.model.setValue(c, v); });
  await page.waitForFunction(() => xml.includes('param_VALUE="10"'), null, { timeout: 10000 });
  const k0 = await state(frame); await tidy(page);
  await frame.waitForFunction(() => Object.values(__ui.editor.graph.model.cells).some(c => c.value && c.value.getAttribute && c.value.getAttribute('label') === "4'hA"), null, { timeout: 10000 });
  const k2 = await state(frame);
  check('constant: tidy shows the edited value 4\'hA in one undo step', k2.next === k0.next + 1, JSON.stringify([k0.next, k2.next]));
  // v1.1.2: Edit Data lists every parameter of a placed part, and 外観更新 adds missing rows to older drawings (one undo step).
  const eqv = v => frame.evaluate(v => { const g = __ui.editor.graph, c = g.model.getCell('u_cmp'), q = c.value.cloneNode(true); if (v === null) ['param_VALUE', 'param_WIDTH'].forEach(k => q.removeAttribute(k)); if (v !== undefined) g.model.setValue(c, q); return g.model.getCell('u_cmp').value.getAttribute('param_VALUE'); }, v);
  check('parameters: the sample lists them', await eqv() === '3'); await eqv(null); await page.waitForTimeout(500);
  const e0 = await state(frame); await page.click('#sync'); await page.waitForFunction(() => document.getElementById('status').textContent.includes('パラメータの行を追加: 1'), null, { timeout: 10000 }); const e1 = await state(frame);
  check('parameters: 外観更新 adds the missing rows in one undo step', await eqv() === '3' && e1.next === e0.next + 1, JSON.stringify([e0.next, e1.next]));
  await frame.evaluate(() => { const g = __ui.editor.graph; g.setSelectionCell(g.model.getCell('u_cmp')); __ui.actions.get('editData').funct(); }); await page.waitForTimeout(500);
  const rows = await frame.evaluate(() => { const d = [...document.querySelectorAll('.geDialog')].pop(); return [d.innerText, [...d.querySelectorAll('textarea')].findIndex(t => t.value === '3')]; });
  check('parameters: Edit Data shows param_VALUE and param_WIDTH', /param_VALUE/.test(rows[0]) && /param_WIDTH/.test(rows[0]), rows[0]);
  const dlg = page.frameLocator('#editor').locator('.geDialog').last(); await dlg.locator('textarea').nth(rows[1]).fill('5'); await dlg.getByText('Apply', { exact: true }).click(); await page.waitForTimeout(500);
  check('parameters: the first 3 is VALUE, changed in the dialog', await eqv() === '5'); await tidy(page);
  check('parameters: the drawing shows A=5', await frame.waitForFunction(() => __ui.editor.graph.model.getCell('u_cmp.hit').value.getAttribute('label') === 'A=5', null, { timeout: 10000 }).then(() => true, () => false));
  await clickPalette(frame, page, SLICE);
  check('slice palette: small bar showing [0], no name or parameter text', await frame.evaluate(() => { const cs = Object.values(__ui.editor.graph.model.cells), c = cs.find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'slice'); return !!c && c.value.getAttribute('label') === '[0]' && c.geometry.width === 10 && !cs.some(k => k.parent === c && k.value && k.value.getAttribute && k.value.getAttribute('rtl_kind') === 'decor'); }));
  check('port palette: label follows the name', await frame.evaluate(() => Object.values(__ui.editor.graph.model.cells).some(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_name') === 'in_2' && c.value.getAttribute('label') === 'in_2')));
  await page.close();

  // ---------------------------------------------------------------- projects (v1.0.2)
  console.log('# files: save, open, unsaved changes');
  {
    const pg = await newPage(), dialogs = []; let answer = true;
    pg.on('dialog', d => { dialogs.push(d.type() + ': ' + d.message()); answer ? d.accept() : d.dismiss(); });
    pg.on('pageerror', e => console.log('  pageerror:', e.message));
    const boot = async () => { await pg.waitForFunction(() => document.getElementById('status').textContent && typeof saved === 'object' && saved !== null, null, { timeout: 90000 }); const f = pg.frames().find(f => f.url().includes('/drawio/')); await f.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 }); return f; };
    const isDirty = () => pg.evaluate(() => document.getElementById('project').classList.contains('dirty'));
    const waits = fn => pg.waitForFunction(fn, null, { timeout: 15000 }).then(() => true, () => false);
    const file = n => readFileSync(join(PROJECTS, n), 'utf8');
    // The file dialog: pick a name in a folder (created if needed); the same dialog for drawings and scenarios.
    const dialogFor = t => pg.waitForFunction(t => document.getElementById('fileDialog').open && document.getElementById('fileTitle').textContent.includes(t), t, { timeout: 15000 });
    const saveTo = async (kind, name) => { await dialogFor(kind); await pg.fill('#fileName', join(PROJECTS, name)); const title = await pg.textContent('#fileTitle'); await pg.keyboard.press('Enter'); await pg.waitForFunction(t => !document.getElementById('fileDialog').open || document.getElementById('fileTitle').textContent !== t, title, { timeout: 15000 }); };
    const move = (f, id) => f.evaluate(id => { const g = __ui.editor.graph; g.moveCells([g.model.getCell(id)], 10, 0); }, id);
    await pg.goto(`http://127.0.0.1:${PORT}/`); let f = await boot();
    const sampleOpen = async name => { await pg.selectOption('#example', name); await pg.click('#sample'); await pg.waitForFunction(() => saved !== null, null, { timeout: 15000 }); await pg.waitForTimeout(600); };
    await sampleOpen('hier_adder');
    check('file: a freshly opened sample is not dirty', !await isDirty());
    // Looking at pages (draw.io rewrites them) is not a change; an edit is; undoing it is not.
    for (const k of [1, 2, 3, 4, 0]) { await f.evaluate(k => __ui.selectPage(__ui.pages[k]), k); await pg.waitForTimeout(600); }
    await pg.waitForTimeout(800);
    check('file: viewing another page is not a change', !await isDirty());
    await move(f, 'u_reg'); check('file: an edit marks it unsaved', await waits(() => document.getElementById('project').classList.contains('dirty') && document.title.startsWith('●')));
    await act(f, pg, 'undo'); check('file: undoing it clears the mark', await waits(() => !document.getElementById('project').classList.contains('dirty')));
    // First save: asks for a name; drawing and scenario are written, with the target page.
    await move(f, 'u_reg'); await pg.selectOption('#page', { label: 'reg4' }); await pg.waitForTimeout(800);
    await pg.click('[data-tab=scenario]'); await pg.fill('#scenario', '{"cycles": 5,\n "patterns": {}}');
    await pg.click('#save'); await dialogFor('図面');
    check('file: save dialog suggests the sample name and starts in the configured folder', await pg.inputValue('#fileName') === 'hier_adder.drawio' && await pg.textContent('#fileDir') === shown(PROJECTS), await pg.textContent('#fileDir'));
    await pg.fill('#fileName', 'a:b'); await pg.keyboard.press('Enter'); check('file: bad name refused in the dialog', await waits(() => document.getElementById('fileError').textContent.includes('使えない文字')) && await pg.isVisible('#fileDialog'));
    await pg.fill('#fileName', 'cpu/加算器 1'); await pg.keyboard.press('Enter'); await saveTo('シナリオ', 'cpu/sc/top.json'); await dialogFor('シナリオ（ページ reg4）');  // first the sample's scenario, of another page
    check('file: then the new scenario: named after the page, in the same folder', await pg.inputValue('#fileName') === 'reg4.json' && await pg.textContent('#fileDir') === shown(join(PROJECTS, 'cpu'))); await pg.fill('#fileName', 'sc/基本'); await pg.keyboard.press('Enter');
    check('file: saved, mark cleared', await waits(() => document.getElementById('status').textContent.startsWith('保存しました')) && !await isDirty(), await pg.textContent('#message'));
    check('file: drawing and scenario written, nothing else', eq(readdirSync(join(PROJECTS, 'cpu')).sort(), ['sc', '加算器 1.drawio']) && file('cpu/sc/基本.json') === '{"cycles": 5,\n "patterns": {}}' && /<diagram[^>]*rtl_top="1"[^>]*>/.exec(file('cpu/加算器 1.drawio'))[0].includes('rtl_scenario="sc/基本.json"'), JSON.stringify(readdirSync(join(PROJECTS, 'cpu'))));
    // Overwriting: draw.io's Save button, Ctrl+S inside draw.io and in the tool.
    const clear = () => pg.evaluate(() => { document.getElementById('status').textContent = ''; });
    const saveBy = async (what, how) => { await move(f, 'u_reg'); const before = file('cpu/加算器 1.drawio'); await waits(() => document.getElementById('project').classList.contains('dirty')); await clear(); await how(); await waits(() => document.getElementById('status').textContent.startsWith('保存しました')); await pg.waitForTimeout(300); check('file: ' + what + ' overwrites the file', file('cpu/加算器 1.drawio') !== before && !await isDirty() && readdirSync(join(PROJECTS, 'cpu')).length === 2, await pg.textContent('#message')); };
    await f.evaluate(() => __ui.selectPage(__ui.pages[0])); await pg.waitForTimeout(500);
    await saveBy("draw.io's Save button", () => f.evaluate(() => [...document.querySelectorAll('button,a')].find(e => e.textContent.trim() === 'Save').click()));
    await saveBy('Ctrl+S in draw.io', () => pg.frameLocator('#editor').locator('.geDiagramContainer').first().press('Control+s'));
    await saveBy('Ctrl+S in the tool', () => pg.locator('#page').press('Control+s'));
    const ucount = await f.evaluate(() => __ui.editor.graph.model.getCell('u_reg').geometry.x);
    // Reload: reopens the project with drawing, scenario and target page. With unsaved changes the browser asks first.
    dialogs.length = 0; await pg.reload(); f = await boot(); await pg.waitForTimeout(500);
    check('file: reload reopens it (drawing, scenario, target page), no warning', dialogs.length === 0 && await pg.textContent('#project') === '加算器 1.drawio' && await pg.inputValue('#scenario') === '{"cycles": 5,\n "patterns": {}}' && await pg.evaluate(() => document.getElementById('page').selectedOptions[0].textContent) === 'reg4' && await f.evaluate(() => __ui.editor.graph.model.getCell('u_reg').geometry.x) === ucount && !await isDirty(), JSON.stringify(dialogs));
    await pg.click('#parts li[data-module="dff"] button'); await pg.waitForTimeout(1200); await pg.click('#back'); await pg.waitForTimeout(1500);
    check('file: the part shape editor keeps target page and saved state', await pg.evaluate(() => document.getElementById('page').selectedOptions[0].textContent) === 'reg4' && !await isDirty());
    await move(f, 'u_reg'); await waits(() => document.getElementById('project').classList.contains('dirty'));
    answer = false; await pg.click('#sample'); await pg.waitForTimeout(500);
    check('file: opening something else asks before discarding changes; cancel keeps them', dialogs.some(d => d.startsWith('confirm')) && await pg.textContent('#project') === '加算器 1.drawio' && await isDirty(), JSON.stringify(dialogs));
    dialogs.length = 0; answer = true; await pg.locator('#page').focus(); await pg.reload(); f = await boot(); await pg.waitForTimeout(500);
    check('file: leaving with unsaved changes warns', dialogs.some(d => d.startsWith('beforeunload')), JSON.stringify(dialogs));
    // Files changed outside: nothing is overwritten without asking.
    const drawn = file('cpu/加算器 1.drawio'), edited = drawn + '<!-- edited elsewhere -->'; writeFileSync(join(PROJECTS, 'cpu/加算器 1.drawio'), edited); await move(f, 'u_reg'); await waits(() => document.getElementById('project').classList.contains('dirty'));
    answer = false; dialogs.length = 0; await pg.click('#save'); await waits(() => document.getElementById('status').textContent === '保存を中止しました');
    check('file: drawing changed outside: asks, cancel writes nothing', dialogs.length === 1 && file('cpu/加算器 1.drawio') === edited && await isDirty(), JSON.stringify(dialogs));
    answer = true; await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    check('file: confirmed overwrite', !file('cpu/加算器 1.drawio').includes('elsewhere') && file('cpu/加算器 1.drawio') !== drawn && !await isDirty());
    writeFileSync(join(PROJECTS, 'cpu/sc/基本.json'), '{"cycles":9}'); await pg.click('[data-tab=scenario]'); await pg.fill('#scenario', '{"cycles": 5, "period": 10}'); answer = false; dialogs.length = 0; await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    check('file: scenario changed outside: asks, cancel keeps it and says so', dialogs.length === 1 && file('cpu/sc/基本.json') === '{"cycles":9}' && (await pg.textContent('#message')).includes('シナリオは保存していません') && await isDirty(), JSON.stringify(dialogs));
    answer = true; await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました')); check('file: scenario: confirmed overwrite', file('cpu/sc/基本.json').includes('"cycles": 5') && !await isDirty());
    // An invalid scenario does not block saving the drawing and does not replace the good file.
    await pg.click('[data-tab=scenario]'); await pg.fill('#scenario', '{"cycles":'); await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    check('file: invalid scenario: drawing saved, old JSON kept, still marked', (await pg.textContent('#message')).includes('JSON が不正') && file('cpu/sc/基本.json').includes('"cycles": 5') && await isDirty());
    // Save as: a changed scenario is not written into the first file without asking.
    await pg.fill('#scenario', '{"cycles":7}'); await pg.click('#saveAs'); await saveTo('図面', 'cpu/copy.drawio'); await dialogFor('シナリオ'); check('file: save as: asks where the changed scenario goes, the old place is suggested', await pg.inputValue('#fileName') === '基本.json');
    await saveTo('シナリオ', 'cpu/sc/copy.json'); await waits(() => document.getElementById('project').textContent === 'copy.drawio'); check('file: save as: first scenario untouched', file('cpu/sc/基本.json').includes('"cycles": 5') && file('cpu/sc/copy.json') === '{"cycles":7}');
    await pg.click('#open'); await dialogFor('図面');
    const listed = await pg.evaluate(() => [...document.querySelectorAll('#files button')].map(b => b.dataset.folder || b.dataset.file)); if (process.env.SHOT) await pg.screenshot({ path: process.env.SHOT.replace('.png', '_files.png') });
    await pg.click('#files button[data-file="加算器 1.drawio"]'); await pg.waitForFunction(() => saved !== null && drawing.path.endsWith('/加算器 1.drawio'), null, { timeout: 15000 });
    check('file: folder is listed, opening switches the scenario too', eq(listed, ['sc', 'copy.drawio', '加算器 1.drawio']) && (await pg.inputValue('#scenario')).includes('"cycles": 5') && !await isDirty(), JSON.stringify(listed));
    // Each page has its own scenario.
    await pg.selectOption('#page', { label: 'RTL' }).catch(() => pg.selectOption('#page', { index: 0 })); await pg.waitForTimeout(300); const own = await pg.inputValue('#scenario'); await pg.click('#scenarioOpen'); await dialogFor('シナリオ'); await pg.click('#fileUp').catch(() => {}); await pg.waitForTimeout(400);
    if (await pg.textContent('#fileDir') !== shown(join(PROJECTS, 'cpu'))) await pg.click('#files button[data-folder="cpu"]'); await pg.click('#files button[data-folder="sc"]'); await pg.click('#files button[data-file="copy.json"]'); await waits(() => document.getElementById('scenario').value === '{"cycles":7}');
    check('scenario: opened for this page only', own !== '{"cycles":7}' && (await pg.textContent('#scenarioPath')).includes('sc/copy.json') && await isDirty(), await pg.textContent('#scenarioPath'));
    await pg.selectOption('#page', { label: 'reg4' }); check('scenario: the other page keeps its own', (await pg.inputValue('#scenario')).includes('"cycles": 5') && await pg.textContent('#scenarioPath') === 'sc/基本.json');
    await pg.fill('#scenario', '{"cycles": 11}'); await pg.selectOption('#page', { index: 0 }); await pg.fill('#scenario', '{"cycles": 12}'); await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    check('scenario: changes of both pages are saved, each to its file', file('cpu/sc/基本.json') === '{"cycles": 11}' && file('cpu/sc/copy.json') === '{"cycles": 12}' && !await isDirty(), await pg.textContent('#message'));
    await pg.reload(); f = await boot(); await pg.waitForTimeout(600); await pg.click('[data-tab=scenario]'); const p0 = await pg.inputValue('#scenario'); await pg.selectOption('#page', { label: 'reg4' }); check('scenario: both are back after reopening', p0 === '{"cycles": 12}' && await pg.inputValue('#scenario') === '{"cycles": 11}');
    // Two pages with one file; then one of them goes its own way.
    await pg.click('#scenarioOpen'); await dialogFor('シナリオ'); await pg.click('#files button[data-file="copy.json"]'); await waits(() => document.getElementById('scenario').value === '{"cycles": 12}'); await pg.fill('#scenario', '{"cycles": 13}'); await pg.selectOption('#page', { index: 0 });
    const common = await pg.inputValue('#scenario'); await pg.click('#scenarioSaveAs'); await saveTo('シナリオ', 'cpu/sc/own.json'); await waits(() => document.getElementById('scenarioPath').textContent === 'sc/own.json'); await pg.fill('#scenario', '{"cycles": 14}'); await pg.selectOption('#page', { label: 'reg4' });
    check('scenario: a file used by two pages is one scenario, until saved under another name', common === '{"cycles": 13}' && await pg.textContent('#scenarioPath') === 'sc/copy.json' && !(await pg.inputValue('#scenario')).includes('14') && file('cpu/sc/own.json') === '{"cycles": 13}', await pg.inputValue('#scenario'));
    await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    // A file that is gone is reported; closing the dialog changes nothing.
    rmSync(join(PROJECTS, 'cpu/sc/copy.json')); await pg.reload(); f = await boot(); await pg.click('[data-tab=scenario]'); await pg.waitForTimeout(500); check('scenario: missing file reported, the drawing opens', (await pg.textContent('#message')).includes('copy.json') && (await pg.textContent('#project')) === '加算器 1.drawio', await pg.textContent('#message'));
    await pg.selectOption('#page', { label: 'reg4' }); await pg.click('#scenarioOpen'); await dialogFor('シナリオ'); await pg.keyboard.press('Escape'); await pg.waitForTimeout(300); const closed = !await pg.isVisible('#fileDialog'); await pg.click('#scenarioOpen'); await dialogFor('シナリオ'); await pg.click('#files button[data-file="基本.json"]'); await waits(() => document.getElementById('scenario').value === '{"cycles": 11}');
    check('scenario: Escape closes the dialog, another file can be chosen', closed && await pg.textContent('#scenarioPath') === 'sc/基本.json'); await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
    // Files of v1.3.0: <drawing>.scenario.json, and the address of then.
    writeFileSync(join(PROJECTS, 'old.drawio'), file('cpu/copy.drawio').replace(/ rtl_scenario="[^"]*"/g, '')); writeFileSync(join(PROJECTS, 'old.scenario.json'), '{"cycles": 21}'); await pg.goto(`http://127.0.0.1:${PORT}/?project=old`); f = await boot(); await pg.waitForTimeout(500);
    check('file: drawing of v1.3.0 opens with its scenario, unchanged', await pg.textContent('#project') === 'old.drawio' && await pg.inputValue('#scenario') === '{"cycles": 21}' && !await isDirty());
    rmSync(join(PROJECTS, 'old.drawio')); rmSync(join(PROJECTS, 'old.scenario.json')); await pg.goto(`http://127.0.0.1:${PORT}/?file=${encodeURIComponent(join(PROJECTS, 'cpu/加算器 1.drawio'))}`); f = await boot(); await pg.waitForTimeout(500);
    // Download (a copy elsewhere) and reading such a file: an unnamed drawing with the recorded target page.
    await pg.click('#saveAs'); await dialogFor('図面');
    const [dl] = await Promise.all([pg.waitForEvent('download'), pg.click('#downloadFile')]); const dlPath = join(work, dl.suggestedFilename()); await dl.saveAs(dlPath);
    await sampleOpen('demo'); await pg.setInputFiles('#file', dlPath); await waits(() => saved !== null && document.querySelectorAll('#page option').length === 5); await pg.waitForTimeout(600);
    check('file: download and read back a .drawio file', dl.suggestedFilename() === '加算器 1.drawio' && await pg.textContent('#project') === '（無題）' && await pg.evaluate(() => document.getElementById('page').selectedOptions[0].textContent) === 'reg4' && !await isDirty(), dl.suggestedFilename());
    writeFileSync(join(work, 'bad.drawio'), 'not a drawing'); await pg.setInputFiles('#file', join(work, 'bad.drawio')); await waits(() => !document.getElementById('message').hidden);
    check('file: an unreadable file is refused, the drawing stays', (await pg.textContent('#message')).includes('読み込めませんでした') && await pg.evaluate(() => document.querySelectorAll('#page option').length) === 5);
    // ---- project parts (v1.1.0): parts/<name>/ next to the drawing
    {
      const partDir = join(PROJECTS, 'cpu', 'parts', 'my_inv'); mkdirSync(partDir, { recursive: true });
      const sv = w => `module my_inv #(parameter WIDTH=${w})(input clk, input [WIDTH-1:0] a, output reg [WIDTH-1:0] y);\n always @(posedge clk) y<=~a;\nendmodule\n`;
      writeFileSync(join(partDir, 'my_inv.sv'), sv(1));
      await sampleOpen('demo'); check('parts: none while the drawing is not saved', await pg.isDisabled('#reloadParts') && await pg.evaluate(() => document.querySelectorAll('#projectParts li').length) === 0);
      await pg.click('#saveAs'); await saveTo('図面', 'cpu/parts test.drawio'); await saveTo('シナリオ', 'cpu/parts test.json');
      check('parts: saving into the project shows its parts; one without JSON offers a draft', await waits(() => document.querySelector('#projectParts li[data-part=my_inv] .problem')?.textContent.includes('component.json がありません')) && (await pg.textContent('#projectParts li[data-part=my_inv] button')) === 'JSON 作成');
      const palette = () => f.evaluate(() => { const ts = [...document.querySelectorAll('.geSidebarContainer .geTitle')], i = ts.findIndex(t => t.textContent.includes('プロジェクトの部品')); return i < 0 ? null : { above: ts[i - 1].textContent.includes('RTL 部品'), items: ts[i].nextElementSibling.querySelectorAll('.geItem').length }; });
      const poll = async fn => { for (let i = 0; i < 40; i++) { if (await fn()) return true; await pg.waitForTimeout(250); } return false; };
      f = pg.frames().find(x => x.url().includes('/drawio/'));
      check('parts: no palette yet', await palette() === null);
      if (hasIcarus) { await pg.click('#projectParts li[data-part=my_inv] button'); await waits(() => document.getElementById('message').textContent.includes('clk=clock')); check('parts: draft written from the .sv, guessed roles told', existsSync(join(partDir, 'component.json')) && (await pg.textContent('#message')).includes('clk=clock')); }
      const meta = { label: 'INV', description: 'registered inverter', parameters: { WIDTH: 1 }, ports: [{ name: 'clk', direction: 'input', role: 'clock' }, { name: 'a', direction: 'input', width: 'WIDTH' }, { name: 'y', direction: 'output', width: 'WIDTH' }] };
      const put = m => writeFileSync(join(partDir, 'component.json'), JSON.stringify(m));
      put(meta); await f.evaluate(() => window.dispatchEvent(new Event('focus')));  // back from the text editor
      check('parts: coming back to the window reads the files again', await waits(() => document.querySelector('#projectParts li[data-part=my_inv]').textContent.includes('registered inverter')));
      check('parts: palette right below RTL 部品', await poll(async () => eq(await palette(), { above: true, items: 1 })), JSON.stringify(await palette()));
      const u0 = await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd);
      const item = await f.evaluateHandle(() => [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('プロジェクトの部品')).nextElementSibling.querySelector('.geItem')); await item.asElement().click(); await pg.waitForTimeout(900);
      const pins = () => f.evaluate(() => { const m = __ui.editor.graph.model, c = Object.values(m.cells).find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'my_inv'); return c ? m.getChildCells(c).filter(k => k.value && k.value.getAttribute && k.value.getAttribute('rtl_kind') === 'pin').map(k => k.value.getAttribute('rtl_pin')).sort() : null; });
      check('parts: placed from the palette in one undo step', eq(await pins(), ['a', 'clk', 'y']) && await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd) === u0 + 1, JSON.stringify(await pins()));
      // Wire it up (demo: count -> part -> new port), simulate.
      if (hasIcarus) {
        await waits(() => xml.includes('my_inv'));
        await pg.evaluate(() => applyEdit(async base => base.replace(/(<\/root>)/, '<object id="top.nq" label="nq" rtl_kind="port" rtl_name="nq" rtl_direction="output" rtl_width="1"><mxCell parent="1" vertex="1" style="rounded=0;"><mxGeometry x="700" y="400" width="80" height="20" as="geometry"/></mxCell></object>$1')));
        await f.evaluate(() => { const g = __ui.editor.graph, m = g.model, inst = Object.values(m.cells).find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'my_inv'), pin = n => m.getChildCells(inst).find(k => k.value.getAttribute('rtl_pin') === n); m.beginUpdate(); g.insertEdge(g.getDefaultParent(), null, '', m.getCell('top.en'), pin('a')); g.insertEdge(g.getDefaultParent(), null, '', pin('y'), m.getCell('top.nq')); m.endUpdate(); });
        await pg.waitForTimeout(1200); await clear(); await pg.click('#run'); await waits(() => /^(シミュレーション完了|エラー)/.test(document.getElementById('status').textContent));
        check('parts: simulation uses the part', (await pg.textContent('#status')) === 'シミュレーション完了（期待値と一致）' && await pg.evaluate(() => [...document.querySelectorAll('#wave .row')].some(r => r.dataset.signal === 'nq')), await pg.textContent('#message'));
        put({ ...meta, ports: [...meta.ports.slice(0, 2), { name: 'y', direction: 'output', width: 2 }] }); await pg.click('#reloadParts');
        check('parts: JSON that disagrees with the .sv is reported in the list', await waits(() => document.querySelector('#projectParts li[data-part=my_inv] .problem')?.textContent.includes('幅が違います')));
        await pg.click('#check'); check('parts: and by Check', await waits(() => document.getElementById('checkView').textContent.includes('部品 my_inv: ポート y の幅が違います')));
      }
      // A new port: Check asks for 外観更新, which adds the pin.
      put({ ...meta, ports: [...meta.ports, { name: 'en', direction: 'input' }] }); await pg.click('#reloadParts');
      check('parts: changed ports: 外観更新 asked for', await waits(() => document.getElementById('checkView').textContent.includes('外観更新で反映: u_my_inv')));
      await clear(); await pg.click('#sync'); await waits(() => document.getElementById('status').textContent.startsWith('外観更新')); check('parts: 外観更新 adds the pin', await poll(async () => eq(await pins(), ['a', 'clk', 'en', 'y'])), JSON.stringify(await pins()));
      // Shape editor: saved beside the part, not in components/.
      put(meta); await pg.click('#reloadParts'); await pg.waitForTimeout(800); await pg.click('#projectParts li[data-part=my_inv] button'); await pg.waitForTimeout(1500);
      // v1.1.1: pins can be dragged; the clock triangle moves along; a pin dropped beside another side turns.
      const dragPin = async (n, dx, dy) => { const r = await f.evaluate(n => { const g = __ui.editor.graph, s = g.view.getState(g.model.getCell('u_my_inv.' + n)), q = g.container.getBoundingClientRect(); return [q.left + s.x - g.container.scrollLeft + 5, q.top + s.y - g.container.scrollTop + s.height / 2, g.view.scale]; }, n), e = await (await pg.$('#editor')).boundingBox(), x = e.x + r[0], y = e.y + r[1];
        await pg.mouse.move(x, y); await pg.mouse.down(); await pg.mouse.move(x + dx * r[2] / 2, y + dy * r[2] / 2, { steps: 5 }); await pg.mouse.move(x + dx * r[2], y + dy * r[2], { steps: 5 }); await pg.mouse.up(); await pg.waitForTimeout(400); };
      const pinGeo = n => f.evaluate(n => { const c = __ui.editor.graph.model.getCell('u_my_inv.' + n); return [c.geometry.x, c.geometry.y, c.parent.id, c.getChildCount()]; }, n);
      const c0 = await pinGeo('clk'), bodyAt = () => f.evaluate(() => { const g = __ui.editor.graph.model.getCell('u_my_inv').geometry; return [g.x, g.y]; }), b0 = await bodyAt();
      await dragPin('clk', 0, 20); const c1 = await pinGeo('clk');
      check('shape editor: a pin moves with the mouse (not the body), its triangle with it', c1[1] === c0[1] + 20 && c1[0] === c0[0] && c1[3] === 1 && eq(await bodyAt(), b0), JSON.stringify([c0, c1, b0, await bodyAt()]));
      await dragPin('a', 50, -30); await pg.waitForTimeout(800);
      await clear(); await pg.click('#saveSymbol'); await waits(() => document.getElementById('status').textContent === '形状登録済み');
      check('parts: registered shape is stored in the part folder', existsSync(join(partDir, 'symbol.xml')) && !existsSync(join(work, 'components', 'my_inv')), await pg.textContent('#message')); check('shape editor: success is not shown as an error', await pg.evaluate(() => document.getElementById('message').classList.contains('info'))); await pg.click('#back'); await pg.waitForTimeout(1200);
      await clear(); await pg.click('#sync'); await waits(() => document.getElementById('status').textContent.startsWith('外観更新')); await pg.waitForTimeout(800);
      const turned = await f.evaluate(() => { const g = __ui.editor.graph, m = g.model, v = g.view, inst = Object.values(m.cells).find(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'my_inv'), pin = m.getChildCells(inst).find(c => c.value.getAttribute('rtl_pin') === 'a'), s = v.getState(pin), e = m.getEdges(pin)[0];
        const p = e && v.getState(e).absolutePoints.slice(-1)[0]; return { movable: g.isCellMovable(pin), top: pin.geometry.y + pin.geometry.height === 0, gap: p && [Math.round((p.x - s.getCenterX()) / v.scale), Math.round((p.y - s.y) / v.scale)] }; });
      check('shape editor: pin moved to the top: fixed again in the circuit, the wire ends at its outer tip', turned.top && turned.movable === false && (!hasIcarus || eq(turned.gap, [0, 0])), JSON.stringify(turned));
      // After closing and reopening the tool the own shape is still used: palette, newly placed part, saved drawing.
      const xmlFile = join(partDir, 'symbol.xml'), own = readFileSync(xmlFile, 'utf8'); writeFileSync(xmlFile, own.replace('rounded=0', 'shape=hexagon;rounded=0'));
      await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました')); await pg.reload(); f = await boot();
      check('parts: palette is there after reopening', await poll(async () => eq(await palette(), { above: true, items: 1 })), JSON.stringify(await palette()));
      const hexagons = () => f.evaluate(() => Object.values(__ui.editor.graph.model.cells).filter(c => c.value && c.value.getAttribute && c.value.getAttribute('rtl_module') === 'my_inv' && c.style.includes('shape=hexagon')).length);
      const again = await f.evaluateHandle(() => [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => t.textContent.includes('プロジェクトの部品'))?.nextElementSibling.querySelector('.geItem')); if (again.asElement()) await again.asElement().click(); await pg.waitForTimeout(900);
      check('parts: own shape used for a part placed after reopening', await hexagons() === 1, String(await hexagons()));
      await clear(); await pg.click('#save'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました')); await pg.reload(); f = await boot();
      check('parts: and kept in the saved drawing', await poll(async () => await hexagons() === 1));
      // Another project has its own parts.
      await pg.click('#saveAs'); await saveTo('図面', 'other/parts test.drawio'); await waits(() => drawing?.path.endsWith('/other/parts test.drawio'));
      check('parts: another project does not have them: palette gone, Check says where to put the part', await poll(async () => await palette() === null) && await waits(() => document.getElementById('checkView').textContent.includes('parts/my_inv/')), await pg.textContent('#checkView'));
    }
    await pg.goto(`http://127.0.0.1:${PORT}/?file=${encodeURIComponent(join(PROJECTS, 'none.drawio'))}`); await boot(); await pg.waitForTimeout(500);
    check('file: unknown project in the address: message, sample shown', (await pg.textContent('#message')).includes('none') && await pg.textContent('#project') === '（無題）');
    await pg.close();
  }

  // ---------------------------------------------------------------- proposals of an AI (v1.3.0)
  console.log('# proposals');
  {
    const pg = await newPage(); pg.on('pageerror', e => { failures++; console.log('FAIL pageerror', e.message); }); pg.on('dialog', d => d.accept());
    await pg.goto(`http://127.0.0.1:${PORT}/`); await pg.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
    const f = pg.frames().find(x => x.url().includes('/drawio/')); await f.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
    const cli = (args, proposal) => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), ...args], { cwd: work, input: proposal ? JSON.stringify(proposal) : '', encoding: 'utf8' }); let out = null; try { out = JSON.parse(r.stdout); } catch { out = r.stdout; } return { code: r.status, out, err: r.stderr }; };
    const waits = (fn, arg) => pg.waitForFunction(fn, arg, { timeout: 20000 }).then(() => true, () => false);
    const hist = () => f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd);
    const shownState = () => waits(() => !document.getElementById('proposalAccept').hidden && !document.getElementById('proposalAccept').disabled);
    const arrives = text => waits(t => !document.getElementById('proposal').hidden && document.getElementById('proposalMessage').textContent === t && !document.getElementById('proposalView').disabled, text);
    const gone = () => waits(() => document.getElementById('proposal').hidden);
    const parts = () => pg.evaluate(async () => (await api('import', { text: xml, page: page() })).instances.map(i => i.name).sort());

    const disk = () => existsSync(PROJECTS) ? readdirSync(PROJECTS, { recursive: true }).sort().join() : ''; let disk0 = disk();
    await pg.click('#new'); await waits(() => document.getElementById('project').textContent === '（無題）' && !xml.includes('u_cnt') && saved); await pg.waitForTimeout(800);
    check('new: an empty drawing is open and the AI sees it', eq(cli(['read']).out.parts, []) && cli(['status']).out.open);
    const first = { message: '2 ビットのカウンタを作ります', scenario: { cycles: 6, period: 10, patterns: { en: [0, 1] }, expect: { q: [0, 0, 1, 2, 3, 0] } }, ops: [
      { op: 'add_port', name: 'clk', direction: 'input', role: 'clock' }, { op: 'add_port', name: 'rst_n', direction: 'input', role: 'reset', active: 'low' }, { op: 'add_port', name: 'en', direction: 'input' }, { op: 'add_port', name: 'q', direction: 'output', width: 2 },
      { op: 'add', name: 'u_cnt', module: 'counter', parameters: { WIDTH: 2 } }, { op: 'connect', from: 'top.en', to: 'u_cnt.en' }, { op: 'connect', from: 'u_cnt.q', to: 'top.q' }] };
    const before = await hist(), sent = cli(['propose', '-'], first);
    check('propose: arrives in the browser, the drawing is not changed', sent.code === 0 && await arrives(first.message) && eq(await parts(), []) && await hist() === before, sent.err);
    await pg.click('#proposalView'); check('view: shown in the drawing as one undo step', await shownState() && eq(await parts(), ['u_cnt']) && await hist() === before + 1, `${await hist()} ${await pg.textContent('#message')}`);
    const marks = await f.evaluate(() => document.querySelectorAll('svg [stroke="#e8890c"]').length); check('view: changed places are framed', marks >= 5, String(marks));
    check('view: findings are shown', !hasIcarus || (await pg.textContent('#proposalBrief')).includes('期待値 6/6 一致'), await pg.textContent('#proposalBrief'));
    check('view: scenario of the proposal', (await pg.inputValue('#scenario')).includes('expect'));
    check('a second proposal is refused while one is shown', cli(['propose', '-'], first).code === 1);
    if (process.env.SHOT) await pg.screenshot({ path: process.env.SHOT });
    await pg.fill('#proposalComment', 'この調子で'); await pg.click('#proposalAccept'); await gone(); await pg.waitForTimeout(400);
    const w = cli(['wait', sent.out.id]); check('accept: the AI is told, with the comment', w.code === 0 && w.out.state === 'accepted' && w.out.comment === 'この調子で', JSON.stringify(w));
    check('accept: frames gone, unsaved change', await f.evaluate(() => document.querySelectorAll('svg [stroke="#e8890c"]').length) === 0 && await pg.evaluate(() => dirty()));
    if (hasIcarus) { await pg.click('#run'); check('accepted circuit simulates as expected', await waits(() => document.getElementById('status').textContent.includes('期待値と一致')), await pg.textContent('#status')); }

    // The scenario of an AI is a new one: the file used before is never written.
    { const old = join(PROJECTS, 'keep.json'); await pg.click('#saveAs'); await pg.waitForFunction(() => document.getElementById('fileDialog').open); await pg.fill('#fileName', join(PROJECTS, 'ai.drawio')); await pg.keyboard.press('Enter'); await waits(() => document.getElementById('fileTitle').textContent.startsWith('シナリオ')); await pg.fill('#fileName', old); await pg.keyboard.press('Enter'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
      await pg.waitForTimeout(700); const first = readFileSync(old, 'utf8'), st = cli(['status']).out; check('status: the AI is told the file and the parts folder', st.file === shown(join(PROJECTS, 'ai.drawio')) && st.parts === shown(join(PROJECTS, 'parts')), JSON.stringify(st));
      cli(['propose', '-'], { message: 's', ops: [], scenario: { cycles: 4, patterns: {} } }); await arrives('s'); await pg.click('#proposalView'); await shownState(); await pg.click('#proposalAccept'); await gone(); check('proposal: its scenario is not saved yet', (await pg.textContent('#scenarioPath')).includes('まだ保存していません'));
      await pg.evaluate(() => { document.getElementById('status').textContent = ''; }); await pg.click('#save'); await waits(() => document.getElementById('fileDialog').open); const name = await pg.inputValue('#fileName'); await pg.fill('#fileName', 'ai2'); await pg.keyboard.press('Enter'); await waits(() => document.getElementById('status').textContent.startsWith('保存しました'));
      check('proposal: saving asks where, the file used before stays', name === 'keep.json' && readFileSync(old, 'utf8') === first && JSON.parse(readFileSync(join(PROJECTS, 'ai2.json'), 'utf8')).cycles === 4, name);
      await pg.waitForTimeout(600); disk0 = disk(); }
    // 戻す directly after the change: draw.io's own undo.
    const second = { message: '比較器を足します', ops: [{ op: 'add_port', name: 'hit', direction: 'output' }, { op: 'add', name: 'u_red', module: 'reduce_and' }, { op: 'connect', from: 'u_cnt.q', to: 'u_red.a' }, { op: 'connect', from: 'u_red.y', to: 'top.hit' }], scenario: { cycles: 3, patterns: {} } };
    const doc = await pg.evaluate(() => canonical(xml)), sc = await pg.inputValue('#scenario'), h1 = await hist();
    let s = cli(['propose', '-'], second); await arrives(second.message); await pg.click('#proposalView'); await shownState();
    const ok2 = eq(await parts(), ['u_cnt', 'u_red']); await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(500);
    check('take back: drawing, scenario and history as before', ok2 && await pg.evaluate(() => canonical(xml)) === doc && await pg.inputValue('#scenario') === sc && await hist() === h1, `${ok2} ${await hist()} ${h1} ${s.err}`);
    check('take back: the AI is told', cli(['wait', s.out.id]).out.state === 'rejected');
    // 戻す after the person went on editing: the edit stays.
    s = cli(['propose', '-'], second); await arrives(second.message); await pg.click('#proposalView'); await shownState();
    await f.evaluate(() => { const g = __ui.editor.graph, c = Object.values(g.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_cnt'); g.moveCells([c], 0, 50); }); await pg.waitForTimeout(700);
    const y = () => f.evaluate(() => Object.values(__ui.editor.graph.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_cnt').geometry.y), y1 = await y();
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(500); check('take back: an edit made meanwhile stays', eq(await parts(), ['u_cnt']) && await y() === y1 && !(await pg.evaluate(() => xml)).includes('top.hit'), JSON.stringify(await parts()));
    check('take back: can be undone as one step', await (async () => { await f.evaluate(() => __ui.undo()); await pg.waitForTimeout(600); const a = await parts(); await f.evaluate(() => __ui.redo()); await pg.waitForTimeout(600); return eq(a, ['u_cnt', 'u_red']) && eq(await parts(), ['u_cnt']); })());
    // Undo by the person while it is shown.
    s = cli(['propose', '-'], second); await arrives(second.message); await pg.click('#proposalView'); await shownState(); await f.evaluate(() => __ui.undo()); await pg.waitForTimeout(600);
    await pg.click('#proposalAccept'); check('accept after Undo: refused with the reason', await waits(() => document.getElementById('message').textContent.includes('Undo')) && await pg.isVisible('#proposal'));
    const h2 = await hist(); await pg.click('#proposalReject'); await gone(); check('take back after Undo: nothing to do', await hist() === h2 && eq(await parts(), ['u_cnt']));
    // Declined without looking; withdrawn by the AI; not applicable any more; another drawing.
    s = cli(['propose', '-'], second); await arrives(second.message); await pg.click('#proposalReject'); await gone(); check('decline without viewing', cli(['wait', s.out.id]).out.state === 'rejected');
    cli(['propose', '-'], second); await arrives(second.message); cli(['cancel']); check('cancel: the proposal disappears', await gone());
    s = cli(['propose', '-'], second); await arrives(second.message); await f.evaluate(() => { const g = __ui.editor.graph; g.removeCells([Object.values(g.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_cnt')]); }); await pg.waitForTimeout(500); await pg.click('#proposalView');
    check('proposal that no longer fits: said to both, drawing untouched', await waits(() => document.getElementById('message').textContent.includes('当てはまらない')) && cli(['wait', s.out.id]).out.state === 'failed' && eq(await parts(), []), await pg.textContent('#message'));
    await f.evaluate(() => __ui.undo()); await pg.waitForTimeout(800); s = cli(['propose', '-'], second); await arrives(second.message); await pg.selectOption('#example', 'shift'); await pg.click('#sample'); await gone(); await pg.waitForTimeout(1200);
    check('another drawing: proposal cancelled, the AI sees the new drawing', cli(['wait', s.out.id]).out.state === 'cancelled' && cli(['read']).out.parts.some(p => p.name === 'u_ff1'));
    check('nothing was saved by proposals', disk() === disk0);
    await pg.close();
  }

  // ---------------------------------------------------------------- pages added by proposals (v1.5.0)
  console.log('# proposals with new pages');
  {
    const pg = await newPage(); pg.on('pageerror', e => { failures++; console.log('FAIL pageerror', e.message); });
    let asked = [], say = true; pg.on('dialog', d => { asked.push(d.message()); return say ? d.accept() : d.dismiss(); });
    await pg.goto(`http://127.0.0.1:${PORT}/`); await pg.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
    const f = pg.frames().find(x => x.url().includes('/drawio/')); await f.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
    const cli = (args, proposal) => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), ...args], { cwd: work, input: proposal ? JSON.stringify(proposal) : '', encoding: 'utf8' }); let out = null; try { out = JSON.parse(r.stdout); } catch { out = r.stdout; } return { code: r.status, out, err: r.stderr }; };
    const waits = (fn, arg) => pg.waitForFunction(fn, arg, { timeout: 20000 }).then(() => true, () => false);
    const hist = () => f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd), canon = () => pg.evaluate(async () => canonical((await call('getXml')).xml));
    const tabs = () => f.evaluate(() => __ui.pages.map(p => p.getName())), options = () => pg.evaluate(() => [...document.getElementById('page').options].map(o => o.textContent)), selected = () => pg.evaluate(() => document.getElementById('page').selectedOptions[0].textContent);
    const undo = async () => { await f.evaluate(() => __ui.undo()); await pg.waitForTimeout(700); }, redo = async () => { await f.evaluate(() => __ui.redo()); await pg.waitForTimeout(700); };
    const gone = () => waits(() => document.getElementById('proposal').hidden);
    const send = async p => { const r = cli(['propose', '-'], p); await waits(t => !document.getElementById('proposal').hidden && document.getElementById('proposalMessage').textContent === t && !document.getElementById('proposalView').disabled, p.message); return r; };
    const view = async () => { await pg.click('#proposalView'); const ok = await waits(() => !document.getElementById('proposalAccept').hidden && !document.getElementById('proposalAccept').disabled); await pg.waitForTimeout(500); return ok; };
    const show = name => f.evaluate(n => __ui.selectPage(__ui.pages.find(p => p.getName() === n)), name);
    const move = inst => f.evaluate(i => { const g = __ui.editor.graph, c = Object.values(g.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === i); g.moveCells([c], 0, 50); return c.geometry.y; }, inst);
    const P = (name, direction, width = 1, x = {}) => ({ op: 'add_port', name, direction, width, ...x }), C = (from, to) => ({ op: 'connect', from, to }), A = (name, module, parameters = {}) => ({ op: 'add', name, module, parameters });
    const clocks = [P('clk', 'input', 1, { role: 'clock' }), P('rst_n', 'input', 1, { role: 'reset', active: 'low' })];

    await pg.click('#new'); await waits(() => document.getElementById('project').textContent === '（無題）' && saved); await pg.waitForTimeout(800);
    await send({ message: 'base', ops: [...clocks, P('en', 'input'), P('q', 'output', 2), A('u_cnt', 'counter', { WIDTH: 2 }), C('top.en', 'u_cnt.en'), C('u_cnt.q', 'top.q')] }); await view(); await pg.click('#proposalAccept'); await gone(); await pg.waitForTimeout(500);
    const top = (await tabs())[0], is3 = { name: 'is_three', ops: [P('a', 'input', 2), P('y', 'output'), A('u_and', 'reduce_and'), C('top.a', 'u_and.a'), C('u_and.y', 'top.y')] }, wrap = { name: 'wrap', ops: [P('a', 'input', 2), P('y', 'output'), A('u_in', 'is_three'), C('top.a', 'u_in.a'), C('u_in.y', 'top.y')] };
    const two = { message: '2 ページに分けます', new_pages: [is3, wrap], ops: [P('hit', 'output'), A('u_hit', 'wrap'), C('u_cnt.q', 'u_hit.a'), C('u_hit.y', 'top.hit')], scenario: { cycles: 6, period: 10, patterns: { en: [0, 1] }, expect: { hit: [0, 0, 0, 0, 1, 0] } } };
    const doc = await canon(), h = await hist(); let s = await send(two);
    const heads = () => pg.evaluate(() => [...document.querySelectorAll('#proposalLines > li > strong')].map(x => x.textContent));
    check('new pages: changes are listed per page', eq(await heads(), ['新しいページ is_three', '新しいページ wrap', `ページ ${top}`]) && (await pg.textContent('#proposalCount')).includes('新しいページ 2 枚'), JSON.stringify(await heads()) + s.err);
    if (process.env.SHOT) await pg.screenshot({ path: process.env.SHOT.replace('.png', '-pages.png') });
    check('new pages: shown as one undo step, the page on screen stays', await view() && eq(await tabs(), [top, 'is_three', 'wrap']) && eq(await options(), [top, 'is_three', 'wrap']) && await selected() === top && await hist() === h + 1, `${await tabs()} ${await hist()} ${h} ${await pg.textContent('#message')}`);
    if (process.env.SHOT) await pg.screenshot({ path: process.env.SHOT.replace('.png', '-shown.png') });
    check('new pages: simulated with the modules', !hasIcarus || (await pg.textContent('#proposalBrief')).includes('期待値 6/6 一致'), await pg.textContent('#proposalBrief'));
    const full = await canon(); await undo(); const u = await canon(), ut = await tabs(); await redo();
    check('new pages: Undo and Redo are exact', u === doc && eq(ut, [top]) && await canon() === full, `${u === doc} ${ut}`);
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(500); check('new pages: taken back at once', await canon() === doc && await hist() === h && asked.length === 0, `${await hist()} ${asked}`);

    // Taken back after an edit of the existing page, with a new page on screen.
    await send(two); await view(); const y1 = await move('u_cnt'); await pg.waitForTimeout(600); await show('wrap'); await pg.waitForTimeout(700);
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(600);
    const yNow = () => f.evaluate(() => Object.values(__ui.editor.graph.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_cnt')?.geometry.y);
    check('new pages: taken back later, the edit stays, no question', eq(await tabs(), [top]) && eq(await options(), [top]) && await yNow() === y1 && !(await canon()).includes('u_hit') && asked.length === 0, `${await tabs()} ${await yNow()} ${y1} ${asked}`);

    // A new page that the person has edited: asked first.
    s = await send(two); await view(); await show('is_three'); await pg.waitForTimeout(700); await move('u_and'); await pg.waitForTimeout(700); const edited = await canon();
    say = false; await pg.click('#proposalReject'); await pg.waitForTimeout(1200);
    check('edited new page: asked, and "no" keeps everything', asked.length === 1 && asked[0].includes('is_three') && !asked[0].includes('wrap') && await canon() === edited && await pg.isVisible('#proposalAccept') && cli(['wait', s.out.id, '--timeout', '1']).out.state === 'shown', JSON.stringify(asked));
    say = true; await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(600); const after = await tabs(); await undo();
    check('edited new page: "yes" removes it, one Undo brings the edit back', asked.length === 2 && eq(after, [top]) && await canon() === edited, `${asked.length} ${after} ${await tabs()}`);
    await redo(); await pg.waitForTimeout(300);

    // A module alone, with its own scenario; accepted, saved, opened again.
    const alone = { message: 'モジュールだけ', page: 'count2', new_pages: [{ name: 'count2', ops: [...clocks, P('en', 'input'), P('q', 'output', 2), A('u_c', 'counter', { WIDTH: 2 }), C('top.en', 'u_c.en'), C('u_c.q', 'top.q')] }], scenario: { cycles: 5, period: 10, patterns: { en: [0, 1] }, expect: { q: [0, 0, 1, 2, 3] } } };
    const sc0 = await pg.inputValue('#scenario'), before = await canon(); await send(alone);
    check('module alone: shown with its scenario', await view() && await selected() === 'count2' && (await pg.inputValue('#scenario')).includes('expect') && (!hasIcarus || (await pg.textContent('#proposalBrief')).includes('期待値 5/5 一致')), `${await selected()} ${await pg.textContent('#message')}`);
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(600); check('module alone: taken back, page and scenario as before', await canon() === before && await selected() === top && await pg.inputValue('#scenario') === sc0, await selected());
    await send(alone); await view(); await pg.click('#proposalAccept'); await gone(); await pg.waitForTimeout(500);
    check('module alone: accepted, the AI sees the page', eq(cli(['status']).out.pages, [top, 'count2']) && cli(['read', '--page', 'count2']).out.scenario.cycles === 5);
    await send({ ...two, page: top }); await view(); check('proposal for a page that is not selected: that page is shown', await selected() === top); await pg.click('#proposalAccept'); await gone(); await pg.waitForTimeout(500); const kept = await canon();
    const file = join(PROJECTS, 'pages.drawio'); await pg.evaluate(() => { document.getElementById('status').textContent = ''; }); await pg.click('#saveAs'); await waits(() => document.getElementById('fileDialog').open); await pg.fill('#fileName', file); await pg.keyboard.press('Enter');
    for (const n of ['pages_a', 'pages_b']) { if (!await waits(x => document.getElementById('status').textContent.startsWith('保存しました') || document.getElementById('fileDialog').open && document.getElementById('fileTitle').textContent.startsWith('シナリオ') && !document.getElementById('fileName').value.includes(x), 'pages_')) break; if (!await pg.evaluate(() => document.getElementById('fileDialog').open)) break; await pg.fill('#fileName', join(PROJECTS, n + '.json')); await pg.keyboard.press('Enter'); await pg.waitForTimeout(600); }
    await waits(() => document.getElementById('status').textContent.startsWith('保存しました')); const text = existsSync(file) ? readFileSync(file, 'utf8') : '';
    check('new pages: saved in the file', ['is_three', 'wrap', 'count2'].every(n => text.includes(`name="${n}"`)) && text.includes('u_hit') && kept.includes('u_hit'), await pg.textContent('#status'));
    await pg.evaluate(() => { document.getElementById('status').textContent = ''; }); await pg.click('#open'); await waits(() => document.getElementById('fileDialog').open); await pg.click('#files button[data-file="pages.drawio"]'); await waits(() => document.getElementById('status').textContent !== '' && !document.getElementById('fileDialog').open); await pg.waitForTimeout(2500);
    const again = cli(['read', '--page', top]).out, chk = cli(['check', '--page', top]).out; check('new pages: opened again', eq(await tabs(), [top, 'count2', 'is_three', 'wrap']) && again.parts.some(x => x.module === 'wrap') && eq(chk.errors, []), `${await tabs()} ${JSON.stringify(chk)}`);

    // ---- the selection of the person (v1.6.0): told to the AI as names, shown above the panel, not part of the document
    console.log('# selection');
    const picked = () => cli(['status']).out.selected, chip = text => waits(t => document.getElementById('selection').hidden === !t && document.getElementById('selectionNames').textContent.includes(t), text);
    const choose = sel => f.evaluate(sel => { const g = __ui.editor.graph, all = Object.values(g.model.cells); g.setSelectionCells(all.filter(c => sel.includes(c.value?.getAttribute?.('rtl_instance')) || c.edge && sel.includes('wires'))); }, sel);
    await show(top); await pg.waitForTimeout(700); const doc0 = await canon(), h0 = await hist(), dirty0 = await pg.evaluate(() => dirty());
    const at = await f.evaluate(() => { const g = __ui.editor.graph, c = Object.values(g.model.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_cnt'); g.scrollCellToVisible(c, true); const s = g.view.getState(c), r = g.container.getBoundingClientRect(); return [r.left + s.getCenterX() - g.container.scrollLeft, r.top + s.getCenterY() - g.container.scrollTop]; });
    const fr = await (await f.frameElement()).boundingBox(); await pg.mouse.click(fr.x + at[0], fr.y + at[1]);
    check('selection: a click on a part is told to the AI and shown', await chip('u_cnt') && eq(picked(), { page: top, parts: ['u_cnt'], ports: [], pins: [], nets: [], boxes: [], arrows: [] }), JSON.stringify(picked()));
    if (process.env.SHOT2) await pg.screenshot({ path: process.env.SHOT2 });
    await choose(['u_cnt', 'u_hit', 'wires']); check('selection: several parts and wires', await chip('u_hit') && picked().parts.length === 2 && picked().nets.some(n => n.from === 'u_cnt.q' && n.to.includes('u_hit.a')), JSON.stringify(picked()));
    await pg.focus('#scenario').catch(() => {}); await pg.evaluate(() => document.activeElement.blur()); await pg.waitForTimeout(500); check('selection: stays when the person leaves the drawing', picked()?.parts.length === 2);
    check('selection: no change of the document, no undo step', await canon() === doc0 && await hist() === h0 && await pg.evaluate(() => dirty()) === dirty0);
    await show('is_three'); check('selection: gone on another page', await chip('') && picked() === null, JSON.stringify(picked()));
    await choose(['u_and']); check('selection: names the page on screen, not the target page', await chip('u_and') && picked().page === 'is_three' && await selected() === top, JSON.stringify(picked()));
    await f.evaluate(() => { const g = __ui.editor.graph, v = g.insertVertex(g.getDefaultParent(), null, 'text', 600, 400, 60, 20, 'text;'); g.setSelectionCell(v); });
    check('selection: a text is told by its words', await chip('text') && eq(picked().boxes, ['text']) && picked().parts.length === 0, JSON.stringify(picked())); await undo();
    // ---- a sketch beside the circuit (v1.7.0): drawn with draw.io's own functions, read by the AI, not a hindrance for it
    await show('is_three'); await pg.waitForTimeout(500); const had = cli(['read', '--page', 'is_three']).out;
    await f.evaluate(() => { const g = __ui.editor.graph, p = g.getDefaultParent(), m = g.model; m.beginUpdate(); try { const a = g.insertVertex(p, 'sk1', '<b>受信</b><br>UART', 100, 700, 120, 60, 'rounded=0;html=1;'), b = g.insertVertex(p, 'sk2', 'FIFO', 400, 700, 120, 60, 'rounded=0;html=1;'); g.insertEdge(p, 'sk3', '8bit', a, b); const and = Object.values(m.cells).find(c => c.value?.getAttribute?.('rtl_instance') === 'u_and'), pin = and.children.find(c => c.value?.getAttribute?.('rtl_pin') === 'y'); g.insertEdge(p, 'sk4', '', pin, b); } finally { m.endUpdate(); } });
    await pg.waitForTimeout(1500); const seen = cli(['read', '--page', 'is_three']).out;
    check('sketch: boxes and arrows are read', had.sketch === null && eq(seen.sketch.boxes.map(b => b.text || b.name), ['受信\nUART', 'FIFO']) && eq(seen.sketch.arrows, [{ from: '受信 UART', to: 'FIFO', text: '8bit' }, { from: 'u_and.y', to: 'FIFO' }]), JSON.stringify(seen.sketch));
    check('sketch: the circuit beside it is still read', eq(seen.parts, had.parts) && eq(seen.nets, had.nets) && !seen.problem);
    await f.evaluate(() => { const g = __ui.editor.graph; g.setSelectionCells(['sk1', 'sk3'].map(i => g.model.getCell(i))); });
    check('sketch: selected box and arrow are told and shown', await chip('受信 UART、8bit（受信 UART → FIFO）') && eq(picked().boxes, ['受信 UART']) && picked().arrows.length === 1, `${await pg.textContent('#selectionNames')} ${JSON.stringify(picked())}`);
    if (process.env.SHOT3) await pg.screenshot({ path: process.env.SHOT3 });
    // v1.18.0: the line from u_and.y to FIFO is not circuit; Check names it, a proposal can be sent beside it (docs/sketch-wire-decisions.md)
    const was = await pg.evaluate(() => document.getElementById('page').selectedOptions[0].textContent); await pg.selectOption('#page', { label: 'is_three' });
    await pg.click('#check'); const named = await pg.waitForFunction(() => document.getElementById('checkView').textContent.includes('回路に入れていない線: u_and.y → 「FIFO」'), null, { timeout: 20000 }).then(() => true, () => false);
    check('sketch wire: Check names it, without an error from it', named && !(await pg.textContent('#checkView')).includes('Wire must connect'), await pg.textContent('#checkView'));
    await pg.selectOption('#page', { label: was });
    const drawn = await canon(); await send({ message: '構想の線の横で', page: 'is_three', ops: [{ op: 'add', name: 'u_x', module: 'inv' }] }); const besides = await view();
    const line = await f.evaluate(() => { const c = __ui.editor.graph.model.getCell('sk4'); return c ? [c.source?.value?.getAttribute?.('rtl_pin'), c.target?.id] : null; });
    check('sketch wire: a proposal is shown beside it, the line as drawn', besides && eq(line, ['y', 'sk2']), JSON.stringify(line) + ' ' + await pg.textContent('#proposalBrief'));
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(600); check('sketch wire: proposal taken back', await canon() === drawn);
    await undo(); check('sketch: taken back', await canon() === doc0);
    // A module changed by a proposal: the page that uses it is checked too.
    await send({ message: 'ポートの幅を変えます', page: 'is_three', ops: [{ op: 'set_port', name: 'a', width: 3 }] }); const wide = await view();
    check('module changed: errors on the page that uses it are shown', wide && (await pg.textContent('#proposalBrief')).includes('wrap: '), await pg.textContent('#proposalBrief'));
    await pg.click('#proposalReject'); await gone(); await pg.waitForTimeout(600); check('module changed: taken back', await canon() === doc0);
    await choose(['u_and']); await chip('u_and'); await pg.click('#new'); check('selection: gone with another drawing', await chip('') && picked() === null, JSON.stringify(picked()));
    await pg.close();
  }

  // ---------------------------------------------------------------- expression box and function box (v1.12.0)
  console.log('# expression box');
  {
    const pg = await newPage(); pg.on('pageerror', e => { failures++; console.log('FAIL pageerror', e.message); }); pg.on('dialog', d => d.accept());
    await pg.goto(`http://127.0.0.1:${PORT}/`); await pg.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
    const f = pg.frames().find(x => x.url().includes('/drawio/')); await f.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
    const cli = args => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), ...args], { cwd: work, encoding: 'utf8' }); try { return JSON.parse(r.stdout); } catch { return r.stdout; } };
    const waits = (fn, arg) => pg.waitForFunction(fn, arg, { timeout: 20000 }).then(() => true, () => false);
    const box = () => f.evaluate(() => { const m = __ui.editor.graph.model, b = Object.values(m.cells).find(c => c.value?.getAttribute?.('rtl_module') === 'expr'); if (!b) return null;
      const st = __ui.editor.graph.view.getState(b); return { id: b.id, text: b.value.getAttribute('label'), pins: (b.children || []).filter(c => c.value?.getAttribute?.('rtl_pin')).map(c => c.value.getAttribute('rtl_pin')).sort(), shown: st?.text?.value, font: st?.style?.fontFamily }; });
    const titles = await pg.evaluate(async () => (await api('library-entries')).map(e => e.title));
    await pg.click('#new'); await waits(() => document.getElementById('project').textContent === '（無題）' && !xml.includes('rtl_instance')); await pg.waitForTimeout(800);
    await clickPalette(f, pg, titles.indexOf('式')); const b0 = await box();
    check('expression box: placed from the palette, pins from its text', b0 && b0.text === 'y = a & b;' && eq(b0.pins, ['a', 'b', 'y']) && b0.shown === 'y = a & b;' && /Courier/.test(b0.font), JSON.stringify(b0));
    // The person types a new text into the box, as in draw.io: double click (start editing), type, click elsewhere.
    const h0 = await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd);
    await f.evaluate(id => { const g = __ui.editor.graph; g.startEditingAtCell(g.model.getCell(id)); }, b0.id); await pg.waitForTimeout(300);
    await pg.keyboard.press('Control+A'); await pg.keyboard.type('y = a & b;'); await pg.keyboard.press('Enter'); await pg.keyboard.type('z = a ^ c');
    await f.evaluate(() => __ui.editor.graph.stopEditing(false)); await pg.waitForTimeout(800); const b1 = await box();
    check('expression box: typed text kept with its line break, one undo step', b1.text === 'y = a & b;\nz = a ^ c' && await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd) === h0 + 1, JSON.stringify([b1, h0]));
    await pg.click('#check'); await waits(() => document.getElementById('checkView').textContent.includes('外観更新で反映'));
    check('expression box: Check asks for 外観更新', (await pg.textContent('#checkView')).includes('式と入出力のピンが合っていません'), await pg.textContent('#checkView'));
    await pg.click('#sync'); await pg.waitForFunction(() => document.getElementById('status').textContent.startsWith('外観更新:'), null, { timeout: 30000 }); const b2 = await box();
    check('expression box: 外観更新 makes the pins of the text', eq(b2.pins, ['a', 'b', 'c', 'y', 'z']) && b2.shown === b1.text, JSON.stringify(b2));
    await clickPalette(f, pg, titles.indexOf('関数')); await pg.waitForTimeout(800);
    if (process.env.SHOT4) { await pg.setViewportSize({ width: 1600, height: 1400 }); await pg.waitForTimeout(800); await f.evaluate(() => { const g = __ui.editor.graph; g.moveCells(g.getSelectionCells(), 0, 160); g.clearSelection(); g.fit(20); }); await pg.waitForTimeout(800); await (await f.$('.geDiagramContainer')).screenshot({ path: process.env.SHOT4 }); await f.evaluate(() => __ui.editor.undoManager.undo()); await pg.waitForTimeout(500); }
    const seen = cli(['read']);
    check('expression box: the AI reads the text and the function', seen.parts?.length === 1 && seen.parts[0].module === 'expr' && seen.parts[0].expr === b1.text && seen.functions?.[0]?.startsWith('function [3:0] inc'), JSON.stringify(seen));
    check('expression box: not taken for a sketch', seen.sketch === null, JSON.stringify(seen.sketch));
    const c = cli(['check']); check('expression box: unconnected inputs are reported, nothing else', eq(c.errors, ['Unconnected u_expr.a', 'Unconnected u_expr.b', 'Unconnected u_expr.c']), JSON.stringify(c.errors));
    await f.evaluate(() => { __ui.editor.undoManager.undo(); __ui.editor.undoManager.undo(); }); await pg.waitForTimeout(800);
    check('expression box: undo takes back the function box and 外観更新', eq((await box()).pins, ['a', 'b', 'y']) && !cli(['read']).functions, JSON.stringify(await box()));
    await pg.close();
  }

  // ---------------------------------------------------------------- state machine (v1.13.0)
  console.log('# state machine');
  {
    const pg = await newPage(); pg.on('pageerror', e => { failures++; console.log('FAIL pageerror', e.message); }); pg.on('dialog', d => d.accept());
    await pg.goto(`http://127.0.0.1:${PORT}/`); await pg.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
    const f = pg.frames().find(x => x.url().includes('/drawio/')); await f.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
    const cli = args => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), ...args], { cwd: work, encoding: 'utf8' }); try { return JSON.parse(r.stdout); } catch { return r.stdout; } };
    const waits = (fn, arg) => pg.waitForFunction(fn, arg, { timeout: 30000 }).then(() => true, () => false);
    // A drawing as a person draws it: the lines between the states have no arrowhead yet (LogicQuill's wire style).
    const path = join(PROJECTS, 'fsm', 'ctl.drawio'); mkdirSync(join(PROJECTS, 'fsm'), { recursive: true });
    const made = spawnSync(PY, ['-c', `import sys;sys.path.insert(0,'tests');from test_v1130 import design;from adapters import drawio as D
open(sys.argv[1],'w').write(D.export(design(default='ready = 1')).replace('endArrow=classic;','endArrow=none;'))`, path], { cwd: work, encoding: 'utf8' });
    check('state machine: drawing written', made.status === 0, made.stderr);
    await pg.evaluate(p => openDrawing(p), path); await waits(() => document.getElementById('status').textContent.startsWith('開きました')); await pg.waitForTimeout(800);
    const look = () => f.evaluate(() => { const g = __ui.editor.graph, m = g.model, cells = Object.values(m.cells), st = c => g.view.getState(c);
      const states = cells.filter(c => c.value?.getAttribute?.('rtl_kind') === 'state').map(c => ({ text: st(c)?.text?.value, shape: st(c)?.style?.shape, font: st(c)?.style?.fontFamily }));
      const arrows = cells.filter(c => c.edge && ['state', 'initial'].includes(c.source?.value?.getAttribute?.('rtl_kind'))).map(c => st(c)?.style?.endArrow);
      return { states, arrows, initial: cells.some(c => c.value?.getAttribute?.('rtl_kind') === 'initial' && st(c)?.style?.fillColor === '#000000') }; });
    const l0 = await look();
    check('state machine: states drawn as ellipses with name and outputs, initial mark black', l0.states.length === 2 && l0.states.every(s => s.shape === 'ellipse' && /Courier/.test(s.font)) && l0.states[1].text === 'RUN\nbusy = 1\nack = busy && valid' && l0.initial, JSON.stringify(l0));
    await pg.click('#check'); await waits(() => document.getElementById('checkView').textContent.includes('arrowhead'));
    check('state machine: Check asks for arrowheads, no errors', (await pg.textContent('#checkView')).includes('arrow IDLE -> RUN: arrowhead added') && eq(cli(['check']).errors, []), await pg.textContent('#checkView'));
    await tidy(pg); const l1 = await look();
    check('state machine: 図面を整える gives every arrow its head', l1.arrows.length === 3 && l1.arrows.every(a => a === 'classic'), JSON.stringify(l1.arrows));
    const seen = cli(['read']);
    check('state machine: the AI reads states, transitions and default, not a sketch', seen.state_machine?.initial === 'IDLE' && seen.state_machine.transitions.length === 2 && seen.state_machine.default === 'ready = 1' && seen.sketch === null, JSON.stringify(seen));
    if (hasIcarus) {
      await pg.click('[data-tab=scenario]'); await pg.fill('#scenario', JSON.stringify({ cycles: 6, period: 10, patterns: { rst_n: [0, 1], start: [0, 1, 0], done: [0, 0, 0, 1, 0], valid: [1] }, expect: { busy: [0, 0, 1, 1, 0, 0] } }));
      await pg.click('#run'); await waits(() => document.getElementById('status').textContent.startsWith('シミュレーション完了') || document.getElementById('status').textContent === 'エラー');
      await pg.click('[data-tab=wave]'); await pg.waitForTimeout(500);
      const wave = await pg.evaluate(() => ({ status: document.getElementById('status').textContent, rows: [...document.querySelectorAll('#wave .row')].map(r => r.dataset.signal), groups: [...document.querySelectorAll('#wave .group')].map(g => g.textContent), texts: [...document.querySelectorAll('#wave svg text')].map(t => t.textContent) }));
      check('state machine: simulated, the state shown by name with the ports', wave.status === 'シミュレーション完了（期待値と一致）' && wave.rows.includes('state') && wave.groups.includes('状態') && wave.texts.includes('IDLE') && wave.texts.includes('RUN'), JSON.stringify(wave));
      if (process.env.SHOT5) await pg.screenshot({ path: process.env.SHOT5 });
    }
    // Text typed by double-clicking an arrow (docs: Graph.prototype.addText): draw.io puts it into a child cell of the arrow. It is read as the condition.
    const was = cli(['read']).state_machine.transitions.find(t => t.from === 'RUN' && t.to === 'IDLE');
    const at = await f.evaluate(() => { const g = __ui.editor.graph, m = g.model, e = Object.values(m.cells).find(c => c.edge && c.source?.value?.getAttribute?.('rtl_kind') === 'state' && c.source.value.getAttribute('label')?.startsWith('RUN') && c.target?.value?.getAttribute?.('label')?.startsWith('IDLE'));
      g.cellLabelChanged(e, '', false); const p = g.view.getPoint(g.view.getState(e), { x: -0.5, y: 0, relative: true }), r = g.container.getBoundingClientRect();
      return { id: e.id, x: r.left + p.x - g.container.scrollLeft, y: r.top + p.y - g.container.scrollTop }; });
    const box = await (await f.frameElement()).boundingBox(); await pg.mouse.dblclick(box.x + at.x, box.y + at.y); await pg.waitForTimeout(400);
    await pg.keyboard.type(was.label); await f.evaluate(() => __ui.editor.graph.stopEditing(false)); await pg.waitForTimeout(1200);
    const kid = await f.evaluate(id => (__ui.editor.graph.model.getCell(id).children || []).filter(c => c.vertex).map(c => [c.style?.split(';')[0], c.value]), at.id);
    const now = cli(['read']).state_machine.transitions.find(t => t.from === 'RUN' && t.to === 'IDLE');
    check('state machine: text typed by double-clicking an arrow is its condition', kid.length === 1 && kid[0][0] === 'edgeLabel' && now?.label === was.label && eq(cli(['check']).errors, []), JSON.stringify([kid, was, now]));
    const n0 = await f.evaluate(() => Object.values(__ui.editor.graph.model.cells).filter(c => c.value?.getAttribute?.('rtl_kind') === 'state').length);
    await clickPalette(f, pg, (await pg.evaluate(async () => (await api('library-entries')).map(e => e.title))).indexOf('状態')); await pg.waitForTimeout(600);
    check('state machine: a state from the palette', await f.evaluate(() => Object.values(__ui.editor.graph.model.cells).filter(c => c.value?.getAttribute?.('rtl_kind') === 'state').length) === n0 + 1);
    // Frames (v1.14.0): drawn behind the states, read by the AI; arrows of one frame that can hold at once are an error of Check.
    const path2 = join(PROJECTS, 'fsm', 'frames.drawio');
    const made2 = spawnSync(PY, ['-c', `import sys;sys.path.insert(0,'tests');from test_v1140 import nested;from adapters import drawio as D
open(sys.argv[1],'w').write(D.export(nested()))`, path2], { cwd: work, encoding: 'utf8' });
    await pg.evaluate(p => openDrawing(p), path2); await waits(() => document.getElementById('status').textContent.startsWith('開きました: frames')); await pg.waitForTimeout(800);
    const fr = await f.evaluate(() => { const g = __ui.editor.graph, m = g.model, cells = Object.values(m.cells), st = c => g.view.getState(c);
      const frames = cells.filter(c => c.value?.getAttribute?.('rtl_kind') === 'fsm_frame'), first = cells.findIndex(c => c.value?.getAttribute?.('rtl_kind') === 'state');
      const idle = m.getCell('state_IDLE'), s = st(idle), hit = g.getCellAt(s.getCenterX(), s.getCenterY());
      return { names: frames.map(c => st(c)?.text?.value), fill: frames.map(c => st(c)?.style?.fillColor), behind: frames.every(c => cells.indexOf(c) < first), hit: hit?.id }; });
    check('frames: drawn with their names, unfilled, behind the states; a click inside hits the state', made2.status === 0 && eq(fr.names, ['all', 'work']) && fr.fill.every(x => !x || x === 'none') && fr.behind && fr.hit === 'state_IDLE', JSON.stringify([fr, made2.stderr]));
    check('frames: no errors, the AI reads them', eq(cli(['check']).errors, []) && eq(cli(['read']).state_machine?.frames?.map(x => x.name), ['all', 'work']), JSON.stringify(cli(['read']).state_machine));
    await f.evaluate(() => { const g = __ui.editor.graph, m = g.model; m.setTerminal(m.getCell('frame_2_transition_1'), m.getCell('frame_1'), true); });  // abort now leaves frame all, beside halt
    await pg.click('#check'); await waits(() => document.getElementById('checkView').textContent.includes('can be taken at once'));
    check('frames: Check shows arrows of one frame that hold at once', (await pg.textContent('#checkView')).includes('frame all: the arrows all -> OFF (halt) and all -> ERR (abort) can be taken at once in state IDLE'), await pg.textContent('#checkView'));
    if (process.env.SHOT6) await (await f.$('.geDiagramContainer')).screenshot({ path: process.env.SHOT6 });
    // The AI draws a state machine (v1.15.0): a new page from operations, with a scenario that expects states by name.
    const ask = p => spawnSync(PY, ['logicquill.py', '--port', String(PORT), 'propose', '-'], { cwd: work, input: JSON.stringify(p), encoding: 'utf8' });
    const P = (name, direction, x = {}) => ({ op: 'add_port', name, direction, ...x });
    const ctl = { message: '制御を状態遷移図で', page: 'ctl', new_pages: [{ name: 'ctl', ops: [P('clk', 'input', { role: 'clock' }), P('rst_n', 'input', { role: 'reset', active: 'low' }), P('start', 'input'), P('done', 'input'), P('abort', 'input'), P('busy', 'output'), P('err', 'output'),
      { op: 'add_state', name: 'IDLE', initial: true }, { op: 'add_state', name: 'RUN', outputs: 'busy = 1' }, { op: 'add_state', name: 'ERR', outputs: 'err = 1' },
      { op: 'add_transition', from: 'IDLE', to: 'RUN', label: 'start' }, { op: 'add_transition', from: 'RUN', to: 'IDLE', label: 'done' }, { op: 'add_frame', name: 'work', states: ['IDLE', 'RUN'] },
      { op: 'add_transition', from: 'work', to: 'ERR', label: 'abort' }, { op: 'add_transition', from: 'ERR', to: 'IDLE', label: 'start && !abort' }] }],
      scenario: { cycles: 5, period: 10, patterns: { rst_n: [0, 1], start: [0, 1, 0], abort: [0, 0, 0, 1, 0] }, expect: { state: ['IDLE', 'IDLE', 'RUN', 'RUN', 'ERR'] } } };
    const h0 = await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd), doc0 = await pg.evaluate(async () => canonical((await call('getXml')).xml));
    const sent = ask(ctl); await waits(() => !document.getElementById('proposal').hidden && !document.getElementById('proposalView').disabled);
    await pg.click('#proposalView'); await waits(() => !document.getElementById('proposalAccept').hidden && !document.getElementById('proposalAccept').disabled); await pg.waitForTimeout(800);
    // One step for the proposal, one for showing its new page (draw.io records a page switch, as when the tab is clicked).
    check('AI state machine: shown as one undo step (and the page switch), expected states met', await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd) === h0 + 2 && (!hasIcarus || (await pg.textContent('#proposalBrief')).includes('期待値 5/5 一致')), `${h0} ${await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd)} ${await f.evaluate(() => __ui.pages.map(p => p.getName()).join())} ${sent.stderr}`);
    if (process.env.SHOT7) { await pg.setViewportSize({ width: 1600, height: 1200 }); await f.evaluate(() => __ui.selectPage(__ui.pages.find(p => p.getName() === 'ctl'))); await pg.waitForTimeout(600); await f.evaluate(() => __ui.editor.graph.fit(20)); await pg.waitForTimeout(400); await (await f.$('.geDiagramContainer')).screenshot({ path: process.env.SHOT7 }); }
    await pg.click('#proposalAccept'); await waits(() => document.getElementById('proposal').hidden); await pg.waitForTimeout(500);
    const r2 = spawnSync(PY, ['logicquill.py', '--port', String(PORT), 'read', '--page', 'ctl'], { cwd: work, encoding: 'utf8' }); let seen2 = null; try { seen2 = JSON.parse(r2.stdout); } catch { }
    check('AI state machine: accepted, read back as drawn', seen2?.state_machine?.frames?.[0]?.states?.join() === 'IDLE,RUN' && seen2.state_machine.transitions.length === 3 && eq(cli(['check', '--page', 'ctl']).errors, []), r2.stdout);
    await f.evaluate(() => { __ui.undo(); __ui.undo(); }); await pg.waitForTimeout(800);
    const doc1 = await pg.evaluate(async () => canonical((await call('getXml')).xml));
    check('AI state machine: Undo (page switch, then the proposal) takes it back', doc1 === doc0, `${doc1.length} ${doc0.length} ${await f.evaluate(() => __ui.pages.map(p => p.getName()).join())} ${await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd)}`);
    await pg.close();
  }

  // ---------------------------------------------------------------- timing chart (v1.16.0)
  {
    const { page: pt, frame: f } = await open();
    const cli = args => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), ...args], { cwd: work, encoding: 'utf8' }); try { return JSON.parse(r.stdout); } catch { return { failed: r.stdout + r.stderr }; } };
    const path = join(PROJECTS, 'chart', 'spec.drawio'); mkdirSync(dirname(path), { recursive: true }); cpSync(join(work, 'docs/timing-chart-sample.drawio'), path);
    await pt.evaluate(p => openDrawing(p), path); await pt.waitForFunction(() => document.getElementById('status').textContent.startsWith('開きました: spec')); await f.waitForFunction(() => __ui.editor.graph.model.cells.chart_1 || __ui.editor.graph.model.cells.cycle_1); await pt.waitForTimeout(800);
    await pt.click('#check'); await pt.waitForFunction(() => document.getElementById('checkView').textContent.includes('読み取った波形'));
    const shown = await pt.textContent('#checkView');
    check('timing chart: Check shows what was read, without errors', shown.includes('問題はありません') && shown.includes('req  0:0  2:1  3:0') && shown.includes('data  0:未規定  3:DATA_A  8:未規定') && shown.includes('1 マス = 1 cycle、長さ 10 マス'), shown);
    const busy = (await f.evaluate(() => Object.values(__ui.editor.graph.model.cells).filter(c => c.value?.getAttribute?.('rtl_kind') === 'wave_high' && c.geometry.x === 280 && c.geometry.width === 200).map(c => c.id)))[0];
    const hit = await f.evaluate(id => { const g = __ui.editor.graph, s = g.view.getState(g.model.getCell(id)); return g.getCellAt(s.x + 30, s.getCenterY())?.id; }, busy);
    check('timing chart: a click inside High hits it', busy && hit === busy, `${busy} ${hit}`);
    await f.evaluate(id => __ui.editor.graph.setSelectionCell(__ui.editor.graph.model.getCell(id)), busy);
    const named = await pt.waitForFunction(() => document.getElementById('selectionNames').textContent === 'busy@3', null, { timeout: 8000 }).then(() => true, () => false);
    check('timing chart: the selection is told as signal and position', named, await pt.textContent('#selectionNames'));
    const told = cli(['read']); check('timing chart: the AI reads it', eq(told.timing?.signals?.busy, [[0, 0], [3, 1], [8, 0]]) && eq(told.selected?.waves, ['busy@3']) && told.sketch.arrows.some(a => a.from === 'req@2.5' && a.to === 'state@3'), JSON.stringify(told).slice(0, 600));
    const before = await pt.evaluate(async () => canonical((await call('getXml')).xml)), h0 = await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd);
    await f.evaluate(id => { const g = __ui.editor.graph, c = g.model.getCell(id), r = c.geometry.clone(); r.width -= 40; g.resizeCell(c, r); }, busy);
    const gap = await pt.waitForFunction(() => document.getElementById('checkView').textContent.includes('busy: 位置 7〜8 に何も描かれていません'), null, { timeout: 8000 }).then(() => true, () => false);
    check('timing chart: an edit is checked again, the gap is told', gap, await pt.textContent('#checkView'));
    await pt.click('#tidy'); await pt.waitForTimeout(800);
    check('timing chart: 図面を整える changes nothing', (await pt.textContent('#status')).includes('変更なし') && await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd) === h0 + 1, await pt.textContent('#status'));
    await pt.click('#rtl'); await pt.waitForFunction(() => document.getElementById('message').textContent.includes('タイミングチャートです'), null, { timeout: 8000 }).catch(() => { });
    check('timing chart: RTL says that the page is a chart', (await pt.textContent('#message')).includes('タイミングチャートです'), await pt.textContent('#message'));
    await f.evaluate(() => __ui.undo()); await pt.waitForTimeout(500);
    check('timing chart: Undo restores it', await pt.evaluate(async () => canonical((await call('getXml')).xml)) === before);
    // A row that begins High (XRST): no line at its start once the chart is tidied.
    const first = await f.evaluate(() => { const m = __ui.editor.graph.model, at = (k, x, y) => Object.values(m.cells).find(c => c.value?.getAttribute?.('rtl_kind') === k && c.geometry.x === x && (y === undefined || c.geometry.y === y)), h = at('wave_high', 240, 150); __ui.editor.graph.removeCells([at('wave_low', 160, 150)]); return h?.id; });
    await pt.waitForTimeout(500); const h1 = await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd), left = () => f.evaluate(id => __ui.editor.graph.getCurrentCellStyle(__ui.editor.graph.model.getCell(id)).left, first), l0 = await left();
    await pt.click('#tidy'); await pt.waitForFunction(() => document.getElementById('status').textContent.startsWith('図面を整える: 1 件'), null, { timeout: 8000 }).catch(() => { });
    check('timing chart: High at the start of a row loses its left line, as one undo step', (await pt.textContent('#status')).startsWith('図面を整える: 1 件') && String(l0) === '1' && String(await left()) === '0' && await f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd) === h1 + 1, `${first} ${l0} ${await left()} ${await pt.textContent('#status')}`);
    await f.evaluate(() => { __ui.undo(); __ui.undo(); }); await pt.waitForTimeout(500);
    // Proposals on a chart (v1.17.0): shown, declined, accepted, undone; then a new chart on a page of its own.
    {
      const ask = p => { const r = spawnSync(PY, ['logicquill.py', '--port', String(PORT), 'propose', '-'], { cwd: work, encoding: 'utf8', input: JSON.stringify(p) }); try { return JSON.parse(r.stdout); } catch { return { failed: r.stdout + r.stderr }; } };
      const waits = (fn, a) => pt.waitForFunction(fn, a, { timeout: 15000 }).then(() => true, () => false), xmlNow = () => pt.evaluate(async () => canonical((await call('getXml')).xml)), hist = () => f.evaluate(() => __ui.editor.undoManager.indexOfNextAdd);
      const view = async m => { await waits(t => !document.getElementById('proposal').hidden && document.getElementById('proposalMessage').textContent === t && !document.getElementById('proposalView').disabled, m); await pt.click('#proposalView'); const ok = await waits(() => !document.getElementById('proposalAccept').hidden && !document.getElementById('proposalAccept').disabled); await pt.waitForTimeout(500); return ok; };
      const gone = () => waits(() => document.getElementById('proposal').hidden);
      const edit = { message: 'busy を 1 サイクル遅らせます', ops: [{ op: 'set_wave', name: 'busy', from: 3, to: 4, value: 0 }, { op: 'set_wave', name: 'err', from: 0, to: 10, value: 0 }, { op: 'add_arrow', from: ['data', 3], to: ['data', 8], both: true, text: '保持' }, { op: 'add_arrow', from: ['req', 2], to: ['busy', 4], text: '受付' }] };
      const same0 = await xmlNow(), n0 = await hist();
      let sent = ask(edit); check('chart proposal: checked, not simulated', sent.errors?.length === 0 && sent.simulation === null, JSON.stringify(sent).slice(0, 500));
      check('chart proposal: shown as one undo step', await view(edit.message) && await hist() === n0 + 1, `${await hist()} ${n0} ${await pt.textContent('#message')}`);
      check('chart proposal: the bar says what Check found', (await pt.textContent('#proposalBrief')).includes('このチャートの Check: エラーなし'), await pt.textContent('#proposalBrief'));
      let now = cli(['read']); check('chart proposal: the AI reads its change in the drawing', eq(now.timing.signals.busy, [[0, 0], [4, 1], [8, 0]]) && eq(now.timing.signals.err, [[0, 0]]) && now.sketch.arrows.some(a => a.from === 'data@3' && a.to === 'data@8' && a.heads === 'both') && now.sketch.arrows.some(a => a.from === 'req@2' && a.to === 'busy@4' && a.text === '受付'), JSON.stringify(now).slice(0, 900));
      const span = await f.evaluate(() => { const g = __ui.editor.graph, c = Object.values(g.model.cells).find(c => c.edge && g.getLabel(c) === '保持'), s = g.view.getState(c), k = g.view.scale, t = g.view.translate; return s.absolutePoints.map(p => [Math.round(p.x / k - t.x), Math.round(p.y / k - t.y)]); });
      check('chart proposal: a span on one part is one straight line from 3 to 8', span.length === 2 && span[0][0] === 280 && span[1][0] === 480 && span[0][1] === span[1][1], JSON.stringify(span));
      await pt.click('#proposalReject'); await gone(); await pt.waitForTimeout(500); check('chart proposal: 戻す restores the chart', await xmlNow() === same0);
      ask(edit); await view(edit.message); await pt.click('#proposalAccept'); await gone(); const kept = await xmlNow();
      await f.evaluate(() => __ui.undo()); await pt.waitForTimeout(500); const back = await xmlNow(); await f.evaluate(() => __ui.redo()); await pt.waitForTimeout(500);
      check('chart proposal: accepted, Undo and Redo as one step', back === same0 && kept !== same0 && await xmlNow() === kept);
      await f.evaluate(() => __ui.undo()); await pt.waitForTimeout(500);
      const chart = { message: '止まるクロック', page: 'クロック停止', new_pages: [{ name: 'クロック停止', grid: '1 cycle', ops: [{ op: 'set_wave', name: 'clk', from: 0, to: 24, clock: 1 }, { op: 'set_wave', name: 'clk', from: 12, to: 16, value: 0 }] }] };
      const pages = () => pt.evaluate(() => [...document.getElementById('page').options].map(o => o.textContent)), pages0 = await pages();
      sent = ask(chart); const ok = await view(chart.message); if (process.env.SHOT9) await pt.screenshot({ path: process.env.SHOT9 }); await pt.click('#proposalAccept'); await gone(); now = cli(['read']);
      check('chart proposal: a new chart on its own page', ok && now.page === 'クロック停止' && now.timing?.signals?.clk?.filter(x => x[1] === 1).length === 20 && now.timing.errors.length === 0, JSON.stringify([sent, now]).slice(0, 900));
      await f.evaluate(() => { __ui.undo(); __ui.undo(); }); await pt.waitForTimeout(800); check('chart proposal: Undo takes the page away', eq(await pages(), pages0) && await xmlNow() === same0, JSON.stringify(await pages()));
    }
    const titles2 = await pt.evaluate(async () => (await api('library-entries')).map(e => e.title)), count = k => f.evaluate(k => Object.values(__ui.editor.graph.model.cells).filter(c => c.value?.getAttribute?.('rtl_kind') === k).length, k);
    const kinds = { 'タイミングチャート': 'timing', '信号名': 'wave_name', High: 'wave_high', Low: 'wave_low', '値': 'wave_value', '未規定': 'wave_any' }, put = [];
    for (const [t, k] of Object.entries(kinds)) { const n = await count(k); await clickPalette(f, pt, titles2.indexOf(t)); await pt.waitForTimeout(400); put.push(await count(k) === n + 1); }
    check('timing chart: every part comes from the palette', put.every(Boolean), JSON.stringify(put));
    if (process.env.SHOT8) { for (let i = 0; i < 6; i++) await f.evaluate(() => __ui.undo()); await pt.click('#check'); await pt.waitForTimeout(800); await pt.screenshot({ path: process.env.SHOT8 }); }
    await pt.close();
  }

  // ---------------------------------------------------------------- the sample specification
  console.log('# sample uart_tx');
  {
    const ps = await newPage(); await ps.goto(`http://127.0.0.1:${PORT}/`); await ps.waitForFunction(() => document.getElementById('status').textContent.includes('準備完了'), null, { timeout: 90000 });
    await ps.selectOption('#example', 'uart_tx'); await ps.click('#sample'); await ps.waitForFunction(() => document.getElementById('page').selectedOptions[0]?.textContent === 'uart_tx', null, { timeout: 30000 }); await ps.waitForTimeout(800);
    const fs = ps.frames().find(f => f.url().includes('/drawio/')); await fs.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui) && __ui.pages.length === 11, null, { timeout: 30000 });
    for (const n of hasIcarus ? ['uart_tx', 'tx_ctrl', 'bit_timer', 'bit_count', 'tx_data'] : []) {
      await ps.selectOption('#page', { label: n }); await ps.waitForTimeout(400); await ps.evaluate(() => document.getElementById('status').textContent = ''); await ps.click('#run');
      await ps.waitForFunction(() => /シミュレーション|期待値|エラー/.test(document.getElementById('status').textContent) && !document.getElementById('status').textContent.includes('中'), null, { timeout: 30000 }).catch(() => { });
      const st = await ps.textContent('#status'), want = Object.values(JSON.parse(await ps.inputValue('#scenario')).expect || {}).flat().filter(v => v !== null).length;
      check(`sample uart_tx: ${n} agrees with its scenario`, want > 0 && st.includes('期待値') && st.includes('一致') && !st.includes('不一致'), `${want} ${st}`);
    }
    await ps.selectOption('#page', { label: '波形 1 フレーム' }); await ps.waitForTimeout(400); await ps.click('#check'); const read = await ps.waitForFunction(() => document.getElementById('checkView').textContent.includes('1 マス = 1 bit'), null, { timeout: 8000 }).then(() => true, () => false);
    check('sample uart_tx: the chart is read', read, await ps.textContent('#checkView'));
    if (process.env.SHOT10) { await ps.setViewportSize({ width: 1500, height: 950 }); await ps.selectOption('#page', { label: 'uart_tx' }); await ps.click('#run').catch(() => { }); await ps.waitForTimeout(2500); await ps.screenshot({ path: process.env.SHOT10 }); }
    await ps.close();
  }

  // ---------------------------------------------------------------- files of another version (v1.6.0)
  {
    const po = await newPage(); await po.route('**/drawio-plugin.js*', r => r.fulfill({ contentType: 'text/javascript', body: readFileSync(join(work, 'frontend/drawio-plugin.js'), 'utf8').replace(/var VERSION = \d+/, 'var VERSION = 6') }));
    await po.goto(`http://127.0.0.1:${PORT}/`); const told = await po.waitForFunction(() => document.getElementById('message').textContent.includes('古いファイル'), null, { timeout: 90000 }).then(() => true, () => false);
    check('old plugin: reported, nothing is editable', told && await po.evaluate(() => !ready), await po.textContent('#message')); await po.close();
  }

  // ---------------------------------------------------------------- without the plugin
  // The same local draw.io with the plugin blocked: the tool says so and stays locked; the drawing itself
  // (posted directly, as any draw.io would open the file) still shows everything.
  console.log('# draw.io without the plugin (plain rendering)');
  const pp = await newPage();
  await pp.route('**/drawio-plugin.js*', r => r.abort());
  await pp.goto(`http://127.0.0.1:${PORT}/`);
  await pp.waitForFunction(() => document.getElementById('message').textContent.includes('plugin を組み込めません'), null, { timeout: 90000 });
  check('no plugin: error shown, editing commands refuse', await pp.evaluate(() => applyEdit(async b => b).then(() => false, e => e.message.includes('準備ができていません'))));
  const pf = pp.frames().find(f => f.url().includes('/drawio/'));
  await pf.waitForFunction(() => window.Draw && (window.Draw.loadPlugin(ui => { window.__ui = ui; }), window.__ui), null, { timeout: 30000 });
  await pp.evaluate(() => post({ action: 'load', xml, autosave: 1 }));
  await pf.waitForFunction(() => __ui.editor.graph.model.getCell('u_ff.clk'), null, { timeout: 30000 }); await pp.waitForTimeout(500);
  // Stub pins, the clock's dynamic-input triangle and the
  // inversion bubble, port flags, domain colors and labels are visible.
  const plain = await pf.evaluate(() => { const g = __ui.editor.graph, m = g.model, st = c => c && g.view.getState(c);
    const kid = (inst, f) => Object.values(m.cells).find(c => c.parent && c.parent.id === inst && c.value && c.value.getAttribute && f(c.value));
    const pin = st(m.getCell('u_ff.clk')), dyn = st(kid('u_ff', v => v.getAttribute('rtl_decor') === 'dyn')), neg = st(kid('u_ff', v => v.getAttribute('rtl_decor') === 'neg'));
    const tag = st(kid('u_ff', v => v.getAttribute('rtl_kind') === 'domain_tag' && v.getAttribute('rtl_for_pin') === 'clk')), port = st(m.getCell('top.en'));
    return { plugin: !!window.__rtlPlaygroundBridge, pin: pin && pin.style.shape, stroke: pin && pin.style.strokeColor, dyn: dyn && dyn.style.shape, fill: dyn && dyn.style.fillColor, dynShown: !!(dyn && dyn.shape && dyn.shape.node),
      neg: neg && neg.style.shape, port: port && port.style.shape, tag: tag && tag.text && tag.text.value, tagShown: !!(tag && tag.text && tag.text.node) }; });
  check('plain draw.io: no plugin loaded', plain.plugin === false);
  check('plain draw.io: clock = stub + colored dynamic-input triangle', plain.pin === 'line' && plain.dyn === 'triangle' && plain.dynShown && /^#/.test(plain.fill) && plain.fill === plain.stroke, JSON.stringify(plain));
  check('plain draw.io: inversion bubble and port flag', plain.neg === 'ellipse' && plain.port === 'mxgraph.arrows2.arrow', JSON.stringify(plain));
  check('plain draw.io: domain label rendered', plain.tag === 'clk' && plain.tagShown, JSON.stringify(plain));
  await pp.close();

  // Offline: nothing was requested from another host in the whole run, and the browser refuses such requests.
  check('offline: no request to another host', external.length === 0, JSON.stringify(external.slice(0, 5)));
} catch (e) {
  failures++; console.log('FAIL exception', e.stack);
} finally {
  await browser.close();
  // Windows cannot remove the folder while the server still runs in it
  await new Promise(ok => { if (srv.exitCode !== null || srv.signalCode !== null) ok(); else { srv.once('exit', ok); srv.kill(); } });
  rmSync(work, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
}
console.log(failures ? `${failures} FAILED` : 'ALL PASSED');
process.exit(failures ? 1 : 0);
