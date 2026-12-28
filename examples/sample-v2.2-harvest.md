# Hypothesis Swarm harvest: Personal Deep-Work & Focus-Block Scheduling Optimization

After cycle 2. Leads for human review. Confidence is a tracked belief score, not a measured probability.

Graph counts: hypothesis 6, evidence 16, experiment 6, gap 4

## 1. H-0002 (supported, confidence 0.73)

Scheduling a 90-minute deep-work block in the morning, before the first calendar meeting, raises completion of the planned deep-work task compared with starting the block after standup.

- **Confidence:** 0.73. Trail: prior 0.50; c1 0.50->0.73 [EV-0004,EV-0005,C-0002]
- **Priority:** 0.798 {"novelty": 0.8974, "info_gain": 0.5464, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 2 supporting, 0 contradicting, 0 mixed
  - Supports EV-0004 (notes/morning_focus_log.md, strength 0.66): On weekdays when I started a 90-minute focus block before the first calendar meeting, I finished the planned deep-work task on 11 of 14 mornings.
  - Supports EV-0005 (notes/morning_focus_log.md, strength 0.57): On mornings when the first block started after standup, I finished the planned task on 4 of 9 mornings.
- **Proof criteria** [locked]: Two logged weeks where morning pre-meeting blocks finish the planned deep-work task on more days than post-standup blocks
  - Gate: passed. locked proof criteria addressed by grounded supporting evidence EV-0004
- **Review by:** 2027-01-15 (upcoming)
- **Key assumptions:**
  - Morning and post-standup blocks involved comparable task types.
  - Completion of the planned task is a fair proxy for deep-work output.
- **Suggested next test:** For two weeks, alternate morning pre-meeting blocks and post-standup blocks on matched weekdays and compare planned-task completion counts. (experiments: X-0002)

## 2. H-0003 (supported, confidence 0.74)

Splitting afternoon deep work into two 45-minute blocks separated by a 10-minute buffer completes more planned work than one 90-minute afternoon block on meeting-heavy days.

- **Confidence:** 0.74. Trail: prior 0.50; c1 0.50->0.74 [EV-0006,EV-0007,C-0003]
- **Priority:** 0.794 {"novelty": 0.9167, "info_gain": 0.516, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 2 supporting, 0 contradicting, 0 mixed
  - Supports EV-0006 (notes/afternoon_interruptions.md, strength 0.80): Two 45-minute afternoon blocks with a 10-minute buffer sometimes finished more of the planned work than one 90-minute afternoon block, especially on meeting-heavy days.
  - Supports EV-0007 (notes/morning_focus_log.md, strength 0.51): On weekdays when I started a 90-minute focus block before the first calendar meeting, I finished the planned deep-work task on 11 of 14 mornings.
- **Key assumptions:**
  - Meeting-heavy days can be identified in advance from the calendar.
  - The buffer is not used for unrelated work.
- **Suggested next test:** On meeting-heavy afternoons, alternate split blocks and single blocks and count planned work finished. (experiments: X-0003)

## 3. H-0005 (supported, confidence 0.67)

A 10-minute buffer between a focus block and the next meeting reduces context switches in the following hour.

- **Confidence:** 0.67. Trail: prior 0.50; c2 0.50->0.67 [EV-0014,EV-0015,EV-0016,C-0005]
- **Priority:** 0.778 {"novelty": 0.9118, "info_gain": 0.4668, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 2 supporting, 0 contradicting, 1 mixed
  - Supports EV-0015 (notes/morning_focus_log.md, strength 0.55): A short buffer of 10 minutes between the block and the next meeting made stopping cleanly easier.
  - Supports EV-0016 (notes/afternoon_interruptions.md, strength 0.53): Two 45-minute afternoon blocks with a 10-minute buffer sometimes finished more of the planned work than one 90-minute afternoon block, especially on meeting-heavy days.
  - Mixed EV-0014 (notes/long_block_counterexample.md, strength 0.56): On the 5 days I tried a single block longer than 120 minutes, I finished the main task but started fewer secondary tasks afterward, and I logged more context switches in the following hour.
- **Key assumptions:**
  - Stopping cleanly is what lowers later context switches.
  - Buffer days and non-buffer days have similar meeting loads.
- **Suggested next test:** Alternate buffer and no-buffer endings for two weeks and count context switches in the following hour. (experiments: X-0005)

## 4. H-0004 (open, confidence 0.46)

Batching notifications until the end of an afternoon focus block improves afternoon completion of planned deep-work tasks.

- **Confidence:** 0.46. Trail: prior 0.50; c2 0.50->0.46 [EV-0011,EV-0012,EV-0013,C-0004]
- **Priority:** 0.773 {"novelty": 0.6724, "info_gain": 0.6504, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 1 supporting, 1 contradicting, 1 mixed
  - Supports EV-0012 (notes/morning_focus_log.md, strength 0.58): On weekdays when I started a 90-minute focus block before the first calendar meeting, I finished the planned deep-work task on 11 of 14 mornings.
  - Contradicts EV-0013 (notes/afternoon_interruptions.md, strength 0.51): Afternoon focus blocks were interrupted by messages or ad-hoc requests on 8 of 12 days.
  - Mixed EV-0011 (notes/afternoon_interruptions.md, strength 0.48): When notifications were batched until the end of the block, afternoon completion improved, but it was still lower than the morning completion rate in the same weeks.
- **Key assumptions:**
  - Interruptions from messages are a main cause of lost afternoon completion.
  - Batched notifications can be deferred without missing urgent items.
- **Suggested next test:** Alternate batched and live notifications on afternoon blocks for two weeks and compare completion. (experiments: X-0004)

## 5. H-0006 (open, confidence 0.45)

Holding task type and weekday constant, the morning placement advantage for planned-task completion remains.

- **Confidence:** 0.45. Trail: prior 0.50; c2 0.50->0.45 [C-0006]
- **Priority:** 0.753 {"novelty": 0.9571, "info_gain": 0.9, "feasibility": 0.8, "relevance": 0.3333}
- **Evidence:** 0 supporting, 0 contradicting, 0 mixed
- **Progress:** insufficient_evidence. no evidence attached
  - Missing artifact: Evidence answering linked gap G-0003: Does batching notifications until the end of an afternoon block improve afternoon completion?
- **Key assumptions:**
  - Enough matched days exist to compare within the same task type and weekday.
- **Suggested next test:** Stratify the existing log by task type and weekday and recompute completion rates. (experiments: X-0006)

## 6. H-0001 (weakened, confidence 0.40)

A single deep-work block longer than 120 minutes raises context-switch cost in the following hour even when the main task gets finished.

- **Confidence:** 0.40. Trail: prior 0.50; c1 0.50->0.40 [EV-0001,EV-0002,EV-0003,C-0001]
- **Priority:** 0.790 {"novelty": 0.8533, "info_gain": 0.5572, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 0 supporting, 1 contradicting, 2 mixed
  - Contradicts EV-0003 (notes/long_block_counterexample.md, strength 0.41): It only suggests a tradeoff between finishing the main task and the rest of the day's plan.
  - Mixed EV-0001 (notes/long_block_counterexample.md, strength 0.82): Blocks longer than 120 minutes were rare.
  - Mixed EV-0002 (notes/long_block_counterexample.md, strength 0.66): On the 5 days I tried a single block longer than 120 minutes, I finished the main task but started fewer secondary tasks afterward, and I logged more context switches in the following hour.
- **Progress:** stalled, insufficient_evidence. no grounded supporting evidence; no new evidence for 1 cycle(s)
  - Missing artifact: Evidence answering linked gap G-0004: Does the effect for H-0001 hold when task type and weekday are held constant?
- **Key assumptions:**
  - Context switches logged in the following hour reflect switching cost.
  - Secondary-task starts are comparable across days.
- **Suggested next test:** Compare context switches in the hour after blocks of 90 minutes versus blocks longer than 120 minutes, holding task type fixed. (experiments: X-0001)

## Stalled or insufficient evidence

- H-0006 [insufficient_evidence]: no evidence attached
  - Needed: Evidence answering linked gap G-0003: Does batching notifications until the end of an afternoon block improve afternoon completion?
- H-0001 [stalled, insufficient_evidence]: no grounded supporting evidence; no new evidence for 1 cycle(s)
  - Needed: Evidence answering linked gap G-0004: Does the effect for H-0001 hold when task type and weekday are held constant?

## Open gaps on the frontier

- G-0002 (priority 0.872): Do short buffers between a focus block and the next meeting reduce context switches afterward?
- G-0004 (priority 0.641): Does the effect for H-0001 hold when task type and weekday are held constant?
