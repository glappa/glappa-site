/* rahmen.js - Titelleiste und Griffe fuer schwebende Fenster, wie man es von Windows kennt: oben anfassen und
 * ziehen, an den Raendern groesser und kleiner, Doppelklick macht gross. An den linken oder rechten Rand
 * gezogen fuellt ein Fenster die halbe Seite, in eine Ecke ein Viertel, ganz oben den ganzen Bildschirm. Die Leiste ist schmal und
 * dunkel, ihre Knoepfe (rechts) zeigt sie erst, wenn die Maus darauf ist.
 * Fuer Fenster dieser Seite (wm.js) und fuer die aus dem dwm einer VM (vm.js), die davon nichts wissen.
 *   o.flaeche()          Element, in dem es liegt          o.lage()   wo es liegt: { x, y, w, h }, ohne Titelleiste
 *   o.start(art)         es geht los: "zug" oder die Seite, an der man zieht (n, so, w ...)
 *   o.live(r, art)       unterwegs                         o.ende(r, art, rand)   losgelassen; r null: fiel auf die Leiste
 *   o.gross()            Doppelklick und Knopf             o.zu(), o.rast(), o.klein()   Knoepfe, gibt es nur, wenn gegeben
 *   o.vorher()           Groesse vor dem Andocken, falls angedockt        o.menue(e)   Rechtsklick
 *   o.vorn()             auf die Leiste gedrueckt: nach vorn holen
 * Gehoert das Fenster zu einer VM, steht links in der Leiste ihr Logo und ihr Name (leg, vm): so sieht man auf einen Blick,
 * in welcher VM ein Terminal oder Browser laeuft. Heisst das Fenster schon wie die VM, nur das Logo. */
import { t } from "./sprache.js";
import { logo } from "./bilder.js";

export const TITEL = 24;
const ANDOCKEN = 14, ECKE = 90, KLEIN = [220, 90], GREIFBAR = 80, el = (cls, text = "") => Object.assign(document.createElement("div"), { className: cls, textContent: text });
/* Die Zeichen auf den Knoepfen, als Linien in 12 x 12 */
const ZEICHEN = { rast: "M1.5 2.5h4v7h-4zM7.5 2.5h3v3h-3zM7.5 6.5h3v3h-3z", klein: "M2.5 9.5h7", gross: "M2 2.5h8v7H2zM2 4.5h8", zu: "M2.5 2.5l7 7M9.5 2.5l-7 7" };
const knopf = (art, titel, fn) => {
	const b = Object.assign(document.createElement("button"), { type: "button", className: art, title: titel, ariaLabel: titel, tabIndex: -1, onclick: e => { e.stopPropagation(); fn(); } });
	b.innerHTML = `<svg viewBox="0 0 12 12" aria-hidden="true"><path d="${ZEICHEN[art]}"/></svg>`;
	b.onpointerdown = e => e.stopPropagation();
	return b;
};
/* Ein Fenster, dessen Titelleiste nicht mehr zu greifen ist (oben hinaus, zur Seite weg), wieder hereinholen.
 * null: alles gut. Von jeder Seite bleiben GREIFBAR Punkte der Leiste zu sehen. */
export function rein(r, W, H) {
	const x = Math.max(GREIFBAR - r.w, Math.min(W - GREIFBAR, r.x)), y = Math.max(TITEL, Math.min(H - 12, r.y));
	return Math.abs(x - r.x) < 1 && Math.abs(y - r.y) < 1 ? null : { x, y, w: r.w, h: r.h };
}
/* Alt+Pfeil, wie Win+Pfeil bei Windows 11: links und rechts die halbe Seite, oben ganz gross, unten wieder wie
 * vorher. Klebt es an einer Seite, machen oben und unten ein Viertel daraus (lo, lu, ro, ru), und zur anderen
 * Seite hin kommt es erst zurueck. Wohin es von wo aus geht: */
