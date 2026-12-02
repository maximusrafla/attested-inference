# Earlier verifiers, kept to reproduce the forgeries

Five earlier versions of `verify_completeness.py`, each with the library files it imports, copied unchanged from
the development history. They are here for one purpose: each forgery in
`../../EVIDENCE/binding-fix-2026-09-14/` and `../../EVIDENCE/v8-verifier-fixes-2026-10-07/` was accepted by one of them, and a reader should be able to watch that
happen. Do not use them to verify anything else. Their comments describe the design as it stood when they were
written, and where a comment disagrees with the current verifier or the paper, the current verifier and the paper
are right.

| Folder | Development commit | What it lacked | Forgery it accepts |
|---|---|---|---|
| `before-binding-fix/` | `1071576` (2026-09-14) | Any tie between the attestation key and the hardware. MAA and NVIDIA tokens were optional, so a quote signed by a software key passed. Weights and configuration were taken from the operator's claims file | `forged-undeclared-exec/`, 14/14 accept (`forged-vs-old-verifier.txt`) |
| `before-issuer-pin/` | `accc0ef` (2026-09-14) | An expected issuer for the platform token. It read the issuer out of the token and fetched keys from that address. It also matched violation entries (all-zero digest) against the reference values | `forged-issuer-nohardware/`, 17/17 accept; `forged-violation-rename/`, accept (19/20, the one failure is NVIDIA's rotated key) |
| `issuer-pattern/` | `d7e8052` (2026-09-14) | An allowlist. It checked the issuer against the pattern `*.<region>.attest.azure.net`, which any Azure customer can create a provider under | None run end to end; the pattern's acceptance of a customer-created name is shown offline in `forged-issuer-nohardware/issuer-check-regex-vs-allowlist.txt` |
| `before-v8-review/` | none; the released verifier before the fixes of 2026-10-07 | A rule that entries on registers other than PCR 10 cannot count: the verdict judged every entry in the replayed prefix, so an entry the quote does not cover could supply the declared weight digest. And a way to require the GPU checks: without an NVIDIA token they were skipped | `v8-verifier-fixes-2026-10-07/`: the PCR 11 case, own verdict accept; run 3's accept bundle with the token withheld, 18/18 |
| `before-code-review-2026-10-09/` | none; the verifier before the changes of 2026-10-09, with `verify_all.sh` | GPU checks required by default: they ran only with an NVIDIA token or `--gpu`. Also a reference covering all of PCRs 0 to 9, one PCR bank, one nonce form, `boot_aggregate` on PCR 10, a clean failure for an elliptic-curve key; and its `verify_all.sh` judged against the operator's reference values | Run 3's accept bundle with the token withheld and no flag, 18/18 (`../../EVIDENCE/code-review-fixes-2026-10-09/reverify-before/run3-accept-token-withheld-noflag.txt`, byte-identical to the review's own output and to the v8 folder's) |

The commit names are labels from the development repository, which is not published; the files themselves are
the record. `before-binding-fix/` needs only `lib_ima.py`; the others need all three libraries. `before-v8-review/` is the
current verifier with its two fixes reversed; its `verify_completeness.py` hash is the one recorded before the
fixes were made, and it reproduces both pre-fix outputs in `../../EVIDENCE/v8-verifier-fixes-2026-10-07/` byte for byte.

## Checked 2026-10-07

Run from these folders on Windows, Python 3.13.7, PyJWT 2.11.0, cryptography 46.0.5, each retained output was
reproduced byte for byte (line endings aside):

- `before-binding-fix/` on `forged-undeclared-exec/` with the July reference values
  (`../gpuout/collect/approved/`): `forged-vs-old-verifier.txt`.
- `before-issuer-pin/` on `forged-issuer-nohardware/`, with its key set served at `127.0.0.1:8731`:
  `verify-prepin-ACCEPT.txt`.
- `before-issuer-pin/` on `forged-violation-rename/`, forged and genuine logs: `verify-prefix-FORGED.txt` and
  `verify-prefix-original.txt`.
- The current verifier on `forged-issuer-nohardware/`: `verify-current-REJECT.txt`.

`issuer-pattern/` on `forged-issuer-nohardware/` rejects, 10/11, at the issuer check (`http://127.0.0.1:8731`
does not match its pattern).

## SHA-256

```
d6ab1ee6c1d6b5f155930cfffca3acc2eee94f37cafa44ff0e44986b9de48296  before-binding-fix/verify_completeness.py
63439261dc673793ae8a683faa04479df437759f6ef29ec61f7c9aa4832636c3  before-binding-fix/lib_ima.py
b265111307cdc96f4f7b462ea30bb6fdf9f98890ed88533b1aa9b3270a7066ba  before-issuer-pin/verify_completeness.py
63439261dc673793ae8a683faa04479df437759f6ef29ec61f7c9aa4832636c3  before-issuer-pin/lib_ima.py
d84de207bbd10ff6fe281a4369409b49e7e85ccc983cb22d4fe7c90266f3696a  before-issuer-pin/lib_tpm.py
6e368a48a88518c6a407960dd67981d60ff5ce41e644ba46b368650168b48125  before-issuer-pin/lib_verdict.py
954e2a3ed31984f0f735d0aeac7a85d8bf4e55f84a967bdbcbadad81d485e016  issuer-pattern/verify_completeness.py
63439261dc673793ae8a683faa04479df437759f6ef29ec61f7c9aa4832636c3  issuer-pattern/lib_ima.py
d84de207bbd10ff6fe281a4369409b49e7e85ccc983cb22d4fe7c90266f3696a  issuer-pattern/lib_tpm.py
2a98ddab2aebcc5cd6985acfc33a129db6b29899272a6b1486d6dd218c7c3184  issuer-pattern/lib_verdict.py
60c64d1053a98922b759b1d281177fad08a8d07ab5b186cd19b086dd4b1ab433  before-v8-review/verify_completeness.py
2a98ddab2aebcc5cd6985acfc33a129db6b29899272a6b1486d6dd218c7c3184  before-v8-review/lib_verdict.py
63439261dc673793ae8a683faa04479df437759f6ef29ec61f7c9aa4832636c3  before-v8-review/lib_ima.py
d84de207bbd10ff6fe281a4369409b49e7e85ccc983cb22d4fe7c90266f3696a  before-v8-review/lib_tpm.py
10e06a77eca16ba5952737b6568125a5c805851862fac8612de17393db6fbb14  before-code-review-2026-10-09/verify_completeness.py
d16be34a43448e18a4cabcd8291fdfdb1eb48e7536edf9689a87414c7aedef77  before-code-review-2026-10-09/lib_verdict.py
63439261dc673793ae8a683faa04479df437759f6ef29ec61f7c9aa4832636c3  before-code-review-2026-10-09/lib_ima.py
d84de207bbd10ff6fe281a4369409b49e7e85ccc983cb22d4fe7c90266f3696a  before-code-review-2026-10-09/lib_tpm.py
00e456c4886b16af6b590e1e2e21018030c03c15a38ee2813b470643532564d8  before-code-review-2026-10-09/verify_all.sh
```

## Reproduce the first forgery

From `EVIDENCE/binding-fix-2026-09-14`:

```
F=forged-undeclared-exec; A=../../gpu/gpuout/collect/approved
python ../../gpu/prior-verifiers/before-binding-fix/verify_completeness.py \
  --disclosure $F/disclosure.json --quote $F/quote.msg --signature $F/quote.sig --ak-pub $F/ak.pub.pem \
  --challenge "$(cat $F/challenge.txt)" --declaration $A/declaration.json --baseline $A/baseline.json \
  --ima-log $F/ima.bin
```

**Expect:** `14/14 checks passed`. The other two forgeries' commands are in their own folders' READMEs.
