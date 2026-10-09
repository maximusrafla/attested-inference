"""Compare the pinned ARK SPKI hashes with AMD's KDS as fetched today. usage: python -I check_ark.py <kds dir> <retained chain>"""
import hashlib
import sys
import warnings
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

PINNED = {"Genoa": "429a69c9422aa258ee4d8db5fcda9c6470ef15f8cd5a9cebd6cbc7d90b863831",
          "Milan": "9f056bee44377e29308cb5ffa895bdfb62d18881fa6bed8d6f075b0204089cb9"}
d, retained = sys.argv[1], sys.argv[2]


def load(path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return x509.load_pem_x509_certificates(open(path, "rb").read())


def spki(c):
    return hashlib.sha256(c.public_key().public_bytes(serialization.Encoding.DER,
                                                      serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def cn(c):
    return c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value


def pss(issuer, data, sig, h):
    try:
        issuer.public_key().verify(sig, data, padding.PSS(mgf=padding.MGF1(h), salt_length=48), h)
        return True
    except Exception as e:
        return f"FAIL {type(e).__name__}"


for prod in ("Genoa", "Milan"):
    for kind in ("vcek", "vlek"):
        chain = load(f"{d}/{kind}-{prod}-cert_chain.pem")
        ark = next(c for c in chain if cn(c).startswith("ARK-"))
        others = [c for c in chain if c is not ark]
        print(f"{kind}/{prod}: {[cn(c) for c in chain]}; ARK spki {spki(ark)}; equals pin: {spki(ark) == PINNED[prod]}; "
              f"self-signed: {pss(ark, ark.tbs_certificate_bytes, ark.signature, hashes.SHA384())}; "
              f"signs {cn(others[0])}: {pss(ark, others[0].tbs_certificate_bytes, others[0].signature, hashes.SHA384())}; "
              f"ARK valid {ark.not_valid_before_utc.date()} to {ark.not_valid_after_utc.date()}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        crl = x509.load_der_x509_crl(open(f"{d}/vcek-{prod}-crl.der", "rb").read())
    ark = next(c for c in load(f"{d}/vcek-{prod}-cert_chain.pem") if cn(c).startswith("ARK-"))
    print(f"crl/{prod}: issuer {crl.issuer.rfc4514_string()}; signed by pinned ARK: "
          f"{pss(ark, crl.tbs_certlist_bytes, crl.signature, hashes.SHA384())}; next update {crl.next_update_utc}")
ret = load(retained)
r_ark = next(c for c in ret if cn(c).startswith("ARK-"))
today = next(c for c in load(f"{d}/vcek-Genoa-cert_chain.pem") if cn(c).startswith("ARK-"))
print("retained Genoa chain ARK equals today's KDS ARK (whole certificate):",
      r_ark.public_bytes(serialization.Encoding.DER) == today.public_bytes(serialization.Encoding.DER))
