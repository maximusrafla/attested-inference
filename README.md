# Can confidential computing show a regulator what an AI company's servers ran?

Frontier AI companies publish safety commitments, such as which model they serve and which safety filters stay on.
California's SB 53, in force since January 2026, makes it a civil violation for a large developer not to follow its
own published safety framework. To check this today, a regulator has to take the company's word, or inspect through
the company's own systems.

Confidential computing is a hardware feature that keeps a virtual machine's memory encrypted, even from the cloud that
hosts it. The hardware can also sign a statement about what the machine is running, called an attestation, which the
company cannot forge. It has been proposed as a way for a regulator to check what a company ran. This project tests
how much of that holds up on real hardware when the company controls the machine.

## Quick check, no cloud needed

```
pip install pyjwt cryptography numpy scipy
python verify_evidence.py
```

This replays the verifiers on the committed evidence, offline, and prints each verdict. It exits nonzero if any
result differs from what this README and [DETAILS.md](DETAILS.md) state. It takes under a minute. The H100 cases
show 20 of 21 checks, not the 24 they passed on the day: NVIDIA has since retired the key that signed their GPU
attestations, so that check fails and the three GPU checks after it do not run. The verdicts are unchanged.

## What I built

A rented Azure confidential virtual machine (AMD SEV-SNP) with one NVIDIA H100 GPU in confidential-computing mode. The
Linux kernel's Integrity Measurement Architecture (IMA) records a hash of each program the machine loads. It also
records each file read by the service account, the account the model's server runs as. The machine's virtual TPM, a
security chip emulated in software, signs that record; the signed report is called a quote. Microsoft's attestation
service vouches for the virtual machine, and NVIDIA's attestation service vouches for the GPU. A verifier on a separate computer checks all of it
against a list of approved hashes and returns accept or reject. The "model server" in these tests is a small
stand-in program with a 64 KB weights file, built to exercise the measurement, not a production model. The regulator sees file names and hashes, never the
model weights, prompts or outputs.

The virtual TPM is Microsoft software running inside the protected machine, so the result rests on Microsoft as well
as on AMD and NVIDIA.

## What it caught

In one boot I ran six test cases, and the verifier gave the expected result in each. It accepted a clean run. It
rejected four planted violations: tampered model weights, a changed configuration file, a program not on the approved
list, and an unapproved Python module that the model's server imported. The record only grows within a boot, so each
later case also carried the earlier cases' violations. The sixth case accepted, and it is the first miss below.

## What it missed

- **Hidden GPU work.** One extra command-line argument to the approved program turned on hidden code that ran
  about 3.0 x 10^15 extra operations on the GPU, and the verifier still accepted. Program arguments are not recorded, and nothing in the
  evidence says how much work the GPU did.
- **Code that never becomes a file.** On a CPU-only confidential VM, I passed code straight to the approved Python
  interpreter without saving it as a file. The record was identical to a clean run's. This held whether the
  administrator or the service account ran it.
- **The recording rules themselves.** IMA's rules about what to record are loaded after boot, in a step that is not
  itself recorded. Under a changed rule set, an unapproved script ran and the verifier still accepted.
- **Which GPU did the work.** NVIDIA's attestation is linked to the virtual machine's evidence only by a shared
  random number (a nonce). So an attestation from a different GPU could be swapped in.
- **Where the approved list came from.** In these runs I collected the list of approved hashes on the machine being
  tested. A real regulator would need that list from a source the company does not control.
- **A timing test for hidden GPU work.** The verifier can time a short benchmark of its own on the GPU. Steady hidden
  work slowed that benchmark measurably, but I could not set a reliable detection threshold. Hidden work that paused
  whenever the benchmark ran was not detected at all. The timing also came from software on the company's own
  machine, so even this is a best case.

My first verifiers had six flaws that could let forged evidence through. Five are shown with a retained or rebuildable forgery
that the old verifier accepts and the current one rejects. Four of the six came from not following security
practice that was already documented. All six are listed in [DETAILS.md](DETAILS.md) as a
checklist for anyone building a verifier.

## What a regulator would need

For evidence like this to mean what it sounds like, a regulator would need:

- a locked-down machine image that gives the administrator no shell or interpreter;
- recording rules fixed at boot, recorded themselves, and out of the administrator's reach;
- program arguments and environment variables recorded, not just files;
- the GPU's identity tied to the virtual machine's attestation;
- approved hashes from a source the company does not control, and a fresh nonce from the regulator each time;
- separate evidence for how much compute ran and whether anything ran elsewhere, such as power measurements the
  company does not control.

These are all existing tools: IMA, Keylime (which checks an IMA record against a TPM quote), and the vendors'
attestation services. This repository tests what they show, and what they do not, when the company has administrator access to the
machine. Everything ran on rented machines that were deleted afterwards, and the verifier, the forged evidence and
the archived results are all here.

## Where to look

- [DETAILS.md](DETAILS.md): the full technical account, including the six verifier failures and the full
  repository layout.
- [gpu/README.md](gpu/README.md) for the GPU results, and [gpu/REPRODUCE.md](gpu/REPRODUCE.md) for one documented
  command per result.
- [EVIDENCE/](EVIDENCE/): the run log and every retained result. The best single file is
  [EVIDENCE/binding-fix-2026-09-14/README.md](EVIDENCE/binding-fix-2026-09-14/README.md).

## Reproducing

To rerun the experiments on new hardware, follow `gpu/REPRODUCE.md`. You need an Azure subscription with GPU
quota, the Azure CLI, an SSH key and two Python packages. Some results will differ. Exact GPU speed varies with
temperature, and the cloud's own background software varies by machine image. NVIDIA's attestation SDK left
support on 2026-09-15. NVIDIA also replaces its signing keys within days, so old GPU attestations stop verifying.
`gpu/verify_all.sh` now saves the keys at verification time (`EVIDENCE/reverify-2026-10-07/`).

## Credits

IMA comes from Sailer et al. (USENIX Security 2004). Keylime,
which began at MIT Lincoln Laboratory, does remote attestation of the IMA log. The build-attestation layer is built on
Kettle. Attestable Audits (arXiv 2506.23706) built a regulator-facing audit pipeline on confidential computing.

This work began during the 2026 IAPS AI Policy Fellowship (June to August 2026). Thanks to Mauricio Baker and Anjay Friedman for
mentorship, and to Tom Kimpson, Emlyn Graham and Coby Joseph for discussions.

## License

MIT. See `LICENSE`.
