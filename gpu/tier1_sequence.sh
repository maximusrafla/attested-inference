#!/usr/bin/env bash
# The Tier 1 evidence sequence (2026-09-14 revision), run once on a freshly booted confidential VM.
#
#   tier1_sequence.sh <region> [settle-seconds]      CCV_GPU=1 on the H100 box
#
# Order matters. PCR 10 and the measurement log are cumulative since boot, and every case below except
# the first two puts an undeclared digest into the log, so every later window inherits it. Each reject
# case is therefore reported with the undeclared entry it ADDED, which the verifier lists by path.
# Binding to the platform and GPU roots happens after every quote, so the attestation client's own
# activity lands outside every attested window.
set -euo pipefail
REGION="${1:?region, e.g. eastus2}"
SETTLE="${2:-120}"
SVC="${CCV_SVC:-ccvsvc}"
cd "$(dirname "$0")"

echo "== vTPM access, serving account, platform quiesce =="
sudo setfacl -m u:"$USER":rw /dev/tpmrm0 /dev/tpm0
id "$SVC" >/dev/null 2>&1 || sudo useradd --system --no-create-home --shell /usr/sbin/nologin "$SVC"
SVC_UID=$(id -u "$SVC")
for t in apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service \
         update-notifier-download.timer update-notifier-motd.timer motd-news.timer \
         sysstat-collect.timer sysstat-summary.timer man-db.timer fstrim.timer \
         e2scrub_all.timer logrotate.timer dpkg-db-backup.timer ua-timer.timer; do
  sudo systemctl stop "$t" 2>/dev/null || true
  sudo systemctl disable "$t" 2>/dev/null || true
