/* wm.js - Fensterverwaltung fuer terminal.html, nach dwm (dwm.suckless.org).
 *
 * Der Monitor ist #screen. Jedes Fenster ist ein Client mit Tags (Bitmaske);
 * zu sehen ist, wessen Tags sich mit den gewaehlten schneiden. Clients stehen
 * in zwei Listen: clients (Reihenfolge der Kacheln) und stack (Fokus, zuletzt
 * benutzt zuerst). Angepasst wird wie bei dwm im Quelltext, gleich hier oben.
 */
import { TITEL, rahmen, kante, klebt, platz } from "./rahmen.js";
import { beide, ort, t, wort } from "./sprache.js";
import { logo } from "./bilder.js";
const ALT = 1, SHIFT = 2, CTRL = 4;

const tags = ["1", "2", "3", "4", "5", "6", "7", "8", "9"];
const always = 5;                             /* so viele Tags stehen immer da, der Rest bei Bedarf */
const rules = {                               /* Client: auf welchen Tag er kommt (Bitmaske oder Funktion). Ohne Regel
                                               * dorthin, wo man gerade ist, wie bei dwm. Das gilt fuer alle: was man
                                               * startet, auch eine VM, geht auf dem Desktop auf, den man ansieht. */
};
const layouts = [["[]=", tile], ["><>", null], ["[M]", monocle]];
const sloppyfocus = true;                     /* Fokus folgt der Maus */
const narrow = 760;                           /* schmaler als das: immer Monocle */

const keys = [
	/* Tasten       Taste       Funktion        Argument */
	[ALT,           "KeyP",     dmenu],
	[ALT | SHIFT,   "Enter",    term],
	[ALT,           "KeyB",     togglebar],
	[ALT,           "KeyJ",     focusstack,     +1],
	[ALT,           "KeyK",     focusstack,     -1],
	[ALT,           "KeyI",     incnmaster,     +1],
	[ALT,           "KeyD",     incnmaster,     -1],
	[ALT,           "KeyH",     setmfact,       -0.05],
	[ALT,           "KeyL",     setmfact,       +0.05],
	[ALT,           "Enter",    zoom],
	[ALT | SHIFT,   "KeyC",     killclient],
	[ALT,           "KeyT",     setlayout,      0],
	[ALT,           "KeyF",     setlayout,      1],
	[ALT,           "KeyM",     setlayout,      2],
	[ALT | SHIFT,   "Space",    togglefloating],
	[ALT | SHIFT,   "KeyM",     togglemax],
	[ALT | SHIFT,   "KeyN",     minimieren],
	[ALT | SHIFT,   "KeyF",     fullscreen],
	[ALT,           "ArrowLeft",  andocken,     "links"],
	[ALT,           "ArrowRight", andocken,     "rechts"],
	[ALT,           "ArrowUp",    andocken,     "oben"],
	[ALT,           "ArrowDown",  andocken,     "unten"],
	[ALT,           "+",        setfont,        +1],
	[ALT,           "-",        setfont,        -1],
	[ALT,           "Digit0",   view,           ~0],
	[ALT | SHIFT,   "Digit0",   tag,            ~0],
];
for (let i = 0; i < tags.length; i++)
	keys.push([ALT, "Digit" + (i + 1), view, 1 << i],
	          [ALT | SHIFT, "Digit" + (i + 1), tag, 1 << i]);

const buttons = [
	/* Klick auf    Tasten  Knopf   Funktion        Argument (null: der Tag) */
	["tag",         0,      0,      view,           null],
	["tag",         0,      2,      context,        null],
	["tag",         ALT,    2,      toggleview,     null],
	["tag",         ALT,    0,      tag,            null],
	["layout",      0,      0,      setlayout],
	["layout",      0,      2,      setlayout,      2],
	["name",        0,      0,      pick,           null],
	["name",        0,      1,      zoom],
	["name",        0,      2,      context,        null],
	["menu",        0,      0,      dmenu],
	["datum",       0,      0,      datummenu],
	["datum",       0,      2,      datummenu],
	["zeit",        0,      0,      zeitmenu],
	["zeit",        0,      2,      zeitmenu],
	["full",        0,      0,      fullscreen],
	["win",         ALT,    0,      movemouse],
	["win",         ALT,    1,      togglefloating],
	["win",         ALT,    2,      resizemouse],
];

/* ── ab hier muss man selten ran ── */
const $ = id => document.getElementById(id);
const wm = $("wm"), bar = $("bar"), screen = $("screen");
const texts = {};                             /* Statustext, Teile nach Name */
const leiste = document.createElement("div"), symbole = new Map();   /* die Symbole rechts (symbole.js), Name -> Symbol */
leiste.className = "symbole";
bar.append(leiste);
/* Die Anzeige: Uhr und Werte der VM. Sie steht in der Leiste oder als eigene Zeile unten (aussehen.anzeige),
 * was darin steht, waehlt man einzeln: Anfang des Textes -> Schalter in aussehen */
const WERTE = { CPU: "cpu", RAM: "ram", "↓": "netz", "Σ": "summe", Platte: "platte" };
const zeile = document.getElementById("anzeige");
export const aussehen = { luecke: 0, ecken: 0, anzeige: "oben", datum: true, uhr: true };   /* fuellt ansicht.js, danach kommt das Ereignis "wmstil" */
export const apps = {};                       /* Name -> Funktion, das Menue zeigt sie alle */
/* Weitere Woerter, unter denen das Menue ein Programm auch findet: wer "einstellungen" oder "transp" tippt, sieht
 * "aussehen" und "transparenz". Deutsch und Englisch gemischt, es gilt jede Sprache, egal welche eingestellt ist
 * (die Namen selbst auch, siehe beide() in sprache.js). Klein geschrieben. */
const suchwoerter = {
	"aussehen": ["einstellungen", "settings", "optionen", "options", "preferences", "konfiguration", "config", "setup",
		"anpassen", "customize", "personalisieren", "personalize", "design", "thema", "theme", "farbe", "farben", "color", "colour",
		"hintergrund", "background", "wallpaper", "bild", "stil", "style", "look", "schrift", "font", "sprache", "language",
		"deutsch", "english", "rahmen", "border", "ecken", "corners", "abstand", "gap", "neon", "leuchten", "glow", "effekte",
		"effects", "röhre", "crt", "uhr", "clock", "anzeige", "leiste", "transparenz", "deckkraft", "durchsichtig"],
	"deckkraft": ["durchsichtig", "see-through", "alpha", "deckend", "opak", "opaque", "glas", "glass"],
	"transparenz": ["transparent", "transparency", "durchsichtig", "see-through", "durchscheinend", "glas", "glass"],
	"helfer": ["hilfe", "help", "frage", "fragen", "question", "ki", "ai", "chat", "assistent", "assistant", "anleitung", "faq"],
	"ton": ["stumm", "mute", "unmute", "laut", "lautstärke", "volume", "audio", "lautlos"],
	"vm-neu": ["neue", "erstellen", "anlegen", "create", "installieren", "install", "iso", "windows", "ubuntu", "mint", "debian"],
	"vm-übersicht": ["vms", "maschinen", "machines", "rechner", "computer", "liste", "list"],
	"privat surfen": ["tor", "anonym", "anonymous", "inkognito", "incognito"],
};
/* Wer hier steht, bekommt den Rest der Zeile mit: "deckkraft 80" ruft apps.deckkraft("80") */
export const mitwert = new Set();
/* Dazu die Programme der VM, auf deren Desktop man ist (vm.js fuellt das): ein Menue fuer beides */
export const programme = { liste: () => [], start: () => {} };
export let sel = null;
export let font = +localStorage.getItem("glappaTermFont") || (innerWidth < narrow ? 13 : 16);
const names = [];                             /* Tag -> Name und Bild der VM, die dort wohnt */
let chips = [];                               /* die Fenster-Schilder in der Leiste */
let clients = [], stack = [], tagset = [1, 1], seltags = 0;
let lt = [layouts[0], layouts[1]], sellt = +(localStorage.getItem("glappaAnordnung") === "1"), mfact = 0.5, nmaster = 1, menu = null;

const hier = c => c.tags & tagset[seltags];    /* liegt auf diesem Desktop, vielleicht minimiert */
const visible = c => !c.mini && hier(c);
const layout = () => innerWidth < narrow ? layouts[2] : lt[sellt];
const tiled = () => clients.filter(c => visible(c) && !c.floating);

function el(cls, text, parent) {
	const e = document.createElement("span");
	e.className = cls;
	e.textContent = text;
	parent.append(e);
	return e;
}

/* ── Clients ── */
/* c: { name, el, title, focus(), blur(), kill(), grab }. grab: bekommt alle Tasten
 * ausser Alt+Ziffer.
 * Der Desktop einer VM ist EIN Client, der auf vielen Tags liegt und darin selbst Fenster
 * hat. Dafuer kann ein Client zusaetzlich mitbringen:
 *   where(clients)  auf welchen Tags er gerade liegt     on(tag), off()  zu sehen / nicht mehr
 *   wins(i)         seine Fenster auf Tag i: [{ id, title, floating, active, mini }]
 *   selbst          zoomt selbst (Strg+Mausrad geht hinein)      tasten   dort landen seine Tasten, falls nicht in el
 *   haelt()         behaelt gerade den Fokus (Menue offen)       bewegt() es liegt jetzt woanders (nach jedem Setzen)
 *   zu(id)          eins davon schliessen               klein(id)     eins minimieren, ohne id das vorderste
 *   pick(id)        Fenster nach vorn      move(id, tag)  dorthin legen     options(win)  Menue */
