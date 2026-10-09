"""B12 analysis: extract the guest's blobs from a serial-console capture, then check the invariance claim.
Usage: python -P analyze.py <serial.txt> <out-dir> <path-to-poc/gpu>"""
import base64
import hashlib
import os
import re
import sys

serial, outdir, gpu = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, gpu)
from lib_ima import parse_binary_log, replay  # noqa: E402
from cryptography import x509  # noqa: E402

os.makedirs(outdir, exist_ok=True)
# Each line reaches the serial port twice: the kernel console copy ("[  12.34] ...") and the journal copy
# (ISO timestamp). The journal copy dropped lines of the SNP reports (956 or 1070 of 1184 bytes came through),
# so use the console copy, which is complete; lengths are checked below.
lines = [l.split("startup-script: ", 1)[1].rstrip("\r\n")
         for l in open(serial, encoding="utf-8", errors="replace")
         if re.match(r"^\[\s*\d+\.\d+\]", l) and "startup-script: B12" in l]
blobs, cur, buf, text = {}, None, [], []
for l in lines:
    if l.startswith("B12 BEGIN "):
        cur, buf = l[10:], []
    elif l.startswith("B12 END "):
        blobs[cur] = base64.b64decode("".join(buf))
        cur = None
    elif cur is not None and l.startswith("B12 | "):
        buf.append(l[6:])
    else:
        text.append(l)
open(os.path.join(outdir, "guest-log.txt"), "w", encoding="utf-8", newline="\n").write("\n".join(text) + "\n")
for name, data in blobs.items():
    open(os.path.join(outdir, name), "wb").write(data)

def field(prefix):
    return [l for l in text if l.startswith(prefix)]

print(f"== {os.path.basename(serial)}: {len(blobs)} blobs ({', '.join(f'{k} {len(v)}B' for k, v in blobs.items())})")
for k, v in blobs.items():
    if k.startswith("nv-"):
        c = x509.load_der_x509_certificate(v)
        print(f"{k}: issuer {c.issuer.rfc4514_string()}; subject {c.subject.rfc4514_string()}")

# PCR 10 at each stage, and the replay of the final log against the final PCR 10.
pcrs = {l.split()[2]: l.split()[-1].lower().removeprefix("0x") for l in field("B12 pcr ")}
for k, v in pcrs.items():
    print(f"PCR10 {k}: {v}")
ents = parse_binary_log(blobs["ima.bin"])
final = pcrs["3-after-exec"]
rp = replay(ents)
print(f"log entries {len(ents)}; sha256 replay to PCR 10 {'MATCHES' if rp == final else 'DIFFERS'} the read value")
un = [l for l in text if "unapproved sha256" in l][0].split()[-1]
hit = [e for e in ents if e.file_digest_and_path()[0] and un in e.file_digest_and_path()[0]]
print(f"unapproved binary sha256 {un}: {len(hit)} log entry(ies), path {hit[0].file_digest_and_path()[1] if hit else None}")
print("PCR 10 moved at the exec:", pcrs["2-before-exec"] != pcrs["3-after-exec"])

# Hardware-reported state across the four snapshots.
tags = ["0-boot", "1-policy", "2-before-exec", "3-after-exec"]
if "tdreport-0-boot.bin" in blobs:
    reps = [blobs[f"tdreport-{t}.bin"] for t in tags]
    assert all(len(r) == 1024 for r in reps), [len(r) for r in reps]
    for i in range(4):
        vals = {r[512 + 208 + 48 * i: 512 + 256 + 48 * i].hex() for r in reps}
        print(f"TDX RTMR{i}: {'unchanged' if len(vals) == 1 else 'CHANGED'} across the four snapshots ({next(iter(vals))[:24]}...)")
    print("TDX TDINFO (MRTD, MRCONFIGID, MROWNER, MROWNERCONFIG, RTMRs) byte-identical:", len({r[512:1024] for r in reps}) == 1)
    print("TDX whole TDREPORT byte-identical:", len(set(reps)) == 1)
else:
    reps = [blobs[f"snpreport-{t}.bin"] for t in tags]
    assert all(len(r) == 1184 for r in reps), [len(r) for r in reps]
    print("SNP report body (0x000-0x29F, signed part) byte-identical across the four snapshots:", len({r[:0x2A0] for r in reps}) == 1)
    print("SNP MEASUREMENT", reps[0][0x90:0xC0].hex())
    print("SNP report has no runtime-extendable register; REPORT_DATA was fixed by us:", reps[0][0x50:0x90].rstrip(b"\0"))
print("sha256 of each blob:")
for k, v in sorted(blobs.items()):
    print(f"  {hashlib.sha256(v).hexdigest()}  {k}")
