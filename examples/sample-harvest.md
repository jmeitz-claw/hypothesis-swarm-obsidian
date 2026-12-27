# Hypothesis Swarm harvest: Personal Deep-Work & Focus-Block Scheduling Optimization

After cycle 1. Leads for human review. Confidence is a tracked belief score, not a measured probability.

Graph counts: hypothesis 3, evidence 7, experiment 3, gap 4

## 1. H-0003 (supported, confidence 0.74)

Splitting afternoon deep work into two 45-minute blocks separated by a 10-minute buffer completes more planned work than one 90-minute afternoon block on meeting-heavy days.

- **Confidence:** 0.74. Trail: prior 0.50; c1 0.50->0.74 [EV-0006,EV-0007,C-0003]
- **Priority:** 0.797 {"novelty": 0.9286, "info_gain": 0.516, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 2 supporting, 0 contradicting, 0 mixed
  - Supports EV-0006 (notes/afternoon_interruptions.md, strength 0.80): Two 45-minute afternoon blocks with a 10-minute buffer sometimes finished more of the planned work than one 90-minute afternoon block, especially on meeting-heavy days.
  - Supports EV-0007 (notes/morning_focus_log.md, strength 0.51): On weekdays when I started a 90-minute focus block before the first calendar meeting, I finished the planned deep-work task on 11 of 14 mornings.
- **Key assumptions:**
  - Meeting-heavy days can be identified in advance from the calendar.
  - The buffer is not used for unrelated work.
- **Suggested next test:** On meeting-heavy afternoons, alternate split blocks and single blocks and count planned work finished. (experiments: X-0003)

## 2. H-0002 (supported, confidence 0.73)

Scheduling a 90-minute deep-work block in the morning, before the first calendar meeting, raises completion of the planned deep-work task compared with starting the block after standup.

- **Confidence:** 0.73. Trail: prior 0.50; c1 0.50->0.73 [EV-0004,EV-0005,C-0002]
- **Priority:** 0.796 {"novelty": 0.8889, "info_gain": 0.5464, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 2 supporting, 0 contradicting, 0 mixed
  - Supports EV-0004 (notes/morning_focus_log.md, strength 0.66): On weekdays when I started a 90-minute focus block before the first calendar meeting, I finished the planned deep-work task on 11 of 14 mornings.
  - Supports EV-0005 (notes/morning_focus_log.md, strength 0.57): On mornings when the first block started after standup, I finished the planned task on 4 of 9 mornings.
- **Key assumptions:**
  - Morning and post-standup blocks involved comparable task types.
  - Completion of the planned task is a fair proxy for deep-work output.
- **Suggested next test:** For two weeks, alternate morning pre-meeting blocks and post-standup blocks on matched weekdays and compare planned-task completion counts. (experiments: X-0002)

## 3. H-0001 (weakened, confidence 0.40)

A single deep-work block longer than 120 minutes raises context-switch cost in the following hour even when the main task gets finished.

- **Confidence:** 0.40. Trail: prior 0.50; c1 0.50->0.40 [EV-0001,EV-0002,EV-0003,C-0001]
- **Priority:** 0.781 {"novelty": 0.8136, "info_gain": 0.5572, "feasibility": 0.8, "relevance": 1.0}
- **Evidence:** 0 supporting, 1 contradicting, 2 mixed
  - Contradicts EV-0003 (notes/long_block_counterexample.md, strength 0.41): It only suggests a tradeoff between finishing the main task and the rest of the day's plan.
  - Mixed EV-0001 (notes/long_block_counterexample.md, strength 0.82): Blocks longer than 120 minutes were rare.
  - Mixed EV-0002 (notes/long_block_counterexample.md, strength 0.66): On the 5 days I tried a single block longer than 120 minutes, I finished the main task but started fewer secondary tasks afterward, and I logged more context switches in the following hour.
- **Key assumptions:**
  - Context switches logged in the following hour reflect switching cost.
  - Secondary-task starts are comparable across days.
- **Suggested next test:** Compare context switches in the hour after blocks of 90 minutes versus blocks longer than 120 minutes, holding task type fixed. (experiments: X-0001)

## Open gaps on the frontier

- G-0003 (priority 0.890): Does batching notifications until the end of an afternoon block improve afternoon completion?
- G-0002 (priority 0.864): Do short buffers between a focus block and the next meeting reduce context switches afterward?
- G-0004 (priority 0.645): Does the effect for H-0001 hold when other conditions and the sample mix are held constant?
