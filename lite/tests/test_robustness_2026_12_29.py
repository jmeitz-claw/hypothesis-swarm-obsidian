"""Regression tests for the 2026-12-29 robustness review (bugs 1-11).

Works unchanged in Pro and Core (flat modules) and in Lite (hypothesis_swarm_lite package).
Run: python3 -W error -m unittest test_robustness_2026_12_29   (Lite: discover -s tests)
Examples use personal focus-block scheduling notes only.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LITE = os.path.isfile(os.path.join(os.path.dirname(HERE), "hypothesis_swarm_lite", "cli.py"))
if LITE:
    ROOT_DIR = os.path.dirname(HERE)
    sys.path.insert(0, ROOT_DIR)
    from hypothesis_swarm_lite import graph_store, swarm, seed_example  # noqa: E402
    CLI = [sys.executable, "-m", "hypothesis_swarm_lite"]
    HAS_IMPORT = True
    HAS_MCP = False
else:
    ROOT_DIR = HERE
    sys.path.insert(0, HERE)
    import graph_store, swarm, seed_example  # noqa: E402
    CLI = [sys.executable, os.path.join(HERE, "cli.py")]
    HAS_IMPORT = os.path.isfile(os.path.join(HERE, "obsidian_notes.py"))
    HAS_MCP = os.path.isfile(os.path.join(HERE, "mcp_server.py"))


def cli(root, *args, timeout=60):
    p = subprocess.run(CLI + ["--root", root] + list(args), cwd=ROOT_DIR, capture_output=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def graph(root):
    with open(os.path.join(root, "data", "graph.json"), encoding="utf-8") as fh:
        return json.load(fh)


class Robust(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="hs-robust-")
        self.root = os.path.join(self.base, "rt")
        rc, out = cli(self.root, "seed")
        self.assertEqual(rc, 0, out)

    def tearDown(self):
        for dp, dn, fn in os.walk(self.base):
            try:
                os.chmod(dp, 0o755)
            except OSError:
                pass
        shutil.rmtree(self.base, ignore_errors=True)

    def assertClean(self, rc, out, code=2):
        self.assertNotIn("Traceback", out)
        self.assertEqual(rc, code, out)
        self.assertIn("error", out)

    # bug 1
    def test_bad_seed_graph_config_and_missing_files_are_clean_errors(self):
        bad = {
            "oops.json": b"{oops", "empty.json": b"", "list.json": b"[1,2]", "latin1.json": b'{"domain_name": "caf\xe9"}',
            "deep.json": b"[" * 100000 + b"]" * 100000, "tools.json": b'{"tools": []}',
            "gaps.json": b'{"domain_name": "x", "initial_gaps": "abc"}',
        }
        for name, data in bad.items():
            p = os.path.join(self.base, name)
            with open(p, "wb") as fh:
                fh.write(data)
            rc, out = cli(os.path.join(self.base, "r-" + name), "seed", "--seed", p)
            self.assertClean(rc, out)
        rc, out = cli(os.path.join(self.base, "r-missing"), "seed", "--seed", os.path.join(self.base, "nope.json"))
        self.assertClean(rc, out)
        for argv in (["run"], ["harvest"]):
            rc, out = cli(os.path.join(self.base, "never-seeded"), *argv)
            self.assertClean(rc, out)
        gp = os.path.join(self.root, "data", "graph.json")
        with open(gp, "rb") as fh:
            good = fh.read()
        for data in (b'{"nodes": [1, 2]}', b"{trunc", b"[]", b'{"nodes": {"H-1": 5}}', b"\xff\xfe"):
            with open(gp, "wb") as fh:
                fh.write(data)
            for argv in (["run", "--cycles", "1"], ["harvest"]):
                rc, out = cli(self.root, *argv)
                self.assertClean(rc, out)
        with open(gp, "wb") as fh:
            fh.write(good)
        cp = os.path.join(self.root, "domain_config.json")
        if os.path.exists(cp):
            with open(cp, "wb") as fh:
                fh.write(b"{bad config")
            rc, out = cli(self.root, "run", "--cycles", "1")
            self.assertClean(rc, out)

    # bug 2
    def test_huge_cycles_rejected(self):
        for n in ("100000000", "100001"):
            rc, out = cli(self.root, "run", "--cycles", n, timeout=20)
            self.assertClean(rc, out)
            self.assertIn("--cycles", out)
        rc, out = cli(self.root, "run", "--cycles", "-3")
        self.assertClean(rc, out)
        self.assertEqual(graph(self.root).get("cycle", 0), 0)

    # bug 3
    def test_nan_inf_negative_interval_rejected(self):
        for iv in ("nan", "-1", "inf", "-inf", "=-inf"):
            rc, out = cli(self.root, "run", "--cycles", "2", "--interval" + iv if iv.startswith("=") else "--interval", *([] if iv.startswith("=") else [iv]), timeout=20)
            self.assertClean(rc, out)
            self.assertIn("--interval", out)
        self.assertEqual(graph(self.root).get("cycle", 0), 0)
        rc, out = cli(self.root, "run", "--cycles", "2", "--interval", "0")
        self.assertEqual(rc, 0, out)

    # bug 4
    @unittest.skipUnless(HAS_IMPORT, "edition has no vault import")
    def test_broken_symlink_does_not_fail_vault_import(self):
        v = os.path.join(self.base, "vault")
        os.makedirs(v)
        with open(os.path.join(v, "a.md"), "w") as fh:
            fh.write("# A\n\nMorning focus blocks completed 7 of 9 planned tasks.\n")
        os.symlink(os.path.join(v, "missing.md"), os.path.join(v, "broken.md"))
        rc, out = cli(self.root, "import-vault", v)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Traceback", out)
        res = json.loads(out)
        self.assertEqual(res["created_count"], 1)
        self.assertEqual([u["relative_path"] for u in res["skipped_unreadable"]], ["broken.md"])

    # bug 5
    def test_user_markdown_in_nodes_dir_is_kept(self):
        nd = os.path.join(self.root, "data", "nodes")
        mine = os.path.join(nd, "my own note.md")
        other = os.path.join(nd, "H-notes-from-me.md")
        for p in (mine, other):
            with open(p, "w") as fh:
                fh.write("# mine\n")
        rc, out = cli(self.root, "run", "--cycles", "1")
        self.assertEqual(rc, 0, out)
        rc, out = cli(self.root, "harvest")
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.exists(mine))
        self.assertTrue(os.path.exists(other))

    # bug 6
    def test_concurrent_runs_do_not_crash_or_lose_cycles(self):
        procs = [subprocess.Popen(CLI + ["--root", self.root, "run", "--cycles", "3"], cwd=ROOT_DIR,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) for _ in range(4)]
        for p in procs:
            o, e = p.communicate(timeout=180)
            self.assertEqual(p.returncode, 0, (o + e).decode("utf-8", "replace"))
            self.assertNotIn(b"Traceback", o + e)
        g = graph(self.root)
        self.assertEqual(g.get("cycle"), 12)
        ids = list(g["nodes"])
        self.assertEqual(len(ids), len(set(ids)))

    # bug 7
    def test_confidence_update_cites_all_referenced_evidence(self):
        rc, out = cli(self.root, "run", "--cycles", "2")
        self.assertEqual(rc, 0, out)
        st = graph_store.GraphStore(self.root).load()
        hs = [h["id"] for h in st.nodes_of_type("hypothesis")]
        self.assertGreaterEqual(len(hs), 2)
        h1, h2 = hs[0], hs[1]
        sw = swarm.Swarm(st, swarm.OfflineHeuristicBackend())
        y = {"attach_evidence": [
            {"hypothesis_id": h1, "source": "notes/a.md", "direction": "supports", "strength": 0.5, "summary": "alpha one"},
            {"hypothesis_id": h2, "source": "notes/b.md", "direction": "supports", "strength": 0.5, "summary": "beta one"},
            {"hypothesis_id": h2, "source": "notes/c.md", "direction": "supports", "strength": 0.5, "summary": "beta two"},
            {"hypothesis_id": h2, "source": "notes/d.md", "direction": "contradicts", "strength": 0.5, "summary": "beta three"}],
            "confidence_updates": [
            {"hypothesis_id": h1, "new_confidence": 0.6, "reason": "r1", "evidence_refs": [0]},
            {"hypothesis_id": h2, "new_confidence": 0.6, "reason": "r2", "evidence_refs": [1, 2, 3]}]}
        sw._apply_synthesis(y, [st.get(h1), st.get(h2)], [], st.state.get("cycle", 0))
        nodes = st.state["nodes"]
        for hid, prefix in ((h1, "alpha"), (h2, "beta")):
            own = sorted(e["id"] for e in nodes.values() if e.get("type") == "evidence"
                         and hid in e.get("hypothesis_ids", []) and str(e.get("summary", "")).startswith(prefix))
            cited = st.get(hid)["evidence_trail"][-1]["evidence_ids"]
            self.assertEqual(sorted(cited), own, (hid, cited, own))
        # a ref that points at another hypothesis's evidence is never borrowed
        sw._apply_synthesis({"attach_evidence": [
            {"hypothesis_id": h1, "source": "notes/e.md", "direction": "supports", "strength": 0.5, "summary": "alpha two"},
            {"hypothesis_id": h2, "source": "notes/f.md", "direction": "supports", "strength": 0.5, "summary": "beta four"}],
            "confidence_updates": [
            {"hypothesis_id": h2, "new_confidence": 0.6, "reason": "r3", "evidence_refs": [0]}]},
            [st.get(h1), st.get(h2)], [], st.state.get("cycle", 0))
        cited = st.get(h2)["evidence_trail"][-1]["evidence_ids"]
        for eid in cited:
            self.assertIn(h2, nodes[eid].get("hypothesis_ids", []))

    # bug 8
    @unittest.skipUnless(HAS_MCP, "edition has no MCP server")
    def test_mcp_survives_invalid_utf8_and_deep_json(self):
        deep = b"[" * 200000 + b"]" * 200000 + b"\n"
        payload = (b"\xff\xfe bad\n" + deep + b"Content-Length: abc\n\n"
                   + b'{"jsonrpc":"2.0","id":7,"method":"tools/list"}\n')
        p = subprocess.run([sys.executable, os.path.join(HERE, "mcp_server.py"), "--workspace", self.root],
                           input=payload, capture_output=True, timeout=60, cwd=HERE)
        err = p.stderr.decode("utf-8", "replace")
        self.assertNotIn("Traceback", err)
        self.assertEqual(p.returncode, 0, err)
        text = p.stdout.decode("utf-8")
        lines, pos, dec = [], 0, json.JSONDecoder()
        while True:
            i = text.find("{", pos)
            if i < 0:
                break
            obj, pos = dec.raw_decode(text, i)
            lines.append(obj)
        self.assertGreaterEqual(sum(1 for x in lines if x.get("error", {}).get("code") == -32700), 2)
        self.assertTrue(any(x.get("id") == 7 and "result" in x for x in lines))

    # bug 9
    def test_non_utf8_note_in_data_notes_does_not_crash(self):
        with open(os.path.join(self.root, "data", "notes", "latin.md"), "wb") as fh:
            fh.write("# caf\xe9\n\nMorning focus blocks completed 7 of 9 tasks.\n".encode("latin-1"))
        os.symlink(os.path.join(self.base, "gone.md"), os.path.join(self.root, "data", "notes", "dangling.md"))
        rc, out = cli(self.root, "run", "--cycles", "1")
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Traceback", out)

    # bug 10
    def test_read_only_runtime_is_clean_and_does_not_advance_cycle(self):
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            self.skipTest("root ignores permission bits")
        for dp, dn, fn in os.walk(self.root):
            for f in fn:
                os.chmod(os.path.join(dp, f), 0o444)
            os.chmod(dp, 0o555)
        try:
            rc, out = cli(self.root, "run", "--cycles", "1")
            self.assertClean(rc, out)
        finally:
            for dp, dn, fn in os.walk(self.root):
                os.chmod(dp, 0o755)
                for f in fn:
                    os.chmod(os.path.join(dp, f), 0o644)
        c0 = graph(self.root).get("cycle", 0)
        nd = os.path.join(self.root, "data", "nodes")
        os.chmod(nd, 0o555)
        try:
            rc, out = cli(self.root, "run", "--cycles", "1")
            self.assertClean(rc, out)
        finally:
            os.chmod(nd, 0o755)
        self.assertEqual(graph(self.root).get("cycle", 0), c0)

    # bug 11
    @unittest.skipUnless(HAS_IMPORT, "edition has no vault import")
    def test_runtime_inside_vault_is_not_imported_as_evidence(self):
        v = os.path.join(self.base, "vault2")
        os.makedirs(v)
        with open(os.path.join(v, "a.md"), "w") as fh:
            fh.write("# A\n\nMorning focus blocks completed 7 of 9 planned tasks.\n")
        root = os.path.join(v, "runtime")
        for args in (["seed"], ["run", "--cycles", "1"]):
            rc, out = cli(root, *args)
            self.assertEqual(rc, 0, out)
        rc, out = cli(root, "import-vault", v)
        self.assertEqual(rc, 0, out)
        ing = sorted(n["provenance"]["relative_path"] for n in graph(root)["nodes"].values()
                     if n.get("type") == "evidence" and (n.get("provenance") or {}).get("ingested_from") == "notes_folder")
        self.assertEqual(ing, ["a.md"])
        self.assertTrue(json.loads(out)["skipped_runtime_files"])

    # value prototype: harvest --json
    def test_harvest_json_prints_ranked_harvest_on_stdout(self):
        rc, out = cli(self.root, "run", "--cycles", "2")
        self.assertEqual(rc, 0, out)
        p = subprocess.run(CLI + ["--root", self.root, "harvest", "--json", "--limit", "3"], cwd=ROOT_DIR,
                           capture_output=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr.decode())
        hv = json.loads(p.stdout.decode("utf-8"))
        self.assertLessEqual(len(hv["hypotheses"]), 3)
        self.assertTrue(hv["hypotheses"])
        for h in hv["hypotheses"]:
            self.assertIn("confidence", h)
            self.assertIn("confidence_trail", h)
        with open(os.path.join(self.root, "data", "harvest.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh), hv)
        rc, out = cli(self.root, "harvest")
        self.assertEqual(rc, 0, out)
        self.assertIn("wrote", out)

    def _two_hyps(self):
        rc, out = cli(self.root, "run", "--cycles", "2")
        self.assertEqual(rc, 0, out)
        st = graph_store.GraphStore(self.root).load()
        hs = [h["id"] for h in st.nodes_of_type("hypothesis")]
        return st, hs[0], hs[1]

    def _new_evidence(self, st, hid, prefix):
        return sorted(e["id"] for e in st.state["nodes"].values() if e.get("type") == "evidence"
                      and hid in e.get("hypothesis_ids", []) and str(e.get("summary", "")).startswith(prefix))

    # mutation survivors: skipped attach items keep their position in evidence_refs
    def test_evidence_refs_keep_positions_when_an_attach_item_is_skipped(self):
        st, h1, h2 = self._two_hyps()
        sw = swarm.Swarm(st, swarm.OfflineHeuristicBackend())
        y = {"attach_evidence": [
            {"hypothesis_id": "H-9999", "source": "notes/x.md", "direction": "supports", "strength": 0.5, "summary": "invalid target"},
            {"hypothesis_id": h1, "source": "notes/a.md", "direction": "supports", "strength": 0.5, "summary": "alpha one"},
            {"hypothesis_id": h2, "source": "notes/b.md", "direction": "supports", "strength": 0.5, "summary": "beta one"},
            {"hypothesis_id": h2, "source": "notes/c.md", "direction": "supports", "strength": 0.5, "summary": "beta two"}],
            "confidence_updates": [
            {"hypothesis_id": h2, "new_confidence": 0.6, "reason": "r", "evidence_refs": [3]}]}
        sw._apply_synthesis(y, [st.get(h1), st.get(h2)], [], st.state.get("cycle", 0))
        beta = self._new_evidence(st, h2, "beta")
        self.assertEqual(len(beta), 2)
        self.assertEqual(st.get(h2)["evidence_trail"][-1]["evidence_ids"], [beta[1]])

    # mutation survivors: without usable refs, the update cites the evidence attached this cycle
    def test_confidence_update_without_refs_cites_attached_evidence(self):
        st, h1, h2 = self._two_hyps()
        sw = swarm.Swarm(st, swarm.OfflineHeuristicBackend())
        y = {"attach_evidence": [
            {"hypothesis_id": h1, "source": "notes/a.md", "direction": "supports", "strength": 0.5, "summary": "alpha one"},
            {"hypothesis_id": h2, "source": "notes/b.md", "direction": "supports", "strength": 0.5, "summary": "beta one"},
            {"hypothesis_id": h2, "source": "notes/c.md", "direction": "contradicts", "strength": 0.5, "summary": "beta two"}],
            "confidence_updates": [
            {"hypothesis_id": h2, "new_confidence": 0.55, "reason": "no refs given"}]}
        sw._apply_synthesis(y, [st.get(h1), st.get(h2)], [], st.state.get("cycle", 0))
        self.assertEqual(sorted(st.get(h2)["evidence_trail"][-1]["evidence_ids"]), self._new_evidence(st, h2, "beta"))

    # confidence trail invariants (direct)
    def test_confidence_trail_records_reason_previous_clamp_and_known_evidence(self):
        st, h1, h2 = self._two_hyps()
        before = float(st.get(h1)["confidence"])
        schema = sys.modules[graph_store.SchemaError.__module__]
        with self.assertRaises((schema.SchemaError, graph_store.GraphError)):
            st.update_confidence(h1, 0.7, reason="")
        with self.assertRaises(graph_store.GraphError):
            st.update_confidence(h1, 0.7, reason=" cites missing evidence", evidence_ids=["EV-9999"])
        h = st.update_confidence(h1, 1.7, reason="above range")
        t = h["evidence_trail"][-1]
        self.assertEqual(h["confidence"], 1.0)
        self.assertAlmostEqual(t["previous"], round(before, 4))
        h = st.update_confidence(h1, -3.0, reason="below range")
        self.assertEqual(h["confidence"], 0.0)


if __name__ == "__main__":
    unittest.main()
