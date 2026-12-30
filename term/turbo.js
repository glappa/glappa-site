/* turbo.js - schnelle VMs: sie rechnen nicht im Browser, sondern in echtem QEMU auf dem PC des
 * Besuchers, mit KVM, WHPX oder HVF, echten Kernen und viel Arbeitsspeicher. Das erledigt
 * tools/vmturbo.py, ein Teil von tools/vmnetz.py (beim lokalen Testen steckt es in terminal-lokal.py).
 * Hier: fragen, was der PC kann, Betriebssystem holen, starten, stoppen, Bildschirm per noVNC. */
import { t as T } from "./sprache.js";   /* T: hier heissen lokale Werte t */
const local = /^(localhost|127\.0\.0\.1)$/.test(location.hostname);
/* Wo das Hilfsprogramm lauscht. Von selbst auf diesem PC. Eine andere Adresse (nur http://localhost:PORT, mehr darf eine Seite
 * aus dem Internet nicht) ist ein SSH-Tunnel zu einem anderen Rechner, etwa einer Linux-Maschine fuer VMs mit Grafikkarte:
 *   ssh -N -L 8097:localhost:8087 benutzer@rechner        dann hier http://localhost:8097 */
const anders = /^http:\/\/(localhost|127\.0\.0\.1):\d{2,5}$/.test(localStorage.getItem("glappaHelfer") || "") ? localStorage.getItem("glappaHelfer") : "";
export const helfer = () => anders || (local ? location.origin : "http://localhost:8087");
export const fern = () => !!anders && !/:8087$/.test(anders);
export function setzehelfer(url) {
	url = (url || "").trim().replace(/\/+$/, "");
	if (url && !/^http:\/\/(localhost|127\.0\.0\.1):\d{2,5}$/.test(url)) return false;
	if (url) localStorage.setItem("glappaHelfer", url); else localStorage.removeItem("glappaHelfer");
	location.reload();
	return true;
}
const base = helfer() + "/netz/turbo/";
/* Auf der echten Seite nur, wenn der Besucher das Hilfsprogramm eingeschaltet hat (wie beim Netz, netz.js) */
const wanted = () => (localStorage.getItem("glappaNetz") ?? (local ? "1" : "0")) === "1";

/* Chrome fragt den Besucher seit Ende 2025, ob eine Seite aus dem Internet mit Programmen auf seinem PC reden darf:
 * "granted", "prompt" (er wird gleich gefragt) oder "denied". Andere Browser fragen nicht. */
export async function erlaubt() {
	if (!local) for (const name of ["loopback-network", "local-network-access"]) try { return (await navigator.permissions.query({ name })).state; } catch { /* kennt er nicht */ }
	return "granted";
}
/* Was der PC kann, null ohne Hilfsprogramm. jetzt: die letzte Antwort, fuer schnelle Blicke. Fragt der Browser gerade
 * erst um Erlaubnis, gilt eine Anfrage fuer alle und hat Zeit: sonst ginge die Frage nach 4 Sekunden von selbst wieder weg. */
export let jetzt = null;
let frage = null;
export async function frag(neu = false) {
	if (!wanted()) return jetzt = null;
	if (frage) return frage;
	const erst = await erlaubt() === "prompt", f = los(neu, erst ? 120000 : neu ? 40000 : 4000);
	if (!erst) return f;
	frage ||= f;
	return f.finally(() => frage = null);
}
async function los(neu, zeit) {
	jetzt = await fetch(base + "info" + (neu ? "?neu=1" : ""), { signal: AbortSignal.timeout(zeit), cache: "no-store" })
		.then(r => r.ok ? r.json() : null).catch(() => null);
	if (jetzt && !jetzt.qemu) jetzt.fehlt = true;
	if (jetzt && !jetzt.fehlt) localStorage.setItem("glappaTurbo", JSON.stringify({ befehl: jetzt.befehl || "" }));
	if (jetzt && "link" in jetzt && !fern()) localStorage.setItem("glappaHilfeLink", jetzt.link ? "1" : "0");
	return jetzt;
}
/* Das Hilfsprogramm starten lassen: ueber den Link glappa-hilfe://, den "vmnetz.py --einrichten" anmeldet. Der Browser fragt beim
 * ersten Mal, ob er "Glappa Hilfsprogramm" oeffnen darf. Nur nach einem Klick (sonst laesst der Browser es nicht zu), nur auf
 * diesem PC und hoechstens alle 20 Sekunden. */
export const eingerichtet = () => localStorage.getItem("glappaHilfeLink") === "1";
let geweckt = 0;
export function wecken(immer) {
	if (fern() || !immer && (!eingerichtet() || Date.now() - geweckt < 20000)) return false;
	geweckt = Date.now();
	const a = Object.assign(document.createElement("a"), { href: "glappa-hilfe://start" });
	document.body.append(a);
	a.click();
	a.remove();
	return true;
}
/* Beenden (die VMs laufen weiter): fuer ein veraltetes Hilfsprogramm, danach startet wecken() das neue */
export const beenden = () => schick("beenden", {});
/* War es auf diesem PC schon einmal bereit (mit QEMU)? Dann { befehl }, wie man es startet, sonst null */
export const war = () => JSON.parse(localStorage.getItem("glappaTurbo") || "null");
export const schick = (was, daten) => fetch(base + was, { method: "POST", body: JSON.stringify(daten), headers: { "Content-Type": "text/plain" } })
	.then(r => r.json()).catch(() => ({ fehler: T("Das Hilfsprogramm antwortet nicht.") }));

/* Geht auch noch, waehrend die Seite schon verschwindet */
export const beende = id => navigator.sendBeacon(base + "stopp", JSON.stringify({ id, hart: true }));

/* Vorschlag fuer eine neue VM: die Haelfte der Kerne, ein Viertel des Speichers, in vernuenftigen Grenzen */
export const kerne = i => Math.max(2, Math.min(16, Math.floor(i.kerne / 2)));
export const speicher = i => Math.max(2048, Math.min(8192, Math.floor(i.ram / 4 / 1024) * 1024));
/* Was sich einstellen laesst */
export const RAM = i => [1024, 2048, 3072, 4096, 6144, 8192, 12288, 16384, 24576, 32768, 49152, 65536].filter(v => v <= i.ram - 1024);
export const BESCHLEUNIGT = { kvm: "KVM", get whpx() { return T("Windows-Hypervisor (WHPX)"); }, hvf: "Hypervisor.framework (HVF)", get tcg() { return T("ohne, nur nachgemacht (langsam)"); } };

/* Das Betriebssystem auf den PC holen, falls es dort noch fehlt. art: mint, ubuntu, debian, windows-eval ...
 * sag(text, anteil) bekommt den Fortschritt: Prozent, GB, Tempo und Restzeit, anteil von 0 bis 1 (null: noch unbekannt).
 * Gibt den Dateinamen. Kennt das Hilfsprogramm art nicht (zu alt), kommt ein Fehler statt ewigen Wartens. */
export async function hole(art, sag, gone) {
	const r = await schick("laden", { art });
	const alt = T("Das kann dein Hilfsprogramm noch nicht laden, es ist zu alt. Es aktualisiert sich von selbst, sobald du „Neue VM“ öffnest; dort steht auch, wie es von Hand geht.");
	if (r?.ok === false) throw new Error(alt);
	const seit = Date.now(), proben = [];
	for (;;) {
		const i = await frag();
		const z = i?.laden?.[art];
		if (!i || gone()) return null;
		if (z?.fehler) throw new Error(T("Laden ging nicht: ") + z.fehler);
		if (z?.fertig) return z.fertig;
		if (!z && Date.now() - seit > 12000) throw new Error(alt);
		if (z?.pruefganz) sag(T`Prüft, was beim letzten Mal schon ankam … ${Math.round(z.pruefen / z.pruefganz * 100)} %`, z.pruefen / z.pruefganz);
		else if (z?.ganz) {
			/* Tempo ueber die letzten 15 Sekunden, daraus die Restzeit */
			const jetzt = Date.now();
			proben.push([jetzt, z.teil]);
			while (proben.length > 2 && jetzt - proben[0][0] > 15000) proben.shift();
			const [t0, n0] = proben[0], tempo = jetzt > t0 ? (z.teil - n0) / ((jetzt - t0) / 1000) : 0;
			const rest = tempo > 0 ? (z.ganz - z.teil) / tempo : 0;
			const g = z.ganz >= 1e9, menge = n => g ? (n / 1e9).toFixed(1) : Math.round(n / 1e6), noch = rest > 5400 ? T`noch etwa ${Math.round(rest / 3600)} h` : rest >= 90 ? T`noch etwa ${Math.round(rest / 60)} min` : rest > 0 ? T`noch etwa ${Math.max(5, Math.round(rest / 5) * 5)} s` : T("Restzeit wird gemessen …");
			sag(T`${Math.floor(z.teil / z.ganz * 100)} % · ${menge(z.teil)} von ${menge(z.ganz)} ${g ? "GB" : "MB"}` + (tempo > 0 ? ` · ${(tempo / 1e6).toFixed(1)} MB/s · ` + noch : ""), z.teil / z.ganz);
		} else sag(T("Verbindet mit dem Server …"), null);
		await new Promise(r => setTimeout(r, 1000));
	}
}
/* Eigenes ISO auf den PC kopieren, mit Fortschritt */
export function hochladen(file, sag) {
	return new Promise((ok, bad) => {
		const x = new XMLHttpRequest();
		x.open("POST", base + "iso?name=" + encodeURIComponent(file.name));
		x.upload.onprogress = e => e.lengthComputable && sag(Math.round(e.loaded / e.total * 100) + " %");
		x.onload = () => { try { const r = JSON.parse(x.responseText); r.ok ? ok(r.ok) : bad(new Error(r.fehler)); } catch (e) { bad(e); } };
		x.onerror = () => bad(new Error(T("Das Hilfsprogramm antwortet nicht.")));
		x.send(new Blob([file], { type: "text/plain" }));
	});
}
/* Eine Datei in die VM legen. Glappa-Linux (64-Bit) bekommt sie in ~/Downloads, jedes andere System als CD
 * (nr von: die wievielte, bei der letzten legt das Hilfsprogramm die CD ein). sag: Fortschritt in Prozent */
