/* Background worker: runs the cfsdsm Python package in Pyodide so the page never freezes.
 *
 * Messages in:  {id, cmd: "families"|"section"|"analyse"|"import"|"export"|"curves_csv", ...}
 * Messages out: {type: "status"|"progress"|"result"|"error", id, ...}
 *
 * The Python files are fetched from this repository (paths in manifest.json), so the
 * browser runs exactly the code that the tests check. Pyodide itself comes from the
 * jsDelivr CDN; PYODIDE_BASE can be changed to a self-hosted copy.
 */
const PYODIDE_VERSION = "0.27.7";
const PYODIDE_BASE = self.PYODIDE_BASE_OVERRIDE || `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const REPO_ROOT = new URL("../../", self.location.href); // buckling-dsm/assets/ -> repo root
const HOME = "/home/pyodide/";

let py = null;
let api = null;
let currentId = null;

function status(msg) { postMessage({ type: "status", msg }); }

self.cfsdsmProgress = (msg, frac) => postMessage({ type: "progress", id: currentId, msg, frac });

async function boot() {
  status("Loading Python runtime (Pyodide " + PYODIDE_VERSION + ")…");
  importScripts(PYODIDE_BASE + "pyodide.js");
  py = await loadPyodide({ indexURL: PYODIDE_BASE });
  status("Loading NumPy and SciPy…");
  await py.loadPackage(["numpy", "scipy"]);
  status("Loading cfsdsm and pyCUFSM source…");
  const man = await (await fetch(new URL("manifest.json", self.location.href), { cache: "no-cache" })).json();
  await Promise.all(man.files.map(async (rel) => {
    const r = await fetch(new URL(rel, REPO_ROOT), { cache: "no-cache" });
    if (!r.ok) throw new Error("Could not fetch " + rel + " (" + r.status + ")");
    const txt = await r.text();
    const dst = HOME + rel;
    py.FS.mkdirTree(dst.substring(0, dst.lastIndexOf("/")));
    py.FS.writeFile(dst, txt);
  }));
  py.runPython(`
import sys
sys.path.insert(0, "${HOME}python/src")
from cfsdsm import webapi
`);
  api = py.globals.get("webapi");
  status("ready");
  return true;
}

const ready = boot().catch((e) => { postMessage({ type: "fatal", msg: String(e && e.message || e) }); throw e; });

self.onmessage = async (ev) => {
  const m = ev.data;
  try {
    await ready;
  } catch (e) {
    postMessage({ type: "error", id: m.id, msg: "Python runtime failed to load: " + e });
    return;
  }
  currentId = m.id;
  try {
    let out;
    switch (m.cmd) {
      case "families": out = api.families(); break;
      case "section": out = api.section(JSON.stringify(m.spec)); break;
      case "analyse": {
        const prog = py.runPython("lambda m, f: __import__('js').cfsdsmProgress(m, f)");
        out = api.analyse(JSON.stringify(m.spec), prog);
        prog.destroy();
        break;
      }
      case "import": out = api.import_section(m.text, m.fmt, m.t); break;
      case "export": out = api.export_section(JSON.stringify(m.spec), m.fmt); postMessage({ type: "result", id: m.id, text: out }); return;
      case "curves_csv": out = api.curves_csv(JSON.stringify(m.result)); postMessage({ type: "result", id: m.id, text: out }); return;
      default: throw new Error("Unknown command " + m.cmd);
    }
    postMessage({ type: "result", id: m.id, json: out });
  } catch (e) {
    let msg = String(e && e.message || e);
    const k = msg.lastIndexOf("Error:");
    if (msg.includes("Traceback") && k >= 0) msg = msg.substring(msg.lastIndexOf("\n", k) + 1).trim();
    postMessage({ type: "error", id: m.id, msg });
  } finally {
    currentId = null;
  }
};
