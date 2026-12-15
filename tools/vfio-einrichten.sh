#!/bin/bash
# vfio-einrichten.sh - eine Grafikkarte fuer VMs freigeben (GPU-Durchreichen), auf einem Linux-Rechner mit KVM.
#
#   sudo bash vfio-einrichten.sh 0000:01:00.0              Karte (und alles in ihrer IOMMU-Gruppe, etwa ihr Ton) freigeben
#   sudo bash vfio-einrichten.sh --trocken 0000:01:00.0    nur zeigen, was passieren wuerde
#   sudo bash vfio-einrichten.sh --zurueck 0000:01:00.0    die Karte wieder dem System geben
#
# Was es macht:
#   1. prueft: root, IOMMU an, die Adresse ist eine Grafikkarte, kein Programm benutzt sie gerade
#   2. bindet die Karte und alle Geraete ihrer IOMMU-Gruppe (ausser Bruecken) an vfio-pci (driver_override), sofort, ohne Neustart
#   3. damit es nach einem Neustart so bleibt: udev-Regel /etc/udev/rules.d/90-glappa-vfio.rules, vfio-pci wird beim Start geladen
#   4. der Benutzer (sonst SUDO_USER) darf /dev/vfio/<Gruppe> oeffnen, und QEMU darf den Arbeitsspeicher der VM festhalten
#      (memlock unbegrenzt, /etc/security/limits.d/90-glappa-vfio.conf, gilt ab der naechsten Anmeldung)
# Das Hilfsprogramm (vmnetz.py) laeuft ohne root und kann das nicht selbst, darum dieses Skript, einmal je Karte.
set -u
S=${GLAPPA_SYS:-/sys}        # zum Testen: ein nachgebautes sysfs
E=${GLAPPA_ETC:-/etc}
D=${GLAPPA_DEV:-/dev}
trocken=0; zurueck=0; trotzdem=0; adresse=
for a in "$@"; do
	case $a in
		--trocken) trocken=1 ;;
		--zurueck) zurueck=1 ;;
		--trotzdem) trotzdem=1 ;;
		-h|--hilfe|--help) sed -n '2,15p' "$0"; exit 0 ;;
		*) adresse=$a ;;
	esac
done
benutzer=${BENUTZER:-${SUDO_USER:-}}

fehler() { echo "FEHLER: $*" >&2; exit 1; }
tu() {                       # tu DATEI INHALT: in eine Datei im sysfs schreiben, oder beim Trockenlauf nur zeigen
	if [ $trocken = 1 ]; then echo "  wuerde: echo '$2' > $1"; else printf '%s' "$2" > "$1" || fehler "Schreiben nach $1 ging nicht"; fi
}
mach() {                     # mach BEFEHL...: ausfuehren, oder beim Trockenlauf nur zeigen
	if [ $trocken = 1 ]; then echo "  wuerde: $*"; else "$@"; fi
}

[ -n "$adresse" ] || fehler "Welche Karte? Zum Beispiel: sudo bash $0 0000:01:00.0  (die Adresse steht im Blatt Bearbeiten, Anzeige)"
case $adresse in [0-9a-f][0-9a-f][0-9a-f][0-9a-f]:[0-9a-f][0-9a-f]:[0-9a-f][0-9a-f].[0-7]) ;; *) fehler "\"$adresse\" ist keine PCI-Adresse wie 0000:01:00.0" ;; esac
[ $trocken = 1 ] || [ "$(id -u)" = 0 ] || [ -n "${GLAPPA_SYS:-}" ] || fehler "Das braucht root: sudo bash $0 $*"
dev=$S/bus/pci/devices/$adresse
[ -e "$dev" ] || fehler "Ein Geraet $adresse gibt es auf diesem Rechner nicht (lspci -D zeigt alle)"
case $(cat "$dev/class") in 0x03*) ;; *) fehler "$adresse ist keine Grafikkarte" ;; esac
[ -e "$dev/iommu_group" ] || fehler "IOMMU ist aus. Im BIOS/UEFI VT-d (Intel) oder AMD-Vi/IOMMU einschalten, bei Intel dazu den Kernel-Parameter intel_iommu=on (in /etc/default/grub, dann update-grub und neu starten)"
gruppe=$(basename "$(readlink "$dev/iommu_group")")
treiber() { [ -e "$S/bus/pci/devices/$1/driver" ] && basename "$(readlink "$S/bus/pci/devices/$1/driver")" || echo -; }

# Alles in der Gruppe ausser Bruecken: das muss gemeinsam an die VM
teile=
for x in "$S/kernel/iommu_groups/$gruppe/devices/"*; do
	b=${x##*/}
	case $(cat "$S/bus/pci/devices/$b/class") in 0x0604*) continue ;; esac
	teile="$teile $b"
done
echo "Karte $adresse, IOMMU-Gruppe $gruppe:"
for b in $teile; do echo "  $b  Treiber: $(treiber "$b")"; done

regeln=$E/udev/rules.d/90-glappa-vfio.rules
grenze=$E/security/limits.d/90-glappa-vfio.conf
laden=$E/modules-load.d/glappa-vfio.conf

if [ $zurueck = 1 ]; then
	for b in $teile; do
		tu "$S/bus/pci/devices/$b/driver_override" ""
		[ "$(treiber "$b")" = vfio-pci ] && tu "$S/bus/pci/drivers/vfio-pci/unbind" "$b"
		tu "$S/bus/pci/drivers_probe" "$b"
		[ -f "$regeln" ] && mach sed -i "/KERNEL==\"$b\"/d" "$regeln"
	done
	[ -f "$regeln" ] && mach sed -i "/KERNEL==\"$gruppe\", SUBSYSTEM==\"vfio\"/d" "$regeln"
	echo "Fertig: $adresse gehoert wieder dem System (Treiber jetzt: $(treiber "$adresse"))."
	exit 0
