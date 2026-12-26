#!/bin/sh
# Baut die Pakete fuer "Alpine Linux (sofort da)" und legt sie nach term/kern/pakete. Braucht Docker (unter Windows in WSL), rund 3 Minuten.
set -e
cd "$(dirname "$0")/.."
docker build "$@" -t kern-pakete -f kern-pakete/Dockerfile .
id=$(docker create kern-pakete x)
rm -rf ../term/kern/pakete
docker cp "$id:/" ../term/kern/pakete
docker rm "$id" >/dev/null
rm -rf ../term/kern/pakete/dev ../term/kern/pakete/etc ../term/kern/pakete/proc ../term/kern/pakete/sys ../term/kern/pakete/.dockerenv
ls -l ../term/kern/pakete
