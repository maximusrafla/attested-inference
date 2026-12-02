# Two verifier fixes from a cold review (2026-10-07)

A cold review of the report found two ways the verifier as released still accepted evidence it should not
have. Both are fixed in `gpu/lib_verdict.py` and `gpu/verify_completeness.py`. Rerunning the current
verifier over every retained run 1 to 3 bundle gives output byte-identical to `../reverify-2026-10-07/`, so
neither fix changes any reported result.

## 1. A log entry the quote does not cover could count toward the verdict

The verifier replays only entries tagged PCR 10 against the quote, but the verdict counted every entry in
the replayed prefix, whatever register it named. An entry tagged with another register is covered by no
signature, yet it could supply the declared weight or configuration digest. The fix: an entry in the window
on any register other than PCR 10 is not judged and rejects the evidence (`unquoted_entry`). The policy
extends PCR 10 only, so a genuine log never holds one; none of the retained logs does.

`build_pcr11_case.py` builds the case from run 3's accept bundle: a declaration whose weight digest never
appears in the log, plus one PCR 11 entry naming that digest. The replayed PCR 10 still matches the quote.

| verifier | own verdict | weights present | file |
|---|---|---|---|
| before the fix | **accept** | True (from the PCR 11 entry) | `pcr11-weights-entry-prefix-verifier.txt` |
| current | reject, `unquoted_entry` and `payload_identity` | False | `pcr11-weights-entry-current-verifier.txt` |

The disclosure-agreement check fails in both runs only because the builder leaves run 3's claims file as it
was; an operator writes the claims file before requesting the tokens, so in a real forgery it would agree.
NVIDIA's token fails its signature in both, because NVIDIA no longer publishes the key (`../reverify-2026-10-07/`).

## 2. A GPU bundle without its NVIDIA token passed

The GPU checks ran only when the NVIDIA token was passed in. Given run 3's accept bundle with the token and
the confidential-computing capture withheld, the verifier printed 18/18 and accepted
(`gpu-token-withheld-without-gpu-flag.txt`). `verify_all.sh` refused such a bundle, but the verifier alone did
not. The fix is a `--gpu` flag, which `verify_all.sh` passes on a GPU machine: with it, a missing token or
capture is a failed check (`gpu-token-withheld-with-gpu-flag.txt`, 18 of 20). Like `--expect`, the flag is the
regulator's statement of what it is verifying; the verifier cannot tell from the bundle that a GPU was present.

That fix made the GPU checks available on request, not required, and an independent review of the code said so on
2026-10-09. The default is now the other way round: the GPU checks are required unless the regulator passes
`--cpu-only`, its statement that the machine has no GPU, and the withheld-token bundle with no flag fails 18 of 20
(`../code-review-fixes-2026-10-09/`).

## Reproduce

From `gpu/`, with the arguments `verify_all.sh` passes and `--allow-expired-tokens`. The pre-fix verifier ships as
`gpu/prior-verifiers/before-v8-review/` and reproduces both pre-fix outputs here byte for byte.
