"""Exercise each verifier change of 2026-10-09 on the verifier before it and the verifier after it.

    python test_fixes.py            (from this folder; writes one .txt per test beside it)

Every test starts from run 3's genuine accept bundle (../binding-fix-2026-09-14/h100-run3/accept) and changes
one thing. 'before' is gpu/prior-verifiers/before-code-review-2026-10-09/, 'after' is gpu/. Nothing here
touches confidential hardware; keys made here are software keys, and the archived tokens are checked with
--allow-expired-tokens, so the NVIDIA signature check fails on both sides (its key is no longer published).
"""
import base64
import copy
import hashlib
import importlib.util
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
POC = os.path.normpath(os.path.join(HERE, '..', '..'))
RUN3 = os.path.join(POC, 'EVIDENCE', 'binding-fix-2026-09-14', 'h100-run3')
ACC, APPR = os.path.join(RUN3, 'accept'), os.path.join(RUN3, 'approved')
VERIFIERS = {'before': os.path.join(POC, 'gpu', 'prior-verifiers', 'before-code-review-2026-10-09'),
             'after': os.path.join(POC, 'gpu')}
TMP = tempfile.mkdtemp(prefix='ccv-fixes-')


def args_for(d=ACC, **over):
    a = {'--disclosure': f'{d}/disclosure.json', '--quote': f'{d}/quote.msg', '--signature': f'{d}/quote.sig',
         '--ak-pub': f'{d}/ak.pub.pem', '--challenge': open(f'{d}/challenge.txt').read().strip(),
         '--pcr-values': f'{d}/boot-pcrs.json', '--ima-log': f'{d}/ima.bin', '--maa-token': f'{d}/maa-token.jwt',
         '--reference-pcrs': f'{APPR}/reference-pcrs.json', '--platform': 'sevsnpvm',
         '--declaration': f'{APPR}/declaration.json', '--baseline': f'{APPR}/baseline.json',
         '--nras-token': f'{d}/nras-token.json', '--cc-mode': f'{d}/cc-mode.txt'}
    a.update(over)
    out = []
    for k, v in a.items():
        if v is not None:
            out += [k, v]
    return out + ['--allow-expired-tokens', '--expect', 'accept']


def run(which, argv):
    p = subprocess.run([sys.executable, os.path.join(VERIFIERS[which], 'verify_completeness.py')] + argv,
                       capture_output=True, text=True)
    return p.returncode, p.stdout + (('\nSTDERR (last 3 lines):\n' + '\n'.join(p.stderr.strip().splitlines()[-3:]))
                                     if p.stderr.strip() else '')


def lines(txt, *needles):
    keep = [l for l in txt.splitlines() if any(n in l for n in needles)]
    tail = [l for l in txt.strip().splitlines()[-1:] if l not in keep]
    return '\n'.join(keep + tail)


def record(name, header, body):
    with open(os.path.join(HERE, name + '.txt'), 'w', newline='\n') as f:
        f.write(header.rstrip() + '\n\n' + body.rstrip() + '\n')
    print(f'== {name}\n{body}\n')


def both(name, header, argv, *needles):
    body = []
    for which in ('before', 'after'):
        rc, txt = run(which, argv)
        body.append(f'--- {which} (exit {rc})\n' + lines(txt, *needles))
    record(name, header, '\n'.join(body))


# 1. F4: an elliptic-curve quote key.
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa  # noqa: E402
ec_pem = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
open(f'{TMP}/ec-ak.pem', 'wb').write(ec_pem)
both('f4-ec-quote-key', 'F4. Run 3 accept bundle with an elliptic-curve key in place of ak.pub.pem.',
     args_for(**{'--ak-pub': f'{TMP}/ec-ak.pem'}), 'quote signature', 'HCLAkPub', 'Error', 'Traceback')