done
sudo systemctl stop cron 2>/dev/null || true
sudo chmod -x /etc/update-motd.d/* 2>/dev/null || true

if [ "${CCV_GPU:-0}" = 1 ]; then
  echo "== GPU ready state =="
  sudo nvidia-smi conf-compute -srs 1
  nvidia-smi conf-compute -f
fi

echo "== IMA policy: written once, after boot (this image's kernel command line is inside a signed UKI) =="
# The first rules keep pseudo-filesystem reads out of FILE_CHECK only, so program launches from
# in-memory files (BPRM_CHECK) are still measured. The serving-account read rule is what makes the
# weight and configuration files, and any other file the declared stack reads, part of the log.
#
# There is deliberately no rule for files read by the administrator, though the kernel's own tcb table
# has one. On a live cloud guest the provider's agents continuously read files that are being written
# at the same moment, which IMA cannot measure and records as a violation, and a violation can never be
# approved. That would reject every run for reasons that have nothing to do with the workload. The
# coverage the scheme needs comes from the serving account's reads instead. The cost of dropping it is
# real and stated: a file read by the administrator, rather than by the serving account, is not covered.
POLICY=$(printf '%s\n' \
  'dont_measure fsmagic=0x9fa0 func=FILE_CHECK' \
  'dont_measure fsmagic=0x62656572 func=FILE_CHECK' \
  'dont_measure fsmagic=0x73636673 func=FILE_CHECK' \
  'dont_measure fsmagic=0x63677270 func=FILE_CHECK' \
  'dont_measure fsmagic=0x27e0eb func=FILE_CHECK' \
  'dont_measure fsmagic=0xde5e81e4 func=FILE_CHECK' \
  'measure func=POLICY_CHECK' \
  'measure func=BPRM_CHECK mask=MAY_EXEC' \
  'measure func=MMAP_CHECK mask=MAY_EXEC' \
  "measure func=FILE_CHECK mask=^MAY_READ uid=$SVC_UID" \
  'measure func=MODULE_CHECK')
echo "$POLICY" > ~/ima-policy-in-force.txt

# Kernel state the policy-load findings depend on (added 2026-10-07). Researcher-side record, not evidence
# a regulator receives: the command line (no ima_policy= means only the Secure Boot arch rules run before
# this write), Secure Boot, lockdown, and the build options that decide whether a policy load is measured.
IMA_ASCII=/sys/kernel/security/ima/ascii_runtime_measurements
{
  echo "uname: $(uname -r)"
  echo "cmdline: $(cat /proc/cmdline)"
  echo "secure boot: $(mokutil --sb-state 2>/dev/null || echo 'mokutil unavailable')"
  echo "lockdown: $(cat /sys/kernel/security/lockdown 2>/dev/null || echo unreadable)"
  grep -E 'CONFIG_IMA_(WRITE_POLICY|READ_POLICY|ARCH_POLICY|APPRAISE|APPRAISE_BUILD_POLICY|APPRAISE_REQUIRE_POLICY_SIGS)=|CONFIG_IMA_(WRITE_POLICY|READ_POLICY|APPRAISE_REQUIRE_POLICY_SIGS) is not set' \
    "/boot/config-$(uname -r)" 2>/dev/null || echo "kernel config unreadable"
  echo "log entries before the policy write: $(sudo cat "$IMA_ASCII" | wc -l)"
} > ~/kernel-state.txt

# CCV_FORGE_UID=<uid>: THE FORGED-POLICY DEMONSTRATION. The operator loads a policy whose first rules exempt
# one account from execution measurement, then claims the approved policy (ima-policy-in-force.txt is left
# as the approved text, which is all a regulator would ever be shown). First match wins in IMA, so these
# rules beat every later measure rule for that account. ima-policy-actually-loaded.txt is the truth, kept
# researcher-side. CCV_POLICY_LOAD=path loads the policy by absolute path instead of as text.
LOADED="$POLICY"
if [ -n "${CCV_FORGE_UID:-}" ]; then
  LOADED=$(printf '%s\n' "dont_measure func=BPRM_CHECK uid=$CCV_FORGE_UID" \
                         "dont_measure func=MMAP_CHECK uid=$CCV_FORGE_UID" "$POLICY")
fi
echo "$LOADED" > ~/ima-policy-actually-loaded.txt
if [ "${CCV_POLICY_LOAD:-text}" = path ]; then
  sudo install -m 0644 ~/ima-policy-actually-loaded.txt /etc/ima-policy-loaded
  echo /etc/ima-policy-loaded | sudo tee /sys/kernel/security/ima/policy >/dev/null
else
  printf '%s\n' "$LOADED" | sudo tee /sys/kernel/security/ima/policy >/dev/null
fi
{
  echo "policy load form: ${CCV_POLICY_LOAD:-text}; forged for uid: ${CCV_FORGE_UID:-none}"
  echo "log entries after the policy write: $(sudo cat "$IMA_ASCII" | wc -l)"
  echo "entries naming a policy file: $(sudo grep -c -E 'ima-policy|/etc/ima' "$IMA_ASCII" || true)"
  echo "second write: $(printf 'measure func=BPRM_CHECK mask=MAY_EXEC\n' | sudo tee /sys/kernel/security/ima/policy 2>&1 >/dev/null || true)"
  echo "policy file after the first load: $(ls -l /sys/kernel/security/ima/policy 2>&1 || true)"
} >> ~/kernel-state.txt
echo "policy loaded ($(wc -l < ~/ima-policy-actually-loaded.txt) rules)"; tail -5 ~/kernel-state.txt

sudo rm -rf ~/t1/work ~/t1/out ~/t1/approved  # svc-out holds files the serving account owns

echo "== warmup =="
./tier1.sh warmup 2>&1 | tail -3
echo "== settling ${SETTLE}s so the provider's in-guest agents cycle into the platform set =="
sleep "$SETTLE"
echo "== baseline =="
./tier1.sh baseline
echo "== declaration (approved reference run, as $SVC) =="
./tier1.sh declare 2>&1 | tail -3

CASES=("accept")
[ "${CCV_GPU:-0}" = 1 ] && CASES+=("undeclared-gpu --undeclared-gpu")
CASES+=("tampered --tampered" "config-changed --config-changed" \
        "undeclared-import --undeclared-import" "undeclared-exec --undeclared-exec")
# CCV_CASES overrides the list, e.g. "undeclared-gpu --undeclared-gpu|accept" for a clean pair.
if [ -n "${CCV_CASES:-}" ]; then IFS='|' read -r -a CASES <<< "$CCV_CASES"; fi
for c in "${CASES[@]}"; do
  echo "########## case: $c"
  ./tier1.sh run $c 2>&1 | grep -E '"verdict"|"undeclared_entries"|"ima_entries_checked"|"weights_in|"config_in|"rejected_by"|undeclared measurements|  /|log window' || true
done

echo "== binding every case to the platform and accelerator roots =="
for c in "${CASES[@]}"; do
  ./tier1.sh bind "${c%% *}" "$REGION" 2>&1 | grep -E "token bytes|not readable|NRAS|error" || true
done
cp ~/ima-policy-in-force.txt ~/ima-policy-actually-loaded.txt ~/kernel-state.txt ~/t1/out/
echo "== sequence done =="