const NACH = {
	"": { links: "links", rechts: "rechts", oben: "oben" }, oben: { links: "links", rechts: "rechts", unten: "zurueck" },
	links: { rechts: "zurueck", oben: "lo", unten: "lu" }, rechts: { links: "zurueck", oben: "ro", unten: "ru" },
	lo: { rechts: "ro", unten: "links", oben: "oben" }, lu: { rechts: "ru", oben: "links" },
	ro: { links: "lo", unten: "rechts", oben: "oben" }, ru: { links: "lu", oben: "rechts" },
};
/* An welcher Seite klebt es (NACH), "" an keiner */
export const klebt = (r, W, H, g) => Object.keys(NACH).find(k => { if (!k) return false; const p = platz(k, W, H, g); return Math.abs(p.x - r.x) + Math.abs(p.y - r.y) + Math.abs(p.w - r.w) + Math.abs(p.h - r.h) < 12; }) || "";
/* r: wo es liegt, vor: wie es vorher war. Liefert { r, vor } (vor: was man sich jetzt merkt) oder null, wenn sich nichts tut. */
export function kante(pfeil, r, vor, W, H, g) {
	const war = klebt(r, W, H, g);
	const ziel = NACH[war][pfeil];
	if (!ziel || ziel === "zurueck" && !vor) return null;
	if (ziel === "zurueck") return { r: vor, vor: null };
	return { r: platz(ziel, W, H, g), vor: war ? vor : { x: r.x, y: r.y, w: r.w, h: r.h } };
}
/* Was von Rechteck r zu sehen bleibt, wenn andere darueber liegen */
export function reste(r, decken) {
	return decken.reduce((teile, d) => teile.flatMap(a => {
		const x1 = Math.max(a.x, d.x), y1 = Math.max(a.y, d.y), x2 = Math.min(a.x + a.w, d.x + d.w), y2 = Math.min(a.y + a.h, d.y + d.h);
		if (x1 >= x2 || y1 >= y2) return [a];
		return [{ x: a.x, y: a.y, w: a.w, h: y1 - a.y }, { x: a.x, y: y2, w: a.w, h: a.y + a.h - y2 }, { x: a.x, y: y1, w: x1 - a.x, h: y2 - y1 }, { x: x2, y: y1, w: a.x + a.w - x2, h: y2 - y1 }].filter(t => t.w > 0 && t.h > 0);
	}), [r]);
}
/* Wohin es andockt: halbe Seite (links, rechts), Viertel (lo, lu, ro, ru) oder ganz gross (oben). Jedes hat seine
 * eigene Titelleiste ueber sich. luecke: Abstand aus "Aussehen" */
