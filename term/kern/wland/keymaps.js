










import { BASE_HEADER, BASE_ITEMS, BASE_TRAILER, LAYOUTS } from "./keymaps-data.js";
import { EVDEV, parseKeymap } from "./keymap.js";

export const KEYMAP_LAYOUTS = Object.freeze(Object.fromEntries(Object.entries(LAYOUTS).map(([name, l]) => [name, l.title])));
const texts = new Map();

export function layoutKeymap(name) {
	let text = texts.get(name);
	if (text !== undefined) return text;
	const layout = Object.hasOwn(LAYOUTS, name) ? LAYOUTS[name] : undefined;
	if (!layout) throw new Error(`wland: no built-in keyboard layout ${JSON.stringify(name)}`);
	const out = [BASE_HEADER];
	let at = 0;
	for (const op of layout.ops) {
		if (typeof op === "string") out.push(op);
		else if (op > 0) {
			for (let i = 0; i < op; i++) out.push(BASE_ITEMS[at + i]);
			at += op;
		} else at -= op;
	}
	out.push(BASE_TRAILER);
	text = out.join("");
	texts.set(name, text);
	return text;
}

export function matchLayout(map) {
	const entries = [];
	for (const [code, ch] of map instanceof Map ? map.entries() : map) {
		const evdev = EVDEV[code];
		if (evdev !== undefined && typeof ch === "string" && ch) entries.push([evdev, ch.toLowerCase()]);
	}
	if (!entries.length) return null;
	let best = null, bestScore = -1;
	for (const name of Object.keys(LAYOUTS)) {
		const info = parsed(name);
		let score = 0;
		for (const [evdev, ch] of entries) if (info.chars(evdev)[0]?.toLowerCase() === ch) score++;
		if (score > bestScore) {
			best = name;
			bestScore = score;
		}
	}
	return best;
}
const infos = new Map();
function parsed(name) {
	let info = infos.get(name);
	if (!info) infos.set(name, info = parseKeymap(layoutKeymap(name)));
	return info;
}

export async function detectLayout() {
	const kb = globalThis.navigator?.keyboard;
	if (!kb || typeof kb.getLayoutMap !== "function") return null;
	try {
		return matchLayout(await kb.getLayoutMap());
	} catch {
		return null;
	}
}
