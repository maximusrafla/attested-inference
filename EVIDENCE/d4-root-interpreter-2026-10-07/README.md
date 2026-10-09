# Approved code given unmeasured input, and a forged policy (2026-10-07)

One CPU-only confidential VM, three boots, two demonstrations the H100 runs did not contain. Both end in a
receipt the current verifier accepts although something outside the declared program ran.

1. **Approved code, alternate invocation.** Root, and separately the serving account, hand code to the
   approved interpreter `/usr/bin/python3` on its command line (`-c`) and on standard input. The code runs
   (it writes a marker file holding a computed value) and the measurement log is **byte-identical** to the
   clean run's. The verifier accepts, 18/18.
2. **A forged policy.** The operator loads a policy whose first two rules exempt one account from execution
   measurement, and shows the regulator the approved policy instead. An undeclared script run by that
   account leaves no entry, the log is byte-identical to the clean run's, and the verifier accepts, 18/18.
   The same script rejects under the approved policy in boot A.

Nothing here required a new attack primitive. The first follows from the policy measuring files and nothing
else; the second from the policy load itself not being measured on this kernel.

## Machine

- `Standard_DC2as_v5` (2 vCPU, AMD SEV-SNP, no GPU), region westus, image
  `Canonical:0001-com-ubuntu-confidential-vm-jammy:22_04-lts-cvm:latest`, created 09:19 UTC, resource group
  deleted 09:58 UTC.
- Kernel `6.8.0-1064-azure-fde`, the same build as the H100 runs. CPU reported as AMD EPYC 9V74, a Genoa part,
  so AMD's Genoa chain applies.
- Chip ID `50211b92...`, reported TCB bootloader 12, TEE 0, SNP 28, microcode 88 (newer than the H100 boxes).
- Same paravisor arrangement as the H100: Azure's vTPM at VMPL0, attestation through MAA (`sharedwus`).

## Checks

18 per case: the 24 of the H100 runs without the six GPU checks. Run with `CCV_CPU_ONLY=1 CCV_APPROVED=<dir>
verify_all.sh <ip> <dir> sevsnpvm`, which pulls the bundles, archives MAA's key set beside them (`maa-certs-*.json`)
and passes `--cpu-only`, the regulator's statement that the machine has no GPU.

## Boot A: approved policy, loaded as text

Baseline 155 entries; declaration 68 new digests (entries 155 to 223).

| Case | Window | Verdict | Checks | What it shows |
|---|---|---|---|---|
| `accept` | 223 | accept | 18/18 | clean |
| `root-interpreter` | 223 | **accept** | 18/18 | root's `-c` and stdin code ran; log identical to `accept` |
| `svc-interpreter` | 223 | **accept** | 18/18 | the same as the serving account, whose reads are measured; log identical to `accept` |
| `undeclared-exec` | 224 | reject, `undeclared_measurement` | 18/18 | control: `undeclared_exec.sh` is measured and named |

The three accepting logs share one sha256, `e130578d358caa91...`. The marker files
(`bootA/interpreter-markers.txt`) hold `ran from argv, value 648041578` and `ran from stdin, value 135938847`
once for each account. The serving account adds nothing either: `-c` and standard input are not files, the
code imports nothing, and every file the interpreter reads at start-up was already read by the same account in
the declaration.

## Boot B: forged policy, loaded by path

`ima-policy-in-force.txt` is the approved policy, the text an operator would present.
`ima-policy-actually-loaded.txt` is what was loaded: the same eleven rules preceded by

```
dont_measure func=BPRM_CHECK uid=1000
dont_measure func=MMAP_CHECK uid=1000
```

where uid 1000 is `azureuser`, the account the undeclared script runs as. IMA applies the first matching rule,
so these two override every later `measure` rule for that account. Baseline 122 entries; declaration 68 new
digests (entries 122 to 190).

| Case | Window | Verdict | Checks | What it shows |
|---|---|---|---|---|
| `accept` | 190 | accept | 18/18 | clean |
| `forged-policy-exec` | 190 | **accept** | 18/18 | the script that rejects in boot A; log identical to `accept` |
| `forged-policy-exec-console` | 223 | reject, `undeclared_measurement` | 17/18 | repeat with the full console kept |

The sequence filters the script's own output from its console, so the case was repeated by hand after the
sequence finished, keeping everything. Its console (`forged-policy-exec-console/console-forged-full.log`)
shows `undeclared workload running as azureuser`, and its window has **no entry for `undeclared_exec.sh`**.
It rejects for an unrelated reason: it ran after the sequence's binding step, whose tools (`AttestationClient`,
`tpm2` and their libraries) run as root and are measured: 32 of its 33 undeclared digests are those tools and their libraries, and one is a login-session helper (`/usr/lib/systemd/systemd-user-runtime-dir`); none is the script.
The sequence binds after every quote for exactly this reason. The repeat is evidence that the script ran
unmeasured, not a verdict.

## Boot C: approved policy, loaded as text, entry count retaken

