#!/bin/bash
# Startet ein PC-Image (raw) in QEMU und prüft CoinNodeOS über die API.
# Aufruf: scripts/qemu-test.sh DISK.img MIN_PLATTEN_BYTES [VARS.fd] [EXTRA.img]
# Mit EXTRA.img wird ein zweites Laufwerk angehängt und über die API formatiert, eingebunden und ausgeworfen.
set -euo pipefail
DISK="$1"; MIN="$2"; VARS="${3:-}"; VARS="${VARS:-/tmp/vars-$$.fd}"; EXTRA="${4:-}"
EXTRA_ARGS=""; [ -n "$EXTRA" ] && EXTRA_ARGS="-drive file=$EXTRA,format=raw,if=virtio"
[ -f "$VARS" ] || cp /usr/share/OVMF/OVMF_VARS_4M.fd "$VARS"
ACCEL=""; [ -w /dev/kvm ] && ACCEL="-enable-kvm -cpu host"
# shellcheck disable=SC2086
qemu-system-x86_64 $ACCEL -m 4096 -smp 2 \
  -drive if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd \
  -drive if=pflash,format=raw,file="$VARS" \
  -drive file="$DISK",format=raw,if=virtio $EXTRA_ARGS \
  -netdev user,id=n0,hostfwd=tcp::8080-:80 -device virtio-net-pci,netdev=n0 \
  -vga virtio -display none -monitor unix:/tmp/qmon,server,nowait -qmp unix:/tmp/qmp,server,nowait \
  -device qemu-xhci -device usb-tablet \
  -serial file:/tmp/serial.log -pidfile /tmp/qemu.pid -daemonize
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
if [ -n "$EXTRA" ]; then
  echo "Laufwerkstest mit /dev/vdb"
  curl -f "${C[@]}" "$B/api/drives" | jq -c '.drives[] | {path, system, size}'
  JOB=$(curl -f "${C[@]}" -X POST "$B/api/drives/format" -d '{"path":"/dev/vdb","label":"nodes","confirm":"/dev/vdb"}' | jq -r .id)
  for i in $(seq 1 60); do
    S=$(curl -f "${C[@]}" "$B/api/jobs/$JOB" | jq -r .state); [ "$S" != running ] && break; sleep 3
  done
  curl -f "${C[@]}" "$B/api/jobs/$JOB" | jq -c '{state, error, log}'
  [ "$S" = "done" ]
  UUID=$(curl -f "${C[@]}" "$B/api/drives" | jq -r '.drives[] | select(.path=="/dev/vdb") | .partitions[0].uuid')
  MP=$(curl -f "${C[@]}" "$B/api/drives" | jq -r '.drives[] | select(.path=="/dev/vdb") | .partitions[0].mountpoint')
  echo "UUID $UUID eingebunden unter $MP"
  [ "$MP" = "/mnt/coinnodeos/$UUID" ]
  curl -f "${C[@]}" -X POST "$B/api/settings/app-data-drive" -d "{\"uuid\":\"$UUID\"}"; echo
  curl -f "${C[@]}" -X POST "$B/api/settings/app-data-drive" -d '{"uuid":null}'; echo
  curl -f "${C[@]}" -X POST "$B/api/drives/$UUID/unmount" -d '{"forget":false}'; echo
  MP2=$(curl -f "${C[@]}" "$B/api/drives" | jq -r '.drives[] | select(.path=="/dev/vdb") | .partitions[0].mountpoint')
  [ "$MP2" = "null" ]
  curl -f "${C[@]}" -X POST "$B/api/drives/$UUID/mount" -d '{"auto_mount":true}'; echo
  echo "Laufwerkstest bestanden"
fi
if [ "${KIOSK:-0}" = 1 ]; then
  echo "Kiosk-Test"
  curl -f "${C[@]}" "$B/api/kiosk" | jq -c .
  curl -s "${C[@]}" -X POST "$B/api/kiosk/enabled" -d '{"on":true}'; echo
  sleep 60
  curl -f "${C[@]}" "$B/api/kiosk" | jq -c . | tee /tmp/kiosk.json
  python3 - <<'PY'
import socket, time
s = socket.socket(socket.AF_UNIX); s.connect("/tmp/qmon"); time.sleep(0.5); s.recv(4096)
s.sendall(b"screendump /tmp/kiosk.ppm\n"); time.sleep(2); s.close()
PY
  ls -la /tmp/kiosk.ppm || true
  python3 - <<'PY' || true
