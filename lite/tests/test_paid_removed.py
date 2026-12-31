"""Guard tests: paid-only pre-committed proof criteria (set-proof / Proof Gate) must not come back in Lite.

Checks imports, behavior, the source tree, and the built wheel/sdist in dist/ (when present).
Symbol names are assembled from pieces so this file itself never contains them.
"""
import importlib
import io
import json
import os
import pkgutil
import re
import shutil
import tarfile
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "hypothesis_swarm_lite"
SETTER = "set_proof" + "_criteria"
GATE = "proof_criteria" + "_gate"
REMOVED = (SETTER, GATE)
# definitions, attribute access, imports and calls of the removed functions
REMOVED_RE = [(s, re.compile(r"(?<![A-Za-z0-9_])" + re.escape(s) + r"\s*\(")) for s in REMOVED] + \
             [(s, re.compile(r"\." + re.escape(s) + r"(?![A-Za-z0-9_])")) for s in REMOVED] + \
             [(s, re.compile(r"^\s*(?:from\s+\S+\s+)?import\s+.*(?<![A-Za-z0-9_])" + re.escape(s) + r"(?![A-Za-z0-9_])", re.M)) for s in REMOVED]


def scan_text(name, text):
    return sorted(set("%s: %s" % (name, s) for s, rx in REMOVED_RE if rx.search(text)))


def scan_archive(path):
    leaks = []
    if path.endswith(".whl"):
        with zipfile.ZipFile(path) as z:
            items = [(i.filename, z.read(i)) for i in z.infolist() if not i.is_dir()]
    else:
        with tarfile.open(path, "r:*") as t:
            items = [(m.name, t.extractfile(m).read()) for m in t.getmembers() if m.isfile()]
    for name, data in items:
        leaks += scan_text(os.path.basename(path) + "!" + name, data.decode("utf-8", "replace"))
    return len(items), leaks


class PaidProofCriteriaRemoved(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="hs-paid-removed-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _seeded(self):
        from hypothesis_swarm_lite.cli import main
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--root", self.tmp, "seed"]), 0)
            self.assertEqual(main(["--root", self.tmp, "run", "--cycles", "1"]), 0)
        gs = importlib.import_module(PKG + ".graph_store")
        return gs.GraphStore(self.tmp).load()

    def test_removed_symbols_not_importable(self):
        pkg = importlib.import_module(PKG)
        mods = [pkg]
        for info in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
            if not info.name.endswith(".__main__"):
                mods.append(importlib.import_module(info.name))
        leaks = ["%s.%s" % (m.__name__, s) for m in mods for s in REMOVED if hasattr(m, s)]
        gs = importlib.import_module(PKG + ".graph_store")
        leaks += ["GraphStore." + s for s in REMOVED if hasattr(gs.GraphStore, s)]
        self.assertEqual(leaks, [])

    def test_seed_and_proposal_cannot_set_proof_criteria(self):
        store = self._seeded()
        h = store.propose_hypothesis("A brand new scheduling idea about buffer length and context switches",
                                     enforce_novelty=False,
                                     **{"proof_criteria": "buffer of 10 minutes", "proof_criteria_locked": True})
        self.assertEqual(h.get("proof_criteria", ""), "")
        self.assertFalse(h.get("proof_criteria_locked", False))

    def test_note_edits_cannot_set_proof_criteria(self):
        store = self._seeded()
        hid = store.nodes_of_type("hypothesis")[0]["id"]
        path = os.path.join(store.nodes_dir, hid + ".md")
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        text = text.replace('proof_criteria: ""', 'proof_criteria: "must finish 90% of tasks"')
        text = text.replace("proof_criteria_locked: false", "proof_criteria_locked: true")
        self.assertIn("must finish 90% of tasks", text)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        store.sync_from_markdown()
        store.save()
        h = store.get(hid)
        self.assertEqual(str(h.get("proof_criteria") or ""), "")
        self.assertFalse(h.get("proof_criteria_locked", False))

    def _locked_graph(self):
        store = self._seeded()
        hid = store.nodes_of_type("hypothesis")[0]["id"]
        gp = os.path.join(store.data_dir, "graph.json")
        store.save()
        with open(gp, encoding="utf-8") as fh:
            g = json.load(fh)
        nodes = g["nodes"]
        items = nodes.values() if isinstance(nodes, dict) else nodes
        for n in items:
            if n.get("id") == hid:
                n["proof_criteria"] = "a criterion no evidence addresses: zzqqxx"
                n["proof_criteria_locked"] = True
                n["confidence"] = 0.95
                n["status"] = "supported"
        with open(gp, "w", encoding="utf-8") as fh:
            json.dump(g, fh)
        return hid

    def test_stored_locked_criteria_do_not_gate_status_or_harvest(self):
        hid = self._locked_graph()
        gs = importlib.import_module(PKG + ".graph_store")
        swarm = importlib.import_module(PKG + ".swarm")
        harvest = importlib.import_module(PKG + ".harvest")
        store = gs.GraphStore(self.tmp).load()
        store.change_status(hid, "open")
        store.change_status(hid, "supported")
        self.assertEqual(store.get(hid)["status"], "supported")
        hv = harvest.build_harvest(store, limit=50, include_blocked=True)
        rows = [r for r in hv["hypotheses"] if r["id"] == hid]
        self.assertTrue(rows)
        row = rows[0]
        self.assertEqual(row.get("proof_criteria", ""), "")
        self.assertIsNone(row.get(GATE))
        self.assertNotIn("zzqqxx", json.dumps(hv))
        self.assertNotIn("zzqqxx", harvest.harvest_markdown(hv))

    def test_source_tree_has_no_removed_symbols(self):
        leaks = []
        for base, dirs, files in os.walk(ROOT):
            dirs[:] = [d for d in dirs if d not in ("__pycache__", "dist", "build") and not d.endswith(".egg-info")]
            for f in files:
                if f.endswith((".py", ".md", ".toml", ".json", ".txt")) or f == "MANIFEST.in":
                    p = os.path.join(base, f)
                    with io.open(p, encoding="utf-8", errors="replace") as fh:
                        leaks += scan_text(os.path.relpath(p, ROOT), fh.read())
        self.assertEqual(leaks, [])

    def test_built_archives_have_no_removed_symbols(self):
        dist = os.path.join(ROOT, "dist")
        arts = []
        if os.path.isdir(dist):
            arts = [os.path.join(dist, f) for f in sorted(os.listdir(dist))
                    if f.endswith(".whl") or f.endswith(".tar.gz")]
        if not arts:
            self.skipTest("dist not built")
        leaks = []
        for a in arts:
            count, found = scan_archive(a)
            self.assertGreater(count, 0)
            leaks += found
        self.assertEqual(leaks, [])


if __name__ == "__main__":
    unittest.main()