export function manage(c, keepfocus) {
	const r = rules[c.name];
	c.tags ||= (typeof r === "function" ? r() : r) || tagset[seltags];
	c.mini = false;                           /* minimiert geschlossen und wieder geoeffnet: man will es sehen */
	if (!keepfocus && !visible(c)) view(c.tags);
	c.title = c.title || c.name;
	c.el.classList.add("win");
	c.el.client = c;
	if (c.el.parentNode !== screen) screen.append(c.el);
	clients.unshift(c);
	stack.push(c);
	arrange();
	if (!keepfocus && visible(c)) focus(c);
}

export function unmanage(c) {
	clients = clients.filter(x => x !== c);
	stack = stack.filter(x => x !== c);
	c.el.hidden = true;
	c.fr?.weg();
	c.fr = null;
	if (sel === c) sel = null;
	arrange();
	focus(sel);
}

/* Alle Fenster auf einem Tag, auch die im Desktop der VM: [{ c, id, title, floating, active, mini }] */
const windows = i => clients.filter(c => c.tags & 1 << i).flatMap(c =>
	c.wins ? c.wins(i).map(w => ({ c, ...w })) : [{ c, title: c.title, floating: c.floating, active: true, mini: c.mini }]);
/* Der leere Desktop, den man gerade ansieht, sonst der erste leere */
export function freetag(from = 0) {
	const empty = tags.map((t, i) => 1 << i).filter((t, i) => i >= from && !names[i] && !windows(i).length);
	return empty.find(t => t === tagset[seltags]) || empty[0] || 1 << tags.length - 1;
}
/* Ein Client hat sich innen veraendert (neues Fenster, anderer Titel) */
export function changed() { arrange(); if (!frei && (!sel || !visible(sel))) focus(null); }
export const seen = () => tagset[seltags];
/* Einem Tag den Namen einer VM geben, picture() liefert das Bild dazu. Ohne Name: wie oben. */
export function nametag(i, name, picture) { names[i] = name && { name, picture }; drawbar(); }

export const find = name => clients.find(c => c.name === name);
/* Minimiert: weg vom Bildschirm, nur sein Schild in der Leiste bleibt. Ein Klick darauf holt es zurueck. */
function auf(c) { if (c.mini) { c.mini = false; arrange(); } }
function minimieren() {
	if (!sel) return;
	if (sel.klein || sel.durchsichtig) return sel.klein?.();
	klein(sel);
}
export function klein(c) { c.mini = true; arrange(); focus(null); }
/* Ein Programm in Alpine (kern/fenster.js) will das ganze Bild, etwa ein Video: ohne Rahmen ueber allem anderen */
export function vollbild(c, an) { c.voll = an; c.el.classList.toggle("voll", an); arrange(); if (an && visible(c)) focus(c); }
/* Hat dieses Fenster die Tasten? tasten: wer sie woanders annimmt als in seinem eigenen Element (kern/fenster.js) */
export const darin = c => c.el.contains(document.activeElement) || !!c.tasten?.contains(document.activeElement);
export function raise(c) { auf(c); if (!visible(c)) view(c.tags); else if (c.el.hidden) arrange(); focus(c); }
/* Aus dem Menue gerufen und schon offen, aber woanders: es kommt hierher, statt dass man dorthin springt */
export function hierher(c) { auf(c); if (!visible(c)) { c.tags = tagset[seltags]; arrange(); } focus(c); }

/* Mit Strg+Alt+G freigegeben: dieses Fenster holt sich die Tasten nicht von selbst zurueck, nur weil
 * die Maus noch darueber liegt. Erst ein Klick, ein anderer Tag oder ein anderes Fenster aendert das. */
let frei = null;
export function focus(c) {
	frei = null;
	if (!c || !visible(c)) c = stack.find(visible) || null;
	if (sel && sel !== c && sel.blur) sel.blur();
	sel = c;
	if (c) stack = [c, ...stack.filter(x => x !== c)];
	for (const x of clients) x.el.classList.toggle("sel", x === c);
	restack();
	drawbar();
	if (c && !menu) c.focus();
}

/* Schwebt ein Fenster dieser Seite, bekommt es Titelleiste und Griffe (rahmen.js). Eine VM, deren dwm hier
 * mitmacht, hat das je Fenster selbst (vm.js). Als PC (alspc) hat keins einen Rahmen: der bliebe sonst dort stehen,
 * wo das Fenster vorher war, und laege als leuchtende Linie quer ueber dem Bild. */
const schwebt = c => visible(c) && !c.durchsichtig && !c.voll && (c.floating || !layout()[1]) && !pc?.c;
/* Ganz gross (Knopf, Doppelklick, Alt+Pfeil hoch, an den oberen Rand gezogen, Alt+Umschalt+M)? Wer es wissen will
 * (c.merkgross, eine VM), bekommt es nach jedem davon gesagt. gleichgross: so faengt es an, zurueck geht es wie sonst. */
export const istgross = c => !!c.max || klebt({ x: c.el.offsetLeft, y: c.el.offsetTop, w: c.el.offsetWidth, h: c.el.offsetHeight }, screen.clientWidth, screen.clientHeight, aussehen.luecke) === "oben";
const gemerkt = c => c?.merkgross?.(istgross(c));
export function gleichgross(c) {
	const W = screen.clientWidth, H = screen.clientHeight, w = Math.round(W * 0.6), h = Math.round(H * 0.6);
	if (W > 99 && H > 99) Object.assign(c, platz("oben", W, H, aussehen.luecke), { vor: { x: Math.round((W - w) / 2), y: Math.round((H - h) / 2), w, h } });
}
/* Ganz gross und zurueck: der Knopf in der Titelleiste, ein Doppelklick darauf, oder ein Programm in Alpine will es */
const lage = c => ({ x: c.el.offsetLeft, y: c.el.offsetTop, w: c.el.offsetWidth, h: c.el.offsetHeight });
const setz = (c, r) => { Object.assign(c, r); place(c); raender(); };
export function gross(c) {
	if (!schwebt(c)) { c.max = !c.max; arrange(); }
	else if (c.vor) { const v = c.vor; c.vor = null; setz(c, v); }
	else { c.vor = lage(c); const g = aussehen.luecke; setz(c, { x: g, y: TITEL + g, w: screen.clientWidth - 2 * g, h: screen.clientHeight - TITEL - 2 * g }); }
	focus(c);
	gemerkt(c);
}
function raender() {
	for (const c of clients) {
		if (!schwebt(c)) { c.fr?.weg(); c.fr = null; continue; }
		if (!c.fr) {
			c.fr = rahmen({ flaeche: () => screen, lage: () => lage(c),
				start: () => { c.max = false; focus(c); }, vorn: () => focus(c), vorher: () => { const v = c.vor; c.vor = null; return v; },
				live: (r, art) => { setz(c, r); if (held && art === "zug") held.w = { c }; },
				ende: (r, art, rand) => { if (!r) return; const v = lage(c); setz(c, r); if (rand) c.vor = c.vorzug || v; c.vorzug = null; if (art === "zug") gemerkt(c); },
				gross: () => gross(c),
				klein: () => klein(c),
				rast: c.oben ? null : () => { c.floating = false; if (!layout()[1]) setlayout(0); arrange(); focus(c); },
				zu: () => (c.weg || c.kill)(), menue: e => context({ c, title: c.title }, e) }, () => aussehen.luecke);
			screen.append(c.fr.el);
		}
		c.fr.leg(lage(c), { titel: true, aktiv: c === sel, text: c.title, vm: c.vm });
		c.fr.el.style.zIndex = c.el.style.zIndex;
	}
}
function restack() {
	/* schwebende Fenster oben, darin und darunter nach Fokus. Ein ganz grosses liegt nur vorn, solange es das aktive ist:
	 * sonst ginge, was man danach oeffnet (die VM-Uebersicht), unsichtbar dahinter auf, und nur sein Schild waere da. */
	const vorn = stack.find(visible), frei = !layout()[1];
	stack.forEach((c, i) => {
		const riesig = visible(c) && istgross(c);
		c.el.style.zIndex = (c.oben && !riesig ? 380 : c.voll ? 340 : riesig ? (c === vorn ? 300 : frei ? 200 : 100) : c.floating || frei ? 200 : 100) - i;
	});
	raender();
}

/* ── Anordnen ── */
function arrange() {
	for (const c of clients) if (c.where) c.tags = c.where(clients);
	if (pc?.c) {                              /* eine VM als PC: nur sie, und sie bekommt alles */
		for (const c of clients) c.el.hidden = c !== pc.c;
		leer.hidden = true;
		resize(pc.c, 0, 0, screen.clientWidth, screen.clientHeight);
		return raender();
	}
	for (const c of clients) c.el.hidden = !visible(c);
	if (layout()[1]) layout()[1]();
	for (const c of clients) if (visible(c) && (c.floating || !layout()[1])) {
		/* Das dwm einer VM braucht immer den ganzen Platz, schweben tun ihre Fenster einzeln */
		if (c.durchsichtig) resize(c, 0, 0, screen.clientWidth, screen.clientHeight); else place(c);
	}
	for (const c of clients) if (visible(c) && c.max) { const t = schwebt(c) ? TITEL : 0; resize(c, 0, t, screen.clientWidth, screen.clientHeight - t); }
	for (const c of clients) if (visible(c) && c.voll) resize(c, 0, 0, screen.clientWidth, screen.clientHeight);
	restack();
	drawbar();
	for (const c of clients) if (c.on) visible(c) ? c.on(tagset[seltags] & c.tags) : c.off();
	const i = Math.log2(tagset[seltags]);
	leer.hidden = windows(i).some(w => !w.mini);
	leer.classList.toggle("over", clients.some(visible));
	if (!leer.hidden && leer.fill) leer.fill(i);
}
/* Steht auf einem leeren Desktop, gefuellt wird es in vm.js (fill) */
export const leer = document.createElement("div");
leer.hidden = true;
screen.append(leer);

