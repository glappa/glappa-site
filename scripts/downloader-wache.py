#!/usr/bin/env python3
"""
downloader-wache.py — prueft den YT-Downloader (home.glappa.de:8080) in
festen Abstaenden mit einem ECHTEN Download und schickt eine Mail, sobald
etwas nicht stimmt — und noch eine, wenn es wieder laeuft.

  python3 scripts/downloader-wache.py --setup       Mail-Zugang eintragen + Testmail
  python3 scripts/downloader-wache.py --install     alle 30 min per cron (ohne sudo)
  python3 scripts/downloader-wache.py               jetzt einmal pruefen (mit Ausgabe)
  python3 scripts/downloader-wache.py --status      letzter Stand
  python3 scripts/downloader-wache.py --test-mail   nur eine Testmail schicken
  python3 scripts/downloader-wache.py --uninstall   cron-Eintrag wieder entfernen

── Warum es das gibt (2026-12-10) ────────────────────────────────────
Der Downloader lieferte stundenlang nur "YouTube Bot-Check", waehrend alles,
was ihn bisher beobachtete, gruen war: /healthz antwortete, der Watchdog war
zufrieden, und auch scripts/yt-selftest.sh (alle 6 h, fragt nur den TITEL ab)
merkte nichts — der Titel kam noch durch, erst der Download scheiterte. Und
alles, was doch auffiel, landete in einem Log, das niemand liest.

Diese Wache macht deshalb genau das, was ein Besucher macht: ein kurzes
Video ("Me at the zoo", 19 s, ~450 KB als MP3) ueber /start herunterladen,
den Fortschritt bis zum Ende lesen und die Datei abholen. Dazu prueft sie,
ob die Seite von AUSSEN mit gueltigem Zertifikat erreichbar ist.

── Wann eine Mail kommt ──────────────────────────────────────────────
Gestoert ist ein Lauf erst, wenn auch ein zweiter Durchlauf 90 s spaeter
scheitert (der Watchdog startet den Container manchmal gerade neu).
  * Stoerung: erst, wenn sie anhaelt — jeder Lauf dazwischen gestoert, seit
    WACHE_MELDEN_NACH_MIN Minuten (Vorgabe 60). Ist es nur YouTubes
    Bot-Check (Sperre der Server-IP, geht meist nach Minuten von selbst
    vorbei), erst nach WACHE_BOTCHECK_MELDEN_NACH_MIN (Vorgabe 240).
    Laeuft es vorher wieder, kommt gar keine Mail (steht nur im Log).
  * Erinnerung: alle WACHE_ERINNERUNG_H Stunden (Vorgabe 24), solange es hakt.
  * Entwarnung: nur nach einer Stoerungs-Mail, und erst wenn es
    WACHE_ENTWARNUNG_NACH_MIN Minuten (Vorgabe 60) am Stueck wieder laeuft.
    Hakt es vorher wieder, ist das dieselbe Stoerung (keine neue Mail).
  * Hoechstens WACHE_MAX_MAILS_TAG Mails in 24 h (Vorgabe 3).
Frueher kam jede kurze Bot-Check-Sperre als Mail, eine halbe Stunde spaeter
die Entwarnung, und das mehrmals am Tag (2026-12-19 geaendert).
Ging eine Mail nicht raus, versucht der naechste Lauf es erneut.

── Einstellungen ─────────────────────────────────────────────────────
Stehen in ~/.config/glappa-wache.env (legt --setup an, Rechte 600) —
ABSICHTLICH ausserhalb des Repos: das Repo ist oeffentlich, Adresse und
Passwort gehoeren nie auf GitHub. Umgebungsvariablen gehen vor (zum Testen).

  WACHE_MAIL_TO       Empfaenger, mehrere mit Komma (z. B. ich@example.org)
  WACHE_SMTP_HOST     eigener Mailserver (z. B. mail.example.org) oder smtp.gmail.com
  WACHE_SMTP_PORT     587 (STARTTLS) oder 465 (SSL)
  WACHE_SMTP_USER     Absender-Postfach = Login (z. B. wache@example.org)
  WACHE_SMTP_PASS     Passwort dieses Postfachs (Gmail: App-Passwort)
  WACHE_MAIL_FROM     Vorgabe: WACHE_SMTP_USER
  WACHE_URL           https://127.0.0.1:8080  (Funktionstest, lokal)
  WACHE_PUBLIC_URL    https://home.glappa.de:8080  (Erreichbarkeit + Zertifikat)
  WACHE_TESTVIDEO     https://www.youtube.com/watch?v=jNQXAC9IVRw
  WACHE_MELDEN_NACH_MIN           60   (0 = gleich beim ersten gestoerten Lauf)
  WACHE_BOTCHECK_MELDEN_NACH_MIN  240
  WACHE_ENTWARNUNG_NACH_MIN       60   (0 = gleich beim ersten guten Lauf)
  WACHE_ERINNERUNG_H              24
  WACHE_MAX_MAILS_TAG             3    (0 = keine Grenze)
  WACHE_NACHPRUEFEN_S 90   (0 = nicht nachpruefen)
  WACHE_CONTAINER     glappa

Nur Python-Bordmittel — auf dem VPS muss nichts installiert werden.
"""
import base64
import json
import os
import re
import smtplib
import socket
import ssl
import subprocess
import sys
import time
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

