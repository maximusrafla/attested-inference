"""Every measured occupancy figure in the project's written report (not in this repository), Section 5.6,
Table 2 and Appendix D, recomputed from the
retained evidence and asserted against the figure the report states.

Run from anywhere:  python gpu/occupancy_stats.py
Reads only retained files under EVIDENCE/ and gpu/gpuout/ and writes nothing; the retained output is
EVIDENCE/occupancy-reanalysis-2026-10-09/OUTPUT.txt. Every line marked "(report: ...)" is asserted, so a change
in the evidence, or a report figure that drifts from it, fails loudly.

What it does not cover, by design: protocol settings that the harness code fixes rather than measures (input
seeds, the probe's matrix size and run length, the number of challenges asked for), which are read from each
file's recorded parameters where the file records them (section 0) and otherwise stated in the harness source;
and statements the report labels as argued (for example the 0.1% to 0.2% bias it infers from the 0.15% gain in
section 6). Each such inference is printed beside the measured figure it rests on.

This script was written after an outside statistics review (2026-10-09) found that the revised figures had
no generating script in the repository. The archival analyses (tier05_bound.py, e1v2_analyse.py,
e1c_analyse.py, the E1b ANALYSIS.txt) are left as they were so that their retained outputs still reproduce;
where they print a figure the report no longer uses, this script is the source.

Data limits, stated where they apply below:
  - the same-process constant-rate challenge pairs (BOUND-nonadaptive.json, BOUND-lowload.json) kept only each
    setting's mean and standard deviation (mean_ratio, stdev_ratio), not the pairs; so did the two zero-work
    arms (BOUND-adaptive.json, A34-bound.json);
  - the separate-process constant-rate sweep (A1-sep-nonadaptive.json) kept each pair's ratio;
  - the duty sweep and the leak experiment kept every repeat and every challenge window;
  - the July bracket kept one ceiling value and one step count.
"""

import datetime
import json
import math
import pathlib
import re
import statistics

import numpy as np
from scipy import integrate, stats

GPU = pathlib.Path(__file__).resolve().parent
EV = GPU.parent / "EVIDENCE"
E1V2 = EV / "e1v2-adaptive-adversary"
E1V1 = EV / "e1-adaptive-adversary"
E1B = EV / "e1b-leak-vs-windows"
E1C = EV / "e1c-lowload-bound"
JULY = GPU / "gpuout" / "tier05"
N_ASSERTED = 0


def load(p):
    return json.loads(pathlib.Path(p).read_text())


def half_unit(stated):
    """Half a unit in the last digit the report prints: the widest gap that still rounds to it."""
    txt = str(stated).split()[0].rstrip("%xs")
    decimals = len(txt.split(".")[1]) if "." in txt else 0
    return 0.5 * 10 ** -decimals + 1e-12


def check(label, value, stated, tol, fmt="%.4f"):
    """Print a computed value beside the report's figure and assert that it rounds to that figure.

    tol may only tighten the test: the effective tolerance is min(tol, half a unit in the last digit)."""
    global N_ASSERTED
    print(("  %-64s " + fmt + "   (report: %s)") % (label, value, stated))
    target = float(str(stated).split()[0].rstrip("%xs"))
    assert abs(value - target) <= min(tol, half_unit(stated)), label
    N_ASSERTED += 1


def check_true(label, cond, stated):
    global N_ASSERTED
    print("  %-64s %s   (report: %s)" % (label, cond, stated))
    assert cond, label
    N_ASSERTED += 1


def check_same(label, got, expected):
    global N_ASSERTED
    print("  %-64s %s   (report: %s)" % (label, got, expected))
    assert got == expected, label
    N_ASSERTED += 1


def section(title):
    print("\n" + title)


