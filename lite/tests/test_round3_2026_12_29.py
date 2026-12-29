"""Round 3 regression tests (2026-12-29)."""
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LITE = os.path.isfile(os.path.join(os.path.dirname(HERE), "hypothesis_swarm_lite", "cli.py"))
if LITE:
    ROOT_DIR = os.path.dirname(HERE)
    sys.path.insert(0, ROOT_DIR)
    from hypothesis_swarm_lite import graph_store, seed_example  # noqa: E402
else:
    ROOT_DIR = HERE
    sys.path.insert(0, HERE)
    import graph_store  # noqa: E402
    import seed_example  # noqa: E402


def hypothesis_id(store):
    for nid, node in store.state["nodes"].items():
        if node.get("type") == "hypothesis":
            return nid
    raise AssertionError("seed produced no hypothesis")


class Round3Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="hs-round3-")
        self.addCleanup(self.tmp.cleanup)

    def test_seed_creates_missing_parent_directories(self):
        root = os.path.join(self.tmp.name, "runs", "personal")
        self.assertFalse(os.path.isdir(os.path.dirname(root)))
        store = seed_example.seed(root)
        self.assertTrue(os.path.isfile(store.graph_path))
        leftovers = [n for n in os.listdir(os.path.dirname(root)) if n.startswith(".hswarm-seed-backup-")]
        self.assertEqual(leftovers, [])

    def test_old_confidence_updates_are_archived_and_reconstructable(self):
        root = os.path.join(self.tmp.name, "runtime")
        store = seed_example.seed(root)
        hid = store.propose_hypothesis("Morning focus blocks improve completion of planned work.", enforce_novelty=False)["id"]
        with store.deferred_saves():
            for i in range(260):
                store.update_confidence(hid, 0.4 + (i % 3) / 100.0, "round3 observation %d" % i)
        with open(store.graph_path, encoding="utf-8") as fh:
            graph = json.load(fh)
        retained = graph["nodes"][hid]["evidence_trail"]
        self.assertLessEqual(len(retained), 51)
        self.assertIsNone(retained[0].get("previous"))
        reloaded = graph_store.GraphStore(root).load()
        full = reloaded.full_evidence_trail(hid)
        self.assertEqual(len(full), 261)
        self.assertEqual(full[1]["reason"], "round3 observation 0")
        self.assertEqual(full[-1]["reason"], "round3 observation 259")
        breaks = 0
        for prev, cur in zip(full, full[1:]):
            if prev.get("new") != cur.get("previous"):
                breaks += 1
        self.assertEqual(breaks, 0)
        archive = os.path.join(root, "data", "history_archive.jsonl")
        self.assertTrue(os.path.isfile(archive))
        kinds = []
        with open(archive, encoding="utf-8") as fh:
            for line in fh:
                if line.strip():
                    kinds.append(json.loads(line).get("collection"))
        self.assertIn("evidence_trail", kinds)
