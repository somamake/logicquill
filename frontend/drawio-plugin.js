/*
 * LogicQuill bridge plugin. Runs inside the draw.io frame; injected by app.js (draw.io is served
 * from the same origin, server.py --drawio DIR). The tool does not work without it.
 *
 * Purpose: apply a server-side XML transform (insert component, update symbols) as ONE
 * undoable draw.io edit, without reloading the document. Earlier undo history, current page,
 * zoom and scroll are kept.
 *
 * Protocol (structured-clone objects, never strings, so draw.io's JSON embed handler ignores them):
 *   parent -> frame  {rtl:{id, op:'getXml'}}                       -> {xml}
 *   parent -> frame  {rtl:{id, op:'apply', base, next, merge, addPages}} -> {changed, xml, pageId, merged, edit}
 *   parent -> frame  {rtl:{id, op:'applied', edit}}                -> {applied}
 *   parent -> frame  {rtl:{id, op:'revert', edit, steps, force}}   -> {changed, xml, edited}
 *   parent -> frame  {rtl:{id, op:'highlight', ids}}               -> {count}
 *   parent -> frame  {rtl:{id, op:'routes', page, select}}         -> {routes: {wireId: [[x,y],...]} | null}
 *   parent -> frame  {rtl:{id, op:'palette', key, title, below, entries}} -> {count}
 *   frame  -> parent {rtl:{event:'ready', version}}
 *   frame  -> parent {rtl:{event:'selection', page, index, ids}} (after each change of the selection)
 *   frame  -> parent {rtl:{id, ok:true, result}} | {rtl:{id, ok:false, error}}
 *
 * 'apply' computes draw.io's own page diff between base (the document the server read) and next
 * (the server result), i.e. exactly the server's change, and applies it to the live document with
 * DrawioFile.patch(..., undoable=true). Edits made by the user after 'base' are therefore kept.
 * With merge:true the change is appended to the undo step of the previous 'apply' (used for the
 * junction-dot pass of 図面を整える, which needs the wires as draw.io routes them after the edit).
 *
 * With addPages:true the server may also have added pages. They are inserted complete and without being shown, in the
 * same undo step (draw.io's own patch leaves the contents of such pages behind on undo).
 *
 * 'revert' takes back the 'apply' that returned `edit`: with draw.io's undo if it is the latest step, else (the user
 * went on editing) by applying the server's changes `steps` ([{base, next}, ...]) backwards as a new undo step, so
 * that the user's edits stay. Pages that were added are removed; if the user has edited one of them, nothing is done
 * and their names are returned in `edited`, unless force is true. Nothing is done if the user has already undone it ('applied' tells).
 *
 * 'selection' gives the id of the displayed page and the ids of the cells selected there, for 'this one' in a request
 * to an AI. It is not stored in the document.
 *
 * 'highlight' frames cells on the displayed page and scrolls to them; the document does not change. ids [] clears.
 *
 * 'routes' returns the wire paths draw.io actually drew (model coordinates) for the page with the given
 * index; draw.io only routes the displayed page, so with select:false another page gives null.
 *
 * 'palette' shows entries ({xml, w, h, title}) as a palette right below the palette named `below`,
 * replacing the one shown before under this key; no entries: no palette. Items behave like draw.io's own.
 *
 * DrawioFile.patch (used for realtime collaboration) and the Sidebar functions are draw.io-internal;
 * verified with v32.8.3 by tests/browser/undo.test.mjs.
 */