HOME = os.path.expanduser('~')
CONF_FILE = os.environ.get('WACHE_CONF', os.path.join(HOME, '.config', 'glappa-wache.env'))
STATE_DIR = os.environ.get('WACHE_STATE_DIR', os.path.join(HOME, '.local', 'state'))
STATE_FILE = os.path.join(STATE_DIR, 'glappa-wache.json')
LOCK_FILE = os.path.join(STATE_DIR, 'glappa-wache.lock')
LOG_FILE = os.environ.get('WACHE_LOG', os.path.join(HOME, 'glappa-wache.log'))
CRON_TAG = '# glappa-wache'
SCRIPT = os.path.abspath(__file__)

DEFAULTS = {
    'WACHE_MAIL_TO': '',
    'WACHE_SMTP_HOST': 'smtp.gmail.com',
    'WACHE_SMTP_PORT': '587',
    'WACHE_SMTP_USER': '',
    'WACHE_SMTP_PASS': '',
    'WACHE_MAIL_FROM': '',
    'WACHE_URL': 'https://127.0.0.1:8080',
    'WACHE_PUBLIC_URL': 'https://home.glappa.de:8080',
    'WACHE_TESTVIDEO': 'https://www.youtube.com/watch?v=jNQXAC9IVRw',
    'WACHE_MELDEN_NACH_MIN': '60',
    'WACHE_BOTCHECK_MELDEN_NACH_MIN': '240',
    'WACHE_ENTWARNUNG_NACH_MIN': '60',
    'WACHE_ERINNERUNG_H': '24',
    'WACHE_MAX_MAILS_TAG': '3',
    'WACHE_NACHPRUEFEN_S': '90',
    'WACHE_CONTAINER': 'glappa',
}

QUIET = False


# ── Kleinkram ──────────────────────────────────────────────────────
def log(msg: str) -> None:
    line = f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {msg}'
    if not QUIET:
        print(line, flush=True)
    try:
        # Log klein halten: ueber 1 MB bleibt die juengere Haelfte.
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > 1_000_000:
            with open(LOG_FILE, 'rb') as f:
                f.seek(-500_000, os.SEEK_END)
                rest = f.read().split(b'\n', 1)[-1]
            with open(LOG_FILE, 'wb') as f:
                f.write(rest)
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    except OSError:
        pass


def load_conf() -> dict:
    conf = dict(DEFAULTS)
    try:
        with open(CONF_FILE, encoding='utf-8') as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                k, v = line.split('=', 1)
                v = v.strip()
                # --setup schreibt jeden Wert als JSON-String ("..."), damit ein
                # Passwort mit Leerzeichen, #, = oder Anfuehrungszeichen exakt
                # so zurueckkommt. Von Hand geschriebene Werte ohne JSON gehen
                # weiter (aeltere Dateien sahen so aus).
                if v.startswith('"'):
                    try:
                        v = json.loads(v)
                    except ValueError:
                        if len(v) >= 2 and v.endswith('"'):
                            v = v[1:-1]
                elif len(v) >= 2 and v[0] == v[-1] == "'":
                    v = v[1:-1]
                conf[k.strip()] = v
    except FileNotFoundError:
        pass
    for k in DEFAULTS:
        # "in" statt get(): auch ein LEER gesetzter Wert zaehlt — so laesst
        # sich z. B. die Aussen-Pruefung mit WACHE_PUBLIC_URL= abschalten.
        if k in os.environ:
            conf[k] = os.environ[k]
    if not conf['WACHE_MAIL_FROM']:
        conf['WACHE_MAIL_FROM'] = conf['WACHE_SMTP_USER']
    return conf


