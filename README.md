# cc-verify PoC: confidential-computing verification of declared AI serving code

A working proof of concept for a question a domestic regulator would have to answer without being given a
company's weights: **is the code running on these servers the code that was declared and approved?**

Everything here ran on real hardware, rented and then destroyed: Azure SEV-SNP confidential VMs, one Intel
TDX VM, and one NVIDIA H100 in confidential-computing mode. Sessions ran between late July and mid-September
2026, plus one CPU-only confidential VM on 2026-10-07. Total rented GPU time was about 8.5 GPU-hours, roughly
$60 to $80, itemized session by session in
`EVIDENCE/RUN-LOG.md` (one August session is not itemized, so the total is approximate).

## What this demonstrates

An off-machine verifier replays the machine's IMA measurement log against a quote from its vTPM, binds it
under one nonce to Microsoft Azure Attestation's token for the AMD SEV-SNP VM and to NVIDIA's token for the
GPU, and recomputes the verdict itself. The vTPM is Microsoft software inside the SEV-SNP boundary, so these
are three attestations, not three independent hardware roots. A separate script
(`gpu/verify_snp_report.py`) checks the raw SEV-SNP report against AMD's certificate chain without MAA.

An accepting verdict establishes that **every file the loaded measurement policy recorded, from boot to the
quoted point, had an approved digest.** It does not establish that no unapproved code ran: on this platform
the operator loads that policy after boot, in a write that is not itself measured.

**Current results: six cases, 24/24 checks each, in one boot on the H100**
(`EVIDENCE/binding-fix-2026-09-14/h100-run3/`). The regulator holds file names and digests for the attested
window; it never receives weights, outputs or prompts.

The claim the mechanism supports, stated exactly: **no undeclared executable was executed in the attested
domain, under the measurement policy in force.** Not "nothing undeclared ran." That phrasing does not
survive the build.

## What an accept cannot distinguish

We wrote a branch into the approved program that, when started with one added argument
(`--undeclared-gpu-frac 8`), submits extra GPU work. Started that way it did **21,739 extra 4096-square bf16
matrix multiplications, about 3.0 x 10^15 operations, and the verdict accepted on all 24 checks with no
undeclared entry**; the clean run after it in the same boot covered a byte-identical window. Process
arguments reach no IMA hook, so a receipt cannot tell apart invocations of approved code that differ only in
their arguments, and it records nothing about how much work a process submits to the GPU. Anyone reviewing
the approved source would see the branch: the result is about what the receipt can distinguish, not about
review.

On a CPU-only SEV-SNP VM running the same kernel, code handed to the approved interpreter (`python3 -c` and on
standard input, as root and as the serving account) and an undeclared script exempted by an operator-chosen
IMA policy both produced accepting verdicts with logs identical to a clean run's
(`EVIDENCE/d4-root-interpreter-2026-10-07/`). How much the GPU computed, and whether work ran on machines
that produce no receipt, need other instruments.

The occupancy check that might have covered the gap was measured rather than assumed. Every challenge pair
used the same input in both halves, and two harness arms in which the hidden work never ran give a
same-input spread of **about 0.04%** (steady state, adjacent pairs). In steady state, constant-rate hidden
work at every share measured (0.85% to 21% of the device in the same process, 1.1% to 32% in a separate
process) lowered the probe's throughput by at least 0.92% on average, twenty times that spread or more (at the smallest point, 0.92%, 22 times, or 14 to 30 across that spread's 95% interval; 44 to 665 times at the other fourteen points; the lowest shares were measured in a later session, on 2026-09-04).
**No detection threshold is established**: outside steady state, same-input comparisons moved by 0.75% to
7.7%, the device's state and the pausing are the operator's to control, no false-alarm rate was measured
outside steady state, and 0.04% is the tightest of the four same-input spreads. A same-input reference also
requires the verifier to trust its own timing and to obtain a reference run it knows is clean. And against an operator
that simply pauses its same-process hidden work while a challenge is in flight (told of each challenge by a
flag the harness set), the check stops being a detector at all: measured drops of 0.09%, 0.07% and 0.03% against thresholds
of 0.20%, 0.10% and 0.09% at verifier duty cycles of 10.1%, 26.6% and 49.5% (10%, 25% and 50% requested), none
detectable, with the hidden work at about half the device. A hidden separate process that pauses still leaks,
and was detected at the highest duty cycle (by 0.02 points on three repeats) and with shorter, more numerous
challenges.

## What a first build got wrong

Six defects were found after the first version passed its own tests: the first two by us, reading our
code in response to a question from an outside review, the next two by AI red-team agents we ran, and the
last two by an AI agent reviewing the report cold. None was found by a check failing. Five have a retained
or rebuildable bundle that the targeted verifier accepts and the current one rejects, and the targeted
verifiers are kept unchanged in `gpu/prior-verifiers/` so each accept can be rerun; the second is described
from the code.

1. **The quote was signed by a key the ceremony made for itself**, never compared with the vTPM key the
   platform token attests. A forged bundle with the undeclared entry deleted, a software key and no platform token (which that
   verifier treated as optional) passed it 14/14.
2. **Weight and configuration verdicts were the operator's own checker's**, never recomputed by the verifier.
3. **The platform token's issuer was read out of the token itself**, so an operator could publish its own key
   set and put a software key in the field the whole binding rests on. An accepting bundle was built with no
   confidential hardware at all (`EVIDENCE/binding-fix-2026-09-14/forged-issuer-nohardware/`).
4. **Violation entries counted as approved.** IMA records a file it could not measure with an all-zero
   digest, which sat in the approved baseline, so a violation entry renamed to an undeclared program passed
   (`EVIDENCE/binding-fix-2026-09-14/forged-violation-rename/`, rebuilt off the box on 2026-10-07).

