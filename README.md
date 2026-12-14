# RTL Playground v0.7.0 — draw.io Embed prototype

Python 3.9+ / browser. `sudo apt install iverilog` (simulation only), then `python3 server.py`, open http://127.0.0.1:8765. Default editor is hosted at https://embed.diagrams.net/ and requires internet. Do not use confidential circuits with this default. For a separately installed local draw.io web server, pass `?editor=http%3A%2F%2Flocalhost%3A8080%2F` (local deployment and offline behavior not tested).

Sample loads automatically. Resize blocks, move wire waypoints, use native undo/redo. Download RTL library XML and open it via draw.io's Open Library menu (menu availability in embed mode untested; ordinary draw.io can be used to edit and reimport). Connect output pin circles to input pin circles, not block bodies. Save downloads the latest autosave XML unchanged, preserving layout. Check converts XML to IR and validates; RTL generates top.sv; Run invokes Icarus and displays VCD events. Source RTL lives in components/. No verified component claims. Explicit clock/reset wiring required. Simulation is manual; no Verilator yet.

XML is canonical; geometry is not used for connectivity. New edges are recognized by endpoint IDs. Fanout from the same source is grouped. Copied instances get unique IR names but visible labels are not automatically renamed. Top IO duplicates are rejected by validation. Only single-page diagrams, direct output-to-input wires, and known component metadata are supported; edge-to-edge junctions, arbitrary hierarchy, slice connections, and GUI parameter editing are not implemented. Existing v0.4 XML can be imported, but old pin geometry is retained. Generic decorative edges between non-RTL objects are ignored. Native editor and library interaction have not been browser-tested. Do not assume arbitrary draw.io diagrams are RTL-compatible.

Tests: `python3 -m unittest discover -s tests -v`. JavaScript syntax: `node --check frontend/app.js`. No draw.io source is bundled. Hosted editor is a third-party service; for offline deployment obtain draw.io separately and review license/network configuration. API: https://www.drawio.com/docs/reference/embed-mode/.

## v0.6: Symbol editor
Select an existing RTL component, click 部品形状編集, modify the body style/size in draw.io, wait for autosave, then click 形状登録. 回路に戻る restores the previous circuit. The server stores `components/<module>/symbol.xml`. Download the library again to use the new shape; existing placed instances are unchanged. Preserve original pin objects and their metadata; no wires or unrelated top-level decorations are accepted. Nested decorative cells are supported. MUX uses a trapezoid style; counter, comparator and DFF remain rectangular with distinct labels. Generic fallback is rectangular, with height based on port count. No RTL parsing or arbitrary new module registration yet. Browser integration and actual shape rendering are untested. Local editor option is inherited, not bundled or offline-verified. Autosave synchronization is asynchronous; wait for the sync status before registration or switching views.

## v0.6.1
- Select RTL target page in the outer toolbar (defaults to RTL or first page). Other pages are preserved; no hierarchy yet.
- Select a module and press 部品追加 to insert into the selected page with unique name. (v0.6.1 reloaded XML and reset undo history; superseded by v0.6.2.) Native custom palette auto-registration is not implemented; XML library download remains available.
- Edit Data supports rtl_instance, rtl_module, param_NAME (integer), symbol_sync and symbol_version. Legacy rtl_data remains fallback. Parameters not explicitly present can be added manually. Copy names are normalized in IR, not automatically rewritten on canvas.
- 外観更新 updates custom symbols on the selected page except locked instances, preserving IDs, size and wire geometry. Manual only in GUI; auto mode is not wired. Generated decorations are replaced; arbitrary user decorations are not migrated. IR equality is checked before returning XML.
- Run Icarus displays waveforms and keeps VCD in browser memory; VCD保存 explicitly downloads it. RTL生成 similarly previews, RTL保存 downloads. Temporary simulator files are cleaned by the backend.
- Browser integration and actual Icarus execution not tested in this environment. Wait for autosave before actions. Reload-based edits may reset undo and active page (v0.6.1 only; see v0.6.2).

## v0.6.2: Undo-preserving edits
部品追加 and 外観更新 no longer reload the document.

