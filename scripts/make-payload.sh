#!/bin/bash
# Stellt alles zusammen, was ins Image kommt: Backend, gebaute Oberfläche, Image-Dateien. Erwartet frontend/dist.
set -euo pipefail
OUT="${1:?Zielordner}"
rm -rf "$OUT"; mkdir -p "$OUT"
cp VERSION "$OUT/"
mkdir -p "$OUT/backend"
cp -a backend/coinnoded backend/requirements.txt "$OUT/backend/"
find "$OUT/backend" -name __pycache__ -prune -exec rm -rf {} +
cp -a frontend/dist "$OUT/web"
mkdir -p "$OUT/image"
cp -a image/provision.sh image/update.sh image/rootfs "$OUT/image/"
echo "Payload in $OUT"
