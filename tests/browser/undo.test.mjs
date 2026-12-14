// Browser acceptance test (v0.6.2 undo preservation, v0.7.1 palette placement and 図面を整える).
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
  await page.waitForFunction(() => /id="u_cnt"[\s\S]*?x="200"/.test(xml) && xml.includes('x="330"') && xml.includes('y="320"'), null, { timeout: 30000 });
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
// The RTL parts palette registered through the embed "configure" action (order = /api/library: EQ, Counter, DFF, NOT, MUX).
const paletteItems = frame => frame.evaluate(() => { const t = [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => /RTL 部品/.test(t.textContent)); return t ? t.nextElementSibling.querySelectorAll('.geItem').length : -1; });
async function clickPalette(frame, page, idx) {
  const h = await frame.evaluateHandle(i => { const t = [...document.querySelectorAll('.geSidebarContainer .geTitle')].find(t => /RTL 部品/.test(t.textContent)); if (t.nextElementSibling.style.display == 'none') t.click(); return t.nextElementSibling.querySelectorAll('.geItem')[i]; }, idx);
  await h.asElement().click(); await page.waitForTimeout(800);
}
const DFF = 2, EQ = 0;
const tidy = async page => { await page.evaluate(() => { document.getElementById('status').textContent = ''; }); await page.click('#tidy'); await page.waitForFunction(() => document.getElementById('status').textContent.startsWith('図面を整える'), null, { timeout: 30000 }); return page.textContent('#status'); };
const memoKept = page => page.evaluate(() => xml.includes('memo note') && xml.includes('annotation'));

try {
  // ---------------------------------------------------------------- plugin (same-origin) mode
  console.log('# same-origin draw.io with RTL bridge plugin');
  const { page, frame, downloads } = await open();
  await page.waitForFunction(() => document.getElementById('mode').textContent.includes('Undo対応'), null, { timeout: 30000 });
  check('plugin mode active', true);
  check('palette: RTL parts palette has every component', await paletteItems(frame) === 5, await paletteItems(frame));
  check('outer add-part UI removed', await page.evaluate(() => !document.getElementById('insert') && !document.getElementById('module') && document.querySelectorAll('#parts li').length === 5));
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
  check('palette: earlier user edits still undoable', u.next === s0.next - 3 && u.ucnt[0] === 160 && u.points.length === 0 && u.annot[1] === 300, JSON.stringify(u));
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
  const pinFill = () => frame.evaluate(() => { const s = __ui.editor.graph.model.getCell('u_ff.clk').style; return /fillColor=([^;]+)/.exec(s)[1]; });
  const domainColor = await pinFill();
  await frame.evaluate(() => { const g = __ui.editor.graph; g.setCellStyles('fillColor', '#ff0000', [g.model.getCell('u_ff.clk')]); });
  await page.waitForFunction(() => /id="u_ff.clk"[^>]*>\s*<mxCell[^>]*fillColor=#ff0000/.test(xml), null, { timeout: 10000 });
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

  // Run Icarus: grouped waveform, no automatic download.
  if (hasIcarus) {
    // Use the original demo document (placed parts are unconnected and would fail validation).
    await page.evaluate(() => sample()); await page.waitForTimeout(1500);
    await page.click('#run');
    await page.waitForFunction(() => ['シミュレーション完了', 'エラー'].includes(document.getElementById('status').textContent), null, { timeout: 60000 });
    await page.waitForTimeout(500);
    check('run: Icarus completed', (await page.textContent('#status')) === 'シミュレーション完了', await page.textContent('#message'));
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
  await page.close();

  // ---------------------------------------------------------------- fallback (cross-origin) mode
  console.log('# cross-origin draw.io (fallback: merge)');
  const fb = await open('?editor=' + encodeURIComponent(`http://localhost:${PORT}/drawio/`));
  await fb.page.waitForTimeout(1500);
  check('fallback mode shown', (await fb.page.textContent('#mode')).includes('互換モード'));
  check('fallback: palette registered', await paletteItems(fb.frame) === 5);
  await clickPalette(fb.frame, fb.page, EQ); await clickPalette(fb.frame, fb.page, EQ);
  await fb.page.waitForFunction(() => (xml.match(/rtl_instance="u_comparator"/g) || []).length === 2, null, { timeout: 10000 });
  const f0 = await state(fb.frame);
  const cells = f => f.evaluate(() => Object.keys(__ui.editor.graph.model.cells).length), n0 = await cells(fb.frame);
  await tidy(fb.page);
  const f1 = await state(fb.frame);
  check('fallback: tidy renames', eq(f1.insts.filter(n => n.startsWith('u_comparator')), ['u_comparator', 'u_comparator_2']), JSON.stringify(f1.insts));
  check('fallback: no duplicated cells', await cells(fb.frame) === n0, JSON.stringify([n0, await cells(fb.frame)]));
  await fb.page.waitForTimeout(1500);
  check('fallback: document and draw.io agree after tidy', eq(await ir(fb.page, true), await fb.page.evaluate(async () => { const d = await api('import', { text: await new Promise(ok => { const h = e => { const m = JSON.parse(e.data); if (m.event === 'export') { removeEventListener('message', h); ok(m.xml || m.data); } }; addEventListener('message', h); post({ action: 'export', format: 'xml' }); }), page: page() }); for (const o of [...d.ports, ...d.instances]) { delete o.x; delete o.y; } return d; })));
  check('fallback: earlier undo history kept', f1.hist === f0.hist && f1.next === f0.next);
  check('fallback: zoom/scroll/layout kept', f1.scale === f0.scale && eq(f1.scroll, f0.scroll) && eq(f1.ucnt, f0.ucnt) && eq(f1.points, f0.points));
  // Without the plugin (plain draw.io rendering), triangles, domain colors and labels are visible.
  const plain = await fb.frame.evaluate(() => { const g = __ui.editor.graph, m = g.model, st = c => c && g.view.getState(c);
    const pin = st(m.getCell('u_ff.clk')), tagCell = Object.values(m.cells).find(c => c.parent && c.parent.id === 'u_ff' && c.value && c.value.getAttribute && c.value.getAttribute('rtl_for_pin') === 'clk'), tag = st(tagCell);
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
