# QEMU fuer die schnellen VMs, mit zwei Dingen, die das gewoehnliche nicht kann (glappa.patch, vnc-enc-h264.c):
#   - Die VM zeichnet auf der Grafikkarte dieses PCs (virtio-gpu mit virgl), auch in WSL, wo es keinen Renderknoten gibt.
#   - Ihr Bild kommt so oft beim Browser an, wie der Monitor es zeigt (bis 240 Hz statt 33). Bewegt sich viel, als H.264.
# Ergebnis ist ein Ordner, der alles mitbringt (auch Mesa und die C-Bibliothek) und in jedem Linux laeuft. Bauen: ./build.sh
FROM ubuntu:26.04 AS bau
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/ubuntu.sources; apt-get update -qq; \
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends build-essential ninja-build meson pkg-config python3 python3-venv python3-pip flex bison nasm wget xz-utils patch ca-certificates patchelf file \
        libglib2.0-dev libpixman-1-dev libslirp-dev libjpeg-dev libpng-dev zlib1g-dev libzstd-dev nettle-dev libgmp-dev libcap-ng-dev libaio-dev liburing-dev libseccomp-dev libfdt-dev \
        libepoxy-dev libgbm-dev libdrm-dev libvirglrenderer-dev libspice-protocol-dev libx264-dev libffmpeg-nvenc-dev \
        libegl1 libgl1 libgles2 >/dev/null
WORKDIR /src
# Nur die beiden Kodierer, fest eingebaut
RUN set -e; wget -q https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz; echo "05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41  ffmpeg-8.0.1.tar.xz" | sha256sum -c -; tar xf ffmpeg-8.0.1.tar.xz; cd ffmpeg-8.0.1; \
    ./configure --prefix=/opt/ff --disable-everything --disable-programs --disable-doc --disable-avformat --disable-avfilter --disable-avdevice --disable-network --disable-autodetect \
        --enable-gpl --enable-libx264 --enable-ffnvcodec --enable-nvenc --enable-encoder=h264_nvenc,libx264 --enable-pic >/dev/null; make -j$(nproc) >/dev/null 2>&1; make install >/dev/null
# Mesa: zeichnet auf AMD, Intel und Nouveau selbst, in WSL auf jeder Karte ueber Windows (d3d12). Ohne LLVM, das waere allein
# groesser als alles andere hier. Erst das Werkzeug, mit dem es seine eigenen Shader uebersetzt, das braucht LLVM nur beim Bauen.
# Die eine Aenderung: beim Anlegen eines Puffers raeumt d3d12 alte auf und nimmt dabei dieselbe Sperre ein zweites Mal.
RUN DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends python3-mako python3-yaml python3-packaging glslang-tools libexpat1-dev libelf-dev libglvnd-dev directx-headers-dev \
        cmake llvm-dev libclang-dev libclc-21-dev libllvmspirvlib-21-dev libpolly-21-dev spirv-tools spirv-tools-dev libudev-dev libopengl0 >/dev/null
RUN set -e; wget -q https://archive.mesa3d.org/mesa-26.2.4.tar.xz; echo "bce5f7fbebb934373b86c999a064d52fb5065878dc57f287f95346648ec832e9  mesa-26.2.4.tar.xz" | sha256sum -c -; tar xf mesa-26.2.4.tar.xz; mv mesa-26.2.4 mesa; \
    sed -i 's/(void) mtx_init(&mgr->mutex, mtx_plain);/(void) mtx_init(\&mgr->mutex, mtx_plain | mtx_recursive);/' mesa/src/gallium/auxiliary/pipebuffer/pb_bufmgr_slab.c; grep -q mtx_recursive mesa/src/gallium/auxiliary/pipebuffer/pb_bufmgr_slab.c
RUN cd mesa && { meson setup w --prefix=/usr/local --buildtype=release -Dplatforms= -Dgallium-drivers= -Dvulkan-drivers= -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Dglvnd=disabled \
        -Dllvm=enabled -Dmesa-clc=enabled -Dinstall-mesa-clc=true && ninja -C w install; } >/tmp/mesa.log 2>&1 || { tail -40 /tmp/mesa.log; exit 1; }
RUN cd mesa && { meson setup b --prefix=/opt/mesa --libdir=lib --buildtype=release -Dplatforms= -Dgallium-drivers=d3d12,radeonsi,r600,iris,crocus,nouveau,softpipe -Dvulkan-drivers= -Dglx=disabled -Degl=enabled -Dgbm=enabled \
        -Dgles1=disabled -Dgles2=enabled -Dglvnd=enabled -Dllvm=disabled -Dmesa-clc=system -Damd-use-llvm=false -Dlibunwind=disabled -Dlmsensors=disabled -Dvalgrind=disabled -Dgallium-va=disabled -Dgallium-d3d12-video=disabled \
        && ninja -C b install; } >/tmp/mesa.log 2>&1 || { grep -E "ERROR|error:|FAILED" /tmp/mesa.log | head; tail -30 /tmp/mesa.log; exit 1; }
COPY glappa-qemu/glappa.patch glappa-qemu/vnc-enc-h264.c /src/
RUN set -e; wget -q https://download.qemu.org/qemu-11.1.4.tar.xz; echo "2ec793f6eb71425797906837e05f7539df2ba580810d5bcfcbb06f2dc9b07458  qemu-11.1.4.tar.xz" | sha256sum -c -; tar xf qemu-11.1.4.tar.xz; \
    cd qemu-11.1.4; patch -p1 < ../glappa.patch; cp ../vnc-enc-h264.c ui/; \
    PKG_CONFIG_PATH=/opt/ff/lib/pkgconfig ./configure --prefix=/opt/qemu --target-list=x86_64-softmmu --without-default-features --enable-kvm --enable-tcg --enable-vnc --enable-vnc-jpeg --enable-png --enable-pixman \
        --enable-slirp --enable-opengl --enable-virglrenderer --enable-spice-protocol --enable-nettle --enable-linux-aio --enable-linux-io-uring --enable-seccomp --enable-zstd --enable-tools --enable-malloc-trim --enable-fdt=system --enable-tpm --disable-werror --audio-drv-list= \
        || { tail -60 build/meson-logs/meson-log.txt; exit 1; }; \
    make -j$(nproc) >/tmp/bau.log 2>&1 || { grep -E "error|undefined" /tmp/bau.log | head -40; exit 1; }; make install >/dev/null
COPY glappa-qemu/buendel.sh glappa-qemu/qemu /src/
RUN sh buendel.sh /out && du -sh /out

FROM scratch
COPY --from=bau /out /