def load_state() -> dict:
    try:
        with open(STATE_FILE, encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {'status': 'ok'}


def save_state(st: dict) -> None:
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE_FILE + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(st, f, indent=1, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


def dauer(sek: float) -> str:
    sek = int(sek)
    if sek < 3600:
        return f'{max(1, sek // 60)} min'
    if sek < 86400:
        return f'{sek // 3600} h {sek % 3600 // 60} min'
    return f'{sek // 86400} d {sek % 86400 // 3600} h'


def zeit(ts: float) -> str:
    return time.strftime('%d.%m.%Y %H:%M', time.localtime(ts))


# ── HTTP ───────────────────────────────────────────────────────────
def _ctx(url: str, verify: bool):
    if not url.startswith('https'):
        return None
    if verify:
        return ssl.create_default_context()
    # Lokal (127.0.0.1) passt der Zertifikatsname nie — dort zaehlt nur,
    # dass der Dienst antwortet. Das Zertifikat prueft der Aussen-Test.
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def http(url: str, data=None, timeout=30, verify=False):
    req = urllib.request.Request(url, method='POST' if data is not None else 'GET')
    body = None
    if data is not None:
        body = json.dumps(data).encode()
        req.add_header('Content-Type', 'application/json')
    req.add_header('User-Agent', 'glappa-wache/1')
    return urllib.request.urlopen(req, body, timeout=timeout, context=_ctx(url, verify))


def get_json(url: str, data=None, timeout=30, verify=False) -> dict:
    with http(url, data, timeout, verify) as r:
        return json.loads(r.read().decode('utf-8', 'replace'))


def kurz(e: Exception) -> str:
    if isinstance(e, urllib.error.HTTPError):
        try:
            txt = e.read().decode('utf-8', 'replace')[:300]
        except Exception:
            txt = ''
        return f'HTTP {e.code} {txt}'.strip()
    if isinstance(e, urllib.error.URLError):
        return f'{type(e.reason).__name__}: {e.reason}'
    return f'{type(e).__name__}: {e}'


# ── Die Pruefungen ─────────────────────────────────────────────────
def pruefe_puls(conf: dict):
    try:
        h = get_json(conf['WACHE_URL'].rstrip('/') + '/healthz', timeout=20)
        if h.get('ok'):
            return None, h
        return f'/healthz meldet nicht ok: {h}', h
    except Exception as e:
        return f'Dienst antwortet nicht ({conf["WACHE_URL"]}): {kurz(e)}', None


def pruefe_aussen(conf: dict):
    url = conf['WACHE_PUBLIC_URL'].rstrip('/')
    if not url:
        return None
    try:
        get_json(url + '/healthz', timeout=20, verify=True)
        return None
    except Exception as e:
        return f'Von aussen nicht erreichbar ({url}): {kurz(e)}'


def pruefe_download(conf: dict):
    """Ein echter MP3-Download wie auf der Seite. Gibt (fehler, details) zurueck."""
    base = conf['WACHE_URL'].rstrip('/')
    t0 = time.time()
    try:
        job = get_json(base + '/start', {'url': conf['WACHE_TESTVIDEO'], 'format': 'mp3'},
                       timeout=30)
    except Exception as e:
        return f'/start schlug fehl: {kurz(e)}', ''
    jid = job.get('job_id')
    if not jid:
        return f'/start ohne job_id: {job}', ''

    done = None
    hinweise = []
    frist = time.time() + 300   # Bot-Check-Wiederholungen dauern bis ~40 s
    try:
        with http(f'{base}/progress/{jid}', timeout=90) as r:
            while time.time() < frist:
                line = r.readline()
                if not line:
                    break
                line = line.decode('utf-8', 'replace').strip()
                if not line.startswith('data: '):
                    continue
                try:
                    d = json.loads(line[6:])
                except ValueError:
                    continue
                if d.get('note'):
                    hinweise.append(d['note'])
                if d.get('type') == 'done':
                    done = d
                    break
    except Exception as e:
        return f'Fortschritt abgebrochen: {kurz(e)}', ''
    if done is None:
        return 'Download nach 5 min nicht fertig (haengt der Job?)', ''
    if done.get('error'):
        return f'Download-Fehler: {done["error"]}', '; '.join(hinweise)

    try:
        with http(f'{base}/file/{done["file_id"]}', timeout=60) as r:
            data = r.read()
    except Exception as e:
        return f'Datei nicht abholbar: {kurz(e)}', ''
    if len(data) < 20_000 or not (data[:3] == b'ID3' or data[:2] in (b'\xff\xfb', b'\xff\xf3', b'\xff\xf2')):
        return f'Datei kaputt: {len(data)} Bytes, Anfang {data[:8]!r}', ''
    extra = f'{len(data) // 1024} KB in {time.time() - t0:.0f} s'
    if hinweise:
        extra += f' (nach {len(hinweise)} Bot-Check-Wiederholung(en))'
    return None, extra


def durchlauf(conf: dict) -> dict:
    """Alle Pruefungen einmal. Ergebnis: {'ok', 'probleme', 'info', 'puls'}."""
    probleme, info = [], []
    fehler, puls = pruefe_puls(conf)
    if fehler:
        probleme.append(fehler)
    else:
        f2 = pruefe_aussen(conf)
        if f2:
            probleme.append(f2)
        f3, extra = pruefe_download(conf)
        if f3:
            probleme.append(f3 + (f'  [{extra}]' if extra else ''))
        else:
            info.append('Test-Download ok: ' + extra)
    return {'ok': not probleme, 'probleme': probleme, 'info': info, 'puls': puls}


# ── Zusatzinfos fuer die Mail (wenn docker greifbar ist) ───────────
def docker_infos(conf: dict) -> str:
    c = conf['WACHE_CONTAINER']
    teile = []

    def run(*cmd):
        try:
            p = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            return (p.stdout + p.stderr).strip()
        except Exception as e:
            return f'({e})'

    teile.append('Container: ' + run('docker', 'ps', '-a', '--filter', f'name=^{c}$',
                                     '--format', '{{.Status}}'))
    teile.append('yt-dlp im Container: ' + run('docker', 'exec', c, 'python', '-c',
                                               'import yt_dlp;print(yt_dlp.version.__version__)'))
    logs = run('docker', 'logs', '--since', '3h', c)
    wichtig = [l for l in logs.splitlines()
               if re.search(r'\[yt\]|ERROR|Traceback|selfheal', l)]
    # yt-dlp schreibt "ERROR: ..." und app.py gleich danach "[yt] ... ERROR: ..."
    # — dieselbe Meldung nur einmal zeigen.
    yt = ' '.join(l for l in wichtig if l.startswith('[yt]'))
    wichtig = [l for l in wichtig if not (l.startswith('ERROR:') and l[:150] in yt)]
    if wichtig:
        teile.append('Letzte auffaellige Log-Zeilen (3 h):\n' + '\n'.join(
            '  ' + l[:220] for l in wichtig[-12:]))
    return '\n'.join(teile)


def ratschlag(probleme: list) -> str:
    text = ' '.join(probleme).lower()
    if 'bot-check' in text or 'not a bot' in text:
        return (
            'YouTube sperrt die Server-IP (Rechenzentrum) gerade fuer Abrufe.\n'
            'Der Downloader wiederholt schon von selbst; geht das ueber Stunden\n'
            'so, hilft meist ein frisches yt-dlp im Container:\n'
            '  docker exec glappa pip install -q -U --pre "yt-dlp[default]" && docker restart glappa\n'
            'Dauerhaft wird das erst mit dem naechsten Rebuild:\n'
            '  cd ~/glappa-site && sudo bash restart.sh --pull')
    if 'von aussen' in text:
        return (
            'Lokal laeuft der Dienst, von aussen nicht: Zertifikat abgelaufen,\n'
            'Firewall oder Port 8080 belegt? Pruefen mit:\n'
            '  curl -v https://home.glappa.de:8080/healthz\n'
            '  sudo ss -ltnp | grep 8080')
    if 'antwortet nicht' in text:
        return (
            'Der Dienst antwortet gar nicht. Der Watchdog sollte ihn neu starten;\n'
            'sonst von Hand:\n'
            '  docker logs --tail 50 glappa\n'
            '  cd ~/glappa-site && sudo bash restart.sh')
    return ('Ins Container-Log schauen:\n'
            '  docker logs --since 1h glappa 2>&1 | grep -E "\\[yt\\]|ERROR"')


# ── Mail ───────────────────────────────────────────────────────────
def mail_bereit(conf: dict) -> bool:
    return all(conf[k] for k in ('WACHE_MAIL_TO', 'WACHE_SMTP_HOST', 'WACHE_SMTP_USER',
                                 'WACHE_SMTP_PASS'))


def smtp_login(s, user: str, pw: str) -> None:
    """Anmelden per AUTH PLAIN (sonst LOGIN) — von Hand statt s.login():

    * s.login() probiert der Reihe nach CRAM-MD5, PLAIN, LOGIN. Bietet der
      Server CRAM-MD5 an, kann das aber nicht pruefen (z. B. weil Passwoerter
      gehasht liegen), gibt es bei JEDEM Versand erst eine Fehlanmeldung —
      und viele Mailserver sperren per fail2ban die ganze IP nach ein paar
      davon. Mail-Autokonfigurationen nennen meist password-cleartext, also
      PLAIN/LOGIN; die Leitung ist da schon verschluesselt (465 = SSL, sonst
      STARTTLS).
    * smtplib schickt Anmeldedaten nur als ASCII und bricht bei 'ö' mit
      UnicodeEncodeError ab. PLAIN/LOGIN sind laut RFC 4616 UTF-8."""
    s.ehlo_or_helo_if_needed()
    b64 = lambda t: base64.b64encode(t.encode('utf-8')).decode('ascii')
    verfahren = (s.esmtp_features.get('auth') or '').upper().split()
    if 'PLAIN' in verfahren:
        code, antwort = s.docmd('AUTH', 'PLAIN ' + b64(f'\0{user}\0{pw}'))
    elif 'LOGIN' in verfahren:
        code, antwort = s.docmd('AUTH', 'LOGIN ' + b64(user))
        if code == 334:
            code, antwort = s.docmd(b64(pw))
    else:
        s.login(user, pw)        # nur andere Verfahren im Angebot
        return
    if code != 235:
        raise smtplib.SMTPAuthenticationError(code, antwort)


def autokonfig(domain: str):
    """Postausgangsserver aus der Mail-Autokonfiguration der Domain (das
    Thunderbird-Format, das viele Hoster ausliefern). Gibt (host, port) oder None.

    Steht im Setup ein Server, auf dem das Postfach gar nicht liegt, endet
    jede Anmeldung mit "535 authentication failed" — obwohl das Passwort
    stimmt. Die Domain sagt unter /.well-known/autoconfig/mail/config-v1.1.xml
    meist selbst, wohin ihr Postausgang gehoert."""
    import xml.etree.ElementTree as ET
    for url in (f'https://autoconfig.{domain}/mail/config-v1.1.xml',
                f'https://{domain}/.well-known/autoconfig/mail/config-v1.1.xml'):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'glappa-wache/1'})
            with urllib.request.urlopen(req, timeout=8) as r:
                root = ET.fromstring(r.read(200_000))
        except Exception:
            continue
        for out in root.iter('outgoingServer'):
            if out.get('type') != 'smtp':
                continue
            host = (out.findtext('hostname') or '').strip().replace('%EMAILDOMAIN%', domain)
            port = (out.findtext('port') or '').strip()
            if host and port.isdigit():
                return host, port
    return None


