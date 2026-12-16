/* dateien.js - macht aus einer Datei etwas, das die KI versteht.
 *
 * Gelesen wird nur, was der Besucher selbst auswaehlt oder hineinzieht, und es bleibt
 * im Browser. Heraus kommt { name, teile, ton }: teile sind Stuecke einer Nachricht
 * (Text, Bild), ton sind WAV-Stuecke, die erst noch jemand anhoeren muss (hoere()).
 */
import { zerlege, grafikkarte } from "./ki.js";
import { t } from "./sprache.js";

const KANTE = 1024;                           /* laengste Seite eines Bildes */
const TEXT = 24000;                           /* Zeichen, mehr passt nicht ins Gespraech */
const MINUTEN = 10;                           /* so viel Ton wird angehoert */
const SEITEN = 30;                            /* so viele PDF-Seiten werden gelesen */

const text = s => ({ type: "text", text: s });
const kurz = s => s.length <= TEXT ? s : s.slice(0, TEXT * 0.7) + "\n" + t("[… Mitte ausgelassen, die Datei ist zu lang …]") + "\n" + s.slice(-TEXT * 0.3);

async function bild(quelle) {
	const b = await createImageBitmap(quelle), s = Math.min(1, KANTE / Math.max(b.width, b.height));
	const c = new OffscreenCanvas(Math.max(32, b.width * s), Math.max(32, b.height * s)), g = c.getContext("2d");
	g.fillStyle = "#fff";
	g.fillRect(0, 0, c.width, c.height);
	g.drawImage(b, 0, 0, c.width, c.height);
	return { type: "image", data: await (await c.convertToBlob({ type: "image/jpeg", quality: 0.9 })).arrayBuffer() };
}

/* ── Ton: 16 kHz, eine Spur, in Stuecken von hoechstens 30 Sekunden ── */
const HZ = 16000;
async function ton(file) {
	const a = await new OfflineAudioContext(1, 1, HZ).decodeAudioData(await file.arrayBuffer()).catch(() => null);
	if (!a) return null;
	const x = new Float32Array(Math.min(a.length, MINUTEN * 60 * HZ));
	for (let k = 0; k < a.numberOfChannels; k++) a.getChannelData(k).subarray(0, x.length).forEach((v, i) => x[i] += v / a.numberOfChannels);
	if (!x.some(v => Math.abs(v) > 0.01)) return null;   /* Stille */
	const out = [];
	for (let p = 0; p < x.length;) {
		let end = p + 30 * HZ;
		if (end < x.length) {                 /* nicht mitten im Wort schneiden: leiseste Stelle suchen */
			let best = Infinity;
			for (let q = p + 20 * HZ, n = HZ / 10; q < p + 30 * HZ; q += n) {
				const laut = x.subarray(q, q + n).reduce((s, v) => s + v * v, 0);
				if (laut < best) [best, end] = [laut, q + n / 2];
			}
		}
		out.push(wav(x.subarray(p, end)));
		p = end;
	}
	return out;
}
function wav(x) {
	const d = new DataView(new ArrayBuffer(44 + x.length * 2)), s = (at, t) => [...t].forEach((c, i) => d.setUint8(at + i, c.charCodeAt(0)));
	s(0, "RIFF"); d.setUint32(4, 36 + x.length * 2, true); s(8, "WAVEfmt "); d.setUint32(16, 16, true);
	d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, HZ, true); d.setUint32(28, HZ * 2, true);
	d.setUint16(32, 2, true); d.setUint16(34, 16, true); s(36, "data"); d.setUint32(40, x.length * 2, true);
	x.forEach((v, i) => d.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true));
	return d.buffer;
}

async function pdf(file) {
	const lib = await import("./pdfjs/pdf.js");
	lib.GlobalWorkerOptions.workerSrc = new URL("pdfjs/pdf.worker.js", import.meta.url).href;
	const d = await lib.getDocument({ data: await file.arrayBuffer(), isEvalSupported: false }).promise;
	let s = "";
	for (let n = 1; n <= Math.min(d.numPages, SEITEN); n++) {
		const c = await (await d.getPage(n)).getTextContent();
		s += `\n[${t("Seite")} ${n}]\n` + c.items.map(i => i.str + (i.hasEOL ? "\n" : "")).join("");
	}
	if (s.replace(/\[\S+ \d+\]|\s/g, "").length > 40) return [text(t`PDF „${file.name}“, ${d.numPages} Seiten:` + "\n" + kurz(s))];
	/* Kein Text drin, also gescannt: die ersten Seiten ansehen */
	const out = [text(t`PDF „${file.name}“, ${d.numPages} Seiten, gescannt. Die ersten Seiten als Bild:`)];
	for (let n = 1; n <= Math.min(d.numPages, 3); n++) {
		const s = await d.getPage(n), v = s.getViewport({ scale: KANTE / Math.max(...s.getViewport({ scale: 1 }).viewBox) });
		const c = document.createElement("canvas");
		[c.width, c.height] = [v.width, v.height];
		await s.render({ canvas: c, canvasContext: c.getContext("2d"), viewport: v }).promise;
		out.push(await bild(c));
	}
	return out;
}

const art = f => f.type.split("/")[0] === "image" && !/svg/.test(f.type) ? "bild"
	: /^video\//.test(f.type) || /\.(mp4|webm|mkv|mov|avi|m4v|ogv)$/i.test(f.name) ? "video"
	: /^audio\//.test(f.type) || /\.(mp3|wav|ogg|opus|flac|m4a|aac)$/i.test(f.name) ? "ton"
	: f.type === "application/pdf" ? "pdf" : "text";

export async function lies(file) {
	const name = file.name || t("Bild"), was = art(file), zu = s => { throw new Error(t(s, name)); };
	if (file.size > 500e6) zu("„{0}“ ist zu groß, bis 500 MB gehen.");
	if (was === "bild") return { name, teile: [text(t`Bild „${name}“:`), await bild(file).catch(() => zu("„{0}“ kann dein Browser nicht als Bild öffnen."))] };
	if (was === "pdf") return { name, teile: await pdf(file).catch(() => zu("„{0}“ lässt sich nicht lesen, vielleicht hat das PDF ein Passwort.")) };
	if (was === "ton") return { name, teile: [text(t`Tonaufnahme „${name}“.`)], ton: await ton(file) || zu("„{0}“ enthält keinen Ton, den dein Browser abspielen kann.") };
	if (was === "video") {
		const maxFrames = await grafikkarte() ? 16 : 6;   /* ohne Grafikkarte dauert jedes Bild lange */
		const bilder = await zerlege(file, { fps: 0.5, maxFrames, maxEdge: 768 }).catch(() => zu("„{0}“ kann dein Browser nicht abspielen. MP4 und WebM gehen am besten."));
		return { name, ton: await ton(file), teile: [text(t`Video „${name}“, hier Einzelbilder daraus mit ihrer Zeit:`),
			...bilder.flatMap(b => [text(`${Math.floor(b.time / 60)}:${String(Math.floor(b.time % 60)).padStart(2, "0")}`), { type: "image", data: b.data }])] };
	}
	const b = new Uint8Array(await file.slice(0, 2e6).arrayBuffer());
	if (b.subarray(0, 8000).includes(0)) zu("„{0}“ ist keine Textdatei. Lesen kann ich Text und Code, PDF, Bilder, Videos und Ton.");
	return { name, teile: [text(t`Datei „${name}“:` + "\n" + kurz(new TextDecoder().decode(b)))] };
}
