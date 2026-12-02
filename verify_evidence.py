"""Re-check the committed evidence offline. No cloud account, no network.

    python verify_evidence.py

It replays the verifiers on the retained bundles and checks each result against what README.md and
DETAILS.md state. It then reruns the GPU contention-test analysis. It exits nonzero on any mismatch.

The verifiers normally download Microsoft's and NVIDIA's public signing keys. Here those downloads are
answered from key sets archived in EVIDENCE/:
- Microsoft Azure Attestation: EVIDENCE/signing-keys/, fetched 2026-12-02. It still holds the key that
  signed run 3's platform tokens.
- NVIDIA: EVIDENCE/reverify-2026-10-07/nvidia-nras-jwks-2026-10-07.json. NVIDIA had already retired the key
  that signed run 3's GPU tokens, so the GPU token check fails, the three GPU checks after it do not run, and
  each run 3 case gives 20 of 21 checks. On the day of the run, with the key still published, each gave 24/24
  (EVIDENCE/binding-fix-2026-09-14/h100-run3/verify-*.txt). The verdicts are the same either way.

Needs: Python 3.10+, PyJWT and cryptography (pip install pyjwt cryptography); numpy and scipy for the analysis step.
"""
import json
import os
import re
import runpy
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
BF = 'EVIDENCE/binding-fix-2026-09-14'
KEYS = {
    'https://sharedeus2.eus2.attest.azure.net/certs': 'EVIDENCE/signing-keys/maa-sharedeus2-certs-2026-12-02.json',
    'https://nras.attestation.nvidia.com/.well-known/jwks.json':
        'EVIDENCE/reverify-2026-10-07/nvidia-nras-jwks-2026-10-07.json',
    # the self-issued key set of the no-hardware forgery, which its token points at
    'http://127.0.0.1:8731/certs': f'{BF}/forged-issuer-nohardware/jwks.json',
}


def run_offline(verifier, args):
    """Run one verifier in this process with its key downloads answered from the archive."""
    import jwt

    def fetch_data(self):
        if self.uri not in KEYS:
            raise jwt.exceptions.PyJWKClientConnectionError(f'offline: no archived key set for {self.uri}')
        with open(os.path.join(ROOT, KEYS[self.uri])) as f:
            return json.load(f)

    jwt.PyJWKClient.fetch_data = fetch_data
    sys.argv = [verifier] + args
    sys.path.insert(0, os.path.dirname(os.path.abspath(verifier)))
    runpy.run_path(verifier, run_name='__main__')


def bundle(d, approved, maa=True, nras=True, pcrs=True, ref=True):
    a = ['--disclosure', f'{d}/disclosure.json', '--quote', f'{d}/quote.msg', '--signature', f'{d}/quote.sig',
         '--ak-pub', f'{d}/ak.pub.pem', '--challenge', open(f'{d}/challenge.txt').read().strip(),
         '--ima-log', f'{d}/ima.bin',
         '--declaration', f'{approved}/declaration.json', '--baseline', f'{approved}/baseline.json']
    if pcrs and os.path.exists(f'{d}/boot-pcrs.json'):
        a += ['--pcr-values', f'{d}/boot-pcrs.json']
    if maa and os.path.exists(f'{d}/maa-token.jwt'):
        a += ['--maa-token', f'{d}/maa-token.jwt']
    if ref and os.path.exists(f'{approved}/reference-pcrs.json'):
        a += ['--reference-pcrs', f'{approved}/reference-pcrs.json']
    if nras and os.path.exists(f'{d}/nras-token.json'):
        a += ['--nras-token', f'{d}/nras-token.json']
    if os.path.exists(f'{d}/cc-mode.txt'):
        a += ['--cc-mode', f'{d}/cc-mode.txt']
    return a


CURRENT = 'gpu/verify_completeness.py'
FIRST = 'gpu/prior-verifiers/before-binding-fix/verify_completeness.py'
SECOND = 'gpu/prior-verifiers/before-issuer-pin/verify_completeness.py'
R3 = f'{BF}/h100-run3'
FORGED_14 = f'{BF}/forged-undeclared-exec'
FORGED_17 = f'{BF}/forged-issuer-nohardware'

# (label, verifier, args, expected "N/M", expected verdict or None, what it shows)
CASES = []
for case, verdict in (('accept', 'accept'), ('tampered', 'reject'), ('config-changed', 'reject'),
                      ('undeclared-exec', 'reject'), ('undeclared-import', 'reject'),
                      ('undeclared-gpu', 'accept')):
    CASES.append((f'run 3, {case}', CURRENT,
                  bundle(f'{R3}/{case}', f'{R3}/approved') + ['--platform', 'sevsnpvm', '--allow-expired-tokens',
                                                             '--expect', verdict, '--verbose'],
                  '20/21', verdict))

forged14 = bundle(FORGED_14, 'gpu/gpuout/collect/approved', maa=False, nras=False) + ['--expect', 'accept']
CASES.append(('forgery 1 (software key), first verifier', FIRST, forged14 + ['--verbose'], '14/14', None))
CASES.append(('forgery 1 (software key), current verifier', CURRENT, forged14 + ['--verbose'], '6/13', None))

forged17 = bundle(f'{FORGED_17}/bundle', f'{R3}/approved', maa=False) + [
    '--maa-token', f'{FORGED_17}/maa-token.jwt', '--platform', 'sevsnpvm', '--expect', 'accept', '--verbose']
CASES.append(('forgery 2 (no hardware), second verifier', SECOND, forged17, '17/17', None))
CASES.append(('forgery 2 (no hardware), current verifier', CURRENT, forged17, '10/13', None))


def main():
    os.chdir(ROOT)
    if len(sys.argv) > 2 and sys.argv[1] == '--run-offline':
        return run_offline(sys.argv[2], sys.argv[3:])

    failures = 0
    print('Replaying the verifiers on the committed bundles (offline)\n')
    for label, verifier, args, want_count, want_verdict in CASES:
        p = subprocess.run([sys.executable, __file__, '--run-offline', verifier] + args,
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = p.stdout
        m = re.search(r'^(\d+)/(\d+) checks passed', out, re.M)
        got_count = f'{m.group(1)}/{m.group(2)}' if m else 'none'
        v = re.search(r"verifier's own verdict is \w+\s+\((accept|reject)", out)
        got_verdict = v.group(1) if v else None
        ok = got_count == want_count and (want_verdict is None or got_verdict == want_verdict)
        failures += not ok
        verdict_txt = f', verdict {got_verdict}' if want_verdict else ''
        note = '  (NVIDIA retired the GPU token key; 24/24 on the day)' if ok and got_count == '20/21' else ''
        print(f'  [{"OK" if ok else "MISMATCH"}] {label}: {got_count} checks{verdict_txt}{note}'
              + ('' if ok else f'  (expected {want_count}{", " + want_verdict if want_verdict else ""})'))
        if not ok and p.stderr:
            print('      ' + p.stderr.strip().splitlines()[-1])

    print('\nRecomputing the GPU contention-test figures (gpu/occupancy_stats.py)\n')
    p = subprocess.run([sys.executable, 'gpu/occupancy_stats.py'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    last = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr.strip()[-300:]
    ok = p.returncode == 0
    failures += not ok
    print(f'  [{"OK" if ok else "MISMATCH"}] {last}')

    print()
    if failures:
        print(f'{failures} result(s) did not match.')
        sys.exit(1)
    print('All results match. Run 3: the hidden-GPU case accepts like the clean run, and the four planted\n'
          'violations reject. Both forgeries pass the verifier they were built against and fail the current one.')


if __name__ == '__main__':
    main()