def smtp_verbinden(conf: dict):
    """Verbinden, verschluesseln, anmelden — gibt die offene Verbindung zurueck.
    Port 465 = TLS von Anfang an, sonst (587/25) STARTTLS."""
    host, port = conf['WACHE_SMTP_HOST'], int(conf['WACHE_SMTP_PORT'] or 587)
    ctx = ssl.create_default_context()
    if port == 465:
        s = smtplib.SMTP_SSL(host, port, timeout=30, context=ctx)
    else:
        s = smtplib.SMTP(host, port, timeout=30)
    try:
        s.ehlo()
        # WACHE_SMTP_PLAIN=1 nur fuer den Test gegen ein lokales Postfach ohne TLS
        if port != 465 and os.environ.get('WACHE_SMTP_PLAIN') != '1':
            s.starttls(context=ctx)
            s.ehlo()
        if conf['WACHE_SMTP_PASS']:
            smtp_login(s, conf['WACHE_SMTP_USER'], conf['WACHE_SMTP_PASS'])
    except Exception:
        try:
            s.close()
        except Exception:
            pass
        raise
    return s


def empfaenger(conf: dict) -> list:
    return [a.strip() for a in conf['WACHE_MAIL_TO'].replace(';', ',').split(',') if a.strip()]


def sende_mail(conf: dict, betreff: str, text: str) -> None:
    msg = EmailMessage()
    msg['Subject'] = betreff
    msg['From'] = conf['WACHE_MAIL_FROM'] or conf['WACHE_SMTP_USER']
    msg['To'] = ', '.join(empfaenger(conf))
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain='glappa-wache.local')
    # quoted-printable: kommt auch durch Mailserver ohne 8BITMIME heil an
    msg.set_content(text + '\n\n-- \nglappa-wache auf ' + socket.gethostname()
                    + ' (scripts/downloader-wache.py)\n', cte='quoted-printable')
    s = smtp_verbinden(conf)
    try:
        s.send_message(msg)
    finally:
        try:
            s.quit()
        except Exception:
            pass


