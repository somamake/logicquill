/*
 * RTL Playground bridge plugin. Runs inside the draw.io frame; injected by app.js (draw.io is served
 * from the same origin, server.py --drawio DIR). The tool does not work without it.
 *
 * Purpose: apply a server-side XML transform (insert component, update symbols) as ONE
 * undoable draw.io edit, without reloading the document. Earlier undo history, current page,
 * zoom and scroll are kept.
 *
 * Protocol (structured-clone objects, never strings, so draw.io's JSON embed handler ignores them):
 *   parent -> frame  {rtl:{id, op:'getXml'}}                       -> {xml}
 *   parent -> frame  {rtl:{id, op:'apply', base, next, merge}}     -> {changed, xml, pageId, merged}
 *   parent -> frame  {rtl:{id, op:'routes', page, select}}         -> {routes: {wireId: [[x,y],...]} | null}
 *   parent -> frame  {rtl:{id, op:'modules', title, below, entries}} -> {count}
 *   frame  -> parent {rtl:{event:'ready', version}}
 *   frame  -> parent {rtl:{id, ok:true, result}} | {rtl:{id, ok:false, error}}
 *
 * 'apply' computes draw.io's own page diff between base (the document the server read) and next
 * (the server result), i.e. exactly the server's change, and applies it to the live document with
 * DrawioFile.patch(..., undoable=true). Edits made by the user after 'base' are therefore kept.
 * With merge:true the change is appended to the undo step of the previous 'apply' (used for the
 * junction-dot pass of 図面を整える, which needs the wires as draw.io routes them after the edit).
 *
 * 'routes' returns the wire paths draw.io actually drew (model coordinates) for the page with the given
 * index; draw.io only routes the displayed page, so with select:false another page gives null.
 *
 * 'modules' shows entries ({xml, w, h, title}) as a palette right below the palette named `below`,
 * replacing the one shown before; no entries: no palette. Items behave like draw.io's own.
 *
 * DrawioFile.patch (used for realtime collaboration) and the Sidebar functions are draw.io-internal;
 * verified with v32.8.3 by tests/browser/undo.test.mjs.
 */
Draw.loadPlugin(function (ui) {
  if (window.__rtlPlaygroundBridge) return;
  window.__rtlPlaygroundBridge = true;
  var VERSION = 3, MODULES = 'rtlmodules', origin = window.location.origin, lastEdit = null;

  // Same serialization draw.io embed mode uses for 'autosave' / 'save' events.
  function fileXml() {
    return (urlParams.pages != '0' || (ui.pages != null && ui.pages.length > 1))
      ? ui.getFileData(true) : mxUtils.getXml(ui.editor.getGraphXml());
  }

  var ops = {
    getXml: function () { return { xml: fileXml() }; },
    apply: function (m) {
      var file = ui.getCurrentFile(), graph = ui.editor.graph;
      if (file == null) throw new Error('No diagram loaded');
      if (typeof m.base !== 'string' || typeof m.next !== 'string') throw new Error('base and next XML required');
      var patch = ui.diffPages(ui.getPagesForXml(m.base), ui.getPagesForXml(m.next));
      // An empty patch would still create an (empty) undo step.
      if (file.ignorePatches([patch])) return { changed: false, xml: fileXml(), pageId: null };
      if (patch[EditorUi.DIFF_INSERT] != null || patch[EditorUi.DIFF_REMOVE] != null)
        throw new Error('Adding, removing or reordering pages is not supported');
      var pages = Object.keys(patch[EditorUi.DIFF_UPDATE] || {});
      if (pages.length != 1) throw new Error('A transform must change exactly one page');
      var target = ui.getPageById(pages[0]);
      if (target == null) throw new Error('Target page not found');
      if (graph.isEditing()) graph.stopEditing(false);
      // Show the page being changed. Like a user clicking the page tab, draw.io records the
      // page switch as its own undo step; the transform below is a separate single step.
      if (target != ui.currentPage) ui.selectPage(target);
      var um = ui.editor.undoManager, before = um.indexOfNextAdd, merged = false;
      file.patch([patch], null, true);
      if (m.merge && um.indexOfNextAdd == before + 1 && before > 0 && um.history[before - 1] === lastEdit) {
        // Fold this change into the previous step: one undo/redo covers both.
        lastEdit.changes = lastEdit.changes.concat(um.history[before].changes);
        um.history.splice(before, 1); um.indexOfNextAdd = before; merged = true;
      } else if (um.indexOfNextAdd == before + 1) lastEdit = um.history[before];
      return { changed: true, xml: fileXml(), pageId: pages[0], merged: merged };
    },
    routes: function (m) {
      var target = ui.pages[m.page];
      if (target == null) throw new Error('Target page not found');
      if (target != ui.currentPage) { if (!m.select) return { routes: null }; ui.selectPage(target); }
      var graph = ui.editor.graph, view = graph.view, s = view.scale, t = view.translate, out = {};
      var cells = graph.model.cells;
      for (var id in cells) {
        var c = cells[id];
        if (!graph.model.isEdge(c)) continue;
        var st = view.getState(c);
        if (st == null || st.absolutePoints == null) continue;
        out[id] = st.absolutePoints.filter(function (p) { return p != null; })
          .map(function (p) { return [p.x / s - t.x, p.y / s - t.y]; });
      }
      return { routes: out };
    },
    modules: function (m) {
      var sb = ui.sidebar, old = sb.palettes[MODULES], open = true;
      if (old != null) {
        // [title, content]: keep it collapsed if the user collapsed it.
        open = old[1].firstChild == null || old[1].firstChild.style.display != 'none';
        // Sidebar.removePalette fails in v32.8.3 (it looks for the elements in the wrong container).
        old.forEach(function (n) { sb.unobserveElements(n); n.remove(); });
        delete sb.palettes[MODULES];
      }
      if (!m.entries.length) return { count: 0 };
      sb.addPalette(MODULES, m.title, open, function (content) {
        m.entries.forEach(function (e) {
          content.appendChild(sb.createVertexTemplateFromCells(ui.stringToCells(e.xml), e.w, e.h, e.title, true));
        });
      }, true);  // true: build the items now (draw.io otherwise defers palettes that are out of view)
      var added = sb.palettes[MODULES];
      var above = Array.prototype.filter.call(sb.container.querySelectorAll('.geTitle'),
        function (t) { return t.textContent.indexOf(m.below) >= 0; })[0];
      if (above != null) {
        var after = above.nextElementSibling;
        added.forEach(function (n) { after.parentNode.insertBefore(n, after.nextSibling); after = n; });
      }
      return { count: m.entries.length };
    }
  };

  window.addEventListener('message', function (e) {
    if (e.source !== window.parent || e.origin !== origin) return;
    var m = e.data;
    if (m == null || typeof m !== 'object' || m.rtl == null || typeof m.rtl.op !== 'string') return;
    var reply = { id: m.rtl.id };
    try {
      if (!Object.prototype.hasOwnProperty.call(ops, m.rtl.op)) throw new Error('Unknown op ' + m.rtl.op);
      reply.ok = true; reply.result = ops[m.rtl.op](m.rtl);
    } catch (err) {
      reply.ok = false; reply.error = err && err.message || String(err);
    }
    window.parent.postMessage({ rtl: reply }, origin);
  });
  window.parent.postMessage({ rtl: { event: 'ready', version: VERSION } }, origin);
});
