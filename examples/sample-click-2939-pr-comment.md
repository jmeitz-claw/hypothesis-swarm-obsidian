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
