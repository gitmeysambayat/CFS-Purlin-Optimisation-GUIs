# Limitations

The same text is shown in the tool under “Methods and limitations”.

- **Not Eurocode.** DSM results follow AISI S100-16. They are not EN 1993-1-3 resistances. The Eurocode module is a placeholder.
- **Not checked by this tool:** inelastic reserve, shear, web crippling, combined bending and compression, bending about both axes, holes, connections, sheeting restraint and moment gradient other than through C<sub>b</sub>.
- **FSM assumptions:** prismatic member, uniform stress along the length, linear elastic material, chosen end conditions. End conditions other than S-S use pyCUFSM's general solution and are not separately validated.
- **cFSM:** run on a sharp-corner companion model; participation for rounded corners is therefore that of the sharp model. Pure G under bending is shown for information only.
- **Custom sections:** branched sections (more than two elements at a node) get no warping constant or shear centre, so the closed-form global checks are unavailable and cFSM may not classify.
- **Manufacturing screen:** all limits are unconfirmed placeholders.
- **Experimental:** AISI S100-24 compression, M<sub>yy</sub>.
- **Performance:** first page load downloads about 25 MB (Pyodide, NumPy, SciPy), then it is cached; an analysis takes 10 to 40 s in the browser.
- Research prototype, not for design without independent checking.
