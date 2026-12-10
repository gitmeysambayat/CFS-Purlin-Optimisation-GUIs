# Design decisions

Each entry records what was decided, why, and what would change it.

1. **One Python engine for browser, CLI and future optimisation.** `cfsdsm.analysis.analyse(spec)` takes and returns JSON-compatible dictionaries. The browser runs it in Pyodide inside a Web Worker; `python -m cfsdsm` runs it locally; an optimiser can import it. No numerical code exists in JavaScript.
2. **pyCUFSM for conventional FSM only.** It matches CUFSM to 7×10⁻⁶. Its section properties and cFSM are not used (see `audit.md`). The vendored copy is unmodified (LGPL).
3. **Own port of CUFSM v5 cFSM** (natural basis, `orth = 1`, `ospace = 1`, `couple = 1`; vector norm for participation). Checked against CUFSM in Octave to about 1×10⁻⁵.
4. **cFSM on a sharp-corner companion model.** With rounded corners each arc node becomes a main node, so the D space absorbs local deformation and classification fails. Pure modes and participation use the same centreline with sharp corners; conventional curves use the rounded model. This follows the CUFSM guidance.
5. **Critical value identification.** Minima of the conventional curve classified by participation; if a mode has no distinct minimum, the conventional curve is read at the pure-mode critical half-wavelength (warning shown).
6. **Global buckling from conventional FSM at the member length**, first mode with dominant global participation (classified on the sharp companion), times C<sub>b</sub> for bending. The closed form (AISI E2 cubic, F2.1) is shown alongside and selectable. Pure G cFSM is not used for design values: under bending it is about 8 % above the conventional and analytical values, also in CUFSM.
7. **Own thin-walled section properties** (A, I, J, C<sub>w</sub>, shear centre) for single-branch sections; checked against closed forms and CUFSM `cutwp`.
8. **DSM edition AISI S100-16** as the validated default. S100-24 compression is offered as experimental; S100-24 flexure is not implemented (it needs the new α<sub>s</sub> terms). No inelastic reserve.
9. **Eurocode kept separate.** `cfsdsm.eurocode` is an explicit placeholder that raises `NotImplementedError`; DSM results are labelled AISI throughout.
10. **Manufacturing rules carry a basis** (`standard`, `manufacturer`, `assumption`) and a `confirmed` flag. All defaults are unconfirmed assumptions copied from cfsopt and can be edited in the GUI or passed in the spec.
11. **Plotly.js 2.35.2 and Pyodide 0.27.7 from jsDelivr**, pinned. The worker loads the repository's own Python files through `buckling-dsm/assets/manifest.json` (regenerate with `python tools/build_manifest.py`; a test checks it).
12. **NumPy pinned below 2.3** for pyCUFSM compatibility; the tested pair is NumPy 2.0.2 and SciPy 1.14.1, the same as Pyodide 0.27.7.
13. **No licence added.** The repository has none; adding one is the author's choice. The vendored pyCUFSM keeps its LGPL licence file.
