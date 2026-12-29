"""Regression tests for round 1 of the extra robustness testing (2026-12-29).

Works unchanged in Pro and Core (flat modules) and in Lite (hypothesis_swarm_lite package).
Examples use personal focus-block scheduling notes only.
"""
import builtins
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
LITE = os.path.isfile(os.path.join(os.path.dirname(HERE), "hypothesis_swarm_lite", "cli.py"))
if LITE:
    ROOT_DIR = os.path.dirname(HERE)
    sys.path.insert(0, ROOT_DIR)
    from hypothesis_swarm_lite import graph_store  # noqa: E402
    CLI = [sys.executable, "-m", "hypothesis_swarm_lite"]
    IS_CORE = False
    IS_PRO = False
else:
    ROOT_DIR = HERE
    sys.path.insert(0, HERE)
    import graph_store  # noqa: E402
    CLI = [sys.executable, os.path.join(HERE, "cli.py")]
    IS_PRO = os.path.isfile(os.path.join(HERE, "mcp_server.py"))
    IS_CORE = not IS_PRO


def run(args, root=None, env=None, timeout=60):
    cmd = CLI + (["--root", root] if root else []) + list(args)
    p = subprocess.run(cmd, cwd=ROOT_DIR, capture_output=True, timeout=timeout, env=env)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


HOLDER = r'''
import sys, time, os
sys.path.insert(0, sys.argv[1])
PKG = sys.argv[4]
if PKG:
    from hypothesis_swarm_lite import graph_store as gs
else:
    import graph_store as gs
root, hold = sys.argv[2], float(sys.argv[3])
with gs.runtime_lock(root):
    sys.stdout.write("locked\n"); sys.stdout.flush()
    time.sleep(hold)
'''


