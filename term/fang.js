/* fang.js - Tasten, die der Browser fuer sich behaelt, bekommt die VM trotzdem: Strg+W, Strg+T, Strg+N, Strg+Tab ..., im
 * Vollbild auch Alt+Tab, Alt+F4, die Windows-Taste und Esc. Firefox laesst solche Tasten keiner Seite, auch nicht im Vollbild,
 * Chrome und Edge nur im Vollbild (navigator.keyboard.lock, wm.js). Darum faengt sie das Hilfsprogramm ab (tools/vmnetz.py
 * Tastenfang), wie es eine echte VM-Software tut, und schickt sie hierher. Unter Linux (X11) sind es die Tasten mit Strg, dazu die
 * Maustasten 4 und 5: Firefox gibt sie dort keiner Seite.
 * Es nimmt sie nur, solange diese Seite es frisch bestaetigt (hier alle 0,4 s, gilt 3 s) und ihr Tab vorn ist: das Fenster im
 * Vordergrund muss mit document.title anfangen. Hat keine VM den Fokus, ist der Tab hinten oder das Fenster nicht vorn, bekommt
 * der Browser seine Tasten wie immer. Esc 1,5 s gedrueckt halten verlaesst das Vollbild, wie in Chrome. */
import { darin, faengt, sel } from "./wm.js";
import * as turbo from "./turbo.js";

let ws = null, zuletzt = "", gesagt = 0;
const unten = new Map();                      /* code -> die VM, die das Druecken bekam: sie bekommt auch das Loslassen */
/* Wem gehoeren die Tasten gerade? Einer VM mit Fokus, die Tasten nehmen kann (vm.js makefast: taste) */
function art() {
	if (document.visibilityState !== "visible" || !document.hasFocus()) return "aus";
	const c = sel;
	if (!c?.taste || !darin(c)) return "aus";
	return document.fullscreenElement ? "voll" : "fenster";
}
function sag() {
	if (ws?.readyState !== 1) return;
	const a = art(), jetzt = Date.now(), maus = a !== "aus" && !!sel.el?.matches(":hover");
	if (a + maus === zuletzt && (a === "aus" || jetzt - gesagt < 1200)) return;
	zuletzt = a + maus;
	gesagt = jetzt;
	ws.send(JSON.stringify({ art: a, titel: document.title, maus }));
}
/* Unter Linux sieht die Seite von einem gefangenen Strg+W noch das Loslassen, das wm.js sonst fuer ein eigenes hielte */
faengt(() => ws?.readyState === 1 && art() !== "aus");
/* Unter Linux: Strg (und Umschalt) dazu. Fuer den Browser war das Fenster beim Abfangen kurz weg, da laesst noVNC in der VM alle Tasten
 * los. Also hier neu druecken, die Taste antippen, und Strg erst loslassen, wenn man es wirklich loslaesst: Strg+T und gleich
 * Strg+V geht so in einem Zug. Kurz warten, damit das Loslassen von noVNC sicher vorher kommt. */
const halten = new Map();                     /* code -> [VM, Keysym] */
const MIT = [[1, 0xFFE3, "ControlLeft"], [2, 0xFFE1, "ShiftLeft"]];
const los = code => { const h = halten.get(code); if (h) { halten.delete(code); h[0].taste?.(h[1], code, false); } };
const alleslos = () => { for (const code of [...halten.keys()]) los(code); };
function tippe(d) {
	const c = sel;
	if (!c?.taste) return;
	for (const [bit, k, code] of MIT) if (d.m & bit) { halten.set(code, [c, k]); c.taste(k, code, true); }
	c.taste(d.k, d.c, true);
	c.taste(d.k, d.c, false);
}
addEventListener("keyup", e => { const s = e.code.replace("Right", "Left"); if (halten.has(s)) los(s); }, true);
for (const t of ["keydown", "pointermove"]) addEventListener(t, e => { if (halten.size) { if (!e.ctrlKey) los("ControlLeft"); if (!e.shiftKey) los("ShiftLeft"); } }, true);
setInterval(() => halten.size && art() === "aus" && alleslos(), 500);
addEventListener("pointerover", sag, true);
document.documentElement.addEventListener("pointerleave", sag);
function nimm(e) {
	let d;
	try { d = JSON.parse(e.data); } catch { return; }
	if (d.raus) return void (document.fullscreenElement && document.exitFullscreen().catch(() => {}));   /* Esc lange gehalten */
	if (d.d === 2) return void setTimeout(tippe, 25, d);
	const c = d.d ? sel : unten.get(d.c) || sel;
	if (d.d) unten.set(d.c, c); else unten.delete(d.c);
	c?.taste?.(d.k, d.c, !!d.d);
}
/* Nur mit einem Hilfsprogramm auf diesem PC, das es kann (Fassung 10 unter Windows, 41 unter Linux). Fehlt es, ist es aelter oder geht die Leitung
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