fi

# Sicherheit: nicht die Karte nehmen, die das Bild dieses Rechners macht, und keine, die ein Programm offen hat
if [ "$(cat "$dev/boot_vga" 2>/dev/null)" = 1 ] && [ $trotzdem = 0 ]; then
	fehler "$adresse zeigt das Bild dieses Rechners (boot_vga). Gibst du sie weg, wird der Bildschirm schwarz. Wenn du das willst (Rechner ohne Bildschirm, per SSH): --trotzdem"
fi
if command -v fuser >/dev/null 2>&1 && [ -z "${GLAPPA_SYS:-}" ]; then
	offen=
	for k in "$dev"/drm/card* "$dev"/drm/renderD*; do [ -e "$k" ] && offen="$offen $D/dri/${k##*/}"; done
	[ "$(treiber "$adresse")" = nvidia ] && offen="$offen $(ls $D/nvidia[0-9]* 2>/dev/null | tr '\n' ' ')"
	wer=$(fuser $offen 2>/dev/null | tr -s ' ')
	if [ -n "$wer" ] && [ $trotzdem = 0 ]; then
		echo "Diese Programme benutzen die Karte noch:" >&2
		for p in $wer; do echo "  $p $(tr '\0' ' ' < /proc/$p/cmdline 2>/dev/null | cut -c1-80)" >&2; done
		fehler "erst beenden (z. B. einen Desktop oder Xorg auf dieser Karte, nvidia-persistenced), dann nochmal"
	fi
fi

mach modprobe vfio-pci
for b in $teile; do
	tu "$S/bus/pci/devices/$b/driver_override" vfio-pci
	t=$(treiber "$b")
	if [ "$t" != vfio-pci ]; then
		[ "$t" != - ] && tu "$S/bus/pci/devices/$b/driver/unbind" "$b"
		tu "$S/bus/pci/drivers_probe" "$b"
	fi
done
if [ $trocken = 0 ]; then
	for b in $teile; do [ "$(treiber "$b")" = vfio-pci ] || fehler "$b haengt danach an $(treiber "$b") statt an vfio-pci. Haelt ein Programm sie noch? Ein Neustart hilft (die Regel unten gilt dann gleich beim Start)"; done
fi

# Nach einem Neustart genauso: udev setzt driver_override, bevor ein Grafiktreiber sie nimmt
mach mkdir -p "$(dirname "$regeln")" "$(dirname "$grenze")" "$(dirname "$laden")"
neu=
[ -f "$regeln" ] && neu=$(grep -v "KERNEL==\"\($(echo $teile | sed 's/ /\\|/g')\)\"\|KERNEL==\"$gruppe\", SUBSYSTEM==\"vfio\"" "$regeln")
neu="$neu
# glappa: $adresse fuer VMs (vfio-einrichten.sh)"
for b in $teile; do neu="$neu
ACTION==\"add\", SUBSYSTEM==\"pci\", KERNEL==\"$b\", ATTR{driver_override}=\"vfio-pci\""; done
if [ -n "$benutzer" ]; then neu="$neu
KERNEL==\"$gruppe\", SUBSYSTEM==\"vfio\", OWNER=\"$benutzer\", MODE=\"0600\""; fi
if [ $trocken = 1 ]; then echo "  wuerde $regeln schreiben:"; echo "$neu" | sed '/^$/d; s/^/    /'; else echo "$neu" | sed '/^$/d' > "$regeln"; fi
if [ $trocken = 1 ]; then echo "  wuerde: echo vfio-pci > $laden"; else echo vfio-pci > "$laden"; fi
if [ -n "$benutzer" ]; then
	mach chown "$benutzer" "$D/vfio/$gruppe"
	if [ $trocken = 1 ]; then echo "  wuerde $grenze schreiben: $benutzer soft/hard memlock unlimited"
	else printf '%s soft memlock unlimited\n%s hard memlock unlimited\n' "$benutzer" "$benutzer" > "$grenze"; fi
	# Laeuft das Hilfsprogramm als systemd-Benutzerdienst (vmnetz.py --einrichten), gilt limits.d dort nicht: der Dienstverwalter
	# des Benutzers bekommt seine Grenzen von systemd (oft 8 GB oder weniger). Darum auch dort unbegrenzt, ab seinem naechsten Start.
	uid=$(id -u "$benutzer" 2>/dev/null)
	if [ -n "$uid" ]; then
		zusatz=$E/systemd/system/user@$uid.service.d/90-glappa-memlock.conf
		mach mkdir -p "$(dirname "$zusatz")"
		if [ $trocken = 1 ]; then echo "  wuerde $zusatz schreiben: LimitMEMLOCK=infinity"; else printf '[Service]\nLimitMEMLOCK=infinity\n' > "$zusatz"; fi
		[ -z "${GLAPPA_SYS:-}" ] && command -v systemctl >/dev/null 2>&1 && mach systemctl daemon-reload
	fi
else
	echo "Hinweis: kein Benutzer bekannt (BENUTZER=name sudo -E bash $0 ...), /dev/vfio/$gruppe gehoert weiter root" >&2
fi
mach udevadm control --reload-rules
echo
echo "Fertig: $adresse ist fuer VMs freigegeben (vfio-pci, Gruppe $gruppe)."
echo "Einmal den Rechner neu starten, damit memlock ueberall gilt (auch fuer das Hilfsprogramm als Dienst). Dann im Terminal unter"
echo "Bearbeiten, Anzeige, die Karte waehlen. Zurueckgeben: sudo bash $0 --zurueck $adresse"
