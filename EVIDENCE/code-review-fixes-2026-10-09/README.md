# Verifier changes after an independent code review (2026-10-09)

An independent reviewer, given the repository and the report with a minimal brief, reviewed the verifier adversarially. It
built bundles from the retained evidence and tried to get the current verifier to accept one that violated a
property the report claims. It found no such bundle: the quote, key binding and log replay held, and every
retained forgery still rejected. It did find one default that was unsafe, two gaps in the wrapper script and
four loose checks. Every finding was reproduced against the code in `gpu/` before it was changed. All seven
changes are below; none changes a verdict on any retained bundle.

The verifier before these changes is kept unchanged in `gpu/prior-verifiers/before-code-review-2026-10-09/`.

## The changes

| | Before | Now | Test output |
|---|---|---|---|
| **GPU checks fail closed** (`verify_completeness.py`) | The GPU checks ran only when an NVIDIA token was passed in, or when `--gpu` was given. Run 3's accept bundle with the token and mode capture withheld, and no flag, passed 18/18 and accepted | The GPU checks are required unless the regulator passes `--cpu-only`, its statement that the machine has no GPU. The same bundle now fails 18/20. `--cpu-only` together with GPU evidence is refused. `--gpu` is still accepted, as a no-op, so older commands run | `f1-gpu-withheld-no-flag.txt`, `f1-cpu-only.txt` |
| **Freshness** (`verify_completeness.py`, `verify_all.sh`) | The wrapper passed each bundle's own `challenge.txt`, which the attestation procedure generated on the machine | There is still **no freshness check**, because the evidence cannot support one: check 1 compares the quote with whatever `--challenge` is passed, and the tokens' issue times bound when the claims file existed from above, never from below. The verifier now says so in its output, and the wrapper prints `NO FRESHNESS` for every case unless the regulator supplies its own challenge per case (`CCV_CHALLENGES=<dir>`, one `<case>.txt` each). Every retained bundle, verified with its own challenge, could be replayed unchanged | `wrapper-regulator-approved-sets.txt` |
| **Reference values** (`verify_all.sh`) | The wrapper copied `approved/` from the operator's machine and judged every bundle against it | The wrapper refuses to run without `CCV_APPROVED`, a regulator-held folder with `declaration.json`, `baseline.json` and `reference-pcrs.json`, and judges against that. It still copies the operator's folder, to `operator-approved/`, and prints any file that differs | `wrapper-refuses-without-approved.txt`, `wrapper-regulator-approved-sets.txt` |
| **Elliptic-curve attestation key** (check 8, and the signature check) | An EC `ak.pub.pem` crashed the verifier with a traceback at the `HCLAkPub` comparison | The key binding fails with a message (`HCLAkPub` is RSA, so an EC key cannot be it). A key that does not load, or a signature in an unknown format, fails the signature check instead of crashing | `f4-ec-quote-key.txt` |
| **Partial reference** (check 11) | A reference file naming only some of PCRs 0 to 9 passed, pinning only those | The reference must cover exactly PCRs 0 to 9 | `f5-partial-reference.txt` |
| **One PCR bank** (check 1) | Only the SHA-256 bank was read; a quote that also selected PCRs in another bank passed check 1 (its replay would fail) | The quote must select PCRs in the SHA-256 bank alone | `c-quote-selects-sha1-bank.txt` |
| **MAA nonce** (check 7) | The digest was searched in two fields (`client-payload.nonce`, `user-data`), at two levels, decoded up to four times | One field, one encoding: `x-ms-runtime.client-payload.nonce` must equal base64 of base64 of the hex digest, which is what the attestation procedure produces (`tier1.sh` passes base64 of the digest to `AttestationClient -n`, which encodes it again). All 28 retained genuine tokens have exactly this form | `c-maa-nonce-forms.txt` |
| **`boot_aggregate` register** (check 13, `lib_verdict.py`) | The first log entry was compared without checking its register | It must be on PCR 10. In a full run a retagged entry also breaks the replay and rejects as `unquoted_entry`, so this was not exploitable | `c-boot-aggregate-register.txt` |

