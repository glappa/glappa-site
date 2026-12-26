# Pakete fuer "Alpine Linux (sofort da)" (term/kern/pakete). Das wichtigste ist Mesa: dieselbe Fassung wie in Alpine 3.24, aber mit dem Treiber fuer die virtuelle
# Grafikkarte (virgl). Alpine baut ihn fuer 3.24 nicht mit, damit zeichnet dort alles in Software (1 bis 2 Bilder/s statt 1000).
# Dafuer ohne LLVM (170 MB) und ohne Treiber fuer echte Karten, die gibt es in der VM nicht. Gebaut wird auf x86 fuer ARM (clang).
FROM alpine:3.24 AS bau
RUN apk add --no-cache clang lld llvm meson ninja-build ninja pkgconf bison flex py3-mako py3-packaging py3-ply py3-yaml wayland-dev wayland-protocols xz openssl patch
RUN mkdir -p /arm/etc/apk && cp -r /usr/share/apk/keys /arm/etc/apk/ && cp /usr/share/apk/keys/aarch64/* /arm/etc/apk/keys/ 2>/dev/null; cp /etc/apk/repositories /arm/etc/apk/ \
 && apk add --root /arm --arch aarch64 --initdb --no-cache --no-scripts musl-dev gcc g++ linux-headers libdrm-dev libxdamage-dev libxshmfence-dev expat-dev eudev-dev \
	libx11-dev libxfixes-dev libxrandr-dev libxxf86vm-dev wayland-dev wayland-protocols xorgproto zlib-dev zstd-dev
ARG V=26.1.6
ADD https://mesa.freedesktop.org/archive/mesa-$V.tar.xz /quelle.tar.xz
COPY kern-pakete/SHA512 /SHA512
RUN sha512sum -c /SHA512 && mkdir /quelle && tar xJf /quelle.tar.xz -C /quelle --strip-components 1
COPY kern-pakete/arm.ini /arm.ini
RUN cd /quelle && meson setup /aus --cross-file /arm.ini --prefix /usr --libdir lib --buildtype release -Db_ndebug=true -Dgallium-drivers=virgl,softpipe -Dvulkan-drivers= \
	-Dplatforms=x11,wayland -Dllvm=disabled -Dgbm=enabled -Dglx=dri -Dopengl=true -Dgles1=enabled -Dgles2=enabled -Degl=enabled -Dgallium-va=disabled -Dgallium-rusticl=false \
	-Dvideo-codecs= -Dshader-cache=enabled -Dxmlconfig=enabled -Dexpat=enabled -Dzstd=enabled -Dxlib-lease=enabled -Dallow-kcmp=enabled -Dlibunwind=disabled -Dvalgrind=disabled -Dlmsensors=disabled \
	-Dbuild-tests=false -Ddri-drivers-path=/usr/lib/dri -Dcpp_rtti=false \
 && ninja -C /aus && DESTDIR=/fertig ninja -C /aus install
COPY kern-pakete/firefox /firefox
COPY kern-pakete/pack.sh /pack.sh
RUN sh /pack.sh $V

FROM scratch
COPY --from=bau /pakete /
