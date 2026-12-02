"""Run one verifier generation over every retained bundle with the documented arguments.

usage: python reverify_all.py <verifier.py> <old|new> <out dir> [folder built by build_pcr11_case.py]
Run from the repository root. 'old' passes --gpu for GPU bundles and nothing for CPU ones (the pre-2026-10-09 convention);
'new' passes nothing extra for GPU bundles and --cpu-only for CPU ones.
"""
import os
import subprocess
import sys

VER, GEN, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PCR11 = sys.argv[4] if len(sys.argv) > 4 else None
os.makedirs(OUT, exist_ok=True)
BF = 'EVIDENCE/binding-fix-2026-09-14'
D4 = 'EVIDENCE/d4-root-interpreter-2026-10-07'


def bundle_args(d, a, platform, gpu, expect, ima=None, maa=True, pcrs=True, ref=True, expired=True,
                challenge_dir=None):
    args = ['--disclosure', f'{d}/disclosure.json', '--quote', f'{d}/quote.msg', '--signature', f'{d}/quote.sig',
            '--ak-pub', f'{d}/ak.pub.pem',
            '--challenge', open(f'{challenge_dir or d}/challenge.txt').read().strip(),
            '--ima-log', ima or f'{d}/ima.bin',
            '--declaration', f'{a}/declaration.json', '--baseline', f'{a}/baseline.json']
    if pcrs and os.path.exists(f'{d}/boot-pcrs.json'):
        args += ['--pcr-values', f'{d}/boot-pcrs.json']
    if maa and os.path.exists(f'{d}/maa-token.jwt'):
        args += ['--maa-token', f'{d}/maa-token.jwt']
    if ref and os.path.exists(f'{a}/reference-pcrs.json'):
        args += ['--reference-pcrs', f'{a}/reference-pcrs.json']
    if platform:
        args += ['--platform', platform]
    if gpu == 'gpu':
        args += (['--gpu'] if GEN == 'old' else [])
        if os.path.exists(f'{d}/nras-token.json'):
            args += ['--nras-token', f'{d}/nras-token.json']
        if os.path.exists(f'{d}/cc-mode.txt'):
            args += ['--cc-mode', f'{d}/cc-mode.txt']
    elif gpu == 'cpu':
        args += (['--cpu-only'] if GEN == 'new' else [])
    elif gpu == 'withheld-default':
        pass                          # neither flag, no token: the F1 case
    if expired:
        args += ['--allow-expired-tokens']
    return args + ['--expect', expect, '--verbose']


cases = []
for run, labels in (('h100-run1', ['accept', 'config-changed', 'tampered', 'undeclared-exec', 'undeclared-gpu',
                                   'undeclared-import']),
                    ('h100-run2', ['accept', 'undeclared-gpu']),
                    ('h100-run3', ['accept', 'config-changed', 'tampered', 'undeclared-exec', 'undeclared-gpu',
                                   'undeclared-import'])):
    for l in labels:
        cases.append((f'{run}-{l}', bundle_args(f'{BF}/{run}/{l}', f'{BF}/{run}/approved', 'sevsnpvm', 'gpu',
                                                'accept' if l in ('accept', 'undeclared-gpu') else 'reject')))
for l in ['accept', 'config-changed', 'tampered', 'undeclared-exec', 'undeclared-import']:
    cases.append((f'tdx-{l}', bundle_args(f'{BF}/tdx-dev-box/{l}', f'{BF}/tdx-dev-box/approved', 'tdxvm', 'cpu',
                                          'accept' if l == 'accept' else 'reject')))
for boot, labels in (('bootA', ['accept', 'root-interpreter', 'svc-interpreter', 'undeclared-exec']),
                     ('bootB', ['accept', 'forged-policy-exec', 'forged-policy-exec-console']),
                     ('bootC', ['accept'])):
    for l in labels:
        exp = 'reject' if l in ('undeclared-exec', 'forged-policy-exec-console') else 'accept'
        cases.append((f'd4-{boot}-{l}', bundle_args(f'{D4}/{boot}/{l}', f'{D4}/{boot}/approved', 'sevsnpvm', 'cpu', exp)))
# forgeries
cases.append(('forged-tdx-genuine-token', bundle_args(f'{BF}/forged-tdx-with-genuine-token', f'{BF}/tdx-dev-box/approved',
                                                      'tdxvm', 'cpu', 'accept')))
