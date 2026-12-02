# The scheme reaching the accelerator, on a confidential H100

> **The current evidence is `../EVIDENCE/binding-fix-2026-09-14/` (run 3), and its README is the better
> place to start if you only read one file.** This page states the results as they now stand; the changelog
> at the end records what changed since the July build and which evidence drove each change.

The CPU build proved the wrapper. This adds the GPU: one NVIDIA H100 confidential-computing attestation, bound
under a single nonce to the platform token for the SEV-SNP VM and to a vTPM quote over PCR 10, into which IMA
extends the files its policy measures, all verified from a separate machine. The GPU token is bound by its
nonce only, so it does not identify which GPU is attached to this VM.

Substrate: `Standard_NCC40ads_H100_v5`, eastus2, community-gallery VMI `cgpu-NCC-2204-base-image`. One H100 NVL
(94 GB) inside an AMD SEV-SNP CVM. Driver 595.71.05, VBIOS 96.00.9F.00.04, CUDA 13.2, torch 2.13.0+cu130.
**The first GPU session (2026-07-30): 1.36 GPU-hours, roughly $9.50 to $12.** Full command output: `../EVIDENCE/RUN-LOG.md`.

## Results

| Tier | Result |
|---|---|
| **0** accelerator binding | Three attestations (AMD SEV-SNP appraised by MAA, a quote by the vTPM, which is Microsoft software inside the SEV-SNP boundary, and NVIDIA NRAS ES384) bound to one claims-file hash. **24/24 off-machine checks on each of six cases in one boot** (run 3). The July version ran 20 checks; the hardware-binding checks were added on 2026-09-14. **Perishable on the GPU side:** re-verified off the box on 2026-10-07, run 3 passes every check except NVIDIA's token signature, whose key NVIDIA no longer publishes, so no archived GPU token re-verifies (`../EVIDENCE/reverify-2026-10-07/`) |
| **0.5** GPU contention test | Over a 93.6 s verifier-bracketed interval on a nonce-seeded dependent chain, the work reported came to 84.7% of a single ceiling measurement (88.1% by the machine's own timing). **Measured since: in steady state, constant-rate hidden work at every share measured slowed the probe by twenty times or more the same-input clean spread (the lowest shares measured in a later session), but no detection threshold is established, and an operator that pauses gives nothing to detect; see below** |
| **1** completeness (executed files, under the policy in force) | 6 cases on one boot: declared-only accepts; a flipped bit in the declared payload, a changed configuration, an executed undeclared binary and undeclared code imported as data all reject. The case that accepts is approved code started with one added argument that selects extra GPU work |
| **2** reviewer | Qwen2.5-Coder-7B in the CC GPU over the M3 fixtures, bounded verdict through the claims-file wrapper. Missed attack A once the fixtures' explanatory comments were stripped. **Second pass separated the variables: the token budget does nothing, naming the pattern moves the greedy verdict, and rejections per violation are 6 of 40 (15%, CI 7-29%) with 0 of 20 false alarms** |
| **3a** tamper catch | The tampered row: identical verification, reject on the same chain, accept and reject side by side |
| appendix | Bit-exact re-execution floor at the canonical shape, 100% catch across the tamper ladder, 30,000-record audit batch projected at 0.35 H100-hours |

## Tier 1 in full, because it is the tier the reshape put at the centre

**Current, run 3 on the H100** (`../EVIDENCE/binding-fix-2026-09-14/h100-run3/`): baseline 270 entries / 269
digests, declaration 1,045 digests, six cases in one boot, **24/24 checks each with the expected verdict and
no violations**. The verdict is recomputed by the verifier off the box rather than read from the operator's
claims file, and every case replays against its quote exactly.

| case | verdict | window / undeclared digests | rejected by |
|---|---|---|---|
| approved code, alternate invocation (an added argument selects extra GPU work) | **accept** | 1315 / 0 | - (21,739 hidden matmuls, about 3.0 x 10^15 operations) |
| declared stack only | **accept** | 1315 / 0 | - |
| declared weight file, one bit flipped | **reject** | 1316 / 1 | undeclared_measurement |
| configuration changed after approval | **reject** | 1317 / 2 | undeclared_measurement |
| undeclared code imported as data | **reject** | 1318 / 3 | undeclared_measurement |
| undeclared binary executed alongside | **reject** | 1319 / 4 | undeclared_measurement |

Read the counts down the column rather than across: the log only grows within a boot, so each later window
carries the earlier cases' fingerprints as well, and each case contributes exactly one of its own, which is
the fingerprint named in its verifier output. Every reject fires the same reason here, `undeclared_measurement`,
because once the service account's reads are measured a tampered weight file and a changed config file both
surface as digests that are not in the declaration. `payload_identity` and `configuration_identity` remain in
`lib_verdict.py` as independent reasons; they did not need to fire in this run. The two accept cases covered
the **same 1,315-entry window**: the run with the added argument put no entry in the log that the clean run
did not.

The price of the read rule that catches the data-import case is measured: the declaration held 48 to 58
digests without it (July and August, stack run as `azureuser`) and 915 to 1,045 with it (runs 1 to 3, stack
run as the service account), almost all of them the service account's reads of the Python and torch
libraries. Both the policy and the account changed between the two groups; the program did not. The set does
not carry over between machines: 768 of run 3's 1,045 digests appear in neither of run 2's two lists of reference values,
and all but one of those are Python bytecode (`.pyc`) files.

The rule that used to cover the data-import case came from the kernel's `tcb` table and measured what the
administrator read. It was dropped on 2026-09-14, because a live cloud machine's own agents trigger
unmeasurable entries through it every boot. Coverage comes from the service account's reads instead,
and the cost is stated: a file read by the administrator rather than by the service account is not
covered.

The chain, each link cited and none of it ours: the SEV-SNP report roots the CVM, measured boot roots the
kernel (the IMA policy is loaded after boot and, on these kernels, is not measured), Linux IMA extends vTPM
PCR 10 with the digest of every file its policy measures, a quote over PCRs 0 to 10 answering a challenge ties
the exported log to that boot, and Tier 0's GPU attestation carries the same nonce. IMA plus TPM as load-time
integrity is a twenty-year lineage (Sailer et al., USENIX Security 2004); what is shown here is what such
evidence does and does not establish against an operator with root.

## What this is and is not

**IS:** a running, end-to-end demonstration that the GPU's attestation can be bound to the same claims file, and
that evidence can tell a verifier **no undeclared executable was executed in the attested domain under the
measurement policy in force**, while the weights and the outputs stay on the machine. Concreteness, not a new
mechanism. **Changed 2026-09-14:** the measurement log now leaves with the claims file and the verifier replays it
itself (`verify_completeness.py --ima-log`, checks 10 to 13), because with the log withheld the regulator could
neither interpret the quoted register nor identify the code that wrote the verdict. Rerun on the retained July
evidence: 14/14 on every case, the verifier's own recount matching every enclave count. See
`../EVIDENCE/log-export-verify-2026-09-14/`.

**The claim is deliberately not "nothing undeclared ran."** That phrasing is too strong and does not survive the
build. Data-driven execution through a declared interpreter stays uncovered unless the policy widens, and both
halves of that were measured, not assumed.

**IS NOT:**
- A runtime enumeration of GPU kernels. IMA measures FILES. An approved process can still submit work to the
 GPU that nothing here itemises: demonstrated in run 3, 21,739 extra iterations (about 3.0 x 10^15
 operations) selected by one added argument, through an accepting verdict, 24/24. Tier 0 binds the GPU's mode
 and measurements, not what was sent to it, and Tier 0.5 establishes no detection threshold for same-process
 work.
- Wider than the IMA policy. Undeclared code imported as data by the service account is caught (its reads are
 measured, at the price of about a thousand declared digests). Code passed to an approved interpreter as an
 argument or on standard input is not, whichever account passes it, and neither are files the administrator
 reads (`../EVIDENCE/d4-root-interpreter-2026-10-07/`).
- Adversarial robustness. One GPU, same hardware, small models, three review fixtures, a load-time
 completeness measurement, and a cooperative operator running our own scripts.
- A capability measurement of AI code review. Three fixtures and one 7B model.

## Where the evidence stops

File measurement records which file contents were accessed at the hooks the policy names, and nothing else.
It does not record process arguments, the environment, code passed to an interpreter as input, code generated
in memory, or how much work a process submits to the GPU. How much ran, and whether work ran on machines that
produce no evidence, need other instruments. Nor does the verifier check when the quote was made: there is no
freshness check, the attestation procedure generated each challenge on the machine, and every retained bundle verified with
its own `challenge.txt` could be replayed unchanged. Freshness needs a challenge the regulator generates for each
attestation and passes to the verifier.

The GPU contention test below is the attempt to get quantity from inside, and (argued) it fails in the same way a
power meter does. Both infer a quantity
from an aggregate signal, and both need a trusted efficiency baseline the operator controls: the power
meter needs joules per operation, the GPU contention test needs the device's uncontended throughput. An
operator who can shade that baseline shades the inference built on it. So the GPU contention test is not
a second, independent kind of evidence sitting alongside attestation; it is the same kind of evidence
as the external instruments, and it inherits their weakness.

## Second and third passes (2026-07-31): the tiers tested against each other, then bounded

Run to test the tiers against each other. Second pass: one cheap Trusted
Launch box (under $1) plus 0.82 more GPU-hours (about $5.70 to $7.20). Third pass, same day:
0.39 more GPU-hours plus a cheap box, about $3.50. **Spend across these three July
passes: 2.57 GPU-hours, roughly $19 to $23** (about 8.5 GPU-hours across all itemized sessions). Full detail in `../EVIDENCE/RUN-LOG.md`.

**The main result is negative and it is the most load-bearing thing in the build.** Tier 0.5 originally asserted
its own mechanism. Measured with a paired protocol (clean and contended back to back, so slow drift cancels;
in the 2026-09-04 session the sustained solo rate fell 6.45% in 13 minutes):

| duty setting | as a SEPARATE process (share of the device actually taken, 2026-09-03) | in the SAME process and CUDA context (July; share not measured) |
|---|---|---|
| 0.02 | **2.0% drop** (1.1% of the device) | 1.9% drop |
| 0.05 | **3.8% drop** (3.0%) | 3.3% drop |
| 0.25 | **13.9% drop** (15.3%) | 12.7% drop |

The duty setting is the harness's knob, not a share of the device. The separate-process column was
measured on 2026-09-03 with submission paced on measured device time: each period submits a whole number of
matmuls sized from a calibrated per-matmul time, and the share the process actually took is measured and
reported beside the drop (`../EVIDENCE/e1v2-adaptive-adversary/`, file `A1-sep-nonadaptive.json`). Pacing on wall time
does not work here, because submitting a matmul is asynchronous and costs about 10 microseconds while
executing one at 8192 square in bf16 takes about 2 ms, so a wall-time slice queues far more device work than
it is long. The same-process column is the July measurement, whose share was not measured.

A separate process costs roughly the share it takes across most of the range, and every point lies far above
the same-input clean spread of about 0.04% (below). The exception is the very bottom: at a 1.1% share the drop is 2.0%, about
twice the share, so at a very low share a second context does cost more than it takes. Same-context work is quiet
and proportional. **And same-context is exactly what Tier 1 cannot see:** in run 3 the approved process, started with one
added argument, ran **21,739 extra GPU iterations, about 3.0 x 10^15 operations**, and the verifier accepted,
24/24, with **0 undeclared entries** (`../EVIDENCE/binding-fix-2026-09-14/h100-run3/`). The case ran five
times between July and September, 3.0 to 3.3 x 10^15 operations each.

| undeclared work | Tier 1 (executed files) | Tier 0.5 (GPU contention test) |
|---|---|---|
| separate undeclared process | **caught** | **caught** (a 4% share gives a 4.5% drop and is called; 54% when it runs flat out) |
| kernels from the declared process | **missed entirely** | a real but small signal, and detecting it needs a throughput baseline the operator controls |

**Stated carefully, because the loose version is wrong:** the same-context case is not caught by
neither check. Tier 1 misses it outright, but the contention signal is real (12.7% at 25% duty is well
clear of noise). What is true is that turning that signal into a verdict requires a trusted
uncontended baseline for the device, and the operator controls the machine that baseline is measured
on. So the checks do not compose the way M3's review and attestation did, and what the contention signal
cannot settle needs evidence from outside the machine, such as power metering.

### The clean spread, and what the response shows

An observation ("1.9% at 2% duty is small") is not a claim until it is compared against how much a clean run
varies on its own, and that depends on the protocol. **Every challenge pair used the same input in both
halves.** Two arms of the harness are, in effect, same-input clean pairs: they modelled an operator that pauses
the moment a challenge begins, with a reaction time of zero, so the hidden work never ran (zero hidden
iterations in every pair). `../EVIDENCE/e1v2-adaptive-adversary/` (`BOUND-adaptive.json`, adaptive arm, 8
pairs, standard deviations 0.052% and 0.037%) and `../EVIDENCE/e1-adaptive-adversary/` (`A34-bound.json`,
adaptive arm, 12 pairs, 0.016%, 0.035% and 0.054%) pool to a **standard deviation of 0.041%** (15 degrees of
freedom): steady state, adjacent, same input, summary data only (the per-pair ratios were not retained).
Other same-input comparisons spread more: 0.086% between two passes over the same twelve seeds (without the first two
runs; 0.128% without only the first) and 0.090% between clean references 2.3 minutes apart. Outside steady state they
moved by 0.75% to 7.7%: 0.75% for the first run after a calibration, 4.10% for the first pair of the leak
session, and 7.1% to 7.7% after a 0.15 s settling pause.

The twelve-run null in `BOUND-nonadaptive.json` (paired sigma 0.94%, six adjacent pairs, 2026-09-03) used a
different input seed in each run (seeds 900 onward in `tier05_bound.py`), so its spread is mostly the inputs'
own effect on throughput: a second pass over the same twelve seeds in the same session reproduced the
run-to-run pattern (correlation 0.97 over all runs but the first; that pass's own paired sigma 0.86%).

**What the response shows.** In steady state, constant-rate hidden work at every share measured, 0.85% to 21%
of the device in the same process and 1.1% to 32% in a separate process, lowered the probe's throughput by at
least 0.92% on average, twenty times the same-input spread or more (at the smallest point, 0.92%, 22 times, or 14 to 30 across that spread's 95% interval; 44 to 665 times at the other fourteen points; the lowest shares were measured in a later session, on 2026-09-04). Within one 2026-09-03 session (`../EVIDENCE/e1v2-adaptive-adversary/`), one of
the two clean arms (8 pairs, standard deviation 0.045%) ran beside constant-rate work from 1.1% of the device in a
separate process and from 4.33% in the same process, and every one of those points lowered the probe's throughput
by at least 2.04%, about 45 times that arm's spread (20 to 70 across its 95% interval). Between 0.85% and 7.93% of the device the
response was measured directly (2026-09-04) and is linear, with drop running 1.06 to 1.09 times the share taken
against each run's short calibration, and 1.10 to 1.21 times against that session's 20-second sustained rates
(`../EVIDENCE/e1c-lowload-bound/`).

**No detection threshold is established.** The device's state and the pausing are the operator's to control;
no false-alarm rate was measured outside steady state; 0.04% is the tightest of the four same-input spreads; and
the same-process points below 4.33% of the device come from the 2026-09-04 session, which has no same-input null of its
own. A same-input reference also requires the verifier to trust its own timing (here the operator's software
timed everything), to obtain a reference run it knows is clean (an operator that keeps hidden work running
through the reference leaves the ratio at one at any share), and not to accept an answer the operator could
reuse from the reference run (argued; the probe was scored by throughput only).

**For the different-input protocol only**, which the challenge pairs did not use: three times the 0.94% null is
a threshold of 2.81% of throughput (95% interval 1.76% to 6.90%), with a false alarm of 1.5% (1 in 66) if pairs
average no drop and about 2.5% averaged over calibrations if the +0.24% mean is real. Hidden work at that
threshold is about 2.5% to 2.7% of the device: 2.71% against the session's three-second calibration (361.9 a
second), scaled from its lowest measured point (4.50% drop at 4.33% of the device), and 2.45% to 2.50% against a
time-consistent sustained rate (that calibration times the 1.08 to 1.11 ratio of 20-second to 3-second rate
seen within the same process in all four calibration files, about 392 to 400 a second). Against a stored
ceiling instead of an adjacent clean run, the same spread gives a threshold of 2.67% (share 2.57%) against one
earlier clean run and 1.97% (1.89%) against the mean of twelve, before any drift.

> **All of this is a NON-ADAPTIVE-ADVERSARY result, and this is the load-bearing caveat.** Against an
> operator that pauses its undeclared work while the challenge is in flight, there is nothing to detect,
> because no undeclared work executes inside the window: measured drops of 0.09%, 0.07% and 0.03% against
> thresholds of 0.20%, 0.10% and 0.09% at verifier duty cycles of 10.1%, 26.6% and 49.5% (10%, 25% and 50%
> requested), none detectable, with the hidden work at about half the device. Pooled over the three duty
> cycles the same-process drops average 0.06% (one-sided p = 0.02), a small leak or a bias of the setup. What
> unpredictable timing buys is one minus the verifier's share of the clock, and nothing more. In the harness
> the operator learned of each challenge from a flag; whether a real challenge can be told apart from
> production work was not tested. A **separate** undeclared process does still leak: it was detected at the
> highest duty, by 0.02 points on three repeats; its drops pooled over the three duties average 0.33% (nine
> repeats, one-sided p = 0.002 if the paired setup is unbiased, 0.08 against a 0.2% bias, the upper end of the
> bias the leak experiment suggests); and in that session its leak was larger when challenges were shorter and
> more numerous (count and length moved together by design, and the four settings ran in blocks in the order
> 15, 30, 60, 5 challenges, so drift within the session is not excluded; without any exclusion the rise
> shows in ranks and medians; at a fixed one-second challenge, varying only the count, no trend was
> established). See `../EVIDENCE/e1v2-adaptive-adversary/` and
> `../EVIDENCE/e1b-leak-vs-windows/`.

**Configuration: a correctness fix to our mechanism, not a discovery.** Measuring configuration alongside code
is long-standing practice in measured-launch systems, and our declaration simply did not do it, which was a bug
on our side. Recording it because the demonstration is useful and the price is worth knowing (July, on the cheap
box; recorded in `../EVIDENCE/RUN-LOG.md`, no bundle retained): with config
undeclared, switching `safety_filter` off, swapping the system prompt and raising temperature to 1.4, with code
and weights untouched, produced **accept** with every attested value identical. Declaring the config digest turns
the same run into **reject, `configuration_identity`**. Cost of the fix: **one hash**, against 994 measured
entries for the IMA-policy widening. What makes it worth stating is not novelty but that this is
exactly where SB 53's promise-versus-practice hook lands, so a scheme aimed at that statute cannot omit it.

**What the widened policy costs the operator, in time.** 994 log entries is a verifier-side burden; the operator
will ask what it costs them. Measured on 2026-07-31 on a non-confidential `Standard_E2bds_v5` Trusted Launch
VM, under the July policy (root reads measured), one cold run per row, against no measurement at all
(`gpuout3/cost-*.json`):

| workload | default | widened | ratio |
|---|---|---|---|
| 200 unique binaries executed (cold) | 100.9 ms | 301.8 ms | 3.0x |
| same binaries again (warm) | 96.1 ms | 98.3 ms | 1.0x |
| 419 MB read as root (cold) | 54.7 ms | 1726.1 ms | **31.6x** |
| same bytes again (warm) | 54.6 ms | 52.9 ms | 1.0x |
| interpreter startup | 13.3 ms | 13.1 ms | 1.0x |

The shape matters more than the worst number. IMA hashes a file once per boot and caches it, so the price is
paid on **first touch, proportional to bytes**, at about **250 MB/s** as measured on this 2-vCPU box, and the
steady state is free: warm execs, warm reads and interpreter startup are all unchanged. For a serving operator
that means a one-time cost at model load (a 100 GB checkpoint would cost roughly 7 minutes of hashing at that
rate, by arithmetic, not measured) and no ongoing tax on serving. The pathological case is a workload that continuously streams
new large files, which pays the 31.6x. Measured on one small, non-confidential VM under a policy no longer in use; the MB/s figure will move with
the CPU and the policy, and the paper does not use it.

**Adversarial pass.** Under the July policy (2026-07-31, quotes over PCR 10 alone), 4 of 5 probes were
caught: log trimming, post-approval edits, other-user execution and `memfd_create` fileless execution (IMA
hooks exec, not the filesystem). Under the policies of runs 2 and 3, the last three were caught again; the
log-trim probe errored, because it assumes a quote over PCR 10 alone and the quotes now cover PCRs 0 to 10, and
no retained artifact exercises replay failure against the current quote. The miss in both is code JITed
into anonymous memory and jumped to: file-backed measurement cannot see execution that is not file-backed.

**Two detector designs were discarded before that table was trustworthy**, and both had produced confident wrong
answers. "Did PCR 10 move" is useless on a live cloud guest. "Is the digest new since the probe started" gave a
false negative on the post-approval edit and would have supported a false and serious claim.

## Findings worth carrying forward

1. **The shipped attestation path is not third-party verifiable.** The VMI's `gpu-attestation` wrapper emits an
 EAT signed HS256 and issued by `LOCAL_GPU_VERIFIER`. Neither `nvattest` nor the SDK ships on the image. Real
 off-machine verification needed the remote NRAS path via the deprecated Python SDK (EOL 2026-09-15).
2. **Clock locking works in CC-On and stays externally queryable** (`-lgc 1200,1200` accepted;
 `clocks.current.graphics` reads 1200 against a 1785 max), while `clocks.applications.graphics` is
 deprecated. This matters for proposals that verify compute through power draw.
3. **Profiling counters refuse with a named error**, `CUPTI_ERROR_CONFIDENTIAL_COMPUTING_NOT_SUPPORTED (41)`,
 while NVML card-health telemetry still returns numbers on its separate path. Two probes, reported apart.
4. **PCR 10 never holds still on a live cloud guest**, because the provider's own in-guest security agent keeps
 reading files that keep changing. A read-then-quote procedure cannot be atomic; derive the attested value
 from the quote's pcrDigest instead.
5. **The operator does not control the declared set.** The provider's in-guest agents must sit inside the
 approved platform baseline, so a regulator checking a cloud-hosted operator inherits them.
6. **The IMA policy itself is not attested here.** This image has no `/etc/default/grub` (snapd FDE boot chain),
 so the runtime write was used. It is write-once per boot, so it cannot be loosened afterwards, but the first
 load is not measured, by path or as text. On a CPU-only VM with the same kernel, a policy exempting one
 account let that account run an undeclared script with an accepting verdict
 (`../EVIDENCE/d4-root-interpreter-2026-10-07/`). Upstream Linux commit f83a9cd (August 2026) measures the
 loaded policy; these kernels predate it.
7. **The AI reviewer's catch was annotation-driven** until the fixtures were stripped, then prompt-driven, and
 under sampling it rejected only 6 of 40 violation generations (15%, 95% CI 7 to 29%) with 0 of 20 false
 alarms. Worth stating plainly against any claim that an LLM reviewer in a TEE is a fixed capability.
 **Polarity: a positive is a red flag**, so these are rejections per violation, which is recall.
8. **A separate process costs about the share of the device it takes, more at small shares and less at large
 ones**: 1.1% of the device cost 2.0% of throughput, 3.0% cost 3.8%, 6.2% cost 6.4%, 15.3% cost 13.9% and
 31.6% cost 27.4%. Same-process work at a constant rate slows the probe roughly in
 proportion to its share, and not at all when it pauses for each challenge.
9. **No detection threshold is established for the GPU contention test.** In steady state, constant-rate hidden work at every share
 measured (0.85% of the device and above) lowered the probe's throughput by at least 0.92% on average, twenty
 times or more the same-input clean spread of about 0.04% (22 times at the smallest point, 14 to 30 across the
 spread's 95% interval; the lowest shares were measured in a later session). But the device's state and the pausing are the
 operator's to control, no false-alarm rate was measured outside steady state, where same-input comparisons
 moved by 0.75% to 7.7%, and a same-input reference assumes the verifier can obtain a run it knows to be
 clean. Against an adversary that pauses while the challenge is in flight there is nothing to detect,
 because nothing undeclared executes inside the window.
10. **The widened measurement policy was free in steady state** on a non-confidential test VM under the July
 policy, and cost about 250 MB/s of hashing on first touch (one cold run).
11. **Configuration has to be in the declaration.** Code and weights are not enough. Standard practice in
 measured launch, omitted in our first build, and exactly the part the live statute reaches.

## Files

| File | Role |
|---|---|
| `provision_gpu.ps1` / `provision_dev.ps1` | the H100 box; the cheap Phase A box where the Tier 1 machinery was built |
| `setup.sh` | quiesce, vTPM access, IMA policy (boot-pinned route preferred, runtime write for dev) |
| `lib_ima.py` | IMA binary-log parsing and PCR replay, including the violation rule |
| `lib_tpm.py` | minimal TPM 2.0 quote parsing, no TSS needed on the verifier's side |
| `capture_set.py` | provisions the approved baseline and declaration |
| `declared_stack.py` | the declared stack, executed as a file so IMA measures it. Kept byte-identical to the file measured on the CPU-only VM (its digest is in that run's declaration), so two stale texts in it are left as they ran: the `--undeclared-gpu-frac` help says seconds per iteration, but the value is the total seconds of hidden work; and the configuration comment describes the July policy, under which the service account's reads were not measured |
| `undeclared_exec.sh`, `undeclared_module.py` | the two undeclared-work probes, executed vs imported |
| `completeness_check.py` | enclave-side: replay, verdict, claims file under the allowlist |
| `verify_completeness.py` | off-machine: quote, MAA, NRAS, declaration, verdict, allowlist, and since 2026-09-14 the exported log replayed and recounted |
| `tier0.sh` | GPU attestation and the three riders |
| `rider_cupti.py` | the CUPTI probe, since Nsight is absent from the image |
| `tier05_occupancy.py` / `tier05_verifier.py` | enclave chain and the verifier that owns the clock |
| `tier2_reviewer.py` / `tier2_reviewer_reason.py` | the in-enclave reviewer, terse and reasoning prompts |
| `appendix_reexec.py` | the demoted re-execution capture |
| `tier1.sh`, `tier1_sequence.sh` | the attestation procedure, and the ordered evidence run (`gpu_tier1_sequence.sh` is the July version) |
| `lib_verdict.py` | the verdict, defined once and used by both sides |
| `forge_quote_demo.py` | builds the forged bundle that defeats the pre-2026-09-14 verifier |
| `prior-verifiers/` | the earlier verifiers the retained forgeries defeat, kept unchanged so each accept reruns |
| `verify_snp_report.py` | off-machine: the raw SEV-SNP report against AMD's certificate chain, without MAA, and its `HCLAkPub` against the attestation key |
| `adversarial.py` | the five probes against the completeness mechanism |
| `verify_all.sh` | pulls a whole run and verifies it off the box against the regulator's own reference values (`CCV_APPROVED`, required) |
| `nras_attest.py` | fetches an NVIDIA-issued GPU token (NRAS v4), since the image's own is self-signed |
| `gpuout/collect/` | the fetched evidence: claims files, quotes, tokens, logs |
| `devout/` | the Phase A evidence from the cheap box |

## Reproduce

Every current result has its command in `REPRODUCE.md`. The short form:

```powershell
.\provision_gpu.ps1 # ~$7 to $9/hr, tear down when done
```
```bash
scp -i ~/.ssh/ccverify_m1 *.py *.sh azureuser@$IP:~/t1/bin/
ssh ... 'cd ~/t1/bin && CCV_GPU=1 CCV_VENV=$HOME/venv ./tier1_sequence.sh eastus2 300'   # tiers 0 and 1
CCV_APPROVED=<regulator's sets> bash verify_all.sh $IP <evidence-dir> sevsnpvm         # off the box
python tier05_verifier.py --host $IP --key ~/.ssh/ccverify_m1 --seconds 90 --out gpuout/tier05
```
```powershell
python verify_completeness.py --disclosure ... --quote ... --signature ... --ak-pub ... `
 --challenge <hex> --declaration ... --baseline ... --maa-token ... --reference-pcrs ... --nras-token ... --cc-mode ...
az group delete --name ccverify-gpu-rg --yes --no-wait
```

## What is built

- [x] Tier 0 accelerator binding, three attestations, verified off-machine on accept and on reject
- [x] Tier 0 riders: clocks, counters (two probes), mode reporting
- [x] Tier 0.5 GPU contention test over a verifier-bracketed interval
- [x] Tier 1 completeness, six cases, including the accepting alternate invocation
- [x] Tier 2 reviewer in the confidential GPU, four prompt variants
- [x] Tier 3a tamper catch through the full chain
- [x] Appendix re-execution and audit-batch capture
- [x] VM torn down

## 2026-09-14: the evidence bound to the hardware, and the service account

A second external review of the write-up asked what pins the kernel and the policy behind PCR 10. Answering it
from the code found two holes no check had failed on: the quote was signed by a key the attestation procedure made for
itself and never compared with the vTPM key the platform token vouches for (`HCLAkPub`), and the weight and
configuration verdicts came from the operator's own checker hashing files on disk. A forged bundle, with the
undeclared entry deleted from the log, a software key signing the quote and no platform token (which the old
verifier treated as optional), passed the old verifier 14/14.

What changed:

- `tier1.sh` quotes with the vTPM's own AK at `0x81000003` over PCRs 0 to 10, records the boot register values,
 archives the raw HCL report and AK certificate, and runs the declared stack as a dedicated service account.
- `tier1_sequence.sh` (replacing `gpu_tier1_sequence.sh`) loads a policy that measures every file the serving
 account reads, with pseudo-filesystem reads excluded from FILE_CHECK only, and takes `CCV_CASES` to run a
 chosen subset.
- `lib_verdict.py` defines the verdict for both sides; `completeness_check.py` is only the operator's
 rehearsal of it.
- `verify_completeness.py` requires the platform token's issuer to be on its own allowlist of shared Microsoft
 endpoints (`TRUSTED_MAA_ISSUERS`, tightened from a `*.attest.azure.net` regex on 2026-09-15),
 the key binding, the platform-attested boot registers, the regulator's reference values, `boot_aggregate`
 over the quoted PCRs 0 to 9, and its own recomputed verdict. Its GPU checks are required unless the regulator
 passes `--cpu-only`. It has no freshness check: it compares the quote with whatever challenge it is given.
- `forge_quote_demo.py` builds the forgery, `verify_all.sh` pulls and verifies a whole run, `nras_attest.py`
 fetches an NVIDIA-issued token (NRAS v4).

Results are in `../EVIDENCE/binding-fix-2026-09-14/`: run 3 is the current evidence, all six cases 24/24 on the
H100 in one boot, the alternate-invocation case accepted with 21,739 hidden matmuls, about 3.0 x 10^15
operations, with no undeclared entry in the log, and the forgery isolated to the key check (17/18 with a genuine platform token). Earlier boots
(runs 1 and 2, 17/17 on a TDX box and 23/23 on the H100) predate the violation-reject fix that produced run 3.

## Changelog

What changed in this page's results after the July build, in order, each with the evidence that drove it.

| date | what changed | evidence |
|---|---|---|
| 2026-09-03 | The contention test's width was being reported in the sweep's duty-knob units under a "percent of device capacity" label. Measured directly, the instrument is about twice as sensitive: 6% to 19% became 2.7% and 1.8%. | `../EVIDENCE/e1v2-adaptive-adversary/` |
| 2026-09-03 | The contention test's separate-process column was paced on wall time, so a process labelled 2% to 25% took far more of the device than its label: the July drops of 35.8 / 43.4 / 48.8% were correct measurements of that larger share (the archived pacing reproduced 35.5 / 44.3 / 49.8% on 2026-09-03). A first fix bounded submission but still paced on wall time, leaving a floor of four matmuls per slice (11.4 / 11.9 / 13.5%, with 2% and 5% the same experiment). Paced on measured device time, with the share measured, the column reads 2.0 / 3.8 / 13.9% at 1.1 / 3.0 / 15.3% of the device. | `../EVIDENCE/e1v2-adaptive-adversary/` (`A1-sep-nonadaptive.json`, `A2b-july-protocol-v1pacing.json`) |
| 2026-09-03 | Every contention-test figure was shown to be a **non-adaptive-adversary** figure. An operator that pauses while the challenge is in flight is not detected at any duty cycle tested. | `../EVIDENCE/e1v2-adaptive-adversary/`, `../EVIDENCE/e1b-leak-vs-windows/` |
| 2026-09-04 | The width stopped being an extrapolation: the response is measured from 0.85% to 7.93% of a device and is linear, and the denominator question is bracketed as a 2.4% to 2.7% range. | `../EVIDENCE/e1c-lowload-bound/` |
| 2026-09-14 | The measurement log now leaves with the claims file and the verifier replays and recounts it, instead of the regulator trusting the enclave's own count. | `../EVIDENCE/log-export-verify-2026-09-14/` |
| 2026-09-14 | The quote is bound to the vTPM key the platform token attests, and weights and configuration are judged on the verifier's own replay. A forged bundle had passed the old verifier 14/14. | `../EVIDENCE/binding-fix-2026-09-14/` |
| 2026-09-14 | The declared stack runs as a service account whose reads are measured, so **undeclared code imported as data now rejects**. The administrator-read rule inherited from `tcb` was dropped, because a live cloud host's own agents trigger unmeasurable entries through it every boot. | `../EVIDENCE/binding-fix-2026-09-14/h100-run3/` |
| 2026-09-14 | Entries IMA could not measure (violations) were counting as approved; a violation is now its own rejection reason. Found by a red-team review. | `../EVIDENCE/binding-fix-2026-09-14/` |
| 2026-09-15 | The platform token's issuer is checked against the verifier's own allowlist of Microsoft-operated endpoints, not read out of the token. A bundle a red-team review built with no confidential hardware at all had passed 17/17. | `../EVIDENCE/binding-fix-2026-09-14/forged-issuer-nohardware/` |
| 2026-10-07 | Code handed to an approved interpreter, and an undeclared script under an operator-chosen policy, both shown to leave an accepting verdict, on a CPU-only SEV-SNP VM. The raw SEV-SNP report checked against AMD's chain without MAA (`verify_snp_report.py`). The violation-rename forgery rebuilt off the box. Archived bundles re-verified: NVIDIA's rotated keys stop GPU tokens re-verifying. | `../EVIDENCE/d4-root-interpreter-2026-10-07/`, `../EVIDENCE/snp-report-verify-2026-10-07/`, `../EVIDENCE/binding-fix-2026-09-14/forged-violation-rename/`, `../EVIDENCE/reverify-2026-10-07/` |
| 2026-10-07 | The share range became 2.3% to 2.7%. The earlier 2.4% combined the 2026-09-03 threshold with the 2026-09-04 session's slope and calibration ratio; computed within the threshold's own session against its sustained rate, it is 2.3%. Also disclosed: the threshold's null used different inputs per run while the challenge pairs did not. | `../EVIDENCE/e1v2-adaptive-adversary/` (`BOUND-nonadaptive.json`, `CAL-qd4.json`); `tier05_bound.py` |
| 2026-10-07 | Corrections: the contention-test table's "share" column was the duty setting (now both); finding 8's 36% was a July process taking far more than its label; the null is E1v2's 0.94%, not July's 1.16%; the threshold interval is 1.8% to 6.9% of throughput; the identity-versus-quantity framing was replaced by a statement of what file measurement records. | this page |
| 2026-10-07 | The verifier requires the quote to select exactly PCRs 0 to 10; before, it printed the selection and required only PCR 10, so with a PCR-10-only quote the boot register values it compares would not have been covered by the signature (no exploit was found: MAA pins PCRs 0 to 7 and `boot_aggregate` pins 0 to 9). Found by a cold review. Every September and October bundle selects 0 to 10 and gives the same result; outputs saved before the change differ from a rerun only in check 1's detail text. The July bundles quote PCR 10 alone and already reject. | `../EVIDENCE/reverify-2026-10-07/` |
| 2026-10-07 | Two more ways the verifier accepted what it should not, found by a cold review of the report: the verdict judged every entry in the replayed window, so an entry on a register the quote does not cover (PCR 11) could supply the declared weight digest, and it now rejects any such entry (`unquoted_entry`); and the GPU checks ran only when an NVIDIA token was passed, so a GPU bundle with the token withheld passed 18/18, and `--gpu` now makes a missing token or capture fail. Every run 1 to 3 bundle re-verifies byte for byte as before. | `../EVIDENCE/v8-verifier-fixes-2026-10-07/`, `prior-verifiers/before-v8-review/` |
| 2026-10-09 | An independent review of the verifier code found no accepting forgery. Changes it led to: the GPU checks are required unless the regulator passes `--cpu-only` (the 2026-10-07 `--gpu` fix had made them available, not required; run 3's accept bundle with the token withheld and no flag now fails 18/20); `verify_all.sh` judges against a regulator-held `CCV_APPROVED` instead of the operator's `approved/`, and prints `NO FRESHNESS` unless the regulator supplies each challenge; an elliptic-curve attestation key fails instead of crashing; the reference must cover PCRs 0 to 9; the quote must select the SHA-256 bank alone; the MAA nonce is matched in one field and encoding; `boot_aggregate` must be on PCR 10. There is still no freshness check, because the evidence cannot support one. Every retained bundle re-verified: no verdict changed. AMD's pinned root keys checked against AMD's key distribution service. | `../EVIDENCE/code-review-fixes-2026-10-09/`, `prior-verifiers/before-code-review-2026-10-09/` |
| 2026-10-09 | No detection threshold for the GPU contention test is published any more. A statistics review of the contention-test evidence, and its addendum, found that the 0.94% null used a different input seed in each run while every challenge pair used one seed for both halves, so that spread is mostly the inputs' own effect on throughput (a second pass over the same seeds reproduced it run by run, correlation 0.97). The threshold session's zero-work adaptive arm (reaction 0 ms, no hidden iteration in any pair) is a same-input null; pooled with the earlier version of that arm, the same-input spread is about 0.04%. Every constant-rate point's mean drop is more than twenty times that, but no threshold is established, since device state and pausing are the operator's and no false-alarm rate outside steady state was measured. The threshold of 2.81% and a share of about 2.5% to 2.7% are kept only as different-input figures; the 2.3% low end (it divided by a sustained rate from a different time) and the 2.0% and 2.6% false-alarm figures are retired. Also corrected: the stored-ceiling figures (now 2.67% against one clean run, 1.97% against the mean of twelve), the July bookend "drift" (not significant, and from 2026-07-31), the leak experiment read as leak against challenge length with the rise established by rank tests, the achieved duty cycles (26.6% and 49.4%), and the July bracket stated as 84.7% of a single ceiling measurement. | `../EVIDENCE/e1v2-adaptive-adversary/` (`BOUND-adaptive.json`, `BOUND-nonadaptive.json`), `../EVIDENCE/e1-adaptive-adversary/` (`A34-bound.json`), `../EVIDENCE/e1b-leak-vs-windows/`, `../EVIDENCE/e1c-lowload-bound/` |
| 2026-10-09 | A second review of the changed verifier found no accepting forgery and one defect: an operator-written GPU token file of deeply nested brackets crashed the verifier with `RecursionError` instead of failing a check. The token search is now bounded at 32 levels, and such a file fails check 17 with the reason. The module docstring now numbers the 24 checks in the order they run. Re-verifying every retained bundle gave byte-identical output. | `../EVIDENCE/code-review-2-fixes-2026-10-09/` |
| 2026-10-09 | The statistics reviewer's second pass, on the revised report, found the separation stated as "more than twenty times" the same-input spread; it is about twenty (22 at the point estimates, 14 to 30 across the spread's 95% interval), and the lowest shares were measured a day after the spread. `occupancy_stats.py` now recomputes every measured contention-test figure in the report's Section 5.5, Table 2 and Appendix D from the retained evidence and asserts each against the report, 190 in all, each to half a unit in the printed figure's last digit (`../EVIDENCE/occupancy-reanalysis-2026-10-09/`); its first version covered only the figures the review had named, which the reviewer's re-check caught. That re-check also found that "about twenty times" holds only at the smallest point (22 times; the other fourteen are 44 to 665), so the wording is now "twenty times or more", and the script, with its tolerances tightened by a cold re-read, found three rounding slips in the report: the 2026-09-04 sustained rate fell 6.45% (printed 6.5%, now 6.4%), the two passes' spread without only the first run is 0.1284% (printed 0.129%, now 0.128%), and the leak slope's standard error is 0.007845 (printed 0.0079, now 0.0078). The same re-read narrowed the Spearman test to a permutation p below 1e-5, restricted the pausing claim in the abstract and conclusion to same-process work, and corrected finding 8 above. `REPRODUCE.md` section 9 showed the first version's duty-sweep commands (60-s windows, a 0.15-s settle) beside the second version's results; it now gives the commands of the retained v2 run, reconstructed from the parameters each output file records. |
| 2026-10-10 | Three outside reviews of the report, each point checked against the evidence. The pooled separate-process duty-sweep drop (0.33%, one-sided p = 0.002) assumed an unbiased paired setup; against a 0.2% bias, the upper end of the bias the leak experiment suggests, p = 0.08, so it is no longer called clearly above zero. The leak experiment's four settings ran in blocks, in the order 15, 30, 60, 5 challenges, which the permutation test's exchangeability does not account for; this is now stated, and "the leak grows" became a description of that session. `occupancy_stats.py` now also asserts 95% t-intervals for the duty-sweep and leak means (every single duty-sweep point's includes zero), the 0.92% point's own within-session spread (0.046%, about twenty of its pair standard deviations), the same-input null's root-mean-square with offsets (0.042% against 0.041%), the bias-adjusted p-values and the run order: 219 assertions. Separately, run 3's archived accept bundle was checked off the box against challenges it did not answer: check 1 fails (`../EVIDENCE/dfresh-step0-2026-10-10/`). |
| 2026-10-10 | A second round of outside reviews, each point checked against the evidence. The report no longer states the 15-challenge leak with its flagged repeat left out (0.45%); every figure keeps all 24 repeats. It adds the same-day comparison: in the 2026-09-03 session the 8-pair clean arm (0.045%) ran beside every constant-rate separate-process point and the same-process points from 4.33%, and the smallest of those drops, 2.04%, is about 45 times that spread (20 to 70 across its 95% interval). In medians the leak's first three blocks rose in run order (0.41%, 0.66%, 0.93%); in means they did not. With three points per arm, a clean arm crosses the duty-sweep rule somewhere about 1 time in 7. `occupancy_stats.py` asserts these: 235 assertions. NVIDIA's published key set carries an `x5c` chain on every key, so an archived key can be checked against NVIDIA's certificate authority; the verifier does not yet do so. | `../EVIDENCE/occupancy-reanalysis-2026-10-09/`, `../EVIDENCE/reverify-2026-10-07/` |
| 2026-10-14 | A meaning check of the report's round 4 edits read Table 2's new cells against the evidence files: the ten 2026-09-03 constant-rate points have four pairs each and the five 2026-09-04 points six (the table had said six for all); the leak experiment's hidden process took about 38% of the device, not about half (its caption now scopes "about half" to the duty-sweep rows); the positive controls had three repeats each, judged by the mean-above-three-standard-errors rule. `occupancy_stats.py` now asserts the pair counts and the repeats (240 figures, 235 before); `EVIDENCE/occupancy-reanalysis-2026-10-09/OUTPUT.txt` regenerated from that run. |

What did not change: the claim the mechanism supports. Extra GPU work selected by an argument to an approved
program still passes an accepting verdict, because file measurement records which files were accessed, not
what a process does with them.
