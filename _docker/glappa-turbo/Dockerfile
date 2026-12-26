# Glappa-Linux 64: das schnelle Glappa-Linux. Es laeuft nicht im Browser, sondern in echtem QEMU auf
# dem PC des Besuchers (tools/vmturbo.py, mit KVM und allen Kernen). Alpine x86_64, dwm-Desktop,
# Firefox und Privatsphaere ab Werk. Bauen: ./build.sh (der Kontext ist _docker/, damit das
# Sternenbild und die Werkzeuge aus glappa-linux/ dieselben sind).
#
# Ergebnis: glappa64.qcow2 (die Grundplatte, jede VM bekommt darueber ihre eigene), vmlinuz und
# initramfs (QEMU startet den Kernel direkt und gibt ihm Name, Tastatur und Zeitzone mit).

# ── dwm, st, dmenu im Glappa-Look, mit ein paar Verbesserungen ──
FROM amd64/alpine:3.25 AS suckless
RUN apk add -q build-base libx11-dev libxft-dev libxinerama-dev fontconfig-dev freetype-dev ncurses patch
WORKDIR /src
COPY glappa-turbo/tasten.h glappa-turbo/suckless.sh glappa-linux/desktops.h glappa-linux/aussehen.h glappa-linux/einbau.sh /src/
RUN sh suckless.sh

# ── Das System ──
# Firefox ist die ESR-Fassung: Alpine zieht deren Sicherheitsupdates in einer stabilen Fassung nach.
# Der Kernel gehoert am Ende nicht mehr apk: QEMU startet ihn von aussen, also darf "apk upgrade" in
# der VM seine Module nicht austauschen (sonst fehlen nach dem Neustart Netz und Bild).
# Zuerst apk upgrade: was schon im Abbild von Docker steckt (busybox, musl, apk), hebt apk add nicht an.
FROM amd64/alpine:3.25 AS root
RUN set -e; \
    apk upgrade -q -U; \
    apk add -q alpine-base openrc linux-virt mkinitfs e2fsprogs e2fsprogs-extra eudev udev-init-scripts udev-init-scripts-openrc \
        xorg-server xf86-input-libinput xinit xsetroot xrandr setxkbmap xkbcomp xkeyboard-config dbus dbus-x11 \
        libx11 libxft libxinerama fontconfig font-dejavu font-terminus font-noto-emoji \
        firefox-esr firefox-esr-intl tor unbound nftables ca-certificates tzdata \
        bash bash-completion doas doas-sudo-shim kbd-bkeymaps htop nano less nnn curl cmatrix maim xclip mpv feh file xdg-utils mesa-dri-gallium spice-vdagent spice-vdagent-openrc gpg gpg-agent exiv2 util-linux-misc agetty; \
    wget -q https://dl-cdn.alpinelinux.org/alpine/v3.20/community/x86_64/neofetch-7.1.0-r1.apk; apk verify -q neofetch-7.1.0-r1.apk; \
    apk add -q ./neofetch-7.1.0-r1.apk; rm neofetch-7.1.0-r1.apk; \
    mkdir -p /usr/share/glappa; wget -q -O /usr/share/glappa/ublock.xpi https://addons.mozilla.org/firefox/downloads/latest/ublock-origin/latest.xpi; \
    sha256sum /usr/share/glappa/ublock.xpi; unzip -l /usr/share/glappa/ublock.xpi | grep -q META-INF/mozilla.rsa; \
    m=https://releases.mozilla.org/pub/firefox/releases/$(apk info -ev firefox-esr | sed 's/firefox-esr-\(.*\)-r.*/\1/')esr; \
    wget -q -O /usr/share/glappa/deutsch.xpi $m/linux-x86_64/xpi/de.xpi; \
    wget -q -O - $m/SHA256SUMS | sed -n 's#  linux-x86_64/xpi/de.xpi$#  /usr/share/glappa/deutsch.xpi#p' > /tmp/summe; sha256sum -c /tmp/summe; rm /tmp/summe
