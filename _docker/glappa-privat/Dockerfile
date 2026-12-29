# Privat surfen: eine Wegwerf-VM mit dem Tor Browser. Sie laeuft wie Glappa-Linux (64-Bit) in echtem QEMU auf
# dem PC des Besuchers (tools/vmturbo.py), ihre Platte ist aber nur lesbar: alles, was beim Surfen
# entsteht, liegt im Arbeitsspeicher der VM und ist beim Ausschalten weg.
#
# Warum der Tor Browser: Vor Wiedererkennung schuetzt nur, so auszusehen wie viele andere. Er ist der
# einzige, der bei allen gleich aussieht UND die IP-Adresse verbirgt. Darum bleibt er hier, wie er ist:
# jede zusaetzliche Haertung oder Erweiterung machte einen wieder erkennbar. Anders aussehen darf nur er
# selbst (Leisten, Menues, seine eigenen about:-Seiten im glappa.de-Look, userChrome.css und userContent.css
# aus glappa-turbo/.../firefox.css): das erreicht keine Webseite. Die Haertung sitzt aussen:
#   - Er laeuft in einem Kaefig (bubblewrap) ganz ohne Netzwerk. Hinaus fuehrt nur ein Socket zu Tor.
#     Selbst ein uebernommener Browser kennt die eigene IP nicht und kann nichts an Tor vorbei schicken.
#   - Die Firewall laesst nur das Programm Tor ins Internet, und nicht ins Heimnetz.
#   - Kein sudo, kein zweiter Browser, keine Dienste, die nach Hause rufen.
# Outlook.com und YouTube sperren viele Tor-Ausgaenge. Zwischen Kaefig und Tor sitzt darum durchlass (durchlass/main.go): es sucht
# fuer diese Seiten einen Weg durchs Tor-Netz, den sie durchlassen. Der Browser bleibt dabei, wie er ist.
# Mit Speicher (so waehlt man es beim Einrichten): Das System bleibt nur lesbar und ist bei jedem Start frisch, wie
# bei Tails. Dazu kommt eine zweite, verschluesselte Platte, auf der nur liegt, was der Benutzer behalten will: seine
# Dateien, die Lesezeichen des Tor Browsers und die Einstiegsrechner von Tor (root/etc/glappa/daten).
# Bauen: ./build.sh (Kontext ist _docker/, dwm und st kommen fertig aus glappa-turbo).

