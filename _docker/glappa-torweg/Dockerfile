# Der Tor-Router der schnellen VMs ("Tor" im Internet-Fenster, tools/vmturbo.py torweg): eine winzige VM ohne Platte, die
# einer anderen VM das Netz spielt, wie QEMU es ihr sonst spielt (10.0.2.2 Router, 10.0.2.3 DNS, DHCP), aber alles durch Tor
# schickt. Die VM merkt davon nichts und braucht nichts dafuer: das geht mit jedem System (Mint, Windows, eigene ISOs).
# Fuer die Windows-Analyse kann er mehr (weg/main.go): Tor mit Land, eigener Proxy, eigenes VPN (WireGuard), ein
# vorgetaeuschtes Netz, und HTTPS mitlesen.
# Er laeuft ganz aus der initramfs, Tor merkt sich nichts. Bauen: ./build.sh
#
# Ergebnis: vmlinuz, initramfs und kann (was dieser Router kann, fuer das Hilfsprogramm), dazu SHA256SUMS.

FROM amd64/alpine:3.25 AS kern
RUN apk add -q linux-virt kmod
# Nur die Module, die der Router braucht, mit allem, wovon sie abhaengen
RUN set -e; K=$(ls /lib/modules); mkdir -p /mod; \
    for m in virtio_pci virtio_net af_packet ipv6 nf_tables nft_chain_nat nft_redir nft_reject_inet nft_ct nf_conntrack nf_nat nft_masq nft_rt nft_exthdr \
        wireguard qemu_fw_cfg; do \
        modprobe -S $K --show-depends $m 2>/dev/null | awk '$1 == "insmod" { print $2 }'; done | sort -u > /liste; \
    while read -r f; do mkdir -p /mod$(dirname $f); cp $f /mod$f; done < /liste; \
    cp /lib/modules/$K/modules.order /lib/modules/$K/modules.builtin* /mod/lib/modules/$K/; depmod -b /mod $K; \
    cp /boot/vmlinuz-virt /vmlinuz; cat /liste

FROM amd64/alpine:3.25 AS weg
RUN apk add -q go
COPY glappa-torweg/weg/ /weg/
RUN cd /weg && CGO_ENABLED=0 go vet . && CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /glappa-weg .

FROM amd64/alpine:3.25 AS root
RUN apk add -q tor nftables dnsmasq wireguard-tools-wg ca-certificates-bundle && rm -rf /var/cache/apk/* /usr/share/man /usr/share/doc /etc/motd
COPY --from=kern /mod/lib/modules /lib/modules
COPY --from=weg /glappa-weg /usr/bin/glappa-weg
COPY glappa-torweg/root/ /
RUN chmod 755 /init /etc/glappa /etc/glappa/*; chmod 644 /etc/glappa/torweg.nft /etc/tor/torrc; mkdir -p /var/lib/tor; chown tor:tor /var/lib/tor; chmod 700 /var/lib/tor

FROM amd64/alpine:3.25 AS pack
RUN apk add -q cpio
COPY --from=root / /rootfs
COPY --from=kern /vmlinuz /out/vmlinuz
RUN set -e; cd /rootfs; rm -rf proc/* sys/* dev/* .dockerenv; \
    find . -xdev | cpio -o -H newc --quiet | gzip -9 > /out/initramfs; \
    cd /out && echo "tor land proxy vpn falsch lesen" > kann && sha256sum vmlinuz initramfs kann > SHA256SUMS && ls -l

FROM scratch
COPY --from=pack /out /
