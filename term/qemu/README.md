# QEMU im Browser (fuer "Linux 64 Bit" in terminal.html)

v86 kann nur 32 Bit. Die 64-Bit-VM laeuft deshalb in QEMU, als WebAssembly uebersetzt.

| Datei | Was | Herkunft, Lizenz |
|:---|:---|:---|
| `out.js`, `qemu-system-x86_64.wasm`, `qemu-system-x86_64.worker.js` | QEMU (x86_64) | [ktock/qemu-wasm](https://github.com/ktock/qemu-wasm) Stand `0ef7b4e`, GPL-2.0, gebaut mit `_docker/qemu-wasm/build.sh` |
| `bios-256k.bin`, `vgabios-stdvga.bin`, `kvmvapic.bin`, `linuxboot_dma.bin` | BIOS und ROMs aus `pc-bios/` derselben Quelle | SeaBIOS (LGPL-3.0), QEMU (GPL-2.0) |
| `xterm-pty/` | verbindet xterm.js mit der Konsole von QEMU | [xterm-pty](https://github.com/mame/xterm-pty) 0.10.1, MIT |
| `vm64.html`, `vm64.js` | der Rahmen, in dem eine 64-Bit-VM laeuft | eigener Code |

Das System darin (Kernel und initramfs) liegt in `term/vm64/`, gebaut aus `_docker/glappa-linux64/`.
