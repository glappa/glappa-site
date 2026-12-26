#!/bin/sh
# Baut "Privat surfen" (Wegwerf-VM mit Tor Browser) und legt es dorthin, wo das Hilfsprogramm es findet:
# ~/glappa-vms/basis/privat64-<fassung>/. Braucht Docker (unter Windows in WSL). Ab und zu neu bauen: dann
# ist gleich der neueste Tor Browser drin, sonst holt er sich sein Update bei jedem Start selbst (ueber Tor).
# Keine VM haengt an einer alten Fassung, ihre Platte ist ja nur lesbar: alte Ordner kommen darum weg.
# Zum Veroeffentlichen: FRISCH=1 ./build.sh, sonst nimmt Docker den Tor Browser und die Pakete vom letzten Bau.
set -e
cd "$(dirname "$0")/.."
docker build --target suckless -t glappa-suckless -f glappa-turbo/Dockerfile .
docker build ${FRISCH:+--no-cache} -t glappa-privat -f glappa-privat/Dockerfile .
tmp=$(mktemp -d)
id=$(docker create glappa-privat x)
docker cp "$id:/" "$tmp"
docker rm "$id" >/dev/null
v=$(sha256sum "$tmp/privat64.qcow2" | cut -c1-12)
ziel=${BASIS:-$HOME/glappa-vms/basis}
mkdir -p "$ziel/privat64-$v"
cp "$tmp/privat64.qcow2" "$tmp/vmlinuz" "$tmp/initramfs" "$tmp/fassung" "$tmp/SHA256SUMS" "$ziel/privat64-$v/"
touch "$ziel/privat64-$v/draht"            # kann den Fenstermanager der Webseite (etc/glappa/draht)
echo "$v" > "$ziel/privat64.aktuell"
for d in "$ziel"/privat64-*; do [ "$d" = "$ziel/privat64-$v" ] || rm -rf "$d"; done
rm -rf "$tmp"
echo "Tor Browser $(cat "$ziel/privat64-$v/fassung")"; ls -l "$ziel/privat64-$v"
