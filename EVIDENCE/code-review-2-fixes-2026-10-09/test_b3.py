"""Second code review (2026-10-09), finding B3: a crafted GPU token file crashed the verifier.

Builds four copies of run 3's accept bundle that differ only in nras-token.json and runs a verifier on each:
  t5-string-2000   a JSON string holding 2,000 nested brackets (the reviewer's bundle)
  raw-5000         the file itself nested 5,000 brackets deep
  dict-40          an object nested 40 levels deep, no token inside
  genuine          the bundle's own token file, unchanged (control)
Run from the repository root:  python EVIDENCE/code-review-2-fixes-2026-10-09/test_b3.py <verify_completeness.py> <out.txt>
Before the fix the first two end in a RecursionError traceback; after it, every case prints a [FAIL] line
for the GPU token and a verdict count, and the genuine case prints exactly what it printed before.
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

verifier, out = sys.argv[1], sys.argv[2]
B = Path("EVIDENCE/binding-fix-2026-09-14/h100-run3/accept")
A = Path("EVIDENCE/binding-fix-2026-09-14/h100-run3/approved")


def payload(kind):
    if kind == "t5-string-2000":
        return json.dumps("[" * 2000 + "]" * 2000)
    if kind == "raw-5000":
        return "[" * 5000 + "]" * 5000
    if kind == "dict-40":
        o = {}
        for _ in range(40):
            o = {"a": o}
        return json.dumps(o)
    return None


lines = []
with tempfile.TemporaryDirectory() as tmp:
    for kind in ("t5-string-2000", "raw-5000", "dict-40", "genuine"):
        d = Path(tmp) / kind
        shutil.copytree(B, d)
        p = payload(kind)
        if p is not None:
            (d / "nras-token.json").write_text(p)
        args = [sys.executable, "-P", verifier,
                "--disclosure", d / "disclosure.json", "--quote", d / "quote.msg", "--signature", d / "quote.sig",
                "--ak-pub", d / "ak.pub.pem", "--challenge", (d / "challenge.txt").read_text().strip(),
                "--pcr-values", d / "boot-pcrs.json", "--ima-log", d / "ima.bin",
                "--declaration", A / "declaration.json", "--baseline", A / "baseline.json",
                "--maa-token", d / "maa-token.jwt", "--reference-pcrs", A / "reference-pcrs.json",
                "--platform", "sevsnpvm", "--nras-token", d / "nras-token.json", "--cc-mode", d / "cc-mode.txt",
                "--allow-expired-tokens", "--expect", "accept"]
        r = subprocess.run([str(a) for a in args], capture_output=True, text=True)
        text = r.stdout + r.stderr
        keep = [l for l in text.splitlines()
                if "GPU attestation" in l or "checks passed" in l or "Error" in l]
        lines.append(f"== {kind}: exit {r.returncode}")
        lines += ["   " + l[:160] for l in keep[-6:]]
Path(out).write_text("\n".join(lines) + "\n")
print("\n".join(lines))
