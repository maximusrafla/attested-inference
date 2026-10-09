#!/usr/bin/env python3
"""Verify the raw SEV-SNP report in a bundle against AMD's certificate chain, without Microsoft's
attestation service (MAA).

Why this file exists: verify_completeness.py trusts MAA's appraisal of the SNP report. MAA is a
Microsoft service, so a reader can fairly ask what ties the vTPM key that signed the quote to AMD
hardware if MAA is taken out of the chain. This script answers that from the raw evidence alone:

    ARK (AMD root, pinned)  signs  ASK (SEV-Genoa)  signs  VCEK (this chip, this TCB)
      VCEK  signs  the SNP report
      the report's REPORT_DATA[0:32]  =  sha256 of the HCL runtime-claims JSON
      that JSON's HCLAkPub            =  the key that signed the TPM quote

What it does NOT establish: that the paravisor whose launch MEASUREMENT the report carries is a good
one. The signature proves a genuine SEV-SNP guest launched with that measurement. Whether that
measurement is the paravisor Microsoft ships needs a reference value, which this script can compare
against (--reference-measurement) but does not supply. It also gives no freshness: the HCL report
carries no challenge (its runtime claims' user-data was all zeros in every bundle, and the report is re-signed
within a boot without changing what it attests); freshness comes from the quote, which this key signs.

Kept separate from verify_completeness.py on purpose, so the 24 checks there stay the 24 checks the
archived evidence was verified with.

    verify_snp_report.py --hcl-report hcl-report.bin --ak-pub ak.pub.pem \\
        --cert-chain genoa-cert_chain.pem --vcek vcek.der [--maa-token maa-token.jwt] \\
        [--reference-measurement HEX]

Layouts: SEV-SNP firmware ABI specification (AMD 56860), ATTESTATION_REPORT and TCB_VERSION; VCEK
certificate extensions from AMD's VCEK specification (OIDs 1.3.6.1.4.1.3704.1.*). The HCL report is
the blob Azure keeps at vTPM NV index 0x01400001: a 32-byte header, the 1,184-byte SNP report, then a
20-byte runtime-data header and the runtime-claims JSON.

No em dashes in output text.
"""

import argparse
import base64
import hashlib
import json
import struct
import sys
import warnings

from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa, utils

# AMD's Genoa root key (ARK-Genoa), pinned as sha256 over its SubjectPublicKeyInfo (DER). Obtained
# 2026-10-07 from AMD's key distribution service (kdsintf.amd.com/vcek/v1/Genoa/cert_chain) and
# cross-checked the same day against AMD's separate download (download.amd.com/developer/eula/sev/
# ask_ark_genoa.cert, AMD's binary format): the ARK and ASK moduli are identical in both. ARK-Milan was
# pinned the same way on 2026-10-07 (kdsintf.amd.com/vcek/v1/Milan/cert_chain against
# download.amd.com/developer/eula/sev/ask_ark_milan.cert) in case the CPU-only Standard_DC2as_v5 run landed on
# a Milan host; it landed on Genoa, and all of its reports verified against ARK-Genoa.
PINNED_ARK_SPKI_SHA256 = {
    "Genoa": "429a69c9422aa258ee4d8db5fcda9c6470ef15f8cd5a9cebd6cbc7d90b863831",
    "Milan": "9f056bee44377e29308cb5ffa895bdfb62d18881fa6bed8d6f075b0204089cb9",
}

HCL_HEADER = 32
SNP_REPORT = 1184
SIGNED_LEN = 0x2A0
OID_PRODUCT = "1.3.6.1.4.1.3704.1.2"
OID_HWID = "1.3.6.1.4.1.3704.1.4"
OID_TCB = {"bootloader": "1.3.6.1.4.1.3704.1.3.1", "tee": "1.3.6.1.4.1.3704.1.3.2",
           "snp": "1.3.6.1.4.1.3704.1.3.3", "microcode": "1.3.6.1.4.1.3704.1.3.8"}

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
    return bool(ok)