export function gib(id, file, nr, von, sag) {
	return new Promise(ok => {
		const x = new XMLHttpRequest(), aus = fehler => ok({ fehler });
		x.open("POST", base + "datei?" + new URLSearchParams({ id, name: file.name, nr, von }));
		x.upload.onprogress = e => e.lengthComputable && sag(Math.round(e.loaded / e.total * 100));
		x.onload = () => { try { ok(JSON.parse(x.responseText)); } catch { aus(T("Das Hilfsprogramm kennt das noch nicht, starte es neu.")); } };
		x.onerror = () => aus(T("Die Datei kam nicht an."));
		x.send(new Blob([file], { type: "text/plain" }));
	});
}
/* Die Analyse-VM (vmturbo.py analyse_los): ein Programm hineingeben, es laeuft dort sekunden lang. Den Stand fragen (mit dem
 * Bericht, sobald er da ist), Bildschirmfotos aus dem Lauf als Adresse fuer <img> */
export function probe(id, file, sekunden, sag, einstellungen = {}) {
	return new Promise(ok => {
		const x = new XMLHttpRequest();   /* file null: eine Adresse (einstellungen.link), die der Browser in Windows oeffnet */
		x.open("POST", base + "probe?" + new URLSearchParams({ id, name: file?.name || "", sekunden, ...einstellungen }));
		x.upload.onprogress = e => e.lengthComputable && sag?.(Math.round(e.loaded / e.total * 100));
		x.onload = () => { try { ok(JSON.parse(x.responseText)); } catch { ok({ fehler: T("Das Hilfsprogramm kennt das noch nicht, hol dir die neue Fassung.") }); } };
		x.onerror = () => ok({ fehler: T("Die Datei kam nicht an.") });
		x.send(file ? new Blob([file], { type: "text/plain" }) : "");
	});
}
/* Zwischenablage der Analyse-VM, ueber ihren Agent (sie hat keinen Gasttreiber dafuer): Text hinein, und was dort zuletzt kopiert
 * wurde, wenn es neuer ist als n ({ n, text }) */
export const ablagerein = (id, text) => schick("ablage", { id, text });
export const kopiert = (id, n) => fetch(base + "ablage?" + new URLSearchParams({ id, n }), { cache: "no-store" }).then(r => r.json()).catch(() => ({ n }));
export const analyseneu = id => schick("analyseneu", { id });
/* Der Mauszeiger der Analyse-VM, sobald er neuer ist als n (das Hilfsprogramm wartet damit bis zu 20 s): { n, form (CSS), klicks } */
export const zeiger = (id, n) => fetch(base + "zeiger?" + new URLSearchParams({ id, n }), { cache: "no-store" }).then(r => r.ok ? r.json() : { fehlt: true }).catch(() => ({ fehlt: true }));
/* Das Fenster der Analyse-VM ist w x h gross: Windows nimmt die groesste Standard-Aufloesung, die hineinpasst (ab 1280 x 720) */
export const bildgroesse = (id, w, h) => schick("bildgroesse", { id, w, h });
/* Der VM eine zweite Maus anstecken, die nur Bewegungen meldet, oder sie wieder abziehen (fangen, unten) */
const spielmaus = (id, an) => fetch(base + "spielmaus", { method: "POST", body: JSON.stringify({ id, an }), headers: { "Content-Type": "text/plain" } }).then(r => r.ok ? r.json() : { fehlt: true }).catch(() => ({ fehlt: true }));
/* keinkontakt: das Hilfsprogramm antwortet gerade nicht (nicht dasselbe wie nichts: dort weiss es nichts von einer Analyse) */
export const analyse = (id, ab = 0) => fetch(base + "analyse?" + new URLSearchParams({ id, ab }), { cache: "no-store" }).then(r => r.json()).catch(() => ({ stand: "keinkontakt" }));
/* Was von frueheren Laeufen geblieben ist (die VM selbst ist jeweils weg): die Liste, ein Bericht, der Mitschnitt (pcap) */
export const analysen = id => fetch(base + "analysen?" + new URLSearchParams({ id }), { cache: "no-store" }).then(r => r.json()).catch(() => ({ fehler: T("Das Hilfsprogramm antwortet nicht.") }));
export const analysedatei = (id, nr, datei) => fetch(base + "analysedatei?" + new URLSearchParams({ id, nr, datei }), { cache: "no-store" }).then(r => r.ok ? r.blob() : null).catch(() => null);
export const berichtweg = daten => schick("berichtweg", daten);
/* Was in ihrem Windows installiert ist: {programme, updates, werkzeuge: [{name, version}]}, leer, solange sie es noch nicht gemeldet hat */
export const analysesoft = id => fetch(base + "analysesoft?" + new URLSearchParams({ id }), { cache: "no-store" }).then(r => r.json()).catch(() => ({}));
/* Eigene Wege ins Netz fuer die Analyse (Proxys, VPNs): {} liest, {was: "dazu", art, name, text}, {was: "weg", id}. Zurueck kommen nur Name und Ziel */
export const wege = daten => schick("wege", daten);
/* Waehrend es laeuft: stopp (gleich auswerten) oder mehr (sekunden laenger), wie "Stop" und "Add time" bei any.run */
export const steuer = (id, was, sekunden) => schick("analysesteuer", { id, was, sekunden });
/* Ruf von Namen und Adressen, wie die Spalte "Rep" bei any.run (vmturbo.py Ruf): {ruf: {name: {r, warum, cc, asn, org, rang}}, stand}.
 * Nachgeschlagen wird im Hilfsprogramm, in Listen, die es ganz heruntergeladen hat: keine Adresse geht dafuer hinaus */
export const ruf = keys => schick("ruf", { keys });
/* Die Listen (Stand, eigene Whitelist und Sperrliste) und Aenderungen daran: {was: "eigen", weiss, schwarz}, {was: "dazu", liste, eintrag}, {was: "neu"} */
export const rufliste = () => fetch(base + "rufliste", { cache: "no-store" }).then(r => r.json()).catch(() => ({ fehler: T("Das Hilfsprogramm antwortet nicht.") }));
export const rufaendern = daten => schick("rufliste", daten);
/* Analyse-VM als Windows 11 Pro: {id, was: "neu", schluessel} vor dem ersten Start, {id, was: "aktivieren", schluessel?} spaeter */
export const analysepro = daten => schick("analysepro", daten);
export const analysebild = (id, nr, n) => fetch(base + "analysebild?" + new URLSearchParams({ id, nr, n })).then(r => r.ok ? r.blob() : null).then(b => b && URL.createObjectURL(b)).catch(() => null);
/* Ihr Netzwerkkabel ziehen und wieder stecken */
export async function netz(id, an) { const r = await schick("netz", { id, an }); if (r.fehler) throw new Error(r.fehler); }
/* Werkzeuge (vmturbo.py werkzeug): frieren, tauen, reset, cad, bilder, aufnehmen, zurueck, loeschen (name), klonen,
 * groesse (gb), ordner. Verschluesselt und aus braucht manches geheim, das Passwort der Platte. */
export const werkzeug = (id, was, mehr = {}) => schick("werkzeug", { id, was, ...mehr });
/* Bildschirmfoto als PNG. QEMU macht es selbst, mit 3D-Beschleunigung (virgl) kann es das aber nicht, da liegt das Bild nur auf
 * der Grafikkarte: dann das, was hier zu sehen ist, das Bild von noVNC und darueber das Video (videoweg). r: ihr noVNC */
export async function foto(id, r) {
	const b = await fetch(base + "foto?" + new URLSearchParams({ id }), { cache: "no-store" }).then(x => x.ok ? x.blob() : null).catch(() => null);
	if (b) return b;
	const unten = r?._canvas, oben = unten?.nextElementSibling;
	if (!unten?.width) throw new Error(T("Die VM gibt gerade kein Bild her."));
	const c = Object.assign(document.createElement("canvas"), { width: unten.width, height: unten.height }), x = c.getContext("2d");
	x.drawImage(unten, 0, 0);
	if (oben?.classList.contains("video") && !oben.hidden) x.drawImage(oben, 0, 0);
	return new Promise((ok, bad) => c.toBlob(p => p ? ok(p) : bad(new Error(T("Das Bild ließ sich nicht speichern."))), "image/png"));
}
/* Text in die VM tippen, Taste fuer Taste, wie mit einer echten Tastatur: geht ueberall, auch ohne gemeinsame Zwischenablage
 * (Installer, Konsole, BIOS, Windows). QEMU bekommt die Tasten als Scancodes (code), also muss klar sein, welche Tastatur
 * das System in der VM hat (kb): Deutsch oder US. Je Zeichen [Taste, Umschalt, AltGr, tot (danach Leertaste)]. Tot sind bei
 * Deutsch nur ^ ´ ` (AltGr++ gibt die Tilde gleich, unter Windows wie unter Linux). */
const US = { "`": ["Backquote"], "~": ["Backquote", 1], "!": ["Digit1", 1], "@": ["Digit2", 1], "#": ["Digit3", 1], "$": ["Digit4", 1], "%": ["Digit5", 1], "^": ["Digit6", 1],
	"&": ["Digit7", 1], "*": ["Digit8", 1], "(": ["Digit9", 1], ")": ["Digit0", 1], "-": ["Minus"], "_": ["Minus", 1], "=": ["Equal"], "+": ["Equal", 1], "[": ["BracketLeft"],
	"{": ["BracketLeft", 1], "]": ["BracketRight"], "}": ["BracketRight", 1], "\\": ["Backslash"], "|": ["Backslash", 1], ";": ["Semicolon"], ":": ["Semicolon", 1], "'": ["Quote"],
	'"': ["Quote", 1], ",": ["Comma"], "<": ["Comma", 1], ".": ["Period"], ">": ["Period", 1], "/": ["Slash"], "?": ["Slash", 1] };
const DE = { "^": ["Backquote", 0, 0, 1], "°": ["Backquote", 1], "!": ["Digit1", 1], '"': ["Digit2", 1], "²": ["Digit2", 0, 1], "§": ["Digit3", 1], "³": ["Digit3", 0, 1],
	"$": ["Digit4", 1], "%": ["Digit5", 1], "&": ["Digit6", 1], "/": ["Digit7", 1], "{": ["Digit7", 0, 1], "(": ["Digit8", 1], "[": ["Digit8", 0, 1], ")": ["Digit9", 1],
	"]": ["Digit9", 0, 1], "=": ["Digit0", 1], "}": ["Digit0", 0, 1], "ß": ["Minus"], "?": ["Minus", 1], "\\": ["Minus", 0, 1], "´": ["Equal", 0, 0, 1], "`": ["Equal", 1, 0, 1],
	"@": ["KeyQ", 0, 1], "€": ["KeyE", 0, 1], "µ": ["KeyM", 0, 1], "ü": ["BracketLeft"], "Ü": ["BracketLeft", 1], "+": ["BracketRight"], "*": ["BracketRight", 1], "~": ["BracketRight", 0, 1],
	"ö": ["Semicolon"], "Ö": ["Semicolon", 1], "ä": ["Quote"], "Ä": ["Quote", 1], "#": ["Backslash"], "'": ["Backslash", 1], ",": ["Comma"], ";": ["Comma", 1], ".": ["Period"],
	":": ["Period", 1], "-": ["Slash"], "_": ["Slash", 1], "<": ["IntlBackslash"], ">": ["IntlBackslash", 1], "|": ["IntlBackslash", 0, 1] };
