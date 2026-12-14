#!/bin/sh
# Server-VM (Tag 3) auf dem eigenen Rechner, aus denselben Dateien wie auf dem VPS.
# Unter Windows ruft tools/terminal-lokal.py das hier in WSL auf.
#   tools/server-vm-lokal.sh        bauen und starten (beim ersten Mal einige Minuten)
#   tools/server-vm-lokal.sh aus    anhalten, die Daten in der VM bleiben
#   tools/server-vm-lokal.sh weg    alles entfernen, auch die Daten
# Das Passwort steht in tools/server-vm-passwort.txt (nicht im Git). Aendern: Datei
# bearbeiten, neu starten.
set -e
cd "$(dirname "$0")/.."
pw=tools/server-vm-passwort.txt
dc() { docker compose -p glappa-lokal -f _docker/docker-compose.vps.yml "$@"; }
vm="glappa-shell-persistent glappa-shell-egress"

case ${1:-an} in
an)
	[ -s $pw ] || head -c 4 /dev/urandom | od -An -tx1 | tr -d ' ' > $pw
	SHELL_PASSWORD_HASH=$(tr -d '\r\n' < $pw | sha256sum | cut -d' ' -f1)
	export SHELL_PASSWORD_HASH
	docker build -q -t glappa-shellvm:latest -f _docker/shellvm/Dockerfile _docker
	docker build -q -t glappa-shell-egress:latest _docker/shell-egress
	docker network inspect glappa-shell-lan >/dev/null 2>&1 || docker network create --internal glappa-shell-lan
	dc up -d --build --no-deps shellgate displaygate ;;
aus)
	docker stop glappa-shellgate glappa-displaygate $vm ;;
weg)
	docker rm -f glappa-shellgate glappa-displaygate $vm
	docker network rm glappa-shell-lan glappa-shell-wan ;;
esac
