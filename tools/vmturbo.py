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
  POST start  {"id", "mem", "cpus", "platte", "iso", "profil", "bild", "basis", "cmdline", "fluechtig", "daten", "karte", "hw"}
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
import base64, gzip, hashlib, http.client, io, json, os, queue, re, secrets, shutil, socket, struct, ssl, subprocess, sys, tarfile, threading, time, urllib.parse, urllib.request, zipfile, zlib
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
WERKZEUGE = 14
# Woher es sich eine neue Fassung holt (selbst_aktualisieren): dieselben Dateien, die der Einrichte-Befehl der Seite laedt.
# GLAPPA_NEU_VON=http://...tools/ nimmt zum Testen eine andere Quelle.
NEU_VON = tuple(u for u in [os.environ.get('GLAPPA_NEU_VON', '')] if re.fullmatch(r'https?://[\w.:-]+/[\w./-]*/', u)) or \
    ('https://home.glappa.de/tools/', 'https://raw.githubusercontent.com/glappa/glappa-site/main/tools/')
BASEN, FLUECHTIG = ('glappa64', 'privat64'), ('privat64',)   # fluechtig: hinterlaesst auf diesem PC nichts
ROUTER = ('torweg',)                    # der Tor-Router der VMs (torweg_an): liegt wie die Grundplatten in basis/
ZITTERN = 50                            # ms, so lange haelt der Filter jedes Paket der anonymen VM hoechstens zurueck (FILTER)
# Grundplatten zum Herunterladen, gebaut mit _docker/glappa-turbo und _docker/glappa-privat: Fassung, SHA-256 des Archivs, MB
FERTIG_VON = 'https://github.com/glappa/glappa-site/releases/download/grundplatten-2026-12-14/'
FERTIG = {'glappa64': ('239f4dc2c24a', '7f7ccff82e29281a6a68187b328b884cb92a75d4778a1650ef02bada40bbdb42', 418),
          'privat64': ('caddf3b2967b', '256b9ae7a249f4925cf562b6a6996fe4e915f9182003f14c19a92df2cff7d3c1', 444),
          # der Tor-Router der VMs (_docker/glappa-torweg, torweg_an): 26 MB, kommt erst, wenn eine VM ueber Tor soll
          'torweg': ('028fa1b701d7', '31940075aa87480a3370321469d47c8c384a4a3ee312cbf23fa49f72d8c7c22c', 25),
          # unser QEMU (_docker/glappa-qemu): zeichnet auf der Grafikkarte, Bild bis 240 Hz, viel Bewegung als H.264
          'qemu': ('d05d13f2c96f', '9de80a59067989cab0c1089f1fc76454ecd4f8894d90383f2ab2a931342cf3c4', 24)}
# Treiber fuer Windows-VMs: virtio-win vom Fedora-Projekt (Platte, Netz, Ballon ...). Es veroeffentlicht fuer das ISO keine
# Pruefsumme, darum steht hier die einer festen Fassung: am 15.12.2026 ueber HTTPS von fedorapeople.org geladen und gemessen.
# Neue Fassung: aus archive-virtio/ laden, sha256sum, Name, Summe, MB und Adresse hier eintragen.
TREIBER = ('virtio-win-0.1.302.iso', '303f7ae40dad495d6ae474fdc571df58958a4dbc5c37a522d80f9a203867949d', 837,
           'https://fedorapeople.org/groups/virt/virtio-win/direct-downloads/archive-virtio/virtio-win-0.1.302-1/virtio-win-0.1.302.iso')
# Windows-VMs mit KVM: Hyper-V-Optimierungen (wie <hyperv> im Virtual Machine Manager), dazu sieht Windows kein KVM (kvm=off, eigener
# Hersteller): manche Treiber (aeltere von NVIDIA) und Anti-Cheat-Programme verweigern sich sonst in einer VM.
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
# aufzeichnet, was sie tun (Turbo.analyse_los). Windows 11 Enterprise Evaluation von Microsoft (laeuft 90 Tage ohne Schluessel,
# danach mit eigener Lizenz weiter oder neu aufsetzen), am 20.12.2026 ueber HTTPS von Microsoft geladen und gemessen.
WINDOWS_EVAL = ('win11-enterprise-eval-26h2-de.iso', 'd67c5606ab6ab3f2c7a7d3eb7c66387d03714427236fd5930e3734d50716d9df', 7900,
                'https://software-static.download.prss.microsoft.com/dbazure/26300.9457.260913-1737.26h2_ge_release_svc_refresh_CLIENTENTERPRISEEVAL_OEMRET_x64FRE_de-de.iso')
# Werkzeuge von Microsoft (Sysinternals), holt das Hilfsprogramm beim Einrichten und legt sie auf die Antwort-CD
ANALYSE_WERKZEUGE = (('https://download.sysinternals.com/files/Sysmon.zip', 'Sysmon64.exe'),
                     ('https://download.sysinternals.com/files/ProcessMonitor.zip', 'Procmon64.exe'))
# Die Antwortdatei der Analyse-VM: alles beantwortet (Deutsch, Platte ganz, Edition 1, lokales Konto "Analyse" ohne Passwort,
# angemeldet), BIOS statt UEFI und ohne TPM (dann gehen Schnappschuesse mit Arbeitsspeicher, also schnelles Zuruecksetzen). Die
# Platte haengt an SATA: das Setup braucht dafuer keinen Treiber. Treiber schon im Setup (PnpCustomizationsWinPE, offlineServicing)
# liessen das neue Setup von Windows 11 26H2 mit 0x80070103 - 0x40031 abbrechen. Die virtio-Treiber (Netz, Anschluss des Agents)
# kommen in specialize (pnputil) und am Ende (SetupComplete). Bei der ersten Anmeldung laeuft ANALYSE_EINRICHTEN von der CD.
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
        <InstallFrom><MetaData wcm:action="add"><Key>/IMAGE/INDEX</Key><Value>1</Value></MetaData></InstallFrom>
        <InstallTo><DiskID>0</DiskID><PartitionID>1</PartitionID></InstallTo>
      </OSImage></ImageInstall>
      <UserData><AcceptEula>true</AcceptEula><FullName>Analyse</FullName><Organization>Glappa</Organization></UserData>
      <RunSynchronous>{befehle}
      </RunSynchronous>
    </component>
  </settings>
  <settings pass="specialize">
    <component name="Microsoft-Windows-Deployment" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <RunSynchronous>
        <RunSynchronousCommand wcm:action="add"><Order>1</Order><Path>cmd /c for %d in (C D E F G H I J K) do @for %n in (NetKVM Balloon vioserial viorng vioinput pvpanic qemufwcfg viogpudo) do @for %v in (w10 w11) do @if exist %d:\\%n\\%v\\amd64 pnputil /add-driver %d:\\%n\\%v\\amd64\\*.inf /install</Path></RunSynchronousCommand>
        <RunSynchronousCommand wcm:action="add"><Order>2</Order><Path>cmd /c mkdir %WINDIR%\\Setup\\Scripts 2&gt;nul &amp; for %d in (C D E F G H I J K) do @if exist %d:\\glappa-treiber.cmd copy /y %d:\\glappa-treiber.cmd %WINDIR%\\Setup\\Scripts\\SetupComplete.cmd</Path></RunSynchronousCommand>
        <RunSynchronousCommand wcm:action="add"><Order>3</Order><Path>reg add HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\OOBE /v BypassNRO /t REG_DWORD /d 1 /f</Path></RunSynchronousCommand>
      </RunSynchronous>
    </component>
    <component name="Microsoft-Windows-Shell-Setup" processorArchitecture="amd64" publicKeyToken="31bf3856ad364e35" language="neutral" versionScope="nonSxS">
      <ComputerName>ANALYSE-PC</ComputerName><TimeZone>W. Europe Standard Time</TimeZone>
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
        <Name>Analyse</Name><DisplayName>Analyse</DisplayName><Group>Administrators</Group><Password><Value></Value><PlainText>true</PlainText></Password>
      </LocalAccount></LocalAccounts></UserAccounts>
      <AutoLogon><Enabled>true</Enabled><Username>Analyse</Username><Password><Value></Value><PlainText>true</PlainText></Password><LogonCount>9999999</LogonCount></AutoLogon>
      <FirstLogonCommands>
        <SynchronousCommand wcm:action="add"><Order>1</Order><CommandLine>cmd /c for %d in (D E F G H I J K) do @if exist %d:\\glappa-einrichten.ps1 powershell -NoProfile -ExecutionPolicy Bypass -File %d:\\glappa-einrichten.ps1</CommandLine><RequiresUserInput>false</RequiresUserInput></SynchronousCommand>
      </FirstLogonCommands>
    </component>
  </settings>
