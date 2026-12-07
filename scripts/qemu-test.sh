#!/bin/bash
# Startet ein PC-Image (raw) in QEMU und prüft CoinNodeOS über die API.
# Aufruf: scripts/qemu-test.sh DISK.img MIN_PLATTEN_BYTES [VARS.fd]
set -euo pipefail
DISK="$1"; MIN="$2"; VARS="${3:-/tmp/vars-$$.fd}"
[ -f "$VARS" ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS"
ACCEL=""; [ -w /dev/kvm ] && ACCEL="-enable-kvm -cpu host"
# shellcheck disable=SC2086
qemu-system-x86_64 $ACCEL -m 4096 -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file="$VARS" \
  -drive file="$DISK",format=raw,if=virtio \
  -netdev user,id=n0,hostfwd=tcp::8080-:80 -device virtio-net-pci,netdev=n0 \
  -display none -serial file:/tmp/serial.log -pidfile /tmp/qemu.pid -daemonize
trap 'kill "$(cat /tmp/qemu.pid)" 2>/dev/null || true' EXIT
B=http://127.0.0.1:8080
for i in $(seq 1 90); do
  if curl -fsS "$B/api/auth/state" > /dev/null 2>&1; then echo "Oberfläche antwortet nach etwa $((i*5)) s"; ok=1; break; fi
  sleep 5
done
if [ "${ok:-0}" != 1 ]; then tail -n 80 /tmp/serial.log; exit 1; fi
curl -fsS "$B/" | grep -q CoinNodeOS
C=(-sS -c /tmp/jar -b /tmp/jar -H X-CNOS:1 -H Content-Type:application/json)
rm -f /tmp/jar
curl -f "${C[@]}" -X POST "$B/api/auth/setup" -d '{"password":"testtest123"}'; echo
T=0
for i in $(seq 1 24); do
  T=$(curl -f "${C[@]}" "$B/api/system" | jq '.disks[0].total')
  [ "$T" -gt "$MIN" ] && break; sleep 5
done
curl -f "${C[@]}" "$B/api/system" | jq '{model, version, disks}'
[ "$T" -gt "$MIN" ] || { echo "Systempartition nicht vergrößert ($T Bytes)"; exit 1; }
curl -f "${C[@]}" "$B/api/apps"; echo
JOB=$(curl -f "${C[@]}" -X POST "$B/api/stores/refresh" | jq -r .id)
S=running
for i in $(seq 1 36); do
  S=$(curl -f "${C[@]}" "$B/api/jobs/$JOB" | jq -r .state); [ "$S" != running ] && break; sleep 5
done
curl -f "${C[@]}" "$B/api/jobs/$JOB" | jq -c '{state, error}'
[ "$S" = "done" ]
N=$(curl -f "${C[@]}" "$B/api/catalog" | jq length); echo "Apps im Store: $N"; [ "$N" -gt 0 ]
curl -f "${C[@]}" "$B/api/tailscale" | jq -c '{installed, state}'
echo "Funktionstest bestanden"
