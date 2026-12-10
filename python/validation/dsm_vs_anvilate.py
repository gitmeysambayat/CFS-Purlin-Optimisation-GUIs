"""Cross-check cfsdsm.dsm (AISI S100-16 DSM) against Anvilate's independent implementation.

Anvilate (https://github.com/clay-good/anvilate, MIT) implements the same S100 DSM curves
in ``anvilate.analysis.cold_formed_steel``. This script draws random elastic buckling
ratios covering every branch of every curve and compares the nominal strengths.

Run:  python validation/dsm_vs_anvilate.py   (needs ``pip install anvilate`` from source)
"""
import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from cfsdsm import dsm  # noqa: E402

try:
    from anvilate.analysis.cold_formed_steel import ElasticBuckling, dsm_compression_strength, dsm_flexural_strength
    from anvilate.units import Quantity
except ImportError:  # pragma: no cover
    print("anvilate not installed; skipping")
    sys.exit(0)


def q(v, u):
    return Quantity(magnitude=v, unit=u)


def run(n=2000, seed=1):
    rnd = random.Random(seed)
    worst = {"compression": 0.0, "flexure": 0.0}
    gov_mismatch = 0
    for _ in range(n):
        Py = 100.0
        r = [10 ** rnd.uniform(-1.3, 1.3) for _ in range(3)]
        Pcrl, Pcrd, Pcre = (Py * x for x in r)
        mine = dsm.compression(Py, Pcrl, Pcrd, Pcre)
        eb = ElasticBuckling(local=q(Pcrl, "kN"), distortional=q(Pcrd, "kN"), global_=q(Pcre, "kN"), source="test")
        th = dsm_compression_strength(yield_load=q(Py, "kN"), elastic_buckling=eb)
        a = th.nominal.to("kN").magnitude
        worst["compression"] = max(worst["compression"], abs(mine.Rn - a) / a)
        My = 50.0
        Mcrl, Mcrd, Mcre = (My * x for x in r)
        mine = dsm.flexure(My, Mcrl, Mcrd, Mcre)
        eb = ElasticBuckling(local=q(Mcrl, "kN*m"), distortional=q(Mcrd, "kN*m"), global_=q(Mcre, "kN*m"), source="test")
        th = dsm_flexural_strength(yield_moment=q(My, "kN*m"), elastic_buckling=eb)
        a = th.nominal.to("kN*m").magnitude
        worst["flexure"] = max(worst["flexure"], abs(mine.Rn - a) / a)
    return {"cases": n, "max_relative_difference": worst}


if __name__ == "__main__":
    res = run()
    print(json.dumps(res, indent=2))
    out = Path(__file__).with_name("results") / "dsm_vs_anvilate.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(res, indent=2))
    ok = all(v < 1e-9 for v in res["max_relative_difference"].values())
    sys.exit(0 if ok else 1)
