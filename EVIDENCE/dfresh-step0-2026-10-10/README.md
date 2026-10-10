# Step 0 of the fresh-challenge run: an archived receipt checked against challenges it did not answer

2026-10-10, off the machine, no VM, no spend. Windows, the current `gpu/verify_completeness.py`, run 3's archived
H100 `accept` bundle (`EVIDENCE/binding-fix-2026-09-14/h100-run3/accept/`) judged against run 3's own approved sets
(`h100-run3/approved/`), with `--allow-expired-tokens --expect accept`. Run at `run-utc.txt`.

| file | challenge passed as `--challenge` | result |
|---|---|---|
| `replay-run3-own-challenge.txt` | the bundle's own (`accept/challenge.txt`) | 20/21; the one failure is NVIDIA's token signature, whose key NVIDIA no longer publishes |
| `replay-run3-new-challenge.txt` | a new random value (`new-challenge.txt`) | 19/21; check 1 fails ("the quote answers the regulator's challenge"), plus the same NVIDIA failure |
| `replay-run3-accept-as-undeclared-exec.txt` | the challenge of run 3's `undeclared-exec` case | 19/21; check 1 fails, plus the same NVIDIA failure |

The third row is the replay the paper describes: an old clean receipt offered as the answer to the challenge of a
window that held an undeclared program. It does not pass. Every check other than check 1 and the NVIDIA signature
passes in all three, so check 1 is the only thing that separates a replay from the original. Exit status is 1 in all
three (the NVIDIA failure alone makes the first one fail).

Two things to read correctly:

- Check 1 combines the challenge comparison with the PCR selection and bank checks, and its printed detail always
  shows the PCR selection, so on a challenge mismatch the line reads "(PCRs selected [0, ..., 10], required 0 to 10)"
  although the selection is correct. The cause is the challenge: the same bundle passes check 1 with its own
  challenge.
- The summary block ("what the regulator established for itself") is printed whatever the checks say; the outcome
  is the check count and the exit status.

This shows only that the verifier refuses a receipt for a challenge it did not answer. That a receipt can answer a
challenge the verifier issued from off the machine needs the VM run.
