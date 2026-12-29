"""Regression tests for round 2 of the extra robustness testing (2026-12-29).

Works unchanged in Pro and Core (flat modules) and in Lite (hypothesis_swarm_lite package).
Examples use personal focus-block scheduling notes only.
"""
import builtins
import errno
import io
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
    from hypothesis_swarm_lite import graph_store, seed_example  # noqa: E402
    CLI = [sys.executable, "-m", "hypothesis_swarm_lite"]
    PKG_DIR = os.path.join(ROOT_DIR, "hypothesis_swarm_lite")
    IS_PRO = False
    IS_CORE = False
else:
    ROOT_DIR = HERE
    sys.path.insert(0, HERE)
    import graph_store  # noqa: E402
    import seed_example  # noqa: E402
    CLI = [sys.executable, os.path.join(HERE, "cli.py")]
    PKG_DIR = HERE
    IS_PRO = os.path.isfile(os.path.join(HERE, "mcp_server.py"))
    IS_CORE = not IS_PRO


def run(args, root=None, cwd=None, timeout=120):
    cmd = CLI + (["--root", root] if root else []) + list(args)
    p = subprocess.run(cmd, cwd=cwd or ROOT_DIR, capture_output=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def graph(root):
    with open(os.path.join(root, "data", "graph.json"), encoding="utf-8") as fh:
        return json.load(fh)


MIDWRITE = r'''
import builtins, errno, io, os, sys, json
src, rt, cmd, nth, lite = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5] == "1"
sys.path.insert(0, src)
cnt = [0]
class Proxy:
    def __init__(self, fh):
        self._fh = fh
    def write(self, s):
        cnt[0] += 1
        if cnt[0] == nth:
            self._fh.write(s[: max(1, len(s) // 3)])
            self._fh.flush()
            raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
        return self._fh.write(s)
    def __getattr__(self, k):
        return getattr(self._fh, k)
    def __enter__(self):
        self._fh.__enter__(); return self
    def __exit__(self, *a):
        return self._fh.__exit__(*a)
_open = builtins.open
def o(file, mode="r", *a, **k):
    fh = _open(file, mode, *a, **k)
    try:
        p = os.fspath(file)
    except TypeError:
        return fh
    if isinstance(p, bytes):
        p = p.decode("utf-8", "replace")
    if isinstance(p, str) and p.startswith(rt) and any(c in mode for c in "wax") and "b" not in mode:
        return Proxy(fh)
    return fh
builtins.open = o
io.open = o
_fdopen = os.fdopen
def fdopen(fd, mode="r", *a, **k):
    fh = _fdopen(fd, mode, *a, **k)
    if any(c in mode for c in "wax") and "b" not in mode:
        return Proxy(fh)
    return fh
os.fdopen = fdopen
sys.argv = ["cli", "--root", rt] + cmd.split()
try:
    if lite:
        from hypothesis_swarm_lite import cli
    else:
        import cli
    rc = cli.main(sys.argv[1:])
except SystemExit as e:
    rc = e.code
except BaseException:
    import traceback; traceback.print_exc(); rc = "uncaught"
print("RESULT", json.dumps({"rc": rc, "writes": cnt[0]}))
'''


def midwrite(root, cmd, nth):
    p = subprocess.run([sys.executable, "-W", "error", "-c", MIDWRITE, ROOT_DIR, os.path.abspath(root), cmd, str(nth),
                        "1" if LITE else "0"], cwd=ROOT_DIR, capture_output=True, timeout=120)
    out = (p.stdout + p.stderr).decode("utf-8", "replace")
    res = None
    for ln in out.splitlines():
        if ln.startswith("RESULT "):
            res = json.loads(ln[7:])
    return res, out


class Round2Base(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="hs-r2-")
        self.root = os.path.join(self.base, "rt")
        rc, out = run(["seed"], self.root)
        self.assertEqual(rc, 0, out)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)


