# v86 - PC-Emulator in WebAssembly fuer "Meine VM"

Fremdcode, unveraendert. Benutzt von `term/vm.js`.

| Datei | Quelle |
|:---|:---|
| `libv86.js`, `v86.wasm` | npm-Paket `v86` 0.5.494 (github.com/copy/v86), BSD-2-Clause, siehe `LICENSE` |
| `seabios.bin`, `vgabios.bin` | Ordner `bios/` im selben Projekt: SeaBIOS und Bochs-VGABIOS, LGPL |

Aktualisieren: Paket neu holen, die zwei Dateien ersetzen, dann pruefen, ob
`fixnet()` in `term/vm.js` noch greift. Es haengt sich in
`network_adapter.fetch` und `form_response_head` ein.