function resize(c, x, y, w, h) {
	Object.assign(c.el.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
	c.bewegt?.();
}

function place(c) {
	const W = screen.clientWidth, H = screen.clientHeight;
	c.w = Math.min(c.w || Math.round(W * 0.6), W);
	c.h = Math.min(c.h || Math.round(H * 0.6), H);
	c.x = Math.max(60 - c.w, Math.min(c.x ?? Math.round((W - c.w) / 2), W - 60));
	c.y = Math.max(TITEL, Math.min(c.y ?? Math.round((H - c.h) / 2), H - 30));
	resize(c, c.x, c.y, c.w, c.h);
}

function tile() {
	const cs = tiled(), n = cs.length, W = screen.clientWidth, H = screen.clientHeight, g = aussehen.luecke;
	const mw = n > nmaster ? (nmaster ? Math.round((W - g) * mfact) : 0) : W - g;
	let my = g, ty = g;
	cs.forEach((c, i) => {
		if (i < nmaster) {
			const h = Math.round((H - my) / (Math.min(n, nmaster) - i)) - g;
			leg(c, g, my, mw - g, h);
			my += h + g;
		} else {
			const h = Math.round((H - ty) / (n - i)) - g;
			leg(c, mw + g, ty, W - mw - 2 * g, h);
			ty += h + g;
		}
	});
}
/* Eine VM, deren dwm hier mitmacht, laesst selbst Luecken um ihre Fenster: sie bekommt den Platz dazu */
function leg(c, x, y, w, h) { const g = c.durchsichtig ? aussehen.luecke : 0; resize(c, x - g, y - g, w + 2 * g, h + 2 * g); }

function monocle() {
	const g = aussehen.luecke;
	for (const c of tiled()) leg(c, g, g, screen.clientWidth - 2 * g, screen.clientHeight - 2 * g);
}

/* ── Leiste ── */
/* Alles weg ausser den Symbolen: sie bleiben stehen, sonst verloere die Maus darauf dauernd den Halt. Wo sie stehen,
 * regelt term.css (order). */
function leeren() { for (const k of [...bar.children]) if (k !== leiste) k.remove(); }
/* Ein Symbol in der Leiste. s: { bild() SVG-Inhalt oder "" (dann ist es nicht da), tipp() [[Was, Wert] ...] beim
 * Drueberfahren, tafel() { titel, el, neu() } beim Klick }. Nochmal rufen: neu zeichnen. */
export function symbol(name, s = symbole.get(name).s) {
	let k = symbole.get(name);
	if (!k) {
		const b = document.createElement("button");
		k = { b, s };
		symbole.set(name, k);
		b.type = "button";
		b.tabIndex = -1;
		b.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"></svg>`;
		b.onpointerdown = e => { e.preventDefault(); e.stopPropagation(); if (!e.button) { const war = popup?.von === b; schliess(); if (!war) tafel(b, s.tafel()); } };
		b.onpointerenter = e => { if (e.pointerType === "mouse") tippe(k); };
		b.onpointerleave = () => tippe(null);
		leiste.append(b);
	}
	const bild = s.bild();
	if (k.bild !== bild) { k.bild = bild; k.b.firstChild.innerHTML = bild; k.b.hidden = !bild; }
	const text = s.tipp().map(([a, w]) => w ? (a ? a + ": " : "") + w : a).join(", ");
	if (k.text !== text) { k.b.ariaLabel = k.text = text; if (tipp.k === k) tippe(k); }
	if (popup?.von === k.b) popup.neu?.();
}
/* Was beim Drueberfahren steht */
const tipp = document.createElement("div");
tipp.className = "blase";
tipp.hidden = true;
wm.append(tipp);
function tippe(k) {
	tipp.k = k;
	tipp.hidden = !k || !!popup;
	if (tipp.hidden) return;
	tipp.replaceChildren(...k.s.tipp().map(([a, w]) => { const z = document.createElement("div"); el("", a, z); if (w) el("wert", w, z); return z; }));
	unter(tipp, k.b);
}
/* e unter das Symbol b haengen, rechtsbuendig, aber nie ueber den Rand hinaus */
function unter(e, b) {
	const w = wm.getBoundingClientRect(), r = b.getBoundingClientRect();
	e.style.left = Math.max(4, Math.min(r.right - w.left - e.offsetWidth + 6, w.width - e.offsetWidth - 8)) + "px";
	e.style.top = bar.offsetHeight + 3 + "px";
}
/* Die Tafel zu einem Symbol: Regler und Schalter. Bleibt offen, bis man daneben klickt, Esc drueckt oder nochmal auf das Symbol. */
function tafel(b, { titel, el: inhalt, neu }) {
	popup = document.createElement("div");
	popup.className = "popup tafel";
	popup.von = b;
	popup.neu = neu;
	popup.setAttribute("role", "dialog");
	popup.ariaLabel = titel;
	el("head", titel, popup);
	popup.append(inhalt);
	tippe(null);
	wm.append(popup);
	unter(popup, b);
	popup.onkeydown = e => { e.stopPropagation(); if (e.key === "Escape") { schliess(); focus(sel); } };
	const weg = e => { if (!popup?.contains(e.target) && e.target.closest?.("button") !== b) { schliess(); removeEventListener("pointerdown", weg, true); } };
	addEventListener("pointerdown", weg, true);
}
export function schliess() { popup?.remove(); popup = null; }
function drawbar() {
	if (menu) return;
	const n = clients.filter(visible).length, now = tagset[seltags], i = Math.log2(now);
	leeren();
	tags.forEach((t, i) => {
		const on = now & 1 << i, used = windows(i).length;
		if (i >= always && !used && !on && !ghost && !names[i]) return;
		const b = el("tag" + (on ? " on" : ""), names[i] ? i + 1 + " " : t, bar);
		if (names[i]) { b.append(names[i].picture()); el("vmname", names[i].name, b); b.title = names[i].name; }
		b.dataset.i = i;
		if (used) b.classList.add(on && sel && sel.tags & 1 << i ? "full" : "some");
	});
	el("layout", layout() === layouts[2] && n ? `[${n}]` : layout()[0], bar);
	/* Jedes Fenster dieses Desktops bekommt sein Schild: Klick holt es nach vorn,
	 * Rechtsklick oeffnet das Menue, und man kann es auf einen anderen Desktop ziehen. */
	chips = now & now - 1 ? clients.filter(hier).map(c => ({ c, title: c.title, active: true, mini: c.mini })) : windows(i);
	/* Gehoert es zu einer VM (c.vm), steht ihr Logo davor, und beim Drueberfahren ihr Name */
	chips.forEach((w, k) => {
		const s = el("name" + (w.mini ? " mini" : w.c === sel && w.active ? " on" : ""), (w.mini ? "▁ " : w.floating ? "□ " : "") + w.title, bar);
		s.dataset.k = k;
		if (w.c.vm) { s.prepend(logo(w.c.vm)); s.title = w.c.vm.name === w.title ? w.title : t`${w.title} · läuft in „${w.c.vm.name}“`; }
	});
	if (!chips.length) el("name", "", bar);
	/* Hinweise und Werte der VM, dahinter Datum und Uhrzeit als eigene Teile: ein Klick darauf oeffnet ihre Einstellungen */
	const { uhr: jetzt, werte, netz, ...rest } = texts, oben = aussehen.anzeige === "oben";
	const text = [...Object.values(rest), !aussehen.symbole && netz, ...(oben && !aussehen.symbole ? werteliste() : [])].filter(Boolean).join(" | ");
	el("status", text + (text && oben && jetzt ? " |" : ""), bar);
	if (oben) bar.append(uhrteile.datum, uhrteile.zeit);
	anzeigezeile();
	el("menu", t("Menü"), bar).title = t("Programme (Alt+P)");
	el(groesse ? "full on" : "full", "⛶", bar).title = groesse === "schirm" ? t("Zurück zur normalen Größe (Alt+Umschalt+F)")
		: groesse ? t("Jetzt der ganze Bildschirm (Alt+Umschalt+F), nochmal: normale Größe") : t("Terminal so groß wie die Seite (Alt+Umschalt+F), nochmal: ganzer Bildschirm");
}

/* Die Namen davor kommen aus der VM, auf Deutsch ("Platte 3G/10G"): hier uebersetzt */
const werteliste = () => (texts.werte || "").split("|").map(x => x.trim()).filter(x => x && aussehen[WERTE[x.split(" ")[0]]] !== false).map(x => x.replace(/^\S+/, w => wort(w)));
/* Die Anzeige als eigene Zeile unten (aussehen.anzeige links oder rechts) */
function anzeigezeile() {
	const da = [texts.uhr, ...werteliste()].filter(Boolean);
	zeile.textContent = da.join(" | ");
	zeile.className = aussehen.anzeige;
	zeile.hidden = !["links", "rechts"].includes(aussehen.anzeige) || !da.length;
}

export function settitle(c, text) { c.title = text; if (c.fr) raender(); if (c === sel) drawbar(); }
export function status(part, text) {
	if (texts[part] === text) return;
	texts[part] = text;
	drawbar();
}

/* ── Funktionen fuer keys und buttons ── */
export function view(ui) {
	if (ui !== tagset[seltags]) { seltags ^= 1; tagset[seltags] = ui; }
	arrange();
	focus(null);
	sessionStorage.glappaDesktop = ui;        /* nach F5 wieder hier */
}
function toggleview(ui) {
	if (!(tagset[seltags] ^ ui)) return;
	tagset[seltags] ^= ui;
	arrange();
	focus(sel);
}
function tag(ui) {
	if (!sel) return;
	send({ c: sel }, ui);
}
/* Fenster auf einen anderen Tag legen. Man bleibt, wo man ist, wie bei dwm. */
function send({ c, id }, ui) {
	if (c.move) return c.move(id, ui);
	c.tags = ui;
	arrange();
	focus(null);
}
function pick(w) { if (!w) return focusstack(+1); auf(w.c); if (w.c.pick) w.c.pick(w.id); focus(w.c); }
function focusstack(d) {
	const cs = clients.filter(visible);
	if (cs.length) focus(cs[(cs.indexOf(sel) + d + cs.length) % cs.length]);
}
function zoom() {
	const cs = tiled();
	const c = sel === cs[0] ? cs[1] : sel;
	if (!c || c.floating) return;
	clients = [c, ...clients.filter(x => x !== c)];
	arrange();
	focus(c);
}
function setlayout(i) {
	if (i === undefined) sellt ^= 1;
	else if (layouts[i] !== lt[sellt]) { sellt ^= 1; lt[sellt] = layouts[i]; }
	const k = anordnung();
	localStorage.setItem("glappaAnordnung", k === 1 ? "1" : "0");
	for (const c of clients) c.lay?.(k);      /* die dwm in den VMs machen mit */
	arrange();
}
/* 0 kacheln, 1 schweben, 2 eins gross. Hat es jemand in einer VM umgeschaltet (Alt+F), zieht die Seite nach. */
export const anordnung = () => layouts.indexOf(layout());
export function anordnen(k) { if (k !== anordnung()) setlayout(k); }
function incnmaster(d) { nmaster = Math.max(0, nmaster + d); arrange(); }
function setmfact(d) { mfact = Math.min(0.9, Math.max(0.1, mfact + d)); arrange(); }
function togglefloating() { if (sel) { sel.floating = !sel.floating; arrange(); focus(sel); } }
/* ── Eine VM als PC benutzen: echtes Vollbild, und alle Tasten gehen an sie, auch Alt+Tab und die Windows-Taste (das
 * erlauben Chrome und Edge, navigator.keyboard.lock). Faehrt man oben an den Rand, kommt eine kleine Leiste.
 * c: dieses Fenster fuellt allein den Monitor. null: die Leiste bleibt, fuer VMs, deren dwm sie braucht.
 * name, knoepfe [[Text, Funktion] ...]: die Leiste am Rand. ende(): man ist wieder draussen. ── */
let pc = null;
export async function alspc(c, name, knoepfe, ende) {
	raus();
	const rand = document.createElement("div"), p = pc = { c, ende, rand };
	rand.className = "pcleiste";
	el("", name, rand);
	for (const [t, fn] of [...knoepfe, [() => wort("Zurück ins Fenster"), () => raus()]]) {
		const b = document.createElement("button");
		b.type = "button";
		b.tabIndex = -1;
		b.textContent = typeof t === "function" ? t() : t;
		b.onclick = () => { fn(); if (typeof t === "function") b.textContent = t(); if (pc === p) focus(c || sel); };
		b.onpointerdown = e => e.preventDefault();   /* der Fokus bleibt in der VM */
		rand.append(b);
	}
	wm.append(rand);
	document.body.classList.add("wmpc");
	document.body.classList.toggle("wmsolo", !!c);
	const zeig = ms => { rand.classList.add("da"); clearTimeout(p.t); p.t = setTimeout(() => rand.matches(":hover") ? zeig(600) : rand.classList.remove("da"), ms); };
	p.maus = e => { if (e.clientY < 3 && c) p.warte ||= setTimeout(() => zeig(1200), 250); else if (e.clientY > 3) { clearTimeout(p.warte); p.warte = 0; } };
	addEventListener("pointermove", p.maus, true);
	arrange();
	if (c) focus(c);
	zeig(4500);
	try {
		await wm.requestFullscreen({ navigationUI: "hide" });
		if (pc !== p) return;
		await navigator.keyboard?.lock?.();
	} catch { /* ohne Vollbild fuellt sie wenigstens das Fenster des Browsers */ }
}
export function raus() {
	const p = pc;
	if (!p) return;
	pc = null;
	removeEventListener("pointermove", p.maus, true);
	clearTimeout(p.t);
	p.rand.remove();
	document.body.classList.remove("wmpc", "wmsolo");
	navigator.keyboard?.unlock?.();
	if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
	arrange();
	p.ende();
	focus(p.c || sel);
}
document.addEventListener("fullscreenchange", () => {
	if (document.fullscreenElement) return;
	raus();
	if (groesse === "schirm") stelle("");   /* mit Esc hinaus */
});
function togglebar() { bar.hidden = !bar.hidden; arrange(); }
/* Zwei Groessen ueber die normale hinaus, der Knopf ⛶ geht reihum:
 *  seite   das Terminal fuellt die Seite, der Browser bleibt ein Fenster
 *  schirm  das echte Vollbild, und darin gehoeren alle Tasten der VM, auch Strg+W, Strg+T, Alt+Tab und die Windows-Taste
 *          (Chrome und Edge, navigator.keyboard.lock). Esc gedrueckt halten geht immer hinaus. */
let groesse = "";
function stelle(neu) {
	if (pc) raus();
	const vorher = groesse;
	groesse = neu;
	document.body.classList.toggle("wmfull", !!neu);
	if (neu === "schirm") document.documentElement.requestFullscreen({ navigationUI: "hide" }).then(() => navigator.keyboard?.lock?.()).catch(() => {});   /* sonst wenigstens die ganze Seite */
	else if (vorher === "schirm") { navigator.keyboard?.unlock?.(); if (document.fullscreenElement) document.exitFullscreen().catch(() => {}); }
	arrange();
}
function fullscreen() { if (pc) raus(); else stelle(groesse === "schirm" ? "" : groesse ? "schirm" : "seite"); }
/* ── Strg+W ──
 * In einem gewoehnlichen Tab gehoert es dem Browser, die Seite bekommt das Druecken nie zu sehen. Damit es nicht aus
 * Versehen alles schliesst, waehrend man in einer VM tippt, fragt der Browser dann nach. Bleibt man, bekommt die VM ihr
 * Strg+W (c.strgw), und wir sagen, wie es ohne Nachfrage geht: in Chrome und Edge im Vollbild oder als App. Firefox laesst
 * Strg+W keiner Seite (reserved="true"), auch nicht im Vollbild: dort faengt es das Hilfsprogramm ab (fang.js, Windows und Linux),
 * dann kommt diese Nachfrage gar nicht erst, und das Loslassen unten zaehlt nicht (gefangen), sonst bekaeme die VM es zweimal.
 * Angeheftete Tabs schliesst Firefox mit Strg+W nicht. Die Seite sieht dann nur, wie W bei gedrueckter Strg-Taste losgelassen
 * wird, ohne dass es gedrueckt wurde: das ist das geschluckte Strg+W, die VM bekommt es gleich. Ist im Fenster noch ein Tab, der
 * nicht angeheftet ist, springt Firefox stattdessen dorthin. */
let strg = false, wunten = false, geschickt = 0, app = null, gefangen = () => false;
export const faengt = f => { gefangen = f; };
const firefox = /Firefox\//.test(navigator.userAgent);
for (const t of ["keydown", "keyup"]) addEventListener(t, e => {
	strg = e.key === "Control" ? t === "keydown" : e.ctrlKey;
	if (e.key?.toLowerCase() !== "w") return;   /* der Buchstabe, nicht die Stelle: so sucht auch der Browser (AZERTY) */
	if (t === "keydown") return void (wunten = true);
	if (!wunten && e.ctrlKey && !e.shiftKey && !e.altKey && !e.metaKey && sel?.strgw && darin(sel) && !gefangen()) strgw(sel);
	wunten = false;
}, true);
addEventListener("blur", () => strg = wunten = false);
/* hoechstens einmal je Druck: nach der Nachfrage kann auch noch das Loslassen kommen */
function strgw(c) { if (performance.now() - geschickt > 1500) { geschickt = performance.now(); c.strgw(); } }
addEventListener("beforeinstallprompt", e => { e.preventDefault(); app = e; apps["als-app"] = installieren; });
addEventListener("appinstalled", () => { app = null; delete apps["als-app"]; });
async function installieren() { const a = app; app = null; delete apps["als-app"]; await a.prompt(); }
addEventListener("beforeunload", e => {
	const c = sel;
	if (!strg || !c?.strgw || !darin(c)) return;
	e.preventDefault();
	setTimeout(() => {                        /* laeuft nur, wenn man geblieben ist */
		strgw(c);
		if (firefox) hinweis(t("Strg+W gehört in Firefox dem Browser, keine Webseite kommt daran. Unter Windows und Linux (X11) fängt es das Hilfsprogramm für die VM ab, "
			+ "dazu Strg+T und Strg+N, unter Windows im Vollbild auch Alt+Tab und die Windows-Taste."), [t("Hilfsprogramm einrichten"), () => spawn("vm-neu")]);
		else hinweis(t("Strg+W gehört hier eigentlich dem Browser. Im Vollbild oder als App geht es ohne Nachfrage an die VM."), [t("Vollbild"), () => groesse === "schirm" || stelle("schirm")], ...(app ? [[t("Als App"), installieren]] : []));
	}, 400);
});
function togglemax() { if (sel) { sel.max = !sel.max; arrange(); focus(sel); gemerkt(sel); } }
/* Alt+Pfeil (rahmen.js kante): an die Seite, ganz gross, zurueck. Ein Fenster aus den Kacheln schwebt dafuer,
 * Alt+Pfeil runter legt es wieder hinein. Eine VM gibt es an ihr Fenster weiter, das gerade vorn ist. */
function andocken(pfeil) {
	const c = sel;
	if (!c || c.kante) return c?.kante(pfeil);
	if (c.durchsichtig) return;
	const kachel = !c.floating && layout()[1], r = { x: c.el.offsetLeft, y: c.el.offsetTop, w: c.el.offsetWidth, h: c.el.offsetHeight };
	const k = kante(pfeil, r, kachel ? null : c.vor, screen.clientWidth, screen.clientHeight, aussehen.luecke);
	if (k) { Object.assign(c, k.r, { vor: kachel ? null : k.vor, max: false, floating: c.floating || !!kachel }); }
	else if (pfeil === "unten" && c.floating && layout()[1] && !c.oben) c.floating = false;
	else return pfeil === "unten" && schwebt(c) && klein(c);   /* noch weiter nach unten: weg, wie bei Windows */
	arrange();
	focus(c);
	gemerkt(c);
}
function killclient() { if (sel && sel.kill) sel.kill(); }
/* Wie bei dwm: noch ein Terminal, gleich hier daneben */
function term() { spawn({ vm: "add-shell", "vm-shell": "add-shell", "vm-fenster": "add-shell" }[sel?.name] || "terminal"); }
/* Eine Groesse fuer alle Terminals, auch die in Glappa-Linux (ansicht.js reicht sie weiter) */
export function setfont(d) {
	font = Math.min(30, Math.max(9, font + d));
	localStorage.setItem("glappaTermFont", font);
	wm.style.setProperty("--font", font + "px");
	dispatchEvent(new Event("wmfont"));
}
/* Nur dieses Fenster: d Stufen groesser oder kleiner, 0 setzt zurueck. Wer seinen Inhalt
 * selbst vergroessert (Desktops), bringt ein eigenes zoom(d) mit. */
function zoomwin(c, d) {
	if (c.zoom) return c.zoom(d);
	c.px = d && Math.min(48, Math.max(7, (c.px || font) + d));
	c.el.style.setProperty("--font", c.px ? c.px + "px" : "");
	dispatchEvent(new Event("wmfont"));
}
/* Lupe fuer einen Bildschirm in einem Fenster: fit(z) stellt die Groesse von box ein,
 * der Ausschnitt folgt der Maus. Gemerkt wird sie je Schluessel, also je Desktop. */
export function lupe(c, box, fit, key = () => 0) {
	const z = {};
	let fx = 0.5, fy = 0.5;
	const move = () => {
		const { clientWidth: w, clientHeight: h } = c.el, at = (b, w, f) => (w - b) * (b > w ? f : 0.5) + "px";
		box.style.left = at(box.offsetWidth, w, fx);
		box.style.top = at(box.offsetHeight, h, fy);
	};
	c.zoom = d => { const k = key(); z[k] = d ? Math.min(6, Math.max(1, (z[k] || 1) * 1.15 ** d)) : 1; c.refit(); };
	c.refit = () => { fit(z[key()] || 1); move(); };
	c.el.addEventListener("pointermove", e => {
		const r = c.el.getBoundingClientRect();
		[fx, fy] = [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height];
		move();
	});
}
export function spawn(name, arg) { return apps[name](arg); }

function drag(e, fn) {
	const c = sel, x = e.clientX, y = e.clientY;
	if (!c) return;
	if (!c.floating && layout()[1]) {         /* aus der Kachel loesen, wo sie gerade liegt */
		Object.assign(c, { x: c.el.offsetLeft, y: c.el.offsetTop, w: c.el.offsetWidth, h: c.el.offsetHeight, floating: true });
		arrange();
	}
	place(c);
	const o = { x: c.x, y: c.y, w: c.w, h: c.h };
	let bild = 0, zuletzt;                    /* hoechstens einmal je Bild, wie in rahmen.js */
	const move = e => { zuletzt = e; bild ||= requestAnimationFrame(() => { bild = 0; fn(c, o, zuletzt.clientX - x, zuletzt.clientY - y); place(c); raender(); }); };
	screen.setPointerCapture(e.pointerId);    /* auch ausserhalb des Browsers loslassen koennen */
	addEventListener("pointermove", move);
	addEventListener("pointerup", () => removeEventListener("pointermove", move), { once: true });
}
function movemouse(_, e) { drag(e, (c, o, dx, dy) => { c.x = o.x + dx; c.y = o.y + dy; }); }
function resizemouse(_, e) { drag(e, (c, o, dx, dy) => { c.w = Math.max(160, o.w + dx); c.h = Math.max(80, o.h + dy); }); }

/* ── Rechtsklick in der Leiste: was man mit dem Fenster dort machen kann ──
 * on: ein Tag (Bitmaske) oder ein Schild. options(w) liefert eigene Eintraege dazu. */
let popup = null;
function context(on, e) {
	const here = typeof on === "number" ? on : tagset[seltags], i = Math.log2(here), all = windows(i);
	const w = typeof on === "number" ? all.find(w => w.c === sel && w.active) || all.find(w => w.active) || all[0] : on || chips[0], c = w && w.c;
	const act = fn => () => { if (here !== tagset[seltags]) view(here); if (c) pick(w); fn(); };
	const items = [
		...(here !== tagset[seltags] ? [[t("Anzeigen"), () => view(here)], [t("Dazu einblenden"), () => toggleview(here)]] : []),
		...(typeof on === "number" ? all.filter(x => x !== w).map(x => ["→ " + x.title, () => { view(here); pick(x); }]) : []),
		...(c ? [
			...(c.options ? c.options(w, act) : []),
			...(c.klein || c.durchsichtig ? [] : [c.mini ? [t("Wiederherstellen"), () => pick(w)] : [t("Minimieren"), () => klein(c)]]),
			...(c.lay ? [] : [[c.max ? t("Nicht mehr maximieren") : t("Maximieren"), act(togglemax)], [c.floating ? t("Einrasten (kacheln)") : t("Schweben lassen"), act(togglefloating)]]),
			...(c.selbst ? [] : [[t("Größer"), act(() => zoomwin(c, 2))], [t("Kleiner"), act(() => zoomwin(c, -2))], [t("Normale Größe"), act(() => zoomwin(c, 0))]]),
			...(typeof on === "number" && all.length > 1 && all.every(x => x.c.zu) ? [[t("Alle hier schließen"), () => all.forEach((x, k) => setTimeout(() => x.c.zu(x.id), k * 200))]] : []),
			[t("Auf leeren Desktop legen"), () => { const to = freetag(); send(w, to); view(to); }],
			/* auf einen der Desktops, die oben in der Leiste stehen (wie das Ziehen des Schildes auf eine Zahl) */
			...tags.map((_, k) => k).filter(k => !(here & 1 << k) && (k < always || windows(k).length || names[k]))
				.map(k => [t`Auf Desktop ${k + 1}` + (names[k] ? " (" + names[k].name + ")" : ""), () => send(w, 1 << k)]),
		] : []),
		[t("Neue Shell"), () => { if (here !== tagset[seltags]) view(here); term(); }],
		...(c && c.kill && !c.options ? [[t("Beenden"), () => c.kill()]] : []),
	];
	popmenu(w ? w.title : names[i] ? names[i].name : t("Leerer Desktop"), items, e);
}
/* Eine Meldung oben in der Mitte, wenn etwas nicht ging: verschwindet nach ein paar Sekunden oder per Klick.
 * knoepfe: [Text, Funktion], etwa wohin man stattdessen kann. */
let meldung = null;
export function hinweis(text, ...knoepfe) {
	meldung?.remove();
	const m = meldung = document.createElement("div");
	m.className = "hinweis";
	m.setAttribute("role", "alert");
	el("", text, m);
	for (const [t, fn] of knoepfe) { const b = document.createElement("button"); b.textContent = t; b.onclick = () => { m.remove(); fn(); }; m.append(b); }
	m.onclick = e => { if (e.target === m || e.target.tagName === "SPAN") m.remove(); };
	wm.append(m);
	setTimeout(() => m.remove(), knoepfe.length ? 20000 : 7000);   /* mit Knopf laenger: erst lesen, dann druecken */
}
/* Menue mit Eintraegen [Text, Funktion], aufgeklappt an der Maus. Ohne Funktion: Zwischenueberschrift. */
export function popmenu(head, items, e) {
	close();
	popup = document.createElement("div");
	popup.className = "popup";
	popup.setAttribute("role", "menu");
	el("head", head, popup);
	for (const [text, fn] of items) {
		if (!fn) { el("teil", text, popup); continue; }
		const b = document.createElement("button");
		b.setAttribute("role", "menuitem");
		b.textContent = text;
		b.onclick = () => { close(); fn(); focus(sel); };
		popup.append(b);
	}
	wm.append(popup);
	const r = wm.getBoundingClientRect();
	popup.style.left = Math.max(0, Math.min(e.clientX - r.left, r.width - popup.offsetWidth - 4)) + "px";
	popup.style.top = Math.max(0, Math.min(Math.max(bar.offsetHeight, e.clientY - r.top), r.height - popup.offsetHeight - 4)) + "px";
	popup.querySelector("button").focus();
	function close() { if (popup) { popup.remove(); popup = null; } }
	popup.onkeydown = e => {
		const b = [...popup.querySelectorAll("button")], at = b.indexOf(document.activeElement);
		if (e.key === "Escape") { close(); focus(sel); }
		else if (e.key === "ArrowDown") b[(at + 1) % b.length].focus();
		else if (e.key === "ArrowUp") b[(at - 1 + b.length) % b.length].focus();
		else return;
		e.preventDefault();
		e.stopPropagation();
	};
	addEventListener("pointerdown", e => { if (popup && !popup.contains(e.target)) close(); }, { once: true, capture: true });
}

/* ── Fenster ziehen: am Schild in der Leiste oder aus dem Fenster heraus, und auf einem
 * Desktop in der Leiste fallen lassen. Waehrenddessen stehen dort alle neun. ── */
let held = null, ghost = null;
/* Beim Ziehen aus einer VM heraus legt noVNC eine unsichtbare Flaeche ueber alles: durch sie hindurchsehen */
const under = e => document.elementsFromPoint(e.clientX, e.clientY).find(x => x.id !== "noVNC_mouse_capture_elem");
function dragstart(e) {
	if (e.button || menu) return;
	const chip = e.target.dataset && e.target.dataset.k !== undefined && e.target.parentNode === bar && chips[e.target.dataset.k];
	const win = e.target.closest(".win"), tag = +(e.target.closest("#bar .tag")?.dataset.i ?? -1);
	/* Am Namen der VM (oder der Zahl) gezogen: alles, was auf diesem Desktop liegt, zieht um */
	if (tag >= 0 && (windows(tag).length || names[tag])) return held = { w: { tag }, chip: true, x: e.clientX, y: e.clientY, von: 1 << tag };
	/* Die Titelleiste eines schwebenden Fensters (rahmen.js) liegt neben ihm, nicht in ihm: auch an ihr kann man es auf einen Desktop ziehen */
	const titel = !win && e.target.closest?.(".fr-titel"), an = titel && clients.find(c => c.fr?.el.contains(titel));
	held = chip || win || an ? { w: { ...(chip || { c: win ? win.client : an }) }, chip, x: e.clientX, y: e.clientY, von: tagset[seltags] } : null;
}
addEventListener("pointermove", e => {
	if (!held) return;
	if (!(e.buttons & 1)) return dragend();
	const far = Math.hypot(e.clientX - held.x, e.clientY - held.y) > 8;
	if (!ghost && far && (held.chip || bar.contains(under(e)))) {
		if (held.w.tag >= 0) return geist(names[held.w.tag]?.name || t`Desktop ${held.w.tag + 1}`);
		const { c, id, title } = held.w, inner = c.wins && c.wins(Math.log2(tagset[seltags])).find(w => id ? w.id === id : w.active);
		if (c.wins && !inner) return held = null;   /* leerer Desktop, da gibt es nichts zu ziehen */
		if (inner) held.w.id = inner.id;      /* welches es ist, jetzt festhalten: gleich ist vielleicht ein anderes aktiv */
		geist(title || (inner ? inner.title : c.title));
	}
	if (!ghost) return;
	ghost.style.left = e.clientX + 12 + "px";
	ghost.style.top = e.clientY + 10 + "px";
	const t = under(e)?.closest(".tag");
	for (const b of bar.querySelectorAll(".tag")) b.classList.toggle("drop", b === t);
	/* Kurz auf der Zahl bleiben: dann geht dieser Desktop auf, und man kann auch dort loslassen */
	if (held.ueber !== t?.dataset.i) {
		held.ueber = t?.dataset.i;
		clearTimeout(held.warte);
		if (t && 1 << t.dataset.i !== tagset[seltags]) held.warte = setTimeout(ui => ghost && view(ui), 550, 1 << t.dataset.i);
	}
});
function geist(text) {
	ghost = document.createElement("div");
	ghost.className = "ghost";
	ghost.textContent = text;
	wm.append(ghost);
	drawbar();
}
function dragend(e) {
	const w = held && held.w, von = held && held.von, t = ghost && e && under(e)?.closest("#bar .tag");
	clearTimeout(held?.warte);
	held = null;
	if (!ghost) return;
	ghost.remove();
	ghost = null;
	const ziel = t ? 1 << t.dataset.i : e ? tagset[seltags] : von;   /* auf einer Zahl, oder auf dem Desktop, der dabei aufging */
	if (ziel !== von && w.tag >= 0) {
		const alle = windows(w.tag);
		for (const c of clients) c.umzug?.(w.tag, Math.log2(ziel));
		for (const x of alle) send(x, ziel);
		view(ziel);
	}
	else if (ziel !== von) send(w, ziel);
	drawbar();
}
addEventListener("pointerup", dragend);
addEventListener("pointercancel", () => dragend());

/* ── Menue, nach dmenu: tippen filtert, Enter startet ── */
function dmenu() {
	let items, at = 0;
	const hidden = bar.hidden;
	menu = document.createElement("input");
	menu.setAttribute("aria-label", t("Programm starten"));
	const name = new Map(Object.keys(apps).map(a => [wort(a), a]));   /* angezeigter Name -> Programm */
	const list = document.createElement("span");
	list.className = "items";
	const draw = () => {
		const q = menu.value.trim().toLowerCase().split(" ")[0];
		const alle = [...name.keys(), ...programme.liste().filter(p => !apps[p] && !name.has(p))];
		/* Erst die Namen, dann die Suchwoerter: je erst, was so anfaengt, dann, was es nur enthaelt */
		const auch = vorn => !q ? [] : [...name].filter(([, a]) => [...beide(a), ...suchwoerter[a] || []].some(w => vorn ? w.startsWith(q) : q.length > 2 && w.indexOf(q) > 0)).map(([n]) => n);
		items = [...new Set([...alle.filter(a => a.startsWith(q)), ...auch(true), ...alle.filter(a => a.indexOf(q) > 0), ...auch(false)])].slice(0, 400);
		at = Math.max(0, Math.min(at, items.length - 1));
		list.textContent = "";
		items.forEach((a, i) => el("item" + (i === at ? " on" : "") + (name.has(a) ? "" : " vm"), a, list));
		if (list.children[at]) list.children[at].scrollIntoView({ block: "nearest", inline: "nearest" });
	};
	const close = run => {
		if (!menu) return;
		const rest = menu.value.trim().split(/\s+/).slice(1).join(" ");   /* "deckkraft 80": die 80 */
		menu = null;
		bar.hidden = hidden;
		arrange();
		focus(sel);
		const a = name.get(run) || (apps[run] ? run : null);
		if (a) spawn(a, mitwert.has(a) && rest ? rest : undefined);
		else if (run) programme.start(run);
	};
	bar.hidden = false;
	leeren();
	bar.append(menu, list);
	menu.oninput = () => { at = 0; draw(); };
	menu.onblur = () => setTimeout(close, 0);
	menu.onkeydown = e => {
		const k = e.key;
		if (k === "Escape") close();
		else if (k === "Enter") close(items[at] || menu.value.trim());   /* nichts passt: so, wie getippt, in der VM */
		else if (k === "ArrowRight" || k === "ArrowDown") { at++; draw(); }
		else if (k === "ArrowLeft" || k === "ArrowUp") { at--; draw(); }
		else if (k === "Tab") { menu.value = items[at] || menu.value; draw(); }
		else return;
		e.preventDefault();
	};
	list.onpointerdown = e => {
		e.preventDefault();
		if (e.target.className.startsWith("item ") || e.target.className === "item") close(e.target.textContent);
	};
	draw();
	menu.focus();
}

/* ── Ereignisse ── */
const mods = e => (e.altKey ? ALT : 0) | (e.shiftKey ? SHIFT : 0) | (e.ctrlKey ? CTRL : 0);

/* Alt allein gehoert der Seite: sonst klappt Firefox beim Loslassen seine Menueleiste auf und nimmt die Tasten
 * (das naechste Alt+P kaeme dann nicht an). AltGr ist eine andere Taste und bleibt, wie sie ist. */
for (const t of ["keydown", "keyup"]) addEventListener(t, e => { if (e.key === "Alt") e.preventDefault(); }, true);
addEventListener("keydown", e => {
	if (popup) return;
	/* Alt+1 bis 9 und Alt+P (ein Menue fuer Seite und VMs) gehoeren immer der Leiste. Macht das dwm der VM hier mit,
	 * auch Alt+B, Alt+Pfeile, Alt+Umschalt+N und die Schriftgroesse. */
	const unsere = e.altKey && !e.ctrlKey && (/^Digit[1-9]$/.test(e.code) || !e.shiftKey && e.code === "KeyP" || e.shiftKey && e.code === "KeyN" && !!sel?.lay || sel?.lay && !e.shiftKey && (e.code === "KeyB" || /^[+-]$/.test(e.key) || /^Arrow/.test(e.code)));
	/* An die VM gehen die Tasten nur, wenn man wirklich in ihr ist (sie hat den Fokus). Sonst gehoeren sie der
	 * Seite, auch wenn die VM zuletzt gewaehlt war: Alt+P soll dann das Menue hier oeffnen, nicht Firefox' eigenes. */
	const drin = sel && darin(sel);
	if (pc?.c && e.code === "KeyG" && mods(e) === (CTRL | ALT)) { e.preventDefault(); e.stopImmediatePropagation(); return raus(); }
	if (sel && sel.grab && drin && !(sel.grab !== "alles" && !pc?.c && unsere)) {
		if (e.code !== "KeyG" || mods(e) !== (CTRL | ALT)) return;
		e.preventDefault(); e.stopImmediatePropagation();
		const c = stack.find(c => visible(c) && !c.grab);   /* zum Nachbarn, sonst zu niemandem */
		if (c) return focus(c);
		sel.blur();
		frei = sel;
		sel = null;
		return drawbar();
	}
	const k = keys.find(k => k[0] === mods(e) && (k[1] === e.code || k[1] === e.key));
	/* Alt mit einem Buchstaben, den die Seite nicht kennt: nicht an Firefox' Menueleiste (Alt+E Bearbeiten, Alt+P Profile ...) */
	if (!k) return e.altKey && !e.ctrlKey && !e.metaKey && /^(Key|Digit)/.test(e.code) && !e.target.closest?.("input, textarea, [contenteditable]") && e.preventDefault();
	e.preventDefault();
	e.stopImmediatePropagation();
	if (!menu) k[2](k[3], e);
}, true);

/* Was in der Leiste angeklickt wurde: das ganze Schild, auch wenn die Maus auf Logo oder Name der VM darin steht */
const item = e => e.target.closest?.("#bar > *") || e.target;
const kind = e => String(item(e).className?.baseVal ?? item(e).className ?? "").split(" ")[0];
wm.addEventListener("pointerdown", e => {
	const win = e.target.closest(".win"), on = win ? "win" : kind(e), it = item(e);
	if (menu || e.target.closest(".popup")) return;
	dragstart(e);
	if (win && (win.client !== sel || sel.grab)) focus(win.client);
	const b = buttons.find(b => b[0] === on && b[1] === mods(e) && b[2] === e.button);
	if (!b) return;
	e.preventDefault();
	if (win) e.stopPropagation();
	b[3](b[4] !== null ? b[4] : on === "tag" ? 1 << it.dataset.i : chips[it.dataset.k], e);
}, true);
/* Rechtsklick auf die Anzeige: wo sie steht und was darin steht (ansicht.js) */
function anzeigemenu(e) { e.preventDefault(); popmenu(t("Anzeige"), anzeigeitems(mark), e); }
zeile.addEventListener("contextmenu", anzeigemenu);
bar.addEventListener("contextmenu", e => {
	if (!menu && e.target.closest(".status, .symbole")) return anzeigemenu(e);
	e.preventDefault();
	const on = kind(e), it = item(e);              /* Handy: lange druecken statt Rechtsklick */
	if (e.pointerType === "touch" && (on === "tag" || on === "name")) context(on === "tag" ? 1 << it.dataset.i : chips[it.dataset.k], e);
});
screen.addEventListener("contextmenu", e => {
	if (e.altKey) return e.preventDefault();
	const auf = e.target.closest("#screen > .leer, .vms, .blatt, .reiter, .aussehen");   /* auch die VM-Uebersicht und was sonst kein Terminal ist */
	if (e.defaultPrevented || menu || e.target !== screen && (!auf || e.target.closest("input, a, select, textarea") || getSelection().toString())) return;
	e.preventDefault();
	deskmenu(e);
});
/* ── Rechtsklick auf einen freien Desktop: was man hier machen kann. Wie es aussieht (Hintergrund,
 * Effekte) bringt ansicht.js ueber ondesk mit. ── */
let deskitems = () => [], anzeigeitems = () => [];
const mark = on => (on ? "✓ " : "\u2003 ");
export function ondesk(desk, anzeige) { deskitems = desk; anzeigeitems = anzeige; }
function deskmenu(e) {
	const i = Math.log2(tagset[seltags] & -tagset[seltags]), da = clients.find(c => visible(c) && c.start) || clients.find(c => c.start), now = layout();
	popmenu(t`Desktop ${i + 1}`, [
		[t("Neues Terminal"), term],
		...(da ? da.start() : []),
		[t("VM-Übersicht"), () => spawn("vm-übersicht")],
		[t("Programme … (Alt+P)"), dmenu],
		[t("Helfer"), () => spawn("helfer")],
		...deskitems(mark),
		[t("Anzeige: Uhr, RAM, Internet …"), () => queueMicrotask(() => anzeigemenu(e))],
		[t("Anordnung"), null],
		...layouts.map((l, k) => [mark(l === now) + t(["Kacheln", "Schwebend, frei verschieben", "Ein Fenster groß"][k]), () => setlayout(k)]),
		[t("Schrift größer (Alt++)"), () => setfont(+1)],
		[t("Schrift kleiner (Alt+-)"), () => setfont(-1)],
		[bar.hidden ? t("Leiste zeigen (Alt+B)") : t("Leiste ausblenden (Alt+B)"), togglebar],
		...(pc ? [[t("Vollbild beenden"), fullscreen]] : [
			[mark(groesse === "seite") + t("Terminal so groß wie die Seite"), () => stelle(groesse === "seite" ? "" : "seite")],
			[mark(groesse === "schirm") + t("Vollbild (alle Tasten an die VM)"), () => stelle(groesse === "schirm" ? "" : "schirm")],
		]),
		...(app ? [[t("Als App installieren (Strg+W geht dann an die VM)"), installieren]] : []),
	], e);
}
/* Strg+Mausrad (auf dem Touchpad: zwei Finger spreizen) vergroessert das Fenster unter der Maus */
let rolled = 0;
addEventListener("wheel", e => {
	const win = e.ctrlKey && e.target.closest?.(".win");
	if (!win || win.client.selbst) return;    /* schnelle VM: dort zoomt das Programm selbst */
	e.preventDefault();
	e.stopImmediatePropagation();
	rolled += e.deltaY;
	if (Math.abs(rolled) < 30) return;
	zoomwin(win.client, rolled < 0 ? 1 : -1);
	rolled = 0;
}, { capture: true, passive: false });
screen.addEventListener("pointerover", e => {
	const win = e.target.closest(".win");
	/* Fokus folgt der Maus nur beim Kacheln. Was schwebt, holt erst ein Klick nach vorn (wie bei Windows), sonst
	 * springt beim Drueberfahren ein anderes Fenster nach vorn und verdeckt das, in dem man gerade ist. */
	if (sloppyfocus && !sel?.haelt?.() && layout()[1] && !win?.client.floating && e.pointerType === "mouse" && !e.buttons && !menu && win && win.client !== sel && win.client !== frei) focus(win.client);
});
new ResizeObserver(() => arrange()).observe(screen);
let letzte = 0;
addEventListener("wmstil", () => { clock(); drawbar(); if (aussehen.luecke !== letzte) { letzte = aussehen.luecke; arrange(); } });
addEventListener("glappasprache", () => { uhrminute = ""; clock(); drawbar(); });

/* ── Datum und Uhrzeit in der Leiste. Ein Klick darauf oeffnet ihre Einstellungen: 24 oder 12 Stunden, Sekunden, Zeitzone,
 * Format des Datums, Kalenderwoche, ein Monatskalender. Gemerkt in glappaUhr. ── */
const UHR = "glappaUhr";
const uhr = { h12: false, sekunden: false, zone: "", format: "kurz", kw: false, ...JSON.parse(localStorage.getItem(UHR) || "{}") };
const DATUM = {
	kurz: { weekday: "short", day: "2-digit", month: "2-digit", year: "numeric" },
	zahlen: { day: "2-digit", month: "2-digit", year: "numeric" },
	mittel: { day: "numeric", month: "short", year: "numeric" },
	lang: { weekday: "long", day: "numeric", month: "long", year: "numeric" },
	iso: null,
};
const ZONEN = [["", "Automatisch"], ["UTC", "UTC"], ["Europe/London", "London"], ["America/New_York", "New York"], ["America/Los_Angeles", "Los Angeles"],
	["Asia/Tokyo", "Tokio"], ["Australia/Sydney", "Sydney"]];
const hierzone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
const zonename = z => wort(ZONEN.find(x => x[0] === z)?.[1] || z);
/* Jahr, Monat, Tag in der gewaehlten Zeitzone */
function tagteile(d, zone = uhr.zone) {
	const t = Object.fromEntries(new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "numeric", day: "numeric", timeZone: zone || undefined }).formatToParts(d).map(p => [p.type, +p.value]));
	return [t.year, t.month, t.day];
}
/* Kalenderwoche nach ISO 8601: Woche mit dem ersten Donnerstag des Jahres ist KW 1 */
function kalenderwoche(j, m, t) {
	const d = new Date(Date.UTC(j, m - 1, t)), wt = d.getUTCDay() || 7;
	d.setUTCDate(d.getUTCDate() + 4 - wt);
	return Math.ceil(((d - Date.UTC(d.getUTCFullYear(), 0, 1)) / 864e5 + 1) / 7);
}
const kwtext = n => wort("KW") + " " + n;
function datumtext(d = new Date(), format = uhr.format, kw = uhr.kw) {
	const [j, m, t] = tagteile(d);
	const text = format === "iso" ? `${j}-${String(m).padStart(2, "0")}-${String(t).padStart(2, "0")}` : d.toLocaleDateString(ort(), { ...(DATUM[format] || DATUM.kurz), timeZone: uhr.zone || undefined });
	return text + (kw ? " · " + kwtext(kalenderwoche(j, m, t)) : "");
}
function zeittext(d = new Date(), h12 = uhr.h12, sekunden = uhr.sekunden, zone = uhr.zone, mitzone = true) {
	const text = d.toLocaleTimeString(ort(), { hour: h12 ? "numeric" : "2-digit", minute: "2-digit", ...(sekunden && { second: "2-digit" }), hour12: h12, timeZone: zone || undefined });
	return text + (zone && mitzone ? " " + zonename(zone) : "");
}
/* Die beiden Teile in der Leiste. Sie bleiben dieselben Elemente, so springt beim Sekundentakt nichts */
const uhrteil = (cls, name, fn) => {
	const s = document.createElement("span");
	Object.assign(s, { className: cls, tabIndex: 0 });
	s.name = name;
	s.setAttribute("role", "button");
	s.addEventListener("keydown", e => {
		if (e.key !== "Enter" && e.key !== " ") return;
		e.preventDefault();
		const r = s.getBoundingClientRect();
		fn(null, { clientX: r.left, clientY: r.bottom, preventDefault() {} });
	});
	return s;
};
const uhrteile = { datum: uhrteil("datum", "Datum", (a, e) => datummenu(a, e)), zeit: uhrteil("zeit", "Uhrzeit", (a, e) => zeitmenu(a, e)) };
function setzuhr(neu) {
	Object.assign(uhr, neu);
	localStorage.setItem(UHR, JSON.stringify(uhr));
	uhrminute = "";
	clock();
}
function kopiere(text) {
	navigator.clipboard?.writeText(text).then(() => status("note", t("Kopiert:") + " " + text), () => status("note", text));
	setTimeout(() => status("note", ""), 4000);
}
function zeitmenu(_, e) {
	const d = new Date();
	popmenu(t("Uhrzeit"), [
		[mark(!uhr.h12) + t`24 Stunden (${zeittext(d, false, false, uhr.zone, false)})`, () => setzuhr({ h12: false })],
		[mark(uhr.h12) + t`12 Stunden (${zeittext(d, true, false, uhr.zone, false)})`, () => setzuhr({ h12: true })],
		[mark(uhr.sekunden) + t("Sekunden zeigen"), () => setzuhr({ sekunden: !uhr.sekunden })],
		[t("Zeitzone"), null],
		...ZONEN.map(([z, n]) => [mark(uhr.zone === z) + (z ? wort(n) : `${wort(n)} (${hierzone.replace(/_/g, " ")})`) + " · " + zeittext(d, uhr.h12, false, z, false), () => setzuhr({ zone: z })]),
		["", null],
		[t("Uhrzeit kopieren"), () => kopiere(zeittext(new Date()))],
		[t("Was die Leiste zeigt …"), () => queueMicrotask(() => anzeigemenu(e))],
	], e);
}
function datummenu(_, e) {
	const d = new Date();
	popmenu(t("Datum"), [
		[t("Kalender …"), () => queueMicrotask(() => kalender(e))],
		[t("Format"), null],
		...Object.keys(DATUM).map(k => [mark(uhr.format === k) + datumtext(d, k, false), () => setzuhr({ format: k })]),
		[mark(uhr.kw) + t`Kalenderwoche zeigen (${kwtext(kalenderwoche(...tagteile(d)))})`, () => setzuhr({ kw: !uhr.kw })],
		["", null],
		[t("Datum kopieren"), () => kopiere(datumtext(new Date()))],
		[t("Was die Leiste zeigt …"), () => queueMicrotask(() => anzeigemenu(e))],
	], e);
}
/* Ein Monatskalender mit Kalenderwochen, heute hervorgehoben, blaettern mit ‹ › oder den Pfeiltasten */
function kalender(e) {
	document.querySelector(".kalender")?.remove();
	const [hj, hm, ht] = tagteile(new Date());
	let j = hj, m = hm;
	const k = document.createElement("div");
	k.className = "popup kalender";
	k.setAttribute("role", "dialog");
	k.setAttribute("aria-label", t("Kalender"));
	const knopf = (text, fn, label) => { const b = document.createElement("button"); b.textContent = text; b.onclick = fn; if (label) b.setAttribute("aria-label", label); return b; };
	const zeichne = () => {
		const kopf = document.createElement("div"), titel = document.createElement("b"), netz = document.createElement("div");
		kopf.className = "kopf";
		titel.textContent = new Date(Date.UTC(j, m - 1, 1)).toLocaleDateString(ort(), { month: "long", year: "numeric", timeZone: "UTC" });
		kopf.append(knopf("‹", () => blaettern(-1), t("Monat davor")), titel, knopf("›", () => blaettern(1), t("Monat danach")));
		netz.className = "tage";
		for (const w of ["KW", "Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]) el("wt", wort(w), netz);
		const erster = (new Date(Date.UTC(j, m - 1, 1)).getUTCDay() + 6) % 7, anzahl = new Date(Date.UTC(j, m, 0)).getUTCDate();
		for (let z = 0; z < Math.ceil((erster + anzahl) / 7); z++) {
			const montag = new Date(Date.UTC(j, m - 1, 1 + z * 7 - erster));
			el("kw", kalenderwoche(montag.getUTCFullYear(), montag.getUTCMonth() + 1, montag.getUTCDate()), netz);
			for (let s = 0; s < 7; s++) {
				const tag = new Date(montag); tag.setUTCDate(montag.getUTCDate() + s);
				const heute = tag.getUTCFullYear() === hj && tag.getUTCMonth() + 1 === hm && tag.getUTCDate() === ht;
				el("tag" + (tag.getUTCMonth() + 1 !== m ? " fremd" : "") + (s > 4 ? " we" : "") + (heute ? " heute" : ""), tag.getUTCDate(), netz);
			}
		}
		const fuss = document.createElement("div");
		fuss.className = "fuss";
		fuss.append(knopf(t("Heute"), () => { j = hj; m = hm; zeichne(); }), knopf(t("Schließen"), zu));
		k.replaceChildren(kopf, netz, fuss);
	};
	const blaettern = n => { m += n; if (m < 1) { m = 12; j--; } if (m > 12) { m = 1; j++; } zeichne(); };
	const zu = () => { k.remove(); removeEventListener("pointerdown", aussen, true); focus(sel); };
	const aussen = ev => { if (!k.contains(ev.target)) zu(); };
	k.onkeydown = ev => {
		if (ev.key === "Escape") zu(); else if (ev.key === "ArrowLeft" || ev.key === "PageUp") blaettern(-1); else if (ev.key === "ArrowRight" || ev.key === "PageDown") blaettern(1); else return;
		ev.preventDefault();
		ev.stopPropagation();
	};
	zeichne();
	wm.append(k);
	const r = wm.getBoundingClientRect();
	k.style.left = Math.max(0, Math.min(e.clientX - r.left, r.width - k.offsetWidth - 4)) + "px";
	k.style.top = Math.max(bar.offsetHeight, Math.min(e.clientY - r.top, r.height - k.offsetHeight - 4)) + "px";
	k.tabIndex = -1;
	k.focus();
	setTimeout(() => addEventListener("pointerdown", aussen, true));
}
/* Jede Sekunde: die Teile in der Leiste neu beschriften. Die Leiste neu zeichnen nur, wenn sich mehr als die Sekunden aendert */
let uhrminute = "";
function clock() {
	const d = new Date(), dt = aussehen.datum ? datumtext(d) : "", zt = aussehen.uhr ? zeittext(d) : "";
	uhrteile.datum.textContent = dt;
	uhrteile.zeit.textContent = zt;
	uhrteile.datum.hidden = !dt;
	uhrteile.zeit.hidden = !zt;
	for (const s of [uhrteile.datum, uhrteile.zeit]) s.title = t`${t(s.name)}: Klick für Einstellungen`;
	texts.uhr = [dt, zt].filter(Boolean).join(" ");
	const minute = [dt, aussehen.uhr && zeittext(d, uhr.h12, false), aussehen.anzeige, aussehen.symbole].join("|");
	if (minute !== uhrminute) { uhrminute = minute; drawbar(); } else anzeigezeile();
}
setInterval(clock, 1000);

/* Start, nachdem sich alle in apps angemeldet haben */
export function run() {
	setfont(0);
	clock();
	const go = () => {
		const name = decodeURIComponent(location.hash.slice(1)), app = name === "desktop" ? "vm-desktop" : name;
		history.replaceState(null, "", location.pathname + location.search);
		if (apps[app]) spawn(app);            /* #vm, #vm-desktop, und #server, wenn die Secret Page ihn freigeschaltet hat */
	};
	view(+sessionStorage.glappaDesktop || 1);
	go();
	addEventListener("hashchange", go);
}
