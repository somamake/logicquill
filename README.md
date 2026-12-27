# LogicQuill

**Draw your RTL.** 回路図が RTL になる。

Draw a digital circuit in [draw.io](https://github.com/jgraph/drawio), generate Verilog from it and simulate it with [Icarus Verilog](https://github.com/steveicarus/iverilog), all on your own machine and offline.

draw.io で回路図を描き、そのまま Verilog を生成してシミュレーションするツールです。**日本語の使い方は [docs/usage-ja.md](docs/usage-ja.md)** を見てください。

**Why:** to design with the speed of an AI while a person still understands the circuit and makes the decisions. The drawing is where both look at the same thing.

**目的:** 人間が、回路を理解し、判断できる状態のまま、AI の速さを借りて設計する。

![A hierarchical adder in the editor, with its simulated waveforms](docs/images/screenshot.png)

- **The drawing is the source.** Circuits are ordinary `.drawio` files; they look the same in plain draw.io.
- **Real RTL.** Simulation uses the Verilog files in `components/`, not a model of them.
- **Parts:** gates, MUX, flip-flops, counters, adder/subtractor, comparators, constants, bit slice/concat, with parameters such as width and reset value.
- **Your own parts:** put `<name>.sv` and a `component.json` in `parts/<name>/` next to the drawing, the same format as `components/`.
- **Hierarchy:** one page is one module; place a page on another page to use it.
- **Checks:** unconnected pins, width mismatches, multiple drivers, clock domains, recursion.
- **Design with an AI:** it reads the open drawing, from a first sketch of boxes and arrows on, and proposes changes with a command (`logicquill.py`, [guide](docs/ai-guide.md)); you see each one in the drawing and accept it or take it back. LogicQuill itself calls no AI service.
- **Undo:** the tool's own edits (tidy, symbol update) are undone with draw.io's Ctrl+Z.

The user interface is in Japanese.

## Getting started

You need Python 3.9 or later (no packages), a browser and Icarus Verilog (for simulation).

```sh
sudo apt install iverilog          # macOS: brew install icarus-verilog
git clone https://github.com/somamake/logicquill.git
cd logicquill
./install.sh                       # puts draw.io into drawio/ (downloaded once, about 55 MB)
./start.sh                         # starts LogicQuill and opens it in the browser
```

`install.sh` downloads the draw.io web app (v32.8.3, checked against the checksum of its release) into `drawio/` in this folder, checks Python and tells you whether Icarus Verilog is missing. It installs nothing else and never uses sudo. Choose a sample (サンプルを開く) and press シミュレーション実行 to see its waveforms.

**With an AI:** open your coding agent (Claude Code, Codex, ...) in this folder and ask, for example, "make a 4-bit counter in the open drawing". It finds its guide through `AGENTS.md`. To let it work in the folder of your drawing instead, run `./install.sh --command` once (a link `~/.local/bin/logicquill`) and put this line into that folder's `AGENTS.md` or `CLAUDE.md`: ``The circuit is drawn in LogicQuill: read `logicquill guide` before working.``

**On Windows without WSL** (cmd or PowerShell):

```bat
winget install Python.Python.3.13
winget install Icarus.Verilog          # goes to C:\iverilog\bin: add that folder to the Path of your user
git clone https://github.com/somamake/logicquill.git
cd logicquill
.\install.bat
.\start.bat
```

`install.bat` and `start.bat` take the same options as the `.sh` scripts; `install.bat --command` makes `%USERPROFILE%\.local\bin\logicquill.cmd`. See [the user guide](docs/usage-ja.md) for details (Japanese).

Without the scripts: `python3 server.py --drawio DIR` with the unpacked `draw.war` of https://github.com/jgraph/drawio/releases, then open http://127.0.0.1:8765.

Options of `start.sh` and `server.py`:

| Option | Meaning |
|---|---|
| `--drawio DIR` | unpacked draw.io web app (default: `drawio/` from `install.sh`; or set `RTL_DRAWIO_DIR`) |
| `--projects DIR` | folder where the file dialog starts (default `~/rtl-projects`; or set `RTL_PROJECTS_DIR`) |
| `--allow DIR` | another folder whose drawings and scenarios may be opened and saved, besides your home folder and `--projects`; can be repeated |
| `--port N` | port (default 8765) |
| `--open` / `--no-open` | open the browser when ready (`start.sh` does) |

## Status and limits

This is a learning and prototyping tool, developed and tested on Linux (WSL2) with Chromium. On Windows 11 without WSL, the unit tests and the browser test (Playwright's Chromium) pass with Python 3.9 and Icarus 12, and `install.bat` and `start.bat` were tried; CI runs the unit tests on Windows too. Not yet tried: Edge or another everyday browser on Windows. `install.sh` and `start.sh` are written for macOS too, but were not tried there.

- Parts are unit-tested on Icarus Verilog, but none is claimed to be verified IP (every `component.json` says `not_run`).
- Signals are 1 to 64 bits wide. Simulation needs a clock input and drives one clock.
- A part's Verilog can read and write files while it is simulated (`$fopen`): look at `parts/` before simulating a project you received.
- Modules drawn as pages have no parameters and belong to one file.
- The server is for local use only: it listens on 127.0.0.1 and has no login. Do not expose it to a network.

## How it works

`adapters/drawio.py` reads and writes the drawing, `core/` holds a netlist that knows nothing about draw.io, `adapters/rtl.py` writes `top.sv`, and `simulation/run.py` runs Icarus. `adapters/edit.py` carries out the operations of an AI's proposal, `assist.py` and `core/live.py` pass it to the browser. `frontend/` is the page around the draw.io frame, with a small plugin (`drawio-plugin.js`) injected into it. Design decisions are in `docs/`, version notes in [CHANGELOG.md](CHANGELOG.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Issues and pull requests are welcome in Japanese or English.

## License

[MIT](LICENSE). draw.io, Icarus Verilog and Playwright (browser test only) are separate programs under their own licenses and are not distributed with this repository. This project is not affiliated with draw.io / JGraph.
