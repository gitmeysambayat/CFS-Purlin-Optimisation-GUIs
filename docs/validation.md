# Validation

Run all checks with `cd python && python -m pytest -q` (42 tests, about 25 s). Values below were measured on 9 December 2026 with NumPy 2.0.2 and SciPy 1.14.1. The browser (Pyodide) gives the same results to about 1×10⁻⁹.

Targets from the brief: 1 % on buckling loads, 2 % on critical half-wavelengths, 1 % on DSM strengths.

## 1. Finite strip method against the original CUFSM v5

Reference: CUFSM v5 (cufsm-git ab449ce) run in GNU Octave 8.4 (`python/validation/reference/cufsm_octave/`, script `run_cufsm.m`). Six models: lipped channel under P and M<sub>xx</sub> with sharp and rounded corners, lipped Z under M<sub>xx</sub> with sharp and rounded corners; 30 half-wavelengths each.

| Quantity | Largest relative difference | Status |
| --- | --- | --- |
| Conventional FSM load factor (pyCUFSM via cfsdsm) | 7.3×10⁻⁶ | pass |
| cFSM pure L and D (own port) | 1×10⁻⁵ | pass |
| cFSM pure G, sharp corners | 9×10⁻⁶ | pass |
| cFSM pure G, rounded corners, bending | not compared | numerically sensitive in both codes; not used for design |
| Modal participation G, D, L, O | 0.004 percentage points | pass |

Also checked: conventional curve against the curve stored in CUFSM's own example file `cwlip_Mx.mat` (difference 4.6×10⁻⁵, limited by the rounding of the stored coordinates).

## 2. Section properties against closed forms

Plain channel A, I<sub>xx</sub>, J, shear centre and C<sub>w</sub> = t b³h²(3b+2h)/(12(6b+h)), and plain Z C<sub>w</sub> = t b³h²(b+2h)/(12(2b+h)), all exact to rounding. C<sub>w</sub> and shear centre also match CUFSM `cutwp` to 1×10⁻⁷.

## 3. Global buckling

- Column cubic (AISI E2) matches the hand E2.2 calculation exactly (test). Note: a coupling error in the first version of the cubic (shear-centre offset paired with the wrong flexural term) was found by this cross-check and fixed before release.
- Lipped C 200×65×18×1.5, L = 3000 mm, S-S: FSM global P<sub>cre</sub> 65.07 kN against closed form 65.31 kN (0.4 %); M<sub>cre</sub> 6.35 against 6.42 kN·m (1.1 %).
- Lateral-torsional buckling of a lipped channel, F2.1.1-1 against FSM at 400 in: 0.0552 and 0.0552.
- Lipped Z: AISI F2.1.2-1 is an approximation and gives 0.0777 against FSM 0.0526. FSM is the default.

## 4. DSM equations

- Hand checks at the curve anchor points (tests).
- Anvilate (MIT) independent implementation: identical (largest difference 0.0) on 2,000 random cases covering every branch, compression and flexure (`python/validation/dsm_vs_anvilate.py`).

## 5. Benchmark section from the AISI DSM Design Guide (2006)

9CS2.5×059, F<sub>y</sub> = 55 ksi, rounded corners. Guide values are read from published curves to two figures.

| Quantity | cfsdsm | Guide |
| --- | --- | --- |
| M<sub>crℓ</sub>/M<sub>y</sub> at L<sub>cr</sub> | 0.668 at 4.86 in | 0.67 at 5.0 in |
| M<sub>crd</sub>/M<sub>y</sub> | 0.851 at 25.4 in | 0.85 at 26.6 in |
| P<sub>crℓ</sub>/P<sub>y</sub> | 0.124 at 6.68 in | 0.12 at 6.6 in |
| P<sub>crd</sub>/P<sub>y</sub> | 0.279 at 31.0 in | 0.27 at 28.5 in |

P<sub>crd</sub> has no distinct conventional minimum, so it is read at the pure-D critical length; the guide reads the curve by eye. Half-wavelengths differ by up to 9 % for this indistinct minimum, while the load agrees within the reading precision.

## 6. Mesh sensitivity (lipped C 200×65×18×1.5, r = 3)

| Flat element, elements per corner | Nodes | P<sub>crℓ</sub>/P<sub>y</sub> | P<sub>crd</sub>/P<sub>y</sub> | M<sub>crℓ</sub>/M<sub>y</sub> | M<sub>crd</sub>/M<sub>y</sub> |
| --- | --- | --- | --- | --- | --- |
| 20 mm, 2 | 29 | 0.1694 | 0.3770 | 0.8840 | 0.9381 |
| 10 mm, 4 (default) | 53 | 0.1690 | 0.3897 | 0.8808 | 0.9368 |
| 5 mm, 4 | 86 | 0.1690 | 0.3893 | 0.8808 | 0.9355 |

The default mesh is within 0.2 % of the finer one; the coarse mesh misses the distortional value by 3 %.

## 7. Browser application

`tools/gui_smoke_test.js` (Playwright) loads the page, runs compression and bending analyses, opens 2D and 3D mode views, animates, adds a comparison entry, imports a CSV section and downloads the report, curves and spec. It passed with no console errors in headless Chromium. Browser analysis time: about 18 to 22 s for two actions with 50 half-wavelengths.

## Not validated

AISI S100-24 compression (experimental), minor-axis bending M<sub>yy</sub>, end conditions other than S-S (pyCUFSM's general boundary conditions are used as they are, not checked here), custom branched sections, and the manufacturing screen limits.