# 2. F5: a reference file covering PCR 0 alone.
ref = json.load(open(f'{APPR}/reference-pcrs.json'))
bank = ref.get('sha256', ref)
json.dump({'sha256': {'0': bank['0']}}, open(f'{TMP}/ref-only-pcr0.json', 'w'))
both('f5-partial-reference', 'F5. Run 3 accept bundle verified against a reference that covers PCR 0 alone.',
     args_for(**{'--reference-pcrs': f'{TMP}/ref-only-pcr0.json'}), "regulator's reference")

# 3. F1: the NVIDIA token and capture withheld, with no flag, then with --cpu-only (after only).
both('f1-gpu-withheld-no-flag', 'F1. Run 3 accept bundle, NVIDIA token and CC-mode capture withheld, no flag.',
     args_for(**{'--nras-token': None, '--cc-mode': None}), 'GPU', "verifier's own verdict")
rc, txt = run('after', args_for(**{'--nras-token': None, '--cc-mode': None}) + ['--cpu-only'])
rc2, txt2 = run('after', args_for() + ['--cpu-only'])
record('f1-cpu-only', 'F1. The current verifier with --cpu-only: alone (the regulator states there is no GPU), '
       'and combined with GPU evidence (refused).',
       f'--- after, --cpu-only, token withheld (exit {rc})\n' + lines(txt, 'GPU', "verifier's own verdict")
       + f'\n--- after, --cpu-only with --nras-token (exit {rc2})\n' + lines(txt2, 'error'))

# 4. Loose check (c): a quote that also selects a PCR in the SHA-1 bank, signed with a software key.
q = bytearray(open(f'{ACC}/quote.msg', 'rb').read())
o = 4 + 2
o += 2 + struct.unpack_from('>H', q, o)[0]
o += 2 + struct.unpack_from('>H', q, o)[0]
o += 17 + 8
count = struct.unpack_from('>I', q, o)[0]
assert count == 1
sel_end = o + 4 + 2 + 1 + q[o + 6]
q2 = bytes(q[:o]) + struct.pack('>I', 2) + bytes(q[o + 4:sel_end]) + struct.pack('>HB', 0x0004, 3) + b'\x01\x00\x00' \
    + bytes(q[sel_end:])
sk = rsa.generate_private_key(public_exponent=65537, key_size=2048)
sig = sk.sign(q2, padding.PKCS1v15(), hashes.SHA256())
os.makedirs(f'{TMP}/twobank', exist_ok=True)
for f in os.listdir(ACC):
    shutil.copy(os.path.join(ACC, f), f'{TMP}/twobank/{f}')
