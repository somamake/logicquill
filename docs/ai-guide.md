# Guide for an AI that designs with a person in LogicQuill

The person has a circuit drawing open in the browser. You work on the same drawing in turns: you read it, propose a small change with a message, and the person looks at it in the drawing and accepts or rejects it. Then you read the drawing again, because the person may have edited it.

Everything goes through one command (Python 3.9, no packages), run in the LogicQuill folder. From another folder, such as the folder of the drawing, call it with its full path, or as `logicquill` if the person installed it with `./install.sh --command`; `guide` prints this guide headed by the call that works:

```sh
python3 logicquill.py guide             # this guide
python3 logicquill.py status            # is a drawing open, its file and parts folder, page, selection, state of the last proposal
python3 logicquill.py read              # ports, parts, nets, sketch, scenario
python3 logicquill.py parts             # parts you can place: pins, parameters
python3 logicquill.py parts mux counter # the same for these, with their Verilog
python3 logicquill.py check             # errors and warnings
python3 logicquill.py sim               # simulate with the scenario: expected values and values per cycle
python3 logicquill.py try step.json     # carry out a proposal on a copy: changes, check, simulation, resulting circuit
python3 logicquill.py propose step.json --wait   # send it to the person and wait for the decision
python3 logicquill.py wait ID           # wait (again) for a decision
python3 logicquill.py cancel            # withdraw a proposal that the person has not opened yet
```

`-` instead of a file name reads stdin; use it in the person's folders, so that no proposal files are left there. `--port N` (before the command) if the server does not use 8765. Exit code 0: done; 1: refused, reason on stderr; 2: wrong usage; 3: the proposal was not accepted.

**Never edit the `.drawio` file or a scenario `.json` yourself.** The browser holds unsaved edits of the person that the files do not have, and the person decides where things are saved. Do not write top-level Verilog either: the drawing is the source.

## How to work

1. Agree on what the circuit must do: ports, widths, behaviour in each cycle, reset. Ask when the request leaves this open.
2. Write the scenario with expected values **from the request, before you build the circuit**. Do not copy them from a simulation of your own circuit: that would only show that the circuit does what it does.
3. `read`, then plan one step that a person can judge at a glance: one function, some 3 to 10 operations (a new page may need more). Build from the parts in `parts`.
4. `try` it. Correct your circuit until `errors` is empty and the expected values are met. If you think an expected value is wrong, say so to the person instead of changing it silently.
5. `propose --wait` with a message that says what is added and why, in the language of the person. An unfinished intermediate step is fine; say what is still missing.
6. Read the answer: `state` and `comment`. After `accepted`, continue from a new `read`. After `rejected`, do not send the same proposal again; follow the comment or ask.

**"This", "here", "these".** `status` and `read` return `selected`: what the person has selected in the drawing, or `null`.

```
{"page": "RTL", "parts": ["u_cnt"], "ports": ["en"], "pins": ["u_hit.a"], "nets": [{"name": "net_3", "from": "u_cnt.q", "to": ["u_hit.a"]}], "boxes": ["FIFO"], "arrows": [{"from": "FIFO", "to": "u_cnt"}]}
```

On a timing chart (see below), `waves` lists the selected parts by signal and position, such as `"busy@3"`.

- Read it when the request points at something without naming it. Say in your answer which parts or nets you took it for. If it is `null` or does not fit the request, ask; do not guess.
- `page` is the page on screen. It may differ from the selected target page (`page` of `status`): give it as `page` of the proposal.
- `to` of a net has only the branches that are selected; the whole net is in `nets` of `read`. `boxes` and `arrows` are things of the sketch (see below), boxes by their `name`.
- A selection is not a request. Nothing is to be done because something is selected.