const keysym = z => ({ "\n": 0xFF0D, "\t": 0xFF09, "€": 0x20AC })[z] ?? (z.codePointAt(0) < 0x100 ? z.codePointAt(0) : 0x1000000 + z.codePointAt(0));
/* Welche Taste fuer welches Zeichen, null: gibt es auf dieser Tastatur nicht */
export function taste(z, kb) {
	const de = kb === "de", k = (de ? DE : US)[z];
	if (k) return k;
	const l = z.toLowerCase();
	if (/^[a-z]$/.test(l)) return ["Key" + (de && l === "y" ? "Z" : de && l === "z" ? "Y" : l.toUpperCase()), +(z !== l)];
	if (/^[0-9]$/.test(z)) return ["Digit" + z];
	return { " ": ["Space"], "\n": ["Enter"], "\t": ["Tab"] }[z] || null;
}
/* win: In der VM laeuft Windows. Was es auf ihrer Tastatur nicht gibt (Umlaute auf US, „ “ – …), kommt dann ueber Alt und die Nummer
 * des Zeichens in Windows-1252 auf dem Ziffernblock, das kann jedes Windows. halt() bricht zwischen zwei Zeichen ab. */
/* Nach jedem Zeichen: warten, bis QEMU es hat (quittungen, unten), dann noch einen Augenblick fuer die VM. Die PS/2-Tastatur von QEMU
 * puffert nur 16 Bytes, ein Zeichen mit AltGr sind schon 8, den Rest verwirft sie. Nur mit Pausen (so bis 2026-12) fehlten in einem
 * langen Text Zeichen, sobald die Leitung stockte und viele auf einmal ankamen: bei einem Passwort merkt man das nicht einmal. */
async function angekommen(r, ms = 12) {
	if (r.quittung) await r.quittung(); else ms += 5;
	await warte(ms);
}
const W1252 = "€ ‚ƒ„…†‡ˆ‰Š‹Œ Ž  ‘’“”•–—˜™š›œ žŸ";
function nummer(z) {
	const c = z.codePointAt(0), i = z === " " ? -1 : W1252.indexOf(z);
	return i >= 0 ? 128 + i : c >= 0xA0 && c < 0x100 ? c : 0;
}
/* Eine Zahl mit gehaltenem Strg+Alt+Umschalt, A bis J fuer 0 bis 9: so erfaehrt aufl.exe in Windows XP die Groesse des Fensters (vm.js xpfolge).
 * Keine Ziffern: Strg+Alt+Ziffer nimmt QEMU selbst und zeigt dann seine Konsole statt der VM. Acht Stellen
 * und eine Pruefziffer, damit es auf nichts Halbes hoert */
export const pruefziffern = (b, h) => { const t = String(b).padStart(4, "0") + String(h).padStart(4, "0"); return t + [...t].reduce((s, z, i) => s + z * (i + 1), 0) % 10; };
export async function ziffern(r, text) {
	const halten = [[0xFFE3, "ControlLeft"], [0xFFE9, "AltLeft"], [0xFFE1, "ShiftLeft"]];
	for (const [sym, code] of halten) { r.sendKey(sym, code, true); await angekommen(r); }
	for (const z of text) { const c = "Key" + "ABCDEFGHIJ"[z]; r.sendKey(0x41 + +z, c, true); r.sendKey(0x41 + +z, c, false); await angekommen(r, 20); }
	for (const [sym, code] of halten.reverse()) { r.sendKey(sym, code, false); await angekommen(r); }
}
export async function tippe(r, text, kb = "us", sag = () => {}, { win = false, halt = () => false } = {}) {
	const druck = (sym, code) => { r.sendKey(sym, code, true); r.sendKey(sym, code, false); };
	const zeichen = [...text.replace(/\r\n?/g, "\n")];
	let fehlt = 0;
	/* Klemmt in der VM noch eine Taste (Strg, Alt, AltGr, Umschalt), erst loslassen. Einzeln: alle auf einmal
	 * passten nicht in den Puffer der Tastatur, und gerade das Loslassen von AltGr ginge verloren */
	for (const [sym, code] of [[0xFFE3, "ControlLeft"], [0xFFE4, "ControlRight"], [0xFFE9, "AltLeft"], [0xFE03, "AltRight"], [0xFFE1, "ShiftLeft"], [0xFFE2, "ShiftRight"], [0xFFEB, "MetaLeft"]]) {
		r.sendKey(sym, code, false);
		await angekommen(r);
	}
	for (let n = 0; n < zeichen.length; n++) {
		if (halt()) return fehlt;
		const z = zeichen[n], k = taste(z, kb), nr = !k && win && nummer(z);
		if (nr) {
			r.sendKey(0xFFE9, "AltLeft", true);
			for (const d of "0" + nr) { await angekommen(r); druck(0xFFB0 + +d, "Numpad" + d); }
			await angekommen(r);
			r.sendKey(0xFFE9, "AltLeft", false);
			await angekommen(r);
			continue;
		}
		if (!k) { fehlt++; continue; }
		const [code, umschalt, altgr, tot] = k;
		if (umschalt) r.sendKey(0xFFE1, "ShiftLeft", true);
		if (altgr) r.sendKey(0xFE03, "AltRight", true);
		druck(keysym(z), code);
		if (altgr) r.sendKey(0xFE03, "AltRight", false);
		if (umschalt) r.sendKey(0xFFE1, "ShiftLeft", false);
		if (tot) druck(0x20, "Space");        /* tote Taste (^ ` ´ ~): erst mit der Leertaste kommt das Zeichen selbst */
		await angekommen(r, z === "\n" ? 40 : 12);
		if (n % 20 === 19) sag(Math.round(n / zeichen.length * 100));
	}
	return fehlt;
}
/* Was die VM mit "runterladen" herausgibt */
export const nimm = (id, nr) => fetch(base + "datei?" + new URLSearchParams({ id, nr }), { cache: "no-store" }).then(r => r.ok ? r.blob() : Promise.reject(new Error("weg")));
/* Womit der PC am Netz haengt (vmnetz.py anschluss), null ohne Hilfsprogramm. Fragt der Browser den Besucher erst noch
 * um Erlaubnis, ist das hier kein Grund dafuer. */
export const anschluss = async () => !wanted() || await erlaubt() !== "granted" ? null
	: fetch(base.replace("turbo/", "anschluss"), { signal: AbortSignal.timeout(6000), cache: "no-store" }).then(r => r.ok ? r.json() : null).catch(() => null);
/* Was jede laufende VM den PC gerade kostet: { id: { cpu, ram, kerne, mem } } */
export const last = () => fetch(base + "last", { cache: "no-store" }).then(r => r.ok ? r.json() : {}).catch(() => ({}));
/* Draht zum dwm in der VM: Zeilen hin und her. zeile(befehl, rest) je Zeile, die kommt. leitung: dasselbe an einer
 * beliebigen Adresse, die Server-VM (server.js) haengt auch daran. pause: so lange warten bis zum naechsten Versuch */
export const draht = (id, zeile) => leitung(base.replace(/^http/, "ws") + "draht?id=" + encodeURIComponent(id), zeile);
export function leitung(url, zeile, pause = 1000) {
	let ws, rest = "", offen = true, da = false, frag;
	const sag = t => ws.readyState === 1 && ws.send(t + "\n");
	(function los() {
		ws = new WebSocket(url);
		ws.binaryType = "arraybuffer";
		ws.onopen = () => { da = false; sag("hallo"); clearInterval(frag); frag = setInterval(() => da ? clearInterval(frag) : sag("hallo"), 1500); };   /* sie bootet vielleicht noch */
		ws.onmessage = e => {
			const zs = (rest + Array.from(new Uint8Array(e.data), b => String.fromCharCode(b)).join("")).split("\n");
			rest = zs.pop();
			for (const z of zs) { const i = z.indexOf(" "), c = i < 0 ? z : z.slice(0, i); if (c === "bereit") da = true; zeile(c, i < 0 ? "" : c === "desk" ? z.slice(5) : lesbar(z.slice(i + 1))); }
		};
		ws.onclose = () => { clearInterval(frag); rest = ""; if (offen) setTimeout(() => offen && los(), pause); };
	})();
	return { sag, zu() { offen = false; clearInterval(frag); ws.close(); } };
}
const lesbar = s => new TextDecoder().decode(Uint8Array.from(s, c => c.charCodeAt(0)));   /* Bytes -> UTF-8 */
/* Strg, Alt, AltGr und Umschalt in der VM loslassen. Verlaesst man sie per Taste (Strg+Alt+G, in Mint
 * auch Alt+Ziffer), landet das Loslassen schon auf der Seite, und in der VM wuerden sie klemmen. */
export function loslassen(r) {
	r.mausfrei?.();
	for (const [sym, code] of [[0xFFE3, "ControlLeft"], [0xFFE4, "ControlRight"], [0xFFE9, "AltLeft"], [0xFE03, "AltRight"], [0xFFE1, "ShiftLeft"], [0xFFE2, "ShiftRight"], [0xFFEB, "MetaLeft"]])
		r.sendKey(sym, code, false);
}
/* Gemeinsame Zwischenablage. In der VM braucht sie spice-vdagent: Glappa-Linux (64-Bit) hat es,
 * in Mint, Ubuntu und Debian installiert man es nach.
 * PC -> VM nur bei Strg+V (auch mit Umschalt) und Rechtsklick auf ein Terminal: die VM kann die Zwischenablage
 *   des PCs also nicht belauschen. Den Text holt das gewoehnliche Einfuegen des Browsers in ein verstecktes Feld,
 *   das braucht keine Erlaubnis. Danach bekommt die VM den Text und erst dann ihr Strg+V. In einem Terminal
 *   (on.terminal) bekommt sie Strg+Umschalt+V: dort fuegt erst das ein, Strg+V allein waere ein Steuerzeichen.
 * VM -> PC, sobald in der VM etwas kopiert wird und man gerade in ihr ist.
 * Einbahnstrasse (on.einweg gibt { kb, win }, vm.js einwegan): fuer Systeme ohne spice-vdagent, etwa Windows XP, und wenn aus der VM
 *   nichts herauskommen soll. Strg+V tippt den Text vom PC Taste fuer Taste hinein (tippe), QEMUs Zwischenablage sieht ihn nie, und
 *   was die VM als kopiert meldet, wird verworfen. */