class Round2FileFaults(Round2Base):
    def test_harvest_midwrite_disk_full_keeps_previous_harvest(self):
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)
        hj = os.path.join(self.root, "data", "harvest.json")
        hm = os.path.join(self.root, "data", "harvest.md")
        with open(hj, "rb") as fh:
            before_j = fh.read()
        with open(hm, "rb") as fh:
            before_m = fh.read()
        hit = 0
        for nth in range(1, 6):
            res, out = midwrite(self.root, "harvest", nth)
            self.assertIsNotNone(res, out)
            self.assertNotIn("Traceback", out)
            if res["rc"] != 0:
                hit += 1
                self.assertEqual(res["rc"], 2, out)
            with open(hj, encoding="utf-8") as fh:
                json.load(fh)  # never truncated
            with open(hm, "rb") as fh:
                self.assertEqual(fh.read(), before_m)
        self.assertGreater(hit, 0, "fault was never injected")
        with open(hj, "rb") as fh:
            self.assertEqual(fh.read(), before_j)
        leftovers = [f for f in os.listdir(os.path.join(self.root, "data")) if f.startswith(".tmp-")]
        self.assertEqual(leftovers, [])

    def test_cycle_trace_midwrite_disk_full_leaves_valid_json(self):
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)
        for nth in range(1, 40):
            res, out = midwrite(self.root, "run --cycles 1", nth)
            self.assertIsNotNone(res, out)
            self.assertNotIn("Traceback", out)
            cdir = os.path.join(self.root, "data", "cycles")
            for fn in os.listdir(cdir):
                with open(os.path.join(cdir, fn), encoding="utf-8") as fh:
                    json.load(fh)
            json.dumps(graph(self.root))
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)

    def _used_runtime(self):
        rc, out = run(["run", "--cycles", "2"], self.root)
        self.assertEqual(rc, 0, out)
        rc, out = run(["inject-note", "--text", "Morning focus blocks completed 7 of 9 planned tasks.", "--title", "probe"],
                      self.root)
        self.assertEqual(rc, 0, out)

    def test_failed_forced_reseed_restores_previous_runtime(self):
        self._used_runtime()
        before = graph(self.root)
        self.assertEqual(before["cycle"], 2)
        with open(os.path.join(self.root, "domain_config.json"), "rb") as fh:
            cfg_before = fh.read()
        notes_before = sorted(os.listdir(os.path.join(self.root, "data", "notes")))
        failures = 0
        for nth in range(1, 30):
            # restore a known state before each trial
            res, out = midwrite(self.root, "seed --force", nth)
            self.assertIsNotNone(res, out)
            self.assertNotIn("Traceback", out)
            if res["rc"] == 0:
                break
            failures += 1
            self.assertEqual(res["rc"], 2, out)
            after = graph(self.root)
            self.assertEqual(after["cycle"], 2, "failed seed --force changed the cycle counter (nth=%d)" % nth)
            self.assertEqual(len(after["nodes"]), len(before["nodes"]), "failed seed --force lost nodes (nth=%d)" % nth)
            with open(os.path.join(self.root, "domain_config.json"), "rb") as fh:
                    self.assertEqual(fh.read(), cfg_before)
            self.assertEqual(sorted(os.listdir(os.path.join(self.root, "data", "notes"))), notes_before)
            rc, out2 = run(["harvest"], self.root)
            self.assertEqual(rc, 0, out2)
        self.assertGreater(failures, 0, "fault was never injected")
        leftovers = [d for d in os.listdir(self.base) if d.startswith(".hswarm-seed-backup-")]
        self.assertEqual(leftovers, [])

    def test_forced_reseed_still_replaces_runtime_on_success(self):
        self._used_runtime()
        rc, out = run(["seed", "--force"], self.root)
        self.assertEqual(rc, 0, out)
        g = graph(self.root)
        self.assertEqual(g["cycle"], 0)
        leftovers = [d for d in os.listdir(self.base) if d.startswith(".hswarm-seed-backup-")]
        self.assertEqual(leftovers, [])

    def test_failed_first_seed_leaves_no_partial_graph(self):
        fresh = os.path.join(self.base, "fresh")
        failures = 0
        for nth in range(1, 30):
            shutil.rmtree(fresh, ignore_errors=True)
            res, out = midwrite(fresh, "seed", nth)
            self.assertIsNotNone(res, out)
            self.assertNotIn("Traceback", out)
            if res["rc"] == 0:
                break
            failures += 1
            self.assertFalse(os.path.exists(os.path.join(fresh, "data", "graph.json")),
                             "failed first seed left a graph behind (nth=%d)" % nth)
        self.assertGreater(failures, 0)


class Round2LiteDemo(Round2Base):
    @unittest.skipUnless(LITE, "Lite only")
    def test_lite_demo_rejects_negative_cycles(self):
        d = os.path.join(self.base, "demo")
        rc, out = run(["demo", "--dir", d, "--cycles", "-1"])
        self.assertEqual(rc, 2, out)
        self.assertIn("--cycles must be 0 or more", out)
        self.assertNotIn("Traceback", out)