class Holder:
    def __init__(self, root, hold=30):
        self.p = subprocess.Popen([sys.executable, "-c", HOLDER, ROOT_DIR, root, str(hold),
                                   "lite" if LITE else ""], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        line = self.p.stdout.readline()
        assert line.strip() == b"locked", line

    def release(self):
        self.p.kill()
        self.p.wait()
        self.p.stdout.close()
        self.p.stderr.close()


class Round1Gaps(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="hs-r1-")
        self.root = os.path.join(self.base, "rt")
        rc, out = run(["seed"], self.root)
        self.assertEqual(rc, 0, out)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    # ---- Core --version
    @unittest.skipUnless(IS_CORE, "Core only")
    def test_core_version_flag(self):
        rc, out = run(["--version"])
        self.assertEqual(rc, 0, out)
        with open(os.path.join(ROOT_DIR, "VERSION"), encoding="utf-8") as fh:
            self.assertIn(fh.read().strip(), out)
        self.assertIn("core", out)

    # ---- Pro ships examples
    @unittest.skipUnless(IS_PRO, "Pro only")
    def test_pro_pyproject_ships_examples(self):
        with open(os.path.join(ROOT_DIR, "pyproject.toml"), encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn('examples = ["examples/deep_work_seed.json"]', text)
        self.assertIn('"examples/user_notes" = ["examples/user_notes/*.md"]', text)

    @unittest.skipUnless(IS_PRO, "Pro only")
    def test_pro_seed_finds_examples_in_sys_prefix_when_installed(self):
        import seed_example
        fake_prefix = os.path.join(self.base, "prefix")
        os.makedirs(os.path.join(fake_prefix, "examples", "user_notes"))
        shutil.copy(os.path.join(ROOT_DIR, "examples", "deep_work_seed.json"),
                    os.path.join(fake_prefix, "examples", "deep_work_seed.json"))
        with mock.patch.object(seed_example, "HERE", os.path.join(self.base, "site-packages")), \
                mock.patch.object(sys, "prefix", fake_prefix):
            self.assertEqual(seed_example._examples_dir(), os.path.join(fake_prefix, "examples"))
        # source checkout keeps using the local examples folder
        self.assertEqual(seed_example._examples_dir(), os.path.join(ROOT_DIR, "examples"))

    # ---- Windows (msvcrt) lock fallback, simulated
    def _fake_windows(self, busy):
        calls = []
        fake = types.ModuleType("msvcrt")
        fake.LK_NBLCK = 2
        fake.LK_UNLCK = 0

        def locking(fd, mode, nbytes):
            calls.append((mode, nbytes))
            if mode == fake.LK_NBLCK and busy[0]:
                raise OSError(36, "resource deadlock avoided")
        fake.locking = locking
        real_import = builtins.__import__

        def no_fcntl(name, *a, **k):
            if name == "fcntl":
                raise ImportError("no fcntl (simulated Windows)")
            if name == "msvcrt":
                return fake
            return real_import(name, *a, **k)
        return calls, fake, mock.patch.object(builtins, "__import__", no_fcntl)

    def test_windows_lock_fallback_acquires_and_releases(self):
        busy = [False]
        calls, fake, patcher = self._fake_windows(busy)
        path = os.path.join(self.root, "data", ".lock")
        with open(path, "a+") as fh:
            with patcher:
                self.assertTrue(graph_store._try_lock(fh))
                graph_store._unlock(fh)
        self.assertEqual(calls, [(fake.LK_NBLCK, 1), (fake.LK_UNLCK, 1)])

    def test_windows_lock_fallback_reports_busy(self):
        busy = [True]
        calls, fake, patcher = self._fake_windows(busy)
        path = os.path.join(self.root, "data", ".lock")
        with open(path, "a+") as fh:
            with patcher:
                self.assertFalse(graph_store._try_lock(fh))

    def test_windows_lock_fallback_runtime_lock_times_out_cleanly(self):
        busy = [True]
        calls, fake, patcher = self._fake_windows(busy)
        with patcher:
            t0 = time.time()
            with self.assertRaises(graph_store.GraphError) as cm:
                with graph_store.runtime_lock(self.root, timeout=0.3):
                    pass
            self.assertLess(time.time() - t0, 5)
        self.assertIn("locked", str(cm.exception))
        self.assertNotIn(path_key := os.path.join(os.path.abspath(self.root), "data", ".lock"),
                         graph_store._HELD_LOCKS)

    def test_windows_lock_fallback_runtime_lock_roundtrip(self):
        busy = [False]
        calls, fake, patcher = self._fake_windows(busy)
        with patcher:
            with graph_store.runtime_lock(self.root):
                with graph_store.runtime_lock(self.root):  # re-entrant
                    pass
        self.assertEqual([c[0] for c in calls], [fake.LK_NBLCK, fake.LK_UNLCK])

    # ---- configurable lock wait
    def test_lock_timeout_env_default_and_parsing(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HSWARM_LOCK_TIMEOUT", None)
            self.assertEqual(graph_store.lock_timeout_seconds(), 120.0)
            os.environ["HSWARM_LOCK_TIMEOUT"] = "2.5"
            self.assertEqual(graph_store.lock_timeout_seconds(), 2.5)
            for bad in ("abc", "-1", "nan", "inf"):
                os.environ["HSWARM_LOCK_TIMEOUT"] = bad
                with self.assertRaises(graph_store.GraphError):
                    graph_store.lock_timeout_seconds()

    def test_lock_timeout_env_shortens_wait_when_busy(self):
        h = Holder(self.root)
        try:
            env = dict(os.environ, HSWARM_LOCK_TIMEOUT="1")
            t0 = time.time()
            rc, out = run(["run", "--cycles", "1"], self.root, env=env)
            dt = time.time() - t0
        finally:
            h.release()
        self.assertNotIn("Traceback", out)
        self.assertNotEqual(rc, 0, out)
        self.assertIn("locked", out)
        self.assertLess(dt, 15, out)

    def test_lock_timeout_flag_shortens_wait_when_busy(self):
        h = Holder(self.root)
        try:
            t0 = time.time()
            p = subprocess.run(CLI + ["--root", self.root, "--lock-timeout", "1", "harvest"], cwd=ROOT_DIR,
                               capture_output=True, timeout=60)
            dt = time.time() - t0
        finally:
            h.release()
        out = (p.stdout + p.stderr).decode()
        self.assertNotIn("Traceback", out)
        self.assertNotEqual(p.returncode, 0, out)
        self.assertIn("locked", out)
        self.assertLess(dt, 15, out)

    def test_lock_timeout_invalid_values_are_clean_errors(self):
        for args, env in ((["--lock-timeout", "abc", "harvest"], None),
                          (["--lock-timeout", "-2", "harvest"], None),
                          (["--lock-timeout=nan", "harvest"], None),
                          (["harvest"], dict(os.environ, HSWARM_LOCK_TIMEOUT="soon"))):
            p = subprocess.run(CLI + ["--root", self.root] + args, cwd=ROOT_DIR, capture_output=True,
                               timeout=60, env=env)
            out = (p.stdout + p.stderr).decode()
            self.assertNotIn("Traceback", out)
            self.assertEqual(p.returncode, 2, out)
            self.assertIn("lock", out.lower())

    def test_lock_released_after_holder_killed(self):
        h = Holder(self.root, hold=60)
        h.release()
        env = dict(os.environ, HSWARM_LOCK_TIMEOUT="5")
        rc, out = run(["run", "--cycles", "1"], self.root, env=env)
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()


def mcp_exchange(root, wires, wait=2.0):
    """Send raw wires to the Pro MCP server, return list of raw responses (None on timeout)."""
    import select
    p = subprocess.Popen([sys.executable, os.path.join(ROOT_DIR, "mcp_server.py"), "--workspace", root],
                         cwd=ROOT_DIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out = []
    try:
        for wire, framing in wires:
            p.stdin.write(wire)
            p.stdin.flush()
            r, _, _ = select.select([p.stdout], [], [], wait)
            if not r:
                out.append(None)
                continue
            if framing == "header":
                hdr = p.stdout.readline()
                ln = int(hdr.split(b":")[1])
                p.stdout.readline()
                out.append(p.stdout.read(ln))
            else:
                out.append(p.stdout.readline())
        p.stdin.close()
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
        err = p.stderr.read().decode("utf-8", "replace")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        for st in (p.stdin, p.stdout, p.stderr):
            try:
                st.close()
            except Exception:
                pass
    return out, p.returncode, err


class Round1Findings(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="hs-r1f-")
        self.root = os.path.join(self.base, "rt")
        rc, out = run(["seed"], self.root)
        self.assertEqual(rc, 0, out)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    @unittest.skipUnless(IS_PRO, "Pro only")
    def test_mcp_lone_surrogate_does_not_kill_server(self):
        wires = [(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                              "params": {"name": "no_such_tool", "arguments": "\ud800"}}).encode() + b"\n", "line"),
                 (json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                              "params": {"name": "get_node", "arguments": {"node_id": "\udfff"}}}).encode() + b"\n", "line"),
                 (b'{"jsonrpc": "2.0", "id": 3, "method": "ping"}\n', "line")]
        out, rc, err = mcp_exchange(self.root, wires)
        self.assertNotIn("Traceback", err)
        self.assertEqual(rc, 0, err)
        for resp in out:
            self.assertIsNotNone(resp, "server stopped responding")
            json.loads(resp.decode("utf-8"))
        self.assertEqual(json.loads(out[2])["id"], 3)

    @unittest.skipUnless(IS_PRO, "Pro only")
    def test_mcp_empty_batch_gets_invalid_request(self):
        body = b"[]"
        wires = [(b"[]\n", "line"),
                 (b"Content-Length: 2\r\n\r\n" + body, "header"),
                 (b'{"jsonrpc": "2.0", "id": 3, "method": "ping"}\n', "line")]
        out, rc, err = mcp_exchange(self.root, wires)
        self.assertNotIn("Traceback", err)
        for resp in out[:2]:
            self.assertIsNotNone(resp, "empty batch got no response")
            obj = json.loads(resp.decode("utf-8"))
            if isinstance(obj, list):
                obj = obj[0]
            self.assertEqual(obj["error"]["code"], -32600)
        self.assertEqual(json.loads(out[2])["id"], 3)

    @unittest.skipIf(IS_CORE, "Core has no vault import")
    def test_non_utf8_filename_in_vault_imports(self):
        v = os.path.join(self.base, "vault")
        os.makedirs(v)
        with open(os.path.join(os.fsencode(v), b"latin1_\xff\xfe.md"), "wb") as fh:
            fh.write(b"# l\n\nMorning focus blocks completed 7 of 9 planned tasks.\n")
        with open(os.path.join(v, "ok.md"), "w", encoding="utf-8") as fh:
            fh.write("# ok\n\nAfternoon blocks had 2 interruptions.\n")
        rc, out = run(["import-vault", v], self.root)
        self.assertNotIn("Traceback", out)
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out)["created_count"], 2)
        rc, out = run(["import-vault", v], self.root)
        self.assertEqual(rc, 0, out)
        self.assertEqual(json.loads(out)["created_count"], 0)
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)

    def _temps(self):
        found = []
        for d in ("data", os.path.join("data", "nodes")):
            dd = os.path.join(self.root, d)
            for fn in os.listdir(dd):
                if fn.startswith(".tmp-") and fn.endswith(".part"):
                    found.append(os.path.join(dd, fn))
        return found

    def test_stale_temp_files_from_killed_writer_are_swept(self):
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)
        old = time.time() - 3600
        stale = [os.path.join(self.root, "data", ".tmp-aaaa.part"),
                 os.path.join(self.root, "data", "nodes", ".tmp-bbbb.part")]
        fresh = os.path.join(self.root, "data", ".tmp-cccc.part")
        for p in stale:
            with open(p, "w") as fh:
                fh.write("partial")
            os.utime(p, (old, old))
        with open(fresh, "w") as fh:
            fh.write("in progress")
        rc, out = run(["run", "--cycles", "1"], self.root)
        self.assertEqual(rc, 0, out)
        for p in stale:
            self.assertFalse(os.path.exists(p), p)
        self.assertTrue(os.path.exists(fresh), "fresh temp file of a write in progress must be kept")
        with open(os.path.join(self.root, "data", "graph.json"), encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["cycle"], 2)
