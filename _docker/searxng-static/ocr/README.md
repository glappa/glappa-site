# Texterkennung fuer die Bildersuche

Fertige, unveraenderte Dateien aus npm. Der Browser laedt sie von
`/glappa-ocr/<version>/`, sobald jemand "Text lesen" drueckt (siehe
`../glappa-text.js`).

| Datei | Paket | Lizenz |
|---|---|---|
| `tesseract.min.js`, `worker.min.js` | tesseract.js 7.0.0 | Apache-2.0 |
| `tesseract-core-simd-lstm.wasm.js` | tesseract.js-core 7.0.0 | Apache-2.0 |
| `deu.traineddata.gz`, `eng.traineddata.gz` | @tesseract.js-data/deu und /eng 1.0.0 (`4.0.0_best_int`) | MIT / Apache-2.0 |

Der Apache liefert den Ordner mit einem Jahr Cache aus. Eine neue Version
bekommt deshalb einen **neuen Ordner**, und `ORT` in `glappa-text.js` zeigt darauf.
