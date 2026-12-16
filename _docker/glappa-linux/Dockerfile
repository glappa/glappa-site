# Glappa-Linux: das kleine System, das in terminal.html beim Besucher im
# Browser laeuft (v86). Alpine 32 Bit + dwm, st, dmenu. Bauen: ./build.sh
#
# Angepasst wird wie bei suckless ueblich im Quelltext: Farben und Tasten
# stehen in den sed-Zeilen unten, alles andere in root/.
# Dazu ein Ersatz fuer libgbm: der modesetting-Treiber von X (kann die Aufloesung im Betrieb
# aendern) will sie, und die echte zieht Mesa mit LLVM nach (350 MB). Gebraucht wird sie nur fuer
# 3D (glamor), das hier niemand laedt.
# st kann zurueckblaettern (Umschalt+Bild auf/ab, Mausrad) und bricht beim Groessenwechsel neu um, wie in
# glappa-turbo/suckless.sh: ohne scrollback-reflow schnitt es jede Zeile ab, sobald sein Fenster einmal schmaler war,
# und holte sie nie zurueck. Die Patches sind fuer 0.9.2: vorher die drei Stellen, an denen 0.9.3 nur Kommentare
# und ein "> 1" geaendert hat, zurueck.
FROM i386/alpine:3.22 AS suckless
RUN apk add -q build-base libx11-dev libxft-dev libxinerama-dev fontconfig-dev freetype-dev ncurses patch
WORKDIR /src
COPY desktops.h aussehen.h einbau.sh ./
RUN set -e; \
    wget -q https://dl.suckless.org/dwm/dwm-6.6.tar.gz https://dl.suckless.org/st/st-0.9.3.tar.gz https://dl.suckless.org/tools/dmenu-5.4.tar.gz \
        https://st.suckless.org/patches/scrollback/st-scrollback-0.9.2.diff https://st.suckless.org/patches/scrollback/st-scrollback-reflow-0.9.2.diff \
        https://st.suckless.org/patches/scrollback/st-scrollback-mouse-20220127-2c5edf2.diff; \
    for f in *.tar.gz; do tar xzf "$f"; done; \
    cd /src/dwm-6.6; cp config.def.h config.h; \
    sed -i -e 's/"monospace:size=10"/"DejaVu Sans Mono:pixelsize=15"/g' \
        -e 's/^static const unsigned int borderpx.*/static const unsigned int borderpx = 1;/' \
        -e 's/^static const int showbar .*/static const int showbar = 0;/; s/^static const int resizehints .*/static const int resizehints = 0;/' \
        -e 's/^static const char \*tags\[\].*/static const char *tags[] = { "1", "2", "3", "4", "5", "6", "7", "8", "9" };/' \
        -e 's/col_gray1\[\] *= .*/col_gray1[] = "#000000";/' \
        -e 's/col_gray2\[\] *= .*/col_gray2[] = "#005500";/' \
        -e 's/col_gray3\[\] *= .*/col_gray3[] = "#00ff00";/' \
        -e 's/col_gray4\[\] *= .*/col_gray4[] = "#000000";/' \
        -e 's/col_cyan\[\] *= .*/col_cyan[] = "#00ff00";/' \
        -e 's/{ col_gray4, col_cyan, *col_cyan *}/{ col_gray4, col_cyan, "#ff00ff" }/' \
        -e 's/{ "Gimp".*/{ "Gimp", NULL, NULL, 0, 1, -1 },/; /"Firefox"/d' config.h; \
    sh /src/einbau.sh /src /dev/ttyS0 /run/wm; \
    cd /src/st-0.9.3; patch -p1 -s < ../st-scrollback-0.9.2.diff; \
    sed -i -e 's|^\t\t\tcase 47: /\* swap screen buffer \*/$|\t\t\tcase 47: /* swap screen */|' -e 's|^\t\t\tcase 1047: /\* swap screen buffer \*/$|\t\t\tcase 1047:|' \
        -e 's|^\t\t\tcase 1048: /\* save/restore cursor (like DECSC/DECRC) \*/$|\t\t\tcase 1048:|' -e '/^\t\tcase 1: \/\* above \*\/$/{n;s/^\t\t\tif (term.c.y > 0)$/\t\t\tif (term.c.y > 1)/}' st.c; \
    for p in ../st-scrollback-reflow-0.9.2.diff ../st-scrollback-mouse-20220127-2c5edf2.diff; do patch -p1 -s < "$p"; done; \
    grep -q 'treflow' st.c; cp config.def.h config.h; \
    sed -i -e 's/^static char \*font = .*/static char *font = "DejaVu Sans Mono:pixelsize=15:antialias=true:autohint=true";/' \
        -e 's/"red3"/"#ff4444"/; s/"green3"/"#00ff00"/; s/"yellow3"/"#ffff00"/; s/"blue2"/"#6a9bff"/; s/"magenta3"/"#ff00ff"/; s/"cyan3"/"#00ffff"/' \
        -e 's/"gray90", \/\* default foreground/"#00ff00", \/* default foreground/' config.h; \
    for d in dwm-6.6 st-0.9.3 dmenu-5.4; do make -C /src/$d PREFIX=/usr DESTDIR=/out CC='cc -Os' install >/dev/null; done; \
    mkdir /tmp/xs && cd /tmp/xs && apk fetch -q xorg-server && { tar xzf xorg-server-*.apk 2>/dev/null || true; }; \
    nm -D --undefined-only usr/lib/xorg/modules/drivers/modesetting_drv.so | awk '$2 ~ /^gbm_/ { print "void *" $2 "(void) { return 0; }" }' > gbm.c; \
    [ -s gbm.c ]; mkdir -p /out/usr/lib; cc -shared -fPIC -Os -o /out/usr/lib/libgbm.so.1 -Wl,-soname,libgbm.so.1 gbm.c; \
    rm -rf /out/usr/share/man; strip /out/usr/bin/dwm /out/usr/bin/st /out/usr/bin/dmenu /out/usr/bin/stest; ls -l /out/usr/bin

