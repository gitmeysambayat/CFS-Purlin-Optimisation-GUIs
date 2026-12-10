# Audit of repositories and libraries (December 2026)

Inspected before building. Commits are the ones cloned and tested.

## This project

| Repository | Content | Used for |
| --- | --- | --- |
| `CFS-Purlin-Optimisation-GUIs` (this repo) | Section explorer and validation viewer for the stiffened zed (EN 1993-1-3 screen, precomputed). | Kept unchanged. The new tool sits in `buckling-dsm/` with its engine in `python/`. |
| `cfsopt` (private) | Abaqus model generator, EN 1993-1-3 screening, placeholder manufacturing rules, surrogate search. | Geometry convention of the stiffened zed (`models/zed4pb.py`) and the manufacturing rule list were reproduced in `cfsdsm`. Not modified. |
| `rws-phd-thesis-guis` (read only) | Four thesis GUIs. | Visual style and logos. |

## Numerical libraries

| Library | Licence | Finding | Decision |
| --- | --- | --- | --- |
| [pyCUFSM](https://github.com/brookshsmith/pyCUFSM) 0.2.0, commit 7e5a25a | LGPL-3.0 | Conventional FSM matches CUFSM v5 (max difference 7×10⁻⁶). PyPI ships only compiled wheels (not loadable in Pyodide), and 0.2.0 on PyPI fails in `cutwp` with NumPy 2. `cutwp` returns C<sub>w</sub> = 0. The cFSM port has indexing errors (0- and 1-based DOFs, slice concatenation): pure-mode curves are wrong and `classify` cannot run. Some code fails with NumPy ≥ 2.3 (`int()` of arrays). | Vendored unmodified in `vendor/pycufsm` for the conventional solver only. NumPy pinned below 2.3 (Pyodide 0.27.7 ships 2.0.2). |
| [CUFSM](https://github.com/thinwalled/cufsm-git) v5, commit ab449ce | MIT | Reference implementation (MATLAB). Runs in GNU Octave 8.4 after replacing `eigs` by `eig` and stubbing `waitbar`. | Used as the reference for all FSM and cFSM checks. Its cFSM routines were ported to Python (`cfsdsm/cfsm.py`). |
| [Anvilate](https://github.com/clay-good/anvilate), commit 882a48c | MIT | Independent AISI S100 DSM compression and flexure functions. | Cross-check of `cfsdsm.dsm` (identical on 2,000 random cases). |
| [AISIS100.jl](https://github.com/runtosolve/AISIS100.jl), commit df701b0 | MIT | Julia DSM for S100-16 and S100-24. Julia could not be installed here, so it was read, not run. | Source of the experimental S100-24 compression expressions. |
| [StructureLab_CFS](https://github.com/Beicker29/StructureLab_CFS), commit 7bf6d68 | none stated | Compression-only DSM app (Spanish). No licence, so no code reused. | Reference only. |

## Deployment options considered

| Option | Cost | Verdict |
| --- | --- | --- |
| GitHub Pages + Pyodide in a Web Worker | free | **Chosen.** Same Python code as the tests; checked under Node and headless Chromium. First load about 25 MB, cached. |
| Python server (Flask, Streamlit) | needs hosting | Rejected for the zero-cost and no-install constraints; the CLI covers local batch use. |
| Rewrite in JavaScript | free | Rejected: duplicates validated numerics and doubles the maintenance. |
