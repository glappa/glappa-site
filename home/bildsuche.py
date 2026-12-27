"""Rueckwaerts-Bildersuche fuer search.glappa.de ("mit Bild suchen").

SearXNG kann nur mit Text suchen. Dieses Modul nimmt ein Bild (oder einen
Bildlink) vom Browser an, fragt die Bildersuche von Yandex und gibt die
Treffer als schlankes JSON zurueck. Die Oberflaeche dazu ist
_docker/searxng-static/glappa-bild.js, der Weg hierher ist
search.glappa.de/api/bildsuche/ (siehe apache/search.glappa.de.conf).

Warum Yandex: Stand 2026-12-27 der einzige Dienst, der Uploads ohne Browser
beantwortet und dabei echte Treffer liefert.
  * Bing nimmt den Upload an, liefert aber Platzhalter: zur Mona Lisa kamen
    immer dieselben Dahlien-Bilder. Nicht wieder einbauen, ohne die Treffer
    anzusehen - an HTTP-Code und Aufbau sieht man es nicht.
  * TinEye antwortet mit 403, Google Lens braucht einen echten Browser.
Fuer Google Lens gibt es in der Oberflaeche einen Knopf, der es im Browser
des Besuchers oeffnet.

Das Bild wird nirgends gespeichert, es geht nur durch den Arbeitsspeicher.
"""
from __future__ import annotations

import html
import json
import re
import threading
import time
from urllib.parse import urlsplit

import requests
from flask import Blueprint, Response, jsonify, request

bildsuche = Blueprint('bildsuche', __name__, url_prefix='/bildsuche')

SUCHE = 'https://yandex.com/images/search'
BILDER = 'https://avatars.mds.yandex.net'
KOPF = {'User-Agent': 'glappa-search/1.0', 'Accept-Language': 'de,en;q=0.7'}
UPLOAD_FRAGE = '{"blocks":[{"block":"b-page_type_search-by-image__link"}]}'

MAX_BILD = 3 * 1024 * 1024        # der Browser schickt ~100-300 KB
MAX_SEITE = 6 * 1024 * 1024       # Ergebnisseite, ueblich ~0,5 MB
MAX_VORSCHAU = 2 * 1024 * 1024
MAX_LINK = 2000
MAX_SEITEN, MAX_AEHNLICH, MAX_GROESSEN = 120, 60, 12

SUCHEN_JE_MINUTE = 12             # je Besucher
_GLEICHZEITIG = threading.BoundedSemaphore(4)
_ZUGRIFFE: dict = {}
_ZUGRIFFE_LOCK = threading.Lock()
# Vorschaubilder kommen zu Dutzenden: Verbindungen offen halten, sonst kostet
# jedes einzelne einen eigenen TLS-Aufbau.
_VORSCHAU_SITZUNG = requests.Session()
_VORSCHAU_SITZUNG.headers.update(KOPF)
_VORSCHAU_SITZUNG.mount('https://', requests.adapters.HTTPAdapter(pool_maxsize=12))

_ZUSTAND_RE = re.compile(r'data-state="([^"]*)"')
_KYRILLISCH_RE = re.compile(r'[\u0400-\u04ff]')
_VORSCHAU_RE = re.compile(r'[0-9A-Za-z_-]{10,160}')
_CBIR_RE = re.compile(r'\d{1,12}/[0-9A-Za-z_-]{8,80}')
_ANHANG_RE = re.compile(r'[?&]utm_medium=organic&utm_source=yandexsmartcamera(?=&|#|$)')


class BildsucheFehler(Exception):
    def __init__(self, text: str, code: int = 502):
        super().__init__(text)
        self.code = code


# ── Helfer ────────────────────────────────────────────────────────
def _besucher() -> str:
    """Apache haengt die echte Adresse HINTEN an X-Forwarded-For an, alles
    davor kann der Client selbst geschrieben haben."""
    xff = request.headers.get('X-Forwarded-For', '')
    return xff.split(',')[-1].strip() or (request.remote_addr or '')


