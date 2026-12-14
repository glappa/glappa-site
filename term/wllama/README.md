# wllama - llama.cpp im Browser fuer den Helfer

Fremdcode, unveraendert (nur der Verweis auf die Sourcemap ist raus). Benutzt von `term/ki.js`.

| Datei | Quelle |
|:---|:---|
| `wllama.js`, `wllama.wasm` | npm-Paket `@wllama/wllama` 4.0.0 (`esm/index.min.js`, `esm/wasm/wllama.wasm`), MIT, siehe `LICENSE` |
| `compat.wasm` | npm-Paket `@wllama/wllama-compat` 4.0.0, fuer Safari und aeltere Browser |

Aktualisieren: alle drei Dateien zusammen aus derselben Version holen und `V` in
`term/ki.js` hochzaehlen, sonst mischt der Browser alte und neue aus dem Cache.

Die Modelle liegen nicht hier, sondern auf huggingface.co (Tabelle oben in `term/ki.js`).
