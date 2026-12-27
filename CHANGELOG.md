# Changelog

Development notes of each version, newest first. A section describes the state at that version; later ones may supersede it. For current usage see the [user guide](docs/usage-ja.md) (Japanese).

## v1.19.0: Windows without WSL
- **LogicQuill runs on Windows without WSL**: `install.bat` and `start.bat` instead of the `.sh` scripts, Python 3.9 or later and Icarus Verilog from winget; see 「Windows（WSL なし）」 in the [user guide](docs/usage-ja.md). Tried on Windows 11 (24H2): the unit tests and the browser test (Playwright's Chromium), the download of draw.io and the start; CI runs the unit tests on Windows. Not yet tried: Edge or another everyday browser, an AI working on Windows, Windows 10. Linux, macOS and WSL work as before. The stages below are the notes of the work; a "not yet" in one is done by a later one.
- **Windows without WSL, stage 1** ([decision sheet](docs/windows-decisions.md)). Every file is read and written as UTF-8: Japanese Windows reads cp932 by default, and a drawing with Japanese text could not be opened (211 of 320 unit tests failed on Windows Python 3.9 for this reason). `logicquill.py` and `server.py` read and write UTF-8 on stdin, stdout and stderr, also when piped to an AI. The browser gets paths separated by `/` also on Windows (`C:/Users/…`), as `frontend/app.js` expects. Icarus messages lose the folder path also with `\`. `.gitattributes` keeps text files LF on checkout, `.bat` and `.cmd` CRLF. Not yet: starting on Windows (`start.sh`, `install.sh` and `--command` are for Linux and macOS), Icarus on Windows, the browser test on Windows.
- **Windows without WSL, stage 2: `start.bat` and `install.bat`.** They find Python 3.9 or later (`py -3`, else `python`) and run `server.py --open` and `install.py`; without Python, `install.bat` tells how to install it with winget. `install.bat --command` makes `logicquill.cmd` in `%USERPROFILE%\.local\bin` instead of a link, which runs `logicquill.py` with the same Python and replaces only a file that LogicQuill made; PATH is not changed, the person is told how to add the folder. On Windows the messages name `start.bat` and `install.bat`, and `logicquill.py guide` heads the guide with a call in double quotes, which cmd, PowerShell and Git Bash all take. Tested on Windows Python 3.9: the .bat files run, serve and stop, `logicquill.cmd guide` and `status`. Not yet tried on Windows: the real download of draw.io, draw.io in a Windows browser, Icarus.
- **Windows without WSL, stage 3: Icarus Verilog.** Tried with `winget install Icarus.Verilog` (Icarus 12 of bleyer.org): it goes to `C:\iverilog\bin` and is not added to PATH. `install.bat` says so: how to install it, and to add that folder to the user's Path; LogicQuill does not look there by itself. With it, all unit tests pass on Windows Python 3.9, none skipped for want of Icarus.
- Fix: data files of a project part (such as a `.hex` read with `$readmemh`) are copied into the simulation folder instead of linked. On Windows the link could not be made, so such a part could not be simulated; and a part that wrote its file changed it in the part's folder.
- **The browser test passes on Windows** (Windows node, Python 3.9, Icarus 12, Playwright's Chromium): all 262 checks, the same as on Linux. The test calls `python` on Windows (or `PYTHON`), compares paths with `/` and waits for the server to stop before it removes its folder. Found on the way: the parts folder told to the AI (`status`) and the folder of the parts list still had `\` on Windows; now `/` as for files. A name such as `a:b` typed in the file dialog is refused for its character on Windows too, not as "not an absolute path".
- **Windows without WSL, stage 4: CI and the user guide.** GitHub Actions runs the unit tests on Windows too (Python 3.9 and 3.13, with Icarus 12 from the installer that winget uses, checked against its checksum; the job fails if Icarus is not on PATH). The user guide has a section 「Windows（WSL なし）」 and README the commands; `AGENTS.md` names `py -3 logicquill.py` and `start.bat`.
- Fix: on Windows `install.bat` could not download draw.io (`CERTIFICATE_VERIFY_FAILED`): Python sees only the root certificates that Windows has fetched already, and the root of GitHub's download site was not among them. When this is the error on Windows, `install.py` downloads with `curl.exe` of Windows instead; the checksum is checked as before. Tried on Windows 11: draw.io was installed and `start.bat` served it.
- Tests: `tests/test_windows.py` (no file access without an encoding, UTF-8 output and input of the command, paths for the browser, LF). Tests that need symbolic links, Linux file permissions or `sh` are skipped where these are missing (the link of `--command` is tested on Linux and macOS only, and a link to a folder is made as one, so that they also pass on Windows CI, where links can be made); the proposal test of the idea wires no longer fails without Icarus. On Windows Python 3.9, without Icarus: all 459 pass, 70 skipped.

## v1.18.0: Ideas beside the circuit, and a design specification as a sample
- **Text typed on a transition arrow by double-clicking it is read.** draw.io puts such text into a child cell of the arrow (an `edgeLabel`, with HTML), not into the arrow; LogicQuill read only the arrow's own text, so the condition was lost without a warning (a transition without a condition is valid). Now the child text is read after the arrow's own text, as plain characters, for Check, RTL, simulation and the AI. `set_text` of an arrow writes into the arrow and removes such child text. Tests: `tests/test_fsm_typed_label.py`, browser test (double click on an arrow, typing).
- **A wire from a pin to a plain box no longer stops the page** ([decision sheet](docs/sketch-wire-decisions.md)). A wire that does not join two pins or ports is an idea, not circuit: it stays in the drawing as drawn, Check names it in Japanese by what it joins (`回路に入れていない線: u_dffe.q → 「8bitシフトレジスタを追加する」`), and Check, RTL, simulation, 図面を整える and proposals work on the circuit without it. Before, all of them stopped with "Wire must connect two RTL ports: 〈cell id〉"; only `read` worked (since v1.7.0). Removing a part also removes the lines at its pins, as draw.io does.
- **New part `counter_clr`** (パレット: Counter（クリア付き）): the counter with a synchronous clear. `clr` has priority over `en`; `MAX` as for `counter`. No terminal count output: the last value is found with EQ. `counter` is unchanged, so that drawn counters keep their pins. Unit-tested on Icarus in the same five configurations as `counter`, with random `clr`.
- **Sample `uart_tx`: a whole design specification in one file.** Specification, block diagram with links to the pages, the circuit of a UART transmitter in five modules (parts, buses, an expression and a function box, a state machine with a frame and a default box, a synchroniser), three timing charts and a page on what is checked. Each circuit page has its own scenario with expected values.
- A sample can bring a scenario for each page: `examples/scenarios/<name>/<page id>.json`.
- Cells of a table in a label are told to the AI with a space between them.
- Parts of a timing chart are 20 high instead of 24, so that the lines of High, Low and values lie on draw.io's grid at the top and at the bottom. 図面を整える changes charts drawn with the parts of v1.16.0 and v1.17.0; a row that the AI adds is as high as the row above it (`tests/test_wave_height.py`).
- Tests: `tests/test_sample_uart.py` compares the circuit (scenarios, random input), the port table and the charts with the specification written down independently; browser test runs every page's scenario.

## v1.17.0: The AI draws timing charts
- **New operations for proposals on a chart page**: `set_wave` (a value, or a clock of a given period, over an interval of one signal; adds the row if there is none) and `add_arrow` (from signal and position to signal and position, with a text; `both` for a span). `rename` and `remove` take a signal, `remove` and `set_text` an arrow (`"req@2 -> busy@3"`), also one that the person has drawn. A new chart is a new page with `grid`; its name need not be an identifier.
- Only the parts in the interval change: they are cut, lengthened or replaced, everything else in the file stays as it was (compared cell by cell). An arrow fixed to a change of level goes along when the change moves. A clock is drawn as High and Low; its period is not kept anywhere.
- Arrows are plain draw.io arrows. A span lies in the gap below its row, or below the chart if the gap is taken; texts go beside the line where there is room.
- As for circuits, the operations are carried out on the rows as well and compared with the drawing read back. No simulation and no scenario for a chart; the bar says what Check found.
- Arrow ends fixed to a wave are told by position: an arrow to the end of `busy` is now `busy@8`, not `busy@3` (the start of that part). Labels that draw.io shows as plain characters (`html=0`) are read as such (`a<b`).
- Fix (v1.16.0): after 図面を整える on a chart the page showed an error although the chart had been tidied, because the applied edit was compared as a circuit.
- Not yet: reading waves drawn as plain lines. Lines that are not connected cannot be changed by operations.
- Tests: `tests/test_v1170.py` (with random changes against the plain meaning of the intervals), browser test (a proposal on the sample shown, declined, accepted, undone, redone; a new chart with a clock that stops).

## v1.16.0: Timing charts are read
- **A page can be a timing chart**: a design document, drawn before there is a circuit. The palette part タイミングチャート (a box: `timing`, `grid = 1 cycle`) makes the page one; 信号名 starts a row, High, Low, 値 and 未規定 (left open by the design) say what the signal does, as wide as they last (40 px = one grid unit). Arrows, spans, break marks and notes are plain draw.io shapes.
- Check reads the chart and shows what it read, row by row, next to the drawing. Errors: parts that overlap, a gap in a row, a wave without a name, two rows of one name, an empty value, a box that cannot be read, circuit parts on the page. Warnings: rows that start later or end earlier than the others, a name without a wave.
- The AI gets the chart as `timing` (`[position, value]` pairs per signal, `null` = left open) and the rest as `sketch`; arrows and notes name the parts they touch (`req@2`), and lines that touch nothing come with their points. Selected parts are told as `waves`.
- A chart is not a module: it is not offered for placing, RTL and simulation say so. 図面を整える gives a High its vertical lines only where the level changes, so that a row can begin or end High (an active-low reset).
- First step of `docs/timing-chart-decisions.md` (with the survey of drawing styles in `docs/timing-chart-survey.md`). Not yet: reading waves drawn as plain lines, and operations of the AI on charts.
- Tests: `tests/test_v1160.py`, browser test (sample opened, read, selected, edited, undone, parts placed from the palette).

## v1.15.0: The AI draws state machines and boxes
- **New operations for proposals**: `add_state` (name, outputs, initial), `add_transition` (from a state or a frame), `add_frame` (around the states named), `set_initial`, `set_text` (outputs of a state, the label of an arrow `"A -> B"` / `"A -> B #2"`, the default box, an expression box, a function box), `add_expr`, `add_function`; `remove` and `rename` take states, frames and arrows too. A state machine is proposed as a new page.
- No coordinates: new states go right of the others, level with the first; an arrow beside one already there, or one that would cross a state, bows around; a loop goes over its state; a frame goes around exactly the states named, else the proposal fails and asks for the states to be moved. Nothing that is there moves.
- As for circuits, `edit.py` carries the operations out on the IR as well and compares the drawing read back: the state machine, the functions and the texts of expression boxes included. Changing an expression box does not drop a wired pin (disconnect first).
- **Scenarios may expect states by name**: `"expect": {"state": ["IDLE", "RUN", null]}`; a mismatch is reported by name. `sim` gives the row `state` by name.
- A frame named like a state is an error (operations name both).
- Showing a proposal for a page it adds takes two undo steps: the proposal and the switch to its page (as since v1.5.0; draw.io records a page switch).
- Limits: no positions from the AI; the sketch shapes are not removed by operations.
- Tests: `tests/test_v1150.py`, browser test (a state machine proposed on a new page with a scenario of states, accepted, read back, undone).

## v1.14.0: Frames, and arrows that cannot hold at once
- **A frame** (palette 枠, a rounded rectangle named by its first line) around states: an arrow from the frame leaves from any state in it. Frame arrows come before the arrows of the states, the outer frame first; only the arrow taken gives its outputs. A state is in a frame when its centre is (groups too); frames are nested by drawing one inside another.
- RTL: the arrows of one state or frame are an `if / else if` chain; with frames, one chain `outer frame -> inner frame -> case of the states` after the case of the Moore outputs.
- **Check tries, on Icarus, every combination of the inputs that the conditions depend on**, in each state the arrows leave, and reports two arrows of one state or one frame that can be taken at once, with an example (`e.g. with done = 1, abort = 1`). Simulation refuses such a design. Up to 131072 cases per group of arrows (states x combinations; one state suffices when the conditions read no output); beyond that a warning says it was not checked.
- Check also: a frame without states, frames that overlap without one inside the other, an arrow that ends on a frame, two frames of one name; a warning for a frame arrow without a condition.
- Decision recorded in `docs/fsm-function-decisions.md`: a transition that is not taken because a frame wins gives no outputs (the sheet had listed the frame's outputs after the state's).
- The AI reads frames (`state_machine.frames`).
- Tests: `tests/test_v1140.py` (Icarus: priority of outer frame, inner frame and state, overlaps of states, frames and conditions that read outputs, the limit), browser test (frames drawn and read, the overlap shown by Check).

## v1.13.0: State machines
- **A page drawn as a state diagram is one module.** Palette 状態 (an ellipse: the first line is the state's name, the other lines its outputs while in it), 初期状態 (a black dot with an arrow to the state reset enters), 既定値（default） (outputs before anything else). An arrow from state to state carries `condition / outputs`; the outputs hold only while the condition does (Mealy). Expressions are Verilog, as in expression boxes; the page's functions may be called.
- Outputs are worked out in the order written: 0, the default box, the state, the transition that holds; a later one wins, and an output may read another one (a warning if it is read before it is written).
- RTL: a `case` statement with the state names as `localparam`s, binary codes in the order the states were drawn, registers `state` / `state_next`, the reset of the page's reset port. Check compiles it on Icarus.
- Check: one clock and one reset port, no parts on the page, names of states, one initial state, unknown names and functions, `=` in a condition, writing an input, an unconditional arrow beside others, arrows that do not go from state to state; warnings for an output read before it is written and for a state that cannot be reached. A loop through a Mealy output is a combinational loop.
- 図面を整える gives the arrows of a state diagram their arrowheads (Check lists them under 要整理).
- The waveform shows `state` by name, right below the ports (`u_ctl.state` inside a module). The AI reads the diagram as `state_machine`, and the state by name in `sim`.
- Limits: overlapping conditions are not checked yet (the arrow drawn later wins); no transitions from a frame yet; codes follow the drawing order and are not stored; the AI cannot change a state machine; scenarios cannot expect a state.
- Tests: `tests/test_v1130.py` (Icarus: Moore and Mealy outputs, order of outputs, functions, as a module), browser test (drawing, arrowheads, AI read, waveform names, palette).

## v1.12.0: Expression boxes and function boxes
- **An expression box** (palette 式) holds Verilog assignments: `y = a & b;`, `next[3:0] = hit ? 4'd0 : cnt + 4'd1`. Separated by ';' or a line break (inside parentheses a long expression may go on); `assign` may be written. 外観更新 makes the pins: inputs are the names read, outputs the names assigned; an output is as wide as written (`[N:0]`), an input as wide as its wire. Check asks for 外観更新 when text and pins differ.
- **A function box** (palette 関数) holds Verilog `function ... endfunction` text; the expression boxes of the same page may call those functions.
- In RTL each expression box is a small module of its own (`top__u_expr`, `<page>__<box>` on a module page) with the text unchanged and the functions it calls copied in, so the names in the RTL are the names in the drawing.
- Check compiles boxes and functions on Icarus (with the widths they really get) and reports each wrong line once; a wrong function is reported once, not again for each box that calls it. Errors of the text itself (two assignments to one output, an unknown function, an output that depends on itself) are found without Icarus.
- The AI reads boxes (`"module": "expr"`, `expr`) and functions (`functions`) and may wire the pins of a box; adding or changing boxes is a later step.
- Limits: draw.io does not show spaces at the start of a line (the indent of a function); only combinational logic; functions only on their page.
- Tests: `tests/test_v1120.py`, browser test (placed from the palette, typed text with a line break, 外観更新, read by the AI, undo).

## v1.11.0: Combinational loops are found
- **Check reports a path from an output back to itself that passes no flip-flop** (`Combinational loop: u1.y -> u2.a -> u2.y -> u1.b -> u1.y`), also through pages and inside a page (prefixed with its name). RTL is not written for such a design, so it is not simulated either. Before, nothing found it.
- What passes through a part at once: `comb` in `component.json` (`{"output": ["input", ...]}`), else nothing for a part with a clock input and everything for a part without one; a page module from its own drawing (`core/loops.py`, no draw.io in it).
- Every standard part with a clock was checked on Icarus: its outputs do not move while the clock stands still, whatever its inputs do. No loop in the samples or in the drawings saved so far.
- Limit: latches built from gates (two NANDs) are refused as loops.
- First step of the state machine and function plan (`docs/fsm-function-decisions.md`, section 9).
- Tests: `tests/test_v1110.py`.

## v1.10.0: The AI can work in the folder of the drawing
- **`logicquill.py guide`** prints the guide for an AI, headed by how to call the command from another folder (its full path, or `logicquill`). It needs no server.
- **`./install.sh --command`** makes the command `logicquill` (a link `~/.local/bin/logicquill` to `logicquill.py`) and says if that folder is not on `PATH`. It replaces only a link to a `logicquill.py`, never another file. Without the option nothing is put outside the LogicQuill folder.
- The guide says how to call the command from another folder and to give proposals on stdin there, so no files are left in the person's folders.
- One line in the drawing folder's `AGENTS.md` or `CLAUDE.md` leads an AI there to the guide (`docs/usage-ja.md`, section 9). LogicQuill does not write that file.
- Tests: `tests/test_v1100.py`.

## v1.9.0: Two commands to start, the AI finds its guide
- **`./install.sh`** puts draw.io into `drawio/` in this folder: `draw.war` v32.8.3 is downloaded from GitHub and checked against the checksum of its release, then unpacked (no `unzip` needed); a broken download leaves an existing `drawio/` as it was. `--war FILE` uses a file obtained elsewhere. It checks Python (3.9 or later) and says how to install Icarus Verilog if it is missing (apt, dnf, brew). Nothing is installed outside the folder and sudo is never used.
- **`./start.sh`** starts the server and opens the browser (under WSL the Windows browser, through `wslview` or `explorer.exe`). `server.py` finds `drawio/` by itself (`--drawio` is only needed for another folder), has `--open`/`--no-open`, says so when the port is taken, and stops on Ctrl+C without a traceback.
- **`AGENTS.md` points an AI to `docs/ai-guide.md`** when the person wants to design a circuit, so an agent opened in this folder needs no instructions; the development rules are marked as not applying to that.
- Limits: tried on Linux (WSL2) only; the scripts are written for macOS too.
- Tests: `tests/test_v190.py`. The real download from GitHub was tried by hand: the unpacked files are the same as those of draw.war v32.8.3 used so far.

## v1.8.0: New name, LogicQuill
- The tool is now called **LogicQuill** (before: LogicInk, which another project uses). The GitHub repository is `somamake/logicquill`.
- **The command for an AI is `logicquill.py`** (before: `logicink.py`; no alias is kept), its port variable `LOGICQUILL_PORT` (before: `LOGICINK_PORT`). An AI that was told the old command must be told the new one.
- Drawings, scenarios, parts, the `RTL_...` environment variables and the folder `~/rtl-projects` are the same: they never contained the tool's name.
- Tests: `tests/test_v180.py` (the old name is left only in this history).

## v1.7.1: A note between two things names both
- **`near` of a text is a list**, nearest first: everything it stands beside within 60 draw.io units and at most 20 farther than the nearest one, at most three. Before, a note between two boxes was tied to one of them only.
- Tests: `tests/test_v170.py` (a note between two boxes, a note beside many).

## v1.7.0: An AI reads a drawing from the first sketch on
- **Boxes, arrows and texts that are not circuit are told to the AI** (`sketch` in `logicink.py read`): what is written in them, what points to what, what is drawn around what. Plain draw.io shapes, no notation of our own; also beside and around parts of a circuit. So an idea can be discussed before there is a circuit.
- **An unfinished wire no longer hides the rest from the AI.** A wire that does not connect two pins is listed as an arrow and the circuit is read without it. RTL generation, simulation, Check and proposals are as strict as before.
- What only stands close to something is reported as a guess (`near`, `from_near`, `to_near`).
- The selection names boxes and arrows (`boxes`, `arrows`; before: only a count, `other`).
- Limits: only reading, an AI cannot draw boxes; pictures and freehand lines are not understood.
- Tests: `tests/test_v170.py`, browser test (sketch beside a circuit). All 155 pages of the example diagrams that come with draw.io v32.8.3 were read without an error (tried by hand, not part of the tests).

## v1.6.0: "This one" for an AI, pages above are checked
- **What the person has selected in draw.io is told to the AI** as parts, ports, pins and nets (`selected` in `logicink.py status` and `read`), so a request can say "change this". The same names are shown above the lower panel. The selection is not stored in the drawing, makes no undo step and starts nothing by itself.
- **A proposal that changes a module is checked on the pages that use it**, directly or through other pages. Errors and warnings that were not there before are reported with the name of the page. Before, a changed port could break a page above without notice.
- The plugin reports the selection (plugin version 7).
- **A new version is used at once:** the server tells the browser to ask for changed files each time (`Cache-Control: no-cache`); before, a reload could keep an old plugin. If the plugin has another version than the page, the page says so and stays locked.
- Limits: the pages above are checked, not simulated; text and frames are only counted.
- Tests: `tests/test_v160.py`, browser test (click, several parts and wires, other page, other drawing, document unchanged, changed module).

## v1.5.0: An AI can add pages
- **A proposal may add pages** (`new_pages`: name and operations of each), so a design is split into modules together with the page that uses them, or a module is proposed alone with its own scenario. `try` carries out the same content beforehand; Check covers every new page.
- The browser lists the changes per page. New pages and the change to the existing page are one undo step. 「戻す」 removes the pages again; if the person has edited one of them, it asks first.
- `changes` of `try` and `propose` is now grouped by page (before: one list).
- The AI guide asks to keep to about 25 parts on a page.
- draw.io's own patch leaves the contents of added pages behind on undo, so the plugin inserts complete pages itself (plugin version 6).
- Limits: at most one existing page changes per proposal; at most 10 new pages, 200 operations each; pages cannot be removed, renamed or reordered by a proposal.
- Tests: `tests/test_v150.py`, browser test (add pages, Undo and Redo, take back with and without later edits, an edited new page, a module alone, save and reopen).

## v1.4.0: Files anywhere, a scenario for each page
- **Drawings and scenarios are opened and saved by path.** 「開く」 and 「別名で保存」 show folders; the fixed layout `<projects>/<project>/<drawing>` and the project field are gone. `--projects` is now only the folder where the dialog starts. Own parts are still read from `parts/` next to the drawing.
- **A scenario is a file of its own**, any `.json`, opened and saved in the シナリオ tab. Each page has one: changing 対象ページ changes the scenario. The drawing records the last one of each page as a relative path (`rtl_scenario` on `<diagram>`). 保存 writes the drawing and every changed scenario.
- **The scenario of an AI's proposal is a new, unsaved one**, so the file used before is not overwritten. `logicink.py status` gives the path of the drawing and the folder for own parts (`file`, `parts`; before: `project`), `read`, `check` and `sim --page` use the scenario of that page.
- Only `.drawio` and scenario `.json` files inside the home folder, `--projects` and `--allow DIR` are read or written. Another program's `.json` is neither shown nor overwritten.
- Drawings of earlier versions open as before, with `<drawing>.scenario.json` next to them; addresses with `?project=` still work.
- `core/projects.py` is now `core/files.py`.
- Tests: `tests/test_v140.py`, `tests/test_v102.py` (paths instead of project names), browser test (dialog, scenario per page, one file on two pages, missing file, changed outside, files of v1.3.0).

## v1.3.0: Designing together with an AI
- **An AI proposes, the person decides.** `logicink.py` (guide: `docs/ai-guide.md`) lets an AI read the drawing open in the browser, try a list of operations on a copy (Check and simulation included) and propose it. The browser shows message, changes and findings; 「図面で見る」 puts the proposal into the drawing as one undo step with the changed places framed, 「採用」 keeps it, 「戻す」 takes it back and leaves what was edited meanwhile. A comment goes back to the AI.
- The AI never writes the drawing file. The server keeps the open drawing in memory (`core/live.py`, sent by the browser after each change), so unsaved edits are seen; the operations are carried out on the drawing as it is when the person looks.
- **Operations** (`adapters/edit.py`): add, add_port, set, set_port, replace, rename, connect, disconnect, name_net, remove. Coordinates are not given: new parts are placed beside what drives them, new wires are led around parts, everything else keeps its place. Each result is compared with the same operations on the plain netlist; on a difference nothing is changed.
- 「新規」 starts an empty drawing.
- The tool makes no request to an AI service.
- Limits: one proposal changes one page and cannot add pages.
- Tests: `tests/test_v130.py`, `tests/fuzz_edit.py` (random operation lists on all samples), browser test (command, view, accept, take back with and without later edits, Undo, proposal that no longer fits).

## v1.2.0: Wires led around parts, expected values
- **図面を整える leads wires around parts** (`adapters/routing.py`): a wire that draw.io's automatic routing draws over a part, over a foreign pin tip or along another net gets waypoints on the grid. Wires without such a problem stay automatic, and a wire that a person bent is never changed. The tool's own wires carry the style key `rtlRoute`; they are led again when a part at one of their ends was moved, until a person bends them. The file holds ordinary draw.io waypoints.
- **Check lists wires that stay hard to read** (読みにくい線): bent by a person, off the grid, or without a free way.
- **Expected values:** `"expect": {"out": [0, null, 1]}` in the scenario, one entry per cycle, compared just before the clock edge (`simulation/expect.py`). The result is shown in the status, in the message and as a red mark in the waveform. Signals that the drawing does not have are reported. Samples `demo` and `shift` have expected values.
- `set_style` no longer reports a change when only the order of the style keys differs.
- Limits: wires may cross names and other texts if there is no better way. Routing takes about 0.6 s for 50 parts and several seconds for a crowded page with 200 (Check then about 5 s), measured on synthetic drawings.
- Tests: `tests/test_v120.py`, browser test (routes as draw.io draws them, one undo step, a moved part, a bent wire, all samples; met, missed and unknown expectations).

## v1.1.3: New name, LogicInk
- The tool is now called **LogicInk** (before: RTL Playground). Only the displayed name changed: file formats, the project folder `~/rtl-projects` and the `RTL_...` environment variables are the same.

## v1.1.2: Edit Data lists the parameters
- **Parameters are listed in Edit Data** (`param_VALUE`, `param_INIT`, `param_MAX`, `param_WIDTH`, ...) with their default values, for parts placed from the palettes and in the samples. Before, a row existed only after typing its name with "Add Property". Parameters that follow the connected wire (component.json `derived`, e.g. a slice's `IN_WIDTH`) are not listed: a value there would fix them.
- **外観更新 adds the missing rows** to parts placed earlier, on the selected page (not to `symbol_sync=locked` parts). The design does not change.
- A part therefore keeps the values it was placed with: changing a default in a project part's `component.json` affects only parts placed afterwards.
- Check names a parameter that the part does not have (typing errors, or removed from `component.json`) and lists the ones it has.
- Tests: `tests/test_v112.py`, browser test (dialog rows, changing VALUE there, 外観更新 in one undo step).

## v1.1.1: Pins can be moved in the shape editor
- **Pins can be dragged** in the shape editor (形状); until now they were fixed there as in circuits. The clock triangle and the inversion bubble move with their pin. A pin dropped beside another side of the body is turned to that side when the shape is registered, and the tip is put on the grid. The top side is now supported.
- In the editor document pins lie beside the body and the body stays in place (`symbols.editable`); registering restores the normal structure (`symbols.settle`). The format of `symbol.xml` is unchanged. In circuits pins stay fixed: dragging one draws a wire.
- **Fixed:** the palette 「プロジェクトの部品」 was missing after reloading the page with a project open.
- Registering a shape is no longer shown as an error, and project parts appear in the palette with their new shape without a reload.
- Tests: `tests/test_v111.py` (every part unchanged when registered without an edit, all four sides, grid, larger body, drawing follows with 外観更新), browser test (dragging with the mouse, wire ends at the moved pin, own shape and palette after reopening).

## v1.1.0: Project parts
Decisions: `docs/v1.1-parts-decisions.md`.
- **A project is a folder** `<projects>/<project>/` with any number of drawings (`<drawing>.drawio` + `<drawing>.scenario.json`) and `parts/`. The save dialog asks for project and drawing; 開く groups drawings by project. Drawings saved directly in the projects folder by v1.0.2 still open. The rule for parts: `parts/` in the drawing's own folder.
- **Own parts have the format of `components/`**: `parts/<name>/<name>.sv` (or `.v`), `component.json`, optional `symbol.xml`. Only `ports` is required in the JSON; it is checked (`core/parts.py`) and problems are shown in the side panel. A part cannot take the name of a standard part.
- They appear in the palette 「プロジェクトの部品」 and in the side panel, and work like standard parts (parameters, implicit clock/reset, Check, 形状). Changed files are read when the window gets the focus or with 再読込; changed ports are brought into the drawing by 外観更新.
- **JSON and RTL are compared** with Icarus for the parameter values in use (names, directions, widths) in the list, Check, RTL generation and simulation (`adapters/verilog.py`; the interface is taken from Icarus' compiled output, checked with version 12.0). 「JSON 作成」 writes a first `component.json` from the `.sv`.
- A part may use other parts, standard components, more `.sv` files, `` `include `` files and `$readmemh` data in its folder.
- `core.ir.library()` is the standard components plus the parts of the current request's project (`core.parts.use`); the IR itself is unchanged. An unknown part is reported once, without errors for each of its wires.
- A simulation that does not end is stopped after 15 s with an explanation.
- Not yet: parts drawn as pages, saving top.sv together with the parts' RTL (planned for a later version).
- Tests: `tests/test_v110.py` (every standard part copied as a project part, agreement with RTL, drafts equal to the hand-written JSON, Icarus against a Python model), browser test.

## v1.0.2: Projects (save and resume)
- **Project = two files** in the project folder (`--projects DIR` or `RTL_PROJECTS_DIR`, default `~/rtl-projects`, created at the first save): `<name>.drawio` and `<name>.scenario.json` (the シナリオ text as typed). 保存 overwrites, 別名で保存 asks for a name, 開く lists the folder (last saved first) or reads any other `.drawio` file. 保存 also works with Ctrl+S and with draw.io's own Save button / Ctrl+S. The save dialog can still download the drawing.
- **Resume:** open the project from 開く. The address bar keeps `?project=<name>`, so a reload or a bookmark reopens it. The target page (対象ページ) is recorded in the drawing (`rtl_top="1"` on the `<diagram>`; draw.io keeps it) and is the default page of `drawio.load`.
- **Unsaved changes** are marked `●` next to the project name and in the tab title; leaving the page or opening something else asks first. The comparison ignores what draw.io rewrites by merely showing a page (`canonical` in app.js).
- **Nothing is lost silently:** files are replaced in one step (temporary file, fsync, rename). If a file was changed outside the tool since it was opened, or the name already exists, saving asks before overwriting. A scenario that is not valid JSON is not written and the previous file is kept; the drawing is saved.
- **Access:** the API answers only to pages of this server (`Host` 127.0.0.1 / localhost, matching `Origin`), since it can now write files.
- Not saved: waveforms, generated RTL (use their own save buttons). Registered part shapes stay in `components/<part>/symbol.xml`.
- Tests: `tests/test_v102.py` (files, conflicts, failed write, names, target page, refused origins); the browser test covers saving by every route, reload, unsaved marks, warnings, conflicts, invalid scenario, opening, download and reading a file.

## v1.0.1: Module palette, offline only
- **Module palette:** the modules of the file are also shown as a draw.io palette 「このファイルのモジュール」 right below 「RTL 部品」 (click or drag; a native edit, one undo step). It follows page names, ports and 対象ページ (which is not listed itself), and disappears for a file without modules. `/api/file-modules` returns the palette entries; the plugin's `modules` op shows them. This uses draw.io's internal Sidebar functions: if a future draw.io changes them, only this palette is missing (no error is shown) and 置く still works. The browser test covers it, so run it after changing the draw.io version.
- **Offline only:** `--drawio` (or `RTL_DRAWIO_DIR`) is required. Online draw.io, `?editor=`, the `merge` fallback, `/api/config` and the mode badge are gone. If the plugin cannot be loaded, an error is shown and editing commands stay locked.
- **No external traffic:** every response carries a Content-Security-Policy that makes the browser refuse loading from or posting to other hosts (following a link to another site is still possible), and draw.io runs with `stealth=1`. draw.io functions that need an online service do not work, and images in a drawing that point to other sites are not shown.
- Tests: `tests/test_v100.py` (palette entries give the same design as 置く), `tests/test_server.py` (draw.io required, policy header), browser test (palette placing by click and drag, undo, refresh, collapsed state, quiet failure, no external request, behavior without the plugin). The browser test also passed in a network namespace with only the loopback interface.

## v1.0.0: Hierarchy (one draw.io page = one module)
Decisions: `docs/v1.0-hierarchy-decisions.md` (including the draw.io spike results).
- Every page with RTL ports or parts can be used as a module; the page name is the module name. The selected page (対象ページ) is the top; Check, RTL and simulation cover it and every module below it.
- IR: `d['modules'] = {name: flat design}` (only the modules the top uses). A module is described to its users like a component (`core.ir.module_meta`: block symbol, pins = its top ports, roles and reset polarity kept, no parameters), so resolve, validate, implicit clock/reset and RTL generation treat both alike. Roundtrip `load(export(d)) == d` holds with modules; `export` writes one page per module.
- Instances of a module store `rtl_page` (the page id) and a draw.io page link (`link="data:page/id,..."`): clicking the link opens the module's page, in plain draw.io too. A renamed page is followed (load uses the id; 図面を整える writes the new name, Check lists it as 要整理).
- Placing: side panel 「このファイルのモジュール」 → 置く (one undo step), or the draw.io palette (v1.0.1).
- When a module's ports change, Check reports 外観更新で反映 for its instances; 外観更新 adds/removes pins (wires of removed pins are deleted; Check then lists what is unconnected). Changes stay on the selected page only: a spike showed draw.io's undo restores only the current page of a multi-page patch.
- Check errors: recursion (also through the top page), unknown module (deleted page), module names that are not identifiers, collide with a component or `top`/`tb`, duplicate page names, and errors inside a module (prefixed with the module name).
- RTL: one `top.sv` with the used modules bottom-up, then `module top`. Waves: 「下位モジュールも表示」 shows signals inside module instances (`u_add.u_fa0.s`).
- Not in v1.0: module parameters, custom module symbols, 「選択範囲をモジュール化」, modules from other files, clock-domain tracing across levels.
- Sample `hier_adder`: top -> adder4 -> full_adder -> half_adder, and reg4 (clocked module with implicit clock/reset).
- Tests: `tests/test_v100.py` (IR checks, pages, rename, placing, 外観更新 after port changes, Icarus with a module used twice); `hier_adder` is simulated on Icarus against a Python model (`tests/test_v092.py`); the browser test covers the module list, page link, 置く + undo and hierarchical waves.

## v0.9.4: Wires to bottom stubs
- Fix: a wire connected to a stub on the bottom edge (MUX select, reset R) ended beside the stub after 図面を整える. draw.io rotates the connection points of a `direction=south` shape ((x, y) is drawn at (1-y, x)), so the tip (0.5, 1) is now written as `points=[[1,0.5,0,0,0]]`; mirroring keeps it.
- 図面を整える moves the point of existing drawings and re-attaches their wires (Check lists it as 要整理). The `lfsr` and `accumulator` samples were updated.
- Tests: `tests/test_v094.py`; the browser test measures where draw.io draws the end of the MUX select wire.

## v0.9.3: Reset values, decimal counters, comparison, reduction, subtraction
- **Reset value:** `dff`, `dffe`, `sdff` take `INIT` (value loaded by reset; default 0, so existing drawings are unchanged). Checked: `0 <= INIT < 2**WIDTH`.
- **Counter that returns to 0:** `counter` takes `MAX`, its last value (`MAX=9`: 0..9, a decimal counter; default 0 = full range). Palette entry 「10 進カウンタ」 (WIDTH 4, MAX 9). Checked: `MAX < 2**WIDTH`.
- **`compare`** (palette 「比較 (A, B)」): unsigned `eq` / `lt` / `gt` of two inputs `a`, `b` (the existing `comparator` compares with a constant).
- **`reduce_and` / `reduce_or` / `reduce_xor`** (「全ビット AND / OR / XOR（パリティ）」): one bus input, 1-bit output; drawn as a gate with a single input. The input width comes from the connected net (like `slice`).
- **`sub`**: `d = a - b`, `bo` (borrow) = 1 when `a < b`.
- component.json `constraints` may use powers (`INIT<2**WIDTH`). The parameter line under a block with a reset pin stays left of the pin and wraps (`WIDTH=4` / `INIT=10`); mirrored parts put it on the right.
- Tests: `tests/test_v093.py` (ranges, defaults for old drawings, derived reduction width, symbols, palette, counter wrap and reset values on Icarus, an Icarus run using all new parts); every new part and configuration is in the per-component unit tests (`tests/test_v090.py`).

## v0.9.2: More samples
- New samples (select next to サンプルを開く): `shift` (4-stage shift register), `lfsr` (4-bit XNOR LFSR, x^4+x^3+1, 15 states from reset value 0), `edge` (2-stage synchronizer and rising-edge pulse), `accumulator` (`acc <= clr ? 0 : acc + a`; add, mux, constant, 4-bit DFF), `bits` (4-bit counter; nibble halves swapped with slice/concat, `ge12 = q[3] & q[2]`).
- A sample is a design (`examples/<name>.json`, laid out by export) or a drawing (`examples/<name>.drawio`, kept as drawn; used where feedback wires need waypoints so they do not cross blocks). `examples/scenarios/<name>.json` is its simulation scenario: opening a sample also fills the シナリオ tab. Endpoint `/api/example-file?name=` returns `{text, scenario}`; `/api/example?name=` still returns the design.
- Tests: `tests/test_v092.py` — every sample loads, validates, has a scenario and survives the draw.io roundtrip; each sample is simulated on Icarus with its scenario and checked cycle by cycle against a Python model (a sample without a model fails the test).

## v0.9.1: Bit slices and concatenation
- **`slice`** (palette 「ビット取り出し」): bits `[LSB+WIDTH-1:LSB]` of its input. Set `param_LSB` and `param_WIDTH` (output width); the input width is taken from the connected net. **`concat`** (palette 「ビット束ね（上が上位）」): `{hi, lo}`, the upper pin gives the upper bits; both input widths come from the connected nets. More inputs: chain concats.
- Both are drawn small: a thick 10-wide bar with 10-long stubs (tips on the grid), the bit range (`[0]`, `[3:1]`) below the bar, no instance name or parameter line. Editing LSB/WIDTH is reflected by 図面を整える.
- **Derived parameters (IR):** component.json `derived` maps a parameter to an input pin; `core.ir.resolve` fills it from the width of the net driving that pin (chains settle). A value set on the instance wins (a conflict is a width mismatch). Port widths may be sums (`HI_WIDTH+LO_WIDTH`, `core.ir.width_of`), and component.json `constraints` (e.g. `LSB+WIDTH<=IN_WIDTH`) are checked by validation along with port widths 1..64. The saved design is unchanged; generated RTL gets the derived values.
- Tests: `tests/test_v091.py` (derivation, chains, constraints, symbols, bus marks, Icarus run of a counter's bits through slice/AND/concat); slice and concat are also in the per-component unit tests (`tests/test_v090.py`).

## v0.9.0: Constants, more parts, component unit tests
Decisions are recorded in `docs/v0.9-decisions.md` (items 1–3; 4–8 were dropped to keep the tool simple).
- **Constants:** component `constant` (parameters WIDTH, VALUE; RTL `assign y = VALUE[WIDTH-1:0];`, VALUE is a 64-bit parameter). Drawn as a pentagon flag with the value in it (`1`, `0`, `8'hA5`). The palette has 「定数 0」 and 「定数 1」 (component.json `palette` gives entries with preset parameters). After editing VALUE/WIDTH, 図面を整える rewrites the value (Check reports it).
- **New parts:** 3- and 4-input gates `and3` `or3` `nand3` `nor3` `and4` `or4` `nand4` `nor4`; `buffer` (triangle without bubble; `buf` is a Verilog keyword); `dffe` (DFF with enable, async reset); `sdff` (DFF with synchronous reset, pins labelled C1 / 1D / 1R); `add` (WIDTH-bit adder with carry out, qualifier Σ).
- **comparator 0.1.1:** VALUE is a 64-bit parameter (it was a 32-bit integer, wrong for WIDTH > 31). Generated RTL writes parameter values ≥ 2^31 as sized literals.
- **Component unit tests** (`tests/test_v090.py`, harness `tests/comptest.py`): every component in `components/` is run on Icarus for several configurations (e.g. WIDTH 1 / 4 / 64; comparator and constant with values above 32 bits) and compared with a small Python reference function: exhaustive vectors where the inputs total ≤ 12 bits, otherwise 300 seeded random vectors; sequential parts get 60 random steps including resets between clock edges. A new component without a test case fails the suite. Integration test: constant + adder + DFFE through draw.io export/import and a full simulation.
- Verification status in component.json is still `not_run`; the unit tests are the evidence, but the status is not written automatically.

## v0.8.1: Design data as plain attributes
- `rtl_data` (a JSON copy of the IR entry) is no longer written. Top ports carry `rtl_name`, `rtl_direction` (`input`/`output`), `rtl_width` (and `rtl_role`, `rtl_active` as before); instances carry `rtl_instance`, `rtl_module`, `param_NAME`, `rtl_clock`, `rtl_reset`, `rtl_mirror`. All are editable with draw.io's Edit Data.
- The 「RTL 部品」 palette has 入力ポート / 出力ポート entries (after the parts). A copy gets a unique name (`in` → `in_2`), written back by 図面を整える like instance names.
- 図面を整える refreshes a port's label (`name[w-1:0]`) and its connection point after `rtl_name` / `rtl_width` / `rtl_direction` are edited.
- Files with `rtl_data` still load (attributes win, `rtl_data` is the fallback); 図面を整える converts it to attributes (Check reports it as `要整理`).
- Non-integer `rtl_width` / `param_NAME` values are reported by Check's validation instead of failing.

## v0.8.0: ANSI schematic conventions
Decisions are recorded in `docs/schematic-conventions.md`. Everything is stored in the .drawio file and drawn with draw.io's built-in shapes, so plain draw.io shows the same schematic.

- **Pins are short stubs** (`shape=line`) with one fixed connection point at the tip (`points=[[..]]`); pin names (D, Q, EN, R, …) are written inside the body. A circle on a pin means inversion: active-low inputs (e.g. `rst_n`, from `rtl_active`/`active`/`_n`) get a bubble. Built-in symbol version `builtin-3`; 外観更新 migrates older diagrams (pin ids kept, wire ends re-attached to the new tips, IR unchanged, one undo step).
- **Layout:** inputs left, outputs right; the clock is the bottom-most left pin with the dynamic-input triangle (▷) inside the body; resets (and the MUX select) on the bottom edge. Grid 10, pin pitch 20: pin tips are on the grid.
- **Shapes:** AND/OR/XOR/NAND/NOR/XNOR use draw.io's electrical logic gate shape; NOT is a triangle with a bubble; MUX a trapezoid (inputs 0/1); others are rectangles with a qualifier (CTR, COMP). Instance name above the part (`%rtl_instance%` placeholder, resolved by draw.io from the part); parameters below it, only those that differ from the default plus the ones that define the function (`display_parameters`, e.g. COMP's `VALUE`). Presentation data lives in `component.json` (`symbol`, `qualifier`, `pin_labels`, `pin_sides`, `display_parameters`, `gate`).
- **Mirroring:** `rtl_mirror=1` on a part (IR: `"mirror": true`, a layout hint like x/y) swaps left and right (the ripple example's feedback inverters point left). Check asks for 外観更新, which redraws it.
- **Top ports** are pentagon flags pointing in the signal direction; buses show their range (`count[2:0]`).
- **Wires:** no arrowheads (also the default for wires the user draws, set through the embed `configure` action); wire ends sit on pin tips (a wire dropped on the middle of a stub is re-attached by 図面を整える). Buses are thick with a slash and the bit width near the driver.
- **Net names** are shown once, at the driver end just above the wire, as a label cell attached to the wire. A name typed on any wire of the net becomes the net name; 図面を整える moves it to the driver; different names on one net are reported by Check (the first is used). Automatically numbered nets (`net_N`) are not drawn.
- **Junction dots** (図面を整える): placed where wires of one net meet in a T, computed from the routes draw.io actually draws (the bridge plugin's `routes` op). The pass that follows the re-routed wires is folded into the same undo step.
- **New components** `and2`, `or2`, `xor2`, `nand2`, `nor2`, `xnor2` (parameter WIDTH, bitwise). Unit tests run each gate and `inv` on Icarus (exhaustive 1-bit truth table plus a 4-bit vector, `tests/test_v080.py`). Verification status in component.json is still `not_run`.
- Registering a custom symbol warns about circle pins (inversion), pins without a fixed connection point and a clock without the triangle. A registered symbol's own size is used by 外観更新 (earlier versions kept the placed size).
- Tests: `tests/test_v080.py`; the browser test now also covers wires drawn with the mouse (tips, no arrowhead), placeholder names, junction dots with undo/redo, and plain draw.io rendering of the new symbols.
- Not done: VCC/GND symbols, unconnected-pin marks, off-page connectors; draw.io still routes wires through blocks.

## v0.7.1: Palette placement, 図面を整える, new UI
- **Parts are placed from draw.io's own palette.** The embed `configure` action registers an 「RTL 部品」 palette (one entry per component, generated from `components/`) in draw.io's left sidebar; drag or click to place. Placing is a native draw.io edit (one undo step). The outer 部品追加 panel is gone; the side panel lists the parts (ports, ▲ = clock, verification status) with a 形状 button for the symbol editor. The backend `/api/insert` remains. A newly registered symbol appears in the palette after a page reload; 外観更新 updates placed parts. ライブラリ downloads the same entries as a draw.io library file for plain draw.io.
- **図面を整える** replaces クロック色分け: renames duplicate instance names (palette and copy/paste keep `rtl_instance`; the IR's unique name, e.g. `u_dff_2`, is written back), repaints clock pins/wires/ports and rebuilds domain labels, all as one undoable edit. Check lists what it would change as `要整理:` warnings.
- **Domain-label identity fix:** labels are identified by their parent instance and `rtl_for_pin` (pin name), not by pin cell id, so copy/paste or palette placement no longer leaves stale labels. Older labels are rebuilt by 図面を整える.
- **UI:** bottom panel with tabs 波形 / Check / RTL / シナリオ and a resizable splitter (drag or ↑/↓). Waveforms are grouped with IR knowledge (ports, internal nets; aliases of ports and component internals on request), buses in hex, time axis in ns, zoom, click cursor with values. Errors appear in a banner instead of the result pane. The clock-domain legend in the side panel updates after each autosave.
- Simulation API returns `waves` (grouped), `timescale_ps` and `end` in addition to `signals`.
- Browser test (`tests/browser/undo.test.mjs`) now covers palette placement (undo, earlier history, layout), duplicate names → Check → 図面を整える (one undo step, labels), sync, recolor from another page, waveform grouping/cursor, and plain draw.io rendering.
- Not tested: live refresh of the RTL 部品 palette without reload; whether a user-hidden palette stays hidden.

## v0.7.0: Implicit clock/reset and clock domains
Principle: everything a designer needs to read is stored in the .drawio file and renders the same in plain draw.io (no view-only overlays). The tool never rewrites colors on its own; it writes them only on explicit commands.

- **Clock pins are triangles** (IEC 60617 dynamic input), pointing into the block. Built-in symbol version is now `builtin-2`: 外観更新 migrates existing diagrams (undoable). Registering a custom symbol whose clock pin is not `shape=triangle` returns a warning.
- **Implicit clock/reset:** an instance clock/reset pin that no wire drives connects to the top input port with `rtl_role=clock` / `rtl_role=reset`. Instance attributes `rtl_clock` / `rtl_reset` (Edit Data): `auto` (default; requires exactly one such port), a port name, or `none` (no implicit connection). Explicit wires always win (ripple counters wire the stage clock explicitly). Reset polarity (`rtl_active` on the port, `active` in component.json, else inferred from a `_n` suffix) must match. Resolution happens in the IR layer (`core.ir.resolve`); RTL generation and simulation use the resolved, fully explicit IR (`net.implicit` lists the implicit sinks).
- **Domain labels in the file:** each implicitly connected clock/reset pin gets a small label cell (`rtl_kind=domain_tag`) naming its source port, so plain draw.io shows where it is connected.
- **Clock domains** (`core.clocks`): a clock pin's domain is its net driver: a top port (primary) or an instance output (derived, e.g. a ripple stage; components are not looked into).
- **クロック色分け:** paints clock pins, clock wires and clock ports by domain (Okabe-Ito palette; `rtl_domain_color` on a clock port overrides) and updates domain labels, as one undoable edit. Cells with `rtl_color=manual` are never touched. Inserted parts are placed already painted/labelled. Check reports stale colors/labels and derived clocks as warnings.
- **Simulation defaults:** the clock is the `rtl_role=clock` port; reset ports without a pattern are asserted for the first cycle.
- New component `inv` (not verified) and example `ripple` (select it next to サンプル). The demo now uses implicit clock/reset.
- Known limits: draw.io's orthogonal routing does not avoid blocks (e.g. the ripple example's feedback wire passes through the inverter body); top ports could not be added from the GUI (fixed in v0.8.1); component unit tests were added in v0.9.0.

## v0.6.2: Undo-preserving edits
部品追加 and 外観更新 no longer reload the document.

- **Undo:** obtain the draw.io webapp separately (e.g. unzip `draw.war` from https://github.com/jgraph/drawio/releases; tested with v32.8.3) and run `python3 server.py --drawio /path/to/drawio` (or set `RTL_DRAWIO_DIR`). draw.io is then served same-origin at `/drawio/`, and `frontend/drawio-plugin.js` is injected into it. Each edit is applied as draw.io's own page diff (server result vs. the document the server read) via `DrawioFile.patch(..., undoable=true)`: earlier undo history is kept, the edit is one undo/redo step, page/zoom/scroll and other pages are kept. Edits that change nothing add no undo step. If the RTL target page is not displayed, draw.io switches to it first; like clicking a page tab, that switch is its own undo step.
- The former compatibility mode (online or cross-origin draw.io, `merge` action, not undoable) was removed in v1.0.1.
- After applying, the logical IR (coordinates excluded) of the live document is compared with the server result; a mismatch is reported in the status bar.
- `DrawioFile.patch` is a draw.io internal API (used by its realtime collaboration). Re-run the browser test after changing the draw.io version.
- Still reload-based: opening files, サンプル, and the symbol editor (部品形状編集 / 回路に戻る).
- Run Icarus does not download the VCD; VCD保存 does (browser-tested).

Tests:
- `python3 -m unittest discover -s tests -v` includes a real Icarus integration test (skipped without iverilog) and same-origin draw.io serving tests.
- Browser acceptance test (Playwright, Chromium): `npm install --prefix tests/browser && npx --prefix tests/browser playwright install chromium`, then `RTL_DRAWIO_DIR=/path/to/drawio node tests/browser/undo.test.mjs` (also run by unittest when `RTL_DRAWIO_DIR` is set). It covers insert/sync undo/redo, history retention, geometry/waypoints/port IDs, IR equality, other pages, view state, and no VCD auto-download.
- Not tested: concurrent user edits during a server round trip; Verilator.

## v0.6.1
- Select RTL target page in the outer toolbar (defaults to RTL or first page). Other pages are preserved; no hierarchy yet.
- Select a module and press 部品追加 to insert into the selected page with unique name. (v0.6.1 reloaded XML and reset undo history; superseded by v0.6.2.) Native custom palette auto-registration is not implemented; XML library download remains available.
- Edit Data supports rtl_instance, rtl_module, param_NAME (integer), symbol_sync and symbol_version. Legacy rtl_data remains fallback. Parameters not explicitly present can be added manually. Copy names are normalized in IR, not automatically rewritten on canvas.
- 外観更新 updates custom symbols on the selected page except locked instances, preserving IDs, size and wire geometry. Manual only in GUI; auto mode is not wired. Generated decorations are replaced; arbitrary user decorations are not migrated. IR equality is checked before returning XML.
- Run Icarus displays waveforms and keeps VCD in browser memory; VCD保存 explicitly downloads it. RTL生成 similarly previews, RTL保存 downloads. Temporary simulator files are cleaned by the backend.
- Browser integration and actual Icarus execution not tested in this environment. Wait for autosave before actions. Reload-based edits may reset undo and active page (v0.6.1 only; see v0.6.2).

## v0.6: Symbol editor
Select an existing RTL component, click 部品形状編集, modify the body style/size in draw.io, wait for autosave, then click 形状登録. 回路に戻る restores the previous circuit. The server stores `components/<module>/symbol.xml`. Download the library again to use the new shape; existing placed instances are unchanged. Preserve original pin objects and their metadata; no wires or unrelated top-level decorations are accepted. Nested decorative cells are supported. MUX uses a trapezoid style; counter, comparator and DFF remain rectangular with distinct labels. Generic fallback is rectangular, with height based on port count. No RTL parsing or arbitrary new module registration yet. Browser integration and actual shape rendering are untested. Local editor option is inherited, not bundled or offline-verified. Autosave synchronization is asynchronous; wait for the sync status before registration or switching views.
