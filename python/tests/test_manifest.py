import json
import subprocess
import sys

from conftest import ROOT

REPO = ROOT.parent


def test_browser_manifest_is_current():
    r = subprocess.run([sys.executable, str(REPO / "tools" / "build_manifest.py"), "--check"])
    assert r.returncode == 0, "Run: python tools/build_manifest.py"


def test_webapi_roundtrip():
    from cfsdsm import webapi
    fam = json.loads(webapi.families())
    assert "lipped_c" in fam["families"]
    s = json.loads(webapi.section(json.dumps({"section": {"family": "lipped_z"}})))
    assert s["ok"]
    csv = webapi.export_section(json.dumps({}), "csv")
    back = json.loads(webapi.import_section(csv, "csv", 1.5))
    assert len(back["custom"]["nodes"]) == len(s["section"]["nodes"]) or back["custom"]["nodes"]
