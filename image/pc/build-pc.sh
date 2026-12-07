#!/bin/bash
# Baut das PC-Image (x86_64, UEFI) aus Debian. Läuft als root in einem privilegierten debian:trixie-Container:
#   docker run --rm --privileged -v "$PWD:/w" -w /w debian:trixie bash image/pc/build-pc.sh build/payload out
# Es werden keine Loop-Geräte gebraucht: die Dateisysteme entstehen aus Ordnern (mkfs.ext4 -d, mtools) und werden
# danach an die richtige Stelle der Image-Datei geschrieben.
set -euo pipefail
PAYLOAD="$(realpath "${1:?Payload-Ordner}")"
OUT="$(realpath -m "${2:?Ausgabe-Ordner}")"
SUITE=trixie
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK=/tmp/cnos-pc
ROOT="$WORK/rootfs"
VERSION="$(cat "$PAYLOAD/VERSION")"

apt-get update
apt-get install -y --no-install-recommends debootstrap e2fsprogs dosfstools mtools fdisk xz-utils grub-efi-amd64-bin grub-common ca-certificates

rm -rf "$WORK"; mkdir -p "$ROOT" "$OUT"
debootstrap --variant=minbase --include=systemd,systemd-sysv,dbus,udev,ca-certificates "$SUITE" "$ROOT" http://deb.debian.org/debian

cleanup() { for m in dev/pts dev proc sys run; do umount -l "$ROOT/$m" 2>/dev/null || true; done; }
trap cleanup EXIT
mount --bind /dev "$ROOT/dev"; mount --bind /dev/pts "$ROOT/dev/pts"
mount -t proc proc "$ROOT/proc"; mount -t sysfs sys "$ROOT/sys"; mount -t tmpfs tmpfs "$ROOT/run"
cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$ROOT/usr/sbin/policy-rc.d"; chmod +x "$ROOT/usr/sbin/policy-rc.d"

cat > "$ROOT/etc/apt/sources.list" <<SRC
deb http://deb.debian.org/debian $SUITE main contrib non-free-firmware
deb http://deb.debian.org/debian $SUITE-updates main contrib non-free-firmware
deb http://security.debian.org/debian-security $SUITE-security main contrib non-free-firmware
SRC
echo coinnodeos > "$ROOT/etc/hostname"
printf '127.0.0.1\tlocalhost\n127.0.1.1\tcoinnodeos\n' > "$ROOT/etc/hosts"
printf 'LABEL=coinnodeos / ext4 defaults,noatime 0 1\nLABEL=EFI /boot/efi vfat umask=0077 0 2\n' > "$ROOT/etc/fstab"
install -d "$ROOT/boot/efi"
cp -a "$HERE/rootfs/." "$ROOT/"

chroot "$ROOT" /bin/bash -e <<'CH'
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends linux-image-amd64 initramfs-tools firmware-linux-free firmware-realtek \
  systemd-resolved openssh-server sudo locales tzdata less nano cloud-guest-utils gdisk fdisk e2fsprogs \
  iputils-ping kmod netbase
echo "de_DE.UTF-8 UTF-8" > /etc/locale.gen; echo "en_US.UTF-8 UTF-8" >> /etc/locale.gen; locale-gen
echo LANG=de_DE.UTF-8 > /etc/default/locale
ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
systemctl enable systemd-networkd systemd-resolved ssh coinnodeos-firstboot
useradd -m -s /bin/bash -G sudo coinnode
echo 'coinnode:coinnode' | chpasswd
chage -d 0 coinnode
/usr/local/sbin/coinnodeos-grub-cfg
CH

install -d "$ROOT/opt/coinnodeos-src"
cp -a "$PAYLOAD/." "$ROOT/opt/coinnodeos-src/"
chroot "$ROOT" bash /opt/coinnodeos-src/image/provision.sh pc
chroot "$ROOT" usermod -aG docker coinnode

# Aufräumen: keine gemeinsamen SSH-Schlüssel und keine gemeinsame Machine-ID in allen Images
rm -f "$ROOT"/etc/ssh/ssh_host_* "$ROOT/usr/sbin/policy-rc.d"
: > "$ROOT/etc/machine-id"
ln -sf /run/systemd/resolve/stub-resolv.conf "$ROOT/etc/resolv.conf"
cleanup; trap - EXIT

# UEFI-Bootloader: GRUB als einzelne Datei, sucht die Systempartition über das Label "coinnodeos"
cat > "$WORK/grub-embed.cfg" <<'G'
search --no-floppy --label coinnodeos --set=root
set prefix=($root)/boot/grub
configfile ($root)/boot/grub/grub.cfg
G
grub-mkstandalone -O x86_64-efi -o "$WORK/BOOTX64.EFI" --modules="part_gpt ext2 fat search search_label normal linux configfile echo" "boot/grub/grub.cfg=$WORK/grub-embed.cfg"

ESP_MB=256
ROOT_MB=$(( $(du -sm "$ROOT" | cut -f1) * 115 / 100 + 1024 ))
truncate -s "${ESP_MB}M" "$WORK/esp.img"
mkfs.vfat -F 32 -n EFI "$WORK/esp.img"
mmd -i "$WORK/esp.img" ::/EFI ::/EFI/BOOT
mcopy -i "$WORK/esp.img" "$WORK/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI
truncate -s "${ROOT_MB}M" "$WORK/root.img"
mkfs.ext4 -q -L coinnodeos -d "$ROOT" "$WORK/root.img"

IMG="$OUT/coinnodeos-$VERSION-pc-amd64.img"
TOTAL_MB=$(( 1 + ESP_MB + ROOT_MB + 1 ))
rm -f "$IMG"; truncate -s "${TOTAL_MB}M" "$IMG"
sfdisk "$IMG" <<P
label: gpt
start=1MiB, size=${ESP_MB}MiB, type=U, name="EFI"
size=${ROOT_MB}MiB, type=L, name="coinnodeos"
P
dd if="$WORK/esp.img" of="$IMG" bs=1M seek=1 conv=notrunc status=none
dd if="$WORK/root.img" of="$IMG" bs=1M seek=$(( 1 + ESP_MB )) conv=notrunc status=none
xz -T0 -6 -f "$IMG"
sha256sum "$IMG.xz" | sed "s#$OUT/##" > "$IMG.xz.sha256"
ls -la "$OUT"
