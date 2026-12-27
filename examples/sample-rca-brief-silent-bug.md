# Root-Cause Brief: INV-0001

**Symptom:** Member orders are priced far below the expected discounted total since the 17:05 deploy (no exception)

**Failure hotspots:** `test_pricing.py:16` (AssertionError: -275.0 != 22.0; AssertionError: -900.0 != 90.0), `test_pricing.py:11` (AssertionError: -275.0 != 22.0; AssertionError: -900.0 != 90.0)

## Deterministic Bisect Proof

Status: **proven**

First-bad commit: `3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16` ('Simplify discount calculation in line_total'), changed files: pricing.py
Parent `f641f9af56fa0e6477802d860ce61fe8ef31ab1e` passed (exit 0); commit `3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16` failed (exit 1).

Proof:
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: -    return round(subtotal * (1 - discount_percent / 100.0), 2)

| commit | subject | exit | result | ms |
| --- | --- | --- | --- | --- |
| `3a58bb60d0` | Simplify discount calculation in line_total | 1 | fail | 47 |
| `06dc985434` | Initial working order pricing service with tests | 0 | pass | 43 |
| `f641f9af56` | Docs: add run instructions | 0 | pass | 44 |

Cleanup: temp worktree removed = True; target repo unchanged = True.

## Leading root cause

**H-0002** (confidence 0.79, status supported) - commit `3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16`

Recent commit 3a58bb60d0 ('Simplify discount calculation in line_total') touching pricing.py causes the incident.

- EV-0002 supports (strength 0.95) - deterministic bisect: parent f641f9af56 passed, commit 3a58bb60d0 failed:
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: -    return round(subtotal * (1 - discount_percent / 100.0), 2)
  > test output line 9:   File "/path/to/hypothesis-swarm/rca_demo_silent/silent_repo/test_pricing.py", line 16, in test_order_total_sums_lines
  > test output line 12: AssertionError: -275.0 != 22.0

## Ruled-out hypotheses

### H-0001 (weakened, confidence 0.24) - commit `06dc9854343a8570d41a1340f8f83356eabf2845`

Regression from commit 06dc985434 ('Initial working order pricing service with tests') which changed test_pricing.py at hotspot test_pricing.py:16, test_pricing.py:11 causes the incident.

- EV-0003 contradicts (strength 0.85) - bisect ran the failing test on commit 06dc985434 and it passed:
  > worktree bisect: commit 06dc9854343a8570d41a1340f8f83356eabf2845 passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

### H-0003 (weakened, confidence 0.24) - commit `f641f9af56fa0e6477802d860ce61fe8ef31ab1e`

Recent commit f641f9af56 ('Docs: add run instructions') touching README.md causes the incident.

- EV-0004 contradicts (strength 0.85) - bisect ran the failing test on commit f641f9af56 and it passed:
  > worktree bisect: commit f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

### H-0004 (weakened, confidence 0.26)

A configuration or environment change causes the incident.

- EV-0001 contradicts (strength 0.80) - no recent commit changed a config file:
  > git log of 3 recent commits: no config file changed (changed files: README.md, pricing.py, test_pricing.py)
  > commit 06dc9854343a8570d41a1340f8f83356eabf2845 touched test_pricing.py: +import unittest


## Open / needs more data

_none_

## Provenance and confidence trail

### H-0001 (weakened, confidence 0.24)

- prior 0.500 (initial prior at proposal)
- 0.500 -> 0.245 | rca probe git_bisect: contradicts | refs: EV-0003
- EV-0003 contradicts from `rca:git_bisect:H-0001` - grounded
  > worktree bisect: commit 06dc9854343a8570d41a1340f8f83356eabf2845 passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

### H-0002 (supported, confidence 0.79)

- prior 0.500 (initial prior at proposal)
- 0.500 -> 0.785 | rca probe git_bisect: supports | refs: EV-0002
- EV-0002 supports from `rca:git_bisect:H-0002` - grounded
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: -    return round(subtotal * (1 - discount_percent / 100.0), 2)
  > test output line 9:   File "/path/to/hypothesis-swarm/rca_demo_silent/silent_repo/test_pricing.py", line 16, in test_order_total_sums_lines
  > test output line 12: AssertionError: -275.0 != 22.0

### H-0003 (weakened, confidence 0.24)

- prior 0.500 (initial prior at proposal)
- 0.500 -> 0.245 | rca probe git_bisect: contradicts | refs: EV-0004
- EV-0004 contradicts from `rca:git_bisect:H-0003` - grounded
  > worktree bisect: commit f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); first-bad commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1)
  > worktree bisect: parent f641f9af56fa0e6477802d860ce61fe8ef31ab1e passed (exit 0); commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 failed (exit 1): FAIL: test_order_total_sums_lines (test_pricing.PricingTests.test_order_total_sums_lines)
  > commit 3a58bb60d0568d9cbbe902d8b8dec2c4e1235e16 touched pricing.py: +    return round(subtotal * (1 - discount_percent), 2)  # treat discount as a fraction

### H-0004 (weakened, confidence 0.26)

- prior 0.500 (initial prior at proposal)
- 0.500 -> 0.260 | rca probe git: contradicts | refs: EV-0001
- EV-0001 contradicts from `rca:git:H-0004` - grounded
  > git log of 3 recent commits: no config file changed (changed files: README.md, pricing.py, test_pricing.py)
  > commit 06dc9854343a8570d41a1340f8f83356eabf2845 touched test_pricing.py: +import unittest

Provenance warnings: 0