**Expression boxes and function boxes.** In `read`, an expression box is a part with `"module": "expr"` and its text in `expr` (Verilog assignments such as `y[3:0] = a ^ b`; its pins are the names in it). The function boxes of the page are in `functions`, as written (Verilog `function ... endfunction`). You can add boxes (`add_expr`, `add_function`), change their text (`set_text`) and wire their pins; the pins follow the text. A pin that is wired now cannot be dropped by `set_text`: disconnect it first.

**State machines.** A page drawn as a state diagram is one module; `read` gives it as `state_machine`: `states` (`name`, and `outputs` while in that state), `initial`, `transitions` (`from`, `to`, `label` = `condition / outputs`) `default` (outputs before anything else) and `frames` (`name`, the `states` in it, its `transitions`: they leave from any of those states and come before the states' own, the outer frame first). Outputs are worked out in the order written: 0, default, the state, the transition that holds; a later one wins. Transition outputs follow the inputs at once (Mealy). Arrows leaving the same state or frame must not hold at once: Check tries every input combination on Icarus. In `sim`, the row `state` gives the state names, and a scenario may expect them: `"expect": {"state": ["IDLE", "RUN", null]}`.

You can draw and change state machines with the operations below. A state machine is a page of its own, with ports (one clock, one reset), states and function boxes only: propose a new one in `new_pages`, and place it on another page like any module. You give no positions: new states go to the right of the others, a frame is drawn around the states you name. If it cannot be drawn around exactly them (another state is in between), the proposal fails: ask the person to move the states. To turn a sketch of circles and arrows into a state machine, propose the states and arrows on a new page; the sketch itself stays for the person to delete.

**Timing charts.** A page can be a timing chart, a design document about what signals do over time. `read` then gives `timing` and `sketch` instead of a circuit:

```
{"timing": {"grid": "1 cycle", "end": 10, "signals": {"req": [[0, 0], [2, 1], [3, 0]], "data": [[0, null], [3, "DATA_A"], [8, null]]}, "scale": {"x0": 160, "px_per_grid": 40}, "errors": [], "warnings": []},
 "sketch": {"boxes": [{"name": "several cycles", "at": [414, 100, 12, 284]}], "arrows": [{"from": "req@2.5", "to": "state@3", "text": "starts"}, {"from": null, "to": null, "heads": "both", "text": "data must not change", "points": [[280, 396], [480, 396]]}]}}
```

- A pair is `[position, value]`, the value holds until the next pair, the last one until `end` (or the row's entry in `ends`). `null`: **the design leaves it open**, which is not `"X"` (unknown) and not a mistake. A name such as `"DATA_A"` stands for some value; the same name is the same value. A third item is a text written on a High or Low.
- `grid` is what one unit means. Positions are drawn by hand, in quarters: an exact time is what a text or span says, not the position.
- Arrows, spans, break marks and notes are free drawing in `sketch`. `state@3` is position 3 of `state`: an arrow end that is fixed inside a part is named by its position (`req@2.5`), a note or a selected part by the start of the part. For `at` and `points`, position = (x - `x0`) / `px_per_grid`. What you take from them is your interpretation: say it and ask. Across a break mark the time is not to scale.
- With `errors`, say what cannot be read before you build on the chart.
- Help to find what is not decided yet (two events at once, what ends a state, reset). Draw with `set_wave` and `add_arrow` (see "Timing charts" under "A proposal"). For a circuit from a chart, propose it on a circuit page, with a scenario whose expected values come from the chart: `null` in the chart is `null` in `expect`; name every value you had to choose.

**Sketches.** The person may start with an idea instead of a circuit: plain draw.io boxes, arrows and texts, also next to a circuit that exists already. `read` returns them as `sketch`, or `null`:

```
{"boxes": [{"name": "FIFO", "at": [200, 40, 120, 60]}, {"name": "full when?", "shape": "text", "at": [190, 110, 80, 20], "near": ["FIFO", "UART"]}, {"name": "input side", "at": [0, 0, 180, 200], "contains": ["UART", "u_cnt"]}],
 "arrows": [{"from": "UART", "to": "FIFO", "text": "8bit"}, {"from": "u_cnt.q", "to": null, "to_near": "FIFO"}]}
```

- `from` and `to` are names of boxes, or parts, pins and ports of the circuit. `heads`: `none` for a line without an arrowhead (then do not rely on the direction; it is LogicQuill's default style), `both` for two. `text` of a box is given if it differs from `name`, `shape` if it is not a rectangle, `on` if it is a text on a wire of that driver. `at`: x, y, width, height.
- `from_near`, `to_near` (an arrow end that only touches) and `near` (what a text stands beside: a list, nearest first; a note between two things names both) are **guesses** from the position: ask before you act on one. `null` is an end that is not connected.
- Nothing here is checked: `check` is about the circuit only, and "no errors" says nothing about a sketch. A wire that does not connect two pins or ports (from a pin to a box, or to nothing) is listed in `arrows` and is not circuit: Check warns about it ("回路に入れていない線"), and Check, RTL, simulation and proposals work on the circuit without it. The pin it starts from counts as unconnected. Your operations do not touch it, except that `remove` of a part also removes the lines at its pins: say so in the message. `problem` tells why a circuit could not be read at all.
- **At this stage, talk.** Say in your own words how you understand the idea, name what is open (widths, depth, what happens when it is full, clocks, reset) and give alternatives with their price. Do not send a proposal before the person asks for a circuit: you cannot draw boxes, and a circuit would end the discussion about the structure too early.

| state | meaning |
|---|---|
| `waiting`, `shown` | not decided yet (the time of `--timeout`, default 600 s, is over; use `wait ID`) |
| `accepted` | it is in the drawing (the person saves it) |
| `rejected` | declined, or taken back after looking at it |
| `failed` | the drawing had changed so that the operations no longer fit; the reason is in `comment`. `read` again |
| `cancelled`, `closed`, `replaced` | withdrawn or another drawing was opened; the browser page was closed; you sent a newer proposal |

## A proposal

```json
{
  "message": "2 ビットのカウンタを置き、en=1 のサイクルだけ数えます。",
  "ops": [
    {"op": "add_port", "name": "clk", "direction": "input", "role": "clock"},
    {"op": "add_port", "name": "rst_n", "direction": "input", "role": "reset", "active": "low"},
    {"op": "add_port", "name": "en", "direction": "input"},
    {"op": "add_port", "name": "q", "direction": "output", "width": 2},
    {"op": "add", "name": "u_cnt", "module": "counter", "parameters": {"WIDTH": 2}},
    {"op": "connect", "from": "top.en", "to": "u_cnt.en"},
    {"op": "connect", "from": "u_cnt.q", "to": ["top.q"]}
  ],
  "scenario": {"cycles": 6, "period": 10, "patterns": {"en": [0, 1]}, "expect": {"q": [0, 0, 1, 2, 3, 0]}}
}
```

`ops` are carried out in order. `scenario` is optional. It is the whole scenario, not a change to the present one, and belongs to the page of the proposal; after the person has accepted it, it is a new scenario that is not saved yet, and the person chooses its file. You cannot name one; `page` is optional and names a page of the file or a new one (default: the selected one).

### Timing charts

A new chart is a new page with `grid` (its name may be any one line of text, Japanese too). A page that has a chart already takes the same operations in `ops`:

```json
{
  "message": "clk を 12 サイクル動かし、4 サイクル止めて、再開します。",
  "page": "クロック停止",
  "new_pages": [
    {"name": "クロック停止", "grid": "1 cycle", "ops": [
      {"op": "set_wave", "name": "clk", "from": 0, "to": 24, "clock": 1},
      {"op": "set_wave", "name": "clk", "from": 12, "to": 16, "value": 0},
      {"op": "set_wave", "name": "req", "from": 0, "to": 24, "value": 0},
      {"op": "set_wave", "name": "req", "from": 2, "to": 3, "value": 1},
      {"op": "set_wave", "name": "busy", "from": 0, "to": 24, "value": 0},
      {"op": "set_wave", "name": "busy", "from": 3, "to": 8, "value": 1},
      {"op": "add_arrow", "from": ["req", 2], "to": ["busy", 3], "text": "req を受けて開始"},
      {"op": "add_arrow", "from": ["busy", 3], "to": ["busy", 8], "both": true, "text": "5 サイクル"}
    ]}
  ]
}
```

- `set_wave` changes only `[from, to)` of one signal and adds the row if there is none. So draw the resting level over the whole length first, then the pulses. Positions are multiples of 0.25, from 0. To move an edge, set the interval between the old and the new place.
- `clock` is high in the first half of each period, beginning at `from`; it is drawn as High and Low, nothing of the period is kept. Let all rows end at the same position. To make a chart longer, lengthen every row.
- Two equal bus values side by side are two values: to lengthen one, set it over its whole length. Write `"X"` or `"Z"` for unknown and high impedance, `null` for what the design leaves open.
- An arrow stays with the change of level it is fixed to: if `busy` rises later, its arrow goes along, and `changes` says so. Free lines, notes and break marks do not move: say in the message if they no longer fit, and the person moves them.
- `remove` and `set_text` name an arrow as `read` does: `"req@2 -> busy@3"` (`#2` for the second one). Lines that are not connected (`points`) can only be changed by the person.
- `try` returns `timing` and `sketch`; compare them with what you wanted. A chart has no simulation and no scenario: `"simulation": null`. Check says that it can be read, not that the timing is right.
- The time between events is a decision. Say which positions the person gave and which ones you chose.

### New pages

A page is a module: its name is the module name, its ports are the module's ports. `new_pages` adds pages:

```json
{
  "message": "比較の部分を新しいページ is_three に分け、トップに置きます。",
  "new_pages": [
    {"name": "is_three", "ops": [
      {"op": "add_port", "name": "a", "direction": "input", "width": 2},
      {"op": "add_port", "name": "y", "direction": "output"},
      {"op": "add", "name": "u_and", "module": "reduce_and"},
      {"op": "connect", "from": "top.a", "to": "u_and.a"},
      {"op": "connect", "from": "u_and.y", "to": "top.y"}
    ]}
  ],
  "ops": [
    {"op": "add_port", "name": "q", "direction": "input", "width": 2},
    {"op": "add_port", "name": "hit", "direction": "output"},
    {"op": "add", "name": "u_hit", "module": "is_three"},
    {"op": "connect", "from": "top.q", "to": "u_hit.a"},
    {"op": "connect", "from": "u_hit.y", "to": "top.hit"}
  ]
}
```

- New pages are built first, in the order of the list: a page can place the pages before it, and `ops` can place all of them.
- `ops` and `scenario` belong to `page`. If `page` names one of the new pages, no existing page changes: this is how to propose a module on its own, with its own scenario (simulation needs a clock port). `ops` may then be left out.
- One proposal changes at most one existing page and adds at most 10. Each page takes at most 200 operations.
- The name must be a Verilog identifier that is not a part, a keyword or an existing page. Pages cannot be removed, renamed or reordered: ask the person.
- `errors` and `warnings` of a new page begin with its name. So do those that the change of an existing page causes on the pages that use it, for example after its ports have changed; what was wrong there before is not repeated. Only Check is run on them, no simulation. You cannot repair them in the same proposal: say so in the message and propose the next step for that page. `changes` is listed per page. `try` returns the circuit of `page`.

**Split a circuit that gets large.** Keep to about 25 parts on a page; beyond that the drawing is hard to read. Divide by function, so that few nets cross the border, and propose the lower modules before or together with the page that uses them.

Pins are written `part.pin`, ports of the drawing `top.name`. A net is named by what drives it: a part's output or an input port.

| Operation | Fields (? = optional) |
|---|---|
| `add` | `name`, `module`, `parameters`?, `clock`?, `reset`? (name of an input port, if not the automatic one) |
| `add_port` | `name`, `direction` (`input`/`output`), `width`?, `role`? (`clock`/`reset`), `active`? (`low`/`high`) |
| `set` | `name`, `parameters` |
| `set_port` | `name`, `width`?, `role`?, `active`? |
| `replace` | `name`, `module`, `pins`? (`{"old pin": "new pin"}` where the names differ); wires stay |
| `rename` | `name` (a part, or `top.x`), `to` |
| `connect` | `from`, `to` (one pin or a list) |
| `disconnect` | `to` (one pin or a list) |
| `name_net` | `from`, `name` |
| `remove` | `name` (a part, or `top.x`), with its wires; on a state machine page a state (with its arrows), a frame (with its arrows), an arrow (`"A -> B"`) or `default`; a function box (by a function in it) |
| `add_state` | `name`, `outputs`? (text, as in the state: `"busy = 1\nack = valid"`), `initial`? (`true` for the first state) |
| `add_transition` | `from` (a state or a frame), `to` (a state), `label`? (`condition / outputs`) |
| `add_frame` | `name`, `states` (the states it goes around) |
| `set_initial` | `name` (a state) |
| `set_text` | `name`, `text`: the outputs of a state; the label of an arrow `"A -> B"` (`"A -> B #2"` for the second arrow from A to B, in the order of `read`; it replaces also text that the person typed on the arrow); `default` (an empty text removes the box); an expression box; a function box (by a function in it) |
| `add_expr` | `name`, `text` (Verilog assignments; the pins follow from it) |
| `add_function` | `text` (`function ... endfunction`) |
| `set_wave` | `name` (a signal), `from`, `to`, and either `value` (`0`, `1`, a text, `null` = left open) or `clock` (the period); only on a timing chart |
| `add_arrow` | `from`, `to` (each `[signal, position]`), `text`?, `both`? (`true`: two heads, for a span); only on a timing chart |

`rename` also takes a state or a frame. On a timing chart `rename` takes a signal, `remove` a signal (with its arrows) or an arrow, `set_text` an arrow.

You give no coordinates. New parts are placed to the right of what drives them and new wires are led around parts; what is already there does not move.

## Rules of the circuit

- An input has one driver: `disconnect` it before connecting another one.
- **Clock and reset pins connect themselves** to the port with role `clock` / `reset` when they have no wire (`implicit` in `read`). Wire them only for something else.
- Widths of connected pins must agree. Take bits out of a bus with `slice`, join them with `concat`. Their input widths follow the wire.
- Every input needs a driver; use `constant` for a fixed value. A loop must pass through a flip-flop: `check` reports one that does not as `Combinational loop: …`, with the pins along it. A new part with a clock whose output follows an input at once declares it in `component.json` as `"comb": {"output": ["input"]}`.
- A function that no part has is first a circuit of several parts. A new part in Verilog (`parts/<name>/` , see section 7.2 of `usage-ja.md`) is the exception; agree on it with the person first. These are the only files you may write, and only into the folder that `status` gives as `parts`. If it is `null`, the drawing has not been saved yet: ask the person to save it, do not guess a folder.
- Parts are unit-tested, not verified IP. Report what you checked: Check, the expected values, the cycles simulated. Not more.

## Scenario

`cycles` 1 to 200, `period` in ns (even), `patterns`: input port to its value in each cycle (the last value is held; an input that is not listed is 0). The clock runs by itself; a reset port without a pattern is asserted in cycle 0 only. Simulation needs a clock port.

`expect`: an output port or a named net to its value in each cycle, `null` where it does not matter. Values are compared **just before the clock edge of the cycle**: inputs of the cycle have arrived, registers still hold what they took at the edge before. A register that takes `d` in cycle 3 shows it from cycle 4. The `values` in `sim` and `try` are taken at the same time (`null`: undefined).
