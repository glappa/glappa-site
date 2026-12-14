#!/bin/sh
# Baut qemu-system-x86_64 fuer den Browser (QEMU Wasm, github.com/ktock/qemu-wasm, GPL-2.0) und
# legt es nach term/qemu/. Braucht nur Docker und etwa 30 Minuten. Laeuft in Linux (unter Windows: WSL).
set -e
cd "$(dirname "$0")"
R=0ef7b4e2814b231705d8371dd7997f5b72e70baf
OUT=$(pwd)/../../term/qemu
B=${BAU:-$HOME/qemu-wasm-bau}; mkdir -p $B
cp Dockerfile res_query.c emcc-meson-wrap.sh cross.meson $B/
cd $B
printf 'src\nout\n*.log\n*.rc\n' > .dockerignore
[ -d src ] || { mkdir src && cd src && git init -q && git remote add origin https://github.com/ktock/qemu-wasm &&
	git fetch -q --depth 1 origin $R && git checkout -q FETCH_HEAD && cd ..; }
docker build -q -t buildqemu . > deps.log 2>&1 || { tail -20 deps.log; exit 1; }
docker rm -f build-qemu-wasm >/dev/null 2>&1 || true
docker run --rm -d --name build-qemu-wasm -v $B/src:/qemu/ buildqemu >/dev/null
F="-O3 -Wno-error=unused-command-line-argument -matomics -mbulk-memory -DNDEBUG -DG_DISABLE_ASSERT -D_GNU_SOURCE -sASYNCIFY=1 -pthread -sPROXY_TO_PTHREAD=1 -sFORCE_FILESYSTEM -sALLOW_TABLE_GROWTH -sTOTAL_MEMORY=2300MB -sWASM_BIGINT -sMALLOC=emmalloc --js-library=/build/node_modules/xterm-pty/emscripten-pty.js -sEXPORT_ES6=1 -sASYNCIFY_IMPORTS=ffi_call_js"
docker exec build-qemu-wasm emconfigure /qemu/configure --static --target-list=x86_64-softmmu --cpu=wasm32 --cross-prefix= \
	--without-default-features --enable-system --with-coroutine=fiber --enable-virtfs \
	--extra-cflags="$F" --extra-cxxflags="$F" --extra-ldflags="-sEXPORTED_RUNTIME_METHODS=getTempRet0,setTempRet0,addFunction,removeFunction,TTY,FS" > configure.log 2>&1
docker exec build-qemu-wasm emmake make -j$(nproc) qemu-system-x86_64 > make.log 2>&1
mkdir -p $OUT/xterm-pty
docker cp build-qemu-wasm:/build/qemu-system-x86_64 $OUT/out.js
docker cp build-qemu-wasm:/build/qemu-system-x86_64.wasm $OUT/
docker cp build-qemu-wasm:/build/qemu-system-x86_64.worker.js $OUT/ 2>/dev/null || true
for f in bios-256k.bin vgabios-stdvga.bin kvmvapic.bin linuxboot_dma.bin; do cp src/pc-bios/$f $OUT/; done
for f in index.js LICENSE.txt; do docker cp build-qemu-wasm:/build/node_modules/xterm-pty/$f $OUT/xterm-pty/; done
docker rm -f build-qemu-wasm >/dev/null
ls -l $OUT