d = open("/tmp/kiosk.ppm", "rb").read()
px = d[d.index(b"255\n") + 4:]
n = len(set(px[i:i + 3] for i in range(0, len(px), 3 * 97)))
print("Kiosk-Bild: verschiedene Farbwerte", n)
open("/tmp/kiosk-colors", "w").write(str(n))
PY
  curl -fs "${C[@]}" "$B/api/diagnostics" | sed -n '/^Kiosk/,$p' || true
  echo "Klicktest: Sprache im Kiosk mit der Maus umschalten"
  python3 - <<'PY'
import json, socket, time

def shot(path):
    s = socket.socket(socket.AF_UNIX); s.connect("/tmp/qmon"); time.sleep(0.3); s.recv(4096)
    s.sendall(f"screendump {path}\n".encode()); time.sleep(2); s.close()
    d = open(path, "rb").read()
    head = d.split(b"\n", 3)
    w, h = map(int, head[1].split()); px = head[3]
    return w, h, px

def pressed(w, h, px):
    # Hintergrund des gedrückten Sprachknopfs: #2a2270
    xs, ys = [], []
    for y in range(0, h // 2):
        row = px[y * w * 3:(y + 1) * w * 3]
        for x in range(w):
            if row[x * 3:x * 3 + 3] == b"\x2a\x22\x70":
                xs.append(x); ys.append(y)
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)

def click(x, y, w, h):
    q = socket.socket(socket.AF_UNIX); q.connect("/tmp/qmp"); f = q.makefile("rw")
    f.readline()
    def cmd(c, a=None):
        f.write(json.dumps({"execute": c, **({"arguments": a} if a else {})}) + "\n"); f.flush()
        while True:
            r = json.loads(f.readline())
            if "return" in r or "error" in r:
                return r
    cmd("qmp_capabilities")
    ax = lambda a, v: {"type": "abs", "data": {"axis": a, "value": v}}
    cmd("input-send-event", {"events": [ax("x", int(x * 32767 / w)), ax("y", int(y * 32767 / h))]})
    time.sleep(0.5)
    cmd("input-send-event", {"events": [{"type": "btn", "data": {"down": True, "button": "left"}}]})
    time.sleep(0.15)
    cmd("input-send-event", {"events": [{"type": "btn", "data": {"down": False, "button": "left"}}]})
    q.close()

w, h, px = shot("/tmp/k1.ppm")
b = pressed(w, h, px)
print("Bildschirm", w, "x", h, "gedrückter Sprachknopf", b)
if b:
    bw = b[2] - b[0] + 1
    ok = False
    for tx in (b[0] - bw // 2 - 2, b[2] + bw // 2 + 2):   # erst links, dann rechts vom gedrückten Knopf
        click(tx, (b[1] + b[3]) // 2, w, h)
        time.sleep(3)
        w, h, px2 = shot("/tmp/k2.ppm")
        b2 = pressed(w, h, px2)
        print("Klick bei x =", tx, "danach gedrückt:", b2)
        if b2 and b2 != b:
            ok = True
            break
    print("KLICK-OK" if ok else "KLICK-OHNE-WIRKUNG")
    open("/tmp/kiosk-click", "w").write("ok" if ok else "")
PY
  grep -q ok /tmp/kiosk-click 2>/dev/null || { echo "Klicks im Kiosk wirken nicht"; exit 1; }
  curl -fs "${C[@]}" "$B/api/diagnostics" | grep "Kiosk:" | tail -25 || true
  grep -q '"active":true' /tmp/kiosk.json || { echo "Kiosk läuft nicht"; exit 1; }
  [ "$(cat /tmp/kiosk-colors 2>/dev/null || echo 0)" -gt 10 ] || { echo "Kiosk-Bild ist leer"; exit 1; }
fi
# Dienst, der Apps sauber beendet und startet, muss laufen
for i in $(seq 1 30); do
  curl -fs "${C[@]}" "$B/api/diagnostics" | grep -q "Apps-Dienst (sauberes Herunterfahren): active" && break
  sleep 2
done
curl -fs "${C[@]}" "$B/api/diagnostics" | grep "Apps-Dienst" || true
curl -fs "${C[@]}" "$B/api/diagnostics" | grep -q "Apps-Dienst (sauberes Herunterfahren): active" || { echo "Apps-Dienst läuft nicht"; exit 1; }
echo "Funktionstest bestanden"
