# Mini-XP für alle (`minixpfrei`)

Ein eigenes System für die schnellen VMs auf [home.glappa.de/terminal.html](https://home.glappa.de/terminal.html): Es sieht aus wie Windows XP im Jahr 2004,
ist aber keins. Darunter laufen Alpine Linux und Wine, die Oberfläche ist selbst geschrieben. **Kein Teil von Windows steckt darin**: Symbole, Klänge,
Hintergrund und Fensterrahmen sind selbst gezeichnet oder berechnet. Mini-XP ist nicht von Microsoft. Windows, Windows XP und Internet Explorer sind
Marken von Microsoft, Firefox und Mozilla sind Marken der Mozilla Foundation. Mini-XP gehört zu keinem von beiden.

## Die echten Symbole von der eigenen CD

Wer eine Windows-XP-CD hat (32 Bit, Home oder Professional), zieht ihr ISO ins Fenster der VM. Mini-XP bietet dann an, die Originale zu nehmen:

1. `cd` erkennt die CD am Katalog `NT5.CAT`.
2. `echt` (`echt.c`) prüft die Unterschrift von Microsoft unter den Katalogen der CD, bis zum Stammzertifikat (Fingerabdruck fest im Programm).
3. `original` holt die Dateien aus `original.txt` von der CD und nimmt nur, was mit seiner SHA-1-Summe in einem dieser Kataloge steht.
4. Sie liegen dann in `C:\windows\original` dieser einen VM. Es gibt keinen Weg nach draußen: Nichts wird hochgeladen, nach einem Product Key wird nicht gefragt.

Das zeigt, dass die CD echt ist. Ob man eine Lizenz hat, kann das nicht zeigen, danach fragt Mini-XP. Unter Start, Alle Programme, Windows XP-CD lässt sich
alles wieder entfernen. Eine VM mit den Originalen gibt man nicht weiter.

## Firefox

Im Fenster von 2004 steckt der Firefox ESR von heute, mit laufenden Sicherheitsupdates (sie kommen mit jeder neuen Grundplatte). Er läuft unter Linux, nicht
unter Wine, und zeichnet auf der Grafikkarte. Alles dazu liegt in `firefox/`:

- `feuer.c` hängt sein Fenster in eines von Mini-XP: Rahmen, Taskleiste, Tastatur, Vollbild. Es ist dafür der Fensterverwalter.
- `browser` startet ihn. Das Paket kommt aus dem neuesten Alpine (3.24), die paar neueren Bibliotheken liegen nur bei ihm, Wine merkt davon nichts.
- `minixp.cfg`, `minixp.js`, `firefox.css`, `gtk.css`, `schrift.conf` machen sein Aussehen, `policies.json` die Sicherheit: uBlock Origin fest dabei, Seiten
  nur verschlüsselt (sonst fragt er), keine Telemetrie. Das Programm selbst ist unverändert.
- `bilder/` sind die Symbole der Leiste aus dem Quelltext von Firefox 1.0.

Die VM ist vom Heimnetz abgeschottet (`tools/vmturbo.py`, FILTER). Das Bild kommt von der Grafikkarte, Videos entpackt der Prozessor: 1080p mit 60 Bildern
läuft schon auf zwei Kernen flüssig.

## Musik

In „Eigene Musik“ liegen zwölf Stücke von „The WIRED CD: Rip. Sample. Mash. Share.“ (Beilage der Zeitschrift WIRED, November 2004), von den Musikern zum
nichtkommerziellen Weitergeben freigegeben: [creativecommons.org/extras/wired](https://creativecommons.org/extras/wired/). Beastie Boys, My Morning Jacket und
Chuck D stehen unter [Noncommercial Sampling Plus 1.0](http://creativecommons.org/licenses/nc-sampling+/1.0/), David Byrne, Zap Mama, Spoon, Gilberto Gil, Dan the
Automator, Thievery Corporation, Le Tigre, Paul Westerberg und The Rapture unter [Sampling Plus 1.0](http://creativecommons.org/licenses/sampling+/1.0/). Jede
Datei nennt Musiker, Titel und Lizenz, dazu gibt es `C:\Programme\Zeitreise\Musik\Lizenzen.txt`.

## Freie Programme darin

| Was | Lizenz | Quelle |
|---|---|---|
| Wine 10.7 | LGPL 2.1 oder neuer | [gitlab.winehq.org](https://gitlab.winehq.org/wine/wine/-/tags/wine-10.7), gebaut von Alpine ([aports](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.22-stable/community/wine)) |
| Alpine Linux 3.22 mit Linux 6.12, X.Org, Mesa, OpenSSL | GPL, MIT, Apache 2.0 | [aports, Zweig 3.22-stable](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.22-stable) |
| cabextract, libmspack | GPL 3, LGPL 2.1 | [cabextract.org.uk](https://www.cabextract.org.uk/) |
| Firefox ESR (aus Alpine 3.24), NSS, NSPR | MPL 2.0 | [archive.mozilla.org](https://archive.mozilla.org/pub/firefox/releases/), [aports, Zweig 3.24-stable](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.24-stable/community/firefox-esr) |
| uBlock Origin | GPL 3 | [github.com/gorhill/uBlock](https://github.com/gorhill/uBlock) |
| Symbole von Firefox 1.0 (Winstripe) | NPL 1.1, GPL 2, LGPL 2.1 | [archive.mozilla.org](https://archive.mozilla.org/pub/firefox/releases/1.0/source/) |
| ICU, libvpx, libwebp, libevent, Noto Emoji, Droid | Unicode, BSD, OFL 1.1, Apache 2.0 | [aports](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.24-stable) |
| spice-vdagent | GPL 3 | [gitlab.freedesktop.org](https://gitlab.freedesktop.org/spice/linux/vd_agent) |
| Liberation, DejaVu, Misc Fixed | OFL 1.1, Bitstream Vera, gemeinfrei | |

An Wine geändert sind nur Texte: `cmdtext.py` baut die Meldungen von `cmd.exe` um, `wordpadtext.py` die von `wordpad.exe`. Beide lesen die Dateien aus
dem Paket von Alpine und schreiben die geänderten. Der Unterbau ist der von Glappa-Linux (`../glappa-turbo`).

## Eigene Hilfsprogramme (hier im Quelltext)

`echt.c` Prüfung der CD, `puffer.c` ruhiges Bild beim Ziehen, `regler.c` Lautstärke, `tasten.c` Tastenwiederholung, `firefox/feuer.c` Firefox im Fenster von Mini-XP.