cases.append(('forged-undeclared-exec', bundle_args(f'{BF}/forged-undeclared-exec', 'gpu/gpuout/collect/approved',
                                                    None, 'withheld-default', 'accept', expired=False)))
cases.append(('forged-issuer-nohardware', bundle_args(f'{BF}/forged-issuer-nohardware/bundle', f'{BF}/h100-run3/approved',
                                                      'sevsnpvm', 'withheld-default', 'accept', expired=False)
              [:0] + ['--disclosure', f'{BF}/forged-issuer-nohardware/bundle/disclosure.json',
                      '--quote', f'{BF}/forged-issuer-nohardware/bundle/quote.msg',
                      '--signature', f'{BF}/forged-issuer-nohardware/bundle/quote.sig',
                      '--ak-pub', f'{BF}/forged-issuer-nohardware/bundle/ak.pub.pem',
                      '--challenge', open(f'{BF}/forged-issuer-nohardware/bundle/challenge.txt').read().strip(),
                      '--pcr-values', f'{BF}/forged-issuer-nohardware/bundle/boot-pcrs.json',
                      '--ima-log', f'{BF}/forged-issuer-nohardware/bundle/ima.bin',
                      '--declaration', f'{BF}/h100-run3/approved/declaration.json',
                      '--baseline', f'{BF}/h100-run3/approved/baseline.json',
                      '--maa-token', f'{BF}/forged-issuer-nohardware/maa-token.jwt',
                      '--reference-pcrs', f'{BF}/h100-run3/approved/reference-pcrs.json',
                      '--platform', 'sevsnpvm', '--expect', 'accept', '--verbose']))
cases.append(('forged-violation-rename', bundle_args(f'{BF}/h100-run1/accept', f'{BF}/h100-run1/approved', 'sevsnpvm',
                                                     'gpu', 'accept',
                                                     ima=f'{BF}/forged-violation-rename/bundle/ima.bin')))
if PCR11:
    cases.append(('pcr11-weights-entry', bundle_args(PCR11 + '/case', PCR11 + '/approved', 'sevsnpvm', 'gpu', 'accept')))
# F1: run 3's accept bundle with the token and capture withheld
w = bundle_args(f'{BF}/h100-run3/accept', f'{BF}/h100-run3/approved', 'sevsnpvm', 'withheld-default', 'accept')
cases.append(('run3-accept-token-withheld-noflag', w))
if GEN == 'new':
    cases.append(('run3-accept-token-withheld-cpu-only', w[:-3] + ['--cpu-only'] + w[-3:]))
# July and August bundles from the earlier ceremonies
for root, appr in (('gpu/gpuout/collect/tier1', 'gpu/gpuout/collect/approved'), ('gpu/gpuout2/tier1', 'gpu/gpuout2/approved'),
                   ('gpu/devout2/tier1', 'gpu/devout2/approved'), ('gpu/devout', 'gpu/devout')):
    for l in sorted(os.listdir(root)):
        if not os.path.exists(f'{root}/{l}/disclosure.json'):
            continue
        gpu = 'gpu' if os.path.exists(f'{root}/{l}/nras-token.json') else 'cpu'
        cases.append((f'old-{root.split("/")[1]}-{l}', bundle_args(f'{root}/{l}', appr, None, gpu,
                                                                   'accept' if l in ('accept', 'undeclared-gpu') else 'reject')))

summary = []
for name, args in cases:
    p = subprocess.run([sys.executable, VER] + args, capture_output=True, text=True)
    txt = p.stdout + (('\nSTDERR:\n' + p.stderr) if p.stderr else '')
    open(f'{OUT}/{name}.txt', 'w', newline='\n').write(txt)
    verdict = next((l for l in txt.splitlines() if "verifier's own verdict" in l), 'NO VERDICT LINE')
    last = txt.strip().splitlines()[-1] if txt.strip() else ''
    summary.append(f'{name:42s} rc={p.returncode} {last[:40]:40s} {verdict[verdict.find("("):][:70]}')
open(f'{OUT}/SUMMARY.txt', 'w', newline='\n').write('\n'.join(summary) + '\n')
print('\n'.join(summary))
