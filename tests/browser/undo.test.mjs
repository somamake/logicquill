// Browser acceptance test for v0.6.2 (undo-preserving component insert and symbol update).
// Requires: RTL_DRAWIO_DIR = unpacked draw.io webapp (e.g. draw.war of jgraph/drawio), and
//   npm install --prefix tests/browser && npx --prefix tests/browser playwright install chromium
// Run: RTL_DRAWIO_DIR=/path/to/drawio node tests/browser/undo.test.mjs
// The repository is copied to a temp dir so symbol registration does not touch the working tree.
import { chromium } from 'playwright';
import { spawn, execFileSync } from 'node:child_process';
import { cpSync, mkdtempSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve, dirname, basename } from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = resolve(dirname(fileURLToPath(import.meta.url)), '../..');
const DRAWIO = process.env.RTL_DRAWIO_DIR;
if (!DRAWIO || !existsSync(join(DRAWIO, 'index.html'))) { console.log('SKIP: set RTL_DRAWIO_DIR to an unpacked draw.io webapp'); process.exit(0); }
const PORT = 8700 + Math.floor(Math.random() * 200);
const hasIcarus = (() => { try { execFileSync('iverilog', ['-V'], { stdio: 'ignore' }); return true; } catch { return false; } })();

let failures = 0;
function check(name, cond, detail = '') { console.log(`${cond ? 'PASS' : 'FAIL'} ${name}${cond ? '' : '  ' + detail}`); if (!cond) failures++; }
const eq = (a, b) => JSON.stringify(a) === JSON.stringify(b);

const work = mkdtempSync(join(tmpdir(), 'rtlpg-'));
cpSync(REPO, work, { recursive: true, filter: s => !['.git', 'node_modules', '__pycache__'].includes(basename(s)) && !s.endsWith('symbol.xml') });
const srv = spawn('python3', ['server.py', '--port', String(PORT), '--drawio', resolve(DRAWIO)], { cwd: work, stdio: ['ignore', 'pipe', 'ignore'] });
await new Promise((ok, ng) => { srv.stdout.on('data', d => String(d).includes('Open') && ok()); srv.on('exit', c => ng(Error('server exited ' + c))); });
const browser = await chromium.launch();

const MEMO = '<diagram name="Memo" id="memo"><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/><mxCell id="note" value="memo note" style="text;" vertex="1" parent="1"><mxGeometry x="10" y="10" width="100" height="30" as="geometry"/></mxCell></root></mxGraphModel></diagram>';
const ANNOT = '<mxCell id="annot1" value="annotation" style="text;" vertex="1" parent="1"><mxGeometry x="400" y="300" width="100" height="30" as="geometry"/></mxCell></root>';

async function open(query = '') {
  const page = await browser.newPage();
  const downloads = [];
  page.on('download', d => downloads.push(d.suggestedFilename()));
  page.on('pageerror', e => console.log('  pageerror:', e.message));
  await page.goto(`http://127.0.0.1:${PORT}/${query}`);
  await page.waitForFunction(() => document.getElementById('status').textContent.includes('ready'), null, { timeout: 90000 });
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
  await page.waitForFunction(() => /id="u_cnt"[\s\S]*?x="200"/.test(xml) && xml.includes('x="330"') && xml.includes('y="320"'), null, { timeout: 30000 });
  return { page, frame, downloads };
}
const state = frame => frame.evaluate(() => {
  const ui = __ui, g = ui.editor.graph, m = g.model, um = ui.editor.undoManager, c = id => m.getCell(id);
  const geo = id => c(id) && [c(id).geometry.x, c(id).geometry.y, c(id).geometry.width, c(id).geometry.height];
  return { next: um.indexOfNextAdd, hist: um.history.length, page: ui.currentPage.getName(), pages: ui.pages.map(p => p.getName()),
    scale: g.view.scale, scroll: [ui.diagramContainer.scrollLeft, ui.diagramContainer.scrollTop], ucnt: geo('u_cnt'), annot: geo('annot1'),
    points: ((c('edge_count_0') && c('edge_count_0').geometry.points) || []).map(p => [p.x, p.y]), style: c('u_cnt') && c('u_cnt').style,
    pins: (c('u_cnt') ? m.getChildCells(c('u_cnt')) : []).map(x => x.id).sort(), added: Object.keys(m.cells).filter(k => /^u_(dff|comparator)/.test(k)).length };
});
const act = async (f, p, n, times = 1) => { for (let i = 0; i < times; i++) await f.evaluate(n => __ui.actions.get(n).funct(), n); await p.waitForTimeout(300); };
const ir = (page, logical) => page.evaluate(async logical => { const d = await api('import', { text: xml, page: page() }); if (logical) for (const o of [...d.ports, ...d.instances]) { delete o.x; delete o.y; } return d; }, logical);
const memoKept = page => page.evaluate(() => xml.includes('memo note') && xml.includes('annotation'));

