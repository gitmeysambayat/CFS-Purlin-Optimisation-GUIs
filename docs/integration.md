# Using cfsdsm from cfsopt and future tools

All numerical modules run without the GUI. Example for the stiffened zed used in cfsopt:

```python
import sys; sys.path.insert(0, "path/to/CFS-Purlin-Optimisation-GUIs/python/src")
from cfsdsm import analysis

spec = {
    "section": {"family": "stiffened_zed", "params": {"H": 168.4, "B": 67.48}, "t": 1.6, "r": 3.0},
    "material": {"fy": 520.0},
    "actions": ["Mxx"],
    "analysis": {"n_lengths": 40, "pure_modes": "LD"},
    "member": {"length": 6000.0, "braced": True},
}
res = analysis.analyse(spec)
print(res["actions"]["Mxx"]["dsm"]["Rn"])  # N mm
```

Fast screening (geometry, properties, manufacturing only, milliseconds): `analysis.section_only(spec)`.

Planned extensions, not built yet:

- **Optimisation:** wrap `analyse` as the objective or constraint function; pass `pure_modes=""` and fewer half-wavelengths for speed, and confirm the final design with the full settings.
- **Machine learning:** `analyse` output is JSON, so batches can be written straight to a table of inputs and critical values for surrogate training.
- **Abaqus:** `Section.nodes`, `Section.elements` and `io.section_to_dxf` give the centreline geometry for a shell model generator; signature curve mode shapes (`signature.shapes`) can seed imperfections.
