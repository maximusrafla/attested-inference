# Off-box re-verification of the archived September bundles (2026-10-07)

The current verifier (`gpu/verify_completeness.py`, which since 2026-10-07 also requires the quote to select
exactly PCRs 0 to 10) was rerun on
every case of `binding-fix-2026-09-14/h100-run{1,2,3}/` on a Windows laptop (Python 3.13.7, PyJWT 2.11.0,
cryptography 46.0.5) with `--allow-expired-tokens`, the same arguments `gpu/verify_all.sh` passes, and the
expected verdicts accept for `accept` and `undeclared-gpu`, reject for the rest. One output file per case.

## Result

The outputs here are from the verifier with the PCR-selection requirement. Run before that one-line change, the
same commands gave byte-identical results except for the detail text of check 1; every bundle here selects PCRs
0 to 10.

- **Run 3, all six cases: 20 of the 21 checks that run pass, with the expected verdict.** The quote, the
  platform token (MAA's signing keys are still published), the key binding, the boot registers, the log replay,
  `boot_aggregate` and the verdict all re-verify.
- **The NVIDIA token no longer verifies.** Its signing key (`kid`
  `nv-eat-kid-prod-20260914195101569-ce9c8908-4bdd-4852-9573-14b268e7e859`) is not in NVIDIA's published key
  set, so that check fails and the three GPU checks that depend on it do not run (21 checks instead of 24).
  `nvidia-nras-jwks-2026-10-07.json` is the key set as fetched today: 76 keys, all created 2026-10-04 to
  2026-10-07, so NVIDIA rotates its signing keys within days and drops old ones. No key set was archived in
  September, so no archived NVIDIA attestation from any run can be re-verified.
- **Run 2** (both cases) and **run 1** (all cases) reject under the current verifier on `measurement_violation`
  (the provider's agents reading files mid-write under the old administrator-read rule); run 1 also on the
  agent configuration file. This is the expected consequence of the violation fix and matches the binding-fix
  README.

## Consequence for future runs

Archive NVIDIA's key set (with its `x5c` chains) and MAA's key set at verification time, beside each bundle.
Each of the 76 keys in `nvidia-nras-jwks-2026-10-07.json` carries an `x5c` of two certificates: one for the key
itself, valid for 48 hours, and "NVIDIA Attestation Service GPU Intermediate 004" (RSA 2048, valid 2025-12-08 to
2029-12-08, issued by "NVIDIA Attestation Service CA 001", which the set does not include). All 76 key
certificates hold their key and verify under the intermediate (checked 2026-10-10). So an archived key can be
checked against NVIDIA's certificate authority rather than taken on the archiver's word, by a verifier that holds
that authority's certificate and accepts a key certificate that has since expired; `verify_completeness.py`
fetches NVIDIA's current set and checks neither an archived set nor the chain. The tokens themselves carry no
chain (their headers are `alg` and `kid`).
