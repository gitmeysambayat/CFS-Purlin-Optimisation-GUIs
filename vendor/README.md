# Vendored third-party code

## pycufsm (LGPL-3.0)

`vendor/pycufsm/` is the pure-Python source of [pyCUFSM](https://github.com/brookshsmith/pyCUFSM)
by Brooks H. Smith, a Python port of CUFSM v5.01 (B. W. Schafer et al.).

- Upstream commit: `7e5a25aedff60ea23d76cd64f3d82bede43131fe` (31 October 2026), package version 0.2.0.
- Licence: GNU LGPL v3, see `vendor/pycufsm/LICENSE`.
- Why vendored: PyPI publishes only compiled (CPython) wheels for pycufsm, which cannot be
  installed inside Pyodide. The browser app therefore loads this pure-Python source.
  Local Python use loads the same folder (`cfsdsm/_vendor.py` puts it first on the path),
  because the PyPI release 0.2.0 fails in `cutwp` with NumPy 2. Set `CFSDSM_SYSTEM_PYCUFSM=1`
  to use an installed pycufsm instead.
- Changes: **none to any source line.** Files not needed by the solver were left out:
  the Cython extension (`solve/analysis_c.pyx`; the package falls back to `solve/analysis_p.py`
  automatically), `post/plotters.py` (needs matplotlib), Jupyter notebooks and examples.
  The complete original source is available from the upstream repository at the commit above.

Under the LGPL you may replace this folder with any other compatible version of pyCUFSM.

## What cfsdsm uses from pyCUFSM, and what it replaces

- Used: the conventional finite strip solver (`fsm.strip`, `analysis_p.k_kg_global`).
- Not used: `cutwp` section properties (returns C_w = 0 and zero warping function at this
  commit) and the cFSM routines (`cfsm.py`: pure-mode curves are wrong and `classify` fails).
  cfsdsm has its own section properties and a separate port of the CUFSM v5 cFSM routines,
  both checked against the original CUFSM (see `docs/validation.md`).
