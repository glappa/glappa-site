# Glappa-Linux 64: das System fuer die 64-Bit-VM in terminal.html. Sie laeuft nicht in v86
# (kann nur 32 Bit), sondern in QEMU, das als WebAssembly im Browser rechnet (term/qemu/).
# Alpine x86_64, nur Shell. Bauen: ./build.sh, Ergebnis in term/vm64/
FROM amd64/alpine:3.22 AS root
RUN set -e; \
    apk add -q bash nano htop less doas curl ca-certificates ncurses-terminfo-base e2fsprogs nnn gpg gpg-agent exiv2; \
    adduser -D -s /bin/bash user; adduser user wheel; \
    echo 'permit nopass :wheel' > /etc/doas.d/glappa.conf; chmod 600 /etc/doas.d/glappa.conf; \
    echo '. /etc/glappa/bashrc' > /home/user/.bashrc; echo '. ~/.bashrc' > /home/user/.bash_profile; chown -R user:user /home/user; \
    rm -rf /var/cache/apk/* /usr/share/man /usr/share/doc /etc/motd
COPY root/ /
RUN chmod 755 /etc/glappa /etc/glappa/*; chmod 644 /etc/inittab; \
    cd / && tar czf /rootfs.tar.gz --exclude=./rootfs.tar.gz --exclude=./proc --exclude=./sys --exclude=./dev bin etc home lib media mnt opt root run sbin srv tmp usr var

# neofetch gibt es in Alpine nur bis 3.20, danach heisst der Nachfolger fastfetch. Es ist ein einziges
# Bash-Skript, darum kommt das Paket aus 3.20 in ein winziges eigenes Repository (/etc/glappa/apk), und
# "apk add neofetch" geht wie gewohnt. Das Paket selbst ist von Alpine unterschrieben. Den Index
# unterschreibt ein Schluessel, der nur fuer diesen Bau entsteht und danach geloescht ist: so kann
# niemand der VM weitere Pakete unterschieben.
FROM amd64/alpine:3.22 AS neofetch
RUN set -e; apk add -q abuild; mkdir -p /repo/x86_64; cd /repo/x86_64; \
    wget -q https://dl-cdn.alpinelinux.org/alpine/v3.20/community/x86_64/neofetch-7.1.0-r1.apk; apk verify -q neofetch-7.1.0-r1.apk; \
    apk index -q --rewrite-arch x86_64 -o APKINDEX.tar.gz neofetch-7.1.0-r1.apk 2>/dev/null; \
    openssl genrsa -out /tmp/glappa.rsa 2048 2>/dev/null; openssl rsa -in /tmp/glappa.rsa -pubout -out /repo/glappa.rsa.pub 2>/dev/null; \
    abuild-sign -q -k /tmp/glappa.rsa APKINDEX.tar.gz; rm /tmp/glappa.rsa; ls -lR /repo

# Kernel und initramfs: legt beim ersten Start die Platte an und packt das System darauf aus
FROM amd64/alpine:3.22 AS boot
RUN apk add -q --no-scripts linux-virt busybox-static e2fsprogs cpio gzip kmod
COPY init /init
COPY --from=root /rootfs.tar.gz /rootfs.tar.gz
COPY root/etc/glappa /glappa
COPY --from=neofetch /repo /glappa/apk
RUN set -e; K=$(ls /lib/modules); \
    mkdir -p /i/bin /i/sbin /i/lib /i/mod /i/dev /i/proc /i/sys /i/disk /out; \
    cp /bin/busybox.static /i/bin/busybox; cp /init /i/init; chmod +x /i/init; cp /rootfs.tar.gz /i/; cp -r /glappa /i/glappa; \
    cp /sbin/mke2fs /i/sbin/; for l in $(ldd /sbin/mke2fs | awk '/=>/ { print $3 }') /lib/ld-musl-x86_64.so.1; do cp -L $l /i/lib/; done; \
    for m in ext4 virtio_blk virtio_pci virtio_console virtio_net; do modprobe -S $K --show-depends $m 2>/dev/null | awk '$1=="insmod"{print $2}'; done | awk '!s[$0]++' > /list; \
    while read -r f; do b=$(basename "$f" .gz); case "$f" in *.gz) gunzip -c "$f" > /i/mod/$b;; *) cp "$f" /i/mod/$b;; esac; echo $b; done < /list > /i/mod/order; \
    cat /i/mod/order | tr '\n' ' '; \
    cd /i && find . | cpio -o -H newc 2>/dev/null | gzip -9 > /out/initrd.bin; cp /boot/vmlinuz-virt /out/kernel.bin; ls -l /out

FROM scratch
COPY --from=boot /out /
