# xterm.js — echter Terminal-Emulator fuer terminal.html (VMs im Browser)

Geladen von `term/st.js`, erst wenn eine VM im Browser aufgeht.
Dort laeuft eine ECHTE Shell, darum ein ECHTER Terminal-Emulator: Cursor-Bewegung, Vollbild-Programme
(vim, htop), Tab-Vervollstaendigungs-Menues usw. kann ein simpler
Zeilen-Renderer nicht sauber darstellen.

## Dateien & Herkunft

| Datei          | Was                         | Quelle (npm-Standard-CDN)                                        |
|----------------|------------------------------|-------------------------------------------------------------------|
| `xterm.js`     | Terminal-Emulator (UMD)     | https://cdn.jsdelivr.net/npm/@xterm/xterm@6.0.0/lib/xterm.js      |
| `xterm.css`    | Terminal-Styling            | https://cdn.jsdelivr.net/npm/@xterm/xterm@6.0.0/css/xterm.css     |
| `addon-fit.js` | Auto-Resize an Container    | https://cdn.jsdelivr.net/npm/@xterm/addon-fit@0.11.0/lib/addon-fit.js |
| `addon-serialize.js` | Bildschirm als Text, fuer eingefrorene VMs (`term/kern/`) | https://cdn.jsdelivr.net/npm/@xterm/addon-serialize@0.14.0/lib/addon-serialize.js |

Alle Pakete sind offizielle, signierte npm-Releases des xterm.js-
Projekts (u.a. genutzt von VS Code). `//# sourceMappingURL`-Kommentare
wurden entfernt (die .map-Dateien werden nicht mitgeliefert, sonst
gaebe es unnoetige 404en im Server-Log). Lizenz: MIT.

Beim Aktualisieren: neue Version auf https://www.npmjs.com/package/@xterm/xterm
pruefen, dieselben zwei Dateien (`lib/xterm.js`, `css/xterm.css`) plus
`lib/addon-fit.js` von jsdelivr neu ziehen und hier ersetzen.
