"""
displaygate — Anmeldung zur Server-VM und alles, was zwischen ihr und der Webseite (term/server.js) hin und her geht:
Bild, Ton, Fenster und Dateien. Ein- und ausschalten macht die Schwester shellgate.

  Browser <--WebSocket, HTTP--> displaygate --TCP im internen Docker-Netz--> Gast-Container (shellvm/)

Ein eigener Dienst, weil shellgate den docker.sock braucht, also praktisch Root auf dem Host ist. Dieser hier braucht
nichts davon und laeuft ohne root. Alle Ports im Gast sind nur im internen Netz zu erreichen. Umgekehrt lauscht displaygate
nur auf der Seite zum Apache (tuer()), nicht im internen Netz: der Gast kommt nicht an ihn heran.

Das Passwort nimmt nur POST /anmelden an. Wer es weiss, bekommt einen Ausweis als Cookie (zugang.py), alles andere
verlangt den. Das Passwort steht nie in einer URL und nie im Browser.

Noch sicherer: ein Passkey (WebAuthn): Windows Hello, das Handy, ein USB-Schluessel oder ein Passwort-Manager. Er fragt
jedes Mal nach PIN, Fingerabdruck oder Gesicht (user verification), der geheime Teil verlaesst ihn nie, hier liegt nur der oeffentliche (zugang.DATEN). Er laesst sich nicht erraten und nicht auf einer
nachgemachten Seite abfischen. Sobald es einen gibt, oeffnet das Passwort nichts mehr.

  HTTP:
    POST /anmelden  {"password":"..."}   ->  {"ok":true} und der Ausweis  |  {"ok":false,"msg":"..."}
    POST /abmelden                       ->  der Ausweis ist weg
    GET  /ich                            ->  {"ok":true|false, "nur":gibt es Passkeys?, "schluessel":[Namen]}, und
                                             der Ausweis gilt wieder neu
    POST /schluessel-neu                 ->  Aufgabe fuer navigator.credentials.create (braucht den Ausweis)
    POST /schluessel-fertig {"antwort", "name"}   ->  angelegt, und ein neuer Ausweis. Alle anderen sind ungueltig.
    POST /schluessel-weg                 ->  alle Passkeys loeschen, es gilt wieder das Passwort (braucht den Ausweis)
    POST /schluessel-frage               ->  Aufgabe fuer navigator.credentials.get
    POST /schluessel-auf {"antwort"}     ->  wie /anmelden
    POST /datei     Datei als Body, X-Name: ihr Name (URL-kodiert, nicht in der Adresse, sonst staende er im
                    Protokoll des Apache)  ->  {"ok":"...","name":"..."} | {"fehler":"..."}
    GET  /datei?nr=N                     ->  was "runterladen" in der VM hingelegt hat
  WebSocket, ein Kanal je Verbindung. Ohne Ausweis legt er mit Code 4401 auf. Die Bytes gehen unveraendert durch:
    ?chan=vnc    Bildschirm, Maus, Tasten (RFB, Xvnc auf 5901)
    ?chan=audio  Ton, roh, s16le 48 kHz stereo (shellvm/root/etc/glappa/draht auf 5902)
    ?chan=draht  Fenster und Programme, Zeilen (dito, auf 5903)
"""

import asyncio
import fcntl
import json
import logging
import os
import secrets
import socket
import struct
import time
import urllib.parse

import webauthn
import websockets
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import AuthenticatorSelectionCriteria, PublicKeyCredentialDescriptor, ResidentKeyRequirement, UserVerificationRequirement

import zugang

logging.basicConfig(level=logging.INFO, format='[displaygate] %(asctime)s %(message)s')
log = logging.getLogger('displaygate')

GAST            = os.environ.get('SHELL_CONTAINER_NAME', 'glappa-shell-persistent')
KANAL           = {'vnc': 5901, 'audio': 5902, 'draht': 5903}
POST            = 5904
WS_PORT         = int(os.environ.get('DISPLAYGATE_WS_PORT', '8766'))
HTTP_PORT       = int(os.environ.get('DISPLAYGATE_HTTP_PORT', '8767'))
MAX_KANAELE     = int(os.environ.get('DISPLAYGATE_MAX_SESSIONS', '24'))     # drei je offener Seite
MAX_DATEI       = int(os.environ.get('DISPLAYGATE_MAX_DATEI', '4096')) << 20
CONNECT_TIMEOUT = int(os.environ.get('DISPLAYGATE_CONNECT_TIMEOUT', '10'))

