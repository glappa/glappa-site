/* video.js - entschluesselt und zeichnet das Video einer schnellen VM (turbo.js, videoweg) in einem eigenen Faden.
 * Gezeichnet wird mit WebGL: das Bild bleibt dabei auf der Grafikkarte. Auf einer gewoehnlichen Flaeche holt Firefox jedes erst
 * herunter und schickt es wieder hinauf, das kostet 11 bis 20 ms je Bild (WebGL: hoechstens 1). Auf dem Faden der Seite kamen
 * Maus, Tasten und alles andere so nur noch 20 bis 30 Mal je Sekunde dran.
 *
 * Herein:  { flaeche }                 die Zeichenflaeche, einmal am Anfang
 *          { b, neu, vw, vh, fw, fh }  ein Bild. neu: hier faengt ein Video an, vw x vh gross, auf einer Flaeche von fw x fh
 *          { leer }                    zu Ende: nichts Altes stehen lassen
 * Heraus:  { da }                      bis zu diesem Bild ist alles gezeichnet oder ausgelassen (das wievielte es war)
 *          { fehler }                  geht hier nicht
 *          { verloren }                der Anfang des Videos fehlt, oder der Browser hat Entschluessler oder Flaeche weggenommen */
let c, gl, ctx, dec = null, m = {}, nr = 0;
const zu = () => { if (dec && dec.state !== "closed") dec.close(); dec = null; };
function anfang(b) {      /* Profil und Stufe stehen im SPS, ganz vorn. Fehlt es, geht das alte Video weiter */
	const n = Math.min(b.length - 8, 200);
	let i = 0;
	while (i < n && !(b[i] === 0 && b[i + 1] === 0 && b[i + 2] === 1 && (b[i + 3] & 31) === 7)) i++;
	return i < n && "avc1." + [b[i + 4], b[i + 5], b[i + 6]].map(x => x.toString(16).padStart(2, "0")).join("");
}
/* Die Flaeche ist so gross wie das Bild von noVNC, dann liegen beide Punkt fuer Punkt aufeinander. Das Video ist oft groesser
 * (QEMU kodiert seine ganze Zeichenflaeche, z. B. 832 Punkte breit bei 819 sichtbaren, oder noch die vor dem Umstellen der
 * Groesse) und manchmal eine Zeile kleiner: es kommt 1:1 hinein, was darueber hinausgeht, faellt weg. Gestaucht waere alles
 * darin zu klein und laege nicht mehr unter den Rahmen der Seite. Wo es fehlt, scheint das Bild von noVNC durch. */
function male(v) {
	const w = Math.min(m.vw, m.fw, v.displayWidth), h = Math.min(m.vh, m.fh, v.displayHeight);
	if (c.width !== m.fw || c.height !== m.fh) { c.width = m.fw; c.height = m.fh; }
	if (gl) {
		gl.viewport(0, m.fh - h, w, h);
		gl.uniform2f(gl.teil, w / v.displayWidth, h / v.displayHeight);
		gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, v);
		gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
	} else ctx.drawImage(v, 0, 0, w, h, 0, 0, w, h);
	const da = v.timestamp / 1000;
	v.close();
	postMessage({ da });
}
const leer = () => gl ? gl.clear(gl.COLOR_BUFFER_BIT) : ctx.clearRect(0, 0, c.width, c.height);
function flaeche(neu) {
	c = neu;
	gl = c.getContext("webgl2", { antialias: false, depth: false, desynchronized: true, failIfMajorPerformanceCaveat: true });
	if (!gl) { ctx = c.getContext("2d", { desynchronized: true }); return; }
	const p = gl.createProgram();
	for (const [art, text] of [[gl.VERTEX_SHADER, `#version 300 es
		uniform vec2 teil;
		out vec2 t;
		void main() { vec2 p = vec2(gl_VertexID & 1, gl_VertexID >> 1); t = vec2(p.x, 1.0 - p.y) * teil; gl_Position = vec4(p * 2.0 - 1.0, 0, 1); }`], [gl.FRAGMENT_SHADER, `#version 300 es
		precision mediump float;
		uniform sampler2D b;
		in highp vec2 t;
		out vec4 f;
		void main() { f = vec4(texture(b, t).rgb, 1); }`]]) {
		const s = gl.createShader(art);
		gl.shaderSource(s, text);
		gl.compileShader(s);
		gl.attachShader(p, s);
	}
	gl.linkProgram(p);
	gl.useProgram(p);
	gl.teil = gl.getUniformLocation(p, "teil");
	gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
	for (const [k, w] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, w);
	c.addEventListener("webglcontextlost", () => { zu(); postMessage({ verloren: 1 }); });
}
function bild(e) {
	nr++;
	const codec = e.neu && anfang(e.b);
	if (e.neu) m = e;
	if (codec) {
		zu();
		const d = dec = new VideoDecoder({ output: male, error: f => { if (d === dec) panne(f); } });
		dec.configure({ codec, codedWidth: e.vw, codedHeight: e.vh, optimizeForLatency: true, hardwareAcceleration: "prefer-hardware" });
	}
	if (dec?.state !== "configured") return postMessage({ verloren: 1 });
	dec.decode(new EncodedVideoChunk({ type: codec ? "key" : "delta", timestamp: nr * 1000, data: e.b }));
}
/* Der Browser nimmt einem Tab im Hintergrund den Entschluessler weg, wenn er lange nichts tut */
const panne = f => { zu(); postMessage(f.name === "QuotaExceededError" ? { verloren: 1 } : { fehler: String(f) }); };
onmessage = ({ data: e }) => { try { e.flaeche ? flaeche(e.flaeche) : e.leer ? leer() : bild(e); } catch (f) { panne(f); } };