def stamps(path):
    """UTC timestamps of the '=== name <iso time>' headers in a run.log."""
    out = []
    for line in pathlib.Path(path).read_text().splitlines():
        m = re.search(r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\+00:00", line)
        if m:
            out.append((line.strip(), datetime.datetime.fromisoformat(m.group(1))))
    return out


# ---------------------------------------------------------------- 0. protocol settings the files record
section("0. PROTOCOL SETTINGS, as each file records them")
na = load(E1V2 / "BOUND-nonadaptive.json")
lo = load(E1C / "BOUND-lowload.json")
check("probe run length, constant-rate pairs, s", na["seconds_per_run"], "10", 0)
check("matrix size", na["matrix_n"], "8192", 0, "%d")
check("clean runs in the different-input null", len(na["clean_runs"]), "12", 0, "%d")
check("pairs per setting, 2026-09-04 session", len(lo["modes"]["nonadaptive"]["duty_response"][0]["undeclared_iterations_in_window"]), "6", 0, "%d")
b1 = load(E1V2 / "B1-sep-adaptive.json")
b2 = load(E1V2 / "B2-inline-adaptive.json")
for name, d in (("B1", b1), ("B2", b2)):
    check("%s duty sweep: window, s" % name, d["run_seconds"], "30", 0)
    check("%s duty sweep: challenge length, s" % name, d["challenge_window_seconds"], "1", 0)
    check("%s duty sweep: repeats per point" % name, d["repeats_per_point"], "3", 0, "%d")
    check("%s duty sweep: settle, s" % name, d["settle_s"], "0", 0)
e1b = {n: load(E1B / f) for n, f in ((5, "E1b-sep-win3.0.json"), (15, "E1b-sep-win1.0.json"),
                                     (30, "E1b-sep-win0.5.json"), (60, "E1b-sep-win0.25.json"))}
for n, d in e1b.items():
    p = d["points"][0]
    check_true("E1b %2d challenges of %.2f s in a %.0f-s run at duty %.2f, %d repeats"
               % (n, d["challenge_window_seconds"], d["run_seconds"], p["duty"], len(p["repeats"])),
               p["challenge_windows"] == n and d["run_seconds"] == 60 and p["duty"] == 0.25
               and len(p["repeats"]) == 6 and abs(n * d["challenge_window_seconds"] - 15) < 1e-9,
               "5, 15, 30, 60 of 3, 1, 0.5, 0.25 s; 25% of 60 s; six repeats")
b1x = load(E1V1 / "B1x-sep-adaptive-CONFOUNDED-settle-asymmetry.json")
check("earlier version's settle (B1x), applied to the contended run only, s", b1x["settle_s"], "0.15", 0, "%.2f")

# ---------------------------------------------------------------- 1. same-input spread (zero-work arms)
section("1. SAME-INPUT SPREAD: the two arms in which the hidden work never ran (summary fields only)")
arms = [("e1v2 BOUND-adaptive (2026-09-03, 8 pairs)", E1V2 / "BOUND-adaptive.json",
         [("0.052%", "+0.002%"), ("0.037%", "+0.020%")]),
        ("e1 v1 A34-bound (2026-09-03, earlier version, 12 pairs)", E1V1 / "A34-bound.json",
         [("0.016%", "-0.037%"), ("0.035%", "-0.026%"), ("0.054%", "+0.005%")])]
groups, by_arm, tvals = [], {}, []
for label, path, stated in arms:
    rows = load(path)["modes"]["adaptive"]["duty_response"]
    by_arm[label] = []
    assert len(rows) == len(stated)
    for r, (st_sd, st_mean) in zip(rows, stated):
        its = r["undeclared_iterations_in_window"]
        assert sum(its) == 0, (path, its)              # zero hidden iterations in every pair
        drop = 100 * (1 - r["mean_ratio"])
        sd = 100 * r["stdev_ratio"]
        t = drop / (sd / math.sqrt(len(its)))
        groups.append((sd, len(its)))
        tvals.append(t)
        by_arm[label].append((sd, len(its), drop))
        check("%s: pairs at this setting" % label[:30], len(its), "4", 0, "%d")
        check("%s: SD over %d pairs" % (label[:30], len(its)), sd, st_sd, 0.0005)
        check("%s: mean drop (t = %+.2f)" % (label[:30], t), drop, st_mean.replace("+", ""), 0.0005)
check("pairs in the two arms", sum(n for _, n in groups), "20", 0, "%d")
df_pool = sum(n - 1 for _, n in groups)
check("degrees of freedom of the pooled SD", df_pool, "15", 0, "%d")
pooled = math.sqrt(sum((n - 1) * s * s for s, n in groups) / df_pool)
check("pooled within-setting SD", pooled, "0.041%", 0.0005)
lo_p = pooled * math.sqrt(df_pool / stats.chi2.ppf(0.975, df_pool))
hi_p = pooled * math.sqrt(df_pool / stats.chi2.ppf(0.025, df_pool))
check("95% chi-square interval on that SD, low end", lo_p, "0.030%", 0.0005)
check("95% chi-square interval on that SD, high end", hi_p, "0.064%", 0.0005)
check("largest |t| of a setting's mean (the -0.037% setting)", -min(tvals), "4.6", 0.05, "%.2f")
own = by_arm[arms[0][0]]
own_sd = math.sqrt(sum((n - 1) * s * s for s, n, _ in own) / sum(n - 1 for _, n, _ in own))
check("the 8-pair arm alone (6 df)", own_sd, "0.045%", 0.0005)
# The pooled SD is taken about each setting's own mean. Counting each setting's offset from zero as well
# (sum of squares about zero, rebuilt from the per-setting summaries) moves it by about 2%.
ss0 = sum((n - 1) * s * s + n * d * d for lst in by_arm.values() for s, n, d in lst)
check("root-mean-square of the 20 pairs about zero, offsets included", math.sqrt(ss0 / 20), "0.042%", 0.0005)

# ---------------------------------------------------------------- 2. constant-rate response against it
section("2. CONSTANT-RATE HIDDEN WORK AGAINST THE SAME-INPUT SPREAD")
e1c = sorted((r["device_share_taken"] * 100, (1 - r["mean_ratio"]) * 100)
             for r in lo["modes"]["nonadaptive"]["duty_response"])
v2 = sorted((r["device_share_taken"] * 100, (1 - r["mean_ratio"]) * 100)
            for r in na["modes"]["nonadaptive"]["duty_response"])
a1 = load(E1V2 / "A1-sep-nonadaptive.json")
sep = []
for row in a1["rows"]:
    counters = [c for c in a1["hidden_work_counters"] if c["duty_requested"] == row["duty"]]
    share = 100 * statistics.mean(c["device_share_taken"] for c in counters)
    drop = 100 * (1 - statistics.mean(row["ratios"]))                 # per-pair ratios are retained here
    assert abs(drop - row["drop_pct"]) < 1e-9 and len(counters) == len(row["ratios"]) == 4
    sep.append((share, drop))
sep.sort()
# Pairs per point, as Table 2 states them (meaning check of 2026-10-14): four on 2026-09-03, six on 2026-09-04 (section 0).
check("pairs per setting, 2026-09-03 same-process points, smallest", min(len(r["device_share_per_pair"]) for r in na["modes"]["nonadaptive"]["duty_response"]), "4", 0, "%d")
check("pairs per setting, 2026-09-03 same-process points, largest", max(len(r["device_share_per_pair"]) for r in na["modes"]["nonadaptive"]["duty_response"]), "4", 0, "%d")
check("pairs per point, 2026-09-03 separate-process sweep", a1["pairs_per_duty"], "4", 0, "%d")
print("  same process, 2026-09-03 (summary data): " + ", ".join("%.2f%% -> %.2f%%" % p for p in v2))
print("  same process, 2026-09-04 (summary data): " + ", ".join("%.2f%% -> %.2f%%" % p for p in e1c))
print("  separate process, 2026-09-03 (pairs kept): " + ", ".join("%.2f%% -> %.2f%%" % p for p in sep))
check("same-process shares, lowest", e1c[0][0], "0.85%", 0.005)
check("same-process shares, highest", v2[-1][0], "21%", 0.5, "%.2f")
check("separate-process shares, lowest", sep[0][0], "1.1%", 0.05, "%.2f")
check("separate-process shares, highest", sep[-1][0], "32%", 0.5, "%.2f")
allpts = v2 + e1c + sep
smallest = min(d for _, d in allpts)
check("smallest constant-rate mean drop, of all 15 points", smallest, "0.92%", 0.005)
check("smallest mean drop / pooled same-input SD", smallest / pooled, "22", 0.5, "%.1f")
check("  the same, across the SD's 95% interval: low", smallest / hi_p, "14", 0.5, "%.1f")
check("  the same, across the SD's 95% interval: high", smallest / lo_p, "30", 0.5, "%.1f")
check("  the same, against the 8-pair arm alone", smallest / own_sd, "20", 0.5, "%.1f")
ratios = sorted(d / pooled for _, d in allpts)
check("the other fourteen points / pooled SD, lowest", ratios[1], "44", 0.5, "%.1f")
check("the other fourteen points / pooled SD, highest", ratios[-1], "665", 0.5, "%.1f")
print("  the 0.92% point is from the 2026-09-04 session, later than the spread's two 2026-09-03 arms")
# The same comparison within one session. The 8-pair arm (BOUND-adaptive.json), the 2026-09-03 same-process
# points (BOUND-nonadaptive.json) and the separate-process points (A1-sep-nonadaptive.json) all come from the one
# e1v2 session (EVIDENCE/e1v2-adaptive-adversary/README.md: "One session on 2026-09-03").
own_df = sum(n - 1 for _, n, _ in own)
check("  the 8-pair arm's degrees of freedom", own_df, "6", 0, "%d")
own_lo = own_sd * math.sqrt(own_df / stats.chi2.ppf(0.975, own_df))
own_hi = own_sd * math.sqrt(own_df / stats.chi2.ppf(0.025, own_df))
check("  95% chi-square interval on the 8-pair arm's SD, low end", own_lo, "0.029%", 0.0005)
check("  95% chi-square interval on the 8-pair arm's SD, high end", own_hi, "0.100%", 0.0005)
same_day = v2 + sep
sd_share, sd_drop = min(same_day, key=lambda p: p[1])
check("same session as the 8-pair arm: smallest constant-rate mean drop", sd_drop, "2.04%", 0.005)
check("  its share of the device (separate process)", sd_share, "1.1%", 0.05, "%.2f")
check_true("  that point is a separate-process one", (sd_share, sd_drop) in sep, "separate process")
check("  the session's lowest same-process share", v2[0][0], "4.33%", 0.005)
check("  smallest same-session drop / the 8-pair arm's SD", sd_drop / own_sd, "45", 0.5, "%.1f")
check("    across that SD's 95% interval: low", sd_drop / own_hi, "20", 0.5, "%.1f")
check("    across that SD's 95% interval: high", sd_drop / own_lo, "70", 0.5, "%.1f")
low = min(lo["modes"]["nonadaptive"]["duty_response"], key=lambda r: 1 - r["mean_ratio"])
low_n = len(low["undeclared_iterations_in_window"])
low_sd = 100 * low["stdev_ratio"]
check("  within its own session: SD of the six pairs at the 0.92% point", low_sd, "0.046%", 0.0005)
check("  the drop in units of that SD", smallest / low_sd, "20", 0.5, "%.1f")
h = stats.t.ppf(0.975, low_n - 1) * low_sd / math.sqrt(low_n)
check("  95% t-interval on the 0.92% mean, low", smallest - h, "0.87%", 0.005)
check("  95% t-interval on the 0.92% mean, high", smallest + h, "0.97%", 0.005)
check("lowest share in the 2026-09-03 same-process session", v2[0][0], "4.33%", 0.005)
check("its mean drop (the threshold's scaling anchor; summary data)", v2[0][1], "4.50%", 0.005)
check("highest share in the 2026-09-04 session", e1c[-1][0], "7.93%", 0.005)
slopes = [d / s for s, d in e1c]
check("2026-09-04 drop per unit share, against each run's calibration: low", min(slopes), "1.062", 0.0005)
check("2026-09-04 drop per unit share, against each run's calibration: high", max(slopes), "1.088", 0.0005)
ips_c = lo["solo_calibration"]["iterations"] / lo["solo_calibration"]["elapsed_s"]
sus = {}
for k in ("CAL-before", "CAL-after"):
    c = load(E1C / (k + ".json"))
    sus[k] = c["iterations"] / c["counted_elapsed_s"]
vs_sus = [sl * s / ips_c for sl in slopes for s in sus.values()]
check("the same against that session's 20-s sustained rates: low", min(vs_sus), "1.10", 0.005, "%.3f")
check("the same against that session's 20-s sustained rates: high", max(vs_sus), "1.21", 0.005, "%.3f")
fell = 100 * (1 - sus["CAL-after"] / sus["CAL-before"])
ts = {line.split()[1]: t for line, t in stamps(E1C / "run.log") if line.startswith("===")}
minutes = (ts["CAL-after"] - ts["CAL-before"]).total_seconds() / 60
check("2026-09-04 sustained rate fell, %", fell, "6.4%", 0.05, "%.3f")
check("  between calibrations this many minutes apart", minutes, "13", 0.5, "%.1f")

# ---------------------------------------------------------------- 3. different-input protocol
section("3. DIFFERENT-INPUT PROTOCOL: twelve clean runs, seeds 900 to 911 (per-run throughputs)")
clean = na["clean_runs"]
check("mean of the twelve clean runs, 1e12 operations per second", statistics.mean(clean), "361.3", 0.05, "%.2f")
drops = [100 * (1 - clean[i + 1] / clean[i]) for i in range(0, 12, 2)]
for d, st in zip(drops, ("1.05", "1.19", "0.89", "-0.74", "-0.04", "-0.93")):
    check("paired drop", d, st, 0.005, "%+.3f")
sd6, m6 = statistics.stdev(drops), statistics.mean(drops)
check("paired SD", sd6, "0.94%", 0.005)
check("paired mean", m6, "0.24%", 0.005)
thr = 3 * sd6
lo_t = thr * math.sqrt(5 / stats.chi2.ppf(0.975, 5))
hi_t = thr * math.sqrt(5 / stats.chi2.ppf(0.025, 5))
check("threshold, 3 SD", thr, "2.81%", 0.005)
check("its 95% interval, low end", lo_t, "1.76%", 0.005)
check("its 95% interval, high end", hi_t, "6.90%", 0.005)
check("false alarm if pairs average no drop, P(t5 > 3), %", 100 * stats.t.sf(3, 5), "1.5%", 0.05, "%.3f")


def false_alarm_averaged(mu_over_sigma, k=3.0, df=5):
    """P(X > k s), X ~ N(mu, sigma) a fresh clean drop, s^2 ~ sigma^2 chi2_df / df the calibration's SD."""
    f = lambda q: stats.norm.sf(k * math.sqrt(q / df) - mu_over_sigma) * stats.chi2.pdf(q, df)
    return integrate.quad(f, 0, np.inf)[0]


check("false alarm averaged over calibrations if the mean is real, %", 100 * false_alarm_averaged(m6 / sd6), "2.5%", 0.05, "%.3f")
assert abs(false_alarm_averaged(0.0) - stats.t.sf(3, 5)) < 1e-8   # with mu = 0 it is the t5 tail

ad = load(E1V2 / "BOUND-adaptive.json")["clean_runs"]
pd2 = [100 * (1 - ad[i + 1] / ad[i]) for i in range(0, 12, 2)]
check("second pass over the same seeds, paired SD", statistics.stdev(pd2), "0.86%", 0.005)
check("correlation of the two passes, all runs but the first", stats.pearsonr(np.log(clean[1:]), np.log(ad[1:]))[0], "0.97", 0.005, "%.3f")
diff = [100 * (b / a - 1) for a, b in zip(clean, ad)]
check("same-seed run-by-run SD, without the first two runs", statistics.stdev(diff[2:]), "0.086%", 0.0005)
check("same-seed run-by-run SD, without only the first run", statistics.stdev(diff[1:]), "0.128%", 0.0005)
check("first run after each pass's calibration (magnitude)", -diff[0], "0.75%", 0.005)

c12 = lo["clean_runs"]
e1c_sd = []
for k in range(0, 6):
    sub = c12[k:]
    dd = [1 - sub[i + 1] / sub[i] for i in range(0, len(sub) - 1, 2)]
    e1c_sd.append(100 * statistics.stdev(dd))
print("  2026-09-04 paired different-input SD dropping the first 0..5 runs: " + ", ".join("%.3f%%" % v for v in e1c_sd))
check("  lowest of those", min(e1c_sd), "0.49%", 0.005)
check("  highest of those", max(e1c_sd), "1.55%", 0.005)
check("  with every run", e1c_sd[0], "1.45%", 0.005)

# ---------------------------------------------------------------- 4. share at the different-input threshold
section("4. SHARE AT THAT THRESHOLD, AND ITS DENOMINATOR")
cal = na["solo_calibration"]
ips = cal["iterations"] / cal["elapsed_s"]
check("bound run's own 3-s calibration, matmul/s", ips, "361.9", 0.05, "%.2f")
share_thr = thr * v2[0][0] / v2[0][1]            # proportional through the lowest measured point
check("share at the threshold, 3-s denominator", share_thr, "2.71%", 0.005)
cal_ratios = []
for path in (E1V2 / "CAL-qd4.json", E1V2 / "CAL-qd0.json", E1C / "CAL-before.json", E1C / "CAL-after.json"):
    c = load(path)
    short = c["calibration"]["iterations"] / c["calibration"]["elapsed_s"]
    sustained = c["iterations"] / c["counted_elapsed_s"]
    cal_ratios.append(sustained / short)
    print("  %-42s 3-s %.1f/s, 20-s %.1f/s, ratio %.4f" % (path.parent.name + "/" + path.name, short, sustained, sustained / short))
check("within-process 20-s / 3-s ratio, lowest", min(cal_ratios), "1.08", 0.005, "%.4f")
check("within-process 20-s / 3-s ratio, highest", max(cal_ratios), "1.11", 0.005, "%.4f")
check("implied sustained rate, low", ips * min(cal_ratios), "392", 0.5, "%.1f")
check("implied sustained rate, high", ips * max(cal_ratios), "400", 0.5, "%.1f")
check("share against the sustained rate, low end", share_thr / max(cal_ratios), "2.45%", 0.005)
check("share against the sustained rate, high end", share_thr / min(cal_ratios), "2.50%", 0.005)

section("   Stored ceiling (a ceiling of n earlier clean runs; spread about the twelve runs' own mean)")
unp = 100 * statistics.stdev([x / statistics.mean(clean) for x in clean])
for n, st, ss in ((1, "2.67%", "2.57%"), (12, "1.97%", "1.89%")):
    t = 3 * unp * math.sqrt(1 + 1 / n)
    check("threshold against the mean of %d earlier run(s)" % n, t, st, 0.005)
    check("  as a share", t * v2[0][0] / v2[0][1], ss, 0.005)

# ---------------------------------------------------------------- 5. pausing adversary (duty sweep)
section("5. PAUSING ADVERSARY: duty sweep, every repeat retained")
stated = {"B1": [("0.21", "0.46", False, "10.0"), ("0.29", "0.35", False, "26.6"), ("0.48", "0.46", True, "49.3")],
          "B2": [("0.09", "0.20", False, "10.1"), ("0.07", "0.10", False, "26.6"), ("0.03", "0.09", False, "49.5")]}
nominal_stated = ["10.0", "26.7", "50.0"]
pooled_stated = {"B1": ("0.33", "0.002"), "B2": ("0.06", "0.02")}
run_lengths, window_lengths = [], []
for key, d in (("B1", b1), ("B2", b2)):
    pts = [p for p in d["points"] if p["duty"] > 0]
    zero = [p for p in d["points"] if p["duty"] == 0][0]
    hs = 100 * zero["aggregate"]["hidden_device_share_mean"]
    check_true("%s hidden work's share of the device with no verifier, %.2f%%, within 45%% to 55%%" % (key, hs), 45 <= hs <= 55, "about half the device")
    allv, xs = [], []
    for p, (sm, s3, det, sduty), sn in zip(pts, stated[key], nominal_stated):
        reps = [r["summary"]["in_window_drop_pct"] for r in p["repeats"]]
        for r in p["repeats"]:
            for side in ("contended", "reference"):
                run_lengths.append(r[side]["total_elapsed_s"])
                window_lengths += [w["elapsed_s"] for w in r[side]["challenge_windows"]]
            assert abs(sum(w["elapsed_s"] for w in r["contended"]["challenge_windows"]) / r["contended"]["total_elapsed_s"]
                       - r["contended"]["duty_achieved"]) < 1e-3          # achieved duty = challenge time / run time
            if key == "B2":    # counted only for same-process work; a separate process is not counted here
                assert r["contended"]["hidden_in_window_iterations"] == 0
        achieved = 100 * statistics.mean(r["contended"]["duty_achieved"] for r in p["repeats"])
        nominal = 100 * p["challenge_windows"] * d["challenge_window_seconds"] / d["run_seconds"]
        mean, se3 = statistics.mean(reps), 3 * statistics.stdev(reps) / math.sqrt(len(reps))
        check("%s asked %2.0f%%: nominal duty from %d challenges" % (key, 100 * p["duty"], p["challenge_windows"]), nominal, sn, 0.05, "%.2f")
        check("%s asked %2.0f%%: achieved duty" % (key, 100 * p["duty"]), achieved, sduty, 0.05, "%.2f")
        check("%s asked %2.0f%%: mean in-window drop" % (key, 100 * p["duty"]), mean, sm, 0.005, "%.3f")
        check("%s asked %2.0f%%: three standard errors" % (key, 100 * p["duty"]), se3, s3, 0.005, "%.3f")
        check_same("%s asked %2.0f%%: detected (mean > 3 SE)" % (key, 100 * p["duty"]), mean > se3, det)
        if det:
            check("%s: margin above the rule, points" % key, mean - se3, "0.02", 0.005, "%.3f")
        allv += reps
        xs += [p["challenge_windows"]] * len(reps)
    t = statistics.mean(allv) / (statistics.stdev(allv) / math.sqrt(len(allv)))
    check("%s pooled over the three duties: mean of %d repeats" % (key, len(allv)), statistics.mean(allv), pooled_stated[key][0], 0.005, "%.3f")
    check("%s pooled: one-sided p" % key, stats.t.sf(t, len(allv) - 1), pooled_stated[key][1], 0.0015 if key == "B1" else 0.005, "%.4f")
    # 95% t-intervals: every single point's includes zero (three repeats); the pooled one is stated.
    spans = []
    for p in pts:
        v = [r["summary"]["in_window_drop_pct"] for r in p["repeats"]]
        hh = stats.t.ppf(0.975, len(v) - 1) * statistics.stdev(v) / math.sqrt(len(v))
        spans.append((statistics.mean(v) - hh, statistics.mean(v) + hh))
    check_true("%s: each point's 95%% t-interval includes zero (%s)" % (key, ", ".join("%.2f to %.2f" % s for s in spans)),
               all(a < 0 < b for a, b in spans), "every point's interval includes zero")
    if key == "B1":
        check("  B1 lowest duty: interval, low", spans[0][0], "-0.45", 0.005, "%.3f")
        check("  B1 lowest duty: interval, high", spans[0][1], "0.87", 0.005, "%.3f")
        check("  B1 highest duty: interval, low", spans[-1][0], "-0.17", 0.005, "%.3f")
        check("  B1 highest duty: interval, high", spans[-1][1], "1.13", 0.005, "%.3f")
    else:
        check("  B2 all three intervals lie within, low", min(s[0] for s in spans), "-0.19", 0.005, "%.3f")
        check("  B2 all three intervals lie within, high", max(s[1] for s in spans), "0.37", 0.005, "%.3f")
    se_all = statistics.stdev(allv) / math.sqrt(len(allv))
    hh = stats.t.ppf(0.975, len(allv) - 1) * se_all
    pooled_ci = {"B1": ("0.14", "0.51"), "B2": ("0.005", "0.12")}[key]
    check("%s pooled: 95%% t-interval, low" % key, statistics.mean(allv) - hh, pooled_ci[0], 0.005, "%.4f")
    check("%s pooled: 95%% t-interval, high" % key, statistics.mean(allv) + hh, pooled_ci[1], 0.005, "%.4f")
    if key == "B1":
        # The pooled p assumes the paired setup has no bias. Section 6 infers a bias of about 0.1% to 0.2%
        # (argued, from one 0.15% gain); against a bias of that size in the drop's direction:
        for bias, stated_p in ((0.1, "0.01"), (0.2, "0.08")):
            check("B1 pooled: one-sided p against a %.1f%% bias" % bias,
                  stats.t.sf((statistics.mean(allv) - bias) / se_all, len(allv) - 1), stated_p, 0.005, "%.4f")
    if key == "B1":
        lr = stats.linregress(xs, allv)
        print("  B1, one-second challenges, drop against their number (3, 8, 15): slope %.4f%% per challenge, p = %.2f"
              % (lr.slope, lr.pvalue))
        check_true("  no trend established at a fixed one-second challenge (p > 0.05)", lr.pvalue > 0.05, "no trend was established")
b1_lat = [x for p in b1["points"] for r in p["repeats"]
          for x in (r["contended"].get("hidden_counters") or {}).get("reaction_latency_s", [])]
check("B1 separate process's mean reaction to the flag, ms", 1000 * statistics.mean(b1_lat), "11", 0.5, "%.2f")
check("duty sweep runs, shortest, s", min(run_lengths), "30.1", 0.05, "%.2f")
check("duty sweep runs, longest, s", max(run_lengths), "30.8", 0.05, "%.2f")
check("challenge windows, shortest, s", min(window_lengths), "1.001", 0.0005, "%.4f")
check("challenge windows, longest, s", max(window_lengths), "1.026", 0.0005, "%.4f")
check("false alarm of mean > 3 SE with three repeats, P(t2 > 3), %", 100 * stats.t.sf(3, 2), "4.8%", 0.05, "%.2f")
check("  as 1 in N", 1 / stats.t.sf(3, 2), "21", 0.5, "%.1f")
# Several points are tested: the chance that a clean arm crosses somewhere, if its points are independent and unbiased.
p_one = stats.t.sf(3, 2)
check("  a clean three-point arm crosses at least once, as 1 in N", 1 / (1 - (1 - p_one) ** 3), "7", 0.5, "%.2f")
check("  at least one of all six clean points crosses, as 1 in N", 1 / (1 - (1 - p_one) ** 6), "4", 0.5, "%.2f")
for name, f, sh, dr in (("positive control, small", "B4-poscontrol-small.json", "3.97", "4.47"),
                        ("positive control, large", "B3-poscontrol-large.json", "49.31", "54.24")):
    a = load(E1V2 / f)["points"][0]["aggregate"]
    check("%s: share of the device" % name, 100 * a["hidden_device_share_mean"], sh, 0.005, "%.3f")
    check("%s: mean drop" % name, a["in_window_drop_pct_mean"], dr, 0.005, "%.3f")
    check("%s: repeats" % name, a["n_repeats"], "3", 0, "%d")
    check_true("%s: detected" % name, a["detected_across_repeats"], "detected")

# ---------------------------------------------------------------- 6. leak against challenge length (E1b)
section("6. LEAK AGAINST CHALLENGE LENGTH (E1b), every repeat and window retained")
xs, ys, per, lat_by_arm, all_lat = [], [], {}, {}, []
stated_means = {5: ("0.08", False), 15: ("1.06", False), 30: ("0.64", True), 60: ("0.97", True)}
for n, d in e1b.items():
    reps = d["points"][0]["repeats"]
    dd = [r["summary"]["in_window_drop_pct"] for r in reps]
    per[n] = dd
    xs += [n] * len(dd)
    ys += dd
    m, se3 = statistics.mean(dd), 3 * statistics.stdev(dd) / math.sqrt(len(dd))
    check("%2d challenges: mean drop" % n, m, stated_means[n][0], 0.005, "%.3f")
    check_same("%2d challenges: detected (mean > 3 SE = %.3f)" % (n, se3), m > se3, stated_means[n][1])
    lat = [x for r in reps for x in (r["contended"].get("hidden_counters") or {}).get("reaction_latency_s", [])]
    lat_by_arm[n] = 1000 * statistics.mean(lat)
    all_lat += [1000 * x for x in lat]
for n, (lo_s, hi_s) in ((5, ("-0.09", "0.24")), (15, ("-0.51", "2.63")), (30, ("0.47", "0.81")), (60, ("0.78", "1.15"))):
    hh = stats.t.ppf(0.975, len(per[n]) - 1) * statistics.stdev(per[n]) / math.sqrt(len(per[n]))
    check("%2d challenges: 95%% t-interval, low" % n, statistics.mean(per[n]) - hh, lo_s, 0.005, "%.3f")
    check("%2d challenges: 95%% t-interval, high" % n, statistics.mean(per[n]) + hh, hi_s, 0.005, "%.3f")
# The four settings ran in blocks, one after another, not interleaved: read the order from run.log's arm headers.
order = [(int(round(15 / float(re.search(r"window (\S+)", line).group(1)))), t)
         for line, t in stamps(E1B / "run.log") if line.startswith("=== separate")]
check_same("the four settings' run order, challenges per run", [n for n, _ in order], [15, 30, 60, 5])
check_true("  the block run last (5 challenges) had the smallest mean leak",
           min(per, key=lambda n: statistics.mean(per[n])) == order[-1][0], "the block run last had the smallest leak")
first3 = [n for n, _ in order[:3]]
for n, st in zip(first3, ("0.41%", "0.66%", "0.93%")):
    check("  median drop, block %d (%d challenges)" % (first3.index(n) + 1, n), statistics.median(per[n]), st, 0.005, "%.4f")
check_true("  in medians the first three blocks ran in increasing order of leak",
           statistics.median(per[first3[0]]) < statistics.median(per[first3[1]]) < statistics.median(per[first3[2]]),
           "increasing in medians")
check_true("    (in means they did not)",
           not (statistics.mean(per[first3[0]]) < statistics.mean(per[first3[1]]) < statistics.mean(per[first3[2]])),
           "not increasing in means")
check("separate process's reaction to the flag, lowest arm mean, ms", min(lat_by_arm.values()), "8.0", 0.05, "%.2f")
check("separate process's reaction to the flag, highest arm mean, ms", max(lat_by_arm.values()), "10.3", 0.05, "%.2f")
check("  single challenges, shortest reaction, ms", min(all_lat), "0.5", 0.05, "%.3f")
check("  single challenges, longest reaction, ms", max(all_lat), "70.5", 0.05, "%.3f")
check("  the same, as Section 5.6 rounds it, ms", max(all_lat), "71", 0.5, "%.3f")

reps15 = e1b[15]["points"][0]["repeats"]
refm = [statistics.mean(r["reference"]["in_window_tflops"]) for r in reps15]
med = statistics.median(refm)
flagged = [i for i, x in enumerate(refm) if abs(x - med) / med > 0.02]
check_true("flag rule (reference more than 2% from the median reference) flags one repeat", flagged == [0], "one repeat")
check("  the flagged repeat's reference, 1e12/s", refm[0], "457.1", 0.05, "%.2f")
check("  the median reference, 1e12/s", med, "434.4", 0.05, "%.2f")
check("  the flagged repeat's drop", per[15][0], "4.10%", 0.005)
# Sensitivity only: the report keeps every repeat and no longer states the figure with this one left out
# (since 2026-10-10). Printed, not asserted against the report.
kept = [d for i, d in enumerate(per[15]) if i not in flagged]
m, se3 = statistics.mean(kept), 3 * statistics.stdev(kept) / math.sqrt(len(kept))
print("  (not in the report) 15 challenges without the flagged repeat: mean %.4f, 3 SE %.3f, mean > 3 SE: %s"
      % (m, se3, m > se3))
check_true("  the first three blocks' means increase once that repeat is left out (so only it breaks the order)",
           m < statistics.mean(per[first3[1]]) < statistics.mean(per[first3[2]]) and first3[0] == 15,
           "only because of the 4.10% repeat")
rest = statistics.median(per[15][1:])
check("  the arm's own leak, median of the other five", rest, "0.4%", 0.05)
check("  so the 4.10% holds this many points of device state", per[15][0] - rest, "3.7", 0.05, "%.2f")

check("repeats in the four separate-process points", len(ys), "24", 0, "%d")
fit = stats.linregress(xs, ys)
check("OLS slope through all 24 repeats, % per challenge", fit.slope, "0.0105", 0.0001, "%.5f")
check("  its standard error", fit.stderr, "0.0078", 0.0001, "%.6f")
check("  two-sided p", fit.pvalue, "0.20", 0.005, "%.3f")
xm = sorted(per)
meds = [statistics.median(per[n]) for n in xm]
check("slope through the four per-point medians", np.polyfit(xm, meds, 1)[0], "0.0145", 0.0001, "%.5f")
rng = np.random.default_rng(20261009)
boot = [np.polyfit(xm, [np.median(rng.choice(per[n], size=len(per[n]))) for n in xm], 1)[0] for _ in range(20000)]
bse = float(np.std(boot, ddof=1))
check_true("  bootstrap SE (20,000 resamples, fixed seed) %.5f, within the 0.00444 to 0.00460 seen across seeds" % bse,
           0.00444 <= bse <= 0.00460, "about 0.0045")
rho = stats.spearmanr(xs, ys)
check("Spearman rank correlation, all 24 repeats", rho.correlation, "0.83", 0.005, "%.3f")
rx = stats.rankdata(xs)
rx = (rx - rx.mean()) / np.linalg.norm(rx - rx.mean())
ry = stats.rankdata(ys)
ry = (ry - ry.mean()) / np.linalg.norm(ry - ry.mean())
prng, hits, nperm = np.random.default_rng(20261009), 0, 4_000_000
for _ in range(nperm // 200_000):
    perm = np.argsort(prng.random((200_000, len(ry))), axis=1)
    hits += int(np.sum(np.abs(ry[perm] @ rx) >= abs(rho.correlation) - 1e-12))
pperm = (hits + 1) / (nperm + 1)
check_true("  permutation p, two-sided, %d permutations: %.1e (%d at least as extreme)" % (nperm, pperm, hits),
           pperm < 1e-5, "permutation p < 1e-5")
check("Theil-Sen slope, all 24 repeats", stats.theilslopes(ys, xs).slope, "0.016", 0.0005, "%.4f")
check_true("at 15 challenges all six repeats positive: sign test 1 in %d" % 2 ** len(per[15]),
           all(v > 0 for v in per[15]) and 2 ** len(per[15]) == 64, "1 in 64")
check("  the mean rule's false alarm with six repeats, P(t5 > 3), as 1 in N", 1 / stats.t.sf(3, 5), "66", 0.5, "%.1f")

inl = [r["summary"]["in_window_drop_pct"] for r in load(E1B / "E1b-inline-win0.25.json")["points"][0]["repeats"]]
m, se3 = statistics.mean(inl), 3 * statistics.stdev(inl) / math.sqrt(len(inl))
check("same-process arm at 60 challenges: gain (negative drop)", -m, "0.15%", 0.005, "%.3f")
check_true("  the gain is beyond its own three standard errors (%.3f)" % se3, -m > se3, "beyond three standard errors")
print("  the report's 'bias of about 0.1% to 0.2%' is an inference from this 0.15% gain (argued, six repeats)")

# ---------------------------------------------------------------- 7. device state and the other same-input spreads
section("7. SAME-INPUT COMPARISONS OUTSIDE STEADY STATE, AND THE OTHER SPREADS")
steps, files = [], ("E1b-sep-win1.0.json", "E1b-sep-win0.5.json", "E1b-sep-win0.25.json", "E1b-sep-win3.0.json", "E1b-inline-win0.25.json")
for fn in files:
    tot = []
    for r in load(E1B / fn)["points"][0]["repeats"]:
        ws = r["reference"]["challenge_windows"] + r["reference"]["idle_phases"]
        tot.append(sum(w["declared_steps"] for w in ws) / sum(w["elapsed_s"] for w in ws))
    steps += [100 * (b / a - 1) for a, b in zip(tot, tot[1:])]
steady = [x for x in steps if abs(x) < 2]
check_true("consecutive leak-session references: one step of 2% or more (the session's start)", len(steps) - len(steady) == 1, "excluded")
ref_sd = statistics.stdev(steady)
check("SD of the other %d steps between consecutive references" % len(steady), ref_sd, "0.090%", 0.0005)
t_arms = [t for _, t in stamps(E1B / "run.log")]
per_repeat = [(b - a).total_seconds() / 60 / 6 for a, b in zip(t_arms, t_arms[1:])]
check("minutes between consecutive references (arm length / 6, mean)", statistics.mean(per_repeat), "2.3", 0.05, "%.2f")
check("  references spread / adjacent pooled spread ('about twice')", ref_sd / pooled, "2", 0.3, "%.2f")
settle = []
for p in b1x["points"]:
    rw, cw = p["reference"]["challenge_windows"], p["contended"]["challenge_windows"]
    if rw:
        rr = sum(w["declared_steps"] for w in rw) / sum(w["elapsed_s"] for w in rw)
        cc = sum(w["declared_steps"] for w in cw) / sum(w["elapsed_s"] for w in cw)
        settle.append(100 * (cc / rr - 1))
check("0.15-s settle on the contended run only: probe faster by, low", min(settle), "7.1%", 0.05, "%.2f")
check("0.15-s settle on the contended run only: probe faster by, high", max(settle), "7.7%", 0.05, "%.2f")
check("same-input comparisons outside steady state, smallest", min(-diff[0], per[15][0], min(settle)), "0.75%", 0.005)
check("same-input comparisons outside steady state, largest", max(-diff[0], per[15][0], max(settle)), "7.7%", 0.05, "%.2f")
spreads = {"adjacent zero-work pairs (pooled)": pooled, "two passes, without the first two runs": statistics.stdev(diff[2:]),
           "two passes, without the first run": statistics.stdev(diff[1:]), "references 2.3 min apart": ref_sd}
print("  the four same-input spreads: " + "; ".join("%s %.3f%%" % kv for kv in spreads.items()))
check_true("  the 0.04% is the tightest of the four", min(spreads, key=spreads.get) == "adjacent zero-work pairs (pooled)" and len(spreads) == 4, "tightest of the four same-input spreads")

# ---------------------------------------------------------------- 8. July bracket
section("8. JULY BRACKET (gpu/gpuout/tier05, 2026-07-30): one ceiling value, one step count")
s = load(JULY / "tier05-summary.json")
w = load(JULY / "tier05-work.json")
c = load(JULY / "tier05-ceiling.json")
flops = w["steps"] * w["flops_per_step"]
check("verifier's clock: the interval bracketing the challenge, s", s["verifier_bracket_s"], "93.6", 0.05, "%.3f")
check("work over the bracket as % of the single ceiling run", 100 * flops / s["verifier_bracket_s"] / 1e12 / c["measured_ceiling_tflops"], "84.7%", 0.05, "%.2f")
check("the machine's own timing, same ratio", 100 * flops / w["enclave_elapsed_s_UNTRUSTED"] / 1e12 / c["measured_ceiling_tflops"], "88.1%", 0.05, "%.2f")

print("\n%d figures asserted against the report." % N_ASSERTED)
