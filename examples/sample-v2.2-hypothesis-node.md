---
id: "H-0002"
statement: "Scheduling a 90-minute deep-work block in the morning, before the first calendar meeting, raises completion of the planned deep-work task compared with starting the block after standup."
domain_tags:
  - "scheduling"
  - "morning-focus-block"
key_assumptions:
  - "Morning and post-standup blocks involved comparable task types."
  - "Completion of the planned task is a fair proxy for deep-work output."
predicted_outcome: "Morning pre-meeting blocks show a higher planned-task completion rate than blocks started after standup."
confidence: 0.7268
status: "supported"
parent_ids: []
child_ids: []
created_at: "2026-12-28T15:25:33+00:00"
updated_at: "2026-12-28T15:25:37+00:00"
last_explored_at: null
last_explored_cycle: null
addresses_gap: "G-0001"
suggested_test: "For two weeks, alternate morning pre-meeting blocks and post-standup blocks on matched weekdays and compare planned-task completion counts."
priority_score: 0.7983
priority_breakdown:
  novelty: 0.8974
  info_gain: 0.5464
  feasibility: 0.8
  relevance: 1.0
proof_criteria: "Two logged weeks where morning pre-meeting blocks finish the planned deep-work task on more days than post-standup blocks"
proof_criteria_locked: true
review_by: "2027-01-15"
type: "hypothesis"
---

# H-0002 hypothesis

Scheduling a 90-minute deep-work block in the morning, before the first calendar meeting, raises completion of the planned deep-work task compared with starting the block after standup.

## Confidence

**0.727** (status: supported)

## Key assumptions

- Morning and post-standup blocks involved comparable task types.
- Completion of the planned task is a fair proxy for deep-work output.

## Predicted outcome

Morning pre-meeting blocks show a higher planned-task completion rate than blocks started after standup.

## Evidence trail

- cycle 1 | prior 0.500 | initial prior at proposal
- cycle 1 | 0.500 -> 0.727 | evidence: 2 support, 0 contradict, 0 mixed; critique adjustment -0.02 | refs: EV-0004, EV-0005, C-0002

## Suggested next test

For two weeks, alternate morning pre-meeting blocks and post-standup blocks on matched weekdays and compare planned-task completion counts.

## Proof Criteria (Locked)

Two logged weeks where morning pre-meeting blocks finish the planned deep-work task on more days than post-standup blocks

## Links

- ADDRESSES_GAP -> [[G-0001]]
- [[EV-0004]] SUPPORTS -> this
- [[EV-0005]] SUPPORTS -> this
- ALTERNATIVE_TO -> [[H-0001]]
- [[H-0003]] ALTERNATIVE_TO -> this
- [[X-0002]] TESTS -> this