open(f'{TMP}/twobank/quote.msg', 'wb').write(q2)
open(f'{TMP}/twobank/quote.sig', 'wb').write(struct.pack('>HHH', 0x0014, 0x000B, len(sig)) + sig)
open(f'{TMP}/twobank/ak.pub.pem', 'wb').write(sk.public_key().public_bytes(
    serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
both('c-quote-selects-sha1-bank', 'Loose check (c). Run 3 accept quote with one extra selection, PCR 0 of the SHA-1 '
     'bank, re-signed with a software key. Only check 1 is the subject; the key-binding and replay checks fail '
     'on both sides for their own reasons.',
     args_for(f'{TMP}/twobank'), 'TPM 2.0 quote', 'pcrDigest')

# 5. Loose check (c): boot_aggregate on a register other than PCR 10, called directly.
sys.path.insert(0, VERIFIERS['after'])
out = []
for which in ('before', 'after'):
    spec = importlib.util.spec_from_file_location(f'lv_{which}', os.path.join(VERIFIERS[which], 'lib_verdict.py'))
    sys.path.insert(0, VERIFIERS[which])
    lv = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lv)
    from lib_ima import parse_binary_log  # noqa: E402
    entries = parse_binary_log(open(f'{ACC}/ima.bin', 'rb').read())
    boot = {int(k): bytes.fromhex(v) for k, v in json.load(open(f'{ACC}/boot-pcrs.json'))['sha256'].items()}
    moved = copy.copy(entries[0])
    moved.pcr = 11
    out.append(f'--- {which}: genuine first entry {lv.boot_aggregate_matches(entries, boot)}; '
               f'same entry tagged PCR 11 {lv.boot_aggregate_matches([moved] + entries[1:], boot)}')
record('c-boot-aggregate-register', "Loose check (c). boot_aggregate_matches on run 3's log as captured, and with "
       'its first entry, the boot_aggregate, retagged PCR 11. Called directly: in a full run the retagged entry '
       'also breaks the replay and is rejected as unquoted_entry, so this was not exploitable.', '\n'.join(out))

# 6. Loose check (c): the MAA nonce in other fields and encodings. The token's signature is real, so the
# claims are altered after decoding by wrapping decode_jwt; this tests only the nonce matcher.
disc = open(f'{ACC}/disclosure.json', 'rb').read()
h = hashlib.sha256(disc).hexdigest()
b1 = base64.b64encode(h.encode()).decode()
variants = {'as captured (double base64 in client-payload.nonce)': None,
            'single base64 in client-payload.nonce': ('cp', b1),
            'raw hex in client-payload.nonce': ('cp', h),
            'triple base64 in client-payload.nonce': ('cp', base64.b64encode(base64.b64encode(b1.encode())).decode()),
            'raw hex in x-ms-runtime.user-data, client-payload removed': ('ud', h)}
out = []
for which in ('before', 'after'):
    sys.path.insert(0, VERIFIERS[which])
    for m in ('lib_ima', 'lib_tpm', 'lib_verdict'):
        sys.modules.pop(m, None)
    spec = importlib.util.spec_from_file_location(f'vc_{which}', os.path.join(VERIFIERS[which], 'verify_completeness.py'))
    vc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vc)
    real = vc.decode_jwt
    for label, change in variants.items():
        def fake(token, certs, allow_expired, algs=None, _change=change):
            c = real(token, certs, allow_expired, algs)
            if _change and _change[0] == 'cp':
                c['x-ms-runtime']['client-payload']['nonce'] = _change[1]
            elif _change:
                c['x-ms-runtime'].pop('client-payload', None)
                c['x-ms-runtime']['user-data'] = _change[1]
            return c
        vc.decode_jwt = fake
        vc.results.clear()
        boot = vc.load_boot_values(f'{ACC}/boot-pcrs.json')
        with redirect_stdout(io.StringIO()):
            vc.check_maa(f'{ACC}/maa-token.jwt', disc, open(f'{ACC}/ak.pub.pem', 'rb').read(), boot,
                         f'{APPR}/reference-pcrs.json', 'sevsnpvm', True)
        st = next(r[0] for r in vc.results if 'nonce' in r[1])
        out.append(f'--- {which}: {label}: {st}')
    sys.path.remove(VERIFIERS[which])
record('c-maa-nonce-forms', "Loose check (c). The MAA nonce check on run 3's genuine token, with the decoded "
       'claims altered to carry the same digest in other fields and encodings. The ceremony only ever produces '
       'the first form.', '\n'.join(out))

# 7. verify_all.sh: refuses without regulator-held approved sets.
def posix(p):
    p = os.path.abspath(p).replace('\\', '/')
    return '/' + p[0].lower() + p[2:] if p[1:2] == ':' else p


WRAPPER = posix(os.path.join(POC, 'gpu', 'verify_all.sh'))
# On Windows a bare 'bash' can resolve to WSL's, which sees a different file system; use Git Bash there.
GITBASH = r'C:\Program Files\Git\bin\bash.exe'
BASH = os.environ.get('CCV_BASH') or (GITBASH if os.path.exists(GITBASH) else 'bash')
p = subprocess.run([BASH, WRAPPER, '192.0.2.1', posix(f'{TMP}/ev'), 'sevsnpvm'],
                   capture_output=True, text=True, env={k: v for k, v in os.environ.items() if k != 'CCV_APPROVED'})
