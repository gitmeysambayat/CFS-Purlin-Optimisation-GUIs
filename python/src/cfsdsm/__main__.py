"""Command line: ``python -m cfsdsm spec.json [-o result.json] [--csv-dir DIR]``.

Without a spec file the default lipped channel is analysed. ``--print-default`` writes the
default spec so it can be edited.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import analysis, io


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="cfsdsm", description="FSM/cFSM buckling and AISI DSM for thin-walled sections")
    ap.add_argument("spec", nargs="?", help="JSON spec (see --print-default)")
    ap.add_argument("-o", "--output", help="write the full JSON result here")
    ap.add_argument("--csv-dir", help="write signature curves as CSV files to this folder")
    ap.add_argument("--print-default", action="store_true", help="print the default spec and exit")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    if a.print_default:
        print(json.dumps(analysis.DEFAULT_SPEC, indent=1))
        return 0
    spec = json.loads(Path(a.spec).read_text()) if a.spec else {}

    def prog(msg, frac):
        if not a.quiet:
            print(f"[{frac * 100:5.1f}%] {msg}", file=sys.stderr)

    res = analysis.analyse(spec, progress=prog)
    if not res.get("ok", True) or "error" in res:
        print(json.dumps({"error": res.get("error"), "checks": res.get("checks")}, indent=1))
        return 1
    if a.output:
        Path(a.output).write_text(json.dumps(res))
    if a.csv_dir:
        d = Path(a.csv_dir)
        d.mkdir(parents=True, exist_ok=True)
        for act, r in res["actions"].items():
            (d / f"signature_{act}.csv").write_text(io.curves_to_csv(r))
    for act, r in res["actions"].items():
        d = r["dsm"]
        if "error" in d:
            print(f"{act}: {d['error']}")
            continue
        unit = "N" if act == "P" else "N mm"
        print(f"{act}: Rn = {d['Rn']:.4g} {unit} ({d['governing_mode']}); LRFD {d['design']['LRFD']['value']:.4g}; "
              f"ASD {d['design']['ASD']['value']:.4g}  [{d['edition']}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
