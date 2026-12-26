/* sprache.js - Deutsch oder Englisch fuer das Terminal. Im Code stehen die Texte auf Deutsch, t() schlaegt sie im
 * Woerterbuch en.js nach:
 *   t("Neue VM")                    ein fester Text
 *   t`Auf Desktop ${k + 1}`         mit Werten darin, im Woerterbuch steht dann "Auf Desktop {0}"
 *   t("Auf Desktop {0}", k + 1)     dasselbe
 * Fehlt ein Text im Woerterbuch, bleibt er deutsch und steht in glappaFehlt (zum Nachtragen, in der Konsole).
 * Gewaehlt wird in "Aussehen", vorgegeben nach der Sprache des Browsers, gemerkt in glappaSprache (das liest auch
 * script.js, fuer das Menue der Laufschrift). Beim Umschalten kommt das Ereignis "glappasprache": wer feste Texte
 * gezeichnet hat, zeichnet sich dann neu. */
import EN from "./en.js";

const KEY = "glappaSprache";
export const SPRACHEN = { de: "Deutsch", en: "English" };
const gemerkt = globalThis.localStorage ? localStorage.getItem(KEY) : globalThis.name;   /* im Worker steht sie in seinem Namen (kern/vm.js) */
export let sprache = SPRACHEN[gemerkt] ? gemerkt : /^de\b/i.test(navigator.language || "de") ? "de" : "en";
/* Fuer Datum, Uhrzeit und Zahlen: auf Englisch die Form des Browsers, wenn er Englisch spricht (en-US, en-GB ...) */
export const ort = () => sprache === "de" ? "de-DE" : /^en\b/i.test(navigator.language) ? navigator.language : "en-GB";
export const fehlt = globalThis.glappaFehlt = new Set();

export function t(text, ...werte) {
	if (text.raw) text = text.reduce((a, s, i) => a + "{" + (i - 1) + "}" + s);   /* t`...${x}...` */
	let s = text;
	if (sprache === "en") {
		if (text in EN) s = EN[text]; else fehlt.add(text);
	}
	return werte.length ? s.replace(/\{(\d+)\}/g, (m, i) => i < werte.length ? werte[i] : m) : s;
}
/* Ein einzelnes Wort ohne Werte, etwa der Name eines Programms im Menue: gibt es keine Uebersetzung, bleibt es so */
export const wort = w => sprache === "en" && EN[w] || w;
/* Ein Name in beiden Sprachen, fuer die Suche im Menue (Alt+P): "aussehen" findet man auch als "appearance" */
export const beide = w => EN[w] ? [w, EN[w]] : [w];

/* Was in terminal.html selbst steht: die Tastenzeile fuers Handy */
function seite() {
	if (!globalThis.document?.getElementById("wm")) return;   /* nur im Terminal, nicht in der Secret Page oder im Rahmen von vm64 */
	document.documentElement.lang = sprache;
	for (const b of document.querySelectorAll("#keybar button")) {
		b.dataset.text ??= b.textContent;
		if (b.ariaLabel) b.dataset.label ??= b.ariaLabel;
		b.textContent = wort(b.dataset.text);
		if (b.dataset.label) b.ariaLabel = t(b.dataset.label);
	}
}
export function setzsprache(s) {
	if (!SPRACHEN[s] || s === sprache) return;
	sprache = s;
	localStorage.setItem(KEY, s);
	seite();
	dispatchEvent(new Event("glappasprache"));
}
seite();