def parse_hcl(blob):
    if len(blob) < HCL_HEADER + SNP_REPORT + 20:
        raise ValueError(f"HCL report too short: {len(blob)} bytes")
    hdr = blob[:HCL_HEADER]
    rep = blob[HCL_HEADER:HCL_HEADER + SNP_REPORT]
    rt = blob[HCL_HEADER + SNP_REPORT:]
    data_size, _version, _report_type, _hash_type, claim_size = struct.unpack_from("<IIIII", rt, 0)
    claims = rt[20:20 + claim_size]
    return hdr, rep, claims


def parse_report(r):
    u32 = lambda o: struct.unpack_from("<I", r, o)[0]
    u64 = lambda o: struct.unpack_from("<Q", r, o)[0]
    tcb = lambda o: {"bootloader": r[o], "tee": r[o + 1], "snp": r[o + 6], "microcode": r[o + 7]}
    return {
        "version": u32(0x00), "guest_svn": u32(0x04), "policy": u64(0x08), "vmpl": u32(0x30),
        "signature_algo": u32(0x34), "flags": u32(0x48),
        "report_data": r[0x50:0x90], "measurement": r[0x90:0xC0], "host_data": r[0xC0:0xE0],
        "reported_tcb": tcb(0x180), "chip_id": r[0x1A0:0x1E0],
        "sig_r": int.from_bytes(r[0x2A0:0x2A0 + 72], "little"),
        "sig_s": int.from_bytes(r[0x2E8:0x2E8 + 72], "little"),
    }


