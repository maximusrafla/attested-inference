"""B12: walk the vTPM AK certificate's issuer chain through its AIA links. Usage: akchain.py <ak.der> <out-dir>"""
import os
import sys
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID


def aia(c):
    try:
        ext = c.extensions.get_extension_for_oid(ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
    except x509.ExtensionNotFound:
        return None
    for d in ext:
        if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS:
            return d.access_location.value
    return None


def signed_by(child, parent):
    k = parent.public_key()
    try:
        if isinstance(k, rsa.RSAPublicKey):
            k.verify(child.signature, child.tbs_certificate_bytes, padding.PKCS1v15(), child.signature_hash_algorithm)
        else:
            k.verify(child.signature, child.tbs_certificate_bytes, ec.ECDSA(child.signature_hash_algorithm))
        return True
    except Exception:  # noqa: BLE001
        return False


c = x509.load_der_x509_certificate(open(sys.argv[1], "rb").read())
out = sys.argv[2]
os.makedirs(out, exist_ok=True)
for depth in range(4):
    print(f"[{depth}] subject {c.subject.rfc4514_string()}")
    print(f"    issuer  {c.issuer.rfc4514_string()}")
    if c.subject == c.issuer:
        print("    self-signed:", signed_by(c, c))
        break
    url = aia(c)
    print("    AIA caIssuers:", url)
    if not url:
        break
    data = urllib.request.urlopen(url, timeout=60).read()
    try:
        p = x509.load_der_x509_certificate(data)
    except ValueError:
        p = x509.load_pem_x509_certificate(data)
    open(os.path.join(out, f"issuer-{depth + 1}.der"), "wb").write(data)
    print("    signed by fetched issuer:", signed_by(c, p))
    c = p
