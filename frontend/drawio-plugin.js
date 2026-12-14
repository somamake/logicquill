/*
 * RTL Playground bridge plugin. Runs inside the draw.io frame; injected by app.js only when
 * draw.io is served from the same origin (server.py --drawio DIR). Hosted draw.io blocks
 * custom plugins, so app.js falls back to the official "merge" embed action there.
 *
 * Purpose: apply a server-side XML transform (insert component, update symbols) as ONE
 * undoable draw.io edit, without reloading the document. Earlier undo history, current page,
 * zoom and scroll are kept.
 *
 * Protocol (structured-clone objects, never strings, so draw.io's JSON embed handler ignores them):
 *   parent -> frame  {rtl:{id, op:'getXml'}}                       -> {xml}
 *   parent -> frame  {rtl:{id, op:'apply', base, next}}            -> {changed, xml, pageId}
 *   frame  -> parent {rtl:{event:'ready', version}}
 *   frame  -> parent {rtl:{id, ok:true, result}} | {rtl:{id, ok:false, error}}
 *
 * 'apply' computes draw.io's own page diff between base (the document the server read) and next
 * (the server result), i.e. exactly the server's change, and applies it to the live document with
 * DrawioFile.patch(..., undoable=true). Edits made by the user after 'base' are therefore kept.
 * DrawioFile.patch is draw.io-internal (used for realtime collaboration); verified with v32.8.3
 * by tests/browser/undo.test.mjs.
 */
Draw.loadPlugin(function (ui) {
  if (window.__rtlPlaygroundBridge) return;
  window.__rtlPlaygroundBridge = true;
  var VERSION = 1, origin = window.location.origin;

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
      file.patch([patch], null, true);
      return { changed: true, xml: fileXml(), pageId: pages[0] };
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
