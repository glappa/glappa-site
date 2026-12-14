/* ansicht.js - wie der Bildschirm aussieht: Hintergrund (Bild, GIF, Video), Farben, Abstaende, Ecken und
 * ein paar Effekte. Alles im Fenster "Aussehen" (Rechtsklick auf den Hintergrund, oder Alt+P), das
 * Wichtigste auch gleich im Rechtsklick-Menue.
 * Es gilt ueberall: fuer die Leiste und die Fenster hier und, ueber den Draht (vm.js, "stil"), fuer dwm
 * und die Terminals in Glappa-Linux. Den Hintergrund zeichnet nur diese Seite: um die Fenster der VM
 * herum ist ihr Bild ausgeschnitten (vm.js, ausschnitt), ein Video dahinter kostet die VM also nichts.
 * Das Bild oder Video bleibt in diesem Browser (IndexedDB "glappa-ansicht"), der Rest in localStorage. */
import { apps, aussehen, font, hierher, manage, ondesk, setfont, status, unmanage } from "./wm.js";
import { colors } from "./farben.js";

const KEY = "glappaAnsicht", screen = document.getElementById("screen"), wm = document.getElementById("wm");
/* Name, background-size, background-repeat, background-position, object-fit (fuer Videos) */
const FIT = {
	fuellen: ["Füllen", "cover", "no-repeat", "center", "cover"],
	einpassen: ["Einpassen", "contain", "no-repeat", "center", "contain"],
	strecken: ["Strecken", "100% 100%", "no-repeat", "0 0", "fill"],
	kacheln: ["Kacheln", "auto", "repeat", "0 0", "cover"],
	mitte: ["Mittig", "auto", "no-repeat", "center", "none"],
};
/* Farben: akzent (Leiste, Schrift hier), zweit (Ueberschriften), rahmen (aktives Fenster), ruhe (die
 * anderen), text und grund der Terminals. Ein neues Thema: Zeile dazu, fertig. */
const THEMEN = {
	"Glappa":    ["#00ff00", "#00ffff", "#ff00ff", "#005500", "#00ff00", "#000000"],
	"Bernstein": ["#ffb000", "#ffd98a", "#ff6a00", "#4d3500", "#ffb000", "#0d0800"],
	"Vaporwave": ["#ff71ce", "#01cdfe", "#b967ff", "#4a2b6b", "#f3e6ff", "#170a2b"],
	"Eis":       ["#88c0d0", "#a3be8c", "#81a1c1", "#3b4252", "#d8dee9", "#20242e"],
	"Dracula":   ["#50fa7b", "#8be9fd", "#ff79c6", "#44475a", "#f8f8f2", "#1e1f29"],
	"Gruvbox":   ["#b8bb26", "#83a598", "#fe8019", "#504945", "#ebdbb2", "#1d2021"],
	"Rosé":      ["#ebbcba", "#9ccfd8", "#c4a7e7", "#403d52", "#e0def4", "#191724"],
	"Grau":      ["#e0e0e0", "#a8c7d8", "#ffffff", "#444444", "#dddddd", "#0c0c0c"],
};
const FARBEN = ["akzent", "zweit", "rahmen", "ruhe", "text", "grund"];
const farben = t => Object.fromEntries(FARBEN.map((k, i) => [k, THEMEN[t][i]]));
/* Wo die Anzeige steht (Uhr, CPU ...) und was sie zeigt. Die Werte misst die VM (anzeige), gezeichnet wird in wm.js */
const ORTE = { oben: "Oben in der Leiste", links: "Unten links", rechts: "Unten rechts", aus: "Aus" };
const TEILE = { datum: "Datum", uhr: "Uhrzeit", cpu: "CPU", ram: "Arbeitsspeicher", netz: "Internet, gerade", summe: "Internet, insgesamt", platte: "Platz auf der Platte" };
const VORGABE = { anzeige: "oben", symbole: true, datum: true, uhr: true, cpu: true, ram: true, netz: true, summe: false, platte: false, fit: "fuellen", dunkel: 0, unscharf: 0, zeilen: false, leuchten: true, ...farben("Glappa"), dicke: 1, luecke: 0, ecken: 0, deck: 100, schrift: 16 };
let a = { ...VORGABE, ...JSON.parse(localStorage.getItem(KEY) || "{}"), schrift: font };
const merk = () => localStorage.setItem(KEY, JSON.stringify(a));
let url = null, art = "", fenster = null;     /* art: bild oder video */