def smtp_hinweis(e: Exception, conf: dict) -> str:
    """Was ein SMTP-Fehler im Klartext bedeutet und was zu pruefen ist."""
    host, port = conf['WACHE_SMTP_HOST'], conf['WACHE_SMTP_PORT']
    pw = conf.get('WACHE_SMTP_PASS') or ''
    if isinstance(e, smtplib.SMTPAuthenticationError):
        h = ['Der Mailserver lehnt Benutzer oder Passwort ab. Pruefen:',
             f'  - richtiger Server? {host} muss der sein, auf dem das Postfach liegt',
             '    (ein fremder Server sagt bei richtigem Passwort genau dasselbe)',
             f'  - Login ist die volle Adresse (jetzt: {conf["WACHE_SMTP_USER"]})',
             '  - Passwort exakt (Gross/Klein, Sonderzeichen) — am sichersten: im',
             '    Webmail mit genau diesem Passwort anmelden',
             '  - manche Anbieter muessen SMTP/"externe Programme" fuer ein neues',
             '    Postfach erst freischalten']
        if pw != pw.strip():
            h.append('  - dein Passwort beginnt oder endet mit einem Leerzeichen —'
                     ' beim Einfuegen mitkopiert?')
        if 'gmail' in host or 'google' in host:
            h.append('  - Gmail: App-Passwort noetig, nicht das Kontopasswort')
        return '\n'.join(h)
    if isinstance(e, smtplib.SMTPSenderRefused):
        return ('Der Server nimmt den Absender nicht an — der Absender muss das'
                ' Postfach sein, mit dem du dich anmeldest.')
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return 'Der Server lehnt einen Empfaenger ab — Adresse(n) pruefen.'
    if isinstance(e, ssl.SSLError):
        return (f'TLS-Fehler auf Port {port}. 465 = verschluesselt von Anfang an,'
                ' 587 = STARTTLS. Den anderen Port probieren.')
    # SMTPException erbt von OSError — die Antwort-Fehler des Servers sind
    # aber kein Verbindungsproblem.
    if isinstance(e, OSError) and not isinstance(e, smtplib.SMTPResponseException):
        return f'Keine Verbindung zu {host}:{port} — Servername und Port pruefen.'
    return ''


def versuche_mail(conf: dict, st: dict, betreff: str, text: str) -> bool:
    if not mail_bereit(conf):
        log('KEINE MAIL: Mail-Zugang fehlt — einmal "python3 scripts/downloader-wache.py --setup" ausfuehren.')
        return False
    jetzt = time.time()
    st['mails'] = [t for t in st.get('mails') or [] if jetzt - t < 86400]
    grenze = int(conf['WACHE_MAX_MAILS_TAG'] or 0)
    if grenze and len(st['mails']) >= grenze:
        log(f'KEINE MAIL: schon {len(st["mails"])} in 24 h (WACHE_MAX_MAILS_TAG={grenze}) — ein spaeterer Lauf schickt sie.')
        return False
    try:
        sende_mail(conf, betreff, text)
        log(f'Mail verschickt: {betreff}')
        st['last_mail'] = jetzt
        st['mails'].append(jetzt)
        return True
    except Exception as e:
        log(f'Mail ging NICHT raus ({kurz(e)}) — naechster Lauf versucht es wieder.')
        return False


def nur_botcheck(probleme: list) -> bool:
    """Ist es nur YouTubes Bot-Check (Sperre der Server-IP)? Der geht meist von selbst vorbei."""
    return bool(probleme) and all(re.search(r'bot-check|not a bot', p, re.I) for p in probleme)


