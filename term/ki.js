/* ki.js - die KI hinter dem Helfer. Sie rechnet beim Besucher, nicht auf dem Server.
 *
 * term/wllama ist llama.cpp als WebAssembly: auf der Grafikkarte, wenn der Browser
 * WebGPU kann, sonst auf dem Prozessor. Das Modell ist Gemma 4 E2B (Apache-2.0), es
 * versteht Text, Bilder und Ton. Es kommt beim ersten Mal von huggingface.co und
 * bleibt danach im Browser liegen, dann geht es auch offline.
 */
import { t } from "./sprache.js";

export const GB = "3,2";
/* Die langen Zahlen sind der Stand, so aendert sich das Modell nie von allein. Vorher
 * verglichen mit Qwen3, Qwen3-VL und Qwen3.5: die schweifen ab oder erfinden Befehle. */
const HF = "https://huggingface.co/";
const MODELL = {
	url: HF + "unsloth/gemma-4-E2B-it-qat-GGUF/resolve/66a399f68ddd113b06dff02fca9523e55465d11d/gemma-4-E2B-it-qat-UD-Q4_K_XL.gguf",
	mmprojUrl: HF + "ggml-org/gemma-4-E2B-it-GGUF/resolve/2a8538c2e2d4687953a86c422c7c623cfd022880/mmproj-gemma-4-E2B-it-Q8_0.gguf",
};
export const PLATZ = 16384;                   /* so viele Tokens passen in ein Gespraech */
const DIR = new URL("wllama/", import.meta.url).href, V = "?4.0.0";

let ki = null;                                /* Promise auf die geladene KI */

/* Liegt das Modell schon im Browser? */
export const da = () => localStorage.getItem("glappaKi") === "gemma4";
const merk = ja => ja ? localStorage.setItem("glappaKi", "gemma4") : localStorage.removeItem("glappaKi");
export const grafikkarte = async () => !!(navigator.gpu && await navigator.gpu.requestAdapter().catch(() => null));

/* Ablage fuer die Modelldateien, in Stuecken: private Fenster erlauben keine Datei ueber
 * 2 GB. Was schon da ist, bleibt nach einem Abbruch liegen, der Rest kommt dazu. */
const STUECK = 2 ** 30;
class Ablage {
	isSupported() { return true; }
	canWriteAt() { return true; }
	async dir() { return (await navigator.storage.getDirectory()).getDirectoryHandle("ki", { create: true }); }
	async teile(key) {
		const d = await this.dir(), out = [];
		for (let i = 0; ; i++)
			try { out.push(await (await d.getFileHandle(key + "." + i)).getFile()); } catch (e) { return out; }
	}
	async read(key) { const t = await this.teile(key); return t.length ? new Blob(t) : null; }
	async getSize(key) { const t = await this.teile(key); return t.length ? t.reduce((n, f) => n + f.size, 0) : -1; }
	async write(key, stream, hint, pos = 0) {
		if (!pos) await this.delete(key);
		const d = await this.dir(), rd = stream.getReader();
		let w, nr;
		const auf = async () => {
			if (w) await w.close();
			nr = Math.floor(pos / STUECK);
			w = await (await d.getFileHandle(key + "." + nr, { create: true })).createWritable({ keepExistingData: pos % STUECK > 0 });
			await w.truncate(pos % STUECK);
			await w.seek(pos % STUECK);
		};
		await auf();
		try {
			for (let x; !(x = await rd.read()).done;)
				for (let b = x.value; b.length;) {
					if (Math.floor(pos / STUECK) !== nr) await auf();
					const n = Math.min(b.length, STUECK - pos % STUECK);
					await w.write(b.subarray(0, n));
					pos += n;
					b = b.subarray(n);
				}
		} finally { await w.close(); }
	}
	async list() {
		const sum = {};
		for await (const [n, h] of (await this.dir()).entries()) {
			const key = n.slice(0, n.lastIndexOf("."));
			sum[key] = (sum[key] || 0) + (await h.getFile()).size;
		}
		return Object.entries(sum).map(([key, size]) => ({ key, size }));
	}
	async delete(key) {
		const d = await this.dir();
		for (let i = 0; ; i++) try { await d.removeEntry(key + "." + i); } catch (e) { return; }
	}
}

