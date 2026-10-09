import sys, hashlib, warnings
from cryptography import x509
from cryptography.hazmat.primitives import serialization
for f, pin in ((sys.argv[1], "429a69c9422aa258ee4d8db5fcda9c6470ef15f8cd5a9cebd6cbc7d90b863831"), (sys.argv[2], "9f056bee44377e29308cb5ffa895bdfb62d18881fa6bed8d6f075b0204089cb9")):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        cs = x509.load_pem_x509_certificates(open(f, "rb").read())
    for c in cs:
        n = c.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)[0].value
        h = hashlib.sha256(c.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
        print(f.rsplit("/",1)[-1], n, h, "PIN" if h == pin else "")
