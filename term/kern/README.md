# Linux mit eigenem Kern im Browser (für „Alpine Linux (sofort da)“ in terminal.html)

v86 und QEMU rechnen einen ganzen PC nach, darauf startet dann ein gewöhnliches Linux. Hier fällt der PC weg: Der
Linux-Kern (7.3) selbst ist nach WebAssembly übersetzt ([unkernel](https://github.com/pithings/unkernel)), nur die
Programme darin sind gewöhnliche ARM64-Programme, die er beim Laufen übersetzt. Fenster (Wayland) zeichnet
[wland](https://github.com/pithings/wland) direkt in die Seite.

| Datei | Was | Herkunft, Lizenz |
|:---|:---|:---|
| `unkernel/unkernel.wasm.gz` | der Linux-Kern, darin BusyBox und das Startsystem | npm `unkernel` 0.3.0-261211-8c60aa6 (`dist/unkernel.wasm`, hier mit gzip), GPL-2.0 |
| `unkernel/web.js`, `unkernel/_chunks/core.js` | was ihn im Browser startet | dasselbe Paket, MIT (`LICENSE-MIT`) |
| `alpine.erofs` | Alpine 3.24 für aarch64, nur lesbar | Release `v0.3.0-261211-8c60aa6` von unkernel, SHA-256 `562fe590…28bc`; Pakete unter ihren eigenen Lizenzen, Quellen in [aports](https://gitlab.alpinelinux.org/alpine/aports) |
| `wland/*` | der Fensterteil in der Seite | npm `wland` 0.1.0-261208-e72f4c9, MIT, `wland.wasm` MPL-2.0 |
| `wlandr` | sein Gegenstück in der VM (aarch64) | Release `v0.1.0-261208-e72f4c9` von wland (`wlandr-link-linux-arm64.tar.gz`), MPL-2.0 |
| `vm.html`, `vm.js`, `rechner.js`, `gast.txt` | Rahmen, Worker und Einrichtung | eigener Code |

Lizenztexte: `unkernel/LICENSE` (GPL-2.0), `unkernel/LICENSE-MIT`, `unkernel/THIRD-PARTY.md`, `wland/LICENSE`.

## Wie es zusammenhängt

- `term/vm.js` (`startqemu`) lädt `vm.html` in einen Rahmen. Der hat dieselben Griffe wie der von QEMU: `start`, `stop`,
  `fokus`, `tippe`, `netz`, dazu `nimm` (Datei hinein) und `sichere` (alles auf die Platte).
- Gerechnet wird in einem Worker (`rechner.js`), die Seite bleibt dabei flüssig. Mehrere Kerne sind weitere Worker mit
  gemeinsamem Speicher, das erlauben die Köpfe COOP und COEP (`_docker/apache/home.glappa.de.conf`).
- **Platte:** `UserDisk` aus `platte.js`, also dieselben Blöcke, dasselbe Passwort und dieselben Sicherungen wie bei den
  anderen VMs. Darauf liegt nur, was sich von `alpine.erofs` unterscheidet. Eine neue Platte beginnt mit dem leeren
  Dateisystem aus dem Kern.
- **Netz:** rohe Rahmen an `net64` in `vm.js`, wie bei QEMU. `apk` holt über den Paketspiegel der Seite (`/alpine/`).
- **Beim Start** läuft `gast.txt` als root (ein Shellskript; `.sh` liefert der Apache nicht aus): Name, Zeit, Netz, Pakete, Prompt, Übersicht. Das passiert jedes Mal, damit
  Neues auch in alten VMs ankommt.
- **Fenster:** Startet ein Programm mit Fenster, meldet sich `wlandr` über vsock 1023, erst dann lädt `wland/`.

## Braucht

JSPI (`WebAssembly.Suspending`): Chrome und Edge ab 137, Firefox ab 153, Safari ab 27. Fehlt es, sagt die Karte das.
Getestet nur in Chromium 149.

## Gemessen (26.12.2026, 28-Thread-PC, Chromium 149 ohne Bildschirm)

| | Alpine (64-Bit) in QEMU, 1 Kern | Alpine (sofort da), 4 Kerne |
|:---|---:|---:|
| erster Start, vom Klick bis zur Shell | 51 s | 0,8 bis 1,0 s |
| wieder einschalten | 20 s | 0,8 bis 1,1 s |
| Shell-Schleife, 5000 Runden | 11,2 s | 0,27 s |
| 30 Programme starten | 2,6 s | 0,06 s |
| `sha256sum` über 1 MB | 4,0 s | 0,06 s |
| vier Schleifen zugleich | 23,7 s | 0,26 s |
| zu laden | rund 40 MB | rund 10 MB |

Fenster laufen mit 60 Bildern pro Sekunde (`weston-simple-shm`), Firefox 160 braucht beim ersten Mal 16 s bis zum Fenster.

## Neue Fassung holen

    npm pack unkernel wland          # auspacken, nichts daraus ausführen
    dist/web.mjs -> unkernel/web.js, dist/_chunks/core.mjs -> unkernel/_chunks/core.js, dist/unkernel.wasm mit gzip -9 -n
    dist/*.mjs von wland (ohne cli, index, headless), wland.wasm -> wland/

Die Module heißen hier `.js` statt `.mjs`: Der Webserver schickt `nosniff` mit, und ein Server, der `.mjs` nicht kennt, legte
sonst alles lahm. Dabei die Namen in den `import`-Zeilen mit ändern:
`sed -i -E 's#(from "\./[^"]*|import\("\./[^"]*)\.mjs"#\1.js"#'`. `alpine.erofs` und `wlandr` kommen aus den Releases auf
GitHub, ihre Prüfsummen stehen in `distros.json` (unkernel) und `guest/distro/debian/pins.sh`.
