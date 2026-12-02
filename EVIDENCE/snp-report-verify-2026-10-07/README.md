# The raw SEV-SNP report, verified against AMD's chain without MAA (2026-10-07)

`gpu/verify_completeness.py` trusts Microsoft's attestation service (MAA) to appraise the SEV-SNP report.
`gpu/verify_snp_report.py` (new, separate, so the 24 checks stay the 24) checks the raw report that every H100
bundle archived beside its tokens (`hcl-report.bin`, read from vTPM NV index `0x01400001`) directly against AMD,
off-box, no rental.

## The chain it checks

AMD's Genoa root key (ARK, pinned by key hash) signs the ASK, which signs this chip's VCEK, which signs the SNP
report. The report's `REPORT_DATA` is sha256 of the runtime-claims JSON Azure's paravisor appends, followed by
zeros. That JSON's `HCLAkPub` must equal the key that signed the TPM quote. Plus: the VCEK's chip ID and TCB
extensions equal the report's, the report says it was signed by the VCEK, debugging and the migration agent are
disallowed in the guest policy, and (optionally) MAA's token describes the same report.

## Results

- **All 14 bundles** (`binding-fix-2026-09-14/h100-run{1,2,3}/*/`): **16/16** each (`positive/`). Two chips:
  `ac666db2...` (runs 1 and 2) and `ffff67d7...` (run 3), both Genoa, both reported TCB bootloader 10, TEE 0,
  SNP 27, microcode 88; report version 5; VMPL 0; policy `0x3001f`.
- **Negative tests** (`negative/`), each rejecting for the stated reason:
  1. one bit flipped in the signed report (the measurement): the report signature fails;
  2. one byte changed in the runtime claims: `REPORT_DATA` no longer matches, and `HCLAkPub` cannot be read;
  3. run 1's attestation key against run 3's report: the `HCLAkPub` binding fails;
  4. the other chip's VCEK: the chip-ID check and the signature fail;
  5. the debug bit set in the signed policy field: the signature fails and the policy check fails.
- **The launch measurement is the same in all 14 reports**, across two rented machines and three boots:
  `aa7c9da55c1386e5b1653b125978beda7b3f95a85aeb0f9ddbbdb783ce056a28c9d021da239c34a58c3a657654270eef`.

## What this establishes, and what it does not

It ties the vTPM key that signed every quote to a genuine AMD SEV-SNP guest on a named chip at a named TCB,
using AMD's keys and no Microsoft service. It does **not** establish that the paravisor which produced that launch
measurement is a good one: that needs a reference value. Microsoft's confidential-VM FAQ and its guest-attestation
design document publish none for the IaaS paravisor, and searching on 2026-10-07 found reference documents only
for the confidential-containers utility VM. So the measurement is recorded and shown to be the same in every
session, not matched to a published reference, and trust in Microsoft's paravisor remains. It also adds no
freshness here: the runtime claims can carry guest-supplied data (`user-data`), but in every bundle that field
was all zeros, so no report carries a challenge. Freshness comes from the quote. The report is re-signed during a
boot (in run 3, six reports share one body under three different signatures), which does not change its content.

## Certificates (`certs/`), fetched 2026-10-07 09:07 UTC

- `genoa-cert_chain.pem`: ASK (SEV-Genoa) and ARK (ARK-Genoa) from `https://kdsintf.amd.com/vcek/v1/Genoa/cert_chain`.
- `ask_ark_genoa-download.amd.com.cert`: the same pair in AMD's binary format from
  `https://download.amd.com/developer/eula/sev/ask_ark_genoa.cert`. Both RSA-4096 moduli are byte-identical
  (little-endian in this file) to the KDS chain, which is the basis for the pinned ARK key hash
  `429a69c9422aa258ee4d8db5fcda9c6470ef15f8cd5a9cebd6cbc7d90b863831`.
- `vcek-chip-ac666db2.der`, `vcek-chip-ffff67d7.der`: from
  `https://kdsintf.amd.com/vcek/v1/Genoa/<chip id>?blSPL=10&teeSPL=0&snpSPL=27&ucodeSPL=88`. KDS issues the VCEK
  certificate on request (validity starts the day before the fetch), so these are newer than the September runs
  but certify the same chip and the same TCB, which is what the report signature depends on.

## Reproduce

```bash
python gpu/verify_snp_report.py --hcl-report <bundle>/hcl-report.bin --ak-pub <bundle>/ak.pub.pem \
    --cert-chain EVIDENCE/snp-report-verify-2026-10-07/certs/genoa-cert_chain.pem \
    --vcek EVIDENCE/snp-report-verify-2026-10-07/certs/vcek-chip-<first 8 hex of chip id>.der \
    --maa-token <bundle>/maa-token.jwt
```

Windows, Python 3.13.7, cryptography 46.0.5. No network needed once the certificates are present.
