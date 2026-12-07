#!/bin/bash -e
# Läuft auf dem Bau-Rechner: kopiert die vorbereiteten Dateien (files/payload) ins Image und richtet sie im chroot ein.
rm -rf "${ROOTFS_DIR}/opt/coinnodeos-src"
install -d "${ROOTFS_DIR}/opt/coinnodeos-src"
cp -a files/payload/. "${ROOTFS_DIR}/opt/coinnodeos-src/"

on_chroot << EOF2
bash /opt/coinnodeos-src/image/provision.sh pi
usermod -aG docker "${FIRST_USER_NAME}"
# Beim ersten SSH-Login muss das Standardpasswort geändert werden.
chage -d 0 "${FIRST_USER_NAME}"
EOF2