</unattend>
'''
ANALYSE_EINRICHTEN = r'''# Glappa-Analyse: richtet die Windows-Analyse-VM einmal ein, bei der ersten Anmeldung (FirstLogonCommands der Antwort-CD).
# Kopiert Sysmon, Process Monitor und den Agent von der CD nach C:\Glappa, installiert Sysmon mit den Regeln (alles
# aufzeichnen, gefiltert wird im Bericht), macht Platz im Ereignisprotokoll, laesst Windows Defender keine Proben an
# Microsoft schicken und die Probenordner in Ruhe, schaltet Windows Update und den Ruhezustand ab und startet den Agent.
$ErrorActionPreference = 'Continue'
$cd = (Get-PSDrive -PSProvider FileSystem | Where-Object { Test-Path "$($_.Root)glappa-agent.ps1" } | Select-Object -First 1).Root
$o = 'C:\Glappa'
New-Item -ItemType Directory -Force -Path $o, 'C:\Analyse' | Out-Null
Start-Transcript -Path "$o\einrichten.log" -Append | Out-Null
foreach ($f in 'Sysmon64.exe', 'Procmon64.exe', 'glappa-agent.ps1', 'glappa-sysmon.xml') { Copy-Item "$cd$f" $o -Force }
& "$o\Sysmon64.exe" -accepteula -i "$o\glappa-sysmon.xml"
wevtutil sl Microsoft-Windows-Sysmon/Operational /ms:1073741824
# Defender: keine Proben an Microsoft, die Probenordner nicht anfassen. Echtzeitschutz aus, soweit Windows das zulaesst
# (mit Manipulationsschutz nicht: dann bleibt er an, und der Bericht zeigt, was Defender getan hat).
try { Set-MpPreference -SubmitSamplesConsent 2 -MAPSReporting 0 -ErrorAction Stop } catch { }
try { Add-MpPreference -ExclusionPath 'C:\Analyse', $o -ErrorAction Stop } catch { }
try { Set-MpPreference -DisableRealtimeMonitoring $true -ErrorAction Stop } catch { }
# Kein Windows Update (es holte Gigabytes, auch ueber Tor), kein Ruhezustand, kein Bildschirmschoner
foreach ($s in 'wuauserv', 'UsoSvc', 'WaaSMedicSvc') { Stop-Service $s -Force -ErrorAction SilentlyContinue; Set-Service $s -StartupType Disabled -ErrorAction SilentlyContinue }
New-Item 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Force | Out-Null
Set-ItemProperty 'HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU' -Name NoAutoUpdate -Value 1 -Type DWord
powercfg /change standby-timeout-ac 0; powercfg /change monitor-timeout-ac 0; powercfg /hibernate off
# Dateiendungen zeigen (wie in einer Sandbox ueblich)
Set-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced' -Name HideFileExt -Value 0
# Der Agent: bei jeder Anmeldung, mit vollen Rechten (Procmon braucht seinen Treiber, Sysmon-Protokoll leeren)
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File $o\glappa-agent.ps1"
$t = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$e = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'Glappa-Analyse' -Action $a -Trigger $t -Settings $e -RunLevel Highest -User $env:USERNAME -Force | Out-Null
Stop-Transcript | Out-Null
Start-ScheduledTask -TaskName 'Glappa-Analyse'
'''
ANALYSE_AGENT = r'''# Glappa-Analyse: der Agent in der Windows-Analyse-VM (tools/vmturbo.py, Turbo.analyse). Er laeuft bei der Anmeldung als
# Administrator (Aufgabe "Glappa-Analyse") und spricht ueber den virtio-Anschluss glappa.analyse mit dem Hilfsprogramm,
# zeilenweise:
#   herein: PING | ZEIT <unix> | PROBE <name> <sekunden>, dann die Datei in Base64-Zeilen, dann ENDE
#           AGENT, dann eine neue Fassung dieses Skripts in Base64-Zeilen, dann ENDE: er ersetzt sich und startet neu
#   hinaus: BEREIT <fassung> | PONG <fassung> | SCHRITT <text> | BERICHT, dann der Bericht (JSON) in Base64-Zeilen, dann ENDE |
#           FEHLER <text>
# Der Bericht: alles, was das Programm und die Prozesse, die es gestartet hat, getan haben, aus Sysmon (Prozesse, Dateien,
# Registry, Verbindungen, DNS, Eingriffe in andere Prozesse) und Process Monitor (jeder Aufruf ans System). Danach setzt das
# Hilfsprogramm die VM auf ihren sauberen Stand zurueck (Schnappschuss "sauber").
$ErrorActionPreference = 'Continue'
$Fassung = 2
$Ordner = 'C:\Glappa'
$Proben = 'C:\Analyse'
New-Item -ItemType Directory -Force -Path $Proben | Out-Null

Add-Type -TypeDefinition @"
using System; using System.IO; using System.Runtime.InteropServices; using Microsoft.Win32.SafeHandles;
public static class GlappaAnschluss {
    [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern SafeFileHandle CreateFile(string name, uint zugriff, uint teilen, IntPtr sa, uint art, uint flags, IntPtr vorlage);
    public static FileStream Auf(string name) {
        SafeFileHandle h = CreateFile(name, 0xC0000000, 0, IntPtr.Zero, 3, 0, IntPtr.Zero);
        if (h.IsInvalid) return null;
        return new FileStream(h, FileAccess.ReadWrite, 1, false);
    }
}
"@

$script:Strom = $null
function Zeile([string]$t) {
    $b = [Text.Encoding]::UTF8.GetBytes($t + "`n")
    $script:Strom.Write($b, 0, $b.Length); $script:Strom.Flush()
}
function Lies {
    $buf = New-Object System.Collections.Generic.List[byte]
    while ($true) {
        # Ist das Hilfsprogramm nicht verbunden, meldet der Anschluss einen Fehler (1450): dann einfach weiter warten
        try { $x = $script:Strom.ReadByte() } catch { Start-Sleep -Milliseconds 500; continue }
        if ($x -lt 0) { if ($buf.Count) { break }; Start-Sleep -Milliseconds 200; continue }
        if ($x -eq 10) { break }
        if ($x -ne 13) { $buf.Add([byte]$x) }
    }
    [Text.Encoding]::UTF8.GetString($buf.ToArray())
}

# Die Felder eines Sysmon-Ereignisses als Tabelle
function Felder($e) {
    $x = [xml]$e.ToXml(); $d = @{ id = $e.Id; zeit = $e.TimeCreated.ToUniversalTime().ToString('o') }
    foreach ($p in $x.Event.EventData.Data) { $d[$p.Name] = $p.'#text' }
    $d
}

function Analyse([string]$probe, [int]$sekunden) {
    $start = (Get-Date).AddSeconds(-1)
    Zeile 'SCHRITT Aufzeichnung startet'
    wevtutil cl Microsoft-Windows-Sysmon/Operational
    Remove-Item "$Ordner\pm.pml", "$Ordner\pm.csv" -ErrorAction SilentlyContinue
    Start-Process "$Ordner\Procmon64.exe" -ArgumentList '/AcceptEula', '/Quiet', '/Minimized', '/BackingFile', "$Ordner\pm.pml" | Out-Null
    Start-Sleep -Seconds 4
    Zeile "SCHRITT Programm laeuft ($sekunden s)"
    $p = $null; $fehler = ''
    try { $p = Start-Process -FilePath $probe -WorkingDirectory $Proben -PassThru -ErrorAction Stop } catch { $fehler = $_.Exception.Message }
    Start-Sleep -Seconds $sekunden
    Zeile 'SCHRITT Aufzeichnung endet, Bericht entsteht'
    Start-Process "$Ordner\Procmon64.exe" -ArgumentList '/Terminate' -Wait | Out-Null
    Start-Sleep -Seconds 2
    Start-Process "$Ordner\Procmon64.exe" -ArgumentList '/AcceptEula', '/Quiet', '/OpenLog', "$Ordner\pm.pml", '/SaveAs', "$Ordner\pm.csv" -Wait | Out-Null

    # Sysmon: alle Ereignisse seit dem Start, dann der Baum der Prozesse, die auf das Programm zurueckgehen
    $alle = @(Get-WinEvent -FilterHashtable @{ LogName = 'Microsoft-Windows-Sysmon/Operational'; StartTime = $start } -ErrorAction SilentlyContinue | Sort-Object RecordId | ForEach-Object { Felder $_ })
    $neu = @($alle | Where-Object { $_.id -eq 1 })
    # Nicht jedes Ereignis hat eine Prozess-Kennung: ein Schluessel $null bricht in PowerShell ab, darum immer ueber drin
    $baum = @{}
    $drin = { param($g) [bool]($g -and $baum.ContainsKey($g)) }
    $wurzel = $neu | Where-Object { $_.Image -eq $probe } | Select-Object -First 1
    if ($wurzel -and $wurzel.ProcessGuid) { $baum[$wurzel.ProcessGuid] = $true }
    do {
        $mehr = $false
        foreach ($e in $neu) { if ($e.ProcessGuid -and -not (& $drin $e.ProcessGuid) -and (& $drin $e.ParentProcessGuid)) { $baum[$e.ProcessGuid] = $true; $mehr = $true } }
    } while ($mehr)
    $imBaum = { param($e) (& $drin $e.ProcessGuid) -or (& $drin $e.SourceProcessGuid) }
    $pids = @{}
    foreach ($e in $neu) { if ((& $drin $e.ProcessGuid) -and $e.ProcessId) { $pids[[int]$e.ProcessId] = $true } }
    if ($p) { $pids[$p.Id] = $true }

    $prozesse = @($neu | ForEach-Object { [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; eltern = $_.ParentProcessId; guid = $_.ProcessGuid; elternguid = $_.ParentProcessGuid
        bild = $_.Image; befehl = $_.CommandLine; benutzer = $_.User; stufe = $_.IntegrityLevel; hashes = $_.Hashes; firma = $_.Company; beschreibung = $_.Description
        elternbild = $_.ParentImage; vomprogramm = (& $drin $_.ProcessGuid) } })
    $ende = @($alle | Where-Object { $_.id -eq 5 -and (& $drin $_.ProcessGuid) } | ForEach-Object { [ordered]@{ zeit = $_.zeit; pid = $_.ProcessId; bild = $_.Image } })
    $dateien = @($alle | Where-Object { $_.id -in 2, 11, 15, 23, 26 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = @{ 2 = 'Zeitstempel geaendert'; 11 = 'angelegt'; 15 = 'Datenstrom'; 23 = 'geloescht'; 26 = 'geloescht' }[[int]$_.id]
                    pfad = $_.TargetFilename; prozess = $_.Image; hashes = $_.Hashes } })
    $registry = @($alle | Where-Object { $_.id -in 12, 13, 14 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = $_.EventType; schluessel = $_.TargetObject; wert = $_.Details; neu = $_.NewName; prozess = $_.Image } })
    $verbindungen = @($alle | Where-Object { $_.id -eq 3 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; protokoll = $_.Protocol; ziel = $_.DestinationIp; name = $_.DestinationHostname; port = $_.DestinationPort; prozess = $_.Image } })
    $dns = @($alle | Where-Object { $_.id -eq 22 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; frage = $_.QueryName; antwort = $_.QueryResults; status = $_.QueryStatus; prozess = $_.Image } })
    $eingriffe = @($alle | Where-Object { $_.id -in 8, 10, 25 -and (& $imBaum $_) } | ForEach-Object {
        [ordered]@{ zeit = $_.zeit; art = @{ 8 = 'Thread in fremdem Prozess'; 10 = 'Zugriff auf Prozess'; 25 = 'Prozess manipuliert' }[[int]$_.id]
                    von = $(if ($_.SourceImage) { $_.SourceImage } else { $_.Image }); ziel = $_.TargetImage; rechte = $_.GrantedAccess; startfunktion = $_.StartFunction } })
    $pipes = @($alle | Where-Object { $_.id -in 17, 18 -and (& $imBaum $_) } | ForEach-Object { [ordered]@{ zeit = $_.zeit; pipe = $_.PipeName; prozess = $_.Image } })
    $wmi = @($alle | Where-Object { $_.id -in 19, 20, 21 } | ForEach-Object { [ordered]@{ zeit = $_.zeit; art = $_.EventType; name = $_.Name; ziel = $_.Destination; befehl = $_.Query } })

    # Process Monitor: jeder Aufruf der Prozesse aus dem Baum (Datei, Registry, Netz, Prozesse, Threads, Module)
    $aufrufe = @(); $zaehlung = [ordered]@{}
    if (Test-Path "$Ordner\pm.csv") {
        foreach ($z in Import-Csv "$Ordner\pm.csv") {
            if (-not $z.PID -or -not $z.Operation -or -not $pids.ContainsKey([int]$z.PID)) { continue }
            $zaehlung[$z.Operation] = 1 + [int]$zaehlung[$z.Operation]
            if ($aufrufe.Count -lt 3000) { $aufrufe += [ordered]@{ zeit = $z.'Time of Day'; prozess = $z.'Process Name'; pid = $z.PID; aufruf = $z.Operation; pfad = $z.Path; ergebnis = $z.Result; mehr = $z.Detail } }
        }
    }
    $datei = Get-Item $probe -ErrorAction SilentlyContinue
    [ordered]@{
        fassung = $Fassung; probe = [ordered]@{ name = (Split-Path $probe -Leaf); pfad = $probe; groesse = $(if ($datei) { $datei.Length } else { 0 })
            sha256 = (Get-FileHash $probe -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash; md5 = (Get-FileHash $probe -Algorithm MD5 -ErrorAction SilentlyContinue).Hash
            gestartet = [bool]$p; fehler = $fehler; pid = $(if ($p) { $p.Id } else { 0 }) }
        start = $start.ToUniversalTime().ToString('o'); ende = (Get-Date).ToUniversalTime().ToString('o'); sekunden = $sekunden
        windows = (Get-CimInstance Win32_OperatingSystem).Caption + ' ' + [Environment]::OSVersion.Version
        prozesse = $prozesse; beendet = $ende; dateien = $dateien; registry = $registry; verbindungen = $verbindungen; dns = $dns
        eingriffe = $eingriffe; pipes = $pipes; wmi = $wmi; aufrufe = $aufrufe; aufrufzahlen = $zaehlung; sysmonereignisse = $alle.Count
    }
}

