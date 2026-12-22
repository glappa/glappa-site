#!/bin/sh
# Baut den Tor-Router der schnellen VMs (Dockerfile daneben) und legt ihn dorthin, wo das Hilfsprogramm ihn findet:
# ~/glappa-vms/basis/torweg-<fassung>/ (vmlinuz, initramfs). Braucht Docker (unter Windows in WSL). BASIS=... baut
# woandershin (zum Testen, dann sieht ihn das Hilfsprogramm noch nicht). Fuers Release: die Dateien des Ordners ohne
# Ordner in torweg-<fassung>.tar packen, hochladen, FERTIG in tools/vmturbo.py anpassen.
set -e
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
docker build -t glappa-torweg -f glappa-torweg/Dockerfile .
id=$(docker create glappa-torweg x)
docker cp "$id:/" "$tmp"
docker rm "$id" >/dev/null
v=$(cat "$tmp/vmlinuz" "$tmp/initramfs" | sha256sum | cut -c1-12)
ziel=${BASIS:-$HOME/glappa-vms/basis}
mkdir -p "$ziel/torweg-$v"
cp "$tmp/vmlinuz" "$tmp/initramfs" "$tmp/kann" "$tmp/SHA256SUMS" "$ziel/torweg-$v/"
echo "$v" > "$ziel/torweg.aktuell"
rm -rf "$tmp"
ls -l "$ziel/torweg-$v"