const warte = ms => new Promise(r => setTimeout(r, ms));
/* Der Text fuer QEMU, als zlib-Strom mit ordentlichem Ende (ungepackte Bloecke, Adler-32). noVNC laesst
 * das Ende weg, und QEMU verwirft so etwas seit der Korrektur zu CVE-2023-3255 (bis Version 9). Es reicht
 * den Text auch unveraendert weiter: darum ohne die Null und die \r\n, die noVNC sonst hineinschreibt. */
function zlib(daten) {
	const out = [0x78, 0x01];
	let a = 1, b = 0;
	for (const x of daten) { a = (a + x) % 65521; b = (b + a) % 65521; }
	for (let i = 0; i < daten.length; i += 65535) {
		const t = daten.subarray(i, i + 65535), n = t.length;
		out.push(i + 65535 >= daten.length ? 1 : 0, n & 255, n >> 8, ~n & 255, ~n >> 8 & 255);
		for (const x of t) out.push(x);
	}
	out.push(b >> 8, b & 255, a >> 8, a & 255);
	return out;
}
const rohe = new WeakSet();                /* QEMU laeuft auf demselben PC wie der Browser, siehe schirm() */
const qemus = new WeakSet();              /* nur fuer diese Verbindungen: die Server-VM hat kein QEMU, dort stimmt es so, wie noVNC es macht */
function richte(RFB) {
	const m = RFB.messages, alt = m.extendedClipboardProvide;
	if (alt.qemu) return;
	m.extendedClipboardProvide = (sock, formate, texte) => {
		if (!qemus.has(sock)) return alt(sock, formate, texte);
		const t = new TextEncoder().encode(texte[0]), n = t.length, daten = new Uint8Array(4 + n);
		daten.set([n >>> 24, n >> 16 & 255, n >> 8 & 255, n & 255]);
		daten.set(t, 4);
		m.clientCutText(sock, Uint8Array.from([0x10, 0, 0, 1, ...zlib(daten)]), true);   /* liefern, Text */
	};
	m.extendedClipboardProvide.qemu = true;
	const kann = m.clientEncodings;
	m.clientEncodings = (sock, encs) => kann(sock, qemus.has(sock) ? [...(rohe.has(sock) && filme.get(sock)?.geht ? [0] : []), ...encs, QEMUTON, ZEIGERART, ...(filme.get(sock)?.geht ? [VIDEO] : [])] : encs);
	const naechstes = m.fbUpdateRequest;
	m.fbUpdateRequest = (sock, nur, ...a) => { const f = filme.get(sock); if (nur && f?.voll()) f.gestaut.push(() => naechstes(sock, nur, ...a)); else naechstes(sock, nur, ...a); };
}
/* Video: bewegt sich viel, schickt unser QEMU (_docker/glappa-qemu) das ganze Bild als H.264, statt jedes einzeln und
 * verlustfrei. Das entschluesselt die Grafikkarte (WebCodecs), es kommt auf eine eigene Flaeche genau ueber der von
 * noVNC. Ist das Video zu Ende, steht darunter schon wieder das scharfe Bild, und die Flaeche verschwindet. Der Entschluessler
 * bleibt aber offen: QEMU faengt danach kein neues Video an, es macht mit dem alten weiter (nur sein erstes hat SPS und PPS, erst
 * nach dem Umstellen der Groesse kommen neue). Bis 2026-12 ging er jedes Mal zu, das zweite Video scheiterte dann, und bis zum
 * Neuladen der Seite kam alles nur noch als einzelne Bilder: halb so viele und ungleichmaessig.
 * Entschluesselt und gezeichnet wird in einem eigenen Faden (video.js), die Seite bleibt dabei frei.
 * voll(): er kommt nicht nach, dann bestellen wir das naechste Bild erst, wenn er wieder Luft hat. Ein paar sind immer unterwegs, auch wenn er
 * schnell genug ist: bei 240 Bildern je Sekunde und 15 ms je Bild vier. Es zaehlt darum, wie lange das aelteste schon wartet. Bis 2026-12 war bei
 * dreien Schluss, und von mehreren aufgehobenen Bestellungen blieb nur eine: es kamen 134 statt gut 200 Bilder an.
 * Der Entschluessler laesst manchmal Bilder aus. Darum sagt er, bis zu welchem er ist. Frueher zaehlte jedes ausgelassene ewig als unterwegs, und nach
 * dreien bestellte die Seite nichts mehr: Standbild. Kommt gar nichts mehr heraus, verbindet sie sich neu, beim zweiten Mal ohne Video. */
const VIDEO = 50, filme = new WeakMap();
let h264 = null, stand = -1e9;             /* stand: wann zuletzt eins haengen blieb */
const kannvideo = () => localStorage.glappaVideo === "0" || !HTMLCanvasElement.prototype.transferControlToOffscreen ? Promise.resolve(false) : h264 ??= self.VideoDecoder ? VideoDecoder.isConfigSupported({ codec: "avc1.640034", optimizeForLatency: true }).then(r => r.supported, () => false) : Promise.resolve(false);
function videoweg(r, RFB, geht, nochmal) {
	const f = { geht, bilder: 0, gestaut: [], voll: () => f.geht && offen > 2 && (offen > 8 || performance.now() - seit[0] > 30) };
	filme.set(r._sock, f);
	if (!geht) return;
	const rechteck = r._handleRect, flaeche = Object.assign(document.createElement("canvas"), { className: "video", hidden: true });
	const faden = new Worker(new URL("./video.js", import.meta.url)), ganz = flaeche.transferControlToOffscreen();
	let lauf = 0, offen = 0, fw = 0, fh = 0, zeigen = false, nr = 0, kam = 0;      /* offen: so viele Bilder sind noch nicht gezeichnet, nr: so viele gingen hinein, kam: wann zuletzt eins heraus */
	const seit = [];                                              /* und seit wann jedes davon wartet */
	faden.postMessage({ flaeche: ganz }, [ganz]);
	const weiter = () => { while (f.gestaut.length && !f.voll()) f.gestaut.shift()(); };
	const weg = () => { if (!flaeche.hidden) { flaeche.hidden = true; faden.postMessage({ leer: 1 }); } };
	const aus = () => { weg(); weiter(); };
	/* Klappt es hier doch nicht, ohne Video weiter */
	const kaputt = e => { if (!f.geht) return; console.warn("Video:", e); f.geht = false; seit.length = offen = 0; aus(); r._sendEncodings(); RFB.messages.fbUpdateRequest(r._sock, false, 0, 0, r._fbWidth, r._fbHeight); };
	/* genau ueber das Bild von noVNC (das liegt mittig, wenn die Form nicht passt) */
	const unten = r._canvas;
	f.lege = () => Object.assign(flaeche.style, { left: unten.offsetLeft + "px", top: unten.offsetTop + "px", width: unten.offsetWidth + "px", height: unten.offsetHeight + "px", clipPath: unten.style.clipPath });
	unten.after(flaeche);
	new ResizeObserver(f.lege).observe(unten);
	/* Stellt die VM ihre Groesse um, passt das Video nicht mehr darauf: weg damit, bis eins in der neuen Groesse kommt */
	new MutationObserver(weg).observe(unten, { attributes: true, attributeFilter: ["width", "height"] });
	faden.onerror = kaputt;
	faden.onmessage = ({ data: e }) => {
		if (!f.geht) return;
		if (e.fehler) return kaputt(e.fehler);
		/* Dem naechsten Video fehlt der Anfang, den gibt es nur mit einer neuen Verbindung: gleich, solange niemand hinsieht */
		if (e.verloren) { seit.length = offen = 0; aus(); return nochmal(); }
		kam = performance.now();
		for (const rest = Math.max(0, nr - e.da); offen > rest; offen--) seit.shift();
		f.bilder++;
		if (flaeche.hidden && zeigen && unten.width === fw && unten.height === fh) { flaeche.hidden = false; f.lege(); }
		weiter();
	};
	r._handleRect = function () {
		if (this._FBU.encoding !== VIDEO) return rechteck.call(this);
		const q = this._sock;
		if (q.rQwait("Video", 8)) return false;
		const n = q.rQshift32(), neu = q.rQshift32() & 1;
		if (n && q.rQwait("Video", n, 8)) return false;
		if (n) {
			const b = q.rQshiftBytes(n).slice();      /* eine Kopie: das hier ist nur ein Fenster in den Puffer von noVNC */
			if (!f.geht) return true;
			if (neu) { lauf++; fw = unten.width; fh = unten.height; zeigen = true; }
			offen++;
			nr++;
			seit.push(performance.now());
			faden.postMessage({ b, neu, vw: this._FBU.width, vh: this._FBU.height, fw, fh }, [b.buffer]);
			return true;
		}
		/* Zu Ende: weg damit, sobald alles davor gezeichnet ist und das scharfe Bild darunter wirklich zu sehen ist. Firefox zeigt Neues auf einer
		 * Zeichenflaeche manchmal erst ein Bild spaeter, das Ausblenden aber sofort: dann blitzte nach jedem Scrollen kurz der Stand von vor dem Video auf */
		const diese = ++lauf;
		let noch = 3;
		(function schau() { if (diese === lauf) r._display.pending() || offen || noch-- ? requestAnimationFrame(schau) : (zeigen = false, aus()); })();
		return true;
	};
	/* Ein paar Bilder im Voraus bestellen, sonst wartet QEMU jedes Mal auf den Weg hin und zurueck */
	r.addEventListener("connect", () => { for (let i = 0; i < 3; i++) RFB.messages.fbUpdateRequest(r._sock, true, 0, 0, r._fbWidth, r._fbHeight); });
	let steht = 0;                        /* zweimal nachsehen: stockte nur die Seite, sind die Meldungen beim zweiten Mal da */
	const wache = setInterval(() => {
		const t = performance.now();
		if (!f.geht || document.hidden || !offen || t - seit[0] < 1500 || t - kam < 1500) return steht = 0;
		if (++steht < 2) return;
		steht = 0;
		if (t - stand < 30000) return kaputt("bleibt stehen");
		stand = t;
		seit.length = offen = 0;
		aus();
		nochmal();
	}, 500);
	r.addEventListener("disconnect", () => { lauf++; clearInterval(wache); faden.terminate(); });
	r.video = f;
}
/* Wie oft der Monitor sein Bild zeigt: so oft soll es auch aus der VM kommen. Gemessen, der Browser sagt es nicht. */
export const hertz = () => new Promise(ok => {
	const t = [];
	const zaehl = z => { t.push(z); if (t.length < 24) return requestAnimationFrame(zaehl); const d = t.slice(1).map((x, i) => x - t[i]).sort((a, b) => a - b); ok(Math.round(1000 / d[11])); };
	requestAnimationFrame(zaehl);
	setTimeout(ok, 1500, 60);                 /* im Hintergrund zeichnet er nicht */
});
/* Ton: QEMU schickt ihn auf derselben Leitung wie das Bild, sobald man ihn bestellt (Nachricht 255, RFB-Erweiterung "QEMU
 * Audio"). noVNC kennt sie nicht, also lesen wir sie hier, bevor es sie zu sehen bekommt. r.ton = { an(rein), aus() },
 * sobald feststeht, dass diese VM eine Soundkarte hat, dazu das Ereignis "ton". */
