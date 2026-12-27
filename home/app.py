from flask import Flask, Response, request, send_file, jsonify, send_from_directory
from werkzeug.exceptions import HTTPException
import io, os, re, ssl, sys, json, uuid, threading, time, glob, subprocess, zipfile

# Repo-Wurzel (glappa-site/) — eine Ebene ueber home/. Von hier serviert die
# App ihre eigenen Assets (img, coursor) same-origin, damit der Downloader nicht
# auf die separate Domain glappa.de angewiesen ist (die diese Dateien u.U. gar
# nicht ausliefert -> fehlender Hintergrund / kaputte Bilder).
SITE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# yt-dlp uebernimmt Metadaten + Download + (per ffmpeg) MP3-Konvertierung.
try:
    import yt_dlp
except ImportError:
    yt_dlp = None

# Pinterest: yt-dlp hat dort zwar einen Extraktor, der kennt aber nur Videos -
# bei einem Bild-Pin bricht er mit "No video formats found" ab, und Bilder und
# GIFs sind der groesste Teil von Pinterest. home/pinterest.py loest einen Pin
# vollstaendig auf. Videos gehen danach trotzdem an yt-dlp (das kann HLS,
# getrennte Tonspuren und die MP3-Umwandlung) - selbst geholt werden nur
# Bilder und GIFs. Videos in einem Karussell uebersieht yt-dlp, dafuer gibt es
# _pin_ergaenzen().
try:
    import requests
    import pinterest
except ImportError:
    requests = None
    pinterest = None

# Rueckwaerts-Bildersuche von search.glappa.de (home/bildsuche.py).
try:
    from bildsuche import bildsuche
except ImportError:
    bildsuche = None

# Datei-Konverter: Pillow fuer Bilder, PyMuPDF (fitz) fuer PDF-Seiten <-> Bild.
# Beides reine Wheels (kein apt-Paket noetig) - Audio/Video laeuft ueber das
# ffmpeg-Binary, das schon fuer den YouTube-Downloader installiert ist.
try:
    from PIL import Image as PILImage, ImageOps
except ImportError:
    PILImage = None
try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None
# Optional: HEIC/HEIF (iPhone-Fotos) als Pillow-Format, Kamera-RAW (DNG, CR2, NEF ...).
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pillow_heif = None
try:
    import rawpy
except ImportError:
    rawpy = None

# ── SSL (optional; lokal ohne Certs -> Plain HTTP) ────────────────
context = None
try:
    _ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # fullchain.pem, NICHT cert.pem: cert.pem ist nur das eigene Zertifikat
    # ohne Let's-Encrypt-Zwischenzertifikat. Browser flicken die Luecke oft
    # selbst, strenge Programme nicht — curl, Python und manche Handys
    # meldeten "unable to verify the first certificate" (gefunden
    # 2026-12-10 von scripts/downloader-wache.py). Apache auf :443 schickte
    # die volle Kette schon immer.
    _ctx.load_cert_chain(
        '/etc/letsencrypt/live/home.glappa.de/fullchain.pem',
        '/etc/letsencrypt/live/home.glappa.de/privkey.pem'
    )
    context = _ctx
except (FileNotFoundError, ssl.SSLError, OSError):
    context = None  # dev mode

# ── Config ────────────────────────────────────────────────────────
# Production-Pfad mit Fallback auf lokales _downloads-Verzeichnis.
DOWNLOAD_DIR = os.environ.get('DOWNLOAD_DIR', '/home/glappa/Samba/')
try:
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
except (OSError, PermissionError):
    DOWNLOAD_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), '_downloads')
    os.makedirs(DOWNLOAD_DIR, exist_ok=True)

Downloader = Flask(__name__)
if bildsuche is not None:
    Downloader.register_blueprint(bildsuche)

class _Meldungen:
    """Der neueste Stand eines Downloads. Frueher lagen die Meldungen in einer
    Schlange, und wer sie abholte, hatte sie allein: Neu laden oder ein zweiter
    Tab verlor den Rest. Jetzt sieht jede Seite, die zuhoert, den Stand."""

    def __init__(self):
        self._c     = threading.Condition()
        self._nr    = 0
        self._zeit  = 0.0
        self._stand = {}

    def put(self, msg: dict) -> None:
        with self._c:
            alt = self._stand
            neu = {**alt, **msg, 'title': msg.get('title') or alt.get('title', '')}
            if 'note' in msg and 'naechster' not in msg:
                neu.pop('naechster', None)          # der Countdown ist vorbei
            self._stand, self._zeit = neu, time.time()
            self._nr += 1
            self._c.notify_all()

    def warte(self, nr: int, timeout: float):
        """Wartet auf etwas Neueres als nr. Gibt (nummer, stand oder None)."""
        with self._c:
            if not self._c.wait_for(lambda: self._nr != nr, timeout):
                return nr, None
            stand = dict(self._stand)
            if stand.get('naechster'):
                stand['naechster'] = max(1, round(stand['naechster'] - (time.time() - self._zeit)))
            return self._nr, stand


# job_id → { queue: _Meldungen, file_id, filename, born, bis, abbruch }
JOBS: dict = {}
JOBS_LOCK = threading.Lock()

# Wie lange ein Job-Eintrag im Speicher bleibt. Die zugehoerige Datei ist
# nach cleanup_later() schon nach 900s geloescht — danach braucht den
# Eintrag niemand mehr (auch serve_file nicht, das nur den Dateinamen
# nachschlaegt). Ohne dieses Limit wuchs JOBS mit JEDEM Download weiter:
# ein Dienst, der wochenlang durchlaeuft, wird davon langsam fett.
JOB_TTL = 3600

# Startzeitpunkt fuer /healthz (Uptime -> verraet im Log, ob der Prozess
# zwischendurch neu gestartet ist).
START_TIME = time.time()