MAX_ATTEMPTS = 5      # Fehlversuche pro IP
LOCKOUT_SECS = 300    # ... bevor die IP fuer 5 Minuten gesperrt wird

_fails: dict[str, tuple[int, float]] = {}   # ip -> (Anzahl, Zeitpunkt des ersten Fehlversuchs)
_kanaele: set = set()                       # offene WebSockets


def tuer() -> str:
    """Wo displaygate lauscht: nur an der Schnittstelle mit der Default-Route. Das ist das default-Netz von Compose, ueber
    das Apache und die veroeffentlichten Ports kommen. Die zum Gast (glappa-shell-lan, internal) hat keine. Lauschte er
    auch dort, kaeme der Gast am Apache vorbei an ihn heran: mit selbst gesetztem X-Forwarded-For (jede Anfrage eine neue
    Adresse, die Bremse fuer falsche Passwoerter liefe ins Leere) und gefaelschtem Origin. DISPLAYGATE_BIND legt sie fest."""
    if os.environ.get('DISPLAYGATE_BIND'):
        return os.environ['DISPLAYGATE_BIND']
    try:
        with open('/proc/net/route') as f:
            for z in f.read().splitlines()[1:]:
                t = z.split()
                if len(t) > 7 and t[1] == t[7] == '00000000' and int(t[3], 16) & 1:
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:   # SIOCGIFADDR: die IPv4 dieser Schnittstelle
                        return socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, struct.pack('256s', t[0][:15].encode()))[20:24])
    except (OSError, ValueError):
        pass
    log.warning('Keine Schnittstelle mit Default-Route: lausche auf allen, auch der Gast erreicht mich dann direkt')
    return '0.0.0.0'


def besucher(headers, sonst) -> str:
    """Der LETZTE Eintrag: den haengt unser Apache selbst an. Alles davor kommt vom Besucher und laesst sich
    faelschen, damit waere die Bruteforce-Bremse mit jeder Anfrage eine neue Adresse."""
    return (headers.get('x-forwarded-for') or sonst).split(',')[-1].strip()


async def verbinde(port: int):
    """shellgate haelt die VM an, wenn sie keiner benutzt. Direkt nach dem Wecken gibt es den Namen oder den Port
    noch nicht, also eine Weile probieren."""
    async with asyncio.timeout(CONNECT_TIMEOUT):
        while True:
            try:
                return await asyncio.open_connection(GAST, port)
            except OSError:
                await asyncio.sleep(0.3)


# ── HTTP: ein winziger eigener Handler, einziger Klient ist die eigene Seite hinter dem Apache ──
def antwort(schreiber, status: int, obj: dict, *mehr: str) -> None:
    b = json.dumps(obj).encode()
    grund = {200: 'OK', 400: 'Bad Request', 401: 'Unauthorized', 403: 'Forbidden', 404: 'Not Found', 413: 'Content Too Large',
             429: 'Too Many Requests', 503: 'Service Unavailable', 507: 'Insufficient Storage'}[status]
    schreiber.write('\r\n'.join([f'HTTP/1.1 {status} {grund}', 'Content-Type: application/json', f'Content-Length: {len(b)}',
                                 'Cache-Control: no-store', 'Connection: close', *mehr, '', '']).encode() + b)


# ── Passkeys ──
_aufgaben: dict[bytes, float] = {}          # Zufallszahl, die der Tresor unterschreiben soll -> gueltig bis


def aufgabe() -> bytes:
    jetzt = time.time()
    for k in [k for k, bis in _aufgaben.items() if bis < jetzt]:
        del _aufgaben[k]
    if len(_aufgaben) > 1000:
        raise ValueError('zu viele offene Aufgaben')
    a = secrets.token_bytes(32)
    _aufgaben[a] = jetzt + 300
    return a


def gestellt(d: dict) -> bytes:
    """Welche unserer Aufgaben hat der Tresor unterschrieben? Jede gilt genau einmal."""
    a = base64url_to_bytes(json.loads(base64url_to_bytes(d['antwort']['response']['clientDataJSON']))['challenge'])
    if _aufgaben.pop(a, 0) < time.time():
        raise ValueError('abgelaufen oder nie gestellt')
    return a


