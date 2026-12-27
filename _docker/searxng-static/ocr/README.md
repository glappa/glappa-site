# Texterkennung fuer die Bildersuche

Der Browser laedt diese Dateien von `/glappa-ocr/<ordner>/`, sobald jemand
"Text lesen" drueckt (siehe `../glappa-text.js` und `../glappa-text-worker.js`).
Bis auf `zeichen.json` sind es unveraenderte Originale, nur umbenannt.

| Datei | Original | Lizenz |
|---|---|---|
| `ort.js` | onnxruntime-web 1.31.1, `ort.wasm.bundle.min.mjs` | MIT |
| `ort.wasm` | onnxruntime-web 1.31.1, `ort-wasm-simd-threaded.wasm` | MIT |
| `finden.onnx` | PaddlePaddle/PP-OCRv5_mobile_det_onnx (Hugging Face, `e6f4fa85f0`) | Apache-2.0 |
| `lesen.onnx` | PaddlePaddle/latin_PP-OCRv5_mobile_rec_onnx (`89d3a50e2c`) | Apache-2.0 |
| `zeichen.json` | `character_dict` aus der `inference.yml` von `lesen.onnx` | Apache-2.0 |

`ort.js` heisst nicht `.mjs`, weil nicht jeder Server dafuer den richtigen
Dateityp schickt und der Browser das Modul dann ablehnt.

Der Apache liefert den Ordner mit einem Jahr Cache aus. Neue Dateien brauchen
deshalb einen **neuen Ordnernamen**, der dann im Worker steht.
