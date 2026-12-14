#!/bin/sh
# Baut unser QEMU und legt es dorthin, wo das Hilfsprogramm es findet: ~/glappa-vms/qemu-FASSUNG/. Braucht Docker (unter
# Windows in WSL). Daneben entsteht qemu-FASSUNG.tar, das gehoert in ein GitHub-Release (FERTIG in tools/vmturbo.py).
set -e
cd "$(dirname "$0")/.."
docker build -t glappa-qemu -f glappa-qemu/Dockerfile .
ziel=${ZIEL:-$HOME/glappa-vms}; mkdir -p "$ziel"
tmp=$(mktemp -d)
id=$(docker create glappa-qemu x); docker export "$id" | tar -x -C "$tmp" --exclude=dev --exclude=proc --exclude=sys --exclude=etc --exclude=.dockerenv; docker rm "$id" >/dev/null
v=$(sha256sum "$tmp/qemu-system-x86_64" "$tmp/qemu" | sha256sum | cut -c1-12)
tar --format=ustar --owner=0 --group=0 --numeric-owner --sort=name --mtime='2026-12-14 12:00Z' -I 'xz -T0' -cf "$ziel/qemu-$v.tar" -C "$tmp" .
rm -rf "$ziel/qemu-$v"; mv "$tmp" "$ziel/qemu-$v"; chmod 755 "$ziel/qemu-$v"
echo "$v" > "$ziel/qemu.aktuell"
"$ziel/qemu-$v/qemu" --version | head -1
sha256sum "$ziel/qemu-$v.tar"; du -m "$ziel/qemu-$v.tar" | cut -f1