def schreibe(name: str, inhalt: bytes) -> None:
    neu = zugang.DATEN / (name + '.neu')
    neu.write_bytes(inhalt)
    neu.replace(zugang.DATEN / name)


def schluessel_neu(schreiber, headers) -> None:
    o = webauthn.generate_registration_options(
        rp_id=urllib.parse.urlsplit(headers['origin']).hostname, rp_name='Glappa Server-VM', user_name='Server-VM', user_display_name='Server-VM', user_id=b'server-vm',
        challenge=aufgabe(), exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(k['id'])) for k in zugang.passkeys()],
        authenticator_selection=AuthenticatorSelectionCriteria(resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED))
    antwort(schreiber, 200, json.loads(webauthn.options_to_json(o)))


def schluessel_fertig(schreiber, headers, d: dict) -> None:
    try:
        k = webauthn.verify_registration_response(credential=d['antwort'], expected_challenge=gestellt(d), expected_origin=headers['origin'],
                                                  expected_rp_id=urllib.parse.urlsplit(headers['origin']).hostname, require_user_verification=True)
    except Exception as e:                    # noqa: BLE001 - die Bibliothek wirft fuer jeden Fehler etwas anderes
        log.info('Passkey abgelehnt: %s', e)
        return antwort(schreiber, 400, {'ok': False, 'msg': 'Der Schlüssel wurde nicht angenommen.'})
    alle = zugang.passkeys() + [{'id': bytes_to_base64url(k.credential_id), 'schluessel': bytes_to_base64url(k.credential_public_key), 'zaehler': k.sign_count,
                                 'name': str(d.get('name') or 'Passkey')[:40], 'seit': int(time.time())}]
    schreibe('schluessel.json', json.dumps(alle).encode())
    schreibe('salz', secrets.token_bytes(32))
    log.info('Passkey angelegt, es gibt jetzt %d. Alle alten Ausweise sind ungueltig.', len(alle))
    for ws in list(_kanaele):                 # auch, was andere Geraete gerade offen haben. Dieses hier verbindet sich gleich neu.
        asyncio.ensure_future(ws.close(4401, 'anmelden'))
    antwort(schreiber, 200, {'ok': True}, 'Set-Cookie: ' + zugang.cookie())


def schluessel_weg(schreiber) -> None:
    (zugang.DATEN / 'schluessel.json').unlink(missing_ok=True)
    schreibe('salz', secrets.token_bytes(32))
    log.info('Alle Passkeys geloescht, es gilt wieder das Passwort')
    antwort(schreiber, 200, {'ok': True}, 'Set-Cookie: ' + zugang.cookie())


def schluessel_frage(schreiber, headers) -> None:
    o = webauthn.generate_authentication_options(
        rp_id=urllib.parse.urlsplit(headers['origin']).hostname, challenge=aufgabe(), user_verification=UserVerificationRequirement.REQUIRED,
        allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(k['id'])) for k in zugang.passkeys()])
    antwort(schreiber, 200, json.loads(webauthn.options_to_json(o)))


def schluessel_passt(headers, d: dict) -> bool:
    alle = zugang.passkeys()
    k = next((k for k in alle if k['id'] == d['antwort'].get('id')), None)
    if not k:
        return False
    try:
        r = webauthn.verify_authentication_response(credential=d['antwort'], expected_challenge=gestellt(d), expected_origin=headers['origin'],
                                                    expected_rp_id=urllib.parse.urlsplit(headers['origin']).hostname, credential_public_key=base64url_to_bytes(k['schluessel']),
                                                    credential_current_sign_count=k['zaehler'], require_user_verification=True)
    except Exception as e:                    # noqa: BLE001
        log.info('Passkey passt nicht: %s', e)
        return False
    if r.new_sign_count != k['zaehler']:
        k['zaehler'] = r.new_sign_count
        schreibe('schluessel.json', json.dumps(alle).encode())
    return True