const QEMUTON = -259;
/* Lieber auf einer eigenen Leitung (ton-leitung.js). Geht das nicht, auf der des Bildschirms wie frueher */
function tonweg(r, url) {
	const rechteck = r._handleRect, nachricht = r._normalMsg;
	let rein = null;
	const sag = (...b) => { if (r._sock.readyState === "open") r._sock.send([255, 1, 0, ...b]); };
	r._handleRect = function () {
		if (this._FBU.encoding !== QEMUTON) return rechteck.call(this);
		if (!r.ton) {
			let faden = null;
			const hier = fn => { rein = fn; sag(2, 3, 2, 0, 0, 0xBB, 0x80); sag(0); };      /* s16, 2 Kanaele, 48000 Hz */
			r.ton = { an(fn, spieler, lebt) {
				if (!spieler) return hier(fn);
				const f = faden = new Worker(new URL("./ton-leitung.js", import.meta.url)), { port1, port2 } = new MessageChannel();
				const nicht = () => { if (faden !== f) return; faden = null; f.terminate(); hier(fn); };
				f.onmessage = ({ data }) => data === "ende" ? nicht() : data === "ton" && faden === f && lebt();
				f.onerror = nicht;
				spieler.postMessage({ weg: port1 }, [port1]);
				f.postMessage({ url, weg: port2 }, [port2]);
			}, aus() { faden?.terminate(); faden = null; if (rein) { rein = null; sag(1); } } };
			r.dispatchEvent(new CustomEvent("ton"));
		}
		return true;
	};
	r._normalMsg = function () {
		const q = this._sock;
		if (this._FBU.rects > 0 || q.rQpeek8() !== 255) return nachricht.call(this);
		if (q.rQwait("Ton", 4)) return false;
		q.rQskipBytes(2);
		if (q.rQshift16() !== 2) return true;     /* faengt an, hoert auf */
		if (q.rQwait("Ton", 4, 4)) return false;
		const n = q.rQshift32();
		if (q.rQwait("Ton", n, 8)) return false;
		const b = q.rQshiftBytes(n);
		rein?.(b);
		return true;
	};
}
/* Quittung: QEMU beantwortet den Wunsch nach einer Bildgroesse sofort und der Reihe nach, also erst, wenn die Tasten davor bei ihm
 * sind. Gewuenscht wird die Groesse, die das Bild schon hat, es aendert sich also nichts. Kommt keine Antwort (anderer Server), geht es
 * ohne weiter. */
function quittungen(r, RFB) {
	const rechteck = r._handleRect, offen = [];
	let stumm = 0;
	r._handleRect = function () {
		if (!offen.length || this._FBU.encoding !== -308 || this._FBU.x !== 1) return rechteck.call(this);
		const q = this._sock;
		if (q.rQwait("Quittung", 4)) return false;
		const n = 4 + q.rQpeek8() * 16;
		if (q.rQwait("Quittung", n)) return false;
		q.rQskipBytes(n);
		offen.shift()(true);
		return true;
	};
	r.quittung = async () => {
		if (!r._supportsSetDesktopSize || stumm > 2) return warte(5);
		let fertig;
		const da = await new Promise(ok => {
			offen.push(fertig = ok);
			RFB.messages.setDesktopSize(r._sock, r._fbWidth, r._fbHeight, r._screenID, r._screenFlags);
			setTimeout(ok, 1500, false);
		});
		if (da) stumm = 0; else { stumm++; const i = offen.indexOf(fertig); if (i >= 0) offen.splice(i, 1); }
	};
}
const TIPPMAX = 10000;                    /* mehr dauert zu lange, es gehen 30 bis 40 Zeichen in der Sekunde */
function ablage(box, r, on) {
	const feld = Object.assign(document.createElement("textarea"), { className: "ablage", tabIndex: -1, ariaHidden: "true" });
	box.append(feld);
	const gedrueckt = new Set();          /* welche Tasten der Mensch wirklich haelt */
	let offen = null, lauf = 0, vweg = false;   /* offen: aus der VM, der PC hat es noch nicht */
	/* Was beide schon haben. Steht auf dem PC noch dasselbe, hat die VM das Neuere (vielleicht ein Bild),
	 * dann bekommt sie nur ihr Strg+V. Startet sie neu, wechselt die Bildgroesse, und es gilt nicht mehr. */
	let gleich = null;
	/* Einbahnstrasse. drin: in der VM wurde gerade etwas kopiert, dann fuegt Strg+V das ein und nicht den Text vom PC (Strg+Umschalt+V
	 * nimmt immer den vom PC). tippt: der Text ist unterwegs, solange gehen keine anderen Tasten hinein. */
	let drin = false, tippt = null;
	const einweg = () => on.einweg?.() || null;
	async function eintippen(text, { kb, win }) {
		const n = ++lauf, zahl = [...text.replace(/\r\n?/g, "\n")].length;
		if (zahl > TIPPMAX) return on.getippt?.({ zulang: zahl, max: TIPPMAX });
		/* Erst wenn Strg und V wieder los sind: der Browser wiederholt gehaltene Tasten, aus dem Text wuerden sonst Tastenkuerzel */
		for (let k = 0; gedrueckt.size && k < 400; k++) await warte(25);
		if (n !== lauf || gedrueckt.size) return;
		const ich = tippt = { halt: false };
		drin = false;
		try {
			const fehlt = await tippe(r, text, kb, p => on.getippt?.({ prozent: p }), { win, halt: () => ich.halt || r._rfbConnectionState !== "connected" });
			on.getippt?.(ich.halt ? { abgebrochen: true } : { zahl: zahl - fehlt, fehlt });
		} finally { tippt = null; }
	}
	new MutationObserver(() => gleich = null).observe(box.querySelector("canvas"), { attributes: true, attributeFilter: ["width", "height"] });
	const raus = () => {
		const t = offen;
		if (t !== null) navigator.clipboard?.writeText(t).then(() => { if (offen === t) offen = null; }, () => {});
	};
	r.addEventListener("clipboard", e => {
		if (einweg()) return;                 /* aus dieser VM kommt nichts heraus */
		offen = gleich = e.detail.text.replace(/\r\n?/g, "\n");
		if (box.contains(document.activeElement)) raus();
	});
	/* Text an die VM, dann dort Strg+V. Strg und Umschalt danach nur loslassen, wenn sie auch hier los sind. */
	async function hinein(text, umschalt) {
		const n = ++lauf;
		feld.value = "";
		r.focus();
		const nur = einweg();
		if (nur && text) return eintippen(text, nur);
		text = text.replace(/\r\n?/g, "\n").slice(0, 300000);   /* QEMU nimmt hoechstens 1 MB */
		if (text && text !== gleich) {
			gleich = text;
			if (on.ablage) { const x = await on.ablage(text); if (x?.fehler) on.fehler?.(x.fehler); }   /* die Analyse-VM: ueber ihren Agent */
			else { r.clipboardPasteFrom(text); await warte(150); }   /* bis der Agent in der VM Bescheid weiss */
		}
		if (n !== lauf) return;
		const strg = [0xFFE3, "ControlLeft"], shift = [0xFFE1, "ShiftLeft"], v = [umschalt ? 0x56 : 0x76, "KeyV"];
		r.sendKey(...strg, true);
		if (umschalt) r.sendKey(...shift, true);
		r.sendKey(...v, true);
		r.sendKey(...v, false);
		if (umschalt && !gedrueckt.has("ShiftLeft")) r.sendKey(...shift, false);
		if (!gedrueckt.has("ControlLeft")) r.sendKey(...strg, false);
	}
	const taste = e => { if (e.type === "keydown") gedrueckt.add(e.code); else gedrueckt.delete(e.code); };
	box.addEventListener("keydown", e => {
		if (tippt) { if (e.key === "Escape") tippt.halt = true; e.preventDefault(); return e.stopPropagation(); }
		taste(e);
		if (offen !== null) raus();           /* jetzt, wo eine Taste gedrueckt ist, darf die Seite schreiben */
		if ((e.ctrlKey || e.metaKey) && !e.altKey && ["KeyC", "KeyX", "Insert"].includes(e.code)) drin = !!einweg();
		if (e.code !== "KeyV" || !(e.ctrlKey || e.metaKey) || e.altKey) return;
		if (drin && !e.shiftKey && einweg()) return;
		vweg = true;
		e.stopPropagation();                  /* noVNC soll das V nicht schicken, der Browser fuegt ins Feld ein */
		const umschalt = e.shiftKey || on.terminal?.() > 0;
		if (e.repeat || offen !== null) { e.preventDefault(); if (!e.repeat) hinein("", umschalt); return; }
		const n = ++lauf;
		feld.focus({ preventScroll: true });
		feld.onpaste = p => { p.preventDefault(); p.stopPropagation(); hinein(p.clipboardData.getData("text/plain"), umschalt); };
		setTimeout(() => { if (n === lauf) hinein("", umschalt); }, 200);   /* nichts zum Einfuegen da: dann nur Strg+V */
	}, true);
	box.addEventListener("keyup", e => { taste(e); if (e.code === "KeyV" && vweg) { vweg = false; e.stopPropagation(); } }, true);
	/* Ein Klick waehrend des Tippens bricht es ab: der Rest (vielleicht ein Passwort) landete sonst in einem anderen Feld */
	box.addEventListener("pointerdown", () => { if (tippt) tippt.halt = true; if (offen !== null) raus(); }, true);
	/* Rechtsklick auf ein Terminal fuegt ein, was auf dem PC kopiert ist (wie in PuTTY). Den Text gibt der Browser nur her,
	 * wenn man zustimmt: Firefox zeigt dafuer an der Maus "Einfuegen", Chrome fragt beim ersten Mal. Hat die VM das
	 * Neuere, nimmt sie ihr eigenes. Den Klick selbst bekommt sie dort nicht. on.terminal(e, true) holt das Fenster nach
	 * vorn und sagt, wie lange es dauert, bis die VM das weiss. */
	for (const art of ["mousedown", "mouseup"]) box.addEventListener(art, e => { if (e.button === 2 && on.terminal?.(e) > 0) { e.stopPropagation(); e.preventDefault(); } }, true);
	box.addEventListener("contextmenu", async e => {
		const vorn = on.terminal?.(e, true);
		if (!(vorn > 0)) return;
		e.stopPropagation();
		e.preventDefault();
		let text = "";
		if (offen === null) try { text = await navigator.clipboard.readText(); } catch { return; }   /* abgelehnt: nichts */
		await warte(vorn - 1);
		hinein(text, true);
	}, true);
	/* Auf dem PC weitergemacht: was dort kopiert wird, ist ab jetzt das Neuere */
	const weg = () => { gedrueckt.clear(); offen = null; drin = false; }, hier = () => { if (!box.contains(document.activeElement)) drin = false; };
	addEventListener("blur", weg);
	addEventListener("copy", hier);           /* auf dieser Seite kopiert, ausserhalb der VM */
	/* Die Analyse-VM meldet, was in ihr kopiert wurde, ueber ihren Agent (on.kopiert): nachsehen, solange ihr Bild zu sehen ist */
	let kn = -1, kuhr = 0;
	if (on.kopiert) kuhr = setInterval(async () => {
		if (document.hidden || !box.isConnected || !box.offsetWidth) return;
		const k = await on.kopiert(Math.max(kn, 0));
		if (kn < 0) { kn = k.n || 0; return; }                    /* was vor dem Oeffnen kopiert war, ist nicht neu */
		if (k.text == null || k.n <= kn) return;
		kn = k.n;
		offen = gleich = k.text.replace(/\r\n?/g, "\n");
		if (box.contains(document.activeElement)) raus();
	}, 1500);
	r.addEventListener("disconnect", () => { removeEventListener("blur", weg); removeEventListener("copy", hier); clearInterval(kuhr); });
}
/* Die Analyse-VM, wie bei any.run: ueber dem Bild liegt der eigene Mauszeiger, nicht der von Windows (der ist dort durchsichtig, sonst
 * liefe er dem eigenen hinterher). Welche Form er haette (Hand, Textmarke, Sanduhr ...), meldet der Agent, und die bekommt der eigene.
 * eigen: ein Programm malt seinen Zeiger selbst, der steht dann im Bild und unserer geht solange weg. Solange der Agent nichts meldet
 * (Windows richtet sich ein), bleibt es bei dem von Windows. Wo man drueckt, waechst ein Kreis und vergeht; klickt sich die Analyse
 * von selbst durch, kommt dort einer in der anderen Farbe.
 * Windows XP genauso (on.xp, tools/aufl/aufl.c), nur ohne Kreise und mit dem Zeiger, wie er dort aussieht (z.bild): so gross, wie das Bild
 * gerade gezeigt wird. weg: dort ausgeblendet. fort: es meldet nichts mehr, dann gilt wieder der im Bild */
