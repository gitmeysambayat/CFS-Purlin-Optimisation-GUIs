# Cold-formed steel purlin optimisation tools

Browser tools by **Meysam Bayat** for exploring finite-element-driven, code-screened shape optimisation of cold-formed steel zed purlins.

**[Open the tools](https://gitmeysambayat.github.io/CFS-Purlin-Optimisation-GUIs/)**

## Tools

| Tool | What you can do | Implementation |
| --- | --- | --- |
| [Section explorer](https://gitmeysambayat.github.io/CFS-Purlin-Optimisation-GUIs/section-explorer/) | Change depth, flange, lip and gauge; see the section, mass, EN 1993-1-3 moment estimate and every check; compare all 5,832 buildable candidates. | [Precomputed grid and JavaScript/SVG](section-explorer) |
| [Buckling and DSM](https://gitmeysambayat.github.io/CFS-Purlin-Optimisation-GUIs/buckling-dsm/) **new** | Build any cold-formed section (C, Z, sigma, hat, stiffened, custom nodes), get finite strip signature curves with pure local, distortional and global modes, click a point to see and animate its buckled shape in 2D or 3D, and get AISI S100-16 DSM resistances with every equation. Compare sections side by side (DSM detail, Δ against a reference, saved comparison sets) and export a report. | [Python engine `cfsdsm`](python) run in the browser with Pyodide; [validation](docs/validation.md) |
| [Validation viewer](https://gitmeysambayat.github.io/CFS-Purlin-Optimisation-GUIs/validation/) | Compare the Abaqus model with published tests and the code estimate, and see how modelling choices move the result. | [Published test values, own FE runs, JavaScript/SVG](validation) |
| Design-loop explorer | Every FE candidate as mass against moment, with the surrogate's confidence. | Coming after the current campaign |
| Adaptive vs fixed comparison | Search efficiency of the surrogate-guided loop against an equal-budget fixed sample. | Coming after the current campaign |

## Run the tools on your own PC

The tools are static pages, so after pulling the repository with GitHub Desktop:

1. Open a terminal in the repository folder (GitHub Desktop: Repository, Open in Command Prompt).
2. Run `python -m http.server 8000`.
3. Open http://localhost:8000/ in a browser.

The buckling and DSM tool needs an internet connection the first time, to download the Python runtime (Pyodide) and Plotly from jsDelivr; the browser then caches them. Opening `index.html` directly from the file system does not work for this tool, because browsers block the background worker on `file://` pages.

To use the engine without a browser (command line, scripts, optimisation), see [python/README.md](python/README.md).

## Buckling and DSM tool: methods and status

- Elastic buckling: [pyCUFSM](https://github.com/brookshsmith/pyCUFSM) (LGPL-3.0, vendored unmodified in `vendor/`) for the conventional finite strip method, and a Python port of the CUFSM v5 constrained FSM for pure modes and modal identification. Both match the original CUFSM run in GNU Octave to about 1×10⁻⁵.
- Design: AISI S100-16 Direct Strength Method, identical to the independent Anvilate implementation on 2,000 cases. This is **not** EN 1993-1-3; the Eurocode module is reserved but not implemented.
- Documents: [audit](docs/audit.md), [decisions](docs/decisions.md), [validation](docs/validation.md), [limitations](docs/limitations.md), [integration with cfsopt](docs/integration.md).

## Data and scope

The section explorer shows 5,832 candidates of a stiffened zed: depth 145-200 mm, top flange 60-76 mm, top lip 12-20 mm, gauges 1.2-2.0 mm, with the other dimensions, steel (f<sub>y</sub> 520 MPa) and lip angle held at the validated reference Z-W170T1.6. Mass and M<sub>y</sub> come from the exact section used in the FE model. M<sub>c,Rd</sub> is an EN 1993-1-3 effective-section screening estimate, and the manufacturing limits are placeholders.

The FE model predicts the published peak moments within -3.0% (Z-W170T1.6) and -4.5% (Z-W145T1.5, an independent check). Screening estimates and thresholds rank candidates; they are not proof of an optimum or of design compliance.

## Research sources

- Nguyen, V. B., Pham, C. H., Cartwright, B. and English, M. A. (2017). Design of new cold rolled purlins by experimental testing and Direct Strength Method. *Thin-Walled Structures* 118, 105-112. Published test values only are quoted; no figures or curves are reproduced.
- Access Steel SX022a-EN-EU worked example, used to check the effective-section calculation.

The research code (Abaqus model generator, screening module and surrogate-guided search) is not included in this repository.

## Credits and reuse

No repository-wide licence is provided. Obtain the author's permission before redistributing code, data or images. Research prototype, not for design.
