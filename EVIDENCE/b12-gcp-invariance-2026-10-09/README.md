# On Google's confidential VMs, IMA moves only the vTPM (2026-10-09)

One run on Google Cloud: an N2D SEV-SNP VM and a C3 TDX VM, each on Google's Ubuntu 24.04 image
(`ubuntu-2404-noble-amd64-v20260918`, kernel `7.0.0-1011-gcp`). The question was narrow: on this image and kernel,
when IMA measures an executable, which registers move? The vTPM's PCR 10, or also the registers the processor
reports (the TDX RTMRs, the SEV-SNP attestation report)? And who certifies the vTPM's attestation key? The
evidence was not ported to Google, and nothing here is verified by `verify_completeness.py`.

## What was run

`b12-guest.sh` ran once at boot as the startup script and wrote everything to the serial console (no SSH).
It loaded the same IMA policy as our Azure runs (as text, after boot), copied `/usr/bin/true` with a unique
trailer to `/root/b12/unapproved-b12` (a digest not among the reference values), ran it, and snapshotted PCR 10 and the
processor-reported state four times: at boot, after the policy load, just before the exec and just after it.
The processor-reported state is the TDREPORT on TDX (from `/dev/tdx_guest`, with fixed report data) and the full
signed SNP report on SEV-SNP (through configfs-tsm, with fixed report data). Machines: `c3-standard-4`
(us-central1-a) and `n2d-standard-2`, AMD Milan (us-central1-b). Both were deleted the same morning, with the
project, after the run.

## Results

| | TDX (`tdx/`) | SEV-SNP (`snp/`) |
|---|---|---|
| The unapproved binary's IMA entry | Present, PCR 10, `sha256:31bd4b7a...` | Present, PCR 10, `sha256:b9f43e61...` |
| PCR 10 across the exec | Moved (`7aecaab4...` to `bb75856e...`) | Moved (`6b79b424...` to `995bb456...`) |
| The log replayed over SHA-256 | Equals the final PCR 10 (95 entries) | Equals the final PCR 10 (88 entries) |
| Processor-reported state, four snapshots | RTMR0 to RTMR3 unchanged; the whole 1,024-byte TDREPORT byte-identical | The signed body (bytes 0x000 to 0x29F) byte-identical; the report has no register software can extend |
| Processor signature checked | No (a TDREPORT is MAC'd for the local quoting enclave, not signed) | Yes: AMD's pinned Milan root, SEV-Milan, this chip's VCEK from AMD's KDS (TCB 4/0/29/222), all four reports verify (`snp/snp-check-output.txt`) |
| Who certifies the vTPM's attestation key | Google: `EK/AK CA Root` to `EK/AK CA Intermediate` (Google LLC, Google Cloud) to a certificate naming the VM's instance ID and project; RSA and ECC AK certificates at NV `0x01c10000` and `0x01c10002`, EK certificates at `0x01c00002` and `0x01c0000a`, all from the same intermediate | Same |

The chain was walked through each certificate's issuer link and every signature checks
(`ak-chain/ak-chain-output.txt`); the host-side view (`gcloud compute instances get-shielded-identity`) gives the
same issuer (`*/shielded-identity.json`).

## What this shows, and what it does not

- **Shown, on this image and kernel:** an IMA event extends only the vTPM's PCR 10. The kernel exposes the TDX
  RTMRs (`/sys/devices/virtual/misc/tdx_guest/measurements/`), but IMA did not extend them, and the IMA events left
  the SNP report's signed body unchanged (it has no register a guest can extend after launch). The vTPM's keys are certified by Google, not by AMD or Intel, and its
  certificate names a Compute Engine instance, not a processor.
- **Not shown:** where Google's vTPM runs. That stays a citation of Google's documentation. Unlike Azure's (a
  paravisor inside the SNP-attested boundary, whose key the platform token binds), nothing in this evidence ties
  the vTPM's key to the processor's report: the SNP report's REPORT_DATA was ours, and no field of either
  hardware report names the vTPM.
- **Consequence for evidence on Google:** the file-level record (PCR 10) is vouched for by Google's vTPM and
  Google's certificate authority, not by the processor. A regulator who trusts the provider gets the same
  file-level guarantee; one who does not would need IMA anchored in a register the processor reports.

## Files

`b12-guest.sh` (the guest script), `analyze.py` (extracts the blobs from a serial capture and checks the
invariance; run as `python analyze.py tdx/serial-console.txt tdx ../../gpu`), `snp_check.py` (the SNP report against
AMD's chain; imports `../../gpu/verify_snp_report.py`), `akchain.py` (walks the AK certificate chain). Per
machine: `serial-console.txt` (the raw capture), `guest-log.txt` (the guest's own lines), `analysis.txt`, the
four reports, `ima.bin`, the four NV certificates and `shielded-identity.json`; `snp/vcek-milan.der` is the VCEK
fetched from AMD. The blobs come from the kernel-console copy of each serial line; the journal copy of the same
lines dropped some lines of the SNP reports (956 or 1,070 of 1,184 bytes came through), so `analyze.py` reads the
console copy and checks every length.