# neofetch gibt es in Alpine nur bis 3.20, danach heisst der Nachfolger fastfetch. Es ist ein einziges
# Bash-Skript, darum kommt das Paket aus 3.20 in ein winziges eigenes Repository (/etc/glappa/apk), und
# "apk add neofetch" geht wie gewohnt. Das Paket selbst ist von Alpine unterschrieben. Den Index
# unterschreibt ein Schluessel, der nur fuer diesen Bau entsteht und danach geloescht ist: so kann
# niemand der VM weitere Pakete unterschieben.
FROM i386/alpine:3.22 AS neofetch
RUN set -e; apk add -q abuild; mkdir -p /repo/x86; cd /repo/x86; \
    wget -q https://dl-cdn.alpinelinux.org/alpine/v3.20/community/x86/neofetch-7.1.0-r1.apk; apk verify -q neofetch-7.1.0-r1.apk; \
    apk index -q --rewrite-arch x86 -o APKINDEX.tar.gz neofetch-7.1.0-r1.apk 2>/dev/null; \
    openssl genrsa -out /tmp/glappa.rsa 2048 2>/dev/null; openssl rsa -in /tmp/glappa.rsa -pubout -out /repo/glappa.rsa.pub 2>/dev/null; \
    abuild-sign -q -k /tmp/glappa.rsa APKINDEX.tar.gz; rm /tmp/glappa.rsa; ls -lR /repo

