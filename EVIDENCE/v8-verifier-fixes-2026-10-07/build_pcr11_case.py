"""Build the PCR-11 case off the box from run 3's genuine accept bundle.

    python build_pcr11_case.py <out-dir>

Copies ../binding-fix-2026-09-14/h100-run3/accept and its approved/ folder into <out-dir>, changes the
declaration's weight digest to one that never appears in the log, and inserts one log entry tagged PCR 11
that names that digest at the weights path, just before the last entry. The quote covers only PCR 10, so
the replayed PCR 10 is unchanged and still matches it. The disclosure is left as it was, so the
disclosure-agreement check fails on the count; an operator writes the disclosure before requesting the
tokens, so in a real forgery it would agree.
"""
import hashlib
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
RUN3 = os.path.join(HERE, '..', 'binding-fix-2026-09-14', 'h100-run3')
out = sys.argv[1]
shutil.copytree(os.path.join(RUN3, 'accept'), os.path.join(out, 'case'))
shutil.copytree(os.path.join(RUN3, 'approved'), os.path.join(out, 'approved'))

decl_path = os.path.join(out, 'approved', 'declaration.json')
decl = json.load(open(decl_path))
fake = hashlib.sha256(b'weights the operator never read').hexdigest()
decl['weights_sha256'] = fake
json.dump(decl, open(decl_path, 'w'), indent=2)

log_path = os.path.join(out, 'case', 'ima.bin')
blob = open(log_path, 'rb').read()
# ima-ng record: pcr, sha1 template digest, template name, template data (digest field, path field).
dig = b'sha256:\x00' + bytes.fromhex(fake)
path = b'/home/azureuser/t1/work/weights.bin\x00'
tdata = struct.pack('<I', len(dig)) + dig + struct.pack('<I', len(path)) + path
name = b'ima-ng'
rec = (struct.pack('<I', 11) + hashlib.sha1(tdata).digest() + struct.pack('<I', len(name)) + name
       + struct.pack('<I', len(tdata)) + tdata)
offs, off = [], 0
while off < len(blob):
    offs.append(off)
    (n,) = struct.unpack_from('<I', blob, off + 24)
    (dl,) = struct.unpack_from('<I', blob, off + 28 + n)
    off += 28 + n + 4 + dl
open(log_path, 'wb').write(blob[:offs[-1]] + rec + blob[offs[-1]:])
print('built', out, 'with one PCR 11 entry before entry', len(offs) - 1)
