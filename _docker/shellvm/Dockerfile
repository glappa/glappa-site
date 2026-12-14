# Gast-Image der Server-VM (terminal.html, term/server.js). Der Kontext ist _docker/, weil Fenstermanager, Terminal
# und Werkzeuge dieselben sind wie in Glappa-Linux (64-Bit):  docker build -f _docker/shellvm/Dockerfile _docker
#
# `ubuntu:latest` statt einer festgepinnten Versionsnummer — der offizielle
# Ubuntu-Image-Maintainer zeigt "latest" IMMER auf das aktuell unterstuetzte
# LTS-Release. So bleibt "neueste LTS" automatisch wahr, ohne dass hier
# irgendwann eine veraltete Versionsnummer rumliegt.
#
# WICHTIG: Dieses Image ist NUR die Gast-Umgebung. Es laeuft selbst NICHT
# mit erweiterten Rechten — die eigentliche Haertung (cap_drop, Ressourcen-
# Limits, kein eigenes Docker-Netz zu den anderen Containern) setzt der
# shellgate-Server beim Erzeugen des Containers (server.py: spawn_container).

# ── dwm, st und dmenu: dieselben wie in Glappa-Linux (64-Bit), hier fuer Ubuntu gebaut ──
FROM ubuntu:latest AS suckless
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends \
        build-essential pkg-config patch wget ca-certificates ncurses-bin libx11-dev libxft-dev libxinerama-dev libfontconfig-dev >/dev/null
COPY glappa-turbo/tasten.h glappa-turbo/suckless.sh glappa-linux/desktops.h glappa-linux/aussehen.h glappa-linux/einbau.sh /src/
RUN sh /src/suckless.sh

# ── Die VM ──
FROM ubuntu:latest

ENV DEBIAN_FRONTEND=noninteractive

