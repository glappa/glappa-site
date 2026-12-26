#!/bin/sh
# Aus dem fertigen Mesa dieselben Pakete schneiden wie Alpine (Namen, Abhaengigkeiten), dazu ein signiertes Verzeichnis.
# Fassung -r100: hoeher als die von Alpine 3.24, also nimmt apk diese. Kommt dort eine neuere Mesa-Fassung, gewinnt wieder die.
set -e
V=$1 R=$1-r100 F=/fertig/usr
mkdir -p /pakete /p
find $F -name '*.so*' -type f | while read -r f; do llvm-strip --strip-unneeded "$f"; done
openssl genrsa -out /tmp/privat.pem 4096 2>/dev/null       # gilt nur fuer diesen einen Bau und bleibt hier liegen
openssl rsa -in /tmp/privat.pem -pubout -out /pakete/glappa.rsa.pub 2>/dev/null

braucht() { find "$1" -name '*.so*' -type f | while read -r f; do llvm-readelf -d "$f"; done | sed -n 's/.*(NEEDED).*\[\(.*\)\]/so:\1/p' | sort -u; }
# paket NAME TEXT ABHAENGIG ANGEBOT DATEIEN...
paket() {
	n=$1 t=$2 d=$3 p=$4; shift 4
	mkdir -p "/p/$n/usr"
	for f; do mkdir -p "/p/$n/usr/$(dirname "$f")"; cp -a $F/$f "/p/$n/usr/$(dirname "$f")/"; done
	d="$d $(braucht "/p/$n")"
	# was es selbst enthaelt, braucht es nicht von anderen
	for x in $p; do d=$(echo "$d" | tr ' ' '\n' | grep -vx "${x%%=*}" | tr '\n' ' '); done
	apk mkpkg --files "/p/$n" --output "/pakete/$n-$R.apk" --sign-key /tmp/privat.pem --info "name:$n" --info "version:$R" --info "arch:aarch64" --info "description:$t" \
		--info "license:MIT AND SGI-B-2.0 AND BSL-1.0" --info "url:https://www.mesa3d.org" --info "origin:mesa" --info "depends:$(echo $d)" ${p:+--info "provides:$p"}
	echo "$n: $(echo $d)"
}
cd $F
paket mesa "Mesa, mit virgl und ohne LLVM (fuer die VM im Browser)" "" "so:libgallium-$V.so=0" "lib/libgallium-$V.so" share/drirc.d
paket mesa-gbm "Mesa libgbm" "mesa=$R" "so:libgbm.so.1=1.0.0" "lib/libgbm.so.1*" lib/gbm
paket mesa-gles "Mesa libGLES" "mesa=$R" "so:libGLESv1_CM.so.1=1.1.0 so:libGLESv2.so.2=2.0.0" "lib/libGLESv1_CM.so.1*" "lib/libGLESv2.so.2*"
paket mesa-egl "Mesa libEGL" "mesa=$R mesa-gles=$R" "so:libEGL.so.1=1.0.0" "lib/libEGL.so.1*"
paket mesa-gl "Mesa libGL" "mesa=$R" "so:libGL.so.1=1.2.0" "lib/libGL.so.1*"
paket mesa-dri-gallium "Mesa-Treiber" "mesa=$R" "" lib/dri
# Was von selbst mitkommt (install-if): zu Firefox der Ton (er kann nur PulseAudio) und eine Einstellung, zu allem mit fontconfig eine Schrift,
# sonst stehen in den Fenstern nur Kaestchen
zusatz() {
	apk mkpkg ${5:+--files "$5"} --output "/pakete/$1-$2.apk" --sign-key /tmp/privat.pem --info "name:$1" --info "version:$2" --info "arch:noarch" --info "description:Zusatz fuer die VM im Browser" \
		--info "license:MIT" --info "url:https://home.glappa.de" --info "depends:$4" --info "install-if:$3"
}
zusatz glappa-firefox 1-r0 firefox pulseaudio /firefox
zusatz glappa-schrift 1-r0 fontconfig font-liberation
cd /pakete
apk mkndx --allow-untrusted --sign-key /tmp/privat.pem --description "glappa mesa" --output packages.adb ./*.apk
ls -la /pakete
