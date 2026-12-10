"""Use the vendored, pinned pyCUFSM (repo ``vendor/pycufsm``) when it is present.

PyPI's pycufsm 0.2.0 fails with NumPy 2 in ``cutwp.prop2``; the vendored copy is the upstream
commit recorded in ``vendor/README.md``, which fixes this and is also what the browser app
runs. Set the environment variable ``CFSDSM_SYSTEM_PYCUFSM=1`` to use an installed pycufsm
instead.
"""
import os
import sys
from pathlib import Path

_VENDOR = Path(__file__).resolve().parents[3] / "vendor"
if not os.environ.get("CFSDSM_SYSTEM_PYCUFSM") and (_VENDOR / "pycufsm").is_dir():
    if str(_VENDOR) not in sys.path:
        sys.path.insert(0, str(_VENDOR))
