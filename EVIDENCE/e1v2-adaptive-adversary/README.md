# E1 v2: the GPU contention test, measured after an internal review

One session on 2026-09-03, one NVIDIA H100 NVL inside an AMD SEV-SNP confidential virtual machine.
**1.82 GPU-hours, $12.70 to $16.04.** The protocol changes were written before the rerun.

**`ANALYSIS.txt` is the file to read first.** It is the output of `../../gpu/e1v2_analyse.py`, which
recomputes every figure from the raw per-window and per-repeat values rather than trusting any summary field
written by the harness.

The v1 run is kept at `../e1-adaptive-adversary/`. Several of its numbers are wrong; its own README is
stamped with which ones and why. Read it only alongside that stamp.

## The headline, which is not about the adaptive adversary at all

The project had been reporting the GPU contention test's width in units of the sweep's own duty knob while
labelling it "percent of device capacity". Measured against a solo calibration retained with the run:

```
duty knob throughput drop device share actually taken
0.05 4.50% 4.33%
0.10 8.52% 8.27%
0.15 12.27% 11.93%
0.20 15.74% 15.29%
0.30 21.94% 21.21%
```

Drop and device share are nearly the same quantity (drop per unit share 1.06 to 1.09, measured the next day in
`../e1c-lowload-bound/`). Every challenge pair used one input seed for both halves, and the adaptive arm of
`BOUND-adaptive.json` is a same-input clean null: its hidden work never ran (reaction 0 ms, zero hidden
iterations in every pair), and its standard deviations were 0.052 and 0.037 percent over four pairs at each of
two settings. Pooled with the same arm of the v1 run (`../e1-adaptive-adversary/A34-bound.json`, 12 pairs), the
same-input spread is 0.041 percent (15 degrees of freedom), steady state, adjacent pairs, summary data only (the
per-pair ratios were not retained). Every constant-rate point's mean drop is twenty times that or more (at the smallest point, 0.92 percent, 22 times, or 14 to 30 across that spread's 95 percent interval; 44 to 665 times at the other fourteen points; the lowest shares were measured in a later session, on 2026-09-04). **No
detection threshold is established**, because the device's state and the pausing are the operator's to control
and no false-alarm rate was measured outside steady state, where same-input comparisons moved by 0.75 to 7.7
percent.

