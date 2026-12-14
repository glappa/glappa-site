#!/bin/sh
# Packt QEMU mit allem, was es braucht, in den Ordner $1
set -e
o=$1 L=/usr/lib/x86_64-linux-gnu
mkdir -p $o/lib/gbm $o/bios
cp /opt/qemu/bin/qemu-system-x86_64 /opt/qemu/bin/qemu-img $o/
cp /src/qemu $o/qemu; chmod 755 $o/qemu
# Das laedt QEMU oder Mesa erst im Betrieb, steht also nicht in seiner Liste
M=/opt/mesa/lib
strip --strip-unneeded $M/*.so* $M/gbm/*.so
cp -L $L/libEGL.so.1 $L/libGL.so.1 $L/libOpenGL.so.0 $L/libGLESv2.so.2 $L/libGLdispatch.so.0 $L/libGLX.so.0 $M/libEGL_mesa.so.0 $M/libgallium-*.so $M/libgbm.so.1 $o/lib/
cp -L $M/gbm/*.so $o/lib/gbm/
export LD_LIBRARY_PATH=$M
cp /opt/mesa/share/glvnd/egl_vendor.d/50_mesa.json $o/lib/
# Alles, was diese Dateien brauchen, und was das wiederum braucht (ldd sagt es vollstaendig)
for f in $o/qemu-system-x86_64 $o/qemu-img $o/lib/*.so* $o/lib/gbm/*.so; do ldd "$f"; done | sed -n 's/.* => \(\/[^ ]*\).*/\1/p' | sort -u | while read -r f; do [ -e "$o/lib/$(basename "$f")" ] || cp -L "$f" $o/lib/; done
cp -L /lib64/ld-linux-x86-64.so.2 $o/lib/
unset LD_LIBRARY_PATH
strip --strip-unneeded $o/qemu-system-x86_64 $o/qemu-img
cd /opt/qemu/share/qemu
cp -r keymaps $o/bios/
cp bios-256k.bin bios.bin vgabios*.bin kvmvapic.bin linuxboot*.bin multiboot*.bin pvh.bin efi-*.rom edk2-x86_64-code.fd edk2-i386-vars.fd $o/bios/ 2>/dev/null || true