def anmelden(schreiber, ip: str, headers, body: bytes, schluessel: bool) -> None:
    jetzt = time.time()
    zahl, seit = _fails.get(ip, (0, jetzt))
    if jetzt - seit >= LOCKOUT_SECS:
        zahl, seit = 0, jetzt
    if zahl >= MAX_ATTEMPTS:
        return antwort(schreiber, 429, {'ok': False, 'msg': f'Zu viele Fehlversuche, {int(LOCKOUT_SECS - (jetzt - seit))} s warten.'})
    if not schluessel and zugang.passkeys():  # gar nicht erst pruefen: sonst verriete die Antwort, ob das Passwort stimmt
        return antwort(schreiber, 403, {'ok': False, 'nur': True, 'msg': 'Diese VM öffnet sich nur noch mit deinem Passkey.'})
    try:
        d = json.loads(body)
        richtig = schluessel_passt(headers, d) if schluessel else zugang.passwort(str(d['password']))
    except (ValueError, KeyError, TypeError, AttributeError):
        return antwort(schreiber, 400, {'ok': False, 'msg': 'ungueltige Anfrage'})
    if not richtig:
        _fails[ip] = (zahl + 1, seit)
        if len(_fails) > 5000:                # Scanner kommen nie wieder: abgelaufene raus
            for k in [k for k, v in _fails.items() if jetzt - v[1] > LOCKOUT_SECS]:
                del _fails[k]
        log.info('Fehlgeschlagener Login von %s (%d/%d)', ip, zahl + 1, MAX_ATTEMPTS)
        return antwort(schreiber, 401, {'ok': False, 'msg': 'Dieser Passkey passt nicht.' if schluessel else 'Falsches Passwort.'})
    _fails.pop(ip, None)
    log.info('Login von %s', ip)
    antwort(schreiber, 200, {'ok': True}, 'Set-Cookie: ' + zugang.cookie())


async def datei_rein(leser, schreiber, headers) -> None:
    groesse = int(headers['content-length'])
    if groesse > MAX_DATEI:
        return antwort(schreiber, 413, {'fehler': f'Höchstens {MAX_DATEI >> 30} GB je Datei.'})
    name = urllib.parse.unquote(headers.get('x-name', 'datei'))[:200].replace('\n', ' ').replace('\r', ' ')
    gl, gs = await verbinde(POST)
    try:
        gs.write(f'rein {groesse} {name}\n'.encode())
        sagt = asyncio.create_task(gl.readline())      # "voll" kommt schon, bevor alles drueben ist
        while groesse and not sagt.done():
            b = await asyncio.wait_for(leser.read(min(groesse, 65536)), 60)
            if not b:
                return
            groesse -= len(b)
            gs.write(b)
            await gs.drain()
        was, _, wie = (await asyncio.wait_for(sagt, 60)).decode().strip().partition(' ')
        if was == 'da':
            antwort(schreiber, 200, {'ok': 'da', 'name': wie})
        else:
            antwort(schreiber, 507, {'fehler': 'Auf dem Server ist nicht genug Platz dafür.'})
    finally:
        gs.close()


async def datei_raus(schreiber, nr: str) -> None:
    gl, gs = await verbinde(POST)
    try:
        gs.write(f'raus {nr}\n'.encode())
        groesse = (await asyncio.wait_for(gl.readline(), 20)).strip()
        if not groesse.isdigit():
            return antwort(schreiber, 404, {'fehler': 'weg'})
        schreiber.write(b'HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\nContent-Length: ' + groesse
                        + b'\r\nCache-Control: no-store\r\nConnection: close\r\n\r\n')
        while b := await gl.read(65536):
            schreiber.write(b)
            await schreiber.drain()
    finally:
        gs.close()


