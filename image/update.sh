#!/bin/bash
# Läuft beim Update von CoinNodeOS als root: übernimmt Systemdateien der neuen Version und ergänzt fehlende Pakete.
# Aufruf: update.sh /opt/coinnodeos/versions/<version>
set -euo pipefail
T="${1:?Versionsordner}"
cp -a "$T/image/rootfs/." /
systemctl daemon-reload
NEED=()
for p in rsync gdisk parted e2fsprogs exfatprogs dosfstools jq network-manager wpasupplicant iw rfkill cage cog fonts-dejavu-core libpam-systemd dbus-user-session libgl1-mesa-dri libegl-mesa0; do
  dpkg -s "$p" >/dev/null 2>&1 || NEED+=("$p")
done
if [ "${#NEED[@]}" -gt 0 ]; then
  apt-get update -qq
  DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends "${NEED[@]}"
fi
echo "Systemdateien von $(cat "$T/VERSION") übernommen"