None of these is counted as a seventh verifier failure. The first is the sixth failure in the report, whose
first fix made the GPU checks available on request rather than required. The others are hardening: none let a
bundle the company controls produce an accept the report says it cannot.

## Re-verification of every retained bundle

`reverify_all.py`, from the repository root, runs one verifier over 46 bundles with the arguments the evidence READMEs use
(`--allow-expired-tokens` throughout): 45 retained, and the PCR 11 case built fresh by
`../v8-verifier-fixes-2026-10-07/build_pcr11_case.py` (pass its output folder as the fourth argument). With run 3's
accept bundle also run with its GPU token withheld, that is 47 runs, and 48 for the current verifier, which runs
the withheld case once more with `--cpu-only`:

```
python EVIDENCE/code-review-fixes-2026-10-09/reverify_all.py gpu/prior-verifiers/before-code-review-2026-10-09/verify_completeness.py old <out> <pcr11 dir>
python EVIDENCE/code-review-fixes-2026-10-09/reverify_all.py gpu/verify_completeness.py new <out> <pcr11 dir>
```

`old` passes `--gpu` for GPU bundles; `new` passes `--cpu-only` for bundles from machines without a GPU. Outputs
are in `reverify-before/` and `reverify-after/`, each with a `SUMMARY.txt`. Bundles covered: runs 1 to 3 on the
H100 (14), the TDX development box (5), the CPU-only SEV-SNP VM (8), the four forgeries plus the PCR 11 case, the
July and August bundles from the earlier runs (14), and run 3's accept bundle with the GPU token withheld.

**Result. No verdict changed, every forgery still rejects and every genuine accept still accepts.** Every
output line is identical except:

- two lines added to every output: "when the quote was made (fresh only if the regulator generated
  --challenge for this receipt)", and on CPU-only runs, "GPU checks not run: --cpu-only";
- three runs gain the two failing GPU checks, because they carry no NVIDIA token and are not CPU-only: the
  software-key forgery (6/11 to **6/13**), the self-issued-token forgery (10/11 to **10/13**), and run 3's
  accept bundle with the token withheld (18/18 accept to **18/20**, the fix itself).

Run 3's six cases still give 20/21 each (NVIDIA no longer publishes the key that signed their GPU tokens; see
`../reverify-2026-10-07/`), the CPU-only cases 18/18 with `--cpu-only`, and the TDX-token forgery 17/18, failing
only the key binding. The pre-change verifier reproduces the review's own output for the withheld-token case byte
for byte, and the retained `../v8-verifier-fixes-2026-10-07/gpu-token-withheld-without-gpu-flag.txt` too.

## AMD's root key, checked against AMD's key distribution service

`gpu/verify_snp_report.py` pins AMD's Genoa and Milan root keys (ARK) by the SHA-256 of their public keys. The
review did not check that the pins are AMD's. `amd-ark-kds-2026-10-09/` holds what was fetched on 2026-10-09 at
05:50 UTC and the two scripts that compared them (`check_ark-output.txt`, `gosev_check-output.txt`):

- `kdsintf.amd.com/vcek/v1/{Genoa,Milan}/cert_chain` and `.../vlek/v1/{Genoa,Milan}/cert_chain`: in all four the
  ARK's key hash equals the pin, the ARK is self-signed and signs the chain's other certificate
  (`SEV-Genoa`, `SEV-VLEK-Genoa`, `SEV-Milan`, `SEV-VLEK-Milan`).
- `kdsintf.amd.com/vcek/v1/{Genoa,Milan}/crl`: each revocation list names the ARK as issuer and verifies under the
  pinned key.
- The Genoa ARK fetched today is byte-identical to the one retained on 2026-10-07
  (`../snp-report-verify-2026-10-07/certs/genoa-cert_chain.pem`), which also matched AMD's binary download.
- Google's `go-sev-guest` library ships the same chains (`verify/trust/ask_ark_{genoa,milan}.pem`, fetched from its
  main branch): byte-identical to KDS, so the same root keys.

The pins are AMD's root keys as AMD's service publishes them. That AMD's service is AMD's rests on TLS to
`amd.com`, as it does for every user of these chains.