class Round2MutationGaps(Round2Base):
    def test_invalid_lock_timeout_flag_error_names_the_flag(self):
        for v in ("-2", "nan", "inf"):
            rc, out = run(["--lock-timeout=" + v, "harvest"], self.root)
            self.assertEqual(rc, 2, out)
            self.assertIn("--lock-timeout must be a finite number", out)

    @unittest.skipIf(IS_CORE, "Core has no vault import")
    def test_broken_symlink_reason_is_explicit(self):
        v = os.path.join(self.base, "vault")
        os.makedirs(v)
        with open(os.path.join(v, "a.md"), "w") as fh:
            fh.write("# A\n\nMorning focus blocks completed 7 of 9 planned tasks.\n")
        os.symlink(os.path.join(v, "missing.md"), os.path.join(v, "broken.md"))
        rc, out = run(["import-vault", v], self.root)
        self.assertEqual(rc, 0, out)
        res = json.loads(out)
        self.assertEqual([u["reason"] for u in res["skipped_unreadable"]], ["broken symlink or missing file"])

    @unittest.skipIf(IS_CORE, "Core has no vault import")
    def test_non_utf8_note_content_in_vault_imports(self):
        v = os.path.join(self.base, "vault")
        os.makedirs(v)
        with open(os.path.join(v, "latin.md"), "wb") as fh:
            fh.write("# caf\xe9 notes\n\nMorning focus blocks completed 7 of 9 tasks.\n".encode("latin-1"))
        rc, out = run(["import-vault", v], self.root)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(json.loads(out)["created_count"], 1)
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)

    def test_graph_without_nodes_reports_graph_file_error(self):
        gp = os.path.join(self.root, "data", "graph.json")
        for data in ('{"cycle": 0}', '{"nodes": null}'):
            with open(gp, "w") as fh:
                fh.write(data)
            rc, out = run(["harvest"], self.root)
            self.assertEqual(rc, 2, out)
            self.assertIn("has no 'nodes' object", out)

    def test_non_object_graph_reports_graph_file_error(self):
        gp = os.path.join(self.root, "data", "graph.json")
        for data in ("[]", '"str"', "5"):
            with open(gp, "w") as fh:
                fh.write(data)
            rc, out = run(["harvest"], self.root)
            self.assertEqual(rc, 2, out)
            self.assertIn("is not a JSON object", out)


@unittest.skipUnless(IS_PRO, "Pro only")
class Round2ProPackagingAndMCP(Round2Base):
    def test_default_root_is_current_directory(self):
        cwd = os.path.join(self.base, "cwd")
        os.makedirs(cwd)
        rc, out = run(["seed"], None, cwd=cwd)
        self.assertEqual(rc, 0, out)
        self.assertTrue(os.path.isfile(os.path.join(cwd, "data", "graph.json")), out)
        self.assertFalse(os.path.exists(os.path.join(PKG_DIR, "data", "graph.json")) and
                         os.path.dirname(os.path.abspath(PKG_DIR)) != os.path.dirname(cwd) and
                         os.path.commonpath([PKG_DIR, cwd]) == cwd,
                         "seed without --root wrote into the package directory")

    def _mcp(self, calls):
        p = subprocess.Popen([sys.executable, "-W", "error", os.path.join(HERE, "swarm_mcp.py"), "--workspace", self.root],
                             cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        out = []
        try:
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
                     "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t", "version": "0"}}}]
            for i, (name, args) in enumerate(calls):
                msgs.append({"jsonrpc": "2.0", "id": 10 + i, "method": "tools/call", "params": {"name": name, "arguments": args}})
            for m in msgs:
                p.stdin.write(json.dumps(m) + "\n")
                p.stdin.flush()
                out.append(json.loads(p.stdout.readline()))
        finally:
            p.stdin.close()
            p.wait(timeout=30)
            err = p.stderr.read()
            p.stdout.close()
            p.stderr.close()
        return out[1:], err

    def test_mcp_wrong_typed_arguments_get_clear_errors(self):
        calls = [("run_cycle", {"cycles": []}), ("get_ranked_harvest", {"limit": "H-0001"}),
                 ("rca_start_investigation", {"symptom": True}), ("lock_proof_criteria", {"commands": True}),
                 ("record_experiment_result", {"experiment_id": []}), ("run_cycle", {"cycles": 1})]
        reps, err = self._mcp(calls)
        for rep in reps[:-1]:
            res = rep["result"]
            self.assertTrue(res.get("isError"), rep)
            text = res["content"][0]["text"]
            self.assertIn("must be", text)
            for bad in ("TypeError", "ValueError", "AttributeError"):
                self.assertNotIn(bad, text)
        self.assertFalse(reps[-1]["result"].get("isError"), reps[-1])
        self.assertNotIn("failed", err)

if __name__ == "__main__":
    unittest.main()
