# Linux mit eigenem Kern im Browser (für „Alpine Linux“ in terminal.html)

v86 und QEMU rechnen einen ganzen PC nach, darauf startet dann ein gewöhnliches Linux. Hier fällt der PC weg: Der
Linux-Kern (7.3) selbst ist nach WebAssembly übersetzt ([unkernel](https://github.com/pithings/unkernel)), nur die
Programme darin sind gewöhnliche ARM64-Programme, die er beim Laufen übersetzt. Fenster (Wayland) zeichnet
[wland](https://github.com/pithings/wland) direkt in die Seite.

| Datei | Was | Herkunft, Lizenz |
|:---|:---|:---|
| `unkernel/unkernel.wasm.gz` | der Linux-Kern, darin BusyBox und das Startsystem | npm `unkernel` 0.3.0-261211-8c60aa6 (`dist/unkernel.wasm`, hier mit gzip), GPL-2.0 |
| `unkernel/web.js`, `unkernel/_chunks/core.js` | was ihn im Browser startet | dasselbe Paket, MIT (`LICENSE-MIT`) |
| `unkernel/virgl.js`, `virgl.wasm` | die Grafikkarte: nimmt OpenGL aus der VM an und zeichnet mit WebGL2 (virglrenderer) | dasselbe Paket, MIT |
| `unkernel/_chunks/vk-*.js`, `kwvk-naga.wasm` | dasselbe für Vulkan über WebGPU, lädt erst beim ersten Vulkan-Programm | dasselbe Paket, MIT (naga: MIT oder Apache-2.0) |
| `alpine.erofs` | Alpine 3.24 für aarch64, nur lesbar | Release `v0.3.0-261211-8c60aa6` von unkernel, SHA-256 `562fe590…28bc`; Pakete unter ihren eigenen Lizenzen, Quellen in [aports](https://gitlab.alpinelinux.org/alpine/aports) |
| `wland/*` | der Fensterteil in der Seite | npm `wland` 0.1.0-261208-e72f4c9, MIT, `wland.wasm` MPL-2.0 |
| `wlandr` | sein Gegenstück in der VM (aarch64) | Release `v0.1.0-261208-e72f4c9` von wland (`wlandr-link-linux-arm64.tar.gz`), MPL-2.0 |
| `pakete/*` | eigene Paketquelle für `apk`, siehe unten | gebaut mit `_docker/kern-pakete`, Mesa 26.1.6 unter MIT und weiteren (`LICENSE-MESA.txt`) |
| `vm.html`, `vm.js`, `rechner.js`, `gast.txt` | Rahmen, Worker und Einrichtung | eigener Code |
| `fenster.js` | die Fenster der Programme als Fenster der Seite | eigener Code |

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
- **Fenster:** Startet ein Programm mit Fenster, meldet sich `wlandr` über vsock 1023, erst dann lädt `wland/`. Jedes Fenster ist ein
  eigenes der Seite (`fenster.js` und `term/wm.js`), genau wie bei den anderen VMs: Es steht in der Leiste, lässt sich ziehen, kacheln, minimieren
  und auf andere Desktops legen. Menüs und Klapplisten dürfen über den Rand ragen. Alt+P startet auch Programme aus dieser VM.
  Die Shell darf zugehen, solange noch ein Fenster offen ist; geht das letzte zu, schaltet sich die VM aus.
- **`apk`** ist dort ein kleines Skript um das echte (`gast.txt`): Kommt ein Paket nicht ganz an, gibt apk es auf, und dem Programm fehlt
  etwas (Firefox startete so nicht). Das Skript sieht nach, was noch fehlt, und holt es bis zu dreimal nach.

## Einfrieren

„❄“ (in der VM-Übersicht auf der Karte, im Menü ⋮, unter „Bearbeiten …“ oder `vm-einfrieren`) hält den Kern an und legt seinen ganzen Speicher neben die Platte
(`UserDisk.eisrein` in `platte.js`, Eintrag `eis` im Speicher `cd`), gepackt und mit dem Passwort der VM verschlüsselt. Beim nächsten Einschalten
geht es dort weiter, auch laufende Programme in der Shell und der Bildschirm (addon-serialize von xterm).

- Ein Bild gilt nur zu genau dieser Platte. Darum löscht der erste Schreibzugriff es in derselben Transaktion, und
  vor dem Einfrieren wird erst alles geschrieben (`allesweg`). Sonst passten Speicher und Platte nicht mehr zusammen.
- Passt es nicht mehr (anderer Kern, **andere Geräte in `createKernel`**, kaputt), startet die VM normal und sagt das in einer gelben
  Zeile. Neue Fassungen von `unkernel.wasm.gz` oder `alpine.erofs` kosten die Leute also ihren eingefrorenen Stand, nie ihre Dateien.
- Speicher und Kerne kommen aus dem Bild. Geänderte Hardware gilt erst nach einem richtigen Neustart.
- Programme mit Fenster gehen dabei zu, denn ihr Gegenstück in der Seite ist danach ein neues. Die Seite fragt vorher.
- Wer die Grafikkarte offen hat, hält darin Bilder, die nicht mitkönnen. `loslassen` in `rechner.js` beendet Xwayland immer (kommt von
  selbst wieder) und alles andere nur, wenn der Besucher das Schließen der Fenster bestätigt hat.
- Hält etwas trotzdem noch die Karte oder ist ein Programm mit Strg+Z angehalten, läuft sie weiter und sagt, woran es liegt.
- Sicherungen enthalten es nicht, Wegwerf-VMs können es nicht.

## Ton, X11, Grafikkarte

- **Ton:** Linux hat eine Soundkarte (ALSA). Ihr Ton geht als 48 kHz Stereo an den Rahmen und von dort in `term/ton.js`. `asound.conf`
  mischt mehrere Programme. Wer PulseAudio braucht (Firefox), bekommt es mit `glappa-firefox`.
- **X11:** `DISPLAY` ist immer gesetzt. Erst das erste X11-Programm holt Xwayland nach (`/etc/glappa/x11`), rund 9 Sekunden.
- **Grafikkarte:** OpenGL läuft über virgl auf WebGL2, Vulkan über WebGPU. Gibt es beides im Browser nicht, zeichnet die VM in Software.
- **Paketquelle `pakete/`:** Alpine 3.24 baut Mesa ohne den Treiber für die virtuelle Grafikkarte, darum liegt hier dieselbe
  Fassung mit ihm (`-r100`, geht vor `-r0`). Kommt von Alpine eine neuere, gewinnt die, und es wird wieder in Software gezeichnet: dann hier
  neu bauen. Dazu `glappa-firefox` (Ton, Einstellung) und `glappa-schrift` (eine Schrift), beide kommen von selbst mit
  (`install-if`). Neu bauen: `_docker/kern-pakete/build.sh`, rund 3 Minuten. Bei anderem Inhalt die Nummer hinter `-r` erhöhen, sonst
  bleibt der alte Stand im Zwischenspeicher der Browser. Der Schlüssel entsteht bei jedem Bau neu, die VM holt den passenden beim Start.
- **Firefox** zeichnet seine Oberfläche selbst: Über virgl fehlten ihm Schrift und Symbole. WebGL in Seiten nimmt die Karte trotzdem.

## Braucht

JSPI (`WebAssembly.Suspending`): Chrome und Edge ab 137, Firefox ab 153, Safari ab 27. Fehlt es, sagt die Karte das.
Getestet nur in Chromium 149.

## Gemessen (26.12.2026, 28-Thread-PC, Chromium 149 ohne Bildschirm)

| | altes Alpine Linux (64-Bit) in QEMU, 1 Kern | Alpine Linux, 4 Kerne |
|:---|---:|---:|
| erster Start, vom Klick bis zur Shell | 51 s | 0,8 bis 1,0 s |
| wieder einschalten | 20 s | 0,8 bis 1,1 s |
| Shell-Schleife, 5000 Runden | 11,2 s | 0,27 s |
| 30 Programme starten | 2,6 s | 0,06 s |
| `sha256sum` über 1 MB | 4,0 s | 0,06 s |
| vier Schleifen zugleich | 23,7 s | 0,26 s |
| zu laden | rund 40 MB | rund 10 MB |

Fenster laufen mit 60 Bildern pro Sekunde (`weston-simple-shm`), Firefox 160 braucht beim ersten Mal 14 bis 19 s bis zum Fenster.

| | |
|:---|---:|
| einfrieren, ohne große Programme | 0,6 bis 0,8 s, 6 MB |
| auftauen, vom Klick bis zur Shell | 0,5 s |
| einfrieren und auftauen mit offenem Firefox | 8 s und 2 s, 134 MB |
| `glmark2`, 800×600, RTX 5070 Ti | 1050 bis 1210 Bilder/s (in Software 1 bis 2) |
| `vkmark` (Vulkan über WebGPU) | 128 bis 134 Bilder/s |
| WebGL-Seite in Firefox | 5 bis 15 Bilder/s |

## Neue Fassung holen

    npm pack unkernel wland          # auspacken, nichts daraus ausführen
    dist/web.mjs -> unkernel/web.js, dist/_chunks/core.mjs -> unkernel/_chunks/core.js, dist/unkernel.wasm mit gzip -9 -n
    dist/*.mjs von wland (ohne cli, index, headless), wland.wasm -> wland/
    dist/virgl.mjs und .wasm, dist/kwvk-naga.wasm, dist/_chunks/vk-*.mjs -> unkernel/, unkernel/_chunks/

Die Module heißen hier `.js` statt `.mjs`: Der Webserver schickt `nosniff` mit, und ein Server, der `.mjs` nicht kennt, legte
sonst alles lahm. Dabei die Namen in den `import`-Zeilen mit ändern:
`sed -i -E 's#(from "\./[^"]*|import\("\./[^"]*)\.mjs"#\1.js"#'`. `alpine.erofs` und `wlandr` kommen aus den Releases auf
GitHub, ihre Prüfsummen stehen in `distros.json` (unkernel) und `guest/distro/debian/pins.sh`.
