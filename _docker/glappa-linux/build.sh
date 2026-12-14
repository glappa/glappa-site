#!/bin/sh
# Baut das Glappa-Linux und legt es zerteilt nach term/vm/. Braucht nur Docker.
# Die Platte wird in 512-KB-Stuecke zerlegt und gepackt, leere Stuecke fehlen.
set -e
cd "$(dirname "$0")"
tmp=$(mktemp -d)
docker build -t glappa-linux .
id=$(docker create glappa-linux x)
docker cp "$id:/" "$tmp"
docker rm "$id" >/dev/null
python3 split.py "$tmp" "${OUT:-../../term/vm}"
rm -rf "$tmp"
