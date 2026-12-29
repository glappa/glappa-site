# 🖥️ GLAPPA TERMINAL

Alles in einem Fenster, bedient wie [dwm](https://dwm.suckless.org):

| Tag | Was | Wo es laeuft |
|:---|:---|:---|
| `1` bis `9` | lauter gleiche Desktops. Was man startet, Programm oder VM, geht auf dem auf, den man gerade ansieht (`rules` in `term/wm.js`), in der Leiste stehen Name und Logo der VM dabei | in der VM / im Browser |
| VM-Uebersicht | die eigenen Rechner des Besuchers, ein Fenster wie jedes andere: Rechtsklick auf den Hintergrund oder `Alt+P`, `vm-übersicht`. Bei jedem stehen Kerne, RAM und Platte, laeuft er, auch was er davon gerade braucht | im Browser (v86 / QEMU, `term/vm.js`) oder auf dem PC |

Der **Helfer** (`term/helfer.js`, `term/ki.js`) hat keinen festen Platz mehr: `Alt+P` und `helfer`
(oder Rechtsklick auf einen freien Desktop) holt ihn als ganz normales Fenster dorthin, wo man
gerade ist, `Alt+Umschalt+C` schliesst ihn.

Dazu kommt die eine **Server-VM** auf dem VPS (`term/server.js`). Sie steht in derselben Uebersicht und
bedient sich genauso, aber erst, wenn man sie auf der SUPER Secret Page freigeschaltet hat (siehe unten).

Der VPS liefert nur Dateien aus und reicht Pakete durch. KI und VM rechnen beim Besucher,
nach dem ersten Laden auch ohne Internet (`terminal-sw.js`).

## Bedienung

| Tasten | |
|:---|:---|
| `Alt+1…9` / `Alt+Umschalt+1…9` | Desktop ansehen / Fenster dorthin legen |
| `Alt+J` `Alt+K` | naechstes / voriges Fenster |
| `Alt+Enter` | Fenster in den grossen Bereich holen |
| `Alt+T` `Alt+M` `Alt+F` | Kacheln / Monocle / schwebend |
| `Alt+H` `Alt+L` · `Alt+I` `Alt+D` | Teilung schieben · mehr/weniger grosse Fenster |
| `Alt+P` | ein Menue fuer alles (dmenu): tippen, Enter. Ueberall gleich, auch in einer VM: Befehle der Seite (weiss) und die Programme der laufenden Glappa-Linux (tuerkis) |
| `Alt+Umschalt+Enter` / `Alt+Umschalt+C` | noch eine Shell daneben (auch `add-shell`) / Fenster schliessen |
| `Alt+Umschalt+M` | Fenster maximieren und zurueck |
| `Alt+Umschalt+N` | Fenster minimieren (es bleibt als blasses Schild in der Leiste, ein Klick holt es zurueck) |
| `Strg` + Mausrad | dieses Fenster vergroessern, `Alt` `+` `-` alle |
| Rechtsklick in der Leiste | Menue zum Fenster: maximieren, Groesse, Desktop, beenden, kill |
| Klick auf Uhrzeit / Datum | Uhrzeit: 24 oder 12 Stunden, Sekunden, Zeitzone, kopieren. Datum: Kalender (mit KW, blaettern mit Pfeilen), Format, Kalenderwoche zeigen, kopieren. Gemerkt in `glappaUhr` (`zeitmenu`, `datummenu`, `kalender` in `term/wm.js`) |
| Rechtsklick auf freien Desktop | Terminal, Programme, Helfer, eigenes Hintergrundbild (Datei waehlen, fuellen/einpassen/kacheln, abdunkeln), Roehrenbild, Neon-Leuchten, Anordnung, Schrift, Leiste, Vollbild (`term/ansicht.js`) |
| `Alt+Umschalt+Leertaste` / `Alt+Umschalt+F` | schweben an/aus / Vollbild |
| `Alt` + Maus | verschieben (links), Groesse (rechts) |
| `Alt` + Pfeiltasten | andocken wie `Win` + Pfeil: links/rechts halbe Seite, hoch ganz gross, runter zurueck; klebt es an einer Seite, machen hoch/runter ein Viertel daraus |
| Titelleiste (schwebende Fenster) | ziehen; an den Rand: halbe Seite, in eine Ecke: Viertel, ganz nach oben: gross. Knoepfe (kacheln, minimieren, gross, schliessen) erscheinen, wenn die Maus auf der Leiste ist |
| `Strg+Alt+G` | ein Desktop-Fenster gibt die Tasten wieder frei |

Alles geht auch per Maus in der Leiste, auf dem Handy durch Tippen und langes Druecken.
Alt allein faengt die Seite ab, damit Firefox beim Loslassen nicht seine Menueleiste aufklappt (AltGr bleibt).
Ein neues Terminal laeuft immer in einer VM: ist keine an, sagt eine Meldung das (`hinweis()` in `wm.js`),
statt still eine einzuschalten. Neue schnelle VMs gehen auf dem Desktop auf, auf dem man gerade ist.
Beim Kacheln folgt der Fokus der Maus (wie bei dwm), schwebt ein Fenster, waehlt es erst ein Klick (wie bei
Windows), auch im dwm der VM (`einbau.sh`, `enternotify`). Eine Titelleiste bleibt immer zu greifen: wer ein
Fenster hinausschiebt, oben oder seitlich, bekommt es so weit zurueck, dass 80 Punkte davon zu sehen sind
(`rein()` in `term/rahmen.js`, fuer VM-Fenster `hinsetzen()` in `vm.js`). Was dabei draussen lag, hat die VM
nie gezeichnet; damit es beim Zurueckholen nicht leer oder durchsichtig ist, merkt sich die Seite das Abbild,
das beim Hinausschieben mitflog (da war das Fenster noch ganz zu sehen), und malt nur den sichtbaren Teil
frisch darueber (`d.abbild` in `rand()`); ohne Abbild fuellt die Fensterfarbe. Nach dem Loslassen zeichnet
die VM das Fenster ganz neu.

**Fenster gehen gleich richtig auf** (VMs, deren dwm hier mitmacht): Wohin das naechste neue Fenster kommt, sagt die Seite
dem dwm schon vorher (`vorplanen()` in `vm.js`, Befehl `platz` in `_docker/glappa-linux/aussehen.h`, eingebaut in `manage()`
per `einbau.sh`). Es erscheint sofort dort und in seiner Groesse, statt erst oben links in seiner eigenen und einen Moment
spaeter woanders; ein Terminal (st) startet seine Shell erst, wenn sein Fenster zu sehen ist, und hat so gleich die richtige
Breite. Steht es schon dort, setzt die Seite nicht noch einmal nach (`hin()`). Zum ersten Mal hingesetzt kommt ein Fenster
ganz auf den Bildschirm (`drin()`), und solange das Bild der VM noch im falschen Massstab steht (gerade eingeschaltet, ihr
Bildschirm stellt sich noch um), setzt die Seite gar nichts (`umstellen()`): vorher landete das erste Terminal so ein Stueck
unter dem unteren Rand. Muss ein Fenster nach unten, damit man seine Titelleiste greifen kann, wird es dafuer kuerzer
(`greifbar()`). st bricht beim Groesserziehen und Verkleinern neu um, auch was im Zurueckblaettern liegt (Patch
`scrollback-reflow` in `_docker/glappa-turbo/suckless.sh`); vorher schnitt es jede Zeile ab, sobald sein Fenster einmal
schmaler war (Firefox daneben gekachelt, kleiner gezogen), und der Rest blieb schwarz. Beides steckt in der Server-VM und in
Glappa-Linux (64-Bit) ab der naechsten Grundplatte; aeltere dwm lassen `platz` einfach liegen.

**Welche VM:** In der Titelleiste jedes Fensters aus einer VM stehen links ihr Logo und ihr Name (`leg(..., { vm })` in
`rahmen.js`), oben im Schild des Fensters ihr Logo, beim Drueberfahren auch der Name (`c.vm` in `wm.js`). Heisst das Fenster
wie die VM (ihr ganzer Bildschirm als ein Fenster), steht nur das Logo da.

**Suchwoerter im Menue (`Alt+P`)**: Die Befehle der Seite findet es auch unter anderen Woertern, deutsch wie englisch, egal welche
Sprache gilt (`suchwoerter` in `term/wm.js`): `einstellungen`, `settings`, `farbe`, `hintergrund`, `transp` ... zeigen
`aussehen`, `hilfe` zeigt den Helfer, `stumm` den Ton. Manche Befehle nehmen den Rest der Zeile mit (`mitwert`):
`deckkraft 80` stellt die Fenster auf 80 % Deckkraft, `transparenz 20` ebenso (40 bis 100 %, `deck()` in
`term/ansicht.js`); ohne Zahl geht "Aussehen" auf, mit dem Schieber im Fokus.

**Ein Menue (`Alt+P`)**: neben den Befehlen der Seite stehen darin die Programme der laufenden Glappa-Linux,
so wie ihr eigenes dmenu sie kennt (`dmenu_path`). Die 64-Bit schickt ihre Liste ueber den Draht, die 32-Bit
legt sie in den Austausch-Ordner (`pfade()` in `vm.js`, alle 30 s neu, falls man etwas installiert hat). Was
die 64-Bit hat, geht dort auf, sonst in der 32-Bit; was man frei eintippt, ebenso. Es geht auf dem Desktop
auf, auf dem man gerade ist. Programme mit eigenem Fenster (ihr `.desktop`-Eintrag, oder die VM findet beim
Start X11, GTK, Qt oder SDL im Programm) starten direkt, alle anderen (htop, nnn, Skripte) in einem
Terminal, das danach offen bleibt und den Namen des Programms traegt. Der Befehl an die VM muss eine Zeile
bleiben, beide lesen ihren Draht zeilenweise.
Eine VM, die man in der Uebersicht oeffnet, kommt vor alle anderen Fenster (`show()` in `vm.js`, bei der im Browser,
sobald ihr Bildschirm da ist: `opendesk()`). Schwebt ihr Fenster beim Booten, nimmt das erste Fenster ihres dwm genau
dessen Platz und Groesse ein, nichts verrutscht (`d.erst` in `ausschnitt()`/`hinsetzen()`).

**Vollbild, Strg+W, als App:** Das Vollbild (Knopf oben rechts, `Alt+Umschalt+F`) ist das echte des Browsers, und Chrome
und Edge geben darin alle Tasten der Seite (`navigator.keyboard.lock`): Strg+W, Strg+T, Alt+Tab und die Windows-Taste gehen
an die VM. In einem gewoehnlichen Tab bekommt die Seite Strg+W nie zu sehen; tippt man gerade in einer VM, fragt der Browser
darum nach, und wer bleibt, dessen Strg+W geht an die VM (`beforeunload` in `wm.js`, getestet: Firefox in der VM schliesst
den Tab). Ohne Nachfrage geht es in Chrome und Edge im Vollbild oder als App: `terminal.webmanifest`, Chrome bietet
„Installieren“ an (`Alt+P`, `als-app`). Firefox gibt Strg+W keiner Seite, auch nicht im Vollbild (`reserved="true"`),
schliesst aber angeheftete Tabs damit nicht. Dort sieht die Seite nur das Loslassen von W bei gedrueckter Strg-Taste ohne
das Druecken davor, und genau dann geht Strg+W an die VM: ohne Nachfrage, wenn der Tab angeheftet ist (am besten allein im
Fenster, sonst springt Firefox zum ersten Tab, der nicht angeheftet ist). Getestet in Firefox 162.

**Unter Linux (X11)** faengt das Hilfsprogramm ab Fassung 41 die Tasten selbst ab, die Firefox sonst behaelt (`TastenfangX` in
`tools/vmnetz.py`, `term/fang.js`): Strg (auch mit Umschalt) mit W, T, N, Tab, Bild auf/ab und F4, dazu Strg+Umschalt+P und Q, solange eine
VM den Fokus hat, und die Maustasten 4 und 5, solange der Zeiger ueber ihr steht. Ueberall sonst gehoeren sie weiter dem Browser. Der
Browser haelt sein Fenster beim Abfangen kurz fuer verlassen, noVNC laesst dann alles los: `tippe()` drueckt Strg darum neu. Eine
eingefangene Maus (Spiele) laesst er dabei auch los, `wiederfest()` in `term/turbo.js` holt sie nach rund 30 ms zurueck. Haelt man Strg+W
in einem Spiel laenger (ducken und laufen), stockt sie trotzdem. Unter Wayland darf kein Programm Tasten abfangen, dort bleibt es beim
Verhalten oben. Getestet mit Firefox 161 und KWin (X11).

Angepasst wird im Quelltext, oben in `term/wm.js` stehen Tags, Regeln, Layouts und Tasten
als Tabellen.

## Die VMs

Man kann beliebig viele haben und mehrere zugleich laufen lassen. In der VM-Uebersicht stehen alle als
alte PCs mit ihrem Logo (an = der Bildschirm leuchtet), `+` legt eine neue an. Vorher kommt ein Blatt fuer alle
Systeme (`einrichten()` in `vm.js`, nach dem Vorbild des Virtual Machine Manager): Name, **Daten behalten oder alles weg
beim Ausschalten**, Passwort fuer die Platte, Arbeitsspeicher, Kerne, Plattengroesse. Nur die Wegwerf-VM startet sofort.

- **Glappa-Linux**: Alpine 32 Bit mit dwm, st, dmenu. Startet in Sekunden, siehe unten.
- **Wegwerf-VM**: dasselbe, aber die Platte liegt nur im Arbeitsspeicher. Ausschalten, alles weg.
- **Alpine Linux**: aarch64, nach einer Sekunde an der Shell. Hier rechnet niemand einen PC nach: Der Linux-Kern
  selbst ist WebAssembly ([unkernel](https://github.com/pithings/unkernel), GPL-2.0, `term/kern/`). Programme mit Fenster
  bekommen ein eigenes Fenster der Seite wie bei den schnellen VMs (Wayland und X11), sogar Firefox, mit Ton und mit der Grafikkarte des Besuchers.
  „❄“ auf ihrer Karte in der VM-Uebersicht (oder `vm-einfrieren`) haelt sie an, beim naechsten Einschalten geht es genau dort weiter. Platte, Passwort,
  Sicherung und Netz sind dieselben wie bei den anderen VMs. Braucht Chrome oder Edge ab 137, Firefox ab 153 oder Safari ab 27. Alles Weitere samt Messwerten:
  `term/kern/README.md`.
- **Alpine Linux (64-Bit)**: der Vorgaenger, x86_64. Neu anlegen geht nicht mehr, wer noch eine hat, behaelt sie. v86 kann nur 32 Bit, darum rechnet hier QEMU als WebAssembly
  ([qemu-wasm](https://github.com/ktock/qemu-wasm), GPL-2.0, `term/qemu/`), in einem eigenen
  Rahmen (`term/qemu/vm64.html`). Nur Shell, kein Desktop, langsamer. Gebaut aus
  `_docker/glappa-linux64/` (Kernel und initramfs nach `term/vm64/`), QEMU mit
  `_docker/qemu-wasm/`. Die Platte ist dieselbe Art wie bei den anderen VMs, liegt waehrend des
  Laufs aber ganz im Speicher, weil QEMU synchron liest. Das Netz ist dasselbe wie bei den
  32-Bit-VMs (siehe unten), `apk add` geht also: QEMU reicht die Rahmen seiner Netzwerkkarte
  heraus (`-netdev socket`, im Browser ein WebSocket, den `vm64.js` abfaengt), und `term/vm.js`
  haengt sie an das Netz von v86 (`net64`). Ports in der VM sind von aussen nicht zu erreichen,
  dafuer fehlt ihr der Draht zu ctl. Was sie der Seite sagt (Werte fuer die Leiste unter der Shell, `exit`), schickt sie als
  Steuerzeichen auf der Konsole mit (OSC 7771). Ihr serieller Anschluss meldet jede Taste einzeln (`rx_trig_bytes` in
  `rc`), sonst wirkte die letzte erst beim naechsten Tastendruck.
- **Ubuntu 18.04 / Debian 12**: stehen nicht mehr bei „Neue VM“. Vorhandene VMs laufen weiter.
- **Eigenes System**: ISO, Disketten- oder Festplatten-Image vom eigenen Rechner, 64 oder 32 Bit. Was es ist, verraet
  der Name oder das Abbild selbst (`EFI/BOOT/BOOTX64.EFI`, `look()` in `term/bilder.js`), aendern kann man es beim
  Einrichten. Dort waehlt man auch, wo es laeuft: auf dem PC (schnell, siehe unten) oder im Browser (v86, nur 32 Bit, gut
  fuer Windows 98 und FreeDOS). Das Logo kommt aus dem Namen oder aus dem Icon auf der CD.

Jede laufende VM hat in der Uebersicht einen Reiter, dort liegt auch ihre Shell. Ihr Bildschirm kommt auf den Desktop,
auf dem man sie einschaltet, auch wenn dort schon etwas liegt (Alpine hat keinen). Glappa-Linux (32-Bit) belegt keinen: ihr Bildschirm zeigt
sich erst mit ihrem ersten Fenster, auf dem Desktop, auf dem man gerade ist, und nur dort, wo sie Fenster hat. Ihr Name steht im Prompt (`user@glappa-2`). Unter der Shell zeigt
eine Leiste wie bei TermDeck CPU (mit Verlauf), RAM, Netz, Laufzeit und Platte; die Werte schickt
die VM selbst (`/etc/glappa/stat`), nur solange der Reiter zu sehen ist. `exit` schliesst den
Reiter. Hat die VM dann nichts mehr offen, geht sie aus, sonst laufen ihre Fenster weiter und
ein Klick in der Uebersicht holt die Shell zurueck. Bis Dezember 2026
gab es nur eine VM, sie wird beim ersten Besuch samt Platte uebernommen.
Ist die Shell schmaler als die Leiste, laesst sich die Leiste seitlich schieben (Mausrad, Ziehen,
Wischen), die Raender laufen dort weich aus, wo noch etwas kommt.

**Bearbeiten** (bei der VM auf ⋮, Rechtsklick auf ihren Reiter, oder `vm-bearbeiten`): alles auf
einem Blatt wie die Einstellungen bei VMware. Name, System, Emulator, Zustand; Arbeitsspeicher
(v86 128 MB bis 1,5 GB, mit 2 GB bleibt v86 im BIOS haengen; QEMU 256 MB bis 1,5 GB), Prozessoren (QEMU 1 bis 4 Kerne, jeder ein eigener
Thread mit MTTCG; v86 rechnet mit einem Kern, dafuer laesst sich seine **Rechenzeit** auf 75, 50
oder 25 % begrenzen, das gilt sofort), Platte und Verschluesselung, Bildschirm, Tastatur, Netz
(Karte, Anschluss, IP, Router, MAC, Adresse und Ports im lokalen Netz) und der Speicherort: die
IndexedDB-Datenbank und der uebliche Ordner im Browser-Profil. RAM und Kerne gelten ab dem
naechsten Einschalten. Gemessen (Dezember 2026, 28-Thread-PC): v86 schafft rund 380 MIPS;
laeuft etwas Grafisches wie cmatrix auf dem Desktop, frisst das Hin und Her zwischen Programm,
st und X den Kern (Schrift, Schatten-Puffer und Farbtiefe von X aendern daran nichts).
Firefox braucht in der VM mindestens 1 GB, darunter sagt die Shell das, statt ihn zu starten;
`/etc/firefox/policies/policies.json` macht ihn schlank. NetSurf ist viel schneller.

Jede Platte (4 GB, belegt wird nur, was drin ist) liegt in IndexedDB im Browser des
Besuchers (`term/platte.js`). Wie viel belegt ist, wird nur alle paar Sekunden gezählt: Früher geschah das nach jedem
Schreibschub, und mit 600 MB auf der Platte wartete die VM jedes Mal eine Sekunde darauf. Je VM im Menue `⋮`: umbenennen, Passwort, sichern, CD, loeschen.
Im Menue (`Alt+P`) dasselbe fuer die zuletzt benutzte VM: `vm-neu`, `vm-übersicht`, `vm-sichern`,
`vm-laden`, `vm-passwort`, `vm-wegwerf`, `vm-löschen`, `vm-aus`, `vm-umbenennen`, `vm-cd`. In der VM:
`runterladen <datei>`, rein kommen Dateien per Ziehen ins Fenster.

**Passwort fuer die Platte** (freiwillig, beim Einrichten oder spaeter mit `vm-passwort`):
jeder Block ist mit AES-GCM verschluesselt. Der Schluessel ist gewuerfelt, das Passwort
(PBKDF2, 600.000 Runden) schliesst nur ihn auf. Sicherungen bleiben verschluesselt.
Eingelegte CDs und Disketten sind es nicht. Wer das Passwort vergisst, kommt nicht mehr dran.

**Programme mit Fenster** startet man einfach aus der Shell (`xcalc`), die Shell bleibt frei.
Sie gehen auf dem Bildschirm der VM auf und kacheln sich dort wie bei dwm. Zieht man ein Fenster
(sein Schild oben in der Leiste, oder aus dem Fenster heraus) auf eine andere Nummer, liegt es
dort allein und gross, bis man mehr dazuzieht. Die neun Tags des dwm in der VM SIND die Tags
der Seite (`makedesk()` in `vm.js`, `_docker/glappa-linux/desktops.h`). Leere Desktops zeigen den Sternenhimmel
und Knoepfe fuer Programme oder weitere VMs. Ubuntu und Debian bringen ihr eigenes dwm mit,
dort liegt der ganze Desktop auf einem Tag. Wer eine andere Oberflaeche will, schreibt ihren
Startbefehl nach `~/.xsession`.

**Privat ab Werk:** Glappa-Linux enthaelt so wenig wie moeglich und nichts, das nach Hause
telefoniert. Anfragen aus der VM gehen ohne Cookies, Herkunft und Cache hinaus, Namen loest
kein fremder DNS-Server auf. Dazu kleine Werkzeuge in `/usr/local/bin`: `geheim` (Dateien mit
Passwort abschliessen, ganz normales GnuPG), `spurlos` (Ort, Kamera und Datum aus Fotos),
`passwort` (wuerfelt eins). Dateien: `nnn`, Text: `nano`, Bilder: `nsxiv`.

Netz gibt es von selbst nur fuer HTTP ueber den Browser: `apk` und `apt` gehen (ueber die
Spiegel-Pfade im Apache), andere Seiten nur, wenn sie fremde Zugriffe erlauben (CORS).

**Im lokalen Netz wie ein normaler PC:** Ein Browser darf weder lauschen noch rohe Verbindungen
aufbauen. Das macht `tools/vmnetz.py` auf dem PC des Besuchers (nur Python, keine Adminrechte,
lauscht nur im Heimnetz, nicht im VPN, und nimmt Befehle nur von glappa.de). Laeuft es, kommt
die VM mit TCP ueberall hin, und jeder Port, auf dem in ihr jemand lauscht, ist unter der Adresse
des PCs offen. In der VM: `netz`, `netz teilen` (Ordner als Webseite), `netz ssh`. Auf
glappa.de schaltet man es im Menue mit `vm-netz` ein, beim lokalen Testen ist es immer an.

## Schnelle VMs: echtes QEMU auf dem PC

Im Browser bleibt jede VM langsam: Eine Webseite kommt nicht an die Virtualisierung des Prozessors,
v86 und QEMU-WASM muessen jeden Befehl nachmachen (v86 rund 380 MIPS auf einem Kern, gemessen
Dezember 2026). Darum gibt es oben bei „Neue VM“ die **schnellen VMs**: Linux Mint, Ubuntu (LTS),
Debian oder ein eigenes ISO, 64 Bit, mit Desktop und Firefox. Sie rechnen in echtem QEMU auf dem PC
des Besuchers, mit KVM (Linux, unter Windows in WSL), WHPX (Windows) oder HVF (Intel-Mac), so vielen
Kernen und so viel Arbeitsspeicher, wie er im Bearbeiten-Blatt einstellt (vorgeschlagen: die Haelfte
der Kerne, ein Viertel des Speichers). Der Bildschirm kommt per VNC und noVNC in den Reiter.

Das macht `tools/vmturbo.py`, ein Teil von `tools/vmnetz.py` (lokal steckt beides in
`terminal-lokal.py`), alles unter `/netz/turbo/` mit derselben Herkunftspruefung:
- holt das System immer in der neuesten Fassung von der offiziellen Quelle und prueft es gegen
  deren SHA-256-Liste (Mint: kernel.org-Spiegel, Ubuntu: releases.ubuntu.com, Debian: cdimage),
  eigene ISOs laedt die Seite hoch,
- legt die Platte als qcow2 in `~/glappa-vms` an (unter Windows in WSL), die CD bleibt drin: ist
  auf der Platte ein System, startet das, sonst die CD. Hat man „Alles weg beim Ausschalten“ gewaehlt, loescht es die
  Platte, sobald die VM aus ist oder ihr keiner mehr zusieht (`zuschauen()`, `ID.fluechtig`),
- Linux bekommt virtio-Hardware, ein ISO mit Windows-Logo SATA, e1000 und VGA (dem Windows-
  Installer fehlen virtio-Treiber), alles mit 32 Bit einen alten PC mit IDE, RTL8139 und hoechstens 3 GB,
- misst, was jede VM den PC gerade kostet (`last`), fuer die Uebersicht und die Leiste. Das geht mit jedem System darin,
- merkt sich nichts ueber den PC: laeuft es nicht, zeigt die Seite den Startbefehl, den es ihr beim letzten Mal genannt
  hat (`glappaTurbo` im Browser), und geht von selbst weiter, sobald es wieder da ist,
- VNC und QMP lauschen nur auf 127.0.0.1, ans Bild kommt man nur ueber den WebSocket des
  Hilfsprogramms. Ausschalten ist der Ein-Aus-Knopf (ACPI), nach 90 Sekunden der Stecker.
- **Abgeschottet:** Aus einer VM kommt man nicht an diesen PC, an WSL, Docker oder andere VMs (`FILTER`), eine anonyme
  nur ins Internet. Fuer den Fall, dass jemand aus seiner VM in QEMU ausbricht (eine Luecke in einem Geraet), sitzt QEMU
  unter Linux und in WSL in einem **Kaefig** (`kaefig()`, ohne root): seccomp (`-sandbox`: kein Programm starten, ausser
  smbd fuer den gemeinsamen Ordner, keine Rechte wechseln), bubblewrap (das System nur lesbar, /home, /mnt mit den
  Windows-Laufwerken, /run und /tmp leer, sichtbar nur ihre eigenen Platten und Dateien, Grundplatten, ISOs, Treiber) und
  eine eigene Prozessliste (keine Signale an andere VMs oder ihre Filter). QEMU lauscht dann nur an Unix-Sockets in
  `.ID.lauf`, die gewohnten Ports davor haelt ein Pfoertner (`RELAIS`), der nur mit dem Schluessel dieser VM durchlaesst
  (`.ID.relais`, liegt ausserhalb jedes Kaefigs). Das Pinnen rechnet die Thread-Nummern aus dem Kaefig um (`NSpid`).
  Offen bleibt: Das Netz teilt QEMU mit dem PC (sein NAT braucht das Internet). Ein Ausbrecher erreicht also, was in WSL
  auf 127.0.0.1 lauscht und selbst kein Passwort verlangt. `info` meldet `kaefig` und `sandbox`, unter Windows ohne WSL
  (WHPX) gibt es keinen Kaefig.

**Bearbeiten** (⋮ → „Bearbeiten …“) sieht aus wie die Einstellungen von VirtualBox: links die Bereiche, rechts was darin
steckt (`editfast()` in `vm.js`). Die Hardware steht in `c.hw`, nur was vom Profil abweicht, und geht bei jedem Start an
`vmturbo.py anlaufen` (dort steht dieselbe Vorgabe noch einmal): Arbeitsspeicher und Kerne per Schieber, CPU-Pinning (aus,
automatisch auf die letzten Kerne, eigene Liste; per `taskset` auf die Threads aus `query-cpus-fast`, in WSL sind es die
Kerne der WSL-VM), Chipsatz Q35/i440FX, Firmware BIOS/UEFI (EDK2 aus unserem QEMU oder OVMF, Variablen je VM in
`ID.efivars`), Startreihenfolge (`bootindex`), Hardware-Uhr, Zeigergeraet, Grafikkarte (virtio, VGA, Cirrus, VMware),
3D, Bildwiederholrate, GPU-Durchreichen (VFIO, nur Karten an vfio-pci, deren `/dev/vfio/<Gruppe>` der Benutzer oeffnen
darf; unter WSL gibt es keine IOMMU, dann erklaert das Blatt warum), Plattencontroller (virtio, SATA, IDE), Cache,
Platte vergroessern (`qemu-img resize`), CD, Soundkarte (HDA, AC'97, SB16), Netzwerkkarte (virtio, e1000, e1000e,
RTL8139, vmxnet3, keine), MAC-Adresse, Kabel (sofort, `set_link`), USB-Controller, gemeinsamer Ordner und COM1 in eine
Datei. Der **gemeinsame Ordner** liegt in `~/glappa-vms/geteilt/ID`: QEMU startet fuer jede Verbindung der VM zu
10.0.2.4:445 ein eigenes Samba (`guestfwd`, `smb_freigabe()`); `smb=` ginge nicht, unser QEMU ist ohne gebaut. In der
VM: `smb://10.0.2.4/qemu` (Linux) oder `\\10.0.2.4\qemu` (Windows).

**CD, Diskette, Startreihenfolge** (Hilfsprogramm 33): Die ISO waehlt man vor dem Einschalten aus, wie in jedem VM-Programm: unter
Massenspeicher (`laufwerkzeile()` in `vm.js`: Liste der ISOs beim Hilfsprogramm, „ISO vom PC …“, Auswerfen), im Menue ⋮ unter
„CD-Laufwerk …“ (`cdblatt()`, dort auch loeschen) oder beim Einrichten mit „Erst einstellen …“. Bei laufender VM wechselt sie sofort
(`medium_wechseln()`: `eject` und `blockdev-change-medium`). Diskettenlaufwerk (A:, schreibgeschuetzt, bis 2,88 MB) nur mit i440FX.
Die Startreihenfolge ist eine Liste mit Haken und Pfeilen (`startliste()`, `hw.boot` wie `cd,platte`, `startfolge()` macht daraus
`bootindex`; fehlt ein Haken, startet davon nichts, `strict=on`). „Einmal von der CD starten“ gilt nur fuer einen Start (`von: "cd"`).
Steht bei Mini-XP oder Glappa-Linux die CD vorn, startet die VM ohne `-kernel`, der haette sonst immer Vorrang.

**Windows XP und Server 2003** bekommen einen alten PC (i440FX, IDE, USB 1, mit 64 Bit USB 2, AC'97), auch mit 64 Bit (`c.xp`, Profil `alt64`): auf dem Q35
bleibt das Setup der x64 Edition mit STOP 0x000000A5 stehen. Erkannt werden sie am Inhalt der CD (`WIN51…` obenauf, mit 64 Bit dazu
`AMD64`), beim Aussuchen im Browser (`look()` in `bilder.js`) und im Hilfsprogramm (`xp_bit()`, `info.xp`), nicht nur am Namen. Eine VM,
auf der noch nichts installiert ist, stellt sich beim Einschalten von selbst um (`xpmerken()`), eine mit Windows darauf nie. Solange nichts
installiert ist, startet zuerst die CD: ein abgebrochenes Setup hinterlaesst Startsektoren, an denen der PC sonst schwarz haengt.
Ab Hilfsprogramm 38 zeigt der Prozessor XP kein AVX (`OHNE_AVX`): XP gibt die breiten Register nicht frei, jeder solche Befehl ist dort ungültig.
Programme, die nur den Prozessor fragen und nicht auch das System, stürzten damit ab.

**Werkzeuge** im Menue ⋮ einer laufenden schnellen VM (`werkzeug()` in `vmturbo.py`): Einfrieren/Auftauen (QMP
`stop`/`cont`, die Karte zeigt „eingefroren“), Text eintippen (Taste fuer Taste als Scancodes, deutsche oder US-Belegung,
nach jedem Zeichen 15 ms: die PS/2-Tastatur von QEMU puffert nur 16 Bytes), Bildschirmfoto (`screendump`; mit 3D kann
QEMU das nicht, dann fotografiert die Seite ihr eigenes Bild), Strg+Alt+Entf, Reset, Sofort aus. **Schnappschuesse**
(⋮ oder Bereich im Bearbeiten-Blatt) liegen im qcow2 selbst, die Liste liest `bilder()` direkt aus der Datei (geht im
Laufen und ohne Passwort). Laeuft die VM, kommt der Arbeitsspeicher mit (`savevm`/`loadvm`), mit 3D (virgl) geht das in
QEMU nicht, dann nur die Platte (`blockdev-snapshot-internal-sync`), ebenso bei verschluesselter Platte: an `savevm` stirbt
QEMU 11.1 dort (`qcow2_co_encdec: Assertion`) und mit ihm die VM; zurueck auf so einen Stand heisst aus, `qemu-img
snapshot -a`, neu starten. Ein Stand mit Arbeitsspeicher bei ausgeschalteter VM startet sie mit `-loadvm`. **Klonen**
kopiert die ausgeschaltete VM samt Grundplatte, Schnappschuessen und Einstellungen, mit neuer MAC-Adresse.
Verschluesselte Platten fragen dafuer nach ihrem Passwort.

**Grafikkarte durchreichen** (VFIO) geht, wo Linux selbst auf dem Rechner laeuft (nicht in WSL, dort gibt es keine
IOMMU). `grafikkarten()` in `vmturbo.py` liest das sysfs und meldet jede Karte als `bereit` (an vfio-pci, `/dev/vfio/<Gruppe>`
fuer den Benutzer offen), `frei` (das System benutzt sie nicht), `belegt` (`boot_vga` oder ein eingeschalteter Bildschirm) oder
`gesperrt` (keine IOMMU). Fuer eine freie Karte zeigt das Blatt den Befehl fuer `tools/vfio-einrichten.sh`: einmal als root, bindet
die Karte und ihre IOMMU-Gruppe (ohne Bruecken) per `driver_override` an vfio-pci, schreibt eine udev-Regel (bleibt nach dem
Neustart), gibt dem Benutzer `/dev/vfio/<Gruppe>` und memlock unbegrenzt; prueft vorher, ob ein Programm die Karte offen hat.
`--trocken` zeigt nur, `--zurueck` gibt sie dem System wieder, `--trotzdem` nimmt auch die Karte mit dem Bild (Rechner ohne
Bildschirm). Gestartet wird mit allen Funktionen der Gruppe an einer eigenen `pcie-root-port` (Q35), daneben bleibt das
virtio-Bild; ohne genug memlock bricht der Start mit G3 ab. Waehlt man eine Karte, steht das **CPU-Pinning** auf automatisch:
`kernplan()` nimmt ganze Kerne (beide Hyperthreads, die VM sieht `threads=2`), die schnellsten zuerst, den mit CPU 0 zuletzt;
alle uebrigen Threads von QEMU kommen auf die anderen Kerne. Zum Testen ohne echte Karte: `GLAPPA_SYS`/`GLAPPA_DEV` auf ein
nachgebautes sysfs, `GLAPPA_ETC` fuer das Skript.

**Windows XP mit der 3D-Bruecke** (ab Hilfsprogramm 42, nur Linux): fuer heutige Grafikkarten gibt es keinen XP-Treiber, durchreichen
geht also nicht. Liegt auf dem PC die Bruecke (`BRUECKE`, ein eigenes Programm, nicht Teil dieser Seite), startet das Hilfsprogramm sie
mit einer XP-VM (`bruecke_an()`: `start.sh ID ORDNER KERNE`) und gibt ihr einen eigenen QMP-Socket (`.ID.lauf/spiel`) fuer Tastatur und
Maus. Sie endet mit der VM. Das Pinning steht fuer so eine VM von selbst auf automatisch, die Bruecke bekommt die uebrigen Kerne. Im
Menue der VM: „Direkt auf den Bildschirm“ (`direkt()`), das Bild geht dann ohne Browser und ohne Video auf den Monitor.
Protokoll: `ID.bruecke.log`.

**Windows 10 und 11** (Karte „Windows“ bei Neue VM, `win64` in `vm.js`, Profil `windows` in `vmturbo.py`): eingerichtet wie eine gute
Windows-VM im Virtual Machine Manager. Das ISO laedt man selbst bei Microsoft (die Seite verlinkt die Download-Seite), ein Windows-ISO
unter „Eigenes System“ landet auch hier (aeltere wie XP/7 nicht, `ALTWIN`). Was die VM bekommt (`anlaufen()`, `win_faehig()`):
- Q35 mit SMM, UEFI mit **Secure Boot** (OVMF `*.ms.fd` mit Microsofts Schluesseln, Variablen je VM in `ID.efivars`), ein eigener
  **TPM 2.0** je VM (`swtpm`, Zustand in `ID.tpm/`, endet mit QEMU). Unser QEMU ist ohne TPM gebaut, dann nimmt Windows das QEMU des
  Systems (`win_faehig()` probiert es aus). Fehlt etwas (kein swtpm/ovmf, Windows als Wirt, WHPX kann kein SMM), ueberspringt
  Windows 11 die Pruefung per Antwortdatei (`LabConfig`, wie Rufus).
- **Hyper-V-Optimierungen** und KVM versteckt (`HYPERV`: hv-relaxed, -vapic, -spinlocks, -vpindex, -synic, -stimer, -frequencies,
  -time, -tlbflush, -ipi, `hv-vendor-id`, `kvm=off`), Uhr in Ortszeit mit `driftfix=slew`, kein HPET, `kvm-pit` verzoegert, S3/S4 aus.
  Mit Pinning sieht Windows dazu die Caches des Prozessors (`host-cache-info`).
- virtio fuer Platte und Netz. Die Treiber kommen als CD: **virtio-win** (`TREIBER`, feste Fassung mit selbst gemessener SHA-256,
  Fedora veroeffentlicht fuer das ISO keine), geladen nach `~/glappa-vms/treiber/` vor dem ersten Start (`turbo.hole("virtio")`).
  Beim Installieren liegt dazu eine **Antwort-CD** im Laufwerk (`antwort_cd()`, `ANTWORT`): sie sagt dem Setup nur, wo die Treiber
  liegen (jeder Laufwerksbuchstabe, den die CD bekommen koennte), und installiert in `specialize` Netz, Ballon & Co. und den
  Grafiktreiber (`viogpudo`) mit `pnputil`. Dazu legt sie `glappa-treiber.cmd` (`TREIBER_SKRIPT`) als `SetupComplete.cmd` ab: am Ende
  des Setups, vor der ersten Anmeldung, installiert es still das ganze Treiberpaket von der Treiber-CD (`virtio-win-gt-x64.msi`), mit
  dem Dienst `VioGpuSrv`, der die Aufloesung jeder neuen Fenstergroesse nachfuehrt (Protokoll: `C:\Windows\Temp\glappa-treiber.log`).
  Den Dienst gibt es nur mit `ADDLOCAL=ALL`: ohne laesst das Paket sein Feature `FE_viogpudo_service` aus.
  Sprache, Edition, Schluessel und Platte fragt das Setup wie immer. Das **Konto** kann man schon beim Einrichten festlegen (Abschnitt
  „Dein Konto“): dann steht in der Antwortdatei ein lokales Konto (Administrator, `KONTO`), wahlweise mit automatischer Anmeldung
  (`ANMELDEN`) und eigenem Namen des PCs (`RECHNER`), und das Setup fragt nicht nach einem Microsoft-Konto. Das Passwort steht darin so
  kodiert, wie es der System Image Manager schreibt (kein Schutz), darum ist die Antwort-CD nur fuer den Benutzer lesbar und beim
  ersten Start nach dem Setup weg. Lizenz und Datenschutz fragt das Setup weiter selbst. Der leere Produktschluessel mit `WillShowUI=Always` muss
  drin sein, sonst bricht das Setup mit „<ProductKey> kann nicht gelesen werden“ ab. Gemessen (Dezember 2026, Win11 23H2): Setup
  sieht die virtio-Platte sofort.
- **Bild:** virtio-vga (wie `<video><model type='virtio'/>`). Mit VGA bliebe Windows bei der Aufloesung der Firmware (1280 x 800),
  mit dem Grafiktreiber folgt es dem Fenster und im Vollbild dem Monitor. Ein Windows, das schon vorher installiert war, holt den
  Treiber ueber `⋮`, Werkzeuge, „Bildschirm mitwachsen lassen“ nach (`mitwachsenwin()`): die Seite oeffnet „Ausfuehren“ (Windows+R)
  und tippt `msiexec` fuer das Treiberpaket, Windows fragt einmal nach. Welche Karte eine laufende VM hat, meldet das Hilfsprogramm
  (`laufen.vga`), so sagt die Seite auch, wenn sie dafuer einmal aus- und wieder eingeschaltet werden muss.
- Die Windows-CD fragt „Press any key to boot from CD“ nur ein paar Sekunden: solange die Platte leer ist, drueckt das Hilfsprogramm
  in den ersten 15 s selbst F12 (`anstossen()`), das tut sonst nirgends etwas.
- Grafikkarte durchreichen und Pinning gehen schon beim Einrichten (Abschnitt Leistung), mit dem Freigabe-Befehl fuer eine freie
  Karte. Mit durchgereichter Karte kann das Bild von QEMU ganz weg (Anzeige, Grafikkarte „keine“, `-vga none`, wie `<video none>`):
  dann gibt es nur den Bildschirm an der Karte, Tastatur und Maus kommen weiter ueber die Seite.

**Platten:** Beim Einrichten (Abschnitt „Platten“) und unter Bearbeiten, Massenspeicher, bekommt eine VM weitere Platten (`hw.platten`):
neue liegen in `~/glappa-vms/platten/ID-NAME.qcow2` (mit Passwort, wenn die VM eins hat, weg mit der VM), vorhandene bleiben, wo sie
sind (`weitere_platten()`). virtio braucht in Windows den Treiber von der Treiber-CD, SATA (eigener AHCI-Controller `zsata`) geht gleich.
Windows kann auch von einer **vorhandenen Platte** starten, auf der es schon installiert ist (etwa aus VirtualBox, `hw.system`, Format
qcow2, raw, vdi, vmdk, vhdx oder vhd, `bild_art()`): `ID.qcow2` wird nur ein Verweis darauf, Loeschen nimmt den Verweis weg. Controller
und Firmware stellt man so ein, wie Windows installiert wurde; der TPM-Chip ist neu (BitLocker fragt dann einmal nach dem
Wiederherstellungsschluessel). Welche es gibt, sucht `platten()` (`POST platten`): in den Speicher-Pools von libvirt und im eigenen
Ordner, drei Ebenen tief. Eine eigene VM nimmt nur, was QEMU als dieser Benutzer lesen und schreiben darf (sonst P1).
In WSL gibt es die Auswahl „Vorhandene dazu“ nicht. Dort (und überall) nimmt das Hilfsprogramm ab 38 auch eine Datei `~/glappa-vms/ID.platten`:
`[{"pfad": "/mnt/n/spiele.img", "format": "raw", "bus": "virtio", "platz": 7}]`. `platz` ist der Steckplatz (PCI): bleibt er gleich, sucht Windows
keinen neuen Treiber. Die Seite kennt diese Platten nicht; fehlt die Datei, startet die VM ohne sie.

**Aus dem Virtual Machine Manager** (Karte bei Neue VM, wenn libvirt da ist, `uebernehmen()` und `editlibvirt()` in `vm.js`, `lv_*` in
`vmturbo.py`): Eine VM, die schon im Virtual Machine Manager steht, nimmt die Seite so, wie sie ist, samt durchgereichter Grafikkarte,
USB-Controller und Netzwerkkarte, festen Kernen, Hugepages, TPM und UEFI-Variablen. Sie zieht nicht um: libvirt betreibt sie weiter und
macht als root, was das Hilfsprogramm nicht darf (Geraete beim Start vom PC loesen und danach zurueckgeben, `managed='yes'`, Hugepages,
Hooks in `/etc/libvirt/hooks/qemu`, Rechte an den Platten). Das Hilfsprogramm steuert sie mit `virsh` an `qemu:///system`, ohne Passwort fuer
jeden in der Gruppe `libvirt` (`GLAPPA_LIBVIRT` fuer eine andere Adresse). Auf der Seite steht nur ihre Karte (`ID.karte` mit `libvirt.uuid`,
ohne Platte hier); Entfernen nimmt nur die Karte weg, im Virtual Machine Manager bleibt alles.
- Einschalten, Ausschalten (`virsh shutdown`, ohne Stecker nach einer Frist: Windows-Updates beim Herunterfahren brauchen lange), Sofort
  aus, Einfrieren, Reset, Strg+Alt+Entf (QMP durch libvirt, `lv_qmp()`), Bildschirmfoto (`virsh screenshot`), Last (`virsh domstats`).
  Gestartet im Virtual Machine Manager, steht sie hier auch als laufend (`lv_finden()`), und aus in ihr selbst ist sie auch hier aus.
- Das Bild: mit „Bild in dieser Seite“ bekommt sie ein VNC auf 127.0.0.1 neben ihrer Spice-Anzeige. Hat sie keins oder Grafikkarte „keine“
  (Bild nur am Anschluss der durchgereichten Karte), sagt die Seite das, statt ein leeres Bild zu zeigen.
- Bearbeiten wie im Virtual Machine Manager (`lv_aendern()`): Arbeitsspeicher, Hugepages, Kerne und Pinning (so lassen, automatisch wie
  `kernplan()` mit `vcpupin` und `emulatorpin`, eine Liste, aus), Platten (herausnehmen, Controller, Cache, neue im Pool der ersten Platte,
  vorhandene), PCI- und USB-Geraete, Grafikkarte, VNC, Soundkarte, Netzwerkkarten, Autostart. Firmware, TPM, Chipsatz bleiben (ein
  installiertes System startet nur damit). Geaendert wird ihr XML mit `virsh define --validate`, was nicht im Blatt steht, bleibt
  unangetastet. Vorher liegt der alte Stand in `~/glappa-vms/libvirt/NAME-DATUM.xml` (die letzten 20), zurueck: `virsh define DATEI`.
- Beim Durchreichen sagt das Blatt, was dem PC dann fehlt (`pci_geraete()`): die Karte mit seinem Bild, die Netzwerkkarte mit seinem
  Internet, welche USB-Geraete an einem Controller haengen. Gesperrt sind Platten-Controller, auf denen das System laeuft, und alles,
  was sich die IOMMU-Gruppe mit dem Chipsatz teilt. Was in derselben Gruppe steckt, hakt es mit an.
- Schnappschuesse, Klonen, Vergroessern und Dateien hineingeben macht bei diesen VMs der Virtual Machine Manager.

**CPU-Pinning automatisch** (`kernplan()`): ganze Kerne als Paare, sobald es genug Kerne mit Hyperthreading gibt, auch wenn andere
keins haben (Intel ab der 12. Generation: nur die P-Kerne). 16 Kerne auf einem Intel mit 8 P- und 12 E-Kernen sind so die 8 P-Kerne mit beiden Threads
(CPU 0-15, VM `threads=2`), QEMUs uebrige Threads laufen auf den E-Kernen, genau wie man es im Virtual Machine Manager mit `vcpupin`
und `emulatorpin` eintraegt. Unter Windows ohne WSL (WHPX) fragt `win_kerne()` Windows nach Kernen und P/E (`EfficiencyClass`),
`win_pinnen()` setzt die Threads mit `SetThreadAffinityMask`.

**Anderer Rechner:** Eine Seite aus dem Internet darf nur mit `http://localhost` reden. Eine Linux-Maschine mit KVM steuert man
darum ueber einen SSH-Tunnel: dort `python3 vmnetz.py`, auf dem PC `ssh -N -L 8097:localhost:8087 benutzer@rechner`, im Blatt
Bearbeiten unter Allgemein, Rechner, `http://localhost:8097` eintragen (`glappaHelfer` im Browser, `turbo.js helfer()`).

**Von selbst starten:** `python vmnetz.py --einrichten` (fragt nach dem Einverstaendnis) meldet den Link `glappa-hilfe://` an
(Windows: HKCU\Software\Classes, Linux: .desktop + xdg-mime) und einen Autostart (Windows: Run, Linux: systemd-Benutzerdienst
mit linger, sonst XDG-Autostart). Laeuft es nicht, oeffnet die Seite beim naechsten Klick auf eine schnelle VM den Link
(`turbo.wecken()`), der Browser fragt beim ersten Mal. `--entfernen` nimmt alles heraus. Laeuft schon eins, beendet sich ein
zweites gleich; `POST /netz/turbo/beenden` beendet es (die VMs laufen weiter). `--einrichten` loest ein laufendes
(aelteres) Hilfsprogramm ab (`abloesen()`: Dienst anhalten oder `beenden`) und startet sich gleich selbst (`loslaufen()`).

**Arbeitsspeicher** (ab Fassung 39): Vor jedem Start rechnet `speicher_frei` nach, ob er für noch eine VM reicht: was frei ist, minus was
laufende VMs zugesagt bekamen und noch nicht benutzen. Reicht er nicht, kommt Kennung `R1`, und die Seite bietet weniger an oder „Trotzdem
starten“ (`speichervoll` in `vm.js`). Vorher beendete Linux irgendwann eine der VMs (OOM). Passiert das doch, steht es in `info` (`beendet`).
Reißt das Bild einer laufenden VM ab, holt die Seite es von selbst zurück (`zurueckholen`), in wachsenden Abständen bis 10 s.

**Haelt sich selbst aktuell** (ab Fassung 7, `WERKZEUGE` in `vmturbo.py` und `vm.js`): Verlangt die Seite mehr, als das
Hilfsprogramm kann (H3), stoesst sie ohne Klick `POST /netz/turbo/aktualisieren` an (`aktualisiere()` in `vm.js`, hoechstens jede
Minute, nach einem Fehler erst nach zehn). Es holt `vmnetz.py` und `vmturbo.py` von `https://home.glappa.de/tools/`, sonst von
GitHub (`NEU_VON`), nimmt sie nur, wenn beide vollstaendig und Python sind und mindestens die verlangte Fassung haben (nie eine
aeltere), legt die alten als `.alt` daneben und startet sich mit `os.execv` neu: derselbe Prozess, auch fuer systemd, die VMs laufen
weiter. Windows kennt kein echtes exec: dort startet es einen neuen Prozess (`GLAPPA_NEUSTART`, der wartet, bis der Port frei ist)
und endet. Bis Fassung 10 scheiterte das unter Windows still (ohne Konsole, pythonw, ist `sys.stdout` None): die neue Fassung lag
auf der Platte, im Speicher lief die alte. Ab Fassung 11 loest ein neu gestartetes Hilfsprogramm ein aelteres laufendes ab
(`aelteres_abloesen()` in `vmnetz.py`), darum zeigt H3 dann „Jetzt neu starten“ (der Link `glappa-hilfe://`). Liegt die neue
Fassung schon da, laedt es sie nicht nochmal (`platten_fassung()`). Solange das Aktualisieren laeuft, zeigt die Seite keinen
Fehler, nur eine ruhige Zeile (`still` in `diagnose()`), den Kasten erst, wenn es scheitert oder nach 25 s nicht neu gestartet ist.
Nicht aus einem Git-Ordner und nicht im Testserver (`selbst_ordner()`). Fruehere Fassungen koennen das nicht, neu starten
holte dort keinen neuen Code (es startet wieder dieselbe Datei): H3 zeigt fuer sie einmal den Befehl unten.

**Einrichten mit einem Befehl** (`einbefehl()` in `vm.js`, steht bei H0, H3 und in der Anleitung): laedt `vmnetz.py` und
`vmturbo.py` von der Seite selbst (`/tools/`, sonst von GitHub) nach `~/.local/share/glappa-hilfe` (Windows:
`%LOCALAPPDATA%\GlappaHilfe`) und ruft `--einrichten` auf. Derselbe Befehl holt spaeter eine neue Fassung. Mehr geht nicht: eine
Webseite darf nichts auf dem PC installieren, und die Erlaubnis des Browsers fuer das lokale Netz gibt nur der Mensch.
Die Diagnose zeigt H2 („Browser wartet“) nur, wenn hier schon einmal ein Hilfsprogramm lief: „prompt“ meldet der Browser auch,
wenn es gar keins gibt, dann ist es H0.

**memlock fuer den Dienst:** `limits.d` gilt nur fuer Anmeldungen mit PAM. Der systemd-Benutzerdienst bekommt seine Grenzen vom
Dienstverwalter des Benutzers (Linux Mint: 8 GB), darum schreibt `vfio-einrichten.sh` dazu
`/etc/systemd/system/user@UID.service.d/90-glappa-memlock.conf` (`LimitMEMLOCK=infinity`). Wirkt ab dem naechsten Start des
Rechners (mit linger laeuft der Dienstverwalter ueber das Abmelden hinaus).

**Fehler** haben eine Kennung, eine Ursache und Schritte mit Knopf oder Befehl (`diagnose()`/`hilfebox()` in `vm.js`, sie sehen
alle paar Sekunden nach und machen von selbst weiter): H0 nicht eingerichtet, H1 laeuft nicht, H2 Browser verbietet/fragt,
L1 libvirt fehlt oder gesperrt (Gruppe libvirt), L2 libvirt startet sie nicht (mit dem Grund, `lv_fehler()`), L3 VM gibt es dort nicht mehr,
P1 vorhandene Platte gehoert nicht dem Benutzer,
H3 veraltet, H4 anderer Rechner antwortet nicht, Q1 QEMU fehlt, K1 KVM gesperrt, G2 Karte nicht freigegeben, G3 memlock zu klein.

**Nutzungsbedingungen:** Vor der ersten Nutzung (Neue VM, Einschalten, Bearbeiten) eine Kurzfassung zum Abhaken, ganz in
`vm-bedingungen.html`. Die Zustimmung steht mit Fassung (`BEDINGUNGEN` in `vm.js`) im Browser; eine neue Fassung fragt neu.

**Dateien** zieht man einfach in das Fenster einer schnellen VM (oder ⋮, „Dateien hineingeben …“). Glappa-Linux (64-Bit)
nimmt sie ueber einen eigenen Anschluss (virtio `glappa.post`, `/etc/glappa/post`, laeuft als der Benutzer) und legt sie
nach `~/Downloads`, gemessen 300 MB in gut 2 s. `runterladen DATEI` gibt sie als Download an den Browser zurueck. Jedes
andere System bekommt sie als CD ins Laufwerk (`cd_abbild()` in `vmturbo.py`, ISO 9660 mit Joliet), dafuer braucht darin nichts
installiert zu sein. Ordner muss man vorher packen.

**Im lokalen Netz:** Von selbst ist eine schnelle VM nicht zu erreichen. Im Bearbeiten-Blatt traegt man Ports ein, in
Glappa-Linux (64-Bit) gehen auch `netz teilen`, `netz ssh`, `netz auf PORT` und `netz zu PORT`. Geoeffnet wird genau dieser
Port an drei Stellen: in der Firewall der VM (`offen` in `/etc/glappa/draht`), in QEMU (`hostfwd`, nur 127.0.0.1) und auf der
Adresse des PCs im Heimnetz (`Tuer` in `vmturbo.py`). Ist die VM aus, ist alles wieder zu.

**SSH mit Schluessel** (Bearbeiten, Netzwerk, SSH-Schluessel, `sshblatt()` in `vm.js`, `term/ssh.js`): Ein Schluesselpaar
entsteht im Browser (WebCrypto, Ed25519, privater Teil im Format von OpenSSH), oder man fuegt eigene oeffentliche Schluessel ein.
Der private Schluessel geht nur als Datei oder in die Zwischenablage, gespeichert wird er nirgends; die Karte merkt sich nur die
oeffentlichen (`c.ssh`). Glappa-Linux (64-Bit) bekommt sie sofort und bei jedem Start ueber den Draht (`ssh BASE64`,
`/etc/glappa/ssh`): sie stehen dann zwischen zwei Merkzeilen in `~/.ssh/authorized_keys` (eigene Zeilen dort bleiben), und
dropbear laeuft mit `-s`, nimmt also kein Passwort an, solange einer eingetragen ist (Antwort `ssh ANZAHL an|aus`). Sind alle weg,
gilt wieder das Passwort. Mint, Ubuntu und Debian haben keinen Draht: die Seite tippt einen Befehl ins Terminal der VM
(`ssh.befehl()`), der die Schluessel eintraegt, den SSH-Server bei Bedarf installiert und mit
`/etc/ssh/sshd_config.d/00-glappa.conf` auf nur Schluessel stellt (`PasswordAuthentication no`, `AuthenticationMethods publickey`);
er fragt einmal nach dem Passwort fuer sudo und sagt am Ende, was `sshd -T` meldet. Windows und andere: von Hand.

**Aus dem Internet** (wahlweise, Standard aus): Unter Bearbeiten, Netzwerk, „Aus dem Internet“ bekommt jeder offene Port einen
Port aussen am Router (`c.internet`, `POST ports` mit `internet`). Das Hilfsprogramm sucht den Router per UPnP-IGD (SSDP, dann
`AddPortMapping`) oder NAT-PMP (`Router` in `vmnetz.py`, eine Stunde gueltig, alle 20 Minuten erneuert; Router, die nur
unbefristete kennen, raeumt der naechste Start ab, `~/.glappa-router.json`) und leitet ihn an die `Tuer` auf dem PC weiter. Die Seite
zeigt die oeffentliche Adresse und warnt, wenn der Router selbst keine hat (DS-Lite, CGNAT) oder das Internet des PCs ueber ein VPN
geht. Kann der Router es nicht, steht dort, was man von Hand eintraegt (TCP, Port aussen an die Adresse des PCs, Port der Tuer).
Ein SSH-Server, der Passwoerter annimmt, kommt nie hinaus (`ssh_pruefen()`: Anmeldung `none` mit `ssh` vom PC, der Server nennt
seine Wege); der Router fragt jede Minute nach und schliesst, sobald es nicht mehr passt, ebenso, wenn die VM aus ist.
`GLAPPA_ROUTER=http://ROUTER:PORT/beschreibung.xml` nimmt diesen Router, statt zu suchen.

**Glappa-Linux (64-Bit)** (ganz oben bei den schnellen): unser eigenes System in 64 Bit, gebaut aus
`_docker/glappa-turbo/` (`build.sh`, Alpine x86_64). Es kommt nicht als ISO, sondern als Grundplatte
(`~/glappa-vms/basis/glappa64-FASSUNG/`, qcow2 plus Kernel und initramfs); jede VM bekommt darueber
ihre eigene Platte, die nur haelt, was sich aendert, und startet in Sekunden. QEMU startet den
Kernel direkt und gibt Name, Tastatur und Zeitzone der Seite mit (`glappa.*` wie im Browser).
Der Kernel gehoert in der VM deshalb nicht `apk`: `sudo apk upgrade` aktualisiert alles ausser ihm.
Gibt es eine neuere Grundplatte, wird eine bestehende VM beim Einschalten auf deren Stand gebracht (etwa
3 s): `umzug()` in `vmturbo.py` startet kurz das neue System mit der Platte der VM daneben, und
`/etc/glappa/umzug` tauscht dwm, st, `/etc/glappa`, unsere Befehle und die Kernelmodule. Dateien,
Programme und Einstellungen des Users bleiben, vorher gibt es einen Schnappschuss, der bei einem Fehler zurueckkommt.
Pakete (Firefox) kann `umzug` nicht bringen, es hat kein Netz: Die holt sich die VM beim ersten Start danach einmal selbst
(`apk upgrade` im Hintergrund, `/etc/glappa/rc`, gemerkt in `/var/lib/glappa/stand`; gemessen rund 30 s, ab Fassung a0f91a6d1e97).
Jede VM hat ihre eigene `/etc/machine-id`: Der Bau loescht sie aus dem Abbild, dbus legt beim ersten Start eine an. Loeschen, nicht
leeren, an einer leeren Datei scheitert `dbus-uuidgen --ensure`. Bis a0f91a6d1e97 hatten alle VMs einer Fassung dieselbe, `umzug`
nimmt genau diese fuenf weg. "Privat surfen" bekommt bei jedem Start eine neue.
Alte Grundplatten darum nicht loeschen, solange eine `ID.basis` sie nennt.
- **Ein Fenstermanager fuer alles:** Das dwm in der VM hat keine eigene Leiste, seine neun Tags sind die
  Desktops 1 bis 9 der Seite (`_docker/glappa-linux/desktops.h`, wie im Glappa-Linux im Browser). Jedes
  Fenster hat oben sein Schild: auf eine Zahl ziehen oder Alt+Umschalt+Zahl legt es dorthin. CPU, RAM und
  Netz stehen auch oben. Der Draht dazwischen ist ein virtio-Anschluss: `/etc/glappa/draht` in der VM,
  `vmturbo.py` (`/netz/turbo/draht`), `fenster()` in `term/vm.js`. VMs ohne diesen Draht (Mint, eigene
  ISOs, aeltere Grundplatten) sind als Ganzes ein Fenster und lassen sich genauso verschieben.
- st mit Zurueckblaettern (Umschalt+Bild auf/ab, Mausrad), Zoom (Strg+Mausrad) und Umbruch beim Groessenwechsel, dmenu. Alt+w Firefox,
  Alt+Umschalt+w Firefox ueber Tor, Alt+e nnn, Druck Bildschirmfoto (Alt+Druck Ausschnitt). `glappa` zeigt alles.
- Das Bild folgt dem Fenster: noVNC meldet die Groesse, QEMU gibt sie der Grafikkarte als beste
  Aufloesung, `/etc/glappa/anpassen` stellt sie ein (Xfce in Mint und Debian tut das nicht selbst).
- Schon das Hochfahren fuellt das Fenster: `modules=virtio_gpu` laedt den Grafiktreiber zuerst, und die
  Seite gibt beim Start die auf den Punkt genaue Groesse mit. Weicht sie auch nur um 2 Punkte ab, faellt
  die Textkonsole (und Mint) auf 1024 x 768 zurueck; darum meldet die Seite 15 s lang keine neue.
- Die Tastatur der VM: Chromium sagt sie (Keyboard-API). Firefox nicht, dort verraet sie die erste Taste, auf
  der Y, Z, Q oder Oe steht (gemerkt in `glappaTastatur`), bis dahin die Sprache des Browsers, sonst die
  Zeitzone (Berlin: QWERTZ). Aendert sie sich, stellt die Seite eine laufende VM sofort um (`setxkbmap`).
- **Einrichten wie ein neuer PC:** Wer eine schnelle VM anlegt, wird gefragt: Platte verschluesseln? Dann
  bekommt das qcow2 LUKS (AES-256, von QEMU), das Passwort bleibt nur im Speicher der Seite und erreicht QEMU
  als Datei, die nur der eigene Benutzer lesen kann und die nach dem Start sofort wieder weg ist; beim
  Einschalten fragt die Seite danach, ein falsches lehnt QEMU ab. Bei Glappa-Linux (64-Bit) dazu der
  Benutzer: Name, Passwort, sudo ja/nein, beim Start anmelden ja/nein. Das geht nur beim allerersten Start
  ueber QEMUs `fw_cfg` hinein, `/etc/glappa/konto` richtet ihn ein (der Benutzer bleibt uid 1000, er wird
  nur umbenannt), `/etc/glappa/anmelden` fragt vor dem Desktop. Mit Passwort fragt `sudo` (doas) danach.
  Tor starten darf jeder ohne Passwort (`/etc/glappa/tordienst`).
- Ist kein Fenster mehr offen (etwa `exit` im letzten Terminal), geht die VM still aus.
- **Musik und Video:** `mpv` (mit `xdg-utils`, `feh`, `file`): ein Doppelklick in `nnn` oder `xdg-open DATEI` spielt MP3,
  FLAC, MP4, MKV usw. in einem Fenster mit Leiste zum Spulen (`/etc/mpv/mpv.conf`, `/etc/xdg/mimeapps.list`), Bilder
  zeigt `feh`. Firefox spielt MP3 und H.264-Videos (ueber die Bibliotheken von mpv). Der Ton geht als Strom an die Seite.
  Programme, die eine neuere Grundplatte mitbringt (`/etc/glappa/pakete`), holt sich eine bestehende VM beim naechsten
  Start einmal selbst (`/etc/glappa/rc`, gemerkt in `/var/lib/glappa/geholt`); das braucht Internet und rund eine Minute.
- **Grafikkarte und 240 Hz:** Linux-VMs zeichnen auf der Grafikkarte des PCs (virtio-gpu mit virgl), unter Windows ueber WSL
  auf jeder Karte (Mesa d3d12), unter Linux auf AMD, Intel und Nouveau (Mesa liegt bei), sonst ohne. Dafuer laedt das
  Hilfsprogramm unser eigenes QEMU (`_docker/glappa-qemu/`, 24 MB, Release wie die Grundplatten, `qemu` in `FERTIG`): es
  findet die Karte selbst (`karte()`), die Seite misst die Bildrate des Monitors (`hertz()` in `turbo.js`) und meldet sie
  der VM als ihre (EDID). Bewegt sich viel, kommt das Bild als H.264 (NVENC auf NVIDIA, sonst x264), entschluesselt von der
  Grafikkarte des Browsers (WebCodecs), steht es wieder still, einmal verlustfrei. Gemessen mit Mint auf einer NVIDIA-Karte in
  2560 x 1384: `glxinfo` zeigt „virgl (D3D12 (NVIDIA …))“, glxgears 467 Bilder/s in der VM, an der
  Seite rund 100 Bilder/s bei kleinen Aenderungen und 67 Bilder/s als Video bei Vollbild-Bewegung. Mint braucht mit
  Grafikkarte 40 bis 60 s bis zum Desktop, bis dahin ist das Bild wirklich schwarz. Im Bearbeiten-Blatt laesst sich die
  Grafikkarte je VM abschalten. Echtes Durchreichen (PCI-Passthrough) geht unter Windows nicht, die Karte wird geteilt.
  Bremse war vorher QEMUs VNC: nach jedem Durchgang ohne Neues wartete es 50 ms (`glappa.patch`, `vnc_refresh`).
  In Glappa-Linux (64-Bit) zeichnet mit Grafikkarte auch die VM selbst darauf: `/etc/glappa/rc` sieht im Kernel-Protokoll
  `features: +virgl`, stellt X auf glamor (mit DRI3) und legt `/run/glappa/3d` an, dann nimmt Firefox WebRender auf der
  Karte und scrollt weich (`glappa.cfg`). Vorher zeichnete X ohne Beschleunigung und Firefox auf dem Prozessor, jedes Bild
  ging so einmal durch virgl auf die Karte und zurueck: beim Scrollen kamen rund 45 Bilder je Sekunde, jetzt rund 100
  (gemessen in 1776 x 1232 auf einer NVIDIA-Karte). Ohne 3D (virtio-vga, kein virgl) bleibt alles wie vorher, Firefox
  zeichnet in Software und springt beim Scrollen. Das erste Video nach jeder neuen VNC-Verbindung braucht rund 0,2 s,
  solange NVENC anlaeuft.
- `neofetch` zeigt unser Logo (die Dose aus `img/favicon.ico`, weichgezeichnet, in echten Farben) und „Glappa OS (basiert auf
  Alpine Linux)“ (`/etc/glappa/neofetch.conf`).
- Tasten: Sie gehen an die VM, nur Alt+1 bis 9 (auch mit Umschalt) immer an die Seite. Strg+Alt+G gibt
  sie alle der Seite zurueck, bis man in die VM klickt oder den Tag
  wechselt. Beim Verlassen laesst die Seite Strg, Alt und Umschalt in der VM los, sonst klemmen sie.
- Gemeinsame Zwischenablage (Text, auch in Mint, Ubuntu, Debian nach `sudo apt install spice-vdagent`):
  QEMU reicht sie ueber `qemu-vdagent` (ab 6.1) an noVNC. PC -> VM geht nur bei Strg+V, die VM kann die
  Zwischenablage des PCs nicht belauschen; VM -> PC, sobald man in der VM kopiert. `term/turbo.js` holt den
  Text ueber das normale Einfuegen des Browsers (keine Erlaubnis noetig, auch in Firefox) und packt ihn
  selbst: QEMU verwirft seit der Korrektur zu CVE-2023-3255 (bis Version 9) Text ohne zlib-Ende, und
  noVNC schickt keins.
- Zwischenablage als Einbahnstrasse (⋮ der VM, „Bearbeiten …“, Allgemein: „nur vom PC in die VM“, bei Windows XP und aelter von
  Haus aus): Strg+V tippt den Text vom PC Taste fuer Taste in die VM, sie braucht dafuer keinen Treiber und bekommt den Text nie
  als Zwischenablage. Meldet die VM selbst etwas Kopiertes, wirft `term/turbo.js` (`ablage`) es weg, auf dem PC kommt nichts an. Hat man
  zuletzt in der VM kopiert (Strg+C, X, Einfg), fuegt Strg+V dort dieses ein, Strg+Umschalt+V nimmt immer den Text vom PC. Esc oder ein
  Klick bricht das Eintippen ab, hoechstens 10000 Zeichen. Die Tastatur der VM muss stimmen (steht daneben, XP mit 64 Bit: US), sonst kommen
  Sonderzeichen verdreht an. Zeichen, die sie nicht hat, gehen bei Windows ueber Alt und den Ziffernblock.
- Auflösung von Windows XP und Server 2003 (⋮ der VM, Werkzeuge, „Auflösung …“): vorgeschlagen ist „dem Fenster folgen“, dazu eine
  Vergrößerung (100 bis 200 %: XP bekommt entsprechend weniger Platz, die Seite zeigt es größer). XPs eigener Treiber kann genau die
  Größen, die im BIOS der Grafikkarte stehen. `vmturbo.py` (`vgabios`) schreibt beim Einschalten die gebrauchten hinein (`modi` von der
  Seite: Fenster, Vollbild, die letzten Fenster) und bindet es mit `-global VGA.romfile=` ein. XP versteckt alles über 1920 x 1080, weil der
  Monitor von QEMU sich kleiner beschreibt. `term/aufl.exe` (Quelle und Bau: `tools/aufl/`) hebt das auf (PruningMode 0) und stellt um: Die
  Seite legt es als CD ein, öffnet „Ausführen“ und tippt den Aufruf. Danach bleibt es da und hört auf Strg+Alt+Umschalt+A bis J (Ziffern
  gehen nicht, Strg+Alt+Ziffer schaltet in QEMU auf dessen Konsole um), so folgt XP jeder neuen Fenstergröße. Ist das Bild im Vollbild
  trotzdem kleiner als der Bildschirm, sagt die Seite das in einfachen Worten, mit einem Knopf, der es richtet (`xpzuklein`, `xpstellen`).
  Programme, die ihre Liste ohne EDS_RAWMODE holen, sehen in XP auch mit PruningMode 0 nichts über etwa 1920 x 1130.
- Windows XP flüssiger (gemessen an XP x64, Hilfsprogramm ab 36). **Mauszeiger:** XP malt ihn ohne Grafiktreiber ins Bild, er hinkt der Hand
  um den ganzen Weg VM, Video, Browser hinterher. `aufl.exe` (ab `AUFLFASSUNG` 2) macht ihn durchsichtig und meldet an COM1, welcher es
  gerade wäre, mit seinem Bild. Das Hilfsprogramm liest mit (`Zeigerdraht`), die Seite zeichnet ihn selbst (`eigenermaus`, `zeigerbild`). Nur
  solange jemand zusieht: es schickt jede Sekunde ein paar Zeichen hinein, bleiben die aus, kommt der gemalte zurück. Es müssen 16 sein: XP reicht von COM1 erst weiter,
  wenn 14 da sind. Mit einem je Sekunde (bis Fassung 36) kam zwischendurch der gemalte dazu, und man sah zwei. Farbige Zeiger (bis 32 x 32) kommen als
  RRGGBBAA mit. Bewegte (`.ani`) lässt XP nicht ersetzen, die malt es weiter selbst. **Maustaste 4 und 5:** VNC kennt sie nicht, die VM bekommt dafür die Tasten „Zurück“ und „Vor“ (`BrowserBack`, `BrowserForward`). **USB 2:** an USB 1 meldet
  sich das Tablet 125-mal in der Sekunde, an EHCI bis zu 1000-mal (128 gegen 242 Bilder je Sekunde beim Bewegen). **Prozessoren:** 4 bis 6
  genügen. Jeder liest bei jedem Takt (1024 je Sekunde) zweimal die ACPI-Uhr, und jeder Blick ist ein Ausflug zu QEMU: 14 Kerne kosten im
  Leerlauf 125 % eines Kerns. **Platte und Netz als virtio:** die Treiber `viostor` und `NetKVM` aus `2k3/amd64` der virtio-win-CD laufen
  in XP x64. Erst einrichten (Gerät im Betrieb anstecken), dann unter Bearbeiten umstellen, sonst startet XP nicht mehr. **Schnappschüsse:**
  nach jedem ist das erste Überschreiben langsam (12 statt 200 MB/s), also nicht unnötig viele behalten.
- 240 Bilder je Sekunde bis in den Browser (gemessen mit einem Bootsektor, der 240-mal je Sekunde malt, Firefox 162 an einem Monitor mit 240 Hz):
  QEMU liefert bis zu 500, an der Seite kamen 130 an. Drei Bremsen, alle in `turbo.js` gelöst: **Maus:** noVNC meldet sie höchstens alle 17 ms,
  von 240 Bewegungen kamen 57 an (jetzt alle). **Kleine Änderungen:** QEMU packte sie, noVNC wartete auf jedes Teilbild; auf demselben PC kommen
  sie jetzt ungepackt (`rohe`, nur wenn der Browser auch das Video kann): 149 bis 232 Bilder statt 130 bis 159. **Video:** nach drei wartenden
  Bildern war Schluss, und aufgehobene Bestellungen gingen verloren (134 Bilder); jetzt zählt, wie lange das älteste wartet (194 bis 225,
  Chrome 239). Die Werte schwanken bei gleicher Messung: vermutlich je nachdem, wie der Takt der VM zu dem des Monitors liegt.
- Eintippen wartet nach jedem Zeichen auf QEMU (`quittungen`): die PS/2-Tastatur puffert nur 16 Bytes und verwirft den Rest. Nur mit
  Pausen fehlten in 1400 Zeichen am Ende viele, sobald die Leitung stockte.
- Ausschalten ist der Ein-Aus-Knopf (ACPI), die VM faehrt in etwa 4 s sauber herunter. Schaltet man
  sie sofort wieder ein, wartet das Hilfsprogramm, bis sie ganz aus ist. `poweroff` in der VM geht auch.
- Firefox ist die ESR-Fassung von Alpine 3.25 auf Deutsch (Sprachpaket von Mozilla, gegen dessen
  SHA256SUMS geprueft), `firefox` und `web` starten dasselbe. Er sieht aus wie glappa.de: Sternenhimmel,
  Neonfarben, Comic-Schrift (`/usr/share/glappa/firefox.css`, geladen von `glappa.cfg` fuer jedes Profil).
  Das gilt nur fuer Firefox selbst und seine about:-Seiten; die Schrift (Comic Neue, OFL) laedt nur das
  Stylesheet, systemweit installiert koennten Webseiten sie sehen.
- Privatsphaere ab Werk: Firefox-Regeln (`/etc/firefox/policies/policies.json`: keine Telemetrie,
  uBlock Origin, strenger Tracking-Schutz, nur HTTPS, kein WebRTC, Suche ueber search.glappa.de),
  DNS fuer das ganze System nur verschluesselt (unbound, TLS an Quad9 und Mullvad, DNSSEC), Firewall
  (nftables, nichts kommt herein), `anonym`: ein zweiter Firefox nur ueber Tor, eigenes Profil,
  gegen Wiedererkennung gehaertet, aber ausdruecklich kein Tor-Browser.
- **Alles ueber Tor:** Im Internet-Fenster (Netz-Symbol oben rechts) hat Glappa-Linux (64-Bit) wie die Server-VM
  die Knoepfe Tor und WAN. Tor schickt die ganze VM durch Tor: `/etc/glappa/torweg` (ueber den Draht, `torweg an|aus`)
  startet Tor und laedt `/etc/glappa/tor.nft`, das jede TCP-Verbindung an Tors TransPort (9040) und jede DNS-Frage an
  seinen DNSPort (9053) lenkt und alles andere sperrt (UDP, ICMP, IPv6; nur der Benutzer tor darf direkt). Offene
  Verbindungen brechen dabei ab, statt am Tor vorbei weiterzulaufen. Es bleibt ueber einen Neustart
  (`/var/lib/glappa/torweg`, `/etc/nftables.d/tor.nft` laedt `/etc/nftables.nft`), `tor aus` geht dann nicht.
  WAN ist der normale Weg ueber den PC (und sein VPN). Die Seite erfaehrt beim Verbinden, was gilt (`torweg an|aus` auf
  `hallo`); aeltere Grundplatten antworten nicht, dann gibt es die Knoepfe nicht. Mint, Ubuntu, Debian und Windows
  haben keinen Draht dafuer, dort gibt es den Schalter nicht.
- **Tor fuer jede schnelle VM** (Mint, Ubuntu, Debian, Windows, eigene ISOs; Glappa-Linux macht es selbst, s. o.): im
  Internet-Fenster Tor/WAN, im Bearbeiten-Blatt unter Netzwerk „Weg ins Internet“ (gemerkt als `c.tor`, gilt sofort oder
  beim naechsten Start). Das Hilfsprogramm (ab 13) startet dafuer je VM einen eigenen Tor-Router: eine winzige VM ohne Platte
  (`_docker/glappa-torweg`, 26 MB, Release wie die Grundplatten, `torweg` in `FERTIG`, kommt erst beim ersten Mal). Er spielt
  der VM QEMUs Netz mit denselben Adressen (10.0.2.2 Router mit QEMUs MAC, 10.0.2.3 DNS, DHCP per dnsmasq) und schickt
  jedes TCP an Tors TransPort, DNS an seinen DNSPort, alles andere weist er ab; Tor selbst darf nur an oeffentliche
  Adressen. Dazwischen steht der Filter der VM (`FILTER`, `torweg()`): gibt es `.ID.tor`, gehen ihre Pakete an den Router
  (`-netdev stream`, Ziel-MAC auf seine umgeschrieben) statt an QEMUs NAT, und was der Router antwortet, gibt QEMU ihr ueber
  einen zweiten `filter-redirector` auf `queue=tx` (im Betrieb per QMP eingebaut, `position=head`, damit der Zaehler den
  Verkehr sieht). Darum braucht die VM nichts dafuer und merkt das Umschalten nicht, nur offene Verbindungen reissen ab.
  Der Router liegt im Kaefig wie QEMU (`.ID.tor.lauf`), meldet „Bootstrapped NN%“ auf der seriellen Schnittstelle (Stand
  `tor` je VM in `info`), und ein Waechter beendet ihn, sobald die VM aus ist. Mit Tor gehen offene Ports und der
  gemeinsame Ordner nicht. VMs im Browser und aus dem Virtual Machine Manager haben keinen Filter davor, also keinen
  Schalter. Getestet mit einem Alpine-ISO ohne alles: live umgeschaltet (IsTor true, Ping gesperrt, Adresse 10.0.2.15
  blieb), zurueck auf WAN, und mit gemerktem Tor gestartet (DHCP schon vom Router).
- **Windows-Analyse (wie any.run)**, Neue VM, Karte „Windows-Analyse“ (`winanalyse`, Hilfsprogramm ab 14): Windows 11 Enterprise
  Evaluation von Microsoft (`WINDOWS_EVAL`, 7,7 GB, Pruefsumme fest; laeuft 90 Tage ohne Schluessel, danach eigene Lizenz oder neu
  aufsetzen). Sie richtet sich ganz allein ein (`ANALYSE_ANTWORT`: Deutsch, ganze Platte, Konto „Analyse“ ohne Passwort, angemeldet;
  BIOS statt UEFI und ohne TPM, damit Schnappschuesse mit Arbeitsspeicher gehen; Platte an SATA, denn virtio-Treiber schon im Setup
  liessen das neue Setup von 26H2 mit `0x80070103 - 0x40031` abbrechen). Auf der Antwort-CD (`antwort_cd_analyse`) liegen Sysmon und
  Process Monitor (das Hilfsprogramm holt sie bei Microsoft, `ANALYSE_WERKZEUGE`), die Sysmon-Regeln (`ANALYSE_SYSMON`: alles
  aufzeichnen ausser Modulen, gefiltert wird im Bericht), das Einrichten (`ANALYSE_EINRICHTEN`: Sysmon, Defender schickt keine Proben
  an Microsoft und laesst C:\Analyse in Ruhe, kein Windows Update) und der Agent (`ANALYSE_AGENT`, Aufgabe bei der Anmeldung). Der
  Agent spricht ueber einen eigenen virtio-Anschluss (`glappa.analyse`, Port 5400+n hinter dem Pfoertner) mit `analyse_lauf()`:
  beim ersten Mal merkt sich QEMU den sauberen Stand (`savevm sauber`), sonst geht es dorthin zurueck (`loadvm`), dann Uhrzeit,
  Programm (Base64), Sysmon-Protokoll leeren, Procmon an, das Programm starten (als Administrator, im sichtbaren Desktop), warten,
  Procmon aus und als CSV, Bericht als JSON zurueck. Daneben schreibt der Zaehler einen Mitschnitt (`ZAEHLER`, pcap beider
  Richtungen, `mitschnitt_lesen()`: DNS, Verbindungen mit Bytes, HTTP-Anfragen, HTTPS-Namen aus dem TLS-Hallo), und alle 4 s gibt es
  ein Bildschirmfoto. Danach wieder `loadvm sauber`. Der Bericht (`bericht()` in `vm.js`, ⋮, Werkzeuge, „Programm analysieren …“):
  Uebersicht mit Hashes und Hinweisen (`auffaellig()`: Autostart, Startordner, abgelegte Programme, geplante Aufgaben, Schattenkopien,
  versteckte PowerShell, eingeschleuster Code, lsass), Prozessbaum, Dateien, Registry, Netz (Webseiten, DNS, Verbindungen, wer),
  Aufrufe (Process Monitor, Zahlen je Art und die ersten 3000), Bildschirmfotos, Mehr (Eingriffe, Pipes, WMI, JSON speichern). Sie
  geht von Anfang an ueber Tor (eigener Tor-Router), WAN laesst sich umschalten. Liegt unter `analysen/ID/ZEIT/` (Bericht, Bilder, pcap).
  Der Agent erneuert sich selbst (ab Fassung 2: `AGENT`, danach nimmt QEMU den sauberen Stand neu auf), Windows muss dafuer nicht
  neu installiert werden. Windows-VMs laufen sonst mit `migratable=off`, die Analyse-VM nicht (sonst kein `savevm`: `invtsc`).
  Getestet am 2026-12-20 mit einem eigenen harmlosen Testprogramm (Dateien, Registry samt Autostart, `cmd /c whoami`, DNS, HTTP,
  HTTPS): alles stand im Bericht, „Auffaellig“ nannte genau den Autostart; ein Lauf von 30 s dauert rund 3 min, der Bericht
  davon rund 100 s (Procmon als CSV, Sysmon lesen). Einrichten von Null: rund 20 min.
- **Analyse-VM ab Hilfsprogramm 15** (die Seite verlangt 15, aeltere aktualisieren sich selbst; mit 12 blieb sie bei
  „Downloading Windows analysis“ haengen, weil die Seite das Aktualisieren nicht verlangte und das alte Hilfsprogramm das
  Windows-ISO nicht kannte; jetzt kommt nach 12 s ein Fehler statt ewigen Wartens). Getarnt wie ein selbst gebauter PC
  (`tarnung()`, `tarn_argumente()`: SMBIOS/ACPI eines Bretts, SATA-SSD und DVD-Brenner mit echten Modellnamen, Intel-Netzkarte
  mit Hersteller-MAC, VGA ohne virtio, CPU ohne Hypervisor-Bit, gewoehnlicher Rechner- und Benutzername, keine Gasttreiber);
  der Agent spricht deshalb ueber QEMUs Netz (`guestfwd` 10.0.2.5:8080 → Anschluss `analyse` hinter dem Pfoertner) statt ueber
  virtio. Netz normal ueber den PC, Tor zuschaltbar. Neue Analyse wie bei any.run: **Datei oder Link** (Adresse im Browser der
  VM: Chrome, Edge oder Firefox, ueber eine Verknuepfung, die der Explorer oeffnet, also ohne Adminrechte), Startordner,
  Befehlszeile, Dauer, Rechte, Maus wie von Hand; dann die Live-Ansicht im Fenster der VM (Prozessbaum mit Zaehlern, HTTP,
  Verbindungen, DNS, Dateien, Urteil, „+60 s“, „Stopp“) und der Bericht mit Urteil, Verhalten (MITRE), VM-Erkennung, Datei
  (PE-Kopf, Abschnitte, Importe), abgelegten Dateien mit SHA-256 und Defender-Meldungen. Verbindungen kommen aus Sysmon, sonst
  aus Process Monitor („TCP Connect“), „Mehr“ zaehlt, was Sysmon je Ereignis aufgezeichnet hat. **Ausstatten** (Agent ab
  Fassung 5, eigener Prozess, `ausstatten.log`): Chrome, Firefox, 7-Zip, VLC, Notepad++, Acrobat Reader, LibreOffice, je die
  neueste vom Hersteller (sonst winget); die Benutzerkontensteuerung sagt von selbst Ja, SmartScreen, Smart App Control und
  Safe Browsing aus, kein Sperrbildschirm, Bildschirm bleibt an, Updater aus. Dokumente gehen mit ihrem Programm auf (PDF im
  Acrobat Reader, Office in LibreOffice, Archive in 7-Zip). Erst danach und nach 15 min Laufzeit nimmt die Wache den sauberen
  Stand auf (vorher Esc, damit kein Startmenue offen bleibt). Als PC: **Zwischenablage** in beide Richtungen und **Dateien**
  nach Downloads ueber den Agent (`/netz/turbo/ablage`, `DATEI`), ab 256 MB als CD. Analyse-VMs aus Hilfsprogramm 14 (Agent
  ueber virtio) koennen das nicht mehr: Fehler A1 mit Knopf „Windows neu einrichten“ (`analyseneu`, das ISO bleibt). Falle:
  was `Copy-Item` von der CD holt, ist schreibgeschuetzt, dann kann sich der Agent nicht erneuern, nicht einmal als
  Administrator (das Einrichten und der Agent nehmen den Schutz jetzt ab; die Wache gibt nach 3 Versuchen auf). Getestet am
  2026-12-20: Live-Ansicht und Bericht mit dem harmlosen Testprogramm, Agent-Update 4 → 5 mit Ausstatten, Zwischenablage mit
  Umlauten in beide Richtungen, zwei gleichnamige Dateien nach Downloads.
- **Analyse-VM ab Hilfsprogramm 18 (Agent 11)**: Der Agent liest Sysmon in C# (`WartungSy`, `WartungLive`: `EventLogReader`
  mit den Feldern, die gebraucht werden, ein eigener Faden liest ab einem Lesezeichen nach). Vorher lief jedes Ereignis durch
  `Get-WinEvent` und `ToXml` in PowerShell: Ein Installer erzeugte in 70 s rund 87000 Ereignisse (66000 davon Registry, fast alle
  von Windows selbst), die Live-Ansicht hing Minuten hinterher und zeigte in der ganzen Zeit nur die ersten 20 s, der Bericht brauchte
  über 3 Minuten. Jetzt stehen das Programm und seine Kinder nach 1 bis 3 s in der Liste, der Bericht eines 30-s-Laufs ist rund 10 s
  nach dem Ende da. Gleich nach dem Start meldet der Agent, ob Windows das Programm gestartet hat (`LIVE {t: start}`, mit dem Fehler
  von Windows und ob die Datei mit „MZ“ beginnt). Startet nichts, endet die Aufzeichnung nach 5 s, und Process Monitor wird nicht
  exportiert. Schon das Blatt „Neue Analyse“ warnt, wenn eine .exe oder .dll gar kein Windows-Programm ist (`dateiwarnung`, etwa
  eine verschluesselte oder kaputte Datei). **Stopp geht immer**: im Lauf wertet es aus (ein zweites Mal oder ohne Antwort nach 30 s:
  sofort), vor dem Lauf bricht es ab, und solange der Bericht in Windows entsteht oder haengt, kommt der Bericht aus dem, was die
  Live-Ansicht schon hat (`notbericht`, im Bericht als abgebrochen vermerkt). Die Uhr zeigt dann, wie lange der Bericht schon
  entsteht. CPU und RAM kommen aus Windows selbst (Agent: `GetSystemTimes`, `GlobalMemoryStatusEx`); von aussen am QEMU-Prozess
  stand nach ein paar Minuten immer RAM 100 %. Der Prozessbaum hat zwei Gruppen, „Vom Programm“ (offen) und „Windows im
  Hintergrund“ (zum Aufklappen), je Prozess Name und PID, darunter Zaehler und Befehlszeile. Knoepfe und Reiter der Live-Ansicht
  sind im Look des Terminals (Monospace, eckig, gruener Rahmen wie im Fenster „Aussehen“). Getestet am 2026-12-21 mit einer Datei
  aus Zufallsdaten (Startfehler, Bericht nach 18 s) und einem Inno-Setup-Installer (Installer und Kind live, Stopp im Lauf, Stopp
  waehrend des Berichts, voller Bericht mit Process Monitor).
- **Analyse-VM als Vorlage, eine Wegwerf-VM je Datei (ab Hilfsprogramm 19, Agent 12)**: Die Analyse-VM laeuft nicht mehr
  dauerhaft. Ihr eingerichtetes Windows liegt als Vorlage in `ID.qcow2`, sein Arbeitsspeicher im sauberen Stand in `.ID.zustand`
  (`.ID.sauber`: JSON mit `sig`, Agent-Fassung, vorlaeufig). Klick auf ihre Karte (oder eine Datei darauf ziehen) oeffnet das Blatt
  „Neue Analyse“; „Analyse starten“ schaltet sie erst jetzt ein: QEMU startet mit `-incoming file:.ID.zustand` und einer leeren
  Wegwerf-Platte `.ID.lauf/wegwerf.qcow2` ueber der Vorlage (nur lesbar, im Kaefig gebunden), Windows ist in Sekunden auf dem
  Desktop, dann geht die Datei hinein (`analyseauftrag`, `analyseschicken`). Die Aufzeichnung laeuft ohne Zeitgrenze, bis man
  „Beenden“ drueckt (oder nach einer gewaehlten Zeit): installieren, starten, darin ausprobieren. Danach entsteht der Bericht, die VM
  geht aus und ihre Platte ist geloescht (`wegwerfen`); auch Ausschalten loescht sie. Bericht, Bilder und Mitschnitt bleiben in
  `analysen/ID/NR/`: ⋮ → „Berichte …“ (`analysen`, `analysedatei`), je Lauf oeffnen, **als HTML speichern** (eine Datei fuer sich,
  `berichtspeichern`, mit eingebetteten Bildern) und den Mitschnitt als pcap. Den sauberen Stand nimmt ein Vorlage-Lauf auf
  (`vorlage_aufnehmen`): anhalten, `blockdev-snapshot-sync` auf die Wegwerf-Platte (die Vorlage bleibt genau so), Arbeitsspeicher per
  `migrate file:` (Bandbreite ohne Grenze, sonst 128 MB/s), weiter. Ein Vorlage-Lauf kommt, wenn der Stand nicht zur Hardware passt
  (`stand_kennung` ohne `-incoming`) oder der Agent neuer ist; er stattet Windows aus, wartet 15 min Laufzeit und geht danach von
  selbst aus. Analyse-VMs bis Hilfsprogramm 18 hatten den Stand als Schnappschuss in der Platte: vor ihrem ersten Vorlage-Lauf geht
  die Platte darauf zurueck und er wird geloescht (`vorlage_umstellen`). Tor schaltet die Analyse-VM erst im Betrieb zu
  (`tor_spaeter`), sonst passte der saubere Stand nur zu einer Art. Jeder Lauf hat **16 GB** und bis zu 8 Kerne (die Seite stuft
  einmal hoch, `c.ram16`). Fluessiger ohne Grafiktreiber (Ausstattung 3): Animationen, Schatten und Transparenz aus
  (`WartungHilfe.Fluessig`, SystemParametersInfo), denn Windows zeichnet ohne Treiber alles mit der CPU; keine VM-Treiber und kein
  Hypervisor-Bit, die Tarnung bleibt. Process Monitor zeichnet nur die ersten 10 Minuten auf (`PmGrenze`), der Mitschnitt hoechstens
  1 GB (`ZAEHLER`), der Bericht kommt aus dem, was der Live-Faden mitliest (bei langen Laeufen ueberschreibt Sysmon sein 1-GB-Protokoll),
  Bildschirmfotos erst alle 4 s, nach 2 min alle 15 s, nach 30 min jede Minute. Falle: der saubere Stand wird angehalten
  aufgenommen, und so kommt er nach `-incoming` auch an (QEMU nimmt den Laufzustand mit): `weiter_nach_laden` sagt `cont`.
  Getestet am 2026-12-21 mit einer Test-VM aus Hilfsprogramm 18: Umstellung vom alten Schnappschuss, Vorlage-Lauf mit 16 GB
  (Agent 11 → 12, Ausstattung 3, nach 15 min Stand aufgenommen, 7 GB, rund 35 s, danach aus), dann Laeufe aus dem Stand: Laden
  8–10 s, vom Klick bis das Programm laeuft rund 25 s, ohne Zeitgrenze bis „Beenden“, mit 1 min von selbst, Bericht rund 13 s,
  danach QEMU und Wegwerf-Platte weg, Vorlage unveraendert; Ausschalten mitten im Lauf loescht ebenso; Berichte-Liste, HTML
  (3,4 MB mit 10 Bildern) und pcap. Nicht getestet: Laeufe ueber 10 min (Process-Monitor-Grenze, 1-GB-Grenze des Mitschnitts).
- YouTube „Video nicht verfuegbar“ oder Googles Seite ueber ungewoehnlichen Datenverkehr: Google sperrt die Adresse,
  ueber die die VM ins Netz geht. Die schnellen VMs gehen ueber den PC und damit ueber sein VPN; viele VPN-Server und
  manche Tor-Ausgaenge sperrt YouTube zeitweise. Kein Fehler der VM: derselbe Abruf direkt vom PC landet dann auch auf
  google.com/sorry. "Privat surfen" sucht sich selbst einen Ausgang, der geht (`durchlass`, siehe dort).
- Besucher laden die Grundplatten fertig von GitHub (Release `grundplatten-...`, nicht vom VPS). Das
  Hilfsprogramm prueft sie gegen die SHA-256 in `FERTIG` (`tools/vmturbo.py`). Neue Fassung: `build.sh --pull --no-cache`
  (sonst nimmt Docker die alten Pakete), die
  Dateien aus `~/glappa-vms/basis/NAME-FASSUNG/` in ein `NAME-FASSUNG.tar` packen, als Release hochladen,
  `FERTIG` und `FERTIG_VON` anpassen. Fuer "Privat surfen" (`FRISCH=1 ./build.sh`) regelmaessig, darin steckt der Tor Browser.
  Wer schon eine aeltere Grundplatte hat, bekommt die neue beim naechsten Start einer VM dieser Art im Hintergrund
  (`anlaufen`, `fertig_da`, ab Hilfsprogramm 12; vorher lud es nur, wenn noch gar keine da war), der Start danach zieht
  die VM um. Das Archiv enthaelt die Dateien ohne Ordner (`tar --owner=0 --group=0 --numeric-owner -cf NAME-FASSUNG.tar
  glappa64.qcow2 vmlinuz initramfs SHA256SUMS umzug post draht` im Ordner der Fassung).
- Neben jeder Platte liegt `ID.karte` mit Name und Einstellungen. So findet jeder Browser und jede Adresse dieser
  Seite (localhost, home.glappa.de) die VMs wieder, die auf dem PC liegen.
- Chrome fragt auf home.glappa.de einmal, ob die Seite auf Programme auf dem Geraet zugreifen darf. Ohne das Ja
  erreicht sie das Hilfsprogramm nicht.

**Mini-XP** (`minixpfrei`, `minixp`) ist seit dem 27.12.2026 abgeschafft: neue VMs davon gibt es nicht mehr. Schon angelegte laufen
weiter, damit niemand Dateien verliert. Wer Windows XP will, legt eine echte VM mit seiner CD an (eigenes System, siehe unten).

**Privat surfen** (neben Glappa-Linux (64-Bit)): ein anonymes Linux mit dem Tor Browser, gebaut aus
`_docker/glappa-privat/` (`build.sh`). Tor verbindet sich, der Browser geht auf (rund 15 s). Beim Einrichten sucht man sich aus:
- **Alles weg beim Ausschalten** (Vorgabe, auch `Alt+P`, `privat surfen`): nur der Tor Browser, alles im Arbeitsspeicher.
- **Behalten** („Anonymes Linux“, nach dem Vorbild von Tails): Das System bleibt nur lesbar und ist bei jedem Start frisch
  (und damit immer die neueste Fassung). Dazu kommt eine zweite Platte, immer verschluesselt (LUKS, die Seite fragt jedes
  Mal nach dem Passwort), auf der nur liegt: der Ordner des Benutzers, Downloads, die Lesezeichen und die
  Einstiegsrechner von Tor (`/etc/glappa/daten`). Das Profil des Tor Browsers kommt jedes Mal frisch aus dem Abbild.
  Es gibt Terminal, `nnn`, `nano`, `geheim`, `spurlos`, `passwort` (`anonym` zeigt alles); Programme im Terminal kommen nur
  ueber Tor hinaus (`all_proxy`, 127.0.0.1:9050), alles andere sperrt die Firewall. Geprueft: an Tor vorbei gehen weder TCP
  noch UDP, DNS oder ping, Zeitzone UTC, Rechnername `localhost`, kein sudo. Tab zu: nach 25 s faehrt es herunter.
- Das anonyme Linux ist nur fuer den Tor Browser da: Waehrend es startet, steht dort nur „… startet, gleich geht der Tor
  Browser auf“ (kein „Desktop einrichten“, keine Shell), und schliesst man den Tor Browser, geht die ganze VM sofort aus,
  ohne Zwischenbild (`zuhause()` in `vm.js`; die fluechtige hart, die mit Speicher sauber). Erkannt wird er am Titel und
  danach an seiner Fensternummer (`torbrowser()`): dwm schickt nur 60 Bytes des Titels, bei langen Seitentiteln
  (outlook.com) fehlte hinten das „Tor Browser“, und die VM ging aus.
- Ganz gross bleibt ganz gross: War ihr Fenster beim Booten maximiert, gehen „Tor verbindet“, der Tor Browser und alles
  danach maximiert auf, dazwischen steht der Rahmen weiter („Tor Browser öffnet sich …“). Das gilt fuer jede VM, deren
  dwm hier mitmacht, und wird gemerkt (`grossmerken()`: je VM `c.ganzgross`, sonst `localStorage.glappaGanzgross`): Was
  man zuletzt gemacht hat (maximiert oder wieder klein), gilt beim naechsten Start auch fuer ihr erstes Fenster. Nimmt
  sich ein maximiertes Fenster selbst eine andere Groesse (der Tor Browser manchmal, wenn eine Seite geladen hat), holt die
  Seite es nach einer Sekunde zurueck (`bleibtgross()`); nur was man selbst anders hinsetzt, bleibt so.
- Verwackelter Takt: Der Filter des Hilfsprogramms (`FILTER` in `tools/vmturbo.py`) haelt jedes Paket, das die anonyme
  VM hinausschickt, zufaellig bis zu 50 ms zurueck (`ZITTERN`), in der Reihenfolge, in der es kam. Wer die Leitung
  beobachtet, sieht nicht genau den Takt des Browsers. Das ist eine kleine Zugabe, kein Schutz gegen jemanden, der den
  Verkehr an beiden Enden von Tor vergleichen kann: Tor selbst verschiebt den Takt viel staerker. Der Durchsatz bleibt
  (gemessen 127 statt 143 MB/s im Filter, Tor schafft weit weniger).
- Warum eine schnelle VM und nicht die im Browser: Den Tor Browser gibt es fuer Linux nur in 64 Bit.
- Er ist unveraendert (jede Extra-Haertung machte erkennbar), nur seine Leisten, Menues und eigenen Seiten
  tragen den glappa.de-Look (`userChrome.css`/`userContent.css`, nur `chrome://` und seine about:-Seiten,
  nie `about:blank`: davon sieht keine Webseite etwas). Sein Fenster laesst sich verschieben und in der Groesse
  aendern wie jedes andere; ist es groesser als der Bildschirm (er nimmt sich beim Start selbst eine Groesse, und der
  Bildschirm stellt sich danach oft noch um), passt die Seite es ein. Webseiten bekommen aber immer genau 1400 x 900, die Groesse der meisten
  Tor-Nutzer (`letterboxing.dimensions` in `user.js`, um die Seite ein Rand). Dafuer hat der Bildschirm der VM
  die Form des Fensters und mindestens 1410 x 1040 (`privatgroesse` in `term/turbo.js`), ein kleineres Fenster
  zeigt ihn verkleinert. Macht man sein Fenster kleiner, nimmt er die naechste der ueblichen Stufen des Tor Browsers
  (200 x 100), nie die genaue Groesse. Gemessen mit coveryourtracks.eff.org: mit 1400 x 900 1 von 599, mit der Groesse
  des Fensters (gerundet) 1 von 45774.
- Ohne Speicher: Ist der Tor Browser zu, endet die Sitzung, und die VM schaltet sich aus (`/etc/glappa/desktop` der Privat-VM).
- Die Haertung sitzt aussen: Er laeuft in bubblewrap ganz ohne Netzwerk, hinaus fuehrt nur ein Socket zu
  Tor. Die Firewall laesst nur Tor per TCP ins Internet (kein DNS, kein UDP, kein Heimnetz). Kein sudo.
- Die Platte des Systems ist nur lesbar (`readonly=on`, `overlaytmpfs=yes`), alles liegt im Arbeitsspeicher der VM.
  Ohne Speicher gilt: Tab zu, neu geladen oder abgestuerzt, und sie ist nach etwa 5 s aus.
- Updates holt sich der Tor Browser bei jedem Start selbst (ueber Tor). Ab und zu `build.sh` laufen
  lassen, dann ist die neueste Fassung gleich drin (Unterschrift wird gegen den Schluessel des Tor-Projekts geprueft).
- Grenzen: Der Internet-Anbieter sieht, DASS jemand Tor benutzt, nicht wofuer. Wer sich irgendwo mit Namen
  anmeldet, ist dort bekannt. Jede Sitzung waehlt neue Einstiegsrechner (wie Tails). Der Arbeitsspeicher
  der VM koennte unter Windows in die Auslagerungsdatei von WSL geraten.
- **YouTube und Outlook.com gehen trotz Tor-Sperre** (`_docker/glappa-privat/durchlass`, ab Hilfsprogramm 31): Beide sperren
  nicht Tor, sondern einzelne Ausgaenge, login.live.com fast alle (leeres "400 Bad Request", gemessen am 26.12.2026: 3 von 84
  Wegen offen). `durchlass` steht zwischen dem Kaefig des Tor Browsers und Tor. Geht der Browser zu einer der beiden Seiten,
  probiert es bis zu 16 Wege zugleich, hoechstens 200 in 60 s, und nimmt den ersten, den die Seite durchlaesst. Solange steht in
  der Leiste „Tor: suche einen Weg zu Outlook (25 probiert)“. Gemessen: YouTube 1 s, Outlook meist 3 bis 16 s, 18 von 19
  Suchen fanden einen Weg. Nach einer vergeblichen Suche wartet es 20 s, dann sucht es beim Neuladen wieder.
  - Es bleibt alles bei Tor: Die Wege wuerfelt Tor selbst (kein `ExitNodes`, kein fremder Proxy), jede Webseite behaelt ihren
    eigenen, nach Strg+Umschalt+L sucht es einen neuen. `durchlass` laeuft als eigener Benutzer, den die Firewall nicht ins Netz
    laesst, und sieht nur, zu welchem Rechner es geht. Faellt es aus, kommt der Browser nirgends hin.
  - Preis: Die Seite sieht kurz vor dem Besuch ein paar Dutzend leere Abrufe von anderen Tor-Ausgaengen und koennte sie dem
    Besuch zuordnen. Wer dahinter sitzt, sieht sie nicht. Wer sich mit seinem Konto anmeldet, ist der Seite ohnehin bekannt.
  - Eine weitere Seite: in `dienste` in `main.go` eintragen (womit man prueft, woran man „gesperrt“ erkennt). Mit drei
    Argumenten startet es zum Testen neben einem beliebigen Tor.
  - Dass die Startseite von Outlook immer „500“ zeigte, lag an uns: Dem SocksPort fehlten `IPv6Traffic PreferIPv6`, die der Tor
    Browser sonst setzt (`torrc`). Die Anmeldung mit einem echten Konto ist nicht getestet, nur ihre Seite.
  - Andere Seiten sperren oft nur manche Ausgaenge: dort hilft Strg+Umschalt+L („Neuer Tor-Kanal fuer diese Seite“).

Ohne Hilfsprogramm zeigt „Neue VM“, wie man es einrichtet (was schon da ist, hat einen Haken), die VMs im Browser gehen weiter.
Unter WSL muss der Benutzer einmal in die Gruppe `kvm` (`wsl -u root usermod -aG kvm <name>`),
sonst rechnet QEMU ohne Beschleunigung; die Seite sagt das dann.

Glappa-Linux neu bauen (braucht Docker), Ergebnis landet in `term/vm/`:

```bash
_docker/glappa-linux/build.sh
```

## Lokal testen

```bash
python tools/terminal-lokal.py
```

Dann <http://localhost:8088/terminal.html>. Aenderungen sind nach F5 da. Mit Docker (unter
Windows in WSL) startet auch die Server-VM, aus denselben Dateien wie auf dem VPS. Ihr Passwort
steht im Fenster und in `tools/server-vm-passwort.txt`. Nur die Seite, ohne Browserstart und
Docker: `python tools/terminal-lokal.py 8088`.

## 🤖 Helfer

Ohne KI beantwortet die Tabelle `wissen` in `term/helfer.js` haeufige Fragen sofort. Neue
Antwort = neue Zeile: Stichwort-Gruppen, dann der Text. Hat der Besucher die KI geladen,
antwortet immer sie und bekommt passende Zeilen der Tabelle als Wissen dazu. Was auf einer
Zeile nach `$ ` steht, wird ein Knopf, der den Befehl in die VM tippt (Enter drueckt der
Besucher selbst).

**Die KI** (`term/ki.js`) ist Gemma 4 E2B (Apache-2.0), gerechnet von llama.cpp als WebAssembly
(`term/wllama/`): auf der Grafikkarte, wenn der Browser WebGPU kann, sonst auf dem Prozessor.
Sie kommt erst nach einem Klick, einmalig 3,2 GB von huggingface.co, und bleibt dann im Browser.
`ki-löschen` im Menue entfernt sie.

**Dateien** (`term/dateien.js`) bekommt sie ueber die Bueroklammer, durch Ziehen oder Einfuegen:
Text und Code, PDF, Bilder, Ton. Aus Videos werden Einzelbilder und der Ton. Gesprochenes
schreibt sie erst mit. Alles bleibt im Browser.

**Sicherheit:** Die KI hat keine Werkzeuge. Sie sieht nur das Gespraech, die Tabelle und Dateien,
die ihr jemand selbst gibt, nie VM, Server oder Passwoerter. Das ist der eigentliche Schutz.
Dazu kommen feste Sperren vor der KI (`tabu`) und eine Liste von Befehlen, die sich nicht
anklicken lassen (`gefahr`).

Der VPS braucht Ollama damit nur noch fuer Uebersetzer und Zusammenfasser
(`home/werkzeuge.html`, `app.py /ki`). Das Modell geht 5 Minuten nach der letzten Anfrage
aus dem Speicher.

## Eine VM als PC

`⋮` in der Uebersicht, "Als PC starten (Vollbild)" (laeuft sie schon: "Als PC benutzen", oder `Alt+P`, `vm-als-pc`). Systeme
mit eigenem Desktop (Mint, Ubuntu, Windows ...) fuellen dann den ganzen Monitor, in seiner echten Aufloesung und ohne alles
von dieser Seite. Alle Tasten gehen an sie, in Chrome und Edge auch Alt+Tab und die Windows-Taste. Glappa-Linux und die
Server-VM behalten im Vollbild die Leiste der Seite, ihr dwm braucht sie.

- Maus oben an den Rand: Leiste mit Ton, Strg+Alt+Entf, Ausschalten und "Zurueck ins Fenster". Zurueck geht auch mit
  `Strg+Alt+G` oder Esc gedrueckt halten.
- Am besten gleich so einschalten: dann startet das System in der richtigen Groesse. Gnome, KDE und Cinnamon stellen sich
  auch spaeter um, Xfce nicht. Windows stellt sich um, sobald sein Grafiktreiber da ist (Abschnitt Windows 10 und 11); bleibt es
  kleiner, sagt ein Hinweis, woran es liegt.
- Im Vollbild hat kein Fenster einen Rahmen: der Rahmen der Fensteransicht bliebe sonst stehen und laege als Linie ueber dem Bild.

## Symbole in der Leiste

Rechts in der Leiste (`term/symbole.js`): Ton, Internet, Prozessor und Speicher, auf Laptops der Akku. Drueberfahren
zeigt die Zahlen, ein Klick oeffnet Regler und Schalter. Das Internet-Symbol zeigt, womit der PC am Netz haengt (LAN,
WLAN, Mobilfunk, offline, mit Punkt: VPN oder Tor). Das weiss das Hilfsprogramm, ohne es gibt es nur online und offline.
Der Schalter darin zieht einer VM das Netzwerkkabel. Wer lieber Zahlen in der Leiste hat: "Aussehen", Anzeige.

Ton haben die schnellen VMs (QEMU schickt ihn auf der Leitung des Bildschirms, `term/turbo.js` tonweg), die Server-VM
und eigene Systeme im Browser (Sound Blaster 16). In "Privat surfen" geht er vom Tor Browser ueber ein kleines PulseAudio neben
seinem Kaefig zur Soundkarte (`/etc/glappa/ton`), ein Mikrofon hat die VM nicht. Abschalten: Bearbeiten, Audio.

**Damit er nicht aussetzt** (2026-12): QEMU liefert den Ton nach seiner eigenen Uhr. In WSL geht die gern falsch (gemessen: bis 5 %
zu langsam, wenn dort zwei Zeitdienste gegeneinander stellen), dann war der Puffer der Seite alle anderthalb Sekunden leer. Unser
QEMU nimmt darum `CLOCK_MONOTONIC_RAW` (`glappa.patch`), die stellt niemand. Und `term/ton-worklet.js` passt sich an: es spielt ein
wenig schneller oder langsamer, je nachdem, was ankommt (bis 8 %), und haelt den Puffer so auf seiner Laenge. Setzt es doch einmal
aus, wird er laenger, und laeuft es ruhig, sinkt er bis auf 30 ms (Toene in Spielen kommen sonst zu spaet). Nachmessen: 22 s Musik,
99,99 % kommen an, kein Loch; mit altem QEMU (95 %) auch keins. Der Regler muss gut gedaempft sein (Faktoren 0,5 und 1,6, Grenze 4 %):
vorher schaukelte er sich auf, wenn der Browser unter Last stockte, das Tempo pendelte um 4 %, und der Puffer lief davon leer.

**Eigene Leitung fuer den Ton** (2026-12-29): Auf der Leitung des Bildschirms wartete der Ton hinter jedem Bild, in Spielen kam er dann stossweise
(Pausen bis 80 ms) und knackte. `term/ton-leitung.js` ist ein Worker mit einer zweiten Verbindung zum selben VNC-Anschluss, der nur Ton bestellt und
ihn an der Seite vorbei an den Spieler gibt. Geht das nicht, nimmt `turbo.js` die Leitung des Bildschirms wie frueher. Nachgestellt (Bild roh, 30 je
Sekunde, 13,5 s Ton): vorher 16 Knackser und 650 ms Stille, jetzt 1 und hoechstens 6 ms. Tempo ist auch Tonhoehe: Ein reines Piepen schwankte um 3 bis
5 %. Der Regler zieht darum bis 25 ms Abstand nur noch sacht (0,15 und 0,0056), darueber wie frueher, und das Soll sinkt langsam (0,3 %).
Läuft ein Spiel von Windows XP im eigenen Fenster am PC (Brücke), kommt der Ton ab Hilfsprogramm 45 gleich von dort, und der Pförtner (`tools/vmturbo.py`, RELAIS) bestellt ihn solange beim Browser ab.

**Standbild im Video** (2026-12-29): Laesst der Entschluessler des Browsers ein Bild aus, zaehlte `turbo.js` es ewig als unterwegs und bestellte nach
dreien nichts mehr. Jetzt sagt `video.js`, bis zum wievielten Bild es ist. Kommt gar nichts mehr heraus, verbindet sich die Seite neu.

**Die Maus einfangen** (Spiele, 2026-12, Hilfsprogramm ab 27): Blendet ein Programm in der VM den Zeiger aus, meldet unser QEMU das
als leeren Zeiger. Ein Klick ins Bild genuegt, auch ohne Bewegung, dann hat es die Maus (`fangen()` in `term/turbo.js`): Der Browser haelt sie fest (Pointer
Lock), das Hilfsprogramm schaltet vom Tablet auf eine Maus um, die nur Bewegungen meldet (`/netz/turbo/spielmaus`), und QEMU sagt es
der Seite (VNC-Kennung -257). Zeigt das Programm den Zeiger wieder, ist sie frei, bei „Weiter“ im Spielmenue gleich wieder gefangen. Esc nimmt
sich der Browser, die Seite reicht es nach. Strg+Alt+G gibt sie immer frei. Von Hand: ⋮, „Maus einfangen“. Firefox in der VM blendet den
Zeiger beim Tippen aus: 4 s nach der letzten Taste entscheidet darum die naechste Bewegung, nicht der Klick allein. Testen mit
`chrome-headless-shell`, `chrome --headless=new` lehnt jeden Pointer Lock ab.

**Damit das Umsehen fluessig ist** (Hilfsprogramm ab 32): Die Maus ist eine `virtio-mouse-pci`, die von Anfang an in der VM steckt
(`virtmaus`). Eine `usb-mouse` meldet sich nur 125-mal in der Sekunde und je Mal hoechstens 127 Punkte weit, sie kommt nur noch in VMs,
die ein aelteres Hilfsprogramm gestartet hat. Die Seite schickt jede Bewegung sofort (`pointerrawupdate`) und hebt Bruchteile eines
Punktes auf. Und unser QEMU bleibt in Spielen beim Video: Frueher hoerte es nach 350 ms Ruhe auf, schickte ein grosses Einzelbild, und
das naechste Bild nach einer Pause kam gut 100 ms zu spaet (`vnc_spiel` in `glappa.patch`). Gemessen an der Seite mit Counter-Strike:
das erste Bild nach 26 bis 42 ms (vorher rund 120), danach um die 100 Bilder je Sekunde. Mini-XP beschleunigt die Maus nicht mehr
(`etc/glappa/desktop`). Wer noch ein abgeloestes QEMU hat (`QEMU_ALT`), bekommt das neue beim naechsten Einschalten.

**Windows ohne virtio-Treiber** (Hilfsprogramm ab 40): Die `usb-mouse` bleibt nach dem ersten Spiel stecken und wird nur noch umgeschaltet
(`usbmaus`). Vorher ging sie bei jedem Menue des Spiels ab und wieder an: Windows spielte seine Toene dazu, und 0,7 s lang fehlte jede Bewegung.
**Windows XP** (`ps2maus`, `Zeigerdraht.zeiger`): Was eine Maus meldet, waehrend XP gerade nicht dazu kommt, davon gibt es an Raw Input nur den
letzten Schritt weiter. Neben Counter-Strike 2 steht die Eingabe immer wieder 5 bis 20 ms, bei einem schnellen Schwenk fehlte ein Fuenftel des
Wegs, egal ob ueber USB oder PS/2. Darum nimmt `aufl.exe` (ab `AUFLFASSUNG` 3) die Schritte ueber COM1 an, zaehlt zusammen, was gewartet hat, und
gibt es mit `SendInput` ein: 1400 von 1400 kamen an, hoechstens 4 ms auseinander. Tasten und Rad gehen an die Maus am PS/2-Anschluss, die steckt
immer. Mit einer aelteren `aufl.exe` gilt die USB-Maus. Ist ein Spielmenue zu, faengt die Seite die Maus sofort wieder, nach Strg+Alt+G erst beim
naechsten Klick.

## Sprache und Laufschriften

Das Terminal spricht Deutsch oder Englisch. Gewaehlt wird ganz oben im Fenster "Aussehen" (oder per Rechtsklick auf
den Hintergrund, "Language: English" / "Sprache: Deutsch"), vorgegeben ist die Sprache des Browsers: Deutsch, wenn er
Deutsch spricht, sonst Englisch. Gemerkt in `glappaSprache`, umgestellt wird sofort, ohne Neuladen.

- Im Code stehen die Texte auf Deutsch, `term/sprache.js` schlaegt sie mit `t("...")` oder `` t`...${x}...` `` im
  Woerterbuch `term/en.js` nach. Neue Texte dort nachtragen: was fehlt, steht nach dem Umschalten in der Konsole unter
  `glappaFehlt`.
- Die VM-Uebersicht (`vm.js`, `turbo.js`) importiert `t` als `T`, weil dort viele lokale Werte `t` heissen; ihr Teil des
  Woerterbuchs steht in `term/en-vm.js` (von `en.js` eingebunden). Namen, die als Schluessel dienen (Bereiche der
  Bearbeiten-Blaetter, Zustaende, Geraete-Arten), bleiben im Code deutsch und werden erst beim Zeigen uebersetzt. Systeme
  (Name, Text, Merkmale) uebersetzen Getter, auch gleich nach dem Umschalten. Meldungen des Hilfsprogramms bleiben deutsch.
- Der Helfer hat auf Englisch eine eigene Tabelle und eine englische Rolle fuer die KI (`term/helfer-en.js`).
- Die Programme im Menue (Alt+P) heissen auf Englisch anders (`vm-overview`, `helper`, `appearance` ...), die deutschen
  Namen gehen dort weiter.

Die pinken Laufschriften oben und unten sind im Terminal erst aus. Einschalten: "Aussehen", Anzeige, "Laufschrift oben"
und "Laufschrift unten". Die Wahl gilt nur im Terminal (`glappaLaufschrift`, `script.js`): die anderen Seiten zeigen
sie weiter und merken sich ihre eigene Wahl (`glappaLaufschriftSeiten`, per Rechtsklick auf eine Laufschrift).

## Server-VM

Genau eine: ein Ubuntu im Container, mit demselben dwm und demselben Draht zur Seite wie Glappa-Linux (64-Bit).
Darum geht alles genauso: einzelne Fenster auf beliebigen Desktops, `Alt+P`, Terminals, Dateien hineinziehen und mit
`runterladen` heraus (je bis 4 GB), Zwischenablage, Ton, Ein und Aus, RAM und Kerne unter "Bearbeiten".

**Hinein:** SUPER Secret Page, Pilz oben rechts, PIN, darunter "Server-VM freischalten" und ihr Passwort. Ab da
steht sie auf diesem Geraet in der Uebersicht, bis man sich abmeldet oder 90 Tage nicht da war. Die Karte auf der
Secret Page zeigt sich trotzdem jedes Mal erst nach der PIN beim Pilz. Das
Passwort speichert der Browser nie: Er bekommt einen unterschriebenen Ausweis als Cookie (HttpOnly, nur fuer
`/api/shell`), den `_docker/shellgate/zugang.py` prueft. Ein neues Passwort sperrt alle Geraete aus.

**Nur mit Passkey:** Ist man drin, legt "Nur noch mit Passkey oeffnen" auf der Secret Page einen Passkey an
(`term/schluessel.js`): Windows Hello, das Handy, ein USB-Schluessel oder ein Passwort-Manager (KeePassXC, Bitwarden ...),
was der Browser anbietet. Beim Anlegen und bei jedem Oeffnen verlangt der Server die Bestaetigung mit PIN, Fingerabdruck
oder Gesicht (`user_verification` REQUIRED in `displaygate/server.py`), ein blosses Antippen reicht nicht. Der geheime Teil
bleibt im Geraet, der Server kennt nur den oeffentlichen (Volume `glappa-shell-zugang`). Ab dann oeffnet das Passwort
allein nichts mehr, alle anderen Geraete sind abgemeldet, und der Ausweis gilt nur, bis der Browser zugeht, hoechstens
12 Stunden. Am besten gleich einen zweiten anlegen ("Weiteren Passkey anlegen", etwa auf dem Handy). Passkey verloren? Auf dem VPS, danach gilt wieder das Passwort:

```bash
docker exec glappa-displaygate rm /daten/schluessel.json
```

| Dienst | Was | Darf |
|:---|:---|:---|
| `_docker/shellgate` | an, aus, RAM und Kerne, neu aufsetzen | docker.sock |
| `_docker/displaygate` | Anmeldung, Bild, Ton, Fenster, Dateien | nichts Besonderes, laeuft ohne root |
| `_docker/shellvm` | die VM: Xvnc, dwm, LibreWolf, `etc/glappa/draht` | nur ins interne Netz |
| `_docker/shell-egress` | ihr einziger Weg ins Internet: Tor, DNS verschluesselt | |

- Sie bleibt an, solange eine Seite sie offen hat. 10 Minuten danach haelt shellgate sie samt Tor-Proxy an
  (`SHELL_SLEEP_AFTER`), dann kostet sie auf dem VPS nichts mehr.
- `/home/fallen` liegt in einem eigenen Volume (`glappa-shell-home`) und uebersteht jedes Update. Aendert sich das
  Image, entsteht der Container beim naechsten Einschalten neu, nur nachinstallierte Programme sind dann weg. Dateien
  aus der Zeit vor dem Volume ziehen beim ersten Einschalten von selbst um.
- Mehr RAM oder Kerne als `SHELL_MAX_MEM` und `SHELL_MAX_CPUS` (2 GB, 2 Kerne) gibt die Seite ihr nicht, ueber
  `_docker/.env` aendern.

## Dateien

```
terminal.html               nur das Markup
terminal-sw.js              haelt die Seite fuer offline bereit
term/helfer.js              Helfer: Wissenstabelle, Gespraech, Sperren
term/ki.js                  die KI: Modell laden, antworten, zuhoeren
term/dateien.js             Dateien fuer die KI aufbereiten
term/wm.js                  Fensterverwaltung, nach dwm
term/st.js                  Terminal-Fenster (xterm.js)
term/vm.js                  die VMs: Uebersicht, Reiter, Start, Bildschirme, Sicherung
term/platte.js              ihre Platten und das Passwort darauf
term/bilder.js              ihre Logos (icons.png, pc.png), Icon aus einer ISO
term/netz.js                Anschluss ans lokale Netz (Gegenstueck: tools/vmnetz.py)
term/turbo.js               Anschluss an die schnellen VMs (Gegenstueck: tools/vmturbo.py)
term/server.js              Anschluss an die Server-VM      term/schluessel.js  Passkeys dafuer
term/ton.js                 Ton aller VMs, jede mit eigener Lautstaerke
term/symbole.js             die Symbole in der Leiste: Ton, Internet, Prozessor, Akku
term/wllama/  term/pdfjs/   KI und PDF (Fremdcode, siehe README dort)
term/v86/                   Emulator (Fremdcode, siehe README dort)
term/vm/                    gebautes Glappa-Linux, NICHT von Hand aendern
_docker/glappa-linux/       Bauplan dazu
_docker/shellgate/ displaygate/ shellvm/ shell-egress/     die Server-VM, siehe oben
```
