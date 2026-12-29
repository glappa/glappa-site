"""Schnelle VMs: echtes QEMU auf diesem PC statt eines Emulators im Browser. Gehoert zu vmnetz.py.

Eine Webseite kommt nicht an die Virtualisierung des Prozessors, dieses Programm schon. Es startet
QEMU mit KVM (Linux, unter Windows in WSL), WHPX (Windows) oder HVF (Intel-Mac). Dann rechnet die
VM mit echten Kernen und viel Arbeitsspeicher fast so schnell wie der PC selbst. terminal.html
zeigt ihren Bildschirm mit noVNC (term/turbo.js).

Alles unter /netz/turbo/, und nur fuer die Seiten, die vmnetz.handle durchlaesst:
  GET  last                       was jede laufende VM gerade an Prozessor und Arbeitsspeicher kostet
  GET  info                       was dieser PC kann, was laeuft, was gerade geladen wird
  POST laden  {"art"}             Betriebssystem holen (mint, ubuntu, debian) oder eine fertige Grundplatte
                                  (glappa64, privat64, von GitHub), geprueft mit SHA-256
  POST iso?name=...               eigenes ISO hochladen, der Rumpf ist die Datei
  POST start  {"id", "mem", "cpus", "platte", "iso", "diskette", "von", "profil", "bild", "basis", "cmdline", "fluechtig", "daten", "karte", "hw"}
                                  profil: linux (virtio), windows (Windows 10/11 wie im Virtual Machine Manager: TPM 2.0,
                                  Secure Boot, Hyper-V-Optimierungen, virtio mit Treiber-CD), kompatibel (aeltere Windows-VMs:
                                  SATA, e1000) oder alt (alles mit 32 Bit: PC mit IDE),
                                  fluechtig: ihre Platte ist nach dem Ausschalten geloescht, bild: [breite, hoehe]
                                  des Fensters, so gross wird der Bildschirm. basis: eine Grundplatte aus
                                  ~/glappa-vms/basis (Glappa-Linux (64-Bit)), die VM bekommt darueber ihre eigene
                                  Platte, QEMU startet den Kernel daneben mit cmdline (nur glappa.*=...).
                                  privat64 (Privat surfen) bekommt keine: ihre Platte ist nur lesbar, alles
                                  liegt in ihrem Arbeitsspeicher, und sie endet, wenn keiner mehr zusieht. Mit daten
                                  bekommt sie eine zweite, verschluesselte Platte, nur fuer die Dateien des Benutzers.
                                  karte: Name und Einstellungen der VM, liegen dann als ID.karte neben ihrer Platte. So
                                  zeigt sie auch ein anderer Browser oder eine andere Adresse in der Uebersicht (info).
  POST stopp  {"id", "hart"}      wie der Ein-Aus-Knopf am PC, hart: Stecker ziehen
  POST libvirt {"was", ...}       VMs aus dem Virtual Machine Manager: liste, lesen, uebernehmen, aendern (lv_aendern). Sie bleiben
                                  dort und libvirt betreibt sie weiter, start/stopp/werkzeug/bild gehen genauso wie bei den eigenen
  POST platten {"was": "suchen"}  Platten-Abbilder auf diesem PC, die eine VM nehmen kann (vorhandene Platte, weitere Platten)
  POST weg    {"id"}              ihre Platte loeschen
  WS   bild?id=...                der Bildschirm (VNC) fuer noVNC
  WS   draht?id=...               Zeilen hin und her mit /etc/glappa/draht in der VM: damit steuert die Leiste
                                  der Webseite das dwm in Glappa-Linux (64-Bit) (ein Fenstermanager fuer alles)
  POST laufwerk  {"id", "was": "stand" | "ein" | "aus", "name", "art": "cd" | "diskette"}   CD oder Diskette im Betrieb wechseln, name aus
                                  dem Ordner iso. Zurueck kommt, was jetzt darin liegt
  POST medium {"was": "weg", "name"}   ein Abbild aus dem Ordner iso loeschen
  POST datei?id=&name=&nr=&von=   eine Datei in die VM legen (nr von: die wievielte von wie vielen), der Rumpf ist sie.
                                  Glappa-Linux (64-Bit) nimmt sie ueber seinen Anschluss glappa.post (~/Downloads),
                                  jedes andere System bekommt sie als CD ins Laufwerk, dafuer braucht es nichts
  GET  datei?id=&nr=              eine Datei, die die VM mit "runterladen" herausgibt
  POST netz   {"id", "an"}        ihr Netzwerkkabel ziehen und wieder stecken
  POST ports  {"id", "ports", "internet"}  genau diese Ports der VM unter der Adresse dieses PCs im lokalen Netz oeffnen,
                                  internet {PORT: AUSSEN}: die auch am Router aus dem Internet (vmnetz.Router, UPnP/NAT-PMP),
                                  nie ein SSH-Server, der Passwoerter annimmt (ssh_pruefen)
  POST router {"neu"}             der Router: oeffentliche Adresse, ob er Weiterleitungen kann, und warum nicht
  POST aktualisieren {"mindestens"}  die neue Fassung holen (NEU_VON), pruefen, ersetzen und damit neu starten, VMs laufen weiter
Liegt eine VM auf einer aelteren Grundplatte als der neuesten, bringt umzug() sie beim Einschalten auf deren
Stand (etc/glappa/umzug darin). Ihre Platte baut weiter auf der alten auf, ID.stand merkt sich den neuen.
Platten (qcow2) und ISOs liegen in ~/glappa-vms, unter Windows mit WSL dort in WSL. Grundplatten liegen
in basis/NAME-FASSUNG/ (glappa64.qcow2, vmlinuz, initramfs), die neueste Fassung steht in basis/NAME.aktuell,
welche eine VM benutzt, in ihrer ID.basis (die Module im System muessen zum Kernel passen).
QEMU bindet VNC und QMP nur an 127.0.0.1, an das Bild kommt man nur ueber diesen WebSocket. Die VM selbst kommt
da nicht hin: ihr Netz geht durch einen Filter (FILTER, abschotten()), der diesen PC, die anderen VMs und das, was
QEMUs NAT unter 10.0.2.2 auf 127.0.0.1 umlenkt, sperrt. Im Bearbeiten-Blatt (hw.lan) auch das lokale Netz."""
import base64, collections, gzip, hashlib, http.client, io, json, math, os, queue, random, re, secrets, shutil, socket, struct, ssl, subprocess, sys, tarfile, tempfile, threading, time, urllib.parse, urllib.request, uuid, zipfile, zlib
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape as xml_text

WIN = sys.platform == 'win32'
# Was dieses Hilfsprogramm kann, info werkzeuge (die Seite verlangt mindestens ihr WERKZEUGE in vm.js, sonst Fehler H3):
# 2 Einstellungen wie VirtualBox, Schnappschuesse ... 3 Grafikkarten unter Linux, Link, beenden  4 Windows 10/11 (TPM, Secure Boot,
# Treiber-CD), Pinning unter Windows  5 Windows mit virtio-vga und Grafiktreiber beim Setup  6 VMs aus dem Virtual Machine Manager,
# weitere und vorhandene Platten, Windows-Konto  7 SSH-Pruefung und Weiterleitung am Router, aktualisiert sich selbst
# 8 verwackelter Takt der anonymen VM (ZITTERN)  9 Kaefig: QEMU eingesperrt (bubblewrap, seccomp), Steuerung nur mit Schluessel
# 10 Tastenfang unter Windows: Strg+W, Strg+T ... und im Vollbild Alt+Tab, Windows-Taste gehen an die VM (vmnetz.py Tastenfang)
# 11 startet nach dem Aktualisieren auch unter Windows wirklich neu (neu_starten), ein neues loest ein aelteres laufendes ab
# 12 holt eine neuere veroeffentlichte Grundplatte (FERTIG) beim Start einer VM im Hintergrund, der naechste Start zieht um
# 13 Tor fuer jede VM: eigener Tor-Router daneben (torweg_an), im Betrieb umschaltbar (/netz/turbo/tor), auch beim Start (tor)
# 14 Windows-Analyse-VM (wie any.run): richtet sich allein ein, fuehrt Programme aus und berichtet (analyse_los, /netz/turbo/probe)
# 15 Analyse-VM getarnt wie ein gewoehnlicher PC (tarnung), normales Netz statt Tor, Agent ueber das Netz statt virtio, Bericht mit
#    Urteil und VM-Erkennung (funde), Stand der Einrichtung (analyse_wache), Laden mit Tempo und Restzeit; ausgestattet wie ein
#    benutzter PC (Programme, UAC sagt Ja, kein SmartScreen, kein Sperrbildschirm), Adressen im Browser analysieren (LINK),
#    Zwischenablage und Dateien ueber den Agent (/netz/turbo/ablage), alte Analyse-VMs neu einrichten (A1, analyseneu)
# 16 Analyse-VM: Fortschritt des Ausstattens mit Restzeit, "Nicht warten" (Ausstatten pausiert, vorlaeufiger sauberer Stand),
#    Aufloesung folgt dem Fenster (bildgroesse, Agent BILD), invariante TSC mit festem Takt (tsc_hz), MSI still installieren
# 17 Ruf der Adressen (Ruf, /netz/turbo/ruf, rufliste), Analyse-VM auch als Windows 11 Pro mit eigenem Schluessel (analysepro,
#    Agent AKTIVIEREN, aktiviert vor dem sauberen Stand)
# 18 Analyse-VM: Stopp geht immer (auch waehrend der Bericht entsteht: Notbericht aus der Live-Ansicht), Agent 11 liest Sysmon
#    in C# (Live-Ansicht kommt mit, Bericht in Sekunden), meldet gleich, ob das Programm startete, und wie ausgelastet Windows ist
# 19 Analyse-VM als Vorlage: jeder Lauf startet aus dem sauberen Stand (Datei, -incoming) mit eigener Wegwerf-Platte und ist nach
#    dem Ausschalten weg, Laeufe ohne Zeitgrenze, 16 GB, Tor erst im Betrieb, fruehere Berichte und Mitschnitte (analysen, analysedatei)
# 20 Grosse Dateien kommen in der Analyse-VM an (Agent 13 schreibt sie gleich auf die Platte), mit Prozent und Stopp; ein neuer Agent
#    kommt in ihre fertige Vorlage, ohne dass Windows neu startet (vorlage_auffrischen), und die Vorlage gilt auch nach einem Neustart
#    des PCs noch (takt_angleichen)
# 21 Fenster "Neue Analyse" wie bei any.run: ein Weg ins Netz je Lauf (WEGE, weg_setzen: Tor mit Land, eigener Proxy, eigenes VPN,
#    vorgetaeuschtes Netz, HTTPS mitlesen; dafuer der neue Router _docker/glappa-torweg), Agent 17 (Region, Benutzerkontensteuerung,
#    klickt sich durch Assistenten, was installiert ist), Berichte mit Ablaufdatum, Quelle verbergen
# 22 Analyse-VM: der eigene Mauszeiger liegt ueber dem Bild (Agent 27 macht den von Windows durchsichtig und meldet seine Form,
#    /netz/turbo/zeiger), Kreise dort, wo es von selbst klickt, im Bericht zu jedem Ereignis sein Prozess (g).
#    Die Zeit eines Laufs zaehlt erst, wenn das Programm da ist, und die Verknuepfung, mit der es startet, bleibt bis zum Ende liegen.
#    Windows holt nach dem Aufwachen keine Wartung mehr nach (Ruhe), und der saubere Stand entsteht erst, wenn es still ist (ruhe_abwarten)
# 23 Mini-XP (minixp): ein eigenes System im Aussehen von Windows XP. Seine Grundplatte wird auf dem PC selbst gebaut und ist nirgends
#    veroeffentlicht (BASEN, aber nicht FERTIG): die Seite bietet es nur an, wenn sie hier liegt. Dateien kommen in Eigene Dateien, ein ISO
#    kommt als CD in ihr Laufwerk, im Betrieb oder schon beim Start (iso)
# 24: die Titelleiste einer Analyse-VM zeigt auch bei wartender Analyse die richtige Restzeit
# 25 Analyse-VM reagiert schneller: Process Monitor siebt aus, was schon vor dem Programm lief (PmSieb, Agent 30), Windows zaehlt nicht bei
#    jedem Lauf seine Programme (InventorySvc), und der saubere Stand entsteht erst, nachdem Kontextmenue, Startmenue und Explorer einmal
#    offen waren (vorwaermen)
# 26 Mini-XP fuer alle (minixpfrei, _docker/glappa-minixp): nur Eigenes und freie Software, darum zum Herunterladen (FERTIG). Die selbst
#    gebaute Fassung (minixp) bleibt daneben, sie hat ihren eigenen Namen, damit keine die andere ersetzt
# 27 Maus einfangen fuer Spiele: steckt einer laufenden VM eine zweite Maus an, die nur Bewegungen meldet (/netz/turbo/spielmaus)
# 28 Mini-XP kommt mit dem Firefox von heute ins Netz, dazu Musik von 2004 (neue Grundplatte in FERTIG, aeltere VMs ziehen um)
# 29 Glappa-Linux mit aktuellem Firefox ESR (neue Grundplatte in FERTIG); wer umzieht, aktualisiert einmal auch seine Pakete (etc/glappa/rc)
# 30 Privat surfen mit aktuellen Paketen unter dem Tor Browser (neue Grundplatte in FERTIG)
# 31 Privat surfen findet selbst einen Weg zu YouTube und Outlook.com (durchlass), jede Glappa-Linux-VM bekommt ihre eigene machine-id
#    (neue Grundplatten in FERTIG)
# 32 Maus in Spielen fluessig: eine virtio-Maus steckt von Anfang an in der VM und wird fuer ein Spiel nur umgeschaltet (virtmaus). Die
#    USB-Maus von vorher meldet sich nur 125-mal je Sekunde und je Mal hoechstens 127 Punkte weit. Wer noch unser QEMU von davor hat,
#    bekommt beim naechsten Einschalten das neue (QEMU_ALT). Mini-XP: Spiele ohne Mausbeschleunigung (neue Grundplatte in FERTIG)
# 33 CD-Laufwerk wie in jedem VM-Programm: ISO vor dem Einschalten oder im Betrieb einlegen und auswerfen, bei alten PCs auch Disketten
#    (/netz/turbo/laufwerk), Startreihenfolge als Liste, einmal von der CD starten (von), ISOs aufzaehlen und loeschen (medium)
# 34 Schnappschuss einer laufenden VM mit verschluesselter Platte: nur die Platte. Vorher stuerzte QEMU dabei ab und die VM war weg
# 35 Windows XP folgt dem Fenster: das BIOS der einfachen Grafikkarte bekommt beim Einschalten die Groessen, die die Seite braucht (vgabios)
# 36 Windows XP mit dem Mauszeiger der Seite statt dem gemalten (Zeigerdraht, tools/aufl): er folgt der Hand ohne Umweg
# 37 Windows XP: nie mehr zwei Mauszeiger. XP reicht von COM1 erst weiter, wenn 14 Zeichen da sind, einer je Sekunde kam also nur alle 14 s
#    an, und dazwischen malte es seinen wieder. Farbige Zeiger bekommt die Seite jetzt auch mit ihrem Bild
# 38 Windows XP ohne AVX (OHNE_AVX): XP schaltet es nicht frei, manche Programme fragen aber nur den Prozessor und stuerzten dann ab.
#    Dazu Platten, die nur hier auf dem PC eingetragen sind (ID.platten), auch in WSL
# 39 sieht vor jedem Start nach, ob der Arbeitsspeicher reicht (speicher_frei, Kennung R1): wurde er voll, beendete Linux mitten im
#    Betrieb eine der VMs. Passiert es doch, sagt info es (beendet). Eine VM, die nur kurz haengt, gilt nicht mehr als aus (lebt)
# 40 Maus in Spielen ohne virtio-Treiber (Windows): die USB-Maus bleibt nach dem ersten Mal stecken und wird nur noch umgeschaltet
#    (usbmaus). Vorher ging sie bei jedem Menue des Spiels ab und wieder an: Windows spielte jedes Mal seine Toene dazu, und bis es sie
#    wieder benutzte, ging eine knappe Sekunde lang jede Bewegung verloren. Windows XP bekommt die Schritte ueber seinen Zeigerdraht
#    (ps2maus): jeder sofort statt alle 8 ms, und keiner geht mehr verloren
# 41 Tastenfang auch unter Linux (X11): Strg+W, Strg+T ... und die Maustasten 4 und 5 gehen an die VM (vmnetz.py TastenfangX).
#    Privat surfen mit Ton und mit Videos in H.264 (neue Grundplatte in FERTIG)
# 42 Windows XP mit der 3D-Bruecke auf dem PC (BRUECKE): sie startet und endet mit der VM, XP bekommt eigene Kerne (Pinning von selbst), und das
#    Bild kann ohne Browser direkt auf den Bildschirm (direkt). Der Kaefig zeigt QEMU nur noch die Geraete, die es braucht (KAEFIG_GERAETE):
#    keine Webcam, kein Mikrofon, und keine Laufwerke unter /media. laufen nennt je VM ihre Grundplatte (stand)
# 43 Ton ohne Umrechnen (48000 Hz von der VM bis in den Browser): Musik klang in jeder VM blechern
# 44 3D fuer Linux-VMs geht auch auf echtem Linux (karte): richtige Erkennung, kein Absturz beim Ausschalten, Vorschau (vncfoto). Die NVIDIA-Karte
#    wechselt zu der VM, die gerade startet (karte_holen), eine Platte einer anderen VM laesst sich mitbenutzen (leihe_an), und jede VM aus dem
#    Virtual Machine Manager steht von selbst in der Uebersicht (lv_alle)
# 45 Zeigt das eigene Fenster von Windows XP das Spiel, kommt auch der Ton von dort. Der Pfoertner bestellt ihn solange beim Browser ab (RELAIS mit_ton)
WERKZEUGE = 45
# /dev im Kaefig: das Uebliche (null, urandom ...) und dies. dxg: die Grafik von WSL, bus/usb: durchgereichte USB-Geraete
KAEFIG_GERAETE = ('/dev/kvm', '/dev/vhost-net', '/dev/net/tun', '/dev/vfio', '/dev/dri', '/dev/dxg', '/dev/bus/usb', '/dev/nvidiactl', '/dev/nvidia0', '/dev/nvidia-uvm', '/dev/nvidia-modeset')
# Die 3D-Bruecke fuer Windows XP (eigenes Programm, liegt nicht auf dieser Seite). Ist sie auf dem PC, startet sie mit der VM:
#   start.sh ID ORDNER KERNE    ORDNER: .ID.lauf mit den Sockets vnc und spiel (eigenes QMP), KERNE: die, die XP nicht gehoeren
BRUECKE = os.path.expanduser('~/.local/share/glappa-gpu/programm/start.sh')
LEIHE_MARKE = 'user.glappa.leihe'
RTX = '/etc/libvirt/hooks/qemu.d/glappa-rtx'     # gibt die NVIDIA-Karte der VM, die gerade startet (karte_holen). Bei libvirt-VMs ruft libvirt es selbst
# Woher es sich eine neue Fassung holt (selbst_aktualisieren): dieselben Dateien, die der Einrichte-Befehl der Seite laedt.
# GLAPPA_NEU_VON=http://...tools/ nimmt zum Testen eine andere Quelle.
NEU_VON = tuple(u for u in [os.environ.get('GLAPPA_NEU_VON', '')] if re.fullmatch(r'https?://[\w.:-]+/[\w./-]*/', u)) or \
    ('https://home.glappa.de/tools/', 'https://raw.githubusercontent.com/glappa/glappa-site/main/tools/')
BASEN, FLUECHTIG = ('glappa64', 'privat64', 'minixp', 'minixpfrei'), ('privat64',)   # fluechtig: hinterlaesst auf diesem PC nichts
MINIXP = ('minixp', 'minixpfrei')
ROUTER = ('torweg',)                    # der Tor-Router der VMs (torweg_an): liegt wie die Grundplatten in basis/
ZITTERN = 50                            # ms, so lange haelt der Filter jedes Paket der anonymen VM hoechstens zurueck (FILTER)
# Grundplatten zum Herunterladen, gebaut mit _docker/glappa-turbo und _docker/glappa-privat: Fassung, SHA-256 des Archivs, MB
FERTIG_VON = 'https://github.com/glappa/glappa-site/releases/download/grundplatten-2026-12-14/'
FERTIG = {'glappa64': ('a9690a224baf', '31796eecdcd308a28ced17c6da00805f6f22cb73286ae493fae5828e94821fd5', 416),
          'privat64': ('55a7dd87aff7', '392963156fc62fa3bf08066139989809d41853283032eee5000b92f82e24d970', 501),
          # der Router der VMs (_docker/glappa-torweg, torweg_an): 28 MB, kommt erst, wenn eine VM ueber Tor soll oder eine Analyse einen
          # eigenen Weg nimmt (weg_setzen: Land, Proxy, VPN, vorgetaeuschtes Netz, HTTPS mitlesen)
          'torweg': ('5d9788e3fff9', 'a7ce32e6b115887d724d33278603613d734273247713c49ee51825df158d43f4', 28),
          # Mini-XP fuer alle (_docker/glappa-minixp): nur Eigenes und freie Software, nichts von Microsoft
          'minixpfrei': ('6f521549bdae', '8644024c05918fc1aa3d8e5647c3fe7add0af483cf60eef223e6a16c9a7276fc', 698),
          # unser QEMU (_docker/glappa-qemu): zeichnet auf der Grafikkarte, Bild bis 240 Hz, viel Bewegung als H.264
          'qemu': ('9ac2d6c6d0bf', 'bad3a82d19cd40d88da32360517e67c80b1c283f998cfca4623655009f33df8c', 24)}
# Was FERTIG['qemu'] abgeloest hat. Nur wer so eine Fassung hat, bekommt die neue: ein selbst gebautes QEMU bleibt, wie es ist
# d05d13f2c96f meldet der Seite nicht, wenn ein Spiel den Zeiger versteckt, also fing sie die Maus nie ein. Bei e1098847ba64 kam das
# erste Bild nach jeder Pause als grosses Einzelbild statt als Video, gut 100 ms zu spaet
QEMU_ALT = ('d05d13f2c96f', 'e1098847ba64')
# Treiber fuer Windows-VMs: virtio-win vom Fedora-Projekt (Platte, Netz, Ballon ...). Es veroeffentlicht fuer das ISO keine
# Pruefsumme, darum steht hier die einer festen Fassung: am 15.12.2026 ueber HTTPS von fedorapeople.org geladen und gemessen.
# Neue Fassung: aus archive-virtio/ laden, sha256sum, Name, Summe, MB und Adresse hier eintragen.
TREIBER = ('virtio-win-0.1.302.iso', '303f7ae40dad495d6ae474fdc571df58958a4dbc5c37a522d80f9a203867949d', 837,
           'https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/virtio-win-0.1.302-1/virtio-win-0.1.302.iso')
# Windows-VMs mit KVM: Hyper-V-Optimierungen (wie <hyperv> im Virtual Machine Manager), dazu sieht Windows kein KVM (kvm=off, eigener
# Hersteller): manche Treiber (aeltere von NVIDIA) und Anti-Cheat-Programme verweigern sich sonst in einer VM.
# Windows XP sichert die breiten Register von AVX nicht und gibt sie darum nicht frei: jeder solche Befehl ist dort ein ungueltiger. Ein
# Programm, das nur den Prozessor fragt und nicht auch das System, stuerzt ab. Also bietet der Prozessor es XP gar nicht erst an.
OHNE_AVX = ',-xsave,-avx,-avx2,-fma,-f16c,-avx-vnni,-vaes,-vpclmulqdq,-avx512f'
HYPERV = ('hv-relaxed,hv-vapic,hv-spinlocks=0x1fff,hv-vpindex,hv-runtime,hv-synic,hv-stimer,hv-frequencies,hv-time,hv-reset,hv-tlbflush,hv-ipi,'
          'hv-vendor-id=GlappaKVM,kvm=off')
# Die Antwortdatei fuer das Windows-Setup (Antwort-CD, antwort_cd()). Sie beantwortet nichts, was man sehen will (Sprache, Edition,
# Platte, Konto bleiben Fragen), sondern sagt dem Setup nur, wo die virtio-Treiber liegen: auf der Treiber-CD, deren Laufwerksbuchstabe
# vorher keiner kennt, darum jeder in Frage kommende. Ohne die Treiber saehe das Setup die Platte nicht. Der leere Produktschluessel
# mit WillShowUI=Always muss sein: Gibt es eine Antwortdatei ohne ihn, bricht das Setup mit "<ProductKey> kann nicht gelesen werden"
# ab, so zeigt es die Seite fuer den Schluessel wie sonst auch. PRUEFUNG: ohne TPM 2.0 oder Secure Boot (Windows als Wirt, kein
# swtpm) ueberspringt Windows 11 diese Pruefung, wie mit Rufus. In specialize installiert pnputil die Treiber von der Treiber-CD,
# auch den Grafiktreiber (viogpudo): schon die erste Anmeldung ist so gross wie das Fenster. Danach legt es TREIBER_SKRIPT als
# SetupComplete.cmd ab, das am Ende des Setups das ganze Treiberpaket installiert, mit dem Dienst, der die Aufloesung nachfuehrt.
ANTWORT = '''<?xml version="1.0" encoding="utf-8"?>
<unattend xmlns="urn:schemas-microsoft-com:unattend" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">
  <settings pass="windowsPE">
    <component name="Microsoft-Windows-PnpCustomizationsWinPE" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <DriverPaths>{pfade}
      </DriverPaths>
    </component>
    <component name="Microsoft-Windows-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <UserData>
        <ProductKey>
          <Key>00000-00000-00000-00000-00000</Key>
          <WillShowUI>Always</WillShowUI>
        </ProductKey>
      </UserData>{pruefung}
    </component>
  </settings>
  <settings pass="offlineServicing">
    <component name="Microsoft-Windows-PnpCustomizationsNonWinPE" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <DriverPaths>{pfade}
      </DriverPaths>
    </component>
  </settings>
  <settings pass="specialize">
    <component name="Microsoft-Windows-Deployment" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <RunSynchronous>
        <RunSynchronousCommand wcm:action="add"><Order>1</Order><Path>cmd /c for %d in (C D E F G H I J K) do @for %n in (NetKVM Balloon vioserial viorng vioinput pvpanic qemufwcfg viogpudo) do @for %v in (w10 w11) do @if exist %d:\\%n\\%v\\amd64 pnputil /add-driver %d:\\%n\\%v\\amd64\\*.inf /install</Path></RunSynchronousCommand>
        <RunSynchronousCommand wcm:action="add"><Order>2</Order><Path>cmd /c mkdir %WINDIR%\\Setup\\Scripts 2&gt;nul &amp; for %d in (C D E F G H I J K) do @if exist %d:\\glappa-treiber.cmd copy /y %d:\\glappa-treiber.cmd %WINDIR%\\Setup\\Scripts\\SetupComplete.cmd</Path></RunSynchronousCommand>
      </RunSynchronous>
    </component>{rechner}
  </settings>{oobe}
</unattend>
'''
# Liegt mit auf der Antwort-CD und wird zu SetupComplete.cmd: das startet Windows einmal am Ende des Setups, vor der ersten Anmeldung,
# als SYSTEM. Es installiert das Treiberpaket von der Treiber-CD still (dasselbe wie virtio-win-guest-tools.exe ohne den Gast-Agenten):
# alle virtio-Treiber, den Ballon-Dienst und den Grafiktreiber mit seinem Dienst (VioGpuSrv, vgpusrv.exe), der die Aufloesung der
# Groesse des Fensters nachfuehrt. Den Dienst installiert das Paket nur mit ADDLOCAL=ALL (Feature FE_viogpudo_service ist sonst aus,
# gemessen mit 0.1.302). Bei einem OEM-Produktschluessel laesst Windows SetupComplete.cmd aus, dann bleibt die Treiber-CD im Laufwerk.
TREIBER_SKRIPT = '''@echo off
rem Glappa: die Treiber von der virtio-win-CD, einmal am Ende des Setups
for %%d in (C D E F G H I J K L M) do (
  if exist %%d:\\virtio-win-gt-x64.msi (
    msiexec /i %%d:\\virtio-win-gt-x64.msi /qn /norestart ADDLOCAL=ALL /l*v %WINDIR%\\Temp\\glappa-treiber.log
    goto fertig
  )
)
:fertig
'''.replace('\n', '\r\n')
# ── Die Windows-Analyse-VM (wie any.run): ein Windows 11, das sich ganz allein einrichtet und dann Programme ausfuehrt und
# aufzeichnet, was sie tun (Turbo.analyse_los). Windows 11 Enterprise Evaluation von Microsoft, am 20.12.2026 ueber HTTPS von
# Microsoft geladen und gemessen: laeuft 90 Tage ohne Schluessel, danach neu einrichten (analyseneu). Mit einem Schluessel laesst
# sich eine Evaluation NICHT aktivieren. Dafuer gibt es die Analyse-VM als Windows 11 Pro (PRO_SETUP, analysepro): das ISO laedt
# man selbst bei Microsoft, der eigene Schluessel aktiviert sie, bevor der saubere Stand entsteht (aktivieren).
WINDOWS_EVAL = ('win11-enterprise-eval-26h2-de.iso', 'd67c5606ab6ab3f2c7a7d3eb7c66387d03714427236fd5930e3734d50716d9df', 7900,
                'https://software-static.download.prss.microsoft.com/dbazure/26300.9457.260913-1737.26h2_ge_release_svc_refresh_CLIENTENTERPRISEEVAL_OEMRET_x64FRE_de-de.iso')
# Werkzeuge von Microsoft (Sysinternals), holt das Hilfsprogramm beim Einrichten und legt sie auf die Antwort-CD
ANALYSE_WERKZEUGE = (('https://download.sysinternals.com/files/Sysmon.zip', 'Sysmon64.exe'),
                     ('https://download.sysinternals.com/files/ProcessMonitor.zip', 'Procmon64.exe'))
# Getarnt (seit Hilfsprogramm 15): fuer ein Programm darin soll sie aussehen wie ein gewoehnlicher, selbst gebauter PC, nicht wie
# eine VM. Viele Schadprogramme pruefen das und tun in einer VM nichts. Was QEMU sonst verraet, bekommt Werte echter Hardware
# (tarnung(), tarn_argumente()): Hersteller, Brett und BIOS (SMBIOS, ACPI), Platte und Laufwerke, Netzkarte (Intel, die MAC vom
# Hersteller des Bretts), Grafik ohne virtio, CPU ohne Hypervisor-Bit und ohne KVM-Kennung. Keine virtio-Treiber, kein
# Gastprogramm: der Agent spricht ueber das Netz mit dem Hilfsprogramm (AGENT_IP:AGENT_PORT gibt es nur in QEMUs Netz der VM,
# guestfwd) und ist waehrend des Laufs nicht verbunden. Windows hat einen gewoehnlichen Rechner- und Benutzernamen, die Werkzeuge
# andere Namen, Process Monitor laeuft auf einem eigenen, unsichtbaren Desktop. Den sauberen Stand nimmt sie erst nach
# TARN_LAUFZEIT auf (Programme fragen, wie lange der PC schon an ist), und waehrend des Laufs bewegt sich die Maus.
# Was sich nicht verstecken laesst (Zeitmessung um CPU-Befehle, QEMUs Chipsatz): der Bericht zeigt, wonach das Programm gesucht
# hat (ANALYSE_AGENT, funde), und ob es danach still aufgehoert hat.
TARN_FASSUNG = 1
AGENT_IP, AGENT_PORT = '10.0.2.5', 8080
TARN_LAUFZEIT = 900                    # s: so lange laeuft Windows mindestens, bevor der saubere Stand entsteht
RUHE_ZEIT = 180                 # so lange (s) darf Windows brauchen, bis es vor dem sauberen Stand still ist (ruhe_abwarten)
# Bretter, wie sie in selbst gebauten PCs stecken (passend zur CPU dieses PCs, die die VM sieht): System (Hersteller, Produkt,
# Fassung, Seriennummer, SKU, Familie), Brett (Hersteller, Produkt, Fassung), BIOS (Hersteller, Fassung, Datum), MAC-Vorsaetze
TARN_BRETTER = {
    'intel': (
        (('ASUS', 'System Product Name', 'System Version', 'System Serial Number', 'SKU', 'To be filled by O.E.M.'),
         ('ASUSTeK COMPUTER INC.', 'PRIME B760-PLUS D4', 'Rev 1.xx'), ('American Megatrends Inc.', '1820', '07/12/2024'),
         ('04:D9:F5', '10:7C:61', 'A8:5E:45', '30:C5:99')),
        (('Micro-Star International Co., Ltd.', 'MS-7D98', '1.0', 'To be filled by O.E.M.', 'To be filled by O.E.M.', 'To be filled by O.E.M.'),
         ('Micro-Star International Co., Ltd.', 'PRO B760-P WIFI DDR4 (MS-7D98)', '1.0'), ('American Megatrends International, LLC.', '1.F0', '05/23/2024'),
         ('04:7C:16', 'D8:BB:C1', '2C:F0:5D')),
        (('Gigabyte Technology Co., Ltd.', 'B760 GAMING X DDR4', '-CF', 'Default string', 'Default string', 'B760 MB'),
         ('Gigabyte Technology Co., Ltd.', 'B760 GAMING X DDR4', 'x.x'), ('American Megatrends International, LLC.', 'F15', '08/08/2024'),
         ('18:C0:4D', 'B4:2E:99', '74:56:3C'))),
    'amd': (
        (('ASUS', 'System Product Name', 'System Version', 'System Serial Number', 'SKU', 'To be filled by O.E.M.'),
         ('ASUSTeK COMPUTER INC.', 'PRIME B650-PLUS', 'Rev 1.xx'), ('American Megatrends Inc.', '3040', '09/12/2024'),
         ('04:D9:F5', '10:7C:61', 'A8:5E:45', '30:C5:99')),
        (('Micro-Star International Co., Ltd.', 'MS-7D78', '1.0', 'To be filled by O.E.M.', 'To be filled by O.E.M.', 'To be filled by O.E.M.'),
         ('Micro-Star International Co., Ltd.', 'PRO B650-P WIFI (MS-7D78)', '1.0'), ('American Megatrends International, LLC.', '1.G0', '06/20/2024'),
         ('04:7C:16', 'D8:BB:C1', '2C:F0:5D')),
        (('Gigabyte Technology Co., Ltd.', 'B650 AORUS ELITE AX', '-CF', 'Default string', 'Default string', 'B650 MB'),
         ('Gigabyte Technology Co., Ltd.', 'B650 AORUS ELITE AX', 'x.x'), ('American Megatrends International, LLC.', 'F31', '09/03/2024'),
         ('18:C0:4D', 'B4:2E:99', '74:56:3C'))),
}
TARN_SPEICHER = {'intel': (('Kingston', 'KF3200C16D4/16GX', 3200), ('Corsair', 'CMK32GX4M2E3200C16', 3200), ('G Skill Intl', 'F4-3200C16-16GVK', 3200)),
                 'amd': (('Kingston', 'KF560C36-16', 5600), ('Corsair', 'CMK32GX5M2B5600C36', 5600), ('G Skill Intl', 'F5-6000J3038F16G', 6000))}
# SATA-SSDs (Modell, Firmware, Seriennummer: Muster, # ist eine Ziffer) und DVD-Brenner (Modell, Firmware)
TARN_PLATTEN = (('Samsung SSD 870 EVO 500GB', 'SVT02B6Q', 'S6PWNJ0R######X'), ('CT500MX500SSD1', 'M3CR046', '23##E########'),
                ('WDC WDS500G2B0A-00SM50', '411030WD', '2###########'))
TARN_LAUFWERKE = (('HL-DT-ST DVDRAM GH24NSD1', 'LG00'), ('ASUS DRW-24D5MT', '1.00'), ('TSSTcorp CDDVDW SH-224DB', 'SB01'))
TARN_VORNAMEN = ('Markus', 'Stefan', 'Thomas', 'Michael', 'Andreas', 'Daniel', 'Tobias', 'Christian', 'Sebastian', 'Florian',
                 'Julia', 'Sandra', 'Laura', 'Lisa', 'Anna', 'Katrin', 'Nicole', 'Sabine', 'Melanie', 'Jana')
TARN_NACHNAMEN = ('Schmidt', 'Schneider', 'Fischer', 'Weber', 'Meyer', 'Wagner', 'Becker', 'Schulz', 'Hoffmann', 'Koch',
                  'Richter', 'Klein', 'Wolf', 'Neumann', 'Schwarz', 'Zimmermann', 'Braun', 'Hofmann', 'Lange', 'Krause')


def tarnung(i, amd=False):
    """Wer die Analyse-VM i fuer ein Programm darin ist: immer dieselben Werte fuer dieselbe VM (aus ihrer Kennung), damit der
    saubere Stand (Schnappschuss) zur Hardware passt"""
    r = random.Random('glappa-tarnung-%d-%s' % (TARN_FASSUNG, i))
    art = 'amd' if amd else 'intel'
    system, brett, bios, macs = r.choice(TARN_BRETTER[art])
    ziffern = lambda muster: ''.join(r.choice('0123456789') if c == '#' else c for c in muster)
    platte, laufwerke = r.choice(TARN_PLATTEN), r.sample(TARN_LAUFWERKE, 2)
    vor, nach = r.choice(TARN_VORNAMEN), r.choice(TARN_NACHNAMEN)
    return {'system': system, 'brett': brett, 'bios': bios, 'art': art, 'speicher': r.choice(TARN_SPEICHER[art]),
            'uuid': str(uuid.UUID(int=r.getrandbits(128), version=4)),
            'brettnummer': ('MS1' if 'Micro-Star' in brett[0] else '2') + ziffern('#' * 11),
            'mac': r.choice(macs) + ''.join(':%02X' % r.randrange(256) for _ in range(3)),
            'platte': (platte[0], platte[1], ziffern(platte[2])), 'laufwerke': [(m, f, ziffern('K' + '#' * 9)) for m, f in laufwerke],
            'rechner': 'DESKTOP-' + ''.join(r.choice('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789') for _ in range(7)),
            'name': vor, 'voll': f'{vor} {nach}'}


DISKETTE = 2949120                              # so gross ist die groesste (2,88 MB), ein groesseres Abbild ist keine
CDS, DISKETTEN = ('.iso', '.img'), ('.img', '.ima', '.flp', '.vfd')


def xp_bit(pfad, gemerkt={}):
    """Ist das eine CD von Windows XP oder Server 2003? 32 oder 64 (Bit), sonst 0. Sie haben obenauf eine Datei WIN51..., mit 64 Bit
    dazu den Ordner AMD64. Diese Systeme brauchen einen alten PC (i440FX, IDE), der Name der Datei sagt es nicht immer"""
    try:
        st = os.stat(pfad)
        wer = (pfad, st.st_size, st.st_mtime)
        if wer not in gemerkt:
            gemerkt[wer] = 0
            with open(pfad, 'rb') as f:
                f.seek(32768)
                kopf = f.read(2048)
                if kopf[1:6] == b'CD001':
                    f.seek(int.from_bytes(kopf[158:162], 'little') * 2048)
                    wurzel = f.read(min(int.from_bytes(kopf[166:170], 'little'), 1 << 20))
                    namen, p = set(), 0
                    while p < len(wurzel):
                        if not wurzel[p]:                   # ein Eintrag geht nie ueber die Grenze eines Sektors
                            p += 2048 - p % 2048
                            continue
                        namen.add(wurzel[p + 33:p + 33 + wurzel[p + 32]].split(b';')[0].rstrip(b'.').upper())
                        p += wurzel[p]
                    if any(n.startswith((b'WIN51', b'WIN52')) for n in namen):
                        gemerkt[wer] = 64 if b'AMD64' in namen else 32
        return gemerkt[wer]
    except (OSError, IndexError):
        return 0


def startfolge(boot, von_cd=False):
    """Die Startreihenfolge aus dem Blatt Bearbeiten als ({Geraet: bootindex}, streng). boot: "cd,platte" oder "platte," (mit Komma: nur
    was darin steht, darf starten) oder wie bis Hilfsprogramm 32 "platte" und "cd" (das andere danach). Die CD bekommt zwei Nummern: das
    Laufwerk vom Start und gleich dahinter das, in das man im Betrieb etwas legt"""
    boot = str(boot or 'platte')
    folge = [x for x in dict.fromkeys(boot.split(',')) if x in ('platte', 'cd', 'diskette')]
    if ',' not in boot or not folge:
        folge = ['cd', 'platte'] if boot == 'cd' else ['platte', 'cd']
    if von_cd:
        folge = ['cd', *(x for x in folge if x != 'cd')]
    out, n = {}, 1
    for x in folge:
        out[x], n = n, n + (2 if x == 'cd' else 1)
    return out, ',' in boot


def tarn_argumente(t, cpu):
    """QEMUs SMBIOS-Tabellen fuer die Tarnung t (tarnung()): was Windows ueber Hersteller, Brett, BIOS, CPU und Speicher liest
    (Systeminformationen, WMI, die Registry unter HARDWARE\\DESCRIPTION). cpu: der Name der CPU dieses PCs. Kommas verdoppelt"""
    def s(typ, **k):
        return ['-smbios', f'type={typ},' + ','.join(f'{a.replace("_", "-") if a in ("max_speed", "current_speed") else a}='
                                                     + str(b).replace(',', ',,') for a, b in k.items())]
    sy, br, bi, sp = t['system'], t['brett'], t['bios'], t['speicher']
    intel = t['art'] == 'intel'
    return [*s(0, vendor=bi[0], version=bi[1], date=bi[2], release='5.27'),
            *s(1, manufacturer=sy[0], product=sy[1], version=sy[2], serial=sy[3], sku=sy[4], family=sy[5], uuid=t['uuid']),
            *s(2, manufacturer=br[0], product=br[1], version=br[2], serial=t['brettnummer'], asset='Default string', location='Default string'),
            *s(3, manufacturer='Default string', version='Default string', serial='Default string', asset='Default string', sku='Default string'),
            *s(4, sock_pfx='LGA1700' if intel else 'AM5', manufacturer='Intel(R) Corporation' if intel else 'Advanced Micro Devices, Inc.',
               version=cpu or ('Intel(R) Core(TM) i7 CPU' if intel else 'AMD Ryzen 7 Processor'), max_speed=5000 if intel else 5400,
               current_speed=3400 if intel else 4500),
            *s(17, loc_pfx='DIMM', bank='BANK', manufacturer=sp[0], part=sp[1], speed=sp[2], serial='00000000', asset='Not Specified')]


# Die Antwortdatei der Analyse-VM: alles beantwortet (Deutsch, Platte ganz, Edition 1, ein lokales Konto mit gewoehnlichem
# Namen ohne Passwort, angemeldet), BIOS statt UEFI und ohne TPM (dann gehen Schnappschuesse mit Arbeitsspeicher, also schnelles
# Zuruecksetzen). Die Platte haengt an SATA, die Netzkarte ist eine Intel: dafuer hat Windows selbst Treiber, virtio gibt es
# nicht (das verraete die VM). Bei der ersten Anmeldung laeuft ANALYSE_EINRICHTEN von der CD.
ANALYSE_ANTWORT = '''<?xml version="1.0" encoding="utf-8"?>
<unattend xmlns="urn:schemas-microsoft-com:unattend" xmlns:wcm="http://schemas.microsoft.com/WMIConfig/2002/State">
  <settings pass="windowsPE">
    <component name="Microsoft-Windows-International-Core-WinPE" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <SetupUILanguage><UILanguage>de-DE</UILanguage></SetupUILanguage>
      <InputLocale>0407:00000407</InputLocale><SystemLocale>de-DE</SystemLocale><UILanguage>de-DE</UILanguage><UserLocale>de-DE</UserLocale>
    </component>
    <component name="Microsoft-Windows-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <DiskConfiguration>
        <Disk wcm:action="add">
          <DiskID>0</DiskID><WillWipeDisk>true</WillWipeDisk>
          <CreatePartitions><CreatePartition wcm:action="add"><Order>1</Order><Type>Primary</Type><Extend>true</Extend></CreatePartition></CreatePartitions>
          <ModifyPartitions><ModifyPartition wcm:action="add"><Order>1</Order><PartitionID>1</PartitionID><Active>true</Active><Format>NTFS</Format><Label>Windows</Label><Letter>C</Letter></ModifyPartition></ModifyPartitions>
        </Disk>
      </DiskConfiguration>
      <ImageInstall><OSImage>
        {abbild}<InstallTo><DiskID>0</DiskID><PartitionID>1</PartitionID></InstallTo>
      </OSImage></ImageInstall>
      <UserData>{schluessel}<AcceptEula>true</AcceptEula><FullName>{voll}</FullName><Organization></Organization></UserData>
      <RunSynchronous>{befehle}
      </RunSynchronous>
    </component>
  </settings>
  <settings pass="specialize">
    <component name="Microsoft-Windows-Deployment" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <RunSynchronous>
        <RunSynchronousCommand wcm:action="add"><Order>1</Order><Path>reg add HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\OOBE /v BypassNRO /t REG_DWORD /d 1 /f</Path></RunSynchronousCommand>
      </RunSynchronous>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <ComputerName>{rechner}</ComputerName><TimeZone>W. Europe Standard Time</TimeZone><RegisteredOwner>{voll}</RegisteredOwner><RegisteredOrganization></RegisteredOrganization>
    </component>
  </settings>
  <settings pass="oobeSystem">
    <component name="Microsoft-Windows-International-Core" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <InputLocale>0407:00000407</InputLocale><SystemLocale>de-DE</SystemLocale><UILanguage>de-DE</UILanguage><UserLocale>de-DE</UserLocale>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <OOBE>
        <HideEULAPage>true</HideEULAPage><HideOEMRegistrationScreen>true</HideOEMRegistrationScreen><HideOnlineAccountScreens>true</HideOnlineAccountScreens>
        <HideWirelessSetupInOOBE>true</HideWirelessSetupInOOBE><HideLocalAccountScreen>true</HideLocalAccountScreen><ProtectYourPC>3</ProtectYourPC>
      </OOBE>
      <UserAccounts><LocalAccounts><LocalAccount wcm:action="add">
        <Name>{name}</Name><DisplayName>{voll}</DisplayName><Group>Administrators</Group><Password><Value></Value><PlainText>true</PlainText></Password>
      </LocalAccount></LocalAccounts></UserAccounts>
      <AutoLogon><Enabled>true</Enabled><Username>{name}</Username><Password><Value></Value><PlainText>true</PlainText></Password><LogonCount>9999999</LogonCount></AutoLogon>
      <FirstLogonCommands>
        <SynchronousCommand wcm:action="add"><Order>1</Order><CommandLine>cmd /c for %d in (D E F G H I J K) do @if exist %d:\\einrichten.ps1 powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File %d:\\einrichten.ps1</CommandLine><RequiresUserInput>false</RequiresUserInput></SynchronousCommand>
      </FirstLogonCommands>
    </component>
  </settings>
</unattend>
'''
# Windows 11 Pro aus dem ISO von Microsoft (alle Editionen darin): der allgemeine Installationsschluessel von Microsoft fuer Pro
# waehlt die Edition (er installiert, aktiviert aber nicht). Der eigene Schluessel kommt erst danach, ueber den Agent (AKTIVIEREN):
# so steht er nicht in der Antwortdatei, die Windows sich merkt
PRO_SETUP = 'VK7JG-NPHTM-C97JM-9MPGT-3V66T'


def analyse_antwort(befehle, tarn, pro):
    """Die Antwortdatei der Analyse-VM: Evaluation (ein Abbild, ohne Schluessel) oder Pro (die Edition waehlt der Schluessel)"""
    return ANALYSE_ANTWORT.format(befehle=befehle, rechner=tarn['rechner'], name=tarn['name'], voll=tarn['voll'],
                                  abbild='' if pro else '<InstallFrom><MetaData wcm:action="add"><Key>/IMAGE/INDEX</Key><Value>1</Value></MetaData></InstallFrom>\n        ',
                                  schluessel=f'<ProductKey><Key>{PRO_SETUP}</Key><WillShowUI>OnError</WillShowUI></ProductKey>' if pro else '')


ANALYSE_EINRICHTEN = r'''# Glappa-Analyse: richtet die Windows-Analyse-VM einmal ein, bei der ersten Anmeldung (FirstLogonCommands der Antwort-CD).
# Getarnt (tools/vmturbo.py, tarnung): Sysmon heisst hier DiagMon (Treiber DiagDrv), Process Monitor pmlog, der Agent ist die
# Aufgabe "Wartung" in C:\ProgramData\Wartung. Dazu, was ein benutzter PC hat: Dokumente, Bilder, Downloads, zuletzt geoeffnete
# Dateien, aeltere Datumsangaben. Defender laesst C:\ in Ruhe (sonst raeumte er weg, was das Programm ablegt) und schickt nichts
# an Microsoft. Windows Update, Ruhezustand und Bildschirmschoner aus. Programme (Chrome, Firefox, Office ...) und die uebrigen
# Einstellungen (UAC, SmartScreen, Sperrbildschirm) holt der Agent danach selbst (ANALYSE_AGENT, Ausstatten), so bekommen sie auch
# schon eingerichtete VMs.
$ErrorActionPreference = 'Continue'
$cd = (Get-PSDrive -PSProvider FileSystem | Where-Object { Test-Path "$($_.Root)wartung.ps1" } | Select-Object -First 1).Root
$o = "$env:ProgramData\Wartung"
New-Item -ItemType Directory -Force -Path $o | Out-Null
Start-Transcript -Path "$o\einrichten.log" -Append | Out-Null
Copy-Item "${cd}Sysmon64.exe" "$o\DiagMon.exe" -Force
Copy-Item "${cd}Procmon64.exe" "$o\pmlog.exe" -Force
Copy-Item "${cd}wartung.ps1" "$o\wartung.ps1" -Force
# Von der CD kommt alles schreibgeschuetzt: so koennte sich der Agent nie erneuern (AGENT), nicht einmal als Administrator
Get-ChildItem $o -File | ForEach-Object { $_.IsReadOnly = $false }
& "$o\DiagMon.exe" -accepteula -i "${cd}regeln.xml" -d DiagDrv
wevtutil sl Microsoft-Windows-Sysmon/Operational /ms:1073741824
# Defender: keine Proben an Microsoft, und die Ordner, in denen die Probe und die Werkzeuge liegen, in Ruhe lassen (sonst raeumte
# er weg, was analysiert werden soll, bevor es laeuft). NICHT ganz C:\ ausnehmen: das wertet der Manipulationsschutz als Eingriff
# (Trojan:Win32/MpTamperBulkExcl) und erzeugt eine stoerende Eigen-Meldung. Sonst laeuft Defender normal weiter (wie auf einem
# echten PC), und was er bei der Probe findet, steht im Bericht. Echtzeitschutz aus geht nur ohne Manipulationsschutz, sonst still
# uebergangen (dann bleibt er an, auch gut).
try { Set-MpPreference -SubmitSamplesConsent 2 -MAPSReporting 0 -ErrorAction Stop } catch { }
foreach ($ausnahme in "$env:USERPROFILE\Downloads", "$env:USERPROFILE\Desktop", $env:TEMP, $env:APPDATA, $o) {
    try { Add-MpPreference -ExclusionPath $ausnahme -ErrorAction Stop } catch { }
}
foreach ($x in 'DisableRealtimeMonitoring', 'DisableBehaviorMonitoring', 'DisableIOAVProtection', 'DisableScriptScanning') {
    $p = @{ $x = $true }
    try { Set-MpPreference @p -ErrorAction Stop } catch { }
}
# Kein Windows Update (es holte Gigabytes), kein Ruhezustand, kein Bildschirmschoner
foreach ($s in 'wuauserv', 'UsoSvc', 'WaaSMedicSvc') { Stop-Service $s -Force -ErrorAction SilentlyContinue; Set-Service $s -StartupType Disabled -ErrorAction SilentlyContinue }
New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Force | Out-Null
Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -Value 1 -Type DWord
powercfg /change standby-timeout-ac 0; powercfg /change monitor-timeout-ac 0; powercfg /hibernate off

# Spuren eines benutzten PCs: Dateien mit aelterem Datum, ein paar Fotos, zuletzt geoeffnet
$z = New-Object Random
$dok = [Environment]::GetFolderPath('MyDocuments'); $bil = [Environment]::GetFolderPath('MyPictures'); $lad = "$env:USERPROFILE\Downloads"
$alt = { param($p) $t = (Get-Date).AddDays(-$z.Next(20, 700)).AddMinutes(-$z.Next(0, 1440)); foreach ($a in 'CreationTime', 'LastWriteTime', 'LastAccessTime') { (Get-Item $p).$a = $t } }
$texte = [ordered]@{
    "$dok\Einkaufsliste.txt" = "Milch`r`nBrot`r`nEier`r`nKaffee`r`nNudeln`r`nTomaten`r`nKaese"
    "$dok\Notizen.txt" = "Zahnarzt Dienstag 15:30`r`nAuto: Reifenwechsel im Oktober`r`nGeburtstag Oma - Geschenk besorgen`r`nWLAN-Router neu starten, wenn es hakt"
    "$dok\Rezept Lasagne.txt" = "500 g Hackfleisch`r`n1 Dose Tomaten`r`n12 Lasagneplatten`r`n200 g Kaese`r`nBechamel: Butter, Mehl, Milch`r`n180 Grad, 45 Minuten"
    "$dok\Haushaltsbuch 2025.csv" = "Monat;Miete;Strom;Lebensmittel;Auto`r`nJanuar;780;65;410;120`r`nFebruar;780;65;385;95`r`nMaerz;780;65;402;210"
    "$dok\Bewerbung Anschreiben.rtf" = '{\rtf1\ansi\deff0 {\fonttbl {\f0 Calibri;}}\f0\fs22 Sehr geehrte Damen und Herren,\par\par mit grossem Interesse habe ich Ihre Stellenanzeige gelesen.\par}'
}
foreach ($k in $texte.Keys) { Set-Content -Path $k -Value $texte[$k] -Encoding UTF8; & $alt $k }
$pdf = "%PDF-1.4`n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj 2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj 3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]>>endobj`ntrailer<</Root 1 0 R>>`n%%EOF"
foreach ($n in "$dok\Kontoauszug_2025-11.pdf", "$dok\Mietvertrag.pdf", "$lad\Rechnung_48213.pdf", "$lad\Bedienungsanleitung_Waschmaschine.pdf") { Set-Content -Path $n -Value $pdf -Encoding ASCII; & $alt $n }
try {
    Add-Type -AssemblyName System.Drawing
    for ($k = 0; $k -lt 12; $k++) {
        $b = New-Object Drawing.Bitmap 640, 480
        $g = [Drawing.Graphics]::FromImage($b)
        $g.FillRectangle((New-Object Drawing.Drawing2D.LinearGradientBrush((New-Object Drawing.Rectangle 0, 0, 640, 480),
            [Drawing.Color]::FromArgb($z.Next(256), $z.Next(256), $z.Next(256)), [Drawing.Color]::FromArgb($z.Next(256), $z.Next(256), $z.Next(256)), [single]$z.Next(360))), 0, 0, 640, 480)
        for ($e = 0; $e -lt 25; $e++) { $g.FillEllipse((New-Object Drawing.SolidBrush ([Drawing.Color]::FromArgb(90, $z.Next(256), $z.Next(256), $z.Next(256)))), $z.Next(600), $z.Next(440), $z.Next(20, 200), $z.Next(20, 200)) }
        $p = "$bil\IMG_2025{0:D2}{1:D2}_{2:D2}{3:D2}{4:D2}.jpg" -f $z.Next(1, 13), $z.Next(1, 29), $z.Next(8, 22), $z.Next(60), $z.Next(60)
        $b.Save($p, [Drawing.Imaging.ImageFormat]::Jpeg); $g.Dispose(); $b.Dispose(); & $alt $p
    }
} catch { }
$sh = New-Object -ComObject WScript.Shell
foreach ($f in @(Get-ChildItem $dok -File) + @(Get-ChildItem $bil -File | Select-Object -First 4) + @(Get-ChildItem $lad -File)) {
    try { $l = $sh.CreateShortcut("$env:APPDATA\Microsoft\Windows\Recent\$($f.Name).lnk"); $l.TargetPath = $f.FullName; $l.Save() } catch { }
}
# Der Agent: bei jeder Anmeldung, mit vollen Rechten (Process Monitor braucht seinen Treiber, Sysmon-Protokoll leeren)
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$o\wartung.ps1`""
$t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$e = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Wartung' -Action $a -Trigger $t -Settings $e -RunLevel Highest -User $env:USERNAME -Force | Out-Null
Stop-Transcript | Out-Null
Start-ScheduledTask -TaskName 'Wartung'
'''
ANALYSE_AGENT = r'''# Glappa-Analyse: der Agent in der Windows-Analyse-VM (tools/vmturbo.py, Turbo.analyse_lauf). Er laeuft bei der Anmeldung mit
# vollen Rechten (Aufgabe "Wartung") und spricht ueber das Netz mit dem Hilfsprogramm: 10.0.2.5:8080 gibt es nur in QEMUs Netz
# der VM (guestfwd), es kommt beim Hilfsprogramm an. Zeilenweise:
#   herein: PING | ZEIT <unix> | TRENNEN (zumachen, nach 4 s wieder verbinden: gleich nimmt QEMU den sauberen Stand auf)
#           PROBE <name> <sekunden> [<Einstellungen: JSON in Base64>], dann die Datei in Base64-Zeilen, dann ENDE
#             Einstellungen: ort (downloads, temp, desktop, appdata, benutzer, dokumente, windows, c), befehl (Argumente), rechte (admin,
#             benutzer), uac (ja: sagt von selbst Ja, nein: fragt), region (de-DE, en-US ...), klick (ja: klickt sich durch
#             Assistenten), ca (Zertifikat des Routers, der HTTPS mitliest)
#           LINK <sekunden> <Einstellungen>: statt einer Datei eine Adresse im Browser der VM (link, browser: chrome, edge, firefox)
#           waehrend es laeuft: STOPP (gleich auswerten) | MEHR <sekunden> (laenger laufen lassen)
#           AGENT, dann eine neue Fassung dieses Skripts in Base64-Zeilen, dann ENDE: er ersetzt sich und startet neu
#           ABLAGE, dann Text in Base64-Zeilen, dann ENDE: in die Zwischenablage von Windows (vom PC eingefuegt)
#           DATEI <name>, dann die Datei in Base64-Zeilen, dann ENDE: nach Downloads (vom PC hineingezogen)
#           SOFT: was installiert ist (Programme, Updates, Werkzeuge). Antwort: SOFT <JSON in Base64>
#   hinaus: BEREIT <fassung> <laufzeit s> <zustand> | PONG <fassung> <laufzeit s> <zustand> | ERHALTEN | DA <name> | FEHLER <text>
#             zustand: bereit, oder richtet:<was> (Ausstatten laeuft noch: Programme, Einstellungen; dann kein sauberer Stand)
#           LIVE <JSON>: was gerade passiert (wie any.run: neue Prozesse, ihre Dateien, Registry, Netz, DNS, Eingriffe; Zaehler
#             je Prozess; wie lange es noch laeuft) | AUSWERTEN (die Zeit ist um, der Bericht entsteht)
#           BERICHT, dann der Bericht (JSON) in Base64-Zeilen, dann ENDE
#           KOPIERT <Text in Base64>: in Windows wurde etwas kopiert (fuer die Zwischenablage des PCs), nur ausserhalb eines Laufs
# Waehrend das Programm laeuft, meldet er live, was passiert (Sysmon, jede Sekunde). Danach schickt er den Bericht. Reisst die
# Verbindung ab, verbindet er sich wieder. Process Monitor laeuft auf einem eigenen Desktop, dessen Fenster das
# Programm nicht findet. Der Bericht: alles, was das Programm und die Prozesse, die es gestartet hat, getan haben, aus Sysmon
# (Prozesse, Dateien, Registry, Verbindungen, DNS, Eingriffe in andere Prozesse) und Process Monitor (jeder Aufruf ans System),
# dazu, wonach es gesucht hat (funde: Spuren einer VM, Analysewerkzeuge, Browserdaten, Geldboersen ...), was es abgelegt hat
# (mit Hash) und was Defender gemeldet hat.
# Mit -Ausstatten richtet dasselbe Skript die VM einmal aus (Ausstatten, eigener Prozess im Hintergrund, der Agent laeuft weiter).
param([switch]$Ausstatten)
$ErrorActionPreference = 'Continue'
$Fassung = 30
$Ausstattung = 3                           # hoeher: schon ausgestattete VMs holen es nach (fehlende Programme, alle Einstellungen)
$Ordner = "$env:ProgramData\Wartung"
$Proben = "$env:USERPROFILE\Downloads"
New-Item -ItemType Directory -Force -Path $Proben | Out-Null

Add-Type -ReferencedAssemblies System.Core -TypeDefinition @"
using System; using System.Text; using System.Runtime.InteropServices; using System.Collections; using System.Collections.Generic;
// Die Maus: wer auf der Seite zusieht, sieht nur seinen eigenen Mauszeiger ueber dem Bild (wie bei any.run). Ohne Grafiktreiber
// zeichnet Windows seinen Zeiger ins Bild, er hinkte dem eigenen hinterher. Darum sind die Zeiger von Windows hier durchsichtig, und
// welche Form er gerade haette (Hand, Textmarke, Sanduhr ...), geht als ZEIGER an das Hilfsprogramm: die Seite gibt sie dem eigenen.
// Hat ein Programm einen selbst gemalten Zeiger, bleibt der sichtbar (eigen), und die Seite nimmt ihren solange weg
public static class WartungZeiger {
    public static volatile WartungLeitung L;
    [StructLayout(LayoutKind.Sequential)] struct CURSORINFO { public int cbSize, flags; public IntPtr hCursor; public int x, y; }
    [StructLayout(LayoutKind.Sequential)] struct ICONINFO { public bool fIcon; public int xHotspot, yHotspot; public IntPtr hbmMask, hbmColor; }
    [DllImport("user32.dll")] static extern bool GetCursorInfo(ref CURSORINFO ci);
    [DllImport("user32.dll")] static extern IntPtr LoadCursor(IntPtr inst, IntPtr id);
    [DllImport("user32.dll")] static extern IntPtr CreateCursor(IntPtr inst, int x, int y, int b, int h, byte[] und, byte[] oder);
    [DllImport("user32.dll")] static extern bool SetSystemCursor(IntPtr h, uint id);
    [DllImport("user32.dll")] static extern bool GetIconInfo(IntPtr h, out ICONINFO i);
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int n);
    [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
    static readonly int[] Id = { 32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650, 32651 };
    static readonly string[] Css = { "default", "text", "wait", "crosshair", "default", "nwse-resize", "nesw-resize", "ew-resize", "ns-resize", "move", "not-allowed", "pointer", "progress", "help" };
    // Unser durchsichtiger Zeiger, erkennbar an seinem Bezugspunkt (13, 11): laedt Windows seine neu (anderes Design), merkt man es daran
    static bool Durchsichtig() {
        ICONINFO i;
        if (!GetIconInfo(LoadCursor(IntPtr.Zero, (IntPtr)Id[0]), out i)) return false;
        if (i.hbmMask != IntPtr.Zero) DeleteObject(i.hbmMask);
        if (i.hbmColor != IntPtr.Zero) DeleteObject(i.hbmColor);
        return i.xHotspot == 13 && i.yHotspot == 11;
    }
    static void Verstecken() {
        byte[] und = new byte[128], oder = new byte[128];
        for (int k = 0; k < 128; k++) und[k] = 0xFF;
        foreach (int id in Id) { IntPtr h = CreateCursor(IntPtr.Zero, 13, 11, 32, 32, und, oder); if (h != IntPtr.Zero) SetSystemCursor(h, (uint)id); }
    }
    static string Form() {
        CURSORINFO c = new CURSORINFO(); c.cbSize = Marshal.SizeOf(typeof(CURSORINFO));
        if (!GetCursorInfo(ref c) || c.flags != 1) return "default";      // ausgeblendet (beim Tippen): der eigene bleibt trotzdem da
        for (int k = 0; k < Id.Length; k++) if (LoadCursor(IntPtr.Zero, (IntPtr)Id[k]) == c.hCursor) return Css[k];
        return "eigen";
    }
    // Von selbst geklickt (WartungKlick): wohin, in Punkten des Bildschirms, damit die Seite dort ihren Kreis zeigt
    public static void Klick(int x, int y) {
        var l = L;
        if (l != null) try { l.Schreib("KLICK " + x + " " + y + " " + GetSystemMetrics(0) + " " + GetSystemMetrics(1)); } catch { }
    }
    public static void An() { var t = new System.Threading.Thread(Lauf); t.IsBackground = true; t.Start(); }
    static void Lauf() {
        string zuletzt = null; WartungLeitung wem = null; int seit = 0;
        for (int n = 0; ; n++) {
            try {
                if (n % 40 == 0 && !Durchsichtig()) Verstecken();
                string f = Form(); var l = L;
                // auch ohne Aenderung alle 2 s: verbindet sich das Hilfsprogramm neu, weiss der Agent das nicht
                if (l != null && (f != zuletzt || l != wem || ++seit > 65)) { l.Schreib("ZEIGER " + f); zuletzt = f; wem = l; seit = 0; }
            } catch { }
            System.Threading.Thread.Sleep(30);
        }
    }
}
public static class WartungHilfe {
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr LoadKeyboardLayout(string id, uint art);
    [DllImport("user32.dll", SetLastError = true)] static extern bool SystemParametersInfo(uint was, uint a, ref IntPtr b, uint c);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    // Die Tastatur fuer alles, was ab jetzt startet, und fuer die offenen Fenster (Region)
    public static bool Tastatur(string id) {
        IntPtr h = LoadKeyboardLayout(id, 1);
        if (h == IntPtr.Zero) return false;
        bool ok = SystemParametersInfo(0x5A, 0, ref h, 2);
        PostMessage((IntPtr)0xffff, 0x50, IntPtr.Zero, h);
        return ok;
    }
    [DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern IntPtr CreateDesktop(string name, IntPtr dev, IntPtr devmode, uint flags, uint access, IntPtr sa);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct STARTUPINFO { public int cb; public string lpReserved; public string lpDesktop; public string lpTitle;
        public int dwX, dwY, dwXSize, dwYSize, dwXCountChars, dwYCountChars, dwFillAttribute, dwFlags; public short wShowWindow, cbReserved2;
        public IntPtr lpReserved2, hStdInput, hStdOutput, hStdError; }
    [StructLayout(LayoutKind.Sequential)]
    struct PROCESS_INFORMATION { public IntPtr hProcess, hThread; public int dwProcessId, dwThreadId; }
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CreateProcess(string app, StringBuilder cmd, IntPtr pa, IntPtr ta, bool inherit, uint flags, IntPtr env, string dir, ref STARTUPINFO si, out PROCESS_INFORMATION pi);
    [DllImport("kernel32.dll")] static extern uint WaitForSingleObject(IntPtr h, uint ms);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
    [DllImport("kernel32.dll")] public static extern ulong GetTickCount64();
    static IntPtr tisch = IntPtr.Zero;
    // Startet ein Programm auf dem Desktop "Wartung": seine Fenster sieht und findet keiner auf dem gewoehnlichen Desktop
    public static int Verborgen(string exe, string args, uint warten) {
        if (tisch == IntPtr.Zero) tisch = CreateDesktop("Wartung", IntPtr.Zero, IntPtr.Zero, 0, 0x10000000, IntPtr.Zero);
        STARTUPINFO si = new STARTUPINFO(); si.cb = Marshal.SizeOf(typeof(STARTUPINFO)); si.lpDesktop = "WinSta0\\Wartung";
        PROCESS_INFORMATION pi;
        if (!CreateProcess(null, new StringBuilder("\"" + exe + "\" " + args), IntPtr.Zero, IntPtr.Zero, false, 0, IntPtr.Zero, null, ref si, out pi)) return -Marshal.GetLastWin32Error();
        if (warten > 0) WaitForSingleObject(pi.hProcess, warten);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        return pi.dwProcessId;
    }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct DEVMODE { [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName; public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra;
        public int dmFields, dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput; public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName; public short dmLogPixels;
        public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency, dmICMMethod, dmICMIntent, dmMediaType, dmDitherType, dmReserved1, dmReserved2, dmPanningWidth, dmPanningHeight; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool EnumDisplaySettings(string dev, int mode, ref DEVMODE dm);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int ChangeDisplaySettings(ref DEVMODE dm, int flags);
    // Ein PC hat einen grossen Bildschirm: 1024 x 768 (wie es Windows ohne Grafiktreiber nimmt) faellt auf
    public static string Bildschirm(int b, int h) {
        DEVMODE dm = new DEVMODE(); dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
        if (!EnumDisplaySettings(null, -1, ref dm)) return "?";
        if (dm.dmPelsWidth == b && dm.dmPelsHeight == h) return b + "x" + h;
        dm.dmPelsWidth = b; dm.dmPelsHeight = h; dm.dmFields = 0x80000 | 0x100000;
        return ChangeDisplaySettings(ref dm, 1) == 0 ? b + "x" + h : dm.dmPelsWidth + "x" + dm.dmPelsHeight + "?";
    }
    public static string Aktuell() {
        DEVMODE dm = new DEVMODE(); dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
        return EnumDisplaySettings(null, -1, ref dm) ? dm.dmPelsWidth + "x" + dm.dmPelsHeight : "?";
    }
    // Fuers Fenster auf der Seite (BILD): die groesste Aufloesung, die Windows ohne Grafiktreiber anbietet und die in b x h passt.
    // Nie kleiner als 1280 x 720: kleine Bildschirme sehen nach Sandbox aus. Passt keine, die kleinste ab 1280 x 720
    public static string Passend(int b, int h) {
        DEVMODE dm = new DEVMODE(); dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
        int bw = 0, bh = 0, kw = 0, kh = 0;
        for (int i = 0; EnumDisplaySettings(null, i, ref dm); i++) {
            if (dm.dmBitsPerPel != 32 || dm.dmPelsWidth < 1280 || dm.dmPelsHeight < 720) continue;
            if (dm.dmPelsWidth <= b && dm.dmPelsHeight <= h && dm.dmPelsWidth * dm.dmPelsHeight > bw * bh) { bw = dm.dmPelsWidth; bh = dm.dmPelsHeight; }
            if (kw == 0 || dm.dmPelsWidth * dm.dmPelsHeight < kw * kh) { kw = dm.dmPelsWidth; kh = dm.dmPelsHeight; }
        }
        if (bw == 0) { bw = kw; bh = kh; }
        return bw == 0 ? "?" : Bildschirm(bw, bh);
    }
    // Wie ausgelastet Windows selbst ist (fuer die Live-Ansicht): CPU seit dem letzten Aufruf und belegter Arbeitsspeicher, in Prozent.
    // Von aussen (QEMU) sah man nur, wie viel Speicher die VM je beruehrt hat: nach ein paar Minuten immer 100 %
    [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out long idle, out long kern, out long benutzer);
    [StructLayout(LayoutKind.Sequential)] class SPEICHER { public uint dwLength = 64; public uint dwMemoryLoad; public ulong a, b, c, d, e, f, g; }
    [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx([In, Out] SPEICHER m);
    static long li, lk, lu;
    // Ohne Grafiktreiber zeichnet Windows alles mit der CPU: Animationen, Schatten und Transparenz aus, dann reagiert es flott. Gilt
    // gleich (SystemParametersInfo), nicht erst nach der naechsten Anmeldung
    [StructLayout(LayoutKind.Sequential)] struct ANIMATIONINFO { public uint cbSize; public int iMinAnimate; }
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint a, uint u, ref ANIMATIONINFO p, uint f);
    [DllImport("user32.dll")] static extern bool SystemParametersInfo(uint a, uint u, IntPtr p, uint f);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SendMessageTimeout(IntPtr h, uint m, IntPtr w, string l, uint f, uint t, out IntPtr r);
    public static void Fluessig() {
        ANIMATIONINFO ai = new ANIMATIONINFO(); ai.cbSize = 8; ai.iMinAnimate = 0;
        SystemParametersInfo(0x0049, 8, ref ai, 3);
        foreach (uint a in new uint[] { 0x1043, 0x1003, 0x1005, 0x1007, 0x1013, 0x1015, 0x1017, 0x101B, 0x1025 }) SystemParametersInfo(a, 0, IntPtr.Zero, 3);
        IntPtr r; SendMessageTimeout((IntPtr)0xffff, 0x1A, IntPtr.Zero, "ImmersiveColorSet", 2, 3000, out r);
    }
    public static int[] Last() {
        long i, k, u; GetSystemTimes(out i, out k, out u);
        long di = i - li, dk = k - lk, du = u - lu; li = i; lk = k; lu = u;
        int cpu = dk + du > 0 ? (int)Math.Round(100.0 * (dk + du - di) / (dk + du)) : 0;
        SPEICHER m = new SPEICHER(); GlobalMemoryStatusEx(m);
        return new int[] { Math.Max(0, Math.Min(100, cpu)), (int)m.dwMemoryLoad };
    }
}
// Sysmon lesen, schnell: EventLogReader mit den Feldern, die gebraucht werden. Get-WinEvent mit ToXml je Ereignis schaffte bei einem
// Installer nicht einmal ein Zehntel (66000 Registry-Ereignisse in 70 s: die Live-Ansicht hing Minuten hinterher, der Bericht auch)
public static class WartungSy {
    public static string Log = "Microsoft-Windows-Sysmon/Operational";
    static readonly string[] Namen = { "ProcessGuid", "ProcessId", "Image", "CommandLine", "IntegrityLevel", "User", "Hashes", "Company", "Description", "FileVersion",
        "ParentProcessGuid", "ParentProcessId", "ParentImage", "SourceProcessGuid", "SourceImage", "TargetImage", "GrantedAccess", "StartFunction",
        "TargetFilename", "EventType", "TargetObject", "Details", "NewName", "DestinationIp", "DestinationHostname", "DestinationPort", "Protocol",
        "QueryName", "QueryResults", "QueryStatus", "PipeName", "Name", "Destination", "Query" };
    static System.Diagnostics.Eventing.Reader.EventLogPropertySelector sel;
    static System.Diagnostics.Eventing.Reader.EventLogPropertySelector Sel {
        get {
            if (sel == null) { var l = new string[Namen.Length]; for (int k = 0; k < Namen.Length; k++) l[k] = "Event/EventData/Data[@Name='" + Namen[k] + "']"; sel = new System.Diagnostics.Eventing.Reader.EventLogPropertySelector(l); }
            return sel;
        }
    }
    static string Text(string name, object o) {
        if (o == null) return null;
        if (o is Guid) return "{" + ((Guid)o).ToString().ToUpperInvariant() + "}";     // wie in der XML-Form von Sysmon
        if (name == "GrantedAccess" && (o is uint || o is int)) return "0x" + Convert.ToUInt32(o).ToString("x");
        if (o is DateTime) return ((DateTime)o).ToUniversalTime().ToString("o");
        return Convert.ToString(o, System.Globalization.CultureInfo.InvariantCulture);
    }
    // Ein Ereignis als Tabelle: id, rid, zeit und die Felder, die es hat (Namen wie bei Sysmon)
    public static Hashtable Felder(System.Diagnostics.Eventing.Reader.EventRecord e) {
        var h = new Hashtable(StringComparer.OrdinalIgnoreCase);
        h["id"] = e.Id; h["rid"] = e.RecordId.HasValue ? e.RecordId.Value : 0;
        h["zeit"] = e.TimeCreated.HasValue ? e.TimeCreated.Value.ToUniversalTime().ToString("o") : "";
        var r = e as System.Diagnostics.Eventing.Reader.EventLogRecord;
        if (r != null) {
            var v = r.GetPropertyValues(Sel);
            for (int k = 0; k < Namen.Length && k < v.Count; k++) { string t = Text(Namen[k], v[k]); if (t != null && t != "-") h[Namen[k]] = t; }     // "-": so schreibt Sysmon "nichts"
        }
        return h;
    }
    public static string S(Hashtable f, string k) { string s = f[k] as string; return string.IsNullOrEmpty(s) ? null : s; }
    // Fuer den Bericht: alle Ereignisse seit dem Leeren, gezaehlt je Art. Behalten wird, was der Bericht braucht: Prozesse (1, 5), Netz und
    // DNS aller (3, 22: wer welche Verbindung hatte), WMI (19-21) und alles von neuen Prozessen (die des Programms sind darunter)
    public static Hashtable Alle() {
        var behalten = new ArrayList(); var arten = new System.Collections.Specialized.OrderedDictionary(); int n = 0;
        var neu = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
        var q = new System.Diagnostics.Eventing.Reader.EventLogQuery(Log, System.Diagnostics.Eventing.Reader.PathType.LogName, "*");
        using (var r = new System.Diagnostics.Eventing.Reader.EventLogReader(q)) {
            r.BatchSize = 512;
            for (;;) {
                var e = r.ReadEvent();
                if (e == null) break;
                using (e) {
                    n++; int id = e.Id; string k = id.ToString();
                    arten[k] = (arten.Contains(k) ? (int)arten[k] : 0) + 1;
                    var f = Felder(e);
                    string g = S(f, "ProcessGuid"), sg = S(f, "SourceProcessGuid");
                    if (id == 1 && g != null) neu[g] = true;
                    if (id == 1 || id == 5 || id == 3 || id == 22 || (id >= 19 && id <= 21) || (g != null && neu.ContainsKey(g)) || (sg != null && neu.ContainsKey(sg))) behalten.Add(f);
                }
            }
        }
        var h = new Hashtable(); h["ereignisse"] = behalten; h["arten"] = arten; h["zahl"] = n;
        return h;
    }
}
// Die Live-Ansicht: ein eigener Faden liest Sysmon nach, sobald etwas dazukommt (Lesezeichen statt alles von vorn), und legt die
// LIVE-Zeilen (JSON) bereit; der Agent holt sie ab (Holen) und schickt sie. Was dazugehoert, wie frueher in PowerShell: neue Prozesse,
// die des Programms (eigen: es selbst und alles, was es startet), ihre Dateien, Registry, Netz, DNS, Eingriffe; Zaehler je Prozess;
// das Netz der anderen Prozesse nur mit PID und Name (fuer die Spalten der Seite)
public class WartungLive {
    readonly string probe, ordner; volatile int startpid; volatile bool aus;
    readonly System.Collections.Concurrent.ConcurrentQueue<string> raus = new System.Collections.Concurrent.ConcurrentQueue<string>();
    readonly Dictionary<string, bool> neu = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase), eigen = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string, int[]> zahl = new Dictionary<string, int[]>(StringComparer.OrdinalIgnoreCase);
    readonly HashSet<string> geaendert = new HashSet<string>(StringComparer.OrdinalIgnoreCase), wer = new HashSet<string>();
    int gesendet; long zuletzt = -1; System.Diagnostics.Eventing.Reader.EventBookmark marke;
    // fuer den Bericht: was er braucht (wie WartungSy.Alle), gesammelt waehrend es laeuft. Bei langen Laeufen ueberschreibt Sysmon sein
    // Protokoll (1 GB), am Ende waere der Anfang weg
    readonly ArrayList behalten = new ArrayList(); readonly System.Collections.Specialized.OrderedDictionary arten = new System.Collections.Specialized.OrderedDictionary();
    readonly Dictionary<string, bool> alleneu = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase); int alle;
    readonly Dictionary<string, string> vonpid = new Dictionary<string, string>();     // Prozessnummer -> Kennung (ProcessGuid) aus seinem Start
    public Hashtable Daten() { var h = new Hashtable(); h["ereignisse"] = behalten; h["arten"] = arten; h["zahl"] = alle; return h; }
    readonly System.Threading.Thread faden;
    public int Gelesen, Fehler; public volatile bool Da;      // Da: das Programm laeuft (oder lief)
    public WartungLive(string probe, string ordner) {
        this.probe = probe; this.ordner = ordner;
        faden = new System.Threading.Thread(Lauf); faden.IsBackground = true; faden.Start();
    }
    // Die PID, die Start-Process zurueckgab: auch sie ist das Programm (falls die Befehlszeile es nicht nennt)
    public void Pid(int p) { startpid = p; }
    public string[] Holen() { var l = new List<string>(); string s; while (raus.TryDequeue(out s)) l.Add(s); return l.ToArray(); }
    // Schluss: noch einmal alles nachlesen, dann hoert der Faden auf
    public void Aus() { aus = true; faden.Join(15000); }
    void Lauf() {
        for (;;) {
            bool letzte = aus;
            try { Runde(); } catch { Fehler++; System.Threading.Thread.Sleep(500); }
            if (letzte) return;
            System.Threading.Thread.Sleep(150);
        }
    }
    void Runde() {
        var q = new System.Diagnostics.Eventing.Reader.EventLogQuery(WartungSy.Log, System.Diagnostics.Eventing.Reader.PathType.LogName, "*");
        using (var r = marke == null ? new System.Diagnostics.Eventing.Reader.EventLogReader(q) : new System.Diagnostics.Eventing.Reader.EventLogReader(q, marke)) {
            r.BatchSize = 512;
            for (;;) {
                var e = r.ReadEvent();
                if (e == null) break;
                using (e) {
                    long rid = e.RecordId.HasValue ? e.RecordId.Value : 0;
                    if (rid <= zuletzt) continue;
                    zuletzt = rid; marke = e.Bookmark; Gelesen++;
                    Eins(e);
                }
            }
        }
        if (geaendert.Count > 0) {
            var sb = new StringBuilder("{\"t\":\"z\",\"n\":[");
            bool erst = true;
            foreach (string g in geaendert) { int[] z = zahl[g]; sb.Append(erst ? "" : ",").Append("[").Append(J(g)).Append(",").Append(z[0]).Append(",").Append(z[1]).Append(",").Append(z[2]).Append("]"); erst = false; }
            raus.Enqueue(sb.Append("]}").ToString());
            geaendert.Clear();
        }
    }
    readonly HashSet<string> bau = new HashSet<string>(StringComparer.OrdinalIgnoreCase); readonly string ich = System.Diagnostics.Process.GetCurrentProcess().Id.ToString();
    bool Eigenes(Hashtable f) {
        string bild = WartungSy.S(f, "Image") ?? "", befehl = WartungSy.S(f, "CommandLine") ?? "", g = WartungSy.S(f, "ProcessGuid"), pg = WartungSy.S(f, "ParentProcessGuid");
        // der Uebersetzer, den PowerShell fuer den C#-Teil dieses Agents startet, und was der startet
        if (g != null && ((pg != null && bau.Contains(pg)) || (bild.EndsWith("\\csc.exe", StringComparison.OrdinalIgnoreCase) && WartungSy.S(f, "ParentProcessId") == ich))) bau.Add(g);
        return (g != null && bau.Contains(g)) || bild.StartsWith(ordner + "\\", StringComparison.OrdinalIgnoreCase) ||
            (bild.EndsWith("\\wevtutil.exe", StringComparison.OrdinalIgnoreCase) && befehl.IndexOf("Sysmon", StringComparison.OrdinalIgnoreCase) >= 0);
    }
    // Ist ein neuer Prozess das Programm? Es selbst, oder er oeffnet es (rundll32, msiexec, ein Programm fuer Dokumente)
    bool Wurzel(Hashtable f) {
        string bild = WartungSy.S(f, "Image") ?? "", befehl = WartungSy.S(f, "CommandLine") ?? "";
        int pid; int.TryParse(WartungSy.S(f, "ProcessId"), out pid);
        return string.Equals(bild, probe, StringComparison.OrdinalIgnoreCase) || befehl.IndexOf(probe, StringComparison.OrdinalIgnoreCase) >= 0 ||
            (probe.EndsWith(".msi", StringComparison.OrdinalIgnoreCase) && bild.EndsWith("\\msiexec.exe", StringComparison.OrdinalIgnoreCase)) || (startpid > 0 && pid == startpid);
    }
    void Eins(System.Diagnostics.Eventing.Reader.EventRecord e) {
        var f = WartungSy.Felder(e); int id = e.Id;
        string g = WartungSy.S(f, "ProcessGuid"), zeit = (string)f["zeit"];
        Func<string, string> F = feld => WartungSy.S(f, feld);
        // Netz und DNS tragen eine andere Kennung als der Start desselben Prozesses, sobald die Uhr gestellt wurde (nach jedem Aufwachen
        // aus dem sauberen Stand): dann zaehlte das Netz des Programms zu Windows. Darum hier ueber die Prozessnummer zuordnen
        string pnr = F("ProcessId"), rg;
        if (id == 1 && g != null && pnr != null) vonpid[pnr] = g;
        else if ((id == 3 || id == 22) && pnr != null && (g == null || !alleneu.ContainsKey(g)) && vonpid.TryGetValue(pnr, out rg)) f["ProcessGuid"] = g = rg;
        alle++; string ak = id.ToString(); arten[ak] = (arten.Contains(ak) ? (int)arten[ak] : 0) + 1;
        if (id == 1 && g != null) alleneu[g] = true;
        string sg0 = F("SourceProcessGuid");
        if (behalten.Count < 250000 && (id == 1 || id == 5 || id == 3 || id == 22 || (id >= 19 && id <= 21) || (g != null && alleneu.ContainsKey(g)) || (sg0 != null && alleneu.ContainsKey(sg0)))) behalten.Add(f);
        if (id == 1) {
            if (Eigenes(f)) return;                    // die Werkzeuge der Aufzeichnung selbst
            string pg = F("ParentProcessGuid");
            bool ist = Wurzel(f) || (pg != null && eigen.ContainsKey(pg));
            if (g != null) { neu[g] = true; if (ist) { eigen[g] = true; Da = true; } }
            raus.Enqueue(Obj("t", "p", "z", zeit, "pid", F("ProcessId"), "ppid", F("ParentProcessId"), "g", g, "pg", pg, "bild", F("Image"),
                "befehl", F("CommandLine"), "stufe", F("IntegrityLevel"), "eltern", F("ParentImage"), "eigen", ist,
                "benutzer", F("User"), "firma", F("Company"), "text", F("Description"), "version", F("FileVersion"), "hashes", F("Hashes")));
            return;
        }
        string quelle = F("SourceProcessGuid") ?? g;
        // Netz der anderen Prozesse (Windows selbst, Dienste): nur wer es war, fuer die Spalten PID und Prozess der Seite
        if ((id == 3 || id == 22) && !(quelle != null && eigen.ContainsKey(quelle)) && wer.Count < 1500 && !Eigenes(f)) {
            string s = id == 3 ? F("ProcessId") + " " + F("DestinationIp") + " " + F("DestinationPort") : F("ProcessId") + " " + F("QueryName");
            if (wer.Add(s))
                raus.Enqueue(id == 3 ? Obj("t", "w", "ziel", F("DestinationIp"), "port", F("DestinationPort"), "protokoll", F("Protocol"), "pid", F("ProcessId"), "bild", F("Image"), "z", zeit)
                                     : Obj("t", "w", "frage", F("QueryName"), "antwort", F("QueryResults"), "pid", F("ProcessId"), "bild", F("Image"), "z", zeit));
        }
        if (quelle == null || !neu.ContainsKey(quelle)) return;
        int k = (id == 2 || id == 11 || id == 15 || id == 23 || id == 26 || id == 29) ? 0 : (id >= 12 && id <= 14) ? 1 : (id == 3 || id == 22) ? 2 : -1;
        if (k >= 0) { int[] z; if (!zahl.TryGetValue(quelle, out z)) zahl[quelle] = z = new int[3]; z[k]++; geaendert.Add(quelle); }
        if (id == 5) { raus.Enqueue(Obj("t", "e", "g", g, "z", zeit)); return; }
        if (!eigen.ContainsKey(quelle) || gesendet > 4000) return;
        string bild = F("SourceImage") ?? F("Image"), x = null;
        if (k == 0) x = Obj("t", "d", "art", id == 2 ? "Zeitstempel geaendert" : id == 11 ? "angelegt" : id == 15 ? "Datenstrom" : id == 29 ? "Programm abgelegt" : "geloescht", "pfad", F("TargetFilename"), "g", quelle, "z", zeit, "bild", bild);
        else if (k == 1) x = Obj("t", "r", "art", F("EventType"), "schluessel", F("TargetObject"), "wert", F("Details"), "g", quelle, "z", zeit, "bild", bild);
        else if (id == 3) x = Obj("t", "n", "ziel", F("DestinationIp"), "name", F("DestinationHostname"), "port", F("DestinationPort"), "protokoll", F("Protocol"), "g", quelle, "z", zeit, "bild", bild);
        else if (id == 22) x = Obj("t", "q", "frage", F("QueryName"), "antwort", F("QueryResults"), "g", quelle, "z", zeit, "bild", bild);
        else if (id == 8 || id == 10 || id == 25) x = Obj("t", "x", "art", id == 8 ? "Thread in fremdem Prozess" : id == 10 ? "Zugriff auf Prozess" : "Prozess manipuliert", "von", bild, "ziel", F("TargetImage"), "g", quelle, "z", zeit, "bild", bild);
        if (x != null) { raus.Enqueue(x); gesendet++; }
    }
    // JSON von Hand (ohne zusaetzliche Bibliothek): Text, Wahr/Falsch, null
    public static string J(string s) {
        if (s == null) return "null";
        var sb = new StringBuilder("\"");
        foreach (char c in s) {
            if (c == '"') sb.Append("\\\""); else if (c == '\\') sb.Append("\\\\");
            else if (c < 0x20 || c == 0x2028 || c == 0x2029) sb.Append("\\u").Append(((int)c).ToString("x4"));
            else sb.Append(c);
        }
        return sb.Append('"').ToString();
    }
    static string Obj(params object[] kv) {
        var sb = new StringBuilder("{");
        for (int i = 0; i + 1 < kv.Length; i += 2) {
            if (i > 0) sb.Append(",");
            sb.Append(J((string)kv[i])).Append(":");
            object v = kv[i + 1];
            sb.Append(v is bool ? ((bool)v ? "true" : "false") : J(v as string));
        }
        return sb.Append("}").ToString();
    }
}
// Zeilen von der Verbindung zum Hilfsprogramm, mit Zeitgrenze: so kann der Agent zwischendurch anderes tun (Zwischenablage).
// Eigener Puffer statt StreamReader: dem geht bei einer Zeitueberschreitung eine halbe Zeile verloren
public class WartungLeitung {
    System.Net.Sockets.TcpClient tcp; System.Net.Sockets.NetworkStream s;
    byte[] puf = new byte[1 << 16]; int a = 0, e = 0;
    public WartungLeitung(System.Net.Sockets.TcpClient t) { tcp = t; s = t.GetStream(); }
    // Die naechste Zeile (ohne \r\n), null nach ms Millisekunden ohne (ms < 0: warten, bis eine kommt). IOException: getrennt
    public string Zeile(int ms) {
        DateTime ende = ms < 0 ? DateTime.MaxValue : DateTime.UtcNow.AddMilliseconds(ms);
        for (;;) {
            int i = Array.IndexOf(puf, (byte)10, a, e - a);
            if (i >= 0) { int n = i - a; if (n > 0 && puf[i - 1] == 13) n--; string z = Encoding.UTF8.GetString(puf, a, n); a = i + 1; return z; }
            if (a > 0) { Buffer.BlockCopy(puf, a, puf, 0, e - a); e -= a; a = 0; }
            if (e == puf.Length) Array.Resize(ref puf, puf.Length * 2);
            int warte = ms < 0 ? -1 : (int)Math.Max(0, Math.Min(600000, (ende - DateTime.UtcNow).TotalMilliseconds));
            if (!tcp.Client.Poll(warte < 0 ? -1 : warte * 1000, System.Net.Sockets.SelectMode.SelectRead)) return null;
            int r = s.Read(puf, e, puf.Length - e);
            if (r <= 0) throw new System.IO.IOException("getrennt");
            e += r;
        }
    }
    // Liegt schon etwas an (eine ganze Zeile im Puffer, oder Bytes auf der Leitung)?
    public bool Wartet { get { return Array.IndexOf(puf, (byte)10, a, e - a) >= 0 || tcp.Available > 0; } }
    // Zwei schreiben: der Agent selbst und der Faden mit dem Mauszeiger (WartungZeiger), jeder immer eine ganze Zeile
    public void Schreib(string t) { byte[] b = Encoding.UTF8.GetBytes(t + "\n"); lock (s) { s.Write(b, 0, b.Length); s.Flush(); } }
    // Eine Datei (Base64-Zeilen bis ENDE, jede fuer sich lesbar) gleich auf die Platte. Vorher sammelte PowerShell alles und reichte
    // die Bytes einzeln weiter: rund 54 MB Speicher je MB, ein Installer mit 200 MB kam nie an. null: liegt da, sonst, was schiefging
    // (gelesen wird trotzdem bis ENDE, sonst kaeme der Rest als Befehle an). IOException: getrennt
    public string Datei(string pfad) {
        string fehler = null; System.IO.FileStream f = null;
        try { f = new System.IO.FileStream(pfad, System.IO.FileMode.Create, System.IO.FileAccess.Write, System.IO.FileShare.Read, 1 << 20); }
        catch (Exception x) { fehler = x.Message; }
        try {
            for (string z = Zeile(-1); z != "ENDE"; z = Zeile(-1)) {
                if (fehler != null) continue;
                try { byte[] b = Convert.FromBase64String(z); f.Write(b, 0, b.Length); } catch (Exception x) { fehler = x.Message; }
            }
        } finally {
            if (f != null) try { f.Dispose(); } catch (Exception x) { if (fehler == null) fehler = x.Message; }
        }
        return fehler;
    }
    public void Zu() { try { tcp.Close(); } catch { } }
}
// Die Datei von Process Monitor (CSV, bei einem Browser Hunderttausende Zeilen) auswerten: nur die Zeilen der Prozesse des Programms
// (pids), gezaehlt je Aufruf, die ersten 3000, was nach den Mustern aussieht (funde), Verbindungen ("PC:49712 -> host:http"), wann
// es zuletzt etwas tat und wann es schrieb. In C#, weil Import-Csv dafuer Minuten braucht
public static class WartungPm {
    static string[] Csv(string z) {
        var l = new System.Collections.Generic.List<string>(); var sb = new StringBuilder(); bool q = false;
        for (int i = 0; i < z.Length; i++) {
            char c = z[i];
            if (q) { if (c == '"') { if (i + 1 < z.Length && z[i + 1] == '"') { sb.Append('"'); i++; } else q = false; } else sb.Append(c); }
            else if (c == '"') q = true;
            else if (c == ',') { l.Add(sb.ToString()); sb.Length = 0; }
            else sb.Append(c);
        }
        l.Add(sb.ToString());
        return l.ToArray();
    }
    static string Feld(string[] f, int[] idx, int k) { return idx[k] >= 0 && idx[k] < f.Length ? f[idx[k]] : ""; }
    public static System.Collections.Hashtable Auswerten(string pfad, int[] pids, string[] namen, string[] muster, double s0) {
        var drin = new System.Collections.Generic.Dictionary<int, bool>();
        foreach (int p in pids) drin[p] = true;
        var zaehl = new System.Collections.Hashtable(); var aufrufe = new System.Collections.ArrayList(); var funde = new System.Collections.ArrayList();
        var netz = new System.Collections.ArrayList(); var schreib = new System.Collections.ArrayList(); double zuletzt = 0;
        var gesehen = new System.Collections.Generic.Dictionary<string, bool>(); var netzda = new System.Collections.Generic.Dictionary<string, bool>();
        var opt = System.Text.RegularExpressions.RegexOptions.IgnoreCase | System.Text.RegularExpressions.RegexOptions.Compiled;
        var re = new System.Text.RegularExpressions.Regex[muster.Length];
        var teile = new string[muster.Length];
        for (int k = 0; k < muster.Length; k++) { re[k] = new System.Text.RegularExpressions.Regex(muster[k], opt); teile[k] = "(" + muster[k] + ")"; }
        var alle = new System.Text.RegularExpressions.Regex(string.Join("|", teile), opt);
        var zeitRe = new System.Text.RegularExpressions.Regex(@"(\d+):(\d\d):(\d\d)[.,](\d+)");
        var netzRe = new System.Text.RegularExpressions.Regex(@"-> (.+):([\w-]+)$");
        var schreibOps = new System.Collections.Generic.Dictionary<string, bool> { { "WriteFile", true }, { "SetRenameInformationFile", true }, { "SetDispositionInformationFile", true },
            { "RegSetValue", true }, { "RegCreateKey", true }, { "RegDeleteValue", true }, { "TCP Connect", true }, { "UDP Send", true }, { "TCP Send", true }, { "Process Create", true } };
        var dienste = new System.Collections.Generic.Dictionary<string, int> { { "http", 80 }, { "https", 443 }, { "domain", 53 }, { "ftp", 21 }, { "ssh", 22 }, { "telnet", 23 },
            { "smtp", 25 }, { "pop3", 110 }, { "imap", 143 }, { "ntp", 123 }, { "netbios-ns", 137 }, { "netbios-dgm", 138 }, { "netbios-ssn", 139 }, { "microsoft-ds", 445 },
            { "ldap", 389 }, { "ms-wbt-server", 3389 }, { "bootps", 67 }, { "llmnr", 5355 }, { "ssdp", 1900 } };
        string[] spalten = { "Time of Day", "Process Name", "PID", "Operation", "Path", "Result", "Detail" };
        int[] idx = null;
        foreach (string roh in System.IO.File.ReadLines(pfad)) {
            string[] f = Csv(roh);
            if (idx == null) {
                if (f.Length > 0) f[0] = f[0].TrimStart('\uFEFF');
                idx = new int[spalten.Length];
                for (int k = 0; k < spalten.Length; k++) idx[k] = Array.IndexOf(f, spalten[k]);
                continue;
            }
            int pid;
            if (!int.TryParse(Feld(f, idx, 2), out pid) || !drin.ContainsKey(pid)) continue;
            string zeit = Feld(f, idx, 0), name = Feld(f, idx, 1), op = Feld(f, idx, 3), pf = Feld(f, idx, 4), erg = Feld(f, idx, 5), mehr = Feld(f, idx, 6);
            if (op.Length == 0) continue;
            zaehl[op] = (zaehl.ContainsKey(op) ? (int)zaehl[op] : 0) + 1;
            object nach = null;
            var m = zeitRe.Match(zeit);
            if (m.Success) {
                double t = int.Parse(m.Groups[1].Value) * 3600 + int.Parse(m.Groups[2].Value) * 60 + int.Parse(m.Groups[3].Value)
                    + double.Parse("0." + m.Groups[4].Value, System.Globalization.CultureInfo.InvariantCulture) - s0;
                if (t < -3600) t += 86400;
                nach = t;
                if (op != "Process Exit" && op != "Thread Exit" && op != "CloseFile") zuletzt = Math.Max(zuletzt, t);
                if (schreibOps.ContainsKey(op)) schreib.Add(t);
            }
            if ((op == "TCP Connect" || op == "UDP Send" || op == "TCP Reconnect") && netz.Count < 300) {
                var n = netzRe.Match(pf);
                if (n.Success) {
                    string ziel = n.Groups[1].Value, ps = n.Groups[2].Value; int port;
                    if (!int.TryParse(ps, out port)) port = dienste.ContainsKey(ps) ? dienste[ps] : 0;
                    string schl = ziel + "|" + port + "|" + name;
                    if (!netzda.ContainsKey(schl)) {
                        netzda[schl] = true;
                        bool ip = System.Text.RegularExpressions.Regex.IsMatch(ziel, @"^[\d.]+$|:");
                        var v = new System.Collections.Specialized.OrderedDictionary();
                        v["zeit"] = zeit; v["protokoll"] = op.StartsWith("UDP") ? "udp" : "tcp"; v["ziel"] = ziel; v["name"] = ip ? "" : ziel;
                        v["port"] = port; v["prozess"] = name; v["quelle"] = "procmon";
                        netz.Add(v);
                    }
                }
            }
            if (aufrufe.Count < 3000) {
                var a = new System.Collections.Specialized.OrderedDictionary();
                a["zeit"] = zeit; a["prozess"] = name; a["pid"] = pid.ToString(); a["aufruf"] = op; a["pfad"] = pf; a["ergebnis"] = erg; a["mehr"] = mehr;
                aufrufe.Add(a);
            }
            if (pf.Length > 0 && funde.Count < 600 && alle.IsMatch(pf)) {
                for (int k = 0; k < re.Length; k++) {
                    if (!re[k].IsMatch(pf)) continue;
                    string schl = namen[k] + "|" + pf;
                    if (!gesehen.ContainsKey(schl)) {
                        gesehen[schl] = true;
                        var x = new System.Collections.Specialized.OrderedDictionary();
                        x["k"] = namen[k]; x["pfad"] = pf; x["aufruf"] = op; x["ergebnis"] = erg; x["prozess"] = name; x["nach"] = nach == null ? null : (object)Math.Round((double)nach, 1);
                        funde.Add(x);
                    }
                    break;
                }
            }
        }
        var r = new System.Collections.Hashtable();
        r["zaehlung"] = zaehl; r["aufrufe"] = aufrufe; r["funde"] = funde; r["netz"] = netz; r["zuletzt"] = zuletzt; r["schreib"] = schreib;
        return r;
    }
}
"@

$script:L = $null; $script:Offen = $null
function Laufzeit { [int]([WartungHilfe]::GetTickCount64() / 1000) }
function Anrufen {
    $t = New-Object Net.Sockets.TcpClient
    $t.NoDelay = $true
    $t.Connect('10.0.2.5', 8080)
    $script:L = [WartungLeitung]::new($t)
    [WartungZeiger]::L = $script:L
}
function Verbinden {
    while ($true) { try { Anrufen; return } catch { Start-Sleep -Seconds 2 } }
}
function Trennen {
    [WartungZeiger]::L = $null
    if ($script:L) { $script:L.Zu() }
    $script:L = $null
}
function Zeile([string]$t) { $script:L.Schreib($t) }
function Lies { $script:L.Zeile(-1) }
# Kleines (Text, der Agent selbst). Das Komma: sonst gibt PowerShell jedes Byte einzeln zurueck. Dateien: WartungLeitung.Datei
function Base64Lesen {
    $sb = New-Object Text.StringBuilder
    while (($l = Lies) -ne 'ENDE') { [void]$sb.Append($l) }
    , [Convert]::FromBase64String($sb.ToString())
}

# Wonach ein Programm sucht, an den Pfaden seiner Aufrufe (Process Monitor): Spuren einer VM oder Sandbox, Analysewerkzeuge,
# die Hersteller-Angaben, dazu, was Diebe suchen. Der Bericht (vm.js verhalten) macht daraus Worte
$Muster = [ordered]@{
    'vm.virtualbox' = 'vbox|virtualbox'
    'vm.vmware'     = 'vmware|vmtools|\\vmci|vmhgfs|vmmouse|vm3dmp|vmusbmouse|vmx_svga|vmrawdsk|vmmemctl'
    'vm.qemu'       = 'qemu|bochs|bxpc|seabios|virtio|vioscsi|viostor|vioser|netkvm|\\balloon|pvpanic|viorng|vioinput|viofs|viogpu|spice'
    'vm.hyperv'     = 'vmbus|vmicheartbeat|vmicvss|vmicshutdown|vmicexchange|hyper-v|vpcmap|vmsrvc|vmusrvc'
    'vm.xen'        = '\\xen|xenvbd|xenbus|prl_|parallels'
    'sandbox'       = 'sbiedll|sandboxie|cuckoo|joebox|api_log\.dll|dir_watch\.dll|pstorec\.dll|vmcheck\.dll|wpespy\.dll|cmdvrt|snxhk|avghook|wine_get_unix|\\wine\\'
    'werkzeug'      = 'wireshark|dumpcap|procmon|procexp|processhacker|ollydbg|x64dbg|x32dbg|idaq|ida64|windbg|immunity|fiddler|tcpview|autoruns|regmon|filemon|pestudio|apimonitor|httpdebugger|\\sysmon|regshot|resourcehacker|dnspy|ghidra|charles'
    'hardware'      = 'SystemBiosVersion|VideoBiosVersion|SystemManufacturer|SystemProductName|BaseBoardManufacturer|BaseBoardProduct|BIOSVendor|SystemFamily|HARDWARE\\DEVICEMAP\\Scsi|Services\\Disk\\Enum|HARDWARE\\ACPI\\(DSDT|FADT|RSDT)|Enum\\(IDE|SCSI)\\'
    'stehlen.browser' = '\\(Google\\Chrome|Microsoft\\Edge|BraveSoftware|Opera Software|Vivaldi|Yandex)\\.*\\(Login Data|Cookies|Web Data|Local State)$|\\Mozilla\\Firefox\\Profiles\\.*\\(logins\.json|key4\.db|cookies\.sqlite|formhistory\.sqlite)$'
    'stehlen.geld'  = 'wallet\.dat|\\Exodus\\|\\Electrum\\|\\Atomic\\|\\Ethereum\\keystore|nkbihfbeogaeaoehlefnkodbefgpgknn|\\Coinomi\\|\\Guarda\\|\\Jaxx'
    'stehlen.zugang' = '\\FileZilla\\(recentservers|sitemanager)\.xml|\\Thunderbird\\Profiles|\\Outlook\\Profiles|\\Microsoft\\Credentials|\\Microsoft\\Vault|\\Telegram Desktop\\tdata|\\discord\\Local Storage|\\Steam\\config|\.purple\\accounts'
    'info.rechner'  = 'ComputerName\\ActiveComputerName|Cryptography\\MachineGuid'
    'info.sprache'  = 'Control\\Nls\\(Language|Locale)|Keyboard Layout'
    'info.programme' = 'CurrentVersion\\Uninstall'
    'system.hosts'  = 'drivers\\etc\\hosts$'
}
# (ausgewertet wird in C#, WartungPm: die Muster gehen als Namen und Ausdruecke hinein)

function Senden([string]$t) { if ($script:L) { try { Zeile $t } catch { Trennen } } }
# Ein Prozess der Aufzeichnung selbst (Process Monitor, das Leeren des Sysmon-Protokolls): gehoert nicht in den Bericht
function Eigenes($f) { $f.Image -like "$Ordner\*" -or ($f.Image -like '*\wevtutil.exe' -and $f.CommandLine -like '*Sysmon*') -or
    ($f.Image -like '*\csc.exe' -and [string]$f.ParentProcessId -eq [string]$PID) -or ($f.Image -like '*\cvtres.exe' -and $f.CommandLine -like "*$env:TEMP\*" -and $f.ParentImage -like '*\csc.exe') }
function Json($x) { $x | ConvertTo-Json -Depth 4 -Compress }
# Gehoert ein neuer Prozess zum Programm? Er ist es selbst, oder er oeffnet es (rundll32, msiexec, ein Programm fuer Dokumente)
function Wurzel($f, [string]$probe) {
    $f.Image -eq $probe -or ($f.CommandLine -and $f.CommandLine.ToLower().Contains($probe.ToLower())) -or
        ($probe -like '*.msi' -and $f.Image -like '*\msiexec.exe')   # ein MSI-Paket laeuft im Dienst von Windows Installer (msiexec /V, -Embedding)
}

# Womit ein Dokument aufgeht, wenn es da ist (Ausstatten): PDF im Acrobat Reader (Edge waere sonst dran), Office-Dateien in
# LibreOffice, Archive in 7-Zip. Sonst entscheidet Windows (wie ein Doppelklick)
$Oeffner = [ordered]@{
    "$env:ProgramFiles\Adobe\Acrobat DC\Acrobat\Acrobat.exe" = '.pdf'
    "$env:ProgramFiles\LibreOffice\program\soffice.exe" = '.doc .docx .docm .dot .dotm .xls .xlsx .xlsm .xlsb .xlt .ppt .pptx .pptm .pps .ppsx .rtf .odt .ods .odp .csv'
    "$env:ProgramFiles\7-Zip\7zFM.exe" = '.7z .rar .tar .gz .tgz .bz2 .xz .cab .arj .lzh'
}
# Der Browser fuer eine Adresse (LINK): der gewaehlte, wenn er da ist, sonst Edge (immer da)
function Browser([string]$wahl) {
    $edge = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
    $pfad = switch ($wahl) { 'chrome' { "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" } 'firefox' { "$env:ProgramFiles\Mozilla Firefox\firefox.exe" } default { $edge } }
    if (Test-Path $pfad) { $pfad } else { $edge }
}

# Region, Uhr und Tastatur wie in einem anderen Land: Schadprogramme sehen dort nach und lassen manche Laender in Ruhe. Gilt fuer alles,
# was ab jetzt startet. Die Sprache der Fenster von Windows bleibt (dafuer braeuchte es ein Sprachpaket und eine neue Anmeldung).
# GeoId, Zeitzone, Tastatur
$Regionen = @{
    'de-DE' = 94, 'W. Europe Standard Time', '00000407'; 'de-AT' = 14, 'W. Europe Standard Time', '00000407'; 'de-CH' = 223, 'W. Europe Standard Time', '00000807'
    'en-US' = 244, 'Eastern Standard Time', '00000409'; 'en-GB' = 242, 'GMT Standard Time', '00000809'; 'fr-FR' = 84, 'Romance Standard Time', '0000040c'
    'es-ES' = 217, 'Romance Standard Time', '0000040a'; 'it-IT' = 118, 'W. Europe Standard Time', '00000410'; 'nl-NL' = 176, 'W. Europe Standard Time', '00020409'
    'pl-PL' = 191, 'Central European Standard Time', '00000415'; 'pt-BR' = 32, 'E. South America Standard Time', '00000416'; 'tr-TR' = 235, 'Turkey Standard Time', '0000041f'
    'uk-UA' = 241, 'FLE Standard Time', '00020422'; 'ru-RU' = 203, 'Russian Standard Time', '00000419'; 'ja-JP' = 122, 'Tokyo Standard Time', '00000411'
    'ko-KR' = 134, 'Korea Standard Time', '00000412'; 'zh-CN' = 45, 'China Standard Time', '00000804'; 'ar-SA' = 205, 'Arab Standard Time', '00000401'
    'hi-IN' = 113, 'India Standard Time', '00010439'
}
function Region([string]$k) {
    $x = $Regionen[$k]
    if (-not $x -or $k -eq (Get-Culture).Name) { return }
    try { Set-Culture $k; Set-WinHomeLocation -GeoId $x[0]; Set-TimeZone -Id $x[1]; [TimeZoneInfo]::ClearCachedData() } catch { }
    Reg 'HKCU:\Keyboard Layout\Preload' '1' $x[2] 'String'
    try { [void][WartungHilfe]::Tastatur($x[2]) } catch { }
}
# Das Zertifikat des Routers, der fuer diesen einen Lauf HTTPS mitliest: Windows, Chrome, Edge und Firefox glauben ihm dann
function Zertifikat([string]$b64) {
    $c = New-Object Security.Cryptography.X509Certificates.X509Certificate2 (, [Convert]::FromBase64String($b64))
    $s = New-Object Security.Cryptography.X509Certificates.X509Store 'Root', 'LocalMachine'
    $s.Open('ReadWrite'); $s.Add($c); $s.Close()
}
# Von selbst durch Assistenten klicken (wie "Automated Interactivity" bei any.run, hier nach festen Regeln): in jedem Fenster, das nach
# dem Start aufging, erst "Ich stimme zu" ankreuzen, dann den Knopf, der weiterfuehrt (Weiter, Installieren, Ja, OK ...). Nie: Abbrechen,
# Zurueck, Schliessen, nichts in Webseiten. Selbst gezeichnete Knoepfe, die Windows nicht als solche meldet, sieht es nicht.
# Der C#-Teil wird erst uebersetzt, wenn ihn ein Lauf braucht
$KlickCode = @"
using System; using System.Collections.Generic; using System.Diagnostics; using System.Runtime.InteropServices; using System.Text; using System.Text.RegularExpressions; using System.Threading;
using System.Windows.Automation;
public class WartungKlick {
    delegate bool Je(IntPtr h, IntPtr l);
    [DllImport("user32.dll")] static extern bool EnumWindows(Je f, IntPtr l);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr h);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr h, StringBuilder s, int n);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr h, uint m, IntPtr w, IntPtr l);
    static readonly Regex Zu = new Regex(@"\b(i (have read and )?(agree|accept)|accept the|agree to|akzeptier|stimme\b.*\bzu|einverstanden|zustimm)", RegexOptions.IgnoreCase);
    static readonly Regex Nicht = new Regex(@"\b(not|don.t|nicht|decline|ablehnen|keine)\b", RegexOptions.IgnoreCase);
    static readonly Regex[] Rang = {
        new Regex(@"^(i agree|i accept|agree|accept( all)?|zustimmen|annehmen|(alle )?akzeptieren|ich stimme zu|ich akzeptiere)\b", RegexOptions.IgnoreCase),
        new Regex(@"^(install( now)?|(jetzt )?installieren|extract|entpacken|unzip|update|aktualisieren|upgrade)\b", RegexOptions.IgnoreCase),
        new Regex(@"^(next|weiter|continue|fortfahren|fortsetzen|proceed)\b", RegexOptions.IgnoreCase),
        new Regex(@"^(enable (content|editing|macros)|(inhalt|bearbeitung|makros) aktivieren)", RegexOptions.IgnoreCase),
        new Regex(@"^(yes|ja|allow|zulassen|run( anyway)?|(trotzdem )?ausf\u00fchren|open|\u00f6ffnen|start|starten|launch|ok)$", RegexOptions.IgnoreCase),
        new Regex(@"^(finish|fertig( ?stellen)?|done)$", RegexOptions.IgnoreCase) };
    static readonly HashSet<string> Fremd = new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "explorer", "searchhost", "startmenuexperiencehost", "shellexperiencehost", "textinputhost",
        "applicationframehost", "systemsettings", "lockapp", "widgets", "chrome", "msedge", "firefox", "msedgewebview2", "pmlog", "powershell", "conhost", "dwm", "taskmgr", "securityhealthsystray" };
    readonly DateTime seit; readonly Dictionary<int, string> wer = new Dictionary<int, string>(); readonly Dictionary<string, int> schon = new Dictionary<string, int>();
    readonly Queue<string[]> neu = new Queue<string[]>(); volatile bool aus; readonly CacheRequest cr = new CacheRequest();
    public string Fehler = ""; public Action<int, int> Sag;      // Sag: wohin gleich geklickt wird (WartungZeiger.Klick)
    public WartungKlick(DateTime ab) {
        seit = ab;
        foreach (AutomationProperty p in new[] { AutomationElement.NameProperty, AutomationElement.IsEnabledProperty, AutomationElement.IsOffscreenProperty, AutomationElement.ControlTypeProperty,
            AutomationElement.AutomationIdProperty, AutomationElement.NativeWindowHandleProperty }) cr.Add(p);
        var t = new Thread(Lauf); t.IsBackground = true; t.SetApartmentState(ApartmentState.MTA); t.Start();
    }
    public void Aus() { aus = true; }
    public string[][] Holen() { lock (neu) { var l = neu.ToArray(); neu.Clear(); return l; } }
    void Lauf() {
        while (!aus) {
            try { Runde(); } catch (Exception e) { Fehler = e.Message; }
            for (int k = 0; k < 12 && !aus; k++) Thread.Sleep(100);
        }
    }
    string Wer(int pid) {
        string n;
        if (wer.TryGetValue(pid, out n)) return n;
        n = "";
        try { using (var p = Process.GetProcessById(pid)) if (p.StartTime >= seit && !Fremd.Contains(p.ProcessName)) n = p.ProcessName; } catch (Exception) { }
        return wer[pid] = n;
    }
    void Runde() {
        var l = new List<IntPtr>();
        EnumWindows(delegate(IntPtr h, IntPtr x) { if (IsWindowVisible(h)) l.Add(h); return true; }, IntPtr.Zero);
        foreach (IntPtr h in l) {
            if (aus) return;
            uint pid; GetWindowThreadProcessId(h, out pid);
            string prozess = Wer((int)pid);
            if (prozess.Length == 0) continue;
            var sb = new StringBuilder(300); GetWindowText(h, sb, 300);
            try { Fenster(h, (int)pid, prozess, sb.ToString()); } catch (Exception e) { Fehler = e.Message; }
        }
    }
    void Fenster(IntPtr h, int pid, string prozess, string titel) {
        AutomationElementCollection alle;
        using (cr.Activate()) alle = AutomationElement.FromHandle(h).FindAll(TreeScope.Descendants, new OrCondition(new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button),
            new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.CheckBox), new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.RadioButton)));
        var bild = new StringBuilder(titel); int n = 0;
        foreach (AutomationElement e in alle) if (n++ < 60) bild.Append('|').Append(e.Cached.Name).Append(e.Cached.IsEnabled ? '+' : '-');
        AutomationElement best = null; int rang = 99; string bname = "";
        n = 0;
        foreach (AutomationElement e in alle) {
            if (n++ > 200) break;
            if (!e.Cached.IsEnabled || e.Cached.IsOffscreen) continue;
            string name = (e.Cached.Name ?? "").Replace("&", "").Trim(' ', '>', '<', '.', '\u2026', '\u00bb', '\u203a');
            if (name.Length == 0 || name.Length > 200) continue;
            if (e.Cached.ControlType == ControlType.Button) {
                string id = e.Cached.AutomationId;
                if (id == "Close" || id == "Minimize" || id == "Maximize" || name.Length > 40) continue;
                for (int k = 0; k < Rang.Length && k < rang; k++) if (Rang[k].IsMatch(name)) { best = e; rang = k; bname = name; }
            } else if (Zu.IsMatch(name) && !Nicht.IsMatch(name)) {
                object p;
                if (e.TryGetCurrentPattern(SelectionItemPattern.Pattern, out p)) { if (((SelectionItemPattern)p).Current.IsSelected) continue; }
                else if (e.TryGetCurrentPattern(TogglePattern.Pattern, out p)) { if (((TogglePattern)p).Current.ToggleState == ToggleState.On) continue; }
                else continue;
                if (!Noch(h + "/" + name + "/" + titel)) continue;
                object q = p;
                Zeig(e);
                Tun(delegate { var a = q as SelectionItemPattern; if (a != null) a.Select(); else ((TogglePattern)q).Toggle(); });
                Merk(prozess, pid, titel, name);
                return;                                     // der Knopf danach geht vielleicht erst jetzt: naechste Runde
            }
        }
        if (best == null || !Noch(h + "/" + bname + "/" + bild)) return;
        object ip; IntPtr griff = (IntPtr)best.Cached.NativeWindowHandle;
        Zeig(best);
        if (best.TryGetCurrentPattern(InvokePattern.Pattern, out ip)) Tun(delegate { ((InvokePattern)ip).Invoke(); });
        else if (griff != IntPtr.Zero) PostMessage(griff, 0xF5, IntPtr.Zero, IntPtr.Zero);
        else return;
        Merk(prozess, pid, titel, bname);
        Thread.Sleep(400);
    }
    // derselbe Knopf im selben Zustand des Fensters hoechstens zweimal: ein Assistent, der stehen bleibt, bekommt keine Klickflut
    bool Noch(string k) { int n; schon.TryGetValue(k, out n); schon[k] = n + 1; return n < 2; }
    // ein Klick kann haengen, solange das Programm dahinter arbeitet: hoechstens 3 s warten
    static void Tun(ThreadStart f) { var t = new Thread(delegate() { try { f(); } catch (Exception) { } }); t.IsBackground = true; t.Start(); t.Join(3000); }
    // Der Kreis auf der Seite kommt kurz vor dem Klick: danach ist das Fenster oft schon ein anderes
    void Zeig(AutomationElement e) {
        try { var r = e.Current.BoundingRectangle; if (Sag != null && !r.IsEmpty) { Sag((int)(r.X + r.Width / 2), (int)(r.Y + r.Height / 2)); Thread.Sleep(150); } } catch (Exception) { }
    }
    void Merk(string prozess, int pid, string titel, string knopf) {
        lock (neu) neu.Enqueue(new[] { DateTime.UtcNow.ToString("o"), prozess + ".exe", pid.ToString(), titel, knopf });
    }
}
"@
function Klicker([DateTime]$ab) {
    try {
        if (-not ('WartungKlick' -as [type])) {
            Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes, WindowsBase
            Add-Type -ReferencedAssemblies UIAutomationClient, UIAutomationTypes, WindowsBase, System.Core -TypeDefinition $KlickCode
        }
        $k = [WartungKlick]::new($ab)
        $k.Sag = [Delegate]::CreateDelegate([Action[int, int]], [WartungZeiger].GetMethod('Klick'))
        $k
    } catch { Senden ('LIVE ' + (Json @{ t = 'kf'; fehler = ($_.Exception.Message -replace '\s+', ' ') })); $null }
}
# Was installiert ist, fuer das Fenster "Neue Analyse" (Programme, Updates, Werkzeuge)
function Software {
    $k = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*', 'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
    $cv = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $net = (Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -ErrorAction SilentlyContinue).Version
    $werk = @(foreach ($d in 'DiagMon.exe', 'pmlog.exe') { $v = (Get-Item "$Ordner\$d" -ErrorAction SilentlyContinue).VersionInfo; if ($v) { [ordered]@{ name = @{ 'DiagMon.exe' = 'Sysmon'; 'pmlog.exe' = 'Process Monitor' }[$d]; version = ([string]$v.FileVersion).Trim() } } })
    $werk += [ordered]@{ name = 'PowerShell'; version = [string]$PSVersionTable.PSVersion }, [ordered]@{ name = '.NET Framework'; version = [string]$net }, [ordered]@{ name = 'Agent'; version = [string]$Fassung }
    [ordered]@{
        windows = "$((Get-CimInstance Win32_OperatingSystem).Caption) $($cv.DisplayVersion)"; bau = "$($cv.CurrentBuild).$($cv.UBR)"; sprache = (Get-UICulture).Name; region = (Get-Culture).Name
        programme = @(Get-ItemProperty $k -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -and $_.SystemComponent -ne 1 } | Sort-Object DisplayName -Unique |
            ForEach-Object { [ordered]@{ name = [string]$_.DisplayName; version = [string]$_.DisplayVersion } })
        updates = @(Get-CimInstance Win32_QuickFixEngineering -ErrorAction SilentlyContinue | Sort-Object HotFixID | ForEach-Object { [ordered]@{ name = [string]$_.HotFixID; version = [string]$_.Description } })
        werkzeuge = $werk
    }
}
# Etwas starten, wie ein Mensch es doppelklickt: der Explorer oeffnet eine Verknuepfung darauf, und der laeuft gewoehnlich, ohne
# Adminrechte. Will das Programm mehr, fragt die Benutzerkontensteuerung (oder sagt von selbst Ja, opt.uac). Liefert den Prozess, wenn
# er zu finden ist. Die Verknuepfung bleibt bis zum Ende des Laufs liegen ($Reste): nach dem Anfahren braucht der Explorer manchmal
# laenger als die 8 s hier, und war sie dann schon weg, startete das Programm nie ("keine App zugeordnet")
$Reste = New-Object System.Collections.Generic.List[string]
function MitExplorer([string]$ziel, [string]$arg, [string]$ort) {
    $t0 = (Get-Date).AddSeconds(-1); $lnk = "$env:TEMP\$([IO.Path]::GetRandomFileName()).lnk"
    $v = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk); $v.TargetPath = $ziel; $v.Arguments = $arg; $v.WorkingDirectory = $ort; $v.Save()
    Start-Process explorer.exe -ArgumentList "`"$lnk`"" -ErrorAction Stop
    $name = [IO.Path]::GetFileNameWithoutExtension($ziel); $p = $null
    for ($n = 0; $n -lt 16 -and -not $p; $n++) {
        Start-Sleep -Milliseconds 500
        $p = Get-Process -Name $name -ErrorAction SilentlyContinue | Where-Object { try { $_.StartTime -ge $t0 -and $_.Path -eq $ziel } catch { $false } } | Select-Object -First 1
    }
    $Reste.Add($lnk)
    $script:UeberExplorer = $true
    $p
}
# Das Programm starten, wie eingestellt: mit Administratorrechten (wie nach "Ja" in der Benutzerkontensteuerung) oder als
# gewoehnlicher Benutzer (MitExplorer). Eine DLL ueber rundll32 (ohne Befehl die erste Funktion), .ps1 mit PowerShell, Dokumente mit ihrem Programm
# ($Oeffner), alles andere wie ein Doppelklick. Eine Adresse (opt.link): im Browser, wie ein Mensch ihn oeffnet (ohne Adminrechte: die
# Verknuepfung oeffnet der Explorer, der gewoehnlich laeuft)
function Starten([string]$probe, $opt) {
    $arg = [string]$opt.befehl
    if ($opt.link) {
        $lnk = "$env:TEMP\$([IO.Path]::GetRandomFileName()).lnk"
        # Chrome fragt in der EU beim ersten Start nach der Suchmaschine (Richtlinien dafuer gelten nur in einer Domaene): der Schalter laesst es aus
        $vor = if ($probe -like '*\chrome.exe') { '--disable-search-engine-choice-screen --no-first-run --no-default-browser-check ' } else { '' }
        $v = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk); $v.TargetPath = $probe; $v.Arguments = $vor + '"' + ([string]$opt.link -replace '"', '%22') + '"'; $v.Save()
        Start-Process explorer.exe -ArgumentList "`"$lnk`"" -ErrorAction Stop
        Start-Sleep -Seconds 3; $Reste.Add($lnk); $script:UeberExplorer = $true
        return $null
    }
    $endung = [IO.Path]::GetExtension($probe).ToLower()
    # Ein MSI-Paket still installieren (so wie Verteilsoftware es tut): sonst wartet sein Assistent auf "Weiter", und es geschieht
    # nichts. Mit Fenster (opt.msi fenster) klickt man selbst in der VM
    if ($endung -eq '.msi' -and $opt.msi -ne 'fenster' -and $opt.rechte -ne 'benutzer') {
        return Start-Process msiexec.exe -ArgumentList ("/i `"$probe`" /qn /norestart " + $arg) -PassThru -ErrorAction Stop
    }
    foreach ($o in $Oeffner.Keys) {
        if ((" $($Oeffner[$o]) ").Contains(" $endung ") -and (Test-Path $o)) {
            if ($opt.rechte -eq 'benutzer') { return MitExplorer $o "`"$probe`"" (Split-Path $probe) }
            return Start-Process -FilePath $o -ArgumentList "`"$probe`"" -WorkingDirectory (Split-Path $probe) -PassThru -ErrorAction Stop
        }
    }
    # Ein PowerShell-Skript geht bei einem Doppelklick nur im Editor auf: ausgefuehrt wird es, wie Schadprogramme es tun
    if ($endung -eq '.ps1') {
        $mit = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"; $a = "-NoProfile -ExecutionPolicy Bypass -File `"$probe`" $arg".Trim()
        if ($opt.rechte -eq 'benutzer') { return MitExplorer $mit $a (Split-Path $probe) }
        return Start-Process $mit -ArgumentList $a -WorkingDirectory (Split-Path $probe) -PassThru -ErrorAction Stop
    }
    if ($endung -eq '.dll' -and $opt.rechte -eq 'benutzer') { return MitExplorer "$env:SystemRoot\System32\rundll32.exe" ("`"$probe`"," + $(if ($arg) { $arg } else { '#1' })) (Split-Path $probe) }
    if ($endung -eq '.dll') { return Start-Process rundll32.exe -ArgumentList ("`"$probe`"," + $(if ($arg) { $arg } else { '#1' })) -WorkingDirectory (Split-Path $probe) -PassThru -ErrorAction Stop }
    if ($opt.rechte -eq 'benutzer') { return MitExplorer $probe $arg (Split-Path $probe) }
    if ($arg) { return Start-Process -FilePath $probe -ArgumentList $arg -WorkingDirectory (Split-Path $probe) -PassThru -ErrorAction Stop }
    Start-Process -FilePath $probe -WorkingDirectory (Split-Path $probe) -PassThru -ErrorAction Stop
}

# Waehrend es laeuft: zweimal je Sekunde, was der Live-Faden (WartungLive) aus Sysmon gelesen hat, als LIVE-Zeilen; dazu die Zeit und
# wie ausgelastet Windows ist. Befehle (STOPP, MEHR) annehmen
function Live([string]$probe, [int]$sekunden, $lw, $kl) {
    $ohne = $sekunden -le 0                    # ohne Grenze: bis die Seite STOPP sagt (so lange, wie man ausprobieren will)
    $script:Ende = if ($ohne) { [DateTime]::MaxValue } else { (Get-Date).AddSeconds($sekunden) }
    # Die Zeit laeuft erst, wenn das Programm da ist (hoechstens 2 min warten): ist der PC ausgelastet, braucht der Explorer dafuer auch
    # einmal eine Minute, und ein kurzer Lauf waere sonst vorbei, bevor es anfing
    $seit = Get-Date; $warte = -not $ohne -and $script:UeberExplorer; $dazu = 0
    [void][WartungHilfe]::Last()
    try {
        while ((Get-Date) -lt $script:Ende) {
            try {
                while ($script:L -and $script:L.Wartet) {
                    $c = Lies
                    if ($c -eq 'STOPP') { $script:Ende = Get-Date; $warte = $false }
                    elseif ($c -like 'MEHR *' -and -not $ohne) { $m = [Math]::Min(900, [int]$c.Substring(5)); $dazu += $m; $script:Ende = $script:Ende.AddSeconds($m) }
                }
            } catch { Trennen }
            if (-not $script:L) { try { Anrufen } catch { } }
            foreach ($z in $lw.Holen()) { Senden ('LIVE ' + $z) }
            if ($warte) { $script:Ende = (Get-Date).AddSeconds($sekunden + $dazu); $warte = -not $lw.Da -and ((Get-Date) - $seit).TotalSeconds -lt 120 }
            if ($kl) {
                foreach ($x in $kl.Holen()) {
                    $e = [ordered]@{ zeit = $x[0]; prozess = $x[1]; pid = [int]$x[2]; fenster = $x[3]; knopf = $x[4] }
                    $script:Klicks.Add($e); Senden ('LIVE ' + (Json ([ordered]@{ t = 'k'; z = $x[0]; bild = $x[1]; pid = [int]$x[2]; fenster = $x[3]; knopf = $x[4] })))
                }
            }
            if (-not $script:PmZu -and ((Get-Date) - $script:PmSeit).TotalSeconds -gt $PmGrenze) { PmZu }
            $last = [WartungHilfe]::Last()
            Senden ('LIVE ' + (Json @{ t = 's'; rest = $(if ($ohne) { -1 } else { [int][Math]::Max(0, ($script:Ende - (Get-Date)).TotalSeconds) }); cpu = $last[0]; ram = $last[1]; pm = [bool]$script:PmZu; wartet = [bool]$warte }))
            Start-Sleep -Milliseconds 500
        }
    } finally { $lw.Aus(); if ($kl) { $kl.Aus() } }
    foreach ($z in $lw.Holen()) { Senden ('LIVE ' + $z) }
    foreach ($r in $Reste) { Remove-Item $r -ErrorAction SilentlyContinue }
    Senden 'AUSWERTEN'
}

# Process Monitor zeichnet jeden Aufruf der ganzen VM auf: bei langen Laeufen wuerde die Datei riesig und der Export dauerte ewig. Darum
# nur die ersten $PmGrenze Sekunden (da sucht ein Programm nach einer VM und richtet sich ein), danach entsteht die CSV im Hintergrund
$PmGrenze = 600
# Der Bericht braucht nur die Aufrufe des Programms und seiner Kinder. Was schon vorher laeuft (Explorer, Defender, Dienste ...), siebt
# Process Monitor darum gleich beim Aufzeichnen aus: das war fast alles, und Windows reagierte dadurch traege. Damit Windows keine
# dieser Nummern in der Zeit neu vergibt (dann fehlte ein Kind des Programms), haelt der Agent sie fest (Handle); was sich nicht
# festhalten laesst, kommt nur ins Sieb, wenn es nie endet. Die Regeln stehen in der Registry (FilterRules: 1, Anzahl, je Regel Spalte
# PID, Vergleich "ist", 0 = weglassen, Laenge, Text, Wert). DestructiveFilter: Ausgesiebtes gar nicht erst speichern
$PmImmer = 'System', 'Registry', 'smss', 'csrss', 'wininit', 'winlogon', 'services', 'lsass', 'dwm', 'fontdrvhost', 'MsMpEng', 'MpDefenderCoreService', 'NisSrv', 'SecurityHealthService', 'DiagMon', 'Memory Compression'
function PmSieb {
    $r = 'HKCU:\Software\Sysinternals\Process Monitor'
    try {
        $script:PmHalt = @(Get-Process | Where-Object { $_.Id -and $_.ProcessName -ne 'pmlog' } | Where-Object { $fest = $false; try { $fest = [bool]$_.Handle } catch { }; $fest -or $_.ProcessName -in $PmImmer })
        $m = New-Object IO.MemoryStream; $w = New-Object IO.BinaryWriter $m
        $w.Write([byte]1); $w.Write([int]$script:PmHalt.Count)
        foreach ($p in $script:PmHalt) {
            $b = [Text.Encoding]::Unicode.GetBytes("$($p.Id)`0")
            $w.Write([int]0x9C76); $w.Write([int]0); $w.Write([byte]0); $w.Write([int]$b.Length); $w.Write($b); $w.Write([long]$p.Id)
        }
        if (-not (Test-Path $r)) { New-Item -Path $r -Force | Out-Null }
        Set-ItemProperty -Path $r -Name FilterRules -Value $m.ToArray() -Type Binary
        Set-ItemProperty -Path $r -Name DestructiveFilter -Value 1 -Type DWord
    } catch { Remove-ItemProperty -Path $r -Name FilterRules, DestructiveFilter -ErrorAction SilentlyContinue }     # dann eben alles
}
function PmZu {
    if ($script:PmZu) { return }
    $script:PmZu = $true
    [void][WartungHilfe]::Verborgen("$Ordner\pmlog.exe", '/Terminate', 120000)
    Start-Sleep -Seconds 2
    $script:PmExport = [WartungHilfe]::Verborgen("$Ordner\pmlog.exe", "/AcceptEula /Quiet /OpenLog `"$Ordner\pm.pml`" /SaveAs `"$Ordner\pm.csv`"", 0)
}

function Analyse([string]$probe, [int]$sekunden, $opt) {
    # Wie dieser Lauf aussehen soll (die VM ist danach weg, nichts davon muss zurueck): Region, Benutzerkontensteuerung, Zertifikat
    $script:Klicks = New-Object System.Collections.Generic.List[object]; $script:UeberExplorer = $false
    if ($opt.region) { Region ([string]$opt.region) }
    Reg 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System' 'ConsentPromptBehaviorAdmin' $(if ($opt.uac -eq 'nein') { 5 } else { 0 })
    if ($opt.ca) { try { Zertifikat ([string]$opt.ca) } catch { }; $opt.PSObject.Properties.Remove('ca') }
    $start = (Get-Date).AddSeconds(-1)
    $s0 = $start.TimeOfDay.TotalSeconds
    wevtutil cl Microsoft-Windows-Sysmon/Operational
    Remove-Item "$Ordner\pm.pml", "$Ordner\pm.csv" -ErrorAction SilentlyContinue
    # Beim Surfen (opt.aufrufe nein) ohne Process Monitor: ein Browser macht Hunderttausende Aufrufe, der Bericht brauchte danach Minuten
    $script:PmZu = $opt.aufrufe -eq 'nein'; $script:PmSeit = Get-Date; $script:PmExport = 0
    $pm = 0; if (-not $script:PmZu) { PmSieb; $pm = [WartungHilfe]::Verborgen("$Ordner\pmlog.exe", "/AcceptEula /Quiet /Minimized /BackingFile `"$Ordner\pm.pml`"", 0) }
    $lw = [WartungLive]::new($probe, $Ordner)      # liest ab jetzt mit (der Faden wartet nicht auf Process Monitor)
    Start-Sleep -Seconds 4
    $p = $null; $fehler = ''
    $kl = if ($opt.klick -eq 'ja') { Klicker (Get-Date) } else { $null }
    try { $p = Starten $probe $opt } catch { $fehler = $_.Exception.Message }
    $gestartet = [bool]$p -or (($opt.link -or $script:UeberExplorer) -and -not $fehler)
    if ($p) { $lw.Pid($p.Id) }
    # Gleich sagen, ob Windows es gestartet hat (sonst sah man nur, dass nichts kam). Kein Windows-Programm (kein "MZ" am Anfang):
    # das sagt die Seite dazu. Startete nichts, gibt es auch nichts abzuwarten: nach 5 s der Bericht
    $mz = $null
    if (-not $opt.link) { $kopf = [byte[]]::new(2); try { $st = [IO.File]::OpenRead($probe); [void]$st.Read($kopf, 0, 2); $st.Close(); $mz = $kopf[0] -eq 0x4D -and $kopf[1] -eq 0x5A } catch { } }
    Senden ('LIVE ' + (Json ([ordered]@{ t = 'start'; ok = [bool]$gestartet; pid = $(if ($p) { $p.Id } else { 0 }); name = $(if ($p) { $p.ProcessName } else { '' })
        bild = $probe; fehler = ($fehler -replace '\s+', ' '); mz = $mz })))
    if (-not $gestartet) { $sekunden = 5 }
    Live $probe $sekunden $lw $kl
    $gelaufen = [int]((Get-Date) - $start).TotalSeconds - 5
    # Die CSV entsteht im Hintergrund (bei einem Browser Minuten), derweil wird Sysmon ausgewertet; gewartet wird erst vor der CSV
    PmZu
    $export = $script:PmExport

    # Sysmon: was der Live-Faden gesammelt hat (nur, was der Bericht braucht), dann der Baum der Prozesse, die auf das Programm
    # zurueckgehen. Ging beim Mitlesen etwas schief, alles noch einmal aus dem Protokoll
    $sy = if ($lw.Fehler -lt 20) { $lw.Daten() } else { [WartungSy]::Alle() }
    $alle = $sy.ereignisse
    $neu = @($alle | Where-Object { $_.id -eq 1 })
    # Nicht jedes Ereignis hat eine Prozess-Kennung: ein Schluessel $null bricht in PowerShell ab, darum immer ueber drin
    $baum = @{}
    $drin = { param($g) [bool]($g -and $baum.ContainsKey($g)) }
    $wurzeln = @($neu | Where-Object { (Wurzel $_ $probe) -and $_.Image -notlike "$Ordner\*" })
    foreach ($w in $wurzeln) { if ($w.ProcessGuid) { $baum[$w.ProcessGuid] = $true } }
    $wurzel = $wurzeln | Where-Object { $_.Image -eq $probe } | Select-Object -First 1
    if (-not $wurzel) { $wurzel = $wurzeln | Select-Object -First 1 }
    do {
        $mehr = $false
        foreach ($e in $neu) { if ($e.ProcessGuid -and -not (& $drin $e.ProcessGuid) -and (& $drin $e.ParentProcessGuid)) { $baum[$e.ProcessGuid] = $true; $mehr = $true } }
    } while ($mehr)
    $imBaum = { param($e) (& $drin $e.ProcessGuid) -or (& $drin $e.SourceProcessGuid) }
    $pids = @{}
    foreach ($e in $neu) { if ((& $drin $e.ProcessGuid) -and $e.ProcessId) { $pids[[int]$e.ProcessId] = $true } }
    if ($p -and $p.ProcessName -notin 'explorer', 'runas') { $pids[$p.Id] = $true }

    $prozesse = @($neu | Where-Object { -not (Eigenes $_) } | ForEach-Object { [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; eltern = $_.ParentProcessId; guid = $_.ProcessGuid; elternguid = $_.ParentProcessGuid
        bild = $_.Image; befehl = $_.CommandLine; benutzer = $_.User; stufe = $_.IntegrityLevel; hashes = $_.Hashes; firma = $_.Company; beschreibung = $_.Description; version = $_.FileVersion
        elternbild = $_.ParentImage; vomprogramm = (& $drin $_.ProcessGuid) } })
    $ende = @($alle | Where-Object { $_.id -eq 5 -and (& $drin $_.ProcessGuid) } | ForEach-Object { [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; bild = $_.Image; g = $_.ProcessGuid } })
    $dateien = @($alle | Where-Object { $_.id -in 2, 11, 15, 23, 26, 29 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = @{ 2 = 'Zeitstempel geaendert'; 11 = 'angelegt'; 15 = 'Datenstrom'; 23 = 'geloescht'; 26 = 'geloescht'; 29 = 'Programm abgelegt' }[[int]$_.id]
                    pfad = $_.TargetFilename; prozess = $_.Image; g = $_.ProcessGuid; hashes = $_.Hashes } })
    $registry = @($alle | Where-Object { $_.id -in 12, 13, 14 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = $_.EventType; schluessel = $_.TargetObject; wert = $_.Details; neu = $_.NewName; prozess = $_.Image; g = $_.ProcessGuid } })
    $verbindungen = @($alle | Where-Object { $_.id -eq 3 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; protokoll = $_.Protocol; ziel = $_.DestinationIp; name = $_.DestinationHostname; port = $_.DestinationPort; prozess = $_.Image; g = $_.ProcessGuid } })
    $dns = @($alle | Where-Object { $_.id -eq 22 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; frage = $_.QueryName; antwort = $_.QueryResults; status = $_.QueryStatus; prozess = $_.Image; g = $_.ProcessGuid } })
    # Das Netz der anderen Prozesse (Windows, Dienste): wer welche Verbindung hatte, damit der Bericht jede Zeile einem Prozess zuordnet
    $fremdnetz = @($alle | Where-Object { $_.id -eq 3 -and -not (& $imBaum $_) -and -not (Eigenes $_) } | Select-Object -First 3000 | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; prozess = $_.Image; ziel = $_.DestinationIp; port = $_.DestinationPort; protokoll = $_.Protocol } })
    $fremddns = @($alle | Where-Object { $_.id -eq 22 -and -not (& $imBaum $_) -and -not (Eigenes $_) } | Select-Object -First 3000 | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; prozess = $_.Image; frage = $_.QueryName; antwort = $_.QueryResults } })
    $eingriffe = @($alle | Where-Object { $_.id -in 8, 10, 25 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = @{ 8 = 'Thread in fremdem Prozess'; 10 = 'Zugriff auf Prozess'; 25 = 'Prozess manipuliert' }[[int]$_.id]
                    von = $(if ($_.SourceImage) { $_.SourceImage } else { $_.Image }); ziel = $_.TargetImage; rechte = $_.GrantedAccess; startfunktion = $_.StartFunction; g = $(if ($_.SourceProcessGuid) { $_.SourceProcessGuid } else { $_.ProcessGuid }) } })
    $pipes = @($alle | Where-Object { $_.id -in 17, 18 -and (& $imBaum $_) } | ForEach-Object { [ordered]@{ zeit = $_.zeit; pipe = $_.PipeName; prozess = $_.Image } })
    $wmi = @($alle | Where-Object { $_.id -in 19, 20, 21 } | ForEach-Object { [ordered]@{ zeit = $_.zeit; art = $_.EventType; name = $_.Name; ziel = $_.Destination; befehl = $_.Query } })

    # Process Monitor: jeder Aufruf der Prozesse aus dem Baum, dazu die Funde (wonach gesucht wurde) und wann es zuletzt etwas tat
    $aufrufe = New-Object System.Collections.Generic.List[object]; $zaehlung = [ordered]@{}
    $funde = New-Object System.Collections.Generic.List[object]
    $schreib = New-Object System.Collections.Generic.List[double]; $zuletzt = 0.0
    # Kein Prozess des Programms (es startete nicht): in der CSV stuende nichts davon, nicht auf sie warten
    if ($export -gt 0 -and -not $pids.Count) { Stop-Process -Id $export -Force -ErrorAction SilentlyContinue; Remove-Item "$Ordner\pm.csv" -ErrorAction SilentlyContinue }
    elseif ($export -gt 0) { Wait-Process -Id $export -Timeout 900 -ErrorAction SilentlyContinue }
    if ($pids.Count -and (Test-Path "$Ordner\pm.csv")) {
        $pmx = [WartungPm]::Auswerten("$Ordner\pm.csv", [int[]]@($pids.Keys), [string[]]@($Muster.Keys), [string[]]@($Muster.Values), [double]$s0)
        $zaehlung = $pmx.zaehlung; $aufrufe = $pmx.aufrufe; $funde = $pmx.funde; $zuletzt = $pmx.zuletzt; $schreib = $pmx.schreib
        # Verbindungen, wie Process Monitor sie sieht: falls Sysmon keine meldet
        if (-not $verbindungen.Count -and $pmx.netz.Count) { $verbindungen = @($pmx.netz) }
    }
    $arten = $sy.arten
    # Danach: wie lange das Programm lief, und was es nach seiner letzten Suche nach einer VM noch tat
    $vm = @($funde | Where-Object { $_.k -like 'vm.*' -or $_.k -in 'sandbox', 'werkzeug', 'hardware' } | ForEach-Object { $_.nach } | Where-Object { $null -ne $_ })
    $letztesuche = if ($vm.Count) { ($vm | Measure-Object -Maximum).Maximum } else { $null }
    $rende = $null
    if ($wurzel) { $x = $ende | Where-Object { $_.pid -eq $wurzel.ProcessId } | Select-Object -First 1; if ($x) { $rende = [Math]::Round(([datetime]$x.zeit).ToUniversalTime().Subtract($start.ToUniversalTime()).TotalSeconds, 1) } }
    $aktiv = [ordered]@{ ende = $rende; zuletzt = [Math]::Round($zuletzt, 1); letztesuche = $letztesuche
        nachsuche = $(if ($null -ne $letztesuche) { @($schreib | Where-Object { $_ -gt $letztesuche + 0.5 }).Count } else { $null }); schreiben = $schreib.Count }

    # Was das Programm abgelegt hat und noch da ist: mit Hash (fuer die Suche nach Schadprogrammen)
    $abgelegt = New-Object System.Collections.Generic.List[object]; $schon = @{}
    foreach ($d in $dateien) {
        if ($d.art -notin 'angelegt', 'Programm abgelegt' -or -not $d.pfad -or $schon.ContainsKey($d.pfad) -or $d.pfad -eq $probe -or $abgelegt.Count -ge 100) { continue }
        $schon[$d.pfad] = $true
        $f = Get-Item -LiteralPath $d.pfad -ErrorAction SilentlyContinue
        if (-not $f -or $f.PSIsContainer -or $f.Length -gt 64MB) { continue }
        $kopf = [byte[]]::new(2); try { $st = [IO.File]::OpenRead($f.FullName); [void]$st.Read($kopf, 0, 2); $st.Close() } catch { }
        $abgelegt.Add([ordered]@{ pfad = $f.FullName; groesse = $f.Length; sha256 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash
            programm = ($kopf[0] -eq 0x4D -and $kopf[1] -eq 0x5A) })
    }
    # Was Defender in der Zeit gemeldet hat (gefunden, entfernt, blockiert)
    $defender = @(Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Windows Defender/Operational'; StartTime = $start; Id = 1006, 1007, 1008, 1015, 1116, 1117, 1118, 1119 } -ErrorAction SilentlyContinue |
        ForEach-Object { [ordered]@{ zeit = $_.TimeCreated.ToUniversalTime().ToString('o'); id = $_.Id; text = ($_.Message -split "`n" | Select-Object -First 8) -join ' ' } })

    $datei = Get-Item $probe -ErrorAction SilentlyContinue
    $sig = Get-AuthenticodeSignature -LiteralPath $probe -ErrorAction SilentlyContinue
    $vi = if ($datei) { $datei.VersionInfo } else { $null }
    $cs = Get-CimInstance Win32_ComputerSystem -ErrorAction SilentlyContinue
    # Bei einer Adresse (LINK) ist die Probe die Adresse, der Browser nur das Werkzeug: ihre Pruefsummen sind die des Textes
    $th = { param($a) -join ([Security.Cryptography.HashAlgorithm]::Create($a).ComputeHash([Text.Encoding]::UTF8.GetBytes([string]$opt.link)) | ForEach-Object { $_.ToString('X2') }) }
    [ordered]@{
        fassung = $Fassung; probe = [ordered]@{ name = $(if ($opt.link) { [string]$opt.link } else { Split-Path $probe -Leaf }); pfad = $probe; groesse = $(if ($opt.link) { 0 } elseif ($datei) { $datei.Length } else { 0 })
            link = [string]$opt.link; browser = $(if ($opt.link) { Split-Path $probe -Leaf } else { '' })
            sha256 = $(if ($opt.link) { & $th 'SHA256' } else { (Get-FileHash $probe -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash })
            md5 = $(if ($opt.link) { & $th 'MD5' } else { (Get-FileHash $probe -Algorithm MD5 -ErrorAction SilentlyContinue).Hash })
            gestartet = $gestartet; fehler = $fehler; pid = $(if ($p) { $p.Id } else { 0 })
            signatur = $(if ($sig) { [string]$sig.Status } else { '' }); signiert = $(if ($sig -and $sig.SignerCertificate) { $sig.SignerCertificate.Subject } else { '' })
            firma = $(if ($vi) { $vi.CompanyName } else { '' }); produkt = $(if ($vi) { $vi.ProductName } else { '' }); beschreibung = $(if ($vi) { $vi.FileDescription } else { '' })
            original = $(if ($vi) { $vi.OriginalFilename } else { '' }); version = $(if ($vi) { $vi.FileVersion } else { '' }) }
        start = $start.ToUniversalTime().ToString('o'); ende = (Get-Date).ToUniversalTime().ToString('o'); sekunden = $gelaufen
        einstellungen = $opt
        windows = (Get-CimInstance Win32_OperatingSystem).Caption + ' ' + [Environment]::OSVersion.Version
        umgebung = [ordered]@{ rechner = $env:COMPUTERNAME; benutzer = $env:USERNAME; hersteller = $(if ($cs) { $cs.Manufacturer + ' ' + $cs.Model } else { '' })
            laufzeit = (Laufzeit); bildschirm = [WartungHilfe]::Aktuell(); procmon = $pm }
        prozesse = $prozesse; beendet = $ende; dateien = $dateien; registry = $registry; verbindungen = $verbindungen; dns = $dns
        fremdnetz = $fremdnetz; fremddns = $fremddns
        eingriffe = $eingriffe; pipes = $pipes; wmi = $wmi; aufrufe = $aufrufe; aufrufzahlen = $zaehlung; sysmonereignisse = $sy.zahl
        klicks = $script:Klicks.ToArray(); funde = $funde; aktiv = $aktiv; abgelegt = $abgelegt; defender = $defender; ereignisarten = $arten
        ausstattung = $(if (Test-Path "$Ordner\ausstatten.log") { @(Get-Content "$Ordner\ausstatten.log" | Where-Object { $_ -match '^  ' } | ForEach-Object { $_.Trim() }) } else { @() })
    }
}

# ── Ausstatten: einmal, im Hintergrund, bevor der saubere Stand entsteht (auch in schon eingerichteten VMs, nach dem Selbst-Update
# des Agenten). Was ein benutzter PC hat und was Proben zum Aufgehen brauchen, je die neueste Fassung vom Hersteller (sonst ueber
# winget): Chrome, Firefox, 7-Zip, VLC, Notepad++, Acrobat Reader, LibreOffice. Dazu: die Benutzerkontensteuerung sagt von selbst
# Ja, SmartScreen und Smart App Control aus, kein Sperrbildschirm, der Bildschirm bleibt an, Updater aus (ihr Hintergrundverkehr
# stoerte sonst jeden Lauf). Was nicht klappt, steht in ausstatten.log und im Bericht (ausstattung).
$Kennung = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
function Hole([string]$url) { (& curl.exe -sSfL --retry 3 --retry-delay 3 --retry-all-errors --ssl-no-revoke --max-time 90 -A $Kennung $url 2>$null) -join "`n" }
# Laden, bis zu dreimal (Spiegelserver fallen auch mal aus); was nicht ging, steht im Log
function Lade([string]$url, [string]$ziel) {
    for ($n = 1; $n -le 3; $n++) {
        & curl.exe -sSfL --retry 3 --retry-delay 5 --retry-all-errors --ssl-no-revoke -A $Kennung -o $ziel $url 2>$null
        if ($LASTEXITCODE -eq 0 -and (Test-Path $ziel) -and (Get-Item $ziel).Length -gt 500KB) { return $true }
        Add-Content -Path "$Ordner\ausstatten.log" -Value "  Laden ging nicht (curl $LASTEXITCODE, Versuch $n): $url"
        Start-Sleep -Seconds 10
    }
    $false
}
function Reg([string]$p, [string]$n, $v, [string]$t = 'DWord') {
    try { if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; New-ItemProperty -Path $p -Name $n -Value $v -PropertyType $t -Force | Out-Null } catch { }
}
function RegStandard([string]$p, [string]$v) { try { if (-not (Test-Path $p)) { New-Item -Path $p -Force | Out-Null }; Set-Item -Path $p -Value $v } catch { } }
# dauer: Sekunden fuer Laden und Installieren, gemessen am 2026-12-20 (fuer die Restzeit, die die Seite zeigt)
$Programme = @(
    @{ n = 'Chrome'; dauer = 80; da = "$env:ProgramFiles\Google\Chrome\Application\chrome.exe"; wg = 'Google.Chrome'; art = 'msi'; schalter = ''
       url = { 'https://dl.google.com/dl/chrome/install/googlechromestandaloneenterprise64.msi' } }
    @{ n = 'Firefox'; dauer = 80; da = "$env:ProgramFiles\Mozilla Firefox\firefox.exe"; wg = 'Mozilla.Firefox.de'; art = 'msi'; schalter = ''
       url = { 'https://download.mozilla.org/?product=firefox-msi-latest-ssl&os=win64&lang=de' } }
    @{ n = '7-Zip'; dauer = 10; da = "$env:ProgramFiles\7-Zip\7zFM.exe"; wg = '7zip.7zip'; art = 'exe'; schalter = '/S'
       url = { if ((Hole 'https://www.7-zip.org/download.html') -match 'a/(7z\d+-x64\.exe)') { 'https://www.7-zip.org/a/' + $Matches[1] } } }
    @{ n = 'VLC'; dauer = 40; da = "$env:ProgramFiles\VideoLAN\VLC\vlc.exe"; wg = 'VideoLAN.VLC'; art = 'exe'; schalter = '/L=1031 /S'
       url = { $b = 'https://download.videolan.org/pub/videolan/vlc/last/win64/'; if ((Hole $b) -match '"(vlc-[\d.]+-win64\.exe)"') { $b + $Matches[1] } } }
    @{ n = 'Notepad++'; dauer = 15; da = "$env:ProgramFiles\Notepad++\notepad++.exe"; wg = 'Notepad++.Notepad++'; art = 'exe'; schalter = '/S'
       url = { ((Hole 'https://api.github.com/repos/notepad-plus-plus/notepad-plus-plus/releases/latest') | ConvertFrom-Json).assets |
               Where-Object { $_.name -match 'Installer\.x64\.exe$' } | Select-Object -First 1 -ExpandProperty browser_download_url } }
    @{ n = 'Acrobat_Reader'; dauer = 200; da = "$env:ProgramFiles\Adobe\Acrobat DC\Acrobat\Acrobat.exe"; wg = 'Adobe.Acrobat.Reader.64-bit'; art = 'exe'; schalter = '/sAll /rs /msi EULA_ACCEPT=YES'
       url = { $v = ((Hole 'https://rdc.adobe.io/reader/products?lang=de&site=enterprise&os=Windows%2011&api_key=dc-get-adobereader-cdn') | ConvertFrom-Json).products.reader[0].version -replace '\.', ''
               if ($v) { "https://ardownload2.adobe.com/pub/adobe/acrobat/win/AcrobatDC/$v/AcroRdrDCx64${v}_MUI.exe" } } }
    @{ n = 'LibreOffice'; dauer = 300; da = "$env:ProgramFiles\LibreOffice\program\soffice.exe"; wg = 'TheDocumentFoundation.LibreOffice'; art = 'msi'
       schalter = 'ALLUSERS=1 CREATEDESKTOPLINK=1 REGISTER_ALL_MSO_TYPES=1 ISCHECKFORPRODUCTUPDATES=0 QUICKSTART=0 UI_LANGS=de RebootYesNo=No'
       url = { $b = 'https://download.documentfoundation.org/libreoffice/stable/'
               $v = [regex]::Matches((Hole $b), 'href="(\d+\.\d+\.\d+)/"') | ForEach-Object { [version]$_.Groups[1].Value } | Sort-Object -Descending | Select-Object -First 1
               if ($v) { "$b$v/win/x86_64/LibreOffice_${v}_Win_x86-64.msi" } } }
)
function Ausstatten {
    $ProgressPreference = 'SilentlyContinue'
    $log = "$Ordner\ausstatten.log"
    # Stand: "<nr> <von> <Restsekunden> <was>", Zustand rechnet die Restzeit daraus weiter. Liegt ausstatten.pause da (PAUSE, eine
    # Analyse will nicht warten), wartet es vor dem naechsten Programm, bis die Datei wieder weg ist (WEITER)
    $fehlen = @($Programme | Where-Object { -not (Test-Path $_.da) })
    $von = $fehlen.Count + 2; $nr = 0
    $rest = 20 + ($fehlen | Measure-Object -Property dauer -Sum).Sum
    $stand = { param($t, $d) $script:nr++; Set-Content -Path "$Ordner\ausstatten.stand" -Value "$script:nr $von $script:rest $t"; $script:rest -= $d
        Add-Content -Path $log -Value "$(Get-Date -Format s) $t" }
    $pause = { while (Test-Path "$Ordner\ausstatten.pause") { Set-Content -Path "$Ordner\ausstatten.stand" -Value "pause $script:nr $von $script:rest"; Start-Sleep -Seconds 2 } }
    $script:nr = 0; $script:rest = $rest
    & $stand 'Einstellungen' 10
    $pol = 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System'
    Reg $pol 'ConsentPromptBehaviorAdmin' 0      # die Benutzerkontensteuerung bleibt an (Programme starten ohne Adminrechte), sagt aber von selbst Ja
    Reg $pol 'PromptOnSecureDesktop' 0
    Reg $pol 'InactivityTimeoutSecs' 0
    Reg 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System' 'EnableSmartScreen' 0
    Reg 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer' 'SmartScreenEnabled' 'Off' 'String'
    Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\AppHost' 'EnableWebContentEvaluation' 0
    Reg 'HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy' 'VerifiedAndReputablePolicyState' 0     # Smart App Control aus
    foreach ($x in @{ SmartScreenEnabled = 0; SmartScreenPuaEnabled = 0; HideFirstRunExperience = 1; StartupBoostEnabled = 0; BackgroundModeEnabled = 0; DefaultBrowserSettingEnabled = 0 }.GetEnumerator()) {
        Reg 'HKLM:\SOFTWARE\Policies\Microsoft\Edge' $x.Key $x.Value
    }
    try { Set-MpPreference -PUAProtection 0 -ErrorAction Stop } catch { }
    Reg 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\Personalization' 'NoLockScreen' 1
    Reg 'HKCU:\Control Panel\Desktop' 'ScreenSaveActive' '0' 'String'
    Reg 'HKCU:\Control Panel\Desktop' 'ScreenSaverIsSecure' '0' 'String'
    Reg 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon' 'EnableGoodbye' 0
    foreach ($x in 'monitor-timeout-ac', 'monitor-timeout-dc', 'standby-timeout-ac', 'standby-timeout-dc', 'hibernate-timeout-ac', 'hibernate-timeout-dc', 'disk-timeout-ac') { powercfg /change $x 0 | Out-Null }
    powercfg /setacvalueindex SCHEME_CURRENT SUB_NONE CONSOLELOCK 0 | Out-Null
    powercfg /setdcvalueindex SCHEME_CURRENT SUB_NONE CONSOLELOCK 0 | Out-Null
    powercfg /setactive SCHEME_CURRENT | Out-Null
    # Fluessig ohne Grafiktreiber (Windows zeichnet mit der CPU): keine Animationen, Schatten, Transparenz. Die Schrift bleibt glatt
    Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects' 'VisualFXSetting' 3
    Reg 'HKCU:\Control Panel\Desktop\WindowMetrics' 'MinAnimate' '0' 'String'
    Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' 'TaskbarAnimations' 0
    Reg 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' 'EnableTransparency' 0
    Reg 'HKCU:\Software\Microsoft\Windows\DWM' 'EnableAeroPeek' 0
    Reg 'HKCU:\Control Panel\Desktop' 'UserPreferencesMask' ([byte[]](0x90, 0x12, 0x03, 0x80, 0x10, 0x00, 0x00, 0x00)) 'Binary'
    try { [WartungHilfe]::Fluessig() } catch { }

    $lager = "$env:TEMP\ausstatten"
    New-Item -ItemType Directory -Force -Path $lager | Out-Null
    foreach ($p in $Programme) {
        if (Test-Path $p.da) { Add-Content -Path $log -Value "  $($p.n): schon da"; continue }
        & $pause
        & $stand $p.n $p.dauer
        $ok = $false; $ziel = "$lager\$($p.n -replace '\W', '').$($p.art)"
        try {
            $url = & $p.url
            if ($url -and (Lade $url $ziel)) {
                $q = if ($p.art -eq 'msi') { Start-Process msiexec.exe -ArgumentList "/i `"$ziel`" /qn /norestart $($p.schalter)" -PassThru }
                     else { Start-Process $ziel -ArgumentList $p.schalter -PassThru }
                [void]$q.WaitForExit(1200000)
                for ($n = 0; $n -lt 12 -and -not (Test-Path $p.da); $n++) { Start-Sleep -Seconds 5 }   # manche geben an einen zweiten Prozess ab
                $ok = Test-Path $p.da
                if (-not $ok) { Add-Content -Path $log -Value "  $($p.n): Installer endete mit $($q.ExitCode), Programm fehlt" }
            }
        } catch { Add-Content -Path $log -Value "  $($p.n): $($_.Exception.Message)" }
        if (-not $ok -and (Get-Command winget.exe -ErrorAction SilentlyContinue)) {   # ueber winget, wenn der Hersteller anders liefert
            & winget.exe install --id $p.wg -e --source winget --silent --accept-package-agreements --accept-source-agreements --scope machine --disable-interactivity 2>$null | Out-Null
            $ok = Test-Path $p.da
            if (-not $ok) { Add-Content -Path $log -Value "  $($p.n): winget endete mit $LASTEXITCODE" }
        }
        Add-Content -Path $log -Value "  $($p.n): $(if ($ok) { 'ok' } else { 'fehlt' })"
        Remove-Item $ziel -ErrorAction SilentlyContinue
    }

    & $pause
    & $stand 'Einstellungen_der_Programme' 10
    $pf = $env:ProgramFiles
    # Chrome und Edge: ohne Begruessung, Anmeldung, Werbung und ohne Safe Browsing (sonst sperrten sie eine gefaehrliche Seite,
    # bevor man sieht, was sie tut; die Analyse will genau das sehen)
    foreach ($x in @{ MetricsReportingEnabled = 0; DefaultBrowserSettingEnabled = 0; PromotionalTabsEnabled = 0; BrowserSignin = 0; SyncDisabled = 1
                      PrivacySandboxPromptEnabled = 0; SafeBrowsingProtectionLevel = 0; BackgroundModeEnabled = 0 }.GetEnumerator()) {
        Reg 'HKLM:\SOFTWARE\Policies\Google\Chrome' $x.Key $x.Value
    }
    # feste Suchmaschine (gilt nur, wenn der PC in einer Domaene ist; fuer Links startet der Agent Chrome mit einem Schalter dafuer)
    Reg 'HKLM:\SOFTWARE\Policies\Google\Chrome' 'DefaultSearchProviderEnabled' 1
    Reg 'HKLM:\SOFTWARE\Policies\Google\Chrome' 'DefaultSearchProviderName' 'Google' 'String'
    Reg 'HKLM:\SOFTWARE\Policies\Google\Chrome' 'DefaultSearchProviderSearchURL' 'https://www.google.com/search?q={searchTerms}' 'String'
    if (Test-Path "$pf\Google\Chrome\Application") {
        [IO.File]::WriteAllText("$pf\Google\Chrome\Application\initial_preferences", '{"distribution":{"skip_first_run_ui":true,"suppress_first_run_default_browser_prompt":true,"suppress_first_run_bubble":true,"import_bookmarks":false,"import_history":false,"import_search_engine":false}}')
        New-Item -ItemType Directory -Force -Path "$env:LOCALAPPDATA\Google\Chrome\User Data" | Out-Null
        New-Item -ItemType File -Force -Path "$env:LOCALAPPDATA\Google\Chrome\User Data\First Run" | Out-Null
    }
    Reg 'HKLM:\SOFTWARE\Policies\Google\Update' 'UpdateDefault' 0
    Reg 'HKLM:\SOFTWARE\Policies\Google\Update' 'AutoUpdateCheckPeriodMinutes' 0
    if (Test-Path "$pf\Mozilla Firefox") {
        New-Item -ItemType Directory -Force -Path "$pf\Mozilla Firefox\distribution" | Out-Null
        [IO.File]::WriteAllText("$pf\Mozilla Firefox\distribution\policies.json", '{"policies":{"DisableAppUpdate":true,"DisableTelemetry":true,"DontCheckDefaultBrowser":true,"DisableDefaultBrowserAgent":true,"OverrideFirstRunPage":"","OverridePostUpdatePage":"","UserMessaging":{"WhatsNew":false,"ExtensionRecommendations":false,"FeatureRecommendations":false,"UrlbarInterventions":false,"SkipOnboarding":true,"MoreFromMozilla":false},"Preferences":{"browser.safebrowsing.malware.enabled":{"Value":false,"Status":"default"},"browser.safebrowsing.phishing.enabled":{"Value":false,"Status":"default"},"browser.safebrowsing.downloads.enabled":{"Value":false,"Status":"default"}}}}')
    }
    $acro = 'HKLM:\SOFTWARE\Policies\Adobe\Adobe Acrobat\DC\FeatureLockDown'
    Reg $acro 'bUpdater' 0; Reg $acro 'bAcroSuppressUpsell' 1; Reg $acro 'bToggleFTE' 1
    Reg "$acro\cIPM" 'bShowMsgAtLaunch' 0
    foreach ($w in 'Adobe Acrobat', 'Acrobat Reader') {
        Reg "HKCU:\Software\Adobe\$w\DC\AVAlert\cCheckbox" 'iAppDoNotTakePDFOwnershipAtLaunch' 1
        Reg "HKCU:\Software\Adobe\$w\DC\AVAlert\cCheckbox" 'iAppDoNotTakePDFOwnershipAtLaunchWin10' 1
    }
    if (Test-Path "$pf\Notepad++\updater") { Remove-Item "$pf\Notepad++\updater" -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path "$pf\VideoLAN\VLC") {
        New-Item -ItemType Directory -Force -Path "$env:APPDATA\vlc" | Out-Null
        [IO.File]::WriteAllText("$env:APPDATA\vlc\vlcrc", "[qt]`r`nqt-privacy-ask=0`r`nqt-updates-notif=0`r`n[core]`r`nmetadata-network-access=0`r`n")
    }
    if (Test-Path "$pf\7-Zip\7zFM.exe") {                 # Archive gehen mit 7-Zip auf (Zip kann Windows selbst)
        RegStandard 'HKLM:\SOFTWARE\Classes\7-Zip.Archiv\shell\open\command' "`"$pf\7-Zip\7zFM.exe`" `"%1`""
        RegStandard 'HKLM:\SOFTWARE\Classes\7-Zip.Archiv\DefaultIcon' "$pf\7-Zip\7z.dll,0"
        foreach ($e in '.7z', '.rar', '.tar', '.gz', '.tgz', '.bz2', '.xz', '.arj', '.lzh') { RegStandard "HKLM:\SOFTWARE\Classes\$e" '7-Zip.Archiv' }
    }
    Get-ScheduledTask -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -match 'GoogleUpdate|GoogleUpdater|Adobe Acrobat Update|MicrosoftEdgeUpdate' } |
        Disable-ScheduledTask -ErrorAction SilentlyContinue | Out-Null
    Get-Service -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^(gupdate|gupdatem|GoogleUpdater|AdobeARMservice|edgeupdate|edgeupdatem|MozillaMaintenance)' } |
        ForEach-Object { Stop-Service $_.Name -Force -ErrorAction SilentlyContinue; Set-Service $_.Name -StartupType Disabled -ErrorAction SilentlyContinue }
    Remove-Item $lager -Recurse -Force -ErrorAction SilentlyContinue
    Set-Content -Path "$Ordner\ausgestattet" -Value $Ausstattung
    Remove-Item "$Ordner\ausstatten.stand" -ErrorAction SilentlyContinue
    Add-Content -Path $log -Value "$(Get-Date -Format s) fertig"
}
if ($Ausstatten) {                         # der Prozess fuer das Ausstatten (Zustand startet ihn), danach ist er fertig
    Set-Content -Path "$Ordner\ausstatten.pid" -Value $PID
    try { Ausstatten } finally { Remove-Item "$Ordner\ausstatten.pid" -ErrorAction SilentlyContinue }
    exit
}
# Wie weit das Ausstatten ist: bereit, oder richtet:<was gerade> (laeuft es nicht und ist nicht fertig: starten, hoechstens zweimal,
# danach eben ohne: dann steht im Log, was fehlt)
function Zustand {
    $p = Get-Item "$Ordner\ausstatten.pause" -ErrorAction SilentlyContinue   # liegengeblieben (WEITER kam nie): nach 30 min geht es weiter
    if ($p -and ((Get-Date) - $p.LastWriteTime).TotalMinutes -gt 30) { Remove-Item $p.FullName -ErrorAction SilentlyContinue }
    if ([string](Get-Content "$Ordner\ausgestattet" -ErrorAction SilentlyContinue | Select-Object -First 1) -eq "$Ausstattung") { return 'bereit' }
    $lauf = [int](Get-Content "$Ordner\ausstatten.pid" -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($lauf -and (Get-Process -Id $lauf -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -eq 'powershell' })) {
        $f = Get-Item "$Ordner\ausstatten.stand" -ErrorAction SilentlyContinue
        $t = if ($f) { "$(Get-Content $f.FullName -ErrorAction SilentlyContinue | Select-Object -First 1)".Split(' ', 4) } else { @() }
        if ($t.Count -ge 4 -and $t[0] -eq 'pause') { return "pausiert:$($t[1])/$($t[2])/$($t[3])/" }
        if ($t.Count -ge 4) {                  # "<nr> <von> <Rest zu Beginn> <was>": die Restzeit laeuft seit dem Schreiben weiter
            $r = [Math]::Max(5, [int]$t[2] - [int]((Get-Date) - $f.LastWriteTime).TotalSeconds)
            return "richtet:$($t[0])/$($t[1])/$r/$($t[3] -replace '\s', '_')"
        }
        return 'richtet:' + ($t -join '_')
    }
    $v = "$(Get-Content "$Ordner\ausstatten.versuche" -ErrorAction SilentlyContinue | Select-Object -First 1)".Split(' ')   # "<Ausstattung> <Versuche>"
    $versuche = if ($v[0] -eq "$Ausstattung" -and $v.Count -gt 1) { [int]$v[1] } else { 0 }
    if ($versuche -ge 2) { return 'bereit' }
    Set-Content -Path "$Ordner\ausstatten.versuche" -Value "$Ausstattung $($versuche + 1)"
    $q = Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$Ordner\wartung.ps1`"", '-Ausstatten' -WindowStyle Hidden -PassThru
    Set-Content -Path "$Ordner\ausstatten.pid" -Value $q.Id
    'richtet:Start'
}

# Zwischenablage: was in Windows kopiert wird, geht als KOPIERT an das Hilfsprogramm (die Seite gibt es dem PC, wenn man dort
# einfuegt). Nur ausserhalb eines Laufs, hoechstens jede Sekunde nachgesehen. Was vom PC kam (ABLAGE), ist nicht neu
$script:Ablage = $null; $script:AblageZeit = [DateTime]::MinValue
function AblagePruefen {
    if (((Get-Date) - $script:AblageZeit).TotalMilliseconds -lt 900) { return }
    $script:AblageZeit = Get-Date
    try { $t = [string](Get-Clipboard -Raw -ErrorAction Stop) } catch { return }
    if ($null -eq $script:Ablage) { $script:Ablage = $t; return }        # beim Start: was schon drin ist, ist nicht neu
    if ($t -ne $script:Ablage) {
        $script:Ablage = $t
        if ($t.Length -gt 0 -and $t.Length -le 1000000) { Zeile ('KOPIERT ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($t))) }
    }
}

try { [void][WartungHilfe]::Bildschirm(1920, 1080) } catch { }
[WartungZeiger]::An()
# Wacht der saubere Stand auf, ist es fuer Windows auf einmal Stunden oder Tage spaeter, und es holt alles nach, was in der Zeit faellig
# war: Wartung, Reste von Windows Update, Store, OneDrive, Fehlerberichte, Geraetezaehlung. Eine Minute lang startete dann kein Programm.
# Diese Aufgaben sind darum aus (einmal, steht dann mit im sauberen Stand). Ueber COM: WMI haengt in genau dieser Minute auch
function Ruhe {
    if ([string](Get-Content "$Ordner\ruhe" -ErrorAction SilentlyContinue | Select-Object -First 1) -eq '2') { return }
    $m = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Schedule\Maintenance'
    if (-not (Test-Path $m)) { New-Item $m -Force | Out-Null }; Set-ItemProperty $m -Name MaintenanceDisabled -Value 1 -Type DWord -ErrorAction SilentlyContinue
    $d = New-Object -ComObject Schedule.Service; $d.Connect(); $aus = 0
    foreach ($o in 'UpdateOrchestrator', 'WindowsUpdate', 'WaaSMedic', 'InstallService', 'PushToInstall', 'Servicing', 'Application Experience', 'Device Information', 'Customer Experience Improvement Program',
        'Windows Error Reporting', 'Feedback\Siuf', 'Flighting\FeatureConfig', 'Flighting\OneSettings', 'DiskDiagnostic', 'DiskCleanup', 'DiskFootprint', 'Defrag', 'Maintenance', 'Maps', '.NET Framework',
        'CloudExperienceHost', 'Subscription', 'License Manager', 'Shell', 'StateRepository', 'Chkdsk', 'Diagnosis', 'Power Efficiency Diagnostics', 'RetailDemo', 'Speech', 'SettingSync', 'Sysmain', 'MemoryDiagnostic') {
        try { foreach ($t in $d.GetFolder("\Microsoft\Windows\$o").GetTasks(1)) { try { if ($t.Enabled) { $t.Enabled = $false; $aus++ } } catch { } } } catch { }
    }
    try { foreach ($t in $d.GetFolder('\').GetTasks(1)) { if ($t.Name -match '^(OneDrive|MicrosoftEdgeUpdate|GoogleUpdate)') { try { $t.Enabled = $false; $aus++ } catch { } } } } catch { }
    # InventorySvc zaehlt nach jedem Aufwachen eine Minute lang alle Programme (ein Kern voll, Defender liest mit)
    foreach ($s in 'wuauserv', 'UsoSvc', 'WaaSMedicSvc', 'DiagTrack', 'InventorySvc') { Stop-Service $s -Force -NoWait -ErrorAction SilentlyContinue; Set-Service $s -StartupType Disabled -ErrorAction SilentlyContinue }
    Set-Content -Path "$Ordner\ruhe" -Value 2
    Add-Content -Path "$Ordner\ausstatten.log" -Value "$(Get-Date -Format s) Ruhe: $aus Aufgaben aus"
}
try { Ruhe } catch { }
[void](Zustand)                            # fehlt das Ausstatten noch: gleich anfangen, nicht erst beim ersten PING
while ($true) {
    try {
        Verbinden
        Zeile "BEREIT $Fassung $(Laufzeit) $(Zustand)"
        if ($script:Offen) { foreach ($z in $script:Offen) { Zeile $z }; $script:Offen = $null }
        while ($true) {
            $z = $script:L.Zeile(500)
            if ($null -eq $z) { AblagePruefen; continue }
            if ($z -eq 'PING') { Zeile "PONG $Fassung $(Laufzeit) $(Zustand)"; continue }
            if ($z -like 'ZEIT *') { Set-Date -Date ([DateTimeOffset]::FromUnixTimeSeconds([long]$z.Substring(5)).LocalDateTime) | Out-Null; Zeile "PONG $Fassung $(Laufzeit) $(Zustand)"; continue }
            if ($z -eq 'TRENNEN') { Trennen; Start-Sleep -Seconds 4; break }
            if ($z -like 'BILD *') {              # das Fenster auf der Seite hat diese Groesse: passende Aufloesung, dann ist die Schrift lesbar
                $t = $z.Split(' ')
                try { Zeile ('BILD ' + [WartungHilfe]::Passend([int]$t[1], [int]$t[2])) } catch { Zeile 'BILD ?' }
                continue
            }
            if ($z -eq 'PAUSE') { Set-Content -Path "$Ordner\ausstatten.pause" -Value 1; Zeile "PONG $Fassung $(Laufzeit) $(Zustand)"; continue }   # eine Analyse will nicht warten
            if ($z -like 'AKTIVIEREN*') {         # Windows mit dem eigenen Schluessel aktivieren (Pro). Antwort: AKTIV <1 aktiviert, sonst 0> <Text>
                $k = $z.Substring(10).Trim()
                $win = "ApplicationID='55c92734-d682-4d71-983e-d6ec3f16059f' AND PartialProductKey IS NOT NULL"
                try {
                    if ($k) {
                        $dienst = Get-CimInstance SoftwareLicensingService
                        Invoke-CimMethod -InputObject $dienst -MethodName InstallProductKey -Arguments @{ ProductKey = $k } -ErrorAction Stop | Out-Null
                        Invoke-CimMethod -InputObject $dienst -MethodName RefreshLicenseStatus -ErrorAction SilentlyContinue | Out-Null
                    }
                    $l = Get-CimInstance SoftwareLicensingProduct -Filter $win | Select-Object -First 1
                    if ($l -and $l.LicenseStatus -ne 1) { Invoke-CimMethod -InputObject $l -MethodName Activate -ErrorAction Stop | Out-Null }
                    $l = Get-CimInstance SoftwareLicensingProduct -Filter $win | Select-Object -First 1
                    $t = "$([int]($l.LicenseStatus -eq 1)) $($l.Name) ($($l.LicenseStatus))"
                } catch {
                    $t = "0 Fehler 0x{0:X8}: {1}" -f $_.Exception.HResult, $_.Exception.Message
                }
                Zeile ('AKTIV ' + ($t -replace '\s+', ' '))
                continue
            }
            if ($z -eq 'SOFT') {
                $t = try { Software | ConvertTo-Json -Depth 4 -Compress } catch { '{}' }
                Zeile ('SOFT ' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($t)))
                continue
            }
            if ($z -eq 'WEITER') { Remove-Item "$Ordner\ausstatten.pause" -ErrorAction SilentlyContinue; Zeile "PONG $Fassung $(Laufzeit) $(Zustand)"; continue }
            if ($z -eq 'AGENT') {                 # eine neue Fassung von mir: speichern, neu starten, dieser hier geht
                $neu = Base64Lesen
                try { (Get-Item "$Ordner\wartung.ps1").IsReadOnly = $false } catch { }   # von der CD kam sie schreibgeschuetzt
                try { [IO.File]::WriteAllBytes("$Ordner\wartung.ps1", [byte[]]$neu) } catch { Zeile ('FEHLER Agent: ' + ($_.Exception.Message -replace '\s+', ' ')); continue }
                Trennen
                Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "`"$Ordner\wartung.ps1`""
                exit
            }
            if ($z -eq 'ABLAGE') {                # vom PC eingefuegt: in die Zwischenablage, gleich danach drueckt die Seite Strg+V
                $t = [Text.Encoding]::UTF8.GetString((Base64Lesen))
                $script:Ablage = $t
                try { Set-Clipboard -Value $t -ErrorAction Stop } catch { }
                Zeile 'ERHALTEN'
                continue
            }
            if ($z -like 'DATEI *') {             # vom PC hineingezogen: nach Downloads, gibt es den Namen schon, mit (1), (2) ...
                $name = [IO.Path]::GetFileName($z.Substring(6)) -replace '[\\/:*?"<>|]', '_'
                if (-not $name) { $name = 'datei' }
                $ziel = Join-Path $Proben $name; $n = 1
                while (Test-Path -LiteralPath $ziel) { $ziel = Join-Path $Proben ('{0} ({1}){2}' -f [IO.Path]::GetFileNameWithoutExtension($name), $n++, [IO.Path]::GetExtension($name)) }
                $x = $script:L.Datei($ziel)
                if ($x) { Zeile ('FEHLER ' + ($x -replace '\s+', ' ')) } else { Zeile ('DA ' + (Split-Path $ziel -Leaf)) }
                continue
            }
            if ($z -like 'PROBE *' -or $z -like 'LINK *') {
                $t = $z.Split(' '); $link = $t[0] -eq 'LINK'
                $sek = [int]$t[$(if ($link) { 1 } else { 2 })]       # 0: ohne Grenze, bis STOPP
                if ($sek -ne 0) { $sek = [Math]::Max(10, [Math]::Min(86400, $sek)) }
                $o = $t[$(if ($link) { 2 } else { 3 })]
                $opt = @{}
                if ($o) { try { $opt = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($o)) | ConvertFrom-Json } catch { } }
                if ($link) { $pfad = Browser ([string]$opt.browser) }
                else {
                    $name = [IO.Path]::GetFileName($t[1])
                    $ort = switch ([string]$opt.ort) { 'temp' { $env:TEMP } 'desktop' { [Environment]::GetFolderPath('Desktop') } 'appdata' { $env:APPDATA } 'benutzer' { $env:USERPROFILE }
                        'dokumente' { [Environment]::GetFolderPath('MyDocuments') } 'windows' { $env:SystemRoot } 'c' { "$env:SystemDrive\" } default { $Proben } }
                    $pfad = Join-Path $ort $name
                    $x = $script:L.Datei($pfad)
                    if ($x) { Zeile ('FEHLER ' + ($x -replace '\s+', ' ')); continue }
                    Unblock-File $pfad -ErrorAction SilentlyContinue
                }
                Zeile 'ERHALTEN'
                try { $bericht = Analyse $pfad $sek $opt | ConvertTo-Json -Depth 6 -Compress }
                catch { $bericht = @{ fehler = ($_.Exception.Message -replace '\s+', ' ') } | ConvertTo-Json -Compress }
                $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bericht))
                $zeilen = New-Object System.Collections.Generic.List[string]
                $zeilen.Add('BERICHT')
                for ($i = 0; $i -lt $b64.Length; $i += 4096) { $zeilen.Add($b64.Substring($i, [Math]::Min(4096, $b64.Length - $i))) }
                $zeilen.Add('ENDE')
                $script:Offen = $zeilen                # reisst es ab: geht gleich nach dem naechsten Verbinden hinaus
                if ($script:L) { try { foreach ($l in $zeilen) { Zeile $l }; $script:Offen = $null; continue } catch { } }
                Trennen
                break
            }
        }
    } catch { Trennen; Start-Sleep -Seconds 2 }
}
'''
ANALYSE_SYSMON = r'''<!-- Glappa-Analyse: Sysmon zeichnet alles auf, was ein Programm tun kann (gefiltert wird erst im Bericht, nach dem Baum der
     Prozesse, die auf das Programm zurueckgehen). Nur das Laden von Modulen bleibt aus (zehntausende Ereignisse), und Zugriffe
     auf andere Prozesse nur auf lsass.exe (Passwoerter auslesen). Geloeschte Dateien werden gemeldet, nicht aufbewahrt. -->
<Sysmon schemaversion="4.90">
  <HashAlgorithms>sha256,md5</HashAlgorithms>
  <CheckRevocation>false</CheckRevocation>
  <DnsLookup>false</DnsLookup>
  <EventFiltering>
    <RuleGroup name="alles" groupRelation="or">
      <ProcessCreate onmatch="exclude" />
      <FileCreateTime onmatch="exclude" />
      <NetworkConnect onmatch="exclude" />
      <ProcessTerminate onmatch="exclude" />
      <DriverLoad onmatch="exclude" />
      <ImageLoad onmatch="include" />
      <CreateRemoteThread onmatch="exclude" />
      <RawAccessRead onmatch="exclude" />
      <ProcessAccess onmatch="include">
        <TargetImage condition="end with">lsass.exe</TargetImage>
      </ProcessAccess>
      <FileCreate onmatch="exclude" />
      <RegistryEvent onmatch="exclude" />
      <FileCreateStreamHash onmatch="exclude" />
      <PipeEvent onmatch="exclude" />
      <WmiEvent onmatch="exclude" />
      <DnsQuery onmatch="exclude" />
      <FileDelete onmatch="include" />
      <ClipboardChange onmatch="include" />
      <ProcessTampering onmatch="exclude" />
      <FileDeleteDetected onmatch="exclude" />
      <FileBlockExecutable onmatch="include" />
      <FileBlockShredding onmatch="include" />
      <FileExecutableDetected onmatch="exclude" />
    </RuleGroup>
  </EventFiltering>
</Sysmon>
'''
# Mit Konto (Windows einrichten, Dein Konto): ein lokales Konto (Administrator), das Setup fragt dann nicht nach einem
# Microsoft-Konto. Das Passwort steht kodiert darin, wie es der System Image Manager schreibt (Base64 von UTF-16 mit "Password"
# dahinter): das ist keine Verschluesselung, darum ist die Antwort-CD nur fuer den Benutzer lesbar und nach dem Setup weg.
# Lizenz und Datenschutz fragt das Setup weiter selbst.
KONTO = '''
  <settings pass="oobeSystem">
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <OOBE>
        <HideOnlineAccountScreens>true</HideOnlineAccountScreens>
        <HideLocalAccountScreen>true</HideLocalAccountScreen>
      </OOBE>
      <UserAccounts>
        <LocalAccounts>
          <LocalAccount wcm:action="add">
            <Name>{name}</Name>
            <DisplayName>{name}</DisplayName>
            <Group>Administrators</Group>
            <Password><Value>{passwort}</Value><PlainText>false</PlainText></Password>
          </LocalAccount>
        </LocalAccounts>
      </UserAccounts>{anmelden}
    </component>
  </settings>'''
ANMELDEN = '''
      <AutoLogon>
        <Enabled>true</Enabled>
        <Username>{name}</Username>
        <Password><Value>{passwort}</Value><PlainText>false</PlainText></Password>
        <LogonCount>9999999</LogonCount>
      </AutoLogon>'''
RECHNER = '''
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <ComputerName>{rechner}</ComputerName>
    </component>'''
PRUEFUNG = '''
      <RunSynchronous>{befehle}
      </RunSynchronous>'''
ORDNER = os.environ.get('GLAPPA_VM_ORDNER', 'glappa-vms')
SYS, DEV = os.environ.get('GLAPPA_SYS', '/sys'), os.environ.get('GLAPPA_DEV', '/dev')   # zum Testen ein nachgebautes sysfs   # ein anderer Ordner: ein zweites Hilfsprogramm zum Testen, das die echten VMs nicht sieht
TLS = ssl.create_default_context()
if WIN:                                  # nur die Wurzeln von Windows: daneben liegen oft abgelaufene
    TLS = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    for cert, kind, _ in ssl.enum_certificates('ROOT'):
        if kind == 'x509_asn':
            try:
                TLS.load_verify_locations(cadata=cert)
            except ssl.SSLError:
                pass


def lauf(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0, **kw)


def holen(url, timeout=30, ab=0):
    """ab: erst ab diesem Byte (ein abgebrochener Download geht dort weiter)"""
    kopf = {'User-Agent': 'glappa-vm', **({'Range': f'bytes={ab}-'} if ab else {})}
    return urllib.request.urlopen(urllib.request.Request(url, headers=kopf), timeout=timeout, context=TLS)


def lesen(url):
    """Eine kleine Textdatei. Manche Server packen sie mit gzip, auch ungefragt"""
    with holen(url, 15) as r:
        b = r.read()
    return (gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b).decode('utf-8', 'replace')


def ram_hier():
    """MB Arbeitsspeicher dieses Rechners"""
    if WIN:
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [('l', ctypes.c_ulong), ('last', ctypes.c_ulong), ('ram', ctypes.c_ulonglong)] + [(f'x{i}', ctypes.c_ulonglong) for i in range(6)]
        m = M()
        m.l = ctypes.sizeof(M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.ram >> 20
    if sys.platform == 'darwin':
        return int(lauf(['sysctl', '-n', 'hw.memsize']).stdout or 0) >> 20
    return int(re.search(r'MemTotal:\s+(\d+)', open('/proc/meminfo').read())[1]) >> 10


def win_kerne():
    """Windows: die Kerne dieses PCs als [(logische CPUs des Kerns, Leistungsklasse)], nur Prozessorgruppe 0 (bis 64 Threads).
    Die Leistungsklasse (EfficiencyClass) ist bei P-Kernen hoeher als bei E-Kernen (Intel ab der 12. Generation), sonst ueberall 0."""
    import ctypes
    k32, n = ctypes.windll.kernel32, ctypes.c_ulong(0)
    k32.GetLogicalProcessorInformationEx(0, None, ctypes.byref(n))          # 0: RelationProcessorCore. Erst fragen, wie viel Platz es braucht
    puffer = ctypes.create_string_buffer(n.value or 1)
    if not n.value or not k32.GetLogicalProcessorInformationEx(0, puffer, ctypes.byref(n)):
        return []
    b, o, out = puffer.raw, 0, []
    while o + 8 <= n.value:
        art, groesse = struct.unpack_from('<II', b, o)
        if groesse < 8:
            break
        # SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX: Relationship, Size, dann PROCESSOR_RELATIONSHIP: Flags, EfficiencyClass,
        # Reserved[20], GroupCount, GROUP_AFFINITY[] (Mask 64 Bit, Group, Reserved)
        if art == 0 and groesse >= 48 and struct.unpack_from('<H', b, o + 30)[0]:
            maske, gruppe = struct.unpack_from('<QH', b, o + 32)
            if gruppe == 0:
                out.append(([c for c in range(64) if maske >> c & 1], b[o + 9]))
        o += groesse
    return out


def win_pinnen(pid, vcpus, kerne, rest):
    """CPU-Pinning fuer QEMU unter Windows (WHPX): vcpus [(Kern der VM, Thread-ID)], der k-te auf kerne[k], alle anderen Threads von
    QEMU auf rest. Threads, die QEMU spaeter anlegt, duerfen wieder ueberall hin. Liefert [[Kern der VM, Kern des PCs]], die geklappt haben."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.windll.kernel32

    class T(ctypes.Structure):
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ThreadID', wintypes.DWORD), ('th32OwnerProcessID', wintypes.DWORD),
                    ('tpBasePri', wintypes.LONG), ('tpDeltaPri', wintypes.LONG), ('dwFlags', wintypes.DWORD)]
    k32.OpenThread.restype, k32.OpenThread.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.SetThreadAffinityMask.restype, k32.SetThreadAffinityMask.argtypes = ctypes.c_size_t, (wintypes.HANDLE, ctypes.c_size_t)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CreateToolhelp32Snapshot.restype, k32.CreateToolhelp32Snapshot.argtypes = wintypes.HANDLE, (wintypes.DWORD, wintypes.DWORD)
    k32.Thread32First.argtypes = k32.Thread32Next.argtypes = (wintypes.HANDLE, ctypes.POINTER(T))
    maske = lambda cs: sum(1 << c for c in cs if c < 64)

    def setze(tid, m):
        h = k32.OpenThread(0x0060, False, tid)        # THREAD_SET_INFORMATION | THREAD_QUERY_INFORMATION
        if not h:
            return False
        try:
            return bool(k32.SetThreadAffinityMask(h, m))
        finally:
            k32.CloseHandle(h)
    eigen = {tid for _, tid in vcpus}
    if rest and maske(rest):
        snap = k32.CreateToolhelp32Snapshot(4, 0)      # TH32CS_SNAPTHREAD: alle Threads des Systems, darunter die von QEMU
        if snap and snap != ctypes.c_void_p(-1).value:
            t = T()
            t.dwSize = ctypes.sizeof(T)
            ok = k32.Thread32First(snap, ctypes.byref(t))
            while ok:
                if t.th32OwnerProcessID == pid and t.th32ThreadID not in eigen:
                    setze(t.th32ThreadID, maske(rest))
                ok = k32.Thread32Next(snap, ctypes.byref(t))
            k32.CloseHandle(snap)
    fest = []
    for k, (index, tid) in enumerate(vcpus):
        ziel = kerne[k % len(kerne)]
        if ziel < 64 and setze(tid, maske([ziel])):
            fest.append([index, ziel])
    return fest


class Wirt:
    """Wo QEMU laeuft: hier, oder unter Windows in WSL, weil es dort KVM gibt.
    ordner: wie Python ihn sieht, qordner: wie QEMU ihn sieht."""
    def __init__(self):
        self.wsl, self.qemu, self.img, self.accel, self.hinweis = False, None, None, None, ''
        self.kerne, self.ram = os.cpu_count() or 2, ram_hier()
        self.ordner = self.qordner = os.path.join(os.path.expanduser('~'), ORDNER)
        w = self.wsl_pruefen() if WIN else None
        exe = shutil.which('qemu-system-x86_64') or (WIN and next((p for p in (r'C:\Program Files\qemu\qemu-system-x86_64.exe',) if os.path.exists(p)), None))
        if w and w['kvm']:
            self.mit_wsl(w, 'kvm')
        elif exe and WIN and self.whpx(exe):
            self.qemu, self.img, self.accel = exe, os.path.join(os.path.dirname(exe), 'qemu-img.exe'), 'whpx'
        elif exe and not WIN:
            self.qemu, self.img = exe, shutil.which('qemu-img')
            self.accel = 'kvm' if os.access('/dev/kvm', os.R_OK | os.W_OK) else \
                'hvf' if sys.platform == 'darwin' and os.uname().machine == 'x86_64' else 'tcg'
            if self.accel == 'tcg' and os.path.exists('/dev/kvm'):
                self.hinweis = 'KVM ist da, aber gesperrt: sudo usermod -aG kvm $USER, dann neu anmelden.'
        elif w:
            self.mit_wsl(w, 'tcg')
            if w['dev']:
                self.hinweis = f'KVM ist in WSL da, aber gesperrt. Einmal in PowerShell: wsl -u root usermod -aG kvm {w["user"]}'
        elif exe:
            self.qemu, self.img, self.accel = exe, os.path.join(os.path.dirname(exe), 'qemu-img.exe'), 'tcg'
            self.hinweis = 'Ohne WHPX rechnet QEMU langsam. Windows-Feature „Windows-Hypervisorplattform“ einschalten.'
        if not self.qemu:
            self.hinweis = 'QEMU fehlt. Linux: Paket qemu-system-x86. Windows: QEMU von qemu.org oder in WSL. Mac: brew install qemu.'
        os.makedirs(os.path.join(self.ordner, 'iso'), exist_ok=True) if self.qemu and not self.wsl else None
        # gemeinsame Zwischenablage: kann QEMU ab 6.1, aber nicht jedes ist damit gebaut
        self.ablage = bool(self.qemu) and 'qemu-vdagent' in lauf(self.cmd([self.qemu, '-chardev', 'help']), timeout=20).stdout

    def wsl_pruefen(self):
        if not shutil.which('wsl.exe'):
            return None
        r = lauf(['wsl.exe', '-e', 'sh', '-c', 'command -v qemu-system-x86_64; command -v qemu-img; [ -w /dev/kvm ] && echo kvm; '
                  '[ -e /dev/kvm ] && echo dev; nproc; awk "/MemTotal/ { print int(\\$2 / 1024) }" /proc/meminfo; id -un; '
                  f'mkdir -p ~/{ORDNER}/iso && wslpath -w ~/{ORDNER} && echo ~/{ORDNER}'], timeout=30)
        z = r.stdout.split('\n')
        if r.returncode or not z[0].startswith('/'):
            return None
        kvm = 'kvm' in z
        rest = [x for x in z[2:] if x and x not in ('kvm', 'dev')]
        return {'qemu': z[0], 'img': z[1], 'kvm': kvm, 'dev': 'dev' in z, 'kerne': int(rest[0]), 'ram': int(rest[1]), 'user': rest[2],
                'ordner': rest[3], 'qordner': rest[4]}

    def mit_wsl(self, w, accel):
        self.wsl, self.qemu, self.img, self.accel, self.user = True, w['qemu'], w['img'], accel, w['user']
        self.kerne, self.ram, self.ordner, self.qordner = w['kerne'], w['ram'], w['ordner'], w['qordner']

    def whpx(self, exe):
        """Laesst sich WHPX wirklich einschalten? Dafuer kurz eine leere Maschine starten."""
        try:
            r = lauf([exe, '-accel', 'whpx', '-machine', 'none', '-display', 'none', '-S', '-monitor', 'none'], timeout=4)
            return 'whpx' not in (r.stderr or '').lower()
        except subprocess.TimeoutExpired:
            return True                  # laeuft und wartet: geht

    def cmd(self, argv):
        return ['wsl.exe', '-e'] + argv if self.wsl else argv

    def q(self, *teile):
        return '/'.join((self.qordner,) + teile) if self.wsl or not WIN else os.path.join(self.qordner, *teile)

    def p(self, *teile):
        return os.path.join(self.ordner, *teile)


# ── Windows XP: Groessen fuer die einfache Grafikkarte ──
# XP hat fuer -vga std nur seinen eigenen Treiber, und der kann genau die Groessen, die im BIOS der Karte stehen (Tabelle vbe_modes in SeaBIOS,
# vgasrc/bochsvga.c: Nummer, Art, Breite, Hoehe, Bit, je Eintrag 14 Bytes). Die mit 15, 16 und 24 Bit ab 1152 Punkten braucht niemand: dort
# hinein kommen die gewuenschten, etwa genau die des Fensters. Den Rest fuellt ein Raster, damit auch andere Fenster fast ohne Rand aufgehen
RASTER = [(b, int(b / v)) for v in (1.55, 1.2, 1.9, 1.35, 1.7, 1) for b in (1024, 1184, 1344, 1536, 1728, 1920, 2176) if b / v < 1500]
def vgabios(rom, wuensche):
    rom = bytearray(rom)
    e = lambda i: struct.unpack_from('<HBxHHB', rom, i)
    gut = lambda i: 0 <= i <= len(rom) - 14 and 320 <= e(i)[2] <= 8192 and 200 <= e(i)[3] <= 4320 and e(i)[4] in (4, 8, 15, 16, 24, 32)
    i = next(i for i in range(len(rom) - 14) if e(i)[0] == 0x144 and e(i)[2:] == (1024, 768, 32))
    while gut(i - 14):
        i -= 14
    frei, da = [], set()
    while gut(i):
        art, b, h, bit = e(i)[1:]
        if bit == 32:
            da.add((b, h))
        elif b >= 1152 and bit > 8:
            frei.append(i)
        i += 14
    art = 6                                     # MM_DIRECT
    for b, h in [*wuensche, *RASTER]:
        b &= ~7
        if frei and (b, h) not in da and 640 <= b <= 4096 and 480 <= h <= 2400 and b * h * 4 <= 16 << 20:
            struct.pack_into('<BxHHB', rom, frei.pop(0) + 2, art, b, h, 32)
            da.add((b, h))
    rom[6] = 0
    rom[6] = -sum(rom) & 255                    # die Pruefsumme, sonst nimmt SeaBIOS es nicht
    return bytes(rom)


# ── Betriebssysteme: immer die neueste Fassung von der offiziellen Quelle, gegen ihre SHA-256 geprueft ──
# Je System: Server (der offizielle zuerst, dahinter Spiegel), Muster der Ordner je Fassung (None: es gibt nur die aktuelle),
# welche davon in Frage kommen, Datei mit den Pruefsummen, Name des Abbilds. Antwortet ein Server gerade nicht oder bricht
# mittendrin ab, geht es beim naechsten weiter, an derselben Stelle.
QUELLEN = {
    'mint': (['https://pub.linuxmint.io/stable/', 'https://mirrors.edge.kernel.org/linuxmint/stable/', 'https://ftp.fau.de/mint/iso/stable/',
              'https://mirror.netcologne.de/linuxmint/iso/stable/', 'https://mirrors.kernel.org/linuxmint/stable/'],
             r'href="(\d+(?:\.\d+)*)/"', None, 'sha256sum.txt', r'linuxmint-[\d.]+-xfce-64bit\.iso'),
    'ubuntu': (['https://releases.ubuntu.com/'], r'href="(\d\d\.04(?:\.\d+)?)/"', lambda v: int(v[:2]) % 2 == 0,   # nur LTS: gerades Jahr, April
               'SHA256SUMS', r'ubuntu-[\d.]+-desktop-amd64\.iso'),
    'debian': (['https://cdimage.debian.org/debian-cd/current-live/amd64/iso-hybrid/'], None, None, 'SHA256SUMS', r'debian-live-[\d.]+-amd64-xfce\.iso'),
}
nummern = lambda v: [int(x) for x in re.findall(r'\d+', v)]

# Grafikkarten und Kerne aus dem sysfs (S, D davor gesetzt). Eine Zeile "I <IOMMU-Gruppen> <memlock>", dann je Karte "K adresse|hersteller|
# treiber|gruppe|mitglieder (adresse;klasse;treiber,...)|boot_vga|bildschirm an|darf /dev/vfio/gruppe|name"
KARTEN_SKRIPT = r'''echo "I $(ls $S/kernel/iommu_groups 2>/dev/null | wc -l) $(ulimit -l)"
for d in $S/bus/pci/devices/*; do
  k=$(cat $d/class 2>/dev/null) || continue
  case $k in 0x03*) ;; *) continue;; esac
  a=${d##*/}; t=-; g=-; m=; an=0; z=0
  [ -e $d/driver ] && t=$(basename "$(readlink $d/driver)")
  [ -e $d/iommu_group ] && g=$(basename "$(readlink $d/iommu_group)")
  if [ "$g" != - ]; then for x in $S/kernel/iommu_groups/$g/devices/*; do b=${x##*/}; y=-; [ -e $S/bus/pci/devices/$b/driver ] && y=$(basename "$(readlink $S/bus/pci/devices/$b/driver)"); m="$m$b;$(cat $S/bus/pci/devices/$b/class 2>/dev/null);$y,"; done; fi
  for c in $d/drm/card*/card*-*/status; do [ "$(cat $c 2>/dev/null)" = connected ] && an=1; done
  [ "$g" != - ] && [ -r $D/vfio/$g ] && [ -w $D/vfio/$g ] && z=1
  n=$(lspci -s ${a#0000:} 2>/dev/null | cut -d: -f3- | sed 's/^ //')
  echo "K $a|$(cat $d/vendor 2>/dev/null)|$t|$g|$m|$(cat $d/boot_vga 2>/dev/null || echo 0)|$an|$z|$n"
done'''
# Der Zaehler fuer den Datenverkehr einer VM (zaehlen()): liest die beiden Spiegel von QEMU, zaehlt die Bytes der Pakete und
# schreibt jede Sekunde "ab auf" in die Datei. Gibt es die Anschluesse eine Minute lang nicht mehr, ist die VM aus und er endet.
ZAEHLER = r'''import os, socket, struct, sys, threading, time
summe = [0, 0]
# Mitschnitt fuer die Analyse-VM (Turbo.analyse_los): gibt es MITSCHNITT.an, kommt jedes Paket beider Richtungen in MITSCHNITT (pcap)
mit, an, schreib = (sys.argv[5] if len(sys.argv) > 5 else ''), [False], threading.Lock()
pcap, voll = [None], [0]
GRENZE = 1 << 30                               # ein langer Lauf (Video im Browser) wuerde sonst GB gross: danach nichts mehr
AGENT = bytes((10, 0, 2, 5))                   # der Agent der Analyse-VM spricht ueber das Netz: das gehoert nicht in den Mitschnitt
def merk(paket):
    t = paket[12:14]
    if t == b'\x08\x00' and AGENT in (paket[26:30], paket[30:34]) or t == b'\x08\x06' and AGENT in (paket[28:32], paket[38:42]):
        return
    with schreib:
        if pcap[0] and voll[0] < GRENZE:
            t = time.time()
            pcap[0].write(struct.pack('<IIII', int(t), int(t % 1 * 1e6), len(paket), len(paket)) + paket)
            voll[0] += 16 + len(paket)
def lies(port, k):
    fehlt = 0
    while fehlt < 60:
        try:
            if port.isdigit():
                s = socket.create_connection(('127.0.0.1', int(port)), 3)
            else:                              # eine VM im Kaefig: ihr Unix-Socket in .ID.lauf
                s = socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect(port)
        except OSError:
            fehlt += 1; time.sleep(1); continue
        s.settimeout(None)                     # ohne Verkehr kommt lange nichts: warten, nicht abbrechen
        fehlt, rest = 0, b''
        with s:
            while True:
                b = s.recv(1 << 18)
                if not b:
                    break
                rest += b
                i, n, dazu = 0, len(rest), 0
                while n - i >= 4:
                    l = int.from_bytes(rest[i:i + 4], 'big')
                    if n - i - 4 < l:
                        break
                    if an[0]:
                        merk(rest[i + 4:i + 4 + l])
                    dazu += l; i += 4 + l
                summe[k] += dazu; rest = rest[i:]
        time.sleep(0.5)
leser = [threading.Thread(target=lies, args=(p, k), daemon=True) for k, p in enumerate(sys.argv[2:4])]
for t in leser:
    t.start()
while any(t.is_alive() for t in leser):
    with open(sys.argv[4] + '.teil', 'w') as f:
        f.write('%d %d\n' % tuple(summe))
    os.replace(sys.argv[4] + '.teil', sys.argv[4])
    soll = bool(mit) and os.path.exists(mit + '.an')
    with schreib:
        if soll and not pcap[0]:
            pcap[0] = open(mit, 'wb')
            pcap[0].write(struct.pack('<IHHiIII', 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))
            voll[0] = 0
        elif not soll and pcap[0]:
            pcap[0].close(); pcap[0] = None
        an[0] = soll
    time.sleep(0.5)
'''
# Der Pfoertner einer VM im Kaefig (relais()). Ihr QEMU lauscht dann nicht mehr auf 127.0.0.1, sondern an Unix-Sockets in ihrem
# Ordner .ID.lauf, und den sieht keine andere VM. Die Ports davor (QMP, Bild, Draht, Dateien) haelt dieser Pfoertner, und er
# laesst nur durch, wer als Erstes ihren Schluessel schickt (eine Zeile). Der steht in .ID.relais, ausserhalb jedes Kaefigs.
# Bricht jemand aus seiner VM aus, teilt er sich mit den anderen zwar das Netz des Rechners, steuern kann er sie so aber nicht.
# Er oeffnet die Ports, sobald QEMU lauscht, und endet mit QEMU.
#   glappa-relais ID DATEI ORDNER PORT:NAME ...   DATEI: .ID.relais, ORDNER: .ID.lauf, NAME: der Unix-Socket darin
RELAIS = r'''import hmac, json, os, socket, sys, threading, time
i, ordner, paare = sys.argv[2], sys.argv[4], [p.split(':', 1) for p in sys.argv[5:]]
with open(sys.argv[3]) as f:
    schluessel = json.load(f)['schluessel'].encode()
muster = b'-name\0glappa-' + i.encode() + b'\0'

def qemu_da():
    for p in os.listdir('/proc'):
        try:
            with open('/proc/' + p + '/cmdline', 'rb') as f:
                if p.isdigit() and muster in f.read():
                    return True
        except OSError:
            pass
    return False

def weiter(a, b):
    try:
        while d := a.recv(1 << 18):
            b.sendall(d)
    except OSError:
        pass
    for s in (a, b):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

# Der Ton. Zeigt das eigene Fenster das Spiel (Bruecke, schirm.c), spielt es ihn gleich am PC selbst und haelt dafuer die Datei
# "hier" frisch. Solange bestellt der Pfoertner ihn beim Browser ab, sonst kaeme er doppelt. "weiche" sagt schirm.c, dass er das kann.
# Dazwischen darf er nur etwas sagen, wo eine Nachricht des Browsers zu Ende ist: der schickt immer ganze.
TON_FORM, TON_AN, TON_AUS = b'\xff\x01\x00\x02', b'\xff\x01\x00\x00', b'\xff\x01\x00\x01'

def hier():
    try:
        return abs(time.time() - os.stat(os.path.join(ordner, 'hier')).st_mtime) < 3
    except OSError:
        return False

def mit_ton(c, u):
    sperre, z = threading.Lock(), {'an': False, 'zu': False, 'form': False, 'ganz': True, 'da': True}
    def weiche():
        while z['da']:
            time.sleep(0.25)
            soll = z['an'] and hier()
            if soll == z['zu'] or not z['ganz']:
                continue
            with sperre:
                if not z['an']:
                    z['zu'] = False
                    continue
                try:
                    u.sendall(TON_AUS if soll else TON_AN)
                except OSError:
                    return
                z['zu'] = soll
    try:
        while d := c.recv(1 << 18):
            with sperre:
                u.sendall(d)
                z['ganz'] = len(d) < 60000
                if TON_FORM in d and not z['form']:
                    z['form'] = True
                    threading.Thread(target=weiche, daemon=True).start()
                if z['form'] and (an := max(d.rfind(TON_AN), -1)) != (aus := d.rfind(TON_AUS)):
                    z['an'], z['zu'] = an > aus, False
    except OSError:
        pass
    z['da'] = False
    for s in (c, u):
        try:
            s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

def bedienen(c, name):
    try:
        c.settimeout(10)
        z = b''
        while not z.endswith(b'\n') and len(z) < 200:     # einzeln: was danach kommt, gehoert schon QEMU
            d = c.recv(1)
            if not d:
                raise OSError
            z += d
        if not hmac.compare_digest(z.strip(), schluessel):
            raise OSError
        c.settimeout(None)
        c.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        u = socket.socket(socket.AF_UNIX)
        u.connect(os.path.join(ordner, name))
    except OSError:
        c.close()
        return
    threading.Thread(target=weiter, args=(u, c), daemon=True).start()
    (mit_ton if name == 'vnc' else weiter)(c, u)
    c.close()
    u.close()

def tuer(s, name):
    while True:
        c, _ = s.accept()
        threading.Thread(target=bedienen, args=(c, name), daemon=True).start()

ende = time.monotonic() + 120                    # QEMU legt seine Sockets beim Start an. Kommen sie nicht, startet es nicht
while not os.path.exists(os.path.join(ordner, paare[0][1])):
    if time.monotonic() > ende:
        sys.exit(1)
    time.sleep(0.1)
open(os.path.join(ordner, 'weiche'), 'w').close()
for port, name in paare:
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(('127.0.0.1', int(port)))
    s.listen(16)
    threading.Thread(target=tuer, args=(s, name), daemon=True).start()
weg = 0
while weg < 3:                                   # QEMU (oder sein Kaefig) laeuft noch?
    time.sleep(2)
    weg = 0 if qemu_da() else weg + 1
'''
# Die Abschottung einer VM (abschotten()). QEMUs NAT macht aus 10.0.2.2 den PC selbst (127.0.0.1): dort lauschen QMP, VNC und
# Draht aller VMs, und wer QMP hat, steuert QEMU und damit den PC. Darum gibt QEMU jedes Paket, das die VM ins Netz schickt,
# zuerst an diesen Filter (filter-redirector), und bei seinem NAT kommt nur an, was der Filter zurueckgibt. Laeuft er nicht,
# geht nichts durch. Gesperrt ist dieser PC (127.0.0.0/8, seine Adressen, unter WSL auch Windows), was QEMU der VM spielt
# (10.0.2.0/24, ausser DNS, DHCP und dem gemeinsamen Ordner), Docker und andere virtuelle Netze, link-local, Multicast;
# im Modus "zu" auch das lokale Netz, dann kommt sie nur ins Internet. Was keine neue Verbindung oeffnet, geht trotzdem durch:
# TCP ohne SYN (die Antworten in Verbindungen, die ueber offene Ports von aussen kamen), ICMPv6 (Nachbarn, Router).
#   glappa-filter AB EIN MODUS ERLAUBT EXTRA ZITTERN TOR   AB, EIN: Unix-Socket oder Port von QEMU. ERLAUBT: "10.0.2.4:445,...".
#   EXTRA: weitere Adressen dieses PCs, mit Komma. ZITTERN: hoechstens so viele ms haelt er jedes Paket zurueck (anonymes Linux).
#   TOR: die Datei .ID.tor. Gibt es sie, geht alles ueber den Tor-Router der VM (torweg(), Turbo.torweg_an).
#   Unter Windows ohne WSL laeuft dasselbe als Thread im Hilfsprogramm (laufen()).
FILTER = r'''import collections, json, os, random, socket, struct, sys, threading, time
NETZ4, ROUTER4, DNS4 = 0x0a000200, 0x0a000202, 0x0a000203          # was QEMU der VM spielt: 10.0.2.0/24, Router, DNS
DNS6 = bytes.fromhex('fec00000000000000000000000000003')
V4 = (bytes(10) + b'\xff\xff', bytes.fromhex('0064ff9b0000000000000000'))   # IPv4 in IPv6 verpackt: zaehlt wie IPv4
ROUTER_MAC = bytes.fromhex('52550a000202')                         # QEMUs Router, und der Tor-Router an seiner Stelle
AGENT4, AGENT_B = 0x0a000205, bytes((10, 0, 2, 5))                  # der Agent der Analyse-VM (guestfwd): geht immer an QEMU
I32, H16 = struct.Struct('>I').unpack_from, struct.Struct('>H').unpack_from
VIRTUELL = ('docker', 'br-', 'veth', 'virbr', 'vnet', 'lxc', 'lxd', 'cni', 'flannel', 'podman', 'vboxnet', 'vmnet')

def netz(text):
    a, _, b = text.partition('/')
    m = (0xffffffff << (32 - int(b or 32))) & 0xffffffff
    return I32(socket.inet_aton(a))[0] & m, m

IMMER = [netz(x) for x in ('0.0.0.0/8', '127.0.0.0/8', '169.254.0.0/16', '224.0.0.0/4', '240.0.0.0/4', '10.0.2.0/24')]
LAN = [netz(x) for x in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '100.64.0.0/10', '192.0.0.0/24', '198.18.0.0/15')]


class Regeln:
    def __init__(self, modus, erlaubt, extra):
        self.zu, self.extra, self.erlaubt = modus != 'lan', [x for x in extra.split(',') if x], set()
        for x in filter(None, erlaubt.split(',')):
            a, p = x.rsplit(':', 1)
            self.erlaubt.add((I32(socket.inet_aton(a))[0], int(p)))
        self.agent = any(d == AGENT4 for d, _ in self.erlaubt)
        self.laden()

    def laden(self):
        """Die Adressen dieses Rechners und seine Netze, alle 30 s neu (Docker legt Netze an, DHCP vergibt neue Adressen)"""
        netze, eigen4, eigen6 = IMMER + (LAN if self.zu else []), set(), set()
        for x in self.extra:
            try:
                (eigen6.add(socket.inet_pton(socket.AF_INET6, x.split('%')[0])) if ':' in x else eigen4.add(netz(x)[0]))
            except (OSError, ValueError):
                pass
        try:
            ip = None
            for z in open('/proc/net/fib_trie'):
                if '|--' in z:
                    ip = z.split()[-1]
                elif '/32 host LOCAL' in z and ip:
                    eigen4.add(netz(ip)[0])
        except (OSError, ValueError):
            pass
        try:
            wsl = 'microsoft' in open('/proc/sys/kernel/osrelease').read().lower()
            for z in open('/proc/net/route').read().splitlines()[1:]:
                t = z.split()
                ziel, gw, maske = (int.from_bytes(bytes.fromhex(x), 'little') for x in (t[1], t[2], t[7]))
                if t[0].startswith(VIRTUELL) or self.zu and not gw and maske and t[0] != 'lo':
                    netze.append((ziel & maske, maske))          # Docker und Co., im Modus zu auch jedes Netz, das direkt dranhaengt
                if wsl and not maske and gw:
                    eigen4.add(gw)                              # unter WSL ist der Router Windows, also dieser PC
        except (OSError, ValueError, IndexError):
            pass
        try:
            eigen6 |= {bytes.fromhex(z.split()[0]) for z in open('/proc/net/if_inet6')}
        except (OSError, ValueError):
            pass
        self.netze, self.eigen4, self.eigen6, self.c4, self.c6 = netze, eigen4, eigen6, {}, {}

    def sperre4(self, d):
        return d in self.eigen4 or any(d & m == n for n, m in self.netze)

    def sperre6(self, a):
        if a[:12] in V4:
            return self.sperre4(I32(a, 12)[0])
        return (a[:12] == bytes(12) or a[0] == 0xff or a[0] == 0xfe and a[1] >= 0x80 or a in self.eigen6     # ::1, Multicast, fe80::, fec0::
                or self.zu and a[0] & 0xfe == 0xfc)

    def frei(self, b, o, l):
        """Darf das Paket der VM (Ethernet, ab b[o], l Bytes) zu QEMU? Im Zweifel nicht"""
        if l < 14:
            return False
        t = H16(b, o + 12)[0]
        if t == 0x0800:
            if l < 34 or b[o + 14] >> 4 != 4:
                return False
            d = I32(b, o + 30)[0]
            v = self.c4.get(d)
            if v is None:
                if len(self.c4) > 65536:
                    self.c4.clear()
                v = self.c4[d] = self.sperre4(d)
            return not v or self.ausnahme4(b, o + 14, l - 14, d)
        if t == 0x86dd:
            if l < 54 or b[o + 14] >> 4 != 6:
                return False
            a = b[o + 38:o + 54]
            v = self.c6.get(a)
            if v is None:
                if len(self.c6) > 65536:
                    self.c6.clear()
                v = self.c6[a] = self.sperre6(a)
            return not v or self.ausnahme6(b, o + 14, l - 14, a)
        return t == 0x0806                                      # ARP

    def ausnahme4(self, b, o, l, d):
        """Das Ziel ist gesperrt. Durch darf nur, was dort keine neue Verbindung oeffnet, und was QEMU selbst beantwortet"""
        k = (b[o] & 15) * 4
        if k < 20 or l < k:
            return False
        p, frag = b[o + 9], H16(b, o + 6)[0]
        if p == 6:
            if frag & 0x3fff or l < k + 14:                     # TCP in Stuecken gibt es nicht, ausser jemand will an der Pruefung vorbei
                return False
            port, fl = H16(b, o + k + 2)[0], b[o + k + 13]
            if d == DNS4 and port == 53 or (d, port) in self.erlaubt:
                return True
            return not (fl & 2 and not fl & 16)                # SYN ohne ACK: daraus macht QEMU eine neue Verbindung
        if p == 17:
            if frag & 0x1fff:                                   # Rest eines zerlegten Pakets: der Anfang mit dem Port ist geprueft
                return d == DNS4
            if l < k + 8:
                return False
            port = H16(b, o + k + 2)[0]
            return d == DNS4 and port == 53 or port == 67 and d in (ROUTER4, 0xffffffff)   # DNS, DHCP
        return p == 1 and d & 0xffffff00 == NETZ4               # Ping an QEMU

    def ausnahme6(self, b, o, l, a):
        nh = b[o + 6]
        if nh == 58:                                            # ICMPv6: Nachbarn und Router finden, Ping
            return True
        if nh == 6 and l >= 54:
            if a == DNS6 and H16(b, o + 42)[0] == 53:
                return True
            return not (b[o + 53] & 2 and not b[o + 53] & 16)
        return nh == 17 and l >= 48 and a == DNS6 and H16(b, o + 42)[0] == 53


def verbinden(wo):
    for _ in range(240):                                        # bis QEMU lauscht, hoechstens eine Minute
        try:
            if wo.isdigit():
                s = socket.create_connection(('127.0.0.1', int(wo)), 3)
            else:
                s = socket.socket(socket.AF_UNIX)
                s.connect(wo)
            s.settimeout(None)
            for o in (socket.SO_RCVBUF, socket.SO_SNDBUF):
                s.setsockopt(socket.SOL_SOCKET, o, 4 << 20)
            return s
        except OSError:
            time.sleep(0.25)


def ganze(x):
    """Wie viele Bytes am Anfang von x ganze Pakete sind (4 Bytes Laenge, dann das Paket)"""
    i = 0
    while len(x) - i >= 4:
        l = I32(x, i)[0]
        if len(x) - i - 4 < l:
            break
        i += 4 + l
    return i


def fuer_agent(p):
    """Geht das Paket (mit Laenge davor) an den Agent der Analyse-VM, oder fragt es nach ihm (ARP)?"""
    t = p[16:18]
    return t == b'\x08\x00' and p[34:38] == AGENT_B or t == b'\x08\x06' and p[42:46] == AGENT_B


def vom_agent(p):
    t = p[16:18]
    return t == b'\x08\x00' and p[30:34] == AGENT_B or t == b'\x08\x06' and p[32:36] == AGENT_B


def torweg(datei, gw, agent=False):
    """Alles ueber Tor (Turbo.torweg_an im Hilfsprogramm): in DATEI steht, wo der Tor-Router der VM lauscht (gw, ein Netz wie
    -netdev stream: 4 Bytes Laenge, dann das Paket) und wo QEMU dem Filter gibt, was ihr NAT der VM schickt, und von ihm
    nimmt, was die VM bekommt (ab, ein: filter-redirector auf queue=tx). Solange es die Datei gibt, gehen die Pakete der VM an
    den Router statt an QEMUs NAT (gw[0]), was von dort kommt, an die VM, und was QEMUs NAT ihr schickt, faellt weg. Der
    Router spielt QEMUs Netz mit denselben Adressen: die VM merkt nichts vom Umschalten, nur offene Verbindungen reissen ab.
    agent: die Analyse-VM, ihr Agent spricht weiter ueber QEMU (AGENT4), dessen Pakete kommen also auch von dort zur VM.
    Gibt es die Datei, aber (noch) keinen Router, oder ist er weg, geht nichts hinaus (gw[0] False), auch nicht direkt.
    zu: ohne Internet, mit oder ohne Router; nur der Agent bleibt erreichbar (Turbo.netz)."""
    an, zu = None, False
    while True:
        try:
            with open(datei) as f:
                d = json.load(f)
        except ValueError:                          # wird gerade geschrieben: bis dahin bleibt alles, wie es ist
            time.sleep(0.1)
            continue
        except OSError:
            d = None
        if an and (not d or any(s.fileno() < 0 for s in an)):
            gw[0] = False
            for s in an:
                s.close()
            an = None
        if not an:
            gw[0] = False if d else None
        zu = bool(d and d.get('zu'))
        if d and not an and d.get('gw'):
            teile = [verbinden(str(d[k])) for k in ('gw', 'ab', 'ein')]
            if all(teile):
                an = teile
                g, a, e = teile
                schloss = threading.Lock()          # beide schreiben ganze Pakete an die VM, nie durcheinander

                def zur_vm():
                    rest = b''
                    try:
                        while b := g.recv(1 << 18):
                            rest = rest + b if rest else b
                            i = ganze(rest)
                            if i:
                                if not zu:
                                    with schloss:
                                        e.sendall(rest[:i])
                                rest = rest[i:]
                    except OSError:
                        pass
                    g.close()

                def weg_damit():
                    rest = b''
                    try:
                        while b := a.recv(1 << 18):
                            if not agent:
                                continue
                            rest = rest + b if rest else b
                            i = ganze(rest)
                            raus = b''.join(p for p in stuecke(rest[:i]) if vom_agent(p))
                            rest = rest[i:]
                            if raus:
                                with schloss:
                                    e.sendall(raus)
                    except OSError:
                        pass
                    a.close()
                threading.Thread(target=zur_vm, daemon=True).start()
                threading.Thread(target=weg_damit, daemon=True).start()
            else:
                for s in teile:
                    if s:
                        s.close()
        if an:
            gw[0] = False if zu else an[0]
        time.sleep(0.5)


def zum_router(gut):
    """Die Pakete der VM fuer den Tor-Router: jedes, das an eine einzelne Adresse geht, an seine. QEMUs NAT hat fuer jede
    seiner Adressen eine eigene (52:55 und die IP), die VM kennt noch die alten."""
    out = bytearray()
    for p in (p for s in gut for p in stuecke(s)):
        out += p if p[4] & 1 else p[:4] + ROUTER_MAC + p[10:]
    return bytes(out)


def stuecke(x):
    """Die einzelnen Pakete (4 Bytes Laenge, dann das Paket) in einem Stueck, wie es aus QEMU kommt"""
    i = 0
    while i < len(x):
        j = i + 4 + I32(x, i)[0]
        yield x[i:j]
        i = j


def laufen(ab, ein, modus, erlaubt='', extra='', zittern='', tor=''):
    """Lesen und Zurueckgeben in zwei Threads: QEMU schreibt AB, bevor es EIN wieder liest. Wartete das Lesen auf das
    Zurueckgeben, hingen beide. Staut es sich bei QEMU, gehen Pakete verloren wie in einem vollen Netz.
    zittern (ms): Jedes Paket wartet zufaellig bis zu so lange, bevor es hinausgeht, in der Reihenfolge, in der es kam. So
    sieht, wer die Leitung beobachtet, nicht genau den Takt, in dem der Browser sendet. Laenger als zittern wartet keins,
    auch nicht in einem Schwall: der Durchsatz bleibt."""
    r, a = Regeln(modus, erlaubt, extra), verbinden(ab)
    e = a and verbinden(ein)
    if not e:
        return
    raus, platz, menge = collections.deque(), threading.Condition(), [0]
    z, zufall, zuletzt = min(max(int(zittern or 0), 0), 500) / 1000, random.SystemRandom(), [0.0]
    # solange alles ueber Tor geht: der Router der VM (torweg), False: er fehlt gerade, nichts geht hinaus
    gw = [False if tor and os.path.exists(tor) else None]
    if tor:
        threading.Thread(target=torweg, args=(tor, gw, r.agent), daemon=True).start()

    def zurueck():
        while True:
            with platz:
                platz.wait_for(lambda: raus)
                if z:                                           # (Zeitpunkt, Paket): alles, was dran ist
                    jetzt = time.monotonic()
                    while raus[0] is not None and raus[0][0] > jetzt:
                        platz.wait(raus[0][0] - jetzt)
                        jetzt = time.monotonic()
                    teile = []
                    while raus and (raus[0] is None or raus[0][0] <= jetzt):
                        x = raus.popleft()
                        teile.append(x and x[1])
                    menge[0] -= sum(len(x) for x in teile if x)
                else:
                    teile, menge[0] = list(raus), 0
                    raus.clear()
            ende = teile[-1] is None
            try:
                e.sendall(b''.join(teile[:-1] if ende else teile))
            except OSError:
                ende = True
            if ende:
                return e.close()
    threading.Thread(target=zurueck, daemon=True).start()
    rest, neu = b'', time.monotonic() + 30
    try:
        while b := a.recv(1 << 18):
            rest = rest + b if rest else b
            i, n, von, gut = 0, len(rest), 0, []
            while n - i >= 4:
                l = I32(rest, i)[0]
                if l > 70000:
                    raise OSError('aus dem Takt')
                if n - i - 4 < l:
                    break
                if not r.frei(rest, i + 4, l):
                    if von < i:
                        gut.append(rest[von:i])
                    von = i + 4 + l
                i += 4 + l
            if von < i:
                gut.append(rest[von:i])
            rest = rest[i:]
            if gut and gw[0] is not None:
                zum = gut
                if r.agent:                                     # der Agent der Analyse-VM: weiter ueber QEMU
                    alle = [p for s in gut for p in stuecke(s)]
                    zum, gut = [p for p in alle if not fuer_agent(p)], [p for p in alle if fuer_agent(p)]
                else:
                    gut = []
                try:
                    if zum and gw[0]:
                        gw[0].sendall(zum_router(zum))
                except (OSError, AttributeError):
                    pass
            if gut and menge[0] < 32 << 20:
                with platz:
                    if z:
                        t = time.monotonic()
                        for x in (p for s in gut for p in stuecke(s)):
                            zuletzt[0] = max(zuletzt[0], t + zufall.random() * z)
                            raus.append((zuletzt[0], x))
                    else:
                        raus.extend(gut)
                    menge[0] += sum(map(len, gut))
                    platz.notify()
            if time.monotonic() > neu:
                r.laden()
                neu = time.monotonic() + 30
    except OSError:
        pass
    a.close()
    with platz:
        raus.append(None)
        platz.notify()


if __name__ == '__main__':
    try:
        os.setsid()
    except (AttributeError, OSError):
        pass
    laufen(*sys.argv[2:9])
'''


def sperre_argumente(ab, ein):
    """Was QEMU fuer den Filter braucht (FILTER): zwei Anschluesse, Unix-Sockets oder Ports auf 127.0.0.1"""
    adr = lambda x: f'host=127.0.0.1,port={x}' if x.isdigit() else f'path={x}'
    return ['-chardev', f'socket,id=sperre-ab,{adr(ab)},server=on,wait=off', '-chardev', f'socket,id=sperre-ein,{adr(ein)},server=on,wait=off',
            '-object', 'filter-redirector,id=sperre,netdev=netz,queue=rx,outdev=sperre-ab,indev=sperre-ein']


# Je CPU: Nummer, ihre Geschwister (Hyperthreading), hoechster Takt
TOPO_SKRIPT =r'''for c in $S/devices/system/cpu/cpu[0-9]*; do [ -e $c/topology/thread_siblings_list ] || continue; echo "${c##*cpu} $(cat $c/topology/thread_siblings_list) $(cat $c/cpufreq/cpuinfo_max_freq 2>/dev/null || echo 0)"; done'''


def quelle(art):
    """([urls], sha256, dateiname) des Abbilds, die urls in der Reihenfolge, in der man es versucht"""
    if art in FERTIG:
        name = f'{art}-{FERTIG[art][0]}.tar'
        return [FERTIG_VON + name], FERTIG[art][1], name
    if art == 'virtio':
        return [TREIBER[3]], TREIBER[1], TREIBER[0]
    if art == 'windows-eval':                  # die Analyse-VM (WINDOWS_EVAL)
        return [WINDOWS_EVAL[3]], WINDOWS_EVAL[1], WINDOWS_EVAL[0]
    server, ordner, nur, summen, muster = QUELLEN[art]
    fehler = ValueError('nichts gefunden')
    for i, s in enumerate(server):
        try:
            v = max({v for v in re.findall(ordner, lesen(s)) if not nur or nur(v)}, key=nummern) + '/' if ordner else ''
            for z in lesen(s + v + summen).splitlines():
                m = re.fullmatch(r'([0-9a-f]{64})\s+\*?(' + muster + ')', z.strip())
                if m:
                    return [x + v + m[2] for x in server[i:] + server[:i]], m[1], m[2]
        except (OSError, ValueError, http.client.HTTPException) as e:     # dieser antwortet gerade nicht: der naechste
            fehler = e
    raise fehler


def agent_fassung():
    """Welche Fassung des Agents (ANALYSE_AGENT) dieses Hilfsprogramm mitbringt"""
    return int(re.search(r'^\$Fassung = (\d+)', ANALYSE_AGENT, re.M)[1])


# Mesa hebt uebersetzte Shader auf und raeumt das beim Beenden in der falschen Reihenfolge weg: QEMU stuerzte dann ab ("corrupted double-linked
# list"), auch beim Ausprobieren der Karte (karte), und so hatte unter Linux keine VM 3D. Ohne diesen Vorrat endet es sauber (24 von 24 Mal)
MESA_UM = ['MESA_SHADER_CACHE_DISABLE=true']


def pci_name(ordner):
    """Name einer Karte aus der Liste der PCI-Geraete (pci.ids), die jedes Linux mitbringt: 'Intel UHD Graphics 770'. Sonst nur der Hersteller"""
    try:
        h, g = (open(f'{ordner}/{n}').read().strip()[2:].lower() for n in ('vendor', 'device'))
    except OSError:
        return 'Grafikkarte'
    kurz = {'8086': 'Intel', '1002': 'AMD', '10de': 'NVIDIA'}.get(h, '')
    for f in ('/usr/share/misc/pci.ids', '/usr/share/hwdata/pci.ids'):
        try:
            with open(f, encoding='utf-8', errors='replace') as d:
                drin = False
                for z in d:
                    if z[:1] not in '\t#\n':
                        drin = z.startswith(h + ' ')
                        kurz = kurz or (z[6:].strip() if drin else '')
                    elif drin and z.startswith(f'\t{g} '):
                        n = z.strip()[len(g):].strip()
                        n = re.search(r'\[(.+)\]', n)[1] if re.search(r'\[(.+)\]', n) else n
                        return n if n.lower().startswith(kurz.lower()) else f'{kurz} {n}'
        except OSError:
            pass
    return (kurz + ' Grafik').strip()


def rgb_png(b, h, px):
    """Ein PNG aus b x h Punkten zu je drei Bytes (rot, gruen, blau)"""
    zeilen = b''.join(b'\0' + px[y * b * 3:(y + 1) * b * 3] for y in range(h))
    teil = lambda t, x: struct.pack('>I', len(x)) + t + x + struct.pack('>I', zlib.crc32(t + x))
    return b'\x89PNG\r\n\x1a\n' + teil(b'IHDR', struct.pack('>IIBBBBB', b, h, 8, 2, 0, 0, 0)) + teil(b'IDAT', zlib.compress(zeilen, 6)) + teil(b'IEND', b'')


def abbild_lies(img, datei, fmt, ab, n):
    """n Bytes ab Stelle ab aus einem VM-Abbild, wie die VM sie sieht. Aendert nichts"""
    a, e = ab // 512, (ab + n + 511) // 512
    with tempfile.NamedTemporaryFile() as z:
        subprocess.run([img, 'dd', '-U', '-f', fmt, '-O', 'raw', 'bs=512', f'skip={a}', f'count={e}', f'if={datei}', f'of={z.name}'], check=True, capture_output=True, timeout=60)
        with open(z.name, 'rb') as q:
            return q.read()[ab - a * 512:][:n]


def ntfs_stand(img, datei, fmt='qcow2'):
    """Die NTFS-Partitionen in einem Abbild: [{log: [(Stelle, Laenge)] ihres Protokolls ($LogFile), fassung ('1.1', '2.0', 'leer'), sauber:
    ordentlich abgemeldet, nichts mehr nachzuholen}]. ValueError oder Fehler von qemu-img: nicht zu lesen"""
    def satz(b):                             # die letzten zwei Bytes jedes Sektors stehen in der Liste vorn
        b, (u, n) = bytearray(b), struct.unpack('<HH', b[4:8])
        for i in range(1, n):
            if b[i * 512 - 2:i * 512] != b[u:u + 2]:
                raise ValueError('kaputter Satz')
            b[i * 512 - 2:i * 512] = b[u + i * 2:u + i * 2 + 2]
        return bytes(b)

    def attribut(b, art):
        o = struct.unpack('<H', b[20:22])[0]
        while (a := struct.unpack('<I', b[o:o + 4])[0]) != 0xffffffff:
            n = struct.unpack('<I', b[o + 4:o + 8])[0]
            if a == art:
                return b[o:o + n]
            if not n:
                break
            o += n
        raise ValueError('Attribut fehlt')
    kopf, out = abbild_lies(img, datei, fmt, 0, 34 * 512), []
    if kopf[512:520] == b'EFI PART':
        teile = [struct.unpack('<Q', kopf[k + 32:k + 40])[0] * 512 for k in range(1024, 1024 + 128 * 128, 128) if kopf[k:k + 16] != bytes(16)]
    else:
        teile = [struct.unpack('<I', kopf[k + 8:k + 12])[0] * 512 for k in range(446, 510, 16) if kopf[k + 4]]
    for ab in teile:
        b = abbild_lies(img, datei, fmt, ab, 512)
        if b[3:11] != b'NTFS    ':
            continue
        cl = struct.unpack('<H', b[11:13])[0] * (b[13] if b[13] <= 128 else 1 << 256 - b[13])
        g = struct.unpack('<b', b[64:65])[0]
        g = 1 << -g if g < 0 else g * cl
        m = abbild_lies(img, datei, fmt, ab + struct.unpack('<Q', b[48:56])[0] * cl, 4 * g)
        a, log, lcn = attribut(satz(m[2 * g:3 * g]), 0x80), [], 0
        o = struct.unpack('<H', a[32:34])[0]
        while a[o]:                          # Datei 2 ist das Protokoll: wo seine Stuecke liegen
            k, w = a[o] & 15, a[o] >> 4
            lcn += int.from_bytes(a[o + 1 + k:o + 1 + k + w], 'little', signed=True)
            log.append((ab + lcn * cl, int.from_bytes(a[o + 1:o + 1 + k], 'little') * cl))
            o += 1 + k + w
        v = attribut(satz(m[3 * g:4 * g]), 0x70)      # Datei 3: steht dort "muss geprueft werden"?
        schmutz = struct.unpack('<H', v[struct.unpack('<H', v[20:22])[0] + 10:][:2])[0] & 1
        r, seiten = abbild_lies(img, datei, fmt, log[0][0], 8192), []
        for q in (r[:4096], r[4096:]):
            if q[:4] == b'RSTR':
                q = satz(q)
                lsn, _, _, offen, art = struct.unpack('<QHHHH', q[struct.unpack('<H', q[24:26])[0]:][:16])
                seiten.append((lsn, '%d.%d' % struct.unpack('<HH', q[28:30] + q[26:28]), offen == 0xffff or bool(art & 2)))
        leer = r == b'\xff' * 8192            # frisch: legt das naechste Windows neu an
        neu = [q for q in seiten if q[0] == max(seiten)[0]]        # es gibt zwei Seiten, die mit der hoeheren Nummer gilt. Im Zweifel: nicht sauber
        out.append({'log': log, 'fassung': 'leer' if leer else neu[0][1] if neu else '', 'sauber': not schmutz and (leer or len(seiten) == 2 and all(q[2] for q in neu))})
    return out


def stand_kennung(text):
    """Woran man sieht, ob ein sauberer Stand (Schnappschuss mit Arbeitsspeicher) zur Hardware einer laufenden VM passt: ihre
    QEMU-Argumente (ab -name) ohne Pfade, Ports und Medien, dazu welches QEMU. text: die Argumente mit Leerzeichen dazwischen"""
    q = re.search(r'qemu-[0-9a-f]{12}', text)
    t = text[text.find('-name glappa-'):] if '-name glappa-' in text else text
    t = re.sub(r'(?:path|file)=[^,\s]*|unix:\S*|tcp:127\.0\.0\.1:\S*|127\.0\.0\.1:\d+\S*|port=\d+|-loadvm \S+|-incoming \S+|-serial \S+', '', t)
    return hashlib.sha256(((q[0] if q else 'qemu') + ' ' + ' '.join(t.split())).encode()).hexdigest()[:16]


def entropie(b):
    """Shannon-Entropie in Bit je Byte (0 bis 8): ueber 7,2 ist es meist gepackt oder verschluesselt"""
    if not b:
        return 0.0
    n, z = len(b), collections.Counter(b)
    return round(-sum(c / n * math.log2(c / n) for c in z.values()), 2)


def notbericht(a, opt, warum):
    """Der Bericht, wenn Windows keinen schickt (Stopp, waehrend er entstand, oder er hing): aus dem, was die Live-Ansicht hat (Sysmon:
    Prozesse, Dateien, Registry, Netz, DNS, Eingriffe). Was nur Windows am Ende weiss (Process Monitor, Defender, Signatur, abgelegte
    Dateien mit Hash), fehlt. Netz, Ruf und Datei kommen wie sonst dazu (analyse_lauf)"""
    live, st = a.get('live', []), a.get('start') or {}
    proz = {e.get('g'): e for e in live if e.get('t') == 'p' and e.get('g')}
    von = lambda t: [e for e in live if e.get('t') == t]
    zeit = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t)) if t else ''
    link = (opt or {}).get('link', '')
    return {
        'fassung': 0, 'abgebrochen': warum,
        'probe': {'name': a.get('name', ''), 'pfad': st.get('bild', ''), 'groesse': a.get('groesse', 0), 'link': link, 'browser': (opt or {}).get('browser', '') if link else '',
                  'sha256': str(a.get('sha256', '')).upper(), 'md5': str(a.get('md5', '')).upper(), 'gestartet': bool(st.get('ok')) if st else None,
                  'fehler': st.get('fehler', ''), 'pid': st.get('pid', 0), 'signatur': '', 'signiert': ''},
        'start': zeit(a.get('gestartet')), 'ende': zeit(a.get('auswertung') or time.time()),
        'sekunden': int((a.get('auswertung') or time.time()) - (a.get('gestartet') or time.time())), 'einstellungen': opt or {},
        'prozesse': [{'zeit': e.get('z'), 'pid': e.get('pid'), 'eltern': e.get('ppid'), 'guid': e.get('g'), 'elternguid': e.get('pg'), 'bild': e.get('bild'),
                      'befehl': e.get('befehl'), 'stufe': e.get('stufe'), 'elternbild': e.get('eltern'), 'vomprogramm': bool(e.get('eigen')), 'benutzer': e.get('benutzer'), 'firma': e.get('firma'),
                      'beschreibung': e.get('text'), 'version': e.get('version'), 'hashes': e.get('hashes')} for e in proz.values()],
        'beendet': [{'zeit': e.get('z'), 'pid': proz[e['g']].get('pid'), 'bild': proz[e['g']].get('bild'), 'g': e['g']} for e in von('e') if proz.get(e.get('g'), {}).get('eigen')],
        'dateien': [{'zeit': e.get('z'), 'art': e.get('art'), 'pfad': e.get('pfad'), 'prozess': e.get('bild'), 'g': e.get('g')} for e in von('d')],
        'registry': [{'zeit': e.get('z'), 'art': e.get('art'), 'schluessel': e.get('schluessel'), 'wert': e.get('wert'), 'prozess': e.get('bild'), 'g': e.get('g')} for e in von('r')],
        'verbindungen': [{'zeit': e.get('z'), 'protokoll': e.get('protokoll'), 'ziel': e.get('ziel'), 'name': e.get('name'), 'port': e.get('port'), 'prozess': e.get('bild'), 'g': e.get('g')} for e in von('n')],
        'dns': [{'zeit': e.get('z'), 'frage': e.get('frage'), 'antwort': e.get('antwort'), 'prozess': e.get('bild'), 'g': e.get('g')} for e in von('q')],
        'fremdnetz': [{'zeit': e.get('z'), 'pid': e.get('pid'), 'prozess': e.get('bild'), 'ziel': e.get('ziel'), 'port': e.get('port'), 'protokoll': e.get('protokoll')}
                      for e in von('w') if e.get('ziel')],
        'fremddns': [{'zeit': e.get('z'), 'pid': e.get('pid'), 'prozess': e.get('bild'), 'frage': e.get('frage'), 'antwort': e.get('antwort')} for e in von('w') if e.get('frage')],
        'eingriffe': [{'zeit': e.get('z'), 'art': e.get('art'), 'von': e.get('von'), 'ziel': e.get('ziel'), 'g': e.get('g')} for e in von('x')],
        'klicks': [{'zeit': e.get('z'), 'prozess': e.get('bild'), 'pid': e.get('pid'), 'fenster': e.get('fenster'), 'knopf': e.get('knopf')} for e in von('k')],
        'pipes': [], 'wmi': [], 'aufrufe': [], 'aufrufzahlen': {}, 'funde': [], 'aktiv': {}, 'abgelegt': [], 'defender': [], 'ereignisarten': {},
    }


def datei_lesen(b):
    """Was in einer Datei steckt, ohne sie auszufuehren (wie die statische Analyse bei any.run): Art, Entropie, bei Windows-Programmen
    (PE) Maschine, Zeitstempel, Oberflaeche, Abschnitte mit Entropie, eingebundene DLLs und Funktionen, .NET, Signatur, Anhang"""
    out = {'groesse': len(b), 'entropie': entropie(b[:16 << 20])}
    kopf = b[:8]
    out['art'] = ('Windows-Programm (PE)' if kopf[:2] == b'MZ' else 'ZIP (auch docx, xlsx, jar, apk)' if kopf[:4] == b'PK\x03\x04' else
                  'PDF' if kopf[:4] == b'%PDF' else 'Office-Dokument (alt), MSI' if kopf == bytes.fromhex('d0cf11e0a1b11ae1') else 'RTF' if kopf[:5] == b'{\\rtf' else
                  'Verknuepfung (LNK)' if kopf[:4] == b'L\0\0\0' else 'ISO-Abbild' if b[0x8001:0x8006] == b'CD001' else 'RAR' if kopf[:4] == b'Rar!' else
                  '7-Zip' if kopf[:6] == b"7z\xbc\xaf'\x1c" else 'Skript oder Text' if all(32 <= c < 127 or c in (9, 10, 13) for c in b[:512]) else 'unbekannt')
    if kopf[:2] != b'MZ' or len(b) < 0x40:
        return out
    try:
        u16, u32, u64 = (lambda o: struct.unpack_from('<H', b, o)[0]), (lambda o: struct.unpack_from('<I', b, o)[0]), (lambda o: struct.unpack_from('<Q', b, o)[0])
        pe = u32(0x3c)
        if b[pe:pe + 4] != b'PE\0\0':
            return out
        c = pe + 4
        maschine, nab, zeit, opt_n, merk = u16(c), u16(c + 2), u32(c + 4), u16(c + 16), u16(c + 18)
        o = c + 20
        plus = u16(o) == 0x20b
        dirs = o + (112 if plus else 96)
        ndirs = u32(o + (108 if plus else 92))
        verz = lambda k: (u32(dirs + 8 * k), u32(dirs + 8 * k + 4)) if k < ndirs else (0, 0)
        abschnitte, a0 = [], o + opt_n
        for k in range(min(nab, 96)):
            x = a0 + 40 * k
            name = b[x:x + 8].rstrip(b'\0').decode('latin-1')
            vg, va, rg, rp, ch = u32(x + 8), u32(x + 12), u32(x + 16), u32(x + 20), u32(x + 36)
            abschnitte.append({'name': name, 'adresse': va, 'groesse': vg, 'roh': rg, 'versatz': rp, 'entropie': entropie(b[rp:rp + rg]),
                               'rechte': ('r' if ch & 0x40000000 else '-') + ('w' if ch & 0x80000000 else '-') + ('x' if ch & 0x20000000 else '-')})

        def datei(rva):
            for a in abschnitte:
                if a['adresse'] <= rva < a['adresse'] + max(a['groesse'], a['roh']):
                    return rva - a['adresse'] + a['versatz']
            return None

        def text(off, n=256):
            e = b.find(b'\0', off, off + n)
            return b[off:e if e >= 0 else off + n].decode('latin-1')
        importe, zahl = [], 0
        ia = datei(verz(1)[0]) if verz(1)[0] else None
        while ia is not None and ia + 20 <= len(b) and len(importe) < 80 and zahl < 4000:
            thunks, nm, erst = u32(ia), u32(ia + 12), u32(ia + 16)
            if not nm:
                break
            dll, funktionen = text(datei(nm) or 0, 128), []
            t = datei(thunks or erst)
            while t is not None and t + 8 <= len(b) and len(funktionen) < 500:
                w = u64(t) if plus else u32(t)
                if not w:
                    break
                if w >> (63 if plus else 31):
                    funktionen.append('#%d' % (w & 0xffff))
                else:
                    f = datei(w & 0x7fffffff)
                    funktionen.append(text(f + 2, 128) if f is not None else '?')
                t += 8 if plus else 4
            zahl += len(funktionen)
            importe.append({'dll': dll, 'funktionen': funktionen})
            ia += 20
        ende = max((a['versatz'] + a['roh'] for a in abschnitte), default=len(b))
        sig = verz(4)
        out['pe'] = {'maschine': {0x14c: 'x86 (32 Bit)', 0x8664: 'x64', 0xaa64: 'ARM64', 0x1c4: 'ARM'}.get(maschine, hex(maschine)),
                     'zeit': zeit, 'dll': bool(merk & 0x2000), 'oberflaeche': {2: 'Fenster', 3: 'Konsole', 1: 'Treiber'}.get(u16(o + 68), str(u16(o + 68))),
                     'abschnitte': abschnitte, 'importe': importe, 'dotnet': bool(verz(14)[0]), 'signiert': bool(sig[0] and sig[1]),
                     'anhang': max(0, len(b) - ende - (sig[1] if sig[0] >= ende else 0))}
    except (struct.error, IndexError, TypeError):
        pass
    return out


def dns_name(d, o, tiefe=0):
    """Ein DNS-Name ab d[o], auch mit Verweisen: (Name, wo es danach weitergeht)"""
    teile = []
    while o < len(d) and tiefe < 20:
        n = d[o]
        if n == 0:
            return '.'.join(teile), o + 1
        if n & 0xc0 == 0xc0:
            if o + 1 >= len(d):
                break
            return '.'.join(teile + [dns_name(d, ((n & 0x3f) << 8) | d[o + 1], tiefe + 1)[0]]).strip('.'), o + 2
        teile.append(d[o + 1:o + 1 + n].decode('latin-1'))
        o += 1 + n
    return '.'.join(teile), o


def richtige_endung(name, b):
    """Der Name mit der Endung, die zum Inhalt passt (wie "Change extension to valid" bei any.run): ohne sie oeffnet Windows
    eine Datei nicht oder mit dem falschen Programm"""
    art = datei_lesen(b[:1 << 22])
    endung = {'PDF': '.pdf', 'RTF': '.rtf', 'Verknuepfung (LNK)': '.lnk', 'ISO-Abbild': '.iso', 'RAR': '.rar', '7-Zip': '.7z'}.get(art['art'])
    if art['art'].startswith('Windows-Programm'):
        endung = '.dll' if art.get('pe', {}).get('dll') else '.exe'
    elif art['art'].startswith('ZIP'):
        endung = '.docx' if b'word/' in b[:1 << 20] else '.xlsx' if b'xl/' in b[:1 << 20] else '.pptx' if b'ppt/' in b[:1 << 20] else '.jar' if b'META-INF/' in b[:1 << 20] else '.zip'
    elif art['art'].startswith('Office'):
        k = b[:1 << 21]
        endung = '.doc' if 'WordDocument'.encode('utf-16-le') in k else '.xls' if 'Workbook'.encode('utf-16-le') in k else '.ppt' if 'PowerPoint'.encode('utf-16-le') in k else '.msi'
    if not endung or name.lower().endswith(endung) or endung == '.exe' and name.lower().endswith(('.scr', '.com', '.cpl')):
        return name
    stamm = name.rsplit('.', 1)[0] if '.' in name[1:] and len(name.rsplit('.', 1)[1]) <= 4 else name
    return (stamm or 'probe') + endung


# Wege ins Netz fuer einen Lauf der Analyse-VM (weg_setzen). direkt ohne Mitlesen braucht keinen Router
WEGE = ('direkt', 'tor', 'proxy', 'vpn', 'falsch')


def weg_pruefen(art, text):
    """Ein eigener Weg (Proxy oder VPN), den man auf der Seite eingibt: (Text, wie er gespeichert wird, Ziel zum Anzeigen) oder ValueError"""
    text = str(text).strip().replace('\r', '')
    hier = ('localhost', '0.0.0.0', '[::1]')
    if art == 'proxy':
        m = re.fullmatch(r'(?:(socks5h?|http)://)?(?:([^\s:@/]{1,255}):([^\s@/]{0,255})@)?([\w.-]{1,253})(?::(\d{1,5}))?/?', text)
        if not m or m[5] and not 0 < int(m[5]) < 65536:
            raise ValueError('So sieht ein Proxy aus: socks5://name:passwort@adresse:port (oder http://…, Name und Passwort nur, wenn er sie verlangt).')
        if m[4].lower() in hier or m[4].startswith('127.'):
            raise ValueError('Einen Proxy auf diesem PC selbst erreicht die Analyse-VM nicht, sie ist von ihm abgeschottet.')
        art2 = 'http' if m[1] == 'http' else 'socks5'
        port = m[5] or ('8080' if art2 == 'http' else '1080')
        q = lambda x: urllib.parse.quote(urllib.parse.unquote(x), safe='')
        return f'{art2}://' + (f'{q(m[2])}:{q(m[3])}@' if m[2] else '') + f'{m[4]}:{port}', f'{art2} {m[4]}:{port}'
    if art == 'vpn':
        k = {}
        for z in text.split('\n'):
            z = re.split(r'[#;]', z, maxsplit=1)[0].strip()
            a, _, b = z.partition('=')
            if b:
                k.setdefault(a.strip().lower(), b.strip())
        if '[interface]' not in text.lower() or '[peer]' not in text.lower() or not all(k.get(x) for x in ('privatekey', 'address', 'publickey', 'endpoint')):
            raise ValueError('Das ist keine WireGuard-Konfiguration (Datei .conf mit [Interface] und [Peer], PrivateKey, Address, PublicKey, Endpoint).')
        if text.lower().count('[peer]') > 1:
            raise ValueError('Die Konfiguration hat mehrere [Peer], es geht nur einer.')
        if not re.fullmatch(r'(?:[\w.-]{1,253}|\[[0-9a-fA-F:]+\]):\d{1,5}', k['endpoint']) or k['endpoint'].startswith('['):
            raise ValueError('Der Endpoint muss ein Name oder eine IPv4-Adresse mit Port sein.')
        return text, k['endpoint']
    raise ValueError('Das kenne ich nicht.')


class Wegprotokoll:
    """Was der Router der Analyse-VM meldet (_docker/glappa-torweg/weg, je Zeile ein JSON): sein Zertifikat, wo er herauskommt, jede
    mitgelesene Anfrage, die Schluessel fuer Wireshark, und wer unser Zertifikat ablehnte. lesen() liest weiter, wo es aufhoerte"""
    def __init__(self, pfad):
        self.pfad, self.o, self.rest, self.ca, self.ausgang, self.web, self.schluessel, self.pins = pfad, 0, b'', '', None, [], [], []

    def lesen(self):
        try:
            with open(self.pfad, 'rb') as f:
                f.seek(self.o)
                b = f.read()
        except OSError:
            return self
        self.o += len(b)
        *zeilen, self.rest = (self.rest + b).split(b'\n')
        for z in zeilen:
            try:
                e = json.loads(z)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            t = e.pop('t', '')
            if t == 'ca':
                self.ca = ''.join(str(e.get('pem', '')).split('-----')[2:3]).replace('\n', '')
            elif t == 'ausgang':
                self.ausgang = {'ip': str(e.get('ip', ''))[:45], 'land': str(e.get('land', ''))[:2]}
            elif t == 'key':
                self.schluessel.append(str(e.get('z', '')))
            elif t == 'pin' and len(self.pins) < 500:
                self.pins.append(e)
            elif t == 'web' and len(self.web) < 6000:
                self.web.append(e)
        return self

    def dazu(self, netz, kurz=False):
        """Das Netz aus dem Mitschnitt, dazu, was der Router entschluesselt hat: statt "HTTPS, verschluesselt" jede Anfrage mit Adresse und
        Antwort. kurz: fuer die Live-Ansicht, die es alle anderthalb Sekunden holt, nur der Anfang der Inhalte"""
        if not (self.web or self.pins or self.ausgang):
            return netz
        da = {(w.get('sni') or '', w.get('ziel')) for w in self.web}
        web = [w for w in netz['web'] if w['art'] == 'HTTP' or ((w.get('host') or '').lower(), w.get('ziel')) not in da]
        neu = netz_kurz({'web': self.web[-600:]})['web'] if kurz else self.web
        return {**netz, 'web': sorted(web + neu, key=lambda w: w.get('zeit') or 0)[-900 if kurz else 0:], 'pins': self.pins}


def http_text(kopf, b, n):
    """Der Anfang eines HTTP-Rumpfs als Text (ausgepackt: chunked, gzip); was keiner ist, als Hexzahlen (wie lesbar() in glappa-torweg/weg)"""
    if re.search(rb'\nTransfer-Encoding: *chunked', kopf, re.I):
        roh, b = b, b''
        while (m := re.match(rb'([0-9a-fA-F]{1,8})[^\r\n]*\r\n', roh)) and int(m[1], 16):
            b, roh = b + roh[m.end():m.end() + int(m[1], 16)], roh[m.end() + int(m[1], 16) + 2:]
    if m := re.search(rb'\nContent-Encoding: *([\w-]+)', kopf, re.I):
        if m[1].lower() != b'gzip':
            return ''
        try:
            b = zlib.decompressobj(31).decompress(b, 8192)
        except zlib.error:
            return ''
    for k in range(4):                          # nicht mitten in einem Zeichen aufhoeren
        try:
            t = b[:n - k if len(b) > n else len(b) - k].decode()
            if not re.search('[\x00-\x08\x0b\x0c\x0e-\x1f]', t):
                return t
            break
        except UnicodeDecodeError:
            pass
    t = b[:n]                                   # fast nur lesbare Zeichen: Text in der alten Kodierung von Windows
    if len(t) > 7 and len(re.findall(rb'[\x20-\x7e\t\r\n]', t)) >= 0.85 * len(t) and not re.search(rb'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', t):
        return t.decode('cp1252', 'replace')
    return 'hex:' + b[:256].hex() if b else ''


def netz_kurz(netz):
    """Fuer die Live-Ansicht, die es alle anderthalb Sekunden holt: von den Inhalten nur der Anfang, ohne Kopfzeilen"""
    return {**netz, 'web': [{**{k: v for k, v in w.items() if k != 'kopf'}, **{k: str(w[k])[:300] for k in ('rumpf', 'inhalt') if w.get(k)}} for w in netz['web']]}


def mitschnitt_lesen(pfad):
    return Mitschnitt(pfad).lesen().ergebnis()


class Mitschnitt:
    """Was im Mitschnitt (pcap, Ethernet) einer Analyse steht: DNS-Fragen und -Antworten, Verbindungen (TCP, UDP) mit Bytes,
    Webseiten (HTTP: Methode, Host, Pfad, Antwort des Servers; HTTPS: Name aus dem TLS-Hallo). Von der VM aus gesehen (ihre
    Adressen 10.0.2.x). lesen() liest weiter, wo es zuletzt aufhoerte: so geht es auch, waehrend der Mitschnitt noch waechst."""
    def __init__(self, pfad, gast='10.0.2.'):
        self.pfad, self.gast, self.o, self.pakete, self.dns, self.verb, self.web, self.offen = pfad, gast, 0, 0, {}, {}, [], {}

    def lesen(self):
        try:
            with open(self.pfad, 'rb') as d:
                d.seek(self.o)
                b = d.read()
        except OSError:
            return self
        o = 0
        if not self.o:
            if len(b) < 24 or b[:4] != b'\xd4\xc3\xb2\xa1':
                return self
            o = 24
        while o + 16 <= len(b):
            ts, _, n, _ = struct.unpack_from('<IIII', b, o)
            if o + 16 + n > len(b):
                break                           # das Paket kommt erst noch ganz
            self.pakete += 1
            try:
                self.paket(b[o + 16:o + 16 + n], ts)
            except (struct.error, IndexError, ValueError, OSError):
                pass
            o += 16 + n
        self.o += o
        return self

    def ergebnis(self):
        return {'pakete': self.pakete,
                'dns': sorted(({**e, 'typen': sorted(e['typen']), 'antworten': sorted(e['antworten'])} for e in self.dns.values()), key=lambda e: e['zeit']),
                'verbindungen': sorted(self.verb.values(), key=lambda v: v['zeit']), 'web': self.web[:500]}

    def paket(self, f, ts):
        if len(f) < 34:
            return
        dns, verb, web = self.dns, self.verb, self.web
        typ, k = struct.unpack_from('>H', f, 12)[0], 14
        if typ == 0x8100:
            typ, k = struct.unpack_from('>H', f, 16)[0], 18
        if typ == 0x0800 and len(f) >= k + 20:
            ihl, proto = (f[k] & 15) * 4, f[k + 9]
            q, z = socket.inet_ntoa(f[k + 12:k + 16]), socket.inet_ntoa(f[k + 16:k + 20])
            l4 = k + ihl
        elif typ == 0x86dd and len(f) >= k + 40:
            proto, q, z, l4 = f[k + 6], socket.inet_ntop(socket.AF_INET6, f[k + 8:k + 24]), socket.inet_ntop(socket.AF_INET6, f[k + 24:k + 40]), k + 40
        else:
            return
        # von der VM: ihre Adresse (per DHCP ab 10.0.2.15), nicht Router, DNS, Ordner (10.0.2.2 bis .4), die im selben Netz liegen
        raus = q.startswith(self.gast) and int(q.rsplit('.', 1)[1]) >= 15 or q.startswith('fec0:') and not q.startswith('fec0::')
        fern = z if raus else q
        if proto not in (6, 17) or len(f) < l4 + 8:
            return
        sp, dp = struct.unpack_from('>HH', f, l4)
        fport, eport = (dp, sp) if raus else (sp, dp)
        if proto == 17:
            nutz = f[l4 + 8:]
            if fport == 53 and len(nutz) > 12:
                nm, p2 = dns_name(nutz, 12)
                qt = struct.unpack_from('>H', nutz, p2)[0] if p2 + 2 <= len(nutz) else 0
                e = dns.setdefault(nm.lower(), {'name': nm.lower(), 'typen': set(), 'antworten': set(), 'zeit': ts, 'server': fern})
                e['typen'].add({1: 'A', 28: 'AAAA', 5: 'CNAME', 15: 'MX', 16: 'TXT', 33: 'SRV', 65: 'HTTPS'}.get(qt, str(qt)))
                if not raus and nutz[2] & 0x80:            # Antwort: die Adressen darin
                    p3, an = p2 + 4, struct.unpack_from('>H', nutz, 6)[0]
                    for _ in range(min(an, 30)):
                        _, p3 = dns_name(nutz, p3)
                        if p3 + 10 > len(nutz):
                            break
                        at, _, _, rl = struct.unpack_from('>HHIH', nutz, p3)
                        r = nutz[p3 + 10:p3 + 10 + rl]
                        if at == 1 and rl == 4:
                            e['antworten'].add(socket.inet_ntoa(r))
                        elif at == 28 and rl == 16:
                            e['antworten'].add(socket.inet_ntop(socket.AF_INET6, r))
                        elif at == 5:
                            e['antworten'].add(dns_name(nutz, p3 + 10)[0])
                        p3 += 10 + rl
                return
            v = verb.setdefault(('UDP', fern, fport), {'protokoll': 'UDP', 'ziel': fern, 'port': fport, 'raus': 0, 'rein': 0, 'pakete': 0, 'zeit': ts})
            v['raus' if raus else 'rein'] += len(nutz)
            v['pakete'] += 1
            return
        th = (f[l4 + 12] >> 4) * 4
        fl = f[l4 + 13]
        nutz = f[l4 + th:]
        v = verb.setdefault(('TCP', fern, fport), {'protokoll': 'TCP', 'ziel': fern, 'port': fport, 'raus': 0, 'rein': 0, 'pakete': 0, 'zeit': ts})
        v['raus' if raus else 'rein'] += len(nutz)
        v['pakete'] += 1
        if raus and fl & 2 and not fl & 16:
            v['aufbau'] = v.get('aufbau', 0) + 1
        st, seq = self.offen.get((fern, fport, eport)), struct.unpack_from('>I', f, l4 + 4)[0]
        if st and nutz and (st['hin'] if raus else st['her']) and (raus or st['her']['roh']):
            if self.weiter(st, 'hin' if raus else 'her', nutz, seq):
                return
        if raus and nutz[:4] in (b'GET ', b'POST', b'HEAD', b'PUT ', b'DELE', b'OPTI', b'PATC', b'CONN'):
            z1 = nutz.split(b'\r\n', 1)[0].decode('latin-1')[:300]
            host = re.search(rb'\r\nHost: *([^\r\n]+)', nutz, re.I)
            w = {'art': 'HTTP', 'zeit': ts, 'anfrage': z1, 'host': host[1].decode('latin-1') if host else fern, 'ziel': f'{fern}:{fport}',
                 'agent': (m[1].decode('latin-1')[:200] if (m := re.search(rb'\r\nUser-Agent: *([^\r\n]+)', nutz, re.I)) else '')}
            web.append(w)
            st = self.offen[(fern, fport, eport)] = {'w': w, 'hin': {'roh': b'', 'n': 0, 'soll': seq}, 'her': {'roh': b'', 'n': 0, 'soll': None}}
            self.weiter(st, 'hin', nutz, seq)                    # die Antwort des Servers kommt auf derselben Verbindung
        elif not raus and st and nutz[:7] == b'HTTP/1.':
            if nutz[9:10] == b'1':                               # 100 Continue: die richtige Antwort kommt noch
                nutz = nutz.partition(b'\r\n\r\n')[2]
            if nutz[:7] == b'HTTP/1.':
                st['her']['soll'] = seq
                self.weiter(st, 'her', nutz, seq)
        elif raus and len(nutz) > 43 and nutz[0] == 0x16 and nutz[5] == 0x01:      # TLS ClientHello: der Name der Seite (SNI)
            p2 = 43
            p2 += 1 + nutz[p2]                                # Sitzung
            p2 += 2 + struct.unpack_from('>H', nutz, p2)[0]   # Verfahren
            p2 += 1 + nutz[p2]                                # Kompression
            ende = p2 + 2 + struct.unpack_from('>H', nutz, p2)[0]
            p2 += 2
            while p2 + 4 <= min(ende, len(nutz)):
                et, el = struct.unpack_from('>HH', nutz, p2)
                if et == 0 and p2 + 9 <= len(nutz):
                    nl = struct.unpack_from('>H', nutz, p2 + 7)[0]
                    web.append({'art': 'HTTPS', 'zeit': ts, 'host': nutz[p2 + 9:p2 + 9 + nl].decode('latin-1'), 'ziel': f'{fern}:{fport}'})
                    break
                p2 += 4 + el

    def weiter(self, st, wie, nutz, seq):
        """Noch ein Stueck einer HTTP-Anfrage (hin) oder ihrer Antwort (her). False: es gehoert nicht mehr dazu (die naechste beginnt)"""
        w, t = st['w'], st[wie]
        if (seq - t['soll']) & 0x80000000:                       # noch einmal geschickt: schon gelesen
            return True
        kopf, da, rumpf = t['roh'].partition(b'\r\n\r\n')
        if da and re.match(rb'(GET|POST|HEAD|PUT|DELETE|OPTIONS|PATCH|CONNECT) |HTTP/1\.', nutz):
            m = re.search(rb'\nContent-Length: *(\d{1,12})', kopf, re.I)
            if t['n'] - len(kopf) - 4 >= (int(m[1]) if m else 0):
                return False
        t['soll'], t['n'], voll = seq + len(nutz) & 0xffffffff, t['n'] + len(nutz), len(t['roh']) >= 12000
        t['roh'] += nutz[:max(0, 12000 - len(t['roh']))]
        kopf, da, rumpf = t['roh'].partition(b'\r\n\r\n')
        if wie == 'hin':
            w['gelesen'], w['gesendet'] = True, t['n'] - len(kopf) - 4 if da else 0
            if not voll:
                w['kopf'] = kopf.partition(b'\r\n')[2].decode('latin-1').replace('\r', '')[:4000]
                if x := http_text(kopf, rumpf, 2000):
                    w['rumpf'] = x
        elif not voll:
            w['antwort'] = kopf.split(b'\r\n', 1)[0][9:].decode('latin-1')[:60]
            if m := re.search(rb'\nContent-Type: *([^\r\n;]+)', kopf, re.I):     # was der Server schickt (Spalte Inhalt)
                w['typ'] = m[1].decode('latin-1').strip()[:60]
            if m := re.search(rb'\nContent-Length: *(\d{1,12})', kopf, re.I):
                w['laenge'] = int(m[1])
            if rumpf[:2] == b'MZ':
                w['programm'] = True
            x, typ = http_text(kopf, rumpf, 1000), w.get('typ', '')
            if x and (typ[:5] == 'text/' or 'json' in typ or 'xml' in typ or not typ or x.startswith('hex:4d5a')):
                w['inhalt'] = x
        return True


# ── Ruf einer Adresse, wie die Spalte "Rep" bei any.run: Whitelist, Sperrlisten, dazu Land und Netzbetreiber. Nachgeschlagen
# wird hier auf dem PC: die Listen kommen ganz herunter (frei, ohne Konto), keine Adresse einer Analyse geht dafuer hinaus ──
RUF_QUELLEN = (
    # k: Kennung (Datei), art: asn (Land, Netzbetreiber), top (Whitelist nach Rang), ip, netz, domain, url (der Name darin);
    # stufe: 3 boese, 2 auffaellig, 0 Auskunft; alter: hoechstens so viele Stunden alt, dann neu holen
    dict(k='asn', name='iptoasn.com', seite='https://iptoasn.com/', url=('https://iptoasn.com/data/ip2asn-combined.tsv.gz',),
         art='asn', stufe=0, alter=168, wozu='Land und Netzbetreiber (AS) jeder Adresse'),
    dict(k='tranco', name='Tranco', seite='https://tranco-list.eu/', url=('https://tranco-list.eu/top-1m.csv.zip',),
         art='top', stufe=0, alter=168, wozu='Whitelist: die 10 000 meistbesuchten Seiten der Welt (Rangliste aus Chrome, Cloudflare, Majestic …)'),
    dict(k='feodo', name='Feodo Tracker (abuse.ch)', seite='https://feodotracker.abuse.ch/', url=('https://feodotracker.abuse.ch/downloads/ipblocklist.txt',),
         art='ip', stufe=3, alter=12, wozu='Steuerserver von Botnetzen (Emotet, QakBot, Dridex …)'),
    dict(k='drop', name='Spamhaus DROP', seite='https://www.spamhaus.org/blocklists/do-not-route-or-peer/',
         url=('https://www.spamhaus.org/drop/drop_v4.json', 'https://www.spamhaus.org/drop/drop_v6.json'),
         art='netz', stufe=3, alter=24, wozu='ganze Netze in der Hand von Kriminellen'),
    dict(k='tif', name='HaGeZi Threat Intelligence Feeds', seite='https://github.com/hagezi/dns-blocklists',
         url=('https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/tif.mini-onlydomains.txt',),
         art='domain', stufe=3, alter=12, wozu='Schadprogramme, Steuerserver, Phishing, Betrug (sammelt u. a. ThreatFox und URLhaus)'),
    dict(k='urlhaus', name='URLhaus (malware-filter)', seite='https://gitlab.com/malware-filter/urlhaus-filter',
         url=('https://malware-filter.gitlab.io/malware-filter/urlhaus-filter-hosts.txt',),
         art='domain', stufe=3, alter=12, wozu='Seiten, die gerade Schadprogramme verteilen'),
    dict(k='phisharmy', name='Phishing Army', seite='https://phishing.army/', url=('https://phishing.army/download/phishing_army_blocklist.txt',),
         art='domain', stufe=3, alter=12, wozu='Phishing-Seiten (aus PhishTank, OpenPhish, CERT.PL, urlscan.io …)'),
    dict(k='openphish', name='OpenPhish', seite='https://openphish.com/', url=('https://openphish.com/feed.txt',),
         art='url', stufe=3, alter=12, wozu='Phishing-Seiten der letzten Tage'),
    dict(k='etcomp', name='Emerging Threats: kompromittiert', seite='https://rules.emergingthreats.net/',
         url=('https://rules.emergingthreats.net/blockrules/compromised-ips.txt',),
         art='ip', stufe=2, alter=24, wozu='gekaperte Rechner, die andere angreifen'),
    dict(k='ipsum', name='IPsum (auf 3 und mehr Listen)', seite='https://github.com/stamparm/ipsum',
         url=('https://raw.githubusercontent.com/stamparm/ipsum/master/levels/3.txt',),
         art='ip', stufe=2, alter=24, wozu='Adressen, die mindestens drei Sperrlisten führen (Angreifer, Scanner)'),
)
# Bekannt, aber oft missbraucht: auch wenn sie in Tranco weit oben stehen, nur "auffaellig" (Kennung, Satz, Namen samt Unternamen)
RUF_HEIKEL = (
    ('ip', 'fragt die eigene öffentliche Adresse ab (das tun Datendiebe, um zu sehen, wo der PC steht)',
     'api.ipify.org api64.ipify.org ipinfo.io ip-api.com ipapi.co ipapi.com ipwho.is ipwhois.app icanhazip.com ifconfig.me ifconfig.co '
     'checkip.amazonaws.com checkip.dyndns.org checkip.dyndns.com myexternalip.com wtfismyip.com ident.me geoplugin.net freegeoip.app '
     'ipgeolocation.io ip.sb ipecho.net myip.opendns.com extreme-ip-lookup.com api.myip.com showmyip.com ip2location.io ipdata.co '
     'iplogger.org iplogger.com 2ip.ru ip.seeip.org l2.io'),
    ('ablage', 'Datei- oder Textablage, gern missbraucht, um Schadcode nachzuladen oder Daten abzulegen',
     'pastebin.com paste.ee hastebin.com rentry.co rentry.org controlc.com dpaste.org dpaste.com transfer.sh temp.sh file.io gofile.io '
     'anonfiles.com bayfiles.com mediafire.com mega.nz mega.co.nz catbox.moe 0x0.st filebin.net sendspace.com ufile.io pixeldrain.com '
     'dropboxusercontent.com raw.githubusercontent.com objects.githubusercontent.com gist.githubusercontent.com cdn.discordapp.com '
     'media.discordapp.net files.fm qu.ax tmpfiles.org uploadfiles.io anonymfile.com bashupload.com paste.rs'),
    ('bot', 'Schnittstelle eines Chat-Dienstes, über die Schadprogramme Befehle holen oder Daten wegschicken',
     'api.telegram.org discordapp.com'),
    ('tunnel', 'dynamischer Name oder Tunnel: so erreicht man Rechner ohne feste Adresse (typisch für Fernsteuerungen)',
     'duckdns.org ddns.net hopto.org zapto.org sytes.net servebeer.com servehttp.com myftp.biz myftp.org no-ip.biz no-ip.org noip.me '
     'redirectme.net serveftp.com ngrok.io ngrok-free.app ngrok.app trycloudflare.com loca.lt serveo.net portmap.io portmap.host '
     'playit.gg dynu.net mooo.com chickenkiller.com linkpc.net 3utilities.com bounceme.net ddnsfree.com kozow.com freeddns.org'),
)

RUF_HEIKEL_NAMEN = {n: (art, satz) for art, satz, namen in RUF_HEIKEL for n in namen.split()}


def ip_wert(s):
    """(4 oder 6, Zahl) fuer eine Adresse, sonst None. ::ffff:a.b.c.d gilt als IPv4"""
    s = str(s).strip().strip('[]')
    if s.startswith('::ffff:') and '.' in s:
        s = s[7:]
    if re.fullmatch(r'\d{1,3}(\.\d{1,3}){3}', s):
        try:
            return 4, struct.unpack('>I', socket.inet_aton(s))[0]
        except OSError:
            return None
    if ':' in s:
        try:
            return 6, int.from_bytes(socket.inet_pton(socket.AF_INET6, s.split('%')[0]), 'big')
        except (OSError, ValueError):
            return None
    return None


def ip_lokal(v, x):
    """Eine Adresse, die nicht ins Internet geht: das Netz der VM (10.0.2.x), privat, Rundruf, link-local, Loopback"""
    if v == 4:
        a = x >> 24
        return a in (0, 10, 127) or a >= 224 or x >> 20 == 0xAC1 or x >> 16 in (0xC0A8, 0xA9FE) or x >> 22 == 0x191   # 172.16/12, 192.168, 169.254, 100.64/10
    return x >> 120 == 0xFF or x >> 118 == 0x3FA or x >> 118 == 0x3FB or x >> 121 == 0x7E or x <= 1   # ff00::/8, fe80::/10, fec0::/10, fc00::/7, ::1


def ruf_eintrag(z):
    """Ein eigener Eintrag (Whitelist, Sperrliste): ein Name (gilt mit allen Unternamen), eine Adresse, ein Netz (CIDR) oder ein
    Netzbetreiber (AS1234). Auch eine ganze Adresse (https://...) geht: dann gilt ihr Name. None: nichts davon"""
    z = z.split('#', 1)[0].strip().lower()
    if '://' in z:
        z = urllib.parse.urlsplit(z).hostname or ''
    z = z.strip().strip('.')
    if z.startswith('*.'):
        z = z[2:]
    if m := re.fullmatch(r'as(?:n)?\s*(\d{1,10})', z):
        return 'asn', int(m[1])
    if '/' in z:
        a, _, n = z.partition('/')
        w = ip_wert(a)
        if w and n.isdigit() and int(n) <= (32 if w[0] == 4 else 128):
            bits = 32 if w[0] == 4 else 128
            maske = (1 << bits) - (1 << (bits - int(n)))
            return 'netz', (w[0], w[1] & maske, (w[1] & maske) | ((1 << (bits - int(n))) - 1))
        return None
    if w := ip_wert(z):
        return 'ip', w
    if re.fullmatch(r'(?=.{3,253}$)[a-z0-9_]([a-z0-9_-]{0,62}[a-z0-9_])?(\.[a-z0-9_]([a-z0-9_-]{0,62}[a-z0-9_])?)+', z) and not z[-1].isdigit():
        return 'name', z
    return None


def ruf_schluessel(b):
    """Was in einem Bericht nachzuschlagen ist: Namen und Adressen aus dem Mitschnitt und von Sysmon"""
    nz, out = b.get('netz') or {}, {((b.get('weg') or {}).get('ausgang') or {}).get('ip', '')}
    for d in nz.get('dns', []):
        out.add(d.get('name', ''))
        out.update(d.get('antworten', []))
    for w in nz.get('web', []):
        out.add(w.get('host', ''))
        out.add(str(w.get('ziel', '')).rpartition(':')[0])
    for v in nz.get('verbindungen', []):
        out.add(v.get('ziel', ''))
    for v in (b.get('verbindungen') or []) + (b.get('fremdnetz') or []):
        out.update((v.get('ziel') or '', v.get('name') or ''))
    for d in (b.get('dns') or []) + (b.get('fremddns') or []):
        out.add(d.get('frage') or '')
        out.update(a.strip().replace('::ffff:', '') for a in str(d.get('antwort') or '').split(';') if a.strip() and not a.strip().startswith('type:'))
    return sorted(x.lower() for x in out if x and len(x) < 256)


class Ruf:
    """Wie bekannt oder beruechtigt ein Name oder eine Adresse ist (pruefe), mit Land und Netzbetreiber. Die Listen (RUF_QUELLEN)
    liegen im Ordner ruf und kommen neu, wenn sie zu alt sind; gelesen werden sie erst, wenn eine Analyse sie braucht, und wieder
    vergessen, wenn 20 Minuten niemand fragt (sie belegen im Speicher etwa 100 MB). Dazu die eigenen Eintraege (eigene.json)"""
    TOP, TOP_MERKEN = 10000, 100000           # so weit oben in Tranco: Whitelist; bis hierher merkt es sich den Platz

    def __init__(self, ordner):
        self.ordner, self.d, self.laedt, self.jetzt, self.genutzt, self.cache, self.zuletzt = ordner, None, False, '', 0, {}, 0
        self.lock, self.wacht, self.fehler = threading.Lock(), False, ''
        self.eigen = self.eigene_lesen()
        self.eigen_p = self.eigene_parsen()

    def p(self, *t):
        return os.path.join(self.ordner, *t)

    def stand(self):
        try:
            with open(self.p('stand.json'), encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def stand_schreiben(self, s):
        os.makedirs(self.ordner, exist_ok=True)
        with open(self.p('stand.json.neu'), 'w', encoding='utf-8') as f:
            json.dump(s, f)
        os.replace(self.p('stand.json.neu'), self.p('stand.json'))

    # ── eigene Eintraege ──
    def eigene_lesen(self):
        try:
            with open(self.p('eigene.json'), encoding='utf-8') as f:
                e = json.load(f)
            return {k: [str(x) for x in e.get(k, [])][:5000] for k in ('weiss', 'schwarz')}
        except (OSError, ValueError, AttributeError):
            return {'weiss': [], 'schwarz': []}

    def eigene_parsen(self):
        return {k: [(e[0], e[1], z) for z in self.eigen[k] if (e := ruf_eintrag(z))] for k in ('weiss', 'schwarz')}

    def eigene_setzen(self, weiss=None, schwarz=None):
        """Die eigenen Listen ersetzen (Zeilen). Zurueck: was nicht zu lesen war"""
        falsch, neu = [], dict(self.eigen)
        for k, zeilen in (('weiss', weiss), ('schwarz', schwarz)):
            if zeilen is None:
                continue
            gut = []
            for z in [str(z) for z in zeilen][:5000]:
                if not z.split('#', 1)[0].strip():
                    continue
                if ruf_eintrag(z) is None:
                    falsch.append(z.strip()[:80])
                elif z.strip() not in gut:
                    gut.append(z.strip()[:300])
            neu[k] = gut
        os.makedirs(self.ordner, exist_ok=True)
        with open(self.p('eigene.json.neu'), 'w', encoding='utf-8') as f:
            json.dump(neu, f, ensure_ascii=False, indent=1)
        os.replace(self.p('eigene.json.neu'), self.p('eigene.json'))
        self.eigen = neu
        self.eigen_p, self.cache = self.eigene_parsen(), {}
        return falsch[:8]

    def dazu(self, liste, eintrag):
        """Ein Eintrag aus der Tabelle (Knopf am Ruf): auf die eine Liste, von der anderen herunter"""
        if liste not in ('weiss', 'schwarz') or ruf_eintrag(str(eintrag)) is None:
            return {'fehler': 'Das ist weder ein Name noch eine Adresse.'}
        andere = 'schwarz' if liste == 'weiss' else 'weiss'
        e = str(eintrag).strip().lower()
        self.eigene_setzen(**{liste: [x for x in self.eigen[liste] if x.lower() != e] + [e], andere: [x for x in self.eigen[andere] if x.lower() != e]})
        return {'ok': True}

    def eigen_treffer(self, name, ip, asn):
        """('weiss' oder 'schwarz', Eintrag), wenn ein eigener Eintrag passt"""
        for liste in ('weiss', 'schwarz'):
            for art, w, z in self.eigen_p[liste]:
                if art == 'name' and name and (name == w or name.endswith('.' + w)) or art == 'ip' and ip == w \
                        or art == 'netz' and ip and ip[0] == w[0] and w[1] <= ip[1] <= w[2] or art == 'asn' and asn == w:
                    return liste, z
        return None

    # ── die Listen ──
    def veraltet(self, q, s):
        e = s.get(q['k']) or {}
        if not os.path.exists(self.p(q['k'] + '.dat')):
            return time.time() - e.get('versucht', 0) > 600
        return time.time() - e.get('zeit', 0) > q['alter'] * 3600 and time.time() - e.get('versucht', 0) > 3600

    def herunterladen(self, alle=False):
        """Fehlende und zu alte Listen neu holen. Zurueck: ob sich etwas geaendert hat"""
        os.makedirs(self.ordner, exist_ok=True)
        s, neu = self.stand(), False
        for q in RUF_QUELLEN:
            if not (alle or self.veraltet(q, s)):
                continue
            self.jetzt = q['name']
            e = s.setdefault(q['k'], {})
            e['versucht'] = time.time()
            try:
                teile = []
                for u in q['url']:
                    with holen(u, 90) as r:
                        teile.append(r.read(96 << 20))
                if q['art'] == 'top':           # aus der Million nur die ersten 100 000 (Rang, Name)
                    with zipfile.ZipFile(io.BytesIO(teile[0])) as z:
                        with z.open(z.namelist()[0]) as f:
                            b = b''.join(f.readline() for _ in range(self.TOP_MERKEN))
                elif q['art'] == 'asn':
                    b = teile[0]
                    if b[:2] != b'\x1f\x8b':
                        raise ValueError('kein gzip')
                else:
                    b = b'\n'.join(teile)
                if len(b) < 20:
                    raise ValueError('leer')
                with open(self.p(q['k'] + '.neu'), 'wb') as f:
                    f.write(b)
                os.replace(self.p(q['k'] + '.neu'), self.p(q['k'] + '.dat'))
                e.update(zeit=time.time(), bytes=len(b))
                e.pop('fehler', None)
                neu = True
            except (OSError, ValueError, EOFError, zipfile.BadZipFile, http.client.HTTPException) as x:
                e['fehler'] = (f'{x}' or type(x).__name__)[:160]
            self.stand_schreiben(s)
        self.jetzt = ''
        return neu

    def lesen(self):
        """Alle Listen in den Speicher: Bereiche fuer Land und Netzbetreiber (sortiert, zum Halbieren), Mengen fuer Namen und Adressen"""
        import array, bisect
        d = {'v4': (array.array('I'), array.array('I'), array.array('I'), array.array('H')), 'v6': ([], [], array.array('I'), array.array('H')),
             'cc': [''], 'asname': {}, 'top': {}, 'ips': {}, 'netze': [], 'namen': {}, 'zahl': {}, 'bisect': bisect}
        ccnr = {'': 0}
        for q in RUF_QUELLEN:
            try:
                with open(self.p(q['k'] + '.dat'), 'rb') as f:
                    b = f.read()
            except OSError:
                continue
            n = 0
            if q['art'] == 'asn':
                for z in gzip.decompress(b).decode('utf-8', 'replace').splitlines():
                    t = z.split('\t')
                    if len(t) < 5 or t[2] == '0':
                        continue
                    a, e = ip_wert(t[0]), ip_wert(t[1])
                    if not a or not e or a[0] != e[0]:
                        continue
                    cc = t[3] if re.fullmatch(r'[A-Z]{2}', t[3]) else ''
                    c = ccnr.setdefault(cc, len(ccnr))
                    if c == len(d['cc']):
                        d['cc'].append(cc)
                    tab = d['v4' if a[0] == 4 else 'v6']
                    tab[0].append(a[1]), tab[1].append(e[1]), tab[2].append(int(t[2])), tab[3].append(c)
                    d['asname'].setdefault(int(t[2]), t[4][:80])
                    n += 1
                for v in ('v4', 'v6'):         # nach Anfang sortiert (die Datei ist es schon; sicher ist sicher)
                    tab = d[v]
                    if any(tab[0][i] > tab[0][i + 1] for i in range(len(tab[0]) - 1)):
                        o = sorted(range(len(tab[0])), key=tab[0].__getitem__)
                        d[v] = tuple(array.array(x.typecode, (x[i] for i in o)) if isinstance(x, array.array) else [x[i] for i in o] for x in tab)
            elif q['art'] == 'top':
                for z in b.decode('utf-8', 'replace').splitlines():
                    r, _, name = z.partition(',')
                    if r.isdigit() and name:
                        d['top'].setdefault(name.strip().lower(), int(r))
                        n += 1
            else:
                for z in b.decode('utf-8', 'replace').splitlines():
                    z = z.strip()
                    if not z or z[0] in '#!;':
                        continue
                    if q['art'] == 'netz':
                        try:
                            j = json.loads(z)
                        except ValueError:
                            continue
                        e = ruf_eintrag(j.get('cidr', '')) if isinstance(j, dict) else None
                        if e and e[0] == 'netz':
                            d['netze'].append((*e[1], q['k']))
                            n += 1
                        continue
                    w = z.split()[-1] if q['art'] != 'url' else (urllib.parse.urlsplit(z).hostname or '')
                    w = w.lower().strip('.')
                    if q['art'] == 'ip':
                        w = z.split()[0]
                        if ip_wert(w):
                            d['ips'][w] = d['ips'].get(w, ()) + (q['k'],)
                            n += 1
                    elif w and '.' in w and w not in ('localhost', '0.0.0.0'):
                        alt = d['namen'].get(w)
                        if not alt or q['k'] not in alt:
                            d['namen'][w] = (alt or ()) + (q['k'],)
                        n += 1
            d['zahl'][q['k']] = n
        s = self.stand()
        for k, n in d['zahl'].items():
            s.setdefault(k, {})['eintraege'] = n
        self.stand_schreiben(s)
        return d

    def vorbereiten(self, neu=False):
        """Im Hintergrund: Listen holen (fehlende, zu alte; neu: alle) und lesen. Schon gelesen und nichts neu: bleibt so"""
        self.genutzt = time.time()
        with self.lock:
            if self.laedt:
                return
            s = self.stand()
            if self.d is not None and not neu and not any(self.veraltet(q, s) for q in RUF_QUELLEN):
                return
            self.laedt = True

        def los():
            try:
                geaendert = self.herunterladen(neu)
                if self.d is None or geaendert:
                    d = self.lesen()
                    self.d, self.cache, self.fehler = d, {}, ''
            except Exception as e:                # ein Fehler darf das Hilfsprogramm nicht anhalten; die Seite sieht ihn
                self.fehler = f'{type(e).__name__}: {e}'[:200]
            finally:
                self.laedt = False
            with self.lock:
                if self.wacht or self.d is None:
                    return
                self.wacht = True
            while time.time() - self.genutzt < 1200 or self.laedt:   # nach 20 min ohne Frage: den Speicher wieder frei
                time.sleep(60)
            self.d, self.cache, self.wacht = None, {}, False
        threading.Thread(target=los, daemon=True).start()

    def kurz(self):
        return {'bereit': self.d is not None, 'laedt': self.laedt, 'jetzt': self.jetzt, 'fehler': getattr(self, 'fehler', '')}

    def pruefe(self, keys, warten=0):
        """{Name oder Adresse: {r: weiss, unbekannt, auffaellig, boese, lokal oder pruefen (Listen noch nicht da), warum: [Saetze],
        cc, asn, org, rang, art, listen}}"""
        self.vorbereiten()
        ende = time.time() + warten
        while self.d is None and time.time() < ende and self.laedt:
            time.sleep(0.5)
        d, out = self.d, {}
        for k in list(keys)[:4000]:
            k = str(k).strip().lower().rstrip('.')
            if not k or len(k) > 255:
                continue
            c = self.cache.get(k)
            if c is None:
                c = self.eins(k, d)
                if d is not None:
                    self.cache[k] = c
            out[k] = c
        return {'ruf': out, 'stand': self.kurz()}

    def asn_von(self, d, ip):
        tab = d['v4' if ip[0] == 4 else 'v6']
        i = d['bisect'].bisect_right(tab[0], ip[1]) - 1
        if i >= 0 and tab[1][i] >= ip[1]:
            return d['cc'][tab[3][i]], tab[2][i], d['asname'].get(tab[2][i], '')
        return '', 0, ''

    def eins(self, k, d):
        ip = ip_wert(k)
        name = '' if ip else k
        if ip and ip_lokal(*ip):
            return {'r': 'lokal', 'warum': ['geht nicht ins Internet: das Netz der VM, ein privates Netz oder ein Rundruf']}
        out = {}
        if ip and d:
            cc, asn, org = self.asn_von(d, ip)
            out.update({'cc': cc, 'asn': asn, 'org': org} if asn else {})
        teile = name.split('.')
        namen = ['.'.join(teile[i:]) for i in range(len(teile) - 1)] if name else []   # a.b.example.com, b.example.com, example.com
        e = self.eigen_treffer(name, ip, out.get('asn'))
        if e:
            return {**out, 'r': 'weiss' if e[0] == 'weiss' else 'boese', 'warum': [('eigene Whitelist: ' if e[0] == 'weiss' else 'eigene Sperrliste: ') + e[1]],
                    'eigen': e[0]}
        heikel = next((RUF_HEIKEL_NAMEN[n] for n in namen if n in RUF_HEIKEL_NAMEN), None)
        if d is None:                              # die Listen sind noch nicht da: ein Rest, den man ohne sie weiss
            return {**out, 'r': 'auffaellig', 'warum': [heikel[1]], 'art': heikel[0]} if heikel else {**out, 'r': 'pruefen', 'warum': ['die Listen werden noch geladen']}
        q = {x['k']: x for x in RUF_QUELLEN}
        treffer = []                               # (Liste, was darauf steht)
        if ip:
            treffer += [(x, k) for x in d['ips'].get(k, ())]
            treffer += [(n[3], ruf_netz_text(n)) for n in d['netze'] if n[0] == ip[0] and n[1] <= ip[1] <= n[2]]
        for n in namen:
            treffer += [(x, n) for x in d['namen'].get(n, ())]
        rang = min((d['top'][n] for n in namen if n in d['top']), default=0)
        if rang:
            out['rang'] = rang
        warum, r = [], 'unbekannt'
        boese = [(x, w) for x, w in treffer if q[x]['stufe'] == 3]
        mittel = [(x, w) for x, w in treffer if q[x]['stufe'] == 2]
        for x, w in boese + mittel:
            warum.append(f'steht auf {q[x]["name"]}' + (f' ({w})' if w != k else '') + f': {q[x]["wozu"]}')
        if boese:
            # Steht eine der meistbesuchten Seiten selbst auf der Liste (nicht nur ein Unterteil), eher ein Irrtum der Liste: auffaellig
            r = 'auffaellig' if all(0 < d['top'].get(w, 0) <= self.TOP for _, w in boese) else 'boese'
            if r == 'auffaellig':
                warum.append(f'… ist aber eine der meistbesuchten Seiten (Tranco Platz {rang}): vielleicht ein Irrtum der Liste')
        elif mittel or heikel:
            r = 'auffaellig'
        if heikel:
            warum.append(heikel[1])
            out['art'] = heikel[0]
        if r == 'unbekannt' and rang and rang <= self.TOP:
            r = 'weiss'
            warum.append(f'Whitelist: eine der 10 000 meistbesuchten Seiten (Tranco Platz {rang})')
        elif r == 'unbekannt':
            warum.append('auf keiner Liste' + (f' (Tranco Platz {rang})' if rang else '') + ('' if name else ': eine Adresse ohne Namen'))
        if treffer:
            out['listen'] = sorted({x for x, _ in treffer})
        return {**out, 'r': r, 'warum': warum}

    def liste(self):
        """Fuer die Seite: die Quellen mit Stand, die eigenen Eintraege, die eingebauten heiklen Namen"""
        s = self.stand()
        return {'quellen': [{**{k: q[k] for k in ('k', 'name', 'seite', 'wozu', 'stufe', 'art', 'alter')}, 'url': q['url'][0],
                             **{k: v for k, v in (s.get(q['k']) or {}).items() if k in ('zeit', 'eintraege', 'fehler', 'bytes', 'versucht')}} for q in RUF_QUELLEN],
                'eigene': self.eigen, 'heikel': [{'k': a, 'text': satz, 'namen': l.split()} for a, satz, l in RUF_HEIKEL],
                'top': self.TOP, 'stand': self.kurz()}


def ruf_netz_text(n):
    """Ein Netz aus DROP als a.b.c.d/nn"""
    v, a, e = n[0], n[1], n[2]
    bits = (32 if v == 4 else 128) - (e - a + 1).bit_length() + 1
    return (socket.inet_ntoa(struct.pack('>I', a)) if v == 4 else socket.inet_ntop(socket.AF_INET6, a.to_bytes(16, 'big'))) + f'/{bits}'


def cd_abbild(ziel, dateien):
    """Eine Daten-CD (ISO 9660 mit Joliet fuer die richtigen Namen) mit diesen Dateien im Hauptordner. dateien: [(name, pfad)]"""
    S = 2048
    auf = lambda n: -(-n // S)
    beide = lambda n, art: struct.pack('<' + art, n) + struct.pack('>' + art, n)   # ISO will Zahlen in beiden Reihenfolgen
    jetzt = time.gmtime()
    datum = struct.pack('BBBBBBb', jetzt.tm_year - 1900, *jetzt[1:6], 0)
    lang = time.strftime('%Y%m%d%H%M%S00', jetzt).encode() + b'\0'

    def eintrag(name, wo, n, ordner=False):
        z = struct.pack('BB', 33 + len(name) + (len(name) + 1) % 2, 0) + beide(wo, 'I') + beide(n, 'I') + datum + bytes([2 if ordner else 0, 0, 0]) + beide(1, 'H')
        return (z + bytes([len(name)]) + name).ljust(z[0], b'\0')

    def ordner(namen, wo, gross):          # ein Eintrag darf nicht ueber eine Sektorgrenze gehen
        out = eintrag(b'\0', wo, gross, True) + eintrag(b'\1', wo, gross, True)
        for name, (start, n) in sorted(zip(namen, orte)):
            e = eintrag(name, start, n)
            if len(out) % S + len(e) > S:
                out += bytes(S - len(out) % S)
            out += e
        return out + bytes(-len(out) % S)

    def kopf(art, name, wo, gross, pfade):
        utf = art == 2
        text = lambda t, n: t.encode('utf-16-be').ljust(n, b'\0')[:n] if utf else t.encode().ljust(n)[:n]
        return (bytes([art]) + b'CD001\1\0' + text('', 32) + text(name, 32) + bytes(8) + beide(alles, 'I') + (b'%/E' if utf else b'').ljust(32, b'\0') + beide(1, 'H') + beide(1, 'H') +
                beide(S, 'H') + beide(10, 'I') + struct.pack('<II', pfade, 0) + struct.pack('>II', pfade + 1, 0) + eintrag(b'\0', wo, gross, True) +
                text('', 128) * 4 + text('', 37) * 3 + lang * 2 + b'0' * 16 + b'\0' + lang + b'\1').ljust(S, b'\0')
    gross = [os.path.getsize(p) for _, p in dateien]
    iso = [b'D%07d.BIN;1' % i for i in range(len(dateien))]
    joliet = [n.encode('utf-16-be') + ';1'.encode('utf-16-be') for n, _ in dateien]
    orte = [(0, 0)] * len(dateien)
    laenge = [len(ordner(x, 0, 0)) for x in (iso, joliet)]
    wo = [23, 23 + laenge[0] // S]
    pos, orte = wo[1] + laenge[1] // S, []
    for n in gross:
        orte.append((pos, n))
        pos += max(1, auf(n))
    alles = pos
    with open(ziel, 'wb') as f:
        f.write(bytes(16 * S) + kopf(1, 'VOM_PC', wo[0], laenge[0], 19) + kopf(2, 'Vom PC', wo[1], laenge[1], 21) + (b'\xffCD001\1').ljust(S, b'\0'))
        for w in wo:
            for o in '<>':
                f.write((b'\1\0' + struct.pack(o + 'IH', w, 1) + b'\0\0').ljust(S, b'\0'))
        f.write(ordner(iso, wo[0], laenge[0]) + ordner(joliet, wo[1], laenge[1]))
        for (_, pfad), (start, n) in zip(dateien, orte):
            f.seek(start * S)
            with open(pfad, 'rb') as d:
                shutil.copyfileobj(d, f, 1 << 20)
        f.truncate(alles * S)


class Tuer:
    """Ein offener Port im lokalen Netz: was dort ankommt, geht weiter an QEMU (hostfwd, nur auf 127.0.0.1)"""
    def __init__(self, ip, port, innen, lebt):
        self.innen, self.lebt, self.sock = innen, lebt, None
        self.router = self.router_soll = None        # Port am Router, der hierher weiterleitet (aus dem Internet), und der gewuenschte
        for aussen in (port, port + 10000, 0):       # belegt: 22 liegt dann auf 10022, wie bei den VMs im Browser
            t = socket.socket()
            try:
                t.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE if WIN else socket.SO_REUSEADDR, 1)
                t.bind((ip, aussen if aussen < 65536 else 0))
                t.listen(16)
                self.sock = t
                break
            except OSError:
                t.close()
        if not self.sock:
            raise OSError('kein Port frei')
        self.aussen = self.sock.getsockname()[1]
        self.sock.settimeout(15)
        threading.Thread(target=self.warten, daemon=True).start()

    def warten(self):
        while True:
            try:
                a, _ = self.sock.accept()
            except socket.timeout:
                if self.lebt():
                    continue
                return self.zu()                     # die VM ist aus
            except OSError:
                return
            threading.Thread(target=self.reichen, args=(a,), daemon=True).start()

    def reichen(self, a):
        try:
            b = socket.create_connection(('127.0.0.1', self.innen), 5)
        except OSError:
            return a.close()

        def pumpe(x, y):
            try:
                while d := x.recv(1 << 16):
                    y.sendall(d)
                y.shutdown(socket.SHUT_WR)
            except OSError:
                for s in (x, y):
                    s.close()
        for s in (a, b):
            s.settimeout(None)
        t = threading.Thread(target=pumpe, args=(a, b), daemon=True)
        t.start()
        pumpe(b, a)
        t.join()
        a.close()
        b.close()

    def zu(self):
        self.sock.close()
        self.ins_internet(None)

    def ins_internet(self, aussen, name='', pruefen=None):
        """Am Router Port aussen hierher weiterleiten (None: keine Weiterleitung mehr). Liefert den Port, den der Router nahm"""
        import vmnetz
        if self.router and (aussen != self.router_soll or self.router not in vmnetz.router.offen):
            vmnetz.router.schliessen(self.router)
            self.router = self.router_soll = None
        if aussen and not self.router:
            self.router = vmnetz.router.oeffnen(self.aussen, aussen, name, pruefen)
            self.router_soll = aussen
        return self.router


def ssh_pruefen(port):
    """Wartet auf 127.0.0.1:port ein SSH-Server, der Passwoerter annimmt? Dann der Grund, sonst ''. Gefragt wird wie ssh -v:
    Anmeldung 'none' (der Benutzer muss dafuer nicht einmal geben), die Antwort nennt die Wege, die der Server noch zulaesst."""
    try:
        with socket.create_connection(('127.0.0.1', port), 3) as s:
            s.settimeout(3)
            kopf = s.recv(64)
    except OSError:
        return ''                                 # still: kein SSH-Server (der meldet sich sofort), sonst die naechste Pruefung
    if not kopf.startswith(b'SSH-'):
        return ''
    if not shutil.which('ssh'):
        return 'Ob SSH in der VM nur Schlüssel annimmt, prüft das Hilfsprogramm mit ssh. Das fehlt auf diesem PC (sudo apt install openssh-client).'
    try:
        r = subprocess.run(['ssh', '-F', os.devnull, '-p', str(port), '-o', 'BatchMode=yes', '-o', 'PreferredAuthentications=none',
                            '-o', 'StrictHostKeyChecking=no', '-o', f'UserKnownHostsFile={os.devnull}', '-o', 'ConnectTimeout=5',
                            'glappa-pruefung@127.0.0.1', 'true'], capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL,
                           **({'creationflags': subprocess.CREATE_NO_WINDOW} if WIN else {}))
    except (OSError, subprocess.TimeoutExpired):
        return 'SSH in der VM antwortet nicht. Aus dem Internet erst, wenn sich prüfen lässt, dass sie nur Schlüssel annimmt.'
    m = re.search(r'Permission denied \(([^)]*)\)', r.stderr)
    if not m:
        return 'SSH in der VM antwortet nicht wie erwartet. Aus dem Internet erst, wenn sich prüfen lässt, dass sie nur Schlüssel annimmt.'
    if {'password', 'keyboard-interactive'} & set(m[1].split(',')):
        return 'SSH in der VM nimmt noch Passwörter an. Erst SSH-Schlüssel einrichten (Bearbeiten, Netzwerk), dann geht es ins Internet.'
    return ''


# ── VMs aus dem Virtual Machine Manager (libvirt) ──
# Eine VM, die schon im Virtual Machine Manager steht, nimmt die Seite so, wie sie ist: libvirt betreibt sie weiter und macht als
# root, was dieses Programm nicht darf (durchgereichte Geraete vom PC loesen und zurueckgeben, Hugepages, Hooks, Rechte an den
# Platten, TPM, UEFI-Variablen). Dieses Programm sagt ihm nur, was es tun soll: virsh, ohne Passwort fuer jeden in der Gruppe
# libvirt. Die Karte der Seite (ID.karte, ohne ID.qcow2) nennt die VM bei ihrer UUID. Aenderungen gehen in ihr XML (virsh define,
# gepruefte Fassung), vorher liegt der alte Stand in ~/glappa-vms/libvirt/. Was nicht im Blatt steht, bleibt, wie es ist.
LV_URI = os.environ.get('GLAPPA_LIBVIRT', 'qemu:///system')
LV_UUID = re.compile(r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}')
LV_PCI = re.compile(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]')
LV_AN = ('running', 'idle', 'paused', 'in shutdown', 'pmsuspended', 'blocked')
for _p, _u in (('qemu', 'http://libvirt.org/schemas/domain/qemu/1.0'), ('libosinfo', 'http://libosinfo.org/xmlns/libvirt/domain/1.0')):
    ET.register_namespace(_p, _u)
EINHEIT = {'b': 1, 'bytes': 1, 'kb': 1000, 'k': 1024, 'kib': 1024, 'mb': 10 ** 6, 'm': 1 << 20, 'mib': 1 << 20, 'gb': 10 ** 9, 'g': 1 << 30,
           'gib': 1 << 30, 'tb': 10 ** 12, 't': 1 << 40, 'tib': 1 << 40}
# Geraete, die keine VM bekommt: Bruecken, Speichercontroller, Chipsatz-Kleinkram
PCI_NIE = ('05', '06', '08', '0c05', '0c80', '11')
PCI_ART = (('03', 'Grafik'), ('0403', 'Ton'), ('0401', 'Ton'), ('0c03', 'USB'), ('02', 'Netz'), ('0d', 'Funk'), ('01', 'Speicher'))
PLATTEN_ENDUNG = ('.qcow2', '.img', '.raw', '.vdi', '.vmdk', '.vhdx', '.vhd')


def virsh(*args, eingabe=None, zeit=30):
    """virsh an libvirt (LV_URI). Liefert (ging, Ausgabe) oder (False, Fehlertext von libvirt)"""
    try:
        r = subprocess.run(['virsh', '-q', '-c', LV_URI, *args], input=eingabe, capture_output=True, text=True, timeout=zeit,
                           env={**os.environ, 'LC_ALL': 'C'})
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    if r.returncode == 0:
        return True, r.stdout
    return False, re.sub(r'(^|\n)error: ', ' ', (r.stderr or r.stdout or 'virsh ging nicht').strip()).strip()


def lv_xml(dom, aktiv=False):
    """Das XML einer VM: wie sie eingestellt ist, aktiv: wie sie gerade laeuft (mit Ports). None: gibt es nicht"""
    ok, x = virsh('dumpxml', *([] if aktiv else ['--inactive']), dom)
    try:
        return ET.fromstring(x) if ok else None
    except ET.ParseError:
        return None


def lv_zustand(dom):
    """running, paused, in shutdown, shut off, crashed ... oder None (gibt es nicht, libvirt antwortet nicht)"""
    ok, x = virsh('domstate', dom, zeit=10)
    return x.strip() if ok else None


def lv_mb(e):
    """<memory unit='KiB'>25165824</memory> -> 24576"""
    try:
        return int(e.text) * EINHEIT.get((e.get('unit') or 'KiB').lower(), 1024) >> 20
    except (AttributeError, TypeError, ValueError):
        return 0


def pci_adr(a):
    """<address domain='0x0000' bus='0x01' slot='0x00' function='0x0'/> -> 0000:01:00.0"""
    try:
        return f'{int(a.get("domain", "0"), 16):04x}:{int(a.get("bus"), 16):02x}:{int(a.get("slot"), 16):02x}.{int(a.get("function", "0"), 16):x}'
    except (TypeError, ValueError, AttributeError):
        return ''


def bereiche(cpus):
    """[16, 17, 18, 19, 22] -> '16-19,22'"""
    out, cpus = [], sorted(set(cpus))
    for c in cpus:
        if out and c == out[-1][1] + 1:
            out[-1][1] = c
        else:
            out.append([c, c])
    return ','.join(f'{a}-{b}' if b > a else str(a) for a, b in out)


def lv_kurz(x):
    """Was in einer libvirt-VM steckt, fuer die Seite. Liest nur."""
    d = x.find('devices')
    d = d if d is not None else ET.Element('devices')
    cpu, osx = x.find('cpu'), x.find('os')
    topo = cpu.find('topology') if cpu is not None else None
    loader = osx.find('loader') if osx is not None else None
    uefi = osx is not None and (osx.get('firmware') == 'efi' or loader is not None and (loader.get('type') == 'pflash' or re.search(r'ovmf|edk2', loader.text or '', re.I)))
    sicher = loader is not None and loader.get('secure') == 'yes' or osx is not None and any(
        f.get('name') == 'secure-boot' and f.get('enabled') == 'yes' for f in osx.findall('firmware/feature'))
    platten = []
    for p in d.findall('disk'):
        q, t, dr, b = p.find('source'), p.find('target'), p.find('driver'), p.find('boot')
        q = q if q is not None else ET.Element('source')
        platten.append({'art': p.get('device', 'disk'), 'ziel': t.get('dev', '') if t is not None else '', 'bus': t.get('bus', '') if t is not None else '',
                        'datei': q.get('file') or q.get('dev') or (f'{q.get("pool")}/{q.get("volume")}' if q.get('volume') else ''),
                        'format': dr.get('type', '') if dr is not None else '', 'cache': dr.get('cache', '') if dr is not None else '',
                        'boot': int(b.get('order', 0)) if b is not None and (b.get('order') or '').isdigit() else 0, 'nurlesen': p.find('readonly') is not None})
    usb, pci = [], []
    for h in d.findall('hostdev'):
        if h.get('type') == 'pci':
            pci.append(pci_adr(h.find('source/address')))
        elif h.get('type') == 'usb':
            try:
                usb.append(f'{int(h.find("source/vendor").get("id"), 16):04x}:{int(h.find("source/product").get("id"), 16):04x}')
            except (AttributeError, TypeError, ValueError):
                pass
    netz = []
    for n in d.findall('interface'):
        q, m, mac = n.find('source'), n.find('model'), n.find('mac')
        netz.append({'art': n.get('type', ''), 'quelle': next(iter(q.attrib.values()), '') if q is not None else '',
                     'model': m.get('type', '') if m is not None else '', 'mac': mac.get('address', '') if mac is not None else ''})
    video = d.find('video/model')
    pins = {}
    for v in x.findall('cputune/vcpupin'):
        pins[v.get('vcpu', '')] = v.get('cpuset', '')
    emu = x.find('cputune/emulatorpin')
    os_id = ' '.join(e.get('id', '') for e in x.iter() if isinstance(e.tag, str) and e.tag.endswith('}os') and e.get('id'))
    hyperv = x.find('features/hyperv') is not None
    return {
        'name': x.findtext('name', ''), 'uuid': x.findtext('uuid', ''), 'titel': x.findtext('title', ''), 'mem': lv_mb(x.find('memory')),
        'cpus': int(x.findtext('vcpu', '1') or 1), 'threads': int(topo.get('threads', 1)) if topo is not None else 1,
        'kerne': int(topo.get('cores', 0)) if topo is not None else 0, 'cpu': cpu.get('mode', '') if cpu is not None else '',
        'pins': pins, 'emulator': emu.get('cpuset', '') if emu is not None else '', 'hugepages': x.find('memoryBacking/hugepages') is not None,
        'maschine': osx.find('type').get('machine', '') if osx is not None and osx.find('type') is not None else '',
        'firmware': 'uefi' if uefi else 'bios', 'sicher': bool(sicher), 'tpm': d.find('tpm') is not None, 'hyperv': hyperv,
        'platten': platten, 'pci': [a for a in pci if a], 'usb': usb,
        'video': video.get('type', '') if video is not None else '', 'grafik': [g.get('type', '') for g in d.findall('graphics')],
        'vnc': any(g.get('type') == 'vnc' for g in d.findall('graphics')), 'ton': [s.get('model', '') for s in d.findall('sound')], 'netz': netz,
        'os': 'windows' if 'win' in os_id or hyperv else 'linux' if re.search(r'linux|ubuntu|debian|fedora|mint|arch|opensuse|rhel|centos', os_id) else '',
        'watchdog': [w.get('model', '') for w in d.findall('watchdog')], 'eingaben': [f'{e.get("type")} ({e.get("bus")})' for e in d.findall('input')],
    }


def lv_fehler(t):
    """Was beim Start einer libvirt-VM schiefging, so dass man weiss, was zu tun ist. Der Text von libvirt steht dahinter."""
    m = re.search(r'glappa-rtx.*?exit status \d+: *([^\n]+)', t, re.S)      # der Schalter fuer die Grafikkarte sagt es selbst
    if m:
        return m[1].strip()
    for muster, text in (
            (r'hugepage|Cannot allocate memory|unable to map backing store|cannot allocate', 'Für ihren Arbeitsspeicher sind gerade nicht genug Hugepages frei. '
             'Andere Programme schließen, ihr weniger Arbeitsspeicher geben, oder unter Bearbeiten, System, die Hugepages abschalten.'),
            (r'vfio|iommu|in use|resource busy|not viable|Failed to setup container', 'Ein durchgereichtes Gerät lässt sich gerade nicht vom PC lösen. '
             'Benutzt es noch eine andere VM oder ein Programm auf dem PC?'),
            (r'write.? lock|is locked', 'Eine ihrer Platten benutzt gerade eine andere VM.'),
            (r'Failed to connect socket|No such file or directory.*sock|libvirtd|virtqemud', 'libvirt läuft nicht: sudo systemctl start libvirtd'),
            (r'Permission denied|authentication|not authorized', 'libvirt lässt dich nicht ran. Bist du in der Gruppe libvirt? (sudo usermod -aG libvirt $USER, dann neu anmelden)')):
        if re.search(muster, t, re.I):
            return f'{text} (libvirt: {t[:300]})'
    return 'libvirt: ' + t[:400]


def lies(pfad, vorgabe=''):
    try:
        with open(pfad, encoding='utf-8', errors='replace') as f:
            return f.read().strip()
    except OSError:
        return vorgabe


def belegte_platten():
    """Block-Geraete, die dieser PC gerade selbst benutzt: eingehaengt, Auslagerung, unter LUKS, LVM oder RAID, samt der Platten darunter"""
    belegt, B = set(), SYS + '/class/block'
    for z in lies('/proc/mounts').splitlines() + lies('/proc/swaps').splitlines()[1:]:
        g = z.split()[0] if z.split() else ''
        if g.startswith('/dev/'):
            belegt.add(os.path.basename(os.path.realpath(g)))
    for n in os.listdir(B) if os.path.isdir(B) else []:
        if os.listdir(f'{B}/{n}/holders') if os.path.isdir(f'{B}/{n}/holders') else []:
            belegt.add(n)
    neu = list(belegt)
    while neu:
        n = neu.pop()
        unter = os.listdir(f'{B}/{n}/slaves') if os.path.isdir(f'{B}/{n}/slaves') else []
        if os.path.exists(f'{B}/{n}/partition'):         # eine Partition: die Platte, auf der sie liegt
            unter.append(os.path.basename(os.path.dirname(os.path.realpath(f'{B}/{n}'))))
        for u in unter:
            if u not in belegt:
                belegt.add(u)
                neu.append(u)
    return belegt


def pci_geraete():
    """Die PCI-Geraete dieses Rechners, die eine VM ganz bekommen kann (ohne Bruecken und Chipsatz), mit dem, was man vorher wissen
    sollte: [{adresse, art, klasse, name, treiber, gruppe, mitglieder, warnung, gesperrt}]. warnung: was dem PC fehlt, solange die
    VM sie hat. gesperrt: darauf laeuft dieses System selbst."""
    S, out, namen = SYS + '/bus/pci/devices', [], {}
    r = lauf(['lspci', '-D'], timeout=10) if shutil.which('lspci') else None
    for z in (r.stdout if r else '').splitlines():
        a, _, rest = z.partition(' ')
        namen[a] = rest.split(': ', 1)[-1].strip()
    route = {t[0] for t in (z.split() for z in lies('/proc/net/route').splitlines()[1:]) if len(t) > 2 and t[1] == '00000000'}
    belegt = None
    for a in sorted(os.listdir(S)) if os.path.isdir(S) else []:
        d, k = f'{S}/{a}', lies(f'{S}/{a}/class')[2:6]
        if not LV_PCI.fullmatch(a) or not k or any(k.startswith(n) for n in PCI_NIE):
            continue
        art = next((t for p, t in PCI_ART if k.startswith(p)), 'Sonstiges')
        treiber = os.path.basename(os.path.realpath(f'{d}/driver')) if os.path.exists(f'{d}/driver') else ''
        gruppe = os.path.basename(os.path.realpath(f'{d}/iommu_group')) if os.path.exists(f'{d}/iommu_group') else ''
        mitglieder = [b for b in (os.listdir(f'{SYS}/kernel/iommu_groups/{gruppe}/devices') if gruppe else []) if b != a]
        warnung, gesperrt = '', False
        if art == 'Grafik' and lies(f'{d}/boot_vga') == '1' and treiber != 'vfio-pci':
            warnung = 'Sie macht gerade das Bild dieses PCs: solange die VM sie hat, bleibt sein Bildschirm schwarz.'
        elif art in ('Netz', 'Funk'):
            netze = os.listdir(f'{d}/net') if os.path.isdir(f'{d}/net') else []
            if route & set(netze):
                warnung = f'Über sie ({", ".join(sorted(route & set(netze)))}) geht das Internet dieses PCs: solange die VM sie hat, ist er offline.'
        elif art == 'USB':
            dran = []
            for wo, ordner, dateien in os.walk(d):
                if 'idVendor' in dateien and lies(f'{wo}/bDeviceClass') != '09':
                    dran.append((lies(f'{wo}/manufacturer') + ' ' + lies(f'{wo}/product')).strip() or lies(f'{wo}/idVendor') + ':' + lies(f'{wo}/idProduct'))
                ordner[:] = [o for o in ordner if not o.startswith(('power', 'driver', 'subsystem', 'port', 'ep_', 'firmware_node'))]
            if dran:
                warnung = 'Daran hängen: ' + ', '.join(sorted(set(dran))) + '. Solange die VM läuft, gehören sie ihr.'
        elif art == 'Speicher':
            belegt = belegte_platten() if belegt is None else belegt
            wurzel, B = os.path.realpath(d) + '/', SYS + '/class/block'      # NVMe: .../nvme/nvme0/nvme0n1, SATA: .../block/sda
            platten = [n for n in (os.listdir(B) if os.path.isdir(B) else []) if os.path.realpath(f'{B}/{n}').startswith(wurzel)]
            if set(platten) & belegt:
                warnung, gesperrt = 'Darauf läuft dieses System. Das kann keine VM bekommen.', True
        # Was in derselben IOMMU-Gruppe steckt, geht mit an die VM: der Chipsatz kann das nicht, ein anderes Geraet nur zusammen
        chipsatz = [b for b in mitglieder if lies(f'{S}/{b}/class')[2:4] == '06' and lies(f'{S}/{b}/class')[2:6] != '0604']
        if chipsatz and not gesperrt:
            warnung, gesperrt = f'Es teilt sich die IOMMU-Gruppe {gruppe} mit dem Chipsatz ({", ".join(chipsatz)}), so kann es keine VM bekommen.', True
        elif mitglieder and not gesperrt:
            mit = [b for b in mitglieder if not any(lies(f'{S}/{b}/class')[2:6].startswith(n) for n in PCI_NIE) or os.path.exists(f'{S}/{b}/driver')]
            warnung = (warnung + ' ' if warnung else '') + (f'Geht nur zusammen mit {", ".join(mit)} (dieselbe IOMMU-Gruppe).' if mit else '')
        out.append({'adresse': a, 'art': art, 'klasse': k, 'name': namen.get(a, '') or art, 'treiber': treiber, 'gruppe': gruppe,
                    'mitglieder': mitglieder, 'warnung': warnung, 'gesperrt': gesperrt})
    return out


def usb_geraete():
    """USB-Geraete dieses Rechners (ohne Hubs): [{id: vvvv:pppp, name, pci: an welchem Controller}]"""
    S, out = SYS + '/bus/usb/devices', []
    for n in sorted(os.listdir(S)) if os.path.isdir(S) else []:
        d = f'{S}/{n}'
        if ':' in n or n.startswith('usb') or lies(f'{d}/bDeviceClass') == '09' or not lies(f'{d}/idVendor'):
            continue
        weg = os.path.realpath(d)
        pci = [t for t in weg.split('/') if LV_PCI.fullmatch(t)]
        out.append({'id': lies(f'{d}/idVendor') + ':' + lies(f'{d}/idProduct'), 'name': (lies(f'{d}/manufacturer') + ' ' + lies(f'{d}/product')).strip(),
                    'pci': pci[-1] if pci else ''})
    return out


def hugepages_frei():
    """MB in freien Hugepages und wie gross eine ist (KB)"""
    t = lies('/proc/meminfo')
    frei, gross = re.search(r'HugePages_Free:\s+(\d+)', t), re.search(r'Hugepagesize:\s+(\d+)', t)
    return {'frei': int(frei[1]) * int(gross[1]) >> 10 if frei and gross else 0, 'seite': int(gross[1]) if gross else 0,
            'gesamt': int(re.search(r'HugePages_Total:\s+(\d+)', t)[1]) * int(gross[1]) >> 10 if gross and 'HugePages_Total' in t else 0}


def zahl_mb(t):
    """'338.00 GiB' -> MB"""
    m = re.fullmatch(r'\s*([\d.]+)\s*(\w+)\s*', t or '')
    return int(float(m[1]) * EINHEIT.get(m[2].lower(), 1) / (1 << 20)) if m else 0


def bild_art(pfad):
    """Format eines Platten-Abbilds aus seinen ersten Bytes (nur, wenn man es lesen darf), sonst nach der Endung"""
    try:
        with open(pfad, 'rb') as f:
            k = f.read(512)
        if k[:4] == b'QFI\xfb':
            return 'qcow2'
        if k[:8] == b'vhdxfile':
            return 'vhdx'
        if k[:8] == b'conectix':
            return 'vpc'
        if k[:4] == b'KDMV' or k[:21] == b'# Disk DescriptorFile':
            return 'vmdk'
        if k[64:68] == b'\x7f\x10\xda\xbe':
            return 'vdi'
        return 'raw'
    except OSError:
        e = os.path.splitext(pfad)[1].lower()
        return {'.qcow2': 'qcow2', '.vdi': 'vdi', '.vmdk': 'vmdk', '.vhdx': 'vhdx', '.vhd': 'vpc'}.get(e, 'raw')


def selbst_ordner():
    """(Ordner, warum nicht): wo das eingerichtete Hilfsprogramm liegt, und warum es sich dort nicht selbst aktualisiert"""
    haupt = os.path.abspath(getattr(sys.modules['__main__'], '__file__', '') or '')
    ordner = os.path.dirname(haupt)
    if os.path.basename(haupt) != 'vmnetz.py' or os.path.dirname(os.path.abspath(__file__)) != ordner:
        return ordner, 'Dieses Hilfsprogramm laeuft nicht als vmnetz.py (Testserver), es aktualisiert sich nicht selbst.'
    p = ordner
    while p != os.path.dirname(p):
        if os.path.exists(os.path.join(p, '.git')):
            return ordner, 'Es laeuft aus einem Git-Ordner: dort git pull, dann neu starten.'
        p = os.path.dirname(p)
    if not all(os.access(os.path.join(ordner, n), os.W_OK) for n in ('vmnetz.py', 'vmturbo.py')):
        return ordner, f'In {ordner} darf es nicht schreiben.'
    return ordner, ''


def selbst_aktualisieren(mindestens):
    """Die neue Fassung von vmnetz.py und vmturbo.py holen (NEU_VON), pruefen und an die Stelle der alten legen; die alte bleibt
    als .alt daneben. Genommen wird nur, was mindestens so viel kann, wie die Seite verlangt, und nie eine aeltere Fassung.
    Liefert (Fassung, '') oder (0, Grund). Danach startet neu_starten() das Programm mit dem neuen Code."""
    ordner, nicht = selbst_ordner()
    if nicht:
        return 0, nicht
    # Liegt die neue Fassung schon da (geholt, aber der Neustart kam nicht), nicht nochmal laden: nur neu starten
    da = platten_fassung(ordner)
    if da > WERKZEUGE and da >= mindestens:
        return da, ''
    gruende = []
    for von in NEU_VON:
        try:
            neu = {}
            for name in ('vmnetz.py', 'vmturbo.py'):
                frage = urllib.request.Request(von + name, headers={'User-Agent': 'glappa-hilfe', 'Cache-Control': 'no-cache'})
                with urllib.request.urlopen(frage, timeout=30, context=TLS) as r:     # TLS: sonst scheitert home.glappa.de an abgelaufenen Zwischenzertifikaten von Windows
                    neu[name] = r.read(8 << 20)
                compile(neu[name], name, 'exec')          # ganz angekommen und Python: sonst startete es nicht mehr
                if b'\ndef handle(' not in neu[name]:
                    raise ValueError(f'{name} ist nicht das Hilfsprogramm')
            m = re.search(rb'^WERKZEUGE = (\d+)', neu['vmturbo.py'], re.M)
            kann = int(m[1]) if m else 0
            if kann < max(mindestens, WERKZEUGE):
                raise ValueError(f'dort liegt noch Fassung {kann}, gebraucht wird {max(mindestens, WERKZEUGE)}')
        except (OSError, ValueError, SyntaxError, http.client.HTTPException) as e:
            gruende.append(f'{urllib.parse.urlsplit(von).hostname}: {e}'[:160])
            continue
        for name, inhalt in neu.items():
            ziel = os.path.join(ordner, name)
            with open(ziel + '.neu', 'wb') as f:
                f.write(inhalt)
            shutil.copy2(ziel, ziel + '.alt')
            os.replace(ziel + '.neu', ziel)
        return kann, ''
    return 0, 'Die neue Fassung ließ sich nicht holen (' + '; '.join(gruende) + ').'


def platten_fassung(ordner):
    """Welche Fassung (WERKZEUGE) in ordner liegt, 0: keine, die vollstaendig und Python ist. Ist sie neuer als die laufende,
    wurde sie schon geholt, und es fehlt nur der Neustart."""
    try:
        for name in ('vmnetz.py', 'vmturbo.py'):
            with open(os.path.join(ordner, name), 'rb') as f:
                inhalt = f.read(8 << 20)
            compile(inhalt, name, 'exec')
        m = re.search(rb'^WERKZEUGE = (\d+)', inhalt, re.M)
        return int(m[1]) if m else 0
    except (OSError, ValueError, SyntaxError):
        return 0


NEUSTART_FEHLER = ''           # ging neu_starten schief, warum (info, die Seite zeigt es bei Fehler H3)


def neu_starten():
    """Dieses Programm mit dem Code, der jetzt auf der Platte liegt, neu starten. Die VMs laufen weiter, das neue nimmt sie auf
    (finden()). Weiterleitungen am Router macht es zu, die Seite oeffnet sie gleich neu.
    Linux und Mac: os.execv, derselbe Prozess (auch fuer systemd). Windows kennt kein echtes exec: dort ein neuer Prozess, und
    dieser endet gleich; das neue wartet, bis der Port frei ist (GLAPPA_NEUSTART, vmnetz.py). Laeuft unter Windows ohne Fenster
    (pythonw), ist sys.stdout None: frueher scheiterte es daran still, und das alte lief mit dem alten Code weiter."""
    global NEUSTART_FEHLER
    NEUSTART_FEHLER = ''
    try:
        import vmnetz
        vmnetz.router.alle_zu()
    except Exception:          # noqa: BLE001 - neu starten geht trotzdem
        pass
    try:
        for s in (sys.stdout, sys.stderr):
            if s:
                s.flush()
        haupt = os.path.abspath(sys.modules['__main__'].__file__)
        if not WIN:
            os.execv(sys.executable, [sys.executable, haupt, *sys.argv[1:]])
        py = sys.executable
        if os.path.exists(os.path.join(os.path.dirname(py), 'pythonw.exe')):
            py = os.path.join(os.path.dirname(py), 'pythonw.exe')      # ohne Fenster, wie der Autostart
        umgebung = {**os.environ, 'GLAPPA_NEUSTART': str(os.getpid())}
        art = 0x00000008 | 0x00000200 | 0x08000000                     # DETACHED, NEW_GROUP, NO_WINDOW (wie vmnetz.loslaufen)
        for weg in (0x01000000, 0):                                     # BREAKAWAY_FROM_JOB, falls es in einem Job steckt
            try:
                subprocess.Popen([py, haupt, *sys.argv[1:]], creationflags=art | weg, close_fds=True, env=umgebung, cwd=os.path.dirname(haupt),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                break
            except OSError:
                if not weg:
                    raise
        os._exit(0)
    except Exception as e:     # noqa: BLE001 - dann laeuft das alte weiter, und die Seite erfaehrt, warum
        NEUSTART_FEHLER = f'Neustart ging nicht: {e}'[:200]


def zustand_lesen(z):
    """Was der Agent zu seinem Ausstatten sagt (PONG ... <zustand>): bereit, richtet:<nr>/<von>/<Restsekunden>/<was> oder
    pausiert:<nr>/<von>/<Rest>/ (aeltere Agents: richtet:<was>). Als {phase, was, nr, von, rest} fuer die Seite"""
    art, _, rest = z.partition(':')
    if art not in ('richtet', 'pausiert'):
        return {'phase': 'bereit'}
    t = rest.split('/', 3)
    if len(t) == 4 and all(x.isdigit() for x in t[:3]):
        return {'phase': 'ausstatten', 'pause': art == 'pausiert', 'nr': int(t[0]), 'von': int(t[1]), 'rest': int(t[2]), 'was': t[3].replace('_', ' ')}
    return {'phase': 'ausstatten', 'pause': art == 'pausiert', 'was': rest.replace('_', ' ')}


class AgentDraht:
    """Die Verbindung zum Agent einer Analyse-VM (ANALYSE_AGENT): ueber ihren Pfoertner (relais) an QEMUs guestfwd, eine Zeile je
    Nachricht. Ein Leser legt jede in eine Schlange. Ist der Agent gerade nicht verbunden, wartet QEMU mit dem, was man schickt.
    QEMU nimmt immer nur eine Verbindung an: wer mit dem Agent spricht, haelt schloss."""
    def __init__(self, turbo, vm):
        self.t, self.vm, self.s, self.q, self.schloss = turbo, vm, None, queue.Queue(), threading.RLock()

    def auf(self):
        if self.s:
            return
        s = self.t.anschluss(self.vm, 5400 + self.vm['n'], 5)
        s.settimeout(None)
        self.s, self.q = s, queue.Queue()
        q = self.q

        def leser():
            try:
                for z in s.makefile('rb'):
                    z = z.rstrip(b'\r\n')
                    if z.startswith(b'KOPIERT '):          # in Windows kopiert: fuer die Zwischenablage des PCs (ablage_raus)
                        try:
                            k = self.vm.get('kopiert', (0, ''))
                            self.vm['kopiert'] = (k[0] + 1, base64.b64decode(z[8:]).decode('utf-8', 'replace'))
                        except ValueError:
                            pass
                        continue
                    if z.startswith((b'ZEIGER ', b'KLICK ')):  # Form des Mauszeigers in Windows, und wo es von selbst klickt (zeiger_stand)
                        self.t.zeiger_neu(self.vm, z)
                        continue
                    q.put(z)
            except (OSError, ValueError):
                pass
            q.put(None)
        threading.Thread(target=leser, daemon=True).start()

    def zu(self):
        if self.s:
            try:
                self.s.shutdown(socket.SHUT_RDWR)     # der Leser und ein Sender (datei) in ihren Faeden hoeren damit auf
            except OSError:
                pass
            try:
                self.s.close()
            except OSError:
                pass
        self.s = None

    def senden(self, b):
        self.auf()
        try:
            self.s.sendall(b)
        except OSError:
            self.zu()
            raise

    def datei(self, kopf, daten, halt=None, sag=None, still=120):
        """Eine Datei an den Agent: kopf (seine Befehlszeile), daten in Base64-Zeilen, dann ENDE. Stueckweise in einem eigenen Faden: so
        sagt es, wie weit es ist (sag, in Prozent), halt() kann es abbrechen (wirft), und nimmt Windows still Sekunden lang nichts
        mehr an, ist Schluss. Danach (wirft es) ist die Verbindung zu: der Agent steckt mitten in der Datei"""
        self.auf()
        s, stueck, da, fehler = self.s, 3072 * 256, [0], []     # 3072 Bytes sind genau eine Zeile mit 4096 Zeichen

        def sender():
            try:
                s.sendall(kopf)
                for k in range(0, len(daten), stueck):
                    b = base64.b64encode(daten[k:k + stueck])
                    s.sendall(b''.join(b[j:j + 4096] + b'\n' for j in range(0, len(b), 4096)))
                    da[0] = k + stueck
                s.sendall(b'ENDE\n')
            except OSError as e:
                fehler.append(e)
        f = threading.Thread(target=sender, daemon=True)
        f.start()
        stand, seit = 0, time.time()
        try:
            while f.is_alive():
                f.join(0.2)
                if halt:
                    halt()
                if da[0] != stand:
                    stand, seit = da[0], time.time()
                    if sag:
                        sag(min(100, stand * 100 // len(daten)))
                elif time.time() - seit > still:
                    raise OSError('Windows nimmt die Datei nicht an.')
            if fehler:
                raise fehler[0]
        except OSError:
            self.zu()
            raise

    def zeile(self, zeit):
        """Die naechste Zeile, oder None nach zeit Sekunden. OSError, wenn die Verbindung abriss"""
        try:
            z = self.q.get(timeout=zeit)
        except queue.Empty:
            return None
        if z is None:
            self.zu()
            raise OSError('Die Verbindung zum Agent riss ab.')
        return z

    def ping(self, zeit):
        """(Fassung, Laufzeit von Windows in s, Zustand: 'bereit' oder 'richtet:<was>' solange er Windows ausstattet), oder None,
        wenn der Agent nicht in zeit Sekunden antwortet"""
        while not self.q.empty():
            if self.q.get_nowait() is None:
                self.zu()
        self.senden(b'PING\n')
        ende = time.time() + zeit
        while (rest := ende - time.time()) > 0:
            z = self.zeile(rest)
            if z and z.startswith((b'PONG', b'BEREIT')):
                t = z.split()
                return (int(t[1]) if len(t) > 1 and t[1].isdigit() else 1, int(t[2]) if len(t) > 2 and t[2].isdigit() else 0,
                        t[3].decode('utf-8', 'replace') if len(t) > 3 else 'bereit')
        return None


class Zeigerdraht:
    """Der Mauszeiger von Windows XP: aufl.exe (tools/aufl) schreibt an COM1, welcher es gerade waere, QEMU reicht das hierher (Anschluss
    "analyse", hinter dem Pfoertner). Solange jemand zusieht (zeiger_stand), geht jede Sekunde ein Punkt hinein: nur dann versteckt es den
    gemalten. Es sind immer 16 Zeichen: XP meldet dem Programm erst welche, wenn 14 da sind. ! heisst: auch farbige mit Bild. Angenommen
    werden nur Zeilen mit ZEIGER und MAUS, alles andere aus der VM faellt weg.
    In Spielen gehen auch die Mausschritte da hinein (zeiger), wenn aufl.exe das kann (MAUS 1): Von dem, was eine Maus am PS/2- oder USB-Anschluss
    meldet, waehrend XP gerade beschaeftigt ist, bekommt ein Spiel nur den letzten Schritt. Gemessen neben Counter-Strike 2: bei einem schnellen
    Schwenk fehlte ein Fuenftel des Wegs, so nichts"""
    def __init__(self, turbo, vm):
        self.t, self.vm, self.s, self.maus, self.gehoert, self.tasten, self.schloss = turbo, vm, None, False, 0, 0, threading.Lock()
        threading.Thread(target=self.lauf, daemon=True).start()

    def kann(self):
        """Nimmt aufl.exe gerade Schritte an? Solange jemand zusieht, meldet es sich mindestens alle 10 s"""
        return bool(self.s and self.maus and time.time() - self.gehoert < 25)

    def schieben(self, x, y):
        """Ein Schritt fuer die Maus: je Achse 12 Bit in zwei Zeichen (schritt in aufl.c). Dahinter 13 leere: XP gibt erst weiter, wenn 14 da
        sind, so liegt nie ein Schritt fest. False: ging nicht"""
        if not self.kann():
            return False
        b = b''
        while x or y:
            a, c = max(-2048, min(x, 2047)), max(-2048, min(y, 2047))
            b += bytes((0xC0 | a >> 6 & 63, 0x80 | a & 63, 0x80 | c >> 6 & 63, 0x80 | c & 63))
            x, y = x - a, y - c
        try:
            with self.schloss:
                self.s.sendall(b + b'-' * 13)
            return True
        except (OSError, AttributeError):           # XP nimmt nichts mehr an (haengt, startet neu): bis es sich wieder meldet, ohne
            self.maus = False
            return False

    def zeiger(self, vnc, b):
        """Eine Zeigermeldung der Seite (RFB: 5, Tasten, x, y, je 0x7FFF + Schritt), solange ein Spiel die Maus hat: der Weg geht durch den
        Draht, Tasten und Rad gehen an QEMU"""
        tasten, x, y = struct.unpack('>xBHH', b)
        x, y = x - 0x7FFF, y - 0x7FFF
        if max(abs(x), abs(y)) > 5000:              # kein Schritt, sondern noch eine Stelle vom Tablet
            x = y = 0
        if (x or y) and self.schieben(x, y):
            if tasten == self.tasten:
                return
            x = y = 0
        self.tasten = tasten
        vnc.sendall(struct.pack('>BBHH', 5, tasten, 0x7FFF + x, 0x7FFF + y))

    def lauf(self):
        while self.t.lebt(self.vm):
            try:
                with self.t.anschluss(self.vm, 5400 + self.vm['n'], 5) as s:
                    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    self.lesen(s)
            except OSError:
                pass
            self.s, self.maus = None, False
            time.sleep(2)

    def lesen(self, s):
        s.settimeout(0.5)
        self.s = s
        rest, punkt, an = b'', 0, False                # das ? fragt nach dem jetzigen Zeiger, danach meldet XP nur, was sich aendert
        while self.t.lebt(self.vm):
            jetzt = time.time()
            if jetzt - self.vm.get('zeigerblick', 0) < 4:
                if jetzt - punkt > 1:
                    with self.schloss:
                        s.sendall(b'.' * 16 if an else b'!?' + b'.' * 14)
                    punkt, an = jetzt, True
            elif an:                                  # keiner sieht mehr zu: die Zeiger von Windows zurueck
                with self.schloss:
                    s.sendall(b'x' * 16)
                an = False
                self.t.zeiger_neu(self.vm, b'ZEIGER fort')
            try:
                b = s.recv(4096)
            except socket.timeout:
                continue
            if not b:
                return
            *zeilen, rest = (rest + b).split(b'\n')
            rest = rest[-9000:]
            for z in zeilen:
                if z.startswith(b'MAUS '):
                    self.maus, self.gehoert = z.strip() == b'MAUS 1', jetzt
                elif an and z.startswith(b'ZEIGER ') and len(z) < 9000:
                    self.gehoert = jetzt
                    self.t.zeiger_neu(self.vm, z)


USBMAUS, PS2MAUS = 'QEMU HID Mouse', 'QEMU PS/2 Mouse'     # so heissen sie bei QEMU (info mice)


SPEICHER_REST = 900     # MB: so viel braucht QEMU selbst neben dem Arbeitsspeicher der VM, und das Linux darunter soll Luft haben


def speicher_rechnen(text):
    """Aus /proc/meminfo und den Zeilen "VmRSS: N kB qemu ..." der laufenden VMs: was eine neue noch nehmen kann (speicher_frei)"""
    m = re.search(r'MemAvailable:\s*(\d+)', text)
    if not m:
        return None, []
    frei, da = (int(m[1]) >> 10) - SPEICHER_REST, []
    for z in text.splitlines():
        v = re.match(r'VmRSS:\s*(\d+) kB .*?-name glappa-([a-z0-9-]+) .*?-m (\d+)', z)
        if v:
            offen = max(0, int(v[3]) - (int(v[1]) >> 10))
            frei -= offen if 'base=localtime' in z else offen // 2      # localtime: ein Windows
            if not v[2].startswith('tor-'):
                da.append({'id': v[2], 'mem': int(v[3])})
    return frei, da


class Turbo:
    def eigenes(self, neu=False):
        """Unser eigenes QEMU (_docker/glappa-qemu), wie QEMUs Seite es sieht: zeichnet auf der Grafikkarte und schickt bis zu
        240 Bilder in der Sekunde. Nur fuer Linux und WSL, sonst das, was installiert ist. neu: ein abgeloestes zaehlt nicht"""
        w = self.wirt
        if not w or w.accel != 'kvm':
            return None
        try:
            v = open(w.p('qemu.aktuell')).read().strip()
        except OSError:
            return None
        if neu and v in QEMU_ALT:
            return None
        return w.q(f'qemu-{v}', 'qemu') if re.fullmatch(r'[0-9a-f]{12}', v) and os.path.exists(w.p(f'qemu-{v}', 'qemu')) else None

    def karte(self):
        """Welche Grafikkarte zeichnet fuer die VMs, und klappt es hier ueberhaupt? Jeder PC ist anders, darum probiert es unser
        QEMU einmal aus, statt zu raten: {name, wahl (fuer GLAPPA_GPU), knoten} oder {} (dann rechnet der Prozessor die Bilder).
        Mehrere Karten: die staerkste zuerst, die eingebaute des Prozessors zuletzt. Gemerkt, solange sich nichts aendert."""
        eigen, w = self.eigenes(), self.wirt
        if not eigen:
            return {}
        if getattr(self, '_karte', (None,))[0] == eigen:
            return self._karte[1]
        rang = lambda n: next((i for i, m in enumerate((r'nvidia|geforce|quadro|rtx', r'radeon (rx|pro)|instinct', r'\barc\b', r'amd|radeon|ati ', r'intel')) if re.search(m, n.lower())), 9)
        proben = [({}, [])]
        if w.wsl:                                # Windows fragen, was im PC steckt. Mesa nimmt in WSL sonst die erstbeste.
            r = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_VideoController).Name'], capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            namen = sorted((n.strip() for n in (r.stdout or '').splitlines() if n.strip()), key=rang)
            proben = [({'wahl': n}, []) for n in namen if rang(n) < 9] + proben
        else:                                    # Linux: jede Karte hat ihren Renderknoten
            hersteller = {'0x10de': 'nvidia', '0x1002': 'radeon rx', '0x8086': 'intel'}
            knoten = []
            for k in sorted(os.listdir('/dev/dri')) if os.path.isdir('/dev/dri') else []:
                try:
                    # Der Treiber von NVIDIA zeichnet nicht ueber Mesa, das hat hier noch niemand ausprobiert. Seine Karte bleibt der Bruecke fuer XP
                    if k.startswith('renderD') and os.path.basename(os.path.realpath(f'/sys/class/drm/{k}/device/driver')) != 'nvidia':
                        knoten.append((rang(hersteller.get(open(f'/sys/class/drm/{k}/device/vendor').read().strip(), '')), '/dev/dri/' + k))
                except OSError:
                    pass
            proben = [({'knoten': k}, [f'rendernode={k}']) for _, k in sorted(knoten)]
        gefunden = {}
        for p, extra in proben:
            try:
                r = lauf(w.cmd(['env', *([f'GLAPPA_GPU={p["wahl"]}'] if 'wahl' in p else MESA_UM if 'knoten' in p else []), 'timeout', '15', eigen, '-M', 'none', '-nodefaults', '-display', ','.join(['egl-headless', *extra]),
                                '-monitor', 'stdio']), input='quit\n', timeout=20)
            except subprocess.TimeoutExpired:
                continue
            m = re.search(r'egl: (.+)', r.stderr or '')
            if 'knoten' in p:                    # mit Renderknoten nennt QEMU die Karte nicht, es meldet nur Fehler. Den Namen kennt die Liste der PCI-Geraete
                if r.returncode == 0 and '(qemu)' in (r.stdout or '') and not re.search(r'egl: |failed to (load|open)|swrast', r.stderr or ''):
                    gefunden = {**p, 'name': pci_name(f'/sys/class/drm/{os.path.basename(p["knoten"])}/device')}
                    break
                continue
            if r.returncode == 0 and m and not re.search(r'llvmpipe|softpipe|swrast|not |failed|no ', m[1]):
                name = re.sub(r'^D3D12 \((.*)\)$', r'\1', m[1]).split('/')[0].strip()
                gefunden = {**p, 'name': name}
                break
        self._karte = (eigen, gefunden)
        return gefunden

    def __init__(self):
        self.wirt, self.vms, self.laden, self.lock, self.torgw, self.analysen = None, {}, {}, threading.Lock(), {}, {}
        self.lv_lock = threading.Lock()
        self.leihe_lock, self.leihe_grund, self.leihe_seit, self.leihe_laeuft = threading.RLock(), {}, {}, False      # leihe_an
        self.beendet = {}                        # ID -> wann Linux diese VM beendet hat, weil der Arbeitsspeicher voll war (info)
        self.zeigerneu = threading.Condition()   # ein Mauszeiger einer Analyse-VM hat gewechselt (zeiger_neu, zeiger_stand)

    def w(self, neu=False):
        if neu or not self.wirt:
            self.wirt = Wirt()
            self.finden()
            if not self.leihe_laeuft and any(f.endswith('.leihe') for f in (os.listdir(self.wirt.ordner) if os.path.isdir(self.wirt.ordner) else [])):
                self.leihe_laeuft = True
                threading.Thread(target=self.leihe_wache, daemon=True).start()
        return self.wirt

    # ── was laeuft ──
    def finden(self):
        """VMs, die schon liefen, bevor dieses Programm (neu) startete, wieder aufnehmen"""
        w = self.wirt
        if not w.qemu:
            return
        r = lauf(w.cmd(['ps', '-eo', 'args']) if w.wsl or not WIN else ['wmic', 'process', 'get', 'commandline'], timeout=20)
        hier = w.q('').replace('\\', '/')         # nur VMs aus dem eigenen Ordner: ein zweites Hilfsprogramm (anderer ORDNER) laesst fremde in Ruhe
        for z in (r.stdout or '').splitlines():
            m = re.search(r'-name glappa-([a-z0-9]+) .*-vnc 127\.0\.0\.1:(\d+)\S* .*-qmp tcp:127\.0\.0\.1:(\d+)', z)
            k = not m and re.search(r'-name glappa-([a-z0-9]+) .*-vnc unix:\S+ .*-qmp unix:', z)    # im Kaefig: hinter ihrem Pfoertner
            if k and k[1] not in self.vms and hier in z.replace('\\', '/'):
                try:
                    with open(w.p(f'.{k[1]}.relais')) as f:
                        n = json.load(f)['n']
                except (OSError, ValueError, KeyError):
                    continue
                schluessel = self.relais(k[1], n, None, neu=False)
                m = schluessel and ('', k[1], str(n), str(4400 + n))     # wie ein Treffer oben: ID, n, QMP-Port
            if m and m[1] not in self.vms and hier in z.replace('\\', '/'):
                self.vms[m[1]] = vm = {'n': int(m[2]), 'qmp': int(m[3]), 'proc': None, 'seit': time.time(), 'post': 'name=glappa.post' in z, 'cd': 'id=post' in z, 'scheibe': 'if=none,id=post' in z and ('name=glappa.post' in z or 'opt/glappa/alt' in z), 'ton': 'audiodev=ton' in z, 'gpu': 'egl-headless' in z,
                                       'analyse': f'{AGENT_IP}:{AGENT_PORT}' in z, 'xpzeiger': 'chardev:xpzeiger' in z, 'sig': stand_kennung(z), 'wegwerf': 'wegwerf.qcow2' in z,
                                       'vga': 'virtio' if 'virtio-vga' in z else 'std' if ' -device VGA,' in z else {'none': 'aus'}.get(x[1], x[1]) if (x := re.search(r' -vga (\S+)', z)) else '',
                                       'stand': x[1] if (x := re.search(r'/basis/[a-z0-9]+-([0-9a-f]{12})/', z)) else '', 'bruecke': '/spiel,server=on' in z,
                                       **({'schluessel': schluessel, 'lauf': True} if k else {})}
                if 'filter-mirror,id=mab' in z:     # der Zaehler laeuft meist noch, sonst zaehlt ein neuer ab jetzt
                    self.zaehlen(vm, m[1])
                if vm['analyse']:
                    threading.Thread(target=self.analyse_wache, args=(m[1], vm), daemon=True).start()
                if 'id=netz' in z:                  # der Filter genauso. VMs von vor der Abschottung bekommen ihn im Betrieb
                    threading.Thread(target=self.nachruesten, args=(vm, m[1], not any(f'/basis/{b}-' in z for b in FLUECHTIG)), daemon=True).start()
                if any(f'/basis/{b}-' in z for b in FLUECHTIG):
                    vm['privat'] = True
                    self.zuschauen(vm, sanft=f'/{m[1]}.qcow2' in z)
                elif os.path.exists(w.p(f'{m[1]}.fluechtig')):
                    self.zuschauen(vm, i=m[1])
        for z in (r.stdout or '').splitlines():   # Tor-Router, deren VM nicht mehr laeuft
            t = re.search(r'-name glappa-tor-([a-z0-9]+) ', z)
            if t and t[1] not in self.vms and hier in z.replace('\\', '/'):
                self.tor_stopp(t[1])
        self.lv_finden()
        for f in os.listdir(w.ordner) if os.path.isdir(w.ordner) else []:    # Reste von fluechtigen VMs, falls der PC dabei ausging
            if f.endswith('.fluechtig') and f[:-10] not in self.vms and time.time() - os.path.getmtime(w.p(f)) > 60:
                self.loeschen(f[:-10])

    def qmp(self, vm, *befehle, zeit=3):
        """Befehle an QMP, die Antwort des letzten (None: ging nicht). zeit: so lange darf einer dauern (savevm braucht mehr)"""
        if vm.get('lv'):
            return self.lv_qmp(vm, befehle)
        try:
            with self.anschluss(vm, vm['qmp'], zeit) as s:
                f = s.makefile('rwb')
                f.readline()
                out = None
                for b in ('qmp_capabilities',) + befehle:       # ein Name, oder (Name, Angaben)
                    f.write(json.dumps({'execute': b} if isinstance(b, str) else {'execute': b[0], 'arguments': b[1]}).encode() + b'\n')
                    f.flush()
                    while 'return' not in (out := json.loads(f.readline())) and 'error' not in out:
                        pass
                vm['antwort'] = time.time()
                return out.get('return')
        except socket.timeout:                # sie ist da, antwortet aber nicht: sie haengt gerade (lebt)
            vm['haengt'] = time.time()
            return None
        except (OSError, ValueError):
            return None

    def zaehlen(self, vm, i):
        """Datenverkehr einer VM: QEMU spiegelt jedes Paket (filter-mirror) an zwei Anschluesse, ab (zur VM, Download) und auf
        (von ihr, Upload), jedes als 4 Bytes Laenge und das Paket. Gezaehlt werden nur die Bytes, gelesen oder aufgehoben wird
        nichts. Das macht ein kleiner Zaehler neben QEMU (ZAEHLER, in WSL oder unter Linux): so muss nichts davon ueber die
        Grenze zu Windows, und er schreibt nur die Summen in .ID.netz. Er laeuft weiter, wenn dieses Programm neu startet."""
        w = self.wirt
        ports = (w.q(f'.{i}.lauf', 'zab'), w.q(f'.{i}.lauf', 'zauf')) if vm.get('lauf') else (str(4100 + vm['n']), str(4000 + vm['n']))
        if w.wsl or not WIN:
            if lauf(w.cmd(['pgrep', '-f', f'[g]lappa-zaehler {ports[0]} ']), timeout=10).returncode != 0:   # [g]: findet sich nicht selbst
                # in einer Unter-Shell und mit kurzer Pause: endet der Aufruf sofort, nimmt WSL den Prozess sonst gleich mit
                lauf(w.cmd(['sh', '-c', '(setsid python3 -c "$0" glappa-zaehler "$1" "$2" "$3" "$4" >/dev/null 2>&1 </dev/null &); sleep 0.3',
                            ZAEHLER, *ports, w.q(f'.{i}.netz'), w.q(f'.{i}.lauf', 'mitschnitt.pcap') if vm.get('lauf') else w.q(f'.{i}.mitschnitt.pcap')]), timeout=15)
            vm['netzdatei'] = w.p(f'.{i}.netz')
            return
        vm.setdefault('ab', 0)                       # QEMU unter Windows selbst: hier zaehlen
        vm.setdefault('auf', 0)

        def lies(port, feld):
            fehlt = 0
            while not vm.get('ende') and fehlt < 60:
                try:
                    s = socket.create_connection(('127.0.0.1', port), 3)
                except OSError:
                    fehlt += 1
                    time.sleep(1)
                    continue
                fehlt, rest = 0, b''
                with s:
                    while b := s.recv(1 << 18):
                        rest += b
                        k, ende, summe = 0, len(rest), 0
                        while ende - k >= 4:
                            n = int.from_bytes(rest[k:k + 4], 'big')
                            if ende - k - 4 < n:
                                break
                            summe += n
                            k += 4 + n
                        vm[feld] += summe
                        rest = rest[k:]
                time.sleep(0.5)
        for port, feld in zip(map(int, ports), ('ab', 'auf')):
            threading.Thread(target=lies, args=(port, feld), daemon=True).start()

    def sperre(self, i, n, lan, erlaubt=(), zittern=0):
        """Die Abschottung (FILTER) fuer eine VM, die gleich startet: ihre QEMU-Argumente. Was der Filter wissen muss, steht in
        .ID.sperre, damit ihn auch ein neu gestartetes Hilfsprogramm wieder anwerfen kann. lan: das lokale Netz ist erlaubt.
        zittern: so viele ms haelt er jedes Paket hoechstens zurueck"""
        w = self.wirt
        if w.wsl or not WIN:                  # in ihrem Ordner .ID.lauf: den sieht sie auch im Kaefig (kaefig())
            os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)
        ab, ein = (w.q(f'.{i}.lauf', 'ab'), w.q(f'.{i}.lauf', 'ein')) if w.wsl or not WIN else (str(4500 + n), str(4600 + n))
        with open(w.p(f'.{i}.sperre'), 'w') as f:
            json.dump([ab, ein, 'lan' if lan else 'zu', ','.join(erlaubt), ','.join(self.pc_adressen()), str(zittern), w.q(f'.{i}.tor')], f)
        if w.wsl or not WIN:                  # ein Filter von vorher (selbe VM) bekaeme sonst die neuen Anschluesse
            lauf(w.cmd(['pkill', '-f', f'[g]lappa-filter {ab} ']), timeout=10)
        return sperre_argumente(ab, ein)

    # ── Der Kaefig: bricht jemand aus einer VM aus (eine Luecke in QEMUs Geraeten), steht er in einem QEMU, das fast nichts darf ──
    def kaefig_kann(self):
        """Kann dieser Rechner QEMU einsperren? Unter Linux und in WSL mit bubblewrap (bwrap, ohne root ueber einen
        User-Namespace). Liefert {resolv: echter Pfad von /etc/resolv.conf} oder None (dann ohne Kaefig, nur mit seccomp)."""
        w = self.wirt
        if '_kaefig' not in self.__dict__:
            k = None
            if w and w.qemu and (w.wsl or sys.platform.startswith('linux')):
                r = lauf(w.cmd(['sh', '-c', 'bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /mnt --unshare-ipc --unshare-pid --new-session '
                                '--cap-drop ALL -- true || exit 1; for d in /media /srv; do [ -d $d ] && echo leer $d; done; readlink -f /etc/resolv.conf']), timeout=20)
                if r.returncode == 0:
                    k = {'resolv': (r.stdout or '').strip().splitlines()[-1:] or ['']}
                    k['resolv'] = k['resolv'][0] if k['resolv'][0].startswith('/') else ''
                    k['leer'] = [z[5:] for z in r.stdout.splitlines() if z.startswith('leer /')]     # nicht jedes Linux hat sie, und anlegen geht im Kaefig nicht
            self.__dict__['_kaefig'] = k
        return self.__dict__['_kaefig']

    def sandbox_kann(self, exe):
        """Kann dieses QEMU seccomp (-sandbox)? Gebaut mit libseccomp: unseres, das von Debian, Ubuntu, Fedora ... Unter Windows nicht."""
        w = self.wirt
        s = self.__dict__.setdefault('_sandbox', {})
        if exe not in s:
            s[exe] = bool(w and (w.wsl or sys.platform.startswith('linux')) and lauf(w.cmd([exe, '-sandbox', 'on', '-version']), timeout=20).returncode == 0)
        return s[exe]

    def kaefig(self, i, argv, exe, smb=False):
        """QEMU einsperren, bevor es startet. Zwei Schichten, beide ohne root:
        - seccomp (QEMUs -sandbox): kein Programm starten (spawn, ausser fuer den gemeinsamen Ordner: smbd), keine Rechte
          wechseln, keine veralteten Systemaufrufe, keine Prioritaeten und Kerne. Eine Shell bekommt ein Angreifer so nicht.
        - bubblewrap: das System nur lesbar, /home, /mnt (die Laufwerke von Windows), /media, /run (Docker, WSL), /tmp leer. Von
          den Geraeten nur KVM, Grafik und was man durchreicht (KAEFIG_GERAETE), nicht Webcam und Mikrofon. Sichtbar
          bleibt nur, was diese eine VM braucht: ihre Platten und Dateien (alles, was in argv steht), Grundplatten, ISOs, Treiber,
          unser QEMU, dazu ihr Ordner .ID.lauf fuer Sockets und Foto. Die anderen VMs liegen fuer sie nicht da. Eigene
          Prozessliste: andere Prozesse des Rechners (die anderen VMs, ihre Filter) sieht sie nicht und kann ihnen auch keine
          Signale schicken.
        Das Netz teilt sie mit dem Rechner (QEMUs eigenes Netz braucht das Internet). Darum lauscht ihr QEMU nicht auf Ports,
        sondern an Unix-Sockets in .ID.lauf, und davor steht ihr Pfoertner mit Schluessel (RELAIS, relais()).
        argv: QEMU ab dem Programm (auch mit env davor). Liefert argv fuer wirt.cmd()."""
        w = self.wirt
        if self.sandbox_kann(exe):
            argv = argv + ['-sandbox', 'on,obsolete=deny,resourcecontrol=deny,' + ('elevateprivileges=allow,spawn=allow' if smb else 'elevateprivileges=deny,spawn=deny')]
        k = self.kaefig_kann()
        if not k:
            return argv
        hier = w.qordner.rstrip('/')
        unter = lambda p, d: p == d or p.startswith(d + '/')
        rw, ro = [w.q(f'.{i}.lauf')], [w.q('basis'), w.q('iso'), w.q('treiber'), *([k['resolv']] if k['resolv'] else [])]
        if m := self.leihe_lesen(i):              # die geliehene Platte unter ihrer Schicht (leihe_an)
            ro.append(m['platte'])
        if exe.startswith('/'):                   # unser QEMU liegt im Ordner, mit Bibliotheken und Firmware daneben
            ro.append(exe.rsplit('/', 1)[0])
        teile = lambda s: re.split(r'(?<!,),(?!,)', s)    # QEMUs Optionen, ein Komma im Wert steht doppelt
        anlegen = []                              # was QEMU selbst anlegt (seriell.log): vorher da, sonst laege es nur im Kaefig
        for a, b in zip(argv, argv[1:]):
            if a == '-drive':
                o = dict(t.split('=', 1) for t in teile(b) if '=' in t)
                if 'file' in o:
                    (ro if o.get('readonly') == 'on' or o.get('media') == 'cdrom' else rw).append(o['file'].replace(',,', ','))
            elif a in ('-kernel', '-initrd'):
                ro.append(b)
            elif a == '-global' and '.romfile=' in b:            # das BIOS der Grafikkarte (vgabios)
                ro.append(b.split('=', 1)[1].replace(',,', ','))
            elif a in ('-fw_cfg', '-object', '-chardev'):
                for t in teile(b):
                    if t.startswith(('file=', 'path=')):
                        (ro if a != '-chardev' else rw).append(t.split('=', 1)[1].replace(',,', ','))
            elif a == '-serial' and b.startswith('file:'):
                rw.append(b[5:])
                anlegen.append(b[5:])
            elif a == '-incoming' and b.startswith('file:'):    # ein Lauf der Analyse-VM: ihr sauberer Stand, die Vorlage unter der Wegwerf-Platte
                ro += [b[5:], w.q(f'{i}.qcow2')]
        if smb:                                   # smbd startet in ihrem Kaefig und braucht ihren Ordner und seinen
            rw += [w.q('geteilt', i), w.q('geteilt', f'.{i}.smb')]
        if any(a.startswith('if=none,id=post,') for a in argv):   # Dateien vom PC kommen als CD aus post/ID (cd_einlegen)
            os.makedirs(w.p('post', i), exist_ok=True)
            ro.append(w.q('post', i))
        os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)
        for p in anlegen:
            if unter(p, hier) and not os.path.exists(w.p(*p[len(hier) + 1:].split('/'))):
                open(w.p(*p[len(hier) + 1:].split('/')), 'a').close()
        home = os.path.expanduser('~') if not w.wsl else ''
        out = ['bwrap', '--ro-bind', '/', '/', '--dev', '/dev', *[x for g in KAEFIG_GERAETE for x in ('--dev-bind-try', g, g)], '--proc', '/proc', '--tmpfs', '/dev/shm', '--tmpfs', '/tmp', '--tmpfs', '/run',
               '--tmpfs', '/mnt', *[x for d in k['leer'] for x in ('--tmpfs', d)], '--tmpfs', '/home', *(['--tmpfs', home] if home and not unter(home, '/home') else []),
               *(['--tmpfs', hier] if not unter(hier, '/home') else [])]
        for p in dict.fromkeys(ro):
            out += ['--dev-bind-try' if p.startswith('/dev/') else '--ro-bind-try', p, p]      # eine ganze Platte ist ein Geraet
        for p in dict.fromkeys(rw):              # was in .ID.lauf liegt, kommt mit dem Ordner. Einzeln eingehaengt koennte QEMU einen
            if not unter(p, rw[0]) or p == rw[0]:   # alten Socket dort nicht durch seinen neuen ersetzen
                out += ['--dev-bind-try' if p.startswith('/dev/') else '--bind-try', p, p]
        return out + ['--unshare-ipc', '--unshare-uts', '--unshare-pid', '--unshare-cgroup-try', '--new-session', '--cap-drop', 'ALL', '--', *argv]

    def relais(self, i, n, kanaele, neu=True):
        """Der Pfoertner einer VM im Kaefig (RELAIS) vor den Unix-Sockets ihres QEMU. kanaele: [(Port, Name in .ID.lauf)], das
        Bild (VNC) zuerst: das legt QEMU an, sobald es laeuft. neu: vor dem Start von QEMU, mit neuem Schluessel (alte Sockets
        weg). Sonst (finden()) nur wieder anwerfen, falls er nicht mehr laeuft. Liefert den Schluessel, None: geht nicht."""
        w, datei = self.wirt, self.wirt.p(f'.{i}.relais')
        if neu:
            with open(datei, 'w') as f:
                json.dump({'schluessel': secrets.token_hex(16), 'n': n, 'kanaele': kanaele}, f)
        try:
            with open(datei) as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        if not neu and lauf(w.cmd(['pgrep', '-f', f'[g]lappa-relais {i} ']), timeout=10).returncode == 0:   # [g]: nicht pgrep selbst
            return d['schluessel']
        os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)
        # wie der Zaehler in einer Unter-Shell und mit kurzer Pause, sonst nimmt WSL ihn gleich mit
        r = lauf(w.cmd(['sh', '-c', 'pkill -f "^python3 -c .* [g]lappa-relais $1 "; chmod 600 "$2"; ' +
                        ('cd "$3" && rm -f vnc qmp draht post zab zauf analyse spiel hier weiche; ' if neu else '') +
                        '(setsid python3 -c "$0" glappa-relais "$@" >/dev/null 2>&1 </dev/null &); sleep 0.3',
                        RELAIS, i, w.q(f'.{i}.relais'), w.q(f'.{i}.lauf'), *[f'{p}:{k}' for p, k in d['kanaele']]]), timeout=15)
        return d['schluessel'] if r.returncode == 0 else None

    def anschluss(self, vm, port, zeit):
        """Eine Verbindung zu QEMU auf 127.0.0.1 (QMP, Bild, Draht, Dateien). Bei einer VM im Kaefig geht sie an ihren
        Pfoertner (RELAIS), und der will zuerst ihren Schluessel"""
        s = socket.create_connection(('127.0.0.1', port), zeit)
        if vm.get('schluessel'):
            try:
                s.sendall(vm['schluessel'].encode() + b'\n')
            except OSError:
                s.close()
                raise
        return s

    def pc_adressen(self):
        """Laeuft QEMU in WSL oder unter Windows, gehoeren auch die Adressen von Windows zu diesem PC"""
        if not WIN:
            return []
        try:
            return sorted({a[4][0].split('%')[0] for a in socket.getaddrinfo(socket.gethostname(), None)})
        except OSError:
            return []

    def abschotten(self, vm, i):
        """Startet den Filter einer laufenden VM, wenn er nicht schon laeuft. Neben QEMU wie der Zaehler (unter WSL und Linux),
        unter Windows als Thread hier. Laeuft die VM von frueher noch ohne, baut nachruesten() ihn ein."""
        w = self.wirt
        try:
            with open(w.p(f'.{i}.sperre')) as f:
                args = [str(x) for x in json.load(f)][:7]
        except (OSError, ValueError):
            return
        if w.wsl or not WIN:
            if lauf(w.cmd(['pgrep', '-f', f'[g]lappa-filter {args[0]} ']), timeout=10).returncode != 0:
                lauf(w.cmd(['sh', '-c', '(python3 -c "$0" glappa-filter "$@" >/dev/null 2>&1 </dev/null &); sleep 0.3', FILTER, *args]), timeout=15)
        elif not (vm.get('filter') and vm['filter'].is_alive()):
            ns = {'__name__': 'glappa_filter'}
            exec(FILTER, ns)
            vm['filter'] = threading.Thread(target=ns['laufen'], args=args, daemon=True)
            vm['filter'].start()

    def nachruesten(self, vm, i, lan):
        """Eine VM, die schon lief, bevor es die Abschottung gab: Filter im Betrieb einbauen (QMP). Bis er verbunden ist,
        kommt nichts durch, eine halbe Sekunde etwa. Hat sie keine Netzkarte (-nic none), gibt es nichts zu tun"""
        objekte = self.qmp(vm, ('qom-list', {'path': '/objects'}))
        if objekte is None:
            return
        if any(o.get('name') == 'sperre' for o in objekte):
            return self.abschotten(vm, i)
        if not re.search(r'\bnetz: .*type=user', self.qmp(vm, ('human-monitor-command', {'command-line': 'info network'})) or ''):
            return
        args = self.sperre(i, vm['n'], lan)
        for k in (1, 3):                      # die beiden Anschluesse, dann der Filter
            t = dict(x.split('=', 1) for x in args[k].split(',')[1:])
            adr = {'type': 'inet', 'data': {'host': '127.0.0.1', 'port': t['port']}} if 'port' in t else {'type': 'unix', 'data': {'path': t['path']}}
            self.qmp(vm, ('chardev-add', {'id': t['id'], 'backend': {'type': 'socket', 'data': {'addr': adr, 'server': True, 'wait': False}}}))
        r = self.qmp(vm, ('object-add', {'qom-type': 'filter-redirector', 'id': 'sperre', 'netdev': 'netz', 'queue': 'rx', 'outdev': 'sperre-ab', 'indev': 'sperre-ein'}))
        if r is not None:
            self.abschotten(vm, i)

    # ── Tor fuer jede VM: ihr eigener Tor-Router (_docker/glappa-torweg), eine winzige VM daneben ──
    # Der Router spielt der VM QEMUs Netz (10.0.2.2, 10.0.2.3, DHCP, dieselbe MAC) und schickt alles durch Tor. Dazwischen
    # steht ihr Filter (FILTER, torweg()): gibt es .ID.tor, gehen ihre Pakete an den Router statt an QEMUs NAT, und was der
    # Router antwortet, gibt QEMU ihr ueber einen zweiten filter-redirector (queue=tx). Darum braucht die VM nichts dafuer, und
    # es laesst sich im Betrieb umschalten. Jede VM bekommt einen eigenen Router, also auch eigene Tor-Kanaele.
    def tor_pfade(self, i, n):
        """(Router-LAN, tx-Umleitung ab, ein, serielle Ausgabe des Routers): Unix-Sockets unter Linux und WSL, sonst Ports"""
        w = self.wirt
        if w.wsl or not WIN:
            return w.q(f'.{i}.tor.lauf', 'lan'), w.q(f'.{i}.lauf', 'tab'), w.q(f'.{i}.lauf', 'tein'), w.q(f'.{i}.tor.lauf', 'tor.log')
        return str(5100 + n), str(5200 + n), str(5300 + n), w.q(f'.{i}.tor.log')

    def tor_argumente(self, i, n):
        """Die tx-Umleitung fuer QEMU (von Anfang an, wenn die VM ueber Tor startet). Vor dem Zaehler (position head): so
        zaehlt er, was die VM vom Router bekommt"""
        _, tab, tein, _ = self.tor_pfade(i, n)
        adr = lambda x: f'host=127.0.0.1,port={x}' if x.isdigit() else f'path={x}'
        return ['-chardev', f'socket,id=tor-ab,{adr(tab)},server=on,wait=off', '-chardev', f'socket,id=tor-ein,{adr(tein)},server=on,wait=off',
                '-object', 'filter-redirector,id=torweg,netdev=netz,queue=tx,outdev=tor-ab,indev=tor-ein']

    def tor_lebt(self, i):
        w = self.wirt
        if w.wsl or not WIN:                  # [-]: pgrep findet sich nicht selbst
            return lauf(w.cmd(['pgrep', '-f', f'[-]name glappa-tor-{i} ']), timeout=10).returncode == 0
        g = self.torgw.get(i)
        return bool(g and g.poll() is None)

    def weg_kann(self):
        """Liegt hier ein Router, der mehr kann als alles ueber Tor (Land, Proxy, VPN, vorgetaeuscht, mitlesen)?"""
        v = self.fassung('torweg')
        return bool(v and os.path.exists(self.wirt.p('basis', f'torweg-{v}', 'kann')))

    def geheim_schreiben(self, text, *teile):
        """Eine Datei, die nur der eigene Benutzer lesen kann (wie datei()): unter Windows legt WSL sie an, dort gelten die Rechte"""
        w = self.wirt
        if w.wsl:
            r = subprocess.run(w.cmd(['sh', '-c', 'umask 077; mkdir -p "$(dirname "$1")" && cat > "$1.neu" && mv -f "$1.neu" "$1"', 'sh', w.q(*teile)]), input=text, capture_output=True,
                               timeout=20, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            if r.returncode:
                raise OSError('Das Hilfsprogramm konnte es nicht speichern: ' + r.stderr.decode('utf-8', 'replace')[:200])
            return
        z = w.p(*teile)
        os.makedirs(os.path.dirname(z), exist_ok=True)
        with os.fdopen(os.open(z + '.neu', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
            f.write(text)
        os.replace(z + '.neu', z)

    def tor_router(self, i, n, weg=None):
        """Startet den Tor-Router der VM i, wenn er nicht schon laeuft. weg: ein anderer Weg als alles ueber Tor ({modus, land, lesen,
        proxy, vpn}, weg_setzen). None oder was fehlt"""
        w, v = self.wirt, self.fassung('torweg')
        if not v:
            return 'Der Tor-Router liegt noch nicht auf diesem PC.'
        if self.tor_lebt(i):
            return None
        lan, _, _, log = self.tor_pfade(i, n)
        exe = self.eigenes() or w.qemu
        k = w.q('basis', f'torweg-{v}')
        hw = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx']}.get(w.accel, ['-accel', 'tcg', '-cpu', 'max'])
        stream = f'addr.type=unix,addr.path={lan}' if not lan.isdigit() else f'addr.type=inet,addr.host=127.0.0.1,addr.port={lan}'
        argv = [exe, '-name', f'glappa-tor-{i}', '-machine', 'q35', *hw, '-smp', '1', '-m', '256', '-nodefaults', '-display', 'none', '-no-reboot',
                '-kernel', f'{k}/vmlinuz', '-initrd', f'{k}/initramfs', '-append', 'console=ttyS0 quiet rdinit=/init',
                '-netdev', 'user,id=netz,net=10.99.0.0/24', '-device', 'virtio-net-pci,netdev=netz,mac=52:54:00:99:00:01',
                '-netdev', f'stream,id=lan,server=on,{stream}', '-device', 'virtio-net-pci,netdev=lan,mac=52:55:0a:00:02:02', '-serial', f'file:{log}']
        if w.wsl or not WIN:                  # ein alter Socket von vorher: dann lauschte der neue Router nicht
            lauf(w.cmd(['sh', '-c', 'mkdir -p "$(dirname "$1")" && rm -f "$1" "$2" "$3"', 'sh', lan, log, self.weg_dateien(i)[1][1]]), timeout=10)
        if weg:                               # der Weg: seine Einstellungen (mit Schluesseln und Passwoertern) liest QEMU beim Start, dann ist die Datei weg
            (teile, ein), (_, meldungen) = self.weg_dateien(i)
            self.geheim_schreiben(json.dumps(weg).encode(), *teile)
            argv[argv.index('-m') + 1] = '384'
            argv += ['-serial', f'file:{meldungen}', '-fw_cfg', 'name=opt/glappa/weg,file=' + ein.replace(',', ',,')]
        try:
            p = subprocess.Popen(w.cmd(self.kaefig(f'{i}.tor', argv, exe)), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=open(w.p(f'.{i}.tor.qemu.log'), 'w'), creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
        except OSError as e:
            return f'Der Tor-Router startet nicht: {e}'
        self.torgw[i] = p
        threading.Thread(target=self.tor_wache, args=(i, p), daemon=True).start()
        for _ in range(40):                   # bis er lauscht (der Filter wartet sonst selbst noch eine Minute)
            time.sleep(0.25)
            if p.poll() is not None:
                return 'Der Tor-Router startet nicht: ' + open(w.p(f'.{i}.tor.qemu.log')).read()[-200:]
            if lan.isdigit() and not frei(int(lan)) or not lan.isdigit() and lauf(w.cmd(['test', '-S', lan]), timeout=10).returncode == 0:
                break
        if weg:
            try:
                os.remove(w.p(*self.weg_dateien(i)[0][0]))
            except OSError:
                pass
        return None

    def weg_dateien(self, i):
        """((Einstellungen des Routers: Teile des Pfads, wie QEMU ihn sieht), (seine Meldungen, ebenso))"""
        w = self.wirt
        a, b = ((f'.{i}.tor.lauf', 'weg'), (f'.{i}.tor.lauf', 'weg.log')) if w.wsl or not WIN else ((f'.{i}.tor.weg',), (f'.{i}.tor.weg.log',))
        return (a, w.q(*a)), (b, w.q(*b))

    def tor_wache(self, i, p):
        """Geht die VM aus (oder startet sie gar nicht erst), hat ihr Router nichts mehr zu tun"""
        anfang = time.time()
        while True:
            time.sleep(5)
            if self.torgw.get(i) is not p or not self.tor_lebt(i):
                return
            vm = self.vms.get(i)
            if vm and self.lebt(vm) or not vm and time.time() - anfang < 90:
                continue
            return self.tor_stopp(i)

    def tor_stopp(self, i):
        w = self.wirt
        if w.wsl or not WIN:
            lauf(w.cmd(['pkill', '-f', f'[-]name glappa-tor-{i} ']), timeout=10)
        g = self.torgw.pop(i, None)
        if g and g.poll() is None:
            g.terminate()

    def tor_stand(self, i):
        """Wie weit Tor im Router von VM i ist: 0 bis 100 (verbunden), -1: ging nicht. None: sie geht nicht ueber Tor"""
        w = self.wirt
        try:
            with open(w.p(f'.{i}.tor')) as f:
                if json.load(f).get('modus', 'tor') != 'tor':       # der Router macht gerade etwas anderes (weg_setzen)
                    return None
        except (OSError, ValueError):
            return None
        try:
            with open(w.p(f'.{i}.tor.lauf', 'tor.log') if w.wsl or not WIN else w.p(f'.{i}.tor.log'), errors='replace') as f:
                t = f.read()[-20000:]
        except OSError:
            return 0
        if 'TORWEG FEHLER' in t or 'WEG FEHLER' in t:
            return -1
        m = re.findall(r'Bootstrapped (\d+)%', t)
        return int(m[-1]) if m else 0

    def tor_spaeter(self, i, vm):
        """Die Analyse-VM ueber Tor: umschalten, sobald sie laeuft (ein Lauf kommt erst aus seinem sauberen Stand)"""
        for _ in range(240):
            if self.vms.get(i) is not vm or not self.lebt(vm):
                return
            if (self.qmp(vm, 'query-status') or {}).get('status') == 'running':
                f = self.torweg_an(i, vm)
                if f:
                    vm['einrichtung'] = {'phase': 'fehler', 'text': 'Tor: ' + f}
                return
            time.sleep(0.5)

    def wege(self, d):
        """Die eigenen Wege (Proxys, VPNs) fuer die Analyse: speichern (was dazu: name, art, text), loeschen (was weg: id). Sie liegen nur
        hier (wege.json, nur fuer den eigenen Benutzer lesbar), die Seite sieht Name und Ziel, nie Passwoerter oder Schluessel"""
        l = self.wege_lesen()
        if d.get('was') == 'dazu':
            if len(l) >= 100:
                return {'fehler': 'Mehr als 100 gehen nicht.'}
            try:
                text, ziel = weg_pruefen(d.get('art'), d.get('text', ''))
            except ValueError as e:
                return {'fehler': str(e)}
            neu = {'id': uuid.uuid4().hex[:12], 'name': re.sub(r'\s+', ' ', str(d.get('name', ''))).strip()[:60] or ziel, 'art': d['art'], 'ziel': ziel, 'text': text}
            l.append(neu)
        elif d.get('was') == 'weg':
            l = [x for x in l if x['id'] != d.get('id')]
        if d.get('was') in ('dazu', 'weg'):
            try:
                self.geheim_schreiben(json.dumps(l).encode(), 'wege.json')
            except OSError as e:
                return {'fehler': str(e)}
        return {'wege': [{k: x[k] for k in ('id', 'name', 'art', 'ziel')} for x in l], **({'neu': neu['id']} if d.get('was') == 'dazu' else {})}

    def wege_lesen(self):
        try:
            with open(self.wirt.p('wege.json'), encoding='utf-8') as f:
                l = json.load(f)
            return [x for x in l if isinstance(x, dict) and all(isinstance(x.get(k), str) for k in ('id', 'name', 'art', 'ziel', 'text'))]
        except (OSError, ValueError, TypeError):
            return []

    def weg_wahl(self, d):
        """Welchen Weg ins Netz ein Lauf nehmen soll (aus der Anfrage der Seite): (fuer den Router, fuer Seite und Bericht) oder ein Fehlertext"""
        if d.get('netz') == 'nein':
            return {'modus': 'aus', 'lesen': False}, {'modus': 'aus', 'lesen': False}
        modus, lesen = d.get('weg') if d.get('weg') in WEGE else 'direkt', d.get('lesen') == 'ja'
        land = str(d.get('land', '')).lower() if re.fullmatch(r'[a-zA-Z]{2}', str(d.get('land', ''))) else ''
        r = {'modus': modus, 'lesen': lesen, **({'land': land} if modus == 'tor' and land else {})}
        name = ''
        if modus in ('proxy', 'vpn'):
            x = next((x for x in self.wege_lesen() if x['id'] == d.get('wegid') and x['art'] == modus), None)
            if not x:
                return 'Such erst einen Proxy aus (oder leg einen an).' if modus == 'proxy' else 'Such erst ein VPN aus (oder leg eins an).'
            r[modus], name = x['text'], x['name']
        return r, {**{k: v for k, v in r.items() if k not in ('proxy', 'vpn')}, **({'name': name} if name else {})}

    def weg_setzen(self, i, vm, weg, halt, sag):
        """Der Weg fuer diesen Lauf, bevor das Programm startet: der Router der VM bekommt seine Einstellungen, der Filter schickt ihm alles
        (torweg_an), und weiter geht es erst, wenn der Weg steht. Liefert sein Protokoll (Wegprotokoll), None ohne Router. OSError: ging nicht"""
        w = self.wirt
        if weg['modus'] in ('direkt', 'aus') and not weg['lesen']:
            if os.path.exists(w.p(f'.{i}.tor')):
                self.torweg_aus(i, vm)
            self.netz({'id': i, 'an': weg['modus'] != 'aus'})
            if weg['modus'] == 'aus':
                time.sleep(1.2)               # der Filter sieht alle halbe Sekunde nach
            return None
        if not self.weg_kann():
            raise OSError('Der Router für diesen Weg fehlt noch. Starte die Analyse noch einmal, dann wird er geladen.')
        if os.path.exists(w.p(f'.{i}.tor')) or self.tor_lebt(i):
            self.torweg_aus(i, vm)
            time.sleep(0.5)
        f = self.torweg_an(i, vm, weg)
        if f:
            raise OSError(f)
        log, teile = Wegprotokoll(w.p(*self.weg_dateien(i)[1][0])), ((f'.{i}.tor.lauf', 'tor.log') if w.wsl or not WIN else (f'.{i}.tor.log',))
        ende = time.time() + (240 if weg['modus'] == 'tor' else 70)
        while time.time() < ende:
            halt()
            time.sleep(0.4)
            try:
                with open(w.p(*teile), errors='replace') as g:
                    t = g.read()[-20000:]
            except OSError:
                t = ''
            m = re.search(r'WEG FEHLER ([^\r\n]*)', t)
            if m:
                raise OSError('Der Weg ins Netz ging nicht auf: ' + m[1][:220])
            if 'WEG BEREIT' in t or weg['modus'] == 'tor' and 'Bootstrapped 100%' in t:
                log.lesen()
                if log.ca or not (weg['lesen'] or weg['modus'] == 'falsch'):
                    return log
            if weg['modus'] == 'tor' and (p := re.findall(r'Bootstrapped (\d+)%', t)):
                sag(f'Verbindet sich mit Tor … {p[-1]} %')
        raise OSError('Der Weg ins Netz ging nicht auf: ' + ('Tor kommt nicht zustande. Gibt es in diesem Land gerade keinen Ausgang?' if weg['modus'] == 'tor' else 'der Router antwortet nicht.'))

    def torweg_an(self, i, vm, weg=None):
        """Eine laufende VM ab jetzt ueber Tor (oder einen anderen Weg): Router starten, tx-Umleitung in QEMU einbauen (QMP), dann .ID.tor
        fuer den Filter"""
        w = self.wirt
        f = self.tor_router(i, vm['n'], weg)
        if f:
            return f
        objekte = self.qmp(vm, ('qom-list', {'path': '/objects'}))
        if objekte is None:
            return 'Die VM antwortet nicht.'
        if not any(o.get('name') == 'torweg' for o in objekte):
            _, tab, tein, _ = self.tor_pfade(i, vm['n'])
            for k, x in (('tor-ab', tab), ('tor-ein', tein)):
                adr = {'type': 'inet', 'data': {'host': '127.0.0.1', 'port': x}} if x.isdigit() else {'type': 'unix', 'data': {'path': x}}
                self.qmp(vm, ('chardev-add', {'id': k, 'backend': {'type': 'socket', 'data': {'addr': adr, 'server': True, 'wait': False}}}))
            if self.qmp(vm, ('object-add', {'qom-type': 'filter-redirector', 'id': 'torweg', 'netdev': 'netz', 'queue': 'tx',
                                            'outdev': 'tor-ab', 'indev': 'tor-ein', 'position': 'head'})) is None:
                return 'QEMU kann die Umleitung nicht einbauen.'
        self.tor_datei(i, vm['n'], (weg or {}).get('modus', 'tor'))
        return None

    def tor_datei(self, i, n, modus='tor'):
        lan, tab, tein, _ = self.tor_pfade(i, n)
        with open(self.wirt.p(f'.{i}.tor'), 'w') as f:
            json.dump({'gw': lan, 'ab': tab, 'ein': tein, 'modus': modus}, f)

    def torweg_aus(self, i, vm):
        """Wieder direkt: der Filter gibt die Pakete wieder QEMUs NAT, dann Umleitung raus und Router aus"""
        try:
            os.remove(self.wirt.p(f'.{i}.tor'))
        except OSError:
            pass
        time.sleep(0.8)                       # der Filter sieht alle halbe Sekunde nach
        self.qmp(vm, ('object-del', {'id': 'torweg'}), ('chardev-remove', {'id': 'tor-ab'}), ('chardev-remove', {'id': 'tor-ein'}))
        self.tor_stopp(i)
        return None

    def tor(self, d):
        """Die Seite (Internet-Fenster, Bearbeiten): VM ueber Tor oder direkt"""
        i = str(d.get('id', ''))
        vm = self.vms.get(i)
        if not vm or not self.lebt(vm):
            return {'fehler': 'Die VM ist aus. Die Wahl gilt beim nächsten Einschalten.'}
        if vm.get('lv'):
            return {'fehler': 'Diese VM betreibt der Virtual Machine Manager, ihr Netz macht er.'}
        if vm.get('privat'):
            return {'fehler': 'Privat surfen geht immer über Tor.'}
        weg = self.analysen.get(i, {}) if self.analysen.get(i, {}).get('stand') == 'laeuft' else {}
        if (weg.get('weg') or {}).get('modus', 'direkt') != 'direkt' or (weg.get('weg') or {}).get('lesen'):
            return {'fehler': 'Diese Analyse hat ihren eigenen Weg ins Netz, er steht im Fenster „Neue Analyse“.'}
        try:                                  # ihr Filter kann Tor erst, wenn ein Hilfsprogramm ab 13 ihn gestartet hat
            with open(self.wirt.p(f'.{i}.sperre')) as f:
                neu = len(json.load(f)) >= 7
        except (OSError, ValueError):
            neu = False
        if not neu:
            return {'fehler': 'Das geht bei dieser VM erst, wenn du sie einmal aus- und wieder einschaltest.'}
        f = self.torweg_an(i, vm) if d.get('an') else self.torweg_aus(i, vm)
        return {'fehler': f} if f else {'ok': bool(d.get('an'))}

    # ── Die Windows-Analyse-VM: ein Programm hinein, laufen lassen, aufzeichnen, Bericht, zuruecksetzen ──
    def analyse_werkzeuge(self):
        """Sysmon und Process Monitor von Microsoft (ANALYSE_WERKZEUGE), einmal geholt und hier aufbewahrt. {name: pfad} oder Fehlertext"""
        w, out = self.wirt, {}
        os.makedirs(w.p('werkzeuge'), exist_ok=True)
        for url, name in ANALYSE_WERKZEUGE:
            ziel = w.p('werkzeuge', name)
            if not os.path.exists(ziel):
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'glappa'}), timeout=120, context=TLS) as r:
                        z = zipfile.ZipFile(io.BytesIO(r.read()))
                    drin = next(n for n in z.namelist() if n.lower() == name.lower())   # Microsoft schreibt sie mal klein, mal gross
                    with open(ziel + '.teil', 'wb') as f:
                        f.write(z.read(drin))
                    os.replace(ziel + '.teil', ziel)
                except (OSError, KeyError, StopIteration, zipfile.BadZipFile) as e:
                    return f'{name} ließ sich nicht von Microsoft laden: {e!r}'
            out[name] = ziel
        return out

    def antwort_cd_analyse(self, i, tarn):
        """Die Antwort-CD der Analyse-VM: ANALYSE_ANTWORT (mit Rechner- und Benutzernamen der Tarnung), Einrichten, Agent,
        Sysmon-Regeln, Sysmon und Procmon"""
        w = self.wirt
        werkzeuge = self.analyse_werkzeuge()
        if isinstance(werkzeuge, str):
            raise OSError(werkzeuge)
        befehle = ''.join(f'\n        <RunSynchronousCommand wcm:action="add"><Order>{n}</Order><Path>reg add HKLM\\SYSTEM\\Setup\\LabConfig /v {k} /t REG_DWORD /d 1 /f</Path>'
                          '</RunSynchronousCommand>' for n, k in enumerate(('BypassTPMCheck', 'BypassSecureBootCheck', 'BypassRAMCheck', 'BypassCPUCheck'), 1))
        teile = {'autounattend.xml': analyse_antwort(befehle, tarn, bool(self.pro_lesen(i))),
                 'einrichten.ps1': ANALYSE_EINRICHTEN, 'wartung.ps1': ANALYSE_AGENT, 'regeln.xml': ANALYSE_SYSMON}
        dateien = []
        for name, text in teile.items():
            p = w.p(f'.{i}.{name}')
            with open(p, 'w', encoding='utf-8-sig' if name.endswith('.ps1') else 'utf-8', newline='\r\n' if name.endswith(('.cmd', '.ps1')) else '\n') as f:
                f.write(text.replace('\r\n', '\n'))
            dateien.append((name, p))
        dateien += [(n, p) for n, p in werkzeuge.items()]
        cd = w.p(f'.{i}.antwort.iso')
        try:
            cd_abbild(cd, dateien)
        finally:
            for n, p in dateien[:len(teile)]:
                os.remove(p)
        return w.q(f'.{i}.antwort.iso')

    def analyse_stand(self, i, ab=0):
        """Was die Analyse von VM i gerade tut (live: die Ereignisse ab Nummer ab, dazu das Netz aus dem Mitschnitt), und der
        letzte Bericht"""
        a = self.analysen.get(i)
        if not a:
            return {'stand': 'nichts'}
        out = {k: v for k, v in a.items() if k not in ('bericht', 'live')}
        live = a.get('live', [])
        out.update(live=live[ab:], n=len(live))
        if a.get('stand') == 'fertig':
            out['bericht'] = a.get('bericht')
        return out

    def analysesteuer(self, d):
        """Waehrend eine Analyse laeuft: stopp (gleich auswerten) oder mehr (sekunden laenger), wie bei any.run. Stopp geht immer: vor
        dem Lauf bricht es ab, waehrend der Bericht in Windows entsteht (oder haengt), nimmt es, was die Live-Ansicht schon hat"""
        i = str(d.get('id', ''))
        vm, a = self.vms.get(i), self.analysen.get(i, {})
        if d.get('was') == 'eilig':             # nicht warten, bis Windows ausgestattet ist und lange genug laeuft (analyse_lauf)
            if a.get('stand') != 'laeuft':
                return {'fehler': 'Gerade wartet keine Analyse.'}
            a['eilig'] = True
            return {'ok': True}
        if d.get('was') == 'stopp' and a.get('stand') == 'laeuft' and not a.get('laeuft'):
            a['abbruch'] = time.time()         # analyse_lauf sieht es in jeder Warteschleife
            return {'ok': 'abbruch'}
        if d.get('was') == 'stopp' and a.get('stand') != 'laeuft':
            return {'ok': 'schon zu Ende'}
        if not vm or not a.get('laeuft') or not vm.get('draht'):
            return {'fehler': 'Gerade läuft kein Programm.'}
        if d.get('was') == 'stopp':            # zweimal Stopp, oder Windows reagiert nicht darauf: gleich aufhoeren (analyse_lauf)
            if a.get('stopp'):
                a['abbruch'] = time.time()
                return {'ok': 'abbruch'}
            a['stopp'] = time.time()
        try:
            vm['draht'].senden(b'STOPP\n' if d.get('was') == 'stopp' else b'MEHR %d\n' % max(10, min(int(d.get('sekunden') or 60), 900)))
        except (OSError, ValueError):
            return {'fehler': 'Windows antwortet nicht.'}
        return {'ok': True}

    def ablage_rein(self, d):
        """Vom PC eingefuegt (Strg+V im Fenster der Analyse-VM): der Text in die Zwischenablage von Windows, ueber den Agent. Die
        Analyse-VM hat keinen Gasttreiber dafuer (er verriete die VM), darum nicht wie bei den anderen ueber QEMU"""
        i = str(d.get('id', ''))
        vm, text = self.vms.get(i), str(d.get('text', ''))[:1000000]
        if not vm or not vm.get('analyse'):
            return {'fehler': 'Die Analyse-VM ist aus.'}
        if self.analysen.get(i, {}).get('stand') == 'laeuft':
            return {'fehler': 'Während eine Analyse läuft, geht die Zwischenablage nicht.'}
        dr = vm.setdefault('draht', AgentDraht(self, vm))
        if not dr.schloss.acquire(timeout=3):
            return {'fehler': 'Windows ist gerade beschäftigt.'}
        try:
            b64 = base64.b64encode(text.encode('utf-8'))
            dr.senden(b'ABLAGE\n' + b''.join(b64[k:k + 4096] + b'\n' for k in range(0, len(b64), 4096)) + b'ENDE\n')
            ende = time.time() + 5
            while (rest := ende - time.time()) > 0:
                if dr.zeile(rest) == b'ERHALTEN':
                    return {'ok': True}
            return {'fehler': 'Windows hat den Text nicht angenommen (startet es noch?).'}
        except OSError:
            return {'fehler': 'Windows antwortet nicht.'}
        finally:
            dr.schloss.release()

    # ── Analyse-VM als Windows 11 Pro: der eigene Schluessel liegt nur hier (.ID.pro), die Seite sieht ihn nicht wieder ──
    def pro_lesen(self, i):
        try:
            with open(self.wirt.p(f'.{i}.pro'), encoding='utf-8') as f:
                p = json.load(f)
            return p if isinstance(p, dict) and p.get('schluessel') else None
        except (OSError, ValueError, AttributeError):
            return None

    def pro_schreiben(self, i, p):
        self.geheim_schreiben(json.dumps(p).encode(), f'.{i}.pro')

    def lizenz(self, i):
        """Fuer die Seite: ist die Pro-VM aktiviert, und was Windows dazu sagt (ohne den Schluessel). None: eine Evaluation"""
        p = self.pro_lesen(i)
        return p and {'aktiviert': bool(p.get('aktiviert')), 'text': p.get('text', ''), 'versuche': p.get('versuche', 0), 'zeit': p.get('zeit', 0),
                      'ende': '…' + p['schluessel'][-5:]}

    def aktivieren(self, i, d):
        """Den eigenen Schluessel in Windows setzen und aktivieren (Agent AKTIVIEREN). d: der Draht zum Agent, sein Schloss haelt man.
        Merkt sich das Ergebnis in .ID.pro"""
        p = self.pro_lesen(i)
        if not p:
            return None
        d.senden(f'AKTIVIEREN {p["schluessel"]}\n'.encode())
        text, ok, ende = 'Windows antwortet nicht.', False, time.time() + 150
        while (rest := ende - time.time()) > 0:
            z = d.zeile(rest)
            if z and z.startswith(b'AKTIV '):
                st, _, text = z[6:].decode('utf-8', 'replace').strip().partition(' ')
                ok = st == '1'
                break
        p.update(aktiviert=ok, text=text[:240], zeit=time.time(), versuche=0 if ok else p.get('versuche', 0) + 1)
        self.pro_schreiben(i, p)
        return p

    def pro_warten(self, i, vm, d, lz):
        """Vor dem sauberen Stand (Wache): eine Pro-VM erst aktivieren, bis zu dreimal im Abstand von zwei Minuten (ueber Tor geht
        es manchmal nicht). True: noch nicht aufnehmen"""
        p = self.pro_lesen(i)
        if not p or p.get('aktiviert') or p.get('versuche', 0) >= 3:
            return False
        vm['einrichtung'] = {'phase': 'aktivieren', 'laufzeit': lz, 'text': p.get('text', ''), 'versuche': p.get('versuche', 0)}
        if time.time() - p.get('zeit', 0) >= 120:
            p = self.aktivieren(i, d)
            vm['einrichtung'].update(text=p.get('text', ''), versuche=p.get('versuche', 0))
        return True

    def analysepro(self, d):
        """Analyse-VM als Windows 11 Pro. was neu: den Schluessel fuer eine neue VM merken (vor dem ersten Start). was aktivieren:
        jetzt (wieder) aktivieren, auf Wunsch mit einem anderen Schluessel; klappt es, nimmt sie den sauberen Stand neu auf"""
        i = str(d.get('id', ''))
        schluessel = re.sub(r'\s', '', str(d.get('schluessel', ''))).upper()
        if not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': 'Falsche Kennung'}
        if schluessel and not re.fullmatch(r'[A-Z0-9]{5}(-[A-Z0-9]{5}){4}', schluessel):
            return {'fehler': 'Ein Product Key sieht so aus: XXXXX-XXXXX-XXXXX-XXXXX-XXXXX'}
        if schluessel == PRO_SETUP:
            return {'fehler': 'Das ist der allgemeine Installationsschlüssel von Microsoft: er aktiviert nicht. Nimm deinen eigenen.'}
        self.w()
        if d.get('was') == 'neu':
            if not schluessel:
                return {'fehler': 'Ohne Schlüssel geht es nicht.'}
            try:
                self.pro_schreiben(i, {'schluessel': schluessel, 'aktiviert': False, 'versuche': 0, 'zeit': 0})
            except (OSError, subprocess.TimeoutExpired) as e:
                return {'fehler': str(e)[:200]}
            return {'ok': True}
        p, vm = self.pro_lesen(i), self.vms.get(i)
        if not p:
            return {'fehler': 'Diese Analyse-VM ist keine Pro-VM.'}
        if not vm or not self.lebt(vm) or not vm.get('analyse'):
            return {'fehler': 'Dafür muss sie laufen.'}
        if self.analysen.get(i, {}).get('stand') == 'laeuft':
            return {'fehler': 'Gerade läuft eine Analyse: danach.'}
        if schluessel and schluessel != p['schluessel']:
            p.update(schluessel=schluessel, aktiviert=False, versuche=0)
            self.pro_schreiben(i, p)
        dr = vm.setdefault('draht', AgentDraht(self, vm))
        if not dr.schloss.acquire(timeout=20):
            return {'fehler': 'Windows ist gerade beschäftigt, gleich nochmal.'}
        try:
            if not dr.ping(10):
                return {'fehler': 'Der Agent in Windows antwortet nicht (startet sie noch?).'}
            p = self.aktivieren(i, dr)
        except OSError as e:
            return {'fehler': str(e)[:200]}
        finally:
            dr.schloss.release()
        if p.get('aktiviert'):                 # der saubere Stand war noch nicht aktiviert: die Wache nimmt ihn neu auf
            try:
                os.remove(self.wirt.p(f'.{i}.sauber'))
            except OSError:
                pass
        return {'ok': True, 'lizenz': self.lizenz(i)}

    def bild_senden(self, vm, d):
        """Die Aufloesung, die zum Fenster auf der Seite passt (bildgroesse), an Windows (Agent: BILD). Die Antwort liest, wer
        gerade liest (sie wird uebergangen)"""
        if vm.get('bildwunsch'):
            try:
                d.senden(b'BILD %d %d\n' % vm['bildwunsch'])
            except OSError:
                pass

    def virtmaus(self, vm, an):
        """Die virtio-Maus, die seit dem Start in der VM steckt: auf sie umschalten (an) oder zurueck aufs Tablet. Sie reicht jede
        Bewegung sofort und ganz weiter. False: die VM hat keine, oder ihr System hat keinen Treiber dafuer (Windows)"""
        s = self.qmp(vm, ('x-query-virtio-status', {'path': '/machine/peripheral/virtmaus/virtio-backend'}))
        if 'DRIVER_OK' not in str((s or {}).get('status')):
            return False
        return self.umschalten(vm, 'Virtio Mouse' if an else 'Tablet')

    def maeuse(self, vm):
        """Die Zeigergeraete der VM, wie QEMU sie nennt: [(dran, Nummer, Name)]"""
        return [(bool(a), n, name.strip()) for a, n, name in
                re.findall(r'(\*?) *Mouse #(\d+): (.*)', self.qmp(vm, ('human-monitor-command', {'command-line': 'info mice'})) or '')]

    def umschalten(self, vm, name):
        """QEMU nimmt ab jetzt das Zeigergeraet mit name. False: die VM hat keins"""
        ziel = next((m for m in self.maeuse(vm) if name in m[2]), None)
        if ziel and not ziel[0]:
            self.qmp(vm, ('human-monitor-command', {'command-line': f'mouse_set {ziel[1]}'}))
        return bool(ziel)

    def usbmaus(self, vm, an):
        """Wie virtmaus, mit einer Maus am USB-Anschluss: sie kommt beim ersten Spiel dazu und bleibt dann stecken. Ob sie steckt, sagt
        QEMU selbst (dieses Programm kann inzwischen neu gestartet haben). False: die VM nimmt keine"""
        if self.umschalten(vm, USBMAUS if an else 'Tablet'):
            return True
        if an:                                 # sobald Windows sie benutzt, schaltet QEMU von selbst auf sie um
            return self.qmp(vm, ('device_add', {'driver': 'usb-mouse', 'id': 'spielmaus'})) is not None or self.umschalten(vm, USBMAUS)
        self.usbmaus_ab(vm)                    # ohne Tablet: danach ist wieder die Maus von vorher dran
        return True

    def ps2maus(self, vm, an):
        """Windows XP mit aufl.exe ab Fassung 3: die Schritte gehen durch den Zeigerdraht, Tasten und Rad an die Maus am PS/2-Anschluss, die
        steckt immer und hat dort einen Treiber. Die USB-Maus wird nur alle 8 ms gefragt und schafft je Mal 127 Punkte: ein schneller
        Schwenk lief dort noch eine halbe Sekunde nach"""
        draht = vm.get('zeigerdraht')
        if an and not (draht and draht.kann()) or not vm.get('xpzeiger') or not self.umschalten(vm, PS2MAUS if an else 'Tablet'):
            return False
        vm['schritte'] = an
        return True

    def usbmaus_ab(self, vm):
        """Sie wieder abziehen. True: sie steckte"""
        return self.qmp(vm, ('device_del', {'id': 'spielmaus'})) is not None

    def bruecke_da(self):
        """Liegt die 3D-Bruecke fuer Windows XP auf diesem PC? Nur unter Linux selbst: sie braucht einen Bildschirm und die Karte"""
        return sys.platform.startswith('linux') and not self.wirt.wsl and os.access(BRUECKE, os.X_OK)

    def karte_holen(self):
        """Gehoert die NVIDIA-Karte gerade den Windows-VMs (vfio-pci), holt glappa-rtx sie fuer die 3D-Bruecke (Schalter in RTX, einmal mit
        Passwort eingerichtet). Liefert '' oder, warum es gerade nicht geht. Ohne den Schalter zeichnet die Bruecke auf der anderen Karte"""
        if not os.path.exists(RTX):
            return ''
        try:
            r = lauf(['sudo', '-n', RTX, '--linux'], timeout=90)
        except (OSError, subprocess.SubprocessError):
            return ''
        z = (r.stderr or '').strip().splitlines()
        return z[-1] if r.returncode and z and not z[-1].startswith('sudo:') else ''

    def bruecke_an(self, i, plan):
        """Sie laeuft fuer sich (auch wenn dieses Programm neu startet) und endet, sobald die VM aus ist"""
        rest = ','.join(str(k) for k in range(self.wirt.kerne) if k not in (plan or []))
        with open(self.wirt.p(f'{i}.bruecke.log'), 'w') as f:
            subprocess.Popen([BRUECKE, i, self.wirt.q(f'.{i}.lauf'), rest], stdin=subprocess.DEVNULL, stdout=f, stderr=f, start_new_session=True)

    def direkt(self, d):
        """Windows XP jetzt direkt auf den Bildschirm dieses PCs (schirm der Bruecke), ohne Browser"""
        i = str(d.get('id', ''))
        if not re.fullmatch(r'[a-z0-9]{1,16}', i) or not self.vms.get(i, {}).get('bruecke'):
            return {'fehler': 'Für diese VM läuft die 3D-Brücke nicht. Schalte sie einmal aus und wieder ein.'}
        r = lauf(['pkill', '-USR1', '-f', f'/schirm /dev/shm/glappa-gpu-{i} '], timeout=10)
        return {'ok': 'an'} if r.returncode == 0 else {'fehler': 'Das Fenster der 3D-Brücke läuft nicht. Schalte die VM einmal aus und wieder ein.'}

    def spielmaus(self, d):
        """Fuer Spiele: eine zweite Maus, die nur Bewegungen meldet, die Seite haelt derweil den Zeiger fest (turbo.js fangen). Am besten
        die, die schon in ihr steckt (virtmaus, ps2maus), sonst eine per USB (usbmaus)"""
        vm = self.vms.get(str(d.get('id', '')))
        if not vm or vm.get('analyse') or vm.get('lv'):
            return {'fehler': 'Diese VM ist aus.'}
        an = d.get('an') is True
        if self.ps2maus(vm, an) or self.virtmaus(vm, an) or self.usbmaus(vm, an):
            return {'ok': 'an' if an else 'aus'}
        return {'fehler': 'Diese VM nimmt keine zweite Maus, ihr fehlt ein USB-Anschluss.'}

    def bildgroesse(self, d):
        """Das Fenster der Analyse-VM auf der Seite hat w x h Punkte: Windows nimmt die groesste Standard-Aufloesung, die hineinpasst
        (ab 1280 x 720). Ohne Grafiktreiber (der verriete die VM) folgt das Bild dem Fenster sonst nicht, und klein gerechnet ist die
        Schrift nicht zu lesen. Waehrend eine Analyse laeuft, erst danach"""
        i = str(d.get('id', ''))
        vm = self.vms.get(i)
        try:
            w, h = max(640, min(int(d.get('w')), 7680)), max(480, min(int(d.get('h')), 4320))
        except (TypeError, ValueError):
            return {'fehler': 'Falsche Größe'}
        if not vm or not vm.get('analyse'):
            return {'fehler': 'Die Analyse-VM ist aus.'}
        vm['bildwunsch'] = (w, h)
        if self.analysen.get(i, {}).get('stand') == 'laeuft':
            return {'ok': 'danach'}
        dr = vm.setdefault('draht', AgentDraht(self, vm))
        if not dr.schloss.acquire(timeout=2):
            return {'ok': 'danach'}
        try:
            dr.senden(b'BILD %d %d\n' % (w, h))
            ende = time.time() + 6
            while (rest := ende - time.time()) > 0:
                z = dr.zeile(rest)
                if z and z.startswith(b'BILD '):
                    return {'ok': z[5:].decode('utf-8', 'replace')}
            return {'fehler': 'Windows antwortet nicht (startet es noch?).'}
        except OSError:
            return {'fehler': 'Windows antwortet nicht.'}
        finally:
            dr.schloss.release()

    def ablage_raus(self, i, n):
        """Was in Windows zuletzt kopiert wurde (KOPIERT vom Agent), wenn es neuer ist als n"""
        k = (self.vms.get(i) or {}).get('kopiert')
        return {'n': k[0], 'text': k[1]} if k and k[0] > n else {'n': k[0] if k else 0}

    def zeiger_neu(self, vm, z):
        """Vom Agent: ZEIGER <Form> (wie in CSS, eigen: ein Programm malt ihn selbst), KLICK <x> <y> <Breite> <Hoehe>. Windows XP dazu:
        weg (gerade ausgeblendet), fort (keiner sieht mehr zu) und hinter der Form sein Bild, <Bezugspunkt x> <y> <UND> <ODER>, 32 x 32
        Punkte, bei farbigen <Bezugspunkt x> <y> <RRGGBBAA je Punkt>. Wer darauf wartet (zeiger_stand), erfaehrt es gleich"""
        was, *t = z.decode('ascii', 'replace').split()
        with self.zeigerneu:
            s = vm.setdefault('zeiger', {'n': 0, 'form': '', 'klicks': []})
            if was == 'ZEIGER':
                form = t[0] if t and re.fullmatch(r'[a-z-]{3,20}', t[0]) else 'default'
                bild = t[1:] if len(t) in (4, 5) and all(re.fullmatch(r'[0-2]?\d|3[01]', x) for x in t[1:3]) and \
                    all(re.fullmatch(r'[0-9a-f]{256}' if len(t) == 5 else r'[0-9a-f]{8192}', x) for x in t[3:]) else None
                if form == s['form'] and bild == s.get('bild'):
                    return
                s['form'], s['bild'] = form, bild
            elif len(t) == 4 and all(re.fullmatch(r'-?\d{1,5}', x) for x in t):
                s['klicks'] = s['klicks'][-19:] + [(s['n'] + 1, [int(x) for x in t])]
            else:
                return
            s['n'] += 1
            self.zeigerneu.notify_all()

    def zeiger_stand(self, i, n):
        """Der Mauszeiger der Analyse-VM i, sobald er neuer ist als n (hoechstens 20 s warten): {n, form, klicks: [[x, y, Breite, Hoehe]]}"""
        ende = time.time() + 20
        with self.zeigerneu:
            while True:
                vm = self.vms.get(i)
                if not vm:
                    return {'n': n, 'aus': True}
                if vm.get('xpzeiger'):              # Windows XP: solange hier jemand wartet, meldet es seinen Zeiger (Zeigerdraht)
                    vm['zeigerblick'] = time.time()
                    if 'zeigerdraht' not in vm:
                        vm['zeigerdraht'] = Zeigerdraht(self, vm)
                s = vm.get('zeiger')
                if s and s['n'] != n:
                    return {'n': s['n'], 'form': s['form'], **({'maus': vm['zeigerdraht'].maus} if vm.get('zeigerdraht') else {}), **({'bild': s['bild']} if s.get('bild') else {}), 'klicks': [k for m, k in s['klicks'] if m > n] if n else []}
                if (rest := ende - time.time()) <= 0:
                    return {'n': n}
                self.zeigerneu.wait(min(rest, 2))

    def analyseneu(self, d):
        """Die Analyse-VM frisch einrichten: ihr Windows weg (Platte, sauberer Stand), beim naechsten Einschalten installiert es sich
        neu. Fuer Analyse-VMs aus der Zeit vor der Tarnung (A1), die mit diesem Hilfsprogramm nicht mehr reden koennen"""
        i = str(d.get('id', ''))
        if not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': 'Falsche Kennung'}
        self.w()
        if i in self.vms and self.lebt(self.vms[i]):
            return {'fehler': 'Sie läuft noch: erst ausschalten.'}
        self.vms.pop(i, None)
        for f in (f'{i}.qcow2', f'.{i}.sauber', f'.{i}.zustand', f'.{i}.tarn', f'.{i}.antwort.iso', f'.{i}.tor', f'.{i}.soft.json'):
            try:
                os.remove(self.wirt.p(f))
            except OSError:
                pass
        if p := self.pro_lesen(i):             # Pro: der Schluessel bleibt, das frische Windows wird wieder aktiviert
            p.update(aktiviert=False, versuche=0, zeit=0, text='')
            self.pro_schreiben(i, p)
        return {'ok': 'neu'}

    def analysen_liste(self, i):
        """Die Berichte, die von den Laeufen der Analyse-VM i geblieben sind (analysen/ID/NR, die VM selbst ist weg), neueste zuerst:
        [{nr, name, link, start, sekunden, bilder, abgebrochen, gestartet, pcap (Bytes)}]"""
        self.berichte_raeumen()
        out, wo = [], self.wirt.p('analysen', i) if re.fullmatch(r'[a-z0-9]{1,16}', str(i)) else None
        for nr in sorted(os.listdir(wo), reverse=True)[:200] if wo and os.path.isdir(wo) else []:
            try:
                with open(os.path.join(wo, nr, 'bericht.json'), encoding='utf-8') as f:
                    b = json.load(f)
            except (OSError, ValueError):
                continue
            pr = b.get('probe') or {}
            pcap = os.path.join(wo, nr, 'mitschnitt.pcap')
            out.append({'nr': nr, 'name': pr.get('name', ''), 'link': pr.get('link', ''), 'start': b.get('start', ''), 'sekunden': b.get('sekunden', 0),
                        'bilder': b.get('bilder', 0), 'abgebrochen': b.get('abgebrochen', ''), 'gestartet': pr.get('gestartet'),
                        'pcap': os.path.getsize(pcap) if os.path.exists(pcap) else 0, 'schluessel': os.path.exists(os.path.join(wo, nr, 'schluessel.log')),
                        'weg': b.get('weg'), 'bis': b.get('bis')})
        return {'berichte': out}

    def berichte_raeumen(self):
        """Berichte, deren Frist um ist (im Fenster "Neue Analyse" gewaehlt, Datei bis: Unix-Zeit), loeschen: beim Oeffnen der Liste und jede
        Stunde (analyse_wache)"""
        oben = self.wirt.p('analysen')
        for i in os.listdir(oben) if os.path.isdir(oben) else []:
            for nr in os.listdir(os.path.join(oben, i)) if re.fullmatch(r'[a-z0-9]{1,16}', i) else []:
                try:
                    with open(os.path.join(oben, i, nr, 'bis')) as f:
                        if re.fullmatch(r'\d{8}-\d{6}', nr) and float(f.read()) < time.time():
                            f.close()
                            shutil.rmtree(os.path.join(oben, i, nr), ignore_errors=True)
                except (OSError, ValueError):
                    pass

    def berichtweg(self, d):
        """Einen Bericht loeschen, mit Bildern und Mitschnitt (Knopf in der Liste)"""
        i, nr = str(d.get('id', '')), str(d.get('nr', ''))
        if not re.fullmatch(r'[a-z0-9]{1,16}', i) or not re.fullmatch(r'\d{8}-\d{6}', nr):
            return {'fehler': 'Diesen Bericht gibt es nicht.'}
        if self.analysen.get(i, {}).get('nr') == nr:
            if self.analysen[i].get('stand') == 'laeuft':
                return {'fehler': 'Diese Analyse läuft noch.'}
            del self.analysen[i]
        shutil.rmtree(self.wirt.p('analysen', i, nr), ignore_errors=True)
        return {'ok': not os.path.exists(self.wirt.p('analysen', i, nr))}

    def soft_holen(self, i, d):
        """Was in Windows installiert ist (Agent: SOFT), fuer das Fenster "Neue Analyse": in .ID.soft.json"""
        d.senden(b'SOFT\n')
        ende = time.time() + 40
        while time.time() < ende:
            z = d.zeile(2)
            if z and z.startswith(b'SOFT '):
                x = json.loads(base64.b64decode(z[5:]))
                with open(self.wirt.p(f'.{i}.soft.json'), 'w', encoding='utf-8') as f:
                    json.dump(x, f, ensure_ascii=False)
                return x

    def analysesoft(self, i):
        try:
            with open(self.wirt.p(f'.{i}.soft.json') if re.fullmatch(r'[a-z0-9]{1,16}', str(i)) else '', encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def analyse_datei(self, i, nr, name):
        """Was von einem Lauf geblieben ist: bericht.json, mitschnitt.pcap (fuer Wireshark), schluessel.log (damit es das HTTPS darin liest)"""
        if not (re.fullmatch(r'[a-z0-9]{1,16}', str(i)) and re.fullmatch(r'\d{8}-\d{6}', str(nr)) and name in ('bericht.json', 'mitschnitt.pcap', 'schluessel.log')):
            return None
        try:
            with open(self.wirt.p('analysen', i, nr, name), 'rb') as f:
                return f.read()
        except OSError:
            return None

    def analyse_bild(self, i, nr, n):
        p = self.wirt.p('analysen', i, str(nr), f'bild-{int(n):03d}.png') if re.fullmatch(r'\d{8}-\d{6}', str(nr)) and str(n).isdigit() else None
        try:
            return open(p, 'rb').read() if p else None
        except OSError:
            return None

    def analyse_los(self, h, d):
        """Die Seite schickt ein Programm (der Rumpf der Anfrage): es laeuft in der Analyse-VM i, sekunden lang"""
        n, i = int(h.headers.get('Content-Length', 0)), str(d.get('id', ''))
        RUF.vorbereiten()                       # die Listen fuer den Ruf schon jetzt holen und lesen, bis das Programm laeuft
        h.close_connection = True
        vm = self.vms.get(i)
        if n > 256 << 20:
            return {'fehler': 'Höchstens 256 MB.'}
        teile, rest = [], n
        while rest > 0:
            b = h.rfile.read(min(rest, 1 << 20))
            if not b:
                return {'fehler': 'Die Datei kam nicht ganz an.'}
            teile.append(b)
            rest -= len(b)
        daten = b''.join(teile)
        if not vm or not vm.get('analyse'):
            return {'fehler': 'Die Analyse-VM ist aus.'}
        if self.analysen.get(i, {}).get('stand') == 'laeuft':
            return {'fehler': 'Es läuft schon eine Analyse.'}
        # Wie lange: 0 heisst, bis man auf der Seite beendet (so lange, wie man in der VM ausprobieren will), sonst 10 s bis 24 h
        sek = int(d['sekunden']) if str(d.get('sekunden', '')).isdigit() else 0
        sek = sek and max(10, min(sek, 86400))
        weg = self.weg_wahl(d)
        if isinstance(weg, str):
            return {'fehler': weg}
        opt = {'ort': d.get('ort') if d.get('ort') in ('downloads', 'temp', 'desktop', 'appdata', 'benutzer', 'dokumente', 'windows', 'c') else 'downloads',
               'befehl': str(d.get('befehl', ''))[:500], 'rechte': 'benutzer' if d.get('rechte') == 'benutzer' else 'admin',
               'msi': 'fenster' if d.get('msi') == 'fenster' else 'still', 'uac': 'nein' if d.get('uac') == 'nein' else 'ja',
               'region': d['region'] if re.fullmatch(r'[a-z]{2}-[A-Z]{2}', str(d.get('region', ''))) else '', 'klick': 'ja' if d.get('klick') == 'ja' else 'nein'}
        verbergen = d.get('verbergen') == 'ja'
        tage = int(d['tage']) if str(d.get('tage', '')).isdigit() and 0 < int(d['tage']) <= 3650 else 0     # so lange bleibt der Bericht, 0: immer
        link = str(d.get('link', '')).strip()
        if link:                                # statt einer Datei eine Adresse: sie geht im Browser in Windows auf (Agent: LINK)
            if not re.fullmatch(r'https?://[^\s"<>\\]{1,2000}', link):
                return {'fehler': 'Die Adresse muss mit http:// oder https:// anfangen und darf keine Leerzeichen haben.'}
            name, daten = link, link.encode()
            if d.get('surfen') == 'ja':
                opt['aufrufe'] = 'nein'
            opt.update(link=link, browser=d.get('browser') if d.get('browser') in ('chrome', 'edge', 'firefox') else 'chrome')
        else:
            name = re.sub(r'[^\w.-]', '_', str(d.get('name', 'probe.exe')))[:80] or 'probe.exe'
            if d.get('endung') != 'nein':
                name = richtige_endung(name, daten)
            if verbergen:                       # auch in Windows heisst sie dann nichtssagend: ihr Name steht nirgends
                name = uuid.uuid4().hex[:8] + os.path.splitext(name)[1]
        nr = time.strftime('%Y%m%d-%H%M%S')
        self.analysen[i] = {'stand': 'laeuft', 'schritt': 'Bereite vor …', 'nr': nr, 'name': name, 'sekunden': sek, 'bilder': 0, 'seit': time.time(),
                            'md5': hashlib.md5(daten).hexdigest(), 'sha256': hashlib.sha256(daten).hexdigest(), 'einstellungen': opt, 'maus': d.get('maus') != 'nein',
                            'groesse': 0 if link else len(daten), 'weg': weg[1],
                            **({'verborgen': True} if verbergen else {}), **({'tage': tage} if tage else {}),
                            **({'link': link} if link else {})}
        if link:
            daten = b''
        threading.Thread(target=self.analyse_lauf, args=(i, vm, name, daten, sek, nr, opt, weg[0]), daemon=True).start()
        return {'ok': nr}

    # ── Die Analyse-VM als Vorlage (ab Hilfsprogramm 19): ihr fertig eingerichtetes Windows liegt in ID.qcow2, sein Arbeitsspeicher im
    # sauberen Stand in .ID.zustand. Jeder Lauf startet daraus (-incoming), mit einer eigenen Wegwerf-Platte .ID.lauf/wegwerf.qcow2 ueber
    # der Vorlage, und ist nach dem Ausschalten weg: die Vorlage schreibt keiner mehr an. Nur ein Vorlage-Lauf (Einrichten, andere
    # Hardware, neuer Agent) bootet Windows von ihr und nimmt danach den sauberen Stand neu auf. Vorher (bis 18) lag der saubere Stand als
    # Schnappschuss in der Platte (savevm/loadvm), und nach jeder Analyse ging dieselbe VM darauf zurueck ──
    def vorlage(self, i):
        """Der saubere Stand der Analyse-VM i: {art: datei, sig (stand_kennung), agent (Fassung), vorlaeufig, zeit} oder None"""
        try:
            with open(self.wirt.p(f'.{i}.sauber')) as f:
                v = json.load(f)
        except (OSError, ValueError):
            return None
        return v if isinstance(v, dict) and v.get('art') == 'datei' and os.path.exists(self.wirt.p(f'.{i}.zustand')) else None

    def vorlage_passt(self, i, sig, vorlaeufig=True):
        """Kann ein Lauf aus dem sauberen Stand starten? Er muss zur Hardware passen, wie QEMU jetzt startet (sig), und den Agent haben,
        den dieses Hilfsprogramm kennt. Ein vorlaeufiger (aufgenommen, bevor Windows fertig war) nur mit vorlaeufig"""
        v = self.vorlage(i)
        return bool(v) and v.get('sig') == sig and v.get('agent') == agent_fassung() and (vorlaeufig or not v.get('vorlaeufig'))

    def takt_angleichen(self, i, argv, tsc):
        """argv mit dem Takt der TSC (tsc_hz), den der saubere Stand hat. Der PC misst ihn bei jedem Start neu, und es kommt fast nie
        genau dasselbe heraus (3417,599 MHz, dann 3417,600): damit passte der Stand nach jedem Neustart des PCs nicht mehr, und Windows
        lief sich wieder eine Viertelstunde warm. Passt alles andere, gilt der Takt von damals (KVM gleicht bis 250 ppm aus, das hier sind
        hoechstens 15). tsc: der Takt in argv, in Hz"""
        soll = (self.vorlage(i) or {}).get('sig')
        for k in sorted(range(-50, 51), key=abs) if soll and tsc else ():       # KVM rechnet in kHz
            neu = [a.replace(f'tsc-frequency={tsc}', f'tsc-frequency={tsc + k * 1000}') for a in argv]
            if stand_kennung(' '.join(neu)) == soll:
                return neu
        return argv

    def vorlage_auffrischen(self, i, sig):
        """Passt am sauberen Stand nur der Agent nicht mehr (das Hilfsprogramm bringt einen neueren mit)? Dann muss Windows nicht neu
        starten und wieder TARN_LAUFZEIT lang laufen: ein Vorlage-Lauf macht im alten Stand weiter, bekommt den neuen Agent und nimmt den
        Stand gleich neu auf. Er schreibt dabei auf die Vorlage: ab jetzt passt der alte Stand nicht mehr zur Platte (.ID.sauber weg)"""
        v = self.vorlage(i)
        if not v or v.get('sig') != sig or v.get('vorlaeufig') or not v.get('agent') or v['agent'] >= agent_fassung():
            return False
        os.remove(self.wirt.p(f'.{i}.sauber'))
        return True

    def vorlage_umstellen(self, i):
        """Vor dem ersten Vorlage-Lauf einer Analyse-VM von vor Hilfsprogramm 19: ihre Platte geht auf den alten Schnappschuss "sauber"
        zurueck (dort war Windows sauber), dann ist er weg (der neue kommt als Datei). None, oder was nicht ging"""
        if not any(b['name'] == 'sauber' for b in self.bilder(i)):
            return None
        w = self.wirt
        for f in (f'.{i}.zustand', f'.{i}.sauber'):     # ein Stand als Datei passte nicht mehr zur zurueckgesetzten Platte
            try:
                os.remove(w.p(f))
            except OSError:
                pass
        for a in (['-a', 'sauber'], ['-d', 'sauber']):
            r = lauf(w.cmd([w.img, 'snapshot', *a, w.q(f'{i}.qcow2')]), timeout=900)
            if r.returncode:
                return 'Den alten sauberen Stand konnte qemu-img nicht übernehmen: ' + (r.stderr or r.stdout)[-200:]
        return None

    def ruhe_abwarten(self, i, vm, d, halt=lambda: None):
        """Vor dem sauberen Stand: Windows die richtige Uhrzeit geben, damit es jetzt nachholt, was faellig ist, und warten, bis es still
        ist (8 s lang unter 12 % seiner Kerne, hoechstens RUHE_ZEIT). Mitten darin aufgenommen, ginge es in jedem Lauf von vorn los, und
        das Programm startete erst nach einer Minute. Laesst sich die Last nicht messen (last): eine feste Zeit"""
        try:
            d.senden(b'ZEIT %d\n' % int(time.time()))
            d.ping(10)
        except OSError:
            return
        still, blind, ende = 0, 0, time.time() + RUHE_ZEIT
        for _ in range(4):                      # so lange dauert es, bis alles Faellige anlaeuft
            halt()
            time.sleep(2)
        while still < 4 and blind < 20 and time.time() < ende:
            halt()
            time.sleep(2)
            cpu = (self.last().get(i) or {}).get('cpu')
            still, blind = (still, blind + 1) if cpu is None else (still + 1 if cpu < 12 else 0, 0)

    def vorwaermen(self, vm):
        """Vor dem sauberen Stand einmal Kontextmenue, Startmenue und Explorer auf und wieder zu, wie jemand am PC: beim ersten Mal laedt
        Windows dafuer viel nach, und das kostete sonst in jedem Lauf mehrere Sekunden. Zu geht der Explorer mit Strg+W (Alt+F4 fragte,
        falls er noch nicht da ist, nach dem Herunterfahren)"""
        def taste(*k):
            self.qmp(vm, ('send-key', {'keys': [{'type': 'qcode', 'data': x} for x in k]}))
        def rechts(x, y):
            self.qmp(vm, ('input-send-event', {'events': [{'type': 'abs', 'data': {'axis': a, 'value': int(v * 32767)}} for a, v in (('x', x), ('y', y))]}))
            time.sleep(0.3)
            for an in (True, False):
                self.qmp(vm, ('input-send-event', {'events': [{'type': 'btn', 'data': {'down': an, 'button': 'right'}}]}))
        taste('esc')
        for n in range(2):
            rechts(0.62 + n / 50, 0.12)
            time.sleep(5 if not n else 2)
            taste('esc')
            time.sleep(1)
        taste('meta_l')
        time.sleep(5)
        taste('esc')
        time.sleep(1)
        taste('meta_l', 'e')
        time.sleep(7)
        taste('ctrl', 'w')
        time.sleep(2)

    def vorlage_aufnehmen(self, i, vm, d, vorlaeufig=False):
        """Den sauberen Stand aufnehmen: vorher die DVDs heraus (darin waren Windows und die Antwort-CD mit den Werkzeugen), ein offenes
        Menue zu und die Verbindung des Agents zu (sonst hinge sie im Stand). Dann anhalten, alles Weitere auf eine Wegwerf-Platte
        (blockdev-snapshot-sync: die Vorlage bleibt genau so), den Arbeitsspeicher in .ID.zustand (migrate) und weiter: sie laeuft wie
        ein Lauf, der eben aus dem sauberen Stand gestartet ist"""
        w = self.wirt
        vm['einrichtung'] = {'phase': 'aufnahme'}
        try:                                    # fuer die Liste im Fenster "Neue Analyse", ohne sie geht es auch
            self.soft_holen(i, d)
        except (OSError, ValueError):
            pass
        for k in ('cd', 'post'):
            self.qmp(vm, ('eject', {'id': k, 'force': True}))
        self.vorwaermen(vm)
        for _ in range(2):                      # ein offenes Startmenue oder Fenstermenue zu: sonst steht es in jedem Lauf offen da
            self.qmp(vm, ('send-key', {'keys': [{'type': 'qcode', 'data': 'esc'}]}))
            time.sleep(0.3)
        try:
            d.senden(b'TRENNEN\n')
        except OSError:
            pass
        time.sleep(1.5)
        os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)
        for f in ('wegwerf.qcow2', 'zustand.neu'):
            try:
                os.remove(w.p(f'.{i}.lauf', f))
            except OSError:
                pass
        vm['arbeit'] = True
        try:
            self.qmp(vm, 'stop')
            if self.qmp(vm, ('blockdev-snapshot-sync', {'device': 'platte', 'snapshot-file': w.q(f'.{i}.lauf', 'wegwerf.qcow2'), 'format': 'qcow2'}), zeit=120) is None:
                raise OSError('QEMU legte die Wegwerf-Platte nicht an.')
            vm['wegwerf'] = True
            self.qmp(vm, ('migrate-set-parameters', {'max-bandwidth': 1 << 40}))    # sonst 128 MB/s
            if self.qmp(vm, ('migrate', {'uri': 'file:' + w.q(f'.{i}.lauf', 'zustand.neu')}), zeit=60) is None:
                raise OSError('QEMU schrieb den Arbeitsspeicher nicht weg.')
            ende = time.time() + 1200
            while (st := self.qmp(vm, 'query-migrate', zeit=10) or {}).get('status') != 'completed':
                if st.get('status') in ('failed', 'cancelled') or time.time() > ende:
                    raise OSError('Den sauberen Stand konnte QEMU nicht aufnehmen: ' + str(st.get('error-desc') or st.get('status') or 'zu lange'))
                time.sleep(0.5)
            r = lauf(w.cmd(['mv', '-f', w.q(f'.{i}.lauf', 'zustand.neu'), w.q(f'.{i}.zustand')]), timeout=120)
            if r.returncode:
                raise OSError('Den sauberen Stand konnte das Hilfsprogramm nicht ablegen: ' + (r.stderr or '')[-200:])
            with open(w.p(f'.{i}.sauber'), 'w') as f:
                json.dump({'art': 'datei', 'sig': vm.get('sig', ''), 'agent': agent_fassung(), 'vorlaeufig': bool(vorlaeufig), 'zeit': int(time.time())}, f)
        finally:
            self.qmp(vm, 'cont')
            vm['arbeit'] = False

    def weiter_nach_laden(self, i, vm):
        """Ein Lauf aus dem sauberen Stand: der wurde angehalten aufgenommen (Platte und Arbeitsspeicher passen nur so zusammen), und
        so kommt er auch an. Sobald er geladen ist, weiter. vm['geladen']: wie lange das Laden dauerte (s)"""
        t0 = time.time()
        for _ in range(1200):
            if self.vms.get(i) is not vm:
                return
            st = (self.qmp(vm, 'query-status') or {}).get('status')
            if st and st != 'inmigrate':
                if st in ('paused', 'postmigrate', 'prelaunch'):
                    self.qmp(vm, 'cont')
                vm['geladen'] = round(time.time() - t0, 1)
                return
            time.sleep(0.2)

    def wegwerfen(self, i, vm):
        """Ein Lauf ist vorbei: die VM aus (hart, es gibt nichts zu sichern) und ihre Wegwerf-Platte weg. Die Vorlage bleibt sauber"""
        vm['geht'] = True
        self.qmp(vm, 'quit')
        for _ in range(60):
            if not self.lebt(vm):
                break
            time.sleep(0.5)
        self.wegwerf_weg(i)

    def wegwerf_weg(self, i):
        if self.vms.get(i) and self.lebt(self.vms[i]):    # laeuft schon der naechste Lauf: dessen Platte bleibt
            return
        for f in ('wegwerf.qcow2', 'zustand.neu'):
            try:
                os.remove(self.wirt.p(f'.{i}.lauf', f))
            except OSError:
                pass

    def agent_neu(self, i, d, vm=None):
        """Die neue Fassung des Agents (ANALYSE_AGENT) in Windows: er ersetzt sich und startet neu, und stattet Windows dann aus,
        was noch fehlt (Ausstatten). Im Vorlage-Lauf passt der alte saubere Stand danach nicht mehr"""
        b64a = base64.b64encode(ANALYSE_AGENT.replace('\r\n', '\n').encode('utf-8-sig'))
        d.senden(b'AGENT\n' + b''.join(b64a[k:k + 4096] + b'\n' for k in range(0, len(b64a), 4096)) + b'ENDE\n')
        if not (vm or {}).get('wegwerf'):
            try:
                os.remove(self.wirt.p(f'.{i}.sauber'))
            except OSError:
                pass
        time.sleep(3)

    def tarn_merken(self, i):
        """Der Agent hat sich ueber das Netz gemeldet: diese Analyse-VM ist eine getarnte (seit Hilfsprogramm 15). Aeltere sprachen
        ueber einen Gastkanal, den es nicht mehr gibt (anlaufen sagt dann A1)"""
        if not os.path.exists(self.wirt.p(f'.{i}.tarn')):
            with open(self.wirt.p(f'.{i}.tarn'), 'w') as f:
                f.write(str(TARN_FASSUNG))

    def analyse_wache(self, i, vm):
        """Solange die Analyse-VM i laeuft: wie weit sie ist (vm['einrichtung'], fuer die Seite). Ein Lauf aus dem sauberen Stand
        (wegwerf) ist gleich bereit. Ein Vorlage-Lauf bringt den Agent auf den neuen Stand (der stattet Windows aus: Programme,
        Einstellungen), wartet, bis Windows lange genug laeuft (TARN_LAUFZEIT), nimmt den sauberen Stand auf und geht dann aus: von da an
        startet sie erst wieder, wenn eine Datei kommt (die erste Analyse muss nicht warten)"""
        d = vm.setdefault('draht', AgentDraht(self, vm))
        neu = agent_fassung()
        # frisch: gerade erst installiert, also richtet sich Windows noch ein. Sonst startet es nur, das dauert eine Minute
        startet = {'phase': 'startet', 'frisch': bool(vm.get('frisch'))}
        vm['einrichtung'] = {'phase': 'installiert'} if vm.get('frisch') else startet
        while self.vms.get(i) is vm:
            time.sleep(8)
            if self.vms.get(i) is not vm or vm.get('proc') and vm['proc'].poll() is not None:
                break
            if self.analysen.get(i, {}).get('stand') == 'laeuft' or vm.get('arbeit') or vm.get('geht') or not d.schloss.acquire(blocking=False):
                continue
            fertig = False
            try:
                p = d.ping(3)
                if not p:
                    if vm['einrichtung'].get('phase') not in ('installiert', 'startet'):
                        vm['einrichtung'] = startet
                    continue
                fassung, lz, zustand = p
                self.tarn_merken(i)
                if time.time() - self.__dict__.get('_geraeumt', 0) > 3600:
                    self.__dict__['_geraeumt'] = time.time()
                    self.berichte_raeumen()
                if vm.get('wegwerf'):              # ein Lauf aus dem sauberen Stand: Windows ist fertig
                    vm['einrichtung'] = {'phase': 'bereit', 'laufzeit': lz}
                    continue
                if fassung < neu:
                    vm['agentversuche'] = vm.get('agentversuche', 0) + 1
                    if vm['agentversuche'] > 3:     # nimmt die neue Fassung nicht an: nicht ewig weiter schicken
                        vm['einrichtung'] = {'phase': 'fehler', 'laufzeit': lz,
                                             'text': 'Der Agent in Windows nimmt seine neue Fassung nicht an. Richte die VM neu ein (⋮ → Windows neu einrichten).'}
                        continue
                    vm['einrichtung'] = {'phase': 'ausstatten', 'was': 'Agent', 'laufzeit': lz}
                    self.agent_neu(i, d, vm)
                    continue
                if zustand.startswith(('richtet', 'pausiert')):
                    vm['einrichtung'] = {**zustand_lesen(zustand), 'laufzeit': lz}
                    continue
                if lz >= TARN_LAUFZEIT:
                    if self.pro_warten(i, vm, d, lz):      # Pro: erst aktiviert, dann der saubere Stand (der bleibt so)
                        continue
                    vm['einrichtung'] = {'phase': 'aufnahme'}
                    self.ruhe_abwarten(i, vm, d)
                    self.vorlage_aufnehmen(i, vm, d)
                    vm['einrichtung'] = {'phase': 'fertig', 'laufzeit': lz}
                    fertig = True
                else:
                    vm['einrichtung'] = {'phase': 'wartet', 'laufzeit': lz, 'noch': TARN_LAUFZEIT - lz}
            except OSError as e:
                vm['einrichtung'] = {'phase': 'fehler', 'text': str(e)[:200]}
            finally:
                d.schloss.release()
            if fertig and self.analysen.get(i, {}).get('stand') != 'laeuft':
                time.sleep(4)                       # die Seite sieht noch "fertig", dann geht sie aus
                self.wegwerfen(i, vm)
                return

    def maus(self, i, vm, weiter):
        """Waehrend das Programm laeuft (weiter()), bewegt sich die Maus wie von Hand: manche Schadprogramme warten darauf, dass
        jemand da ist. Ist wirklich jemand da (bild: Maus oder Tasten in den letzten 15 s), haelt sie still: sonst zoege sie ihm den
        Zeiger beim Ziehen und Zielen weg"""
        da = lambda: time.time() - vm.get('hand', 0) < 15
        r = random.Random()
        x, y = r.randrange(9000, 24000), r.randrange(9000, 24000)
        while weiter() and self.vms.get(i) is vm:
            zx, zy, n = r.randrange(1500, 31000), r.randrange(1500, 30000), r.randrange(8, 22)
            while da() and weiter():
                time.sleep(0.5)
            for k in range(1, n + 1):
                if da():
                    break
                f = k / n
                f = f * f * (3 - 2 * f)
                nx, ny = (max(0, min(32767, int(a + (b - a) * f) + r.randint(-90, 90))) for a, b in ((x, zx), (y, zy)))
                self.qmp(vm, ('input-send-event', {'events': [{'type': 'abs', 'data': {'axis': 'x', 'value': nx}}, {'type': 'abs', 'data': {'axis': 'y', 'value': ny}}]}))
                time.sleep(r.uniform(0.02, 0.07))
            x, y = zx, zy
            time.sleep(r.uniform(0.4, 3.5))

    def analyse_lauf(self, i, vm, name, daten, sek, nr, opt=None, weg=None):
        w, a = self.wirt, self.analysen[i]
        ordner = w.p('analysen', i, nr)
        os.makedirs(ordner, exist_ok=True)
        mit = w.p(f'.{i}.lauf', 'mitschnitt.pcap') if vm.get('lauf') else w.p(f'.{i}.mitschnitt.pcap')
        schritt = lambda t: a.update(schritt=t)
        d = vm.setdefault('draht', AgentDraht(self, vm))
        neu = int(re.search(r'^\$Fassung = (\d+)', ANALYSE_AGENT, re.M)[1])

        def agent(text, zeit=240):
            """Bis der Agent antwortet: (Fassung, Laufzeit von Windows in s, Zustand)"""
            schritt(text)
            ende = time.time() + zeit
            while time.time() < ende:
                halt()
                try:
                    p = d.ping(5)
                except OSError:
                    p = None
                    time.sleep(2)
                if p:
                    return p
            raise OSError('Der Agent in Windows antwortet nicht. Ist Windows fertig eingerichtet? (Das dauert nach dem Anlegen etwa 20 Minuten.)')
        def halt():
            """Stopp auf der Seite, bevor das Programm laeuft: die Analyse endet hier"""
            if a.get('abbruch'):
                raise OSError('Abgebrochen.')
        def weit():
            """Die Titelleiste der VM sagt auch dann, wie weit sie ist, wenn schon eine Analyse wartet: analyse_wache haelt so lange still"""
            if not vm.get('wegwerf'):
                vm['einrichtung'] = ({**zustand_lesen(zustand), 'laufzeit': lz} if zustand.startswith(('richtet', 'pausiert')) else
                                     {'phase': 'wartet', 'laufzeit': lz, 'noch': TARN_LAUFZEIT - lz} if lz < TARN_LAUFZEIT and not a.get('eilig') else
                                     {'phase': 'aufnahme', 'laufzeit': lz})
        pausiert = False
        with d.schloss:
            try:
                fassung, lz, zustand = agent('Wartet auf den Agent in Windows …')
                if fassung < neu:              # ein aelterer Agent: die neue Fassung hinein, der saubere Stand kommt danach neu
                    self.agent_neu(i, d, vm)
                    fassung, lz, zustand = agent('Bringt den Agent in Windows auf den neuen Stand …', 120)
                    if fassung != neu:
                        raise OSError('Der neue Agent meldet sich nicht.')
                # Ein Vorlage-Lauf: Windows bekommt noch Programme und Einstellungen (nur einmal): warten, mit Fortschritt. Will man nicht
                # warten (eilig, Knopf auf der Seite), pausiert das Ausstatten nach dem Programm, das gerade installiert wird (mitten drin
                # abbrechen ginge schief, und zwei Installationen zugleich laesst Windows Installer nicht zu), und die Probe kommt gleich
                # dran. Ein Lauf aus dem sauberen Stand wartet auf nichts
                while zustand.startswith(('richtet', 'pausiert')) and not vm.get('wegwerf'):
                    z = a['fortschritt'] = zustand_lesen(zustand)
                    a['wartet'] = 'ausstatten'
                    weit()
                    if a.get('eilig') and z.get('pause'):
                        pausiert = True
                        break
                    if a.get('eilig') and not a.get('pause_gesagt'):
                        d.senden(b'PAUSE\n')
                        a['pause_gesagt'] = True
                    stueck, noch = f'{z["nr"]} von {z["von"]}, ' if z.get('nr') else '', f', noch etwa {-(-z["rest"] // 60)} min' if z.get('rest') else ''
                    schritt(f'Wartet, bis {z["was"]} fertig installiert ist, dann pausiert das Ausstatten …' if a.get('eilig') else
                            f'Windows wird noch ausgestattet ({stueck}gerade {z["was"]}{noch}) …')
                    time.sleep(4)
                    halt()
                    fassung, lz, zustand = agent(a['schritt'], 600)
                a.pop('fortschritt', None)
                if vm.get('wegwerf'):          # frisch aus dem sauberen Stand: nichts zurueckzusetzen
                    pass
                elif a.get('eilig') and pausiert:
                    schritt('Merkt sich einen vorläufigen sauberen Stand (den richtigen nimmt sie auf, wenn Windows fertig ist) …')
                    a['wartet'] = None
                    self.vorlage_aufnehmen(i, vm, d, vorlaeufig=True)
                else:
                    while lz < TARN_LAUFZEIT and not a.get('eilig'):
                        a['wartet'] = 'laufzeit'
                        weit()
                        schritt(f'Windows soll vor dem ersten Lauf {TARN_LAUFZEIT // 60} Minuten laufen (Programme prüfen, wie lange der PC schon an ist): '
                                f'noch {-(-(TARN_LAUFZEIT - lz) // 60)} min …')
                        time.sleep(5)
                        halt()
                        fassung, lz, zustand = agent(a['schritt'])
                    a['wartet'] = None
                    weit()
                    p = self.pro_lesen(i)
                    if p and not p.get('aktiviert') and p.get('versuche', 0) < 3:
                        schritt('Aktiviert Windows mit deinem Schlüssel …')
                        self.aktivieren(i, d)
                    if not a.get('eilig'):
                        schritt('Wartet, bis Windows still ist (nur beim ersten Mal) …')
                        self.ruhe_abwarten(i, vm, d, halt)
                    schritt('Merkt sich den sauberen Stand (nur beim ersten Mal) …')
                    self.vorlage_aufnehmen(i, vm, d, vorlaeufig=lz < TARN_LAUFZEIT)
                a['wartet'] = None
                if not pausiert:
                    vm['einrichtung'] = {'phase': 'bereit', 'laufzeit': lz}
                agent('Wartet auf den Agent in Windows …', 120)
                d.senden(b'ZEIT %d\n' % int(time.time()))
                d.ping(10)
                self.bild_senden(vm, d)
                # Der Weg ins Netz steht, bevor das Programm startet. Liest der Router HTTPS mit, bekommt Windows sein Zertifikat (opt.ca)
                wegp = None
                if weg:
                    if weg['modus'] not in ('direkt', 'aus') or weg['lesen']:
                        schritt('Stellt den Weg ins Netz her …')
                    wegp = self.weg_setzen(i, vm, weg, halt, schritt)
                    if wegp and wegp.ausgang:
                        a['ausgang'] = wegp.ausgang
                if wegp and wegp.ca:
                    opt = {**(opt or {}), 'ca': wegp.ca}
                try:
                    os.remove(mit)
                except OSError:
                    pass
                open(mit + '.an', 'w').close()
                time.sleep(1)
                o64 = base64.b64encode(json.dumps(opt or {}).encode()).decode()
                if (opt or {}).get('link'):     # eine Adresse: der Browser in Windows oeffnet sie
                    schritt('Öffnet die Adresse im Browser in Windows …')
                    d.senden(f'LINK {sek} {o64}\n'.encode())
                else:
                    schritt('Gibt Windows das Programm …')
                    d.datei(f'PROBE {name} {sek} {o64}\n'.encode(), daten, halt, lambda p: schritt(f'Gibt Windows das Programm … {p} %'))
                ende = time.time() + 120 + len(daten) / 2e6
                while (z := d.zeile(1)) != b'ERHALTEN':
                    halt()
                    if z and z.startswith(b'FEHLER '):       # etwa: die Platte ist voll
                        raise OSError('Windows konnte das Programm nicht ablegen: ' + z[7:].decode('utf-8', 'replace'))
                    if time.time() > ende:
                        raise OSError('Windows hat das Programm nicht angenommen.')
                # Jetzt laeuft es. Der Agent meldet live (LIVE), bis die Zeit um ist (AUSWERTEN). Alle 4 s ein Bildschirmfoto, das Netz
                # aus dem Mitschnitt alle 2 s, die Maus bewegt sich wie von Hand
                a.update(live=[], rest=sek or -1, laeuft=True, gestartet=time.time(), oeffnet=True)
                lesen = Mitschnitt(mit)
                if a.get('maus', True):
                    threading.Thread(target=self.maus, args=(i, vm, lambda: a.get('laeuft')), daemon=True).start()
                bild = netz = time.time()
                grenze = time.time() + (sek or 0) + 180
                try:
                    while True:
                        try:
                            z = d.zeile(0.5)
                        except OSError:           # die VM ist aus (auf der Seite ausgeschaltet): der Bericht aus der Live-Ansicht
                            if self.lebt(vm):
                                raise
                            a['abbruch'] = a.get('abbruch') or time.time()
                            break
                        if z == b'AUSWERTEN':
                            break
                        if z and z.startswith(b'LIVE '):
                            try:
                                e = json.loads(z[5:])
                            except ValueError:
                                e = None
                            if isinstance(e, dict) and e.get('t') == 's':
                                a['rest'], a['oeffnet'] = int(e.get('rest') or 0), bool(e.get('wartet'))
                                grenze = time.time() + a['rest'] + 180
                                if 'cpu' in e:        # wie ausgelastet Windows selbst ist (Agent ab Fassung 11)
                                    a['gast'] = {'cpu': e.get('cpu'), 'ram': e.get('ram')}
                            elif isinstance(e, dict) and len(a['live']) < 60000:
                                if e.get('t') == 'start':   # ob Windows es gestartet hat, und wenn nicht, warum (fuer den Notbericht)
                                    a['start'] = e
                                a['live'].append(e)
                        elif z and z.startswith(b'FEHLER '):
                            raise OSError('Windows meldet: ' + z[7:].decode('utf-8', 'replace'))
                        jetzt = time.time()
                        schritt('Windows öffnet das Programm, die Zeit läuft erst danach …' if a.get('oeffnet') else f'Programm läuft: noch {a["rest"]} s …' if a['rest'] >= 0 else 'Programm läuft, bis du beendest …')
                        if jetzt >= bild and a['bilder'] < 400:
                            p = self.foto(i)
                            if p:
                                with open(os.path.join(ordner, f'bild-{a["bilder"]:03d}.png'), 'wb') as g:
                                    g.write(p)
                                a['bilder'] += 1
                            # die ersten 2 Minuten alle 4 s, bis zur halben Stunde alle 15 s, danach jede Minute
                            seit = jetzt - a['gestartet']
                            bild = jetzt + (4 if seit < 120 else 15 if seit < 1800 else 60)
                        if jetzt >= netz:
                            a['netz'] = netz_kurz(lesen.lesen().ergebnis())
                            if wegp:
                                a['netz'] = wegp.lesen().dazu(a['netz'], kurz=True)
                                if wegp.ausgang:
                                    a['ausgang'] = wegp.ausgang
                            netz = jetzt + 2
                        if jetzt > grenze:
                            raise OSError('Windows meldet sich nicht mehr.')
                        if a.get('abbruch') or a.get('stopp') and jetzt - a['stopp'] > 30:
                            a['abbruch'] = a.get('abbruch') or jetzt
                            break
                finally:
                    a['laeuft'] = False
                    a['auswertung'] = time.time()
                schritt('Aufzeichnung endet, der Bericht entsteht in Windows (bei langen Läufen ein paar Minuten) …')
                # Stopp (oder haengt es zu lange, oder ist die VM aus): nicht weiter warten, der Bericht kommt aus dem, was die
                # Live-Ansicht schon hat
                text, ende, bericht = [], time.time() + 900 + min(3600, time.time() - a['gestartet']), None
                aus = lambda: not self.lebt(vm)
                try:
                    while (z := d.zeile(1)) != b'BERICHT':
                        if z is not None and z.startswith(b'FEHLER '):
                            raise OSError('Windows meldet: ' + z[7:].decode('utf-8', 'replace'))
                        if a.get('abbruch') or time.time() > ende:
                            bericht = notbericht(a, opt, 'Gestoppt, bevor Windows den Bericht fertig hatte.' if a.get('abbruch') else
                                                 'Windows wurde mit dem Bericht nicht fertig.')
                            break
                    if bericht is None:
                        schritt('Holt den Bericht …')
                        ende = time.time() + 300
                        while (z := d.zeile(1)) != b'ENDE':
                            if a.get('abbruch') or time.time() > ende:
                                bericht = notbericht(a, opt, 'Gestoppt, bevor der Bericht ganz da war.' if a.get('abbruch') else 'Der Bericht kam nicht ganz an.')
                                break
                            if z is not None:
                                text.append(z.strip())
                except OSError:
                    if not aus():
                        raise
                    bericht = notbericht(a, opt, 'Die VM wurde ausgeschaltet, bevor der Bericht fertig war.')
                try:
                    os.remove(mit + '.an')
                except OSError:
                    pass
                time.sleep(1.5)
                if bericht is None:
                    bericht = json.loads(base64.b64decode(b''.join(text)))
                if bericht.get('fehler') and not bericht.get('probe'):
                    raise OSError('Windows meldet: ' + str(bericht['fehler']))
                schritt('Wertet den Netzwerkverkehr aus …')
                bericht['netz'] = mitschnitt_lesen(mit)
                bericht['weg'] = {**a.get('weg', {}), **({'ausgang': a['ausgang']} if a.get('ausgang') else {})}
                if isinstance(bericht.get('einstellungen'), dict):
                    bericht['einstellungen'].pop('ca', None)
                if wegp:
                    bericht['netz'] = wegp.lesen().dazu(bericht['netz'])
                    if wegp.schluessel:         # damit liest Wireshark das HTTPS im Mitschnitt (Einstellungen, TLS, (Pre)-Master-Secret log)
                        with open(os.path.join(ordner, 'schluessel.log'), 'w') as g:
                            g.write('\n'.join(wegp.schluessel) + '\n')
                schritt('Prüft den Ruf der Namen und Adressen (Whitelist, Sperrlisten, Land) …')
                bericht['ruf'] = RUF.pruefe(ruf_schluessel(bericht), warten=120)['ruf']
                if daten:
                    bericht['datei'] = datei_lesen(daten)
                bericht['bilder'] = a['bilder']
                bericht['nr'] = nr
                if a.get('verborgen'):          # Quelle verbergen: kein Dateiname (der ist schon in Windows ein anderer), keine Adresse im Kopf
                    bericht['verborgen'] = True
                    if (bericht.get('probe') or {}).get('link'):
                        bericht['probe'].update(name='', link='verborgen')
                        (bericht.get('einstellungen') or {}).pop('link', None)
                if a.get('tage'):
                    bericht['bis'] = int(time.time()) + a['tage'] * 86400
                    with open(os.path.join(ordner, 'bis'), 'w') as g:
                        g.write(str(bericht['bis']))
                with open(os.path.join(ordner, 'bericht.json'), 'w', encoding='utf-8') as g:
                    json.dump(bericht, g, ensure_ascii=False)
                try:
                    shutil.copyfile(mit, os.path.join(ordner, 'mitschnitt.pcap'))
                except OSError:
                    pass
                a.update(stand='fertig', schritt='Fertig.', bericht=bericht)
            except (OSError, ValueError) as e:
                a.update(stand='fehler', schritt=str(e)[:300] or 'Windows wurde nicht fertig.')
                try:
                    os.remove(mit + '.an')
                except OSError:
                    pass
        # Danach ist die VM weg: aus, und ihre Wegwerf-Platte geloescht. Was das Programm angerichtet hat, gibt es nicht mehr, der
        # Bericht, die Bilder und der Mitschnitt bleiben (analysen/ID/NR). Ohne sauberen Stand (er liess sich nicht aufnehmen) bleibt sie an
        if vm.get('wegwerf') and self.vms.get(i) is vm:
            a['geloescht'] = True
            time.sleep(3)                      # die Seite sieht noch "fertig" (und zeigt den Bericht), dann ist ihr Fenster weg
            self.wegwerfen(i, vm)

    def lebt(self, vm):
        if vm.get('lv'):                      # libvirt weiss, ob sie laeuft
            z = lv_zustand(vm['lv'])
            if z is not None:
                vm['status'] = 'paused' if z == 'paused' else 'running'
            return z in LV_AN if z is not None else time.time() - vm['seit'] < 20
        if vm.get('proc') and vm['proc'].poll() is not None:
            return False
        if vm.get('arbeit'):                  # ein Schnappschuss laeuft: so lange ist QMP belegt
            return True
        r = self.qmp(vm, 'query-status')
        if r is not None:
            vm['status'] = r.get('status')     # running, paused (eingefroren) ...
        elif time.time() - vm.get('haengt', 0) < 5 and time.time() - vm.get('antwort', vm['seit']) < 600:
            return True                       # der PC ist gerade ueberlastet: sie nimmt die Verbindung an und kommt nicht zum Antworten
        return r is not None or time.time() - vm['seit'] < 20

    def speicher_frei(self):
        """(MB, [{id, mem}]): so viel Arbeitsspeicher kann eine neue VM noch nehmen, ohne dass er voll wird, und welche VMs laufen. Das ist
        weniger, als gerade frei ist: laufende VMs nehmen sich erst nach und nach, was man ihnen gegeben hat, Windows alles, Linux meist
        nur einen Teil (gerechnet: die Haelfte). Wird er voll, beendet Linux eine VM, wie Stecker ziehen. None: weiss man hier nicht."""
        w = self.wirt
        if not (w.wsl or sys.platform.startswith('linux')):
            return None, []
        try:
            r = lauf(w.cmd(['sh', '-c', 'grep MemAvailable /proc/meminfo; for p in $(pgrep -f "^[^ ]*(qemu-system-x86_64|ld-linux-x86-64.so.2) .*-name glappa-"); do '
                            'echo "$(grep VmRSS /proc/$p/status) $(tr "\\0" " " < /proc/$p/cmdline)"; done 2>/dev/null']), timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None, []
        return speicher_rechnen(r.stdout or '')

    def last(self):
        """Was jede laufende VM diesen PC gerade kostet: {id: {cpu (Prozent ihrer Kerne), ram (MB), kerne, mem, seit (s)}}. Gemessen von
        aussen am QEMU-Prozess, geht also mit jedem Betriebssystem darin. Nicht unter Windows ohne WSL und auf dem Mac."""
        w, out = self.wirt, {}
        if not w or not w.qemu or not self.vms or not (w.wsl or sys.platform.startswith('linux')):
            return out
        self.lv_last(out)
        r = lauf(w.cmd(['sh', '-c', 'for p in $(pgrep -f "^[^ ]*(qemu-system-x86_64|ld-linux-x86-64.so.2) .*-name glappa-"); do '
                        'echo "$(cut -d. -f1 /proc/uptime) $(cut -d" " -f14,15,22,24 /proc/$p/stat) $(tr "\\0" " " < /proc/$p/cmdline | cut -c1-1500)"; done 2>/dev/null']), timeout=10)
        for z in (r.stdout or '').splitlines():
            m = re.match(r'(\d+) (\d+) (\d+) (\d+) (\d+) .*?-name glappa-([a-z0-9]+) .*-smp (\d+)\S* -m (\d+)', z)
            vm = m and self.vms.get(m[6])
            if not vm:
                continue
            t, ticks, (t0, ticks0, cpu) = time.time(), int(m[2]) + int(m[3]), vm.get('last', (0, 0, None))
            if t - t0 > 0.8:
                cpu = None if not t0 else max(0, min(100, round((ticks - ticks0) / (t - t0) / int(m[7]))))
                vm['last'] = (t, ticks, cpu)
            out[m[6]] = {'cpu': cpu, 'ram': int(m[5]) >> 8, 'kerne': int(m[7]), 'mem': int(m[8]), 'seit': int(m[1]) - int(m[4]) // 100}
            if vm.get('netzdatei'):
                try:
                    with open(vm['netzdatei']) as f:
                        vm['ab'], vm['auf'] = map(int, f.read().split()[:2])
                except (OSError, ValueError):
                    pass
            if 'ab' in vm:                            # Datenverkehr: Summe seit dem Start (Bytes) und gerade (Bytes je Sekunde)
                t0, ab0, auf0 = vm.get('netzlast', (0, 0, 0))
                if t - t0 > 0.8:
                    if t0:
                        vm['netzrate'] = ((vm['ab'] - ab0) / (t - t0), (vm['auf'] - auf0) / (t - t0))
                    vm['netzlast'] = (t, vm['ab'], vm['auf'])
                ab_s, auf_s = vm.get('netzrate', (0, 0))
                out[m[6]]['netz'] = {'ab': vm['ab'], 'auf': vm['auf'], 'ab_s': round(ab_s), 'auf_s': round(auf_s)}
        return out

    def info(self, neu):
        w = self.w(neu)
        self.lv_alle()
        self.lv_finden()
        with self.lock:
            tot = [i for i, vm in self.vms.items() if not self.lebt(vm)]
            for i in tot:
                vm = self.vms.pop(i)
                if not vm.get('geht') and vm.get('proc') and vm['proc'].poll() in (9, 137, -9):   # abgeschossen (wsl.exe: 9, im Kaefig 137): der Speicher war voll
                    self.beendet[i] = time.time()
        for i in tot:                         # ihr Tor-Router hat nichts mehr zu tun, die Platte eines Analyse-Laufs ist weg
            self.tor_stopp(i)
            self.wegwerf_weg(i)
        medien = {f: os.path.getsize(w.p('iso', f)) for f in sorted(os.listdir(w.p('iso')), key=str.lower) if f.lower().endswith(CDS + DISKETTEN)} if w.qemu and os.path.isdir(w.p('iso')) else {}
        disketten = [f for f, n in medien.items() if f.lower().endswith(DISKETTEN) and n <= DISKETTE]
        isos = [f for f in medien if f.lower().endswith(CDS) and f not in disketten]
        return {'qemu': bool(w.qemu), 'accel': w.accel, 'wsl': w.wsl, 'kerne': w.kerne, 'ram': w.ram, 'ordner': w.ordner, 'hinweis': w.hinweis, 'ablage': w.ablage, 'befehl': self.befehl(),
                'laufen': {i: {'seit': vm['seit'], 'geht': bool(vm.get('geht')), 'netz': vm.get('netz', True), 'gpu': bool(vm.get('gpu')), 'eis': vm.get('status') == 'paused',
                               'pins': vm.get('pins', []), 'durch': vm.get('durch', ''), 'vga': vm.get('vga', ''), 'tor': self.tor_stand(i), 'analyse': bool(vm.get('analyse')), 'xpzeiger': bool(vm.get('xpzeiger')),
                               **({'stand': vm['stand']} if vm.get('stand') else {}), **({'bruecke': True} if vm.get('bruecke') else {}),
                               **({'einrichtung': vm.get('einrichtung'), 'lizenz': self.lizenz(i), 'wegwerf': bool(vm.get('wegwerf')), 'geladen': vm.get('geladen')} if vm.get('analyse') else {}),
                               **({'libvirt': True, 'bild': bool(vm.get('vnc'))} if vm.get('lv') else {})} for i, vm in self.vms.items()},
                'beendet': {i: int(time.time() - t) for i, t in self.beendet.items() if i not in self.vms},
                'uefi': bool(w.qemu and self.uefi()), 'smb': bool(w.qemu and self.smb()), 'durchreichen': self.durchreichbar() if w.qemu else [],
                'kaefig': bool(w.qemu and self.kaefig_kann()),       # QEMU eingesperrt (bubblewrap), sonst nur seccomp oder gar nichts
                'sandbox': bool(w.qemu and self.sandbox_kann(self.eigenes() or w.qemu)),
                'grafik': self.grafikkarten(neu) if w.qemu else {'karten': [], 'iommu': False, 'memlock': 0},
                'system': 'wsl' if w.wsl else 'windows' if WIN else 'mac' if sys.platform == 'darwin' else 'linux', 'rechner': socket.gethostname(),
                'skripte': os.path.dirname(os.path.abspath(__file__)),
                'werkzeuge': WERKZEUGE, **self.start_art(),
                'tasten': WIN or sys.platform.startswith('linux') and bool(os.environ.get('DISPLAY')) and os.environ.get('XDG_SESSION_TYPE') != 'wayland',   # /netz/tasten: der Tastenfang (vmnetz.py)
                'libvirt': bool(w.qemu) and self.lv_da(),
                'windows': self.windows() if w.qemu else {},
                'laden': self.laden, 'isos': isos, 'xp': {f: b for f in isos if (b := xp_bit(w.p('iso', f)))}, 'disketten': disketten, 'medien': {f: n >> 20 for f, n in medien.items()},
                'platten': {f[:-6]: os.path.getsize(w.p(f)) >> 20 for f in os.listdir(w.ordner) if f.endswith('.qcow2')} if w.qemu and os.path.isdir(w.ordner) else {},
                'karten': self.karten(),
                'ladbar': {**{n: mb for n, (_, _, mb) in FERTIG.items() if not (self.fassung(n) if n in BASEN + ROUTER else self.eigenes(neu=True) or w.accel != 'kvm' or os.path.exists(w.p('qemu.aus')))},
                           **({} if self.treiber() else {'virtio': TREIBER[2]})} if w.qemu else {},
                'schnell': bool(self.eigenes()), 'karte': self.karte().get('name', ''),
                'fassungen': {f[:-6]: open(w.p(f[:-6] + '.stand') if os.path.exists(w.p(f[:-6] + '.stand')) else w.p(f)).read().strip()
                              for f in os.listdir(w.ordner) if f.endswith('.basis')} if w.qemu and os.path.isdir(w.ordner) else {},
                'draht': [d.split('-')[1] for d in (os.listdir(w.p('basis')) if w.qemu and os.path.isdir(w.p('basis')) else [])
                          if '-' in d and os.path.exists(w.p('basis', d, 'draht'))],   # Grundplatten, deren dwm die Webseite steuern kann
                'basen': {n: self.fassung(n) for n in BASEN if self.fassung(n)} if w.qemu else {},
                'wegkann': bool(w.qemu and self.weg_kann()),            # und kann auch die anderen Wege der Analyse (weg_setzen)
                'torweg': bool(w.qemu and self.fassung('torweg')),      # der Tor-Router liegt hier (sonst laden: torweg)
                'vorlagen': self.vorlagen()}                          # Analyse-VMs: gibt es ihren sauberen Stand (dann startet ein Lauf daraus)

    def vorlagen(self):
        """{id: {bereit (es gibt einen sauberen Stand zum jetzigen Agent), auffrischen (nur der Agent ist aelter: vorlage_auffrischen),
        vorlaeufig, zeit}} fuer jede Analyse-VM"""
        w, out = self.wirt, {}
        for f in os.listdir(w.ordner) if w.qemu and os.path.isdir(w.ordner) else []:
            if f.startswith('.') and f.endswith('.tarn'):
                v = self.vorlage(f[1:-5])
                out[f[1:-5]] = {'bereit': bool(v) and v.get('agent') == agent_fassung(), 'vorlaeufig': bool(v and v.get('vorlaeufig')), 'zeit': (v or {}).get('zeit', 0),
                                'auffrischen': bool(v and not v.get('vorlaeufig') and v.get('agent') and v['agent'] < agent_fassung())}
        return out

    def start_art(self):
        """Startet die Seite es selbst (Link glappa-hilfe://), startet es mit der Anmeldung, kann sie es beenden (nur vmnetz.py, nicht
        der Testserver)?"""
        try:
            import vmnetz
            out = vmnetz.eingerichtet()
        except Exception:
            out = {'link': False, 'anmeldung': False}
        out['beenden'] = os.path.basename(getattr(sys.modules['__main__'], '__file__', '') or '') == 'vmnetz.py'
        out['aktualisieren'] = not selbst_ordner()[1]
        if NEUSTART_FEHLER:
            out['neustart'] = NEUSTART_FEHLER
        return out

    def karten(self):
        """{id: was die Seite ueber die VM wissen muss} fuer jede Platte hier, ausser den fluechtigen. Von vor den Karten
        (Dezember 2026) ist nur bekannt, ob es ein Glappa-Linux (64-Bit) ist."""
        w, out = self.wirt, {}
        for f in os.listdir(w.ordner) if w.qemu and os.path.isdir(w.ordner) else []:
            i = f[:-6]
            if f.endswith('.karte') and not os.path.exists(w.p(f'{i}.qcow2')):    # aus dem Virtual Machine Manager: libvirt hat die Platten
                try:
                    with open(w.p(f), encoding='utf-8') as k:
                        karte = json.load(k)
                    if isinstance(karte.get('libvirt'), dict):
                        out[i] = karte
                except (OSError, ValueError):
                    pass
                continue
            if not f.endswith('.qcow2') or os.path.exists(w.p(f'{i}.fluechtig')):
                continue
            try:
                with open(w.p(f'{i}.karte'), encoding='utf-8') as k:
                    out[i] = json.load(k)
            except (OSError, ValueError):
                if os.path.exists(w.p(f'{i}.basis')):
                    out[i] = {'os': self.basis_art(i)}
        return out

    def befehl(self):
        """Wie man dieses Programm hier startet. Die Seite merkt es sich und zeigt es, wenn es einmal nicht laeuft"""
        teile = ['python', os.path.abspath(sys.modules['__main__'].__file__), *sys.argv[1:]]
        return ' '.join(f'"{t}"' if ' ' in t else t for t in teile)

    def fassung(self, name, vm=None, platte=False):
        """Welche Grundplatte: die, deren Stand die VM schon hat, sonst die neueste. platte: worauf sie liegt"""
        for f in ([f'{vm}.basis'] if platte else [f'{vm}.stand', f'{vm}.basis'] if vm else []) + [os.path.join('basis', f'{name}.aktuell')]:
            try:
                v = open(self.wirt.p(f)).read().strip()
            except OSError:
                continue
            if re.fullmatch(r'[0-9a-f]{12}', v) and os.path.exists(self.wirt.p('basis', f'{name}-{v}', 'vmlinuz')):
                return v
        return None

    # ── Betriebssystem holen ──
    def fertig_da(self, art):
        """Liegt die veroeffentlichte Fassung dieser Grundplatte (FERTIG) schon hier?"""
        return art in FERTIG and os.path.exists(self.wirt.p('basis', f'{art}-{FERTIG[art][0]}', 'vmlinuz'))

    def basis_art(self, i):
        """Zu welcher Grundplatte eine VM ohne Karte gehoert (ihre .basis nennt nur die Fassung)"""
        v = open(self.wirt.p(f'{i}.basis')).read().strip()
        return next((n for n in BASEN if os.path.exists(self.wirt.p('basis', f'{n}-{v}'))), 'glappa64')

    def holen_los(self, art):
        """Laedt art im Hintergrund (holen), den Stand gibt info() unter laden. False: das kennt dieses Hilfsprogramm nicht"""
        if art not in ('mint', 'ubuntu', 'debian', 'virtio', 'windows-eval', *FERTIG):
            return False
        if self.laden.get(art, {}).get('teil') is None:
            self.laden[art] = {'teil': 0, 'ganz': 0}
            threading.Thread(target=self.holen, args=(art,), daemon=True).start()
        return True

    def holen(self, art):
        z = self.laden[art]
        try:
            try:
                urls, sha, name = quelle(art)
            except (OSError, ValueError, http.client.HTTPException):
                # Kein Server antwortet: Liegt das System schon hier (geprueft, als es kam), reicht das, die neueste Fassung
                ordner, muster = self.wirt.p('iso'), QUELLEN.get(art, [None] * 5)[4]
                da = sorted((f for f in os.listdir(ordner) if re.fullmatch(muster, f)), key=nummern) if muster and os.path.isdir(ordner) else []
                if not da:
                    raise
                z.update(teil=None, fertig=da[-1])
                return
            ziel = self.wirt.p('basis' if art in BASEN + ROUTER else '' if art in FERTIG else 'treiber' if art == 'virtio' else 'iso', name)
            os.makedirs(os.path.dirname(ziel), exist_ok=True)
            if os.path.exists(ziel) or (self.fertig_da(art) if art in BASEN + ROUTER else art in FERTIG and self.eigenes(neu=True)):
                z.update(teil=None, fertig=name)
                return
            h, teil = hashlib.sha256(), ziel + '.teil'
            if os.path.exists(teil):              # vom letzten Mal abgebrochen: es geht dort weiter (erst pruefen, was schon da ist)
                z.update(pruefen=0, pruefganz=os.path.getsize(teil))
                with open(teil, 'rb') as f:
                    while b := f.read(1 << 22):
                        h.update(b)
                        z['pruefen'] += len(b)
                z.pop('pruefen', None)
            with open(teil, 'ab') as f:
                z['teil'], fehler = f.tell(), None
                for url in urls * 3:              # jeder Server bis zu dreimal, immer ab da, wo es abbrach
                    try:
                        with holen(url, 60, f.tell()) as r:
                            if f.tell() and r.status != 206:   # der kann nicht mittendrin anfangen: von vorn
                                f.seek(0)
                                f.truncate()
                                h, z['teil'] = hashlib.sha256(), 0
                            z['ganz'] = f.tell() + int(r.headers.get('Content-Length') or 0)
                            while b := r.read(1 << 20):
                                f.write(b)
                                h.update(b)
                                z['teil'] += len(b)
                        if f.tell() >= z['ganz']:
                            break
                        fehler = OSError('die Verbindung brach ab')
                    except (OSError, http.client.HTTPException) as e:   # auch: mittendrin abgerissen
                        if getattr(e, 'code', 0) == 416:   # schon alles da, die Pruefsumme sagt, ob es stimmt
                            break
                        fehler = e
                    time.sleep(2)
                else:
                    raise OSError(f'kein Server liefert es gerade, es geht beim nächsten Versuch weiter ({fehler})')
            if h.hexdigest() != sha:
                os.remove(teil)
                raise ValueError('Prüfsumme stimmt nicht, nichts übernommen')
            if art in FERTIG:
                self.auspacken(art, teil)
            else:
                os.replace(teil, ziel)
            z.update(teil=None, fertig=name)
        except Exception as e:           # noqa: BLE001 - jeder Fehler landet bei der Seite
            z.update(teil=None, fehler=str(e)[:200])

    def auspacken(self, name, archiv):
        """Eine Grundplatte an ihren Platz legen. Nur einfache Dateien, und erst ganz zum Schluss gilt sie (NAME.aktuell)"""
        v = FERTIG[name][0]
        if name == 'qemu':                       # viele Dateien mit Rechten: das packt Linux selbst aus
            ziel = self.wirt.q(f'qemu-{v}')
            r = lauf(self.wirt.cmd(['sh', '-c', 'rm -rf "$1.neu" && mkdir "$1.neu" && tar -xf "$2" -C "$1.neu" && rm -rf "$1" && mv "$1.neu" "$1" && "$1/qemu" --version', 'sh', ziel, self.wirt.q(os.path.basename(archiv))]), timeout=300)
            os.remove(archiv)
            if r.returncode:
                raise ValueError('läuft hier nicht: ' + (r.stderr or r.stdout)[-150:])
            with open(self.wirt.p('qemu.aktuell'), 'w') as f:
                f.write(v)
            return
        ordner = self.wirt.p('basis', f'{name}-{v}')
        os.makedirs(ordner, exist_ok=True)
        with tarfile.open(archiv) as t:
            for e in t:
                if e.isfile() and re.fullmatch(r'\w[\w.-]*', e.name):
                    with t.extractfile(e) as a, open(os.path.join(ordner, e.name), 'wb') as b:
                        shutil.copyfileobj(a, b, 1 << 20)
        with open(self.wirt.p('basis', f'{name}.aktuell'), 'w') as f:
            f.write(v)
        os.remove(archiv)

    def hochladen(self, h, name):
        name = re.sub(r'[^A-Za-z0-9._-]', '_', os.path.basename(name))[:80]
        n, ziel = int(h.headers.get('Content-Length', 0)), self.w().p('iso', name)
        if not name.lower().endswith(CDS + (DISKETTEN if n <= DISKETTE else ())):
            return {'fehler': 'Nur .iso oder .img'}
        with open(ziel + '.teil', 'wb') as f:
            while n > 0:
                b = h.rfile.read(min(n, 1 << 20))
                if not b:
                    break
                f.write(b)
                n -= len(b)
        if n:
            os.remove(ziel + '.teil')
            return {'fehler': 'abgebrochen'}
        os.replace(ziel + '.teil', ziel)
        return {'ok': name}

    # ── Starten und Stoppen ──
    def datei(self, i, art, text):
        """Eine Datei, die nur der eigene Benutzer lesen kann, fuer QEMU (Passwort der Platte, Konto). Unter Windows
        legt WSL sie an, dort gelten die Rechte. start() loescht sie, sobald QEMU sie gelesen hat. Liefert den Pfad fuer QEMU."""
        w = self.wirt
        if w.wsl:                            # als Bytes: im Textmodus machte Windows aus jedem \n ein \r\n
            subprocess.run(w.cmd(['sh', '-c', 'umask 077; cat > "$1"', 'sh', w.q(f'.{i}.{art}')]), input=text.encode('utf-8'), capture_output=True,
                           timeout=20, creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
        else:
            with os.fdopen(os.open(w.p(f'.{i}.{art}'), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                f.write(text)
        return w.q(f'.{i}.{art}')

    def start(self, d):
        i = str(d.get('id', ''))
        self.w()
        u = self.lv_von(i)
        if u:                                # aus dem Virtual Machine Manager: libvirt startet sie
            return self.lv_start(i, u)
        try:
            return self.anlaufen(d, i)
        finally:                             # Passwort und Konto liegen nur so lange herum, bis QEMU sie gelesen hat
            for f in (f'.{i}.geheim', f'.{i}.konto'):
                try:
                    os.remove(self.wirt.p(f))
                except (OSError, AttributeError):
                    pass

    def anlaufen(self, d, i):
        """Die Platte kann verschluesselt sein (LUKS im qcow2, d['geheim'] ist dann ihr Passwort, beim allerersten Start
        wird sie damit angelegt). Beim ersten Start von Glappa-Linux kommt der Benutzer mit (d['konto'], ueber fw_cfg)."""
        w = self.w()
        if not w.qemu or not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': w.hinweis or 'Falsche Kennung'}
        pw = d.get('geheim') if isinstance(d.get('geheim'), str) and 0 < len(d['geheim']) <= 512 else None
        geheim = pw and ['secret,id=geheim,file=' + self.datei(i, 'geheim', pw)]
        vorher = self.vms.get(i)             # faehrt sie gerade herunter, erst das Ende abwarten
        for _ in range(400):
            if not (vorher and vorher.get('geht') and self.lebt(vorher)):
                break
            time.sleep(0.25)
        if d.get('basis') in BASEN and d['basis'] not in FLUECHTIG and not (i in self.vms and self.lebt(self.vms[i])):
            self.umzug(i, d['basis'], geheim)
        # Gibt es eine neuere veroeffentlichte Grundplatte, kommt sie jetzt im Hintergrund, diese VM startet noch mit ihrer.
        # Beim naechsten Start zieht sie um (umzug). Ohne das bekam, wer schon eine hatte, nie eine neue.
        if d.get('basis') in BASEN and self.fassung(d['basis']) and d['basis'] in FERTIG and not self.fertig_da(d['basis']):
            self.holen_los(d['basis'])
        with self.lock:
            if i in self.vms and self.lebt(self.vms[i]):
                return {'ok': 'läuft schon', 'ton': self.vms[i].get('ton')}
            cpus = max(1, min(int(d.get('cpus', 2)), w.kerne))
            alt = d.get('profil') == 'alt'          # 32 Bit: mehr als 3 GB sieht so ein System nicht
            mem = max(32 if alt else 512, min(int(d.get('mem', 2048)), 3072 if alt else 1 << 30, w.ram - 1024))
            # Reicht der Speicher? Sonst beendet Linux spaeter eine der VMs. Wer es besser weiss, startet trotzdem (trotzdem)
            teil = 1 if d.get('profil') in ('windows', 'alt', 'kompatibel') or d.get('analyse') else 2      # Windows nimmt sich alles
            platz, da = (None, []) if d.get('trotzdem') else self.speicher_frei()
            if platz is not None and mem // teil > platz:
                return {'fehler': f'Der Arbeitsspeicher reicht nicht: Sie braucht {mem} MB, frei sind {max(0, platz * teil)} MB.', 'kennung': 'R1',
                        'mem': mem, 'passt': max(0, platz * teil), 'laufende': da}
            platte, basis = w.q(f'{i}.qcow2'), d.get('basis')
            v = basis in BASEN and self.fassung(basis, i)
            weg = basis in FLUECHTIG                 # ihr System ist nur lesbar
            daten = weg and bool(d.get('daten'))     # dazu eine verschluesselte Platte fuer die Dateien
            if daten and not geheim:
                return {'fehler': 'Die Platte ist verschlüsselt.', 'passwort': True}
            if basis and not v:
                return {'fehler': 'Das Abbild liegt noch nicht auf diesem PC.'}
            hw = d['hw'] if isinstance(d.get('hw'), dict) else {}
            # Eine vorhandene Platte (hw.system, etwa mit einem installierten Windows): ID.qcow2 wird ein Verweis darauf. Loeschen nimmt
            # nur den Verweis weg, die Datei bleibt. Alles andere (Schnappschuesse, Klonen, Vergroessern) geht damit wie sonst.
            if not v and not weg and isinstance(hw.get('system'), str) and hw['system'] and not os.path.lexists(w.p(f'{i}.qcow2')):
                pr = self.platte_pruefen(hw['system'])
                if pr.get('fehler'):
                    return pr
                os.symlink(hw['system'], w.p(f'{i}.qcow2'))
            if (not weg or daten) and not os.path.exists(w.p(f'{i}.qcow2')):
                gb = max(8, min(int(d.get('platte', 64)), 1024))
                unter = ['-F', 'qcow2', '-b', w.q('basis', f'{basis}-{v}', f'{basis}.qcow2')] if v and not weg else []
                if d.get('fluechtig'):
                    open(w.p(f'{i}.fluechtig'), 'w').close()
                zu = ['--object', geheim[0], '-o', 'encrypt.format=luks,encrypt.key-secret=geheim'] if geheim else []
                r = lauf(w.cmd([w.img, 'create', '-q', '-f', 'qcow2', *zu, *unter, platte, f'{gb}G']), timeout=60)
                if r.returncode:
                    return {'fehler': 'Platte: ' + (r.stderr or r.stdout)[-200:]}
                if v and not weg:
                    open(w.p(f'{i}.basis'), 'w').write(v)
            if isinstance(d.get('karte'), dict) and not d.get('fluechtig') and (not weg or daten):
                with open(w.p(f'{i}.karte'), 'w', encoding='utf-8') as f:
                    json.dump(d['karte'], f, ensure_ascii=False)
            belegt = {vm['n'] for vm in self.vms.values()}
            n = next(n for n in range(40, 99) if n not in belegt and all(frei(p + n) for p in (5900, 5400, 5300, 5200, 5100, 4600, 4500, 4400, 4300, 4200, 4100, 4000)))
            # Wo QEMU lauscht: im Kaefig an Unix-Sockets in .ID.lauf, die Ports davor haelt ihr Pfoertner (relais()). Sonst 127.0.0.1
            kaefig = bool(self.kaefig_kann())
            lauscht = lambda name, port: f'path={w.q(f".{i}.lauf", name)}' if kaefig else f'host=127.0.0.1,port={port}'
            iso = d.get('iso') and os.path.basename(str(d['iso']))
            iso = iso if iso and os.path.exists(w.p('iso', iso)) else None
            disk = d.get('diskette') and os.path.basename(str(d['diskette']))
            disk = disk if disk and self.diskette(disk) else None
            hw_beschl = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx'],
                         'tcg': ['-accel', 'tcg,thread=multi', '-cpu', 'max']}[w.accel]
            eigen = self.eigenes()
            # Die Hardware, wie man sie im Blatt "Bearbeiten" einstellt (d['hw']). Was fehlt, kommt vom Profil: neue Linux
            # virtio (am schnellsten), Windows 10/11 virtio mit Treiber-CD, aeltere Windows-VMs SATA, eine Intel-Netzkarte und VGA wie
            # ein gewoehnlicher PC, 32 Bit ein alter PC mit IDE. Windows 10/11 bekommt virtio-vga: mit VGA bliebe es bei der Aufloesung
            # der Firmware (1280 x 800), mit dem Grafiktreiber von der Treiber-CD (Antwort-CD) folgt es dem Fenster.
            kompat, win = d.get('profil') == 'kompatibel', d.get('profil') == 'windows' and not v and not weg
            wf = self.win_faehig() if win else {}
            # Die Analyse-VM: getarnt wie ein gewoehnlicher PC (TARN_*, tarnung()), mit fester Hardware, die Windows ohne Treiber kennt
            analyse = bool(d.get('analyse')) and win
            tarn = tarnung(i, self.amd()) if analyse else None
            if analyse:
                hw = {**hw, 'bus': 'sata', 'vga': 'std', 'usb': 'xhci', 'maus': 'tablet', 'firmware': 'bios', 'tpm': False, 'soundkarte': 'hda',
                      **({} if hw.get('nic') == 'aus' else {'nic': 'e1000e'})}
            def wahl(name, erlaubt, vorgabe):
                return hw.get(name) if hw.get(name) in erlaubt else vorgabe
            chip = 'q35' if v or weg or win else wahl('chip', ('q35', 'pc'), 'pc' if alt else 'q35')
            bus = 'virtio' if v or weg else wahl('bus', ('virtio', 'sata', 'ide'), 'ide' if alt else 'sata' if kompat else 'virtio')
            # ohne Bild ('aus') nur mit durchgereichter Karte: dann kommt es nur an ihrem Anschluss, wie <video none> bei libvirt
            vga = 'virtio' if v or weg else wahl('vga', ('virtio', 'std', 'cirrus', 'vmware', *(['aus'] if hw.get('durch') else [])), 'std' if alt or kompat else 'virtio')
            nic = 'virtio' if weg else wahl('nic', ('virtio', 'e1000', 'e1000e', 'rtl8139', 'vmxnet3', 'aus'), 'rtl8139' if alt else 'e1000' if kompat else 'virtio')
            usb = wahl('usb', ('xhci', 'ehci', 'uhci', 'aus'), 'uhci' if alt else 'xhci')
            maus = 'ps2' if usb == 'aus' else wahl('maus', ('tablet', 'ps2'), 'tablet')
            ton = hw.get('ton') is not False
            karte_ton = 'hda' if weg else wahl('soundkarte', ('hda', 'ac97', 'sb16') if chip == 'pc' else ('hda', 'ac97'), 'ac97' if alt else 'hda')
            uefi = None if v or weg or hw.get('firmware') != 'uefi' else self.uefi(i)
            sicher = win and hw.get('firmware') != 'bios' and wf['sicher']        # Windows: UEFI mit Secure Boot, sonst ohne
            if sicher:
                uefi = (sicher[0], self.efivars(i, sicher[1]))
            elif win and hw.get('firmware') != 'bios':
                uefi = self.uefi(i)
            lade = d.get('loadvm') if isinstance(d.get('loadvm'), str) and any(x['name'] == d['loadvm'] and x['ram'] for x in self.bilder(i)) else None
            karte_durch = None if weg else next((k for k in self.durchreichbar() if k['adresse'] == hw.get('durch')), None)
            durch = karte_durch['adresse'] if karte_durch else ''
            if hw.get('durch') and not durch:
                return {'fehler': 'Die Grafikkarte ' + str(hw['durch']) + ' ist gerade nicht freigegeben. Im Blatt Bearbeiten, Anzeige, steht, wie es geht.', 'kennung': 'G2'}
            if durch:                           # QEMU muss den ganzen Arbeitsspeicher der VM festhalten, damit die Karte direkt hineinschreiben kann
                lim = self.grafikkarten()['memlock']
                if lim != -1 and lim < (mem + 256) * 1024:
                    return {'fehler': f'Für die Grafikkarte muss QEMU {mem} MB Arbeitsspeicher festhalten dürfen, erlaubt sind {lim // 1024} MB (memlock). '
                                      'Das Freigabe-Skript (neueste Fassung) stellt das ein, danach den Rechner einmal neu starten.', 'kennung': 'G3'}
            # Windows XP mit der 3D-Bruecke: eigene Kerne von selbst, ausser man hat es im Blatt Bearbeiten anders eingestellt
            bruecke = bool(d.get('modi') and d.get('gpu') and vga == 'std' and not (v or weg or win) and self.bruecke_da())
            if bruecke and (f := self.karte_holen()):
                return {'fehler': f}
            if bruecke and 'pin' not in hw and w.kerne >= cpus + 2:
                hw = {**hw, 'pin': 'auto'}
            plan, threads = (self.kernplan(cpus) if hw.get('pin') == 'auto' else (self.kernliste(hw['pin'], w.kerne), 1)) if hw.get('pin') else ([], 1)
            # Windows zeichnet nicht ueber virgl (dafuer gibt es keinen Treiber), und es nimmt das QEMU, das TPM kann (win_faehig())
            gpu = self.karte() if eigen and d.get('gpu') and not weg and not win and vga == 'virtio' and not lade and not durch else {}
            exe = wf['qemu'] if win else eigen or w.qemu
            if win and w.accel == 'kvm':           # wie <hyperv>, <kvm hidden>, <cache mode='passthrough'> im Virtual Machine Manager
                # Die Analyse-VM ohne migratable=off: sonst gibt es kein savevm (invtsc), also kein schnelles Zuruecksetzen. Und ohne
                # Hyper-V-Optimierungen, ohne Hypervisor-Bit und KVM-Kennung: fuer Windows (und das Programm darin) ein echter Prozessor
                # Dazu eine invariante TSC mit festem Takt (tsc_hz): Windows misst die Zeit dann ueber den TSC wie auf einem echten PC,
                # statt ueber die nachgemachte ACPI-Uhr (jeder Blick auf die Uhr ein Ausflug zu QEMU: die Oberflaeche ruckelte). Mit festem
                # Takt bleibt savevm erlaubt (ohne ihn blockiert invtsc den Schnappschuss)
                tsc = self.tsc_hz(exe) if analyse else 0
                hw_beschl = ['-accel', 'kvm', '-cpu', 'host,' + ('kvm=off,-hypervisor' + (f',+invtsc,tsc-frequency={tsc}' if tsc else '') if analyse else 'migratable=off,' + HYPERV)
                             + (',topoext=on' if self.amd() else '')
                             + (',host-cache-info=on,l3-cache=off' if plan and threads > 1 else '')]
            elif win and w.accel == 'whpx':        # Windows 11 (24H2) startet nicht ohne SSE4.2 und POPCNT, das Grundmodell hat beides nicht
                hw_beschl = ['-accel', 'whpx', '-cpu', 'qemu64,+ssse3,+sse4.1,+sse4.2,+popcnt']
            elif w.accel in ('kvm', 'hvf') and isinstance(d.get('karte'), dict) and d['karte'].get('xp') and not v and not weg:
                # Mit eigener Grafikkarte (VFIO) dazu ohne KVM-Kennung: die Treiber von NVIDIA fuer XP verweigern sich sonst (Code 43)
                hw_beschl = hw_beschl[:-1] + [hw_beschl[-1] + OHNE_AVX + (',kvm=off' if durch and w.accel == 'kvm' else '')]
            frisch = not os.path.exists(w.p(f'{i}.qcow2')) or os.path.getsize(w.p(f'{i}.qcow2')) < 64 << 20   # noch nichts installiert
            treiber = win and not analyse and self.treiber()
            if analyse and not frisch and not os.path.exists(w.p(f'.{i}.tarn')):   # eingerichtet vor Hilfsprogramm 15 (tarn_merken)
                return {'fehler': 'Diese Analyse-VM stammt aus der ersten Fassung: ihr Agent spricht über einen Kanal, den sie jetzt nicht mehr hat '
                                  '(er verriet die VM). Richte sie neu ein, dann ist sie getarnt und hat die Programme. Das dauert etwa 25 Minuten.',
                        'kennung': 'A1'}
            if win and bus == 'virtio' and frisch and iso and not treiber:
                return {'fehler': 'Die Treiber für Windows (virtio-win) liegen noch nicht auf diesem PC, ohne sie sieht das Setup die Platte nicht.', 'kennung': 'W1', 'laden': 'virtio'}
            if geheim:
                platte += ',encrypt.key-secret=geheim'
            # die Platte und die CD, in der Reihenfolge, in der gestartet wird (bootindex: gilt fuer BIOS und UEFI)
            # XP-CD und noch nichts installiert: erst die CD. Ein abgebrochenes Setup hinterlaesst Startsektoren, an denen der PC sonst schwarz haengt
            xp_neu = frisch and iso and not v and not weg and not win and not hw.get('boot') and bool(xp_bit(w.p('iso', iso)))
            folge, streng = startfolge(None if analyse else hw.get('boot'), (d.get('von') == 'cd' or xp_neu) and not analyse)
            start_nr = lambda was, dazu=0: f',bootindex={folge[was] + dazu}' if was in folge else ''
            # Mini-XP und Glappa-Linux starten ihren Kernel ohne Umweg. Steht die CD vorn und liegt eine darin, startet stattdessen sie
            von_cd = bool(v and not weg and iso and not lade and next(iter(folge)) == 'cd')
            cache = wahl("cache", ("writeback", "none"), "writeback")
            aio = ',aio=native' if cache == 'none' and (w.wsl or sys.platform.startswith('linux')) else ''
            fmt = 'qcow2' if v or weg else wahl('format', ('qcow2', 'raw', 'vmdk', 'vdi', 'vhdx', 'vpc'), 'qcow2')   # eine vorhandene Platte kann auch anders sein
            opt, nr = f'format={fmt},discard=unmap,cache={cache}{aio}', start_nr('platte')
            if bus == 'virtio':
                eigene = ['-drive', f'file={platte},if=virtio,{opt}'] if (v or weg) and not von_cd else \
                         ['-drive', f'file={platte},if=none,id=platte,{opt}', '-device', f'virtio-blk-pci,drive=platte{nr}']
            elif bus == 'ide':
                eigene = ['-drive', f'file={platte},if=none,id=platte,{opt}', '-device', f'ide-hd,drive=platte,bus=ide.0{",unit=0" if chip == "pc" else ""}{nr}']
            else:
                eigene = ['-drive', f'file={platte},if=none,id=platte,{opt}', *(['-device', 'ich9-ahci,id=sata'] if chip == 'pc' else []),
                          '-device', f'ide-hd,drive=platte,bus={"sata" if chip == "pc" else "ide"}.0{nr}'
                          + (',model={},ver={},serial={},rotation_rate=1'.format(*tarn['platte']) if tarn else '')]
            geraete = [*(['-drive', f'file={w.q("basis", f"{basis}-{v}", f"{basis}.qcow2")},if=virtio,format=qcow2,readonly=on'] if weg else eigene), *(eigene if daten else [])]
            if not weg:                          # weitere Platten (hw.platten): neue liegen in platten/ID-NAME.qcow2, vorhandene bleiben, wo sie sind
                r = self.weitere_platten(i, hw, geheim, cache, aio)
                if isinstance(r, dict):
                    return r
                geraete += r
            if vga == 'virtio':                 # der Bildschirm so gross wie das Fenster: das meldet die Karte (EDID) als beste Aufloesung
                try:                            # auf den Punkt genau: meldet noVNC gleich danach eine andere, faellt Linux beim Booten auf 1024 x 768
                    bw, bh = (max(lo, min(int(x), hi)) for x, lo, hi in zip(d.get('bild') or (), (640, 480), (3840, 2160)))
                    karte = f'virtio-vga,xres={bw},yres={bh}'
                except (TypeError, ValueError):
                    karte = 'virtio-vga'
                if gpu:                         # 3D: die VM zeichnet auf der Grafikkarte dieses PCs (virgl)
                    karte = karte.replace('virtio-vga', 'virtio-vga-gl')
                geraete += ['-device', karte]
            elif analyse:                       # die Grafik eines PCs ohne Treiber (Microsoft Basic Display), so gross wie ein Monitor
                geraete += ['-device', 'VGA,xres=1920,yres=1080,vgamem_mb=32']
            else:
                geraete += ['-vga', 'none' if vga == 'aus' else vga]
                if vga == 'std' and d.get('modi') and eigen:      # Windows XP: Groessen, die zum Fenster passen
                    try:
                        modi = [(int(b), int(h)) for b, h in list(d['modi'])[:12]]
                        with open(w.p(eigen.replace('\\', '/').rsplit('/', 2)[1], 'bios', 'vgabios-stdvga.bin'), 'rb') as f:
                            rom = vgabios(f.read(), modi)
                        with open(w.p(f'.{i}.vga.bin'), 'wb') as f:
                            f.write(rom)
                        geraete += ['-global', 'VGA.romfile=' + w.q(f'.{i}.vga.bin').replace(',', ',,')]
                    except (OSError, ValueError, TypeError, StopIteration, struct.error):
                        pass                    # dann mit den gewoehnlichen Groessen
            mac = hw.get('mac') if isinstance(hw.get('mac'), str) and re.fullmatch(r'52:54:00(:[0-9a-f]{2}){3}', hw['mac']) else ''
            smb = self.smb_freigabe(i) if hw.get('ordner') and nic != 'aus' and not weg else ''   # gemeinsamer Ordner, als Windows-Freigabe unter 10.0.2.4
            model = {'virtio': 'virtio-net-pci'}.get(nic, nic)
            # Der Agent der Analyse-VM (ANALYSE_AGENT) verbindet sich mit AGENT_IP:AGENT_PORT: das gibt es nur in QEMUs Netz, es landet am
            # Anschluss "analyse" (wie die anderen hinter dem Pfoertner), dort spricht analyse_lauf() mit ihm. Kommas verdoppelt
            agent = '' if not analyse or nic == 'aus' else f',guestfwd=tcp:{AGENT_IP}:{AGENT_PORT}-' + (
                f'unix:{w.q(f".{i}.lauf", "analyse")},,server=on,,wait=off' if kaefig else f'tcp:127.0.0.1:{5400 + n},,server=on,,wait=off')
            if tarn:
                mac = tarn['mac'].lower()
            geraete += ['-nic', 'none'] if nic == 'aus' else ['-nic', f'user,id=netz,model={model}' + (f',mac={mac}' if mac else '') + smb + agent]
            if nic != 'aus':                    # abgeschottet: an diesen PC und andere VMs kommt sie nicht (FILTER), anonym nur ins Internet,
                geraete += self.sperre(i, n, hw.get('lan') is not False and not weg, (['10.0.2.4:445'] if smb else []) + ([f'{AGENT_IP}:{AGENT_PORT}'] if agent else []),
                                       ZITTERN if weg else 0)   # und dort mit verwackeltem Takt
            # alles ueber ihren Tor-Router (torweg_an), von Anfang an. Die Analyse-VM schaltet erst im Betrieb um (tor_spaeter): sonst
            # passte ihr sauberer Stand (stand_kennung) nur zu einer der beiden Arten
            tor = bool(d.get('tor')) and nic != 'aus' and not weg and not analyse
            if tor:
                f = self.tor_router(i, n)
                if f:
                    return {'fehler': f, 'laden': 'torweg'}
                geraete += self.tor_argumente(i, n)
                self.tor_datei(i, n)
            else:
                if os.path.exists(w.p(f'.{i}.tor')):
                    os.remove(w.p(f'.{i}.tor'))
                self.tor_stopp(i)
            if nic != 'aus':                    # Datenverkehr zaehlen: QEMU spiegelt jedes Paket an zwei Anschluesse (zaehlen())
                geraete += ['-chardev', f'socket,id=zab,{lauscht("zab", 4100 + n)},server=on,wait=off', '-object', 'filter-mirror,id=mab,netdev=netz,queue=tx,outdev=zab',
                            '-chardev', f'socket,id=zauf,{lauscht("zauf", 4000 + n)},server=on,wait=off', '-object', 'filter-mirror,id=mauf,netdev=netz,queue=rx,outdev=zauf']
            if w.ablage and vga == 'virtio':    # in der VM spricht spice-vdagent darueber, Windows haette dafuer keinen Treiber
                geraete += ['-device', 'virtio-serial-pci', '-chardev', 'qemu-vdagent,id=ablage,name=vdagent,clipboard=on,mouse=off',
                            '-device', 'virtserialport,chardev=ablage,name=com.redhat.spice.0']
            # Eine Soundkarte, ohne eigenen Regler (der stuende sonst auf null). Was sie spielt, holt sich die Webseite ueber VNC (turbo.js tonweg), am PC selbst bleibt es still.
            # Auch die anonyme VM hat eine, nur zum Abspielen: ihr Tor Browser verraet Webseiten nicht, was fuer eine es ist.
            if ton:
                # 48000 wie die Gaeste und der Browser (term/ton.js). QEMUs Vorgabe 44100 hiess: hinunter- und wieder hinaufrechnen, und das
                # macht es grob. Ein Ton von 9000 Hz bekam so einen falschen bei 12900 Hz dazu, nur 18 dB leiser. Jetzt sind es 81 dB
                geraete += ['-audiodev', 'none,id=ton,out.frequency=48000', *{'ac97': ['-device', 'AC97,audiodev=ton'], 'sb16': ['-device', 'sb16,audiodev=ton'],
                                                        'hda': ['-device', 'ich9-intel-hda', '-device', 'hda-output,audiodev=ton,mixer=off']}[karte_ton]]
            geraete += {'xhci': ['-device', 'nec-usb-xhci' if analyse else 'qemu-xhci'], 'ehci': ['-device', 'usb-ehci'], 'aus': [],   # im alten PC steckt UHCI schon im Chipsatz (-usb)
                        'uhci': ['-usb'] if chip == 'pc' else ['-device', 'piix3-usb-uhci']}[usb]
            if maus == 'tablet':
                geraete += ['-device', 'usb-tablet']
            if uefi:
                geraete += ['-drive', f'if=pflash,format=raw,unit=0,readonly=on,file={uefi[0]}', '-drive', f'if=pflash,format=raw,unit=1,file={uefi[1]}']
            if sicher:                          # Secure Boot: nur SMM darf die Variablen schreiben, sonst koennte das System sich selbst freischalten
                geraete += ['-global', 'driver=cfi.pflash01,property=secure,value=on']
            tpm = self.tpm(i) if win and wf['tpm'] and hw.get('tpm') is not False else []
            geraete += tpm                      # TPM 2.0 (swtpm): Windows 11 will es, BitLocker und Windows Hello legen ihre Schluessel hinein
            if win:                             # Energiesparen wie bei libvirt fuer Windows: S3/S4 machen mit durchgereichten Karten Aerger
                geraete += ['-global', 'ICH9-LPC.disable_s3=1', '-global', 'ICH9-LPC.disable_s4=1', *(['-global', 'kvm-pit.lost_tick_policy=delay'] if w.accel == 'kvm' else [])]
            # Windows XP (d['modi'] schickt die Seite nur dafuer): COM1 fuer den Mauszeiger (Zeigerdraht)
            xpzeiger = bool(d.get('modi')) and vga == 'std' and not (v or weg or win or hw.get('seriell'))
            if xpzeiger:
                geraete += ['-chardev', f'socket,id=xpzeiger,{lauscht("analyse", 5400 + n)},server=on,wait=off', '-serial', 'chardev:xpzeiger']
            if hw.get('seriell') and not weg:
                geraete += ['-serial', f'file:{w.q(f"{i}.seriell.log")}']
            if karte_durch:                     # eine Karte dieses PCs ganz an die VM (VFIO), mit allem in ihrer IOMMU-Gruppe (ihr Ton).
                steck = {}                      # Ihr Bild kommt an ihrem eigenen Anschluss, hier bleibt das virtio-Bild daneben
                for x in karte_durch['mitglieder']:
                    steck.setdefault(x['adresse'].rsplit('.', 1)[0], []).append(x['adresse'])
                for k, (_, fn) in enumerate(sorted(steck.items())):
                    if chip == 'q35':           # wie in einem echten PC an PCI Express, eigene Buchse je Steckplatz, die Funktionen beisammen
                        geraete += ['-device', f'pcie-root-port,id=karte{k},chassis={20 + k},slot={20 + k}']
                        geraete += [x for a in sorted(fn) for x in ('-device', f'vfio-pci,host={a},bus=karte{k},addr=00.{a[-1]}' + (',multifunction=on' if a.endswith('.0') and len(fn) > 1 else ''))]
                    else:
                        geraete += [x for a in sorted(fn) for x in ('-device', f'vfio-pci,host={a}')]
            uhr = 'base=localtime' if (kompat or win) and hw.get('uhr') != 'utc' or hw.get('uhr') == 'ort' or d.get('uhr') == 'ort' else 'base=utc'
            if win:                             # Windows holt verpasste Takte nach, statt dass die Uhr springt
                uhr += ',driftfix=slew'
            hz = max(30, min(int(hw.get('hz') or d.get('hz') or 60), 500))
            maschine = chip + (',vmport=off' + (',smm=on' if sicher else '') + (',hpet=off' if wf['hpet'] else '') if win else '')
            if tarn:                            # ACPI-Tabellen wie von einem Brett mit AMI-Firmware, SMBIOS wie von dem Brett (tarn_argumente)
                maschine += ',x-oem-id=ALASKA,x-oem-table-id=A M I' if wf.get('oem') else ''
                geraete += tarn_argumente(tarn, self.cpu_name())
            # Die Maus fuer Spiele (virtmaus). Fester Platz: sonst rutschten die Geraete dahinter um einen weiter. Windows hat keinen Treiber dafuer,
            # und die anonyme VM soll aussehen wie immer
            if maus == 'tablet' and chip == 'q35' and not (win or analyse or weg or basis in FLUECHTIG):
                geraete += ['-device', 'virtio-mouse-pci,id=virtmaus,bus=pcie.0,addr=0x1c']
            argv = [*(['env', f'GLAPPA_HZ={hz}', *([f'GLAPPA_GPU={gpu["wahl"]}'] if 'wahl' in gpu else MESA_UM if 'knoten' in gpu else []), eigen] if eigen and exe == eigen else [exe]),
                    *(['-display', 'egl-headless' + (f',rendernode={gpu["knoten"]}' if 'knoten' in gpu else '')] if gpu else []), '-name', f'glappa-{i}', '-machine', maschine, *hw_beschl,
                    '-smp', f'{cpus},sockets=1,cores={cpus // threads},threads={threads}', '-m', str(mem), *(['-object', geheim[0]] if geheim else []), *geraete,
                    '-rtc', uhr, '-vnc', (f'unix:{w.q(f".{i}.lauf", "vnc")}' if kaefig else f'127.0.0.1:{n}') + (',audiodev=ton' if ton else ''),
                    '-qmp', (f'unix:{w.q(f".{i}.lauf", "qmp")}' if kaefig else f'tcp:127.0.0.1:{4400 + n}') + ',server=on,wait=off',
                    *(['-qmp', f'unix:{w.q(f".{i}.lauf", "spiel")},server=on,wait=off'] if bruecke and kaefig else []),
                    *([] if (v or weg or analyse) and not von_cd else ['-boot', 'menu=on' + (',strict=on' if streng else '')])]   # Esc beim Start: Auswahl, von wo. Glappa-Linux startet ohne Umweg
            if v:                           # Glappa-Linux (64-Bit): Kernel direkt, mit Name, Tastatur, Zeitzone der Seite
                if not von_cd:
                    k = w.q('basis', f'{basis}-{v}')
                    extra = ' '.join(t for t in str(d.get('cmdline', '')).split() if re.fullmatch(r'glappa\.[a-z]+=[\w.:+/-]{1,40}', t))
                    argv += ['-kernel', f'{k}/vmlinuz', '-initrd', f'{k}/initramfs',
                             '-append', f'root=/dev/vda {"ro overlaytmpfs=yes" if weg else "rw"} rootfstype=ext4 quiet net.ifnames=0 {extra}'.strip()]
                    # der Grafiktreiber gleich als Erstes: dann laeuft schon das Hochfahren so gross wie das Fenster
                    argv[-1] += ' modules=virtio_gpu'
                    if hw.get('seriell'):           # alle Meldungen des Kernels auch auf die serielle Schnittstelle, in die Datei. Hauptkonsole bleibt
                        argv[-1] = argv[-1].replace(' quiet', '') + ' console=ttyS0 console=tty0'   # der Bildschirm: sonst haengt das Hochfahren
                k = d.get('konto') if isinstance(d.get('konto'), dict) and not weg else None
                if k and re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', str(k.get('name', ''))) and len(str(k.get('passwort', ''))) <= 256:
                    text = '\n'.join((k['name'], 'sudo' if k.get('sudo') else '-', 'anmelden' if k.get('anmelden') else '-', str(k.get('passwort', '')).replace('\n', ''))) + '\n'
                    argv += ['-fw_cfg', f'name=opt/glappa/konto,file={self.datei(i, "konto", text)}']
                if os.path.exists(w.p('basis', f'{basis}-{v}', 'draht')):
                    argv += ['-chardev', f'socket,id=draht,{lauscht("draht", 4300 + n)},server=on,wait=off',
                             *([] if w.ablage else ['-device', 'virtio-serial-pci']), '-device', 'virtserialport,chardev=draht,name=glappa.draht']
                if os.path.exists(w.p('basis', f'{basis}-{v}', 'post')):
                    argv += ['-chardev', f'socket,id=post,{lauscht("post", 4200 + n)},server=on,wait=off', '-device', 'virtserialport,chardev=post,name=glappa.post']
                if basis in MINIXP and nic == 'virtio':   # ihr Kernel startet direkt: das Startprogramm der Netzwerkkarte kostet nur Zeit
                    argv += ['-global', 'virtio-net-pci.romfile=']
                if basis in MINIXP:             # sein Laufwerk D: leer oder mit dem ISO aus dem Blatt Bearbeiten, im Betrieb wechselbar (datei_rein)
                    argv += ['-drive', 'if=none,id=post,media=cdrom,readonly=on' + (f',file={w.q("iso", iso)}' if iso else ''), '-device', 'ide-cd,drive=post,id=post,bus=ide.5' + (start_nr('cd') if von_cd else '')]
                    iso = None
                if weg:                         # die anonyme VM bekommt nichts vom PC
                    iso = None
            elif analyse:                   # zwei DVD-Brenner, immer dieselben (der saubere Stand passt dann vor und nach dem Einrichten):
                # beim Einrichten im einen das Windows, im anderen die Antwort-CD (darin die Werkzeuge), danach leer. Im zweiten kommen
                # sonst Dateien vom PC als CD
                cd = None
                if iso and frisch:
                    try:
                        cd = self.antwort_cd_analyse(i, tarn)
                    except OSError as e:
                        return {'fehler': str(e)}
                (m0, f0, s0), (m1, f1, s1) = tarn['laufwerke']
                argv += ['-drive', 'if=none,id=cd,media=cdrom,readonly=on' + (f',file={w.q("iso", iso)}' if iso and frisch else ''),
                         '-device', f'ide-cd,drive=cd,id=cd,bus=ide.4,bootindex=2,model={m0},ver={f0},serial={s0}',
                         '-drive', 'if=none,id=post,media=cdrom,readonly=on' + (f',file={cd}' if cd else ''),
                         '-device', f'ide-cd,drive=post,id=post,bus=ide.5,model={m1},ver={f1},serial={s1}']
                iso = None
            else:                           # ein leeres Laufwerk: darin kommen Dateien vom PC als CD
                argv += ['-drive', 'if=none,id=post,media=cdrom,readonly=on', '-device', 'ide-cd,drive=post,id=post,bus=' + ('ide.1,unit=1' if chip == 'pc' else 'ide.5') + start_nr('cd', 1)]
                if chip == 'pc':                # so ein PC hat ein Diskettenlaufwerk (A:), leer oder mit dem Abbild aus dem Blatt Bearbeiten
                    argv += [*(['-drive', f'if=floppy,index=0,format=raw,readonly=on,file={w.q("iso", disk)}'] if disk else []),
                             *(['-global', f'isa-fdc.bootindexA={folge["diskette"]}'] if 'diskette' in folge else [])]
                if alt:                     # daran erkennt es ein neu gestartetes Hilfsprogramm: hier ist ein ISO vom PC selbst die CD (datei_rein)
                    argv += ['-fw_cfg', 'name=opt/glappa/alt,string=1']
            if iso:                         # die CD: ist auf der Platte schon ein System, startet das, sonst die CD (Esc im BIOS: Auswahl)
                argv += ['-drive', f'if=none,id=cd,media=cdrom,readonly=on,file={w.q("iso", iso)}',
                         '-device', 'ide-cd,drive=cd,bus=' + ('ide.1,unit=0' if chip == 'pc' else 'ide.4') + start_nr('cd')]
            if treiber:                     # Windows: die virtio-Treiber als CD, auch spaeter (virtio-win-guest-tools.exe darauf installiert den Rest)
                argv += ['-drive', f'if=none,id=treiber,media=cdrom,readonly=on,file={treiber}', '-device', 'ide-cd,drive=treiber,bus=ide.2']
            if win and iso and frisch:      # und beim Installieren die Antwort-CD: wo die Treiber liegen, ohne TPM/Secure Boot nicht pruefen
                pruefen = [*([] if tpm else ['BypassTPMCheck']), *([] if sicher else ['BypassSecureBootCheck']), *(['BypassRAMCheck'] if mem < 4096 else []),
                           *(['BypassCPUCheck'] if w.accel != 'kvm' else [])]
                konto = d.get('konto') if isinstance(d.get('konto'), dict) else None
                try:
                    cd = self.antwort_cd(i, pruefen, konto)
                except OSError as e:
                    return {'fehler': str(e)}
                argv += ['-drive', f'if=none,id=antwort,media=cdrom,readonly=on,file={cd}', '-device', 'ide-cd,drive=antwort,bus=ide.3']
            elif win and not (analyse and frisch) and os.path.exists(w.p(f'.{i}.antwort.iso')):    # Windows ist installiert: die Antwort-CD (darin das Konto) braucht keiner mehr
                os.remove(w.p(f'.{i}.antwort.iso'))
            # Die Analyse-VM: passt der saubere Stand (vorlage_passt), startet ein Lauf daraus mit eigener Wegwerf-Platte, sonst ein
            # Vorlage-Lauf (bootet Windows von der Vorlage und nimmt den sauberen Stand neu auf). Einen vorlaeufigen nimmt nur eine Analyse
            if analyse and not frisch and w.accel == 'kvm':
                argv = self.takt_angleichen(i, argv, tsc)
            wegwerf = analyse and not frisch and self.vorlage_passt(i, stand_kennung(' '.join(argv)), vorlaeufig=bool(d.get('fuer_analyse')))
            weiter = analyse and not frisch and not wegwerf and self.vorlage_auffrischen(i, stand_kennung(' '.join(argv)))
            if analyse and not frisch and not wegwerf and not weiter:
                f = self.vorlage_umstellen(i)
                if f:
                    return {'fehler': f}
            if lade and not analyse:        # ein Schnappschuss mit Arbeitsspeicher: sie macht genau dort weiter
                argv += ['-loadvm', lade]
            log = subprocess.DEVNULL if weg and not daten else open(w.p(f'{i}.log'), 'w')
            schluessel = kaefig and self.relais(i, n, [(5900 + n, 'vnc'), (4400 + n, 'qmp'), *[(port, k) for port, k in ((4300 + n, 'draht'), (4200 + n, 'post'))
                                                                                                   if f'socket,id={k},path=' in ' '.join(argv)],
                                                       *([(5400 + n, 'analyse')] if (agent or xpzeiger) and kaefig else [])])
            if kaefig and not schluessel:
                return {'fehler': 'Der Pförtner vor der VM startet nicht (python3 in WSL?).'}
            if analyse and not frisch:
                os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)
                self.wegwerf_weg(i)            # Reste eines Laufs, falls der PC dabei ausging
            if wegwerf:                      # die Platte des Laufs: leer, die Vorlage darunter (nur lesbar), weg nach dem Ausschalten
                ueber, vorlage = w.q(f'.{i}.lauf', 'wegwerf.qcow2'), w.q(f'{i}.qcow2')
                r = lauf(w.cmd([w.img, 'create', '-q', '-f', 'qcow2', '-F', 'qcow2', '-b', vorlage, ueber]), timeout=60)
                if r.returncode:
                    return {'fehler': 'Die Wegwerf-Platte ließ sich nicht anlegen: ' + (r.stderr or r.stdout)[-200:]}
                argv = [a.replace(f'file={vorlage},', f'file={ueber},', 1) if a.startswith(f'file={vorlage},') else a for a in argv]
            if wegwerf or weiter:
                argv += ['-incoming', 'file:' + w.q(f'.{i}.zustand')]
            p = subprocess.Popen(w.cmd(self.kaefig(i, argv, exe, smb=bool(smb))), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            self.aufraeumen(i)
            self.beendet.pop(i, None)
            self.vms[i] = {'n': n, 'qmp': 4400 + n, 'proc': p, 'seit': time.time(), 'post': any('name=glappa.post' in a for a in argv), 'cd': not v, 'scheibe': basis in MINIXP or alt and not v, 'ton': ton, 'gpu': bool(gpu), 'durch': durch, 'vga': vga,
                           'analyse': bool(agent), 'xpzeiger': xpzeiger, 'sig': stand_kennung(' '.join(argv)), 'frisch': bool(analyse and frisch and d.get('iso')), 'wegwerf': bool(wegwerf),
                           'stand': v or '', 'bruecke': bool(bruecke and kaefig),
                           **({'schluessel': schluessel, 'lauf': True} if kaefig else {})}
            if bruecke and kaefig:
                self.bruecke_an(i, plan)
            if nic != 'aus':
                self.abschotten(self.vms[i], i)
                self.zaehlen(self.vms[i], i)
            if agent:                      # die Analyse-VM: wie weit sie ist, und von selbst bereit (sauberer Stand)
                if frisch:
                    self.tarn_merken(i)
                if wegwerf or weiter:
                    threading.Thread(target=self.weiter_nach_laden, args=(i, self.vms[i]), daemon=True).start()
                if d.get('tor'):
                    threading.Thread(target=self.tor_spaeter, args=(i, self.vms[i]), daemon=True).start()
                threading.Thread(target=self.analyse_wache, args=(i, self.vms[i]), daemon=True).start()
            if plan:                       # CPU-Pinning: jeder Kern der VM fest auf einem des PCs, sobald QEMU seine Threads hat
                threading.Thread(target=self.pinnen, args=(self.vms[i], i, plan), daemon=True).start()
            if win and (iso or self.vms[i]['frisch']) and frisch and not lade:
                self.anstossen(self.vms[i])
            if weg:
                self.vms[i]['privat'] = True
                self.zuschauen(self.vms[i], sanft=daten)
            elif d.get('fluechtig'):
                self.zuschauen(self.vms[i], i=i)
        hin = {'hinweis': self.leihe_grund.pop(i)} if i in self.leihe_grund else {}
        for _ in range(40):                  # bis VNC antwortet
            if p.poll() is not None:
                grund = 'startet nicht' if weg and not daten else open(w.p(f'{i}.log')).read()[-300:]
                if re.search(r'keyslot|key-secret|password', grund, re.I):
                    return {'fehler': 'Das Passwort der Platte stimmt nicht.' if geheim else 'Die Platte ist verschlüsselt.', 'passwort': True}
                if gpu:                      # ohne 3D geht es auf jeden Fall
                    return self.anlaufen({**d, 'gpu': False}, i)
                return {'fehler': 'QEMU: ' + grund}
            if not frei(5900 + n):
                return {'ok': 'gestartet', 'ton': ton, **hin}
            time.sleep(0.25)
        return {'ok': 'gestartet', 'ton': ton, **hin}

    def platte_pruefen(self, pfad):
        """Eine vorhandene Platte fuer eine eigene VM: gibt es sie, darf QEMU sie als dieser Benutzer lesen und schreiben, welches
        Format. {format} oder {fehler}"""
        if not isinstance(pfad, str) or not pfad.startswith('/') or '..' in pfad.split('/') or WIN:
            return {'fehler': 'Eine vorhandene Platte geht nur mit dem ganzen Pfad, auf Linux.'}
        if not os.path.isfile(pfad):
            return {'fehler': f'Die Platte {pfad} gibt es nicht (mehr).'}
        if not os.access(pfad, os.R_OK | os.W_OK):
            return {'fehler': f'{pfad} darf QEMU als dein Benutzer nicht beschreiben. Gehört sie zu einer VM im Virtual Machine Manager, '
                              'übernimm dort die ganze VM: Neue VM, „Aus dem Virtual Machine Manager“.', 'kennung': 'P1'}
        return {'format': bild_art(pfad)}

    def hiesige_platten(self, i):
        """Platten, die nur hier auf dem PC eingetragen sind, in ID.platten neben ID.qcow2: [{"pfad": "/mnt/n/spiele.img", "format": "raw",
        "bus": "virtio", "platz": 7}]. Die Seite sieht und aendert sie nicht. So haengt auch in WSL eine Platte von einem anderen Laufwerk
        an der VM. platz: der Steckplatz (PCI), damit Windows sie immer am selben findet und den anderen Geraeten ihrer bleibt. Fehlt die
        Datei (Laufwerk nicht da), startet die VM ohne sie."""
        w, out = self.wirt, []
        try:
            with open(w.p(f'{i}.platten'), encoding='utf-8') as f:
                liste = json.load(f)
        except (OSError, ValueError):
            return out
        for p in liste if isinstance(liste, list) else []:
            pfad = p.get('platte' if p.get('leihen') else 'pfad') if isinstance(p, dict) else None
            if not isinstance(pfad, str) or not pfad.startswith('/') or '..' in pfad.split('/') or len(out) >= 4:
                continue
            if p.get('leihen'):              # gehoert einer anderen VM
                pfad = self.leihe_an(i, p)
                if pfad:
                    out.append({'hier': pfad, 'format': 'qcow2', 'bus': p.get('bus'), 'platz': p['platz'] if isinstance(p.get('platz'), int) and 1 < p['platz'] < 32 else 0})
                continue
            if lauf(w.cmd(['sh', '-c', 'test -f "$1" && test -w "$1"', 'sh', pfad]), timeout=20).returncode:
                print(f'VM {i}: die Platte {pfad} ist gerade nicht da, sie startet ohne sie.', flush=True)
                continue
            out.append({'hier': pfad, 'format': 'qcow2' if p.get('format') == 'qcow2' else 'raw', 'bus': p.get('bus'),
                        'platz': p['platz'] if isinstance(p.get('platz'), int) and 1 < p['platz'] < 32 else 0})
        return out

    # Eine Platte, die einer anderen VM (libvirt) gehoert, mitbenutzen, auch zum Schreiben, etwa eine Steam-Bibliothek. In ID.platten:
    # {"platte": "/var/.../spiele.qcow2", "leihen": "Name der anderen VM", "schicht": "/wo/leihe.qcow2", "bus": "virtio", "platz": 8}
    # (dazu "probe": true: nur ausprobieren, nichts kommt je in die Platte). "platte" statt "pfad" mit Absicht: ein Hilfsprogramm vor 44 kennt
    # das Leihen nicht und haengte sie sonst direkt an, so uebergeht es den Eintrag.
    # Diese VM schreibt nie direkt darauf, sondern in eine duenne Schicht darueber. Erst wenn sie aus ist und Windows die Platte ordentlich
    # abgemeldet hat, kommt die Schicht in die Platte (qemu-img commit; reisst das ab, macht es der naechste Anlauf fertig, die Schicht bleibt
    # so lange). Nie zugleich: laeuft die andere VM, gibt es die Platte nicht, und QEMUs eigene Sperre haelt sie auf, solange sie hier haengt.
    LEIHE = {'an': 'Die andere Windows-VM läuft gerade. Ihre Platte ist deshalb nicht dabei.',
             'unsauber': 'Die andere Windows-VM wurde nicht richtig heruntergefahren. Ihre Platte ist deshalb nicht dabei. Starte sie einmal und fahre sie in Windows normal herunter.',
             'fehlt': 'Die Platte der anderen Windows-VM ist gerade nicht erreichbar.'}

    def leihe_lesen(self, i):
        try:
            with open(self.wirt.p(f'{i}.leihe'), encoding='utf-8') as f:
                m = json.load(f)
            return m if all(isinstance(m.get(k), str) for k in ('platte', 'schicht', 'vm')) else None
        except (OSError, ValueError, AttributeError):
            return None

    def leihe_merken(self, i, m):
        """Der Merkzettel ID.leihe, ganz oder gar nicht: er entscheidet nach einem Stromausfall, was mit der Schicht geschieht"""
        p = self.wirt.p(f'{i}.leihe')
        with os.fdopen(os.open(p + '.neu', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
            json.dump(m, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(p + '.neu', p)

    @staticmethod
    def leihe_marke(pfad, an=None):
        """Eine Marke an der Platte selbst: hier wird gerade etwas uebernommen, noch darf sie niemand benutzen. Sie haengt an der Datei, so
        sieht sie auch der Schalter in RTX, wenn libvirt die andere VM ohne diese Seite startet. an None: steht sie da?"""
        try:
            if an is None:
                return LEIHE_MARKE in os.listxattr(pfad)
            if an:
                os.setxattr(pfad, LEIHE_MARKE, b'1')
            elif LEIHE_MARKE in os.listxattr(pfad):
                os.removexattr(pfad, LEIHE_MARKE)
        except (OSError, AttributeError):
            return False
        return True

    @staticmethod
    def leihe_stand(pfad):
        s = os.stat(pfad)
        return [s.st_size, s.st_mtime_ns]

    def leihe_weg(self, i, m):
        for f in (m['schicht'], self.wirt.p(f'{i}.leihe')):
            try:
                os.remove(f)
            except OSError:
                pass

    def leihe_an(self, i, p):
        """Die Schicht ueber der geliehenen Platte p fuer die VM i, oder None (warum, steht dann in self.leihe_grund)"""
        w, platte, vm = self.wirt, p['platte'], str(p['leihen'])
        schicht = p.get('schicht') if isinstance(p.get('schicht'), str) and p['schicht'].startswith('/') else w.p(f'{i}.leihe.qcow2')
        self.leihe_ab(i, True)               # was vom letzten Mal noch fehlt
        def nein(g):
            self.leihe_grund[i] = self.LEIHE[g]
            print(f'VM {i}: {self.LEIHE[g]} ({platte})', flush=True)
        with self.leihe_lock:
            if w.wsl or WIN or not shutil.which('qemu-io') or not os.access(platte, os.R_OK | os.W_OK) or not os.path.isdir(os.path.dirname(schicht)):
                return nein('fehlt')
            if lv_zustand(vm) not in ('shut off', 'crashed'):
                return nein('an')
            try:
                m = self.leihe_lesen(i)
                if m and os.path.exists(m['schicht']):      # letztes Mal nicht ordentlich beendet: genau dort weiter, Windows raeumt beim Start selbst auf
                    if bool(m.get('probe')) != (p.get('probe') is True):
                        self.leihe_merken(i, {**m, 'probe': p.get('probe') is True})
                    self.leihe_seit[i] = time.time()
                    return m['schicht']
                teile = ntfs_stand(w.img, platte)
                if not teile or not all(q['sauber'] for q in teile):
                    return nein('unsauber')
                stand = self.leihe_stand(platte)
                r = lauf([w.img, 'create', '-q', '-f', 'qcow2', '-F', 'qcow2', '-b', platte, schicht], timeout=60)
                # Windows ab 8 schreibt ein Protokoll, das XP nicht lesen kann (2.0). Es ist abgeschlossen, darf also leer sein: XP legt ein neues an
                for ab, n in [q for z in teile if z['fassung'] not in ('1.1', 'leer') for q in z['log']]:
                    if not r.returncode:
                        r = lauf(['qemu-io', '-f', 'qcow2', '-c', f'write -q -P 0xff {ab} {n}', schicht], timeout=120)
                        r.returncode = r.returncode or int('rror' in r.stdout + r.stderr or 'failed' in r.stdout + r.stderr)
                if r.returncode:
                    raise OSError((r.stderr or r.stdout)[-200:])
                self.leihe_merken(i, {'platte': platte, 'schicht': schicht, 'vm': vm, 'stand': stand, 'leer': self.leihe_stand(schicht), 'probe': p.get('probe') is True})
                self.leihe_seit[i] = time.time()
            except (OSError, ValueError, struct.error, IndexError, subprocess.SubprocessError) as e:
                print(f'VM {i}: {platte}: {e}', flush=True)
                try:
                    os.remove(schicht)
                except OSError:
                    pass
                return nein('fehlt')
        self.leihe_grund.pop(i, None)
        if not self.leihe_laeuft:
            self.leihe_laeuft = True
            threading.Thread(target=self.leihe_wache, daemon=True).start()
        return schicht

    def leihe_ab(self, i, selbst=False):
        """Die VM i ist aus: ihre Aenderungen in die geliehene Platte uebernehmen. Liefert '' (nichts mehr offen) oder warum noch nicht"""
        w = self.wirt
        with self.leihe_lock:
            m = self.leihe_lesen(i)
            if not m:
                return ''
            if i in self.vms and self.lebt(self.vms[i]) or time.time() - self.leihe_seit.get(i, 0) < 180 and not selbst and not (i in self.vms and self.vms[i]['seit'] > self.leihe_seit[i]):
                return 'läuft'               # oder startet gerade
            try:
                if not os.path.exists(m['schicht']):
                    if os.path.isdir(os.path.dirname(m['schicht'])):    # sonst ist nur das Laufwerk gerade nicht da
                        os.remove(w.p(f'{i}.leihe'))
                        return ''
                    return 'fehlt'
                if self.leihe_stand(m['platte']) != m.get('stand') and not m.get('dabei'):
                    # die andere VM hat inzwischen selbst darauf geschrieben: die Schicht passt nicht mehr dazu und darf nie mehr hinein
                    print(f'VM {i}: {m["platte"]} wurde inzwischen von {m["vm"]} geändert, die offenen Änderungen dieser VM sind verworfen.', flush=True)
                    self.leihe_weg(i, m)
                    return ''
                if self.leihe_stand(m['schicht']) == m.get('leer'):       # nie benutzt, der Start scheiterte vorher
                    self.leihe_weg(i, m)
                    return ''
                if m.get('probe'):           # nur ausprobieren: nichts kommt in die Platte
                    return 'probe'
                if lv_zustand(m['vm']) not in ('shut off', 'crashed'):
                    return 'an'
                teile = ntfs_stand(w.img, m['schicht'])
                if not teile or not all(q['sauber'] for q in teile):
                    return 'unsauber'
                s, f = os.stat(m['schicht']), os.statvfs(m['platte'])
                if s.st_blocks * 512 + (2 << 30) > f.f_bavail * f.f_frsize:
                    print(f'VM {i}: zu wenig freier Platz, um die Änderungen in {m["platte"]} zu übernehmen.', flush=True)
                    return 'platz'
                if not self.leihe_marke(m['platte'], True):
                    return 'fehler'
                self.leihe_merken(i, {**m, 'dabei': True})      # reisst es ab, geht es beim naechsten Mal weiter: alles noch einmal hinein
                r = lauf([w.img, 'commit', '-q', '-d', '-f', 'qcow2', m['schicht']], timeout=3600)
                if r.returncode:
                    print(f'VM {i}: {(r.stderr or r.stdout)[-300:]}', flush=True)
                    if 'lock' in r.stderr and not m.get('dabei'):      # sie haengt noch an einer VM: nichts geschrieben
                        self.leihe_merken(i, m)
                        self.leihe_marke(m['platte'], False)
                    return 'fehler'
                self.leihe_weg(i, m)
                self.leihe_marke(m['platte'], False)
                print(f'VM {i}: Änderungen in {m["platte"]} übernommen.', flush=True)
                return ''
            except (OSError, ValueError, struct.error, IndexError, subprocess.SubprocessError) as e:
                print(f'VM {i}: {m["platte"]}: {e}', flush=True)
                return 'fehler'

    def leihe_wache(self):
        """Uebernimmt die Aenderungen, sobald eine VM mit geliehener Platte aus ist"""
        while True:
            time.sleep(5)
            for f in os.listdir(self.wirt.ordner) if os.path.isdir(self.wirt.ordner) else []:
                if f.endswith('.leihe'):
                    g = self.leihe_ab(f[:-6])
                    if g in ('unsauber', 'platz', 'fehler', 'fehlt'):
                        time.sleep(60)

    def weitere_platten(self, i, hw, geheim, cache, aio):
        """QEMUs Argumente fuer die weiteren Platten (hw.platten: [{pfad} oder {name, gb}, mit bus]) oder eine Antwort mit Fehler. Neue
        legt es beim ersten Start in platten/ID-NAME.qcow2 an, mit Passwort, wenn die VM eins hat. virtio braucht in Windows den
        Treiber von der Treiber-CD, SATA geht ueberall (ein eigener Controller, am ersten haengen die Laufwerke)."""
        w, out, sata = self.wirt, [], 0
        seite = [p for p in hw.get('platten') or [] if isinstance(p, dict)][:6] if isinstance(hw.get('platten'), list) else []
        for k, p in enumerate([{n: x for n, x in p.items() if n != 'hier'} for p in seite] + self.hiesige_platten(i)):
            bus, platz = p.get('bus') if p.get('bus') in ('virtio', 'sata') else 'virtio', ''
            if p.get('hier'):
                datei, fmt, zu, platz = p['hier'].replace(',', ',,'), p['format'], False, f",addr={p['platz']:#x}" if p['platz'] else ''
            elif p.get('pfad'):
                pr = self.platte_pruefen(p['pfad'])
                if pr.get('fehler'):
                    return {**pr, 'fehler': f'Platte {k + 2}: ' + pr['fehler']}
                datei, fmt, zu = str(p['pfad']).replace(',', ',,'), pr['format'], False
            else:
                name = re.sub(r'[^a-z0-9]', '', str(p.get('name', '')))[:8] or str(k + 2)
                os.makedirs(w.p('platten'), exist_ok=True)
                datei, fmt = w.q('platten', f'{i}-{name}.qcow2'), 'qcow2'
                if not os.path.exists(w.p('platten', f'{i}-{name}.qcow2')):
                    gb = max(1, min(int(p.get('gb', 64)), 4096))
                    mit = ['--object', geheim[0], '-o', 'encrypt.format=luks,encrypt.key-secret=geheim'] if geheim else []
                    r = lauf(w.cmd([w.img, 'create', '-q', '-f', 'qcow2', *mit, datei, f'{gb}G']), timeout=60)
                    if r.returncode:
                        return {'fehler': f'Platte {k + 2}: ' + (r.stderr or r.stdout)[-200:]}
                try:
                    with open(w.p('platten', f'{i}-{name}.qcow2'), 'rb') as f:
                        zu = struct.unpack('>I', f.read(36)[32:36])[0] != 0
                except (OSError, struct.error):
                    zu = False
                if zu and not geheim:
                    return {'fehler': 'Die Platte ist verschlüsselt.', 'passwort': True}
            o = f'file={datei},if=none,id=zusatz{k},format={fmt},discard=unmap,cache={cache}{aio}' + (',encrypt.key-secret=geheim' if zu else '')
            if bus == 'virtio':
                out += ['-drive', o, '-device', f'virtio-blk-pci,drive=zusatz{k}{platz}']
            else:
                out += [*(['-device', 'ich9-ahci,id=zsata'] if not sata else []), '-drive', o, '-device', f'ide-hd,drive=zusatz{k},bus=zsata.{sata}']
                sata += 1
        return out

    def platten(self, d):
        """POST platten {was: suchen}: Platten-Abbilder auf diesem PC, die eine VM als vorhandene oder weitere Platte nehmen kann:
        [{pfad, mb (so gross ist die Platte), belegt (MB auf dem PC), format, wo, lesbar (darf QEMU als dieser Benutzer), vm (wer sie
        schon hat)}]. Sucht in den Speicher-Pools von libvirt und im eigenen Ordner (drei Ebenen tief, ohne versteckte)."""
        w = self.w()
        if d.get('was') != 'suchen':
            return {'fehler': 'Das kennt dieses Hilfsprogramm nicht, starte es neu.'}
        if not w.qemu or WIN:
            return {'platten': [], 'geht': False}
        out, gesehen, wer = [], set(), {}
        for i, k in self.karten().items():
            hw = k.get('hw') if isinstance(k.get('hw'), dict) else {}
            for p in [hw.get('system')] + [q.get('pfad') for q in hw.get('platten') or [] if isinstance(q, dict)]:
                if isinstance(p, str) and p:
                    wer[p] = str(k.get('name') or i)
        if self.lv_da():
            ok, t = virsh('list', '--all', '--uuid')
            for u in t.split() if ok else []:
                x = lv_xml(u)
                for p in lv_kurz(x)['platten'] if x is not None else []:
                    if p['datei']:
                        wer.setdefault(p['datei'], x.findtext('name', '') + ' (Virtual Machine Manager)')
            ok, pools = virsh('pool-list', '--name')
            for pool in pools.split() if ok else []:
                ok, t = virsh('vol-list', pool, '--details', zeit=20)
                for z in t.splitlines() if ok else []:
                    m = re.match(r'\s*(.+?)\s+(/\S.*?)\s+(file|block|netfile|ploop)\s+([\d.]+ \S+)\s+([\d.]+ \S+)\s*$', z)
                    if not m or m[2] in gesehen or not m[2].lower().endswith(PLATTEN_ENDUNG):
                        continue
                    gesehen.add(m[2])
                    out.append({'pfad': m[2], 'mb': zahl_mb(m[4]), 'belegt': zahl_mb(m[5]), 'format': bild_art(m[2]), 'wo': f'libvirt, Speicher-Pool {pool}',
                                'lesbar': os.access(m[2], os.R_OK | os.W_OK), 'vm': wer.get(m[2], '')})
        heim = os.path.expanduser('~')
        for wo, ordner, dateien in os.walk(heim):
            tief = wo[len(heim):].count(os.sep)
            ordner[:] = [] if tief >= 3 else [o for o in ordner if not o.startswith('.') and o not in ('snap', 'node_modules', 'Library', 'AppData')
                                              and os.path.join(wo, o) != w.ordner]
            for f in dateien:
                pf = os.path.join(wo, f)
                if not f.lower().endswith(PLATTEN_ENDUNG) or pf in gesehen:
                    continue
                try:
                    st = os.stat(pf)
                except OSError:
                    continue
                if st.st_size < 32 << 20:     # Disketten und Kleinkram
                    continue
                gesehen.add(pf)
                fmt, mb = bild_art(pf), st.st_size >> 20
                if fmt == 'qcow2':
                    try:
                        with open(pf, 'rb') as k:
                            mb = struct.unpack('>Q', k.read(32)[24:32])[0] >> 20
                    except (OSError, struct.error):
                        pass
                elif fmt != 'raw' and w.img:
                    try:
                        mb = json.loads(lauf([w.img, 'info', '-U', '--output=json', pf], timeout=20).stdout or '{}').get('virtual-size', st.st_size) >> 20
                    except (ValueError, subprocess.TimeoutExpired):
                        pass
                out.append({'pfad': pf, 'mb': mb, 'belegt': st.st_blocks * 512 >> 20, 'format': fmt, 'wo': os.path.dirname(pf).replace(heim, '~', 1),
                            'lesbar': os.access(pf, os.R_OK | os.W_OK), 'vm': wer.get(pf, '')})
            if len(out) > 300:
                break
        return {'platten': out, 'geht': True}

    def zuschauen(self, vm, i=None, sanft=False):
        """Eine fluechtige oder anonyme VM soll nicht unbemerkt weiterlaufen, wenn der Tab zu ist. Sieht ihr keiner mehr
        zu, geht sie gleich aus (die Seite sagt beim Schliessen auch selbst Bescheid, das kommt aber nicht immer an).
        sanft: sie hat etwas zu sichern und faehrt herunter, nach 25 s, so uebersteht sie ein Neuladen. i: ihre Platte ist
        danach geloescht."""
        sek = 25 if sanft else 5
        vm['schirme'], vm['gesehen'], vm['sanft'] = 0, time.time() + 20, sanft

        def waechter():
            while self.lebt(vm):
                if vm['schirme'] > 0:
                    vm['gesehen'] = time.time()
                elif time.time() - vm['gesehen'] > sek:
                    if sanft and not vm.get('geht'):
                        vm['geht'] = True
                        self.qmp(vm, 'system_powerdown')
                        threading.Thread(target=self.spaeter_aus, args=(vm,), daemon=True).start()
                    elif not sanft:
                        self.qmp(vm, 'quit')
                time.sleep(2)
            if i:
                time.sleep(0.5)
                self.loeschen(i)
        threading.Thread(target=waechter, daemon=True).start()

    def umzug(self, i, basis, geheim=None):
        """Eine VM auf den Stand der neuesten Grundplatte bringen. Vorher ein Schnappschuss ihrer Platte: geht
        etwas schief, ist alles wie vorher, und sie startet mit dem alten Stand. geheim: ist sie verschluesselt, ihr Schluessel"""
        w, neu = self.wirt, self.fassung(basis)
        if not os.path.exists(w.p(f'{i}.qcow2')) or self.fassung(basis, i) == neu or not os.path.exists(w.p('basis', f'{basis}-{neu}', 'umzug')):
            return
        platte, k, gut = w.q(f'{i}.qcow2'), w.q('basis', f'{basis}-{neu}'), False
        offen = ['--object', geheim[0], '--image-opts', f'driver=qcow2,file.filename={platte},encrypt.key-secret=geheim'] if geheim else [platte]
        bild = lambda *a: lauf(w.cmd([w.img, 'snapshot', *a, *offen]), timeout=120).returncode == 0
        if not bild('-c', 'vor-umzug'):
            return
        try:
            hw = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx']}.get(w.accel, ['-accel', 'tcg', '-cpu', 'max'])
            r = lauf(w.cmd(self.kaefig(i, [w.qemu, '-name', 'glappa-umzug', '-machine', 'q35', *hw, '-smp', '2', '-m', '1024', '-display', 'none', '-serial', 'stdio',
                            '-monitor', 'none', '-nic', 'none', '-no-reboot', '-drive', f'file={k}/{basis}.qcow2,if=virtio,format=qcow2,readonly=on',
                            *(['-object', geheim[0]] if geheim else []), '-drive', f'file={platte},if=virtio,format=qcow2' + (',encrypt.key-secret=geheim' if geheim else ''),
                            '-kernel', f'{k}/vmlinuz', '-initrd', f'{k}/initramfs',
                            '-append', 'root=/dev/vda ro overlaytmpfs=yes rootfstype=ext4 quiet init=/etc/glappa/umzug'], w.qemu)),
                     stdin=subprocess.DEVNULL, errors='replace', timeout=120 if w.accel != 'tcg' else 400)
            gut = 'UMZUG OK' in r.stdout
        except subprocess.TimeoutExpired:
            pass
        if gut:
            with open(w.p(f'{i}.stand'), 'w') as f:
                f.write(neu)
        else:
            bild('-a', 'vor-umzug')
        bild('-d', 'vor-umzug')

    # ── Was die Einstellungen brauchen ──
    def uefi(self, i=None):
        """UEFI-Firmware (EDK2/OVMF), wie QEMU sie sieht: (Code, Variablen dieser VM) oder None, wenn es keine gibt.
        Ohne i nur, ob es eine gibt. Die Variablen (Bootreihenfolge usw.) bekommt jede VM beim ersten UEFI-Start als eigene Kopie."""
        w = self.wirt
        if '_uefi' not in self.__dict__:
            eigen = self.eigenes()
            paare = [(eigen.rsplit('/', 1)[0] + '/bios/edk2-x86_64-code.fd', eigen.rsplit('/', 1)[0] + '/bios/edk2-i386-vars.fd')] if eigen else []
            paare += [('/usr/share/OVMF/OVMF_CODE_4M.fd', '/usr/share/OVMF/OVMF_VARS_4M.fd'), ('/usr/share/OVMF/OVMF_CODE.fd', '/usr/share/OVMF/OVMF_VARS.fd'),
                      ('/usr/share/edk2/x64/OVMF_CODE.4m.fd', '/usr/share/edk2/x64/OVMF_VARS.4m.fd')]
            if WIN and not w.wsl and w.qemu:
                d = os.path.join(os.path.dirname(w.qemu), 'share')
                paare = [(os.path.join(d, 'edk2-x86_64-code.fd'), os.path.join(d, 'edk2-i386-vars.fd'))]
            pruef = (lambda f: lauf(w.cmd(['test', '-r', f]), timeout=10).returncode == 0) if w.wsl else os.path.exists
            self.__dict__['_uefi'] = next(((c, v) for c, v in paare if pruef(c) and pruef(v)), None)
        paar = self.__dict__['_uefi']
        if not paar or i is None:
            return paar
        return (paar[0], self.efivars(i, paar[1]))

    def efivars(self, i, vorlage):
        """Die UEFI-Variablen dieser VM (Bootreihenfolge, bei Secure Boot die Schluessel): beim ersten Start eine Kopie der Vorlage"""
        w = self.wirt
        if not os.path.exists(w.p(f'{i}.efivars')):
            lauf(w.cmd(['cp', vorlage, w.q(f'{i}.efivars')]), timeout=20) if w.wsl else shutil.copyfile(vorlage, w.p(f'{i}.efivars'))
        return w.q(f'{i}.efivars')

    # ── Windows 10 und 11 (Profil windows): so eingerichtet wie eine gute Windows-VM im Virtual Machine Manager ──
    def treiber(self):
        """Die virtio-Treiber-CD fuer Windows (TREIBER), wie QEMU sie sieht, oder None, solange sie nicht geladen ist"""
        w = self.wirt
        return w.q('treiber', TREIBER[0]) if w and w.qemu and os.path.exists(w.p('treiber', TREIBER[0])) else None

    def amd(self):
        if '_amd' not in self.__dict__:
            self.__dict__['_amd'] = 'AuthenticAMD' in (lauf(self.wirt.cmd(['grep', '-m1', 'vendor_id', '/proc/cpuinfo']), timeout=10).stdout or '') \
                if self.wirt.wsl or not WIN else 'AuthenticAMD' in os.environ.get('PROCESSOR_IDENTIFIER', '')
        return self.__dict__['_amd']

    def cpu_name(self):
        """Wie die CPU dieses PCs heisst (fuer die Tarnung der Analyse-VM: die VM sieht dieselbe)"""
        if '_cpu' not in self.__dict__:
            r = lauf(self.wirt.cmd(['grep', '-m1', 'model name', '/proc/cpuinfo']), timeout=10).stdout if self.wirt.wsl or not WIN else ''
            self.__dict__['_cpu'] = re.sub(r'\s+', ' ', (r or '').partition(':')[2]).strip()[:60]
        return self.__dict__['_cpu']

    def tsc_hz(self, exe):
        """Der Takt des Zeitgebers (TSC) dieses PCs in Hz, wie KVM ihn einer VM gibt: fuer +invtsc mit festem Takt (Analyse-VM).
        0, wenn der PC keine invariante TSC hat oder QEMU sie nicht geben kann. Einmal QEMU gefragt (qom-get tsc-frequency), gemerkt"""
        w = self.wirt
        if getattr(self, '_tsc', (None,))[0] == exe:
            return self._tsc[1]
        hz = 0
        if w.accel == 'kvm':
            fragen = ''.join(json.dumps(x) + '\n' for x in ({'execute': 'qmp_capabilities'},
                                                         {'execute': 'qom-get', 'arguments': {'path': '/machine/unattached/device[0]', 'property': 'tsc-frequency'}},
                                                         {'execute': 'quit'}))
            try:
                r = lauf(w.cmd(['timeout', '20', exe, '-machine', 'q35', '-accel', 'kvm', '-cpu', 'host,+invtsc', '-nodefaults', '-display', 'none', '-S', '-qmp', 'stdio']),
                         input=fragen, timeout=30)
                m = re.search(r'"return": (\d{9,})', r.stdout or '')
                hz = int(m[1]) if r.returncode == 0 and m else 0
            except (subprocess.TimeoutExpired, OSError, ValueError):
                hz = 0
        self._tsc = (exe, hz)
        return hz

    def win_faehig(self):
        """Was dieser PC fuer Windows-VMs hat, einmal ausprobiert und gemerkt: {qemu: das QEMU dafuer, tpm: TPM 2.0 geht (swtpm und
        ein QEMU, das es anschliesst), sicher: (UEFI-Code, Vorlage der Variablen, mit Microsofts Schluesseln) fuer Secure Boot oder None,
        hpet: kennt -machine hpet=off}. Unser QEMU zeigt das Bild schneller, kann aber (noch) kein TPM: dann nimmt Windows das des
        Systems. Secure Boot braucht SMM, das gibt es nur mit KVM (Linux, WSL), nicht mit WHPX."""
        w, eigen = self.wirt, self.eigenes()
        merk = (w.qemu, eigen)
        if self.__dict__.get('_win', (None,))[0] == merk:
            return self._win[1]
        kann_tpm = lambda exe: 'tpmdev' in (lauf(w.cmd([exe, '-device', 'tpm-crb,help']), timeout=20).stdout or '')
        swtpm = (w.wsl or not WIN) and lauf(w.cmd(['sh', '-c', 'command -v swtpm']), timeout=10).returncode == 0
        if swtpm and eigen and kann_tpm(eigen):
            exe, tpm = eigen, True
        elif swtpm and kann_tpm(w.qemu):
            exe, tpm = w.qemu, True
        else:
            exe, tpm = eigen or w.qemu, False
        hilfe = lauf(w.cmd([exe, '-machine', 'q35,help']), timeout=20).stdout or ''
        sicher = None
        if w.accel == 'kvm' and 'smm=' in hilfe:
            paare = [('/usr/share/OVMF/OVMF_CODE_4M.ms.fd', '/usr/share/OVMF/OVMF_VARS_4M.ms.fd', True),            # Debian, Ubuntu, Mint
                     ('/usr/share/OVMF/OVMF_CODE_4M.secboot.fd', '/usr/share/OVMF/OVMF_VARS_4M.ms.fd', True),
                     ('/usr/share/OVMF/OVMF_CODE.ms.fd', '/usr/share/OVMF/OVMF_VARS.ms.fd', True),                  # aeltere
                     ('/usr/share/OVMF/OVMF_CODE.secboot.fd', '/usr/share/OVMF/OVMF_VARS.ms.fd', True),
                     ('/usr/share/edk2/ovmf/OVMF_CODE.secboot.fd', '/usr/share/edk2/ovmf/OVMF_VARS.secboot.fd', True),   # Fedora
                     ('/usr/share/edk2/x64/OVMF_CODE.secboot.4m.fd', '/usr/share/edk2/x64/OVMF_VARS.4m.fd', False)]       # Arch: ohne Schluessel
            if eigen:                            # unser QEMU bringt EDK2 mit, ohne Microsofts Schluessel (Secure Boot ist dann nur moeglich)
                b = eigen.rsplit('/', 1)[0] + '/bios/'
                paare.append((b + 'edk2-x86_64-secure-code.fd', b + 'edk2-i386-vars.fd', False))
            pruef = (lambda f: lauf(w.cmd(['test', '-r', f]), timeout=10).returncode == 0) if w.wsl else os.path.exists
            sicher = next(((c, v, ms) for c, v, ms in paare if pruef(c) and pruef(v)), None)
        out = {'qemu': exe, 'tpm': tpm, 'swtpm': bool(swtpm), 'sicher': sicher, 'hpet': 'hpet=' in hilfe, 'oem': 'x-oem-id=' in hilfe}
        self.__dict__['_win'] = (merk, out)
        return out

    def windows(self):
        """Fuer die Seite: was eine Windows-VM hier bekommt, ohne Pfade"""
        f = self.win_faehig()
        return {'tpm': f['tpm'], 'swtpm': f['swtpm'], 'sicher': bool(f['sicher']), 'schluessel': bool(f['sicher'] and f['sicher'][2]),
                'treiber': bool(self.treiber()), 'schnell': f['qemu'] == self.eigenes()}

    def tpm(self, i):
        """Der TPM-2.0-Chip der VM: ein swtpm nur fuer sie, sein Inhalt (Schluessel von BitLocker, Windows Hello ...) liegt in ID.tpm/.
        Er endet mit QEMU (--terminate). Gestartet wie der Zaehler neben QEMU, in WSL waere er sonst gleich wieder weg.
        Liefert QEMUs Argumente, [] wenn er nicht startet (dann ohne TPM)."""
        w = self.wirt
        ordner, sock = w.q(f'{i}.tpm'), w.q(f'.{i}.tpm.sock')
        r = lauf(w.cmd(['sh', '-c', 'pkill -f "^swtpm socket --tpm2 --tpmstate dir=$1 "; rm -f "$2"; mkdir -p "$1" && chmod 700 "$1" && '
                        '(setsid swtpm socket --tpm2 --tpmstate dir="$1" --ctrl type=unixio,path="$2" --terminate --log file="$1/log",level=1 '
                        '>/dev/null 2>&1 </dev/null &); for n in $(seq 50); do [ -S "$2" ] && exit 0; sleep 0.1; done; exit 1', 'sh', ordner, sock]), timeout=20)
        if r.returncode:
            return []
        return ['-chardev', f'socket,id=tpm,path={sock}', '-tpmdev', 'emulator,id=tpm0,chardev=tpm', '-device', 'tpm-crb,tpmdev=tpm0']

    def antwort_cd(self, i, pruefen, konto=None):
        """Die Antwort-CD fuer das Windows-Setup (ANTWORT): wo die Treiber liegen, und welche Pruefungen von Windows 11 es auslassen
        soll (pruefen: Namen unter HKLM\\SYSTEM\\Setup\\LabConfig). Die Treiber-CD bekommt im Setup irgendeinen Buchstaben, darum
        stehen alle in Frage kommenden da, das Setup nimmt, was es findet. Liefert den Pfad fuer QEMU."""
        w = self.wirt
        pfade = [f'{lw}:\\{o}' for lw in 'CDEFGHIJK' for o in ('amd64\\w11', 'amd64\\w10', 'NetKVM\\w11\\amd64', 'NetKVM\\w10\\amd64')]
        eintraege = ''.join(f'\n        <PathAndCredentials wcm:action="add" wcm:keyValue="{n}"><Path>{p}</Path></PathAndCredentials>' for n, p in enumerate(pfade, 1))
        befehle = ''.join(f'\n        <RunSynchronousCommand wcm:action="add"><Order>{n}</Order><Path>reg add HKLM\\SYSTEM\\Setup\\LabConfig /v {k} /t REG_DWORD /d 1 /f</Path>'
                          '</RunSynchronousCommand>' for n, k in enumerate(pruefen, 1))
        xml, skript, cd = w.p(f'.{i}.antwort.xml'), w.p(f'.{i}.treiber.cmd'), w.p(f'.{i}.antwort.iso')
        rechner, oobe = '', ''
        k = konto or {}
        name = str(k.get('name', '')).strip()
        if name and re.fullmatch(r'[^"/\\\[\]:;|=,+*?<>@%]{1,20}', name) and name.strip('. '):    # ein lokales Konto, ohne Microsoft-Konto
            pw = str(k.get('passwort', ''))[:127]
            kodiert = lambda feld: base64.b64encode((pw + feld).encode('utf-16-le')).decode()   # so verlangt es Windows (wie der System Image Manager)
            oobe = KONTO.format(name=xml_text(name), passwort=kodiert('Password'),
                                anmelden=ANMELDEN.format(name=xml_text(name), passwort=kodiert('Password')) if k.get('anmelden') else '')
        r = str(k.get('rechner', '')).strip()
        if re.fullmatch(r'[A-Za-z0-9-]{1,15}', r) and not r.isdigit():
            rechner = RECHNER.format(rechner=r)
        with open(xml, 'w', encoding='utf-8') as f:
            f.write(ANTWORT.format(pfade=eintraege, pruefung=PRUEFUNG.format(befehle=befehle) if pruefen else '', rechner=rechner, oobe=oobe))
        with open(skript, 'w', encoding='ascii', newline='') as f:
            f.write(TREIBER_SKRIPT)
        try:
            cd_abbild(cd, [('autounattend.xml', xml), ('glappa-treiber.cmd', skript)])
            os.chmod(cd, 0o600)                  # darin steht das Passwort des Kontos (kodiert, nicht verschluesselt)
        finally:
            os.remove(xml)
            os.remove(skript)
        return w.q(f'.{i}.antwort.iso')

    def anstossen(self, vm):
        """Die Windows-CD fragt beim Start "Press any key to boot from CD or DVD" und wartet nur ein paar Sekunden, das verpasst man
        im Browser leicht, und dann steht da eine leere Firmware. Darum drueckt das Hilfsprogramm in den ersten Sekunden selbst eine
        Taste, nur solange die Platte leer ist (danach soll sie ja vom installierten System starten). F12 tut sonst nirgends etwas."""
        def los():
            for _ in range(30):
                time.sleep(0.5)
                if vm.get('geht') or self.qmp(vm, ('send-key', {'keys': [{'type': 'qcode', 'data': 'f12'}]})) is None and time.time() - vm['seit'] > 10:
                    return
        threading.Thread(target=los, daemon=True).start()

    def smb(self):
        """Kann QEMU einen gemeinsamen Ordner per SMB anbieten? Dafuer braucht es smbd (Samba) neben QEMU"""
        w = self.wirt
        if '_smbd' not in self.__dict__:
            self.__dict__['_smbd'] = (w.wsl or not WIN) and lauf(w.cmd(['sh', '-c', 'command -v smbd || test -x /usr/sbin/smbd']), timeout=10).returncode == 0
        return self.__dict__['_smbd']

    def smb_freigabe(self, i):
        """Der gemeinsame Ordner: ein Samba nur fuer diese VM, das QEMU fuer jede Verbindung der VM zu 10.0.2.4:445 startet
        (guestfwd). So macht es QEMU mit smb= selbst, nur kann das nicht jedes QEMU (unseres ist ohne gebaut). Liefert den Zusatz
        fuer -nic oder ''."""
        w = self.wirt
        if not self.smb():
            return ''
        hier = w.q('geteilt', f'.{i}.smb')
        os.makedirs(w.p('geteilt', i), exist_ok=True)
        os.makedirs(w.p('geteilt', f'.{i}.smb', 'ncalrpc'), exist_ok=True)
        user = getattr(w, 'user', '') or os.environ.get('USER', '')
        conf = '\n'.join(['[global]', f'private dir={hier}', 'interfaces=127.0.0.1', 'bind interfaces only=yes', f'pid directory={hier}',
                          f'lock directory={hier}', f'state directory={hier}', f'cache directory={hier}', f'ncalrpc dir={hier}/ncalrpc',
                          f'log file={hier}/log.smbd', f'smb passwd file={hier}/smbpasswd', 'security = user', 'map to guest = Bad User',
                          'load printers = no', 'printing = bsd', 'disable spoolss = yes', 'usershare max shares = 0', 'server min protocol = SMB2',
                          '[qemu]', f'path={w.q("geteilt", i)}', 'read only=no', 'guest ok=yes', *([f'force user={user}'] if re.fullmatch(r'[\w.-]+', user) else [])]) + '\n'
        with open(w.p('geteilt', f'.{i}.smb', 'smb.conf'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(conf)
        smbd = '/usr/sbin/smbd' if lauf(w.cmd(['test', '-x', '/usr/sbin/smbd']), timeout=10).returncode == 0 else 'smbd'
        return f',guestfwd=tcp:10.0.2.4:445-cmd:{smbd} -l {hier} -s {hier}/smb.conf'

    def grafikkarten(self, neu=False):
        """Alle Grafikkarten dieses Rechners und ob eine VM eine ganz bekommen kann (VFIO). Geht nur, wo Linux selbst auf dem
        Rechner laeuft: in WSL gibt es keine IOMMU-Gruppen. {karten: [{adresse, name, treiber, gruppe, mitglieder, status, grund}],
        iommu, memlock (KB, -1: unbegrenzt)}. status: bereit (an vfio-pci, QEMU darf sie oeffnen), frei (das System benutzt sie
        nicht, einmal freigeben mit tools/vfio-einrichten.sh), belegt (zeigt das Bild dieses Rechners), gesperrt (keine IOMMU)."""
        w = self.wirt
        leer = {'karten': [], 'iommu': False, 'memlock': 0}
        if not w or not w.qemu or WIN and not w.wsl:
            return leer
        if not neu and time.time() - self.__dict__.get('_karten', (0, None))[0] < 30:     # aendert sich nur, wenn root etwas umbindet
            return self.__dict__['_karten'][1]
        skript = f'S="{SYS}"; D="{DEV}"; ' + KARTEN_SKRIPT
        r = lauf(w.cmd(['sh', '-c', skript]), timeout=15)
        out, iommu, memlock = [], False, 0
        for z in (r.stdout or '').splitlines():
            if z.startswith('I '):
                _, n, lim = (z + ' 0').split(' ')[:3]
                iommu, memlock = n.isdigit() and int(n) > 0, -1 if lim == 'unlimited' else int(lim) if lim.isdigit() else 0
            elif z.startswith('K ') and z.count('|') >= 8:
                a, ven, drv, g, m, boot, an, zug, name = z[2:].split('|', 8)
                if not re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-7]', a):
                    continue
                teile = [dict(zip(('adresse', 'klasse', 'treiber'), x.split(';', 2))) for x in m.split(',') if x.count(';') == 2]
                teile = [x for x in teile if not x['klasse'].startswith('0x0604')]          # Bruecken bleiben beim System
                fremd = [x['adresse'] for x in teile if x['adresse'].rsplit('.', 1)[0] != a.rsplit('.', 1)[0]]
                name = name.strip() or {'0x10de': 'NVIDIA-Grafikkarte', '0x1002': 'AMD-Grafikkarte', '0x8086': 'Intel-Grafik'}.get(ven, 'Grafikkarte')
                if not iommu:
                    status, grund = 'gesperrt', 'IOMMU ist aus'
                elif teile and all(x['treiber'] == 'vfio-pci' for x in teile) and zug == '1':
                    status, grund = 'bereit', 'freigegeben, eine VM kann sie bekommen'
                elif boot == '1' or an == '1':
                    status, grund = 'belegt', 'zeigt gerade das Bild dieses Rechners' if boot == '1' else 'an ihr hängt ein eingeschalteter Bildschirm dieses Rechners'
                else:
                    status, grund = 'frei', ('an vfio-pci, aber QEMU darf sie noch nicht öffnen' if drv == 'vfio-pci' else
                                             'dieser Rechner benutzt sie nicht' if drv == '-' else f'nur der Treiber {drv} hält sie, kein Bildschirm hängt dran')
                if fremd:
                    grund += '. Sie teilt sich die IOMMU-Gruppe mit ' + ', '.join(fremd) + ', das geht mit an die VM'
                out.append({'adresse': a, 'name': name, 'treiber': drv, 'gruppe': g, 'mitglieder': teile, 'status': status, 'grund': grund, 'art': 'Grafik'})
        ergebnis = {'karten': out, 'iommu': iommu, 'memlock': memlock}
        self.__dict__['_karten'] = (time.time(), ergebnis)
        return ergebnis

    def durchreichbar(self):
        """Die Karten, die eine VM jetzt gleich bekommen kann"""
        return [k for k in self.grafikkarten()['karten'] if k['status'] == 'bereit']

    def kernplan(self, cpus):
        """Welche Kerne des PCs bekommt eine VM mit cpus Kernen beim automatischen Pinning? Ganze Kerne (mit Hyperthreading beide
        Threads, dann sieht die VM sie auch als Paare), die schnellsten zuerst (P-Kerne vor E-Kernen), der Kern mit CPU 0 zuletzt:
        dort arbeitet das System. Liefert (Liste: Kern des PCs je Kern der VM, Threads je Kern)."""
        w = self.wirt

        def liste(t):
            out = []
            for x in t.split(','):
                a, _, b = x.partition('-')
                if a.isdigit():
                    out += list(range(int(a), int(b or a) + 1))
            return out
        kerne, takt = {}, {}
        if WIN and not w.wsl:                    # Windows selbst: es sagt, welche Threads ein Kern sind und wie schnell er ist
            for cpus_, klasse in win_kerne():
                kerne[tuple(cpus_)] = True
                takt.update({c: klasse for c in cpus_})
        else:
            r = lauf(w.cmd(['sh', '-c', f'S="{SYS}"; ' + TOPO_SKRIPT]), timeout=10)
            for z in (r.stdout or '').splitlines():
                n, sib, f = (z.split(' ') + ['0', '0'])[:3]
                if n.isdigit():
                    kerne[tuple(sorted(liste(sib)) or [int(n)])] = True
                    takt[int(n)] = int(f) if f.isdigit() else 0
        kerne = sorted(kerne, key=lambda k: (0 in k, -max(takt.get(c, 0) for c in k), -k[0]))
        if not kerne:
            return list(range(max(0, w.kerne - cpus), w.kerne)), 1
        # Paare auch dann, wenn nicht jeder Kern Hyperthreading hat: bei Intel ab der 12. Generation haben es nur die P-Kerne, und die
        # sind die schnellen. 16 Kerne auf einem Intel mit 8 P- und 12 E-Kernen sind so die 8 P-Kerne mit beiden Threads, wie man es von Hand pinnen wuerde.
        paare = [k for k in kerne if len(k) == 2]
        if cpus % 2 == 0 and cpus // 2 <= len(paare):
            return [c for k in paare[:cpus // 2] for c in k], 2
        alle = [c for k in kerne for c in k]     # sonst ganze Kerne nacheinander, die schnellen zuerst: so stoeren sich VM und PC am wenigsten
        return [alle[k % len(alle)] for k in range(cpus)], 1

    def pinnen(self, vm, i, kerne):
        """CPU-Pinning: den k-ten Kern der VM (ein Thread von QEMU) fest an kerne[k] des PCs. Alles andere von QEMU (Platte, Netz,
        Bild) bekommt die uebrigen Kerne und kommt denen der VM nicht in die Quere. Unter WSL sind es die Kerne der WSL-VM."""
        w = self.wirt
        if not kerne:
            return
        for _ in range(40):
            r = self.qmp(vm, 'query-cpus-fast')
            if r:
                break
            time.sleep(0.5)
        rest = [k for k in range(w.kerne) if k not in kerne]
        if WIN and not w.wsl:                    # QEMU unter Windows (WHPX): dasselbe mit Windows' eigenen Mitteln
            vm['pins'] = win_pinnen(vm['proc'].pid, [(c['cpu-index'], c['thread-id']) for c in r or []], kerne, rest) if vm.get('proc') else []
            return
        # QEMU selbst, nicht sein Kaefig (bwrap traegt dieselben Argumente) und nicht pgrep
        pid = lauf(w.cmd(['pgrep', '-f', f'^[^ ]*(qemu-system-x86_64|ld-linux-x86-64.so.2) .*-name glappa-{i} ']), timeout=10).stdout.split()
        if rest and pid:
            lauf(w.cmd(['taskset', '-a', '-pc', ','.join(map(str, rest)), pid[0]]), timeout=10)
        # Im Kaefig hat QEMU eigene Prozessnummern: query-cpus-fast nennt die von drinnen, taskset braucht die von hier aussen
        aussen = {}
        for z in lauf(w.cmd(['sh', '-c', 'grep -h "^NSpid" /proc/$1/task/*/status', 'sh', pid[0]]), timeout=10).stdout.splitlines() if pid else []:
            t = z.split()[1:]
            if len(t) > 1 and t[0].isdigit() and t[-1].isdigit():
                aussen[int(t[-1])] = int(t[0])
        fest = []
        for k, c in enumerate(r or []):
            ziel = kerne[k % len(kerne)]
            if lauf(w.cmd(['taskset', '-pc', str(ziel), str(aussen.get(c['thread-id'], c['thread-id']))]), timeout=10).returncode == 0:
                fest.append([c['cpu-index'], ziel])
        vm['pins'] = fest

    @staticmethod
    def kernliste(pin, anzahl):
        """'2-5,8' -> [2, 3, 4, 5, 8], nur Kerne, die es gibt"""
        out = []
        for t in str(pin).split(','):
            m = re.fullmatch(r'\s*(\d+)\s*(?:-\s*(\d+))?\s*', t)
            if m:
                out += [k for k in range(int(m[1]), int(m[2] or m[1]) + 1) if k < anzahl]
        return out

    # ── Werkzeuge: Einfrieren, Schnappschuesse, Klonen ... (Menue der VM auf der Seite) ──
    def bilder(self, i):
        """Die Schnappschuesse in ihrer Platte, gelesen aus dem qcow2 selbst: geht auch, waehrend sie laeuft, und ohne ihr Passwort
        (verschluesselt sind nur die Daten). [{name, zeit (s seit 1970), ram (Bytes Arbeitsspeicher, 0: nur die Platte), uhr (s gelaufen)}]"""
        out = []
        try:
            with open(self.wirt.p(f'{i}.qcow2'), 'rb') as f:
                kopf = f.read(72)
                if kopf[:4] != b'QFI\xfb':
                    return out
                n, wo = struct.unpack('>IQ', kopf[60:72])
                f.seek(wo)
                for _ in range(min(n, 500)):
                    _, _, lid, lname, sek, _, uhr, ram, lextra = struct.unpack('>QIHHIIQII', f.read(40))
                    extra = f.read(lextra)
                    if lextra >= 8:
                        ram = struct.unpack('>Q', extra[:8])[0] or ram
                    f.read(lid)
                    name = f.read(lname).decode('utf-8', 'replace')
                    f.read(-(40 + lextra + lid + lname) % 8)
                    if name != 'vor-umzug':
                        out.append({'name': name, 'zeit': sek, 'ram': ram, 'uhr': uhr // 10 ** 9})
        except (OSError, struct.error):
            pass
        return out

    def verschluesselt(self, i):
        try:
            with open(self.wirt.p(f'{i}.qcow2'), 'rb') as f:
                kopf = f.read(36)
                return kopf[:4] == b'QFI\xfb' and struct.unpack('>I', kopf[32:36])[0] != 0   # eine vorhandene Platte kann auch roh sein
        except (OSError, struct.error):
            return False

    def img(self, i, d, *args):
        """qemu-img auf ihrer Platte (sie ist aus). Verschluesselt braucht es ihr Passwort (d['geheim']).
        Liefert None (ging) oder eine Antwort fuer die Seite"""
        w, pw = self.wirt, d.get('geheim') if isinstance(d.get('geheim'), str) and 0 < len(d['geheim']) <= 512 else None
        if self.verschluesselt(i) and not pw:
            return {'fehler': 'Dafür braucht es das Passwort der Platte.', 'passwort': True}
        try:
            offen = ['--object', 'secret,id=geheim,file=' + self.datei(i, 'geheim', pw), '--image-opts',
                     f'driver=qcow2,file.filename={w.q(f"{i}.qcow2")},encrypt.key-secret=geheim'] if pw and self.verschluesselt(i) else [w.q(f'{i}.qcow2')]
            r = lauf(w.cmd([w.img, *args[:-1], *offen, *args[-1:]] if args and args[0] == 'resize' else [w.img, *args, *offen]), timeout=600)
        finally:
            try:
                os.remove(w.p(f'.{i}.geheim'))
            except OSError:
                pass
        if r.returncode == 0:
            return None
        grund = (r.stderr or r.stdout or '').strip()[-300:]
        if re.search(r'keyslot|password|key-secret', grund, re.I):
            return {'fehler': 'Das Passwort der Platte stimmt nicht.', 'passwort': True}
        if re.search(r'lock', grund, re.I):
            return {'fehler': 'Die Platte ist noch in Benutzung. Läuft die VM noch?'}
        return {'fehler': grund or 'qemu-img ging nicht'}

    def platte_von(self, vm, i):
        """Wie QEMU ihre Platte nennt (fuer Befehle, die nur eine Platte betreffen)"""
        for b in self.qmp(vm, 'query-block') or []:
            # verschluesselt steht dort json:{"encrypt.key-secret": ..., "file": {..., "filename": "/pfad/ID.qcow2"}}
            if re.search(rf'/{i}\.qcow2("|$)', (b.get('inserted') or {}).get('file', '')) and not b['inserted'].get('ro'):
                return b.get('device') or b['inserted'].get('node-name')
        return None

    def werkzeug(self, d):
        i, was = str(d.get('id', '')), d.get('was')
        if not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': 'Falsche Kennung'}
        self.w()
        vm = self.vms.get(i)
        an = bool(vm) and self.lebt(vm)
        if self.lv_von(i):                   # aus dem Virtual Machine Manager: Schnappschuesse, Klonen, Groesse macht der
            if was == 'bilder':
                return {'bilder': [], 'an': an, 'verschluesselt': False, 'libvirt': True}
            if was in ('aufnehmen', 'zurueck', 'loeschen', 'klonen', 'groesse', 'ordner'):
                return {'fehler': 'Das macht bei dieser VM der Virtual Machine Manager.'}
        if was == 'bilder':
            return {'bilder': sorted(self.bilder(i), key=lambda b: b['zeit']), 'an': an, 'verschluesselt': self.verschluesselt(i)}
        if was in ('aufnehmen', 'zurueck', 'loeschen'):
            return self.schnappschuss(i, vm if an else None, was, d)
        if was == 'klonen':
            return self.klonen(i, an, d)
        if was == 'groesse':
            return self.groesse(i, an, d)
        if was == 'ordner':                  # den gemeinsamen Ordner auf dem PC zeigen
            os.makedirs(self.wirt.p('geteilt', i), exist_ok=True)
            pfad = self.wirt.p('geteilt', i)
            if WIN:
                os.startfile(pfad)
            else:
                subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', pfad], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return {'ok': pfad}
        if not an:
            return {'fehler': 'Die VM ist aus.'}
        if vm.get('privat') and was not in ('frieren', 'tauen'):
            return {'fehler': 'Das geht bei der anonymen VM nicht.'}
        if was in ('frieren', 'tauen'):      # anhalten: sie rechnet nichts mehr, alles bleibt genau so im Arbeitsspeicher
            if self.qmp(vm, 'stop' if was == 'frieren' else 'cont') is None:
                return {'fehler': 'QEMU antwortet nicht.'}
            vm['status'] = 'paused' if was == 'frieren' else 'running'
            return {'ok': was}
        if was == 'reset':                   # wie der Reset-Knopf am PC: sofort neu, ohne Herunterfahren
            if self.qmp(vm, 'system_reset', 'cont') is None:
                return {'fehler': 'QEMU antwortet nicht.'}
            vm['status'] = 'running'
            return {'ok': 'reset'}
        if was == 'cad':
            k = [{'type': 'qcode', 'data': x} for x in ('ctrl', 'alt', 'delete')]
            return {'ok': 'cad'} if self.qmp(vm, ('send-key', {'keys': k})) is not None else {'fehler': 'QEMU antwortet nicht.'}
        return {'fehler': 'Das kennt dieses Hilfsprogramm nicht, starte es neu.'}

    def schnappschuss(self, i, vm, was, d):
        """Aufnehmen, zurueckspringen, loeschen. Laeuft sie, kommt ihr Arbeitsspeicher mit (savevm): danach laeuft alles einfach
        weiter. Mit 3D-Grafik (virgl) geht das in QEMU nicht, dann nur die Platte, so als waere der Strom ausgefallen.
        Auch mit verschluesselter Platte nur sie: an savevm stirbt QEMU 11.1 dort (qcow2_co_encdec, Assertion auf volle Sektoren),
        und die VM waere mitten im Betrieb weg."""
        w, name = self.wirt, str(d.get('name', '')).strip()
        if not re.fullmatch(r'[\w .,:+()-]{1,40}', name) or name == 'vor-umzug':
            return {'fehler': 'Der Name geht so nicht: bis 40 Zeichen, Buchstaben, Ziffern, Leerzeichen und . , : + ( ) -'}
        if not os.path.exists(w.p(f'{i}.qcow2')) or os.path.exists(w.p(f'{i}.fluechtig')):
            return {'fehler': 'Diese VM hat keine Platte, die bleibt.'}
        if vm and vm.get('privat'):
            return {'fehler': 'Das geht bei der anonymen VM nicht.'}
        da = {b['name']: b for b in self.bilder(i)}
        if was == 'aufnehmen' and name in da:
            return {'fehler': 'Diesen Namen gibt es schon.'}
        if was != 'aufnehmen' and name not in da:
            return {'fehler': 'Diesen Schnappschuss gibt es nicht mehr.'}
        hmp = lambda befehl: self.qmp(vm, ('human-monitor-command', {'command-line': f'{befehl} "{name}"'}), zeit=900)
        if was == 'zurueck' and os.path.exists(w.p(f'{i}.stand')) and da[name]['zeit'] < os.path.getmtime(w.p(f'{i}.stand')):
            os.remove(w.p(f'{i}.stand'))    # vor dem letzten Aktualisieren aufgenommen: beim naechsten Start wird sie wieder aktualisiert
        if not vm:                           # aus: qemu-img
            if was == 'zurueck' and da[name]['ram']:
                return {'ok': 'starten', 'laden': name}   # die Seite startet sie damit (-loadvm), sie macht genau dort weiter
            r = self.img(i, d, 'snapshot', {'aufnehmen': '-c', 'zurueck': '-a', 'loeschen': '-d'}[was], name)
            return r or {'ok': was, 'ram': False}
        vm['arbeit'] = True
        self.usbmaus_ab(vm)                  # sonst passte der Schnappschuss spaeter nur zu einer VM, in der sie steckt
        try:
            if was == 'aufnehmen':
                zu = self.verschluesselt(i)
                r = '' if zu else hmp('savevm')
                if r == '' and not zu:
                    return {'ok': was, 'ram': True}
                gerät = self.platte_von(vm, i)
                if gerät and self.qmp(vm, ('blockdev-snapshot-internal-sync', {'device': gerät, 'name': name})) is not None:
                    return {'ok': was, 'ram': False, 'grund': (r or '').replace('Error: ', '').strip()}
                return {'fehler': (r or 'QEMU antwortet nicht.').replace('Error: ', '').strip()}
            if was == 'loeschen':
                r = hmp('delvm')
                return {'ok': was} if r == '' else {'fehler': (r or 'QEMU antwortet nicht.').replace('Error: ', '').strip()}
            if da[name]['ram']:              # zurueck, mit Arbeitsspeicher: im Laufen
                r = hmp('loadvm')
                self.qmp(vm, 'cont')
                vm['status'] = 'running'
                return {'ok': was} if r == '' else {'fehler': 'Der Schnappschuss passt nicht zu ihren jetzigen Einstellungen: ' + (r or '').replace('Error: ', '').strip()}
        finally:
            vm['arbeit'] = False
        # zurueck, nur die Platte: dafuer muss sie aus sein. Erst pruefen, ob es geht, dann ausschalten
        if self.verschluesselt(i) and not d.get('geheim'):
            return {'fehler': 'Dafür braucht es das Passwort der Platte.', 'passwort': True}
        vm['geht'] = True
        self.qmp(vm, 'quit')
        for _ in range(120):
            if not self.lebt(vm):
                break
            time.sleep(0.25)
        self.vms.pop(i, None)
        r = self.img(i, d, 'snapshot', '-a', name)
        return r or {'ok': was, 'neustart': True}

    def klonen(self, i, an, d):
        """Eine unabhaengige Kopie, mit allem darin. Nur wenn sie aus ist, sonst waere die Kopie mittendrin"""
        w = self.wirt
        if an:
            return {'fehler': 'Schalte sie zum Klonen erst aus.'}
        if not os.path.exists(w.p(f'{i}.qcow2')) or os.path.exists(w.p(f'{i}.fluechtig')):
            return {'fehler': 'Davon gibt es nichts zu klonen.'}
        n, neu = int(time.time() * 1000), ''
        while n:
            n, r = divmod(n, 36)
            neu = '0123456789abcdefghijklmnopqrstuvwxyz'[r] + neu
        if w.wsl or not WIN:
            r = lauf(w.cmd(['cp', '--sparse=always', w.q(f'{i}.qcow2'), w.q(f'{neu}.teil')]), timeout=3600)
            if r.returncode:
                lauf(w.cmd(['rm', '-f', w.q(f'{neu}.teil')]), timeout=30)
                return {'fehler': 'Kopieren ging nicht: ' + (r.stderr or '')[-200:]}
        else:
            shutil.copyfile(w.p(f'{i}.qcow2'), w.p(f'{neu}.teil'))
        for f in ('basis', 'stand', 'efivars'):
            if os.path.exists(w.p(f'{i}.{f}')):
                shutil.copyfile(w.p(f'{i}.{f}'), w.p(f'{neu}.{f}'))
        for f in os.listdir(w.p('platten')) if os.path.isdir(w.p('platten')) else []:   # ihre weiteren Platten (vorhandene teilt die Kopie)
            if f.startswith(f'{i}-') and f.endswith('.qcow2'):
                if w.wsl or not WIN:
                    lauf(w.cmd(['cp', '--sparse=always', w.q('platten', f), w.q('platten', neu + f[len(i):])]), timeout=3600)
                else:
                    shutil.copyfile(w.p('platten', f), w.p('platten', neu + f[len(i):]))
        if os.path.isdir(w.p(f'{i}.tpm')):      # ihr TPM-Chip kommt mit: sonst fragt BitLocker in der Kopie nach dem Wiederherstellungsschluessel
            if w.wsl:
                lauf(w.cmd(['cp', '-a', w.q(f'{i}.tpm'), w.q(f'{neu}.tpm')]), timeout=60)
            else:
                shutil.copytree(w.p(f'{i}.tpm'), w.p(f'{neu}.tpm'), ignore=shutil.ignore_patterns('log'))
        try:
            with open(w.p(f'{i}.karte'), encoding='utf-8') as f:
                karte = json.load(f)
        except (OSError, ValueError):
            karte = {'os': self.basis_art(i)} if os.path.exists(w.p(f'{i}.basis')) else {}
        karte['name'] = (str(d.get('name') or '').strip() or (str(karte.get('name') or 'VM') + ' (Kopie)'))[:30]
        if isinstance(karte.get('hw'), dict):
            karte['hw'].pop('mac', None)     # die Kopie bekommt eine eigene Netzwerkadresse
        with open(w.p(f'{neu}.karte'), 'w', encoding='utf-8') as f:
            json.dump(karte, f, ensure_ascii=False)
        os.replace(w.p(f'{neu}.teil'), w.p(f'{neu}.qcow2'))      # zuletzt: erst dann sieht die Seite sie
        return {'ok': neu}

    def groesse(self, i, an, d):
        """Die Platte vergroessern (verkleinern geht nicht, das wuerde Daten abschneiden). Die Partition darin waechst nicht
        von selbst mit: Linux macht das mit growpart oder GParted, Windows in der Datentraegerverwaltung."""
        if an:
            return {'fehler': 'Schalte sie dafür erst aus.'}
        try:
            gb = int(d.get('gb'))
        except (TypeError, ValueError):
            return {'fehler': 'Wie groß?'}
        if not 8 <= gb <= 2048:
            return {'fehler': 'Zwischen 8 und 2048 GB.'}
        r = self.img(i, d, 'resize', f'{gb}G')
        if r:
            return r
        try:
            with open(self.wirt.p(f'{i}.karte'), encoding='utf-8') as f:
                karte = json.load(f)
            karte['disk'] = gb * 1024
            with open(self.wirt.p(f'{i}.karte'), 'w', encoding='utf-8') as f:
                json.dump(karte, f, ensure_ascii=False)
        except (OSError, ValueError):
            pass
        return {'ok': gb}

    def vncfoto(self, vm, zeit=8):
        """Ein Bild der VM so, wie es der Browser bekommt (VNC, roh), als PNG. None: geht nicht"""
        ende = time.time() + zeit
        try:
            with self.anschluss(vm, 5900 + vm['n'], 3) as s:
                def rein(n):
                    b = bytearray()
                    while len(b) < n:
                        s.settimeout(max(0.05, ende - time.time()))
                        x = s.recv(min(n - len(b), 1 << 20))
                        if not x or time.time() > ende:
                            raise ConnectionError
                        b += x
                    return bytes(b)
                rein(12)
                s.sendall(b'RFB 003.008\n')
                if 1 not in rein(rein(1)[0]):            # verlangt ein Passwort
                    return None
                s.sendall(b'\1')
                rein(4)
                s.sendall(b'\1')                         # gemeinsam: wer schon zusieht, bleibt
                kopf = rein(24)
                b, h = struct.unpack('>HH', kopf[:4])
                rein(struct.unpack('>I', kopf[20:])[0])
                if not 0 < b * h <= 7680 * 4320:
                    return None
                s.sendall(struct.pack('>Bxxx', 0) + struct.pack('>BBBBHHHBBBxxx', 32, 24, 1, 1, 255, 255, 255, 16, 8, 0) + struct.pack('>BxHi', 2, 1, 0)
                          + struct.pack('>BBHHHH', 3, 0, 0, 0, b, h))
                bild, da = bytearray(b * h * 4), 0
                while da < b * h:
                    art = rein(1)[0]
                    if art == 2:                         # Klingel
                        continue
                    if art == 3:                         # Zwischenablage
                        rein(struct.unpack('>xxxI', rein(7))[0])
                        continue
                    if art:
                        return None
                    for _ in range(struct.unpack('>xH', rein(3))[0]):
                        x, y, rb, rh, e = struct.unpack('>HHHHi', rein(12))
                        if e or x + rb > b or y + rh > h:
                            return None
                        z, da = rein(rb * rh * 4), da + rb * rh
                        for k in range(rh):
                            bild[((y + k) * b + x) * 4:((y + k) * b + x + rb) * 4] = z[k * rb * 4:(k + 1) * rb * 4]
        except (OSError, struct.error, IndexError):
            return None
        px = bytearray(b * h * 3)
        px[0::3], px[1::3], px[2::3] = bild[2::4], bild[1::4], bild[0::4]
        return rgb_png(b, h, bytes(px))

    def foto(self, i):
        """Bildschirmfoto als PNG (QEMU schreibt es, notfalls als PPM, das wird hier zu PNG). None: geht nicht"""
        w, vm = self.wirt, self.vms.get(i)
        if not vm or not self.lebt(vm):
            return None
        os.makedirs(w.p(f'.{i}.lauf'), exist_ok=True)     # in ihrem Ordner: nur den sieht ihr QEMU im Kaefig
        try:
            os.remove(w.p(f'.{i}.lauf', 'foto'))
        except OSError:
            pass
        if vm.get('lv'):                     # QEMU laeuft dort als ein anderer Benutzer: libvirt holt das Bild heraus
            if not virsh('screenshot', vm['lv'], '--file', w.p(f'.{i}.lauf', 'foto'), zeit=30)[0]:
                return None
        elif vm.get('gpu') and (b := self.vncfoto(vm)):       # mit 3D liegt das Bild auf der Grafikkarte, screendump findet dort nichts
            return b
        elif self.qmp(vm, ('screendump', {'filename': w.q(f'.{i}.lauf', 'foto'), 'format': 'png'}), zeit=20) is None and \
                self.qmp(vm, ('screendump', {'filename': w.q(f'.{i}.lauf', 'foto')}), zeit=20) is None:
            return None
        try:
            with open(w.p(f'.{i}.lauf', 'foto'), 'rb') as f:
                b = f.read()
            os.remove(w.p(f'.{i}.lauf', 'foto'))
        except OSError:
            return None
        m = re.match(rb'P6\s+(\d+)\s+(\d+)\s+255\s', b)
        if m:                                # PPM -> PNG
            b = rgb_png(int(m[1]), int(m[2]), b[m.end():])
        return b if b[:8] == b'\x89PNG\r\n\x1a\n' else None

    def stopp(self, d):
        vm = self.vms.get(str(d.get('id', '')))
        if not vm:
            return {'ok': 'war aus'}
        vm['geht'] = True
        if vm.get('lv'):                     # libvirt: der Ein-Aus-Knopf (oder der Gast-Agent), hart: Stecker ziehen. Kein Stecker nach
            ok, t = virsh('destroy' if d.get('hart') else 'shutdown', vm['lv'], zeit=60)    # Ablauf einer Frist: Windows-Updates
            return {'ok': 'aus'} if ok or 'not running' in t else {'fehler': t[:300]}      # beim Herunterfahren brauchen lange
        for t in vm.pop('tueren', {}).values():
            t.zu()
        if vm.get('wegwerf'):                # ein Lauf der Analyse-VM: aus, und seine Platte weg
            threading.Thread(target=self.wegwerfen, args=(str(d.get('id', '')), vm), daemon=True).start()
            return {'ok': 'aus'}
        if d.get('hart') or 'schirme' in vm and not vm['sanft']:  # fluechtig: es gibt nichts zu sichern
            self.qmp(vm, 'quit')
        else:
            self.qmp(vm, 'system_powerdown')
            threading.Thread(target=self.spaeter_aus, args=(vm,), daemon=True).start()
        return {'ok': 'aus'}

    def spaeter_aus(self, vm, sek=90):
        """Faehrt das System nicht von selbst herunter, wird es nach sek Sekunden ausgeschaltet"""
        for _ in range(sek):
            time.sleep(1)
            if not self.lebt(vm):
                return
        self.qmp(vm, 'quit')

    def weg(self, d):
        i = str(d.get('id', ''))
        if not re.fullmatch(r'[a-z0-9]{1,16}', i):
            return {'fehler': 'Falsche Kennung'}
        self.w()
        if u := self.lv_von(i):              # aus dem Virtual Machine Manager: nur die Karte. Die VM und ihre Platten bleiben dort
            self.lv_weg(u)
            self.vms.pop(i, None)
            os.remove(self.wirt.p(f'{i}.karte'))
            return {'ok': 'weg', 'libvirt': True}
        if i in self.vms:
            if self.lebt(self.vms[i]):
                return {'fehler': 'läuft noch'}
            del self.vms[i]
        self.loeschen(i)
        return {'ok': 'weg'}

    def loeschen(self, i):
        self.aufraeumen(i)
        self.leihe_ab(i, True)
        m = self.leihe_lesen(i)
        if m and not m.get('dabei'):
            self.leihe_weg(i, m)
        for f in os.listdir(self.wirt.p('platten')) if os.path.isdir(self.wirt.p('platten')) else []:   # ihre weiteren Platten (nur die hier angelegten)
            if f.startswith(f'{i}-') and f.endswith('.qcow2'):
                os.remove(self.wirt.p('platten', f))
        shutil.rmtree(self.wirt.p(f'{i}.tpm'), ignore_errors=True)       # ihr TPM-Chip (Windows)
        shutil.rmtree(self.wirt.p(f'.{i}.lauf'), ignore_errors=True)     # ihre Sockets (Kaefig)
        for f in (f'.{i}.netz', f'.{i}.sperre', f'.{i}.relais', f'.{i}.ab', f'.{i}.ein', f'{i}.qcow2', f'{i}.log', f'{i}.basis', f'{i}.stand', f'.{i}.geheim', f'.{i}.konto',
                  f'{i}.efivars', f'.{i}.antwort.iso', f'.{i}.vga.bin', f'.{i}.tpm.sock', f'.{i}.pro', f'.{i}.sauber', f'.{i}.zustand', f'.{i}.tarn',
                  f'{i}.karte', f'{i}.platten', f'{i}.fluechtig'):   # das Merkmal zuletzt
            try:
                os.remove(self.wirt.p(f))
            except OSError:
                pass

    # ── Dateien ──
    def aufraeumen(self, i):
        """Was fuer die CD dieser VM herumliegt. Der Ordner selbst bleibt: ihr QEMU im Kaefig sieht nur genau diesen"""
        for f in os.listdir(self.wirt.p('post', i)) if os.path.isdir(self.wirt.p('post', i)) else []:
            try:
                os.remove(self.wirt.p('post', i, f))
            except OSError:
                pass

    def auftrag(self, vm, zeile, senden=None):
        """Ein Auftrag an /etc/glappa/post in der VM. Liefert den Anschluss und seine Antwort, ohne die Marke"""
        marke = secrets.token_hex(8)
        s = self.anschluss(vm, 4200 + vm['n'], 5)
        try:
            s.settimeout(60)
            s.sendall(zeile.replace('MARKE', marke, 1).encode() + b'\n')
            if senden:
                senden(s)
            f = s.makefile('rb')
            while z := f.readline(4096):             # davor kann noch der Rest eines abgebrochenen Downloads kommen
                if marke.encode() + b' ' in z:
                    return s, f, z.split(marke.encode() + b' ', 1)[1].decode('utf-8', 'replace').strip()
            raise ConnectionError
        except BaseException:
            s.close()
            raise

    def datei_rein(self, h, d):
        n, i, vm = int(h.headers.get('Content-Length', 0)), d.get('id', ''), self.vms.get(d.get('id', ''))
        name = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', '_', d.get('name', '')).strip() or 'datei'
        stamm, endung = os.path.splitext(name)
        while len(name.encode('utf-16-be')) > 200 or len(name.encode()) > 180:   # zu lang fuer eine CD oder das Dateisystem
            stamm, endung = stamm[:-1], endung[:20]
            name = stamm + endung

        def rumpf(hin):
            rest = n
            while rest > 0:
                b = h.rfile.read(min(rest, 1 << 18))
                if not b:
                    raise ConnectionError            # im Browser abgebrochen
                hin(b)
                rest -= len(b)
        h.close_connection = True
        if vm and vm.get('lv'):
            return {'fehler': 'Dateien hineingeben geht bei VMs aus dem Virtual Machine Manager nicht. Nimm einen gemeinsamen Ordner oder das Netz.'}
        if not vm or not (vm.get('post') or vm.get('cd')):
            return {'fehler': 'Dafür muss die VM einmal aus- und wieder eingeschaltet werden.' if vm else 'Die VM ist aus.'}
        # Die Analyse-VM: ueber den Agent gleich nach Downloads (wie bei Glappa-Linux), solange keine Analyse laeuft und er antwortet.
        # Sonst, und ab 256 MB, als CD wie bei den anderen
        dr = vm.get('draht') if vm.get('analyse') and n <= 256 << 20 and self.analysen.get(i, {}).get('stand') != 'laeuft' else None
        if dr and dr.schloss.acquire(timeout=5):
            try:
                if dr.ping(3):
                    daten = bytearray()
                    rumpf(daten.extend)
                    dr.datei(f'DATEI {name}\n'.encode(), daten)
                    ende = time.time() + 60 + n / 2e6
                    while (rest := ende - time.time()) > 0:
                        z = dr.zeile(rest)
                        if z and z.startswith(b'DA '):
                            return {'ok': 'vm', 'name': z[3:].decode('utf-8', 'replace')}
                        if z and z.startswith(b'FEHLER '):
                            return {'fehler': 'Windows meldet: ' + z[7:].decode('utf-8', 'replace')}
                    return {'fehler': 'Windows hat die Datei nicht bestätigt.'}
            except (OSError, ConnectionError):
                return {'fehler': 'Die Datei kam nicht an. Ist Windows schon fertig gestartet?'}
            finally:
                dr.schloss.release()
        try:
            with vm.setdefault('postlock', threading.Lock()):
                iso = bool(vm.get('scheibe')) and name.lower().endswith('.iso')      # Mini-XP und alte Systeme (32 Bit): ein ISO ist eine CD
                if vm['post'] and not iso:
                    s, f, r = self.auftrag(vm, f'rein MARKE {n} {name}', lambda s: rumpf(s.sendall))
                    f.close()
                    s.close()
                    return {'ok': 'vm', 'name': r[3:]} if r.startswith('da ') else {'fehler': 'Auf der Platte der VM ist kein Platz mehr.'}
                if iso:
                    os.makedirs(self.wirt.p('post', i), exist_ok=True)
                    neu = f'{secrets.token_hex(4)}.iso'
                    with open(self.wirt.p('post', i, neu), 'wb') as f:
                        rumpf(f.write)
                    return self.cd_wechseln(i, vm, neu)
                if n >= 1 << 32:
                    return {'fehler': 'Auf eine CD passen nur Dateien bis 4 GB.'}
                ort, nr, von = self.wirt.p('post', i), int(d.get('nr', 0)), int(d.get('von', 1))
                if nr == 0:
                    vm['dateien'] = []
                os.makedirs(ort, exist_ok=True)
                with open(os.path.join(ort, f'{nr}.datei'), 'wb') as f:
                    rumpf(f.write)
                vm['dateien'].append((name, os.path.join(ort, f'{nr}.datei')))
                if nr < von - 1:
                    return {'ok': 'weiter'}
                return self.cd_einlegen(i, vm)
        except (OSError, ConnectionError, ValueError, KeyError):
            return {'fehler': 'Die Datei kam nicht an. Ist die VM schon fertig gestartet?'}

    def cd_einlegen(self, i, vm):
        vm['cdnr'] = vm.get('cdnr', 0) + 1
        neu = f'{vm["cdnr"]}-{secrets.token_hex(3)}.iso'
        cd_abbild(self.wirt.p('post', i, neu), vm['dateien'])
        return self.cd_wechseln(i, vm, neu)

    def cd_wechseln(self, i, vm, neu):
        """Die CD post/ID/neu ins Laufwerk, was vorher dort lag, weg"""
        ok = self.medium_wechseln(vm, 'post', self.wirt.q('post', i, neu))
        for f in os.listdir(self.wirt.p('post', i)):
            if f != neu:
                try:
                    os.remove(self.wirt.p('post', i, f))
                except OSError:
                    pass
        vm['dateien'] = []
        return {'ok': 'cd'} if ok else {'fehler': 'Die CD ließ sich nicht einlegen.'}

    def medium_wechseln(self, vm, lw, datei=None):
        """Auswerfen, was im Laufwerk lw liegt, und datei einlegen (None: es bleibt leer). Ging es?"""
        # Erst auswerfen (auch wenn das System darin die alte CD noch haelt), dann die neue hinein. Die alte gleich ganz heraus:
        # Linux schliesst die Schublade gern von selbst, haette sie dann wieder und verriegelte das Laufwerk
        raus = ('eject', {'device': lw, 'force': True})
        r = self.qmp(vm, raus)
        for _ in range(3 if datei else 0):
            time.sleep(1.5)
            r = self.qmp(vm, raus, ('blockdev-change-medium', {'device': lw, 'filename': datei, 'format': 'raw', 'read-only-mode': 'read-only'}))
            if r is not None:
                break
        return r is not None

    def laufwerke(self, vm):
        """{Laufwerk: was darin liegt} einer laufenden VM: cd (vom Start), post (fuer Dateien vom PC, bei Mini-XP das einzige) und floppy0"""
        out = {}
        for b in self.qmp(vm, 'query-block') or []:
            if b.get('device') in ('cd', 'post', 'floppy0'):
                datei = (b.get('inserted') or {}).get('file') or ''
                # Aus dem Ordner iso mit Namen. Was man ins Fenster gezogen hat, liegt in post/ID unter einem erfundenen
                out[b['device']] = datei and (os.path.basename(datei) if re.split(r'[\\/]', datei)[-2:-1] == ['iso'] else 'Dateien vom PC')
        return out

    def laufwerk(self, d):
        """Das CD- und das Diskettenlaufwerk einer laufenden VM: {id, was: stand | ein | aus, name, art: cd | diskette}. Zurueck kommt,
        was jetzt darin liegt: {cd, diskette}, je '' fuer leer, ohne den Eintrag gibt es das Laufwerk nicht"""
        vm = self.vms.get(d.get('id', ''))
        if not vm or not self.lebt(vm):
            return {'fehler': 'Die VM ist aus.'}
        if vm.get('lv') or vm.get('analyse') or vm.get('privat'):
            return {'fehler': 'Diese VM hat kein Laufwerk zum Wechseln.'}
        da = self.laufwerke(vm)
        lw = 'floppy0' if d.get('art') == 'diskette' else 'cd' if 'cd' in da else 'post'
        if d.get('was') in ('ein', 'aus'):
            if lw not in da:
                return {'fehler': 'Diese VM hat kein solches Laufwerk. Leg es unter Bearbeiten ein, dann ist es beim nächsten Einschalten da.'}
            name = os.path.basename(str(d.get('name') or '')) if d['was'] == 'ein' else ''
            if d['was'] == 'ein' and not (self.diskette(name) if lw == 'floppy0' else name.lower().endswith(CDS) and os.path.exists(self.wirt.p('iso', name))):
                return {'fehler': 'Dieses Abbild liegt nicht mehr beim Hilfsprogramm.'}
            with vm.setdefault('postlock', threading.Lock()):
                if not self.medium_wechseln(vm, lw, self.wirt.q('iso', name) if name else None):
                    return {'fehler': 'Das ließ sich nicht einlegen.' if name else 'Das ließ sich nicht auswerfen.'}
            da = self.laufwerke(vm)
        return {**({'cd': da.get('cd', da.get('post'))} if 'cd' in da or 'post' in da else {}), **({'diskette': da['floppy0']} if 'floppy0' in da else {})}

    def diskette(self, name):
        """Ist das ein Diskettenabbild, das hier liegt?"""
        try:
            return name.lower().endswith(DISKETTEN) and 0 < os.path.getsize(self.wirt.p('iso', name)) <= DISKETTE
        except OSError:
            return False

    def medium(self, d):
        """Ein Abbild aus dem Ordner iso loeschen: {was: "weg", name}"""
        name = os.path.basename(str(d.get('name') or ''))
        if d.get('was') != 'weg' or not name.lower().endswith(CDS + DISKETTEN) or not os.path.isfile(self.w().p('iso', name)):
            return {'fehler': 'Dieses Abbild liegt nicht mehr beim Hilfsprogramm.'}
        if any(name in self.laufwerke(vm).values() for vm in list(self.vms.values()) if not vm.get('lv')):
            return {'fehler': f'„{name}“ liegt gerade in einer laufenden VM. Wirf es dort erst aus.'}
        os.remove(self.wirt.p('iso', name))
        return {'ok': name}

    def datei_raus(self, h, d, kopf):
        """Was "runterladen" in der VM herausgibt, als Download. kopf(code, groesse) schreibt den Kopf der Antwort"""
        vm = self.vms.get(d.get('id', ''))
        h.close_connection = True
        if not vm or not vm.get('post') or not re.fullmatch(r'\d{1,12}', d.get('nr', '')):
            return kopf(404, 0)
        try:
            with vm.setdefault('postlock', threading.Lock()):
                s, f, r = self.auftrag(vm, f'raus MARKE {d["nr"]}')
                with s, f:
                    if not r.isdigit():
                        return kopf(404, 0)
                    rest, offen = int(r), True
                    kopf(200, rest)
                    while rest > 0 and (b := f.read(min(rest, 1 << 18))):
                        rest -= len(b)
                        try:
                            offen and h.wfile.write(b)
                        except OSError:          # im Browser abgebrochen: den Rest trotzdem abholen, sonst klemmt er in der VM
                            offen = False
        except OSError:
            pass

    def netz(self, d):
        vm, an = self.vms.get(str(d.get('id', ''))), bool(d.get('an'))
        if vm and vm.get('lv'):                  # alle Netzwerkkarten der VM, so wie in virt-manager
            k = lv_kurz(lv_xml(vm['lv'], aktiv=True) or ET.Element('domain'))
            for n in k['netz']:
                if n['mac']:
                    virsh('domif-setlink', vm['lv'], n['mac'], 'up' if an else 'down', zeit=20)
            if not k['netz']:
                return {'fehler': 'Diese VM hat keine Netzwerkkarte von QEMU (vielleicht eine durchgereichte).'}
            vm['netz'] = an
            return {'ok': an}
        if vm and vm.get('analyse'):              # das Kabel bleibt stecken, an ihm haengt auch ihr Agent: der Filter laesst nur noch ihn durch
            p = self.wirt.p(f'.{d["id"]}.tor')
            try:
                with open(p) as f:
                    t = json.load(f)
            except (OSError, ValueError):
                t = {'modus': 'aus'}
            t.pop('zu', None)
            if an and not t.get('gw'):
                try:
                    os.remove(p)
                except OSError:
                    pass
            elif not an or os.path.exists(p):
                with open(p + '.neu', 'w') as f:
                    json.dump({**t, **({} if an else {'zu': True})}, f)
                os.replace(p + '.neu', p)
            a = self.analysen.get(d['id'], {})
            if an and a.get('stand') == 'laeuft' and (a.get('weg') or {}).get('modus') == 'aus':       # mitten im Lauf eingesteckt: so steht es im Bericht
                a['weg'] = {'modus': 'direkt', 'lesen': False}
            vm['netz'] = an
            return {'ok': an}
        if not vm or self.qmp(vm, ('set_link', {'name': 'netz', 'up': an})) is None:
            return {'fehler': 'Das geht bei dieser VM erst nach dem nächsten Einschalten.' if vm else 'Die VM ist aus.'}
        vm['netz'] = an
        return {'ok': an}

    # ── Im lokalen Netz ──
    def ports(self, d):
        vm = self.vms.get(str(d.get('id', '')))
        if vm and vm.get('lv'):
            return {'fehler': 'Ports macht bei dieser VM ihr Netz im Virtual Machine Manager.'}
        if not vm or vm.get('privat'):           # privat surfen: nie
            return {'fehler': 'Die VM ist aus.'}
        soll = {p for p in d.get('ports') or [] if isinstance(p, int) and 0 < p < 65536}
        import vmnetz
        offen = vm.setdefault('tueren', {})
        for p in [p for p, t in offen.items() if p not in soll or t.sock.fileno() < 0]:
            t = offen.pop(p)
            t.zu()
            self.qmp(vm, ('human-monitor-command', {'command-line': f'hostfwd_remove tcp:127.0.0.1:{t.innen}'}))
        if soll and not vm.get('ip'):
            vm['ip'] = vmnetz.lan_ip()
        for p in sorted(soll - set(offen)):
            innen = next(x for x in range(4500, 4999) if frei(x))
            if self.qmp(vm, ('human-monitor-command', {'command-line': f'hostfwd_add tcp:127.0.0.1:{innen}-:{p}'})) == '':
                try:
                    offen[p] = Tuer(vm['ip'], p, innen, lambda: self.lebt(vm))
                except OSError:
                    pass
        # Aus dem Internet (nur ausdruecklich, je Port): der Router leitet seinen Port AUSSEN an die Tuer weiter. Ein SSH-Server mit
        # Passwort kommt nie hinaus; der Router fragt jede Minute nach (pruefen) und schliesst, sobald es nicht mehr passt.
        internet, raus = {}, {}
        for k, a in (d.get('internet') or {}).items() if isinstance(d.get('internet'), dict) else ():
            if str(k).isdigit() and int(k) in offen and isinstance(a, int) and 0 < a < 65536:
                internet[int(k)] = a
        name = re.sub(r'[^\w.-]+', '-', str(d.get('name') or d.get('id', '')))[:30]       # steht am Router bei der Weiterleitung
        for p, t in sorted(offen.items()):
            if p not in internet:
                t.ins_internet(None)
                continue
            pruefen = lambda t=t: 'Die VM ist aus.' if not self.lebt(vm) or t.sock.fileno() < 0 else ssh_pruefen(t.innen)
            grund = pruefen()
            try:
                if grund:
                    t.ins_internet(None)
                    raus[p] = {'fehler': grund}
                else:
                    raus[p] = {'aussen': t.ins_internet(internet[p], f'glappa {name} {p}', pruefen)}
            except vmnetz.RouterFehler as e:
                raus[p] = {'fehler': str(e)}
        out = {'ip': vm.get('ip', ''), 'ports': {p: t.aussen for p, t in sorted(offen.items())}}
        if internet:
            out.update(internet=raus, router=vmnetz.router.lage())
        return out

    def router(self, d):
        """Wie der Router aus dem Internet weiterleiten kann (vmnetz.Router.lage), neu: nicht das Gemerkte"""
        import vmnetz
        if d.get('neu'):
            vmnetz.router.finden(neu=True)
        return vmnetz.router.lage()

    # ── VMs aus dem Virtual Machine Manager (libvirt, siehe LV_URI) ──
    def lv_da(self):
        """Gibt es libvirt, und darf dieser Benutzer ran (Gruppe libvirt)? 30 s gemerkt"""
        if WIN or sys.platform == 'darwin' or not shutil.which('virsh'):
            return False
        t, da = self.__dict__.get('_lv', (0, False))
        if time.time() - t > 30:
            da = virsh('uri', zeit=10)[0]
            self.__dict__['_lv'] = (time.time(), da)
        return da

    def lv_von(self, i):
        """Die UUID der libvirt-VM hinter der Karte i, sonst None"""
        if not self.wirt or not re.fullmatch(r'[a-z0-9]{1,16}', str(i)):
            return None
        try:
            with open(self.wirt.p(f'{i}.karte'), encoding='utf-8') as f:
                u = (json.load(f).get('libvirt') or {}).get('uuid', '')
        except (OSError, ValueError, AttributeError):
            return None
        return u if LV_UUID.fullmatch(str(u)) else None

    def lv_karten(self):
        """{UUID: Kennung der Karte} fuer jede uebernommene VM"""
        return {k['libvirt']['uuid']: i for i, k in self.karten().items() if isinstance(k.get('libvirt'), dict) and k['libvirt'].get('uuid')}

    def lv_aufnehmen(self, i, u):
        """Eine laufende libvirt-VM in self.vms: ihr VNC (Port von libvirt, nur wenn er auf diesem PC lauscht), Bild, Pinning"""
        x = lv_xml(u, aktiv=True)
        k = lv_kurz(x) if x is not None else {}
        port = None
        for g in x.findall('devices/graphics') if x is not None else []:
            if g.get('type') == 'vnc' and (g.get('port') or '').isdigit() and int(g.get('port')) > 0:
                port = int(g.get('port'))
        vm = self.vms.get(i)
        if not vm or vm.get('lv') != u:
            vm = self.vms[i] = {'lv': u, 'n': -1, 'qmp': None, 'proc': None, 'seit': time.time(), 'ton': False, 'cd': False, 'post': False}
        vm.update({'name': k.get('name', ''), 'vnc': port, 'vga': 'aus' if k.get('video') in ('none', '', None) else k['video'],
                   'durch': next(iter(k.get('pci') or []), ''), 'kerne': k.get('cpus', 1), 'mem': k.get('mem', 0),
                   'pins': sorted([int(v), int(c)] for v, c in (k.get('pins') or {}).items() if v.isdigit() and c.isdigit())})
        return vm

    def lv_finden(self):
        """Uebernommene VMs, die gerade laufen, auch die im Virtual Machine Manager gestarteten, kommen in self.vms"""
        karten = self.lv_karten() if self.wirt and self.lv_da() else {}
        if not karten:
            return
        ok, t = virsh('list', '--uuid', zeit=10)            # nur die laufenden (und angehaltenen)
        for u in set(t.split()) & set(karten) if ok else ():
            if karten[u] not in self.vms:
                self.lv_aufnehmen(karten[u], u)

    def lv_weg(self, u=None, weg=True):
        """Die UUIDs der libvirt-VMs, die der Benutzer aus der Uebersicht genommen hat (libvirt.weg): sie kommen nicht von selbst wieder"""
        p = self.wirt.p('libvirt.weg')
        try:
            with open(p, encoding='utf-8') as f:
                da = {z for z in f.read().split() if LV_UUID.fullmatch(z)}
        except OSError:
            da = set()
        if u and (u in da) != weg:
            da = da | {u} if weg else da - {u}
            with open(p, 'w', encoding='utf-8') as f:
                f.write(''.join(z + '\n' for z in sorted(da)))
        return da

    def lv_karte(self, u, i, k, vorher):
        """Die Karte i fuer die libvirt-VM u schreiben. k: lv_eine(u), vorher: Name, Bild, Notiz von der Seite"""
        karte = {'name': str(vorher.get('name') or k['titel'] or k['name'])[:30], 'os': 'libvirt', 'logo': 'windows' if k['os'] == 'windows' else str(vorher.get('logo') or 'tux')[:20],
                 'mem': k['mem'], 'cpus': k['cpus'], 'disk': sum(p.get('mb', 0) for p in k['platten'] if p['art'] == 'disk'),
                 'libvirt': {'uuid': u, 'name': k['name'], **({'auto': True} if vorher.get('auto') else {})}, **({'notiz': str(vorher['notiz'])[:500]} if vorher.get('notiz') else {})}
        with open(self.wirt.p(f'{i}.karte.neu'), 'w', encoding='utf-8') as f:
            json.dump(karte, f, ensure_ascii=False)
        os.replace(self.wirt.p(f'{i}.karte.neu'), self.wirt.p(f'{i}.karte'))
        return karte

    def lv_alle(self):
        """Jede VM, die libvirt auf diesem PC kennt, steht von selbst in der Uebersicht. Sie bleibt dabei, wo sie ist: es kommt nur eine
        Karte dazu. Gibt es sie in libvirt nicht mehr, geht eine so entstandene Karte wieder weg. Hoechstens alle 15 s"""
        if not self.wirt or not self.wirt.qemu or not self.lv_da() or time.time() - self.__dict__.get('_lvalle', 0) < 15 or not self.lv_lock.acquire(blocking=False):
            return
        try:
            self.__dict__['_lvalle'] = time.time()
            ok, t = virsh('list', '--all', '--uuid', zeit=5)
            if not ok:
                return
            alle, karten = {u for u in t.split() if LV_UUID.fullmatch(u)}, self.lv_karten()
            for u in sorted(alle - set(karten) - self.lv_weg()):
                i = hashlib.sha256(u.encode()).hexdigest()[:8]          # immer dieselbe Kennung, auch wenn die Karte einmal verloren geht
                k = None if os.path.exists(self.wirt.p(f'{i}.karte')) or os.path.exists(self.wirt.p(f'{i}.qcow2')) else self.lv_eine(u, karten)
                if k:
                    self.lv_karte(u, i, k, {'auto': True})
            eigene = self.karten()
            for u, i in karten.items():
                if u not in alle and eigene.get(i, {}).get('libvirt', {}).get('auto'):
                    os.remove(self.wirt.p(f'{i}.karte'))
        except (OSError, KeyError) as e:
            print(f'libvirt: {e}', flush=True)
        finally:
            self.lv_lock.release()

    def lv_qmp(self, vm, befehle):
        """Wie qmp(), fuer eine libvirt-VM: was libvirt selbst kann ueber virsh, alles andere als QMP durch libvirt hindurch"""
        u, out = vm['lv'], None
        einfach = {'system_powerdown': ('shutdown', u), 'quit': ('destroy', u), 'stop': ('suspend', u), 'cont': ('resume', u), 'system_reset': ('reset', u)}
        for b in befehle:
            if b == 'query-status':
                z = lv_zustand(u)
                if z is None:
                    return None
                out = {'status': 'paused' if z == 'paused' else 'running' if z in LV_AN else 'shutdown'}
            elif isinstance(b, str) and b in einfach:
                if b == 'cont' and lv_zustand(u) != 'paused':      # nach einem Reset: sie laeuft schon
                    out = {}
                    continue
                ok, t = virsh(*einfach[b], zeit=60)
                if not ok and not (b in ('quit', 'system_powerdown') and 'not running' in t):
                    return None
                out = {}
            else:
                ok, t = virsh('qemu-monitor-command', u, json.dumps({'execute': b} if isinstance(b, str) else {'execute': b[0], 'arguments': b[1]}), zeit=60)
                try:
                    r = json.loads(t) if ok else {}
                except ValueError:
                    r = {}
                if 'return' not in r:
                    return None
                out = r['return']
        return out

    def lv_last(self, out):
        """last() fuer die libvirt-VMs: Prozessor (Anteil ihrer Kerne) und Arbeitsspeicher, von libvirt gemessen"""
        lv = {vm['name']: (i, vm) for i, vm in self.vms.items() if vm.get('lv') and vm.get('name')}
        if not lv:
            return
        ok, t = virsh('domstats', '--cpu-total', '--balloon', '--vcpu', *lv, zeit=10)
        for block in t.split("Domain: '")[1:] if ok else []:
            name, _, rest = block.partition("'")
            if name not in lv:
                continue
            i, vm = lv[name]
            werte = dict(z.strip().split('=', 1) for z in rest.splitlines() if '=' in z)
            kerne = int(werte.get('vcpu.current', vm.get('kerne', 1)) or 1)
            ns, t1 = int(werte.get('cpu.time', 0) or 0), time.time()
            t0, ns0, cpu = vm.get('last', (0, 0, None))
            if t1 - t0 > 0.8:
                cpu = None if not t0 else max(0, min(100, round((ns - ns0) / 1e9 / (t1 - t0) / kerne * 100)))
                vm['last'] = (t1, ns, cpu)
            ram = int(werte.get('balloon.rss', 0) or 0) >> 10 or int(werte.get('balloon.current', 0) or 0) >> 10 or vm.get('mem', 0)
            out[i] = {'cpu': cpu, 'ram': ram, 'kerne': kerne, 'mem': int(werte.get('balloon.maximum', 0) or 0) >> 10 or vm.get('mem', 0),
                      'seit': int(time.time() - vm['seit'])}

    def lv_start(self, i, u):
        """Eine uebernommene VM einschalten: libvirt startet sie, mit allem, was im Virtual Machine Manager eingestellt ist"""
        if not self.lv_da():
            return {'fehler': 'libvirt antwortet nicht, oder du darfst nicht ran. Läuft libvirtd, und bist du in der Gruppe libvirt '
                              '(sudo usermod -aG libvirt $USER, dann neu anmelden)?', 'kennung': 'L1'}
        z = lv_zustand(u)
        for _ in range(240):                     # faehrt sie gerade herunter, erst das Ende abwarten
            if z != 'in shutdown':
                break
            time.sleep(0.5)
            z = lv_zustand(u)
        if z is None:
            return {'fehler': 'Diese VM gibt es im Virtual Machine Manager nicht mehr. Hier entfernen: ⋮, Entfernen …', 'kennung': 'L3'}
        if z in LV_AN:
            vm = self.lv_aufnehmen(i, u)
            return {'ok': 'läuft schon', 'ton': False, 'bild': bool(vm['vnc']), 'vga': vm['vga'], 'libvirt': True}
        for f in os.listdir(self.wirt.ordner):   # hat eine andere VM noch Aenderungen fuer ihre Platte (leihe_an)? Erst hinein damit
            m = self.leihe_lesen(f[:-6]) if f.endswith('.leihe') else None
            if m and m['vm'] == u and self.leihe_ab(f[:-6]) and self.leihe_marke(m['platte']):
                return {'fehler': 'Auf ihre Platte werden noch Änderungen der anderen VM übernommen. Das ist noch nicht fertig, versuch es in ein paar Minuten noch einmal.', 'kennung': 'L4'}
        ok, t = virsh('start', u, zeit=180)      # libvirt loest die durchgereichten Geraete vom PC, das dauert etwas
        if not ok and 'already active' not in t:
            return {'fehler': lv_fehler(t), 'kennung': 'L2'}
        self.vms.pop(i, None)
        vm = self.lv_aufnehmen(i, u)
        return {'ok': 'gestartet', 'ton': False, 'bild': bool(vm['vnc']), 'vga': vm['vga'], 'libvirt': True}

    def lv_wirt(self):
        """Was dieser PC einer libvirt-VM geben kann, fuer die Blaetter Uebernehmen und Bearbeiten"""
        w = self.wirt
        ok, netze = virsh('net-list', '--all', '--name', zeit=10)
        ok2, pools = virsh('pool-list', '--name', zeit=10)
        return {'pci': pci_geraete(), 'usb': usb_geraete(), 'hugepages': hugepages_frei(), 'kerne': w.kerne, 'ram': w.ram,
                'netze': netze.split() if ok else [], 'pools': pools.split() if ok2 else [], 'plan': self.kernplan(min(16, w.kerne))[0]}

    def lv_eine(self, u, karten=None):
        """Eine libvirt-VM fuer die Seite: was in ihr steckt, Zustand, Autostart, wie gross ihre Platten sind"""
        x = lv_xml(u)
        if x is None:
            return None
        k = lv_kurz(x)
        k['zustand'] = lv_zustand(u) or ''
        k['karte'] = (karten if karten is not None else self.lv_karten()).get(u, '')
        ok, t = virsh('dominfo', u, zeit=10)
        k['autostart'] = bool(ok and re.search(r'^Autostart:\s+enable', t, re.M))
        for p in k['platten']:
            if p['art'] == 'disk' and p['ziel']:
                ok, t = virsh('domblkinfo', u, p['ziel'], zeit=10)
                m = ok and re.search(r'Capacity:\s+(\d+)', t)
                p['mb'] = int(m[1]) >> 20 if m else 0
                m = ok and re.search(r'Allocation:\s+(\d+)', t)
                p['belegt'] = int(m[1]) >> 20 if m else 0
        return k

    def libvirt(self, d):
        """POST libvirt {was}: liste (alle VMs im Virtual Machine Manager), lesen {id}, uebernehmen {uuid, id, karte, aenderung},
        aendern {id, aenderung}. Alles ueber virsh, nichts davon braucht root."""
        w, was = self.w(), d.get('was')
        if not self.lv_da():
            return {'fehler': 'libvirt ist auf diesem PC nicht da, oder du darfst nicht ran (Gruppe libvirt).', 'kennung': 'L1'}
        if was == 'liste':
            karten, vms = self.lv_karten(), []
            ok, t = virsh('list', '--all', '--uuid')
            for u in t.split() if ok else []:
                k = self.lv_eine(u, karten)
                if k:
                    vms.append(k)
            return {'vms': sorted(vms, key=lambda k: k['name'].lower()), **self.lv_wirt()}
        if was == 'uebernehmen':
            u, i = str(d.get('uuid', '')), str(d.get('id', ''))
            if not LV_UUID.fullmatch(u) or not re.fullmatch(r'[a-z0-9]{1,16}', i) or os.path.exists(w.p(f'{i}.karte')) or os.path.exists(w.p(f'{i}.qcow2')):
                return {'fehler': 'Falsche Kennung'}
            if u in self.lv_karten():
                return {'fehler': 'Diese VM steht schon in deiner Übersicht.', 'id': self.lv_karten()[u]}
            if isinstance(d.get('aenderung'), dict) and d['aenderung']:
                r = self.lv_aendern(u, d['aenderung'])
                if r.get('fehler'):
                    return r
            k = self.lv_eine(u)
            if not k:
                return {'fehler': 'Diese VM gibt es im Virtual Machine Manager nicht mehr.', 'kennung': 'L3'}
            vorher = d.get('karte') if isinstance(d.get('karte'), dict) else {}
            karte = self.lv_karte(u, i, k, {n: x for n, x in vorher.items() if n != 'auto'})
            self.lv_weg(u, False)
            if k['zustand'] in LV_AN:
                self.lv_aufnehmen(i, u)
            return {'ok': i, 'karte': karte}
        u = self.lv_von(d.get('id', ''))
        if not u:
            return {'fehler': 'Diese VM kommt nicht aus dem Virtual Machine Manager.'}
        if was == 'lesen':
            k = self.lv_eine(u)
            return {'vm': k, **self.lv_wirt()} if k else {'fehler': 'Diese VM gibt es im Virtual Machine Manager nicht mehr.', 'kennung': 'L3'}
        if was == 'aendern':
            r = self.lv_aendern(u, d.get('aenderung') if isinstance(d.get('aenderung'), dict) else {})
            if r.get('ok'):                      # Name, Arbeitsspeicher und Kerne stehen auch auf der Karte
                try:
                    with open(w.p(f'{d["id"]}.karte'), encoding='utf-8') as f:
                        karte = json.load(f)
                    k = self.lv_eine(u) or {}
                    karte.update({'mem': k.get('mem', karte.get('mem')), 'cpus': k.get('cpus', karte.get('cpus')),
                                  'disk': sum(p.get('mb', 0) for p in k.get('platten', []) if p['art'] == 'disk') or karte.get('disk')})
                    if isinstance(d.get('karte'), dict):
                        karte.update({n: str(d['karte'][n])[:500 if n == 'notiz' else 30] for n in ('name', 'logo', 'notiz') if n in d['karte']})
                    with open(w.p(f'{d["id"]}.karte'), 'w', encoding='utf-8') as f:
                        json.dump(karte, f, ensure_ascii=False)
                    r['karte'] = karte
                except (OSError, ValueError):
                    pass
            return r
        return {'fehler': 'Das kennt dieses Hilfsprogramm nicht, starte es neu.'}

    def lv_aendern(self, u, a):
        """Das XML einer libvirt-VM aendern, wie im Virtual Machine Manager. a: nur, was sich aendern soll:
        mem (MB), hugepages, cpus, pin (lassen, auto, aus oder eine Liste wie 0-7,16), platten [{ziel, bus, cache}] (die bleiben,
        die anderen kommen heraus, ihre Dateien bleiben liegen), neu [{gb, bus} oder {datei, bus}], pci [Adressen], usb [vvvv:pppp],
        video, vnc (Bild fuer diese Seite), ton, netz [MACs, die bleiben], netzneu [{quelle, model}], autostart.
        Vorher liegt der alte Stand in ~/glappa-vms/libvirt/. Laeuft sie, gilt es ab dem naechsten Einschalten."""
        w, x = self.wirt, lv_xml(u)
        if x is None:
            return {'fehler': 'Diese VM gibt es im Virtual Machine Manager nicht mehr.', 'kennung': 'L3'}
        alt, k, dev = ET.tostring(x, encoding='unicode'), lv_kurz(x), x.find('devices')
        if dev is None:
            dev = ET.SubElement(x, 'devices')
        ganz = lambda v, lo, hi: max(lo, min(int(v), hi))
        try:
            if 'mem' in a:                        # Arbeitsspeicher
                mb = ganz(a['mem'], 256, w.ram)
                for tag in ('memory', 'currentMemory'):
                    e = x.find(tag)
                    if e is None:
                        e = ET.SubElement(x, tag)
                    e.text, e.attrib = str(mb * 1024), {'unit': 'KiB'}
                mx = x.find('maxMemory')
                if mx is not None and lv_mb(mx) < mb:
                    x.remove(mx)
            if 'hugepages' in a:
                mbk = x.find('memoryBacking')
                if a['hugepages']:
                    if mbk is None:
                        mbk = ET.SubElement(x, 'memoryBacking')
                    if mbk.find('hugepages') is None:
                        ET.SubElement(mbk, 'hugepages')
                elif mbk is not None:
                    for h in mbk.findall('hugepages'):
                        mbk.remove(h)
                    if not len(mbk) and not mbk.attrib:
                        x.remove(mbk)
            if 'cpus' in a or a.get('pin', 'lassen') != 'lassen':
                self.lv_kerne(x, k, ganz(a.get('cpus', k['cpus']), 1, w.kerne), str(a.get('pin', 'lassen')))
            if isinstance(a.get('platten'), list) or isinstance(a.get('neu'), list):
                r = self.lv_platten(x, dev, k, a)
                if r:
                    return r
            if isinstance(a.get('pci'), list):    # PCI-Geraete ganz an die VM (managed: libvirt loest sie beim Start vom PC)
                soll = [p for p in a['pci'] if isinstance(p, str) and LV_PCI.fullmatch(p)]
                gesperrt = {g['adresse'] for g in pci_geraete() if g['gesperrt']}
                if set(soll) & gesperrt - set(k['pci']):
                    return {'fehler': 'Darauf läuft dieses System, das kann keine VM bekommen: ' + ', '.join(sorted(set(soll) & gesperrt))}
                for h in dev.findall('hostdev'):
                    if h.get('type') == 'pci' and pci_adr(h.find('source/address')) not in soll:
                        dev.remove(h)
                for p in soll:
                    if p not in k['pci']:
                        h = ET.SubElement(dev, 'hostdev', mode='subsystem', type='pci', managed='yes')
                        dm, b, sf = p.split(':')
                        ET.SubElement(ET.SubElement(h, 'source'), 'address', domain='0x' + dm, bus='0x' + b, slot='0x' + sf.split('.')[0], function='0x' + sf.split('.')[1])
            if isinstance(a.get('usb'), list):    # einzelne USB-Geraete, nach Hersteller und Produkt
                soll = [p for p in a['usb'] if isinstance(p, str) and re.fullmatch(r'[0-9a-f]{4}:[0-9a-f]{4}', p)]
                for h in dev.findall('hostdev'):
                    if h.get('type') == 'usb':
                        try:
                            weg = f'{int(h.find("source/vendor").get("id"), 16):04x}:{int(h.find("source/product").get("id"), 16):04x}' not in soll
                        except (AttributeError, TypeError, ValueError):
                            weg = False
                        if weg:
                            dev.remove(h)
                for p in soll:
                    if p not in k['usb']:
                        h = ET.SubElement(dev, 'hostdev', mode='subsystem', type='usb', managed='yes')
                        q = ET.SubElement(h, 'source')
                        ET.SubElement(q, 'vendor', id='0x' + p[:4])
                        ET.SubElement(q, 'product', id='0x' + p[5:])
            if a.get('video') in ('none', 'virtio', 'qxl', 'vga', 'bochs', 'cirrus') and a['video'] != k['video']:
                for v in dev.findall('video'):
                    dev.remove(v)
                ET.SubElement(ET.SubElement(dev, 'video'), 'model', type=a['video'], **({'heads': '1', 'primary': 'yes'} if a['video'] != 'none' else {}))
            if 'vnc' in a and bool(a['vnc']) != k['vnc']:   # das Bild fuer diese Seite: VNC nur auf diesem PC, die Spice-Anzeige bleibt
                if a['vnc']:
                    g = ET.SubElement(dev, 'graphics', type='vnc', port='-1', autoport='yes', listen='127.0.0.1')
                    ET.SubElement(g, 'listen', type='address', address='127.0.0.1')
                else:
                    for g in dev.findall('graphics'):
                        if g.get('type') == 'vnc':
                            dev.remove(g)
            if a.get('ton') in ('none', 'ich9', 'ich6', 'ac97', 'usb') and [a['ton']] != (k['ton'] or ['none']):
                for s in dev.findall('sound'):
                    dev.remove(s)
                if a['ton'] != 'none':
                    ET.SubElement(dev, 'sound', model=a['ton'])
            if isinstance(a.get('netz'), list):   # Netzwerkkarten: die genannten bleiben
                for n in dev.findall('interface'):
                    mac = n.find('mac')
                    if mac is None or mac.get('address') not in a['netz']:
                        dev.remove(n)
            for n in a.get('netzneu') or [] if isinstance(a.get('netzneu'), list) else []:
                quelle = str(n.get('quelle') or 'default') if isinstance(n, dict) else 'default'
                model = n.get('model') if isinstance(n, dict) and n.get('model') in ('virtio', 'e1000e', 'e1000', 'rtl8139') else 'virtio'
                if not re.fullmatch(r'[\w.-]{1,40}', quelle):
                    return {'fehler': 'Dieses Netz gibt es nicht.'}
                i = ET.SubElement(dev, 'interface', type='network')
                ET.SubElement(i, 'source', network=quelle)
                ET.SubElement(i, 'model', type=model)
        except (TypeError, ValueError, KeyError, AttributeError) as e:
            return {'fehler': f'Das ging so nicht: {e}'}
        neu = ET.tostring(x, encoding='unicode')
        if neu != alt:
            os.makedirs(w.p('libvirt'), exist_ok=True)
            name = re.sub(r'[^\w.-]', '_', k['name'])[:60]
            with open(w.p('libvirt', f'{name}-{time.strftime("%Y%m%d-%H%M%S")}.xml'), 'w', encoding='utf-8') as f:
                f.write(alt)                     # der alte Stand: virsh define DATEI holt ihn zurueck
            stand = sorted(f for f in os.listdir(w.p('libvirt')) if f.startswith(name + '-2') and f.endswith('.xml'))
            for f in stand[:-20]:                # die letzten 20 bleiben
                os.remove(w.p('libvirt', f))
            datei = w.p('libvirt', f'.{name}.neu.xml')
            with os.fdopen(os.open(datei, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
                f.write(neu)
            try:
                ok, t = virsh('define', '--validate', datei, zeit=60)
            finally:
                os.remove(datei)
            if not ok:
                return {'fehler': 'libvirt nimmt das nicht an: ' + t[:400]}
        if 'autostart' in a and bool(a['autostart']) != bool((self.lv_eine(u) or {}).get('autostart')):
            ok, t = virsh('autostart', *([] if a['autostart'] else ['--disable']), u, zeit=20)
            if not ok:
                return {'fehler': 'Autostart: ' + t[:300]}
        return {'ok': True, 'an': lv_zustand(u) in LV_AN, 'geaendert': neu != alt}

    def geschwister(self):
        """{CPU: ihre Geschwister (Hyperthreading) als Tupel}"""
        r = lauf(self.wirt.cmd(['sh', '-c', f'S="{SYS}"; ' + TOPO_SKRIPT]), timeout=10)
        out = {}
        for z in (r.stdout or '').splitlines():
            n, sib = (z.split(' ') + ['', ''])[:2]
            if n.isdigit():
                out[int(n)] = tuple(sorted(self.kernliste(sib, 4096)))
        return out

    def lv_kerne(self, x, k, n, pin):
        """Kerne einer libvirt-VM: so viele (vcpu), wie sie liegen (Topologie), und ob sie fest sind (vcpupin, emulatorpin).
        pin: lassen, auto (kernplan(): ganze Kerne, die schnellsten zuerst, QEMU selbst auf den anderen), aus, oder eine Liste"""
        w = self.wirt
        if pin == 'lassen' and n != k['cpus'] and k['pins']:
            pin = 'auto'                         # die alten festen Kerne passen nicht mehr
        vc = x.find('vcpu')
        if vc is None:
            vc = ET.SubElement(x, 'vcpu', placement='static')
        vc.text = str(n)
        vc.attrib.pop('current', None)
        threads = k['threads'] if k['threads'] > 0 and n % k['threads'] == 0 else 1
        if pin != 'lassen':
            ct = x.find('cputune')
            if ct is None:
                ct = ET.SubElement(x, 'cputune')
            for e in ct.findall('vcpupin') + ct.findall('emulatorpin'):
                ct.remove(e)
            plan = []
            if pin == 'auto':
                plan, threads = self.kernplan(n)
            elif pin != 'aus':
                liste = self.kernliste(pin, w.kerne)
                if not liste:
                    raise ValueError('Kerne wie 0-7 oder 2,4,6')
                plan = [liste[j % len(liste)] for j in range(n)]
                sib = self.geschwister()     # Paare von Geschwistern: dann sieht die VM sie auch so
                threads = 2 if n % 2 == 0 and all(len(sib.get(plan[j], ())) == 2 and set(sib[plan[j]]) == {plan[j], plan[j + 1]} for j in range(0, n, 2)) else 1
            for j, c in enumerate(plan):
                ct.insert(j, ET.Element('vcpupin', vcpu=str(j), cpuset=str(c)))
            rest = [c for c in range(w.kerne) if c not in plan]
            if plan and rest:
                ct.insert(len(plan), ET.Element('emulatorpin', cpuset=bereiche(rest)))
            if not len(ct) and not ct.attrib:
                x.remove(ct)
        cpu = x.find('cpu')
        if cpu is None:
            cpu = ET.SubElement(x, 'cpu', mode='host-passthrough', check='none', migratable='off')
        topo = cpu.find('topology')
        if topo is None:
            topo = ET.SubElement(cpu, 'topology')
        topo.attrib = {'sockets': '1', 'dies': '1', 'cores': str(n // threads), 'threads': str(threads)}

    def lv_platten(self, x, dev, k, a):
        """Platten einer libvirt-VM: welche bleiben (mit Controller und Cache), welche dazukommen (neu im Pool ihrer ersten Platte
        oder eine vorhandene Datei). Herausgenommene Dateien bleiben liegen. Liefert None oder eine Antwort mit Fehler."""
        vor = {'virtio': 'vd', 'sata': 'sd', 'scsi': 'sd', 'usb': 'sd', 'ide': 'hd'}
        belegt = {p['ziel'] for p in k['platten']}
        umbenennen = []
        if isinstance(a.get('platten'), list):
            soll = {p['ziel']: p for p in a['platten'] if isinstance(p, dict) and isinstance(p.get('ziel'), str)}
            if not soll and any(p['art'] == 'disk' for p in k['platten']) and not a.get('neu'):
                return {'fehler': 'Ohne Platte startet sie nicht mehr.'}
            for p in dev.findall('disk'):
                t = p.find('target')
                if p.get('device', 'disk') != 'disk' or t is None:
                    continue
                z = t.get('dev')
                if z not in soll:
                    dev.remove(p)
                    belegt.discard(z)
                    continue
                s, dr = soll[z], p.find('driver')
                if s.get('bus') in ('virtio', 'sata') and s['bus'] != t.get('bus'):
                    t.set('bus', s['bus'])
                    for ad in p.findall('address'):
                        p.remove(ad)
                    umbenennen.append(t)
                    belegt.discard(z)
                if 'cache' in s and dr is not None and s['cache'] in ('', 'none', 'writeback', 'writethrough', 'directsync', 'unsafe'):
                    if s['cache']:
                        dr.set('cache', s['cache'])
                    else:
                        dr.attrib.pop('cache', None)
                    if dr.get('io') == 'native' and dr.get('cache') not in ('none', 'directsync'):
                        dr.attrib.pop('io', None)       # natives I/O geht nur ohne den Cache des PCs
        neu_t = []
        for n, p in enumerate(a.get('neu') or [] if isinstance(a.get('neu'), list) else []):
            if not isinstance(p, dict) or n >= 8:
                continue
            bus = p.get('bus') if p.get('bus') in ('virtio', 'sata') else 'virtio'
            if p.get('datei'):                   # eine vorhandene Datei
                pfad = str(p['datei'])
                if not pfad.startswith('/') or '..' in pfad.split('/') or not os.path.exists(pfad) or os.path.isdir(pfad):
                    return {'fehler': f'Die Platte {pfad} gibt es nicht.'}
                if any(q['datei'] == pfad for q in k['platten']):
                    return {'fehler': f'{pfad} steckt schon in dieser VM.'}
                ok, t = virsh('vol-dumpxml', pfad, zeit=10)
                m = ok and re.search(r"<format type='(\w+)'", t)
                fmt = m[1] if m else bild_art(pfad)
            else:                                # eine neue, im Pool, in dem ihre erste Platte liegt
                gb = max(1, min(int(p.get('gb', 64)), 8192))
                erste = next((q['datei'] for q in k['platten'] if q['art'] == 'disk' and q['datei'].startswith('/')), '')
                ok, pool = virsh('vol-pool', erste, zeit=10) if erste else (False, '')
                pool = pool.strip() if ok and pool.strip() else 'default'
                ok, vols = virsh('vol-list', pool, zeit=10)
                da = set(z.split()[0] for z in vols.splitlines() if z.split()) if ok else set()
                name = next(f'{k["name"]}-{j}.qcow2' for j in range(1, 999) if f'{k["name"]}-{j}.qcow2' not in da)
                ok, t = virsh('vol-create-as', pool, name, f'{gb}G', '--format', 'qcow2', zeit=180)
                if not ok:
                    return {'fehler': f'Die neue Platte ließ sich im Speicher-Pool {pool} nicht anlegen: {t[:300]}'}
                ok, pfad = virsh('vol-path', '--pool', pool, name, zeit=10)
                pfad, fmt = pfad.strip(), 'qcow2'
            e = ET.SubElement(dev, 'disk', type='file', device='disk')
            ET.SubElement(e, 'driver', name='qemu', type=fmt, discard='unmap')
            ET.SubElement(e, 'source', file=pfad)
            neu_t.append(ET.SubElement(e, 'target', bus=bus))
        for t in umbenennen + neu_t:             # der naechste freie Name: vda, vdb ... / sda, sdb ...
            v = vor.get(t.get('bus'), 'sd')
            frei = next(v + c for c in 'abcdefghijklmnopqrstuvwxyz' if v + c not in belegt)
            t.set('dev', frei)
            belegt.add(frei)
        return None

    # ── Bildschirm und Draht: WebSocket <-> Anschluss von QEMU (ab: 5900 VNC, 4300 Draht) ──
    def bild(self, ws, i, ab=5900):
        vm = self.vms.get(i)
        if not vm or vm.get('lv') and (ab != 5900 or not vm.get('vnc')):
            return
        try:
            vnc = socket.create_connection(('127.0.0.1', vm['vnc']), 5) if vm.get('lv') else self.anschluss(vm, ab + vm['n'], 5)
        except OSError:
            return
        vnc.settimeout(None)
        vnc.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        if ab == 5900 and 'schirme' in vm:
            vm['schirme'] += 1

        def hoch():
            try:
                while b := vnc.recv(1 << 16):
                    ws.send(b)
            except OSError:
                pass
            try:
                ws.sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        threading.Thread(target=hoch, daemon=True).start()
        try:
            while True:
                b = ws.recv()
                if b[:1] in (b'\x04', b'\x05'):       # Taste oder Maus: jemand bedient sie gerade (maus wartet solange)
                    vm['hand'] = time.time()
                if ab == 5900 and vm.get('schritte') and b[:1] == b'\x05' and len(b) == 6:
                    vm['zeigerdraht'].zeiger(vnc, b)
                else:
                    vnc.sendall(b)
        except (OSError, ConnectionError):
            pass
        if ab == 5900 and 'schirme' in vm:
            vm['schirme'] -= 1
        vnc.close()


def frei(port):
    try:
        socket.create_connection(('127.0.0.1', port), 0.3).close()
        return False
    except OSError:
        return True


TURBO = Turbo()
RUF = Ruf(os.path.join(os.path.expanduser('~'), ORDNER, 'ruf'))   # die Listen fuer den Ruf (Whitelist, Sperrlisten) liegen auf diesem PC


def handle(h, origin, websocket):
    """/netz/turbo/... fuer vmnetz.handle (Herkunft ist dort schon geprueft). websocket(h) -> WebSocket"""
    teile = urllib.parse.urlsplit(h.path)
    was, frage = teile.path[len('/netz/turbo/'):], dict(urllib.parse.parse_qsl(teile.query))
    if was in ('bild', 'draht') and h.headers.get('Upgrade', '').lower() == 'websocket':
        TURBO.bild(websocket(h), frage.get('id', ''), 5900 if was == 'bild' else 4300)
        return

    def kopf(code, n, art='application/octet-stream'):
        h.send_response(code)
        for k, v in (('Content-Type', art), ('Content-Length', str(n)), ('Cache-Control', 'no-store'),
                     ('Access-Control-Allow-Origin', origin or 'null'), ('Access-Control-Allow-Private-Network', 'true'),
                     ('Access-Control-Allow-Methods', 'GET, POST'), ('Access-Control-Allow-Headers', 'content-type'),
                     ('Cross-Origin-Resource-Policy', 'cross-origin')):
            h.send_header(k, v)
        h.end_headers()

    if h.command == 'OPTIONS':
        out = {}
    elif was == 'datei' and h.command == 'GET':
        return TURBO.datei_raus(h, frage, kopf)
    elif was == 'datei' and h.command == 'POST':
        out = TURBO.datei_rein(h, frage)
    elif was == 'probe' and h.command == 'POST':      # die Analyse-VM: ein Programm ausfuehren und aufzeichnen
        out = TURBO.analyse_los(h, frage)
    elif was == 'ablage' and h.command == 'POST':    # die Analyse-VM: vom PC eingefuegt (bis 1 MB Text, darum nicht unten)
        try:
            out = TURBO.ablage_rein(json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 6 << 20)) or b'{}'))
        except ValueError:
            out = {'fehler': 'Der Text kam nicht an.'}
    elif was == 'ablage':
        out = TURBO.ablage_raus(frage.get('id', ''), int(frage['n']) if str(frage.get('n', '')).isdigit() else 0)
    elif was == 'zeiger':                             # die Analyse-VM: welche Form ihr Mauszeiger hat (wartet, bis sie wechselt)
        out = TURBO.zeiger_stand(frage.get('id', ''), int(frage['n']) if str(frage.get('n', '')).isdigit() else 0)
    elif was == 'analyse':
        out = TURBO.analyse_stand(frage.get('id', ''), int(frage['ab']) if str(frage.get('ab', '')).isdigit() else 0)
    elif was == 'ruf' and h.command == 'POST':        # Ruf von Namen und Adressen (Whitelist, Sperrlisten, Land, Netzbetreiber)
        try:
            d = json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 1 << 20)) or b'{}')
            out = RUF.pruefe([str(k) for k in d.get('keys', [])][:4000])
        except (ValueError, AttributeError):
            out = {'fehler': 'Falsche Anfrage.'}
    elif was == 'rufliste' and h.command == 'POST':   # die eigene Whitelist und Sperrliste, Listen neu holen
        try:
            d = json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 2 << 20)) or b'{}')
        except ValueError:
            d = {}
        if d.get('was') == 'neu':
            RUF.vorbereiten(neu=True)
            out = RUF.liste()
        elif d.get('was') == 'dazu':
            out = RUF.dazu(d.get('liste'), d.get('eintrag', ''))
        elif d.get('was') == 'eigen':
            falsch = RUF.eigene_setzen(*(d.get(k) if isinstance(d.get(k), list) else None for k in ('weiss', 'schwarz')))
            out = {**RUF.liste(), 'falsch': falsch}
        else:
            out = {'fehler': 'Falsche Anfrage.'}
    elif was == 'rufliste':
        out = RUF.liste()
    elif was == 'analysen':                            # die Berichte frueherer Laeufe der Analyse-VM
        out = TURBO.analysen_liste(frage.get('id', ''))
    elif was == 'analysesoft':                         # was in der Analyse-VM installiert ist
        out = TURBO.analysesoft(frage.get('id', ''))
    elif was == 'analysedatei':                        # ein Bericht (JSON) oder Mitschnitt (pcap) daraus
        name = frage.get('datei', '')
        b = TURBO.analyse_datei(frage.get('id', ''), frage.get('nr', ''), name)
        if b is None:
            return kopf(404, 0)
        kopf(200, len(b), 'application/json' if name.endswith('.json') else 'text/plain' if name.endswith('.log') else 'application/vnd.tcpdump.pcap')
        h.wfile.write(b)
        return
    elif was == 'analysebild':
        b = TURBO.analyse_bild(frage.get('id', ''), frage.get('nr', ''), frage.get('n', ''))
        if b is None:
            return kopf(404, 0)
        kopf(200, len(b), 'image/png')
        h.wfile.write(b)
        return
    elif was == 'last':
        out = TURBO.last()
    elif was == 'info':
        out = TURBO.info(frage.get('neu') == '1')
    elif was == 'iso' and h.command == 'POST':
        out = TURBO.hochladen(h, frage.get('name', 'eigen.iso'))
    elif was == 'foto' and h.command == 'GET':
        b = TURBO.foto(frage.get('id', ''))
        if b is None:
            return kopf(404, 0)
        kopf(200, len(b), 'image/png')
        h.wfile.write(b)
        return
    elif was == 'aktualisieren' and h.command == 'POST':
        try:
            d = json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 4096)) or b'{}')
        except ValueError:
            d = {}
        kann, grund = selbst_aktualisieren(int(d.get('mindestens') or 0) if str(d.get('mindestens', '')).isdigit() else 0)
        body = json.dumps({'ok': kann} if kann else {'fehler': grund}).encode()
        kopf(200, len(body), 'application/json')
        h.wfile.write(body)
        h.wfile.flush()
        if kann:
            threading.Timer(0.5, neu_starten).start()
        return
    elif was == 'beenden' and h.command == 'POST' and TURBO.start_art()['beenden']:
        body = b'{"ok": "beendet"}'                 # die VMs laufen weiter, ein neues Hilfsprogramm nimmt sie auf (finden())
        kopf(200, len(body), 'application/json')
        h.wfile.write(body)
        h.wfile.flush()
        threading.Timer(0.5, lambda: os._exit(0)).start()
        return
    elif h.command == 'POST' and was in ('laden', 'start', 'stopp', 'weg', 'ports', 'router', 'netz', 'tor', 'werkzeug', 'libvirt', 'platten', 'analysesteuer', 'analyseneu', 'bildgroesse', 'spielmaus', 'direkt', 'analysepro', 'wege', 'berichtweg', 'laufwerk', 'medium'):
        try:
            d = json.loads(h.rfile.read(min(int(h.headers.get('Content-Length', 0)), 16384)) or b'{}')
        except ValueError:
            d = {}
        try:
            out = {'ok': TURBO.holen_los(d.get('art'))} if was == 'laden' else getattr(TURBO, was)(d)
        except Exception as e:            # die Seite bekommt einen Fehler statt einer abgerissenen Verbindung
            out = {'fehler': f'Im Hilfsprogramm ging etwas schief: {type(e).__name__}: {e}'[:400]}
    else:
        h.send_error(404)
        return
    body = json.dumps(out).encode()
    kopf(200, len(body), 'application/json')
    h.wfile.write(body)
