#!/bin/bash
# Baut die PC-Images (x86_64, UEFI) aus Debian. Läuft als root in einem privilegierten debian:trixie-Container:
#   docker run --rm --privileged -v "$PWD:/w" -w /w debian:trixie bash image/pc/build-pc.sh build/payload out
# Ergebnis:
#   coinnodeos-<v>-pc-amd64.img.xz            das System, direkt auf eine Festplatte schreibbar
#   coinnodeos-<v>-pc-installer-amd64.img.xz  USB-Stick-Installer, der das System auf eine Festplatte im PC schreibt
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

mount_chroot() {
	mount --bind /dev "$1/dev"; mount --bind /dev/pts "$1/dev/pts"
	mount -t proc proc "$1/proc"; mount -t sysfs sys "$1/sys"; mount -t tmpfs tmpfs "$1/run"
}
umount_chroot() { for m in dev/pts dev proc sys run; do umount -l "$1/$m" 2>/dev/null || true; done; }
trap 'umount_chroot "$ROOT"; umount_chroot "$WORK/installer-root"' EXIT
mount_chroot "$ROOT"
cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
printf '#!/bin/sh\nexit 101\n' > "$ROOT/usr/sbin/policy-rc.d"; chmod +x "$ROOT/usr/sbin/policy-rc.d"

cat > "$ROOT/etc/apt/sources.list" <<SRC
deb http://deb.debian.org/debian $SUITE main contrib non-free-firmware
deb http://deb.debian.org/debian $SUITE-updates main contrib non-free-firmware
deb http://security.debian.org/debian-security $SUITE-security main contrib non-free-firmware
SRC
echo coinnodeos > "$ROOT/etc/hostname"
printf '127.0.0.1\tlocalhost\n127.0.1.1\tcoinnodeos\n' > "$ROOT/etc/hosts"
printf 'LABEL=coinnodeos / ext4 defaults,noatime 0 1\nLABEL=CNOS-EFI /boot/efi vfat umask=0077,nofail 0 2\n' > "$ROOT/etc/fstab"
echo coinnodeos > "$ROOT/etc/coinnodeos-root-label"
install -d "$ROOT/boot/efi"
cp -a "$HERE/rootfs/." "$ROOT/"

chroot "$ROOT" /bin/bash -e <<'CH'
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y --no-install-recommends linux-image-amd64 initramfs-tools firmware-linux-free firmware-realtek \
  systemd-resolved openssh-server sudo locales tzdata less nano cloud-guest-utils gdisk fdisk e2fsprogs \
  firmware-iwlwifi firmware-atheros firmware-brcm80211 firmware-misc-nonfree firmware-libertas wireless-regdb \
  firmware-amd-graphics firmware-intel-graphics firmware-intel-misc console-setup keyboard-configuration \
  iputils-ping kmod netbase
echo "de_DE.UTF-8 UTF-8" > /etc/locale.gen; echo "en_US.UTF-8 UTF-8" >> /etc/locale.gen; locale-gen
echo LANG=de_DE.UTF-8 > /etc/default/locale
ln -sf /usr/share/zoneinfo/Europe/Berlin /etc/localtime
systemctl enable systemd-resolved ssh coinnodeos-firstboot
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
rm -f "$ROOT"/etc/ssh/ssh_host_*
: > "$ROOT/etc/machine-id"

