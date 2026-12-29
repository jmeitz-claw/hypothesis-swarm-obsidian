"""Regression tests for bounded history retention and remaining atomic writes (2026-12-29)."""
import copy
import errno
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
LITE = os.path.isfile(os.path.join(os.path.dirname(HERE), "hypothesis_swarm_lite", "cli.py"))
if LITE:
    ROOT_DIR = os.path.dirname(HERE)
    sys.path.insert(0, ROOT_DIR)
    from hypothesis_swarm_lite import graph_store, seed_example, swarm  # noqa: E402
    CLI = [sys.executable, "-m", "hypothesis_swarm_lite"]
else:
    ROOT_DIR = HERE
    sys.path.insert(0, HERE)
    import graph_store  # noqa: E402
    import seed_example  # noqa: E402
    import swarm  # noqa: E402
    CLI = [sys.executable, os.path.join(HERE, "cli.py")]
IS_PRO = os.path.isfile(os.path.join(ROOT_DIR, "mcp_server.py"))


def read(path, mode="rb"):
    with open(path, mode) as fh:
        return fh.read()


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hs-retention-")
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "runtime")
        self.store = seed_example.seed(self.root)
        self.hid = self.store.propose_hypothesis("Morning focus blocks improve completion of planned work.", enforce_novelty=False)["id"]
        self.archive = os.path.join(self.root, "data", "history_archive.jsonl")

    def load(self):
        return graph_store.GraphStore(self.root).load()

    def add_logs(self, n, start=0):
        st = self.store
        for i in range(start, start + n):
            st.state["critiques"].append({"id": "C-%04d" % (1000 + i), "hypothesis_id": self.hid,
                                          "severity": "low", "verdict": "focus check %d café" % i})
            st.state["exploration_log"].append({"cycle": i, "node_id": self.hid, "bucket": "focus"})
            st.state["rejections"].append({"cycle": i, "statement": "duplicate focus block %d" % i})

    def test_retention_keeps_graph_bounded_and_full_history(self):
        st = self.store
        ev = st.attach_evidence(self.hid, "focus-notes.md", "supports", 0.6, summary="Morning focus block completed")
        first = st.add_critique(self.hid, {"severity": "blocking", "verdict": "check the weekday mix"})
        st.update_confidence(self.hid, 0.6, "first observation", [ev["id"]], [first["id"]])
        expected = {k: copy.deepcopy(st.state[k]) for k in ("critiques", "exploration_log", "rejections")}
        with st.deferred_saves():
            self.add_logs(450)
            for k in expected:
                expected[k] = copy.deepcopy(st.state[k])
            st.save()
        for start in (450, 550, 650):
            with st.deferred_saves():
                self.add_logs(100, start)
                for k in expected:
                    expected[k].extend(copy.deepcopy(st.state.get(k, [])[-100:]))
                st.save()
            st = self.store = self.load()
        disk = json.loads(read(st.graph_path))
        for k in expected:
            self.assertLessEqual(len(disk[k]), 200, k)
        self.assertTrue(os.path.isfile(self.archive))
        records = [json.loads(line) for line in read(self.archive).decode("utf-8").splitlines()]
        for k in expected:
            archived = [r["entry"] for r in records if r["collection"] == k]
            self.assertEqual(archived + disk[k], expected[k], k)
            self.assertEqual(st.history(k), expected[k], k)

        # An archived blocking critique still blocks, and can still be cited.
        self.assertEqual(swarm.canonical_hypothesis_status(st, self.hid)["status"], "blocked")
        self.assertIn(first["id"], [c["id"] for c in st.read_related_nodes(self.hid)["critiques"]])
        st.update_confidence(self.hid, 0.55, "reconsidered earlier critique", [ev["id"]], [first["id"]])
        trail = self.load().get(self.hid)["evidence_trail"]
        self.assertEqual(len(trail), 3)  # initial entry plus two updates
        trail = trail[1:]
        self.assertEqual([t["critique_ids"] for t in trail], [[first["id"]], [first["id"]]])
        self.assertEqual([t["evidence_ids"] for t in trail], [[ev["id"]], [ev["id"]]])
        with self.assertRaises(graph_store.GraphError):
            st.update_confidence(self.hid, 0.5, "unknown critique", [], ["C-999999"])

    def test_all_confidence_updates_remain_in_graph(self):
        st = self.store
        with st.deferred_saves():
            for i in range(260):
                st.update_confidence(self.hid, 0.5 + (i % 2) / 100.0, "focus observation %d" % i)
                st.mark_explored(self.hid, "focus")
        g = json.loads(read(st.graph_path))
        self.assertEqual(len(self.load().full_evidence_trail(self.hid)), 261)  # initial entry plus 260 updates, including archived ones
        self.assertLessEqual(len(g["nodes"][self.hid]["evidence_trail"]), 51)
        self.assertEqual(self.load().full_evidence_trail(self.hid)[1]["reason"], "focus observation 0")
        self.assertLessEqual(len(g["exploration_log"]), 200)

    def test_legacy_large_graph_is_archived_by_cli(self):
        st = self.store
        self.add_logs(450)
        # simulate a graph written by a version without retention
        with open(st.graph_path, "w", encoding="utf-8") as fh:
            json.dump(st.state, fh)
        before = {k: copy.deepcopy(st.state[k]) for k in ("critiques", "exploration_log", "rejections")}
        p = subprocess.run(CLI + ["--root", self.root, "run", "--cycles", "1"], cwd=ROOT_DIR,
                           capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 0, (p.stdout + p.stderr).decode("utf-8", "replace"))
        st = self.load()
        for k in before:
            self.assertLessEqual(len(st.state[k]), 200)
            self.assertEqual(st.history(k)[:len(before[k])], before[k])

    def test_failed_graph_write_keeps_history_and_retry_has_no_duplicates(self):
        st = self.store
        self.add_logs(450)
        st.save()
        old_graph, old_archive = read(st.graph_path), read(self.archive)
        self.add_logs(200, 450)
        full = {k: copy.deepcopy(st.history(k)) for k in ("critiques", "exploration_log", "rejections")}
        memory = copy.deepcopy(st.state)
        real = graph_store._atomic_write

        def fail(path, text, fsync=True):
            if path == st.graph_path:
                raise OSError(errno.ENOSPC, "disk full")
            return real(path, text, fsync)

        with mock.patch.object(graph_store, "_atomic_write", side_effect=fail):
            with self.assertRaises(OSError):
                st.save()
        self.assertEqual(read(st.graph_path), old_graph)
        self.assertEqual(read(self.archive), old_archive)
        self.assertEqual(st.state, memory)
        st.save()
        for k in full:
            self.assertEqual(self.load().history(k), full[k])

    def test_failed_archive_sync_leaves_previous_graph(self):
        st = self.store
        self.add_logs(450)
        old = read(st.graph_path)
        with mock.patch.object(graph_store.os, "fsync", side_effect=OSError(errno.ENOSPC, "disk full")):
            with self.assertRaises(OSError):
                st.save()
        self.assertEqual(read(st.graph_path), old)
        self.assertEqual(len(st.state["critiques"]), 450)
        self.assertEqual(read(self.archive), b"")
        st.save()
        self.assertEqual(len(self.load().history("critiques")), 450)

    def test_hard_kill_between_archive_and_graph_recovers(self):
        st = self.store
        self.add_logs(450)
        with open(st.graph_path, "w", encoding="utf-8") as fh:
            json.dump(st.state, fh)
        code = r"""
import os, sys
sys.path.insert(0, sys.argv[1])
if sys.argv[3] == "1":
    from hypothesis_swarm_lite import graph_store
else:
    import graph_store
st = graph_store.GraphStore(sys.argv[2]).load()
real = graph_store._atomic_write
def crash(path, text, fsync=True):
    if path == st.graph_path:
        with open(st.history_path, "ab") as fh:
            fh.write(b'{"partial":')
        os._exit(9)
    return real(path, text, fsync)
graph_store._atomic_write = crash
st.save()
"""
        p = subprocess.run([sys.executable, "-c", code, ROOT_DIR, self.root, "1" if LITE else "0"],
                           cwd=ROOT_DIR, capture_output=True, timeout=120)
        self.assertEqual(p.returncode, 9, p.stderr.decode("utf-8", "replace"))
        self.assertTrue(os.path.getsize(self.archive) > 0)
        st = self.load()
        self.assertEqual(len(st.history("critiques")), 450)
        st.save()
        st = self.load()
        self.assertEqual(len(st.history("critiques")), 450)
        self.assertEqual(len(read(self.archive).splitlines()), 350 * 3)

    def test_reseed_does_not_mix_previous_history(self):
        self.add_logs(450)
        self.store.save()
        old_archive = read(self.archive)
        st = self.store = seed_example.seed(self.root, force=True)
        self.assertEqual(st.history("critiques"), [])
        self.add_logs(450, 1000)
        st.save()
        st = self.load()
        self.assertEqual(len(st.history("critiques")), 450)
        self.assertEqual(st.history("critiques")[0]["id"], "C-2000")
        self.assertTrue(read(self.archive).startswith(old_archive))

        # A failed reseed restores the archive together with the graph.
        before_graph, before_archive = read(st.graph_path), read(self.archive)
        with mock.patch.object(graph_store.GraphStore, "add_gap", side_effect=OSError("simulated failure")):
            with self.assertRaises(OSError):
                seed_example.seed(self.root, force=True)
        self.assertEqual(read(st.graph_path), before_graph)
        self.assertEqual(read(self.archive), before_archive)

    def test_missing_or_truncated_archive_is_reported_without_data_loss(self):
        self.add_logs(450)
        self.store.save()
        st = self.store
        good = read(self.archive)
        with open(self.archive, "wb") as fh:
            fh.write(good[:20])
        with self.assertRaisesRegex(graph_store.GraphError, "history archive"):
            self.load().history("critiques")
        st = self.load()
        self.store = st
        self.add_logs(200, 450)
        old_graph = read(st.graph_path)
        with self.assertRaisesRegex(graph_store.GraphError, "history archive"):
            st.save()
        self.assertEqual(read(st.graph_path), old_graph)
        os.remove(self.archive)
        with self.assertRaisesRegex(graph_store.GraphError, "history archive"):
            self.load().history("critiques")

    @unittest.skipUnless(hasattr(os, "symlink") and os.name == "posix", "POSIX symlinks required")
    def test_archive_symlink_is_not_followed(self):
        target = os.path.join(self.tmp.name, "user.txt")
        with open(target, "w", encoding="utf-8") as fh:
            fh.write("keep me")
        os.symlink(target, self.archive)
        self.add_logs(450)
        with self.assertRaisesRegex(graph_store.GraphError, "symbolic link"):
            self.store.save()
        self.assertEqual(read(target), b"keep me")

    def test_long_cooldown_still_considers_archived_exploration(self):
        st = self.store
        with st.deferred_saves():
            for i in range(450):
                st.mark_explored(self.hid, "focus")
            st.save()
        st.config.anti_thrash["cooldown_cycles"] = 10000
        a = swarm.select_target(st, 1)
        full = copy.deepcopy(st.state)
        for k in ("critiques", "exploration_log", "rejections"):
            full[k] = st.history(k)
        del full["history_archive"]
        other = graph_store.GraphStore(self.root)
        other.state, other.config, other.index = full, st.config, st.index
        b = swarm.select_target(other, 1)
        self.assertEqual(a, b)


class AtomicOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hs-atomic-")
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name
        self.root = os.path.join(self.dir, "runtime")
        self.store = seed_example.seed(self.root)

    def test_failed_seed_note_copy_preserves_destination_bytes(self):
        notes = os.path.join(self.dir, "notes")
        os.makedirs(notes)
        data = b"caf\xe9 focus notes\n"
        with open(os.path.join(notes, "latin.md"), "wb") as fh:
            fh.write(data)
        st = seed_example.seed(self.root, notes_dir=notes, force=True)
        dst = os.path.join(st.notes_dir, "latin.md")
        self.assertEqual(read(dst), data)
        self.assertEqual([n["file"] for n in st.state["notes"]], ["latin.md"])

        def partial(src, out, *args, **kwargs):
            out.write(b"partial")
            raise OSError(errno.ENOSPC, "disk full")

        seen = []
        real_replace = os.replace

        def watch(src, dest):
            seen.append(dest)
            return real_replace(src, dest)

        with mock.patch("shutil.copyfileobj", side_effect=partial), mock.patch("os.replace", side_effect=watch):
            with self.assertRaises(OSError):
                seed_example.seed(self.root, notes_dir=notes, force=True)
        self.assertNotIn(dst, seen)
        self.assertEqual(read(dst), data)

    def test_failed_trace_append_preserves_previous_log(self):
        sw = swarm.Swarm(self.store)
        sw._log("first focus cycle")
        before = read(sw.trace_path)
        self.assertEqual(before, b"first focus cycle\n")
        import builtins
        real_open = builtins.open

        class Failing:
            def __init__(self, fh):
                self.fh = fh
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.fh.close()
            def write(self, data):
                self.fh.write(data[:2])
                raise OSError(errno.ENOSPC, "disk full")
            def __getattr__(self, name):
                return getattr(self.fh, name)

        def fake(path, mode="r", *args, **kwargs):
            fh = real_open(path, mode, *args, **kwargs)
            if path == sw.trace_path and "a" in mode:
                return Failing(fh)
            return fh

        with mock.patch("builtins.open", side_effect=fake):
            with self.assertRaises(OSError):
                sw._log("second focus cycle")
        self.assertEqual(read(sw.trace_path), before)
        sw._log("third focus cycle")
        self.assertEqual(read(sw.trace_path), before + b"third focus cycle\n")

    @unittest.skipUnless(IS_PRO, "Pro proof reports")
    def test_failed_proof_report_write_preserves_existing_reports(self):
        proof_gate = importlib.import_module("proof_gate")
        paths = {k: os.path.join(self.dir, "report." + k) for k in ("json", "md", "sarif")}
        with mock.patch.object(proof_gate, "render_markdown_report", return_value="# Focus report"), \
             mock.patch.object(proof_gate, "render_sarif_report", return_value={"version": "2.1.0"}):
            proof_gate.write_outputs({"ok": True}, paths["json"], paths["md"], paths["sarif"])
            before = {k: read(p) for k, p in paths.items()}
            self.assertEqual(json.loads(before["json"]), {"ok": True})
            with mock.patch.object(graph_store.os, "replace", side_effect=OSError(errno.ENOSPC, "disk full")):
                with self.assertRaises(OSError):
                    proof_gate.write_outputs({"ok": False}, paths["json"], paths["md"], paths["sarif"])
            self.assertEqual({k: read(p) for k, p in paths.items()}, before)

            summary = os.path.join(self.dir, "summary.md")
            with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": summary}):
                for _ in range(2):
                    proof_gate.write_outputs({"ok": True}, write_step_summary=True)
            self.assertEqual(read(summary), b"# Focus report\n# Focus report\n")
            if os.path.exists(os.devnull):
                proof_gate.write_outputs({"ok": True}, os.devnull)

    @unittest.skipUnless(IS_PRO, "Pro overlay probes")
    def test_failed_overlay_write_leaves_no_partial_file(self):
        probes = importlib.import_module("rca_probes")
        wt = os.path.join(self.dir, "worktree")
        os.makedirs(wt)
        files = [{"path": "script.sh", "mode": "100755", "data": b"#!/bin/sh\n"}]
        probes._apply_overlay(wt, files)
        dest = os.path.join(wt, "script.sh")
        self.assertEqual(read(dest), b"#!/bin/sh\n")
        with mock.patch.object(probes.os, "replace", side_effect=OSError(errno.ENOSPC, "disk full")):
            with self.assertRaises(OSError):
                probes._apply_overlay(wt, files)
        self.assertEqual(os.listdir(wt), [])


if __name__ == "__main__":
    unittest.main()
