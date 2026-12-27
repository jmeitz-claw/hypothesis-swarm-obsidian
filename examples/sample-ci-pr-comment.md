<!-- hypothesis-swarm-rca-triage -->

## Hypothesis Swarm CI triage (PR #42)

**Status:** `PROVEN`

**Symptom:** Member orders are priced far below the expected discounted total since the 17:05 deploy (no exception)

**CI run:** [https://github.com/example/silent-bug/actions/runs/1](https://github.com/example/silent-bug/actions/runs/1)

### First-bad commit

- Commit: `3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16`
- Subject: Simplify discount calculation in line_total
- Changed files: `pricing.py`
- Parent `f641f9af56fa0e6477802d860ce61fe8ef31ab1e` passed (exit 0); commit `3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16` failed (exit 1).
- Cleanup: temp worktree removed = True; target repo unchanged = True.

### Leading root cause

**H-0002** (supported, confidence 0.79)

Recent commit 3a58bb60d0 ('Simplify discount calculation in line_total') touching pricing.py causes the incident.

### Ruled-out hypotheses

| Hypothesis | Status | Confidence | Statement |
| --- | --- | --- | --- |
| H-0001 | weakened | 0.24 | Regression from commit 06dc985434 ('Initial working order pricing service with tests') which changed test_pricing.py at hotspot test_pricing.py:16, test_pricing.py:11 causes the incident. |
| H-0003 | weakened | 0.24 | Recent commit f641f9af56 ('Docs: add run instructions') touching README.md causes the incident. |
| H-0004 | weakened | 0.26 | A configuration or environment change causes the incident. |

<details>
<summary>Evidence & Bisect Proof</summary>

Bisect status: **proven**

> worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
> commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction
> commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: -    return round(subtotal * (1 - discount_percent / 100.0), 2)

| commit | subject | exit | result |
| --- | --- | --- | --- |
| `3a58bb60d0` | Simplify discount calculation in line_total | 1 | fail |
| `06dc985434` | Initial working order pricing service with tests | 0 | pass |
| `f641f9af56` | Docs: add run instructions | 0 | pass |

Cleanup: temp worktree removed = True; target repo unchanged = True.

#### H-0001 (weakened, confidence 0.24)

Regression from commit 06dc985434 ('Initial working order pricing service with tests') which changed test_pricing.py at hotspot test_pricing.py:16, test_pricing.py:11 causes the incident.

- EV-0003 contradicts from `rca:git_bisect:H-0001`
  > worktree bisect: commit 06dc9854343a8570d41a1340f8f83356eabf2845 passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

#### H-0002 (supported, confidence 0.79)

Recent commit 3a58bb60d0 ('Simplify discount calculation in line_total') touching pricing.py causes the incident.

- EV-0002 supports from `rca:git_bisect:H-0002`
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: -    return round(subtotal * (1 - discount_percent / 100.0), 2)
  > test output line 9:   File "/path/to/repo/test_pricing.py", line 16, in test_order_total_sums_lines
  > test output line 12: AssertionError: -275.0 != 22.0

#### H-0003 (weakened, confidence 0.24)

Recent commit f641f9af56 ('Docs: add run instructions') touching README.md causes the incident.

- EV-0004 contradicts from `rca:git_bisect:H-0003`
  > worktree bisect: commit f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

#### H-0004 (weakened, confidence 0.26)

A configuration or environment change causes the incident.

- EV-0001 contradicts from `rca:git:H-0004`
  > git log of 3 recent commits: no config file changed (changed files: README.md, pricing.py, test_pricing.py)
  > commit 06dc9854343a8570d41a1340f8f83356eabf2845 touched test_pricing.py: +import unittest

</details>

Provenance warnings: 0

Target repository unchanged (HEAD, index, tracked files): True
