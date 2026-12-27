# Open-Source RCA Benchmark: pallets/click issue #2939

Run date: Sunday Dec 27, 2026 (America/New_York). Engine: Hypothesis Swarm Pro v2.1 (original run before fixes; re-run after the merge-commit fixes, see below). Host Python: 3.13.5. Git: 2.47.3.

## Upstream repository

- Repo: **pallets/click** — https://github.com/pallets/click (pure Python, no runtime dependencies on Linux, `src/` layout)
- Clone: full history, `git clone https://github.com/pallets/click ./click`
- Clone HEAD at run time: `fb0a8e1a6283e5267478120a6cc0a01909fff3b0` (branch `main`)

## The real historical regression

- **Regression commit (REG_SHA):** `262bdf02288daf9a37b9e815b44acafd62b5c6fe` — "Raise an exception on end of input in CliRunner (#2934)" (merge commit, parents `cfa6f4ad3e0078db43f866246b483544afa33ed3` and `80efdf6c10c51884416d11b3b575f61157af77fa`). It made `_NamedTextIOWrapper.__next__` raise `EOFError`, which makes a `CliRunner.invoke` of a command with a `File("-")` option abort with `Aborted!` when stdin reaches EOF.
- **Upstream fix commit (FIX_SHA):** `93c6966eb3a575c2b600434d1cc9f4b3aee505ac` — "testing/CliRunner: Fix regression related to EOF introduced in 262bdf0" ("Fixes #2939"). The same fix was later merged to `main` as `2a0e3ba907927ade6951d5732b775f11b54cb766` (#2940).
- **good_ref:** `5961d31fb566f089ad468a5b26a32f1ebfa7f63e` — "Introduce Parameter.deprecated + Command.deprecated message customization (#2271)" (ancestor before REG_SHA)
- **bad_ref:** `b63239d657aab7c4e04667a62e7177f617b37230` — "Expect alternate errors in test_file_surrogates() (#2946)" (= `93c6966e^`, the last commit before the fix)
- Range `good_ref..bad_ref`: **38 first-parent commits** (132 commits counting all branches).

## Test command (Option A: untouched upstream commits, no overlay, no synthetic commits)

The regression test in `tests/test_chain.py::test_pipeline` was *edited* by the regression commit itself (262bdf0 changed its assertions to tolerate `Aborted!`), and pytest is not a dependency of the checkout, so the check is a standalone stdlib script that mirrors the pre-regression / post-fix assertions of `test_pipeline`. It lives outside the repo and imports click from the worktree's `src/`:

`examples/repro_click_2939.py` (included in this bundle, outside the click checkout)

```
python3 /absolute/path/to/hypothesis-swarm-pro-v2.1/examples/repro_click_2939.py
```

Manual verification (detached worktree per commit, exit code of the script):

| commit | exit |
| --- | --- |
| `5961d31f` (good_ref) | 0 |
| every first-parent commit from `88328fc8` through `cfa6f4ad` (34 commits) | 0 |
| `262bdf02` (REG_SHA) | 1 — `REGRESSION #2939: exit_code=1 exception=SystemExit(1) output='foo\nbar\n\nAborted!\n'` |
| `134951fa`, `2d610e36`, `b63239d6` (bad_ref) | 1 |
| `93c6966e` (FIX_SHA) | 0 |

So the result is monotonic: PASS before 262bdf02, FAIL from 262bdf02 through bad_ref, PASS again at the fix.

## Reproducible command

```
cd /absolute/path/to/hypothesis-swarm-pro-v2.1 && python3 cli.py rca ci-triage \
  --symptom "click #2939: CliRunner.invoke of a command with a File('-') option aborts with 'Aborted!' when stdin reaches EOF" \
  --repo /absolute/path/to/click \
  --good-ref 5961d31fb566f089ad468a5b26a32f1ebfa7f63e \
  --bad-ref b63239d657aab7c4e04667a62e7177f617b37230 \
  --test-cmd "python3 /absolute/path/to/hypothesis-swarm-pro-v2.1/examples/repro_click_2939.py" \
  --allow-commands --flaky-retries 2 --max-commits 100 \
  --out-dir ./click-2939-output
```

`--max-commits 100` covers the full 38-commit range. Since the fix, the default `--max-commits 30` no longer silently narrows this explicit range; it reports `RANGE_EXCEEDS_MAX_COMMITS` (see below).

## Re-run after fixes (Sunday Dec 27, 2026, ~5:45 PM ET)

The four findings below were fixed in the v2.1 engine (`rca_probes.py`, `rca.py`, `rca_ci.py`; new tests in `test_rca_merge_commits.py`). Engine test suite: **154/154 pass** with `-W error` on Python 3.13.5 and Python 3.9.25 (144 existing + 10 new).

Same command as above (`--max-commits 100`, `--flaky-retries 2`), PR comment reproduced in `examples/sample-click-2939-pr-comment.md`:

| Metric | Value |
| --- | --- |
| Exit code | 0 |
| Status | `PROVEN` (bisect status `proven`) |
| Commits in range (first-parent, good..bad) | 38 (`total_commits_in_range` 38, history length 39 including good_ref, `range_truncated` false) |
| Bisect commits tested | 7 (`checkouts` = 7): b63239d657 fail, 5961d31fb5 pass, f14b75063f pass, 937c68dd15 pass, b7cf06970e pass, 262bdf0228 fail, cfa6f4ad3e pass |
| Flaky gate | `{"attempts": 2, "passed": 0, "failed": 2, "exit_codes": [1, 1], "is_flaky": false}` |
| first_bad_commit | `262bdf02288daf9a37b9e815b44acafd62b5c6fe` (merge commit, `is_merge: true`) |
| Changed files | all 5: `CHANGES.rst`, `src/click/testing.py`, `tests/test_chain.py`, `tests/test_termui.py`, `tests/test_utils.py` |
| Counterfactual revert proof | `proven_fix` (`is_merge_commit: true`, `mainline_parent: 1`): "Reverting 262bdf0228 on b63239d657aab7c4e04667a62e7177f617b37230 cleanly restores PASS (exit 0)" |
| Recent-commit hypotheses | now anchored on bad_ref: `b63239d657` and `7559bb8fb8` (both weakened), no longer the clone's HEAD `fb0a8e1a` |
| Provenance warnings | 0 |
| Wall-clock time | 2.610 s |
| Temp worktree removed | True |
| Target repo unchanged | True (HEAD `fb0a8e1a6283e5267478120a6cc0a01909fff3b0`, `git status --porcelain`, index hash and `git worktree list` identical before and after) |

Default `--max-commits` (30) on the same 38-commit explicit range, result: status `RANGE_EXCEEDS_MAX_COMMITS`, `first_bad_commit: null`, reason: "Range 5961d31fb566f089ad468a5b26a32f1ebfa7f63e..b63239d657aab7c4e04667a62e7177f617b37230 has 38 commits, exceeding --max-commits 30; re-run with --max-commits 38 (or higher) so no commits are silently skipped." Target repo unchanged.

## Original findings (before fixes) and resolution

1. **Merge-commit revert proof failed** (`revert_failed`, "is a merge but no -m option was given"). **Fixed:** the revert proof detects merge commits via `git rev-list --parents -n 1` and reverts with `-m 1`, recording `is_merge_commit` / `mainline_parent`. Now `proven_fix`.
2. **Merge commits reported as changing no files** (`Changed files: _none_`). **Fixed:** changed files and patches are taken relative to the first parent (`git show --first-parent -m ...`; note `git diff-tree -m --first-parent` unions diffs against every parent, so it was not used). Now lists all 5 files.
3. **Default `--max-commits 30` silently narrowed an explicit range.** **Fixed:** an explicit `good_ref..bad_ref` range larger than `max_commits` now returns `range_exceeds_max_commits` (CI status `RANGE_EXCEEDS_MAX_COMMITS`) and blames no commit. Auto-walks without `good_ref` still cap at `max_commits` and record `range_truncated`.
4. **Recent-commit hypotheses came from the clone's HEAD.** **Fixed:** recon is anchored on `bad_ref`.

Side effect: `ci-triage` also writes its brief to `rca_brief.{json,md}` and `data/` in the engine folder (runtime output, not part of the bundle).

## Artifacts

- `examples/sample-click-2939-pr-comment.md` — the verbatim `pr_comment.md` from the post-fix full-range run (`--max-commits 100`)
- `examples/repro_click_2939.py` — the regression check script
- The post-fix run without `--max-commits` reports `RANGE_EXCEEDS_MAX_COMMITS` (see above).


Dependency-drift polish: `pyproject.toml` changes are reported only when dependency sections or keys change (version, `requires-python`, license, and lint metadata bumps are ignored), and the PR comment lists at most 5 drift bullets. The comment below is from the re-run after that polish; the bisect result, changed files, and two-sided `-m 1` revert proof are unchanged.

## Verbatim post-fix `pr_comment.md` (`examples/sample-click-2939-pr-comment.md`)

```markdown
<!-- hypothesis-swarm-rca-triage -->

## Hypothesis Swarm CI triage

**Status:** `PROVEN`

**Symptom:** click #2939: CliRunner.invoke of a command with a File('-') option aborts with 'Aborted!' when stdin reaches EOF

### First-bad commit

- Commit: `262bdf02288daf9a37b9e815b44acafd62b5c6fe`
- Subject: Raise an exception on end of input in CliRunner (#2934)
- Changed files (merge commit, vs first parent): `CHANGES.rst`, `src/click/testing.py`, `tests/test_chain.py`, `tests/test_termui.py`, `tests/test_utils.py`
- Parent `cfa6f4ad3e0078db43f866246b483544afa33ed3` passed (exit 0); commit `262bdf02288daf9a37b9e815b44acafd62b5c6fe` failed (exit 1).
- Cleanup: temp worktree removed = True; target repo unchanged = True.
- Two-sided proof: reverting `262bdf0228` on b63239d657aab7c4e04667a62e7177f617b37230 restores PASS (exit 0). (merge commit reverted with `-m 1`)

### Dependency / lockfile drift

- Dependency drift: commit `2e1c74264b` (use uv (#2918)) changed `pyproject.toml`: `+[dependency-groups]`; `+dev = [`; `+"ruff",`; `+"tox",`; `+"tox-uv",`; `+]`; `+docs = [`; `+"myst-parser",`; `+"pallets-sphinx-themes",`; `+"sphinx",`; `+"sphinx-tabs",`; `+"sphinxcontrib-log-cabinet",` (truncated)
- Dependency drift: commit `2e1c74264b` (use uv (#2918)) changed `uv.lock`: `+version = 1`; `+revision = 2`; `+requires-python = ">=3.10"`; `+resolution-markers = [`; `+    "python_full_version >= '3.12'",`; `+    "python_full_version == '3.11.*'",`; `+    "python_full_version < '3.11'",`; `+]`; `+`; `+[[package]]`; `+name = "alabaster"`; `+version = "1.0.0"` (truncated)
- Dependency drift: commit `134951fa01` (release version 8.2.1 (#2936)) changed `uv.lock`: `-version = "8.2.1.dev0"`; `+version = "8.2.1"`

### Leading root cause

**H-0023** (supported, confidence 0.79)

Regression from commit 262bdf0228 ('Raise an exception on end of input in CliRunner (#2934)') which changed CHANGES.rst, src/click/testing.py, tests/test_chain.py, tests/test_termui.py, tests/test_utils.py causes the incident (proven by worktree bisect).

### Ruled-out hypotheses

| Hypothesis | Status | Confidence | Statement |
| --- | --- | --- | --- |
| H-0020 | weakened | 0.24 | Recent commit b63239d657 ('Expect alternate errors in test_file_surrogates() (#2946)') touching tests/test_types.py causes the incident. |
| H-0021 | weakened | 0.24 | Recent commit 7559bb8fb8 ('Expect alternate errors in test_file_surrogates()') touching tests/test_types.py causes the incident. |

<details>
<summary>Evidence & Bisect Proof</summary>

Bisect status: **proven**

> worktree bisect: parent cfa6f4ad3e0078db43f866246b483544afa33ed3 passed (exit 0); commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1): REGRESSION #2939: exit_code=1 exception=SystemExit(1) output='foo\nbar\n\nAborted!\n'
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched CHANGES.rst: +-   Fix EOF handling for stdin input in CliRunner. :issue:`2787`
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +    def __next__(self) -> str:  # type: ignore
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +        try:
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +            line = super().__next__()
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +        except StopIteration as e:
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +            raise EOFError() from e
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +        return line
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_chain.py: +    # last two lines are '' and 'Aborted!'
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_chain.py: +    assert result.output.splitlines()[:-2] == expect
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_chain.py: -    assert not result.exception
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_chain.py: -    assert result.output.splitlines() == expect
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_termui.py: +    result = runner.invoke(cli, input="\n")
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_termui.py: +        (True, "\n\n", "", ""),
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_termui.py: -    result = runner.invoke(cli)
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_termui.py: -        (True, "", "", ""),
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +def test_prompts_eof(runner):
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +    """If too few lines of input are given, prompt should exit, not hang."""
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +    @click.command
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +    def echo():
> commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched tests/test_utils.py: +        for _ in range(3):

| commit | subject | exit | result |
| --- | --- | --- | --- |
| `b63239d657` | Expect alternate errors in test_file_surrogates() (#2946) | 1 | fail |
| `5961d31fb5` | Introduce Parameter.deprecated + Command.deprecated message customization (#2271) | 0 | pass |
| `f14b75063f` | update dev dependencies | 0 | pass |
| `937c68dd15` | Convert options docs to md. (#2924) | 0 | pass |
| `b7cf06970e` | fix shell completion for nested groups (#2935) | 0 | pass |
| `262bdf0228` | Raise an exception on end of input in CliRunner (#2934) | 1 | fail |
| `cfa6f4ad3e` | Flush sys.stderr when CliRunner finalizes (#2933) | 0 | pass |

Cleanup: temp worktree removed = True; target repo unchanged = True.

#### H-0020 (weakened, confidence 0.24)

Recent commit b63239d657 ('Expect alternate errors in test_file_surrogates() (#2946)') touching tests/test_types.py causes the incident.

- EV-0014 contradicts from `rca:git_bisect:H-0020`
  > worktree bisect: commit b63239d657aab7c4e04667a62e7177f617b37230 comes after the first-bad commit; first-bad commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1)
  > worktree bisect: parent cfa6f4ad3e0078db43f866246b483544afa33ed3 passed (exit 0); commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1): REGRESSION #2939: exit_code=1 exception=SystemExit(1) output='foo\nbar\n\nAborted!\n'
  > commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched CHANGES.rst: +-   Fix EOF handling for stdin input in CliRunner. :issue:`2787`

#### H-0021 (weakened, confidence 0.24)

Recent commit 7559bb8fb8 ('Expect alternate errors in test_file_surrogates()') touching tests/test_types.py causes the incident.

- EV-0015 contradicts from `rca:git_bisect:H-0021`
  > worktree bisect: commit 7559bb8fb82f7bcb923bcb6b900c11472c6f227f comes after the first-bad commit; first-bad commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1)
  > worktree bisect: parent cfa6f4ad3e0078db43f866246b483544afa33ed3 passed (exit 0); commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1): REGRESSION #2939: exit_code=1 exception=SystemExit(1) output='foo\nbar\n\nAborted!\n'
  > commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched CHANGES.rst: +-   Fix EOF handling for stdin input in CliRunner. :issue:`2787`

#### H-0022 (open, confidence 0.50)

A configuration or environment change causes the incident.


#### H-0023 (supported, confidence 0.79)

Regression from commit 262bdf0228 ('Raise an exception on end of input in CliRunner (#2934)') which changed CHANGES.rst, src/click/testing.py, tests/test_chain.py, tests/test_termui.py, tests/test_utils.py causes the incident (proven by worktree bisect).

- EV-0013 supports from `rca:git_bisect:H-0023`
  > worktree bisect: parent cfa6f4ad3e0078db43f866246b483544afa33ed3 passed (exit 0); commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe failed (exit 1): REGRESSION #2939: exit_code=1 exception=SystemExit(1) output='foo\nbar\n\nAborted!\n'
  > commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched CHANGES.rst: +-   Fix EOF handling for stdin input in CliRunner. :issue:`2787`
  > commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +    def __next__(self) -> str:  # type: ignore
  > commit 262bdf02288daf9a37b9e815b44acafd62b5c6fe touched src/click/testing.py: +        try:

</details>

Provenance warnings: 0

Target repository unchanged (HEAD, index, tracked files): True
```
