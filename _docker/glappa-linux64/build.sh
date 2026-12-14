#!/bin/sh
# Baut das Glappa-Linux 64 und legt Kernel und initramfs nach term/vm64/. Braucht nur Docker.
set -e
cd "$(dirname "$0")"
tmp=$(mktemp -d)
docker build -t glappa-linux64 .
id=$(docker create glappa-linux64 x)
docker cp "$id:/" "$tmp"
docker rm "$id" >/dev/null
mkdir -p "${OUT:-../../term/vm64}"
cp "$tmp/kernel.bin" "$tmp/initrd.bin" "${OUT:-../../term/vm64}/"
rm -rf "$tmp"
ls -l "${OUT:-../../term/vm64}"
