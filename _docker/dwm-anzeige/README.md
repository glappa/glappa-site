# Anzeige für dwm: Uhr, CPU, RAM, Netz dort, wo man sie haben will

Eine kleine Erweiterung für das normale [dwm](https://dwm.suckless.org) 6.6. Der Statustext steht nicht mehr
zwingend oben rechts in der Leiste, sondern wahlweise in einer eigenen schmalen Zeile unten. Die Fenster
machen ihr Platz, verdeckt wird nichts.

| Datei | Was |
|---|---|
| `dwm-anzeige-6.6.diff` | der Patch, rund 40 Zeilen |
| `anzeige` | das Programm, das die Werte liefert (nur `sh`, `awk` und `/proc`) |

    cd dwm-6.6 && patch -p1 < dwm-anzeige-6.6.diff     # ein eigenes config.h: die drei Zeilen aus config.def.h übernehmen
    make && sudo make install
    sudo install -m755 anzeige /usr/local/bin/

In `~/.xinitrc`, vor `exec dwm`, steht, was man sehen will und in welcher Reihenfolge:

    anzeige datum zeit cpu ram netz &

Es gibt `datum zeit cpu ram netz summe platte akku tor`. `summe` ist, was seit dem Start übers Netz ging.

**Wohin:** `infopos` in `config.h`: 0 in der Leiste, 1 unten links, 2 unten rechts, 3 aus. Im laufenden Betrieb
wechselt Alt+Umschalt+B oder ein Rechtsklick auf die Anzeige zur nächsten Stelle. Alt+B blendet wie immer die
Leiste aus, die Anzeige bleibt dann stehen.

Glappa-Linux 64 nimmt dasselbe `anzeige`. Gezeichnet wird die Zeile dort von der Webseite (`term/wm.js`), denn
deren Leiste ist die einzige. Einstellen: Rechtsklick auf die Anzeige.