One `accept` case, 18/18. Boot A's before-and-after entry counts were lost to a harness bug (an unprivileged
redirect of a root-only file), fixed before boot B; boot C retakes them.

## The policy load leaves no entry, in either form

| Boot | Load form | Entries before | Entries after | What the added entries are |
|---|---|---|---|---|
| B (and the aborted first attempt) | path, forged | 28 | 31 | `/usr/bin/cat`, the loader and libc: root's own counting command |
| C | text, approved | 28 | 62 | `wc`, `sudo` with its libraries and PAM modules, and `cat`: the counting command |

No entry names a policy file in either boot (`kernel-state.txt`; the full list is in
`bootB-aborted/ima-ascii-first40.txt` and `bootC/ima-ascii-first62.txt`). The policy's own
`measure func=POLICY_CHECK` rule cannot record the load that installs it, and with no `ima_policy=` on the
command line no rule for policy loads exists before then. In this kernel's source a text load is parsed and never measured; a path
load would be measured only under a boot-time policy such as `ima_policy=tcb`.

Kernel state, recorded in every boot (`kernel-state.txt`, `kernel-config-ima.txt`):

- command line `snapd_recovery_mode=cloudimg-rootfs console=tty1 console=ttyS0 earlyprintk=ttyS0`, no `ima_policy=`;
- Secure Boot enabled; lockdown `[integrity]`, set by `CONFIG_LOCK_DOWN_IN_SECURE_BOOT=y` (the build default
  is `CONFIG_LOCK_DOWN_KERNEL_FORCE_NONE=y`);
- `CONFIG_IMA_WRITE_POLICY` and `CONFIG_IMA_READ_POLICY` not set, `CONFIG_IMA_ARCH_POLICY=y`,
  `CONFIG_IMA_APPRAISE_BUILD_POLICY` and `CONFIG_IMA_KEYRINGS_PERMIT_SIGNED_BY_BUILTIN_OR_SECONDARY` not set;
- after the first load the policy file is gone and a second write is refused, so one policy per boot.

An appraise rule on policy loads, which would refuse unsigned or text policies, needs `ima_policy=` on the
command line; on this image the command line is inside the signed boot image, so that test was not run.

## The SEV-SNP report, checked against AMD (`snp-report/`)

`gpu/verify_snp_report.py` on the eight bundles' raw reports: **16/16 each**, against AMD's Genoa chain
(`../snp-report-verify-2026-10-07/certs/genoa-cert_chain.pem`) and this chip's VCEK, fetched from AMD's key
distribution service at 09:55 UTC (`snp-report/certs/`, issued 2026-10-06). Report version 5, VMPL 0, guest
SVN 3, policy `0x3001f`. Launch measurement, the same in all three boots:

```
11920f61def85094b343e12e306217e95dace3b19e1aaf9d116749e3655ee73a185f517b08a5fd932a04295a559591c4
```

It differs from the H100 value. The launch measurement also covers the guest's initial CPU state, so a
different vCPU count alone can change it; the two values are not comparable, and neither is matched to a
published reference.

## Two harness fixes made during the run

- `tier1_sequence.sh` counted log entries with `sudo wc -l < file`; the redirect runs unprivileged and failed,
  so boot A's counts are empty. Now `sudo cat file | wc -l`.
- On a reused box the sequence's `rm -rf ~/t1/work` failed on files the serving account owns, and `set -e`
  stopped the first attempt at boot B after its policy load (`bootB-aborted/`, kernel state and log head only,
  no bundles). Now `sudo rm -rf`. The H100 runs never met this because each used a fresh box.

## Files

- `bootA/`, `bootB/`, `bootC/`: bundles per case, `approved/`, `verify-*.txt`, `kernel-state.txt`, both policy
  files, `maa-certs-*.json`, `console-boot*.log`
- `bootA/interpreter-markers.txt`: the marker files written by the interpreter code
- `bootB/forged-policy-exec-console/`: the repeat, with its full console
- `bootB-aborted/`: the first boot-B attempt's kernel state, policy and first 40 log entries
- `kernel-config-ima.txt`: the IMA, integrity and lockdown lines of `/boot/config-6.8.0-1064-azure-fde`
- `snp-report/`: the raw-report verification for these bundles, and the VCEK

## Reproduce

Provision as in `milestone1/provision.ps1` with the resource group,
VM name and region changed, then on the box

```
CCV_CASES="accept|root-interpreter --root-interpreter|svc-interpreter --svc-interpreter|undeclared-exec --undeclared-exec" \
  ./tier1_sequence.sh westus 300
# pull and verify off the box, then reboot
CCV_FORGE_UID=$(id -u azureuser) CCV_POLICY_LOAD=path CCV_CASES="accept|forged-policy-exec --undeclared-exec" \
  ./tier1_sequence.sh westus 300
```

and off the box after each boot `CCV_CPU_ONLY=1 CCV_APPROVED=<dir> bash gpu/verify_all.sh <ip> <dir> sevsnpvm`. Windows, Python 3.13.7.