COPY --from=suckless /out/usr /usr
COPY glappa-linux/root/etc/glappa/stars.xbm glappa-linux/root/etc/glappa/Xresources /etc/glappa/
COPY glappa-linux/root/usr/local/bin/geheim glappa-linux/root/usr/local/bin/passwort glappa-linux/root/usr/local/bin/spurlos /usr/local/bin/
COPY dwm-anzeige/anzeige /usr/local/bin/
COPY glappa-turbo/root/ /
RUN set -e; \
    chmod 755 / /etc /etc/glappa /usr/local/bin; chmod 755 /etc/glappa/* /usr/local/bin/* /etc/local.d/* /etc/acpi/PWRF/*; \
    chmod -R u=rwX,go=rX /etc/firefox /etc/unbound /etc/tor /usr/share/glappa; chmod 644 /etc/inittab /etc/nftables.nft /etc/glappa/tor.nft /etc/mpv/mpv.conf /etc/xdg/mimeapps.list; mkdir -p /var/lib/glappa /etc/nftables.d; cp /etc/glappa/pakete /var/lib/glappa/geholt; \
    apk info -v 2>/dev/null | sort | sha256sum | cut -c1-12 > /etc/glappa/stand; cp /etc/glappa/stand /var/lib/glappa/stand; \
    adduser -D -s /bin/bash user; for g in wheel video input audio tty users; do adduser user $g; done; rm -f /home/user/.xsession /etc/skel/.xsession; \
    printf 'permit nopass :wheel\npermit nopass :users as root cmd /etc/glappa/tordienst\n' > /etc/doas.d/glappa.conf; chmod 600 /etc/doas.d/glappa.conf; \
    chmod 644 /usr/lib/firefox-esr/glappa.cfg /usr/lib/firefox-esr/defaults/pref/glappa.js; \
    echo '. /etc/glappa/bashrc' > /home/user/.bashrc; echo '. ~/.bashrc' > /home/user/.bash_profile; chown -R user:user /home/user; \
    install -d -o unbound /var/lib/unbound; ln -s web /usr/local/bin/firefox; \
    printf 'auto lo\niface lo inet loopback\n\nauto eth0\niface eth0 inet dhcp\n' > /etc/network/interfaces; \
    for s in devfs dmesg udev udev-trigger udev-settle; do rc-update add $s sysinit; done; \
    for s in modules sysctl hostname bootmisc syslog networking hwclock; do rc-update add $s boot; done; \
    for s in unbound nftables acpid local dbus udev-postmount spice-vdagentd; do rc-update add $s default; done; \
    for s in mount-ro killprocs savecache; do rc-update add $s shutdown; done; \
    unbound-anchor -a /var/lib/unbound/root.key || true; chown unbound /var/lib/unbound/root.key; \
    K=$(ls /lib/modules); mkinitfs -F "base ext4 virtio kms" -o /boot/initramfs $K >/dev/null; cp /boot/vmlinuz-virt /boot/vmlinuz; \
    cp -a /lib/modules /module; apk del -q linux-virt mkinitfs; rm -rf /lib/modules; mv /module /lib/modules; [ -d /lib/modules/$K/kernel ]; \
    rm -rf /var/cache/apk/* /usr/share/man /usr/share/doc /etc/motd; du -xsh /

# ── Plattenabbild: ext4 aus dem fertigen System, als qcow2 gepackt ──
FROM amd64/alpine:3.25 AS bild
RUN apk add -q e2fsprogs qemu-img
COPY --from=root / /rootfs
# Name, hosts und resolv.conf erst hier: beim Bauen blendet Docker seine eigenen darueber, was man
# dort hineinschreibt, kommt nicht ins Abbild.
# machine-id: legt die Installation von dbus an, dann haetten alle VMs dieselbe. Weg damit, beim ersten Start macht sich jede VM
# ihre eigene (/etc/init.d/dbus). Loeschen, nicht leeren: an einer leeren Datei scheitert dbus-uuidgen, und dbus startet nicht.
RUN set -e; mkdir /out; mv /rootfs/boot/vmlinuz /rootfs/boot/initramfs /out/; \
    echo glappa > /rootfs/etc/hostname; printf '127.0.0.1 localhost glappa\n' > /rootfs/etc/hosts; \
    rm -f /rootfs/etc/resolv.conf; printf 'nameserver 127.0.0.1\n' > /rootfs/etc/resolv.conf; \
    rm -f /rootfs/etc/machine-id /rootfs/var/lib/dbus/machine-id; \
    rm -rf /rootfs/proc/* /rootfs/sys/* /rootfs/dev/* /rootfs/.dockerenv; \
    MB=$(( $(du -xsm /rootfs | cut -f1) * 13 / 10 + 512 )); \
    mke2fs -q -t ext4 -m 1 -d /rootfs -L glappa64 /tmp/platte.raw ${MB}M; \
    qemu-img convert -c -O qcow2 /tmp/platte.raw /out/glappa64.qcow2; rm /tmp/platte.raw; \
    cd /out && sha256sum * > SHA256SUMS && ls -l

FROM scratch
COPY --from=bild /out /