# Den Anschluss oeffnen (nach dem Zuruecksetzen auf "sauber" ist er schon offen und bleibt es)
while (-not $script:Strom) {
    $script:Strom = [GlappaAnschluss]::Auf('\\.\Global\glappa.analyse')
    if (-not $script:Strom) { Start-Sleep -Seconds 2 }
}
Zeile "BEREIT $Fassung"
while ($true) {
    try {
        $z = Lies
        if ($z -eq 'PING') { Zeile "PONG $Fassung"; continue }
        if ($z -like 'ZEIT *') { Set-Date -Date ([DateTimeOffset]::FromUnixTimeSeconds([long]$z.Substring(5)).LocalDateTime) | Out-Null; Zeile "PONG $Fassung"; continue }
        if ($z -eq 'AGENT') {                     # eine neue Fassung von mir: speichern, neu starten, dieser hier geht
            $sb = New-Object Text.StringBuilder
            while (($l = Lies) -ne 'ENDE') { [void]$sb.Append($l) }
            [IO.File]::WriteAllBytes("$Ordner\glappa-agent.ps1", [Convert]::FromBase64String($sb.ToString()))
            $script:Strom.Close()
            Start-Process powershell.exe -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-WindowStyle', 'Hidden', '-File', "$Ordner\glappa-agent.ps1"
            exit
        }
        if ($z -like 'PROBE *') {
            $t = $z.Split(' '); $name = [IO.Path]::GetFileName($t[1]); $sek = [Math]::Max(10, [Math]::Min(900, [int]$t[2]))
            $sb = New-Object Text.StringBuilder
            while (($l = Lies) -ne 'ENDE') { [void]$sb.Append($l) }
            $pfad = Join-Path $Proben $name
            [IO.File]::WriteAllBytes($pfad, [Convert]::FromBase64String($sb.ToString()))
            Unblock-File $pfad -ErrorAction SilentlyContinue
            $bericht = Analyse $pfad $sek | ConvertTo-Json -Depth 6 -Compress
            $b64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($bericht))
            Zeile 'BERICHT'
            for ($i = 0; $i -lt $b64.Length; $i += 4096) { Zeile $b64.Substring($i, [Math]::Min(4096, $b64.Length - $i)) }
            Zeile 'ENDE'
        }
    } catch { try { Zeile ('FEHLER ' + ($_.Exception.Message -replace '\s+', ' ')) } catch { } }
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
pcap = [None]
def merk(paket):
    with schreib:
        if pcap[0]:
            t = time.time()
            pcap[0].write(struct.pack('<IIII', int(t), int(t % 1 * 1e6), len(paket), len(paket)) + paket)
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
    weiter(c, u)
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


def torweg(datei, gw):
    """Alles ueber Tor (Turbo.torweg_an im Hilfsprogramm): in DATEI steht, wo der Tor-Router der VM lauscht (gw, ein Netz wie
    -netdev stream: 4 Bytes Laenge, dann das Paket) und wo QEMU dem Filter gibt, was ihr NAT der VM schickt, und von ihm
    nimmt, was die VM bekommt (ab, ein: filter-redirector auf queue=tx). Solange es die Datei gibt, gehen die Pakete der VM an
    den Router statt an QEMUs NAT (gw[0]), was von dort kommt, an die VM, und was QEMUs NAT ihr schickt, faellt weg. Der
    Router spielt QEMUs Netz mit denselben Adressen: die VM merkt nichts vom Umschalten, nur offene Verbindungen reissen ab."""
    an = None
    while True:
        try:
            with open(datei) as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = None
        if an and (not d or any(s.fileno() < 0 for s in an)):
            gw[0] = None
            for s in an:
                s.close()
            an = None
        if d and not an:
            teile = [verbinden(str(d[k])) for k in ('gw', 'ab', 'ein')]
            if all(teile):
                an = teile
                g, a, e = teile

                def zur_vm():
                    try:
                        while b := g.recv(1 << 18):
                            e.sendall(b)
                    except OSError:
                        pass
                    g.close()

                def weg_damit():
                    try:
                        while a.recv(1 << 18):
                            pass
                    except OSError:
                        pass
                    a.close()
                threading.Thread(target=zur_vm, daemon=True).start()
                threading.Thread(target=weg_damit, daemon=True).start()
                gw[0] = g
            else:
                for s in teile:
                    if s:
                        s.close()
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
    gw = [None]                                                 # solange alles ueber Tor geht: der Router der VM (torweg)
    if tor:
        threading.Thread(target=torweg, args=(tor, gw), daemon=True).start()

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
            if gut and gw[0]:
                try:
                    gw[0].sendall(zum_router(gut))
                except OSError:
                    pass
            elif gut and menge[0] < 32 << 20:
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


