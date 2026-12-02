#!/bin/bash
# B12 (2026-10-09): on a Google confidential VM, does an IMA event move only the vTPM's PCR 10, leaving the
# hardware-reported registers (TDX RTMRs, the SEV-SNP report) unchanged? And who issued the vTPM AK certificate?
# Runs once as root from the startup-script metadata; everything goes to the serial console with a "B12" prefix.
set -u
B=/root/b12; mkdir -p "$B"; cd "$B" || exit 1
out() { echo "B12 $*"; }
blob() { out "BEGIN $1"; base64 -w 76 "$2" | sed 's/^/B12 | /'; out "END $1"; }
if [ -e "$B/done" ]; then out "already ran; not repeating"; exit 0; fi

out "start $(date -u +%FT%TZ)"
out "uname $(uname -r)"
out "cmdline $(cat /proc/cmdline)"
grep -E 'CONFIG_IMA(_WRITE_POLICY|_READ_POLICY|_ARCH_POLICY|_APPRAISE|_DEFAULT_HASH)?[= ]|CONFIG_TDX_GUEST_DRIVER|CONFIG_SEV_GUEST|CONFIG_TSM_REPORTS' "/boot/config-$(uname -r)" | sed 's/^/B12 kconfig /'
dmesg | grep -iE 'Memory Encryption Features active|tdx|sev-snp|SEV-SNP' | head -20 | sed 's/^/B12 dmesg /'
ls -l /dev/sev-guest /dev/tdx_guest /dev/tpm0 /dev/tpmrm0 2>&1 | sed 's/^/B12 dev /'
ls /sys/class/misc/tdx_guest/ /sys/devices/virtual/misc/tdx_guest/measurements 2>&1 | sed 's/^/B12 tdxsysfs /'

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq >/dev/null 2>&1; apt-get install -y -qq tpm2-tools >/dev/null 2>&1
out "tpm2-tools $(tpm2_pcrread --version 2>&1 | head -1)"

# The vTPM's certificates (go-tpm-tools' GCE indices: EK RSA 0x01c00002, EK ECC 0x01c0000a,
# AK cert RSA 0x01c10000, AK cert ECC 0x01c10002).
tpm2_nvreadpublic 2>&1 | grep -E '^0x' | sed 's/^/B12 nvindex /'
for ix in 0x01c00002 0x01c0000a 0x01c10000 0x01c10002; do
  if tpm2_nvread "$ix" -o "nv-$ix.der" >/dev/null 2>&1; then
    openssl x509 -inform der -in "nv-$ix.der" -noout -subject -issuer -dates -serial 2>&1 | sed "s/^/B12 cert $ix /"
    blob "nv-$ix.der" "nv-$ix.der"
  else
    out "cert $ix not readable"
  fi
done

# Hardware-reported state: the full SNP report (configfs-tsm, fixed report data), or the TDREPORT (ioctl).
cat > hw.py <<'EOF'
import fcntl, os, sys
tag = sys.argv[1]
if os.path.exists('/dev/tdx_guest'):
    buf = bytearray(64 + 1024)                      # struct tdx_report_req: reportdata[64], tdreport[1024]
    fd = os.open('/dev/tdx_guest', os.O_RDWR)
    fcntl.ioctl(fd, 0xC4405401, buf)                 # TDX_CMD_GET_REPORT0 = _IOWR('T', 1, 1088 bytes)
    open(f'tdreport-{tag}.bin', 'wb').write(bytes(buf[64:]))
    td = bytes(buf[64:])
    info = td[512:]
    print('B12 tdx', tag, 'MRTD', info[16:64].hex())
    for i in range(4):
        print('B12 tdx', tag, f'RTMR{i}', info[208 + 48 * i: 256 + 48 * i].hex())
else:
    d = f'/sys/kernel/config/tsm/report/b12-{tag}'
    os.makedirs(d, exist_ok=True)
    open(f'{d}/inblob', 'wb').write(b'B12-invariance'.ljust(64, b'\0'))
    rep = open(f'{d}/outblob', 'rb').read()
    open(f'snpreport-{tag}.bin', 'wb').write(rep)
    print('B12 snp', tag, 'provider', open(f'{d}/provider').read().strip(), 'len', len(rep))
    print('B12 snp', tag, 'version', int.from_bytes(rep[0:4], 'little'), 'vmpl', int.from_bytes(rep[0x30:0x34], 'little'))
    print('B12 snp', tag, 'MEASUREMENT', rep[0x90:0xC0].hex())
    print('B12 snp', tag, 'HOST_DATA', rep[0xC0:0xE0].hex())
EOF
mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config

snap() {
  out "pcr $1 $(tpm2_pcrread sha256:10 2>&1 | grep -E '10 *:' | tr -s ' ')"
  python3 hw.py "$1" 2>&1 | sed 's/^\(B12 \)\?/B12 /; s/^B12 B12 /B12 /'
  out "imalog $1 entries $(wc -l < /sys/kernel/security/ima/ascii_runtime_measurements)"
}

snap 0-boot
POL='dont_measure fsmagic=0x9fa0 func=FILE_CHECK
dont_measure fsmagic=0x62656572 func=FILE_CHECK
dont_measure fsmagic=0x73636673 func=FILE_CHECK
dont_measure fsmagic=0x63677270 func=FILE_CHECK
dont_measure fsmagic=0x27e0eb func=FILE_CHECK
dont_measure fsmagic=0xde5e81e4 func=FILE_CHECK
measure func=POLICY_CHECK
measure func=BPRM_CHECK mask=MAY_EXEC
measure func=MMAP_CHECK mask=MAY_EXEC
measure func=FILE_CHECK mask=^MAY_READ uid=997
measure func=MODULE_CHECK'
printf '%s\n' "$POL" > policy.txt
if printf '%s\n' "$POL" > /sys/kernel/security/ima/policy; then out "policy loaded (this project's run policy, as text)"; else out "policy write FAILED"; fi
sleep 2
snap 1-policy

# The unapproved binary: /usr/bin/true with a unique trailer, so its digest is in no approved set.
cp /usr/bin/true "$B/unapproved-b12"; printf 'B12-%s' "$(date +%s%N)" >> "$B/unapproved-b12"; chmod +x "$B/unapproved-b12"
out "unapproved sha256 $(sha256sum "$B/unapproved-b12" | cut -d' ' -f1)"
sleep 2
snap 2-before-exec
"$B/unapproved-b12"; out "unapproved exit $?"
sleep 2
snap 3-after-exec
grep unapproved-b12 /sys/kernel/security/ima/ascii_runtime_measurements | sed 's/^/B12 logentry /'

cp /sys/kernel/security/ima/binary_runtime_measurements ima.bin
tpm2_pcrread sha256:0,1,2,3,4,5,6,7,8,9,10 > pcrs.txt 2>&1; sed 's/^/B12 pcrs /' pcrs.txt
for f in snpreport-*.bin tdreport-*.bin ima.bin; do [ -e "$f" ] && blob "$f" "$f"; done
touch "$B/done"
out "DONE $(date -u +%FT%TZ)"