function zeigerbild([hx, hy, und, oder], form, f) {   /* ohne oder: ein farbiger, und ist dann RRGGBBAA je Punkt */
	const dpr = window.devicePixelRatio || 1, g = Math.min(4, Math.max(0.5, f * dpr)), klein = document.createElement("canvas"), gross = document.createElement("canvas");
	klein.width = klein.height = 32;
	gross.width = gross.height = Math.round(32 * g);
	const bit = (s, x, y) => x >= 0 && y >= 0 && x < 32 && y < 32 && parseInt(s[y * 8 + (x >> 2)], 16) >> 3 - (x & 3) & 1;
	const k = klein.getContext("2d"), d = k.createImageData(32, 32), kehrt = (x, y) => x >= 0 && y >= 0 && x < 32 && y < 32 && bit(und, x, y) && bit(oder, x, y);
	if (!oder) for (let i = 0; i < 4096; i++) d.data[i] = parseInt(und.substr(i * 2, 2), 16);
	else for (let y = 0, i = 0; y < 32; y++) for (let x = 0; x < 32; x++, i += 4) {
		const u = bit(und, x, y), o = bit(oder, x, y);
		/* UND und ODER gesetzt: XP kehrt dort das Bild um (Textmarke). Das kann ein Browser nicht, also schwarz mit hellem Rand */
		const rand = u && !o && (kehrt(x - 1, y) || kehrt(x + 1, y) || kehrt(x, y - 1) || kehrt(x, y + 1));
		d.data[i] = d.data[i + 1] = d.data[i + 2] = rand || o && !u ? 255 : 0;
		d.data[i + 3] = rand ? 150 : u && !o ? 0 : 255;
	}
	k.putImageData(d, 0, 0);
	const c = gross.getContext("2d");
	c.imageSmoothingEnabled = g % 1 !== 0;
	c.drawImage(klein, 0, 0, gross.width, gross.height);
	const url = `url("${gross.toDataURL()}")`, stelle = `${Math.round(hx * g / dpr)} ${Math.round(hy * g / dpr)}, ${form}`, fein = `image-set(${url} ${dpr}x) ${stelle}`;
	return CSS.supports("cursor", fein) ? fein : `${url} ${stelle}`;
}
function eigenermaus(box, r, on) {
	const bildschirm = box.querySelector("canvas");
	let zuletzt = null;
	const zeig = z => {
		zuletzt = z;
		r.zeigerweg?.(z.form === "weg");         /* in Windows XP erkennt fangen() daran ein Spiel */
		box.classList.toggle("eigenermaus", z.form !== "fort");
		const b = bildschirm.getBoundingClientRect(), form = ["eigen", "weg"].includes(z.form) ? "none" : z.form;
		box.style.setProperty("--zeiger", z.bild && form !== "none" ? zeigerbild(z.bild, form, b.width / bildschirm.width || 1) : form);
	};
	const mitwachsen = new ResizeObserver(() => zuletzt?.bild && zeig(zuletzt));
	mitwachsen.observe(bildschirm);
	const kreis = (x, y, cls) => {
		const k = document.createElement("span");
		k.className = "klickkreis" + cls;
		k.style.left = x + "px";
		k.style.top = y + "px";
		k.onanimationend = () => k.remove();
		box.append(k);
	};
	const mass = () => { const b = box.getBoundingClientRect(), c = bildschirm.getBoundingClientRect(), f = b.width / box.offsetWidth || 1; return { b, c, f }; };
	const gedrueckt = e => {
		if (on.xp || e.target !== bildschirm) return;
		const { b, c, f } = mass();
		if (e.clientX < c.left || e.clientX > c.right || e.clientY < c.top || e.clientY > c.bottom) return;
		kreis((e.clientX - b.left) / f, (e.clientY - b.top) / f, "");
	};
	box.addEventListener("pointerdown", gedrueckt, true);
	let zu = false;
	r.addEventListener("disconnect", () => { zu = true; mitwachsen.disconnect(); box.removeEventListener("pointerdown", gedrueckt, true); box.classList.remove("eigenermaus"); });
	(async () => {
		for (let n = 0; !zu;) {
			const z = await on.zeiger(n);
			if (zu || z.nie) return;
			if (z.fehlt || z.aus) { await warte(3000); continue; }
			if (z.form) zeig(z);
			for (const [x, y, w, h] of z.klicks || []) {
				const { b, c, f } = mass();
				kreis((c.left - b.left + x / w * c.width) / f, (c.top - b.top + y / h * c.height) / f, " selbst");
			}
			n = z.n ?? n;
		}
	})();
}
/* Die Maus einfangen, fuer Spiele. Unsere VMs haben ein Tablet: es sagt, wo der Zeiger steht, so stimmt er ohne Umweg mit dem hier
 * ueberein. Zum Umsehen in einem Spiel taugt das nicht: am Rand des Bildes ist Schluss, und das Spiel setzt den Zeiger dauernd in die
 * Mitte zurueck. Also haelt der Browser die Maus fest (Pointer Lock), das Hilfsprogramm schaltet auf eine zweite Maus um, die nur
 * Bewegungen meldet (vmturbo.py spielmaus), und QEMU sagt es uns mit ZEIGERART. Danach schaltet es wieder zurueck.
 * Damit das Bild der Hand folgt: jede Bewegung geht hinaus, sobald sie da ist (pointerrawupdate, Chrome), nicht erst mit dem naechsten Bild
 * der Seite, aber hoechstens alle DICHT ms. Bruchteile eines Punktes (Bildschirm auf 125 %) werden aufgehoben statt gerundet.
 * Woran man ein Spiel erkennt: es blendet den Zeiger aus. Unser QEMU meldet das als leeren Zeiger (_docker/glappa-qemu), Windows XP selbst
 * (eigenermaus). Auch Firefox
 * blendet ihn aus, beim Tippen und bei einem Video im Vollbild, zeigt ihn aber bei der ersten Bewegung wieder. Bleibt er trotz Bewegung weg, ist es
 * ein Spiel. Ein Klick ins Bild genuegt (geklickt()), dann gehoert ihm die Maus, bis es den Zeiger wieder zeigt (sein Menue), man Esc
 * drueckt oder Strg+Alt+G. War es doch keins, zeigt es den Zeiger bei der naechsten Bewegung, und sie ist gleich wieder frei.
 * Fuer alles andere r.mausfangen(), im Menue der VM. on.maus(was, von Hand): "bereit" ein Spiel wartet auf den Klick, "an", "aus", "geht nicht" */
