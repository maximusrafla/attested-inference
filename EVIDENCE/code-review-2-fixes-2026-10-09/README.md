# The change after the second code review (2026-10-09)

A second adversarial review of the verifier, after the changes in `../code-review-fixes-2026-10-09/`, found no
bundle the verifier accepts in violation of a property the paper claims. It found one new defect, which this
folder fixes and tests.

## The defect

`check_gpu` in `gpu/verify_completeness.py` looks for NVIDIA tokens anywhere in `nras-token.json` by recursing
into every list, object and JSON-looking string. The operator writes that file. A file holding a JSON string of
2,000 nested brackets, or itself nested 5,000 deep, made the verifier stop with an uncaught `RecursionError`
instead of failing a check. A crash gives no verdict, so it could never pass a bundle, but it is the same kind of
defect as the elliptic-curve key that crashed check 8 before the first review.

## The change

- **The search is bounded at 32 levels of nesting**, and a token file that cannot be parsed or is nested deeper
  fails check 17 ("bundle contains an NVIDIA-issued GPU attestation") with the reason, instead of crashing.
  Genuine NRAS token files are a few levels deep.
- **The module docstring now numbers the 24 checks in the order they run and print**, which is the order the
  paper's Appendix B uses. Before, its items 3 and 4 and everything after were in a different order.

The verifier grew from 436 to 460 lines. The version before this change had SHA-256
`2ee0b96ca7dd474863c918739a17abaafe1f751842617c239f6c6908d8a1179b`; it is the version that produced
`../code-review-fixes-2026-10-09/reverify-after/`.

## Tests

`test_b3.py` builds four copies of run 3's accept bundle that differ only in `nras-token.json` and runs a given
verifier on each (`python EVIDENCE/code-review-2-fixes-2026-10-09/test_b3.py <verifier> <out>`, from the repository root):

| Case | Before (`b3-before.txt`) | After (`b3-after.txt`) |
|---|---|---|
| A JSON string of 2,000 nested brackets (the reviewer's) | `RecursionError` traceback | `[FAIL]` check 17, 19/20 |
| The file nested 5,000 deep | `RecursionError` traceback | `[FAIL]` check 17, 19/20 |
| An object nested 40 deep, no token | `[FAIL]` check 17, 19/20 | `[FAIL]` check 17 with the nesting reason, 19/20 |
| The bundle's own token file | 20/21 (check 18 fails because NVIDIA rotated its keys) | Identical |

## Re-verification

`reverify-after/` is `../code-review-fixes-2026-10-09/reverify_all.py` run with the changed verifier over the
same 46 bundles and the rebuilt PCR 11 case (48 runs). **Every file, `SUMMARY.txt` included, is byte-identical to
`../code-review-fixes-2026-10-09/reverify-after/`**: no verdict and no check line changed.
