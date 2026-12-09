#!/bin/bash
# Richtet CoinNodeOS in einem frischen Debian- oder Raspberry-Pi-OS-System ein. Läuft im chroot beim Image-Bau.
# Aufruf: provision.sh pi|pc   (Quellen liegen unter /opt/coinnodeos-src)
set -euo pipefail
TARGET="${1:?pi oder pc}"
SRC=/opt/coinnodeos-src
export DEBIAN_FRONTEND=noninteractive
. /etc/os-release
CODENAME="$VERSION_CODENAME"
ARCH="$(dpkg --print-architecture)"

apt-get update
apt-get install -y --no-install-recommends ca-certificates curl gnupg git python3 python3-venv avahi-daemon iproute2 jq \
  rsync gdisk parted e2fsprogs exfatprogs dosfstools \
  network-manager wpasupplicant iw rfkill \
  cage cog fonts-dejavu-core libpam-systemd dbus-user-session libgl1-mesa-dri libegl-mesa0 xcursor-themes

# Docker (offizielles Repository) und Tailscale (offizielles Repository)
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$ARCH signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $CODENAME stable" > /etc/apt/sources.list.d/docker.list
curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.noarmor.gpg" -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.tailscale-keyring.list" -o /etc/apt/sources.list.d/tailscale.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin tailscale

# CoinNodeOS selbst: /opt/coinnodeos/versions/<version>, "current" zeigt auf die aktive Version (für Updates und Rückweg)
V="$(cat "$SRC/VERSION")"
rm -rf /opt/coinnodeos
install -d "/opt/coinnodeos/versions/$V" /var/lib/coinnodeos
cp -a "$SRC/backend" "$SRC/web" "$SRC/image" "$SRC/VERSION" "/opt/coinnodeos/versions/$V/"
ln -sfn "versions/$V" /opt/coinnodeos/current
python3 -m venv /opt/coinnodeos/venv
/opt/coinnodeos/venv/bin/pip install --no-cache-dir -r /opt/coinnodeos/current/backend/requirements.txt
cp -a "$SRC/image/rootfs/." /
chmod 755 /usr/local/sbin/coinnodeos-*   # Ausführungsrechte gehen über Build-Artefakte verloren
chmod 700 /var/lib/coinnodeos

systemctl enable docker.service containerd.service tailscaled.service avahi-daemon.service coinnoded.service NetworkManager.service coinnodeos-apps.service
systemctl disable coinnodeos-kiosk.service 2>/dev/null || true   # Kiosk ab Werk aus
# Benutzer für den Kiosk: Zugriff auf Grafik und Eingabe
/usr/local/sbin/coinnodeos-kiosk-user
# Deutsche Sprachumgebung muss vorhanden sein (für den Kiosk)
if [ -f /etc/locale.gen ] && command -v locale-gen >/dev/null; then
  sed -i 's/^# *de_DE.UTF-8 UTF-8/de_DE.UTF-8 UTF-8/' /etc/locale.gen
  grep -q '^de_DE.UTF-8' /etc/locale.gen || echo 'de_DE.UTF-8 UTF-8' >> /etc/locale.gen
  locale-gen
fi
# Deutsche Tastatur am Gerät (Textkonsole und Kiosk)
cat > /etc/default/keyboard <<'KB'
XKBMODEL="pc105"
XKBLAYOUT="de"
XKBVARIANT=""
XKBOPTIONS=""
BACKSPACE="guess"
KB

if [ "$TARGET" = pi ]; then
  # 4-KB-Kernel: das offizielle eCash-Programm (jemalloc) stürzt mit den 16-KB-Seiten des Pi-5-Kernels ab.
  CFG=/boot/firmware/config.txt
  if [ -f "$CFG" ] && ! grep -q '^kernel=kernel8.img' "$CFG"; then
    printf '\n[all]\n# CoinNodeOS: 4-KB-Kernel\nkernel=kernel8.img\n' >> "$CFG"
  fi
  # Speicher-Statistik für Container (RAM pro App)
  CMD=/boot/firmware/cmdline.txt
  if [ -f "$CMD" ] && ! grep -q 'cgroup_enable=memory' "$CMD"; then
    sed -i '1 s/$/ cgroup_enable=memory cgroup_memory=1/' "$CMD"
  fi
fi

apt-get clean
rm -rf /var/lib/apt/lists/* "$SRC"
echo "CoinNodeOS $V eingerichtet ($TARGET)"
