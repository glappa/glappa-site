/* server.js - die Server-VM: ein Ubuntu auf dem Glappa-Server, hinter einem Passwort. In der Uebersicht ist sie ein
 * Rechner wie jeder andere (vm.js), mit demselben dwm, denselben Fenstern und demselben Weg fuer Dateien wie Glappa-Linux
 * (64-Bit). Hier steht nur, wie man sie erreicht.
 *
 * Es gibt sie erst, wenn man auf der Secret Page ihr Passwort eingegeben hat (localStorage.glappaServer). Das Passwort
 * selbst hebt der Browser nie auf: Der Server gibt einen Ausweis als Cookie, den keine Seite lesen kann, 90 Tage lang
 * und bei jedem Besuch neu. Gegenstuecke: _docker/shellgate (an, aus, Hardware) und _docker/displaygate (der Rest),
 * das Protokoll steht dort im Kopf von server.py. Lokal reicht tools/terminal-lokal.py dieselben Wege durch wie der Apache. */
import { leitung, schirm } from "./turbo.js";
import { t } from "./sprache.js";

const WEG = "/api/shell/", WS = location.origin.replace(/^http/, "ws") + WEG;
export const frei = () => localStorage.getItem("glappaServer") === "1" && /^(localhost|127\.0\.0\.1|home\.glappa\.de)$/.test(location.hostname);

/* Zuletzt gehoert: { an, netz, tor, mem, cpus, maxmem, maxcpus } */
export let jetzt = null;
const merk = d => { if ("mem" in d) { const { type, ...rest } = d; jetzt = rest; } return d; };
const schlecht = text => new Error(t(text)), zu = () => Object.assign(schlecht("Melde dich an der Server-VM an."), { anmelden: true });

/* Eine Frage, eine Antwort, dann wieder auflegen */
function frage(was) {
	return new Promise((ok, no) => {
		const ws = new WebSocket(WS + "ws");
		ws.onopen = () => ws.send(JSON.stringify(was));
		ws.onmessage = e => { const d = merk(JSON.parse(e.data)); d.type === "fehler" ? no(schlecht(d.msg)) : ok(d); ws.close(); };
		ws.onclose = e => no(e.code === 4401 ? zu() : schlecht("Der Glappa-Server antwortet nicht."));
		setTimeout(() => ws.close(), 60000);
	});
}
export const frag = () => frage({ type: "info" }).catch(() => null);
export const aus = () => frage({ type: "aus" });
export const stelle = (mem, cpus) => frage({ type: "stelle", mem, cpus });
export const netz = (id, an) => frage({ type: "netz", an });
/* Ins Internet ueber Tor (Vorgabe) oder direkt ueber den Glappa-Server (shell-egress/weiche.py) */
export const weg = (id, tor) => frage({ type: "weg", tor });
export const neu = () => frage({ type: "neu" });

/* Passwort gegen den Ausweis tauschen. Gibt einen Satz, wenn es nicht ging. */
export async function anmelden(password) {
	const r = await fetch(WEG + "anmelden", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password }) }).catch(() => null);
	const d = await r?.json().catch(() => null);      /* der Proxy antwortet im Fehlerfall mit HTML */
	return d?.ok ? "" : d?.msg || t("Der Glappa-Server antwortet nicht.");
}
/* Gibt es Passkeys, oeffnet das Passwort nichts mehr (schluessel.js) */
export const nur = () => fetch(WEG + "ich").then(r => r.json()).then(d => d.nur, () => false);
export async function abmelden() {
	localStorage.removeItem("glappaServer");
	await fetch(WEG + "abmelden", { method: "POST" }).catch(() => {});
}

/* Einschalten, fertig, wenn sie laeuft. Solange diese Leitung steht, bleibt sie an. Reisst die ab (WLAN, der Server
 * startet neu), kommt sie von selbst wieder. on.weg(): sie ist aus. on.wieder(steht): abgerissen, und wieder da.
 * Gibt { zu() }. */
export function an(on) {
	let ws, offen = true, lief = false, steht = false, pause = 1000;
	const ich = { zu() { offen = false; ws.close(); } };
	return new Promise((ok, no) => (function los() {
		ws = new WebSocket(WS + "ws");
		ws.onopen = () => ws.send('{"type":"an"}');
		ws.onmessage = e => {
			const d = merk(JSON.parse(e.data));
			if (d.type === "bereit") { pause = 1000; steht = true; if (lief) on.wieder(true); else { lief = true; fetch(WEG + "ich").catch(() => {}); ok(ich); } }
			else if (d.type === "aus") { ich.zu(); on.weg(); }
			else if (d.type === "fehler") { ich.zu(); lief ? on.weg(d.msg) : no(schlecht(d.msg)); }
		};
		ws.onclose = e => {
			if (!offen) return;
			if (e.code === 4401 || !lief) { offen = false; return lief ? on.weg(t("Melde dich neu an.")) : no(e.code === 4401 ? zu() : schlecht("Der Glappa-Server antwortet nicht.")); }
			if (steht) on.wieder(steht = false);
			setTimeout(() => offen && los(), pause);
			pause = Math.min(15000, pause * 1.6);
		};
	})());
}

export const bild = (box, id, on) => schirm(box, WS + "vnc?chan=vnc", on);
export const draht = (id, zeile) => leitung(WS + "vnc?chan=draht", zeile, 2500);
/* Eine Datei nach ~/Downloads. Der Name steht nicht in der Adresse, sonst staende er im Protokoll des Servers. */
export function gib(id, file, nr, von, sag) {
	return new Promise(ok => {
		const x = new XMLHttpRequest();
		x.open("POST", WEG + "datei");
		x.setRequestHeader("X-Name", encodeURIComponent(file.name));
		x.upload.onprogress = e => e.lengthComputable && sag(Math.round(e.loaded / e.total * 100));
		x.onload = () => { try { ok(JSON.parse(x.responseText)); } catch { ok({ fehler: t("Der Glappa-Server hat die Datei nicht genommen.") }); } };
		x.onerror = () => ok({ fehler: t("Die Datei kam nicht an.") });
		x.send(new Blob([file], { type: "application/octet-stream" }));
	});
}
export const nimm = (id, nr) => fetch(WEG + "datei?nr=" + nr).then(r => r.ok ? r.blob() : Promise.reject(new Error("weg")));

/* Ihr Ton (ton.js). Reisst die Leitung ab, kommt sie mit dem Bildschirm wieder. */
export function ton() {
	let ws = null;
	const aus = () => { const w = ws; ws = null; w?.close(); };
	return { aus, an(rein) {
		aus();
		ws = new WebSocket(WS + "vnc?chan=audio");
		ws.binaryType = "arraybuffer";
		ws.onmessage = e => rein(new Uint8Array(e.data));
	} };
}
