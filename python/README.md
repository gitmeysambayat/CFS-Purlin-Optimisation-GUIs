# cfsdsm: section geometry, FSM/cFSM buckling and AISI DSM

The engine behind the browser tool `buckling-dsm/`. Pure Python (NumPy, SciPy); the same code runs in the browser through Pyodide.

## Install (Windows, macOS or Linux)

From the repository root, after pulling it with GitHub Desktop:

```
cd python
python -m venv .venv
.venv\Scripts\activate          (Windows)   or   source .venv/bin/activate   (macOS, Linux)
pip install -e .[test]
```

NumPy is kept below 2.3 because parts of pyCUFSM fail with newer NumPy. The vendored pyCUFSM in `../vendor` is used automatically.

## Use

```
python -m cfsdsm --print-default > spec.json     # edit the section, material, member and actions
python -m cfsdsm spec.json -o result.json --csv-dir curves
python -m pytest -q                              # 42 validation and regression tests
```

From Python: `from cfsdsm import analysis; analysis.analyse(spec)` (see `../docs/integration.md`).

## Modules

| Module | Purpose |
| --- | --- |
| `geometry` | Parametric families (C, Z, lipped, sigma, hat, stiffened, return lips, cfsopt stiffened zed), rounded-corner meshing, custom sections, geometry checks |
| `properties` | Thin-walled section properties including C<sub>w</sub> and shear centre |
| `fsm` | Signature curves (pyCUFSM), cFSM pure modes and participation, critical point identification, global buckling at the member length, mode shapes |
| `cfsm` | Port of the CUFSM v5 constrained FSM routines |
| `global_buckling` | AISI closed-form column and beam global buckling |
| `dsm` | AISI S100-16 DSM compression and flexure with equation trace (S100-24 compression experimental) |
| `manufacturing` | Roll-forming screen with rule basis labels |
| `io` | JSON, CSV and DXF section import and export; curve CSV |
| `analysis` | One-call pipeline used by the GUI and CLI |
| `eurocode` | Placeholder: EN 1993-1-3 is not implemented |