async def handle_http(leser: asyncio.StreamReader, schreiber: asyncio.StreamWriter) -> None:
    try:
        async with asyncio.timeout(10):
            teile = (await leser.readline()).decode('latin1').split(' ')
            headers = {}
            while (z := await leser.readline()).strip():
                k, _, v = z.decode('latin1').partition(':')
                headers[k.strip().lower()] = v.strip()
        methode, (pfad, _, frage) = teile[0], (teile[1] if len(teile) > 1 else '').partition('?')
        wege = {('GET', '/ich'), ('GET', '/datei'), *(('POST', '/' + p) for p in ('anmelden', 'abmelden', 'datei', 'schluessel-neu', 'schluessel-fertig',
                                                                                'schluessel-weg', 'schluessel-frage', 'schluessel-auf'))}
        if (methode, pfad) not in wege:
            return antwort(schreiber, 404, {'ok': False, 'msg': 'not found'})
        if not zugang.eigene_seite(headers):
            return antwort(schreiber, 403, {'ok': False, 'msg': 'Nur von der eigenen Seite aus.'})
        if methode == 'POST' and pfad != '/datei':
            body = await asyncio.wait_for(leser.readexactly(min(int(headers.get('content-length') or 0), 16384)), 10)
        if pfad in ('/anmelden', '/schluessel-auf'):
            return anmelden(schreiber, besucher(headers, schreiber.get_extra_info('peername')[0]), headers, body, pfad == '/schluessel-auf')
        if pfad == '/schluessel-frage':
            return schluessel_frage(schreiber, headers)
        if pfad == '/abmelden':
            return antwort(schreiber, 200, {'ok': True}, 'Set-Cookie: ' + zugang.cookie(weg=True))
        darf = zugang.darf(headers)
        if pfad == '/ich':
            return antwort(schreiber, 200, {'ok': darf, 'nur': bool(zugang.passkeys()), 'schluessel': [k['name'] for k in zugang.passkeys()] if darf else []}, *(['Set-Cookie: ' + zugang.cookie()] if darf else []))
        if not darf:
            return antwort(schreiber, 401, {'ok': False, 'fehler': 'Melde dich neu an.', 'msg': 'Melde dich neu an.'})
        if pfad == '/schluessel-neu':
            return schluessel_neu(schreiber, headers)
        if pfad == '/schluessel-fertig':
            return schluessel_fertig(schreiber, headers, json.loads(body))
        if pfad == '/schluessel-weg':
            return schluessel_weg(schreiber)
        if methode == 'POST':
            await datei_rein(leser, schreiber, headers)
        else:
            await datei_raus(schreiber, (urllib.parse.parse_qs(frage).get('nr') or [''])[0])
    except TimeoutError:
        antwort(schreiber, 503, {'ok': False, 'fehler': 'Die VM antwortet nicht.'})
    except (asyncio.IncompleteReadError, OSError, ValueError, KeyError):
        pass
    finally:
        try:
            await schreiber.drain()
            schreiber.close()
            await schreiber.wait_closed()
        except OSError:
            pass


# ── WebSocket <-> TCP: ein Kanal in die VM ──
async def handle_ws(ws) -> None:
    frage = urllib.parse.parse_qs(urllib.parse.urlsplit(ws.request.path).query)
    kanal = (frage.get('chan') or [''])[0]
    if not zugang.darf(ws.request.headers):
        return await ws.close(4401, 'anmelden')
    if kanal not in KANAL or len(_kanaele) >= MAX_KANAELE:
        return await ws.close(4503, 'busy')
    _kanaele.add(ws)
    try:
        leser, schreiber = await verbinde(KANAL[kanal])
        try:
            async def hinaus():
                while data := await leser.read(65536):
                    await ws.send(data)

            async def hinein():
                async for msg in ws:
                    schreiber.write(msg.encode() if isinstance(msg, str) else msg)
                    await schreiber.drain()

            laufen = [asyncio.create_task(hinaus()), asyncio.create_task(hinein())]
            await asyncio.wait(laufen, return_when=asyncio.FIRST_COMPLETED)
            for t in laufen:
                t.cancel()
            await asyncio.gather(*laufen, return_exceptions=True)
        finally:
            schreiber.close()
    except (OSError, TimeoutError) as e:
        log.info('Kanal %s zur VM geht nicht: %s', kanal, e.__class__.__name__)
    finally:
        _kanaele.discard(ws)
        await ws.close()


async def main() -> None:
    hier = tuer()
    log.info('displaygate: WebSocket auf %s:%d, HTTP auf %s:%d, VM %s', hier, WS_PORT, hier, HTTP_PORT, GAST)
    async with await asyncio.start_server(handle_http, hier, HTTP_PORT, limit=1 << 20), websockets.serve(handle_ws, hier, WS_PORT, max_size=None):
        await asyncio.Future()


if __name__ == '__main__':
    asyncio.run(main())
