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
  rsync gdisk parted e2fsprogs exfatprogs dosfstools

# Docker (offizielles Repository) und Tailscale (offizielles Repository)
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/debian/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=$ARCH signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/debian $CODENAME stable" > /etc/apt/sources.list.d/docker.list
curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.noarmor.gpg" -o /usr/share/keyrings/tailscale-archive-keyring.gpg
curl -fsSL "https://pkgs.tailscale.com/stable/debian/$CODENAME.tailscale-keyring.list" -o /etc/apt/sources.list.d/tailscale.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin tailscale

# CoinNodeOS selbst
rm -rf /opt/coinnodeos
install -d /opt/coinnodeos /var/lib/coinnodeos
cp -a "$SRC/backend" /opt/coinnodeos/backend
cp -a "$SRC/web" /opt/coinnodeos/web
cp "$SRC/VERSION" /opt/coinnodeos/VERSION
python3 -m venv /opt/coinnodeos/venv
/opt/coinnodeos/venv/bin/pip install --no-cache-dir -r /opt/coinnodeos/backend/requirements.txt
cp -a "$SRC/image/rootfs/." /
chmod 700 /var/lib/coinnodeos

systemctl enable docker.service containerd.service tailscaled.service avahi-daemon.service coinnoded.service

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
echo "CoinNodeOS $(cat /opt/coinnodeos/VERSION) eingerichtet ($TARGET)"