const ZEIGERART = -257, DICHT = 3, KURZ = 150, PROBE = 350;   /* so lange (ms) darf der Zeiger brauchen, um wiederzukommen, waehrend sich die Maus bewegt */
const WIEDER = 120000;                                       /* so lange (ms), nachdem ein Spiel sein Menue gezeigt hat, bekommt es die Maus ohne Umschweife zurueck */
const TIPPT = 4000;                                          /* so lange (ms) nach der letzten Taste kann es sein, dass er nur deswegen weg ist */
function fangen(box, r, RFB, id, on, loslassen) {
	const bild = r._canvas, senden = r._sendMouse, rechteck = r._handleRect, form = r._updateCursor;
	let an = false, hand = false, selbst = false, nochmal = false, lass = false;   /* selbst: wir geben sie frei, nicht der Browser. nochmal: das Spiel zeigte nur sein Menue, danach auch ohne Klick wieder fangen. lass: mit Strg+Alt+G geholt, bis zum naechsten Klick ins Bild nicht von selbst fangen */
	let relativ = false, versteckt = 0, esc = 0, dx = 0, dy = 0, rad = 0, tasten = 0, letzte = null, uhr = 0, warte = 0, klick = -1e9, getippt = -1e9;
	let bewegt = 0, zuletzt = 0, spiel = -1e9;               /* Anfang und Ende der laufenden Bewegung ohne Zeiger. spiel: da war klar, dass es eins ist */
	let soll = false, ist = false, laeuft = false, menue = -1e9;            /* menue: seit wann das Spiel sein Menue zeigt */
	let rx = 0, ry = 0, roh = false, ab = 0;                 /* rx, ry: Bruchteile. roh: dieser Browser meldet jede Bewegung einzeln. ab: da ging zuletzt etwas hinaus */
	const stecken = async () => {             /* nie zwei Anfragen zugleich, und am Ende gilt der letzte Wunsch */
		if (laeuft) return;
		laeuft = true;
		while (ist !== soll) { const w = soll, a = await spielmaus(id, w); ist = w; if (w && !a.ok && !relativ) { on.maus?.("geht nicht"); frei(); } }
		laeuft = false;
	};
	const zeig = knoepfe => { if (r._rfbConnectionState !== "connected") return; RFB.messages.pointerEvent(r._sock, 0x7FFF + dx, 0x7FFF + dy, knoepfe); dx = dy = 0; ab = performance.now(); };
	const frei = () => { if (an) { selbst = true; document.exitPointerLock(); } };
	/* Holt sich das Hilfsprogramm unter Linux gerade eine Taste (Strg+W ..., fang.js), ist das Fenster fuer Firefox ein paar Millisekunden
	 * nicht vorn, und er laesst die Maus los. Mitten im Spiel soll das niemand merken: gleich wieder festhalten, das geht hier ohne neuen
	 * Klick. Ist das Fenster danach wirklich nicht mehr vorn (Alt+Tab), bleibt sie frei. */
	let blick = -1e9;
	const weggeschaut = () => { blick = performance.now(); };
	const wiederfest = () => setTimeout(async () => {
		if (document.hasFocus()) try { await bild.requestPointerLock({ unadjustedMovement: true }); } catch { try { await bild.requestPointerLock(); } catch { /* dann eben mit dem naechsten Klick */ } }
		if (document.pointerLockElement !== bild) wechsel(null, true);
	}, 30);
	const fang = async () => {
		if (an || !bild.requestPointerLock) return;
		try { await bild.requestPointerLock({ unadjustedMovement: true }); }        /* ohne die Beschleunigung des PCs: die VM hat ihre eigene */
		catch (e) { if (e?.name === "NotSupportedError") try { await bild.requestPointerLock(); } catch { on.maus?.("bereit"); } else on.maus?.("bereit"); }        /* erlaubt es der Browser gerade nicht: mit dem naechsten Klick */
	};
	const wechsel = (e, sicher) => {
		const da = document.pointerLockElement === bild;
		if (da === an) return;
		if (!da && !selbst && !sicher && performance.now() - blick < 300) return void wiederfest();
		an = da;
		box.classList.toggle("gefangen", an);
		dx = dy = rx = ry = rad = tasten = 0;
		roh = false;
		letzte = null;
		/* Der Klick, mit dem es losging, kam noch vom Tablet: gleich loslassen, danach meldet sich nur noch die Maus. Sonst bliebe die Taste dort gedrueckt */
		if (an && !relativ && r._mouseButtonMask) r._handleMouseButton(r._mousePos.x, r._mousePos.y, false, r._mouseButtonMask);
		/* noVNC legt beim Druecken eine unsichtbare Flaeche ueber die Seite, bis losgelassen wird. Das bekommt es hier nicht mehr mit, und sie
		 * wuerde nach dem Freigeben den ersten Klick schlucken */
		if (an) loslassen();
		if (!an) {
			if (relativ) zeig(0);
			/* Esc nimmt sich der Browser, um die Maus freizugeben. Gemeint war das Menue des Spiels: also bekommt es sein Esc doch */
			if (!selbst && document.hasFocus() && performance.now() - esc > 400) r.sendKey(0xFF1B, "Escape");
			nochmal = selbst && !hand;
			if (nochmal) menue = performance.now();
			hand = false, klick = -1e9;
		}
		selbst = false;
		soll = an;
		stecken();
		on.maus?.(an ? "an" : "aus", hand);
	};
	r.mausfangen = () => { hand = true; lass = false; fang(); };
	r.mausfrei = () => { if (an) hand = lass = true; nochmal = false; frei(); };        /* der Browser meldet es erst gleich (wechsel), darum hand: von dort kaeme nochmal sonst zurueck */
	r._handleRect = () => {
		if (r._FBU.encoding !== ZEIGERART) return rechteck.call(r);
		relativ = !r._FBU.x;
		letzte = null;
		if (relativ && !an && !ist) spielmaus(id, false);       /* steckt noch eine von vorhin, etwa weil die Seite neu geladen wurde? */
		return true;
	};
	r._updateCursor = (punkte, x, y, w, h) => {
		form.call(r, punkte, x, y, w, h);
		let weg = true;
		for (let i = 3; weg && i < w * h * 4; i += 4) weg = !punkte[i];
		if (!on.xp) r.zeigerweg(weg);
	};
	/* weg: in der VM ist kein Zeiger zu sehen. Windows XP malt seinen selbst ins Bild, QEMU weiss dort nichts davon: Da sagt es eigenermaus() */
	r.zeigerweg = weg => {
		if (!weg || !versteckt) zuletzt = 0, spiel = -1e9;
		/* Er verschwindet gleich nach einem Klick, und getippt wurde nicht: "Weiter" im Menue eines Spiels. Kurz abwarten, ob er wegbleibt */
		if (weg && !versteckt && !an && klick - getippt > TIPPT && performance.now() - klick < 1200) fangbald(KURZ);
		/* Das Menue eines Spiels, das sie eben noch hatte (Einkaufen, Punktestand, Esc), ist wieder zu */
		else if (weg && !versteckt && !an && nochmal && performance.now() - menue < WIEDER && document.hasFocus()) fangbald(KURZ);
		versteckt = weg ? versteckt || performance.now() : 0;
		clearTimeout(uhr);
		if (!weg) uhr = setTimeout(() => { if (an && !hand) frei(); }, 60);
	};
	const fangbald = ms => { clearTimeout(warte); warte = setTimeout(() => { if (versteckt && !an) klick = -1e9, fang(); }, ms); };
	const bewegung = () => {
		const jetzt = performance.now();
		if (jetzt - zuletzt > 300) bewegt = jetzt;
		zuletzt = jetzt;
		if (lass || jetzt - bewegt < PROBE) return;
		spiel = jetzt;
		/* der Browser erlaubt es noch vom letzten Klick oder Tastendruck her: dann braucht es keinen eigenen Klick mehr */
		if (jetzt - klick < 4000 && klick > versteckt - 700 || (nochmal || navigator.userActivation?.isActive) && document.hasFocus()) { klick = -1e9; nochmal = false; fang(); }        /* der Klick von eben war "Weiter" im Menue des Spiels */
		else on.maus?.("bereit");
	};
	/* Ein Klick, waehrend kein Zeiger da ist: gleich fangen. Firefox in der VM blendet ihn beim Tippen aus: hat sich die Maus eben erst in
	 * Bewegung gesetzt, darum kurz abwarten, ob er wiederkommt, und stand sie seit dem Tippen still, entscheidet die naechste Bewegung */
	const geklickt = () => {
		klick = performance.now();
		lass = false;
		if (!versteckt) return;               /* sonst entscheidet die naechste Bewegung */
		const seit = klick - zuletzt < 300 ? klick - bewegt : KURZ;
		clearTimeout(warte);
		if (klick - spiel < 1500) fang();
		else if (getippt > zuletzt && klick - getippt < TIPPT) return;
		else if (seit >= KURZ) fang();
		else fangbald(KURZ - seit);
	};
	/* Ohne Tablet (oder solange sein Treiber noch nicht laeuft) will QEMU auch sonst nur Bewegungen: aus den Stellen ausgerechnet */
	r._sendMouse = (x, y, knoepfe) => {
		if (!relativ) return senden.call(r, x, y, knoepfe);
		if (r._viewOnly) return;
		const p = [r._display.absX(x), r._display.absY(y)];
		if (letzte) { dx = p[0] - letzte[0]; dy = p[1] - letzte[1]; }
		letzte = p;
		zeig(knoepfe);
	};
	const maske = e => e.buttons & 1 | (e.buttons & 4 ? 2 : 0) | (e.buttons & 2 ? 4 : 0);
	const weiter = e => { rx += e.movementX; ry += e.movementY; const x = Math.trunc(rx), y = Math.trunc(ry); rx -= x; ry -= y; dx += x; dy += y; };
	const sofort = e => {
		if (!an || !relativ || e.pointerType !== "mouse" || !(e.movementX || e.movementY)) return;
		roh = true;
		weiter(e);
		if ((dx || dy) && performance.now() - ab >= DICHT) zeig(tasten);         /* sonst mit der naechsten, spaetestens mit mousemove */
	};
	const maus = e => {
		if (!an) {
			if (e.target !== bild) return;
			if (e.type === "mousemove" && versteckt && (e.movementX || e.movementY)) bewegung();
			if (e.type !== "mousedown" || e.button !== 0) return;
			geklickt();
			return;
		}
		e.preventDefault();
		e.stopImmediatePropagation();
		tasten = maske(e);
		if (!relativ) return;                 /* gleich: QEMU schaltet noch um */
		if (e.type === "wheel") {
			rad += e.deltaY * (e.deltaMode ? 19 : 1);
			if (Math.abs(rad) < 50) return;
			zeig(tasten | (rad < 0 ? 8 : 16));
			rad = 0;
		} else if (e.type === "mousemove") {
			if (!roh) weiter(e);
			if (!dx && !dy) return;
		}
		zeig(tasten);
	};
	const taste = e => {
		if (e.code === "Escape") esc = performance.now();
		else if (!an) {
			getippt = performance.now();
			if (versteckt && !lass && getippt - spiel < 3000 && box.contains(document.activeElement)) fang();        /* laufen genuegt auch */
		}
	};
	const arten = ["mousedown", "mouseup", "mousemove", "click", "contextmenu", "wheel"];
	for (const t of arten) box.addEventListener(t, maus, { capture: true, passive: false });
	box.addEventListener("pointerrawupdate", sofort, true);
	document.addEventListener("pointerlockchange", wechsel);
	addEventListener("blur", weggeschaut);
	addEventListener("keydown", taste, true);
	r.addEventListener("disconnect", () => {
		frei();
		clearTimeout(uhr);
		clearTimeout(warte);
		for (const t of arten) box.removeEventListener(t, maus, { capture: true });
		box.removeEventListener("pointerrawupdate", sofort, true);
		removeEventListener("keydown", taste, true);
		removeEventListener("blur", weggeschaut);
		setTimeout(() => document.removeEventListener("pointerlockchange", wechsel), 1000);
	});
}
/* Privat surfen: der Bildschirm hat die Form des Fensters, ist aber mindestens so gross, dass der Tor Browser darin
 * 1400 x 900 zeigen kann (seine Leisten, die Titelleiste und rand drumherum dazu). Auf genau diese Flaeche legt er die
 * Webseiten fest (Letterboxing, die Groesse der meisten Tor-Nutzer); was im Fenster sonst Platz hat, fuellen seine
 * Leisten und ein Rand. Ist das Fenster kleiner, zeigt noVNC das Bild verkleinert. */