def mitschnitt_lesen(pfad, gast='10.0.2.'):
    """Was im Mitschnitt (pcap, Ethernet) einer Analyse steht: DNS-Fragen und -Antworten, Verbindungen (TCP, UDP) mit Bytes,
    Webseiten (HTTP: Methode, Host, Pfad; HTTPS: Name aus dem TLS-Hallo). Von der VM aus gesehen (ihre Adressen 10.0.2.x)."""
    dns, verb, web = {}, {}, []
    try:
        b = open(pfad, 'rb').read()
    except OSError:
        return {'dns': [], 'verbindungen': [], 'web': [], 'pakete': 0}
    if len(b) < 24 or b[:4] != b'\xd4\xc3\xb2\xa1':
        return {'dns': [], 'verbindungen': [], 'web': [], 'pakete': 0}

    def name(d, o, tiefe=0):              # ein DNS-Name, auch mit Verweisen
        teile = []
        while o < len(d) and tiefe < 20:
            n = d[o]
            if n == 0:
                return '.'.join(teile), o + 1
            if n & 0xc0 == 0xc0:
                if o + 1 >= len(d):
                    break
                return '.'.join(teile + [name(d, ((n & 0x3f) << 8) | d[o + 1], tiefe + 1)[0]]).strip('.'), o + 2
            teile.append(d[o + 1:o + 1 + n].decode('latin-1')); o += 1 + n
        return '.'.join(teile), o
    o, pakete = 24, 0
    while o + 16 <= len(b):
        ts, _, n, _ = struct.unpack_from('<IIII', b, o)
        f = b[o + 16:o + 16 + n]
        o += 16 + n
        pakete += 1
        if len(f) < 34:
            continue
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
            continue
        # von der VM: ihre Adresse (per DHCP ab 10.0.2.15), nicht Router, DNS, Ordner (10.0.2.2 bis .4), die im selben Netz liegen
        raus = q.startswith(gast) and int(q.rsplit('.', 1)[1]) >= 15 or q.startswith('fec0:') and not q.startswith('fec0::')
        fern, eigen = (z, q) if raus else (q, z)
        if proto not in (6, 17) or len(f) < l4 + 8:
            continue
        sp, dp = struct.unpack_from('>HH', f, l4)
        fport = dp if raus else sp
        if proto == 17:
            nutz = f[l4 + 8:]
            if fport == 53 and len(nutz) > 12:
                try:
                    fragen = struct.unpack_from('>H', nutz, 4)[0]
                    nm, p2 = name(nutz, 12)
                    qt = struct.unpack_from('>H', nutz, p2)[0] if p2 + 2 <= len(nutz) else 0
                    e = dns.setdefault(nm.lower(), {'name': nm.lower(), 'typen': set(), 'antworten': set(), 'zeit': ts, 'server': fern})
                    e['typen'].add({1: 'A', 28: 'AAAA', 5: 'CNAME', 15: 'MX', 16: 'TXT', 33: 'SRV', 65: 'HTTPS'}.get(qt, str(qt)))
                    if not raus and nutz[2] & 0x80:            # Antwort: die Adressen darin
                        p3, an = p2 + 4, struct.unpack_from('>H', nutz, 6)[0]
                        for _ in range(min(an, 30)):
                            _, p3 = name(nutz, p3)
                            if p3 + 10 > len(nutz):
                                break
                            at, _, _, rl = struct.unpack_from('>HHIH', nutz, p3)
                            r = nutz[p3 + 10:p3 + 10 + rl]
                            if at == 1 and rl == 4:
                                e['antworten'].add(socket.inet_ntoa(r))
                            elif at == 28 and rl == 16:
                                e['antworten'].add(socket.inet_ntop(socket.AF_INET6, r))
                            elif at == 5:
                                e['antworten'].add(name(nutz, p3 + 10)[0])
                            p3 += 10 + rl
                    del fragen
                except (struct.error, IndexError, ValueError):
                    pass
                continue
            v = verb.setdefault(('UDP', fern, fport), {'protokoll': 'UDP', 'ziel': fern, 'port': fport, 'raus': 0, 'rein': 0, 'pakete': 0, 'zeit': ts})
            v['raus' if raus else 'rein'] += len(nutz); v['pakete'] += 1
            continue
        th = (f[l4 + 12] >> 4) * 4
        fl = f[l4 + 13]
        nutz = f[l4 + th:]
        v = verb.setdefault(('TCP', fern, fport), {'protokoll': 'TCP', 'ziel': fern, 'port': fport, 'raus': 0, 'rein': 0, 'pakete': 0, 'zeit': ts})
        v['raus' if raus else 'rein'] += len(nutz); v['pakete'] += 1
        if raus and fl & 2 and not fl & 16:
            v['aufbau'] = v.get('aufbau', 0) + 1
        if raus and nutz[:4] in (b'GET ', b'POST', b'HEAD', b'PUT ', b'DELE', b'OPTI', b'PATC', b'CONN'):
            z1 = nutz.split(b'\r\n', 1)[0].decode('latin-1')[:300]
            host = re.search(rb'\r\nHost: *([^\r\n]+)', nutz, re.I)
            web.append({'art': 'HTTP', 'zeit': ts, 'anfrage': z1, 'host': host[1].decode('latin-1') if host else fern, 'ziel': f'{fern}:{fport}',
                        'agent': (m[1].decode('latin-1')[:200] if (m := re.search(rb'\r\nUser-Agent: *([^\r\n]+)', nutz, re.I)) else '')})
        elif raus and len(nutz) > 43 and nutz[0] == 0x16 and nutz[5] == 0x01:      # TLS ClientHello: der Name der Seite (SNI)
            try:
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
            except (struct.error, IndexError):
                pass
    return {'pakete': pakete,
            'dns': sorted(({**e, 'typen': sorted(e['typen']), 'antworten': sorted(e['antworten'])} for e in dns.values()), key=lambda e: e['zeit']),
            'verbindungen': sorted(verb.values(), key=lambda v: v['zeit']), 'web': web[:500]}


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


