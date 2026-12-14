"""zugang.py - wer darf an die Server-VM? Gemeinsam fuer shellgate und displaygate.

Es gibt EIN Passwort (SHELL_PASSWORD_HASH, sein SHA-256 in _docker/.env). Wer es einmal eingegeben hat, bekommt
einen Ausweis in einem Cookie: Ablaufzeit und Zufall, unterschrieben. Damit muss der Browser das Passwort nie
aufheben, und keine Seite kann den Ausweis lesen (HttpOnly). Er gilt 90 Tage und wird bei jedem Besuch
verlaengert. Ein neues Passwort macht alle Ausweise ungueltig.

Sicherer geht es mit einem Passkey, etwa Windows Hello, dem Handy oder einem Passwort-Manager (displaygate/server.py). Gibt es einen, oeffnet das Passwort
nichts mehr, alle Ausweise von vorher sind ungueltig, und ein neuer gilt nur bis zum Schliessen des Browsers,
hoechstens 12 Stunden. Verloren? Auf dem Server: docker exec glappa-displaygate rm /daten/schluessel.json

Der Schluessel fuer die Unterschrift kommt aus dem Passwort-Hash und dem Salz in DATEN (ein Volume, das beide Dienste
sehen, schreiben darf nur displaygate). PBKDF2, damit man aus einem gestohlenen Ausweis nicht schnell Passwoerter
durchprobieren kann."""
import hashlib, hmac, http.cookies, json, os, pathlib, secrets, time, urllib.parse

HASH = (os.environ.get('SHELL_PASSWORD_HASH') or '').strip().lower()
NAME, DAUER, KURZ = 'glappa_vm', 90 * 86400, 12 * 3600
DATEN = pathlib.Path(os.environ.get('SHELL_DATEN', '/daten'))

if not HASH:
    raise SystemExit('SHELL_PASSWORD_HASH fehlt (env) — Server startet bewusst nicht ohne Passwort.')
GRUND = hashlib.pbkdf2_hmac('sha256', HASH.encode(), b'glappa-server-vm', 600_000)


def passwort(eingabe: str) -> bool:
    return hmac.compare_digest(hashlib.sha256(eingabe.encode('utf-8', 'replace')).hexdigest(), HASH)


def passkeys() -> list:
    """Die angelegten Passkeys: [{id, schluessel, zaehler, name, seit}]"""
    try:
        return json.loads((DATEN / 'schluessel.json').read_text())
    except (OSError, ValueError):
        return []


def unterschrift(text: str) -> str:
    try:
        salz = (DATEN / 'salz').read_bytes()
    except OSError:
        salz = b''
    return hmac.new(hmac.digest(GRUND, salz, 'sha256'), text.encode(), hashlib.sha256).hexdigest()


def cookie(weg=False) -> str:
    """Inhalt fuer Set-Cookie. Strict: fremde Seiten koennen ihn nicht mitschicken lassen."""
    kurz = bool(passkeys())
    text = f'{int(time.time()) + (KURZ if kurz else DAUER)}.{secrets.token_urlsafe(12)}'
    haelt = 'Max-Age=0; ' if weg else '' if kurz else f'Max-Age={DAUER}; '    # ohne Max-Age ist er weg, wenn der Browser zugeht
    return f'{NAME}={"" if weg else text + "." + unterschrift(text)}; {haelt}Path=/api/shell; HttpOnly; Secure; SameSite=Strict'


def eigene_seite(headers) -> bool:
    """Kommt die Anfrage von unserer eigenen Seite? SameSite allein reicht nicht, andere Unterseiten derselben Domain
    gelten dem Browser als dieselbe. Origin schickt er bei WebSocket und POST immer mit, bei GET nur Sec-Fetch-Site."""
    herkunft = headers.get('origin')
    if herkunft is None:
        return headers.get('sec-fetch-site') == 'same-origin'
    return urllib.parse.urlsplit(herkunft).netloc.lower() == (headers.get('host') or '').lower() != ''


def darf(headers) -> bool:
    """headers: alles mit get(), Namen klein geschrieben (websockets nimmt sie, wie sie kommen)"""
    if not eigene_seite(headers):
        return False
    kekse = http.cookies.SimpleCookie()
    try:
        kekse.load(headers.get('cookie') or '')
    except http.cookies.CookieError:
        return False
    text, _, zeichen = (kekse[NAME].value if NAME in kekse else '').rpartition('.')
    ende = text.split('.')[0]
    return ende.isdigit() and int(ende) > time.time() and hmac.compare_digest(unterschrift(text), zeichen)