const lib = () => import(DIR + "wllama.js" + V);
async function neu() {
	const { Wllama, LoggerWithoutDebug, CacheManager } = await lib();
	const k = new Wllama({ default: DIR + "wllama.wasm" + V }, { logger: LoggerWithoutDebug, suppressNativeLog: true, allowOffline: true,
		...(self.FileSystemFileHandle?.prototype.createWritable && { cacheManager: new CacheManager([new Ablage()]) }) });
	k.setCompat({ wasm: DIR + "compat.wasm" + V });
	return k;
}

/* Erst mit Grafikkarte. Reicht deren Speicher nicht, noch einmal ohne. */
async function lade(stand, signal) {
	for (const ohne of [{}, { n_gpu_layers: 0, mmproj_offload: false }]) {
		const k = await neu();
		try {
			await k.loadModelFromUrl(MODELL, { n_ctx: PLATZ, n_parallel: 1, signal, ...ohne,
				progressCallback: p => stand(p.loaded / p.total) });
			if (navigator.storage.persist) navigator.storage.persist();
			merk(true);
			return k;
		} catch (e) {
			await k.exit().catch(() => {});
			if (ohne.n_gpu_layers === 0 || signal.aborted || e.name === "QuotaExceededError" || e.type === "download_error") throw e;
		}
	}
}

/* messages wie bei OpenAI, ohne wird nur geladen. stand(0..1) beim Laden, text(bisher) bei jedem Stueck Antwort. */
export async function antworte(messages, { stand, text = () => {}, signal }) {
	const k = await (ki ??= lade(stand, signal).catch(e => { ki = null; merk(false); throw e; }));
	if (!messages) return "";
	stand(null);
	let s = "";
	try {
		for await (const c of await k.createChatCompletion({ messages, stream: true, max_tokens: 800, abortSignal: signal,
			temperature: 0.6, top_p: 0.8, top_k: 20, repeat_penalty: 1.05,
			chat_template_kwargs: { enable_thinking: false } }))   /* sonst gruebelt sie erst 10 Sekunden */
			if (c.choices[0]?.delta?.content) text(s += c.choices[0].delta.content);
	} catch (e) {
		if (!signal.aborted) { ki = null; k.exit().catch(() => {}); }   /* Grafiktreiber weg o. ae.: naechstes Mal neu laden */
		throw e;
	}
	return s.trim();
}
/* Schon mal starten, waehrend der Besucher noch tippt */
export const warm = () => da() && !ki && antworte(null, { stand() {}, signal: new AbortController().signal }).catch(() => {});

/* Tonstuecke zu Text, eins nach dem anderen: so passt auch eine lange Aufnahme */
export async function hoere(stuecke, { teil, ...rest }) {
	const out = [];
	for (const [i, data] of stuecke.entries()) {
		teil(i / stuecke.length);
		out.push(await antworte([{ role: "user", content: [{ type: "audio", data }, { type: "text",
			text: t("Schreib Wort für Wort mit, was hier gesagt wird, in der Sprache der Aufnahme und ohne Kommentar. Spricht niemand, beschreib in einem Satz in eckigen Klammern, was zu hören ist.") }] }], { ...rest, stand: x => x === null || rest.stand(x) }));
	}
	return out.join(" ");
}

/* Video in Einzelbilder zerlegen: [{ time, data }] */
export const zerlege = async (file, opt) => (await lib()).sampleVideoFrames(file, opt);

export async function vergiss() {
	const k = ki && await ki.catch(() => null);
	ki = null;
	if (k) await k.exit().catch(() => {});
	await (await neu()).modelManager.clear();
	merk(false);
}