export function platz(rand, W, H, g) {
	if (rand === "oben") return { x: g, y: TITEL + g, w: W - 2 * g, h: H - TITEL - 2 * g };
	const w = (W - 3 * g) / 2, x = rand[0] === "r" ? 2 * g + w : g, h = (H - 3 * g) / 2 - TITEL;
	return rand.length === 2 ? { x, y: rand[1] === "u" ? 2 * g + 2 * TITEL + h : g + TITEL, w, h } : { x, y: TITEL + g, w, h: H - TITEL - 2 * g };
}
export function rahmen(o, luecke = () => 0) {
	const box = el("fr"), leiste = el("fr-titel"), marke = el("fr-vm"), name = el("fr-name");
	marke.hidden = true;
	leiste.append(marke, name);
	if (o.rast) leiste.append(knopf("rast", t("Einrasten (kacheln) · Alt+↓"), o.rast));
	if (o.klein) leiste.append(knopf("klein", t("Minimieren, das Schild oben holt es zurück · Alt+Umschalt+N"), o.klein));
	leiste.append(knopf("gross", t("Groß und zurück · Alt+↑"), o.gross));
	if (o.zu) leiste.append(knopf("zu", t("Schließen"), o.zu));
	box.append(leiste);
	for (const s of ["n", "s", "w", "o", "nw", "no", "sw", "so"]) { const g = el("fr-griff " + s); g.onpointerdown = e => zieh(e, s); box.append(g); }
	leiste.onpointerdown = e => { o.vorn?.(); zieh(e, "zug"); };   /* ein Klick auf die Leiste holt es nach vorn, wie bei Windows */
	leiste.ondblclick = () => o.gross();
	leiste.oncontextmenu = e => { e.preventDefault(); e.stopPropagation(); o.menue?.(e); };
	let vor = null;
	const vorschau = r => {
		if (!r) { vor?.remove(); vor = null; return; }
		if (!vor) { vor = el("fr-vor"); o.flaeche().append(vor); }
		Object.assign(vor.style, { left: r.x + "px", top: r.y - TITEL + "px", width: r.w + "px", height: r.h + TITEL + "px" });
	};
	function zieh(e, art) {
		if (e.button) return;
		e.preventDefault();
		const ziel = e.currentTarget, fl = o.flaeche(), f0 = fl.getBoundingClientRect(), W = fl.clientWidth, H = fl.clientHeight, sx = e.clientX, sy = e.clientY;
		const r0 = { ...o.lage() };
		let los = false, r = r0, rand = "", bild = 0, zuletzt = null;
		ziel.setPointerCapture(e.pointerId);
		/* Die Maus meldet sich oft oefter als der Bildschirm neu zeichnet: nur die letzte Lage je Bild zaehlt */
		const weiter = e => { zuletzt = e; bild ||= requestAnimationFrame(() => { bild = 0; schritt(zuletzt); }); };
		const schritt = e => {
			const dx = e.clientX - sx, dy = e.clientY - sy, px = e.clientX - f0.left, py = e.clientY - f0.top;
			if (!los) {
				if (Math.hypot(dx, dy) < 4) return;
				los = true;
				const v = art === "zug" && o.vorher?.();
				if (v) { r0.x = sx - f0.left - v.w * Math.min(1, Math.max(0, (sx - f0.left - r0.x) / r0.w)); r0.w = v.w; r0.h = v.h; }
				box.classList.add("zieht");
				o.start?.(art);
			}
			r = { ...r0 };
			if (art === "zug") {
				r.x = r0.x + dx; r.y = r0.y + dy;
				Object.assign(r, rein(r, W, H));       /* die Leiste bleibt immer zu greifen */
				/* am Rand: halbe Seite, oben ganz gross. In einer Ecke (an einem der beiden Raender dort): ein Viertel */
				const li = px < ANDOCKEN, re = px > W - ANDOCKEN, ob = py < ANDOCKEN, un = py > H - ANDOCKEN, hoch = py < ECKE ? "o" : py > H - ECKE ? "u" : "";
				rand = py < 0 ? "" : hoch && (li || (ob || un) && px < ECKE) ? "l" + hoch : hoch && (re || (ob || un) && px > W - ECKE) ? "r" + hoch
					: ob ? "oben" : li ? "links" : re ? "rechts" : "";
				vorschau(rand && platz(rand, W, H, luecke()));
			} else {
				if (art.includes("o")) r.w = Math.max(KLEIN[0], r0.w + dx);
				if (art.startsWith("s")) r.h = Math.max(KLEIN[1], r0.h + dy);
				if (art.includes("w")) { r.w = Math.max(KLEIN[0], r0.w - dx); r.x = r0.x + r0.w - r.w; }
				if (art.startsWith("n")) { const u = r0.y + r0.h; r.y = Math.max(TITEL, Math.min(u - KLEIN[1], r0.y + dy)); r.h = u - r.y; }
			}
			o.live(r, art);
		};
		const fertig = e => {
			if (bild) { cancelAnimationFrame(bild); bild = 0; schritt(zuletzt); }
			ziel.removeEventListener("pointermove", weiter);
			ziel.removeEventListener("pointerup", fertig);
			ziel.removeEventListener("pointercancel", fertig);
			vorschau(null);
			box.classList.remove("zieht");
			if (los) o.ende(art === "zug" && e.clientY < f0.top ? null : rand ? platz(rand, W, H, luecke()) : r, art, rand);
		};
		ziel.addEventListener("pointermove", weiter);
		ziel.addEventListener("pointerup", fertig);
		ziel.addEventListener("pointercancel", fertig);
	}
	return {
		el: box,
		/* titel: mit Leiste. aktiv, text. rund: auch einen Rahmen zeichnen (dwm kann nur eckige). vm: die VM, in der es laeuft */
		leg(r, { titel, aktiv, text, rund, vm }) {
			const hoch = titel ? TITEL : 0;
			/* verschoben per transform: das macht die Grafikkarte, ohne alles neu zu setzen */
			Object.assign(box.style, { transform: `translate(${r.x}px, ${r.y - hoch}px)`, width: r.w + "px", height: r.h + hoch + "px" });
			if (name.textContent !== text) name.textContent = text;
			const nur = vm && vm.name === text, schild = vm ? [vm.name, vm.logo, vm.os, vm.bild, nur].join("\n") : "";
			if (marke.dataset.v !== schild) {
				marke.dataset.v = schild;
				marke.hidden = !vm;
				marke.classList.toggle("nur", !!nur);
				marke.replaceChildren(...vm ? [logo(vm), ...nur ? [] : [el("fr-vmname", vm.name)]] : []);
				marke.title = vm ? t`Läuft in „${vm.name}“` : "";
			}
			box.classList.toggle("an", !!aktiv);
			box.classList.toggle("mit", !!titel);
			box.classList.toggle("rund", !!rund);
		},
		/* Das Programm darin will, dass man es hier anfasst (kern/fenster.js). p: der Druck, der schon im Gange ist, art wie bei zieh */
		fass(p, art) { if (art) zieh({ button: 0, preventDefault() {}, currentTarget: leiste, pointerId: p.pointerId, clientX: p.clientX, clientY: p.clientY }, art); },
		weg() { box.remove(); vorschau(null); },
	};
}