def spki_sha256(cert):
    der = cert.public_key().public_bytes(serialization.Encoding.DER,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()


def pss_verify(issuer, cert):
    """AMD signs ARK, ASK and VCEK certificates with RSASSA-PSS, SHA-384, salt length 48."""
    try:
        issuer.public_key().verify(cert.signature, cert.tbs_certificate_bytes,
                                   padding.PSS(mgf=padding.MGF1(hashes.SHA384()), salt_length=48),
                                   hashes.SHA384())
        return True, ""
    except InvalidSignature:
        return False, "signature does not verify"


def ext_der_int(cert, oid):
    """The TCB extensions are DER INTEGERs inside an UnrecognizedExtension."""
    raw = cert.extensions.get_extension_for_oid(x509.ObjectIdentifier(oid)).value.value
    if raw[0] != 0x02:
        raise ValueError(f"extension {oid} is not an INTEGER")
    return int.from_bytes(raw[2:2 + raw[1]], "big")


def ext_raw(cert, oid):
    return cert.extensions.get_extension_for_oid(x509.ObjectIdentifier(oid)).value.value


def jwk_rsa_numbers(jwk):
    b = lambda s: int.from_bytes(base64.urlsafe_b64decode(s + "=" * (-len(s) % 4)), "big")
    return b(jwk["n"]), b(jwk["e"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hcl-report", required=True)
    ap.add_argument("--ak-pub", required=True, help="the key that signed the TPM quote (ak.pub.pem)")
    ap.add_argument("--cert-chain", required=True, help="AMD cert_chain PEM (ASK then ARK)")
    ap.add_argument("--vcek", required=True, help="VCEK certificate (DER) for this chip and TCB")
    ap.add_argument("--product", default="Genoa")
    ap.add_argument("--maa-token", help="optional: cross-check MAA's claims against the raw report")
    ap.add_argument("--reference-measurement", help="optional: expected launch measurement (hex)")
    args = ap.parse_args()

    blob = open(args.hcl_report, "rb").read()
    hdr, rep, claims_bytes = parse_hcl(blob)
    r = parse_report(rep)

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # AMD's ARK carries a serial number cryptography warns about
        chain = x509.load_pem_x509_certificates(open(args.cert_chain, "rb").read())
        vcek = x509.load_der_x509_certificate(open(args.vcek, "rb").read())
    cn = lambda c: c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
    ark = next(c for c in chain if cn(c).startswith("ARK-"))
    ask = next(c for c in chain if not cn(c).startswith("ARK-"))

    check("HCL header is an SEV-SNP hardware report", hdr[:4] == b"HCLA" and
          struct.unpack_from("<I", hdr, 8)[0] > 0 and struct.unpack_from("<I", hdr, 12)[0] == 2,
          f"magic {hdr[:4]!r}, report type {struct.unpack_from('<I', hdr, 12)[0]}")
    check("SNP report version 2 or later, signed with ECDSA P-384", r["version"] >= 2 and
          r["signature_algo"] == 1, f"version {r['version']}, algorithm {r['signature_algo']}")

    pin = PINNED_ARK_SPKI_SHA256.get(args.product)
    check(f"ARK is AMD's pinned {args.product} root key", spki_sha256(ark) == pin,
          f"{cn(ark)}, spki sha256 {spki_sha256(ark)[:16]}...")
    check("ARK is self-signed", *pss_verify(ark, ark))
    check("ASK is signed by the ARK", *pss_verify(ark, ask))
    check("VCEK is signed by the ASK", *pss_verify(ask, vcek))
    check("VCEK names the expected product",
          ext_raw(vcek, OID_PRODUCT)[2:].decode(errors="replace").startswith(args.product),
          ext_raw(vcek, OID_PRODUCT)[2:].decode(errors="replace"))
    check("VCEK is for this chip (hwID equals the report's CHIP_ID)",
          ext_raw(vcek, OID_HWID) == r["chip_id"], r["chip_id"].hex()[:16] + "...")
    vt = {k: ext_der_int(vcek, o) for k, o in OID_TCB.items()}
    check("VCEK is for the report's REPORTED_TCB", vt == r["reported_tcb"],
          f"vcek {vt} report {r['reported_tcb']}")
    check("report was signed with the VCEK (SIGNING_KEY = 0)", (r["flags"] >> 2) & 0x7 == 0,
          f"flags {r['flags']:#x}")

    try:
        vcek.public_key().verify(utils.encode_dss_signature(r["sig_r"], r["sig_s"]),
                                 rep[:SIGNED_LEN], ec.ECDSA(hashes.SHA384()))
        ok, why = True, ""
    except InvalidSignature:
        ok, why = False, "signature does not verify"
    check("SNP report signature verifies under the VCEK", ok, why)

    pol = r["policy"]
    check("guest policy: debugging disallowed", not (pol >> 19) & 1, f"policy {pol:#x}")
    check("guest policy: migration agent disallowed", not (pol >> 18) & 1, f"policy {pol:#x}")

    want = hashlib.sha256(claims_bytes).digest()
    check("REPORT_DATA commits to the HCL runtime claims (sha256, then zeros)",
          r["report_data"][:32] == want and r["report_data"][32:] == bytes(32),
          want.hex()[:16] + "...")
    try:
        claims = json.loads(claims_bytes)
    except ValueError:
        claims = {}
    ak_jwk = next((k for k in claims.get("keys", []) if k.get("kid") == "HCLAkPub"), None)
    quote_ak = serialization.load_pem_public_key(open(args.ak_pub, "rb").read())
    same = (ak_jwk is not None and isinstance(quote_ak, rsa.RSAPublicKey) and
            jwk_rsa_numbers(ak_jwk) == (quote_ak.public_numbers().n, quote_ak.public_numbers().e))
    check("HCLAkPub in the hardware-signed claims is the key that signed the quote", same)

    if args.reference_measurement:
        check("launch measurement equals the reference value",
              r["measurement"].hex() == args.reference_measurement.lower().strip())

    if args.maa_token:
        p = open(args.maa_token).read().strip().split(".")[1]
        tee = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p) % 4))).get("x-ms-isolation-tee", {})
        check("MAA's token describes this same report (measurement, report data, chip)",
              tee.get("x-ms-sevsnpvm-launchmeasurement") == r["measurement"].hex() and
              tee.get("x-ms-sevsnpvm-reportdata") == r["report_data"].hex() and
              tee.get("x-ms-sevsnpvm-chipid") == r["chip_id"].hex())

    print()
    print(f"launch measurement (recorded, not matched to a published reference unless given): "
          f"{r['measurement'].hex()}")
    print(f"VMPL {r['vmpl']}, guest SVN {r['guest_svn']}, reported TCB {r['reported_tcb']}, "
          f"VCEK issued {vcek.not_valid_before_utc:%Y-%m-%d}")
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} checks passed")
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