# iputils-ping   -> echtes ping (Datei-Capability cap_net_raw, kein setuid-root noetig)
# dnsutils       -> dig/nslookup
# net-tools      -> ifconfig/netstat (viele Leute suchen die aus Gewohnheit)
# curl/wget      -> HTTP-Testing
# nano/less/htop -> Basis-Werkzeuge, damit es sich wie eine echte Kiste anfuehlt
# sudo           -> "fallen" darf root werden (die eigentliche Sicherheitsgrenze
#                    ist die Docker-Capability/Ressourcen-Haertung, NICHT das
#                    fehlen von root IM Container)
# jq              -> fuer das `such`-Such-CLI (JSON aus SearXNG parsen)
# gettext-base     -> envsubst, fuer das librewolf-Wrapperskript (Proxy-Policy
#                     wird bei jedem Start frisch aus $http_proxy generiert)
# tigervnc-standalone-server -> Xvnc (X-Server + VNC-Server in einem Prozess)
# libxft2 libxinerama1 fonts-*, ncurses-term -> fuer dwm, st und dmenu (oben gebaut)
# dbus-x11, nnn (Dateien), maim + xclip (Bildschirmfoto) -> Desktop wie in Glappa-Linux (64-Bit)
# x11-apps         -> xeyes/xclock/xcalc: winzige klassische GUI-Testprogramme,
#                     um den kompletten Desktop-Weg (Xvnc -> displaygate ->
#                     noVNC im Browser) UNABHAENGIG von LibreWolf zu testen —
#                     starten in <1s, brauchen kein Netz, kein Profil, nichts
# supervisor       -> haelt Xvnc+dwm dauerhaft am Leben (ersetzt "sleep
#                     infinity" als CMD, siehe Dateiende)
RUN apt-get update && apt-get install -y --no-install-recommends \
        iputils-ping \
        dnsutils \
        net-tools \
        curl \
        wget \
        jq \
        gettext-base \
        tigervnc-standalone-server \
        libxft2 libxinerama1 fonts-dejavu-core fonts-noto-color-emoji ncurses-term \
        dbus-x11 nnn maim xclip \
        x11-apps \
        supervisor \
        nano \
        less \
        htop \
        procps \
        ca-certificates \
        sudo \
        bash-completion \
    && rm -rf /var/lib/apt/lists/*

# Ubuntu-Telemetrie / Phone-Home entfernen, falls im Base-Image vorhanden.
# ubuntu:latest ist minimal -> meist gar nicht installiert, daher tolerant
# (|| true). Kostet nichts und stellt sicher, dass hier nichts nach Hause funkt.
RUN apt-get purge -y popularity-contest ubuntu-report apport whoopsie >/dev/null 2>&1 || true

# ── LibreWolf: gehaerteter, quelloffener Firefox-Fork ──────────────────
# Bewusst NICHT "apt install firefox" — Ubuntu ersetzt das Paket seit einigen
# Versionen durch einen reinen Snap-Wrapper ("requires the firefox snap"),
# und snapd laeuft in einem Container ohne systemd nicht. LibreWolf hat ein
# eigenes APT-Repo mit einem echten .deb (kein Snap), UND bringt schon ab
# Werk das mit, was hier gewuenscht ist: Telemetrie raus, uBlock Origin
# vorinstalliert, kein Pocket/gesponserte Inhalte, staerkere Anti-
# Fingerprinting-Vorgaben als Standard-Firefox.
#
# Host ist repo.librewolf.net (NICHT deb.librewolf.net — das war ein
# Irrtum, liefert 404; live gegen den echten Server verifiziert). Die Suite
# heisst dort schlicht "librewolf" (EIN fester Name fuer alle Debian/Ubuntu-
# Versionen, kein Codename-Mapping noetig — /dists/ listet nur diesen einen
# Eintrag, kein per-Codename-Ordner). Keyring wird als binaere OpenPGP-Datei
# ausgeliefert (kein --dearmor noetig) — und MUSS deshalb als .gpg gespeichert
# werden: apt prueft inzwischen die Datei-Endung gegen den Inhalt und
# ignoriert einen binaeren Key in einer .asc-Datei komplett ("ignored as the
# file has an unsupported filetype" -> NO_PUBKEY; .asc ist ausschliesslich
# fuer ASCII-armored zulaessig). Genau daran ist der zweite VPS-Deploy
# gescheitert. SHA256 gegen die auf der Repo-Seite angegebene Pruefsumme
# verifiziert:
#   8398142ed02480bfa19192308016c0cc8b4a87d0ec821c4e23decf6f11ce4560
#
# REAL_BIN-Suche: der echte Start-Pfad wird beim BUILD aus der Paketliste
# ermittelt und verifiziert (Build bricht laut ab, falls die Struktur je
# abweicht). Live gegen das echte .deb (152.0.5, Dateiliste aus control.tar)
# geprueft: das Paket liefert /usr/share/librewolf/librewolf (Launcher) +
# .../librewolf-bin (Binary); /usr/bin/librewolf ist nur ein Symlink darauf.
# VORSICHT: auf "/librewolf" enden AUCH das AppArmor-Profil
# /etc/apparmor.d/librewolf (regulaere Datei, NICHT ausfuehrbar — ein
# naives "grep | head -n1 && test -x" ist genau daran gescheitert, dritter
# Deploy-Fehlversuch) und das VERZEICHNIS /usr/share/librewolf. Deshalb
# zaehlen nur regulaere, ausfuehrbare Dateien ausserhalb /usr/bin (das ist
# der Symlink) und /etc (AppArmor).
RUN mkdir -p /etc/apt/keyrings \
    && wget -O /etc/apt/keyrings/librewolf.gpg https://repo.librewolf.net/keyring.gpg \
    && echo "8398142ed02480bfa19192308016c0cc8b4a87d0ec821c4e23decf6f11ce4560  /etc/apt/keyrings/librewolf.gpg" | sha256sum -c - \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/librewolf.gpg] https://repo.librewolf.net librewolf main" \
         > /etc/apt/sources.list.d/librewolf.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends librewolf \
    && rm -rf /var/lib/apt/lists/* \
    && REAL_BIN="$(dpkg -L librewolf | grep -E '/librewolf(-bin)?$' \
         | while read -r p; do \
             case "$p" in /usr/bin/*|/etc/*) continue;; esac; \
             if [ -f "$p" ] && [ -x "$p" ]; then echo "$p"; fi; \
           done | head -n1)" \
    && test -n "$REAL_BIN" \
    && echo "librewolf-Startpfad: $REAL_BIN" \
    && echo "$REAL_BIN" > /etc/librewolf-real-bin-path

# env_keep: sudo wirft per env_reset die Umgebung weg — OHNE die proxy-
# Variablen kommt "sudo apt update/install" dann nicht mehr raus ("Network
# is unreachable", live gesehen): die VM hat KEIN direktes Internet, apt
# MUSS durch den Egress-Proxy. env_keep reicht http(s)_proxy an root durch.
RUN useradd -m -s /bin/bash fallen \
    && echo 'fallen ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/fallen \
    && echo 'Defaults env_keep += "http_proxy https_proxy no_proxy HTTP_PROXY HTTPS_PROXY NO_PROXY"' >> /etc/sudoers.d/fallen \
    && chmod 0440 /etc/sudoers.d/fallen

# ── Privacy-Werkzeuge ─────────────────────────────────────────────────
# such            -> Websuche nur ueber die eigene SearXNG (search.glappa.de)
# .curlrc/.wgetrc -> generischer User-Agent statt "curl/x" (Anti-Fingerprint)
# Der eigentliche Ausgang (Tor/DoH) sitzt im Egress-Proxy, nicht hier — diese
# Dateien machen die VM nur bewusst "privacy-first" bedienbar.
COPY shellvm/such /usr/local/bin/such
COPY --chown=fallen:fallen shellvm/curlrc /home/fallen/.curlrc
COPY --chown=fallen:fallen shellvm/wgetrc /home/fallen/.wgetrc
RUN chmod +x /usr/local/bin/such

# ── librewolf-Wrapper ────────────────────────────────────────────────
# /usr/local/bin liegt im PATH VOR /usr/bin — dieses Skript wird also
# gefunden, bevor apt's eigener /usr/bin/librewolf-Symlink zum Zug kommt.
# Es schreibt bei JEDEM Start die Proxy-Policy frisch aus $http_proxy
# (von shellgate gesetzt, siehe shellgate/server.py: guest_env) — dadurch
# muss die Egress-Proxy-Adresse hier nicht hart codiert werden und bleibt
# auch dann korrekt, wenn sie sich mal aendert.
COPY shellvm/librewolf-policy.json.template /etc/librewolf/policies/policies.json.template
COPY shellvm/librewolf-wrapper.sh /usr/local/bin/librewolf
RUN chmod +x /usr/local/bin/librewolf \
    && for n in firefox web anonym; do ln -sf librewolf /usr/local/bin/$n; done

# ── Desktop: Xvnc + dwm, mit der Webseite verbunden ─────────────────────
# Wie in Glappa-Linux (64-Bit): die Leiste hat die Webseite, jedes Fenster laesst sich dort einzeln auf einen anderen
# Desktop ziehen. root/etc/glappa/draht verbindet beide (Ports 5903 und 5904), displaygate reicht sie durch.
COPY --from=suckless /out/usr /usr
COPY glappa-turbo/root/etc/glappa/stil glappa-turbo/root/etc/glappa/farben glappa-linux/root/etc/glappa/Xresources /etc/glappa/
COPY glappa-turbo/root/usr/local/bin/terminal glappa-turbo/root/usr/local/bin/runterladen glappa-turbo/root/usr/local/bin/foto /usr/local/bin/
COPY shellvm/root/ /
COPY shellvm/supervisord.conf /etc/supervisord.conf
RUN chmod 755 /etc/glappa /etc/glappa/* /usr/local/bin/* \
    && echo '. /etc/glappa/bashrc' >> /etc/bash.bashrc \
    && install -d -o fallen -g fallen /var/log/glappa-desktop /run/glappa

# ── Terminal-Klassiker ────────────────────────────────────────────────
# cmatrix vorinstalliert: wurde live als erstes vermisst ("bash: cmatrix:
# command not found"). Nachinstallieren geht zwar jederzeit per sudo apt —
# aber erst NACH einem apt update durch den (langsamen) Tor-Ausgang, weil
# das Image seine Paketlisten bewusst nicht mitbringt (rm -rf .../lists).
# Eigene, SPAETE Schicht statt Eintrag in der grossen Liste oben: haelt die
# teuren librewolf-Layer im Build-Cache.
RUN apt-get update && apt-get install -y --no-install-recommends cmatrix \
    && rm -rf /var/lib/apt/lists/*

# ── VM-Ton: sound passthrough zum Browser ────────────────────────────
# pulseaudio       -> virtuelle Soundkarte (Null-Sink "speaker"): LibreWolf
#                     & Co. spielen dahin, /etc/glappa/draht gibt den Ton auf
#                     :5902 weiter (nur internes Docker-Netz), displaygate von
#                     dort als WebSocket (?chan=audio) an den Browser, ein
#                     AudioWorklet spielt ihn ab (shell-audio.js).
#                     Details/Begruendungen: glappa-pulse.pa.
# pulseaudio-utils -> pactl/paplay zum Testen in der VM (pactl info,
#                     pactl list sinks, paplay datei.wav)
# Eigene SPAETE Schicht (wie cmatrix oben): haelt die teuren
# librewolf-Layer im Build-Cache.
RUN apt-get update && apt-get install -y --no-install-recommends \
        pulseaudio pulseaudio-utils \
    && rm -rf /var/lib/apt/lists/*

# JEDER Prozess in der VM
# findet den Pulse-Server ueber diese EINE feste Adresse — ENV gilt fuer
# das CMD (supervisord samt Kindern) UND fuer jede docker-exec-Sitzung,
# keine XDG_RUNTIME_DIR-Raterei (docker exec setzt das nie).
ENV PULSE_SERVER=unix:/tmp/pulse-native DISPLAY=:1 LANG=C.UTF-8 USER=fallen SHELL=/bin/bash EDITOR=nano XENVIRONMENT=/etc/glappa/Xresources
COPY shellvm/glappa-pulse.pa /etc/pulse/glappa.pa

USER fallen
WORKDIR /home/fallen

# supervisord haelt Xvnc, dwm und den Draht zur Seite am Leben (Details in supervisord.conf), alles als "fallen",
# keine root-Rechte noetig.
CMD ["/usr/bin/supervisord", "-c", "/etc/supervisord.conf", "-n"]
