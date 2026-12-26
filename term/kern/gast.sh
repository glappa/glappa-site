# Laeuft bei jedem Start als root in der VM (rechner.js), bevor die Shell kommt: Name, Zeit, Netz, Pakete, Aussehen.
# G_NAME, G_TZ, G_NETZ, G_VOLL (alles erreichbar, sonst nur HTTP ueber die Seite), G_SPIEGEL (Paketspiegel der Seite), G_SPRACHE
hostname "$G_NAME"; echo "$G_NAME" > /etc/hostname; printf '127.0.0.1 localhost %s\n' "$G_NAME" > /etc/hosts
mkdir -p /etc/glappa /usr/local/bin
[ -s /etc/machine-id ] || tr -d - < /proc/sys/kernel/random/uuid > /etc/machine-id    # GTK und Firefox fragen danach
# Netz wie bei den anderen VMs: die Seite spielt den Router
[ -n "$G_NETZ" ] && { ip link set eth0 up; ip addr flush dev eth0; ip addr add 192.168.86.100/24 dev eth0; ip route replace default via 192.168.86.1; echo nameserver 192.168.86.1 > /etc/resolv.conf; }
a=http://$G_SPIEGEL; [ -n "$G_VOLL" ] || [ -z "$G_SPIEGEL" ] && a=http://dl-cdn.alpinelinux.org
sed -i "s#^https*://[^/]*/#$a/#" /etc/apk/repositories /etc/kw-apk-lazy 2>/dev/null
/etc/kw-apk-enable    # auch community, sonst faende "apk add" die meisten Programme mit Fenster nicht
# kw-*.sh liest jede Shell, auch eine ohne Anmeldung (/usr/lib/kw/shrc). Dieses kommt nach denen von unkernel.
cat > /etc/profile.d/kw-zz-glappa.sh <<'X'
. /etc/glappa/tz
if [ "$(id -u)" = 0 ]; then PS1='\[\033[91m\]\u@\h\[\033[0m\]:\[\033[93m\]\w\[\033[95m\]#\[\033[0m\] '; else PS1='\[\033[96m\]\u@\h\[\033[0m\]:\[\033[93m\]\w\[\033[95m\]$\[\033[0m\] '; fi
alias ll='ls -la'
[ -z "$GLAPPA_ERST" ] || { unset GLAPPA_ERST; /etc/glappa/uebersicht; }    # nur in der ersten Shell
X
echo "export TZ='$G_TZ'" > /etc/glappa/tz
if [ "$G_SPRACHE" = en ]; then cat > /etc/glappa/uebersicht <<'X'
#!/bin/sh
y='\033[93m' g='\033[95m' n='\033[0m'
printf "\n  ${g}Alpine Linux$n with its own kernel in your browser. Programs are for ARM64.\n\n"
printf "  ${y}sudo apk add python3$n  install programs\n  ${y}foot$n                  a terminal window, installs itself\n"
printf "  ${y}sudo apk add netsurf$n  a small web browser with a window\n  ${y}sudo apk add firefox$n  works too, best with 2 GB of memory and 4 cores\n  ${y}runterladen file$n      save a file to your PC, drag files in to upload\n  ${y}glappa$n                this overview\n\n"
X
else cat > /etc/glappa/uebersicht <<'X'
#!/bin/sh
y='\033[93m' g='\033[95m' n='\033[0m'
printf "\n  ${g}Alpine Linux$n mit eigenem Kern in deinem Browser. Programme sind für ARM64.\n\n"
printf "  ${y}sudo apk add python3$n  Programme nachinstallieren\n  ${y}foot$n                  ein Terminal-Fenster, kommt von selbst\n"
printf "  ${y}sudo apk add netsurf$n  ein kleiner Browser mit Fenster\n  ${y}sudo apk add firefox$n  geht auch, am besten mit 2 GB Speicher und 4 Kernen\n  ${y}runterladen datei$n     Datei auf deinen PC, hinein mit Ziehen\n  ${y}glappa$n                diese Übersicht\n\n"
X
fi
chmod 755 /etc/glappa/uebersicht; ln -sf /etc/glappa/uebersicht /usr/local/bin/glappa
cat > /etc/glappa/stat <<'X'
# Werte fuer die Leiste unter der Shell, dieselbe Zeile wie bei den anderen VMs. Nur Befehle der Shell, bis auf df
n=0
while :; do
	read -r _ a b c d e f g h _ < /proc/stat
	busy=$((a + b + c + f + g + h))
	while read -r k v _; do case $k in MemTotal:) mt=$v ;; MemAvailable:) ma=$v; break ;; esac; done < /proc/meminfo
	while read -r i r; do case $i in eth0:) set -- $r; rx=$1 tx=$9 ;; esac; done < /proc/net/dev
	read -r up _ < /proc/uptime
	[ $((n % 15)) = 0 ] && { set -- $(df -kP / | tail -n 1); dt=$2 du=$3; read -r name < /proc/sys/kernel/hostname; }
	n=$((n + 1))
	echo "stat $busy $((busy + d + e)) $((mt - ma)) $mt ${rx:-0} ${tx:-0} ${up%.*} $du $dt $name"
	sleep 3
done
X
# Das Relais fuer Fenster kam eben erst dazu (rechner.js): beim allerersten Start laeuft es noch nicht
/usr/lib/kw/bin/wland --boot
exit 0
