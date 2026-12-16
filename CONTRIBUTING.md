# Contributing

Issues and pull requests are welcome, in Japanese or English (日本語でも英語でもかまいません).

## Reporting a problem
Please include the steps, what you expected, the versions of draw.io, Python and Icarus Verilog, and a small `.drawio` file that shows the problem. Do not attach confidential circuits.

## Rules of the code base
- The netlist in `core/` stays independent of the user interface and of draw.io.
- Everything a designer needs to read is stored in the `.drawio` file and visible in plain draw.io.
- Simulation uses the RTL files in `components/`; never a substitute model.
- Every change comes with a test. Do not claim something is verified without evidence.
- Only contribute work you may publish under the [MIT License](LICENSE); no proprietary material.

Larger changes: please open an issue first. Schematic conventions are in `docs/schematic-conventions.md`.

## Tests
```sh
python3 -m unittest discover -s tests   # needs iverilog, otherwise the simulation tests are skipped
node --check frontend/app.js
```

Browser test (needs Node.js and an unpacked draw.io web app). Run it when you change `frontend/`, the drawing output or the draw.io version:
```sh
npm install --prefix tests/browser
npx --prefix tests/browser playwright install chromium
RTL_DRAWIO_DIR=/path/to/drawio node tests/browser/undo.test.mjs
```
GitHub Actions runs the first two; the browser test is run by hand.

## Adding a standard part
Parts for one project belong in its `parts/` folder (see the user guide). A part for everyone:

Create `components/<name>/<name>.sv` (module `<name>`) and `components/<name>/component.json` (ports, parameters, label; see `components/dffe/`). It appears in the palette after a reload. Add its cases to `tests/test_v090.py`; the suite fails for a part without one.
