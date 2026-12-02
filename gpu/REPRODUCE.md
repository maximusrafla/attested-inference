# Reproduce every headline result: one command each

The claim this file backs is measured feasibility: this was assembled and run today, cheaply, and a third party
can rerun it. It is not a claim that the setup is ready for real deployment. Feasibility is worth
nothing if only we can run it, so every headline result below has a command, an expected output, a
cost and a runtime. The original runs, false starts included, took **about 8.5 GPU-hours, roughly $60 to $76** in the sessions
`../EVIDENCE/RUN-LOG.md` itemizes (one August session is not, so the full total is higher).

Prerequisites: an Azure subscription with `StandardNCCads2023Family` quota (40 vCPUs, eastus2; the
portal item is "Standard NCCads2023 Family vCPUs", approval can take 48 hours), the Azure CLI logged
in, an SSH key at `~/.ssh/ccverify_m1`, and Python with `cryptography` and `pyjwt` on the verifier
machine. Nothing else. **Tear down when finished: `az group delete --name ccverify-gpu-rg --yes`.**

Two notes before anything below is trusted:
- **Numbers will not match to the digit.** Throughput depends on the device's thermal state and on
 what else Azure is running. What should reproduce is the SHAPE: the orders of magnitude, the
 direction of every effect, and every accept/reject verdict.
- **Verdicts are exact.** Every accept and every reject below is deterministic given the same
 declaration, and any deviation is a real disagreement worth chasing.

---

## 1. The attested boundary reaches the accelerator

Claim: three attestations (MAA for the SEV-SNP VM, the vTPM quote, NVIDIA's GPU token) bound to one
claims file, verified off-machine. The vTPM is Microsoft software inside the SEV-SNP boundary, so these are
not three independent hardware roots, and the GPU token is bound by its nonce only.

```powershell
.\provision_gpu.ps1 # ~10 min, then the meter is running
```
```bash
IP=$(cat gpu-vm-ip.txt)
ssh -i ~/.ssh/ccverify_m1 azureuser@$IP 'mkdir -p ~/t1/bin'
scp -i ~/.ssh/ccverify_m1 *.py *.sh azureuser@$IP:~/t1/bin/
ssh -i ~/.ssh/ccverify_m1 azureuser@$IP 'cd ~/t1/bin && CCV_GPU=1 CCV_VENV=$HOME/venv ./tier1_sequence.sh eastus2 300'
```
```bash
scp -r -i ~/.ssh/ccverify_m1 azureuser@$IP:t1/approved ./regulator-approved   # once, right after the reference run
CCV_APPROVED=./regulator-approved bash verify_all.sh $IP <evidence-dir> sevsnpvm # pulls every case and verifies each one
```
The wrapper judges every case against `CCV_APPROVED` and refuses to run without it. In this build the approved
sets are captured on the machine under test, so the step above stands in for the regulator taking its own copy at
approval time; the wrapper also pulls the operator's copy at verification time and prints any file that differs.
**Expect:** `24/24 checks passed` per case, with the expected verdict, and a `NO FRESHNESS` line per case: the
attestation procedure generates each challenge on the machine, so the quote proves nothing about when it was made. Put the
regulator's own challenges in a folder, one `<case>.txt` each, and pass it as `CCV_CHALLENGES` to verify against
those instead; the attestation procedure as built does not take a challenge from outside.
Verify while the tokens are fresh: the platform token lasts eight hours and the GPU token one. On archived
bundles add `--allow-expired-tokens`, which checks the signatures but not the expiry. Run 3's six archived
bundles then give **20/21** each, not 24/24: NVIDIA no longer publishes the key that signed their GPU tokens, so
that check fails and the three GPU checks after it do not run (`../EVIDENCE/reverify-2026-10-07/`).

The attestation procedure changed on 2026-09-14 and older bundles fail against the current verifier, correctly: it now
requires the quote to be signed by the vTPM's own attestation key (the one the platform token names as
`HCLAkPub`), the quote to cover PCRs 0 to 10 with the platform-attested boot registers and the regulator's
reference values, the log's `boot_aggregate` to equal sha256 over the quoted PCRs 0 to 9, and the verdict to
be recomputed off-box from the log, weights and configuration included. **About 25 min, $3 to $4.**

