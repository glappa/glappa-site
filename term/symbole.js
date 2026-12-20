/* symbole.js - die Symbole rechts in der Leiste: Ton, Internet, Prozessor und Speicher, Akku. Drueberfahren zeigt die
 * Zahlen, ein Klick oeffnet eine Tafel mit Reglern und Schaltern (wm.js symbol). Wer lieber Zahlen in der Leiste
 * hat: "Aussehen", Anzeige. */
import { apps, spawn, symbol } from "./wm.js";
import { laufende } from "./vm.js";
import { laut, quellen, spielt, zustand } from "./ton.js";
import * as turbo from "./turbo.js";
import { ort, t, wort } from "./sprache.js";

const p = (d, mehr = "") => `<path d="${d}" ${mehr}/>`, matt = 'opacity=".3"';
const el = (tag, cls, ...kids) => { const e = document.createElement(tag); e.className = cls; e.append(...kids); return e; };
const knopf = (text, fn, cls = "") => Object.assign(el("button", cls, text), { type: "button", onclick: fn });
const bild = inhalt => { const s = el("span", "bild"); s.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true">${inhalt}</svg>`; return s; };
const prozent = v => Math.round(v * 100) + " %";

/* ── Ton ── */
const BOX = p("M1.5 6h2.6L8 2.8v10.4L4.1 10H1.5z", 'class="voll"'), WELLEN = ["M10.2 6.3a2.5 2.5 0 0 1 0 3.4", "M12 4.5a5 5 0 0 1 0 7", "M13.8 2.8a7.4 7.4 0 0 1 0 10.4"], KREUZ = p("M10.6 6l4 4M14.6 6l-4 4");
const tonbild = (z, an) => z === "leer" ? BOX.replace("voll", "voll matt") : z === "stumm" ? BOX + KREUZ : BOX + WELLEN.map((w, i) => p(w, (z === "gesperrt" || i >= z ? matt : an ? 'class="hell"' : ""))).join("");
const STUFE = { leer: "keine VM mit Ton an", gesperrt: "wartet auf deinen ersten Klick", stumm: "stumm" };   /* t() beim Zeigen */
/* Eine Zeile mit Symbol (stumm an/aus), Name und Regler. was: laut oder eine Quelle aus ton.js */
function regler(name, was, wert) {
	const i = Object.assign(el("input", ""), { type: "range", min: 0, max: 100, ariaLabel: t`Lautstärke ${name}`, oninput: () => wert.set(i.value / 100) }), z = el("output", "");
	const b = knopf("", () => was.stumm = !was.stumm, "stumm");
	const zeile = el("label", "regler", b, el("span", "", name), i, z);
	zeile.neu = () => {
		const v = wert.get(), aus = was.stumm || !v;
		if (document.activeElement !== i || aus) i.value = v * 100;
		z.textContent = was.stumm ? t("stumm") : prozent(v);
		zeile.classList.toggle("aus", aus);
		b.replaceChildren(bild(tonbild(aus ? "stumm" : Math.ceil(v * 3), was.spielt)));
		b.ariaLabel = b.title = (was.stumm ? t`Ton an: ${name}` : t`Stumm: ${name}`);
	};
	zeile.neu();
	return zeile;
}
symbol("ton", {
	bild: () => tonbild(zustand(), spielt()),
	tipp: () => [[t("Ton"), STUFE[zustand()] ? t(STUFE[zustand()]) : prozent(laut.wert)], ...[...quellen.values()].filter(q => q.spielt).map(q => [q.name, q.stumm ? t("stumm") : t("spielt gerade")])],
	tafel() {
		const box = el("div", "inhalt"), alles = regler(t("Alles"), laut, { get: () => laut.wert, set: v => laut.wert = v });
		let alt = "";
		const neu = () => {
			const ids = [...quellen.keys()].join();
			if (ids !== alt || !box.firstChild) {
				alt = ids;
				box.replaceChildren(alles, ...[...quellen.values()].map(q => regler(q.name, q, { get: () => q.laut, set: v => q.laut = v })),
					el("p", "", quellen.size ? t("Jede VM hat ihren eigenen Regler. Stumm geschaltet, schickt sie ihren Ton gar nicht erst.") : t("Sobald eine VM mit Ton läuft, steht sie hier mit eigenem Regler.")));
			}
			for (const z of box.querySelectorAll(".regler")) z.neu();
		};
		neu();
		return { titel: t("Ton"), el: box, neu };
	},
});
addEventListener("glappaton", () => symbol("ton"));

/* ── Internet ── */
/* Womit der PC am Netz haengt, weiss das Hilfsprogramm (vmnetz.py). Ohne es sagt der Browser nur: online oder nicht,
 * auf Handys auch womit (navigator.connection). */
let pc = null;
async function sieh() { pc = document.hidden ? pc : await turbo.anschluss(); symbol("netz"); }
const NETZ = {
	lan: ["LAN", p("M2.5 2.5h11v8h-2.6v3H5.1v-3H2.5z") + p("M5.5 2.5v2.6M8 2.5v2.6M10.5 2.5v2.6")],
	wlan: ["WLAN", p("M1.4 6.3a9.4 9.4 0 0 1 13.2 0M3.9 8.9a5.8 5.8 0 0 1 8.2 0M6.3 11.4a2.4 2.4 0 0 1 3.4 0") + p("M8 13.4v.1", 'stroke-width="2"')],
	mobil: ["Mobilfunk", p("M2.5 13.5v-2.5M6.2 13.5V8.5M9.8 13.5V6M13.5 13.5V3")],
	online: ["online", p("M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 1 0 8 1.8M2 8h12M8 1.8c-4 4-4 8.4 0 12.4M8 1.8c4 4 4 8.4 0 12.4")],
	offline: ["offline", p("M8 1.8a6.2 6.2 0 1 0 0 12.4A6.2 6.2 0 1 0 8 1.8M2 8h12M8 1.8c-4 4-4 8.4 0 12.4M8 1.8c4 4 4 8.4 0 12.4", matt) + p("M2.5 2.5l11 11")],
};
const art = () => !navigator.onLine || pc?.art === "" ? "offline" : pc?.art || { ethernet: "lan", wifi: "wlan", cellular: "mobil" }[navigator.connection?.type] || "online";
const tempo = x => x >= 1000 ? (x / 1000).toLocaleString(ort()) + " Gbit/s" : x + " Mbit/s";
const vomPC = () => wort(NETZ[art()][0]) + (pc?.vpn ? t(" mit VPN") : "") + (pc?.tempo > 0 && art() !== "offline" ? ", " + tempo(pc.tempo) : "");
/* Die VM, um die es gerade geht: die man sieht */
const hier = () => laufende()[0];
symbol("netz", {
	bild() { const v = hier(), b = NETZ[art()][1]; return v && !v.netz ? b.replace(/<path/g, `<path ${matt}`) + p("M2.5 2.5l11 11", 'class="rot"') : b + (pc?.vpn || v?.tor ? '<circle class="punkt" cx="13.2" cy="13.2" r="2.1"/>' : ""); },
	/* Alle laufenden VMs, die mit dem meisten Verkehr zuerst: so sieht man, welche gerade viel zieht. Je VM das Tempo
	 * gerade und darunter, wie viel seit ihrem Start durchging */
	tipp() {
		const l = laufende().sort((a, b) => b.verkehr - a.verkehr);
		return [[t("Dieser PC"), vomPC()], ...l.flatMap(v => !v.netz ? [[v.name, t("Internet aus")]]
			: [[v.name, [v.werte.netz, v.waehle ? v.weg : v.tor && t("über Tor")].filter(Boolean).join(" · ") || v.weg], ...(v.werte.summe ? [["", v.werte.summe]] : [])])];
	},
	tafel() {
		const box = el("div", "inhalt");
		let alt;
		const neu = () => {
			const l = laufende(), jetzt = JSON.stringify([l.map(v => [v.id, v.netz, v.tor, v.name, !!v.waehle]), vomPC(), pc?.ip]);
			if (jetzt !== alt) {
				alt = jetzt;
				box.replaceChildren(el("div", "posten", bild(NETZ[art()][1]), el("b", "", t("Dieser PC")), el("small", "", vomPC() + (pc?.ip ? " · " + pc.ip : ""))),
					...l.map(v => {
						const b = Object.assign(knopf(v.netz ? t("An") : t("Aus"), async () => { b.disabled = true; msg.textContent = await v.schalte(!v.netz) || ""; neu(); b.disabled = false; }, "schalter" + (v.netz ? " an" : "")), { title: v.netz ? t("Dieser VM das Internet abdrehen") : t("Dieser VM das Internet wieder geben") });
						b.setAttribute("aria-pressed", v.netz);
						/* Die Server-VM und Glappa-Linux (64-Bit): Tor oder WAN (direkt ueber den Glappa-Server bzw. den PC). Der Weg, der
						 * gerade gilt, leuchtet, ein Klick auf den anderen schaltet um, und darunter steht, was jetzt gilt (oder was
						 * schiefging). Beim Drueberfahren sagt jeder Knopf, ob er gerade gilt und was er bedeutet; bei der Server-VM auch,
						 * dass Tor empfohlen ist. */
						const ampc = v.ueber === "pc";
						const erklaert = ampc ? {
							true: v.tor ? t("Tor: gerade an. Die ganze VM geht anonym über das Tor-Netz ins Internet, Webseiten sehen nur einen Tor-Ausgang, nicht deine Adresse. Was nicht über Tor geht (UDP, IPv6), ist gesperrt. Der Browser in der VM ist dabei kein Tor Browser, und manche Seiten sperren Tor: dafür WAN.")
								: t("Tor, Klick schaltet um: Die ganze VM geht dann anonym über das Tor-Netz ins Internet, Webseiten sehen nur einen Tor-Ausgang. Offene Verbindungen gehen dabei zu. Bleibt auch nach einem Neustart der VM."),
							false: v.tor ? t("WAN, Klick schaltet um: Die VM geht dann wieder direkt über deinen PC ins Internet (mit seinem VPN, falls er eins hat), nicht anonym.")
								: t("WAN: gerade an. Die VM geht direkt über deinen PC ins Internet, mit seinem VPN, falls er eins hat. Nicht anonym: Webseiten sehen die Adresse deines Anschlusses oder VPNs.") } : {
							true: v.tor ? t("Tor: gerade an (empfohlen). Die Server-VM geht anonym über das Tor-Netz ins Internet, Webseiten sehen nur einen Tor-Ausgang und nicht den Glappa-Server. Manche Seiten sperren Tor, etwa Outlook.com: dafür WAN.")
								: t("Tor (empfohlen), Klick schaltet um: Die Server-VM geht dann anonym über das Tor-Netz ins Internet, Webseiten sehen nur einen Tor-Ausgang. Offene Verbindungen gehen dabei zu."),
							false: v.tor ? t("WAN, Klick schaltet um: Die Server-VM geht dann direkt über den Glappa-Server ins Internet, nicht anonym, Webseiten sehen seine Adresse. Nur nehmen, wenn eine Seite Tor sperrt, etwa Outlook.com. Offene Verbindungen gehen dabei zu.")
								: t("WAN: gerade an. Die Server-VM geht direkt über den Glappa-Server ins Internet, nicht anonym, Webseiten sehen seine Adresse. Interne Adressen des Servers und Port 25 bleiben gesperrt. Empfohlen ist Tor.") };
						const weg = v.waehle && el("span", "weg", ...[[true, t("Tor")], [false, t("WAN")]].map(([tor, text]) => {
							const titel = erklaert[tor];
							const k = Object.assign(knopf(text, async () => {
								const satz = ampc ? (tor ? t("{0} geht jetzt nur noch über Tor ins Internet (anonym). Beim ersten Mal braucht Tor ein paar Sekunden, bis es verbunden ist.", v.name) : t("{0} geht jetzt wieder direkt über deinen PC ins Internet (WAN, nicht anonym).", v.name))
									: tor ? t("Die Server-VM geht jetzt über Tor ins Internet (anonym).") : t("Die Server-VM geht jetzt direkt über den Glappa-Server ins Internet (WAN, nicht anonym).");
								if (v.tor === tor) return void (msg.textContent = satz);
								for (const x of weg.children) x.disabled = true;
								msg.textContent = t("Schalte um …");
								msg.textContent = await v.waehle(tor) || satz;
								neu();
								for (const x of weg.children) x.disabled = false;
							}, "schalter" + (v.tor === tor ? " an" : "")), { title: titel });
							k.setAttribute("aria-pressed", v.tor === tor);
							return k;
						}));
						if (weg) weg.title = ampc ? (v.tor ? t("Weg ins Internet: gerade alles über Tor (anonym)") : t("Weg ins Internet: gerade direkt über deinen PC (WAN, nicht anonym)"))
							: v.tor ? t("Weg ins Internet: gerade über Tor (anonym, empfohlen)") : t("Weg ins Internet: gerade direkt über den Glappa-Server (WAN, nicht anonym)");
						const z = el("div", "posten", v.logo(), el("b", "", v.name), el("small", "", ""), weg ? el("span", "zwei", weg, b) : b);
						z.dataset.id = v.id;
						return z;
					}), msg, el("div", "knoepfe", ...(hier()?.ports ? [knopf(t("Offene Ports …"), () => hier().ports())] : []), ...(pc ? [] : [knopf(t("Hilfsprogramm einrichten"), () => spawn("vm-neu"))])));
			}
			for (const v of l) { const s = box.querySelector(`[data-id="${v.id}"] small`); if (s) s.textContent = v.netz ? [v.weg, v.werte.netz, v.werte.summe].filter(Boolean).join(" · ") : t("kein Internet"); }
		};
		const msg = el("p", "msg");
		neu();
		return { titel: t("Internet"), el: box, neu };
	},
});
for (const e of ["online", "offline"]) addEventListener(e, sieh);
navigator.connection?.addEventListener?.("change", sieh);
document.addEventListener("visibilitychange", sieh);
setInterval(sieh, 20000);
setTimeout(sieh, 1500);

/* ── Prozessor und Speicher der laufenden VMs ── */
const anteil = v => Math.max(0, Math.min(1, (parseFloat(v?.werte.cpu) || 0) / 100));
symbol("system", {
	bild() { const v = hier(), h = v ? 7 * anteil(v) : 0; return v ? `<rect class="voll fein" x="4.5" y="${11.5 - h}" width="7" height="${h}"/>` + p("M4.5 4.5h7v7h-7zM6.2 1.8v2.7M9.8 1.8v2.7M6.2 11.5v2.7M9.8 11.5v2.7M1.8 6.2h2.7M1.8 9.8h2.7M11.5 6.2h2.7M11.5 9.8h2.7") : ""; },
	tipp: () => laufende().flatMap((v, i) => [...(i || laufende().length > 1 ? [[v.name]] : []), ["CPU", v.werte.cpu || "–"], ["RAM", v.werte.ram || "–"], ...(v.werte.platte ? [[t("Platte"), v.werte.platte]] : [])]),
	tafel() {
		const box = el("div", "inhalt");
		let alt;
		const neu = () => {
			const l = laufende(), ids = l.map(v => v.id + v.name).join();
			if (ids !== alt) {
				alt = ids;
				box.replaceChildren(...l.map(v => {
					const z = el("div", "posten", v.logo(), el("b", "", v.name), el("small", ""), el("i", "balken"), el("i", "balken"), knopf(t("Bearbeiten …"), () => v.bearbeiten()));
					z.dataset.id = v.id;
					return z;
				}), el("div", "knoepfe", knopf(t("VM-Übersicht"), () => spawn("vm-übersicht"))));
			}
			for (const v of l) {
				const z = box.querySelector(`[data-id="${v.id}"]`), [da, ganz] = (v.werte.ram || "").split("/").map(parseFloat);
				if (!z) continue;
				z.querySelector("small").textContent = `CPU ${v.werte.cpu || "–"} · RAM ${v.werte.ram || "–"}` + (v.werte.platte ? " · " + v.werte.platte : "");
				z.querySelectorAll(".balken").forEach((b, i) => b.style.setProperty("--voll", i ? (da / ganz || 0) : anteil(v)));
			}
		};
		neu();
		return { titel: t("Prozessor und Speicher"), el: box, neu };
	},
});

/* ── Akku, nur auf Geraeten, die einen haben ── */
let akku = null;
navigator.getBattery?.().then(a => {
	akku = a;
	for (const e of ["levelchange", "chargingchange"]) a.addEventListener(e, () => symbol("akku"));
	symbol("akku");
}).catch(() => {});
symbol("akku", {
	bild: () => !akku || akku.charging && akku.level === 1 ? "" : p("M1.5 4.8h11.4v6.4H1.5zM14.8 7v2") + `<rect class="voll${akku.level < 0.2 && !akku.charging ? " rot" : ""}" x="2.8" y="6.1" width="${8.8 * akku.level}" height="3.8"/>`,
	tipp: () => akku ? [[t("Akku"), prozent(akku.level) + (akku.charging ? t(", lädt") : "")]] : [[t("Akku")]],
	tafel: () => ({ titel: t("Akku"), el: el("div", "inhalt", el("p", "", prozent(akku.level) + (akku.charging ? t(", lädt gerade") : "") + t(". Schnelle VMs brauchen viel Strom. Ohne Netzteil hilft es, sie auszuschalten, wenn du sie nicht brauchst."))) }),
});

setInterval(() => { if (!document.hidden) for (const n of ["ton", "netz", "system"]) symbol(n); }, 1000);
apps["ton"] = () => { laut.stumm = !laut.stumm; };
