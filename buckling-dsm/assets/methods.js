/* Methods and limitations text shown in the GUI. Kept in step with docs/methods.md. */
window.METHODS_HTML = `
<div class="card">
<h2>What this tool does</h2>
<p>It builds a thin-walled cold-formed steel section, computes its elastic buckling with the finite strip method (FSM) and the constrained finite strip method (cFSM), and turns the critical values into nominal and design resistances with the Direct Strength Method (DSM) of AISI S100. The Python engine (<code>cfsdsm</code>) runs inside your browser with Pyodide; the same package runs on a PC with <code>python -m cfsdsm</code>.</p>
</div>
<div class="card">
<h2>Engines and validation status</h2>
<table>
<tr><th>Part</th><th>Method</th><th>Status</th></tr>
<tr><td>Conventional FSM signature curve</td><td>pyCUFSM 0.2.0 (upstream commit 7e5a25a, LGPL-3.0), unmodified, simply supported ends, one half-wave</td><td><span class="badge good">validated</span> against the original CUFSM v5 run in GNU Octave: largest difference 7×10⁻⁶ on six channel and Z models</td></tr>
<tr><td>cFSM pure L, D, G curves and modal participation</td><td>Own Python port of CUFSM v5 cFSM (natural basis, vector norm). pyCUFSM’s own cFSM gave wrong pure-mode curves and could not classify, so it is not used</td><td><span class="badge good">validated</span> against CUFSM v5: pure modes within 1×10⁻⁵, participation within 0.004 percentage points (sharp corners)</td></tr>
<tr><td>Section properties (A, I, J, C<sub>w</sub>, shear centre)</td><td>Own thin-walled (Vlasov) implementation. pyCUFSM’s cutwp returned C<sub>w</sub> = 0, so it is not used</td><td><span class="badge good">validated</span> against closed-form channel and Z results and CUFSM cutwp</td></tr>
<tr><td>Global buckling at member length</td><td>Conventional FSM at the member length with the chosen end conditions; first mode with dominant G participation. Closed form AISI E2 cubic and F2.1 shown alongside</td><td><span class="badge good">cross-checked</span>: FSM and closed form agree within about 1 to 3 % for the lipped channel; Z closed form F2.1.2-1 is an approximation and differs from FSM</td></tr>
<tr><td>DSM, AISI S100-16</td><td>Chapters E and F (E2, E3.2, E4; F2, F3.2, F4), LRFD and ASD factors</td><td><span class="badge good">validated</span>: identical to Anvilate (MIT) on 2,000 random cases; benchmark against the AISI DSM Design Guide 9CS2.5×059 section</td></tr>
<tr><td>DSM, AISI S100-24</td><td>Compression only, transcribed from AISIS100.jl</td><td><span class="badge warn">experimental</span> not independently checked</td></tr>
<tr><td>Minor-axis bending M<sub>yy</sub></td><td>FSM and DSM flexure curves; no closed-form global check</td><td><span class="badge warn">experimental</span></td></tr>
<tr><td>Manufacturing screen</td><td>Rule list with a basis label per rule</td><td><span class="badge warn">placeholders</span> until a manufacturer confirms the limits</td></tr>
<tr><td>Eurocode EN 1993-1-3</td><td>Separate module reserved</td><td><span class="badge bad">not implemented</span></td></tr>
</table>
</div>
<div class="card">
<h2>How critical values are identified</h2>
<ol>
<li>Rounded corners are meshed with arc elements. The conventional curve uses this model.</li>
<li>cFSM needs sharp corners to separate the mode spaces (with rounded corners every arc node becomes a main node and the D space absorbs local deformation). Pure-mode curves and participation are therefore computed on a sharp-corner companion model with the same centreline. This follows the CUFSM guidance.</li>
<li>Minima of the conventional curve are classified by the participation of their mode (largest of L and D).</li>
<li>If a mode has no distinct conventional minimum, the conventional curve is read at the half-wavelength of the pure-mode minimum and a warning is shown.</li>
<li>Global buckling uses the member length and end conditions, not the signature curve. With S-S ends this is one half-wave of the member length. C<sub>b</sub> multiplies the FSM uniform-moment value.</li>
</ol>
<p>Load factors are ratios to first yield (P<sub>y</sub> = A f<sub>y</sub>; M<sub>y</sub> = S f<sub>y</sub> at the extreme fibre). With “restrained” bending the stress follows M y / I<sub>xx</sub>, as for a purlin restrained by sheeting; otherwise it follows principal-axis bending.</p>
</div>
<div class="card">
<h2>Known limitations</h2>
<ul>
<li>DSM is AISI S100. It is not EN 1993-1-3 and must not be reported as a Eurocode resistance.</li>
<li>No inelastic reserve capacity, shear, web crippling, combined bending and compression, holes, or connection checks.</li>
<li>FSM assumes prismatic members, uniform stress along the length and the chosen end conditions; it does not model moment gradients (use C<sub>b</sub>), sheeting restraint springs or local load introduction.</li>
<li>The pure global cFSM curve under bending sits a few per cent above the conventional value (also in CUFSM), so it is shown for information only.</li>
<li>Branched (non single-branch) custom sections: warping constant and shear centre are not computed; closed-form global checks are then unavailable.</li>
<li>Results depend on mesh density: use at least 2 elements per flat and 4 per corner, and check that refining the mesh changes the result by less than 1 %.</li>
<li>The first page load downloads the Python runtime (about 25 MB, cached afterwards). An analysis takes about 10 to 40 s in the browser.</li>
</ul>
</div>
<div class="card">
<h2>Sources</h2>
<ul>
<li>CUFSM: B.W. Schafer, Johns Hopkins University. Original MATLAB code, cufsm-git commit ab449ce (MIT). <a href="https://github.com/thinwalled/cufsm-git" target="_blank" rel="noopener">github.com/thinwalled/cufsm-git</a></li>
<li>pyCUFSM: <a href="https://github.com/brookshsmith/pyCUFSM" target="_blank" rel="noopener">github.com/brookshsmith/pyCUFSM</a> (LGPL-3.0)</li>
<li>Anvilate (MIT), used as an independent DSM cross-check: <a href="https://github.com/clay-good/anvilate" target="_blank" rel="noopener">github.com/clay-good/anvilate</a></li>
<li>AISIS100.jl (MIT), source of the S100-24 compression expressions: <a href="https://github.com/runtosolve/AISIS100.jl" target="_blank" rel="noopener">github.com/runtosolve/AISIS100.jl</a></li>
<li>AISI S100-16 (reaffirmed 2020), North American Specification for the Design of Cold-Formed Steel Structural Members, Chapters E and F. AISI (2006) Direct Strength Method Design Guide.</li>
</ul>
</div>`;