FROM i386/alpine:3.22 AS root
# So wenig wie moeglich, nichts davon ruft nach Hause. Fuer den Alltag: nnn (Dateien),
# nano (Text), nsxiv (Bilder), gpg und exiv2 (stecken in geheim und
# spurlos), darkhttpd und dropbear (stecken in netz, laufen nur auf Wunsch).
# X kommt ohne seine Paket-Abhaengigkeiten ins Image: xorg-server zieht sonst
# mesa+LLVM nach (350 MB), die ohne 3D-Treiber niemand laedt.
RUN set -e; \
    apk add -q bash nano htop less curl doas ncurses cmatrix e2fsprogs \
        nnn nsxiv exiv2 gpg gpg-agent darkhttpd dropbear \
        libx11 libxft libxinerama fontconfig font-terminus font-dejavu setxkbmap xkbcomp xkeyboard-config xsetroot xrandr xeyes xclock xcalc \
        pixman libxfont2 libpciaccess libxcvt libdrm libxshmfence eudev-libs libxdmcp libxau nettle; \
    mkdir /tmp/x && cd /tmp/x; \
    apk fetch -q xorg-server xorg-server-common xf86-video-fbdev xf86-input-evdev libevdev mtdev; \
    for p in *.apk; do tar xzf "$p" -C / --exclude='.[A-Z]*' 2>/dev/null; done; \
    rm -rf /tmp/x /usr/lib/xorg/modules/libglamoregl.so \
        /usr/lib/xorg/modules/extensions/libglx.so /usr/share/X11/xorg.conf.d/*
COPY --from=suckless /out/usr /usr
COPY root/ /
COPY --from=neofetch /repo /etc/glappa/apk
RUN set -e; \
    chmod 755 / /etc /etc/doas.d /etc/gnupg /etc/glappa /etc/glappa/* /usr /usr/local /usr/local/bin /usr/local/bin/*; \
    chmod -R u=rwX,go=rX /etc/firefox; \
    chmod 644 /etc/inittab /etc/gnupg/gpg.conf; chmod 600 /etc/doas.d/glappa.conf; \
    adduser -D -s /bin/bash user; adduser user wheel; adduser user tty; adduser user input; \
    echo '. /etc/glappa/bashrc' > /home/user/.bashrc; echo '. ~/.bashrc' > /home/user/.bash_profile; chown -R user:user /home/user; \
    rm -f /etc/motd; \
    find /usr/share/fonts/dejavu -type f ! -name DejaVuSans.ttf ! -name DejaVuSansMono.ttf -delete; fc-cache -f; \
    apk add -q -t bau mkfontscale; mkfontscale /usr/share/fonts/dejavu; mkfontdir /usr/share/fonts/dejavu; apk del -q bau; \
    ! ldd /usr/libexec/Xorg /usr/lib/xorg/modules/*/*_drv.so /usr/lib/xorg/modules/*.so 2>&1 | grep 'Error loading'; \
    rm -rf /var/cache/apk/* /usr/share/man /usr/share/doc; du -xsh / 2>/dev/null

# Kernel + winziges initramfs: laedt die Module und legt beide Platten uebereinander
FROM i386/alpine:3.22 AS boot
RUN apk add -q --no-scripts linux-virt e2fsprogs cpio gzip kmod busybox-static
COPY initramfs-init /init
COPY --from=root / /rootfs
RUN set -e; K=$(ls /lib/modules); \
    MODS="ext4 overlay sd_mod psmouse evdev bochs 9p 9pnet_virtio virtio_net af_packet fbcon"; \
    mkdir -p /i/bin /i/mod /i/dev /i/proc /i/sys /i/base /i/disk /i/new /out; \
    cp /bin/busybox.static /i/bin/busybox; cp /init /i/init; chmod +x /i/init; \
    for m in $MODS; do modprobe -S $K --show-depends $m 2>/dev/null | awk '$1=="insmod"{print $2}'; done | awk '!s[$0]++' > /list; \
    while read -r f; do b=$(basename "$f" .gz); case "$f" in *.gz) gunzip -c "$f" > /i/mod/$b;; *) cp "$f" /i/mod/$b;; esac; echo $b; done < /list > /i/mod/order; \
    cat /i/mod/order | tr '\n' ' '; \
    mkdir -p /rootfs/lib/modules/$K /rootfs/mnt/austausch; \
    cd /i && find . | cpio -o -H newc 2>/dev/null | gzip -9 > /out/initrd; cp /boot/vmlinuz-virt /out/kernel; \
    rm -rf /rootfs/proc/* /rootfs/sys/* /rootfs/dev/* /rootfs/.dockerenv; \
    MB=$(( $(du -xsm /rootfs | cut -f1) * 115 / 100 + 8 )); \
    mke2fs -q -t ext4 -O ^has_journal,^resize_inode -m 0 -i 8192 -d /rootfs -L glappa -U 67a99a00-1997-4000-8000-006c61707061 /out/base.img ${MB}M; \
    ls -l /out

FROM scratch
COPY --from=boot /out /
