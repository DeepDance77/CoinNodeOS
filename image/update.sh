#!/bin/bash
# Läuft beim Update von CoinNodeOS als root: übernimmt Systemdateien der neuen Version und ergänzt fehlende Pakete.
# Aufruf: update.sh /opt/coinnodeos/versions/<version>
set -euo pipefail
T="${1:?Versionsordner}"
cp -a "$T/image/rootfs/." /
chmod 755 /usr/local/sbin/coinnodeos-*
systemctl daemon-reload
NEED=()
for p in rsync gdisk parted e2fsprogs exfatprogs dosfstools jq network-manager wpasupplicant iw rfkill cage cog fonts-dejavu-core libpam-systemd dbus-user-session libgl1-mesa-dri libegl-mesa0 keyboard-configuration console-setup xcursor-themes; do
  dpkg -s "$p" >/dev/null 2>&1 || NEED+=("$p")
done
if [ "${#NEED[@]}" -gt 0 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${NEED[@]}"
  touch /run/coinnodeos-reboot-required   # neue Systempakete wirken sicher erst nach einem Neustart
fi
/usr/local/sbin/coinnodeos-kiosk-user
# Apps beim Herunterfahren sauber beenden und beim Hochfahren starten (gestartet wird der Dienst von der neuen Oberfläche)
systemctl enable coinnodeos-apps.service 2>/dev/null || true
systemctl reload docker.service 2>/dev/null || true   # längere Zeit zum Beenden der Container
# Zuklappen und Standby abschalten (Server): logind liest die neue Einstellung per HUP, ohne Sitzungen zu beenden
systemctl kill -s HUP systemd-logind.service 2>/dev/null || true
# Deutsche Tastatur, wenn noch keine oder die englische Vorgabe eingestellt ist
if ! grep -qs '^XKBLAYOUT=' /etc/default/keyboard || grep -qsE '^XKBLAYOUT="?(us|gb)"?$' /etc/default/keyboard; then
  printf 'XKBMODEL="pc105"\nXKBLAYOUT="de"\nXKBVARIANT=""\nXKBOPTIONS=""\nBACKSPACE="guess"\n' > /etc/default/keyboard
  setupcon -k --force 2>/dev/null || true
fi
if systemctl is-enabled -q coinnodeos-kiosk.service 2>/dev/null; then systemctl restart --no-block coinnodeos-kiosk.service || true; fi
echo "Systemdateien von $(cat "$T/VERSION") übernommen"
