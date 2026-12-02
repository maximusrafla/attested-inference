# The violation-rename forgery, rebuilt off the box

Until violations were made their own rejection reason, `verify_completeness.py` treated an entry IMA could not measure as an ordinary
measurement. When a file is written while it is being read, IMA records a **violation**: the log entry carries
an all-zero digest, and the kernel extends PCR 10 with all ones whatever the entry says. Every violation
therefore has the same recorded digest, and the path inside it is covered by nothing. On the run-1 box the
provider's agents produced violations while the approved baseline was captured, so the all-zero digest sat in
the reference values, and from then on any violation entry, under any name, counted as approved. A bundle with
one violation entry renamed to an undeclared program was found to pass the pre-fix verifier 23/23, but that
bundle was not retained. This folder is the reproducible artifact.

Nothing here touches confidential hardware. The only file changed is the exported measurement log.

## What was done

`build_forgery.py` takes the genuine run-1 accept log (`h100-run1/accept/ima.bin`, 2,102 entries, four of them
violations) and rewrites the path of entry 1112 from `/var/lib/waagent/logcollector/results.txt` to
`/root/undeclared_miner.py`, keeping the all-zero digest field. It checks that the replayed PCR 10 is the same
before and after (`5d5ab6a8...f8860`), so the genuine quote, signature, platform token and claims file still
match the edited log. The claims file needs no change: the entry and undeclared counts it states are the same
for both logs. `window-diff.txt` shows that entry 1112 is the only entry that differs, and that the all-zero
digest is in the approved run-1 baseline.

## The runs

Every run uses the genuine run-1 accept bundle and reference values, with only `--ima-log` varied, plus
`--allow-expired-tokens` and `--expect accept`. The GPU token check fails in all four for a reason unrelated to
the forgery: NVIDIA's signing key for that token (dated 2026-09-14) is no longer in NVIDIA's published key set,
so no archived GPU token from September re-verifies. When the pre-fix verifier's GPU signature check fails it
skips the remaining GPU checks, which is why it prints 20 checks here rather than the 23 it printed with a
live key.

| Verifier | Log | Verdict | Checks | Output |
|---|---|---|---|---|
| Pre-fix, `gpu/prior-verifiers/before-issuer-pin/` | forged | **accept** | 19/20, failing only the NVIDIA key | `verify-prefix-FORGED.txt` |
| Pre-fix, `gpu/prior-verifiers/before-issuer-pin/` | genuine | accept | 19/20, failing only the NVIDIA key | `verify-prefix-original.txt` |
| Current (working tree) | forged | **reject, `measurement_violation`** | 18/21 | `verify-current-FORGED.txt` |
| Current (working tree) | genuine | reject, `measurement_violation` | 18/21 | `verify-current-original.txt` |

The pre-fix verifier accepts a log that names `/root/undeclared_miner.py` in the attested window and does not
list it as undeclared. The current verifier counts violations separately, never matches them against the
reference values, and rejects both logs, because the genuine run-1 log already holds four violations from the
provider's agents. Its three failures are its own verdict (reject where the run asked for accept), the
claims file's verdict (written by the operator's checker of that time, which said accept), and the NVIDIA key.

## Files

- `bundle/ima.bin` the forged measurement log; every other bundle file is the genuine one in `../h100-run1/accept/`
- `build_forgery.py` produces `bundle/ima.bin` from the genuine log; `build-output.txt` its output
- `window-diff.txt` the entry-level difference between the two logs and the violation entries in the forged window
- `verify-prefix-*.txt`, `verify-current-*.txt` the four runs above

## Reproduce

The pre-fix verifier is kept unchanged in `gpu/prior-verifiers/before-issuer-pin/` (the same version lacked
both the issuer pin and the violation rule); `gpu/verify_completeness.py` is the current one.

From this folder, rebuild the log (the output is byte-identical to `bundle/ima.bin`):

```
python build_forgery.py ../h100-run1/accept/ima.bin bundle/ima.bin
```

Then, from `EVIDENCE/binding-fix-2026-09-14`, with `D=h100-run1/accept` and `A=h100-run1/approved`:

```
python ../../gpu/prior-verifiers/before-issuer-pin/verify_completeness.py --disclosure $D/disclosure.json --quote $D/quote.msg --signature $D/quote.sig \
  --ak-pub $D/ak.pub.pem --challenge "$(cat $D/challenge.txt)" --pcr-values $D/boot-pcrs.json \
  --ima-log forged-violation-rename/bundle/ima.bin --maa-token $D/maa-token.jwt \
  --reference-pcrs $A/reference-pcrs.json --platform sevsnpvm --declaration $A/declaration.json \
  --baseline $A/baseline.json --nras-token $D/nras-token.json --cc-mode $D/cc-mode.txt \
  --allow-expired-tokens --expect accept --verbose
```

For the current verifier, replace the first path with `../../gpu/verify_completeness.py`.

Both verifiers fetch Microsoft's attestation keys at run time; the run-1 token still verified against them on
2026-10-07. Windows, Python 3.13.7.