try {
  // ---------------------------------------------------------------- plugin (same-origin) mode
  console.log('# same-origin draw.io with RTL bridge plugin');
  const { page, frame, downloads } = await open();
  await page.waitForFunction(() => document.getElementById('mode').textContent.includes('Undo対応'), null, { timeout: 30000 });
  check('plugin mode active', true);
  const s0 = await state(frame), ir0 = await ir(page, false);

  await page.selectOption('#module', 'dff');
  await page.click('#insert');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('部品追加: dff'), null, { timeout: 30000 });
  const s1 = await state(frame);
  check('insert: earlier history kept, one new undo step', s1.hist === s0.hist + 1 && s1.next === s0.next + 1, JSON.stringify([s0.hist, s1.hist]));
  check('insert: component added (body, 4 pins, 2 domain labels)', s1.added === 7, s1.added);
  check('insert: position/size of existing block kept', eq(s1.ucnt, s0.ucnt));
  check('insert: wire waypoint kept', eq(s1.points, s0.points) && s1.points.length === 1);
  check('insert: page, zoom and scroll kept', s1.page === s0.page && s1.scale === s0.scale && eq(s1.scroll, s0.scroll), JSON.stringify([s0, s1].map(s => [s.page, s.scale, s.scroll])));
  check('insert: other page and annotation kept', eq(s1.pages, s0.pages) && eq(s1.annot, s0.annot) && await memoKept(page));
  const ir1 = await ir(page, false);
  check('insert: existing IR unchanged + new instance', eq(ir1.nets, ir0.nets) && ir1.instances.length === ir0.instances.length + 1 && ir1.instances.some(i => i.name === 'u_dff'));
  await act(frame, page, 'undo');
  let u = await state(frame);
  check('insert: undo removes only the insert', u.added === 0 && eq(u.ucnt, s0.ucnt) && eq(u.points, s0.points) && eq(u.annot, s0.annot));
  await act(frame, page, 'undo', 3);
  u = await state(frame);
  check('insert: earlier user edits still undoable', u.next === s0.next - 3 && u.ucnt[0] === 160 && u.points.length === 0 && u.annot[1] === 300, JSON.stringify(u));
  await act(frame, page, 'redo', 4);
  u = await state(frame);
  check('insert: redo restores all', u.added === 7 && eq(u.ucnt, s0.ucnt) && eq(u.points, s0.points) && u.next === s1.next);
  await page.waitForFunction(() => xml.includes('id="u_dff"'), null, { timeout: 10000 });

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
  check('sync: one new undo step', s3.hist === s2.hist + 1 && s3.next === s2.next + 1);
  check('sync: style updated', s3.style.includes('fillColor=#ffeeaa'));
  check('sync: instance position/size kept', eq(s3.ucnt, s2.ucnt));
  check('sync: port IDs kept (+ decoration)', eq(s3.pins.filter(p => !p.includes('.decor')), s2.pins) && s3.pins.some(p => p.includes('.decor')), JSON.stringify([s2.pins, s3.pins]));
  check('sync: wire waypoint kept', eq(s3.points, s2.points));
  check('sync: page, zoom, scroll, other page kept', s3.page === s2.page && s3.scale === s2.scale && eq(s3.scroll, s2.scroll) && eq(s3.pages, s2.pages) && await memoKept(page));
  check('sync: IR identical before/after', eq(await ir(page, false), ir2));
  await act(frame, page, 'undo'); await page.waitForTimeout(800);
  u = await state(frame);
  check('sync: undo restores previous appearance', u.style === s2.style && eq(u.pins, s2.pins) && u.added === 7);
  check('sync: IR identical after undo', eq(await ir(page, true), irL2));
  await act(frame, page, 'redo'); await page.waitForTimeout(800);
  u = await state(frame);
  check('sync: redo re-applies appearance', u.style === s3.style && eq(u.pins, s3.pins));
  await page.click('#sync');
  await page.waitForFunction(() => document.getElementById('status').textContent === '外観更新: 0', null, { timeout: 30000 });
  check('sync: no-op adds no undo step', (await state(frame)).hist === s3.hist);

  // Insert while another page is displayed: target page (RTL) is shown, insert is one undo step.
  await frame.evaluate(() => __ui.selectPage(__ui.pages[1]));
  const s4 = await state(frame);
  await page.selectOption('#module', 'comparator');
  await page.click('#insert');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('部品追加: comparator'), null, { timeout: 30000 });
  const s5 = await state(frame);
  // dff = 7 cells, comparator = body + 2 pins (no clock). draw.io records a page switch as an undo step (same as clicking the tab).
  check('insert from other page: RTL page shown, page switch + insert steps', s4.page === 'Memo' && s5.page === 'RTL' && s5.hist === s4.hist + 2 && s5.added === 10, JSON.stringify([s4.page, s5.page, s4.hist, s5.hist, s5.added]));
  await act(frame, page, 'undo');
  u = await state(frame);
  check('insert from other page: undo removes insert', u.added === 7 && u.page === 'RTL');
  await act(frame, page, 'undo');
  check('insert from other page: next undo returns to Memo page', (await state(frame)).page === 'Memo');

  // Two quick inserts are serialized: two distinct instances, two undo steps.
  const s6 = await state(frame);
  await page.selectOption('#module', 'mux');
  await page.evaluate(() => { document.getElementById('insert').click(); document.getElementById('insert').click(); });
  await page.waitForFunction(() => /u_mux_2/.test(xml), null, { timeout: 30000 });
  await page.waitForTimeout(500);
  const s7 = await state(frame), ir7 = await ir(page, false);
  check('double insert: two instances, two undo steps', ir7.instances.filter(i => i.module === 'mux').length === 2 && s7.next === s6.next + (s6.page === 'RTL' ? 2 : 3), JSON.stringify([s6.page, s6.next, s7.next, ir7.instances.map(i => i.name)]));
  await act(frame, page, 'undo', 2);
  check('double insert: undo both', (await state(frame)).next === s7.next - 2 && await frame.evaluate(() => !Object.keys(__ui.editor.graph.model.cells).some(k => k.startsWith('u_mux'))));

  // Clock colors: a user recolors a clock pin; Check reports it; クロック色分け restores it as one undo step.
  const pinFill = () => frame.evaluate(() => { const s = __ui.editor.graph.model.getCell('u_ff.clk').style; return /fillColor=([^;]+)/.exec(s)[1]; });
  const domainColor = await pinFill();
  await frame.evaluate(() => { const g = __ui.editor.graph; g.setCellStyles('fillColor', '#ff0000', [g.model.getCell('u_ff.clk')]); });
  await page.waitForFunction(() => /id="u_ff.clk"[^>]*>\s*<mxCell[^>]*fillColor=#ff0000/.test(xml), null, { timeout: 10000 });
  await page.click('#check');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('Check'), null, { timeout: 10000 });
  check('colors: Check warns about stale clock color', (await page.textContent('#result')).includes('u_ff.clk: clock pin color'), (await page.textContent('#result')).slice(0, 300));
  const c0 = await state(frame);
  await page.click('#colors');
  await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('クロック色分け'), null, { timeout: 10000 });
  const c1 = await state(frame);
  check('colors: pin repainted in one undo step', await pinFill() === domainColor && c1.next === c0.next + 1, JSON.stringify([await pinFill(), domainColor, c0.next, c1.next]));
  await act(frame, page, 'undo');
  check('colors: undo restores user color', await pinFill() === '#ff0000');
  await act(frame, page, 'redo');
  check('colors: redo repaints', await pinFill() === domainColor);
  await page.waitForTimeout(800);
  await page.click('#colors');
  await page.waitForFunction(() => document.getElementById('status').textContent === 'クロック色分け: 0 箇所', null, { timeout: 10000 });
  check('colors: no-op adds no undo step', (await state(frame)).next === c1.next);

  // Run Icarus must not trigger a download.
  if (hasIcarus) {
    // Use the original demo document (added parts are unconnected and would fail validation).
    await page.evaluate(() => sample()); await page.waitForTimeout(1500);
    await page.click('#run');
    await page.waitForFunction(() => document.getElementById('status').textContent === 'Run 完了' || document.getElementById('status').textContent === 'Error', null, { timeout: 60000 });
    await page.waitForTimeout(1500);
    check('run: Icarus completed', (await page.textContent('#status')) === 'Run 完了', await page.textContent('#result'));
    check('run: waveform shown', await page.evaluate(() => document.querySelectorAll('#wave svg line').length > 10));
    check('run: no automatic VCD download', downloads.length === 0, JSON.stringify(downloads));
    check('run: VCD保存 enabled', await page.isEnabled('#vcd'));
  } else console.log('SKIP run: iverilog not installed');
  await page.close();

  // ---------------------------------------------------------------- fallback (cross-origin) mode
  console.log('# cross-origin draw.io (fallback: merge)');
  const fb = await open('?editor=' + encodeURIComponent(`http://localhost:${PORT}/drawio/`));
  await fb.page.waitForTimeout(1500);
  check('fallback mode shown', (await fb.page.textContent('#mode')).includes('互換モード'));
  const f0 = await state(fb.frame);
  await fb.page.selectOption('#module', 'dff');
  await fb.page.click('#insert');
  await fb.page.waitForFunction(() => document.getElementById('status').textContent.startsWith('部品追加: dff'), null, { timeout: 30000 });
  const f1 = await state(fb.frame);
  check('fallback: component added', f1.added === 7, f1.added);
  check('fallback: earlier undo history kept', f1.hist === f0.hist && f1.next === f0.next);
  check('fallback: zoom/scroll/layout kept', f1.scale === f0.scale && eq(f1.scroll, f0.scroll) && eq(f1.ucnt, f0.ucnt) && eq(f1.points, f0.points));
  // Without the plugin (plain draw.io rendering), triangles, domain colors and labels are visible.
  const plain = await fb.frame.evaluate(() => { const g = __ui.editor.graph, m = g.model, st = id => g.view.getState(m.getCell(id));
    const pin = st('u_ff.clk'), tag = st('u_ff.clk.domain');
    return { plugin: !!window.__rtlPlaygroundBridge, shape: pin && pin.style.shape, fill: pin && pin.style.fillColor, tag: tag && tag.text && tag.text.value, tagShown: !!(tag && tag.shape && tag.shape.node) }; });
  check('plain draw.io: no plugin loaded', plain.plugin === false);
  check('plain draw.io: clock pin rendered as colored triangle', plain.shape === 'triangle' && /^#/.test(plain.fill) && plain.fill !== '#ffffff', JSON.stringify(plain));
  check('plain draw.io: domain label rendered', plain.tag === 'clk' && plain.tagShown, JSON.stringify(plain));
  await fb.page.close();
} catch (e) {
  failures++; console.log('FAIL exception', e.stack);
} finally {
  await browser.close(); srv.kill(); rmSync(work, { recursive: true, force: true });
}
console.log(failures ? `${failures} FAILED` : 'ALL PASSED');
process.exit(failures ? 1 : 0);