def _darf_suchen(ip: str) -> bool:
    jetzt = time.time()
    with _ZUGRIFFE_LOCK:
        if len(_ZUGRIFFE) > 1000:
            for k in [k for k, v in _ZUGRIFFE.items() if jetzt - v[-1] > 60]:
                del _ZUGRIFFE[k]
        letzte = [t for t in _ZUGRIFFE.get(ip, []) if jetzt - t < 60]
        if len(letzte) >= SUCHEN_JE_MINUTE:
            return False
        _ZUGRIFFE[ip] = letzte + [jetzt]
        return True


def _bildtyp(daten: bytes):
    """Typ an den ersten Bytes erkennen. Bewusst ohne Dekodieren: so kann
    kein praepariertes Bild den Server beschaeftigen."""
    if daten[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if daten[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    if daten[:4] == b'RIFF' and daten[8:12] == b'WEBP':
        return 'image/webp'
    return None


def _lesen(antwort, grenze: int) -> bytes:
    teile, summe = [], 0
    for teil in antwort.iter_content(65536):
        summe += len(teil)
        if summe > grenze:
            raise BildsucheFehler('Die Antwort der Bildersuche war zu gross.')
        teile.append(teil)
    return b''.join(teile)


def _link(u):
    """Nur echte Webadressen durchlassen (kein javascript: usw.)."""
    if not isinstance(u, str):
        return None
    if u.startswith('//'):
        u = 'https:' + u
    try:
        teile = urlsplit(u)
    except ValueError:
        return None
    if teile.scheme not in ('http', 'https') or not teile.hostname:
        return None
    return _ANHANG_RE.sub('', u)


def _vorschau_id(u):
    m = re.search(r'[?&]id=([0-9A-Za-z_-]+)', u or '')
    return m[1] if m and _VORSCHAU_RE.fullmatch(m[1]) else None


def _text(t, laenge: int = 200) -> str:
    return re.sub(r'\s+', ' ', t if isinstance(t, str) else '').strip()[:laenge]


def _zahl(n) -> int:
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0


# ── Yandex ────────────────────────────────────────────────────────
def _hochladen(sitzung, bild: bytes, typ: str) -> dict:
    """Bild hochladen -> Parameter fuer die Ergebnisseite."""
    r = sitzung.post(SUCHE,
                     params={'rpt': 'imageview', 'format': 'json', 'request': UPLOAD_FRAGE},
                     files={'upfile': ('bild.' + typ.split('/')[1], bild, typ)}, timeout=15)
    try:
        p = r.json()['blocks'][0]['params']
        return {'cbir_id': p['cbirId'], 'url': p['originalImageUrl']}
    except (ValueError, KeyError, IndexError, TypeError):
        raise BildsucheFehler('Die Bildersuche hat das Bild nicht angenommen.') from None


def _ergebnisseite(sitzung, parameter: dict) -> dict:
    """cbir_page=similar enthaelt alles auf einmal: Seiten mit dem Bild,
    aehnliche Bilder MIT Herkunftsseite, andere Groessen und Suchbegriffe."""
    with sitzung.get(SUCHE, params={'rpt': 'imageview', 'cbir_page': 'similar', **parameter},
                     timeout=20, stream=True) as r:
        if 'showcaptcha' in r.url or r.status_code in (403, 429):
            raise BildsucheFehler('Die Bildersuche laesst den Server gerade nicht durch.', 503)
        if r.status_code != 200:
            raise BildsucheFehler(f'Die Bildersuche antwortet mit Fehler {r.status_code}.')
        seite = _lesen(r, MAX_SEITE).decode('utf-8', 'replace')
    for roh in _ZUSTAND_RE.findall(seite):
        try:
            zustand = json.loads(html.unescape(roh)).get('initialState')
        except (ValueError, AttributeError):
            continue
        if isinstance(zustand, dict) and 'cbirPreview' in zustand:
            return zustand
    raise BildsucheFehler('Die Antwort der Bildersuche war nicht lesbar.')


def _mischen(seiten: list) -> list:
    """Yandex stellt russische Seiten und dutzende Pinterest-Laenderseiten
    nach vorn. Hier: kyrillische Titel nach hinten, und je Anbieter immer nur
    zwei Treffer am Stueck. Innerhalb bleibt die Reihenfolge von Yandex."""
    gesehen: dict = {}
    sortiert = []
    for i, s in enumerate(seiten):
        teile = s['domain'].split('.')
        # ru.pinterest.com, pinterest.com.au -> pinterest
        rest = [t for t in teile[:-1] if t not in ('co', 'com', 'org', 'net')]
        name = rest[-1] if rest else s['domain']
        n = gesehen[name] = gesehen.get(name, -1) + 1
        fremd = bool(_KYRILLISCH_RE.search(s['titel'])) or teile[-1] in ('ru', 'su', 'рф')
        sortiert.append(((fremd, n // 2, i), s))
    return [s for _, s in sorted(sortiert, key=lambda x: x[0])]


def auswerten(z: dict) -> dict:
    """Seitenzustand von Yandex -> das, was die Oberflaeche braucht."""
    def unter(d, *pfad):
        for p in pfad:
            d = d.get(p) if isinstance(d, dict) else None
        return d

    seiten, schon = [], set()
    for s in unter(z, 'cbirSites', 'sites') or []:
        url = _link(s.get('url'))
        if not url or url in schon:
            continue
        schon.add(url)
        orig = s.get('originalImage') or {}
        domain = re.sub(r'^www\.', '', _text(s.get('domain'), 100) or urlsplit(url).hostname)
        seiten.append({'url': url, 'domain': domain, 'titel': _text(s.get('title')) or domain,
                       'text': _text(s.get('description'), 240),
                       'vorschau': _vorschau_id(unter(s, 'thumb', 'url')),
                       'bild': _link(orig.get('url')),
                       'b': _zahl(orig.get('width')), 'h': _zahl(orig.get('height'))})

    aehnlich = []
    for e in (unter(z, 'serpList', 'items', 'entities') or {}).values():
        vid = _vorschau_id(e.get('image'))
        bild = _link(e.get('origUrl'))
        url = _link(unter(e, 'snippet', 'url')) or bild
        if not vid or not url:
            continue
        aehnlich.append({'url': url, 'bild': bild, 'vorschau': vid,
                         'titel': _text(unter(e, 'snippet', 'title') or e.get('alt')),
                         'domain': re.sub(r'^www\.', '', _text(unter(e, 'snippet', 'domain'), 100)
                                          or urlsplit(url).hostname),
                         'b': _zahl(e.get('origWidth')) or _zahl(e.get('width')),
                         'h': _zahl(e.get('origHeight')) or _zahl(e.get('height'))})

    groessen, masse = [], set()
    gruppen = unter(z, 'cbirOtherSizes', 'items')
    for g in (gruppen.values() if isinstance(gruppen, dict) else []):
        for x in g if isinstance(g, list) else []:
            m = re.match(r'(\d+)\s*[x\u00d7]\s*(\d+)', _text(x.get('text')))
            url = _link(x.get('url'))
            if m and url and m[0] not in masse:
                masse.add(m[0])
                groessen.append({'b': int(m[1]), 'h': int(m[2]), 'url': url})
    groessen.sort(key=lambda g: -g['b'] * g['h'])

    begriffe = [_text(t.get('text'), 80) for t in unter(z, 'cbirTags', 'tags') or []]
    cbir = unter(z, 'cbirPreview', 'cbirId')
    return {'seiten': _mischen(seiten)[:MAX_SEITEN], 'aehnlich': aehnlich[:MAX_AEHNLICH],
            'groessen': groessen[:MAX_GROESSEN],
            'begriffe': [b for b in begriffe if b and not _KYRILLISCH_RE.search(b)],
            'cbir': cbir if isinstance(cbir, str) and _CBIR_RE.fullmatch(cbir) else None}


# ── Routen ────────────────────────────────────────────────────────
def _antwort(daten: dict, code: int = 200):
    r = jsonify(daten)
    r.headers['Cache-Control'] = 'no-store'
    return r, code


@bildsuche.route('/suche', methods=['POST'])
def suche():
    """Koerper: das Bild selbst (image/jpeg|png|webp) oder JSON {"url": …}."""
    if (request.content_length or 0) > MAX_BILD:
        return _antwort({'error': 'Das Bild ist zu gross.'}, 413)

    bild = typ = link = None
    if request.is_json:
        link = (request.get_json(silent=True) or {})
        link = _link(link.get('url')) if isinstance(link, dict) else None
        if not link or len(link) > MAX_LINK:
            return _antwort({'error': 'Das ist kein gueltiger Bildlink.'}, 400)
    elif request.mimetype.startswith('image/'):
        bild = request.stream.read(MAX_BILD + 1)
        if len(bild) > MAX_BILD:
            return _antwort({'error': 'Das Bild ist zu gross.'}, 413)
        typ = _bildtyp(bild)
        if not typ:
            return _antwort({'error': 'Das ist kein Bild (JPG, PNG oder WebP).'}, 400)
    else:
        return _antwort({'error': 'Kein Bild erhalten.'}, 400)

    if not _darf_suchen(_besucher()):
        return _antwort({'error': 'Zu viele Bildersuchen. Bitte eine Minute warten.'}, 429)
    if not _GLEICHZEITIG.acquire(timeout=8):
        return _antwort({'error': 'Gerade suchen zu viele gleichzeitig. Bitte nochmal.'}, 503)
    try:
        with requests.Session() as sitzung:
            sitzung.headers.update(KOPF)
            parameter = {'url': link} if link else _hochladen(sitzung, bild, typ)
            return _antwort(auswerten(_ergebnisseite(sitzung, parameter)))
    except BildsucheFehler as e:
        return _antwort({'error': str(e)}, e.code)
    except requests.RequestException:
        return _antwort({'error': 'Die Bildersuche ist gerade nicht erreichbar.'}, 502)
    finally:
        _GLEICHZEITIG.release()


@bildsuche.route('/vorschau')
def vorschau():
    """Vorschaubilder ueber den eigenen Server, damit der Browser des
    Besuchers nie selbst bei Yandex anfragt (wie image_proxy in SearXNG).
    Nimmt nur Kennungen an, keine Adressen: kein offener Proxy.
    gross=1 gibt das gesuchte Bild in voller Groesse (fuer "Text lesen",
    wenn nur ein Bildlink da ist: fremde Bilder darf das JS nicht lesen)."""
    vid, cbir = request.args.get('id', ''), request.args.get('cbir', '')
    if _VORSCHAU_RE.fullmatch(vid):
        ziel = f'{BILDER}/i?id={vid}&n=13'
    elif _CBIR_RE.fullmatch(cbir):
        gross = request.args.get('gross') == '1'
        ziel = f'{BILDER}/get-images-cbir/{cbir}/' + ('orig' if gross else 'preview')
    else:
        return _antwort({'error': 'Unbekanntes Bild.'}, 400)
    try:
        with _VORSCHAU_SITZUNG.get(ziel, timeout=10, stream=True, allow_redirects=False) as r:
            typ = r.headers.get('Content-Type', '').split(';')[0].strip().lower()
            if r.status_code != 200 or typ not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif'):
                return _antwort({'error': 'Bild nicht verfuegbar.'}, 404)
            daten = _lesen(r, MAX_SEITE if cbir else MAX_VORSCHAU)
    except (requests.RequestException, BildsucheFehler):
        return _antwort({'error': 'Bild nicht verfuegbar.'}, 502)
    antwort = Response(daten, mimetype=typ)
    antwort.headers['Cache-Control'] = 'private, max-age=86400'
    antwort.headers['X-Content-Type-Options'] = 'nosniff'
    return antwort