# ── Ein Wachgang ───────────────────────────────────────────────────
def wachgang(conf: dict) -> int:
    st = load_state()
    # Beginn dieses Laufs: cron startet ihn alle 30 min, daran gemessen sind die
    # Abstaende genau (das Ende schwankt mit Download und Nachpruefen).
    start = time.time()
    erg = durchlauf(conf)
    nach = int(conf['WACHE_NACHPRUEFEN_S'] or 0)
    if not erg['ok'] and nach > 0:
        log(f'Auffaellig, pruefe in {nach} s nochmal: ' + ' | '.join(erg['probleme']))
        time.sleep(nach)
        erg = durchlauf(conf)
    now = time.time()
    st['last_check'] = now
    minuten = lambda k: float(conf[k] or 0) * 60
    if 'gemeldet' not in st:       # Zustand von vor 2026-12-19: gemeldet war, wofuer eine Mail rausging
        st['gemeldet'] = st.get('status') == 'fail' and bool(st.get('last_alarm'))

    if erg['ok']:
        log('OK. ' + ' '.join(erg['info']))
        if st.get('status') == 'fail' and not st['gemeldet']:
            # Kuerzer als die Schwelle, niemand weiss davon: leise vorbei.
            log(f'Stoerung nach {dauer(start - (st.get("since") or start))} vorbei, ohne Mail '
                f'(gemeldet wird erst, was laenger anhaelt). Zuletzt: {st.get("last_error")}')
            st.update(status='ok', since=None, last_error=None, ok_since=None)
        elif st.get('status') == 'fail':
            st['ok_since'] = st.get('ok_since') or start
            if start - st['ok_since'] >= minuten('WACHE_ENTWARNUNG_NACH_MIN'):
                # Eckdaten der Stoerung festhalten: geht die Entwarnung jetzt
                # nicht raus, schickt sie der naechste Lauf mit denselben Daten.
                st['ausfall'] = {'von': st.get('since') or now, 'bis': st['ok_since'],
                                 'fehler': st.get('last_error') or '?'}
                st['mail_pending'] = 'ok'
                st.update(status='ok', since=None, last_error=None, ok_since=None, gemeldet=False)
            else:
                log(f'Laeuft wieder seit {zeit(st["ok_since"])}; die Entwarnung kommt, wenn es '
                    f'{conf["WACHE_ENTWARNUNG_NACH_MIN"]} min am Stueck so bleibt.')
        if st.get('mail_pending') == 'ok':
            a = st.get('ausfall') or {'von': now, 'bis': now, 'fehler': '?'}
            text = (f'Der Downloader laeuft wieder (geprueft {zeit(now)}).\n\n'
                    f'Gestoert von {zeit(a["von"])} bis {zeit(a["bis"])}'
                    f' — etwa {dauer(a["bis"] - a["von"])}\n'
                    f'Zuletzt gemeldet: {a["fehler"]}\n\n'
                    + '\n'.join(erg['info']))
            if versuche_mail(conf, st, '[glappa] Downloader laeuft wieder', text):
                st['mail_pending'] = None
                st.pop('ausfall', None)
        save_state(st)
        return 0

    fehltext = ' | '.join(erg['probleme'])
    log('STOERUNG: ' + fehltext)
    if st.get('status') != 'fail' or not st.get('since'):
        st.update(status='fail', since=start, last_alarm=None, gemeldet=False)
    st['ok_since'] = None          # lief es zwischendurch wieder, ohne dass die Entwarnung kam: dieselbe Stoerung
    st['last_error'] = fehltext
    bot = nur_botcheck(erg['probleme'])
    schwelle = minuten('WACHE_BOTCHECK_MELDEN_NACH_MIN' if bot else 'WACHE_MELDEN_NACH_MIN')
    lang = start - st['since']
    if st['gemeldet']:
        art = 'immer noch gestoert'
        faellig = (st.get('mail_pending') == 'fail'
                   or now - (st.get('last_alarm') or 0) >= float(conf['WACHE_ERINNERUNG_H']) * 3600)
    else:
        art = 'gestoert'
        faellig = lang >= schwelle
        if not faellig:
            log(f'Noch keine Mail: gestoert seit {dauer(lang)}, gemeldet wird ab {dauer(schwelle)} am Stueck'
                + (' (YouTube-Bot-Check, geht meist von selbst vorbei).' if bot else '.'))
    if faellig:
        text = (f'Der Downloader ({conf["WACHE_PUBLIC_URL"] or conf["WACHE_URL"]}) ist {art}.\n\n'
                f'Seit: {zeit(st["since"])} (Dauer bisher {dauer(now - st["since"])}, jede Pruefung dazwischen gestoert)\n'
                f'Geprueft: {zeit(now)} — zweimal im Abstand von {nach} s\n\n'
                'Was nicht geht:\n' + '\n'.join('  * ' + p for p in erg['probleme']) + '\n\n'
                'Was hilft:\n' + ratschlag(erg['probleme']) + '\n\n'
                + (f'/healthz: {json.dumps(erg["puls"])}\n' if erg['puls'] else '')
                + docker_infos(conf) + '\n\n'
                f'Die naechste Mail kommt, wenn es {conf["WACHE_ENTWARNUNG_NACH_MIN"]} min am Stueck wieder '
                f'laeuft, sonst als Erinnerung in {conf["WACHE_ERINNERUNG_H"]} h.\n')
        kurztitel = re.sub(r'\s+', ' ', erg['probleme'][0])[:70]
        if versuche_mail(conf, st, f'[glappa] Downloader {art}: {kurztitel}', text):
            st.update(last_alarm=now, gemeldet=True, mail_pending=None)
        else:
            st['mail_pending'] = 'fail'
    save_state(st)
    return 1


# ── Einrichtung ────────────────────────────────────────────────────
MAX_LOGIN_VERSUCHE = 3   # mehr nicht: viele Fehlversuche koennen die VPS-IP beim
                         # Mailanbieter sperren lassen (fail2ban & Co.)


