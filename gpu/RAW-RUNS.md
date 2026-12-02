# Raw run folders

These folders hold raw output from the earlier GPU sessions. Later READMEs and scripts read them directly, so
they stay where they are.

- `gpuout/`, `gpuout2/`, `gpuout3/`: H100 sessions. Attestation tokens, Tier 1 bundles, the in-enclave
  reviewer matrix, contention-test runs and the measurement-policy cost runs.
- `devout/`, `devout2/`: runs on a cheaper confidential VM without a GPU, used to develop the harness.

Bundles in these folders were made before the September fixes, so the current verifier rejects them. The
current results are in `../EVIDENCE/binding-fix-2026-09-14/`. `occupancy_stats.py` recomputes every
contention-test figure from these folders and `../EVIDENCE/`.