# ── Embedded HTML (Glappa Retro Style) ────────────────────────────
# Basis-URL wird per Request bestimmt -> lokal zeigt's auf localhost:8099,
# in Production auf https://home.glappa.de. Siehe _glappa_base() weiter unten.
INDEX_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="de">
<head>
<meta charset="UTF-8">
<meta name="darkreader-lock">
<script>for (const e of document.querySelectorAll('.darkreader--fallback')) e.remove()</script>
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>YT.DL &mdash; Glappa</title>
<link rel="icon" href="/img/favicon.ico">
<style>
  /* Web-Font: Comic Neue als Comic-Sans-Ersatz fuer Clients ohne
     "Comic Sans MS" (Android/iOS/Linux) -> Look wie Firefox Desktop. */
  @font-face {{ font-family: 'Comic Neue'; font-weight: 400; font-display: swap;
    src: url('/img/schrift/ComicNeue-Regular.woff') format('woff'); }}
  @font-face {{ font-family: 'Comic Neue'; font-weight: 700; font-display: swap;
    src: url('/img/schrift/ComicNeue-Bold.woff') format('woff'); }}
  :root {{
    --neon-green: #00ff00;
    --neon-pink:  #ff00ff;
    --neon-yellow:#ffff00;
    --neon-cyan:  #00ffff;
    --bg-card:    rgba(0,0,0,0.65);
    --border:     #555;
  }}
  *, *::before, *::after {{ box-sizing: border-box; margin:0; padding:0; }}

  html, body {{
    min-height: 100vh;
    background-image: url('/img/gif/background.gif');
    background-repeat: repeat;
    background-attachment: fixed;
    color: #fff;
    font-family: "Comic Sans MS", "Comic Sans", "Comic Neue", cursive, sans-serif;
    cursor: url('/coursor/WoW%20Cursor.cur'), auto;
    overflow-x: hidden;
  }}
  a {{ color: var(--neon-cyan); }}
  a:visited {{ color: var(--neon-yellow); }}

  /* ---------- Marquees (scrollen, Inhalt zufaellig per JS) ---------- */
  .marquee {{
    width: 100%;
    overflow: hidden;
    background: var(--neon-pink);
    white-space: nowrap;
    padding: 4px 0;
  }}
  .marquee span {{
    display: inline-block;
    padding-left: 100%;
    font-weight: bold;
    color: #000;
    letter-spacing: 2px;
  }}
  @keyframes scroll-left {{
    0%   {{ transform: translateX(0); }}
    100% {{ transform: translateX(-100%); }}
  }}
  /* Marquees fixiert: oben immer im Kopf, unten immer am Viewport-Rand */
  .marquee--top,
  .marquee--bottom {{
    position: fixed;
    left: 0;
    z-index: 900;
  }}
  .marquee--top    {{ top: 0; }}
  .marquee--bottom {{ bottom: 0; margin: 0; }}
  /* Der Footer sitzt immer ganz unten: Bleibt im Fenster Platz uebrig, liegt
     er zwischen dem Downloader und dem Footer. */
  body {{
    padding-top: 32px;
    padding-bottom: 32px;
    display: flex; flex-direction: column;
  }}

  /* ---------- Header ---------- */
  .header {{
    display: flex; align-items: center; justify-content: center;
    gap: 12px; flex-wrap: wrap; margin-top: 16px;
  }}
  .alien {{ flex: 0 0 auto; }}
  .welcome-img {{ max-width: 60vw; height: auto; }}

  /* ---------- Page-Banner (eigener Header) ---------- */
  .page-banner {{
    display: inline-flex; flex-direction: column;
    align-items: center; text-align: center;
    font-family: "Comic Sans MS", "Comic Sans", "Comic Neue", cursive, sans-serif;
    user-select: none; padding: 4px 14px;
  }}
  .page-banner h1 {{
    margin: 0;
    font-size: clamp(2rem, 8vw, 4rem);
    font-weight: 900; letter-spacing: 4px;
    color: var(--neon-pink);
    text-shadow:
      1px 1px 0 #ff66cc,
      2px 2px 0 #cc00aa,
      3px 3px 0 #990088,
      4px 4px 0 #660055,
      5px 5px 12px rgba(0,0,0,0.8),
      0 0 18px var(--neon-pink);
  }}
  .page-banner pre {{
    font-family: "Courier New", monospace;
    font-size: clamp(0.65rem, 1.4vw, 0.95rem);
    color: var(--neon-cyan);
    text-shadow: 0 0 5px var(--neon-cyan);
    margin: 4px 0 0; line-height: 1.05; white-space: pre;
  }}
  /* Die Kassette traegt die Farben des Downloaders darunter: Gehaeuse wie sein
     Rahmen, Schild wie seine Ueberschriften, Band wie der DOWNLOAD-Knopf. Beim
     Laden drehen sich die Spulen, und das Band fuellt sich (setBar). */
  .page-banner .kassette {{
    color: var(--neon-pink); text-shadow: 0 0 5px var(--neon-pink);
    font-weight: bold; line-height: 0.92; text-align: left; margin-top: 10px;
  }}
  .kassette .schild {{ color: var(--neon-yellow); text-shadow: 0 0 5px var(--neon-yellow); }}
  .kassette .rad, .kassette .spule {{ color: var(--neon-cyan); text-shadow: 0 0 5px var(--neon-cyan); }}
  .kassette .band {{ color: var(--neon-green); text-shadow: 0 0 5px var(--neon-green); }}
  .kassette .spule {{ font-style: normal; }}
  .kassette .spule::before {{ content: '+'; }}
  .kassette.laeuft .spule::before {{ animation: spule 0.5s step-end infinite; }}
  @keyframes spule {{ 0% {{ content: '|'; }} 25% {{ content: '/'; }} 50% {{ content: '-'; }} 75% {{ content: '\\005c'; }} }}
  .page-banner.yellow h1 {{
    color: var(--neon-yellow);
    text-shadow:
      1px 1px 0 #ffff66, 2px 2px 0 #cccc00, 3px 3px 0 #999900,
      4px 4px 0 #666600, 5px 5px 12px rgba(0,0,0,0.8),
      0 0 18px var(--neon-yellow);
  }}

  /* ---------- Navigation ---------- */
  .nav {{
    display: flex; flex-wrap: wrap; justify-content: center;
    gap: 6px 10px; font-size: clamp(1rem, 3vw, 1.4rem);
    margin: 10px 0;
  }}
  .nav a {{ text-decoration: none; padding: 2px 6px; display: inline-block; }}
  .nav a:hover {{ text-shadow: 0 0 8px var(--neon-cyan); }}
  .nav a.current {{
    color: var(--neon-yellow);
    text-shadow: 0 0 8px var(--neon-yellow);
    text-decoration: underline;
  }}
  .nav .sep {{ color: var(--neon-yellow); }}

  /* ---------- Downloader Card ---------- */
  .card {{
    max-width: 620px; width: 100%;
    margin: 24px auto;
    background: var(--bg-card);
    border: 4px ridge var(--neon-pink);
    padding: 24px;
  }}

  .lbl {{
    display: block;
    color: var(--neon-yellow);
    font-weight: bold;
    letter-spacing: 1px;
    text-shadow: 0 0 6px var(--neon-yellow);
    margin: 14px 0 6px;
  }}
  .lbl:first-child {{ margin-top: 0; }}

  /* URL row */
  .url-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .url-row input {{
    flex: 1 1 240px; min-width: 0;
    background: #000;
    border: 2px inset var(--border);
    color: var(--neon-green);
    font-family: "Courier New", monospace;
    font-size: 0.95rem;
    padding: 8px 10px;
    outline: none;
  }}
  .url-row input:focus {{
    border-color: var(--neon-pink);
    box-shadow: 0 0 8px var(--neon-pink);
  }}

  /* Preview */
  #preview {{
    display: none;
    background: rgba(0,0,0,0.7);
    border: 2px dashed var(--neon-cyan);
    padding: 10px;
    margin-top: 10px;
    gap: 12px;
    align-items: center;
    overflow: hidden;
  }}
  #preview.show {{ display: flex; }}
  #preview img {{
    width: 120px; height: 68px; object-fit: cover;
    border: 2px solid #000; flex-shrink: 0;
  }}
  .preview-content {{ flex: 1; min-width: 0; }}
  .preview-title {{
    font-size: 0.95rem; font-weight: bold; line-height: 1.3;
    margin-bottom: 4px;
    word-wrap: break-word;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
    color: var(--neon-green);
  }}
  .preview-meta {{ font-size: 0.78rem; color: var(--neon-cyan); }}

  /* Mehrere Videos in einem Pinterest-Post */
  #clipWrap {{ display: none; }}
  #clipWrap.show {{ display: block; }}
  .clip-row {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }}
  .clip-row .clip-btn {{ position: relative; padding: 0; aspect-ratio: 1; overflow: hidden; }}
  .clip-btn img {{ display: block; width: 100%; height: 100%; object-fit: cover; opacity: 0.6; }}
  .clip-btn.on img, .clip-btn:hover img, .clip-row.alle img {{ opacity: 1; }}
  .clip-btn.on {{ box-shadow: 0 0 10px var(--neon-pink); }}
  .clip-btn span {{
    position: absolute; left: 0; bottom: 0; padding: 1px 7px;
    background: #000; color: var(--neon-yellow); text-shadow: none; font-size: 0.85rem;
  }}
  .clip-alle {{ width: 100%; margin-top: 8px; }}

  /* Format / Quality toggle buttons */
  .fmt-row {{ display: flex; gap: 8px; }}
  .toggle-btn {{
    flex: 1;
    padding: 8px;
    background: #111;
    border: 3px outset var(--border);
    color: #aaa;
    font-family: "Comic Sans MS", "Comic Neue", cursive, sans-serif;
    font-weight: bold;
    font-size: 0.95rem;
    cursor: pointer;
  }}
  .toggle-btn.on {{
    color: var(--neon-pink);
    border-color: var(--neon-pink);
    text-shadow: 0 0 6px var(--neon-pink);
    background: #222;
  }}
  .toggle-btn:active {{ border-style: inset; }}

  #qualWrap {{ display: none; }}
  #qualWrap.show {{ display: block; }}
  .qual-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .qual-row .toggle-btn {{ flex: 1 1 90px; }}

  /* Download button */
  .dl-btn {{
    width: 100%;
    padding: 14px;
    margin-top: 18px;
    background: #000;
    border: 4px outset var(--neon-green);
    color: var(--neon-green);
    font-family: "Comic Sans MS", "Comic Neue", cursive, sans-serif;
    font-size: 1.4rem;
    font-weight: bold;
    letter-spacing: 2px;
    cursor: pointer;
    text-shadow:
      0 0 6px var(--neon-green),
      0 0 12px var(--neon-green);
  }}
  .dl-btn:hover:not(:disabled) {{
    color: var(--neon-yellow);
    border-color: var(--neon-yellow);
    text-shadow: 0 0 6px var(--neon-yellow), 0 0 12px var(--neon-yellow);
  }}
  .dl-btn:active {{ border-style: inset; }}
  .dl-btn:disabled {{ opacity: 0.4; cursor: not-allowed; }}

  /* Progress */
  #progressBox {{ display: none; margin-top: 18px; }}
  #progressBox.show {{ display: block; }}
  .prog-title {{
    font-size: 0.9rem;
    margin-bottom: 8px;
    color: var(--neon-cyan);
    word-wrap: break-word;
    line-height: 1.3;
  }}
  .track {{
    width: 100%; height: 14px;
    background: #000;
    border: 2px inset var(--border);
    overflow: hidden;
    margin-bottom: 6px;
  }}
  .bar {{
    height: 100%; width: 0%;
    background: var(--neon-pink);
    box-shadow: inset 0 0 6px #fff;
    transition: width 0.35s ease;
  }}
  .bar.done {{ background: var(--neon-green); transition: none; }}
  .prog-meta {{
    display: flex; justify-content: space-between; flex-wrap: wrap; gap: 4px 12px;
    font-family: "Courier New", monospace;
    font-size: 0.78rem; color: var(--neon-yellow);
  }}

  /* Warteschlange */
  #queueBox {{
    display: none; margin-top: 18px; padding: 12px 14px;
    background: #000; border: 3px double var(--neon-yellow); line-height: 1.45;
  }}
  #queueBox.show {{ display: block; }}
  #queueBox .q-kopf {{ color: var(--neon-yellow); font-weight: bold; letter-spacing: 1px; text-align: center; }}
  #queueBox .q-zeit {{
    font-family: "Courier New", monospace; font-weight: bold; text-align: center;
    font-size: clamp(1.6rem, 8vw, 2.4rem); color: var(--neon-green);
    text-shadow: 0 0 8px var(--neon-green); font-variant-numeric: tabular-nums;
  }}
  #queueBox .q-wann {{ text-align: center; color: var(--neon-cyan); font-size: 0.95rem; }}
  #queueBox .q-text {{ margin-top: 10px; font-size: 0.9rem; color: #fff; }}
  #queueBox .q-mehr {{ margin-top: 6px; font-size: 0.8rem; color: #bbb; }}
  #queueBox button {{
    display: block; margin: 12px auto 0; padding: 6px 14px; cursor: pointer;
    background: #111; color: #ccc; border: 2px outset var(--border);
    font-family: inherit; font-size: 0.85rem;
  }}
  #dateiLink {{ display: none; margin-top: 8px; font-weight: bold; }}
  #dateiLink.show {{ display: inline-block; }}
  #progressBox.wartet .track, #progressBox.wartet .prog-meta {{ display: none; }}

  /* Status */
  #status {{ margin-top: 12px; font-size: 0.85rem; min-height: 1.1rem; color: #ccc; }}
  #status.err {{ color: var(--neon-pink); text-shadow: 0 0 6px var(--neon-pink); }}
  #status.warte {{ color: var(--neon-yellow); }}
  #status.ok  {{ color: var(--neon-green); text-shadow: 0 0 6px var(--neon-green); }}

  /* ---------- Footer ---------- */
  .footer {{ margin-top: auto; padding: 30px 0; text-align: center; }}
  .footer-actions {{ display: flex; justify-content: center; gap: 14px; flex-wrap: wrap; margin: 10px 0; }}
  .copyright {{ color: #ff0000; font-weight: bold; }}
  .firefox img {{ max-width: 90%; height: auto; }}
  .badges {{ display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 6px; margin: 14px auto; max-width: 900px; }}
  .badges img {{ height: 31px; width: auto; }}

  /* ---------- Glitzer am Cursor ---------- */
  .sparkle {{
    position: fixed; pointer-events: none; z-index: 9999; user-select: none;
    text-shadow: 0 0 6px currentColor, 0 0 12px currentColor;
    animation: sparkle-fade 0.9s ease-out forwards;
  }}
  @keyframes sparkle-fade {{
    0%   {{ transform: scale(1)   translateY(0)    rotate(0deg);   opacity: 1; }}
    100% {{ transform: scale(0.2) translateY(-30px) rotate(180deg); opacity: 0; }}
  }}

  @media (max-width: 600px) {{
    .badges img {{ height: 24px; }}
    .card {{ padding: 16px; }}
    .dl-btn {{ font-size: 1.15rem; }}
  }}
</style>
</head>
<body>

  <div class="marquee marquee--top">
    <span>&#9733; YT.DL &#9733; MP3 / MP4 RIPPER &#9733; POWERED BY GLAPPA &#9733; </span>
  </div>

  <header class="header">
    <img class="alien" src="/img/gif/alien-dance-klein.gif" alt="" width="70" height="98">
    <div class="page-banner yellow">
      <h1>YT ▸ RIP ▸ MP3</h1>
<pre class="kassette" id="kassette" aria-hidden="true">
 _________________________________________ 
|  _____________________________________  |
| |                                     | |
| |  <b class="schild">A</b>   <b class="schild">rip them all yo</b>     <b class="schild">MP3 / MP4</b>  | |
| |-------------------------------------| |
| |    <b class="rad">___</b>      ___________      <b class="rad">___</b>    | |
| |   <b class="rad">/ </b><i class="spule"></i><b class="rad"> \\</b>    |<b class="band" id="band">===        </b>|    <b class="rad">/ </b><i class="spule"></i><b class="rad"> \\</b>   | |
| |   <b class="rad">\\___/</b>    |___________|    <b class="rad">\\___/</b>   | |
| |_____________________________________| |
|       ___________________________       |
|      /   o    [ ]     [ ]    o   \\      |
|_____/_____________________________\\_____|
</pre>
    </div>
    <img class="alien" src="/img/gif/alien-dance-klein.gif" alt="" width="70" height="98">
  </header>

  <nav class="nav">
    <a href="{glappa}/index.html">&larr; Glappa</a>
    <span class="sep">|</span>
    <a href="{glappa}/terminal.html">Terminal</a>
    <span class="sep">|</span>
    <a href="{glappa}/page1.html">Video</a>
    <span class="sep">|</span>
    <a href="{glappa}/bounce.html">Bounce</a>
    <span class="sep">|</span>
    <a href="{home}">Home</a>
    <span class="sep">|</span>
    <a href="https://search.glappa.de/" target="_blank" rel="noopener">Search</a>
    <span class="sep">|</span>
    <a href="{glappa}/secret/pilzskip.html">SUPER Secret Page</a>
  </nav>

  <main class="card">
    <span class="lbl">&#9733; YOUTUBE / PINTEREST URL &#9733;</span>
    <div class="url-row">
      <input type="url" id="urlInput" placeholder="Link hier einfügen" aria-label="YouTube- oder Pinterest-Link">
    </div>

    <div id="preview">
      <img id="thumb" src="" alt="">
      <div class="preview-content">
        <div class="preview-title" id="pTitle"></div>
        <div class="preview-meta"  id="pMeta"></div>
      </div>
    </div>

    <div id="clipWrap">
      <span class="lbl" id="clipLbl"></span>
      <div class="clip-row" id="clipRow"></div>
      <button type="button" class="toggle-btn clip-alle" id="clipAlle" onclick="waehleClip('alle')"></button>
    </div>

    <div id="fmtWrap">
      <span class="lbl">&#9733; FORMAT &#9733;</span>
      <div class="fmt-row">
        <button class="toggle-btn on" data-fmt="mp3" onclick="setFmt(this)">&#9658; MP3</button>
        <button class="toggle-btn"   data-fmt="mp4" onclick="setFmt(this)">&#9632; MP4</button>
      </div>
    </div>

    <span class="lbl" id="fileNote" style="display:none"></span>

    <div id="qualWrap">
      <span class="lbl">&#9733; QUALITY &#9733;</span>
      <div class="qual-row">
        <button class="toggle-btn"    data-q="360p"  onclick="setQ(this)">360p</button>
        <button class="toggle-btn"    data-q="720p"  onclick="setQ(this)">720p</button>
        <button class="toggle-btn on" data-q="1080p" onclick="setQ(this)">1080p</button>
        <button class="toggle-btn"    data-q="best"  onclick="setQ(this)">BEST</button>
      </div>
    </div>

    <button class="dl-btn" id="dlBtn" onclick="startDownload()">&#9733; DOWNLOAD &#9733;</button>

    <div id="progressBox">
      <div class="prog-title" id="progTitle"></div>
      <div class="track"><div class="bar" id="bar"></div></div>
      <div class="prog-meta">
        <span id="pPct">0%</span>
        <span id="pSize">&mdash;</span>
        <span id="pSpeed">&mdash;</span>
        <span id="pEta">&mdash;</span>
      </div>
    </div>

    <div id="queueBox">
      <div class="q-kopf">&#9733; IN DER WARTESCHLANGE &#9733;</div>
      <div class="q-zeit" id="qZeit" role="timer"></div>
      <div class="q-wann" id="qWann"></div>
      <div class="q-text">YouTube blockt den Server gerade. Dein Video l&auml;dt von selbst, sobald es wieder geht.
        Du kannst die Seite auch zumachen und sp&auml;ter wiederkommen, dann geht es hier weiter.</div>
      <div class="q-mehr" id="qMehr"></div>
      <button type="button" onclick="nichtWarten()">Nicht mehr warten</button>
    </div>

    <div id="status" role="status"></div>
    <a id="dateiLink" href="#">Nichts passiert? Hier speichern.</a>
    <div id="tunesHint" style="display:none;margin-top:14px;text-align:center">
      <a id="tunesLink" href="#" target="_blank" style="
        display:inline-block;padding:10px 22px;
        background:#000;border:3px outset var(--neon-green);
        color:var(--neon-green);font-size:1.1rem;font-weight:bold;
        text-decoration:none;letter-spacing:1px;
        text-shadow:0 0 6px var(--neon-green),0 0 12px var(--neon-green);">
        &#9836; In Tunes öffnen &rarr;
      </a>
      <div style="font-size:0.78rem;color:#888;margin-top:6px">
        Datei ins Player-Fenster ziehen oder über "Dateien wählen" laden
      </div>
    </div>
  </main>

  <footer class="footer">
    <div class="footer-actions">
      <a href="mailto:lex@glappa.de?subject=Your Website so COOL! ;)">
        <img src="/img/gif/animail1.gif" alt="You Got Mail!" width="88" height="31">
      </a>
      <a href="{glappa}/index.html">
        <img src="/img/gif/anihome1.gif" alt="Home" width="88" height="31">
      </a>
    </div>

    <p class="copyright">Copyright <span id="year"></span>, Glappa</p>

    <div class="firefox">
      <a href="https://www.firefox.com">
        <img src="/img/gif/userlovefirefox7dm4aroh2dt9.gif" alt="GO DOWNLOAD FIREFOX!" width="405" height="25">
      </a>
    </div>

    <div class="badges">
      <img src="/img/gif/allbrowsers.gif" alt="" width="109" height="31">
      <img src="/img/gif/blinktastic_spongebob.gif" alt="" width="150" height="20">
      <img src="/img/gif/browser1.gif" alt="" width="88" height="31">
      <img src="/img/gif/browsers.gif" alt="" width="264" height="31">
      <img src="/img/gif/counter3.gif" alt="" width="88" height="31">
      <img src="/img/gif/external-content.duckduckgo.com.gif" alt="" width="568" height="200">
      <img src="/img/gif/hacker.gif" alt="" width="88" height="31">
      <img src="/img/gif/hugsnotdrugs.gif" alt="" width="150" height="20">
    </div>

    <div class="marquee marquee--bottom">
      <span>&#9733; HAPPY DOWNLOADING &#9733; KEINE GEWAEHR &#9733; ENJOY YOUR JAMS &#9733; </span>
    </div>
  </footer>

<script>
let fmt = 'mp3', quality = '1080p';
let evtSrc = null;

// ── Preview ──────────────────────────────────────────────────────
// Die Vorschau gehoert immer zu genau einem Link (infoUrl). Frueher blieb sie
// stehen, wenn der naechste Link scheiterte: Unter einem YouTube-Link hing
// dann das alte Pinterest-Bild, und MP3/MP4 war nicht mehr waehlbar.
let infoUrl = '', infoNr = 0;

function clearInfo() {{
  infoUrl = '';
  infoNr++;                       // eine noch laufende Antwort gilt nicht mehr
  document.getElementById('preview').classList.remove('show');
  document.getElementById('thumb').removeAttribute('src');
  document.getElementById('pTitle').textContent = '';
  document.getElementById('pMeta').textContent  = '';
  zeigeClips([], 0);
  showKind('');
}}

// Links ohne https:// davor gehen auch.
function linkImFeld() {{
  const v = document.getElementById('urlInput').value.trim();
  return v && !/^https?:/i.test(v) && /^[\\w-]+(\\.[\\w-]+)+\\//.test(v) ? 'https://' + v : v;
}}

function zeigeVorschau(titel, bild, zeile) {{
  document.getElementById('thumb').src          = bild;
  document.getElementById('pTitle').textContent = titel;
  document.getElementById('pMeta').textContent  = zeile;
  document.getElementById('preview').classList.add('show');
}}

// Titel und Bild gibt YouTube jeder Webseite direkt (oEmbed). Das geht sofort
// und auch dann, wenn YouTube den Server gerade blockt.
async function schnelleVorschau(url, nr) {{
  if (!/^https?:\\/\\/([\\w-]+\\.)?(youtube\\.com|youtu\\.be)\\//i.test(url)) return;
  try {{
    const r = await fetch('https://www.youtube.com/oembed?format=json&url=' + encodeURIComponent(url),
                          {{credentials: 'omit', referrerPolicy: 'no-referrer'}});
    if (!r.ok) return;
    const d = await r.json();
    if (nr === infoNr && !document.getElementById('preview').classList.contains('show'))
      zeigeVorschau(d.title || '', d.thumbnail_url || '', d.author_name || '');
  }} catch(e) {{}}
}}

// Wer schon auf DOWNLOAD gedrueckt hat, sieht dort den Stand des Downloads.
// Die spaete Antwort auf die Vorschau darf ihn nicht ueberschreiben.
function infoSt(msg, cls) {{
  if (!lauf && !document.getElementById('dlBtn').disabled) setSt(msg, cls);
}}

async function fetchInfo() {{
  const url = linkImFeld();
  if (!url) return;
  if (url !== infoUrl) clearInfo();
  infoUrl = url;
  const nr = ++infoNr;
  infoSt('Video wird gesucht …', '');
  schnelleVorschau(url, nr);
  try {{
    const r = await fetch('/info', {{
      method: 'POST',
      headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{url}})
    }});
    const d = await r.json();
    if (nr !== infoNr) return;    // inzwischen steht ein anderer Link im Feld
    if (!r.ok) {{ infoSt(d.error || 'Das hat nicht geklappt.', r.status === 503 ? 'warte' : 'err'); return; }}
    zeigeVorschau(d.title, d.thumb, (d.duration ? fmtDur(d.duration) + ' · ' : '') + (d.channel || ''));
    showKind(d.kind || '');
    zeigeClips(d.clips || [], d.clip || 0);
    infoSt('', '');
  }} catch(e) {{ if (nr === infoNr) infoSt('Der Server antwortet nicht. Versuch es gleich nochmal.', 'err'); }}
}}

function fmtDur(s) {{
  const m = Math.floor(s/60), sec = s%60;
  return m + ':' + String(sec).padStart(2,'0');
}}

// ── Mehrere Videos in einem Pinterest-Post ───────────────────────
// clip: null = nur eine Datei, sonst die Nummer (ab 0) oder 'alle'.
let clips = [], clip = null;

function zeigeClips(liste, vorne) {{
  clips = liste;
  clip = null;
  const reihe = document.getElementById('clipRow');
  reihe.textContent = '';
  document.getElementById('clipWrap').classList.toggle('show', liste.length > 1);
  if (liste.length < 2) return;
  const wort = liste.every(c => c.kind === 'video') ? 'VIDEOS' : 'DATEIEN';
  document.getElementById('clipLbl').textContent  = '★ ' + liste.length + ' ' + wort + ' IN DIESEM POST ★';
  document.getElementById('clipAlle').textContent = '★ ALLE ' + liste.length + ' ' + wort + ' (ZIP)';
  liste.forEach((c, i) => {{
    const b = document.createElement('button'), bild = document.createElement('img'), nr = document.createElement('span');
    b.type = 'button';
    b.className = 'toggle-btn clip-btn';
    b.setAttribute('aria-label', (c.kind === 'video' ? 'Video ' : 'Bild ') + (i + 1));
    b.onclick = () => waehleClip(i);
    bild.src = c.thumb; bild.alt = '';
    nr.textContent = i + 1;
    b.append(bild, nr);
    reihe.append(b);
  }});
  waehleClip(vorne);              // das Titelbild des Posts, wie bei Pinterest
}}

function waehleClip(i) {{
  clip = i;
  const alle = document.getElementById('clipAlle');
  document.getElementById('clipRow').classList.toggle('alle', i === 'alle');
  [...document.getElementById('clipRow').children, alle].forEach((b, n) => {{
    const an = b === alle ? i === 'alle' : n === i;
    b.classList.toggle('on', an);
    b.setAttribute('aria-pressed', an);
  }});
  if (i === 'alle') {{ showKind('zip'); return; }}
  const c = clips[i];
  document.getElementById('thumb').src = c.thumb;
  document.getElementById('pMeta').textContent = (c.duration ? fmtDur(c.duration) + ' · ' : '') + 'Pinterest';
  showKind(c.kind);
}}

// Ein Pin ohne Video ist schon eine fertige Datei - da gibt es kein MP3
// oder MP4 zu waehlen, sie kommt so, wie sie bei Pinterest liegt. Genauso
// die ZIP mit allen Videos eines Posts.
function showKind(kind) {{
  const datei = (kind === 'gif' || kind === 'image' || kind === 'zip');
  document.getElementById('fmtWrap').style.display = datei ? 'none' : '';
  document.getElementById('qualWrap').classList.toggle('show', !datei && fmt === 'mp4');
  const note = document.getElementById('fileNote');
  note.textContent = datei
    ? '★ ' + (kind === 'zip' ? 'ALLES IN EINER ZIP-DATEI' : kind === 'gif' ? 'GIF' : 'BILD') + ' — KOMMT IM ORIGINAL ★'
    : '';
  note.style.display = datei ? '' : 'none';
}}

// ── Toggles ──────────────────────────────────────────────────────
function setFmt(btn) {{
  document.querySelectorAll('[data-fmt]').forEach(b => b.classList.remove('on'));
  btn.classList.add('on'); fmt = btn.dataset.fmt;
  document.getElementById('qualWrap').classList.toggle('show', fmt === 'mp4');
}}
function setQ(btn) {{
  document.querySelectorAll('[data-q]').forEach(b => b.classList.remove('on'));
  btn.classList.add('on'); quality = btn.dataset.q;
}}

// ── Warteschlange ────────────────────────────────────────────────
// Der Server schickt Sekunden bis zum naechsten Versuch, gezaehlt wird hier.
// So stimmt die Anzeige auch zwischen zwei Nachrichten (alle 20 s eine).
const TITEL = document.title;
let warte = null, warteUhr = 0;

function uhrzeit(ms) {{
  return new Date(ms).toLocaleTimeString('de-DE', {{hour: '2-digit', minute: '2-digit'}});
}}
function zeigeWarte(d) {{
  const jetzt = Date.now();
  warte = {{um: jetzt + d.naechster * 1000}};
  const mehr = [];
  if (d.versuche) mehr.push(d.versuche === 1 ? 'Bisher 1 Versuch' : 'Bisher ' + d.versuche + ' Versuche');
  if (d.sperre >= 60) mehr.push('YouTube blockt seit ' + uhrzeit(jetzt - d.sperre * 1000) + ' Uhr');
  if (d.rest) mehr.push('Gewartet wird bis ' + uhrzeit(jetzt + d.rest * 1000) + ' Uhr');
  if (d.naechster) document.getElementById('qMehr').textContent = mehr.join(' · ');
  document.getElementById('queueBox').classList.add('show');
  document.getElementById('progressBox').classList.add('wartet');
  clearInterval(warteUhr);
  warteUhr = setInterval(tickWarte, 500);
  tickWarte();
}}
function tickWarte() {{
  if (!warte) return;
  const s = Math.max(0, Math.ceil((warte.um - Date.now()) / 1000));
  const t = Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0');
  document.getElementById('qZeit').textContent = s ? t : 'JETZT';
  document.getElementById('qWann').textContent = s
    ? 'bis zum nächsten Versuch (um ' + uhrzeit(warte.um) + ' Uhr)'
    : 'Neuer Versuch bei YouTube läuft …';
  document.title = (s ? '⏳ ' + t : '⏳ Versuch läuft') + ' · ' + TITEL;
}}
function warteEnde() {{
  clearInterval(warteUhr);
  if (warte) document.title = TITEL;
  warte = null;
  document.getElementById('queueBox').classList.remove('show');
  document.getElementById('progressBox').classList.remove('wartet');
}}

// ── Download ─────────────────────────────────────────────────────
// Der laufende Download steht im Speicher des Browsers. Neu laden oder die
// Seite zumachen bricht nichts ab: beim naechsten Besuch geht es hier weiter.
const MERK = 'ytdl';
let lauf = null;                  // {{id, url, fmt, quality, titel, seit, wartet}}

function gemerkt() {{
  try {{ return JSON.parse(localStorage.getItem(MERK)) || null; }} catch(e) {{ return null; }}
}}
function merke(a) {{
  try {{ a ? localStorage.setItem(MERK, JSON.stringify(a)) : localStorage.removeItem(MERK); }} catch(e) {{}}
}}

function startDownload() {{
  const url = linkImFeld();
  if (!url) {{ setSt('Erst einen Link einfügen.', 'err'); return; }}
  if (url !== infoUrl) clearInfo();
  stelleAn({{url, fmt, quality, clip, titel: document.getElementById('pTitle').textContent, seit: Date.now()}});
}}

function nichtWarten() {{
  if (evtSrc) evtSrc.close();
  if (lauf) fetch('/cancel/' + lauf.id, {{method: 'POST'}}).catch(() => {{}});
  merke(lauf = null);
  warteEnde(); unlock();
  document.getElementById('progressBox').classList.remove('show');
  setSt('', '');
}}

function zeigeLauf(a) {{
  setSt('', '');
  warteEnde();
  document.getElementById('dateiLink').classList.remove('show');
  document.getElementById('dlBtn').disabled = true;
  document.getElementById('kassette').classList.add('laeuft');
  document.getElementById('bar').classList.remove('done');
  setBar(0,'','','');
  document.getElementById('progTitle').textContent = a.titel || a.url;
  document.getElementById('progressBox').classList.add('show');
}}

async function stelleAn(a) {{
  const alt = lauf && lauf.id;
  if (evtSrc) evtSrc.close();     // ein wartendes Video macht dem neuen Platz
  zeigeLauf(a);
  try {{
    const r = await fetch('/start', {{
      method: 'POST',
      headers: {{'Content-Type':'application/json'}},
      body: JSON.stringify({{url: a.url, format: a.fmt, quality: a.quality, clip: a.clip, warten: true, ersetzt: alt || undefined}})
    }});
    const d = await r.json();
    if (!r.ok) {{ merke(lauf = null); setSt(d.error || 'Das hat nicht geklappt.', 'err'); unlock(); return; }}
    a.id = d.job_id;
  }} catch(e) {{ setSt('Der Server antwortet nicht. Versuch es gleich nochmal.', 'err'); unlock(); return; }}
  merke(lauf = a);
  hoere(a);
}}

function hoere(a) {{
  const src = evtSrc = new EventSource('/progress/' + a.id);
  let wartet = false;             // steht das Video in der Warteschlange?

  evtSrc.addEventListener('progress', e => {{
    const d = JSON.parse(e.data);
    if (d.title) document.getElementById('progTitle').textContent = a.titel = d.title;
    // Beim Warten steht alles im Kasten, sonst zeigt note den kurzen Hinweis
    // ("neuer Versuch in 4 s"); '' raeumt ihn wieder weg.
    if (d.wartet && d.naechster !== undefined) {{ zeigeWarte(d); setSt('', ''); }}
    else {{
      if (d.wartet === false) warteEnde();
      if (d.note !== undefined) setSt(d.note, '');
    }}
    if (d.wartet !== undefined && d.wartet !== wartet) {{
      wartet = d.wartet;
      document.getElementById('dlBtn').disabled = !wartet;   // beim Warten darf man einen anderen Link nehmen
      a.wartet = wartet;
      if ((gemerkt() || {{}}).id === a.id) merke(a);
    }}
    setBar(d.percent||0, d.total||'', d.speed||'', d.eta||'');
  }});

  evtSrc.addEventListener('done', e => {{
    const d = JSON.parse(e.data);
    src.close();
    warteEnde();
    // In zwei Tabs offen? Dann laedt nur der erste die Datei herunter.
    const zuerst = (gemerkt() || {{}}).id === a.id;
    if (zuerst) merke(null);
    lauf = null;
    if (d.error) {{ setSt(d.error, 'err'); unlock(); return; }}
    setBar(100, d.total||'', '', '');
    document.getElementById('bar').classList.add('done');
    setSt(zuerst ? '✓ Fertig! Download startet…' : '✓ Fertig!', 'ok');
    const datei = document.getElementById('dateiLink');
    datei.href = '/file/' + d.file_id; datei.download = d.filename;
    datei.classList.add('show');
    if (zuerst) datei.click();
    // Tunes-Link nur, wenn wirklich eine MP3 herauskam: ein Pinterest-Bild
    // kommt als .jpg an, da passt der Hinweis nicht.
    if ((d.filename || '').toLowerCase().endsWith('.mp3')) {{
      const hint = document.getElementById('tunesHint');
      document.getElementById('tunesLink').href = '{tunes}';
      hint.style.display = 'block';
    }}
    unlock();
  }});

  evtSrc.onerror = () => {{
    if (src.readyState !== EventSource.CLOSED) return;   // der Browser verbindet sich selbst neu
    // Auch beim Neuladen und Zumachen kommt hier ein Abbruch an. Darum erst
    // eine Sekunde spaeter handeln: Dann ist eine verlassene Seite weg.
    setTimeout(() => {{ if (lauf === a) verloren(a); }}, 1000);
  }};
}}

function verloren(a) {{
  warteEnde();
  // Der Server kennt den Download nicht mehr (Neustart oder laenger her).
  // Wer gewartet hat, wird von selbst wieder angestellt.
  if (a.wartet && !a.nochmal) {{ lauf = null; stelleAn({{...a, id: '', nochmal: true}}); return; }}
  merke(lauf = null); unlock();
  setSt('Der Download wurde unterbrochen. Drück nochmal auf DOWNLOAD.', 'err');
}}

function setBar(pct, size, speed, eta) {{
  document.getElementById('band').textContent = '='.repeat(Math.round(pct * 0.11)).padEnd(11);
  document.getElementById('bar').style.width     = pct + '%';
  document.getElementById('pPct').textContent    = pct + '%';
  document.getElementById('pSize').textContent   = size  || '—';
  document.getElementById('pSpeed').textContent  = speed || '—';
  document.getElementById('pEta').textContent    = eta   ? 'ETA ' + eta : '—';
}}
function setSt(msg, cls) {{ const e = document.getElementById('status'); e.textContent=msg; e.className=cls; }}
function unlock() {{
  document.getElementById('dlBtn').disabled = false;
  document.getElementById('kassette').classList.remove('laeuft');
}}

// Beim Oeffnen der Seite: Lief hier noch ein Download? Dann weitermachen.
function weiter() {{
  const a = gemerkt();
  if (!a || !a.id || !a.url || Date.now() - a.seit > 12 * 3600e3) {{ merke(null); return; }}
  document.getElementById('urlInput').value = infoUrl = a.url;
  const f = document.querySelector('[data-fmt="' + a.fmt + '"]'), q = document.querySelector('[data-q="' + a.quality + '"]');
  if (f) setFmt(f);
  if (q) setQ(q);
  a.nochmal = false;
  zeigeLauf(lauf = a);
  schnelleVorschau(a.url, infoNr);
  hoere(a);
}}

document.addEventListener('DOMContentLoaded', () => {{
  document.getElementById('year').textContent = new Date().getFullYear();
  weiter();
  const inp = document.getElementById('urlInput');
  inp.addEventListener('keydown', e => {{
    if (e.key === 'Enter') fetchInfo();
  }});
  // Anderer Link im Feld -> die alte Vorschau passt nicht mehr dazu.
  inp.addEventListener('input', () => {{
    if (infoUrl && linkImFeld() !== infoUrl) {{ clearInfo(); setSt('', ''); }}
  }});
  // Auto-Preview, sobald ein Link eingefuegt wird (setTimeout, damit der
  // gepastete Wert bereits im Feld steht, wenn fetchInfo liest).
  inp.addEventListener('paste', () => {{
    setTimeout(fetchInfo, 0);
  }});

  // Random Marquee-Sprueche (dynamic, refresh per cycle)
  (function () {{
    const SAYINGS = [
      '★ WELCOME 2 THE WEB ★','★ AOL KEYWORD: GLAPPA ★','★ BEST VIEWED IN NETSCAPE 4 ★',
      '★ POWERED BY DIAL-UP ★','★ MY OTHER SITE IS A MYSPACE ★','★ Y2K SURVIVAL KIT INSIDE ★',
      '★ HAMSTERDANCE 4EVER ★','★ SIGN MY GUESTBOOK ★','★ DO NOT DEFLECT MAGNETIC TAPE ★',
      '★ BEST VIEWED IN 800x600 ★','★ POWERED BY ANGELFIRE ★',
      '★ THIS PAGE LOADED IN 47 SECONDS ★','★ U R VISITOR #1337 ★',
      '★ ALL UR BASE R BELONG 2 US ★','★ HACK THE PLANET ★','★ MORE COWBELL ★',
      '★ THE CAKE IS A LIE ★','★ I CAN HAS CHEEZBURGER? ★','★ NO STEP ON SNEK ★',
      '★ DRINK YOUR OVALTINE ★','★ POG CHAMP ★','★ THIS IS FINE ★','★ AND I OOP ★',
      '★ SUSSY BAKA ★','★ GIGACHAD APPROVED ★','★ SKIBIDI TOILET ★','★ FANUM TAX ★',
      '★ GREETZ 2 ALL MY HOMIES ★','★ THANX 4 VISITING ★','★ HONK IF U LOVE GIFS ★',
      '★ ARE WE COOL YET ★','★ FIRST RULE: DONT TALK ABOUT GLAPPA ★','★ GLAPPA APPROVED ★',
      '★ TOUCH GRASS LATER ★','★ INSERT COIN 2 CONTINUE ★','★ THIS IS NOT A DRILL ★',
      '★ MADE WITH 100% RECYCLED PIXELS ★','★ GLAPPA: ITS LIT ★',
      '( ͡° ͜ʖ ͡°) RAISE UR DONGERS ( ͡° ͜ʖ ͡°)','ʕ•ᴥ•ʔ KUMA SAYS HI ʕ•ᴥ•ʔ',
      '¯\\\\_(ツ)_/¯ SHRUG IT OFF','(╯°□°)╯︵ ┻━┻ FLIP IT','┬─┬ ノ( ゜-゜ノ) PUT IT BACK',
      '( •_•) ( •_•)>⌐■-■ (⌐■_■) DEAL WITH IT','(づ｡◕‿‿◕｡)づ HUGS FROM GLAPPA',
      '(◕‿◕✿) HAVE A NICE DAY','ಠ_ಠ ARE U STILL THERE','ʘ‿ʘ HIIII',
      '≧◉◡◉≦ KAWAII MODE','( •̀ᴗ•́ )و SUCCESS','٩(◕‿◕)۶ YAYYY',
      '(ㆆ_ㆆ) SUSPICIOUS','(╬ ಠ益ಠ) RAGE QUIT','ᕦ(ò_óˇ)ᕤ STRONK',
      '(҂◡_◡)  ᕤ NO BRAINS','(˵ ͡° ͜ʖ ͡°˵) YOU KNOW','d(⌐□_□)b VIBIN',
      '404: COOLNESS NOT FOUND','HTTP 200 OK / VIBES ACCEPTED',
      'sudo rm -rf /world','CTRL+ALT+CHILL','01001000 01001001 :)',
      'cd / && rm -rf monday','while(coffee--) {{ code(); }}',
      'git push --force --to-prod','CSS IS NOT TURING COMPLETE BUT IT TRIES',
      'THERE ARE 10 TYPES OF PEOPLE','> select cool from glappa;',
      'STACK OVERFLOW: NOT TODAY','127.0.0.1 - HOME SWEET HOME',
      '▀▄▀▄ LOADING... PLEASE WAIT ▄▀▄▀','▓▒░ ENTER THE VOID ░▒▓',
      '[█████████████░░░] 87%','[▓▓▓▓▓░░░░░░░░░░] 33% FUN',
      '╔═══╗ ERROR ╔═══╗','░░░ GLITCH IN THE MATRIX ░░░',
      '▌║█║▌ BUFFER OVERFLOW ▌║█║▌','╳╳╳ FATAL EXCEPTION ╳╳╳',
      '◢◤ DANGER ◢◤ DANGER ◢◤',
      '♫ DANCING IN THE SERVER ROOM ♪','♪ DIAL-UP MODEM NOISES ♪',
      'WARNING: HIGH RADNESS DETECTED','THE INTERNET IS A SERIES OF TUBES',
      'NEW: ANIMATED CURSORS!','GET YOUR FREE IPOD!',
      'YOU HAVE WON $1,000,000','BONZI BUDDY MISSES YOU',
      'PLEASE INSERT FLOPPY DISK #2','ASL? 25/M/INTERNET','BRB MOM CALLING',
      'BANANAS HAVE NO BONES','EVERY CAT IS A LIQUID',
      'COWS ARE SECRETLY VOTING','THE MOON IS A HOLOGRAM',
      'PIGEONS ARE GOVERNMENT DRONES','HOT POCKETS = COLD CENTERS',
      '★ DRINK MORE WATER ★','★ DID U FEED THE CAT ★',
      '★ STRETCH YOUR SHOULDERS ★','★ U R DOING GREAT ★',
    ];
    function pickN(arr, n) {{
      const pool = arr.slice(); const out = [];
      while (out.length < n && pool.length) {{
        out.push(pool.splice(Math.floor(Math.random() * pool.length), 1)[0]);
      }}
      return out;
    }}
    function freshText() {{
      return pickN(SAYINGS, 4).join('   ✦   ') + '   ';
    }}
    document.querySelectorAll('.marquee span').forEach(span => {{
      span.textContent = freshText();
      const dur = 22 + Math.random() * 16;
      span.style.animation = 'scroll-left ' + dur.toFixed(1) + 's linear infinite';
      span.addEventListener('animationiteration', () => {{
        span.textContent = freshText();
      }});
    }});
  }})();

  // Glitzer/Trippy-Trail am Cursor
  const SP_CHARS  = ['✨','⭐','✧','★','✦','✸','·','💫'];
  const SP_COLORS = ['#ff00ff','#00ffff','#00ff00','#ffff00','#ff66cc','#66ffcc','#ff8800'];
  let _spLast = 0;
  window.addEventListener('mousemove', (e) => {{
    const now = Date.now();
    if (now - _spLast < 50) return;
    _spLast = now;
    const s = document.createElement('span');
    s.className = 'sparkle';
    s.textContent = SP_CHARS[Math.floor(Math.random() * SP_CHARS.length)];
    s.style.left = e.clientX + 'px';
    s.style.top  = e.clientY + 'px';
    s.style.color = SP_COLORS[Math.floor(Math.random() * SP_COLORS.length)];
    s.style.fontSize = (10 + Math.random() * 14) + 'px';
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 900);
  }}, {{ passive: true }});
}});
</script>
</body>
</html>"""


# ── Helpers ───────────────────────────────────────────────────────
def safe_title(raw: str) -> str:
    # Pinterest-Titel gehen oft ueber mehrere Zeilen. Ein Zeilenumbruch im
    # Dateinamen landet im Download-Header, und /file antwortet mit Fehler 500.
    raw = re.sub(r'[\x00-\x1f\x7f\s]+', ' ', raw)
    return re.sub(r'[\\/*?:"<>|]', '_', raw).strip()

def sizeof_fmt(b: int) -> str:
    for u in ('B','KB','MB','GB'):
        if abs(b) < 1024: return f'{b:.1f} {u}'
        b /= 1024
    return f'{b:.1f} TB'

def _prune_jobs() -> None:
    """
    Abgelaufene Job-Eintraege wegwerfen. MUSS mit gehaltenem JOBS_LOCK laufen.

    Bis dahin blieb jeder jemals gestartete Download fuer immer in JOBS
    stehen (samt Queue) — ein langsames Leck, das erst nach Wochen
    Dauerbetrieb auffaellt, und serve_file laeuft die Liste bei jedem
    Abruf durch.
    """
    now = time.time()
    for jid in [j for j, v in JOBS.items()
                if now - (v.get('born') or 0) > JOB_TTL and now > v.get('bis', 0)]:
        JOBS.pop(jid, None)


def cleanup_later(path: str, delay: int = 900):
    def _rm():
        time.sleep(delay)
        try: os.remove(path)
        except: pass
    threading.Thread(target=_rm, daemon=True).start()


# ── Zweitkonto: erst wenn YouTube eine Anmeldung verlangt ─────────
# "Sign in to confirm you're not a bot" heisst: ohne Anmeldung gibt es hier
# gerade nichts. Dann meldet sich der Server mit dem Konto an, das der Betreiber
# dafuer hinterlegt hat (scripts/zweitkonto.py + zweitkonto.sh). Sonst laeuft
# alles ohne Konto: Jede Anfrage damit kann das Konto bei YouTube auffallen
# lassen, und ohne Not muss das nicht sein. Nach KONTO_DAUER versucht er es
# wieder ohne.
KONTO_DAUER = 6 * 3600
_KONTO      = {'bis': 0.0}


def _konto_cookies() -> str:
    """Inhalt der hinterlegten Cookie-Datei (YT_COOKIE_FILE), '' ohne Konto."""
    try:
        with open(os.environ.get('YT_COOKIE_FILE') or '', encoding='utf-8', errors='replace') as fh:
            text = fh.read()
    except OSError:
        return ''
    # Eine Datei im falschen Format (JSON) wuerde JEDEN Download abbrechen, und
    # Cookies ohne Anmeldung helfen nicht. Dann lieber ohne weiter.
    if re.search(r'^(#HttpOnly_)?\.?([\w-]+\.)*youtube\.com\t.*\tLOGIN_INFO\t', text, re.M):
        return text
    if text.strip():
        print('[yt] In cookies/youtube.txt steckt keine YouTube-Anmeldung (Netscape-Format '
              'mit LOGIN_INFO), ich lasse sie weg.', flush=True)
    return ''


def _konto_nehmen(gefragt_mit: dict) -> bool:
    """Nach einer Bot-Sperre: True, wenn es jetzt mit Konto weitergehen kann.
    gefragt_mit: die Optionen aus _yt_cookie_opts() des gescheiterten Versuchs."""
    if gefragt_mit:
        print('[yt] Auch mit Anmeldung gesperrt.', flush=True)
        return False
    if not _konto_cookies():
        return False
    _KONTO['bis'] = time.time() + KONTO_DAUER
    print('[yt] YouTube verlangt eine Anmeldung, weiter mit dem Zweitkonto.', flush=True)
    return True


def _yt_cookie_opts() -> dict:
    """yt-dlp-Optionen zur Anmeldung, fuer jeden Versuch frisch zu holen.

    YT_COOKIE_FILE     -> das Zweitkonto, siehe oben
    YT_COOKIE_BROWSER  -> beim Entwickeln: 'firefox' | 'chrome' | 'edge' | 'brave' | 'none'
    """
    if os.environ.get('YT_COOKIE_FILE'):
        text = _konto_cookies() if time.time() < _KONTO['bis'] else ''
        # Als Text statt als Datei: yt-dlp schreibt die Datei sonst nach jedem
        # Lauf neu, und zwei Downloads zugleich machen sie einander kaputt.
        return {'cookiefile': io.StringIO(text)} if text else {}
    cb = os.environ.get('YT_COOKIE_BROWSER', '').strip().lower()
    if cb and cb != 'none':
        return {'cookiesfrombrowser': (cb,)}
    return {}


# YouTube-Seiten brauchen eine JS-Laufzeit. Im Container liegt Deno, beim
# Entwickeln oft nur Node. yt-dlp nimmt, was davon da ist.
JS_LAUFZEIT = {'js_runtimes': {'deno': {}, 'node': {}}}


def _bot_error(msg: str) -> bool:
    """
    Erkennt YouTubes Bot-Sperre. Die echte Meldung (Log vom 2026-12-10):
        Sign in to confirm you’re not a bot. ... Use --cookies-from-browser
        or --cookies for the authentication ...
    YouTube schreibt dort einen typografischen Apostroph (’) — der alte Test
    auf "you're not a bot" traf darum nie. Getroffen hat nur der Zusatz
    'cookies', und der passte auf JEDE yt-dlp-Meldung, die irgendwo --cookies
    empfiehlt (Altersgrenze, Mitgliedervideos ...): Die bekamen alle denselben
    Bot-Check-Text, und der echte Grund verschwand. 'sign in to confirm'
    allein waere auch falsch — so beginnt auch "Sign in to confirm your age".
    """
    return 'not a bot' in msg.lower()


# Was ein Besucher bei der Bot-Sperre liest. Der alte Text ("Setze
# YT_COOKIE_BROWSER=...") war eine Notiz fuer den Admin und half niemandem.
BOT_MSG = ('YouTube blockt den Server gerade (Bot-Check). Das geht meist von '
           'selbst vorbei, manchmal dauert es ein paar Stunden — bitte später '
           'nochmal versuchen.')
BOT_INFO_MSG = ('YouTube blockt den Server gerade. Drück trotzdem auf DOWNLOAD: '
                'Dein Video lädt dann von selbst, sobald es wieder geht.')

# Haeufige yt-dlp-Meldungen in Klartext. Der Originaltext steht immer im
# Container-Log ("[yt] Download fehlgeschlagen ...").
_KLARTEXT = (
    ('http error 403',          'YouTube gibt diese Datei gerade nicht heraus (Fehler 403). Versuch es in '
                                'ein paar Minuten nochmal oder nimm eine andere Qualität.'),
    ('confirm your age',        'Das Video hat eine Altersgrenze. Ohne Anmeldung gibt YouTube es nicht heraus.'),
    ('private video',           'Das Video ist privat.'),
    ('members-only',            'Das Video ist nur für Kanalmitglieder.'),
    ('requested format is not', 'Diese Qualität gibt es bei dem Video nicht. Nimm eine andere.'),
    ('video unavailable',       'Dieses Video gibt es nicht mehr, oder es ist für den Server gesperrt.'),
    ('is not a valid url',      'Das ist kein gültiger Link.'),
    ('unable to obtain file audio codec',
                                'Dieses Video hat keinen Ton, eine MP3 wird daraus nicht. Nimm MP4.'),
    ('unsupported url',         'Diesen Link kann ich nicht laden. Es gehen YouTube und Pinterest.'),
)


def _klartext(msg: str) -> str:
    """Fehlertext fuer den Besucher: bekannte Faelle auf Deutsch, sonst das
    Original ohne Farbcodes und ohne das doppelte "ERROR:" davor."""
    klein = msg.lower()
    for teil, text in _KLARTEXT:
        if teil in klein:
            return text
    return re.sub(r'\x1b\[[0-9;]*m', '', msg).removeprefix('ERROR:').strip()


# ── Bot-Check: kurz warten und nochmal ────────────────────────────
# Der VPS steht in einem Rechenzentrum, und solchen IPs misstraut YouTube.
# Die Sperre kommt und geht in Minuten: Am 2026-12-10 kam um 20:38:23 (UTC)
# noch ein Titel durch, fuenf Sekunden spaeter war die naechste Anfrage
# gesperrt, um 20:42 lief wieder alles. Wer gleich aufgibt, zeigt dem
# Besucher einen Fehler, den ein zweiter Versuch Sekunden spaeter nicht
# mehr gehabt haette. Darum: Pausen zwischen den Versuchen (Sekunden).
BOT_RETRY_WAITS  = (4, 10, 20)   # Download-Job (laeuft im Hintergrund)
INFO_RETRY_WAITS = (2, 5)        # /info (der Besucher wartet direkt darauf)

# ── Warteschlange fuer laengere Sperren ───────────────────────────
# Am 2026-12-23 hielt die Sperre mal 30 Minuten, mal ueber anderthalb
# Stunden (Log der Mail-Wache). Statt den Besucher wegzuschicken, bleibt sein
# Video dann vorgemerkt und laedt, sobald YouTube wieder antwortet. Alle
# Wartenden teilen sich EINEN Versuch pro WARTE_ABSTAND — so fragt der Server
# waehrend einer Sperre seltener als frueher, nicht oefter.
# Gewartet wird nur fuer Seiten, die das wollen ('warten' bei /start); die
# Mail-Wache schickt es nicht und bekommt weiter sofort Bescheid.
WARTE_ABSTAND = int(os.environ.get('YT_WARTE_ABSTAND', 300))    # Sekunden zwischen zwei Versuchen
WARTE_MAX     = int(os.environ.get('YT_WARTE_MAX', 4 * 3600))   # danach gibt ein Job auf
WARTE_JOBS    = 20               # mehr Wartende auf einmal nicht
WARTE_LUECKE  = 8                # Sekunden zwischen zwei Wartenden, wenn es wieder geht
_SPERRE       = {'seit': 0.0, 'naechster': 0.0, 'wartende': 0, 'frei': 0.0}
_SPERRE_LOCK  = threading.Lock()


# So lange liegt eine fertige Datei bereit. Wer gewartet hat, darf die Seite
# zumachen und spaeter wiederkommen; grosse Dateien raeumen den Platz frueher.
HALTEN       = 3 * 3600
HALTEN_GROSS = 900
GROSS_AB     = 300 * 1024 * 1024


class _Abgebrochen(Exception):
    """Der Besucher will auf dieses Video nicht mehr warten."""


def _abbrechen(job_id: str) -> None:
    """Nimmt ein wartendes Video aus der Warteschlange (laufende laufen durch)."""
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if job:
            job['abbruch'] = True


def _sperre_merken() -> None:
    with _SPERRE_LOCK:
        now = time.time()
        if not _SPERRE['seit']:
            _SPERRE['seit'] = now
            print('[yt] Sperre erkannt, Downloads kommen in die Warteschlange', flush=True)
        _SPERRE['naechster'] = now + WARTE_ABSTAND


def _sperre_weg() -> None:
    with _SPERRE_LOCK:
        if _SPERRE['seit']:
            print(f'[yt] Sperre vorbei nach {(time.time() - _SPERRE["seit"]) / 60:.0f} min', flush=True)
        _SPERRE['seit'] = _SPERRE['naechster'] = 0.0


def _sperre_rest(buchen: bool = False) -> float:
    """Sekunden bis zum naechsten erlaubten Versuch, 0 = jetzt. Mit buchen=True
    gehoert der freie Versuch dem Aufrufer, alle anderen warten weiter."""
    with _SPERRE_LOCK:
        if not _SPERRE['seit']:
            return 0.0
        rest = _SPERRE['naechster'] - time.time()
        if rest > 0:
            return rest
        if buchen:
            _SPERRE['naechster'] = time.time() + WARTE_ABSTAND
        return 0.0


def _warte_auf_youtube(job_id: str, q: _Meldungen, bis: float, versuche: int = 0) -> bool:
    """Haelt einen Job in der Warteschlange. True = jetzt darf er fragen,
    False = zu lange gewartet. Die Seite muss dafuer nicht offen bleiben.
    Will der Besucher nicht mehr, kommt _Abgebrochen.

    Die Seite bekommt Sekunden (naechster, sperre, rest) und zaehlt selbst
    herunter; Uhrzeiten rechnet sie mit ihrer eigenen Uhr aus. 'note' ist
    derselbe Hinweis als Text, fuer Seiten, die noch offen sind."""
    while True:
        rest = _sperre_rest(buchen=True)
        if rest <= 0:
            q.put({'type':'progress','percent':0,'title':'','total':'','speed':'','eta':'',
                   'wartet': True, 'naechster': 0, 'versuche': versuche,
                   'note': 'Neuer Versuch bei YouTube läuft …'})
            # Ist die Sperre vorbei, nicht alle Wartenden auf einmal loslassen.
            with _SPERRE_LOCK:
                pause = 0.0
                if not _SPERRE['seit']:
                    pause = max(0.0, _SPERRE['frei'] - time.time())
                    _SPERRE['frei'] = time.time() + pause + WARTE_LUECKE
            time.sleep(pause)
            return True
        now = time.time()
        if now > bis:
            return False
        with JOBS_LOCK:
            job = JOBS.get(job_id)
            if job:
                job['born'] = now       # wartende Jobs nicht als abgelaufen wegraeumen
            weg = not job or job.get('abbruch')
        if weg:
            raise _Abgebrochen()
        wann = f'{int(rest // 60) + 1} min' if rest > 60 else f'{int(rest) + 1} s'
        q.put({'type':'progress','percent':0,'title':'','total':'','speed':'','eta':'',
               'wartet': True, 'naechster': round(rest), 'versuche': versuche,
               'sperre': round(now - (_SPERRE['seit'] or now)), 'rest': max(0, round(bis - now)),
               'note': 'YouTube blockt den Server gerade. Dein Video steht in der '
                       'Warteschlange und lädt von selbst, sobald es wieder geht '
                       f'(nächster Versuch in {wann}).'})
        time.sleep(min(rest, 20))

# ── Rohdaten aus /info fuer /start aufheben ───────────────────────
# Die Seite fragt erst /info (Vorschau), dann /start. Bisher holte /start
# die Rohdaten dabei ZWEIMAL neu (Titel, dann Download) — jede Anfrage eine
# neue Gelegenheit fuer die Bot-Sperre. Genau so scheiterte der Ausfall vom
# 2026-12-10: Der Titel kam noch, die zweite Anfrage war schon gesperrt.
# Jetzt fragt ein Download YouTube genau einmal; kommt er kurz nach /info,
# gar nicht mehr. Die Stream-Adressen darin gelten stundenlang, 5 Minuten
# sind also weit auf der sicheren Seite.
INFO_CACHE_TTL = 300
INFO_CACHE_MAX = 20
_INFO_CACHE: dict = {}                  # url -> (zeitpunkt, rohdaten)
_INFO_CACHE_LOCK = threading.Lock()


def _info_cache_put(url: str, meta: dict) -> None:
    now = time.time()
    with _INFO_CACHE_LOCK:
        for k in [k for k, (t, _) in _INFO_CACHE.items() if now - t > INFO_CACHE_TTL]:
            _INFO_CACHE.pop(k, None)
        while len(_INFO_CACHE) >= INFO_CACHE_MAX:
            _INFO_CACHE.pop(min(_INFO_CACHE, key=lambda k: _INFO_CACHE[k][0]), None)
        _INFO_CACHE[url] = (now, meta)


def _info_cache_take(url: str):
    """Rohdaten EINMAL herausgeben: process_ie_result veraendert das Dict."""
    with _INFO_CACHE_LOCK:
        hit = _INFO_CACHE.pop(url, None)
    if hit and time.time() - hit[0] <= INFO_CACHE_TTL:
        return hit[1]
    return None


def _clean_url(url: str) -> str:
    """
    Bei YouTube-URLs wie ?v=ID&list=...&index=... NUR den Video-Param behalten.
    Verhindert dass yt-dlp die ganze Playlist anfasst (was Bot-Checks triggert).
    Lasst andere URLs unveraendert.
    """
    try:
        from urllib.parse import urlparse, parse_qs, urlunparse
        p = urlparse(url)
        if any(d in p.netloc.lower() for d in ('youtube.com', 'youtu.be')) and p.path in ('/watch', '/watch/'):
            v = parse_qs(p.query).get('v', [None])[0]
            if v:
                return urlunparse((p.scheme, p.netloc, '/watch', '', f'v={v}', ''))
    except Exception:
        pass
    return url


def _is_pin_link(url: str) -> bool:
    """Zeigt der Link auf Pinterest? Fehlt das Modul, lautet die Antwort nein -
    dann laeuft alles wie bisher ueber yt-dlp."""
    if pinterest is None:
        return False
    try:
        return pinterest.is_pinterest_url(url)
    except Exception:
        return False


def _pin_resolve(url: str):
    """Pin aufloesen und sicherstellen, dass ueberhaupt etwas dabei herauskam."""
    pin = pinterest.resolve(url)
    if pin.best is None:
        raise RuntimeError('Zu diesem Pin wurde keine Datei gefunden.')
    return pin


def _pin_wahl(pin, clip):
    """Welche Datei ist gemeint? Bei einem Karussell die gewaehlte Seite, ohne
    Wahl die Titelseite. Sonst wie immer die beste Datei."""
    if not pin.slides:
        return pin.best
    if not isinstance(clip, int) or not 0 <= clip < len(pin.slides):
        clip = pin.cover
    return pin.slides[clip]


def _pin_titel(pin, media=None) -> str:
    """Kurzer Titel fuer den Dateinamen. Pinterest hat kein Titelfeld wie
    YouTube: oft steht dort die ganze SEO-Beschreibung. Ungekuerzt wird daraus
    ein Dateiname von 190 Zeichen, der an Dateisystemgrenzen stoesst. In der
    Vorschau bleibt der Titel ganz.

    Clips aus einem Karussell bekommen ihre Nummer dazu, sonst hiessen alle
    Dateien gleich."""
    titel = safe_title((pin.title or '')[:80]).rstrip(' .') or f'pin-{pin.pin_id}'
    for nr, seite in enumerate(pin.slides, 1):
        if seite is media:
            titel += f' ({nr})'
    return titel


def _pin_endung(media) -> str:
    """Nur Endungen, die /file auch ausliefern kann - sonst laege die Datei
    zwar da, waere aber nicht abholbar."""
    if media.kind == 'video':
        return 'mp4'
    if media.ext in ('gif', 'jpg', 'jpeg', 'png', 'webp'):
        return media.ext
    return 'gif' if media.kind == 'gif' else 'jpg'


def _pin_download(media, out_path: str, q: _Meldungen, nr: int = 0, von: int = 1) -> None:
    """Eine Datei laden und dabei denselben Fortschritt melden wie der
    yt-dlp-Hook, damit die Oberflaeche nichts davon merkt. nr/von: die wievielte
    von mehreren Dateien es ist, damit der Balken nur einmal durchlaeuft.

    Die Adresse stammt aus Pinterests JSON und wird trotzdem gegen die
    Host-Liste geprueft: ohne das waere die Stelle hier ein offener Proxy,
    ueber den sich mit einem praeparierten Pin beliebige Adressen abrufen
    liessen.
    """
    if not pinterest.media_host_allowed(media.url):
        raise RuntimeError('Diese Datei liegt nicht auf einem Pinterest-Server.')

    headers = dict(pinterest.BASE_HEADERS)
    headers['Referer'] = 'https://www.pinterest.com/'

    started = time.time()
    last    = 0.0
    done    = 0
    with requests.get(media.url, headers=headers, stream=True, timeout=60) as r:
        r.raise_for_status()
        total = int(r.headers.get('Content-Length') or 0)
        with open(out_path, 'wb') as fh:
            for chunk in r.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                fh.write(chunk)
                done += len(chunk)
                now = time.time()
                # Nicht bei jedem Haeppchen melden - sonst ist die Queue
                # voller Fortschritt als die Leitung voller Daten.
                if now - last < 0.2 and done != total:
                    continue
                last  = now
                speed = done / max(now - started, 0.001)
                rest  = ((total - done) / speed) if (total and speed) else 0
                q.put({
                    'type':    'progress',
                    'percent': round((nr + (done / total if total else 0)) / von * 100),
                    'total':   sizeof_fmt(total) if total else '',
                    'speed':   sizeof_fmt(speed) + '/s',
                    'eta':     f'{int(rest)}s' if rest else '',
                    'title':   '',
                })


def _pin_alle(pin, file_id: str, job_id: str, q: _Meldungen) -> None:
    """Alle Seiten eines Karussells laden und als eine ZIP-Datei bereitlegen.

    Eine Datei statt vieler: Browser fragen bei mehreren Downloads auf einmal
    nach oder lassen nur den ersten durch."""
    anzahl  = len(pin.slides)
    zip_weg = os.path.join(DOWNLOAD_DIR, f'{file_id}.zip')
    q.put({'type': 'progress', 'percent': 0, 'total': '', 'speed': '', 'eta': '',
           'title': pin.title or f'Pin {pin.pin_id}'})
    with zipfile.ZipFile(zip_weg, 'w', zipfile.ZIP_STORED) as zf:
        for i, media in enumerate(pin.slides):
            endung = _pin_endung(media)
            teil   = os.path.join(DOWNLOAD_DIR, f'{file_id}.teil{i}.{endung}')
            try:
                if media.is_hls:
                    # Nur als Stream vorhanden: ffmpeg setzt die Stuecke zusammen.
                    if not pinterest.media_host_allowed(media.url):
                        raise RuntimeError('Diese Datei liegt nicht auf einem Pinterest-Server.')
                    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', media.url, '-c', 'copy', teil],
                                   check=True, stdin=subprocess.DEVNULL, timeout=600)
                else:
                    _pin_download(media, teil, q, i, anzahl)
                zf.write(teil, f'{_pin_titel(pin, media)}.{endung}')
            finally:
                try: os.remove(teil)
                except OSError: pass

    filename = f'{_pin_titel(pin)}.zip'
    cleanup_later(zip_weg)
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id]['filename'] = filename
    q.put({'type': 'done', 'file_id': file_id, 'filename': filename,
           'total': sizeof_fmt(os.path.getsize(zip_weg))})


def _pin_ergaenzen(meta: dict, pin, media) -> None:
    """In yt-dlps Rohdaten eintragen, was dessen Pinterest-Extraktor uebersieht.

    Er sucht Videos nur in 'videos' und 'story_pin_data'. Bei einem Karussell
    (mehrere Bilder oder Clips zum Durchwischen, oft von Instagram uebernommen)
    stecken sie in 'carousel_data', und yt-dlp bricht mit "No video formats
    found" ab. pinterest.py findet sie, also bekommt yt-dlp die Adresse von
    dort: den Clip, den der Besucher ausgesucht hat.
    """
    # Ohne Titel hiesse die Datei sonst wie der Link.
    if pin.slides or not meta.get('title'):
        meta['title'] = _pin_titel(pin, media)

    # Ein Verweis auf eine andere Seite (url_transparent) hat nie Formate.
    if not pin.slides and (meta.get('formats') or meta.get('_type', 'video') != 'video'):
        return
    if not pinterest.media_host_allowed(media.url):
        raise RuntimeError('Diese Datei liegt nicht auf einem Pinterest-Server.')
    fmt = {'url': media.url, 'format_id': 'karussell', 'ext': 'mp4',
           'width': media.width or None, 'height': media.height or None}
    if media.is_hls:
        fmt['protocol'] = 'm3u8'        # Uebersichtsliste: ffmpeg nimmt die beste Stufe
    meta['_type']    = 'video'
    meta['formats']  = [fmt]
    meta['duration'] = media.duration_ms / 1000 or None


def _pin_job(url: str, file_id: str, job_id: str, q: _Meldungen, clip=None):
    """Einen Bild- oder GIF-Pin komplett abwickeln, ebenso ein ganzes Karussell.

    clip: Seite eines Karussells (0 = erste), 'alle' oder None (Titelseite).

    None         = erledigt, die Datei liegt bereit.
    (Pin, Media) = es ist ein Video; dann uebernimmt der normale yt-dlp-Weg, der
                   dafuer ohnehin fast alles mitbringt (Rest: _pin_ergaenzen).
    """
    pin = _pin_resolve(url)
    if clip == 'alle' and pin.slides:
        return _pin_alle(pin, file_id, job_id, q)
    best = _pin_wahl(pin, clip)
    if best.kind == 'video':
        return pin, best
    ext = _pin_endung(best)

    q.put({'type': 'progress', 'percent': 0, 'total': '', 'speed': '', 'eta': '',
           'title': pin.title or f'Pin {pin.pin_id}'})

    out_path = os.path.join(DOWNLOAD_DIR, f'{file_id}.{ext}')
    _pin_download(best, out_path, q)

    filename = f'{_pin_titel(pin, best)}.{ext}'
    cleanup_later(out_path)
    with JOBS_LOCK:
        if job_id in JOBS:
            JOBS[job_id]['filename'] = filename

    q.put({'type': 'done', 'file_id': file_id, 'filename': filename,
           'total': sizeof_fmt(os.path.getsize(out_path))})
    return None


def _glappa_base() -> str:
    """
    Basis-URL fuer Assets + Nav-Links, abhaengig vom Request-Host:
      localhost / 127.0.0.1 / 192.168.x / 10.x / 172.x -> http://<host>:8099
      sonst                                            -> https://home.glappa.de
    So zeigt der Downloader im lokalen Setup auf die lokale Static-Seite,
    in Production aber auf die echte Domain - automatisch, ohne env-Var.
    Nicht mehr https://glappa.de: das leitet jede Unterseite nur noch auf die
    Startseite von home.glappa.de um, /terminal.html kam also nie an.
    Override via env GLAPPA_BASE_URL moeglich.
    """
    forced = os.environ.get('GLAPPA_BASE_URL', '').strip()
    if forced:
        return forced.rstrip('/')
    try:
        host = request.host.lower()
    except RuntimeError:
        return 'https://home.glappa.de'
    bare = host.split(':', 1)[0]
    if (bare in ('localhost', '127.0.0.1')
            or bare.startswith(('192.168.', '10.'))
            or (bare.startswith('172.') and 16 <= int(bare.split('.')[1] or 0) <= 31)):
        return f'http://{bare}:8099'
    return 'https://home.glappa.de'


def _home_url(glappa_base: str) -> str:
    """Die Home-Seite (Heat-Death-Countdown). Die Wurzel von home.glappa.de ist die Hauptseite."""
    return f'{glappa_base}/home/index.html'

def _tunes_url(glappa_base: str) -> str:
    return f'{glappa_base}/home/tunes.html'


# ── Routes ────────────────────────────────────────────────────────
@Downloader.route('/')
def index():
    glappa = _glappa_base()
    html = INDEX_HTML_TEMPLATE.format(glappa=glappa, home=_home_url(glappa), tunes=_tunes_url(glappa))
    return html, 200, {'Content-Type': 'text/html; charset=utf-8'}


# ── /healthz: der Puls des Dienstes ───────────────────────────────
# Absichtlich das Billigste, was 200 zurueckgeben kann: keine Datei, kein
# Ollama, kein blockierendes Lock. Antwortet DAS nicht mehr, haengt der
# Server wirklich — und nicht bloss ein einzelner Job.
#
# Drei Instanzen fragen hier an:
#   1. _selfheal_loop() im selben Prozess  (unten in dieser Datei)
#   2. der Docker-HEALTHCHECK              (home/healthcheck.py)
#   3. der Host-Watchdog                   (_docker/glappa-watchdog.sh)
@Downloader.route('/healthz')
def healthz():
    # JOBS_LOCK NICHT blockierend nehmen: haengt gerade ein Handler damit
    # fest, soll /healthz das MELDEN und nicht selbst mit haengen.
    free = JOBS_LOCK.acquire(blocking=False)
    if free:
        JOBS_LOCK.release()
    return jsonify({
        'ok':        True,
        'uptime':    round(time.time() - START_TIME, 1),
        'threads':   threading.active_count(),
        'jobs':      len(JOBS),
        'jobs_lock': 'free' if free else 'busy',
    }), 200, {'Cache-Control': 'no-store'}


# ── Same-origin Assets (Bilder, Cursor, Favicon) ──────────────────
# Werden direkt aus der Repo-Wurzel ausgeliefert. send_from_directory
# schuetzt automatisch gegen Path-Traversal. Lange Cache-Zeit, da statisch.
# "immutable": beim Aktualisieren (F5) nicht fuer jedes Bild einzeln nachfragen,
# hier waere das jedes Mal eine neue TLS-Verbindung.
def _fest(resp):
    if resp.status_code == 200:
        resp.headers['Cache-Control'] = 'public, max-age=86400, immutable'
    return resp

@Downloader.route('/img/<path:subpath>')
def serve_img(subpath):
    return _fest(send_from_directory(os.path.join(SITE_ROOT, 'img'), subpath,
                                     max_age=86400))

@Downloader.route('/coursor/<path:subpath>')
def serve_coursor(subpath):
    return _fest(send_from_directory(os.path.join(SITE_ROOT, 'coursor'), subpath,
                                     max_age=86400))

@Downloader.route('/favicon.ico')
def serve_favicon():
    return send_from_directory(SITE_ROOT, 'favicon.ico', max_age=86400)


@Downloader.route('/info', methods=['POST'])
def info():
    url = (request.get_json(force=True).get('url') or '').strip()
    if not url:
        return jsonify({'error': 'No URL'}), 400

    # Pinterest zuerst fragen: bei einem Bild-Pin wuerde yt-dlp hier nur
    # "No video formats found" sagen, und die Vorschau bliebe leer.
    if _is_pin_link(url):
        try:
            pin = _pin_resolve(url)
        except Exception as e:
            return jsonify({'error': str(e)}), 500
        best  = _pin_wahl(pin, None)
        thumb = best.thumbnail
        if not thumb:
            # Video ohne eigenes Vorschaubild: das Pin-Bild daneben nehmen.
            thumb = next((m.url for m in pin.media if m.kind in ('image', 'gif')), '')
        return jsonify({
            'title':    pin.title or f'Pin {pin.pin_id}',
            'thumb':    thumb,
            'duration': round(best.duration_ms / 1000) if best.duration_ms else 0,
            'channel':  'Pinterest',
            'kind':     best.kind,
            # Mehrere Clips in einem Post: die Seite laesst den Besucher waehlen.
            'clip':     pin.cover,
            'clips':    [{'kind': m.kind, 'thumb': m.thumbnail or m.url,
                          'duration': round(m.duration_ms / 1000)} for m in pin.slides],
        })

    if yt_dlp is None:
        return jsonify({'error': 'yt-dlp nicht installiert'}), 503
    url = _clean_url(url)
    # noplaylist: zusaetzliche Sicherheit falls die URL die Bereinigung umgeht
    opts = {'quiet': True, 'no_warnings': True, 'noplaylist': True, **JS_LAUFZEIT}
    # Bekannte Sperre: nicht noch dazwischenfragen, der Download-Knopf stellt an.
    if _sperre_rest() > 0:
        return jsonify({'error': BOT_INFO_MSG}), 503
    # Sperre bekannt, aber der naechste Versuch ist wieder erlaubt: nur einer.
    pausen = () if _SPERRE['seit'] else INFO_RETRY_WAITS
    versuch = 0
    while True:
        konto = _yt_cookie_opts()
        try:
            with yt_dlp.YoutubeDL({**opts, **konto}) as ydl:
                data = ydl.extract_info(url, download=False, process=False)
            break
        except Exception as e:
            msg = str(e)
            if _bot_error(msg) and _konto_nehmen(konto):
                continue
            if _bot_error(msg) and versuch < len(pausen):
                print(f'[yt] Bot-Check bei /info, Versuch {versuch + 1}: {url}', flush=True)
                time.sleep(pausen[versuch])
                versuch += 1
                continue
            if _bot_error(msg):
                _sperre_merken()
                return jsonify({'error': BOT_INFO_MSG}), 503
            print(f'[yt] Vorschau fehlgeschlagen: {url}: {msg[:300]}', flush=True)
            return jsonify({'error': _klartext(msg)}), 500
    _sperre_weg()
    _info_cache_put(url, data)
    return jsonify({
        'title':    data.get('title') or '',
        'thumb':    data.get('thumbnail') or '',
        'duration': data.get('duration') or 0,
        'channel':  data.get('uploader') or data.get('channel') or '',
    })


@Downloader.route('/start', methods=['POST'])
def start():
    data    = request.get_json(force=True)
    url     = (data.get('url') or '').strip()
    fmt     = data.get('format', 'mp3').lower()
    quality = data.get('quality', '1080p')
    warten  = data.get('warten') is True
    clip    = data.get('clip')          # nur Pinterest-Karussells, siehe _pin_job
    # Neuer Link statt des wartenden: der alte macht Platz.
    if isinstance(data.get('ersetzt'), str):
        _abbrechen(data['ersetzt'])

    if not url:
        return jsonify({'error': 'No URL provided.'}), 400
    if fmt not in ('mp3', 'mp4'):
        return jsonify({'error': 'Format must be mp3 or mp4.'}), 400
    # Ein Bild-Pin braucht kein yt-dlp - nur Videos brauchen es.
    if yt_dlp is None and not _is_pin_link(url):
        return jsonify({'error': 'yt-dlp nicht installiert'}), 503
    url = _clean_url(url)

    job_id  = str(uuid.uuid4())
    file_id = str(uuid.uuid4())
    q = _Meldungen()

    with JOBS_LOCK:
        _prune_jobs()
        JOBS[job_id] = {'queue': q, 'file_id': file_id, 'filename': None,
                        'born': time.time()}

    def run():
        angestellt = False              # zaehlt dieser Job in _SPERRE['wartende']?
        try:
            # Pinterest: Bilder und GIFs holt die App selbst. Ist der Pin ein
            # Video, gibt _pin_job ihn zurueck und es geht mit yt-dlp weiter.
            pin = media = None
            if _is_pin_link(url):
                video = _pin_job(url, file_id, job_id, q, clip)
                if video is None:
                    return
                pin, media = video

            if yt_dlp is None:
                raise RuntimeError('yt-dlp nicht installiert')

            # Progress-Hook -> queue (laeuft im Worker-Thread)
            def hook(d):
                status = d.get('status')
                if status == 'downloading':
                    total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
                    down  = d.get('downloaded_bytes') or 0
                    pct   = round(down / total * 100) if total else 0
                    speed = d.get('speed') or 0
                    eta   = d.get('eta')
                    q.put({
                        'type':    'progress',
                        'percent': pct,
                        'total':   sizeof_fmt(total) if total else '',
                        'speed':   (sizeof_fmt(speed) + '/s') if speed else '',
                        'eta':     (f'{int(eta)}s') if eta else '',
                        'title':   '',
                    })
                elif status == 'finished':
                    # Download durch, MP3-Postprocessor laeuft evtl. noch
                    q.put({'type':'progress','percent':100,
                           'total': sizeof_fmt(d.get('total_bytes') or 0),
                           'speed':'','eta':'','title':''})

            outtmpl = os.path.join(DOWNLOAD_DIR, f'{file_id}.%(ext)s')
            opts = {
                'quiet': True, 'no_warnings': True, 'noprogress': True,
                'outtmpl': outtmpl,
                'progress_hooks': [hook],
                'noplaylist': True,
                'restrictfilenames': False,
                **JS_LAUFZEIT,
            }

            if fmt == 'mp3':
                opts['format'] = 'bestaudio/best'
                opts['postprocessors'] = [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                    'preferredquality': '192',
                }]
                target_ext = 'mp3'
            else:
                # bv = beste Videospur OHNE Ton, ba = beste Tonspur, ffmpeg macht
                # daraus ein mp4. Nicht 'bv*': das nimmt auch YouTubes altes
                # Komplettformat 18 (Bild und Ton in einer Datei, 360p) und zog es
                # bei 360p immer vor. Genau das lehnt YouTube mit Fehler 403 ab,
                # waehrend die getrennten Spuren desselben Videos ankommen
                # (gemessen 2026-12-24).
                # Bevorzuge h264/aac falls verfuegbar (no-reencode merge), sonst alles.
                # 360/720/1080: AVC bevorzugen (kein ffmpeg-Reencode noetig)
                # BEST: einfach das absolut beste (4K wenn verfuegbar, auch wenn
                #       AV1/VP9 -> ffmpeg muss evtl. in mp4 reencoden)
                qmap = {
                    '360p':  'bv[height<=360][vcodec~="avc"]+ba[ext=m4a]/'
                             'bv[height<=360]+ba/b[height<=360]',
                    '720p':  'bv[height<=720][vcodec~="avc"]+ba[ext=m4a]/'
                             'bv[height<=720]+ba/b[height<=720]',
                    '1080p': 'bv[height<=1080][vcodec~="avc"]+ba[ext=m4a]/'
                             'bv[height<=1080]+ba/b[height<=1080]/b',
                    'best':  'bv+ba/b',
                }
                opts['format'] = qmap.get(quality, qmap['1080p'])
                if pin is not None:
                    # Pins sind meist hochkant, da misst height die lange Kante:
                    # 1080p ergab 480x852 und 360p gar nichts. 'res' misst die
                    # kurze Kante und nimmt die naechste Stufe, wenn es die
                    # gewuenschte nicht gibt. bv* am Ende, weil manche Pins keine
                    # Tonspur haben.
                    opts['format'] = 'bv+ba/bv*'
                    if quality != 'best':
                        stufe = {'360p': 360, '720p': 720}.get(quality, 1080)
                        opts['format_sort'] = [f'res:{stufe}']
                opts['merge_output_format'] = 'mp4'
                target_ext = 'mp4'

            # EIN YoutubeDL fuer Titel UND Download: erst die Rohdaten
            # (process=False), Titel sofort an die Seite melden, dann mit
            # genau diesen Rohdaten herunterladen. Das ist dieselbe Arbeit,
            # die extract_info(download=True) intern tut — nur in zwei
            # Schritten, damit der Titel vor dem Download da ist, ohne dass
            # YouTube ein zweites Mal gefragt wird. Kommen die Rohdaten
            # frisch aus /info (_info_cache_take), wird YouTube fuer die
            # Metadaten gar nicht mehr gefragt.
            meta       = _info_cache_take(url)
            title      = None
            hinweis_an = False
            versuch    = 0
            fehlschlaege = 0            # so oft hat YouTube diesen Job schon abgelehnt
            warte_bis  = time.time() + WARTE_MAX

            def anstellen() -> bool:
                """In die Warteschlange; True, sobald wieder gefragt werden darf."""
                nonlocal angestellt
                if not angestellt:
                    with _SPERRE_LOCK:
                        if _SPERRE['wartende'] >= WARTE_JOBS:
                            return False
                        _SPERRE['wartende'] += 1
                    angestellt = True
                    print(f'[yt] In der Warteschlange: {url}', flush=True)
                return _warte_auf_youtube(job_id, q, warte_bis, fehlschlaege)

            # Sperre schon bekannt und keine Rohdaten da: gleich anstellen. Wer
            # nicht warten will (Mail-Wache), bekommt sofort Bescheid, statt
            # waehrend der Sperre noch viermal nachzufragen.
            # Pinterest geht die YouTube-Sperre nichts an.
            if meta is None and pin is None and _SPERRE['seit']:
                hinweis_an = True
                if not (anstellen() if warten else _sperre_rest(buchen=True) <= 0):
                    raise RuntimeError('not a bot')
            while True:
                konto = _yt_cookie_opts()
                try:
                    with yt_dlp.YoutubeDL({**opts, **konto}) as ydl:
                        if meta is None:
                            meta = ydl.extract_info(url, download=False, process=False)
                            if pin is None:
                                _sperre_weg()
                            else:
                                _pin_ergaenzen(meta, pin, media)
                        if title is None or hinweis_an:
                            raw_title = meta.get('title') or url
                            title     = safe_title(raw_title)
                            # note '' raeumt einen Warte-Hinweis wieder weg
                            q.put({'type':'progress','percent':0,'title':raw_title,
                                   'total':'','speed':'','eta':'','note':'','wartet':False})
                            hinweis_an = False
                        ydl.process_ie_result(meta, download=True)
                    break
                except Exception as e:
                    # Rohdaten nicht wiederverwenden: der naechste Versuch
                    # holt sie frisch (process_ie_result hat sie veraendert).
                    meta = None
                    if not _bot_error(str(e)):
                        raise
                    if _konto_nehmen(konto):
                        continue
                    hinweis_an = True
                    # Erst ein paar schnelle Anlaeufe, bei bekannter Sperre keine.
                    fehlschlaege += 1
                    if not angestellt and not _SPERRE['seit'] and versuch < len(BOT_RETRY_WAITS):
                        pause = BOT_RETRY_WAITS[versuch]
                        versuch += 1
                        print(f'[yt] Bot-Check beim Download, Versuch {versuch}/'
                              f'{len(BOT_RETRY_WAITS) + 1}, neuer Anlauf in {pause} s: {url}',
                              flush=True)
                        q.put({'type':'progress','percent':0,'title':'',
                               'total':'','speed':'','eta':'',
                               'naechster': pause,
                               'note': f'YouTube bremst gerade — neuer Versuch '
                                       f'{versuch + 1}/{len(BOT_RETRY_WAITS) + 1} in {pause} s …'})
                        time.sleep(pause)
                        continue
                    _sperre_merken()
                    if not warten or not anstellen():
                        raise

            # Output finden (Extension haengt vom Postprocessor / merge ab)
            out_path = os.path.join(DOWNLOAD_DIR, f'{file_id}.{target_ext}')
            if not os.path.exists(out_path):
                cands = sorted(glob.glob(os.path.join(DOWNLOAD_DIR, f'{file_id}.*')))
                if cands:
                    out_path = cands[0]
                    target_ext = os.path.splitext(out_path)[1].lstrip('.') or target_ext

            filename = f'{title}.{target_ext}'
            halten = HALTEN if os.path.getsize(out_path) < GROSS_AB else HALTEN_GROSS
            cleanup_later(out_path, halten)
            with JOBS_LOCK:
                JOBS[job_id].update(filename=filename, bis=time.time() + halten)

            size_str = sizeof_fmt(os.path.getsize(out_path))
            q.put({'type':'done','file_id':file_id,'filename':filename,'total':size_str})

        except _Abgebrochen:
            print(f'[yt] Nicht mehr in der Warteschlange: {url}', flush=True)
            q.put({'type':'done','error':'Nicht mehr in der Warteschlange.'})
        except Exception as e:
            msg = str(e)
            # Den echten Grund IMMER ins Container-Log — auf der Seite steht
            # bei der Bot-Sperre nur der freundliche Text.
            print(f'[yt] Download fehlgeschlagen: {url}: {msg[:300]}', flush=True)
            # Was schon geladen war (z. B. ein stummes Video fuer eine MP3),
            # holt niemand mehr ab.
            for rest in glob.glob(os.path.join(DOWNLOAD_DIR, f'{file_id}.*')):
                try: os.remove(rest)
                except OSError: pass
            q.put({'type':'done','error': BOT_MSG if _bot_error(msg) else _klartext(msg)})
        finally:
            if angestellt:
                with _SPERRE_LOCK:
                    _SPERRE['wartende'] -= 1

    threading.Thread(target=run, daemon=True).start()
    return jsonify({'job_id': job_id})


@Downloader.route('/cancel/<job_id>', methods=['POST'])
def cancel(job_id: str):
    _abbrechen(job_id)
    return jsonify({'ok': True})


@Downloader.route('/progress/<job_id>')
def progress(job_id: str):
    if not re.fullmatch(r'[0-9a-f\-]{36}', job_id):
        return 'Invalid ID', 400
    with JOBS_LOCK:
        job = JOBS.get(job_id)
    if not job:
        return 'Job not found', 404

    q = job['queue']

    def stream():
        # Jeder offene Stream ist ein eigener Thread im Werkzeug-Server.
        # Verschwindet ein Client ohne sauberes FIN (Handy im Funkloch,
        # zugeklapptes Notebook), merkt der Server das erst beim naechsten
        # Schreibfehler — und wenn der Job dazu laengst tot ist, kommt nie
        # wieder eine Meldung: der Thread haengt dann FUER IMMER.
        # Genau so sammeln sich ueber Wochen Threads an, bis der Server
        # keine neuen Verbindungen mehr annimmt. Nach 30 stillen Minuten
        # ist hier Schluss.
        idle = nr = 0
        while True:
            nr, msg = q.warte(nr, 60)
            if msg is None:
                idle += 1
                if idle > 30:
                    yield ('event: done\ndata: '
                           + json.dumps({'type': 'done',
                                         'error': 'Zeitueberschreitung — Job antwortet nicht mehr.'})
                           + '\n\n')
                    break
                yield 'event: ping\ndata: {}\n\n'
                continue
            idle = 0
            yield f"event: {msg['type']}\ndata: {json.dumps(msg)}\n\n"
            if msg['type'] == 'done':
                break

    return Response(stream(), mimetype='text/event-stream',
                    headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})


@Downloader.route('/file/<file_id>')
def serve_file(file_id: str):
    if not re.fullmatch(r'[0-9a-f\-]{36}', file_id):
        return 'Invalid ID', 400

    dl_name = file_id
    with JOBS_LOCK:
        for job in JOBS.values():
            if job.get('file_id') == file_id:
                dl_name = job.get('filename') or file_id
                break

    # Bilder und GIFs stehen hier mit drin, seit Pinterest-Pins ohne Video
    # ebenfalls als fertige Datei ankommen.
    mimes = {
        'mp3':  'audio/mpeg', 'm4a':  'audio/mp4',
        'mp4':  'video/mp4',  'webm': 'video/webm',
        'gif':  'image/gif',  'png':  'image/png',
        'jpg':  'image/jpeg', 'jpeg': 'image/jpeg',
        'webp': 'image/webp', 'zip':  'application/zip',
    }
    for ext, mime in mimes.items():
        p = os.path.join(DOWNLOAD_DIR, f'{file_id}.{ext}')
        if os.path.exists(p):
            return send_file(p, mimetype=mime, as_attachment=True, download_name=dl_name)

    return 'File not found', 404


# ── Zwiebel-Tor: kommt der Besucher ueber Tor? ────────────────────
# Hintergrund: eine .onion-Adresse kann NUR der Tor Browser aufloesen. Wer
# sie in Firefox/Chrome eintippt, sieht die Fehlerseite des Browsers — bei
# UNS kommt so eine Anfrage nie an, wir koennen sie also auch nicht
# beantworten. Abgefangen wird das eine Ebene frueher: der Link "Onion Site"
# auf home/index.html zeigt auf home/onion.html (Klarnetz, immer erreichbar),
# und diese Seite fragt hier nach, ob sie den Besucher durchwinken darf.
#
# Erkennung bewusst NICHT am User-Agent (frei erfindbar), sondern:
#   1. Host endet auf .onion  -> die Anfrage kam durch den Hidden Service
#   2. Client-IP steht auf der offiziellen Tor-Exit-Node-Liste
# Beides falsch -> "kein Tor", und onion.html bleibt bei der Erklaerseite.
# Diese Richtung ist die sichere: faellt die Pruefung aus (kein Netz, Liste
# alt), sieht der Besucher die Anleitung statt einer toten Adresse.
ONION_ADDRESS = os.environ.get(
    'ONION_ADDRESS',
    'elzd2zcdroyvph632amoxnm2krnqpw23gey4voqoejgn5gqnjq4rrfyd.onion')
ONION_GATE_URL = os.environ.get(
    'ONION_GATE_URL', 'https://home.glappa.de/home/onion.html')

TOR_EXIT_URL     = 'https://check.torproject.org/torbulkexitlist'
TOR_EXIT_FILE    = os.path.join(DOWNLOAD_DIR, 'tor-exits.txt')
TOR_EXIT_MAX_AGE = 6 * 3600   # Liste danach neu holen (Exits wechseln staendig)
TOR_EXIT_RETRY   = 600        # nach einem Fehlversuch nicht sofort wieder quaelen
TOR_EXIT_TIMEOUT = 8

_TOR_EXITS: set = set()
_TOR_NEXT_FETCH  = 0.0        # Epoch-Zeit, ab der wieder geholt werden darf
_TOR_LOCK        = threading.Lock()


def _tor_exits_load_disk():
    """Platten-Kopie der Exit-Liste (ueberlebt Container-Neustarts)."""
    with open(TOR_EXIT_FILE, 'r') as f:
        return {ln.strip() for ln in f if ln.strip() and not ln.startswith('#')}


def _tor_exits():
    """Aktuelle Exit-Node-IPs. Wirft nie — im Zweifel eine leere Menge."""
    global _TOR_EXITS, _TOR_NEXT_FETCH
    if time.time() < _TOR_NEXT_FETCH:
        return _TOR_EXITS

    with _TOR_LOCK:
        if time.time() < _TOR_NEXT_FETCH:      # zweiter Blick unterm Lock
            return _TOR_EXITS

        # Frische Platten-Kopie zuerst: spart den Abruf nach einem Neustart.
        try:
            if time.time() - os.path.getmtime(TOR_EXIT_FILE) < TOR_EXIT_MAX_AGE:
                ips = _tor_exits_load_disk()
                if ips:
                    _TOR_EXITS = ips
                    _TOR_NEXT_FETCH = time.time() + TOR_EXIT_MAX_AGE
                    return _TOR_EXITS
        except OSError:
            pass

        try:
            req = urllib.request.Request(
                TOR_EXIT_URL, headers={'User-Agent': 'glappa-bot/1.0'})
            with urllib.request.urlopen(req, timeout=TOR_EXIT_TIMEOUT) as r:
                raw = r.read().decode('utf-8', 'replace')
            ips = {ln.strip() for ln in raw.splitlines()
                   if ln.strip() and not ln.startswith('#')}
            if not ips:
                raise ValueError('leere Liste')
            _TOR_EXITS = ips
            _TOR_NEXT_FETCH = time.time() + TOR_EXIT_MAX_AGE
            print(f'[onion] Tor-Exit-Liste aktualisiert: {len(ips)} Nodes.', flush=True)
            # Platten-Kopie ist Beiwerk: klappt sie nicht, laeuft die Liste
            # trotzdem — nur der naechste Neustart holt sie halt wieder neu.
            try:
                tmp = TOR_EXIT_FILE + '.tmp'
                with open(tmp, 'w') as f:
                    f.write('\n'.join(sorted(ips)) + '\n')
                os.replace(tmp, TOR_EXIT_FILE)
            except OSError as e:
                print(f'[onion] Exit-Liste nicht zwischengespeichert: {e}', flush=True)
            return _TOR_EXITS
        except Exception as e:
            print(f'[onion] Exit-Liste nicht erreichbar ({type(e).__name__}: {e}) — '
                  f'weiter mit {len(_TOR_EXITS)} bekannten Nodes.', flush=True)
            # Ohne frische Liste: notfalls die alte Platten-Kopie, egal wie alt.
            if not _TOR_EXITS:
                try:
                    _TOR_EXITS = _tor_exits_load_disk()
                except OSError:
                    _TOR_EXITS = set()
            _TOR_NEXT_FETCH = time.time() + TOR_EXIT_RETRY
            return _TOR_EXITS


def _tor_peer_ip() -> str:
    """Die IP, die WIRKLICH bei uns angeklopft hat.

    Apache haengt die echte Gegenstelle HINTEN an X-Forwarded-For an; alles
    davor hat der Client selbst geschickt und darf gefaelscht sein. Fuer die
    Tor-Frage zaehlt darum der letzte Eintrag, nicht der erste."""
    xff = request.headers.get('X-Forwarded-For', '')
    if xff:
        return xff.split(',')[-1].strip()
    return (request.remote_addr or '').strip()


def _tor_verdict():
    """(ist_tor, woran_erkannt)"""
    host = (request.host or '').split(':')[0].lower()
    if host.endswith('.onion'):
        return True, 'onion-host'
    ip = _tor_peer_ip()
    if ip and ip in _tor_exits():
        return True, 'exit-node'
    return False, None


@Downloader.route('/onion/check')
def onion_check():
    """JSON-Auskunft fuer home/onion.html: darf ich weiterleiten?"""
    is_tor, via = _tor_verdict()
    return _cors_resp(jsonify({
        'ok':    True,
        'tor':   is_tor,
        'via':   via,
        'onion': ONION_ADDRESS,
        'url':   f'http://{ONION_ADDRESS}/',
    }))


@Downloader.route('/onion')
def onion_gate():
    """Kurzer Weg fuer alle, die /onion direkt aufrufen: mit Tor geht es
    durch, ohne Tor auf die Zwiebel-Seite mit der Anleitung."""
    is_tor, _ = _tor_verdict()
    target = f'http://{ONION_ADDRESS}/' if is_tor else ONION_GATE_URL
    return Response(status=302, headers={
        'Location': target,
        'Cache-Control': 'no-store',
    })


# ── Visitor Counter ───────────────────────────────────────────────
# Speichert echte unique visits in einer JSON-Datei im Volume.
# Identifikation: long-lived Cookie + IP+UA-Hash als Fallback.
# Bots werden komplett rausgefiltert (UA-basiert) und gar nicht erst gezaehlt.
# Es gibt einen globalen Bucket (_total) und einen pro Seite. Das count-Feld
# in der Response ist der globale -> "wie viele Leute besuchen die Webseite".
COUNTER_FILE = os.path.join(DOWNLOAD_DIR, 'counter.json')
COUNTER_LOCK = threading.Lock()
import hashlib

# Bot-/Crawler-Erkennung per User-Agent. Filtert Suchmaschinen, Uptime-Monitore,
# Preview-Bots, Headless-Browser, generische HTTP-Clients usw.
_BOT_UA_RE = re.compile(
    r'bot\b|crawl|spider|slurp|bingpreview|facebookexternalhit|whatsapp|'
    r'telegram|discordbot|skypeuripreview|linkedinbot|twitterbot|'
    r'pingdom|uptimerobot|gtmetrix|lighthouse|pagespeed|chrome-lighthouse|'
    r'headlesschrome|phantomjs|puppeteer|playwright|selenium|'
    r'monitor|scrape|fetch|wget\b|curl\b|httpclient|python-requests|'
    r'go-http-client|java/|axios|node-fetch|okhttp|libwww',
    re.IGNORECASE
)

def _is_bot():
    ua = request.headers.get('User-Agent', '') or ''
    if len(ua) < 15:
        return True  # leerer oder absurd kurzer UA = kein echter Browser
    if _BOT_UA_RE.search(ua):
        return True
    # Echte Browser senden Sec-Fetch-Site bei XHR/fetch. Fehlt das komplett UND
    # der UA ist nicht klar als Browser identifizierbar -> wahrscheinlich Bot.
    if not request.headers.get('Sec-Fetch-Site'):
        if 'mozilla' not in ua.lower():
            return True
    return False

def _load_counter():
    try:
        with open(COUNTER_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _save_counter(data):
    tmp = COUNTER_FILE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f)
    os.replace(tmp, COUNTER_FILE)

def _migrate_bucket(bucket):
    # Altes Format hatte visitors als Liste; neu: dict {vid: iso_timestamp}.
    v = bucket.get('visitors')
    if isinstance(v, list):
        now_iso = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
        bucket['visitors'] = {vid: now_iso for vid in v}
    elif not isinstance(v, dict):
        bucket['visitors'] = {}
    bucket['count'] = len(bucket['visitors'])
    return bucket

def _ensure_total(data):
    # Wenn _total noch nicht existiert (alte Datei), aus Union aller Site-Buckets
    # aufbauen, damit der Webseite-Total-Counter nicht bei 0 anfaengt.
    if '_total' in data and isinstance(data['_total'].get('visitors'), dict):
        return data
    all_visitors = {}
    for k, b in list(data.items()):
        if k.startswith('_') or not isinstance(b, dict):
            continue
        _migrate_bucket(b)
        for vid, ts in b['visitors'].items():
            if vid not in all_visitors or ts < all_visitors[vid]:
                all_visitors[vid] = ts
    data['_total'] = {'count': len(all_visitors), 'visitors': all_visitors}
    return data

def _visitor_id():
    """Cookie-basierte ID; Fallback: IP+User-Agent-Hash. Erlaubt cross-origin
    Anfragen ohne dass jedes F5 mitzaehlt."""
    cid = request.cookies.get('glappa_visitor')
    if cid and len(cid) == 36:
        return cid, False  # bestehender Visitor
    # Fallback-ID aus IP + UA (deterministisch fuer denselben Browser)
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
    ua = request.headers.get('User-Agent', '')[:200]
    h = hashlib.sha256(f'{ip}|{ua}'.encode()).hexdigest()[:32]
    return f'fp-{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}', True  # neu

def _cors_resp(resp):
    """Allow cross-origin from glappa.de + localhost.
    search.glappa.de ist erlaubt, falls jemand search.html direkt nutzt
    und von dort auch counter angefragt wird (gleiche Apache-Domain)."""
    origin = request.headers.get('Origin', '')
    allowed = ('https://glappa.de', 'http://glappa.de',
               'https://www.glappa.de', 'http://www.glappa.de',
               'https://search.glappa.de',
               'https://home.glappa.de', 'https://home.glappa.de:8080',
               'http://localhost:8099', 'http://127.0.0.1:8099')
    if origin in allowed or origin.startswith(('http://192.168.', 'http://10.',
                                               'http://localhost:', 'http://127.0.0.1:')):
        resp.headers['Access-Control-Allow-Origin'] = origin
        resp.headers['Access-Control-Allow-Credentials'] = 'true'
        resp.headers['Vary'] = 'Origin'
    resp.headers['Cache-Control'] = 'no-store'
    return resp


@Downloader.route('/counter/visit', methods=['POST', 'OPTIONS'])
def counter_visit():
    if request.method == 'OPTIONS':
        # CORS preflight
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, GET, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    site = (request.args.get('site') or 'index').strip()[:32] or 'index'

    with COUNTER_LOCK:
        data = _ensure_total(_load_counter())
        total = _migrate_bucket(data['_total'])
        s     = _migrate_bucket(data.setdefault(site, {'count': 0, 'visitors': {}}))

        if _is_bot():
            # Bots werden nicht gezaehlt. Aktuellen Stand zurueck, kein Cookie.
            resp = jsonify({'count': total['count'], 'site_count': s['count'],
                            'new': False, 'bot': True})
            return _cors_resp(resp)

        vid, _ = _visitor_id()
        now_iso = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())

        is_new_total = vid not in total['visitors']
        is_new_site  = vid not in s['visitors']
        if is_new_total:
            total['visitors'][vid] = now_iso
            total['count'] = len(total['visitors'])
        if is_new_site:
            s['visitors'][vid] = now_iso
            s['count'] = len(s['visitors'])
        if is_new_total or is_new_site:
            _save_counter(data)

    # count = globale unique visitors (echte Menschen), site_count = nur diese Seite
    resp = jsonify({'count': total['count'], 'site_count': s['count'],
                    'new': is_new_total})
    # langer Cookie damit derselbe Browser wiedererkannt wird
    resp.set_cookie('glappa_visitor', vid,
                    max_age=60*60*24*365*5,
                    samesite='None', secure=True, httponly=True, path='/')
    return _cors_resp(resp)


@Downloader.route('/counter/visits', methods=['GET', 'OPTIONS'])
def counter_visits():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
        return _cors_resp(resp)
    site = (request.args.get('site') or '').strip()[:32]
    with COUNTER_LOCK:
        data = _ensure_total(_load_counter())
        total = _migrate_bucket(data['_total'])
        site_count = 0
        if site:
            s = _migrate_bucket(data.setdefault(site, {'count': 0, 'visitors': {}}))
            site_count = s['count']
    return _cors_resp(jsonify({'count': total['count'], 'site_count': site_count}))


# ── GLAPPA-KI: Verbindung zu Ollama ────────────────────────────────
# Nur noch fuer die Werkzeuge (/ki: Uebersetzer, Zusammenfasser). Der Helfer im
# Terminal rechnet im Browser des Besuchers (term/ki.js) und braucht keinen Server.
#
# Env:
#   OLLAMA_URL              Basis-URL der Ollama-API (Compose: http://ollama:11434)
#   GLAPPA_CHAT_MODEL       gruendliches Modell (Default qwen2.5:14b, ~9 GB RAM)
#   GLAPPA_CHAT_MODEL_FAST  schnelles Modell (Default qwen3:4b-instruct, ~3 GB RAM)
import urllib.request
import urllib.error
import secrets
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone

try:
    from zoneinfo import ZoneInfo
    _BERLIN_TZ = ZoneInfo('Europe/Berlin')
except Exception:
    _BERLIN_TZ = timezone(timedelta(hours=1), 'CET')  # ohne tzdata: CET, keine Sommerzeit

OLLAMA_URL       = os.environ.get('OLLAMA_URL', 'http://127.0.0.1:11434').rstrip('/')
CHAT_MODEL_SMART = os.environ.get('GLAPPA_CHAT_MODEL', 'qwen2.5:14b')
CHAT_MODEL_FAST  = os.environ.get('GLAPPA_CHAT_MODEL_FAST', 'qwen3:4b-instruct-2507-q4_K_M')
CHAT_TIMEOUT     = 180   # Sekunden; die erste Anfrage laedt das Modell noch von der Platte
CHAT_KEEP_ALIVE  = '5m'  # danach gibt Ollama den RAM wieder frei (VPS-RAM ist knapp)

# Simple In-Memory-Rate-Limit pro IP (VPS-CPU ist das knappe Gut hier).
_CHAT_RATE: dict = {}
_CHAT_RATE_LOCK = threading.Lock()

def _chat_rate_ok(ip: str, limit: int = 10, window: int = 60) -> bool:
    now = time.time()
    with _CHAT_RATE_LOCK:
        hits = [t for t in _CHAT_RATE.get(ip, []) if now - t < window]
        if len(hits) >= limit:
            _CHAT_RATE[ip] = hits
            return False
        hits.append(now)
        _CHAT_RATE[ip] = hits
        # Aufraeumen, damit das dict nicht ewig waechst
        if len(_CHAT_RATE) > 1000:
            for k in [k for k, v in _CHAT_RATE.items() if not v or now - v[-1] > window]:
                _CHAT_RATE.pop(k, None)
    return True


def _chat_stream_response(req, model: str):
    """
    Proxyt Ollamas NDJSON-Stream als SSE ans Terminal weiter — Tokens
    erscheinen sofort statt erst nach der kompletten Antwort ("GLAPPA-BOT
    denkt zu lange" war vor allem gefuehlte Latenz: CPU-Inferenz braucht
    fuer 260 Tokens gerne 30-60s, in denen der User nur den Blink-Text sah).
    Events:  {"t": "<textstueck>"}  |  {"done": true, "model": ...}  |
             {"err": "<meldung>"}   (Fehler VOR/IN dem Stream)
    Schlimmster Fall (Proxy puffert doch): alles kommt am Ende auf einmal
    an — dasselbe Verhalten wie der alte JSON-Weg, nie schlechter.
    """
    def gen():
        try:
            with urllib.request.urlopen(req, timeout=CHAT_TIMEOUT) as r:
                got_any = False
                for raw in r:
                    raw = raw.strip()
                    if not raw:
                        continue
                    try:
                        chunk = json.loads(raw.decode('utf-8'))
                    except ValueError:
                        continue
                    piece = ((chunk.get('message') or {}).get('content') or '')
                    if piece:
                        got_any = True
                        yield 'data: ' + json.dumps({'t': piece}) + '\n\n'
                    if chunk.get('done'):
                        if not got_any:
                            yield 'data: ' + json.dumps(
                                {'err': 'GLAPPA-BOT hat nur geschwiegen. Nochmal versuchen.'}) + '\n\n'
                            return
                        yield 'data: ' + json.dumps({'done': True, 'model': model}) + '\n\n'
                        return
                yield 'data: ' + json.dumps({'done': True, 'model': model}) + '\n\n'
        except urllib.error.HTTPError as e:
            msg = f'GLAPPA-BOT Stoerung (HTTP {e.code}).'
            try:
                if e.code == 404 and 'not found' in e.read().decode('utf-8', 'replace').lower():
                    msg = (f'Modell {model} fehlt auf dem Server. '
                           f'(docker exec glappa-ollama ollama pull {model})')
            except Exception:
                pass
            yield 'data: ' + json.dumps({'err': msg}) + '\n\n'
        except (urllib.error.URLError, TimeoutError, OSError):
            yield 'data: ' + json.dumps({'err': 'GLAPPA-BOT ist offline. (Ollama nicht erreichbar '
                                                '— laeuft der Container?)'}) + '\n\n'
    resp = Response(gen(), mimetype='text/event-stream',
                    headers={'X-Accel-Buffering': 'no'})
    resp = _cors_resp(resp)
    # no-transform: Proxies sollen den Stream nicht komprimieren/puffern
    resp.headers['Cache-Control'] = 'no-store, no-transform'
    return resp


# ── GLAPPA-KI-Werkzeuge (werkzeuge.html): Uebersetzer + Zusammenfasser ──
# Streaming via _chat_stream_response. Die Seite schickt
# {tool, text, target?, quality, stream:true}; quality waehlt zwischen dem
# schnellen 4b- und dem gruendlichen 14b-Modell — CPU-Inferenz, der User
# soll selbst entscheiden duerfen, ob er auf Qualitaet warten will.
KI_MAX_LEN = {'translate': 2500, 'summarize': 8000}   # Zeichen Input pro Tool
# Whitelist statt freiem target-String: der Wert landet im System-Prompt,
# freier Text waere eine Prompt-Injection-Tuer ("nach Klingonisch. Ausserdem...").
KI_LANGS = ('Deutsch', 'Englisch', 'Franzoesisch', 'Spanisch', 'Italienisch',
            'Polnisch', 'Tuerkisch', 'Russisch', 'Portugiesisch', 'Niederlaendisch',
            'Japanisch', 'Latein')

_KI_PROMPTS = {
    'translate': (
        'Du bist ein praeziser Uebersetzer. Uebersetze den Text des Users '
        'nach {target}. Gib AUSSCHLIESSLICH die Uebersetzung aus — keine '
        'Anmerkungen, keine Anfuehrungszeichen drumherum, keine Erklaerungen, '
        'keine Rueckfragen. Behalte Ton, Absaetze und Zeilenumbrueche bei. '
        'Ist der Text bereits vollstaendig auf {target}, gib ihn unveraendert '
        'zurueck.'
    ),
    'summarize': (
        'Du fasst Texte zusammen. Fasse den Text des Users auf Deutsch '
        'kompakt zusammen: zuerst EIN Satz mit der Kernaussage, dann 3 bis 5 '
        'Stichpunkte, jeder beginnt mit "- ". Erfinde nichts dazu — nur, was '
        'wirklich im Text steht. Reiner Text, keine Markdown-Ueberschriften, '
        'keine Einleitung wie "Hier ist die Zusammenfassung".'
    ),
}

@Downloader.route('/ki', methods=['POST', 'OPTIONS'])
def ki_tool():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    # Eigener Rate-Bucket ('ki:'-Praefix), damit Werkzeug-Nutzung nicht das
    # Chat-Kontingent frisst (und umgekehrt). 6/min: die Antworten sind
    # laenger als Chat-Zeilen, CPU-Zeit ist das knappe Gut.
    if not _chat_rate_ok(f'ki:{ip}', limit=6):
        return _cors_resp(jsonify({'error': 'Langsam! Max. 6 Anfragen pro Minute.'})), 429

    data = request.get_json(force=True, silent=True) or {}
    tool = (data.get('tool') or '').strip().lower()
    if tool not in _KI_PROMPTS:
        return _cors_resp(jsonify({'error': 'Unbekanntes Werkzeug.'})), 400
    text = (data.get('text') or '').strip()
    if not text:
        return _cors_resp(jsonify({'error': 'Kein Text uebergeben.'})), 400
    text = text[:KI_MAX_LEN[tool]]

    sys_prompt = _KI_PROMPTS[tool]
    if tool == 'translate':
        target = (data.get('target') or 'Deutsch').strip()
        if target not in KI_LANGS:
            return _cors_resp(jsonify({'error': 'Unbekannte Zielsprache.'})), 400
        sys_prompt = sys_prompt.format(target=target)

    model = CHAT_MODEL_SMART if (data.get('quality') == 'smart') else CHAT_MODEL_FAST
    if tool == 'translate':
        # Uebersetzung ist etwa so lang wie der Input (~3 Zeichen/Token,
        # etwas Luft) — Zusammenfassung ist per Definition kurz.
        num_predict = min(1200, max(220, len(text) // 2))
    else:
        num_predict = 350

    body = {
        'model': model,
        'messages': [{'role': 'system', 'content': sys_prompt},
                     {'role': 'user', 'content': text}],
        'stream': bool(data.get('stream')),
        # Niedrige Temperatur: Werkzeug, nicht Kreativpartner.
        'options': {'num_predict': num_predict, 'temperature': 0.2},
        'keep_alive': CHAT_KEEP_ALIVE,
    }
    req = urllib.request.Request(
        f'{OLLAMA_URL}/api/chat', data=json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json'}, method='POST')

    if body['stream']:
        return _chat_stream_response(req, model)

    try:
        with urllib.request.urlopen(req, timeout=CHAT_TIMEOUT) as r:
            result = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        return _cors_resp(jsonify({'error': f'GLAPPA-KI Stoerung (HTTP {e.code}).'})), 502
    except (urllib.error.URLError, TimeoutError, OSError):
        return _cors_resp(jsonify({'error': 'GLAPPA-KI ist offline. (Ollama nicht erreichbar '
                                            '— laeuft der Container?)'})), 503
    reply = ((result.get('message') or {}).get('content') or '').strip()
    if not reply:
        return _cors_resp(jsonify({'error': 'GLAPPA-KI hat nur geschwiegen. Nochmal versuchen.'})), 502
    return _cors_resp(jsonify({'reply': reply, 'model': model}))


# ── Link-Kuerzer (werkzeuge.html): https://home.glappa.de/s/<code> ──
# Bewusst selbstgebaut statt Shlink & Co.: ein JSON-File im selben Volume
# wie der Besucher-Counter reicht fuer eine private Seite voellig, kein
# eigener Container, keine DB. Apache proxied /api/short (erstellen) und
# /s/ (aufloesen) hierher.
SHORT_FILE      = os.path.join(DOWNLOAD_DIR, 'shortlinks.json')
SHORT_LOCK      = threading.Lock()
# Ohne Verwechsler (0/o, 1/l/i) — die Codes sollen vorlesbar sein.
SHORT_ALPHABET  = 'abcdefghjkmnpqrstuvwxyz23456789'
SHORT_CODE_LEN  = 5
SHORT_MAX_LINKS = 5000     # Notbremse gegen Bot-Spam ins JSON-File
SHORT_MAX_URL   = 2048
SHORT_BASE      = os.environ.get('SHORT_BASE_URL', 'https://home.glappa.de/s').rstrip('/')

# Klick-Log: eine JSON-Zeile pro Redirect (wer hat wann welchen Kurzlink
# gedrueckt). Liegt wie counter.json im /downloads-Volume -> ueberlebt
# Restarts. Live ansehen: bash restart.sh --log-link. Webansicht: /s/stats.
SHORT_LOG      = os.path.join(DOWNLOAD_DIR, 'shortlinks.log')
SHORT_LOG_MAX  = 2 * 1024 * 1024   # ab ~2 MB auf die letzten Zeilen eindampfen
SHORT_LOG_KEEP = 2000

# Statistikseite /s/stats (HTTP Basic Auth ueber TLS). Eigenes Passwort via
# STATS_PASSWORD_HASH (SHA-256-Hex), sonst gilt das real-shell-Passwort
# (SHELL_PASSWORD_HASH) mit — beide kommen aus _docker/.env via Compose.
# Ist keins von beiden gesetzt, bleibt die Seite komplett zu (403).
STATS_HASH = (os.environ.get('STATS_PASSWORD_HASH')
              or os.environ.get('SHELL_PASSWORD_HASH') or '').strip().lower()

# ── GeoIP: IP -> Laendercode, komplett offline ────────────────────────
# DB-IP Country Lite (mmdb) laedt der Dockerfile-Build nach /app/geoip.
# Fehlt DB oder maxminddb (z.B. lokaler Dev ohne pip install), laeuft
# alles weiter — nur eben ohne Land.
try:
    import maxminddb
    _GEO_DB = maxminddb.open_database(
        os.environ.get('GEOIP_DB', '/app/geoip/dbip-country-lite.mmdb'))
except Exception:
    _GEO_DB = None

def _geo_country(ip: str):
    """ISO-Laendercode ('DE') zu einer IP oder None — wirft nie."""
    if not _GEO_DB or not ip:
        return None
    try:
        rec = _GEO_DB.get(ip)
        return ((rec or {}).get('country') or {}).get('iso_code')
    except Exception:
        return None

def _short_load():
    try:
        with open(SHORT_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _short_save(data):
    tmp = SHORT_FILE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f)
    os.replace(tmp, SHORT_FILE)

def _short_valid_url(url: str):
    """Gibt die normalisierte URL zurueck oder None. Nur http(s) mit Host —
    keine javascript:/data:-Spielereien, keine Steuerzeichen."""
    if not url or len(url) > SHORT_MAX_URL:
        return None
    if any(c.isspace() for c in url) or any(ord(c) < 32 for c in url):
        return None
    if '://' not in url:
        url = 'https://' + url        # "glappa.de/foo" soll einfach klappen
    try:
        parts = urlsplit(url)
        host = parts.hostname or ''
        _ = parts.port                # wirft ValueError bei Muell-"Ports"
    except ValueError:
        return None
    if parts.scheme not in ('http', 'https') or not host:
        return None
    # Echter Hostname, kein Ueberbleibsel wie "javascript" (aus dem
    # https://-Praefix oben wuerde sonst https://javascript:... werden).
    if not re.fullmatch(r'[a-z0-9._-]+|\[[0-9a-f:.]+\]', host):
        return None
    if '.' not in host and host != 'localhost':
        return None
    # Keine Kurzlink-Ketten auf uns selbst (waere eine Redirect-Schleife).
    if parts.netloc.lower() in ('home.glappa.de',) and parts.path.startswith('/s/'):
        return None
    return url

@Downloader.route('/short', methods=['POST', 'OPTIONS'])
def short_create():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'short:{ip}', limit=10):
        return _cors_resp(jsonify({'error': 'Langsam! Max. 10 Links pro Minute.'})), 429

    data = request.get_json(force=True, silent=True) or {}
    url = _short_valid_url((data.get('url') or '').strip())
    if not url:
        return _cors_resp(jsonify({'error': 'Das ist keine brauchbare http(s)-URL.'})), 400

    with SHORT_LOCK:
        links = _short_load()
        # Dedupe: dieselbe URL bekommt denselben Code (haelt das File klein
        # und macht wiederholtes Kuerzen idempotent).
        for code, entry in links.items():
            if entry.get('url') == url:
                return _cors_resp(jsonify({'code': code, 'short': f'{SHORT_BASE}/{code}'}))
        if len(links) >= SHORT_MAX_LINKS:
            return _cors_resp(jsonify({'error': 'Kurzlink-Speicher voll.'})), 507
        for _ in range(20):
            code = ''.join(secrets.choice(SHORT_ALPHABET) for _ in range(SHORT_CODE_LEN))
            # 'stats' ist als Code tabu — /short/stats ist die Statistikseite.
            if code != 'stats' and code not in links:
                break
        else:
            return _cors_resp(jsonify({'error': 'Kein freier Code gefunden.'})), 500
        links[code] = {'url': url, 'ts': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                       'hits': 0}
        _short_save(links)
    return _cors_resp(jsonify({'code': code, 'short': f'{SHORT_BASE}/{code}'}))

def _short_log_click(code: str, url: str):
    """Haengt einen Klick als JSON-Zeile ans Log. Darf den Redirect NIE
    aufhalten — Fehler werden geschluckt. Trimmt das File, wenn es zu
    gross wird (Bots klicken auch)."""
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    entry = {
        'ts':   datetime.now(_BERLIN_TZ).strftime('%Y-%m-%d %H:%M:%S'),
        'code': code,
        'url':  url,
        'ip':   ip,
        'cc':   _geo_country(ip) or '',   # Laendercode, offline aufgeloest
        'ua':   (request.headers.get('User-Agent') or '')[:200],
        'ref':  (request.headers.get('Referer') or '')[:200],
    }
    with SHORT_LOCK:
        try:
            with open(SHORT_LOG, 'a', encoding='utf-8') as f:
                f.write(json.dumps(entry, ensure_ascii=False) + '\n')
            if os.path.getsize(SHORT_LOG) > SHORT_LOG_MAX:
                with open(SHORT_LOG, 'r', encoding='utf-8', errors='replace') as f:
                    keep = f.readlines()[-SHORT_LOG_KEEP:]
                tmp = SHORT_LOG + '.tmp'
                with open(tmp, 'w', encoding='utf-8') as f:
                    f.writelines(keep)
                os.replace(tmp, SHORT_LOG)
        except OSError:
            pass


# ── Statistikseite: /s/stats (Apache proxied /s/ -> /short/) ──────────
# Werkzeug bevorzugt feste Routen vor <code>-Platzhaltern, darum faengt
# /short/stats hier und faellt nie in short_resolve.
from html import escape as _esc

def _stats_auth_ok() -> bool:
    auth = request.authorization
    return bool(auth and auth.password and
                hashlib.sha256(auth.password.encode('utf-8')).hexdigest() == STATS_HASH)

_STATS_CSS = (
    'body{background:#0e0f12;color:#e6e6e6;font-family:"Segoe UI",system-ui,'
    'sans-serif;margin:0;padding:28px 16px;}'
    'main{max-width:1000px;margin:0 auto;}'
    'h1{font-size:1.4em;font-weight:600;margin:0 0 4px;}'
    '.sub{color:#9aa0a6;font-size:0.85em;margin:0 0 22px;}'
    'h2{font-size:1.05em;font-weight:600;margin:26px 0 8px;}'
    'table{width:100%;border-collapse:collapse;font-size:0.85em;}'
    'th{text-align:left;color:#9aa0a6;font-weight:600;padding:6px 8px;'
    'border-bottom:1px solid #33363b;white-space:nowrap;}'
    'td{padding:6px 8px;border-bottom:1px solid #1d2026;vertical-align:top;}'
    'tr:hover td{background:#16181d;}'
    'code{color:#6fd18c;font-family:Consolas,monospace;}'
    '.fl{vertical-align:-1px;border-radius:2px;margin-right:5px;}'
    '.url{color:#e6e6e6;word-break:break-all;}'
    '.dim{color:#6c7178;}'
    '.num{text-align:right;font-variant-numeric:tabular-nums;}'
    'a{color:#6fd18c;text-decoration:none;}a:hover{text-decoration:underline;}'
)

@Downloader.route('/short/stats')
def short_stats():
    if not STATS_HASH:
        return Response(
            'Statistik nicht konfiguriert: STATS_PASSWORD_HASH (oder '
            'SHELL_PASSWORD_HASH) in _docker/.env setzen und Container neu starten.',
            status=403, mimetype='text/plain')
    if not _stats_auth_ok():
        # Browser fragt per Basic-Auth-Dialog nach — laeuft nur ueber TLS
        # (Apache), das Passwort geht also nie im Klartext uebers Netz.
        return Response('Passwort noetig.', status=401, headers={
            'WWW-Authenticate': 'Basic realm="GLAPPA Link-Statistik", charset="UTF-8"'})

    with SHORT_LOCK:
        links = _short_load()
        try:
            with open(SHORT_LOG, 'r', encoding='utf-8', errors='replace') as f:
                raw_lines = f.readlines()[-300:]
        except OSError:
            raw_lines = []

    clicks = []
    for raw in raw_lines:
        try:
            clicks.append(json.loads(raw))
        except ValueError:
            continue
    clicks.reverse()                      # neueste zuerst
    last_click = {}
    for c in clicks:                      # erster Treffer = juengster Klick
        last_click.setdefault(c.get('code'), c.get('ts'))

    total_hits = sum(int(e.get('hits') or 0) for e in links.values())

    def _cut(s, n):
        s = s or ''
        return s if len(s) <= n else s[:n - 1] + '…'

    link_rows = []
    for code, e in sorted(links.items(), key=lambda kv: kv[1].get('ts') or '', reverse=True):
        link_rows.append(
            '<tr><td><code>/s/{c}</code></td>'
            '<td class="url"><a href="{u}" rel="noopener">{ud}</a></td>'
            '<td class="dim">{t}</td><td class="num">{h}</td>'
            '<td class="dim">{lc}</td></tr>'.format(
                c=_esc(code), u=_esc(e.get('url') or ''),
                ud=_esc(_cut(e.get('url'), 70)),
                t=_esc((e.get('ts') or '')[:10]),
                h=int(e.get('hits') or 0),
                lc=_esc(last_click.get(code) or '—')))

    def _flag(cc):
        # Flaggen-PNG von flagcdn (nur diese Admin-Seite laedt das, nicht
        # die Besucher); ist das Icon nicht erreichbar, bleibt der
        # ISO-Code als Text daneben trotzdem lesbar.
        if not cc:
            return '<span class="dim">—</span>'
        low = _esc(cc.lower())
        return ('<img class="fl" src="https://flagcdn.com/16x12/{l}.png" '
                'srcset="https://flagcdn.com/32x24/{l}.png 2x" width="16" '
                'height="12" alt="" loading="lazy">{u}'.format(l=low, u=_esc(cc)))

    click_rows = []
    for c in clicks[:150]:
        # Alte Log-Zeilen (vor dem GeoIP-Feature) haben kein 'cc' —
        # zur Anzeige nachschlagen, die DB gilt ja auch rueckwirkend.
        cc = c.get('cc') or _geo_country(c.get('ip')) or ''
        click_rows.append(
            '<tr><td class="dim">{t}</td><td><code>/s/{c}</code></td>'
            '<td>{ip}</td><td>{fl}</td>'
            '<td class="dim">{ref}</td><td class="dim">{ua}</td></tr>'.format(
                t=_esc(c.get('ts') or '?'), c=_esc(c.get('code') or '?'),
                ip=_esc(c.get('ip') or '?'), fl=_flag(cc),
                ref=_esc(_cut(c.get('ref'), 40) or '—'),
                ua=_esc(_cut(c.get('ua'), 60) or '—')))

    page = (
        '<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="refresh" content="60">'
        '<title>Link-Statistik — Glappa</title>'
        '<style>' + _STATS_CSS + '</style></head><body><main>'
        '<h1>Link-K&uuml;rzer — Statistik</h1>'
        '<p class="sub">{n} Links · {h} Klicks insgesamt · Seite aktualisiert '
        'sich jede Minute · Log: die letzten {k} Klicks</p>'
        '<h2>Links</h2><table><tr><th>Code</th><th>Ziel</th><th>Erstellt</th>'
        '<th>Klicks</th><th>Letzter Klick</th></tr>{lr}</table>'
        '<h2>Letzte Klicks</h2><table><tr><th>Zeit</th><th>Code</th><th>IP</th>'
        '<th>Land</th><th>Herkunft</th><th>Browser</th></tr>{cr}</table>'
        '</main></body></html>'.format(
            n=len(links), h=total_hits, k=len(clicks),
            lr=''.join(link_rows) or '<tr><td colspan="5" class="dim">noch keine Links</td></tr>',
            cr=''.join(click_rows) or '<tr><td colspan="6" class="dim">noch keine Klicks</td></tr>'))
    resp = Response(page, mimetype='text/html')
    resp.headers['Cache-Control'] = 'no-store'
    return resp


_SHORT_404_HTML = (
    '<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">'
    '<title>404 — Glappa</title></head>'
    '<body style="background:#000;color:#0f0;font-family:Courier New,monospace;'
    'text-align:center;padding-top:18vh">'
    '<h1>404 — Kurzlink unbekannt</h1>'
    '<p>Diesen Code kennt der GLAPPA-Kuerzer nicht (mehr).</p>'
    '<p><a style="color:#0ff" href="https://home.glappa.de/home/werkzeuge.html">'
    '&larr; zurueck zu den Werkzeugen</a></p></body></html>'
)

@Downloader.route('/short/<code>')
def short_resolve(code: str):
    code = code.strip().lower()
    with SHORT_LOCK:
        links = _short_load()
        entry = links.get(code)
        if entry:
            entry['hits'] = int(entry.get('hits') or 0) + 1
            _short_save(links)
    if not entry:
        return Response(_SHORT_404_HTML, status=404, mimetype='text/html')
    _short_log_click(code, entry['url'])   # wer/wann/woher — fuer --log-link + /s/stats
    # 302 (temporaer), nicht 301: Browser cachen 301 aggressiv — geloeschte/
    # geaenderte Links waeren sonst clientseitig fuer immer eingebrannt.
    resp = Response(status=302)
    resp.headers['Location'] = entry['url']
    resp.headers['Cache-Control'] = 'no-store'
    return resp


# ══════════════════════════════════════════════════════════════════
# DATEI-KONVERTER — home/convert.html
#
# Ein Endpunkt fuer alle vier Kacheln (Bilder, Audio, Video, PDF). Bilder
# laufen durch Pillow, Audio/Video durch ffmpeg (Subprocess, wie beim
# YouTube-Downloader), PDF-Seiten <-> Bild durch PyMuPDF. Alles passiert
# lokal auf der VPS, nichts geht in die Cloud. Dateien landen kurz in
# CONVERT_DIR und werden danach wieder aufgeraeumt (Quelle sofort, Ergebnis
# verzoegert - der Download braucht noch etwas Zeit zum Rueberladen).
# ══════════════════════════════════════════════════════════════════
CONVERT_DIR = os.path.join(DOWNLOAD_DIR, 'convert')

# Zielformate = Schluessel der Format-/Codec-Tabellen; Quellen = Ziele plus
# reine Lese-Formate. Alias-Endungen (tif, jpeg, heif, aif ...) werden vorher
# auf einen Namen normalisiert (_EXT_ALIAS, im Client spiegelt das extOf()).
_IMG_PIL_FMT = {
    'png': 'PNG', 'jpg': 'JPEG', 'webp': 'WEBP', 'avif': 'AVIF', 'heic': 'HEIF',
    'gif': 'GIF', 'bmp': 'BMP', 'tiff': 'TIFF', 'ico': 'ICO', 'icns': 'ICNS',
}

# -pix_fmt yuv420p: iPhone-Videos sind 10-Bit-HEVC -> ohne den Schalter
# entstuende 10-Bit-H.264, das kaum ein Player abspielt.
_X264 = ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p',
         '-c:a', 'aac', '-b:a', '160k']
_VIDEO_CODEC = {
    'mp4':  _X264 + ['-movflags', '+faststart'],
    'mkv':  _X264,
    'mov':  _X264,
    'm4v':  _X264,
    'flv':  _X264 + ['-ar', '44100'],
    '3gp':  _X264,
    'webm': ['-c:v', 'libvpx-vp9', '-crf', '32', '-b:v', '0', '-c:a', 'libopus'],
    'avi':  ['-c:v', 'mpeg4', '-qscale:v', '5', '-c:a', 'libmp3lame'],
    'wmv':  ['-c:v', 'wmv2', '-qscale:v', '4', '-c:a', 'wmav2', '-b:a', '160k'],
    'mpg':  ['-c:v', 'mpeg2video', '-qscale:v', '4', '-c:a', 'mp2', '-b:a', '192k', '-ar', '48000'],
    'ogv':  ['-c:v', 'libtheora', '-qscale:v', '7', '-c:a', 'libvorbis', '-q:a', '5'],
}
_AUDIO_CODEC = {
    'mp3':  ['-c:a', 'libmp3lame', '-q:a', '2'],
    'wav':  ['-c:a', 'pcm_s16le'],
    'ogg':  ['-c:a', 'libvorbis', '-q:a', '5'],
    'flac': ['-c:a', 'flac'],
    'm4a':  ['-c:a', 'aac', '-b:a', '160k'],
    'aac':  ['-c:a', 'aac', '-b:a', '160k'],
    'opus': ['-c:a', 'libopus', '-b:a', '128k'],
    'wma':  ['-c:a', 'wmav2', '-b:a', '160k'],
    'aiff': ['-c:a', 'pcm_s16be'],
    'ac3':  ['-c:a', 'ac3', '-b:a', '192k'],
    # iPhone-Klingelton: AAC im MP4-Container, iOS nimmt hoechstens 40 s
    'm4r':  ['-c:a', 'aac', '-b:a', '160k', '-t', '40', '-f', 'ipod'],
}

RAW_EXTS = {'dng', 'cr2', 'cr3', 'nef', 'arw', 'orf', 'rw2', 'raf'}
IMAGE_TARGETS = set(_IMG_PIL_FMT)
AUDIO_TARGETS = set(_AUDIO_CODEC)
VIDEO_TARGETS = set(_VIDEO_CODEC)
IMAGE_EXTS = IMAGE_TARGETS | RAW_EXTS | {'svg', 'psd', 'tga', 'jp2', 'pcx', 'ppm'}
AUDIO_EXTS = AUDIO_TARGETS | {'m4b', 'amr', 'caf', 'mka', 'mp2', 'ape', 'weba'}
VIDEO_EXTS = VIDEO_TARGETS | {'ts', 'mts', 'vob', 'rm', 'rmvb', 'asf'}
_EXT_ALIAS = {
    'tif': 'tiff', 'jpeg': 'jpg', 'jfif': 'jpg', 'heif': 'heic', 'j2k': 'jp2',
    'pgm': 'ppm', 'pbm': 'ppm', 'pnm': 'ppm', 'aif': 'aiff', 'oga': 'ogg',
    'mpeg': 'mpg', 'm2ts': 'mts',
}

# Grosszuegig, aber begrenzt - der Konverter laeuft auf derselben kleinen
# VPS wie alles andere ("Pentium Power"), ein Video-Encode ist CPU-Arbeit.
# Bilder 60 MB, weil Kamera-RAWs (DNG, CR3 ...) schnell 30-50 MB haben.
CONVERT_MAX_BYTES = {
    'image': 60 * 1024 * 1024,
    'audio': 80 * 1024 * 1024,
    'video': 200 * 1024 * 1024,
    'pdf':   40 * 1024 * 1024,
}
CONVERT_FFMPEG_TIMEOUT = 600   # sek - passend zum Apache-Proxy-Timeout
CONVERT_PDF_MAX_PAGES  = 30


class _ConvertError(Exception):
    """Fehler, der 1:1 als Nutzertext an den Client geht (kein internes Detail)."""


def _convert_kind(ext: str):
    if ext == 'pdf':
        return 'pdf'
    if ext in IMAGE_EXTS:
        return 'image'
    if ext in AUDIO_EXTS:
        return 'audio'
    if ext in VIDEO_EXTS:
        return 'video'
    return None


def _svg_doc(src_path: str):
    # Aus dem Speicher statt per Pfad oeffnen: so kann ein SVG keine
    # Nachbardateien im Konverter-Ordner per <image href> einbinden.
    with open(src_path, 'rb') as f:
        return fitz.open(stream=f.read(), filetype='svg')


def _open_image(src_path: str, ext: str):
    """Quelle als Pillow-Bild: SVG ueber PyMuPDF, Kamera-RAW ueber rawpy, Rest direkt."""
    try:
        if ext == 'svg':
            doc = _svg_doc(src_path)
            page = doc[0]
            # Vektor -> scharf rendern, laengste Seite 1024..4096 px
            side = max(page.rect.width, page.rect.height, 1)
            zoom = min(max(side, 1024), 4096) / side
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=True)
            # MuPDF liefert vormultipliziertes Alpha ('RGBa')
            return PILImage.frombytes('RGBa', (pix.width, pix.height), pix.samples).convert('RGBA')
        if ext in RAW_EXTS:
            with rawpy.imread(src_path) as raw:
                return PILImage.fromarray(raw.postprocess(use_camera_wb=True))
        im = PILImage.open(src_path)
        im.load()
        if im.mode.startswith('I'):   # 16-Bit-Graustufen (Scanner-TIFF/PNG) -> sonst alles weiss
            im = im.convert('I').point(lambda v: v / 256).convert('L')
    except Exception:
        raise _ConvertError('Datei ist kein lesbares Bild.')
    if getattr(im, 'is_animated', False) and im.format in ('GIF', 'WEBP'):
        return im   # Animation bleibt erhalten (siehe save_all)
    # Handy-Fotos stehen oft per EXIF gedreht - ohne das laege das Ergebnis quer.
    return ImageOps.exif_transpose(im)


def _on_white(im):
    """Transparenz auf Weiss legen - fuer Ziele ohne Alpha (JPG, PDF)."""
    if im.mode in ('RGBA', 'LA', 'P'):
        rgba = im.convert('RGBA')
        bg = PILImage.new('RGB', rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return im.convert('RGB')


def _convert_image(src_path: str, src_ext: str, target: str, base: str):
    pil_fmt = _IMG_PIL_FMT[target]
    out_path = src_path + f'.out.{target}'
    im = _open_image(src_path, src_ext)

    save_kwargs = {}
    if pil_fmt == 'HEIF':
        save_kwargs['quality'] = 85      # libheif-Standard (50) ist fuer Fotos zu grob
    if getattr(im, 'is_animated', False) and pil_fmt in ('GIF', 'WEBP'):
        save_kwargs['save_all'] = True   # Animation behalten (GIF <-> WEBP)
    elif pil_fmt == 'JPEG':
        im = _on_white(im)               # JPEG kennt keine Transparenz
        save_kwargs['quality'] = 92
    elif pil_fmt == 'BMP' and im.mode not in ('RGB', 'L', 'P'):
        im = im.convert('RGB')
    elif im.mode not in ('RGB', 'RGBA', 'L', 'P') or (
            pil_fmt in ('HEIF', 'AVIF', 'ICNS') and im.mode not in ('RGB', 'RGBA')):
        # CMYK, 16 Bit, Palette ... -> etwas, das jedes Zielformat schreiben kann
        im = im.convert('RGBA' if 'A' in im.mode or 'transparency' in im.info else 'RGB')

    if pil_fmt == 'ICO':
        save_kwargs['sizes'] = [(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)]
    elif pil_fmt == 'ICNS' and im.width != im.height:
        # Mac-Icons sind quadratisch - sonst wuerde Pillow das Bild verzerren
        side = max(im.size)
        sq = PILImage.new('RGBA', (side, side), (0, 0, 0, 0))
        sq.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
        im = sq

    try:
        im.save(out_path, pil_fmt, **save_kwargs)
    except Exception:
        raise _ConvertError('Pillow konnte die Datei nicht in dieses Format schreiben.')
    return out_path, f'{base}.{target}'


def _convert_image_to_pdf(src_path: str, src_ext: str, base: str):
    out_path = src_path + '.out.pdf'
    if src_ext == 'svg':
        try:
            pdf = _svg_doc(src_path).convert_to_pdf()   # Vektor bleibt Vektor
        except Exception:
            raise _ConvertError('Datei ist kein lesbares Bild.')
        with open(out_path, 'wb') as f:
            f.write(pdf)
    else:
        _on_white(_open_image(src_path, src_ext)).save(out_path, 'PDF')
    return out_path, f'{base}.pdf'


def _convert_pdf_to_image(src_path: str, target: str, base: str):
    pil_ext = 'jpg' if target in ('jpg', 'jpeg') else 'png'
    try:
        doc = fitz.open(src_path)
    except Exception:
        raise _ConvertError('Datei ist kein lesbares PDF.')

    page_paths = []
    try:
        if doc.page_count < 1:
            raise _ConvertError('PDF enthaelt keine Seiten.')
        if doc.page_count > CONVERT_PDF_MAX_PAGES:
            raise _ConvertError(f'PDF hat zu viele Seiten (max. {CONVERT_PDF_MAX_PAGES}).')

        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=150)
            p = f'{src_path}.page{i + 1}.{pil_ext}'
            pix.save(p)
            page_paths.append(p)

        if len(page_paths) == 1:
            out_path = src_path + f'.out.{target}'
            os.replace(page_paths[0], out_path)
            page_paths = []
            return out_path, f'{base}.{target}'

        out_path = src_path + '.out.zip'
        with zipfile.ZipFile(out_path, 'w', zipfile.ZIP_DEFLATED) as zf:
            for i, p in enumerate(page_paths):
                zf.write(p, f'{base}_seite{i + 1}.{pil_ext}')
        return out_path, f'{base}_seiten.zip'
    finally:
        doc.close()
        for p in page_paths:
            try:
                os.remove(p)
            except OSError:
                pass


def _convert_media(src_path: str, target: str, base: str):
    out_path = src_path + f'.out.{target}'
    cmd = ['ffmpeg', '-y', '-i', src_path]
    if target == 'gif':
        cmd += ['-vf', 'fps=12,scale=480:-1:flags=lanczos']
    elif target in AUDIO_TARGETS:
        cmd += ['-vn'] + _AUDIO_CODEC[target]
    else:
        # H.264 & Co. brauchen gerade Kantenlaengen (z. B. bei GIF-Quellen)
        cmd += ['-vf', 'scale=trunc(iw/2)*2:trunc(ih/2)*2'] + _VIDEO_CODEC[target]
    cmd += [out_path]

    try:
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               timeout=CONVERT_FFMPEG_TIMEOUT)
    except FileNotFoundError:
        raise _ConvertError('ffmpeg ist auf dem Server nicht installiert.')
    except subprocess.TimeoutExpired:
        raise _ConvertError('Konvertierung hat zu lange gedauert (Timeout) - kleinere Datei versuchen.')

    if proc.returncode != 0 or not os.path.exists(out_path):
        err = proc.stderr.decode(errors='replace')
        Downloader.logger.warning('ffmpeg convert failed: %s', err[-2000:])
        # Video ohne Ton (Bildschirmaufnahme, GIF-Video) -> -vn laesst nichts uebrig
        if target in AUDIO_TARGETS and 'does not contain any stream' in err:
            raise _ConvertError('Die Datei hat keine Tonspur.')
        raise _ConvertError('ffmpeg konnte die Datei nicht konvertieren (Format evtl. nicht unterstuetzt).')
    return out_path, f'{base}.{target}'


@Downloader.route('/convert', methods=['POST', 'OPTIONS'])
def convert_file():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    up = request.files.get('file')
    target = (request.form.get('target') or '').strip().lower().lstrip('.')
    target = _EXT_ALIAS.get(target, target)
    if not up or not up.filename:
        return _cors_resp(jsonify({'error': 'Keine Datei erhalten.'})), 400
    if target not in (IMAGE_TARGETS | AUDIO_TARGETS | VIDEO_TARGETS | {'pdf'}):
        return _cors_resp(jsonify({'error': 'Unbekanntes Zielformat.'})), 400

    src_ext = os.path.splitext(up.filename)[1].lstrip('.').lower()
    src_ext = _EXT_ALIAS.get(src_ext, src_ext)   # gleiche Normalisierung wie im Client (extOf())
    src_kind = _convert_kind(src_ext)
    if src_kind is None:
        return _cors_resp(jsonify({'error': f'Format ".{src_ext}" wird nicht unterstuetzt.'})), 400
    if src_ext == target:
        return _cors_resp(jsonify({'error': 'Quelle und Ziel sind bereits gleich.'})), 400

    tgt_kind = _convert_kind(target)
    is_img_to_pdf   = src_kind == 'image' and target == 'pdf'
    is_pdf_to_img   = src_kind == 'pdf' and target in ('png', 'jpg')
    is_video_to_gif = src_kind == 'video' and target == 'gif'
    is_video_to_aud = src_kind == 'video' and tgt_kind == 'audio'
    is_gif_to_video = src_ext == 'gif' and tgt_kind == 'video'
    is_same_kind    = src_kind == tgt_kind and src_kind in ('image', 'audio', 'video')
    if not (is_img_to_pdf or is_pdf_to_img or is_video_to_gif or is_video_to_aud
            or is_gif_to_video or is_same_kind):
        return _cors_resp(jsonify({'error': 'Diese Kombination wird nicht unterstuetzt.'})), 400

    if src_kind == 'image' and PILImage is None:
        return _cors_resp(jsonify({'error': 'Bildkonvertierung ist auf dem Server nicht installiert (Pillow fehlt).'})), 503
    if is_pdf_to_img and fitz is None:
        return _cors_resp(jsonify({'error': 'PDF-Konvertierung ist auf dem Server nicht installiert (PyMuPDF fehlt).'})), 503

    limit = CONVERT_MAX_BYTES.get(src_kind, 25 * 1024 * 1024)
    if request.content_length and request.content_length > limit + 65536:
        return _cors_resp(jsonify({'error': f'Datei zu gross (max. {limit // (1024 * 1024)} MB).'})), 413

    os.makedirs(CONVERT_DIR, exist_ok=True)
    job = uuid.uuid4().hex
    src_path = os.path.join(CONVERT_DIR, f'{job}_in.{src_ext}')
    up.save(src_path)

    try:
        if os.path.getsize(src_path) > limit:
            return _cors_resp(jsonify({'error': f'Datei zu gross (max. {limit // (1024 * 1024)} MB).'})), 413

        base = safe_title(os.path.splitext(os.path.basename(up.filename))[0]) or 'datei'

        if is_img_to_pdf:
            out_path, out_name = _convert_image_to_pdf(src_path, src_ext, base)
        elif is_pdf_to_img:
            out_path, out_name = _convert_pdf_to_image(src_path, target, base)
        elif src_kind == 'image' and tgt_kind == 'image':
            out_path, out_name = _convert_image(src_path, src_ext, target, base)
        else:  # audio/video (inkl. Video->Ton, Video->GIF, GIF->Video)
            out_path, out_name = _convert_media(src_path, target, base)

        cleanup_later(out_path, delay=900)
        resp = send_file(out_path, as_attachment=True, download_name=out_name)
        # Content-Disposition ist per Default fuer Cross-Origin-Fetch unsichtbar -
        # der Client braucht ihn, um den echten Dateinamen auszulesen.
        resp.headers['Access-Control-Expose-Headers'] = 'Content-Disposition'
        return _cors_resp(resp)
    except _ConvertError as e:
        return _cors_resp(jsonify({'error': str(e)})), 422
    except Exception:
        Downloader.logger.exception('convert failed')
        return _cors_resp(jsonify({'error': 'Konvertierung fehlgeschlagen.'})), 500
    finally:
        try:
            os.remove(src_path)
        except OSError:
            pass


# ══════════════════════════════════════════════════════════════════
# PGP-CHAT — Ende-zu-Ende-verschluesselter Raum-Chat (home/pgp.html)
#
# Der Server ist hier NUR Briefkasten: Die Clients erzeugen ihre
# Schluesselpaare im Browser (OpenPGP.js, lokal gehostet), verschluesseln
# jede Nachricht an alle Public Keys im Raum und schicken ausschliesslich
# den armored Ciphertext hoch. Hier wird nichts entschluesselt und nichts
# Entschluesselbares gespeichert — nur das Roster (Name + Public Key +
# Heartbeat) und Ciphertext-Blobs mit Laufnummer fuers Polling.
#
# Raeume entstehen implizit beim ersten Beitritt; wer den Raumnamen kennt,
# kann beitreten (das ist das Zugangsmodell — der Raumname ist das geteilte
# Geheimnis). Wichtig fuer die Vertraulichkeit: Nachrichten werden nur an
# die Keys verschluesselt, die BEIM ABSENDEN im Roster stehen — wer spaeter
# joint, kann alte Nachrichten nicht lesen (Clients zeigen dafuer ein
# Schloss-Placeholder).
#
# Direktchats (Client-Feature): pgp.html leitet aus ZWEI Fingerprints
# deterministisch eine Raum-ID ab (SHA-256 ueber beide, sortiert) — fuer
# den Server ist das einfach ein weiterer Raum-Hash, er kann Direktchats
# nicht von normalen Raeumen unterscheiden.
#
# Anonymitaet: Der Klartext-Raumname erreicht den Server NIE — der Client
# schickt nur SHA-256("glappa-pgp-room:v1:" + name). Alle /pgp-Requests
# sind POSTs (nichts Identifizierendes in URLs/Query-Strings), IPs werden
# nirgends persistiert (nur fluechtig im RAM fuers Rate-Limit), und der
# Apache-vhost nimmt /api/pgp/ komplett aus dem Access-Log. Namen sind
# frei gewaehlte Pseudonyme, Zeitstempel nur minutengenau.
# ══════════════════════════════════════════════════════════════════
PGP_FILE        = os.path.join(DOWNLOAD_DIR, 'pgpchat.json')
PGP_LOCK        = threading.Lock()
PGP_ROOM_RE     = re.compile(r'[0-9a-f]{64}')   # SHA-256-Hash des Raumnamens
PGP_FP_RE       = re.compile(r'[0-9A-F]{40}|[0-9A-F]{64}')  # v4- bzw. v6-Key-Fingerprint
PGP_MAX_ROOMS   = 200
PGP_MAX_MEMBERS = 20
PGP_MAX_MSGS    = 200              # pro Raum behalten (Ringpuffer)
PGP_MAX_KEY     = 12000            # armored Public Key
# Dateien (Drag & Drop) sind auch nur armored PGP-Blobs — aber grosse.
# Alles ueber PGP_INLINE_MAX wandert als eigene Datei nach PGP_FILES_DIR,
# damit nicht jeder Heartbeat-Save das JSON samt Megabytes neu schreibt;
# im JSON steht dann nur {fid, fsize} und /pgp/file/<fid> liefert den Blob.
PGP_INLINE_MAX  = 12000                # bis hierhin wohnt der Blob im JSON
PGP_MAX_FILE    = 10 * 1024 * 1024     # groesster armored Blob (~7 MB Rohdatei)
PGP_ROOM_BYTES  = 40 * 1024 * 1024     # Blob-Summe je Raum (Texte + Dateien)
PGP_FILES_DIR   = os.path.join(DOWNLOAD_DIR, 'pgpfiles')
PGP_MAX_NAME    = 24
PGP_MEMBER_TTL  = 300              # sek ohne Poll -> aus dem Roster
PGP_ROOM_TTL    = 3 * 86400        # sek ohne Aktivitaet -> Raum geloescht
# ── Live-Uebertragung fuer GROSSE Dateien (NICHT persistiert) ──────
# Grosse Dateien laufen als Chunk-Strom durch: der Client zerlegt die
# Datei in ~4-MB-Scheiben und verschluesselt JEDE einzeln. Ein Chunk
# liegt nur in PGP_XFER_DIR, bis ihn alle Empfaenger abgeholt haben
# (oder die TTL zuschlaegt), und wird dann SOFORT geloescht — es liegen
# nie mehr als PGP_XWINDOW Bytes je Raum herum (Flusskontrolle: der
# Sender muss warten, bis die Empfaenger nachkommen), und im Verlauf
# (msgs) taucht die Datei gar nicht auf. Nichts wird gespeichert.
PGP_XFER_DIR    = os.path.join(DOWNLOAD_DIR, 'pgpxfers')
# Turbo (2026-11): Chunks kommen jetzt BINAER (/pgp/xupb, kein Base64 im
# JSON mehr — 33 % weniger Bytes, kein 6-MB-JSON-Parsing), ~8 MB roh, und
# die Clients laden/holen mehrere parallel. Alte armored Chunks (~4 MB
# roh, /pgp/xup) gehen weiterhin. Grenze je Datei: ~4 GB (Client).
PGP_XCHUNK_MAX  = 12 * 1024 * 1024     # ein Chunk (binaer ~8 MB, armored alt ~5.4 MB)
PGP_XTOTAL_MAX  = 640                  # Chunks je Transfer (512 x 8 MB = 4 GB roh)
PGP_XWINDOW     = 96 * 1024 * 1024     # unabgeholte Bytes je Raum
PGP_XWINDOW_ALL = 384 * 1024 * 1024    # ... und ueber ALLE Raeume (Plattenschutz)
PGP_XWAIT_MAX   = 20                   # sek: Long-Poll bzw. Warten aufs Fenster
PGP_SIG_TTL     = 60                   # sek: P2P-Verbindungsaufbau-Nachrichten
PGP_SIG_MAX     = 64 * 1024            # armored Signal (SDP + Kandidaten)
# TTL bewusst KURZ: ein lebendiger Transfer wird bei jedem xup/xget
# angefasst — nur kaputte (Sender/Empfaenger weg, Tab zu, Reload) bleiben
# liegen, und die muessen schnell weg, weil ihre Chunks sonst das
# PGP_XWINDOW des Raums blockieren und JEDE weitere Uebertragung
# verhungern lassen (so geschehen: 30-min-Zombies nach Reload).
PGP_XFER_TTL    = 180                  # sek ohne Aktivitaet -> Transfer weg
PGP_XFERS_MAX   = 3                    # gleichzeitige Transfers je Raum
PGP_XDEAD_TTL   = 3600                 # sek: Tombstone abgebrochener Transfers
PGP_TID_RE      = re.compile(r'[0-9a-f]{32}')

def _pgp_load():
    try:
        with open(PGP_FILE, 'r') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def _pgp_save(rooms):
    tmp = PGP_FILE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(rooms, f)
    os.replace(tmp, PGP_FILE)

def _pgp_msg_bytes(m) -> int:
    return len(m.get('body') or '') + int(m.get('fsize') or 0)

def _pgp_del_file(m):
    """Blob-Datei einer Nachricht mit entsorgen (falls sie eine hat)."""
    fid = m.get('fid')
    if not fid:
        return
    try:
        os.remove(os.path.join(PGP_FILES_DIR, fid + '.asc'))
    except OSError:
        pass

def _pgp_xfer_del(x):
    """Alle noch liegenden Chunk-Dateien eines Live-Transfers loeschen."""
    for c in (x.get('chunks') or {}).values():
        try:
            os.remove(os.path.join(PGP_XFER_DIR, (c.get('fid') or '?') + '.asc'))
        except OSError:
            pass

def _pgp_prune(rooms) -> bool:
    """Tote Raeume und Mitglieder ohne Heartbeat entsorgen. True = geaendert."""
    now = time.time()
    changed = False
    for rname in list(rooms):
        room = rooms[rname]
        if now - (room.get('ts') or 0) > PGP_ROOM_TTL:
            for m in room.get('msgs') or []:
                _pgp_del_file(m)
            for x in (room.get('xfers') or {}).values():
                _pgp_xfer_del(x)
            del rooms[rname]
            changed = True
            continue
        for fp in list(room.get('keys') or {}):
            if now - (room['keys'][fp].get('seen') or 0) > PGP_MEMBER_TTL:
                del room['keys'][fp]
                changed = True
        # Haengengebliebene Live-Transfers (Sender/Empfaenger weg) entsorgen.
        # Tombstone merken: ein Sender, der noch Chunks nachschiebt, bekommt
        # so einen klaren Fehler statt eines stillen Transfer-Neuanfangs.
        for tid in list(room.get('xfers') or {}):
            if now - (room['xfers'][tid].get('ts') or 0) > PGP_XFER_TTL:
                _pgp_xfer_del(room['xfers'][tid])
                del room['xfers'][tid]
                room.setdefault('xdead', {})[tid] = now
                changed = True
        for tid in list(room.get('xdead') or {}):
            if now - room['xdead'][tid] > PGP_XDEAD_TTL:
                del room['xdead'][tid]
                changed = True
    # Waisen-Blobs wegraeumen (Crash zwischen Datei-Write und JSON-Save):
    # alles, was kein Raum mehr referenziert und aelter als 1h ist.
    try:
        have = {m.get('fid') for room in rooms.values()
                for m in room.get('msgs') or []}
        for p in glob.glob(os.path.join(PGP_FILES_DIR, '*.asc')):
            if os.path.basename(p)[:-4] not in have and now - os.path.getmtime(p) > 3600:
                os.remove(p)
        have_x = {c.get('fid') for room in rooms.values()
                  for x in (room.get('xfers') or {}).values()
                  for c in (x.get('chunks') or {}).values()}
        for p in glob.glob(os.path.join(PGP_XFER_DIR, '*.asc')):
            if os.path.basename(p)[:-4] not in have_x and now - os.path.getmtime(p) > 3600:
                os.remove(p)
    except OSError:
        pass
    return changed

def _pgp_roster(room):
    return [{'fp': fp, 'name': m.get('name') or '?', 'key': m.get('key') or ''}
            for fp, m in sorted((room.get('keys') or {}).items(),
                                key=lambda kv: kv[1].get('joined') or 0)]

# ── Wecker fuer Live-Transfers (nur RAM, nichts davon landet auf Platte) ──
# _PGP_XGEN zaehlt JEDE Aenderung (Chunk hoch, Chunk quittiert, Abbruch,
# Signal); wer wartet (Long-Poll /pgp/xwait, Uploader vor vollem Fenster),
# schlaeft auf PGP_XCOND, bis sich der Zaehler bewegt. PGP_XVER[raum] merkt
# sich den Zaehlerstand der letzten Aenderung, die EMPFAENGER interessiert
# (neuer Chunk, Transfer weg, Signal) — so weckt eine Quittung in Raum A
# keinen Long-Poll in Raum B auf. Prozess-lokal reicht: app.py laeuft als
# EIN Prozess (VPS: python app.py, threaded; Dev: gunicorn --workers 1).
PGP_XCOND = threading.Condition()
_PGP_XGEN = 0
PGP_XVER  = {}
# P2P-Verbindungsaufbau (WebRTC-Angebot/Antwort): kurzlebige, an EINEN
# Empfaenger gerichtete, PGP-verschluesselte+signierte Zettel. Nur RAM,
# TTL 60 s, werden beim Abholen geloescht — tauchen nie im Verlauf auf.
PGP_SIGS  = {}        # raum -> [{'from', 'to', 'body', 'ts'}]

def _pgp_xbump(rname=None):
    """Aenderung melden; mit rname auch die Long-Polls dieses Raums wecken."""
    global _PGP_XGEN
    with PGP_XCOND:
        _PGP_XGEN += 1
        if rname:
            PGP_XVER[rname] = _PGP_XGEN
            if len(PGP_XVER) > 4 * PGP_MAX_ROOMS:      # nicht ewig wachsen
                for k in list(PGP_XVER)[:len(PGP_XVER) // 2]:
                    del PGP_XVER[k]
        PGP_XCOND.notify_all()

def _pgp_xsleep(gen, until):
    """Schlafen, bis sich _PGP_XGEN gegenueber gen bewegt oder until erreicht ist."""
    with PGP_XCOND:
        while _PGP_XGEN == gen:
            left = until - time.time()
            if left <= 0:
                return
            PGP_XCOND.wait(min(left, 5))

def _pgp_sigs_take(rname, fp):
    """Signale fuer fp abholen (und dabei loeschen) + Abgelaufenes wegwerfen."""
    now = time.time()
    with PGP_XCOND:
        lst = [s for s in PGP_SIGS.get(rname) or [] if now - s['ts'] < PGP_SIG_TTL]
        mine = [{'from': s['from'], 'body': s['body']} for s in lst if s['to'] == fp]
        rest = [s for s in lst if s['to'] != fp]
        if rest:
            PGP_SIGS[rname] = rest
        else:
            PGP_SIGS.pop(rname, None)
    return mine

def _pgp_xlist(room, fp):
    """Live-Transfers, die DIESEN Empfaenger noch angehen (fuer poll/xwait).
    Auch OHNE abholbereite Chunks melden (ready leer, z.B. Sender laedt
    gerade noch hoch): der Client braucht das Lebenszeichen + den 'up'-Stand,
    um kaputte Transfers (Chunks weg nach Reload) erkennen zu koennen."""
    xl = []
    for tid, x in (room.get('xfers') or {}).items():
        if fp == x.get('fp') or fp not in (x.get('to') or []):
            continue
        chunks = x.get('chunks') or {}
        ready, had = [], []
        for i in (x.get('updone') or []):
            c = chunks.get(str(i))
            if c is None or fp in (c.get('got') or []):
                had.append(int(i))    # hat er schon (quittiert bzw. geloescht)
            else:
                ready.append(int(i))
        if len(had) >= (x.get('total') or 0):
            continue              # dieser Empfaenger ist komplett fertig
        # 'had' = Chunks, die laut Server bei DIESEM Empfaenger schon
        # angekommen sind. Fehlt einer davon im Browser, ist er verloren
        # (Seite neu geladen) — das erkennt der Client daran. ('up' nur noch
        # fuer alte Seiten: seit parallelem Hochladen ist updone nicht mehr
        # lueckenlos, "die ersten up Chunks" stimmt also nicht mehr.)
        xl.append({'tid': tid, 'fp': x['fp'], 'total': x['total'],
                   'ready': sorted(ready), 'had': sorted(had),
                   'up': len(x.get('updone') or []),
                   'bin': bool(x.get('bin')),
                   'csz': int(x.get('csz') or 4 * 1024 * 1024)})
    return xl

def _pgp_x_pending(rooms, rname):
    """Unabgeholte Chunk-Bytes: (in diesem Raum, ueber alle Raeume)."""
    mine = tot = 0
    for rn, room in rooms.items():
        for x in (room.get('xfers') or {}).values():
            s = sum(c.get('size') or 0 for c in (x.get('chunks') or {}).values())
            tot += s
            if rn == rname:
                mine += s
    return mine, tot

def _pgp_xup_core(rname, fp, tid, idx, total, to, body, is_bin, csz):
    """Gemeinsamer Kern von /pgp/xup (armored, alt) und /pgp/xupb (binaer).
    Ist das Fenster voll, wartet der Request bis zu PGP_XWAIT_MAX Sekunden
    darauf, dass Empfaenger Chunks quittieren (statt sofort 'wait' zu sagen
    und den Sender 1.5 s schlafen zu lassen) — das haelt die Leitung voll.
    Rueckgabe: (dict, http_status)."""
    deadline = time.time() + PGP_XWAIT_MAX
    while True:
        now = time.time()
        with PGP_LOCK:
            rooms = _pgp_load()
            _pgp_prune(rooms)
            room = rooms.get(rname)
            if room is None or fp not in room['keys']:
                return {'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'}, 403
            xfers = room.setdefault('xfers', {})
            x = xfers.get(tid)
            if x is None:
                if tid in (room.get('xdead') or {}):
                    # Transfer wurde abgebrochen (Empfaenger ausgestiegen oder
                    # TTL) — dem Sender KLAR sagen statt still neu anzufangen.
                    return {'error': 'Uebertragung abgebrochen — bitte neu senden.'}, 409
                if len(xfers) >= PGP_XFERS_MAX:
                    return {'error': f'Max. {PGP_XFERS_MAX} Live-Uebertragungen gleichzeitig je Raum.'}, 507
                members = [k for k in room['keys'] if k != fp]
                if to is None:
                    rcpt = members
                else:
                    # Client nennt die Empfaenger selbst (z.B. nur die, zu
                    # denen keine P2P-Direktverbindung zustande kam)
                    rcpt = [k for k in members if k in to]
                if not rcpt:
                    return {'error': 'Niemand im Raum, der empfangen koennte.'}, 400
                x = xfers[tid] = {'fp': fp, 'to': rcpt, 'total': total, 'ts': now,
                                  'chunks': {}, 'updone': [],
                                  'bin': bool(is_bin), 'csz': int(csz)}
            if x['fp'] != fp or x['total'] != total or bool(x.get('bin')) != bool(is_bin):
                return {'error': 'Transfer-Daten passen nicht zusammen.'}, 409
            if idx in x['updone']:
                return {'ok': True}, 200    # Retry -> idempotent
            p_room, p_all = _pgp_x_pending(rooms, rname)
            if p_room + len(body) <= PGP_XWINDOW and p_all + len(body) <= PGP_XWINDOW_ALL:
                os.makedirs(PGP_XFER_DIR, exist_ok=True)
                fid = secrets.token_hex(16)
                if is_bin:
                    with open(os.path.join(PGP_XFER_DIR, fid + '.asc'), 'wb') as f:
                        f.write(body)
                else:
                    with open(os.path.join(PGP_XFER_DIR, fid + '.asc'), 'w') as f:
                        f.write(body)
                x['chunks'][str(idx)] = {'fid': fid, 'size': len(body), 'got': []}
                x['updone'].append(idx)
                x['ts'] = now
                room['ts'] = now
                _pgp_save(rooms)
                done = True
            else:
                # Lebenszeichen auch beim Warten — sonst prunt die (kurze)
                # XFER_TTL einen Sender weg, der nur aufs Fenster wartet.
                x['ts'] = now
                _pgp_save(rooms)
                done = False
            gen = _PGP_XGEN
        if done:
            _pgp_xbump(rname)
            return {'ok': True}, 200
        if time.time() >= deadline:
            return {'ok': False, 'wait': True}, 200
        _pgp_xsleep(gen, deadline)

@Downloader.route('/pgp/join', methods=['POST', 'OPTIONS'])
def pgp_join():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'pgpjoin:{ip}', limit=12):
        return _cors_resp(jsonify({'error': 'Langsam! Max. 12 Beitritte pro Minute.'})), 429

    data  = request.get_json(force=True, silent=True) or {}
    rname = (data.get('room') or '').strip().lower()
    name  = ' '.join((data.get('name') or '').split())[:PGP_MAX_NAME]
    fp    = (data.get('fp') or '').strip().upper()
    key   = (data.get('key') or '').strip()
    if not PGP_ROOM_RE.fullmatch(rname):
        return _cors_resp(jsonify({'error': 'Kaputte Raum-ID.'})), 400
    if not name:
        return _cors_resp(jsonify({'error': 'Name fehlt.'})), 400
    if not PGP_FP_RE.fullmatch(fp):
        return _cors_resp(jsonify({'error': 'Kaputter Fingerprint.'})), 400
    if (not key.startswith('-----BEGIN PGP PUBLIC KEY BLOCK-----')
            or len(key) > PGP_MAX_KEY):
        return _cors_resp(jsonify({'error': 'Das ist kein armored Public Key.'})), 400

    now = time.time()
    with PGP_LOCK:
        rooms = _pgp_load()
        _pgp_prune(rooms)
        room = rooms.get(rname)
        if room is None:
            if len(rooms) >= PGP_MAX_ROOMS:
                return _cors_resp(jsonify({'error': 'Alle Raeume belegt. Spaeter nochmal.'})), 507
            room = rooms[rname] = {'seq': 0, 'ts': now, 'keys': {}, 'msgs': []}
        entry = room['keys'].get(fp)
        # Schluessel-Bindung: derselbe Fingerprint darf NIE mit einem anderen
        # Key ueberschrieben werden — sonst koennte ein Angreifer einen
        # Empfaenger-Slot kapern und kuenftige Nachrichten an sich umleiten.
        if entry and entry.get('key') != key:
            return _cors_resp(jsonify({'error': 'Dieser Fingerprint ist schon mit einem anderen Schluessel im Raum.'})), 409
        if entry is None and len(room['keys']) >= PGP_MAX_MEMBERS:
            return _cors_resp(jsonify({'error': f'Raum voll (max. {PGP_MAX_MEMBERS} Leute).'})), 507
        room['keys'][fp] = {'name': name, 'key': key, 'seen': now,
                            'joined': (entry or {}).get('joined') or now}
        room['ts'] = now
        _pgp_save(rooms)
        return _cors_resp(jsonify({'ok': True, 'seq': room['seq'],
                                   'roster': _pgp_roster(room)}))

# POST statt GET, obwohl es "nur lesen" ist: Raum-ID und Fingerprint sollen
# in keinem Request-Log (URL/Query-String) landen — POST-Bodies loggt keiner.
@Downloader.route('/pgp/poll', methods=['POST', 'OPTIONS'])
def pgp_poll():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    data  = request.get_json(force=True, silent=True) or {}
    rname = (data.get('room') or '').strip().lower()
    fp    = (data.get('fp') or '').strip().upper()
    try:
        since = int(data.get('since') or 0)
    except (TypeError, ValueError):
        since = 0
    if not PGP_ROOM_RE.fullmatch(rname):
        return _cors_resp(jsonify({'error': 'Kaputte Raum-ID.'})), 400

    now = time.time()
    with PGP_LOCK:
        rooms = _pgp_load()
        changed = _pgp_prune(rooms)
        room = rooms.get(rname)
        if room is None:
            if changed:
                _pgp_save(rooms)
            return _cors_resp(jsonify({'error': 'Raum existiert nicht (mehr).'})), 404
        me = room['keys'].get(fp)
        if me is not None and now - (me.get('seen') or 0) > 45:
            # Heartbeat nur alle ~45s auf Platte — sonst schreibt jeder Poll
            # (alle paar Sekunden pro Mitglied) das ganze JSON neu.
            me['seen'] = now
            changed = True
        if changed:
            _pgp_save(rooms)
        msgs = [m for m in room['msgs'] if m['seq'] > since]
        xl = _pgp_xlist(room, fp)
        member = me is not None
        roster = _pgp_roster(room)
        seq = room['seq']
    sigs = _pgp_sigs_take(rname, fp) if member else []
    return _cors_resp(jsonify({'seq': seq, 'member': member,
                               'roster': roster, 'msgs': msgs,
                               'xfers': xl, 'sigs': sigs}))

@Downloader.route('/pgp/send', methods=['POST', 'OPTIONS'])
def pgp_send():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'pgpsend:{ip}', limit=30):
        return _cors_resp(jsonify({'error': 'Langsam! Max. 30 Nachrichten pro Minute.'})), 429

    data  = request.get_json(force=True, silent=True) or {}
    rname = (data.get('room') or '').strip().lower()
    fp    = (data.get('fp') or '').strip().upper()
    body  = (data.get('body') or '').strip()
    if not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    if (not body.startswith('-----BEGIN PGP MESSAGE-----')
            or len(body) > PGP_MAX_FILE):
        return _cors_resp(jsonify({'error': 'Nur armored PGP-Nachrichten (max. ~7 MB Datei).'})), 400

    now = time.time()
    with PGP_LOCK:
        rooms = _pgp_load()
        _pgp_prune(rooms)
        room = rooms.get(rname)
        if room is None or fp not in room['keys']:
            return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
        room['seq'] += 1
        room['keys'][fp]['seen'] = now
        room['ts'] = now
        entry = {
            'seq': room['seq'],
            # bewusst nur minutengenau — sekundengenaue Zeitstempel braucht
            # niemand, und weniger Metadaten = weniger Korrelierbarkeit
            'ts':  datetime.now(_BERLIN_TZ).strftime('%Y-%m-%d %H:%M'),
            'fp':  fp,
        }
        if len(body) > PGP_INLINE_MAX:
            # Datei-Blob: eigene Datei statt JSON (siehe Konstanten oben)
            os.makedirs(PGP_FILES_DIR, exist_ok=True)
            fid = secrets.token_hex(16)
            with open(os.path.join(PGP_FILES_DIR, fid + '.asc'), 'w') as f:
                f.write(body)
            entry['fid'] = fid
            entry['fsize'] = len(body)
        else:
            entry['body'] = body
        room['msgs'].append(entry)
        # Ringpuffer: Anzahl UND Byte-Summe deckeln — beim Rauswerfen die
        # Blob-Dateien mit loeschen, sonst sammeln sich Leichen an
        while len(room['msgs']) > PGP_MAX_MSGS or (
                len(room['msgs']) > 1 and
                sum(_pgp_msg_bytes(m) for m in room['msgs']) > PGP_ROOM_BYTES):
            _pgp_del_file(room['msgs'].pop(0))
        _pgp_save(rooms)
        return _cors_resp(jsonify({'ok': True, 'seq': room['seq']}))

# ── Live-Uebertragung grosser Dateien (siehe Konstanten oben) ──────
# xup: Sender laedt Chunk i/total hoch. Antwort {'wait': True} heisst:
# Fenster voll, spaeter nochmal (Flusskontrolle — so liegen nie mehr als
# PGP_XWINDOW Bytes je Raum auf Platte). Empfaenger-Liste wird beim
# ersten Chunk eingefroren (wie bei Nachrichten: wer spaeter kommt,
# bekommt nichts). Chunks sind nur Ciphertext.
@Downloader.route('/pgp/xup', methods=['POST', 'OPTIONS'])
def pgp_xup():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'pgpxup:{ip}', limit=900):
        return _cors_resp(jsonify({'error': 'Langsam! Zu viele Chunks pro Minute.'})), 429

    data  = request.get_json(force=True, silent=True) or {}
    body  = (data.get('body') or '').strip()
    args, err = _pgp_xup_args(data)
    if err:
        return _cors_resp(jsonify({'error': err})), 400
    if (not body.startswith('-----BEGIN PGP MESSAGE-----')
            or len(body) > PGP_XCHUNK_MAX):
        return _cors_resp(jsonify({'error': 'Nur armored PGP-Chunks (max. ~8 MB roh).'})), 400
    d, code = _pgp_xup_core(*args, body=body, is_bin=False, csz=4 * 1024 * 1024)
    return _cors_resp(jsonify(d)), code

def _pgp_xup_args(data):
    """Gemeinsame Feldpruefung fuer xup/xupb -> ((rname, fp, tid, idx, total, to), Fehler)."""
    rname = str(data.get('room') or '').strip().lower()
    fp    = str(data.get('fp') or '').strip().upper()
    tid   = str(data.get('tid') or '').strip().lower()
    try:
        idx, total = int(data.get('idx')), int(data.get('total'))
    except (TypeError, ValueError):
        return None, 'Kaputte Anfrage.'
    if (not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp)
            or not PGP_TID_RE.fullmatch(tid)
            or not 0 <= idx < total <= PGP_XTOTAL_MAX):
        return None, 'Kaputte Anfrage.'
    to = data.get('to')
    if to is not None:
        if (not isinstance(to, list) or not 0 < len(to) <= PGP_MAX_MEMBERS
                or not all(isinstance(t, str) and PGP_FP_RE.fullmatch(t) for t in to)):
            return None, 'Kaputte Empfaengerliste.'
    return (rname, fp, tid, idx, total, to), None

# xupb: wie xup, nur BINAER — Body = [4 Byte Laenge][Meta-JSON][PGP-Binaer-
# nachricht]. Meta (Raum-Hash, fp, Transfer-ID) bewusst im Body statt in
# URL/Headern: bleibt so in jedem Fall aus allen Logs raus.
@Downloader.route('/pgp/xupb', methods=['POST', 'OPTIONS'])
def pgp_xupb():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'pgpxup:{ip}', limit=900):
        return _cors_resp(jsonify({'error': 'Langsam! Zu viele Chunks pro Minute.'})), 429
    if (request.content_length or 0) > PGP_XCHUNK_MAX + 65536:
        return _cors_resp(jsonify({'error': 'Chunk zu gross.'})), 413

    raw = request.get_data(cache=False)
    n = int.from_bytes(raw[:4], 'big') if len(raw) >= 4 else 0
    if not 0 < n <= 65536 or len(raw) < 4 + n:
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    try:
        meta = json.loads(raw[4:4 + n].decode('utf-8'))
        if not isinstance(meta, dict):
            raise ValueError
        csz = int(meta.get('csz') or 0)
    except (ValueError, UnicodeDecodeError, TypeError):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    body = raw[4 + n:]
    del raw
    args, err = _pgp_xup_args(meta)
    if err:
        return _cors_resp(jsonify({'error': err})), 400
    # Grobe Plausibilitaet: binaere OpenPGP-Nachricht beginnt mit einem
    # Paket-Header (Bit 7 gesetzt) — Klartext/Muell faellt hier schon raus.
    if (not body or len(body) > PGP_XCHUNK_MAX or not body[0] & 0x80
            or not 65536 <= csz <= 10 * 1024 * 1024):
        return _cors_resp(jsonify({'error': 'Nur binaere PGP-Chunks (max. ~10 MB).'})), 400
    d, code = _pgp_xup_core(*args, body=body, is_bin=True, csz=csz)
    return _cors_resp(jsonify(d)), code

# xget: Empfaenger holt Chunk ab — in ZWEI Schritten, damit nichts mehr
# verloren geht (frueher: Loeschen-beim-Lesen -> ein Reload/Netzwackler
# mitten im Empfang hat Chunks unwiederbringlich vernichtet und den
# Transfer fuer immer bei n/m haengen lassen):
#   peek=True  -> Daten liefern, Chunk BLEIBT liegen (beliebig wiederholbar)
#   ack=True   -> quittieren OHNE Daten: erst JETZT, nach erfolgreichem
#                 Entschluesseln beim Empfaenger, darf der Chunk weg.
#   skip=True  -> wie ack (Altname: Clients, die den Transfer nicht
#                 entschluesseln koennen, geben die Chunks nur frei).
#   (nichts)   -> Altverhalten fuer alte Clients: Daten + quittieren.
# Sobald ALLE Empfaenger quittiert haben, fliegt die Chunk-Datei von der
# Platte — gespeichert wird also weiterhin nichts dauerhaft.
@Downloader.route('/pgp/xget', methods=['POST', 'OPTIONS'])
def pgp_xget():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    data  = request.get_json(force=True, silent=True) or {}
    rname = (data.get('room') or '').strip().lower()
    fp    = (data.get('fp') or '').strip().upper()
    tid   = (data.get('tid') or '').strip().lower()
    peek  = bool(data.get('peek'))
    ack   = bool(data.get('ack') or data.get('skip'))
    try:
        idx = int(data.get('idx'))
    except (TypeError, ValueError):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    if (not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp)
            or not PGP_TID_RE.fullmatch(tid) or idx < 0):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400

    now = time.time()
    with PGP_LOCK:
        rooms = _pgp_load()
        _pgp_prune(rooms)
        room = rooms.get(rname)
        if room is None or fp not in room['keys']:
            return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
        x = (room.get('xfers') or {}).get(tid)
        if x is None:
            return _cors_resp(jsonify({'error': 'Uebertragung vorbei (oder abgelaufen).'})), 404
        if fp not in (x.get('to') or []):
            return _cors_resp(jsonify({'error': 'Nicht fuer dich.'})), 403
        c = x['chunks'].get(str(idx))
        if c is None:
            return _cors_resp(jsonify({'error': 'Chunk (noch) nicht da.'})), 404
        if x.get('bin') and not ack:
            # Binaer-Chunks holt nur /pgp/xgetb ab (Seite ist veraltet)
            return _cors_resp(jsonify({'error': 'Neue Version — bitte Seite neu laden.'})), 409
        payload = None
        freed = False
        if not ack:                       # peek oder Alt-Client: Daten liefern
            try:
                with open(os.path.join(PGP_XFER_DIR, c['fid'] + '.asc'), 'r') as f:
                    payload = f.read()
            except OSError:
                del x['chunks'][str(idx)]
                _pgp_save(rooms)
                return _cors_resp(jsonify({'error': 'Chunk-Datei weg (aufgeraeumt).'})), 404
        if ack or not peek:               # quittieren (ack oder Alt-Client)
            if fp not in c['got']:
                c['got'].append(fp)
            if set(x['to']) <= set(c['got']):
                # alle haben ihn sicher -> sofort von der Platte
                try:
                    os.remove(os.path.join(PGP_XFER_DIR, c['fid'] + '.asc'))
                except OSError:
                    pass
                del x['chunks'][str(idx)]
                freed = True
        x['ts'] = now
        if len(x['updone']) >= x['total'] and not x['chunks']:
            del room['xfers'][tid]      # komplett zugestellt -> Transfer weg
        _pgp_save(rooms)
    if freed:
        _pgp_xbump()                    # Platz im Fenster -> wartende Uploads wecken
    return _cors_resp(jsonify({'ok': True, 'data': payload}))

# xgetb: Chunk-Daten BINAER abholen (peek: der Chunk bleibt liegen, bis der
# Empfaenger ihn nach erfolgreichem Entschluesseln per /pgp/xget ack=True
# quittiert — gleiche Zwei-Schritt-Logik wie oben).
@Downloader.route('/pgp/xgetb', methods=['POST', 'OPTIONS'])
def pgp_xgetb():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    data  = request.get_json(force=True, silent=True) or {}
    rname = str(data.get('room') or '').strip().lower()
    fp    = str(data.get('fp') or '').strip().upper()
    tid   = str(data.get('tid') or '').strip().lower()
    try:
        idx = int(data.get('idx'))
    except (TypeError, ValueError):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    if (not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp)
            or not PGP_TID_RE.fullmatch(tid) or idx < 0):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400

    with PGP_LOCK:
        rooms = _pgp_load()
        room = rooms.get(rname)
        if room is None or fp not in room['keys']:
            return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
        x = (room.get('xfers') or {}).get(tid)
        if x is None:
            return _cors_resp(jsonify({'error': 'Uebertragung vorbei (oder abgelaufen).'})), 404
        if fp not in (x.get('to') or []):
            return _cors_resp(jsonify({'error': 'Nicht fuer dich.'})), 403
        c = (x.get('chunks') or {}).get(str(idx))
        if c is None:
            return _cors_resp(jsonify({'error': 'Chunk (noch) nicht da.'})), 404
        path = os.path.join(PGP_XFER_DIR, c['fid'] + '.asc')
        # Lebenszeichen nur gelegentlich schreiben — die Daten selbst lesen
        # wir AUSSERHALB des Locks (8 MB sollen nicht alle anderen blockieren)
        if time.time() - (x.get('ts') or 0) > 20:
            x['ts'] = time.time()
            _pgp_save(rooms)
    try:
        with open(path, 'rb') as f:
            payload = f.read()
    except OSError:
        return _cors_resp(jsonify({'error': 'Chunk-Datei weg (aufgeraeumt).'})), 404
    return _cors_resp(Response(payload, mimetype='application/octet-stream'))

# xwait: Long-Poll fuer Empfaenger waehrend einer Live-Uebertragung (und
# fuer den P2P-Verbindungsaufbau). Antwortet SOFORT, wenn sich im Raum seit
# 'after' etwas getan hat oder Signale warten, sonst sobald es soweit ist
# (max. PGP_XWAIT_MAX s). Ersetzt den 3-s-Poll-Takt als Bremse.
@Downloader.route('/pgp/xwait', methods=['POST', 'OPTIONS'])
def pgp_xwait():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    data  = request.get_json(force=True, silent=True) or {}
    rname = str(data.get('room') or '').strip().lower()
    fp    = str(data.get('fp') or '').strip().upper()
    try:
        after = int(data.get('after') or 0)
    except (TypeError, ValueError):
        after = 0
    if not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400

    deadline = time.time() + PGP_XWAIT_MAX
    while True:
        with PGP_LOCK:
            rooms = _pgp_load()
            room = rooms.get(rname)
            if room is None:
                return _cors_resp(jsonify({'error': 'Raum existiert nicht (mehr).'})), 404
            if fp not in room['keys']:
                return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
            xl = _pgp_xlist(room, fp)
        with PGP_XCOND:
            gen = _PGP_XGEN
            ver = PGP_XVER.get(rname, 0)
        sigs = _pgp_sigs_take(rname, fp)
        if ver > after or sigs or time.time() >= deadline:
            return _cors_resp(jsonify({'xver': gen, 'xfers': xl, 'sigs': sigs}))
        _pgp_xsleep(gen, deadline)

# sig: P2P-Verbindungsaufbau. Client A will Client B eine grosse Datei
# DIREKT (WebRTC) schicken und legt dafuer ein Angebot ab, B antwortet.
# Inhalt (SDP mit DTLS-Fingerprint + ICE-Kandidaten) ist PGP-verschluesselt
# an B und von A signiert — der Server kann weder mitlesen noch fremde
# Angebote unterschieben (B prueft die Signatur). Nur RAM, 60 s TTL.
@Downloader.route('/pgp/sig', methods=['POST', 'OPTIONS'])
def pgp_sig():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '?').split(',')[0].strip()
    if not _chat_rate_ok(f'pgpsig:{ip}', limit=120):
        return _cors_resp(jsonify({'error': 'Langsam! Zu viele Verbindungsversuche.'})), 429

    data  = request.get_json(force=True, silent=True) or {}
    rname = str(data.get('room') or '').strip().lower()
    fp    = str(data.get('fp') or '').strip().upper()
    to    = str(data.get('to') or '').strip().upper()
    body  = str(data.get('body') or '').strip()
    if (not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp)
            or not PGP_FP_RE.fullmatch(to) or fp == to):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400
    if not body.startswith('-----BEGIN PGP MESSAGE-----') or len(body) > PGP_SIG_MAX:
        return _cors_resp(jsonify({'error': 'Nur armored PGP-Signale.'})), 400

    with PGP_LOCK:
        rooms = _pgp_load()
        room = rooms.get(rname)
        if room is None or fp not in room['keys']:
            return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
        if to not in room['keys']:
            return _cors_resp(jsonify({'error': 'Empfaenger ist nicht (mehr) im Raum.'})), 404
    now = time.time()
    with PGP_XCOND:
        # Abgelaufenes ueberall wegraeumen (Raeume, in denen keiner mehr pollt)
        for rn in list(PGP_SIGS):
            PGP_SIGS[rn] = [s for s in PGP_SIGS[rn] if now - s['ts'] < PGP_SIG_TTL]
            if not PGP_SIGS[rn]:
                del PGP_SIGS[rn]
        lst = PGP_SIGS.setdefault(rname, [])
        if len(lst) >= 64:
            return _cors_resp(jsonify({'error': 'Zu viele offene Verbindungsversuche.'})), 429
        lst.append({'from': fp, 'to': to, 'body': body, 'ts': now})
    _pgp_xbump(rname)
    return _cors_resp(jsonify({'ok': True}))

# xdel: Live-Transfer abbrechen. Der SENDER loescht damit seinen ganzen
# Transfer (z.B. nach Sende-Fehler), ein EMPFAENGER traegt nur sich selbst
# aus — noetig nach einem Reload mitten im Empfang: die schon quittierten
# Chunks existieren nicht mehr, der Rest wuerde sonst ewig warten und das
# Uebertragungsfenster des Raums blockieren. Tombstone in beiden Faellen,
# damit ein noch sendender Client einen klaren Fehler bekommt.
@Downloader.route('/pgp/xdel', methods=['POST', 'OPTIONS'])
def pgp_xdel():
    if request.method == 'OPTIONS':
        resp = jsonify({'ok': True})
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        return _cors_resp(resp)

    data  = request.get_json(force=True, silent=True) or {}
    rname = (data.get('room') or '').strip().lower()
    fp    = (data.get('fp') or '').strip().upper()
    tid   = (data.get('tid') or '').strip().lower()
    if (not PGP_ROOM_RE.fullmatch(rname) or not PGP_FP_RE.fullmatch(fp)
            or not PGP_TID_RE.fullmatch(tid)):
        return _cors_resp(jsonify({'error': 'Kaputte Anfrage.'})), 400

    now = time.time()
    with PGP_LOCK:
        rooms = _pgp_load()
        _pgp_prune(rooms)
        room = rooms.get(rname)
        if room is None or fp not in room['keys']:
            return _cors_resp(jsonify({'error': 'Du bist (nicht mehr) im Raum — bitte neu beitreten.'})), 403
        x = (room.get('xfers') or {}).get(tid)
        if x is None:
            return _cors_resp(jsonify({'ok': True}))    # schon weg -> fertig
        if fp == x.get('fp'):
            # Sender: kompletter Abbruch
            _pgp_xfer_del(x)
            del room['xfers'][tid]
            room.setdefault('xdead', {})[tid] = now
        elif fp in (x.get('to') or []):
            # Empfaenger: nur selbst austragen; Chunks, auf die dann
            # niemand mehr wartet, sofort freigeben
            x['to'] = [t for t in x['to'] if t != fp]
            for i in list(x.get('chunks') or {}):
                c = x['chunks'][i]
                c['got'] = [g for g in (c.get('got') or []) if g != fp]
                if set(x['to']) <= set(c['got']):
                    try:
                        os.remove(os.path.join(PGP_XFER_DIR, c['fid'] + '.asc'))
                    except OSError:
                        pass
                    del x['chunks'][i]
            if not x['to']:
                del room['xfers'][tid]
                room.setdefault('xdead', {})[tid] = now
            elif len(x['updone']) >= x['total'] and not x['chunks']:
                del room['xfers'][tid]
        else:
            return _cors_resp(jsonify({'error': 'Nicht dein Transfer.'})), 403
        _pgp_save(rooms)
    _pgp_xbump(rname)       # Fenster frei + Empfaenger merken den Abbruch sofort
    return _cors_resp(jsonify({'ok': True}))

# Blob-Abholung. GET mit zufaelliger 128-bit-ID: nicht erratbar, sagt nichts
# ueber Raum/Absender aus, und /api/pgp/ steht eh nicht im Access-Log.
# Inhalt ist ohnehin nur Ciphertext — ohne passenden Private Key wertlos.
@Downloader.route('/pgp/file/<fid>')
def pgp_file(fid: str):
    if not re.fullmatch(r'[0-9a-f]{32}', fid):
        return _cors_resp(jsonify({'error': 'Kaputte Datei-ID.'})), 400
    path = os.path.join(PGP_FILES_DIR, fid + '.asc')
    if not os.path.isfile(path):
        return _cors_resp(jsonify({'error': 'Blob weg (abgelaufen oder aufgeraeumt).'})), 404
    with open(path, 'r') as f:
        data = f.read()
    return _cors_resp(Response(data, mimetype='text/plain'))


@Downloader.errorhandler(Exception)
def handle_error(e):
    # HTTPException (z.B. 404 fuer unbekannte Routen, ausgeloest von den
    # ueblichen .env/.git-Scanner-Bots) hat schon den richtigen Code + eine
    # harmlose Nachricht - die soll auch als solche rausgehen, nicht als 500.
    # Fuer echte, unerwartete Exceptions: Client bekommt nur eine generische
    # Meldung, kein str(e) (koennte interne Pfade/Details leaken); Details
    # landen im Server-Log.
    if isinstance(e, HTTPException):
        return jsonify({'error': e.description}), e.code
    Downloader.logger.exception('Unhandled error')
    return jsonify({'error': 'Internal Server Error'}), 500


# ── Selbstheilung: der Dienst prueft seinen EIGENEN Puls ──────────
# Warum ueberhaupt? `restart: unless-stopped` in Docker greift nur, wenn der
# Prozess STIRBT. Der haeufigere Ausfall ist aber der stille: der Prozess
# lebt, der Port ist gebunden (docker-proxy nimmt sogar noch Verbindungen
# an), nur der Werkzeug-Server nimmt nichts mehr an — im Browser sieht das
# aus wie "The connection has timed out", und Docker meint, alles sei gut.
#
# Deshalb klopft ein Thread hier regelmaessig von innen an den eigenen
# Listener. Antwortet der dreimal hintereinander nicht, ist der Dienst fuer
# alle draussen ohnehin kaputt: Diagnose ins Log und os._exit(1) — Docker
# startet den Container daraufhin in Sekunden neu.
#
# Abschaltbar per SELFHEAL=0 (z.B. zum Debuggen eines Haengers).
#
# Die Puls-Anfragen selbst (Selbstheilung alle 30s + Docker-Healthcheck alle
# 30s) fliegen aus dem Zugriffslog: sonst besteht `docker logs glappa` bald
# nur noch aus "GET /healthz 200" und die interessanten Zeilen ersaufen.
import logging as _logging


class _NoHealthzFilter(_logging.Filter):
    def filter(self, record):
        try:
            return '/healthz' not in record.getMessage()
        except Exception:
            return True


_logging.getLogger('werkzeug').addFilter(_NoHealthzFilter())

SELFHEAL          = os.environ.get('SELFHEAL', '1').lower() not in ('0', 'false', 'no')
SELFHEAL_INTERVAL = int(os.environ.get('SELFHEAL_INTERVAL', '30'))
SELFHEAL_TIMEOUT  = int(os.environ.get('SELFHEAL_TIMEOUT', '10'))
SELFHEAL_STRIKES  = int(os.environ.get('SELFHEAL_STRIKES', '3'))
# Warnschwelle / harte Grenze fuer die Threadzahl. Normalbetrieb sind ein
# paar Dutzend; wer hier ankommt, hat ein Leck und faellt bald sowieso aus.
SELFHEAL_THREADS_WARN = int(os.environ.get('SELFHEAL_THREADS_WARN', '250'))
SELFHEAL_THREADS_MAX  = int(os.environ.get('SELFHEAL_THREADS_MAX', '600'))


def _selfheal_probe(port: int, use_ssl: bool) -> bool:
    """Ein echter HTTP-Request an den eigenen Listener (nicht bloss ein
    Blick auf interne Variablen — genau der Netzwerkweg soll geprueft
    werden, den auch ein Browser nimmt)."""
    import http.client
    if use_ssl:
        conn = http.client.HTTPSConnection(
            '127.0.0.1', port, timeout=SELFHEAL_TIMEOUT,
            context=ssl._create_unverified_context())   # Cert lautet auf home.glappa.de
    else:
        conn = http.client.HTTPConnection('127.0.0.1', port, timeout=SELFHEAL_TIMEOUT)
    try:
        conn.request('GET', '/healthz')
        resp = conn.getresponse()
        resp.read()
        return resp.status == 200
    finally:
        try: conn.close()
        except Exception: pass


def _selfheal_loop(port: int, use_ssl: bool) -> None:
    fails = 0
    warned = False
    time.sleep(60)   # Anlaufzeit: waehrend des Starts noch nichts bewerten
    while True:
        try:
            alive = _selfheal_probe(port, use_ssl)
            why = 'HTTP != 200'
        except Exception as e:
            alive, why = False, f'{type(e).__name__}: {e}'

        if alive:
            if fails:
                print(f'[selfheal] wieder erreichbar nach {fails} Fehlversuch(en).', flush=True)
            fails = 0
        else:
            fails += 1
            print(f'[selfheal] Puls fehlt ({fails}/{SELFHEAL_STRIKES}): {why}', flush=True)
            if fails >= SELFHEAL_STRIKES:
                print(f'[selfheal] Server antwortet sich selbst nicht mehr — '
                      f'Threads={threading.active_count()}, Jobs={len(JOBS)}, '
                      f'Uptime={round(time.time() - START_TIME)}s. Beende Prozess, '
                      f'damit Docker neu startet.', flush=True)
                sys.stdout.flush(); sys.stderr.flush()
                os._exit(1)

        n = threading.active_count()
        if n >= SELFHEAL_THREADS_MAX:
            print(f'[selfheal] {n} Threads (Limit {SELFHEAL_THREADS_MAX}) — '
                  f'Neustart bevor der Server keine Verbindungen mehr annimmt.', flush=True)
            sys.stdout.flush(); sys.stderr.flush()
            os._exit(1)
        if n >= SELFHEAL_THREADS_WARN and not warned:
            print(f'[selfheal] WARNUNG: {n} Threads offen (normal sind ein paar Dutzend).',
                  flush=True)
            warned = True
        elif n < SELFHEAL_THREADS_WARN:
            warned = False

        time.sleep(SELFHEAL_INTERVAL)


if __name__ == '__main__':
    # Lokal-Dev: Firefox-Cookies als Default, damit Bot-Check kein Showstopper ist.
    # Im Container/Production wird das ueber env vars / gunicorn gesteuert.
    if not os.environ.get('YT_COOKIE_FILE') and not os.environ.get('YT_COOKIE_BROWSER'):
        os.environ['YT_COOKIE_BROWSER'] = 'firefox'

    # Production UND Lokal/Dev jetzt einheitlich :8080 (Dev = Plain HTTP, Prod = HTTPS).
    port = int(os.environ.get('DOWNLOADER_PORT', '0')) or 8080
    host = os.environ.get('DOWNLOADER_HOST', '0.0.0.0')

    if SELFHEAL:
        threading.Thread(target=_selfheal_loop, args=(port, context is not None),
                         daemon=True, name='selfheal').start()

    if context is not None:
        Downloader.run(host=host, port=port, ssl_context=context,
                       threaded=True, debug=False)
    else:
        print(f'[YT.DL] Dev mode (no SSL). Listening on http://{host}:{port}/')
        Downloader.run(host=host, port=port,
                       threaded=True, debug=False)