def setup() -> int:
    """Fragt Absender-Postfach, Passwort und Empfaenger ab, prueft die Anmeldung
    SOFORT (ohne Mail) und speichert erst dann. Abbruch (Strg+C) aendert nichts.

    Frueher war das auf Gmail zugeschnitten und loeschte u. a. alle Leerzeichen
    aus dem Passwort (Gmail-App-Passwoerter werden mit Leerzeichen angezeigt) —
    bei einem eigenen Mailserver machte das ein richtiges Passwort falsch."""
    import getpass
    conf = load_conf()
    aus_datei = os.path.exists(CONF_FILE)

    def frage(text, alt=''):
        v = input(f'{text} [{alt}]: ' if alt else f'{text}: ').strip()
        return v or alt

    print('Mail-Zugang fuer die Downloader-Wache. Enter = Wert in [Klammern] behalten.\n')

    print('1) ABSENDER — das Postfach, ueber das die Wache verschickt')
    while True:
        user = frage('   Adresse / Login', conf['WACHE_SMTP_USER'])
        if '@' in user and ' ' not in user:
            break
        print('   Bitte eine Mail-Adresse wie wache@example.org eingeben.')
    domain = user.rsplit('@', 1)[1].lower()
    host_alt = conf['WACHE_SMTP_HOST'] if aus_datei else (
        'smtp.gmail.com' if domain in ('gmail.com', 'googlemail.com') else '')
    port_alt = conf['WACHE_SMTP_PORT'] if aus_datei else '465'
    print(f'   Frage die Mail-Autokonfiguration von {domain} ...', end=' ', flush=True)
    ak = autokonfig(domain)
    if ak:
        print(f'Postausgang ist {ak[0]}, Port {ak[1]}.')
        if aus_datei and host_alt and host_alt != ak[0]:
            print(f'   Gespeichert war {host_alt} — Enter nimmt den Vorschlag.')
        host_alt, port_alt = ak
    else:
        print('keine gefunden.')
    host = ''
    while not host:
        host = frage('   SMTP-Server (z. B. mail.example.org)', host_alt)
    port = ''
    while not (port.isdigit() and 0 < int(port) < 65536):
        port = frage('   Port (465 = SSL, 587 = STARTTLS)', port_alt)
    gmail = 'gmail' in host or 'google' in host
    if gmail:
        print('   Gmail: hier ein App-Passwort eintragen (myaccount.google.com/apppasswords),'
              ' nicht das Kontopasswort.')

    pw_alt = conf['WACHE_SMTP_PASS'] if aus_datei and user == conf['WACHE_SMTP_USER'] else ''
    test = dict(conf, WACHE_SMTP_USER=user, WACHE_MAIL_FROM=user,
                WACHE_SMTP_HOST=host, WACHE_SMTP_PORT=port)
    ok = False
    for versuch in range(1, MAX_LOGIN_VERSUCHE + 1):
        zusatz = ' — Enter = gespeichertes behalten' if pw_alt else ''
        pw = getpass.getpass(f'   Passwort fuer {user} (unsichtbar{zusatz}): ')
        if not pw and pw_alt:
            pw = pw_alt
        if gmail:
            pw = pw.replace(' ', '')      # nur Gmail zeigt App-Passwoerter mit Leerzeichen
        if not pw:
            print('   Kein Passwort eingegeben.')
            continue
        test['WACHE_SMTP_PASS'] = pw
        print(f'   Pruefe Anmeldung bei {host}:{port} ...', end=' ', flush=True)
        try:
            smtp_verbinden(test).quit()
            print('ok.')
            ok = True
            break
        except Exception as e:
            print(f'FEHLER: {kurz(e)}')
            h = smtp_hinweis(e, test)
            if h:
                print('   ' + h.replace('\n', '\n   '))
            if not isinstance(e, smtplib.SMTPAuthenticationError):
                break                     # Server/Port falsch: Passwort-Raten hilft nicht
            if versuch < MAX_LOGIN_VERSUCHE:
                print(f'   Noch {MAX_LOGIN_VERSUCHE - versuch} Versuch(e).')
    if not ok:
        antwort = input('\n   Anmeldung klappt nicht. Trotzdem speichern? [j/N]: ').strip().lower()
        if antwort not in ('j', 'ja', 'y', 'yes'):
            print('Nichts gespeichert.')
            return 1

    print('\n2) EMPFAENGER — wer die Warnungen bekommt (mehrere mit Komma)')
    to_alt = conf['WACHE_MAIL_TO'] if aus_datei and conf['WACHE_MAIL_TO'] != user else ''
    while True:
        to = frage('   An', to_alt)
        liste = [a.strip() for a in to.replace(';', ',').split(',') if a.strip()]
        if liste and all('@' in a and ' ' not in a for a in liste):
            break
        print('   Bitte Adresse(n) wie ich@example.org eingeben.')
    test['WACHE_MAIL_TO'] = ', '.join(liste)

    os.makedirs(os.path.dirname(CONF_FILE), exist_ok=True)
    alt_umask = os.umask(0o077)
    try:
        with open(CONF_FILE, 'w', encoding='utf-8') as f:
            f.write('# glappa-wache — NICHT ins Repo kopieren (enthaelt das Mail-Passwort).\n'
                    '# Werte stehen als JSON-String in "..." (so bleibt jedes Zeichen erhalten).\n')
            for k in ('WACHE_SMTP_USER', 'WACHE_SMTP_PASS', 'WACHE_SMTP_HOST',
                      'WACHE_SMTP_PORT', 'WACHE_MAIL_FROM', 'WACHE_MAIL_TO'):
                f.write(f'{k}={json.dumps(test[k], ensure_ascii=False)}\n')
    finally:
        os.umask(alt_umask)
    os.chmod(CONF_FILE, 0o600)
    print(f'\nGespeichert in {CONF_FILE} (nur fuer dich lesbar).')
    print(f'   Absender: {user}  ->  Empfaenger: {test["WACHE_MAIL_TO"]}\n')
    return test_mail()


