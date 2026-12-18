# Designing a circuit with the person
If the person wants to design, read or change a circuit (not LogicQuill itself), read docs/ai-guide.md first and work through `python3 logicquill.py`. LogicQuill must be running (`./start.sh`) with a drawing open in the browser. To explain how to use LogicQuill, use README.md and docs/usage-ja.md. The development rules below do not apply to that work.

# Development rules
Keep structural IR independent of UI and draw.io adapter. Reuse actual versioned RTL files; never substitute JavaScript behavioral models for simulation. Record test evidence per component and configuration; do not claim verified IP without evidence. Preserve draw.io interoperability and standard schematic conventions. Add tests for each change. Prioritize actual Icarus integration test, component unit tests, draw.io roundtrip interoperability, robust file persistence, waveform stimulus editing, then Verilator backend. Do not use proprietary company assets.