/* ── Das Bild oder Video in IndexedDB ── */
function db() {
	return new Promise((ok, bad) => {
		const o = indexedDB.open("glappa-ansicht", 1);
		o.onupgradeneeded = () => o.result.createObjectStore("bild");
		o.onsuccess = () => ok(o.result);
		o.onerror = () => bad(o.error);
	});
}
async function hole() {
	const d = await db();
	return new Promise(ok => {
		const r = d.transaction("bild").objectStore("bild").get("hintergrund");
		r.onsuccess = () => { d.close(); ok(r.result || null); };
		r.onerror = () => { d.close(); ok(null); };
	});
}
async function lege(blob) {
	const d = await db();
	await new Promise((ok, bad) => {
		const t = d.transaction("bild", "readwrite"), s = t.objectStore("bild");
		if (blob) s.put(blob, "hintergrund"); else s.delete("hintergrund");
		t.oncomplete = ok;
		t.onerror = t.onabort = () => bad(t.error);
	});
	d.close();
}

/* ── Anwenden ── */
const platz = document.createElement("div");
platz.className = "hintergrund";
screen.prepend(platz);
function stil() {
	const [, size, rep, pos, video] = FIT[a.fit] || FIT.fuellen, v = {
		"--bildgroesse": size, "--bildwdh": rep, "--bildpos": pos, "--videofit": video, "--dunkel": a.dunkel, "--unscharf": a.unscharf + "px",
		"--akzent": a.akzent, "--zweit": a.zweit, "--rahmen": a.rahmen, "--ruhe": a.ruhe, "--text": a.text, "--grund": a.grund,
		"--dicke": a.dicke + "px", "--ecken": a.ecken + "px", "--deck": a.deck / 100,
	};
	for (const [k, x] of Object.entries(v)) wm.style.setProperty(k, x);
	screen.classList.toggle("eigen", !!url);
	wm.classList.toggle("zeilen", a.zeilen);
	wm.classList.toggle("ohneleuchten", !a.leuchten);
	/* Terminals auf dieser Seite (st.js) */
	const f = a.grund === "#000000" ? "#0a0a0a" : a.grund;
	Object.assign(colors, { background: f, cursorAccent: f, foreground: a.text, cursor: a.akzent, green: a.akzent, cyan: a.zweit, magenta: a.rahmen });
	Object.assign(aussehen, a);
	if (a.schrift !== font) setfont(a.schrift - font);
	dispatchEvent(new Event("wmstil"));
	fenster?.zeig();
}
const setz = neu => { Object.assign(a, neu); merk(); stil(); };
addEventListener("wmfont", () => { if (a.schrift !== font) setz({ schrift: font }); });   /* Alt++, Alt+-, Menue */
function melde(text) { status("ansicht", text); clearTimeout(melde.t); melde.t = setTimeout(() => status("ansicht", ""), 8000); }
function zeige(blob) {
	if (url) URL.revokeObjectURL(url);
	url = blob ? URL.createObjectURL(blob) : null;
	art = !blob ? "" : blob.type.startsWith("video/") ? "video" : "bild";
	platz.replaceChildren();
	if (art === "video") {
		const v = Object.assign(document.createElement("video"), { src: url, muted: true, loop: true, autoplay: true, playsInline: true, disablePictureInPicture: true });
		v.onerror = () => { if (v.isConnected) { zeige(null); melde("Dieses Video kann dein Browser nicht abspielen. MP4 (H.264) und WebM gehen immer."); } };
		platz.append(v);
		v.play().catch(() => {});
	} else if (art) {
		const d = document.createElement("div");
		d.style.backgroundImage = `url("${url}")`;
		platz.append(d);
	}
	stil();
}
/* Laeuft nur, wenn man die Seite sieht */
document.addEventListener("visibilitychange", () => { const v = platz.querySelector("video"); if (v) document.hidden ? v.pause() : v.play().catch(() => {}); });
/* Datei aussuchen. Laesst sie sich nicht speichern (Speicher voll, privates Fenster), gilt sie bis zum Neuladen. */
function waehlen() {
	const f = Object.assign(document.createElement("input"), { type: "file", accept: "image/*,video/*" });
	f.onchange = async () => {
		const b = f.files[0];
		if (!b) return;
		if (!/^(image|video)\//.test(b.type)) return melde("Das ist kein Bild und kein Video.");
		zeige(b);
		/* Liegen die Fenster lueckenlos da, saehe man nichts davon */
		if (a.deck === 100 && !a.luecke) { setz({ deck: 85 }); melde("Damit man den Hintergrund sieht, sind die Fenster jetzt etwas durchsichtig. Wie sehr: Rechtsklick, „Farben, Abstände, Ecken …“"); }
		await lege(b).catch(() => melde("Zum Merken ist der Browser-Speicher zu voll, der Hintergrund gilt bis zum Neuladen."));
	};
	f.click();
}
async function weg() { zeige(null); await lege(null).catch(() => {}); }

/* ── Das Fenster "Aussehen" ── */
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); e.className = cls || ""; e.append(...kids); return e; };
function knopf(text, fn, cls) { return Object.assign(el("button", cls, text), { type: "button", onclick: fn }); }
function oeffnen() {
	if (fenster) return hierher(fenster.c);
	const regler = [];                        /* [Feld, Schluessel]: nach jeder Aenderung nachziehen */
	const farbe = (k, name) => {
		const i = Object.assign(el("input"), { type: "color", oninput: () => setz({ [k]: i.value }) });
		regler.push([i, k]);
		return el("label", "farbe", i, name);
	};
	const schieber = (k, name, min, max, schritt, zeige) => {
		const i = Object.assign(el("input"), { type: "range", min, max, step: schritt, oninput: () => setz({ [k]: +i.value }) }), z = el("output");
		regler.push([i, k, () => z.textContent = zeige(a[k])]);
		return el("label", "schieber", el("span", "", name), i, z);
	};
	const haken = (k, name) => {
		const i = Object.assign(el("input"), { type: "checkbox", onchange: () => setz({ [k]: i.checked }) });
		regler.push([i, k]);
		return el("label", "haken", i, name);
	};
	const px = v => v + " px", themen = Object.keys(THEMEN).map(t => {
		const b = knopf(t, () => setz(farben(t)), "thema"), f = farben(t);
		b.style.cssText = `color:${f.text};background:${f.grund};border-color:${f.rahmen}`;
		b.prepend(el("i"), el("i"), el("i"));
		[f.akzent, f.zweit, f.rahmen].forEach((x, k) => b.children[k].style.background = x);
		b.thema = f;
		return b;
	});
	const fit = el("select");
	fit.append(...Object.entries(FIT).map(([k, [n]]) => Object.assign(el("option"), { value: k, textContent: n })));
	fit.onchange = () => setz({ fit: fit.value });
	regler.push([fit, "fit"]);
	const wo = el("select");
	wo.append(...Object.entries(ORTE).map(([k, n]) => Object.assign(el("option"), { value: k, textContent: n })));
	wo.onchange = () => setz({ anzeige: wo.value });
	regler.push([wo, "anzeige"]);
	const bildteil = el("div", "nurbild", el("label", "schieber", el("span", "", "Anpassen"), fit),
		schieber("dunkel", "Abdunkeln", 0, 0.9, 0.05, v => Math.round(v * 100) + " %"), schieber("unscharf", "Unschärfe", 0, 30, 1, px));
	const wegknopf = knopf("Sternenhimmel", weg, "leise");
	const box = el("div", "aussehen",
		el("h3", "", "AUSSEHEN"),
		el("section", "", el("h4", "", "Hintergrund"), el("p", "", knopf("Bild, GIF oder Video wählen …", waehlen), wegknopf), bildteil),
		el("section", "", el("h4", "", "Thema"), el("div", "themen", ...themen)),
		el("section", "", el("h4", "", "Farben"), el("div", "farben", farbe("akzent", "Akzent"), farbe("zweit", "Zweite Farbe"), farbe("rahmen", "Rahmen, aktiv"), farbe("ruhe", "Rahmen, ruhig"), farbe("text", "Terminal-Schrift"), farbe("grund", "Grund"))),
		el("section", "", el("h4", "", "Fenster"), schieber("luecke", "Abstand", 0, 60, 2, px), schieber("dicke", "Rahmen", 0, 10, 1, px), schieber("ecken", "Runde Ecken", 0, 30, 1, px), schieber("deck", "Deckkraft", 40, 100, 1, v => v + " %"), schieber("schrift", "Schriftgröße", 9, 30, 1, px)),
		el("section", "", el("h4", "", "Anzeige"), el("label", "schieber", el("span", "", "Wo"), wo), haken("symbole", "Symbole statt Zahlen in der Leiste"), el("div", "farben", ...Object.entries(TEILE).map(([k, n]) => haken(k, n))), el("small", "", "CPU, Speicher, Internet und Platte misst Glappa-Linux (64-Bit), wenn es läuft.")),
		el("section", "", el("h4", "", "Effekte"), haken("zeilen", "Röhrenbild (Zeilen)"), haken("leuchten", "Neon-Leuchten")),
		el("footer", "",
			knopf("Kopieren", () => navigator.clipboard.writeText(JSON.stringify(a)).then(() => melde("Dein Stil ist kopiert. Einfügen geht in jedem anderen Browser."), () => melde("Kopieren ging nicht")), "leise"),
			knopf("Einfügen …", () => {
				try {
					const x = JSON.parse(prompt("Kopierten Stil hier einfügen:") || "null"), ok = {};
					for (const k in VORGABE) if (x && typeof x[k] === typeof VORGABE[k] && (!FARBEN.includes(k) || /^#[0-9a-f]{6}$/i.test(x[k]))) ok[k] = x[k];
					if (Object.keys(ok).length) setz(ok);
				} catch { melde("Das ist kein Stil von hier."); }
			}, "leise"),
			knopf("Zurücksetzen", () => setz(VORGABE), "leise"), knopf("Fertig", () => fenster.c.kill())));
	box.tabIndex = -1;
	const c = { name: "aussehen", title: "Aussehen", el: box, floating: true, oben: true, w: 440, h: Math.min(820, screen.clientHeight - 30), x: screen.clientWidth - 460, y: 15,
		focus: () => { if (!box.contains(document.activeElement)) box.focus({ preventScroll: true }); }, kill() { unmanage(c); box.remove(); fenster = null; } };
	fenster = { c, zeig() {
		for (const [i, k, fn] of regler) { i.dataset.k = k; if (i.type === "checkbox") i.checked = a[k]; else if (i.value !== String(a[k])) i.value = a[k]; fn?.(); }
		for (const b of themen) b.classList.toggle("an", FARBEN.every(k => b.thema[k] === a[k]));
		bildteil.hidden = wegknopf.hidden = !url;
	} };
	fenster.zeig();
	manage(c);
}
apps["aussehen"] = oeffnen;

const orte = mark => Object.entries(ORTE).map(([k, n]) => [mark(a.anzeige === k) + n, () => setz({ anzeige: k })]);
ondesk(mark => [
	["Aussehen", null],
	["Farben, Abstände, Ecken …", oeffnen],
	["Hintergrund: Bild, GIF, Video …", waehlen],
	...(url ? [
		...Object.entries(FIT).filter(([k]) => art !== "video" || k !== "kacheln").map(([k, [name]]) => [mark(a.fit === k) + name, () => setz({ fit: k })]),
		["Wieder der Sternenhimmel", weg],
	] : []),
	[mark(a.zeilen) + "Röhrenbild (Zeilen)", () => setz({ zeilen: !a.zeilen })],
	[mark(a.leuchten) + "Neon-Leuchten", () => setz({ leuchten: !a.leuchten })],
], mark => [...orte(mark), [mark(a.symbole) + "Symbole statt Zahlen", () => setz({ symbole: !a.symbole })], ["Zeigen", null], ...Object.entries(TEILE).map(([k, n]) => [mark(a[k]) + n, () => setz({ [k]: !a[k] })])]);

stil();
hole().then(b => b && zeige(b)).catch(() => {});