- **Undo mode (recommended):** obtain the draw.io webapp separately (e.g. unzip `draw.war` from https://github.com/jgraph/drawio/releases; tested with v32.8.3) and run `python3 server.py --drawio /path/to/drawio` (or set `RTL_DRAWIO_DIR`). draw.io is then served same-origin at `/drawio/`, and `frontend/drawio-plugin.js` is injected into it. Each edit is applied as draw.io's own page diff (server result vs. the document the server read) via `DrawioFile.patch(..., undoable=true)`: earlier undo history is kept, the edit is one undo/redo step, page/zoom/scroll and other pages are kept. Edits that change nothing add no undo step. If the RTL target page is not displayed, draw.io switches to it first; like clicking a page tab, that switch is its own undo step. The header shows `Undo対応 (RTL plugin)`.
- **Compatibility mode:** with hosted embed.diagrams.net or any cross-origin `?editor=` URL, custom plugins cannot be loaded (hosted draw.io blocks them). Edits use the official `merge` embed action: earlier undo history, page, zoom and scroll are kept, but draw.io does not record the merged change itself as undoable. The header shows `互換モード`.
- After applying, the logical IR (coordinates excluded) of the live document is compared with the server result; a mismatch is reported in the status bar.
- `DrawioFile.patch` is a draw.io internal API (used by its realtime collaboration). Re-run the browser test after changing the draw.io version.
- Still reload-based: opening files, サンプル, and the symbol editor (部品形状編集 / 回路に戻る).
- Run Icarus does not download the VCD; VCD保存 does (browser-tested).

Tests:
- `python3 -m unittest discover -s tests -v` includes a real Icarus integration test (skipped without iverilog) and same-origin draw.io serving tests.
- Browser acceptance test (Playwright, Chromium): `npm install --prefix tests/browser && npx --prefix tests/browser playwright install chromium`, then `RTL_DRAWIO_DIR=/path/to/drawio node tests/browser/undo.test.mjs` (also run by unittest when `RTL_DRAWIO_DIR` is set). It covers insert/sync undo/redo, history retention, geometry/waypoints/port IDs, IR equality, other pages, view state, no VCD auto-download, and compatibility mode.
- Not tested: hosted embed.diagrams.net in a browser (it returns 403 to headless Chromium; its merge/patch code was checked by source only); concurrent user edits during a server round trip; Verilator.

## v0.7.0: Implicit clock/reset and clock domains
Principle: everything a designer needs to read is stored in the .drawio file and renders the same in plain draw.io (no view-only overlays). The tool never rewrites colors on its own; it writes them only on explicit commands.

- **Clock pins are triangles** (IEC 60617 dynamic input), pointing into the block. Built-in symbol version is now `builtin-2`: 外観更新 migrates existing diagrams (undoable). Registering a custom symbol whose clock pin is not `shape=triangle` returns a warning.
- **Implicit clock/reset:** an instance clock/reset pin that no wire drives connects to the top input port with `rtl_role=clock` / `rtl_role=reset`. Instance attributes `rtl_clock` / `rtl_reset` (Edit Data): `auto` (default; requires exactly one such port), a port name, or `none` (no implicit connection). Explicit wires always win (ripple counters wire the stage clock explicitly). Reset polarity (`rtl_active` on the port, `active` in component.json, else inferred from a `_n` suffix) must match. Resolution happens in the IR layer (`core.ir.resolve`); RTL generation and simulation use the resolved, fully explicit IR (`net.implicit` lists the implicit sinks).
- **Domain labels in the file:** each implicitly connected clock/reset pin gets a small label cell (`rtl_kind=domain_tag`) naming its source port, so plain draw.io shows where it is connected.
- **Clock domains** (`core.clocks`): a clock pin's domain is its net driver: a top port (primary) or an instance output (derived, e.g. a ripple stage; components are not looked into).
- **クロック色分け:** paints clock pins, clock wires and clock ports by domain (Okabe-Ito palette; `rtl_domain_color` on a clock port overrides) and updates domain labels, as one undoable edit. Cells with `rtl_color=manual` are never touched. Inserted parts are placed already painted/labelled. Check reports stale colors/labels and derived clocks as warnings.
- **Simulation defaults:** the clock is the `rtl_role=clock` port; reset ports without a pattern are asserted for the first cycle.
- New component `inv` (not verified) and example `ripple` (select it next to サンプル). The demo now uses implicit clock/reset.
- Known limits: draw.io's orthogonal routing does not avoid blocks (e.g. the ripple example's feedback wire passes through the inverter body); top ports still cannot be added from the GUI (copy an existing port and edit `rtl_data`); `inv` and other components have no unit-test evidence yet.
