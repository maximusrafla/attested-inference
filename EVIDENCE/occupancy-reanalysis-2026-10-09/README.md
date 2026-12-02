# GPU contention test reanalysis, 2026-10-09

`OUTPUT.txt` is the output of `python gpu/occupancy_stats.py`. The script recomputes every measured
contention-test figure in the project's written report (not in this repository), its Section 5.6, Table 2 and Appendix D from the retained evidence of the July,
2026-09-03 and 2026-09-04 sessions, prints each beside the value the report states, and asserts that they agree
(240 assertions since 2026-10-14, when the pairs per constant-rate point and the positive controls' repeat count were added for the report's Table 2; 235 before; the last line of the output gives the count). Each assertion requires the computed value to
round to the figure the report prints: the tolerance is never wider than half a unit in that figure's last digit. No hardware was used; the script reads only
retained files under `EVIDENCE/` and `gpu/gpuout/` and writes nothing. A rerun is byte-identical (the bootstrap
uses a fixed seed).

What it does not compute: protocol settings that the harness code fixes (the input seeds, 900 + i for the clean
runs, 1200 + r for the same-process pairs, 1234 + r for the separate-process sweep and a fixed 1234 for the
duty sweep and the leak experiment, all in `gpu/tier05_bound.py`, `gpu/tier05_sweep.py` and
`gpu/e1_verifier_duty.py`), although it checks run lengths, challenge counts, repeats and the settle against
the parameters each file records; and statements the report labels argued, such as the bias of about 0.1% to
0.2% inferred from the same-process arm's 0.15% gain, which is printed beside the figure it rests on.

Why it exists: an outside statistics review found that the revised figures had no generating script in the
repository, and its re-check found that a first version of this script covered only some of them. The
archival analyses (`tier05_bound.py`, `e1v2_analyse.py`, `e1c_analyse.py`, `e1b-leak-vs-windows/ANALYSIS.txt`)
are unchanged so that their retained outputs still reproduce; where they print a figure the report no longer
uses, this script is the source.

What it covers, by section of the output:

0. Protocol settings each file records: run lengths, challenge lengths and counts, repeats, pairs, the settle.
1. The same-input spread: each zero-work setting's pairs, mean drop and standard deviation, the pooled 0.041%
   (15 degrees of freedom), its 95% interval (0.030% to 0.064%), the 4.6 standard errors of the -0.037% setting,
   and the 8-pair arm alone (0.045%).
2. Constant-rate hidden work against that spread, all fifteen points (same process on 2026-09-03 and
   2026-09-04, separate process on 2026-09-03): the share ranges, the smallest mean drop and its ratio to the
   spread (22; 14 to 30 across the interval; 20 against the 8-pair arm), the other fourteen points' ratios (44
   to 665), the 2026-09-04 response slopes against both denominators, and that session's 6.45% fall in its
   sustained rate over 12.6 minutes.
3. The different-input protocol: the twelve runs' mean, the six paired drops, the 0.94% spread, the 2.81%
   threshold and its interval, both false-alarm rates (the averaged one by integration, 2.46%), the second pass
   over the same seeds, and the 2026-09-04 session's own spread depending on which early runs are dropped.
4. The share at that threshold, its denominators, and the stored-ceiling variant.
5. The pausing adversary: the hidden work's share, nominal and achieved duty cycles, run and challenge lengths,
   per-point means, three standard errors and detections, the margin, pooled tests, the absence of a trend at
   a fixed one-second challenge, the t-with-two-degrees-of-freedom false-alarm rate, and both positive controls.
6. The leak against challenge length: per-point means and detections, the reaction times, the flagged repeat
   and the rule that flags it, the point without it, the 4.10% split into the arm's leak and device state, the
   slopes, the bootstrap (0.00457 with this seed; the review's seeds gave 0.00444 to 0.00460, so the report says
   about 0.0045), the rank tests, and the same-process arm's 0.15% gain.
7. Same-input comparisons outside steady state (0.75% to 7.7%, including the 0.15-s settle's 7.1% to 7.7%), the
   references 2.3 minutes apart (0.090%), and the four same-input spreads, of which 0.04% is the tightest.
8. The July bracket: 93.6 s, 84.7% of a single ceiling measurement, 88.1% by the machine's own timing.

Data limits: the same-process constant-rate challenge pairs and the two zero-work arms kept only each
setting's mean and standard deviation, not the pairs, so the figures built on them rest on those summary
fields. The separate-process constant-rate sweep kept each pair's ratio; the duty sweep and the leak experiment
kept every repeat and every challenge window; the July bracket kept one ceiling value and one step count.
