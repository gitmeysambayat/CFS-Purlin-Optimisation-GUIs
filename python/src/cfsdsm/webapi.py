"""Thin JSON-string API used by the browser worker (and handy for scripting).

Every function takes and returns JSON text so the JavaScript side never touches Python
objects. Nothing here does numerical work of its own.
"""
from __future__ import annotations

import json

from . import __version__, analysis, geometry, io


def _j(x) -> str:
    return json.dumps(analysis._clean(x))


def families() -> str:
    return _j({
        "version": __version__,
        "families": {k: {"label": v["label"], "params": v["params"], "oto": v["oto"] is not None}
                     for k, v in geometry.FAMILIES.items()},
        "default_spec": analysis.DEFAULT_SPEC,
    })


def section(spec_json: str) -> str:
    return _j(analysis.section_only(json.loads(spec_json)))


def analyse(spec_json: str, progress=None) -> str:
    return _j(analysis.analyse(json.loads(spec_json), progress=progress))


def import_section(text: str, fmt: str, t: float) -> str:
    fmt = fmt.lower()
    if fmt == "json":
        d = json.loads(text)
        if "section" in d and isinstance(d["section"], dict) and "nodes" not in d:
            return _j({"spec": d})  # a full analysis spec
        sec = io.section_from_json(text)
    elif fmt == "csv":
        sec = io.section_from_csv(text, t=t)
    elif fmt == "dxf":
        sec = io.section_from_dxf(text, t=t)
    else:
        raise ValueError(f"Unknown format {fmt}")
    return _j({"custom": {"nodes": sec.nodes.tolist(), "elements": sec.elements.tolist(), "name": sec.name}})


def export_section(spec_json: str, fmt: str) -> str:
    spec = analysis._merge(analysis.DEFAULT_SPEC, json.loads(spec_json))
    sec = analysis.build_section(spec["section"])
    fmt = fmt.lower()
    if fmt == "json":
        return io.section_to_json(sec)
    if fmt == "csv":
        return io.section_to_csv(sec)
    if fmt == "dxf":
        return io.section_to_dxf(sec)
    raise ValueError(f"Unknown format {fmt}")


def curves_csv(action_result_json: str) -> str:
    return io.curves_to_csv(json.loads(action_result_json))
