"""Write buckling-dsm/assets/manifest.json: the Python files the browser worker loads.

Run after adding or removing a Python file:  python tools/build_manifest.py
(tests/test_manifest.py fails if the manifest is out of date.)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "buckling-dsm" / "assets" / "manifest.json"
DIRS = [("python/src/cfsdsm", "python/src/cfsdsm"), ("vendor/pycufsm", "vendor/pycufsm")]


def build() -> dict:
    files = []
    for src, dst in DIRS:
        for p in sorted((ROOT / src).rglob("*.py")):
            if "__pycache__" in p.parts or "tests" in p.parts:
                continue
            rel = p.relative_to(ROOT).as_posix()
            files.append(rel)
    return {"files": files, "packages": ["numpy", "scipy"], "pyodide": "0.27.7"}


if __name__ == "__main__":
    m = build()
    if "--check" in sys.argv:
        cur = json.loads(OUT.read_text()) if OUT.exists() else None
        sys.exit(0 if cur == m else 1)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(m, indent=1) + "\n")
    print(f"wrote {OUT.relative_to(ROOT)} ({len(m['files'])} files)")
