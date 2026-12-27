# Texterkennung und Uebersetzer fuer die Bildersuche

Der Browser laedt diese Dateien von `/glappa-ocr/<ordner>/`, sobald jemand
"Text lesen" oder "Uebersetzen" drueckt. Der Apache liefert sie mit einem Jahr
Cache aus. Geaenderte Dateien brauchen deshalb einen **neuen Ordnernamen**, der
dann im jeweiligen Worker steht.

## `ppocr5-1/` lesen (`../glappa-text-worker.js`)

Unveraenderte Originale, nur umbenannt:

| Datei | Original | Lizenz |
|---|---|---|
| `ort.js` | onnxruntime-web 1.31.1, `ort.wasm.bundle.min.mjs` | MIT |
| `ort.wasm` | onnxruntime-web 1.31.1, `ort-wasm-simd-threaded.wasm` | MIT |
| `finden.onnx` | PaddlePaddle/PP-OCRv5_mobile_det_onnx (Hugging Face, `e6f4fa85f0`) | Apache-2.0 |
| `lesen.onnx` | PaddlePaddle/latin_PP-OCRv5_mobile_rec_onnx (`89d3a50e2c`) | Apache-2.0 |
| `lesen-kyrillisch.onnx` | cyrillic_PP-OCRv5_mobile_rec_onnx (`2cef881454`) | Apache-2.0 |
| `lesen-ostasiatisch.onnx` | PP-OCRv5_mobile_rec_onnx (`ed152b8b49`) | Apache-2.0 |
| `lesen-koreanisch.onnx` | korean_PP-OCRv5_mobile_rec_onnx (`5c6f574b8e`) | Apache-2.0 |
| `lesen-griechisch.onnx` | el_PP-OCRv5_mobile_rec_onnx (`8152b89d2e`) | Apache-2.0 |
| `lesen-arabisch.onnx` | arabic_PP-OCRv5_mobile_rec_onnx (`14aaedcd75`) | Apache-2.0 |
| `lesen-thai.onnx` | th_PP-OCRv5_mobile_rec_onnx (`1d4adbbafb`) | Apache-2.0 |
| `lesen-indisch.onnx` | devanagari_PP-OCRv5_mobile_rec_onnx (`251aec19e3`) | Apache-2.0 |

`zeichen*.json` ist jeweils `character_dict` aus der `inference.yml` daneben.
`ort.js` heisst nicht `.mjs`, weil nicht jeder Server dafuer den richtigen
Dateityp schickt und der Browser das Modul dann ablehnt.

Welche Schrift im Bild ist, merkt `../glappa-text.js` selbst: das lateinische
Netz laesst fremde Schrift fast leer, dann werden die anderen durchprobiert.

## `uebersetzer-1/` uebersetzen (`../glappa-ueb-worker.js`)

| Datei | Original | Lizenz |
|---|---|---|
| `bergamot.js`, `bergamot.wasm` | bergamot-translator v0.6.0 aus Firefox (mozilla/translations) | MPL-2.0 |
| `sprache.js` | Nito-ELD 2.1.1 (`small`), Sprache erkennen, mit esbuild gebuendelt | Apache-2.0 |
| `modelle.json` | Auszug aus Mozillas Modell-Liste (`db/models.json`), Stand 2026-12-27 | |

Die Sprachmodelle selbst (je Richtung 14 bis 38 MB) liegen nicht hier. Der
Apache reicht sie unter `/glappa-ueb/` von Mozilla durch, siehe
`../../apache/search.glappa.de.conf`. `modelle.json` nennt je Richtung Ordner,
Dateien, Groesse und die SHA-256-Summe des ausgepackten Modells, der Worker
prueft sie. Raeumt Mozilla alte Modelle weg, muss die Liste neu erzeugt werden:
je Richtung der `Release`-Eintrag mit `base-memory`, sonst `tiny`.

Jede Richtung geht von oder nach Englisch, Spanisch -> Deutsch laeuft also ueber
zwei Modelle.
