/* ton-leitung.js - eigene Leitung fuer den Ton einer VM (Worker, gestartet von turbo.js).
 *
 * Auf der Leitung des Bildschirms muss der Ton hinter jedem Bild warten. In Spielen sind das viele MB, er kam dann stossweise,
 * mit Pausen bis 80 ms, und es knackte. Hier kommt nur Ton: QEMU schickt Bilder erst, wenn man sie anfordert. Und weil das hier
 * ein eigener Faden ist, der die Stuecke geradewegs an den Spieler gibt (ton-worklet.js), stoert auch die Seite nicht, wenn sie
 * gerade malt.
 *
 * Herein: { url, weg }. weg fuehrt zum Spieler. Heraus: "da" (der Ton ist bestellt), "ton" (hoechstens fuenfmal je Sekunde: es kommt
 * etwas), "ende" (geht hier nicht oder ist abgerissen, turbo.js nimmt dann die Leitung des Bildschirms). Aus: terminate(). */
onmessage = ({ data: { url, weg } }) => {
	const ws = new WebSocket(url);
	let puffer = new Uint8Array(1 << 16), von = 0, bis = 0, schritt = version, zuletzt = 0, rest = null, aus = false;
	const ende = () => { if (aus) return; aus = true; postMessage("ende"); ws.close(); };
	const hat = n => bis - von >= n;
	const u16 = i => puffer[von + i] << 8 | puffer[von + i + 1], u32 = i => u16(i) * 65536 + u16(i + 2);
	const sag = (...b) => ws.send(new Uint8Array(b));
	ws.binaryType = "arraybuffer";
	ws.onclose = ws.onerror = ende;
	ws.onmessage = ({ data }) => {
		const neu = new Uint8Array(data);
		if (bis + neu.length > puffer.length) {
			const alt = puffer.subarray(von, bis);
			if (alt.length + neu.length > puffer.length) { puffer = new Uint8Array(2 * (alt.length + neu.length)); puffer.set(alt); } else puffer.copyWithin(0, von, bis);
			bis -= von; von = 0;
		}
		puffer.set(neu, bis);
		bis += neu.length;
		while (!aus && schritt());
	};
	/* Jeder Schritt sagt, ob er fertig wurde. false: es fehlen noch Bytes */
	function version() {
		if (!hat(12)) return false;
		if (String.fromCharCode(...puffer.subarray(von, von + 4)) !== "RFB ") return ende(), false;
		von += 12; sag(...new TextEncoder().encode("RFB 003.008\n")); schritt = arten;
		return true;
	}
	function arten() {
		if (!hat(1) || !hat(1 + puffer[von])) return false;
		if (!puffer.subarray(von + 1, von + 1 + puffer[von]).includes(1)) return ende(), false;      /* nur ohne Kennwort */
		von += 1 + puffer[von]; sag(1); schritt = darf;
		return true;
	}
	function darf() {
		if (!hat(4)) return false;
		if (u32(0)) return ende(), false;
		von += 4; sag(1); schritt = start;        /* 1: die anderen bleiben verbunden */
		return true;
	}
	function start() {
		if (!hat(24) || !hat(24 + u32(20))) return false;
		von += 24 + u32(20); schritt = nachricht;
		sag(2, 0, 0, 1, 0xFF, 0xFF, 0xFE, 0xFD);  /* nur die Erweiterung "QEMU Audio", -259 */
		return true;
	}
	function nachricht() {
		if (!hat(1)) return false;
		const art = puffer[von];
		if (art === 255) {
			if (!hat(4)) return false;
			if (u16(2) !== 2) { von += 4; return true; }     /* faengt an, hoert auf */
			if (!hat(8) || !hat(8 + u32(4))) return false;
			const n = u32(4);
			klang(puffer.slice(von + 8, von + 8 + n));
			von += 8 + n;
			return true;
		}
		if (art === 0) {                          /* die einzige Antwort ohne Bild: diese VM hat eine Soundkarte */
			if (!hat(4)) return false;
			const n = u16(2);
			if (!hat(4 + 12 * n)) return false;
			for (let i = 0; i < n; i++) if (u32(4 + 12 * i + 8) !== 0xFFFFFEFD) return ende(), false;
			von += 4 + 12 * n;
			sag(255, 1, 0, 2, 3, 2, 0, 0, 0xBB, 0x80, 255, 1, 0, 0);      /* s16, 2 Kanaele, 48000 Hz, an */
			postMessage("da");
			return true;
		}
		if (art === 1) { if (!hat(6) || !hat(6 + 6 * u16(4))) return false; von += 6 + 6 * u16(4); return true; }
		if (art === 2) { von++; return true; }
		if (art === 3) { if (!hat(8)) return false; const n = Math.abs(u32(4) | 0); if (!hat(8 + n)) return false; von += 8 + n; return true; }
		return ende(), false;
	}
	function klang(b) {
		if (rest) { const z = new Uint8Array(rest.length + b.length); z.set(rest); z.set(b, rest.length); b = z; }
		const n = b.length & ~3;
		rest = n < b.length ? b.slice(n) : null;
		if (!n) return;
		const f = Float32Array.from(new Int16Array(b.buffer, 0, n / 2), v => v / 32768);
		weg.postMessage(f, [f.buffer]);
		const t = performance.now();
		if (t - zuletzt > 200) { zuletzt = t; postMessage("ton"); }
	}
};