# make_disk ROOTDIR ROOT-LABEL ESP-LABEL AUSGABE.img
# UEFI-Bootloader: GRUB als einzelne Datei, sucht die Systempartition über ihr Label.
make_disk() {
	local dir="$1" label="$2" esplabel="$3" img="$4" esp_mb=256 root_mb total_mb
	printf 'search --no-floppy --label %s --set=root\nset prefix=($root)/boot/grub\nconfigfile ($root)/boot/grub/grub.cfg\n' "$label" > "$WORK/grub-embed.cfg"
	grub-mkstandalone -O x86_64-efi -o "$WORK/BOOTX64.EFI" --modules="part_gpt part_msdos ext2 fat search search_label normal linux configfile echo all_video efi_gop" "boot/grub/grub.cfg=$WORK/grub-embed.cfg"
	root_mb=$(( $(du -sm "$dir" | cut -f1) * 115 / 100 + 1024 ))
	rm -f "$WORK/esp.img" "$WORK/root.img"
	truncate -s "${esp_mb}M" "$WORK/esp.img"
	mkfs.vfat -F 32 -n "$esplabel" "$WORK/esp.img"
	mmd -i "$WORK/esp.img" ::/EFI ::/EFI/BOOT
	mcopy -i "$WORK/esp.img" "$WORK/BOOTX64.EFI" ::/EFI/BOOT/BOOTX64.EFI
	truncate -s "${root_mb}M" "$WORK/root.img"
	mkfs.ext4 -q -L "$label" -d "$dir" "$WORK/root.img"
	total_mb=$(( 1 + esp_mb + root_mb + 1 ))
	rm -f "$img" "$img.xz"; truncate -s "${total_mb}M" "$img"
	sfdisk "$img" <<P
label: gpt
start=1MiB, size=${esp_mb}MiB, type=U, name="EFI"
size=${root_mb}MiB, type=L, name="$label"
P
	dd if="$WORK/esp.img" of="$img" bs=1M seek=1 conv=notrunc status=none
	dd if="$WORK/root.img" of="$img" bs=1M seek=$(( 1 + esp_mb )) conv=notrunc status=none
	xz -T0 -6 -f "$img"
	sha256sum "$img.xz" | sed "s#$(dirname "$img")/##" > "$img.xz.sha256"
}

# --- Installer vorbereiten (Kopie des Systems, braucht noch ein paar Pakete) --------------------------------------
INST="$WORK/installer-root"
umount_chroot "$ROOT"
cp -a "$ROOT" "$INST"
rm -f "$ROOT/usr/sbin/policy-rc.d"
ln -sf /run/systemd/resolve/stub-resolv.conf "$ROOT/etc/resolv.conf"

# --- System-Image ---------------------------------------------------------------------------------------------------
SYS_IMG="$OUT/coinnodeos-$VERSION-pc-amd64.img"
make_disk "$ROOT" coinnodeos CNOS-EFI "$SYS_IMG"

# --- Installer-Image ------------------------------------------------------------------------------------------------
install -m 0755 "$HERE/installer/coinnodeos-installer" "$INST/usr/local/sbin/coinnodeos-installer"
install -m 0644 "$HERE/installer/coinnodeos-installer.service" "$INST/etc/systemd/system/coinnodeos-installer.service"
echo cnos-installer > "$INST/etc/coinnodeos-root-label"
printf 'LABEL=cnos-installer / ext4 defaults,noatime 0 1\nLABEL=CNOS-INST /boot/efi vfat umask=0077,nofail 0 2\n' > "$INST/etc/fstab"
echo coinnodeos-installer > "$INST/etc/hostname"
printf '127.0.0.1\tlocalhost\n127.0.1.1\tcoinnodeos-installer\n' > "$INST/etc/hosts"
install -d "$INST/opt/coinnodeos-installer"
cp "$SYS_IMG.xz" "$INST/opt/coinnodeos-installer/coinnodeos.img.xz"
mount_chroot "$INST"
rm -f "$INST/etc/resolv.conf"; cp /etc/resolv.conf "$INST/etc/resolv.conf"
chroot "$INST" bash -e -c '
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends whiptail pv efibootmgr gdisk jq > /dev/null
systemctl disable coinnoded.service docker.service docker.socket containerd.service tailscaled.service coinnodeos-firstboot.service ssh.service avahi-daemon.service
systemctl enable coinnodeos-installer.service
systemctl mask getty@tty1.service
/usr/local/sbin/coinnodeos-grub-cfg
apt-get clean; rm -rf /var/lib/apt/lists/*'
umount_chroot "$INST"
rm -f "$INST/usr/sbin/policy-rc.d"
ln -sf /run/systemd/resolve/stub-resolv.conf "$INST/etc/resolv.conf"
make_disk "$INST" cnos-installer CNOS-INST "$OUT/coinnodeos-$VERSION-pc-installer-amd64.img"
trap - EXIT
ls -la "$OUT"