# ── Tor Browser: neueste Fassung, Unterschrift geprueft gegen den festen Schluessel des Tor-Projekts ──
FROM debian:stable-slim AS browser
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends ca-certificates wget gpgv xz-utils >/dev/null 2>&1
COPY glappa-privat/user.js /
COPY glappa-turbo/root/usr/share/glappa/ /glappa/
RUN set -e; cd /tmp; \
    v=$(wget -qO- https://aus1.torproject.org/torbrowser/update_3/release/download-linux-x86_64.json | sed -n 's/.*"version" *: *"\([0-9.]*\)".*/\1/p'); \
    u=https://dist.torproject.org/torbrowser/$v/tor-browser-linux-x86_64-$v.tar.xz; wget -q -O tb.tar.xz $u; wget -q -O tb.asc $u.asc; \
    wget -q -O schluessel 'https://openpgpkey.torproject.org/.well-known/openpgpkey/torproject.org/hu/kounek7zrdx745qydx6p59t9mqjpuhdf?l=torbrowser'; \
    gpgv --status-fd 1 --keyring ./schluessel tb.asc tb.tar.xz 2>/dev/null | grep -q '^\[GNUPG:\] VALIDSIG .* EF6E286DDA85EA2A4BA7DE684E2C6E8793298290$'; \
    mkdir /tb; tar xJf tb.tar.xz -C /tb --strip-components=1; echo "$v" > /tb/fassung; \
    p=/tb/Browser/TorBrowser/Data/Browser/profile.default; mkdir -p $p/chrome; cp /user.js $p/; \
    sed 's#file:///usr/share/glappa/##g' /glappa/firefox.css > $p/chrome/userChrome.css; cp $p/chrome/userChrome.css $p/chrome/userContent.css; \
    cp /glappa/ComicNeue-Regular.ttf /glappa/ComicNeue-Bold.ttf /glappa/ComicNeue-OFL.txt /glappa/sterne.png $p/chrome/; \
    ! grep -q 'file://' $p/chrome/userChrome.css; ls -la $p $p/chrome; chown -R 1000:1000 /tb

# ── Was er an Bibliotheken braucht (er ist fuer glibc gebaut, Alpine hat musl) ──
# libavcodec: H.264 und AAC, das nehmen die meisten Videoseiten. Er bringt es selbst nicht mit, ohne sagen sie "No valid sources" oder
# aehnlich. libpulse: der Weg zum Ton (root/etc/glappa/ton). Beides ist auf den meisten Linux-Rechnern da, ohne faellt man eher auf.
FROM debian:stable-slim AS unterbau
RUN set -e; apt-get update -qq; apt-get upgrade -y -qq >/dev/null 2>&1; apt-get install -y -qq --no-install-recommends libgtk-3-0t64 libdbus-1-3 libasound2t64 libx11-xcb1 libxrandr2 libxtst6 libavcodec61 libpulse0 >/dev/null 2>&1; \
    echo 'user:x:1000:1000::/home/user:/bin/bash' >> /etc/passwd; echo 'user:x:1000:' >> /etc/group; mkdir -p /home/user /opt/tor-browser; \
    rm -rf /var/lib/apt /var/cache /var/log/* /usr/share/doc /usr/share/man /usr/share/locale /usr/share/info /etc/machine-id; du -xsh /

# ── durchlass: ein einziges Programm ohne Bibliotheken. In Go, denn es liest, was aus dem Kaefig kommt: kein Speicherfehler moeglich ──
FROM amd64/alpine:3.25 AS durchlass
RUN apk add -q go
COPY glappa-privat/durchlass/ /src/
RUN cd /src && go vet . && CGO_ENABLED=0 go build -trimpath -ldflags '-s -w' -o /durchlass .

# Zuerst apk upgrade (oben apt-get upgrade): was schon im Abbild von Docker steckt, hebt die Installation nicht an.
FROM amd64/alpine:3.25 AS root
RUN apk upgrade -q -U && apk add -q alpine-base openrc linux-virt mkinitfs eudev udev-init-scripts udev-init-scripts-openrc \
        xorg-server xf86-input-libinput xinit xsetroot xrandr setxkbmap xkbcomp xkeyboard-config dbus dbus-x11 \
        libx11 libxft libxinerama fontconfig font-dejavu tor nftables bubblewrap bash spice-vdagent spice-vdagent-openrc \
        e2fsprogs nnn nano less curl gpg gpg-agent exiv2 coreutils pulseaudio
COPY --from=glappa-suckless /out/usr /usr
COPY glappa-linux/root/etc/glappa/stars.xbm glappa-linux/root/etc/glappa/Xresources /etc/glappa/
COPY glappa-turbo/root/etc/glappa/anpassen glappa-turbo/root/etc/glappa/draht glappa-turbo/root/etc/glappa/umgebung glappa-turbo/root/etc/glappa/stil glappa-turbo/root/etc/glappa/farben /etc/glappa/
COPY glappa-turbo/root/usr/local/bin/terminal glappa-linux/root/usr/local/bin/geheim glappa-linux/root/usr/local/bin/passwort glappa-linux/root/usr/local/bin/spurlos /usr/local/bin/
COPY glappa-turbo/root/etc/X11/ /etc/X11/
COPY glappa-turbo/root/etc/acpi/ /etc/acpi/
COPY glappa-privat/root/ /
COPY --from=durchlass /durchlass /usr/local/bin/
COPY --from=unterbau / /kaefig
COPY --from=browser /tb /kaefig/opt/tor-browser
RUN set -e; \
    chmod 755 / /etc /etc/glappa /etc/glappa/* /etc/acpi/PWRF/* /usr/local/bin/*; chmod 644 /etc/inittab /etc/nftables.nft /etc/tor/torrc /etc/glappa/umgebung /etc/glappa/ton.pa /etc/glappa/stars.xbm /etc/glappa/Xresources; \
    adduser -D -s /bin/bash user; for g in video input audio; do adduser user $g; done; rm -f /home/user/.xsession; echo '. /etc/glappa/bashrc' > /home/user/.bashrc; echo '. ~/.bashrc' > /home/user/.bash_profile; chown user:user /home/user/.bashrc /home/user/.bash_profile; mkdir -p /daten; passwd -l root >/dev/null; \
    addgroup -S durchlass; adduser -S -D -H -h /dev/null -s /sbin/nologin -G durchlass durchlass; \
    for s in devfs dmesg udev udev-trigger udev-settle; do rc-update add $s sysinit; done; \
    for s in modules sysctl hostname bootmisc nftables networking; do rc-update add $s boot; done; \
    for s in tor acpid dbus spice-vdagentd; do rc-update add $s default; done; \
    for s in mount-ro killprocs; do rc-update add $s shutdown; done; \
    find / -xdev -path /kaefig -prune -o -perm /6000 -type f -print -exec chmod ug-s {} +; find /kaefig -xdev -perm /6000 -type f -exec chmod ug-s {} +; \
    K=$(ls /lib/modules); mkinitfs -F "base ext4 virtio kms" -o /boot/initramfs $K >/dev/null; cp /boot/vmlinuz-virt /boot/vmlinuz; \
    cp -a /lib/modules /module; apk del -q linux-virt mkinitfs; rm -rf /lib/modules; mv /module /lib/modules; [ -d /lib/modules/$K/kernel ]; \
    rm -rf /var/cache/apk/* /usr/share/man /usr/share/doc /etc/motd; du -xsh / /kaefig

FROM amd64/alpine:3.25 AS bild
RUN apk add -q e2fsprogs qemu-img
COPY --from=root / /rootfs
# machine-id: legt die Installation von dbus an. Ohne sie wuerfelt jeder Start eine neue (/etc/init.d/dbus, die Platte ist nur lesbar)
RUN set -e; mkdir /out; mv /rootfs/boot/vmlinuz /rootfs/boot/initramfs /out/; cp /rootfs/kaefig/opt/tor-browser/fassung /out/; \
    echo localhost > /rootfs/etc/hostname; printf '127.0.0.1 localhost\n' > /rootfs/etc/hosts; rm -f /rootfs/etc/resolv.conf; : > /rootfs/etc/resolv.conf; \
    rm -f /rootfs/etc/machine-id /rootfs/var/lib/dbus/machine-id /rootfs/kaefig/var/lib/dbus/machine-id; \
    rm -rf /rootfs/proc/* /rootfs/sys/* /rootfs/dev/* /rootfs/.dockerenv; mkdir -p /rootfs/media; \
    MB=$(( $(du -xsm /rootfs | cut -f1) * 12 / 10 + 64 )); \
    mke2fs -q -t ext4 -O ^has_journal -m 0 -d /rootfs -L privat64 /tmp/platte.raw ${MB}M; \
    qemu-img convert -c -O qcow2 /tmp/platte.raw /out/privat64.qcow2; rm /tmp/platte.raw; \
    cd /out && sha256sum * > SHA256SUMS && ls -l

FROM scratch
COPY --from=bild /out /