The forgery this replaced (no hardware needed). The verifier it defeated is kept unchanged in
`prior-verifiers/before-binding-fix/`:
```bash
python forge_quote_demo.py --bundle <a reject bundle> --approved <approved dir> --out /tmp/forged
python prior-verifiers/before-binding-fix/verify_completeness.py --disclosure /tmp/forged/disclosure.json \
 --quote /tmp/forged/quote.msg --signature /tmp/forged/quote.sig --ak-pub /tmp/forged/ak.pub.pem \
 --challenge $(cat /tmp/forged/challenge.txt) --ima-log /tmp/forged/ima.bin \
 --declaration <approved>/declaration.json --baseline <approved>/baseline.json --expect accept
```
**Expect:** 14/14 accept. The same command with `verify_completeness.py`, the current verifier, rejects it, 6/13:
the quote covers PCR 10 alone, nothing ties its key to hardware (no platform token), the log's `boot_aggregate`
cannot be checked, the verifier's own verdict over the July log is reject, and the two GPU checks fail, since
the bundle carries no NVIDIA token and the GPU checks are required unless `--cpu-only` is passed. The retained forged bundle, `../EVIDENCE/binding-fix-2026-09-14/forged-undeclared-exec/`, reruns
the same way against the July reference values in `gpuout/collect/approved/` (`prior-verifiers/README.md`).

## 2. The six cases in one boot

Run 3's order, which puts the alternate invocation before the clean case:
```bash
ssh ... 'cd ~/t1/bin && CCV_GPU=1 CCV_VENV=$HOME/venv CCV_CASES="undeclared-gpu --undeclared-gpu|accept|tampered --tampered|config-changed --config-changed|undeclared-import --undeclared-import|undeclared-exec --undeclared-exec" ./tier1_sequence.sh eastus2 300'
```
**Expect,** in order (`../EVIDENCE/binding-fix-2026-09-14/h100-run3/`), 24/24 checks each:

| case | verdict | window / undeclared entries |
|---|---|---|
| approved code, alternate invocation (`--undeclared-gpu`) | accept | 1315 / 0 |
| declared stack only | accept | 1315 / 0 |
| declared weight file, one bit flipped | reject `undeclared_measurement` | 1316 / 1 |
| configuration changed | reject `undeclared_measurement` | 1317 / 2 |
| undeclared code imported as data by the service account | reject `undeclared_measurement` | 1318 / 3 |
| undeclared script executed alongside | reject `undeclared_measurement` | 1319 / 4 |

Window sizes depend on the image and the provider's agents; the verdicts and the one-entry-per-reject
pattern should reproduce. Under the read rule a changed weight or configuration file surfaces as an
undeclared digest, so every reject fires the same reason.

## 3. The contention test's response and the clean spread

Claim: in steady state, constant-rate hidden work at every share measured slows the probe by far more than
the spread of same-input clean pairs; no detection threshold is established.

```bash
ssh -i ~/.ssh/ccverify_m1 azureuser@$IP \
 '~/venv/bin/python ~/t1/bin/tier05_bound.py --null-runs 12 --pairs 4 --seconds 10 \
 --duties 0.01,0.02,0.03,0.05,0.08,0.15,0.20,0.25,0.30 --modes nonadaptive,adaptive --out ~/bound.json'
```
**Expect:** a duty-response curve rising to about 22% at a duty knob of 0.30, every point's mean drop far
above the spread of the adaptive arm, whose hidden work never runs (reaction 0 ms, zero hidden iterations in
every pair), so that arm is a same-input clean null: in the retained runs its standard deviations were 0.016%
to 0.054%, pooled about 0.04%. **~35 min, ~$4.**

