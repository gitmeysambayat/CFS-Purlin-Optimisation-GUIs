"""EN 1993-1-3 (Eurocode 3, cold-formed members) module: NOT IMPLEMENTED.

This package is a deliberate placeholder so that Eurocode design checks stay separate from
the AISI S100 Direct Strength Method in ``cfsdsm.dsm``. The DSM is not part of EN 1993-1-3
(2006) and its results must not be reported as Eurocode resistances.

Planned interface (not yet written):

* ``effective_section(sec, mat, action)``: effective widths (EN 1993-1-5 4.4) and
  distortional buckling of edge and intermediate stiffeners (EN 1993-1-3 5.5.3), iterated.
* ``resistance(sec, mat, member, action)``: cross-section and member resistances with the
  partial factors of the chosen National Annex.

Every function here raises ``NotImplementedError`` until it is written and validated.
"""

STATUS = "not implemented"


def resistance(*_args, **_kwargs):
    raise NotImplementedError("EN 1993-1-3 checks are not implemented in cfsdsm (see docs/limitations.md).")