export const privatgroesse = (w, h, rand) => { const f = Math.max(1, 1410 / (w - rand), 1040 / (h - 24 - rand)); return [Math.min(3840, Math.round(w * f)), Math.min(2160, Math.round(h * f))]; };
/* Bildschirm der VM in box. on: { an(), weg(), mass(breite, hoehe), ruhe }. mass: wie viele Punkte ihr Bildschirm haben soll,
 * wenn hier so viel Platz ist (r.passend() fragt nochmal). ruhe: so viele ms meldet die Seite der VM keine neue
 * Groesse. Beim Booten kann die Textkonsole nicht wachsen und fiele auf 1024 x 768 zurueck, der Desktop kann es. Gibt das RFB-Objekt von noVNC.
 * schirm: dasselbe an einer beliebigen Adresse, qemu: dort spricht QEMU, und so heisst die VM beim Hilfsprogramm */
export const bild = (box, id, on) => schirm(box, base.replace(/^http/, "ws") + "bild?id=" + encodeURIComponent(id), on, id);
export async function schirm(box, url, on, qemu) {
	const [{ default: RFB }, { releaseCapture }, geht] = await Promise.all([import("../novnc/core/rfb.js"), import("../novnc/core/util/events.js"), qemu && kannvideo()]);
	const r = new RFB(box, url, { shared: true });
	/* Maustaste 4 und 5: noVNC schickt dafuer das Mausrad, und der Browser hier wuerde eine Seite zurueckgehen. Die VM bekommt
	 * die Tasten "Zurueck" und "Vor", wie sie manche Tastaturen haben: Das verstehen Browser, Explorer und Steam in jeder VM. */
	for (const t of ["mousedown", "mouseup", "auxclick"]) box.addEventListener(t, e => {
		if (e.button !== 3 && e.button !== 4) return;
		e.preventDefault();
		e.stopImmediatePropagation();
		if (t !== "auxclick") e.button === 3 ? r.sendKey(0x1008FF26, "BrowserBack", t === "mousedown") : r.sendKey(0x1008FF27, "BrowserForward", t === "mousedown");
	}, true);
	/* Passt immer ins Fenster, und wird das groesser oder kleiner, bekommt die VM das gesagt. Nur solange
	 * man sie sieht: auf einem anderen Tag ist der Platz 0 x 0, das merkt sich noVNC sonst als Massstab,
	 * und das Bild bleibt beim Zurueckkommen schwarz. */
	let ruhe = on.ruhe > 0;
	if (ruhe) setTimeout(() => { ruhe = false; passend(); }, on.ruhe);
	const passend = () => {
		const da = box.clientWidth > 0;
		/* Bei jeder Aenderung neu setzen, das rechnet den Massstab neu. noVNC laesst das aus, wenn das Fenster wieder so gross
		 * ist wie beim Verbinden: war es dazwischen kleiner, bliebe das Bild einer VM mit fester Aufloesung klein. */
		if (da || r.scaleViewport) r.scaleViewport = da;
		clearTimeout(passend.t);
		if (da && !ruhe) passend.t = setTimeout(melden, 200, 40);
		/* Ohne Grafiktreiber (Analyse-VM) stellt die VM selbst eine passende Aufloesung ein (on.groesse), in Punkten der Seite:
		 * dann ist die Schrift so gross wie auf einem gewoehnlichen Bildschirm */
		clearTimeout(passend.g);
		if (da && on.groesse) passend.g = setTimeout(() => box.clientWidth && on.groesse(box.clientWidth, box.clientHeight), 900);
	};
	/* Wie gross genau, bestimmt die Seite (on.mass). Ob die VM das annimmt, weiss man erst kurz nach dem Verbinden. */
	const melden = mal => {
		if (!r._supportsSetDesktopSize) { if (mal) passend.t = setTimeout(melden, 250, mal - 1); return; }
		const [w, h] = on.mass(box.clientWidth, box.clientHeight);
		if (box.clientWidth && (w !== r._fbWidth || h !== r._fbHeight)) RFB.messages.setDesktopSize(r._sock, w, h, r._screenID, r._screenFlags);
	};
	r.passend = passend;
	/* Punkt fuer Punkt: Viele Systeme runden ihre Breite auf Vielfache von 8. Dann fehlen ein paar Punkte bis zum Rand, und
	 * noVNC zoege das ganze Bild um ein halbes Prozent auseinander, alles waere ein wenig unscharf. Lieber ein schmaler
	 * Rand. Dasselbe beim Doppelten (sehr feine Bildschirme), dann jeder Punkt als ganzes Kaestchen. */
	const d = r._display, zoom = d.autoscale.bind(d);
	d.autoscale = (w, h) => {
		const dicht = devicePixelRatio, m = Math.min(w / d.width, h / d.height) * dicht, n = Math.max(1, Math.floor(m + 0.001));
		const genau = d.width > 0 && w > 0 && m >= 0.999 && m / n < 1.03;
		genau ? d.scale = n / dicht : zoom(w, h);
		box.classList.toggle("genau", genau);
	};
	new ResizeObserver(passend).observe(box);
	passend();
	r.background = "#000";
	r.focusOnClick = true;
	/* Das BIOS kennt nur 720 x 400 Textzeichen, hochgezogen mit Balken. Das deckt der Starttext zu, bis
	 * der Grafiktreiber da ist (vmturbo.py laedt ihn zuerst) und das Bild so gross ist wie das Fenster. */
	if (box.dataset.start) {
		const schirm = box.querySelector("canvas");
		const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
		probe.canvas.width = probe.canvas.height = 32;
		probe.globalCompositeOperation = "copy";      /* sonst bliebe unter einem leeren Bild das vorige stehen */
		/* Bis zum ersten Bild des Treibers steht der alte Text noch da, oben auf Schwarz. Der untere Teil sagt, ob schon etwas kommt */
		const leer = () => {
			try { probe.drawImage(schirm, 0, 0, 32, 32); return probe.getImageData(0, 6, 32, 26).data.every((w, i) => i % 4 === 3 || w < 24); }
			catch { return false; }
		};
		const start = box.dataset.start;
		let wecker = 0, da = false;
		const bios = () => {
			const text = schirm.width < 100 || schirm.width === 720 && schirm.height === 400 || schirm.width === 640 && schirm.height === 480;
			box.dataset.start = text && da ? box.dataset.ende || "" : start;   /* der Desktop war schon da: jetzt geht sie aus oder faengt neu an */
			if (text) box.classList.add("bios");
			const ende = performance.now() + 8000;                         /* haengt es, will man sehen, woran */
			const sehen = () => {
				const bild = !text && !leer();
				da ||= bild;
				if (bild || performance.now() > ende) box.classList.remove("bios"); else wecker = setTimeout(sehen, 120);
			};
			clearTimeout(wecker);
			sehen();
		};
		new MutationObserver(bios).observe(schirm, { attributes: true, attributeFilter: ["width", "height"] });
		bios();
	}
	/* Auf demselben PC (nicht ueber einen Tunnel) kostet die Leitung nichts, Packen und Auspacken schon: kleine Aenderungen kommen darum, wie sie sind (grosse als Video, ohne Video bleibt alles gepackt).
	 * Gepackt musste der Browser auf jedes Teilbild warten, und es kamen rund 130 statt 240 Bilder je Sekunde an. */
	if (qemu && !fern() && /^wss?:\/\/(localhost|127\.0\.0\.1)[:/]/.test(url)) rohe.add(r._sock);
	if (qemu) { richte(RFB); qemus.add(r._sock); tonweg(r, url); videoweg(r, RFB, geht, () => on.nochmal?.()); if (!on.zeiger || on.xp) fangen(box, r, RFB, qemu, on, releaseCapture); }
	/* noVNC schickt hoechstens alle 17 ms, wo die Maus steht: In der VM lief dann alles, was ihr folgt, mit 59 Bildern je Sekunde, auch an einem
	 * Monitor mit 240. Der Browser meldet sie ohnehin nur einmal je Bild, also geht jede Meldung gleich hinaus. */
	if (qemu) {
		const bewegt = r._handleMouseMove;
		r._handleMouseMove = function (x, y) {
			if (this._viewportDragging) return bewegt.call(this, x, y);
			this._mousePos = { x, y };
			this._sendMouse(x, y, this._mouseButtonMask);
		};
	}
	quittungen(r, RFB);
	ablage(box, r, on);
	if (on.zeiger) eigenermaus(box, r, on);
	r.addEventListener("connect", () => on.an?.());
	r.addEventListener("disconnect", e => on.weg?.(e.detail?.clean));
	return r;
}
