"""B12: check Google's raw SEV-SNP reports against AMD's chain (ARK pinned, ASK, VCEK from KDS).
Usage: python -P snp_check.py <poc/gpu> <cert_chain.pem> <vcek-out.der> <report> [<report> ...]
Fetches the VCEK for the first report's chip ID and reported TCB from kdsintf.amd.com if <vcek-out.der> is absent."""
import os
import sys
import urllib.request

sys.path.insert(0, sys.argv[1])
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, utils  # noqa: E402
from verify_snp_report import (PINNED_ARK_SPKI_SHA256, SIGNED_LEN, OID_TCB, check, ext_der_int,  # noqa: E402
                               parse_report, pss_verify, spki_sha256)

chain_pem, vcek_path, reports = sys.argv[2], sys.argv[3], sys.argv[4:]
certs = x509.load_pem_x509_certificates(open(chain_pem, "rb").read())
ask, ark = certs[0], certs[1]
reps = [open(p, "rb").read() for p in reports]
r0 = parse_report(reps[0])
tcb = r0["reported_tcb"]
if not os.path.exists(vcek_path):
    url = (f"https://kdsintf.amd.com/vcek/v1/Milan/{r0['chip_id'].hex()}?blSPL={tcb['bootloader']}"
           f"&teeSPL={tcb['tee']}&snpSPL={tcb['snp']}&ucodeSPL={tcb['microcode']}")
    print("fetching", url[:60] + "...")
    open(vcek_path, "wb").write(urllib.request.urlopen(url, timeout=60).read())
vcek = x509.load_der_x509_certificate(open(vcek_path, "rb").read())

print("report version", r0["version"], "vmpl", r0["vmpl"], "signature_algo", r0["signature_algo"],
      "policy", hex(r0["policy"]), "reported TCB", tcb)
print("chip_id", r0["chip_id"].hex()[:32] + "...", "(all zero = masked)" if not any(r0["chip_id"]) else "")
check("ARK is AMD's Milan root key (pinned)", spki_sha256(ark) == PINNED_ARK_SPKI_SHA256["Milan"])
check("ARK signs ASK", pss_verify(ark, ask)[0], ask.subject.rfc4514_string())
check("ASK signs VCEK", pss_verify(ask, vcek)[0], vcek.subject.rfc4514_string())
check("VCEK TCB equals the report's reported TCB",
      all(ext_der_int(vcek, OID_TCB[k]) == tcb[k] for k in OID_TCB))
for p, rep in zip(reports, reps):
    r = parse_report(rep)
    sig = utils.encode_dss_signature(r["sig_r"], r["sig_s"])
    try:
        vcek.public_key().verify(sig, rep[:SIGNED_LEN], ec.ECDSA(hashes.SHA384()))
        ok = True
    except Exception as e:  # noqa: BLE001
        ok = False
    check(f"VCEK signs {os.path.basename(p)}", ok)
print("signed bodies identical across reports:", len({rep[:SIGNED_LEN] for rep in reps}) == 1)
