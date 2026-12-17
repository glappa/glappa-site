/* fang.js - Tasten, die der Browser fuer sich behaelt, bekommt die VM trotzdem: Strg+W, Strg+T, Strg+N, Strg+Tab ..., im
 * Vollbild auch Alt+Tab, Alt+F4, die Windows-Taste und Esc. Firefox laesst solche Tasten keiner Seite, auch nicht im Vollbild,
 * Chrome und Edge nur im Vollbild (navigator.keyboard.lock, wm.js). Darum faengt sie unter Windows das Hilfsprogramm ab
 * (tools/vmnetz.py Tastenfang), wie es eine echte VM-Software tut, und schickt sie hierher.
 * Es nimmt sie nur, solange diese Seite es frisch bestaetigt (hier alle 0,4 s, gilt 3 s) und ihr Tab vorn ist: das Fenster im
 * Vordergrund muss mit document.title anfangen. Hat keine VM den Fokus, ist der Tab hinten oder das Fenster nicht vorn, bekommt
 * der Browser seine Tasten wie immer. Esc 1,5 s gedrueckt halten verlaesst das Vollbild, wie in Chrome. */
import { sel } from "./wm.js";
import * as turbo from "./turbo.js";

let ws = null, zuletzt = "", gesagt = 0;
const unten = new Map();                      /* code -> die VM, die das Druecken bekam: sie bekommt auch das Loslassen */
/* Wem gehoeren die Tasten gerade? Einer VM mit Fokus, die Tasten nehmen kann (vm.js makefast: taste) */
function art() {
	if (document.visibilityState !== "visible" || !document.hasFocus()) return "aus";
	const c = sel;
	if (!c?.taste || !c.el?.contains(document.activeElement)) return "aus";
	return document.fullscreenElement ? "voll" : "fenster";
}
function sag() {
	if (ws?.readyState !== 1) return;
	const a = art(), jetzt = Date.now();
	if (a === zuletzt && (a === "aus" || jetzt - gesagt < 1200)) return;
	zuletzt = a;
	gesagt = jetzt;
	ws.send(JSON.stringify({ art: a, titel: document.title }));
}
function nimm(e) {
	let d;
	try { d = JSON.parse(e.data); } catch { return; }
	if (d.raus) return void (document.fullscreenElement && document.exitFullscreen().catch(() => {}));   /* Esc lange gehalten */
	const c = d.d ? sel : unten.get(d.c) || sel;
	if (d.d) unten.set(d.c, c); else unten.delete(d.c);
	c?.taste?.(d.k, d.c, !!d.d);
}
/* Nur mit einem Hilfsprogramm auf diesem PC, das es kann (Fassung 10, Windows). Fehlt es, ist es aelter oder geht die Leitung
 * zu, wird spaeter neu gefragt. */
function verbinde() {
	const i = turbo.jetzt;
	if (!i?.tasten || (i.werkzeuge || 0) < 10 || turbo.fern()) return void setTimeout(verbinde, 15000);
	const w = ws = new WebSocket(turbo.helfer().replace(/^http/, "ws") + "/netz/tasten");
	w.onopen = () => { zuletzt = ""; sag(); };
	w.onmessage = nimm;
	w.onclose = () => { if (ws === w) ws = null; zuletzt = ""; setTimeout(verbinde, 5000); };
}
setInterval(sag, 400);
for (const e of ["focusin", "focusout", "focus", "blur", "fullscreenchange", "visibilitychange"]) addEventListener(e, sag, true);
setTimeout(verbinde, 2000);