class Turbo:
    def eigenes(self):
        """Unser eigenes QEMU (_docker/glappa-qemu), wie QEMUs Seite es sieht: zeichnet auf der Grafikkarte und schickt bis zu
        240 Bilder in der Sekunde. Nur fuer Linux und WSL, sonst das, was installiert ist."""
        w = self.wirt
        if not w or w.accel != 'kvm':
            return None
        try:
            v = open(w.p('qemu.aktuell')).read().strip()
        except OSError:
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
                    if k.startswith('renderD'):
                        knoten.append((rang(hersteller.get(open(f'/sys/class/drm/{k}/device/vendor').read().strip(), '')), '/dev/dri/' + k))
                except OSError:
                    pass
            proben = [({'knoten': k}, [f'rendernode={k}']) for _, k in sorted(knoten)] + proben
        gefunden = {}
        for p, extra in proben:
            try:
                r = lauf(w.cmd(['env', *([f'GLAPPA_GPU={p["wahl"]}'] if 'wahl' in p else []), 'timeout', '15', eigen, '-M', 'none', '-nodefaults', '-display', ','.join(['egl-headless', *extra]),
                                '-monitor', 'stdio']), input='quit\n', timeout=20)
            except subprocess.TimeoutExpired:
                continue
            m = re.search(r'egl: (.+)', r.stderr or '')
            if r.returncode == 0 and m and not re.search(r'llvmpipe|softpipe|swrast|not |failed|no ', m[1]):
                name = re.sub(r'^D3D12 \((.*)\)$', r'\1', m[1]).split('/')[0].strip()
                gefunden = {**p, 'name': name}
                break
        self._karte = (eigen, gefunden)
        return gefunden

    def __init__(self):
        self.wirt, self.vms, self.laden, self.lock, self.torgw, self.analysen = None, {}, {}, threading.Lock(), {}, {}

    def w(self, neu=False):
        if neu or not self.wirt:
            self.wirt = Wirt()
            self.finden()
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
                self.vms[m[1]] = vm = {'n': int(m[2]), 'qmp': int(m[3]), 'proc': None, 'seit': time.time(), 'post': 'name=glappa.post' in z, 'cd': 'id=post' in z, 'ton': 'audiodev=ton' in z, 'gpu': 'egl-headless' in z,
                                       'analyse': 'name=glappa.analyse' in z,
                                       'vga': 'virtio' if 'virtio-vga' in z else {'none': 'aus'}.get(x[1], x[1]) if (x := re.search(r' -vga (\S+)', z)) else '',
                                       **({'schluessel': schluessel, 'lauf': True} if k else {})}
                if 'filter-mirror,id=mab' in z:     # der Zaehler laeuft meist noch, sonst zaehlt ein neuer ab jetzt
                    self.zaehlen(vm, m[1])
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
                return out.get('return')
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
                                '--cap-drop ALL -- true && readlink -f /etc/resolv.conf']), timeout=20)
                if r.returncode == 0:
                    k = {'resolv': (r.stdout or '').strip().splitlines()[-1:] or ['']}
                    k['resolv'] = k['resolv'][0] if k['resolv'][0].startswith('/') else ''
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
        - bubblewrap: das System nur lesbar, /home, /mnt (die Laufwerke von Windows), /run (Docker, WSL), /tmp leer. Sichtbar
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
            elif a in ('-fw_cfg', '-object', '-chardev'):
                for t in teile(b):
                    if t.startswith(('file=', 'path=')):
                        (ro if a != '-chardev' else rw).append(t.split('=', 1)[1].replace(',,', ','))
            elif a == '-serial' and b.startswith('file:'):
                rw.append(b[5:])
                anlegen.append(b[5:])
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
        out = ['bwrap', '--ro-bind', '/', '/', '--dev-bind', '/dev', '/dev', '--proc', '/proc', '--tmpfs', '/dev/shm', '--tmpfs', '/tmp', '--tmpfs', '/run',
               '--tmpfs', '/mnt', '--tmpfs', '/home', *(['--tmpfs', home] if home and not unter(home, '/home') else []),
               *(['--tmpfs', hier] if not unter(hier, '/home') else [])]
        for p in dict.fromkeys(ro):
            out += ['--ro-bind-try', p, p]
        for p in dict.fromkeys(rw):              # was in .ID.lauf liegt, kommt mit dem Ordner. Einzeln eingehaengt koennte QEMU einen
            if not unter(p, rw[0]) or p == rw[0]:   # alten Socket dort nicht durch seinen neuen ersetzen
                out += ['--bind-try', p, p]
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
                        ('cd "$3" && rm -f vnc qmp draht post zab zauf; ' if neu else '') +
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

    def tor_router(self, i, n):
        """Startet den Tor-Router der VM i, wenn er nicht schon laeuft. None oder was fehlt"""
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
            lauf(w.cmd(['sh', '-c', 'mkdir -p "$(dirname "$1")" && rm -f "$1" "$2"', 'sh', lan, log]), timeout=10)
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
        return None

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
        if not os.path.exists(w.p(f'.{i}.tor')):
            return None
        try:
            with open(w.p(f'.{i}.tor.lauf', 'tor.log') if w.wsl or not WIN else w.p(f'.{i}.tor.log'), errors='replace') as f:
                t = f.read()[-20000:]
        except OSError:
            return 0
        if 'TORWEG FEHLER' in t:
            return -1
        m = re.findall(r'Bootstrapped (\d+)%', t)
        return int(m[-1]) if m else 0

    def torweg_an(self, i, vm):
        """Eine laufende VM ab jetzt ueber Tor: Router starten, tx-Umleitung in QEMU einbauen (QMP), dann .ID.tor fuer den Filter"""
        w = self.wirt
        f = self.tor_router(i, vm['n'])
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
        self.tor_datei(i, vm['n'])
        return None

    def tor_datei(self, i, n):
        lan, tab, tein, _ = self.tor_pfade(i, n)
        with open(self.wirt.p(f'.{i}.tor'), 'w') as f:
            json.dump({'gw': lan, 'ab': tab, 'ein': tein}, f)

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

    def antwort_cd_analyse(self, i):
        """Die Antwort-CD der Analyse-VM: ANALYSE_ANTWORT, Treiber-Skript, Einrichten, Agent, Sysmon-Regeln, Sysmon und Procmon"""
        w = self.wirt
        werkzeuge = self.analyse_werkzeuge()
        if isinstance(werkzeuge, str):
            raise OSError(werkzeuge)
        befehle = ''.join(f'\n        <RunSynchronousCommand wcm:action="add"><Order>{n}</Order><Path>reg add HKLM\\SYSTEM\\Setup\\LabConfig /v {k} /t REG_DWORD /d 1 /f</Path>'
                          '</RunSynchronousCommand>' for n, k in enumerate(('BypassTPMCheck', 'BypassSecureBootCheck', 'BypassRAMCheck', 'BypassCPUCheck'), 1))
        teile = {'autounattend.xml': ANALYSE_ANTWORT.format(befehle=befehle), 'glappa-treiber.cmd': TREIBER_SKRIPT,
                 'glappa-einrichten.ps1': ANALYSE_EINRICHTEN, 'glappa-agent.ps1': ANALYSE_AGENT, 'glappa-sysmon.xml': ANALYSE_SYSMON}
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

    def analyse_stand(self, i):
        """Was die Analyse von VM i gerade tut, und der letzte Bericht"""
        a = self.analysen.get(i)
        if not a:
            return {'stand': 'nichts'}
        out = {k: v for k, v in a.items() if k != 'bericht'}
        if a.get('stand') == 'fertig':
            out['bericht'] = a.get('bericht')
        return out

    def analyse_bild(self, i, nr, n):
        p = self.wirt.p('analysen', i, str(nr), f'bild-{int(n):03d}.png') if re.fullmatch(r'\d{8}-\d{6}', str(nr)) and str(n).isdigit() else None
        try:
            return open(p, 'rb').read() if p else None
        except OSError:
            return None

    def analyse_los(self, h, d):
        """Die Seite schickt ein Programm (der Rumpf der Anfrage): es laeuft in der Analyse-VM i, sekunden lang"""
        n, i = int(h.headers.get('Content-Length', 0)), str(d.get('id', ''))
        h.close_connection = True
        vm = self.vms.get(i)
        if n > 256 << 20:
            return {'fehler': 'Höchstens 256 MB.'}
        daten = b''
        while len(daten) < n:
            b = h.rfile.read(min(n - len(daten), 1 << 20))
            if not b:
                return {'fehler': 'Die Datei kam nicht ganz an.'}
            daten += b
        if not vm or not vm.get('analyse'):
            return {'fehler': 'Die Analyse-VM ist aus.'}
        if self.analysen.get(i, {}).get('stand') == 'laeuft':
            return {'fehler': 'Es läuft schon eine Analyse.'}
        name = re.sub(r'[^\w.-]', '_', str(d.get('name', 'probe.exe')))[:80] or 'probe.exe'
        sek = max(10, min(int(d.get('sekunden', 60)) if str(d.get('sekunden', '')).isdigit() else 60, 900))
        nr = time.strftime('%Y%m%d-%H%M%S')
        self.analysen[i] = {'stand': 'laeuft', 'schritt': 'Bereite vor …', 'nr': nr, 'name': name, 'sekunden': sek, 'bilder': 0, 'seit': time.time()}
        threading.Thread(target=self.analyse_lauf, args=(i, vm, name, daten, sek, nr), daemon=True).start()
        return {'ok': nr}

    def analyse_lauf(self, i, vm, name, daten, sek, nr):
        w, a = self.wirt, self.analysen[i]
        ordner = w.p('analysen', i, nr)
        os.makedirs(ordner, exist_ok=True)
        mit = w.p(f'.{i}.lauf', 'mitschnitt.pcap') if vm.get('lauf') else w.p(f'.{i}.mitschnitt.pcap')
        schritt = lambda t: a.update(schritt=t)
        hmp = lambda befehl, zeit=600: self.qmp(vm, ('human-monitor-command', {'command-line': befehl}), zeit=zeit)
        try:
            # Der saubere Stand: gibt es ihn, dorthin zurueck; sonst ist er jetzt (vor der ersten Probe)
            if any(b['name'] == 'sauber' and b['ram'] for b in self.bilder(i)):
                schritt('Setzt Windows auf den sauberen Stand zurück …')
                vm['arbeit'] = True
                try:
                    if hmp('loadvm sauber') not in ('', None):
                        raise OSError('Der saubere Stand ließ sich nicht laden.')
                    self.qmp(vm, 'cont')
                finally:
                    vm['arbeit'] = False
            else:
                schritt('Merkt sich den sauberen Stand (nur beim ersten Mal) …')
                vm['arbeit'] = True
                try:
                    r = hmp('savevm sauber', 900)
                finally:
                    vm['arbeit'] = False
                if r != '':
                    raise OSError('Den sauberen Stand konnte QEMU nicht aufnehmen: ' + str(r))
            schritt('Wartet auf den Agent in Windows …')
            s = None
            for _ in range(60):
                try:
                    s = self.anschluss(vm, 5400 + vm['n'], 5)
                    s.settimeout(5)
                    s.sendall(b'PING\n')
                    f = s.makefile('rb')
                    if any(f.readline(200).strip().startswith((b'PONG', b'BEREIT')) for _ in range(3)):
                        break
                except OSError:
                    pass
                if s:
                    s.close()
                s = None
                time.sleep(2)
            if not s:
                raise OSError('Der Agent in Windows antwortet nicht. Ist Windows fertig eingerichtet?')
            s.settimeout(30)
            s.sendall(b'ZEIT %d\n' % int(time.time()))
            while not (z := f.readline(200).strip()).startswith(b'PONG'):
                pass
            fassung = int(z[5:] or 1) if z[5:].isdigit() or not z[5:] else 1
            neu = int(re.search(r'^\$Fassung = (\d+)', ANALYSE_AGENT, re.M)[1])
            if 1 < fassung < neu:              # ein aelterer Agent (ab 2 kann er das): die neue Fassung hinein, neu aufnehmen
                schritt('Bringt den Agent in Windows auf den neuen Stand …')
                b64a = base64.b64encode(ANALYSE_AGENT.replace('\r\n', '\n').encode('utf-8-sig'))
                s.sendall(b'AGENT\n' + b''.join(b64a[k:k + 4096] + b'\n' for k in range(0, len(b64a), 4096)) + b'ENDE\n')
                s.close()
                for _ in range(30):
                    time.sleep(2)
                    try:
                        s = self.anschluss(vm, 5400 + vm['n'], 5)
                        s.settimeout(5)
                        s.sendall(b'PING\n')
                        f = s.makefile('rb')
                        if f.readline(200).strip() == b'PONG %d' % neu:
                            break
                    except OSError:
                        pass
                    s.close()
                else:
                    raise OSError('Der neue Agent meldet sich nicht.')
                vm['arbeit'] = True
                try:                           # der saubere Stand bekommt ihn auch, sonst kaeme bei jedem Lauf der alte zurueck
                    hmp('delvm sauber')
                    hmp('savevm sauber', 900)
                finally:
                    vm['arbeit'] = False
                s.settimeout(30)
            try:
                os.remove(mit)
            except OSError:
                pass
            open(mit + '.an', 'w').close()
            time.sleep(1)
            schritt('Gibt Windows das Programm …')
            b64 = base64.b64encode(daten)
            s.sendall(f'PROBE {name} {sek}\n'.encode() + b''.join(b64[k:k + 4096] + b'\n' for k in range(0, len(b64), 4096)) + b'ENDE\n')
            ende, bild, text = time.time() + sek + 600, time.time(), b''
            # Lesen in einem eigenen Thread, ohne Zeitlimit: ein Zeitlimit am gepufferten Socket (makefile) bringt Pythons Puffer
            # durcheinander, danach kaeme nichts mehr an
            zeilen = queue.Queue()

            def leser():
                try:
                    s.settimeout(None)
                    for z in f:
                        zeilen.put(z)
                except OSError:
                    pass
                zeilen.put(None)
            threading.Thread(target=leser, daemon=True).start()
            while time.time() < ende:
                if time.time() >= bild and a['bilder'] < 200 and 'Bericht' not in a['schritt']:   # alle 4 s ein Bildschirmfoto, solange es laeuft
                    p = self.foto(i)
                    if p:
                        with open(os.path.join(ordner, f'bild-{a["bilder"]:03d}.png'), 'wb') as g:
                            g.write(p)
                        a['bilder'] += 1
                    bild = time.time() + 4
                try:
                    z = zeilen.get(timeout=1)
                except queue.Empty:
                    continue
                if z is None:
                    raise OSError('Die Verbindung zum Agent riss ab.')
                z = z.strip()
                if z.startswith(b'SCHRITT '):
                    schritt(z[8:].decode('utf-8', 'replace'))
                elif z.startswith(b'FEHLER '):
                    raise OSError('Windows meldet: ' + z[7:].decode('utf-8', 'replace'))
                elif z == b'BERICHT':
                    while (z := zeilen.get(timeout=300)) is not None and z.strip() != b'ENDE':
                        text += z.strip()
                    if z is None:
                        raise OSError('Der Bericht kam nicht ganz an.')
                    break
            else:
                raise OSError('Windows wurde nicht fertig.')
            s.close()
            os.remove(mit + '.an')
            time.sleep(1.5)
            bericht = json.loads(base64.b64decode(text))
            schritt('Wertet den Netzwerkverkehr aus …')
            bericht['netz'] = mitschnitt_lesen(mit)
            bericht['bilder'] = a['bilder']
            bericht['nr'] = nr
            with open(os.path.join(ordner, 'bericht.json'), 'w', encoding='utf-8') as g:
                json.dump(bericht, g, ensure_ascii=False)
            try:
                shutil.copyfile(mit, os.path.join(ordner, 'mitschnitt.pcap'))
            except OSError:
                pass
            a.update(stand='fertig', schritt='Fertig.', bericht=bericht)
        except (OSError, ValueError, queue.Empty) as e:
            a.update(stand='fehler', schritt=str(e)[:300] or 'Windows wurde nicht fertig.')
            try:
                os.remove(mit + '.an')
            except OSError:
                pass
        # Danach wieder sauber: was das Programm angerichtet hat, ist weg
        if any(b['name'] == 'sauber' and b['ram'] for b in self.bilder(i)) and self.lebt(vm):
            vm['arbeit'] = True
            try:
                hmp('loadvm sauber')
                self.qmp(vm, 'cont')
            finally:
                vm['arbeit'] = False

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
        return r is not None or time.time() - vm['seit'] < 20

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
        self.lv_finden()
        with self.lock:
            tot = [i for i, vm in self.vms.items() if not self.lebt(vm)]
            for i in tot:
                del self.vms[i]
        for i in tot:                         # ihr Tor-Router hat nichts mehr zu tun
            self.tor_stopp(i)
        isos = sorted(f for f in os.listdir(w.p('iso')) if f.endswith(('.iso', '.img'))) if w.qemu and os.path.isdir(w.p('iso')) else []
        return {'qemu': bool(w.qemu), 'accel': w.accel, 'wsl': w.wsl, 'kerne': w.kerne, 'ram': w.ram, 'ordner': w.ordner, 'hinweis': w.hinweis, 'ablage': w.ablage, 'befehl': self.befehl(),
                'laufen': {i: {'seit': vm['seit'], 'geht': bool(vm.get('geht')), 'netz': vm.get('netz', True), 'gpu': bool(vm.get('gpu')), 'eis': vm.get('status') == 'paused',
                               'pins': vm.get('pins', []), 'durch': vm.get('durch', ''), 'vga': vm.get('vga', ''), 'tor': self.tor_stand(i), 'analyse': bool(vm.get('analyse')),
                               **({'libvirt': True, 'bild': bool(vm.get('vnc'))} if vm.get('lv') else {})} for i, vm in self.vms.items()},
                'uefi': bool(w.qemu and self.uefi()), 'smb': bool(w.qemu and self.smb()), 'durchreichen': self.durchreichbar() if w.qemu else [],
                'kaefig': bool(w.qemu and self.kaefig_kann()),       # QEMU eingesperrt (bubblewrap), sonst nur seccomp oder gar nichts
                'sandbox': bool(w.qemu and self.sandbox_kann(self.eigenes() or w.qemu)),
                'grafik': self.grafikkarten(neu) if w.qemu else {'karten': [], 'iommu': False, 'memlock': 0},
                'system': 'wsl' if w.wsl else 'windows' if WIN else 'mac' if sys.platform == 'darwin' else 'linux', 'rechner': socket.gethostname(),
                'skripte': os.path.dirname(os.path.abspath(__file__)),
                'werkzeuge': WERKZEUGE, **self.start_art(),
                'tasten': WIN,                                       # /netz/tasten: der Tastenfang (vmnetz.py)
                'libvirt': bool(w.qemu) and self.lv_da(),
                'windows': self.windows() if w.qemu else {},
                'laden': self.laden, 'isos': isos,
                'platten': {f[:-6]: os.path.getsize(w.p(f)) >> 20 for f in os.listdir(w.ordner) if f.endswith('.qcow2')} if w.qemu and os.path.isdir(w.ordner) else {},
                'karten': self.karten(),
                'ladbar': {**{n: mb for n, (_, _, mb) in FERTIG.items() if not (self.fassung(n) if n in BASEN + ROUTER else self.eigenes() or w.accel != 'kvm' or os.path.exists(w.p('qemu.aus')))},
                           **({} if self.treiber() else {'virtio': TREIBER[2]})} if w.qemu else {},
                'schnell': bool(self.eigenes()), 'karte': self.karte().get('name', ''),
                'fassungen': {f[:-6]: open(w.p(f[:-6] + '.stand') if os.path.exists(w.p(f[:-6] + '.stand')) else w.p(f)).read().strip()
                              for f in os.listdir(w.ordner) if f.endswith('.basis')} if w.qemu and os.path.isdir(w.ordner) else {},
                'draht': [d.split('-')[1] for d in (os.listdir(w.p('basis')) if w.qemu and os.path.isdir(w.p('basis')) else [])
                          if '-' in d and os.path.exists(w.p('basis', d, 'draht'))],   # Grundplatten, deren dwm die Webseite steuern kann
                'basen': {n: self.fassung(n) for n in BASEN if self.fassung(n)} if w.qemu else {},
                'torweg': bool(w.qemu and self.fassung('torweg'))}      # der Tor-Router liegt hier (sonst laden: torweg)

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
                    out[i] = {'os': 'glappa64'}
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
        return os.path.exists(self.wirt.p('basis', f'{art}-{FERTIG[art][0]}', 'vmlinuz'))

    def holen_los(self, art):
        if art not in ('mint', 'ubuntu', 'debian', 'virtio', 'windows-eval', *FERTIG) or self.laden.get(art, {}).get('teil') is not None:
            return
        self.laden[art] = {'teil': 0, 'ganz': 0}
        threading.Thread(target=self.holen, args=(art,), daemon=True).start()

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
            if os.path.exists(ziel) or (self.fertig_da(art) if art in BASEN + ROUTER else art in FERTIG and self.eigenes()):
                z.update(teil=None, fertig=name)
                return
            h, teil = hashlib.sha256(), ziel + '.teil'
            if os.path.exists(teil):              # vom letzten Mal abgebrochen: es geht dort weiter
                with open(teil, 'rb') as f:
                    while b := f.read(1 << 20):
                        h.update(b)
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
        if not name.lower().endswith(('.iso', '.img')):
            return {'fehler': 'Nur .iso oder .img'}
        n, ziel = int(h.headers.get('Content-Length', 0)), self.w().p('iso', name)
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
        if d.get('basis') in BASEN and self.fassung(d['basis']) and not self.fertig_da(d['basis']):
            self.holen_los(d['basis'])
        with self.lock:
            if i in self.vms and self.lebt(self.vms[i]):
                return {'ok': 'läuft schon', 'ton': self.vms[i].get('ton')}
            cpus = max(1, min(int(d.get('cpus', 2)), w.kerne))
            alt = d.get('profil') == 'alt'          # 32 Bit: mehr als 3 GB sieht so ein System nicht
            mem = max(32 if alt else 512, min(int(d.get('mem', 2048)), 3072 if alt else 1 << 30, w.ram - 1024))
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
            hw_beschl = {'kvm': ['-accel', 'kvm', '-cpu', 'host'], 'hvf': ['-accel', 'hvf', '-cpu', 'host'], 'whpx': ['-accel', 'whpx'],
                         'tcg': ['-accel', 'tcg,thread=multi', '-cpu', 'max']}[w.accel]
            eigen = self.eigenes()
            # Die Hardware, wie man sie im Blatt "Bearbeiten" einstellt (d['hw']). Was fehlt, kommt vom Profil: neue Linux
            # virtio (am schnellsten), Windows 10/11 virtio mit Treiber-CD, aeltere Windows-VMs SATA, eine Intel-Netzkarte und VGA wie
            # ein gewoehnlicher PC, 32 Bit ein alter PC mit IDE. Windows 10/11 bekommt virtio-vga: mit VGA bliebe es bei der Aufloesung
            # der Firmware (1280 x 800), mit dem Grafiktreiber von der Treiber-CD (Antwort-CD) folgt es dem Fenster.
            kompat, win = d.get('profil') == 'kompatibel', d.get('profil') == 'windows' and not v and not weg
            wf = self.win_faehig() if win else {}
            def wahl(name, erlaubt, vorgabe):
                return hw.get(name) if hw.get(name) in erlaubt else vorgabe
            chip = 'q35' if v or weg or win else wahl('chip', ('q35', 'pc'), 'pc' if alt else 'q35')
            bus = 'virtio' if v or weg else wahl('bus', ('virtio', 'sata', 'ide'), 'ide' if alt else 'sata' if kompat else 'virtio')
            # ohne Bild ('aus') nur mit durchgereichter Karte: dann kommt es nur an ihrem Anschluss, wie <video none> bei libvirt
            vga = 'virtio' if v or weg else wahl('vga', ('virtio', 'std', 'cirrus', 'vmware', *(['aus'] if hw.get('durch') else [])), 'std' if alt or kompat else 'virtio')
            nic = 'virtio' if weg else wahl('nic', ('virtio', 'e1000', 'e1000e', 'rtl8139', 'vmxnet3', 'aus'), 'rtl8139' if alt else 'e1000' if kompat else 'virtio')
            usb = wahl('usb', ('xhci', 'ehci', 'uhci', 'aus'), 'uhci' if alt else 'xhci')
            maus = 'ps2' if usb == 'aus' else wahl('maus', ('tablet', 'ps2'), 'tablet')
            ton = not weg and hw.get('ton') is not False
            karte_ton = wahl('soundkarte', ('hda', 'ac97', 'sb16') if chip == 'pc' else ('hda', 'ac97'), 'ac97' if alt else 'hda')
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
            plan, threads = (self.kernplan(cpus) if hw.get('pin') == 'auto' else (self.kernliste(hw['pin'], w.kerne), 1)) if hw.get('pin') else ([], 1)
            # Windows zeichnet nicht ueber virgl (dafuer gibt es keinen Treiber), und es nimmt das QEMU, das TPM kann (win_faehig())
            gpu = self.karte() if eigen and d.get('gpu') and not weg and not win and vga == 'virtio' and not lade and not durch else {}
            exe = wf['qemu'] if win else eigen or w.qemu
            if win and w.accel == 'kvm':           # wie <hyperv>, <kvm hidden>, <cache mode='passthrough'> im Virtual Machine Manager
                # die Analyse-VM ohne migratable=off: sonst gibt es kein savevm (invtsc), also kein schnelles Zuruecksetzen
                hw_beschl = ['-accel', 'kvm', '-cpu', 'host,' + ('' if d.get('analyse') else 'migratable=off,') + HYPERV + (',topoext=on' if self.amd() else '') + (',host-cache-info=on,l3-cache=off' if plan and threads > 1 else '')]
            elif win and w.accel == 'whpx':        # Windows 11 (24H2) startet nicht ohne SSE4.2 und POPCNT, das Grundmodell hat beides nicht
                hw_beschl = ['-accel', 'whpx', '-cpu', 'qemu64,+ssse3,+sse4.1,+sse4.2,+popcnt']
            frisch = not os.path.exists(w.p(f'{i}.qcow2')) or os.path.getsize(w.p(f'{i}.qcow2')) < 64 << 20   # noch nichts installiert
            treiber = win and self.treiber()
            if win and bus == 'virtio' and frisch and iso and not treiber:
                return {'fehler': 'Die Treiber für Windows (virtio-win) liegen noch nicht auf diesem PC, ohne sie sieht das Setup die Platte nicht.', 'kennung': 'W1', 'laden': 'virtio'}
            if geheim:
                platte += ',encrypt.key-secret=geheim'
            # die Platte und die CD, in der Reihenfolge, in der gestartet wird (bootindex: gilt fuer BIOS und UEFI)
            zuerst_cd = hw.get('boot') == 'cd' and bool(iso)
            cache = wahl("cache", ("writeback", "none"), "writeback")
            aio = ',aio=native' if cache == 'none' and (w.wsl or sys.platform.startswith('linux')) else ''
            fmt = 'qcow2' if v or weg else wahl('format', ('qcow2', 'raw', 'vmdk', 'vdi', 'vhdx', 'vpc'), 'qcow2')   # eine vorhandene Platte kann auch anders sein
            opt, idx = f'format={fmt},discard=unmap,cache={cache}{aio}', ('2' if zuerst_cd else '1')
            if bus == 'virtio':
                eigene = ['-drive', f'file={platte},if=virtio,{opt}'] if v or weg else \
                         ['-drive', f'file={platte},if=none,id=platte,{opt}', '-device', f'virtio-blk-pci,drive=platte,bootindex={idx}']
            elif bus == 'ide':
                eigene = ['-drive', f'file={platte},if=none,id=platte,{opt}', '-device', f'ide-hd,drive=platte,bus=ide.0,{"unit=0," if chip == "pc" else ""}bootindex={idx}']
            else:
                eigene = ['-drive', f'file={platte},if=none,id=platte,{opt}', *(['-device', 'ich9-ahci,id=sata'] if chip == 'pc' else []),
                          '-device', f'ide-hd,drive=platte,bus={"sata" if chip == "pc" else "ide"}.0,bootindex={idx}']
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
            else:
                geraete += ['-vga', 'none' if vga == 'aus' else vga]
            mac = hw.get('mac') if isinstance(hw.get('mac'), str) and re.fullmatch(r'52:54:00(:[0-9a-f]{2}){3}', hw['mac']) else ''
            smb = self.smb_freigabe(i) if hw.get('ordner') and nic != 'aus' and not weg else ''   # gemeinsamer Ordner, als Windows-Freigabe unter 10.0.2.4
            model = {'virtio': 'virtio-net-pci'}.get(nic, nic)
            geraete += ['-nic', 'none'] if nic == 'aus' else ['-nic', f'user,id=netz,model={model}' + (f',mac={mac}' if mac else '') + smb]
            if nic != 'aus':                    # abgeschottet: an diesen PC und andere VMs kommt sie nicht (FILTER), anonym nur ins Internet,
                geraete += self.sperre(i, n, hw.get('lan') is not False and not weg, ['10.0.2.4:445'] if smb else [],   # und dort mit
                                       ZITTERN if weg else 0)   # verwackeltem Takt
            tor = bool(d.get('tor')) and nic != 'aus' and not weg   # alles ueber ihren Tor-Router (torweg_an), von Anfang an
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
            if d.get('analyse') and win:        # der Agent der Analyse-VM (ANALYSE_AGENT) spricht hierueber mit analyse_lauf()
                geraete += ['-device', 'virtio-serial-pci,id=analyse-bus', '-chardev', f'socket,id=analyse,{lauscht("analyse", 5400 + n)},server=on,wait=off',
                            '-device', 'virtserialport,bus=analyse-bus.0,chardev=analyse,name=glappa.analyse']
            if w.ablage and vga == 'virtio':    # in der VM spricht spice-vdagent darueber, Windows haette dafuer keinen Treiber
                geraete += ['-device', 'virtio-serial-pci', '-chardev', 'qemu-vdagent,id=ablage,name=vdagent,clipboard=on,mouse=off',
                            '-device', 'virtserialport,chardev=ablage,name=com.redhat.spice.0']
            # Eine Soundkarte, ohne eigenen Regler (der stuende sonst auf null). Was sie spielt, holt sich die Webseite ueber VNC (turbo.js tonweg), am PC selbst bleibt es still.
            # Die anonyme VM bekommt keine: je weniger sie ueber ihre Hardware verraet, desto besser.
            if ton:
                geraete += ['-audiodev', 'none,id=ton', *{'ac97': ['-device', 'AC97,audiodev=ton'], 'sb16': ['-device', 'sb16,audiodev=ton'],
                                                        'hda': ['-device', 'ich9-intel-hda', '-device', 'hda-output,audiodev=ton,mixer=off']}[karte_ton]]
            geraete += {'xhci': ['-device', 'qemu-xhci'], 'ehci': ['-device', 'usb-ehci'], 'aus': [],   # im alten PC steckt UHCI schon im Chipsatz (-usb)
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
            argv = [*(['env', f'GLAPPA_HZ={hz}', *([f'GLAPPA_GPU={gpu["wahl"]}'] if 'wahl' in gpu else []), eigen] if eigen and exe == eigen else [exe]),
                    *(['-display', 'egl-headless' + (f',rendernode={gpu["knoten"]}' if 'knoten' in gpu else '')] if gpu else []), '-name', f'glappa-{i}', '-machine', maschine, *hw_beschl,
                    '-smp', f'{cpus},sockets=1,cores={cpus // threads},threads={threads}', '-m', str(mem), *(['-object', geheim[0]] if geheim else []), *geraete,
                    '-rtc', uhr, '-vnc', (f'unix:{w.q(f".{i}.lauf", "vnc")}' if kaefig else f'127.0.0.1:{n}') + (',audiodev=ton' if ton else ''),
                    '-qmp', (f'unix:{w.q(f".{i}.lauf", "qmp")}' if kaefig else f'tcp:127.0.0.1:{4400 + n}') + ',server=on,wait=off',
                    *([] if v or weg else ['-boot', 'menu=on'])]                 # Esc beim Start: Auswahl, von wo. Glappa-Linux startet ohne Umweg
            if v:                           # Glappa-Linux (64-Bit): Kernel direkt, mit Name, Tastatur, Zeitzone der Seite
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
                iso = None
            else:                           # ein leeres Laufwerk: darin kommen Dateien vom PC als CD
                argv += ['-drive', 'if=none,id=post,media=cdrom,readonly=on', '-device', 'ide-cd,drive=post,id=post,bus=' + ('ide.1,unit=1' if chip == 'pc' else 'ide.5')]
            if iso:                         # die CD: ist auf der Platte schon ein System, startet das, sonst die CD (Esc im BIOS: Auswahl)
                argv += ['-drive', f'if=none,id=cd,media=cdrom,readonly=on,file={w.q("iso", iso)}',
                         '-device', 'ide-cd,drive=cd,bus=' + ('ide.1,unit=0' if chip == 'pc' else 'ide.4') + f',bootindex={"1" if zuerst_cd else "2"}']
            if treiber:                     # Windows: die virtio-Treiber als CD, auch spaeter (virtio-win-guest-tools.exe darauf installiert den Rest)
                argv += ['-drive', f'if=none,id=treiber,media=cdrom,readonly=on,file={treiber}', '-device', 'ide-cd,drive=treiber,bus=ide.2']
            if win and iso and frisch:      # und beim Installieren die Antwort-CD: wo die Treiber liegen, ohne TPM/Secure Boot nicht pruefen
                pruefen = [*([] if tpm else ['BypassTPMCheck']), *([] if sicher else ['BypassSecureBootCheck']), *(['BypassRAMCheck'] if mem < 4096 else []),
                           *(['BypassCPUCheck'] if w.accel != 'kvm' else [])]
                konto = d.get('konto') if isinstance(d.get('konto'), dict) else None
                try:                        # die Analyse-VM richtet sich ganz allein ein (antwort_cd_analyse)
                    cd = self.antwort_cd_analyse(i) if d.get('analyse') else self.antwort_cd(i, pruefen, konto)
                except OSError as e:
                    return {'fehler': str(e)}
                argv += ['-drive', f'if=none,id=antwort,media=cdrom,readonly=on,file={cd}', '-device', 'ide-cd,drive=antwort,bus=ide.3']
            elif win and os.path.exists(w.p(f'.{i}.antwort.iso')):    # Windows ist installiert: die Antwort-CD (darin das Konto) braucht keiner mehr
                os.remove(w.p(f'.{i}.antwort.iso'))
            if lade:                        # ein Schnappschuss mit Arbeitsspeicher: sie macht genau dort weiter
                argv += ['-loadvm', lade]
            log = subprocess.DEVNULL if weg and not daten else open(w.p(f'{i}.log'), 'w')
            schluessel = kaefig and self.relais(i, n, [(5900 + n, 'vnc'), (4400 + n, 'qmp'), *[(port, k) for port, k in ((4300 + n, 'draht'), (4200 + n, 'post'), (5400 + n, 'analyse'))
                                                                                                   if f'socket,id={k},path=' in ' '.join(argv)]])
            if kaefig and not schluessel:
                return {'fehler': 'Der Pförtner vor der VM startet nicht (python3 in WSL?).'}
            p = subprocess.Popen(w.cmd(self.kaefig(i, argv, exe, smb=bool(smb))), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                 creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)
            self.aufraeumen(i)
            self.vms[i] = {'n': n, 'qmp': 4400 + n, 'proc': p, 'seit': time.time(), 'post': any('name=glappa.post' in a for a in argv), 'cd': not v, 'ton': ton, 'gpu': bool(gpu), 'durch': durch, 'vga': vga,
                           'analyse': any('name=glappa.analyse' in a for a in argv),
                           **({'schluessel': schluessel, 'lauf': True} if kaefig else {})}
            if nic != 'aus':
                self.abschotten(self.vms[i], i)
                self.zaehlen(self.vms[i], i)
            if plan:                       # CPU-Pinning: jeder Kern der VM fest auf einem des PCs, sobald QEMU seine Threads hat
                threading.Thread(target=self.pinnen, args=(self.vms[i], i, plan), daemon=True).start()
            if win and iso and frisch and not lade:
                self.anstossen(self.vms[i])
            if weg:
                self.vms[i]['privat'] = True
                self.zuschauen(self.vms[i], sanft=daten)
            elif d.get('fluechtig'):
                self.zuschauen(self.vms[i], i=i)
        for _ in range(40):                  # bis VNC antwortet
            if p.poll() is not None:
                grund = 'startet nicht' if weg and not daten else open(w.p(f'{i}.log')).read()[-300:]
                if re.search(r'keyslot|key-secret|password', grund, re.I):
                    return {'fehler': 'Das Passwort der Platte stimmt nicht.' if geheim else 'Die Platte ist verschlüsselt.', 'passwort': True}
                if gpu:                      # ohne 3D geht es auf jeden Fall
                    return self.anlaufen({**d, 'gpu': False}, i)
                return {'fehler': 'QEMU: ' + grund}
            if not frei(5900 + n):
                return {'ok': 'gestartet', 'ton': ton}
            time.sleep(0.25)
        return {'ok': 'gestartet', 'ton': ton}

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

    def weitere_platten(self, i, hw, geheim, cache, aio):
        """QEMUs Argumente fuer die weiteren Platten (hw.platten: [{pfad} oder {name, gb}, mit bus]) oder eine Antwort mit Fehler. Neue
        legt es beim ersten Start in platten/ID-NAME.qcow2 an, mit Passwort, wenn die VM eins hat. virtio braucht in Windows den
        Treiber von der Treiber-CD, SATA geht ueberall (ein eigener Controller, am ersten haengen die Laufwerke)."""
        w, out, sata = self.wirt, [], 0
        for k, p in enumerate(hw.get('platten') or [] if isinstance(hw.get('platten'), list) else []):
            if not isinstance(p, dict) or k >= 6:
                continue
            bus = p.get('bus') if p.get('bus') in ('virtio', 'sata') else 'virtio'
            if p.get('pfad'):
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
                out += ['-drive', o, '-device', f'virtio-blk-pci,drive=zusatz{k}']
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
        out = {'qemu': exe, 'tpm': tpm, 'swtpm': bool(swtpm), 'sicher': sicher, 'hpet': 'hpet=' in hilfe}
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
            if (b.get('inserted') or {}).get('file', '').endswith(f'/{i}.qcow2') and not b['inserted'].get('ro'):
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
        weiter. Mit 3D-Grafik (virgl) geht das in QEMU nicht, dann nur die Platte, so als waere der Strom ausgefallen."""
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
        try:
            if was == 'aufnehmen':
                r = hmp('savevm')
                if r == '':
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
            karte = {'os': 'glappa64'} if os.path.exists(w.p(f'{i}.basis')) else {}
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
            bw, bh, px = int(m[1]), int(m[2]), b[m.end():]
            zeilen = b''.join(b'\0' + px[y * bw * 3:(y + 1) * bw * 3] for y in range(bh))
            teil = lambda t, x: struct.pack('>I', len(x)) + t + x + struct.pack('>I', zlib.crc32(t + x))
            b = b'\x89PNG\r\n\x1a\n' + teil(b'IHDR', struct.pack('>IIBBBBB', bw, bh, 8, 2, 0, 0, 0)) + teil(b'IDAT', zlib.compress(zeilen, 6)) + teil(b'IEND', b'')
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
        if self.lv_von(i):                   # aus dem Virtual Machine Manager: nur die Karte. Die VM und ihre Platten bleiben dort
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
        for f in os.listdir(self.wirt.p('platten')) if os.path.isdir(self.wirt.p('platten')) else []:   # ihre weiteren Platten (nur die hier angelegten)
            if f.startswith(f'{i}-') and f.endswith('.qcow2'):
                os.remove(self.wirt.p('platten', f))
        shutil.rmtree(self.wirt.p(f'{i}.tpm'), ignore_errors=True)       # ihr TPM-Chip (Windows)
        shutil.rmtree(self.wirt.p(f'.{i}.lauf'), ignore_errors=True)     # ihre Sockets (Kaefig)
        for f in (f'.{i}.netz', f'.{i}.sperre', f'.{i}.relais', f'.{i}.ab', f'.{i}.ein', f'{i}.qcow2', f'{i}.log', f'{i}.basis', f'{i}.stand', f'.{i}.geheim', f'.{i}.konto',
                  f'{i}.efivars', f'.{i}.antwort.iso', f'.{i}.tpm.sock', f'{i}.karte', f'{i}.fluechtig'):   # das Merkmal zuletzt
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
        try:
            with vm.setdefault('postlock', threading.Lock()):
                if vm['post']:
                    s, f, r = self.auftrag(vm, f'rein MARKE {n} {name}', lambda s: rumpf(s.sendall))
                    f.close()
                    s.close()
                    return {'ok': 'vm', 'name': r[3:]} if r.startswith('da ') else {'fehler': 'Auf der Platte der VM ist kein Platz mehr.'}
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
        # Erst auswerfen (auch wenn das System darin die alte CD noch haelt), dann die neue hinein
        self.qmp(vm, ('blockdev-open-tray', {'id': 'post', 'force': True}))
        time.sleep(1.5)
        r = self.qmp(vm, ('blockdev-change-medium', {'id': 'post', 'filename': self.wirt.q('post', i, neu), 'format': 'raw', 'read-only-mode': 'read-only'}))
        for f in os.listdir(self.wirt.p('post', i)):
            if f != neu:
                try:
                    os.remove(self.wirt.p('post', i, f))
                except OSError:
                    pass
        vm['dateien'] = []
        return {'ok': 'cd'} if r is not None else {'fehler': 'Die CD ließ sich nicht einlegen.'}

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
            karte = {'name': str(vorher.get('name') or k['titel'] or k['name'])[:30], 'os': 'libvirt', 'logo': 'windows' if k['os'] == 'windows' else str(vorher.get('logo') or 'tux')[:20],
                     'mem': k['mem'], 'cpus': k['cpus'], 'disk': sum(p.get('mb', 0) for p in k['platten'] if p['art'] == 'disk'),
                     'libvirt': {'uuid': u, 'name': k['name']}, **({'notiz': str(vorher['notiz'])[:500]} if vorher.get('notiz') else {})}
            with open(w.p(f'{i}.karte'), 'w', encoding='utf-8') as f:
                json.dump(karte, f, ensure_ascii=False)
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
                vnc.sendall(ws.recv())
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
    elif was == 'analyse':
        out = TURBO.analyse_stand(frage.get('id', ''))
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
    elif h.command == 'POST' and was in ('laden', 'start', 'stopp', 'weg', 'ports', 'router', 'netz', 'tor', 'werkzeug', 'libvirt', 'platten'):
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