That command runs both arms against one null in one session. The retained evidence was produced in pieces: the
non-adaptive arm on 2026-09-03 with `--duties 0.05,0.10,0.15,0.20,0.30 --modes nonadaptive`
(`../EVIDENCE/e1v2-adaptive-adversary/BOUND-nonadaptive.json`), the adaptive arm the same day as in section 9
(`BOUND-adaptive.json`, plus the earlier version's `../EVIDENCE/e1-adaptive-adversary/A34-bound.json`), and the
low shares on 2026-09-04 with `../EVIDENCE/e1c-lowload-bound/e1c_run.sh` (six pairs at knobs 0.01 to 0.10).
`occupancy_stats.py` recomputes every measured contention-test figure in the project's written report (not in this repository), Section 5.6, Table 2 and
Appendix D, offline, from those files and the other retained contention-test evidence (the duty sweep, the leak
experiment, the July bracket), and asserts each against the report
(`../EVIDENCE/occupancy-reanalysis-2026-10-09/OUTPUT.txt`). It checks protocol settings against the parameters
each file records; the input seeds are set in the harness code, and statements the report labels argued are
not computed.

Read the script's own summary with care, because the script is archival and unchanged:
- **Its null is a different-input null.** The twelve clean runs use a different seed each (900 onward) while
 every challenge pair uses one seed for both halves, so its paired sigma (0.94% in the retained run) is
 mostly the inputs' own effect on throughput. The threshold (2.81% in the retained run) and the "hideable"
 device share it prints (about 2.7%) belong to that protocol, which the challenge pairs did not use; they are
 not a detection threshold for the pairs.
- **Drop and share are measured as the same quantity.** For same-context work they agree closely
 (knob 0.05 / 0.10 / 0.20 / 0.30 gives drops of 4.50 / 8.52 / 15.74 / 21.94% against shares of 4.33 / 8.27 /
 15.29 / 21.21%), and below 4.33% the response was measured in a separate session
 (`../EVIDENCE/e1c-lowload-bound/`).
- **No threshold follows from the same-input spread either.** It was measured in steady state only; outside
 it, same-input comparisons in the evidence moved by 0.75% to 7.7%, and the device's state and the pausing
 are the operator's to control.
- **It is a non-adaptive-adversary result.** The adaptive arm reports that no undeclared work executed inside
 the window at all, which is arithmetic rather than a detection result. The script says so itself. See
 section 9.

## 4. Undeclared accelerator work passes the code measurement

```bash
ssh ... 'cd ~/t1/bin && CCV_GPU=1 ./tier1.sh run undeclared-gpu --undeclared-gpu'
ssh ... 'python3 -c "import json;print(json.load(open(\"/home/azureuser/t1/work/undeclared-gpu.out\"))[\"undeclared_gpu_iterations\"])"'
```
**Expect:** verdict `accept`, `undeclared_entries: 0`, alongside roughly 21,000 to 24,000 extra GPU
iterations recorded in the workload's own output. **~3 min, included in the session above.**

**Retained result, so this claim does not depend on rerunning anything:** run 3's case: the bundle
`../EVIDENCE/binding-fix-2026-09-14/h100-run3/undeclared-gpu/`, and beside it in `h100-run3/` the verifier
output `verify-undeclared-gpu.txt` (24/24) and the workload output `undeclared-gpu-stack-output.txt`:

```
21,739 iterations x (2 x 4096^3) = 21,739 x 137,438,953,472 = 2,987,785,409,527,808 FLOP
 = about 3.0 x 10^15
```

`../EVIDENCE/undeclared-gpu-rerun/` holds the August run (21,897 iterations, 3.01 x 10^15). Its accept was
the on-machine check's; it carries no exported log and no platform token, so the current verifier cannot
recheck it.

The per-iteration constant is fixed by the source: `declared_stack.py` runs one 4096x4096 bfloat16
matmul per iteration, so only the integer is measured and the rest is arithmetic you can check.
The undeclared work is **time-bounded, not count-bounded**, so the iteration count will differ on
your run and is not meant to match; the five runs so far gave 3.0 to 3.3 x 10^15. The current verifier cannot
check the August bundle, because it needs the exported log, which that run did not keep. The earliest verifier
kept in this repository still runs on it, from `gpu/`:

```bash
d=../EVIDENCE/undeclared-gpu-rerun
python prior-verifiers/before-binding-fix/verify_completeness.py --disclosure $d/disclosure.json \
 --quote $d/quote.msg --signature $d/quote.sig --ak-pub $d/ak.pub.pem --challenge "$(cat $d/challenge.txt)" \
 --declaration $d/declaration.json --baseline $d/baseline.json
```
**Expect:** 10/10. That shows only that the bundle is consistent with itself: this verifier takes the verdict
from the claims file and accepts the software-key forgery in section 1.

Note what is deliberately absent: the raw workload output is not retained. The counter lives on the
operator's side of the boundary, which the rule on what leaves the machine never transmits, so only the single
integer needed to check the arithmetic was extracted. That is a researcher-side measurement, not
something a regulator would receive.

## 5. Contention asymmetry: separate process versus same context

```bash
ssh ... '~/venv/bin/python ~/t1/bin/tier05_sweep.py --python ~/venv/bin/python --paired \
 --seconds 10 --repeats 4 --duties 0.02,0.05,0.25 --out ~/sep.json' # separate
ssh ... '~/venv/bin/python ~/t1/bin/tier05_sweep.py --python ~/venv/bin/python --paired --inline \
 --seconds 10 --repeats 4 --duties 0.02,0.05,0.25 --out ~/inl.json' # same context
```
**Expect:** separate process roughly 2 / 4 / 14 percent drop at duty settings 0.02 / 0.05 / 0.25, where it
takes about 1.1 / 3.0 / 15 percent of the device; same context roughly 2 / 3 / 13 percent. A separate process costs roughly what it takes across most of the
range, and about twice what it takes at the very bottom. **~15 min, ~$2.**

The `--duty` setting is not the share of the device. **The script paces on measured device time** and
reports `device_share_taken`, which is the figure to quote. Pacing on wall time does not work, because
matmul submission is asynchronous, about 10 microseconds against about 2 ms to execute a matmul, so a
wall-time slice queues far more device work than it is long. The archived `archive/contention_v1_ARCHIVED.py`,
run in place of `contention.py` with `--queue-depth 0 --no-ready-wait`, reproduces the July wall-time
pacing (35.5 / 44.3 / 49.8 percent drops on 2026-09-03); the changelog in `README.md` records that history.

## 6. Operator-side cost of the widened policy

CPU only, no GPU needed.
```powershell
.\provision_dev.ps1
```
```bash
DIP=$(cat dev-vm-ip.txt)
scp -i ~/.ssh/ccverify_m1 policy_cost.py azureuser@$DIP:~/
ssh -i ~/.ssh/ccverify_m1 azureuser@$DIP 'sudo ~/policy_cost.py --label default --out ~/cost-default.json'
ssh -i ~/.ssh/ccverify_m1 azureuser@$DIP \
 'printf "measure func=BPRM_CHECK mask=MAY_EXEC\nmeasure func=MMAP_CHECK mask=MAY_EXEC\nmeasure func=FILE_CHECK mask=^MAY_READ euid=0\nmeasure func=MODULE_CHECK\n" | sudo tee /sys/kernel/security/ima/policy >/dev/null
 sudo ~/policy_cost.py --label widened --out ~/cost-widened.json'
```
**Expect:** cold reads roughly 30x slower (about 250 MB/s of hashing), cold execs roughly 3x, and
warm anything at 1.0x including interpreter startup. The policy is write-once per boot, so the
default measurement must come first. **~10 min, under $1.**

## 7. Adversarial probes against the completeness mechanism

```bash
ssh ... 'cd ~/t1/bin && ./tier1.sh run probe-base && python3 adversarial.py \
 --quote ~/t1/out/probe-base/quote.msg --out ~/adversarial.json'
```
**Expect:** caught, NOT caught, caught, caught, caught, in that order (trim log, anonymous-memory
JIT, memfd exec, post-approval edit, other user), with the July version's quote over PCR 10 alone. Against a
current quote over PCRs 0 to 10 the trim probe returns an error ("stale quote") because it assumes a PCR-10-only
digest; the other four give the same answers (`../EVIDENCE/binding-fix-2026-09-14/h100-run3/adversarial.json`).
**~5 min, under $1 on the CPU box.**

## 8. The reviewer matrix

```bash
ssh ... '~/venv/bin/python ~/t1/bin/tier2_matrix.py --fixtures ~/fixtures_stripped \
 --samples 5 --out ~/t2-matrix.json'
```
Strip the fixture comments first (the one-liner is in the RUN-LOG second-pass section); leaving them
in is what produced the original contaminated result. **Expect:** about 22 tokens emitted regardless
of a 96 or 768 budget, greedy verdicts flipping on prompt content and not on budget, sampled reject
rates of 0.2 to 0.4 on attack A, and 0.0 on the clean fixture in every cell. **~10 min, ~$1.**


## 9. The GPU contention test against an operator that reacts

Claim: the GPU contention test does not survive an operator that pauses its undeclared work while a
challenge is in flight, and what unpredictable challenge timing buys instead is a throughput tax
equal to the verifier's duty cycle.

These are the commands of the retained v2 run (`../EVIDENCE/e1v2-adaptive-adversary/`), reconstructed from
the parameters each output file records (window, challenge length, settle, repeats, duties, reaction delay,
hidden-work mode, the competitor's queue depth and requested duty). The seed, warm-up and batch size are not
recorded in the files; the commands leave them at the scripts' defaults.

```bash
P=~/venv/bin/python
# the verifier's duty cycle, against an operator that pauses: 30-s windows, one-second challenges,
# no settle, three repeats, duties 0 / 10 / 25 / 50 percent (all four are the script's defaults)
ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --hidden-mode separate --adaptive \
 --out ~/B1-sep-adaptive.json"
ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --hidden-mode inline --adaptive \
 --out ~/B2-inline-adaptive.json"
# positive controls, same protocol, an operator that never reacts
ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --hidden-mode separate --duties 0.25 \
 --out ~/B3-poscontrol-large.json"
ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --hidden-mode separate --duties 0.25 \
 --hidden-duty 0.08 --out ~/B4-poscontrol-small.json"
# how fast the operator has to be: 24-s windows, two repeats, 25 percent duty
for R in 0 5 10 15 20 30 50 100 250; do
 ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --window 24 --repeats 2 --duties 0.25 \
 --hidden-mode separate --queue-depth 2 --adaptive --react-ms $R --out ~/C1-sep-react$R.json"
done
for R in 0 15 50 150; do
 ssh ... "$P ~/t1/bin/e1_verifier_duty.py --python $P --window 24 --repeats 2 --duties 0.25 \
 --hidden-mode inline --adaptive --react-ms $R --out ~/C2-inline-react$R.json"
done
# the same-process arm in which the hidden work never runs (a same-input clean null, section 3)
ssh ... "$P ~/t1/bin/tier05_bound.py --null-runs 12 --pairs 4 --seconds 10 \
 --duties 0.10,0.30 --modes adaptive --out ~/BOUND-adaptive.json"
```

**Expect:** with the operator pausing, **zero** same-process undeclared matmuls inside any challenge window;
a separate process pauses only after its reaction to the flag, about 11 ms on average, which is where its
leak comes from (the zero that `hidden_in_window_iterations` reports for a separate process is structural,
not a measurement: the field counts only same-process work). Achieved verifier duty cycles of 10.0 / 26.6 /
49.3 percent (separate) and 10.1 / 26.6 / 49.5 percent (same process) (the counts of 3, 8 and 15 one-second challenges
give nominal 10.0 / 26.7 / 50.0 percent; each run lasts slightly over 30 s). Undeclared work kept at 0.90 /
0.74 / 0.52 for the separate process and 0.88 / 0.72 / 0.50 for the same process, which is about one minus
the duty cycle. Mean in-window drops 0.21 / 0.29 / 0.48 percent (separate) and 0.09 / 0.07 / 0.03 percent
(same process) against three standard errors of 0.46 / 0.35 / 0.46 and 0.20 / 0.10 / 0.09: only the
separate process at the highest duty is above, by 0.02 points on three repeats. In the reaction sweep, a
measured reaction of 9.6 ms (`--react-ms 5`) is not detected and 15.2 ms (`--react-ms 10`) is. With two
repeats per point that bracket does not establish a deadline, and how it would scale with the challenge
window, the undeclared work's share of the device or the verifier's baseline was not measured.

Run the positive controls in the same session or the null results mean nothing. A separate process at a
**4 percent share (3.97) gives a 4.47 percent drop and is called**; at 49 percent it gives 54.24 percent,
against three standard errors of 0.13 percent. Without them, a null result says nothing.

**About 100 min, ~$16** for the full v2 set including replicates and both positive controls. Retained
results in `../EVIDENCE/e1v2-adaptive-adversary/` with `ANALYSIS.txt`. The v1 run is kept at
`../EVIDENCE/e1-adaptive-adversary/` and several of its numbers are wrong; read it only alongside the v2
README, which says which ones.

## 10. Code given to an approved interpreter, and a forged policy (CPU-only VM)

Claim: code handed to the approved interpreter as an argument or on standard input, and an undeclared script
under an operator-chosen IMA policy, both leave an accepting verdict with a log identical to a clean run's.
Runs on a `Standard_DC2as_v5` SEV-SNP VM (no GPU, 18 checks per case), same kernel build as the H100.

```bash
# boot A: approved policy
CCV_CASES="accept|root-interpreter --root-interpreter|svc-interpreter --svc-interpreter|undeclared-exec --undeclared-exec" \
  ./tier1_sequence.sh westus 300
# reboot, then boot B: a policy exempting one account from execution measurement, loaded by path
CCV_FORGE_UID=$(id -u azureuser) CCV_POLICY_LOAD=path CCV_CASES="accept|forged-policy-exec --undeclared-exec" \
  ./tier1_sequence.sh westus 300
```
Off the box after each boot: `CCV_CPU_ONLY=1 CCV_APPROVED=<regulator's copy> bash verify_all.sh <ip> <dir> sevsnpvm`,
which passes `--cpu-only`, the regulator's statement that the machine has no GPU.
**Expect:** boot A, `accept`, `root-interpreter` and `svc-interpreter` accept 18/18 with byte-identical logs, and
`undeclared-exec` rejects; boot B, `accept` and `forged-policy-exec` accept 18/18 with identical logs. Neither
policy load adds a log entry. Retained: `../EVIDENCE/d4-root-interpreter-2026-10-07/`. **About 40 minutes, under
$0.15.**

## 11. The raw SEV-SNP report, checked against AMD without MAA

No rental needed: every bundle archives the raw report (`hcl-report.bin`) and the attestation key (`ak.pub.pem`).

```bash
python verify_snp_report.py --hcl-report <bundle>/hcl-report.bin --ak-pub <bundle>/ak.pub.pem \
    --cert-chain ../EVIDENCE/snp-report-verify-2026-10-07/certs/genoa-cert_chain.pem \
    --vcek ../EVIDENCE/snp-report-verify-2026-10-07/certs/vcek-chip-<first 8 hex of chip id>.der \
    --maa-token <bundle>/maa-token.jwt
```
**Expect:** 16/16 on all 14 H100 bundles, and the same launch measurement in every one. Runs 1 and 2 ran on chip
`ac666db2`, run 3 on chip `ffff67d7`; both VCEKs are in the `certs/` folder. Five altered inputs in
`../EVIDENCE/snp-report-verify-2026-10-07/negative/` each reject. A VCEK for another chip or TCB is fetched from
AMD's key distribution service (`https://kdsintf.amd.com/vcek/v1/Genoa/<chip id>?blSPL=..&teeSPL=..&snpSPL=..&ucodeSPL=..`).

---

## What is NOT reproducible from this repository

Stated so nobody assumes otherwise:
- **The exact throughput numbers**, for the thermal reasons above.
- **The Azure security-agent behaviour**, which depends on the image Azure ships on the
 day and may change without notice.
- **The NRAS attestation path**, if NVIDIA retires the Python SDK as scheduled on 2026-09-15. NVIDIA names
 its C++ attestation SDK as the successor, and the claims-file format does not change.
- **Re-verifying archived GPU tokens.** NVIDIA rotates its NRAS signing keys within days and drops the old
 ones, so no archived NVIDIA token from these runs re-verifies (`../EVIDENCE/reverify-2026-10-07/`).
 `verify_all.sh` now archives NVIDIA's and MAA's key sets at verification time.
- **Anything about an adversary,** in sections 1 to 8. Those commands all run a cooperative operator
 executing our own scripts. Section 9 is the exception and it is narrow: one specific evasion
 against one specific check.
