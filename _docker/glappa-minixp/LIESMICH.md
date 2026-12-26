# Mini-XP für alle (`minixpfrei`)

Ein eigenes System für die schnellen VMs auf [home.glappa.de/terminal.html](https://home.glappa.de/terminal.html): Es sieht aus wie Windows XP im Jahr 2004,
ist aber keins. Darunter laufen Alpine Linux und Wine, die Oberfläche ist selbst geschrieben. **Kein Teil von Windows steckt darin**: Symbole, Klänge,
Hintergrund und Fensterrahmen sind selbst gezeichnet oder berechnet. Mini-XP ist nicht von Microsoft. Windows, Windows XP und Internet Explorer sind
Marken von Microsoft.

## Die echten Symbole von der eigenen CD

Wer eine Windows-XP-CD hat (32 Bit, Home oder Professional), zieht ihr ISO ins Fenster der VM. Mini-XP bietet dann an, die Originale zu nehmen:

1. `cd` erkennt die CD am Katalog `NT5.CAT`.
2. `echt` (`echt.c`) prüft die Unterschrift von Microsoft unter den Katalogen der CD, bis zum Stammzertifikat (Fingerabdruck fest im Programm).
3. `original` holt die Dateien aus `original.txt` von der CD und nimmt nur, was mit seiner SHA-1-Summe in einem dieser Kataloge steht.
4. Sie liegen dann in `C:\windows\original` dieser einen VM. Es gibt keinen Weg nach draußen: Nichts wird hochgeladen, nach einem Product Key wird nicht gefragt.

Das zeigt, dass die CD echt ist. Ob man eine Lizenz hat, kann das nicht zeigen, danach fragt Mini-XP. Unter Start, Alle Programme, Windows XP-CD lässt sich
alles wieder entfernen. Eine VM mit den Originalen gibt man nicht weiter.

## Freie Programme darin

| Was | Lizenz | Quelle |
|---|---|---|
| Wine 10.7 | LGPL 2.1 oder neuer | [gitlab.winehq.org](https://gitlab.winehq.org/wine/wine/-/tags/wine-10.7), gebaut von Alpine ([aports](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.22-stable/community/wine)) |
| Alpine Linux 3.22 mit Linux 6.12, X.Org, Mesa, OpenSSL | GPL, MIT, Apache 2.0 | [aports, Zweig 3.22-stable](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.22-stable) |
| cabextract, libmspack | GPL 3, LGPL 2.1 | [cabextract.org.uk](https://www.cabextract.org.uk/) |
| spice-vdagent | GPL 3 | [gitlab.freedesktop.org](https://gitlab.freedesktop.org/spice/linux/vd_agent) |
| Liberation, DejaVu, Misc Fixed | OFL 1.1, Bitstream Vera, gemeinfrei | |

An Wine geändert sind nur Texte: `cmdtext.py` baut die Meldungen von `cmd.exe` um, `wordpadtext.py` die von `wordpad.exe`. Beide lesen die Dateien aus
dem Paket von Alpine und schreiben die geänderten. Der Unterbau ist der von Glappa-Linux (`../glappa-turbo`).

## Eigene Hilfsprogramme (hier im Quelltext)

`echt.c` Prüfung der CD, `puffer.c` ruhiges Bild beim Ziehen, `regler.c` Lautstärke, `tasten.c` Tastenwiederholung.
