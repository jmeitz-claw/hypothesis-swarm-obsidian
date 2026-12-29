import json, os, shutil, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hypothesis_swarm_lite.cli import main
from common_checks import LiteChecks, PaidSymbolChecks, run


class TestHypothesisSwarmLite(PaidSymbolChecks, LiteChecks, unittest.TestCase):
    main = staticmethod(main)
    gum = "https://meitzcraft7.gumroad.com/l/zsbrgn"
    paid = [["rca", "demo"], ["telemetry"], ["proof-lock"], ["proof-verify"], ["set-proof", "H-0001"],
            ["--root", ".", "rca", "brief"]]
    package = "hypothesis_swarm_lite"
    allowed_modules = {"__init__.py", "__main__.py", "cli.py", "embeddings.py", "graph_store.py", "harvest.py",
                       "seed_example.py", "obsidian_notes.py", "schema.py", "search_adapter.py", "swarm.py",
                       "prompts.py"}

    def test_demo(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(main, ["demo", "--dir", os.path.join(d, "demo")])
            self.assertEqual(code, 0, out + err)
            self.assertIn("# Hypothesis Swarm harvest", out)
            self.assertTrue(os.path.isfile(os.path.join(d, "demo", "data", "harvest.json")))

    def test_seed_run_note_harvest_prompts(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(main, ["--root", d, "seed"])
            self.assertEqual(code, 0, out + err)
            self.assertIn("seeded", out)
            code, out, err = run(main, ["--root", d, "inject-note", "--text", "Does a morning block beat afternoon?"])
            self.assertEqual(code, 0, out + err)
            code, out, err = run(main, ["--root", d, "run", "--cycles", "2"])
            self.assertEqual(code, 0, out + err)
            self.assertIn("cycle 2", out)
            code, out, err = run(main, ["--root", d, "harvest", "--print"])
            self.assertEqual(code, 0, out + err)
            self.assertIn("Confidence", out)
            with open(os.path.join(d, "data", "harvest.json")) as fh:
                self.assertTrue(json.load(fh)["hypotheses"])
            code, out, err = run(main, ["--root", d, "show-prompts"])
            self.assertEqual(code, 0, out + err)
            self.assertIn("proposer", out)
            notes = os.path.join(d, "notes-in")
            os.makedirs(notes)
            with open(os.path.join(notes, "obs.md"), "w") as fh:
                fh.write("# Observation\n\nMorning blocks finished 11 of 14 planned tasks.\n")
            code, out, err = run(main, ["--root", d, "ingest-notes", notes])
            self.assertEqual(code, 0, out + err)

    def test_prompts_and_examples_are_inside_package(self):
        import hypothesis_swarm_lite.prompts as p
        import hypothesis_swarm_lite.seed_example as s
        pkg = os.path.dirname(p.__file__)
        self.assertEqual(os.path.dirname(p.PROMPTS_DIR), pkg)
        self.assertTrue(s.DEFAULT_SEED.startswith(pkg))
        for role in p.ROLES:
            self.assertTrue(p.load_template(role).strip())

    def test_plain_note_reading_without_paid_proof_comparison(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = run(main, ["--root", d, "seed"])
            self.assertEqual(code, 0, out + err)
            note = os.path.join(d, "my_note.md")
            with open(note, "w", encoding="utf-8") as fh:
                fh.write("# Focus note\n\nMorning blocks finished 11 of 14 planned tasks.\n\n"
                         "Proof: morning blocks finish at least 80% of planned tasks for two weeks.\n")
            code, out, err = run(main, ["--root", d, "inject-note", "--file", note])
            self.assertEqual(code, 0, out + err)
            notes = os.path.join(d, "notes-in")
            os.makedirs(notes)
            with open(os.path.join(notes, "obs.md"), "w", encoding="utf-8") as fh:
                fh.write("# Observation\n\nProof: afternoon blocks finish fewer tasks.\n\nAfternoon blocks finished 6 of 14.\n")
            code, out, err = run(main, ["--root", d, "ingest-notes", notes])
            self.assertEqual(code, 0, out + err)
            code, out, err = run(main, ["--root", d, "run", "--cycles", "2"])
            self.assertEqual(code, 0, out + err)
            code, out, err = run(main, ["--root", d, "harvest", "--print"])
            self.assertEqual(code, 0, out + err)
            self.assertIn("Confidence", out)
            for bad in ("Proof mismatches", "Proof alignment", "User proof"):
                self.assertNotIn(bad, out)
            with open(os.path.join(d, "data", "harvest.json"), encoding="utf-8") as fh:
                hv = json.load(fh)
            self.assertNotIn("proof_mismatches", hv)
            self.assertNotIn("proof_alignment_summary", hv)
            for row in hv["hypotheses"]:
                self.assertNotIn("proof_alignment", row)
                self.assertNotIn("user_proof", row)