The twelve clean runs in `BOUND-nonadaptive.json` each used a different input seed, so their paired spread (0.94
percent) is mostly the inputs' own effect on throughput: a second pass over the same twelve seeds in this session
reproduced the run-to-run pattern (correlation 0.97 over all runs but the first; that pass's paired spread 0.86 percent).
For that different-input protocol only, three times the spread is a threshold of 2.81 percent of throughput (95
percent interval 1.76 to 6.90), and hidden work at that threshold is about 2.5 to 2.7 percent of a device: 2.71
percent against this session's 3-second calibration (361.9 a second), scaled from the lowest measured point
(4.33 percent share, 4.50 percent drop), and 2.45 to 2.50 percent against a time-consistent sustained rate (that
calibration times the 1.08 to 1.11 ratio of 20-second to 3-second rate seen within a process in all four
calibration files). Against a stored ceiling, the same spread gives a threshold of 2.67 percent (share 2.57)
against one earlier clean run and 1.97 percent (1.89) against the mean of twelve, before any drift.

## The files

| file | what it is |
|---|---|
| `ANALYSIS.txt` | every figure, recomputed from raw values, with the decision rules side by side |
| `CAL-qd4.json`, `CAL-qd0.json` | retained solo calibrations. Within each, the 20-second rate is 1.08 to 1.11 times the same process's 3-second rate (as in all four calibration files); do not divide a rate from one calibration by a rate from another taken at a different time |
| `A1-sep-nonadaptive.json` | the corrected duty axis, separate process, five distinct levels |
| `A2-sep-unbounded.json` | **not a valid July reproduction.** With no ready-wait the in-run calibration lands inside the measured window at full tilt; kept because it quantifies that contamination |
| `A2b-july-protocol-v1pacing.json` | the valid reproduction, using the archived v1 pacing: 35.5 / 44.3 / 49.8 against the published 35.8 / 43.4 / 48.8 |
| `A3-dormant-context.json` | the cost of an undeclared context present but submitting nothing: 0.31 percent |
| `BOUND-nonadaptive.json` | the constant-rate response in device share, and a threshold against a twelve-run different-input null (a figure for that protocol only) |
| `BOUND-adaptive.json` | the adaptive arm, which correctly reports that nothing undeclared executed and that this is arithmetic; with no hidden work in any pair, it is the same-input clean null |
| `B1-sep-adaptive.json`, `B2-inline-adaptive.json` | verifier duty sweep, three repeats per point, no drain gap |
| `B3-poscontrol-large.json` | positive control at 49 percent of a device: 54.24 percent drop, caught |
| `B4-poscontrol-small.json` | **positive control at a small share, which v1 never ran:** 3.97 percent of a device gives a 4.47 percent drop and is caught |
| `C1-sep-react*.json` | reaction sweep with the 5 to 30 ms bracket filled in, two repeats |
| `C2-inline-react*.json` | same context; its reaction axis is uninstrumented and coarse |
| `hidden-*.json`, `*.hidden.*.json` | per-run counters from the undeclared process, including its own calibration and achieved duty |
| `env.json` | device, driver, VBIOS, CUDA, PyTorch, kernel, confidential-compute state |

## The results in one page

**The adaptive adversary is still not caught, and now that is a measurement.** Over thirty second windows with
one second challenges at random offsets, three repeats:

```
 separate process same context
verifier duty drop 3*SE caught drop 3*SE caught kept 1-d
10% 0.21% 0.46% no 0.09% 0.20% no 0.90 0.90
25% 0.29% 0.35% no 0.07% 0.10% no 0.74 0.75
50% 0.48% 0.46% YES 0.03% 0.09% no 0.52 0.50
```

The duty column is the requested setting. Rounding gives 3, 8 and 15 one-second challenges in 30 seconds, a
nominal 10.0, 26.7 and 50.0 percent; the duties achieved, challenge time over the run's total time, were 10.0 and
10.1, 26.6, and 49.3 and 49.5 percent (separate, same process): each challenge lasted 1.001 to 1.026 s and each
run 30.1 to 30.8 s, which put the lowest duty just above nominal and the two higher ones just below. The kept
column is the separate process's; the same process kept 0.88, 0.72 and 0.50.

**The new positive: a separate process leaks.** Pooled over the three duty cycles its drops average 0.33
percent (nine repeats, one-sided p 0.002 if the paired setup is unbiased; 0.08 against a bias of 0.2 percent,
the upper end of the bias the leak experiment suggests). Only the 15-challenge point crosses its threshold, and marginally:
0.48 against 0.46 on three repeats, which should be described as suggestive rather than established. With the
challenge length fixed at one second and only the count varied (3, 8, 15), no trend was established; the leak
against challenge length is in `../e1b-leak-vs-windows/`. Same-context work has nothing to schedule in and
out; pooled, its drops average 0.06 percent (p 0.02), which may be a small leak or a bias of the setup.

**A sweep of deliberate reaction delays** did not catch a 9.6 millisecond reaction and caught a 15.2
millisecond one, for one-second windows with the undeclared work at about a third of the device. It had two
repeats per point, so it does not establish a deadline, and how such a bracket would scale was not measured.

**Undeclared work kept is one minus the verifier's duty cycle** to within a percentage point. That follows
from the adversary model rather than the device; what the measurement adds is that there is no restart
penalty.

## What is not covered

The challenge is the declared chain itself, timed, and the operator learns of it from a flag the harness sets.
So this measures an operator that is **told**. Whether a real challenge is distinguishable is untested, and no
puzzle displacing production work was modelled, so the cost side of the trade is not addressed.

The out-of-window column is retained because it bounds what a covert challenge would be worth: in every
adaptive run the declared chain runs 49 to 54 percent below reference for the whole time the verifier is not
challenging.

One device, one operator, one workload shape, dense bfloat16 matrix multiplication, default time-slicing, no
multi-process service, clocks not locked. Undeclared-work counts are researcher-side measurements from the
operator's side of the boundary; a regulator would receive none of them.
