#!/usr/bin/env bash
#
# zweitkonto.sh — hinterlegt die YouTube-Anmeldung des Zweitkontos (auf dem VPS).
#
# Die Zeile dafuer legt scripts/zweitkonto.py am PC in die Zwischenablage:
#   echo <Paket> | bash ~/glappa-site/scripts/zweitkonto.sh
#
# Geschrieben wird im Container nach /cookies/youtube.txt (= _docker/cookies/,
# gitignoriert und im Apache gesperrt), lesbar nur fuer root. Danach laedt ein
# kurzes Video zur Probe, erst ohne, dann mit Konto. Kein Neustart noetig.
# Wieder entfernen: docker exec glappa rm /cookies/youtube.txt

set -euo pipefail

DOCKER=docker
docker ps >/dev/null 2>&1 || DOCKER="sudo docker"

$DOCKER exec -i "${CONTAINER:-glappa}" python -c '
import base64, gzip, io, os, sys, tempfile
import yt_dlp

ZIEL  = "/cookies/youtube.txt"
PROBE = "https://www.youtube.com/watch?v=jNQXAC9IVRw"      # 19 Sekunden, das erste Video auf YouTube

try:
    text = gzip.decompress(base64.b64decode(sys.stdin.read())).decode()
    assert "\tLOGIN_INFO\t" in text
except Exception:
    sys.exit("Das war keine vollstaendige Zeile von zweitkonto.py. Bitte nochmal kopieren.")
with open(os.open(ZIEL + ".neu", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as fh:
    fh.write(text)
os.replace(ZIEL + ".neu", ZIEL)
print("Anmeldung hinterlegt. Probe laeuft ...", flush=True)


class Still:
    def debug(self, m): pass
    info = warning = error = debug


def laedt(konto):
    with tempfile.TemporaryDirectory() as ordner:
        opts = {"quiet": True, "noprogress": True, "logger": Still(), "format": "ba/b",
                "js_runtimes": {"deno": {}, "node": {}}, "outtmpl": ordner + "/probe"}
        if konto:
            opts["cookiefile"] = io.StringIO(text)
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                y.download([PROBE])
            return ""
        except Exception as e:
            return "YouTube sperrt den Server" if "not a bot" in str(e).lower() else str(e)[:200]


ohne, mit = laedt(False), laedt(True)
print("  ohne Konto:", ohne or "laedt")
print("  mit Konto: ", mit or "laedt")
print("\nFertig, der Downloader benutzt das Konto ab jetzt, sobald YouTube eine Anmeldung verlangt." if not mit
      else "\nMit diesem Konto klappt es gerade nicht. Der Downloader versucht es trotzdem weiter.")
'