record('wrapper-refuses-without-approved', 'verify_all.sh with CCV_APPROVED unset. 192.0.2.1 is a documentation '
       'address; the wrapper stops before any network call.', f'exit {p.returncode}\n{p.stderr.strip()}')

# 8. verify_all.sh end to end, off the box: a stand-in scp copies from a local folder laid out like the
# machine's ~/t1. The operator's approved/ there carries a baseline that also approves the four undeclared
# digests in run 3's undeclared-exec window (the review's trust-on-first-use case); the regulator's is run 3's.
box = f'{TMP}/box/t1'
os.makedirs(f'{box}/out')
for case in ('accept', 'undeclared-exec'):
    shutil.copytree(os.path.join(RUN3, case), f'{box}/out/{case}')
shutil.copytree(APPR, f'{box}/approved')
sys.path.insert(0, VERIFIERS['after'])
for m in ('lib_ima', 'lib_tpm', 'lib_verdict'):
    sys.modules.pop(m, None)
import lib_verdict, lib_tpm, lib_ima  # noqa: E402,E401
ue = os.path.join(RUN3, 'undeclared-exec')
ents = lib_ima.parse_binary_log(open(f'{ue}/ima.bin', 'rb').read())
att = lib_tpm.parse_attest(open(f'{ue}/quote.msg', 'rb').read())
boot = {int(k): bytes.fromhex(v) for k, v in json.load(open(f'{ue}/boot-pcrs.json'))['sha256'].items()}
cov, _ = lib_verdict.find_window(ents, att, boot)
bl = json.load(open(f'{APPR}/baseline.json'))
decl = json.load(open(f'{APPR}/declaration.json'))
extra = [d for d, _p in lib_verdict.judge(ents, cov, bl, decl)['undeclared']]
bl['digests'] = list(bl['digests']) + extra
json.dump(bl, open(f'{box}/approved/baseline.json', 'w'), indent=2)
# The stand-in is a shell function loaded through BASH_ENV, which a non-interactive bash sources first and
# which takes precedence over any scp on the PATH.
with open(f'{TMP}/fake-scp.sh', 'w', newline='\n') as f:
    f.write('# stand-in: copy <user@ip:path> from $FAKEBOX instead of the network\n'
            'scp() { local src="${@: -2:1}" dst="${@: -1}"; cp -r "$FAKEBOX/${src#*:t1/}" "$dst"; }\n')
env = dict(os.environ, BASH_ENV=posix(f'{TMP}/fake-scp.sh'), FAKEBOX=posix(box),
           CCV_APPROVED=posix(APPR), CCV_PYTHON=posix(sys.executable))
env.pop('CCV_CPU_ONLY', None)
ev = f'{TMP}/ev'
p = subprocess.run([BASH, WRAPPER, '192.0.2.1', posix(ev), 'sevsnpvm'], capture_output=True, text=True, env=env)
if not os.path.exists(f'{ev}/verify-accept.txt'):
    sys.exit(f'wrapper produced no output (exit {p.returncode}):\n{p.stdout}\n{p.stderr}')
verdicts = []
for case in ('accept', 'undeclared-exec'):
    txt = open(f'{ev}/verify-{case}.txt').read()
    verdicts.append(f'{case}: ' + next(l for l in txt.splitlines() if "verifier's own verdict" in l))
record('wrapper-regulator-approved-sets',
       "verify_all.sh end to end with a stand-in scp. The operator's approved/ approves the four undeclared digests "
       "of run 3's undeclared-exec case; CCV_APPROVED is run 3's own approved/. The archived tokens are expired, "
       'and the wrapper does not pass --allow-expired-tokens, so the token checks fail here; the subject is which '
       'approved sets the verdict is judged against, and the freshness warning.',
       f'exit {p.returncode}\n--- wrapper output, first lines per case\n'
       + '\n'.join(l for l in p.stdout.splitlines() if l.startswith(('==', '!!')))
       + '\n--- own verdict per case\n' + '\n'.join(verdicts))
