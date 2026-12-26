#!/bin/sh
# Baut Glappa-Linux (64-Bit) (das schnelle, fuer QEMU auf dem PC, tools/vmturbo.py) und legt es dorthin,
# wo das Hilfsprogramm es findet: ~/glappa-vms/basis/glappa64-<fassung>/. Braucht Docker (unter
# Windows in WSL). Jede Fassung bekommt einen eigenen Ordner: VMs, deren Platte auf einer aelteren
# Grundplatte aufbaut, laufen damit weiter. Die neueste steht in ~/glappa-vms/basis/glappa64.aktuell.
# Zum Veroeffentlichen: ./build.sh --pull --no-cache, sonst nimmt Docker Firefox und die uebrigen Pakete vom letzten Bau.
set -e
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
docker build "$@" -t glappa-turbo -f glappa-turbo/Dockerfile .
id=$(docker create glappa-turbo x)
docker cp "$id:/" "$tmp"
docker rm "$id" >/dev/null
v=$(sha256sum "$tmp/glappa64.qcow2" | cut -c1-12)
ziel=${BASIS:-$HOME/glappa-vms/basis}
mkdir -p "$ziel/glappa64-$v"
cp "$tmp/glappa64.qcow2" "$tmp/vmlinuz" "$tmp/initramfs" "$tmp/SHA256SUMS" "$ziel/glappa64-$v/"
touch "$ziel/glappa64-$v/umzug"            # bringt aeltere VMs auf diesen Stand (etc/glappa/umzug)
touch "$ziel/glappa64-$v/post"             # nimmt und gibt Dateien (etc/glappa/post)
touch "$ziel/glappa64-$v/draht"            # kann den Fenstermanager der Webseite (etc/glappa/draht)
echo "$v" > "$ziel/glappa64.aktuell"
rm -rf "$tmp"
ls -l "$ziel/glappa64-$v"
