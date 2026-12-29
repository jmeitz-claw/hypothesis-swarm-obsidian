import os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hypothesis_swarm_lite.cli import main
from common_checks import run


class TestHSHardening(unittest.TestCase):
    def test_bad_seed_files_are_clean_errors(self):
        with tempfile.TemporaryDirectory() as d:
            for name, data in (("empty.json", b""), ("bad.json", b"{oops"), ("bin.json", b"\xff\xfe{}"),
                               ("list.json", b"[1,2]"), ("tools.json", b'{"tools": []}'),
                               ("deep.json", b"[" * 100000 + b"]" * 100000)):
                p = os.path.join(d, name)
                with open(p, "wb") as fh:
                    fh.write(data)
                code, out, err = run(main, ["--root", os.path.join(d, "r-" + name), "seed", "--seed", p])
                self.assertEqual(code, 2, name + err)
                self.assertNotIn("Traceback", err)
                self.assertIn("hypothesis-swarm: error", err)

    def test_missing_graph_is_clean_error(self):
        with tempfile.TemporaryDirectory() as d:
            for argv in (["run"], ["harvest"], ["show-prompts"]):
                code, out, err = run(main, ["--root", d] + argv)
                self.assertEqual(code, 2, argv)
                self.assertIn("run 'seed' first", err)
                self.assertNotIn("Traceback", err)

    def test_negative_cycles_and_bad_note(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(run(main, ["--root", d, "seed"])[0], 0)
            code, out, err = run(main, ["--root", d, "run", "--cycles", "-1"])
            self.assertEqual(code, 2)
            self.assertIn("--cycles", err)
            p = os.path.join(d, "n.md")
            with open(p, "wb") as fh:
                fh.write(b"\xff\xfe note")
            code, out, err = run(main, ["--root", d, "inject-note", "--file", p])
            self.assertEqual(code, 2)
            self.assertIn("UTF-8", err)