def test_mail() -> int:
    conf = load_conf()
    if not mail_bereit(conf):
        print('Mail-Zugang unvollstaendig — erst --setup ausfuehren.')
        return 1
    try:
        sende_mail(conf, '[glappa] Testmail der Downloader-Wache',
                   'Wenn du das liest, kommen Stoerungsmeldungen des Downloaders an.\n')
        print(f'Testmail von {conf["WACHE_MAIL_FROM"] or conf["WACHE_SMTP_USER"]} an '
              f'{", ".join(empfaenger(conf))} verschickt — Posteingang (und Spam) pruefen.')
        return 0
    except Exception as e:
        print(f'Testmail ging NICHT raus: {kurz(e)}')
        h = smtp_hinweis(e, conf)
        if h:
            print(h)
        return 1


def crontab_lesen() -> list:
    p = subprocess.run(['crontab', '-l'], capture_output=True, text=True)
    return p.stdout.splitlines() if p.returncode == 0 else []


def crontab_schreiben(zeilen: list) -> None:
    subprocess.run(['crontab', '-'], input='\n'.join(zeilen) + '\n', text=True, check=True)


def install(minuten: int) -> int:
    py = sys.executable or '/usr/bin/python3'
    zeile = f'*/{minuten} * * * * {py} {SCRIPT} --cron >/dev/null 2>&1 {CRON_TAG}'
    zeilen = [z for z in crontab_lesen() if CRON_TAG not in z]
    zeilen.append(zeile)
    crontab_schreiben(zeilen)
    print(f'Eingetragen (crontab von {os.environ.get("USER", "?")}): alle {minuten} min.')
    print(f'  {zeile}')
    if not mail_bereit(load_conf()):
        print('\nACHTUNG: noch kein Mail-Zugang — jetzt "--setup" ausfuehren, sonst bleibt es beim Log.')
    print(f'Log: {LOG_FILE}')
    return 0


def uninstall() -> int:
    zeilen = crontab_lesen()
    rest = [z for z in zeilen if CRON_TAG not in z]
    if len(rest) == len(zeilen):
        print('Kein cron-Eintrag der Wache gefunden.')
        return 0
    crontab_schreiben(rest)
    print('cron-Eintrag entfernt.')
    return 0


def status() -> int:
    st = load_state()
    conf = load_conf()
    print(f'Zustand:      {st.get("status", "?")}')
    if st.get('since'):
        print(f'gestoert seit: {zeit(st["since"])}  ({st.get("last_error")})')
        print(f'gemeldet:     {"ja" if st.get("gemeldet") else "noch nicht"}'
              + (f', laeuft wieder seit {zeit(st["ok_since"])}' if st.get('ok_since') else ''))
    print(f'Mails:        ab {conf["WACHE_MELDEN_NACH_MIN"]} min Stoerung am Stueck (Bot-Check: '
          f'{conf["WACHE_BOTCHECK_MELDEN_NACH_MIN"]} min), Entwarnung nach {conf["WACHE_ENTWARNUNG_NACH_MIN"]} min, '
          f'Erinnerung alle {conf["WACHE_ERINNERUNG_H"]} h, hoechstens {conf["WACHE_MAX_MAILS_TAG"]} in 24 h')
    if st.get('last_check'):
        print(f'letzte Pruefung: {zeit(st["last_check"])}')
    if st.get('last_mail'):
        print(f'letzte Mail:     {zeit(st["last_mail"])}')
    if st.get('mail_pending'):
        print(f'Mail ausstehend: {st["mail_pending"]}')
    if mail_bereit(conf):
        print(f'Mail:         {conf["WACHE_SMTP_USER"]} -> {", ".join(empfaenger(conf))}'
              f'  (ueber {conf["WACHE_SMTP_HOST"]}:{conf["WACHE_SMTP_PORT"]})')
    else:
        print('Mail:         FEHLT (--setup)')
    cron = [z for z in crontab_lesen() if CRON_TAG in z]
    print(f'cron:         {" ".join(cron[0].split()[:5]) if cron else "nicht eingetragen (--install)"}')
    print(f'Log:          {LOG_FILE}')
    return 0


def main() -> int:
    global QUIET
    args = sys.argv[1:]
    if '--setup' in args:
        try:
            return setup()
        except (KeyboardInterrupt, EOFError):
            print('\nAbgebrochen — nichts geaendert.')
            return 130
    if '--test-mail' in args:
        return test_mail()
    if '--install' in args:
        m = 30
        for a in args:
            if a.isdigit():
                m = max(5, min(59, int(a)))
        return install(m)
    if '--uninstall' in args:
        return uninstall()
    if '--status' in args:
        return status()
    if '-h' in args or '--help' in args:
        print(__doc__)
        return 0
    QUIET = '--cron' in args

    # Nie zwei Wachgaenge gleichzeitig (ein langsamer Lauf + der naechste cron).
    import fcntl
    os.makedirs(STATE_DIR, exist_ok=True)
    lock = open(LOCK_FILE, 'w')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log('Vorheriger Wachgang laeuft noch — dieser wird ausgelassen.')
        return 0
    return wachgang(load_conf())


if __name__ == '__main__':
    sys.exit(main())