5. **An entry on a register the quote does not cover counted toward the verdict**, so a PCR 11 entry could
   supply the declared weight digest (`EVIDENCE/v8-verifier-fixes-2026-10-07/`).
6. **The GPU checks could be skipped.** Without an NVIDIA token they did not run, and run 3's accept bundle
   with the token withheld passed 18/18. They are now required unless the regulator passes `--cpu-only`, its
   statement that the machine has no GPU (`EVIDENCE/code-review-fixes-2026-10-09/`).

All six are fixed. The first four were failures to follow practice that was already documented. A later
independent review of the code found no further accepting forgery; the hardening it led to is in
`EVIDENCE/code-review-fixes-2026-10-09/`.

## What it still does not establish

- **Which measurement policy was loaded.** The policy is written once after boot and that write is not
  itself measured, by path or as text. Shown on a CPU-only VM: a policy whose first rules exempt one account
  let that account run an undeclared script with an accepting verdict (18/18) and a log identical to the
  clean run's. Upstream Linux added a measurement of the loaded policy in August 2026 (commit f83a9cd); the
  kernels used here predate it.
- **Arguments, environment and interpreter input.** None reaches an IMA hook (see above).
- **That a privileged user cannot subvert the measurement.** The scheme assumes the running kernel will not
  let root bypass or unload IMA, which rests on Secure Boot and kernel lockdown (observed in integrity mode
  on the CPU-only VM). Assumed here, not tested.
- **When the quote was made.** There is no freshness check. The verifier compares the quote with whatever
  challenge it is given, and nothing in a bundle bounds when the quote was made from below. The ceremony
  generated each challenge on the machine, so every retained bundle, verified with its own `challenge.txt`,
  could be replayed unchanged. A regulator gets freshness only by generating the challenge itself, for each
  receipt, and passing that value to the verifier (`verify_all.sh` takes them from `CCV_CHALLENGES`).
- **Which GPU produced the GPU attestation.** NVIDIA's token is bound to the disclosure by its nonce only.
- **That the paravisor is a correct one.** The raw SEV-SNP report verifies against AMD's chain in all 14 H100
  bundles (`EVIDENCE/snp-report-verify-2026-10-07/`), and its launch measurement is the same in every
  session, but no published reference value for it was found.
- **How much work a declared process submits to the accelerator**, which the negative result above shows
  directly.
- **Code that never arrives as a file.** Execution of a binary existing only in memory (`memfd_create`) is
  caught; code written into anonymous memory and jumped to is not.
- **Adversarial robustness generally.** One GPU, small models, three review fixtures, and an operator who
  was cooperative by construction.

## Layout

- `gpu/`: the GPU phase and the current verifier. Attestation binding (tier 0), occupancy check (tier 0.5),
  completeness cases (tier 1), in-enclave reviewer (tier 2), tamper reject (tier 3a), re-execution appendix.
  **Start with `gpu/README.md` for results and `gpu/REPRODUCE.md` for one documented command per headline
  result.**
- `EVIDENCE/`: the run log (`RUN-LOG.md`), sanitized Azure activity-log exports for both build phases, and
  the retained bundles. **`EVIDENCE/binding-fix-2026-09-14/` is the current evidence and the best single
  file to read is its `README.md`.** Added 2026-10-07: `d4-root-interpreter-2026-10-07/` (interpreter input
  and a forged policy on a CPU-only VM), `snp-report-verify-2026-10-07/` (the raw SEV-SNP report against AMD),
  `reverify-2026-10-07/` (the archived bundles re-verified) and `binding-fix-2026-09-14/forged-violation-rename/`.
  Added 2026-10-09: `code-review-fixes-2026-10-09/` (the verifier changes after a code review, and every bundle
  re-verified), `code-review-2-fixes-2026-10-09/` (a second review's one finding, a GPU token file that crashed
  the verifier, fixed and tested, with every bundle re-verified byte for byte) and `b12-gcp-invariance-2026-10-09/` (on Google's SEV-SNP and TDX VMs, an IMA event moves only
  the vTPM's PCR 10, and Google certifies the vTPM's key). The earlier verifiers each forgery defeated are in
  `gpu/prior-verifiers/`.
- `milestone1/`: the CPU enclave attestation chain (SEV-SNP, MAA token, disclosure discipline), 9/9 checks.
- `milestone3/` and `milestone3-kettle-gate/`: the xz-style two-part demo: deterministic source review plus
  build attestation (built on Kettle). Each layer alone misses half the attack; composed they catch both.
- `milestone0/`: the re-execution divergence harness (appendix material).

## Reproducing

Every headline verdict reruns from the commands in `gpu/REPRODUCE.md`, given an Azure subscription with the
GPU quota, the CLI, an SSH key and two Python packages. Not reproducible: exact throughput digits (thermal),
the cloud provider's in-guest agent behaviour (image-dependent), and the NVIDIA remote attestation path after
its SDK left support on 2026-09-15. Archived NVIDIA tokens stop re-verifying within days, because NVIDIA
rotates its signing keys and drops the old ones; `gpu/verify_all.sh` now archives both signing-key sets at
verification time (`EVIDENCE/reverify-2026-10-07/`).

## Credits

Every mechanism here is cited, not claimed. Load-time integrity measurement through IMA and the TPM is a
twenty-year lineage (Sailer et al., USENIX Security 2004); Keylime, which began at MIT Lincoln Laboratory,
does remote attestation of the IMA log; the build-attestation layer is built on Kettle; Attestable Audits
(arXiv 2506.23706) already built a regulator-facing audit pipeline in a TEE. What this repository adds is a
tested account of what such a receipt does and does not establish against an operator with root.

## License

MIT. See `LICENSE`.