Draw.loadPlugin(function (ui) {
  if (window.__rtlPlaygroundBridge) return;
  window.__rtlPlaygroundBridge = true;
  // VERSION: raise it with each change of this file, together with PLUGIN in app.js, which refuses another one.
  var VERSION = 7, origin = window.location.origin, lastEdit = null;
  var edits = {}, editId = 0, marks = [];  // undo steps of 'apply' by number; frames of 'highlight'

  // Same serialization draw.io embed mode uses for 'autosave' / 'save' events.
  function fileXml() {
    return (urlParams.pages != '0' || (ui.pages != null && ui.pages.length > 1))
      ? ui.getFileData(true) : mxUtils.getXml(ui.editor.getGraphXml());
  }

  // The user took this 'apply' back with Undo (and has not redone it).
  function undone(id) {
    var um = ui.editor.undoManager;
    return edits[id] != null && um.history.indexOf(edits[id]) >= um.indexOfNextAdd;
  }

  // Insert complete pages at the end, or remove pages, as one undo step and without showing them.
  function changePages(pages, insert) {
    var model = ui.editor.graph.model;
    model.beginUpdate();
    try {
      pages.forEach(function (p) { model.execute(new ChangePage(ui, p, ui.currentPage, insert ? ui.pages.length : null, true)); });
    } finally { model.endUpdate(); }
  }
  function cellsOnly(patch) { var p = {}; p[EditorUi.DIFF_UPDATE] = patch[EditorUi.DIFF_UPDATE]; return p; }
  // The undo steps from index `at` on become one.
  function fold(at) {
    var um = ui.editor.undoManager;
    while (um.indexOfNextAdd > at + 1) {
      um.history[at].changes = um.history[at].changes.concat(um.history[at + 1].changes);
      um.history.splice(at + 1, 1); um.indexOfNextAdd--;
    }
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
      var added = (patch[EditorUi.DIFF_INSERT] || []).map(function (p) { return p.id; });
      if (patch[EditorUi.DIFF_REMOVE] != null || (added.length && !m.addPages))
        throw new Error('Adding, removing or reordering pages is not supported');
      var pages = Object.keys(patch[EditorUi.DIFF_UPDATE] || {});
      if (pages.length != 1 && !(added.length && !pages.length)) throw new Error('A transform must change exactly one page');
      var target = pages.length ? ui.getPageById(pages[0]) : ui.currentPage;
      if (target == null) throw new Error('Target page not found');
      if (graph.isEditing()) graph.stopEditing(false);
      // Show the page being changed. Like a user clicking the page tab, draw.io records the
      // page switch as its own undo step; the transform below is a separate single step.
      if (target != ui.currentPage) ui.selectPage(target);
      var um = ui.editor.undoManager, before = um.indexOfNextAdd, merged = false;
      if (added.length) {
        changePages(ui.getPagesForXml(m.next).filter(function (p) { return added.indexOf(p.getId()) >= 0; }), true);
        if (pages.length) { file.patch([cellsOnly(patch)], null, true); fold(before); }
      } else file.patch([patch], null, true);
      if (m.merge && um.indexOfNextAdd == before + 1 && before > 0 && um.history[before - 1] === lastEdit) {
        // Fold this change into the previous step: one undo/redo covers both.
        lastEdit.changes = lastEdit.changes.concat(um.history[before].changes);
        um.history.splice(before, 1); um.indexOfNextAdd = before; merged = true;
      } else if (um.indexOfNextAdd == before + 1) {
        lastEdit = um.history[before]; edits[++editId] = lastEdit; delete edits[editId - 20];
      }
      return { changed: true, xml: fileXml(), pageId: pages[0] || null, merged: merged, edit: editId };
    },
    applied: function (m) { return { applied: !undone(m.edit) }; },
    revert: function (m) {
      var file = ui.getCurrentFile(), graph = ui.editor.graph, um = ui.editor.undoManager;
      if (file == null) throw new Error('No diagram loaded');
      if (graph.isEditing()) graph.stopEditing(false);
      if (undone(m.edit)) return { changed: false, xml: fileXml() };
      if (um.indexOfNextAdd > 0 && edits[m.edit] != null && um.history[um.indexOfNextAdd - 1] === edits[m.edit]) ui.undo();
      else {
        var patches = m.steps.slice().reverse().map(function (s) {
          return ui.diffPages(ui.getPagesForXml(s.next), ui.getPagesForXml(s.base));
        });
        var gone = [], ids = [], edited = [];
        patches.forEach(function (p, k) {
          ids = ids.concat(Object.keys(p[EditorUi.DIFF_UPDATE] || {}));
          (p[EditorUi.DIFF_REMOVE] || []).forEach(function (id) {
            var live = ui.getPageById(id);
            if (live == null) return;
            gone.push(live);
            var made = ui.getPagesForXml(m.steps[m.steps.length - 1 - k].next).filter(function (q) { return q.getId() == id; });
            if (((ui.diffPages(made, [live])[EditorUi.DIFF_UPDATE] || {})[id] || {}).cells != null) edited.push(live.getName());
          });
        });
        if (edited.length && !m.force) return { changed: false, xml: fileXml(), edited: edited };
        var stay = ui.pages.filter(function (p) { return gone.indexOf(p) < 0; });
        var target = ids.length ? ui.getPageById(ids[0]) : gone.indexOf(ui.currentPage) < 0 ? ui.currentPage : stay[0];
        if (target == null) throw new Error('Target page not found');
        if (target != ui.currentPage) ui.selectPage(target);
        var before = um.indexOfNextAdd;
        patches = patches.filter(function (p) { return p[EditorUi.DIFF_UPDATE] != null; });
        if (patches.length) file.patch(gone.length ? patches.map(cellsOnly) : patches, null, true);
        if (gone.length) { changePages(gone, false); fold(before); }
      }
      return { changed: true, xml: fileXml() };
    },
    highlight: function (m) {
      var graph = ui.editor.graph, box = null;
      marks.forEach(function (h) { h.destroy(); }); marks = [];
      m.ids.forEach(function (id) {
        var cell = graph.model.getCell(id), state = cell && graph.view.getState(cell);
        if (state == null) return;
        var h = new mxCellHighlight(graph, '#e8890c', 3); h.highlight(state); marks.push(h);
        var b = graph.getBoundingBox([cell]);
        if (b != null) { if (box == null) box = b; else box.add(b); }
      });
      if (box != null) {
        var t = graph.view.translate;  // as graph.scrollCellToVisible does
        graph.scrollRectToVisible(new mxRectangle(box.x - t.x, box.y - t.y, box.width, box.height));
      }
      return { count: marks.length };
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
    palette: function (m) {
      var sb = ui.sidebar, old = sb.palettes[m.key], open = true;
      if (old != null) {
        // [title, content]: keep it collapsed if the user collapsed it.
        open = old[1].firstChild == null || old[1].firstChild.style.display != 'none';
        // Sidebar.removePalette fails in v32.8.3 (it looks for the elements in the wrong container).
        old.forEach(function (n) { sb.unobserveElements(n); n.remove(); });
        delete sb.palettes[m.key];
      }
      if (!m.entries.length) return { count: 0 };
      sb.addPalette(m.key, m.title, open, function (content) {
        m.entries.forEach(function (e) {
          content.appendChild(sb.createVertexTemplateFromCells(ui.stringToCells(e.xml), e.w, e.h, e.title, true));
        });
      }, true);  // true: build the items now (draw.io otherwise defers palettes that are out of view)
      var added = sb.palettes[m.key];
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
  ui.editor.graph.getSelectionModel().addListener(mxEvent.CHANGE, function () {
    window.parent.postMessage({ rtl: { event: 'selection', page: ui.currentPage ? ui.currentPage.getId() : null,
      index: ui.pages ? ui.pages.indexOf(ui.currentPage) : 0,
      ids: ui.editor.graph.getSelectionCells().map(function (c) { return c.id; }) } }, origin);
  });
  window.parent.postMessage({ rtl: { event: 'ready', version: VERSION } }, origin);
});
