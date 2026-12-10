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
  * Stoerung: erst wenn auch ein zweiter Durchlauf 90 s spaeter scheitert
    (der Watchdog startet den Container manchmal gerade neu).
  * Erinnerung: alle WACHE_ERINNERUNG_H Stunden (Vorgabe 12), solange es hakt.
  * Entwarnung: sobald es wieder laeuft, mit der Dauer der Stoerung.
Ging eine Mail nicht raus, versucht der naechste Lauf es erneut.

── Einstellungen ─────────────────────────────────────────────────────
Stehen in ~/.config/glappa-wache.env (legt --setup an, Rechte 600) —
ABSICHTLICH ausserhalb des Repos: das Repo ist oeffentlich, Adresse und
Passwort gehoeren nie auf GitHub. Umgebungsvariablen gehen vor (zum Testen).

  WACHE_MAIL_TO       Empfaenger
  WACHE_SMTP_HOST     smtp.gmail.com
  WACHE_SMTP_PORT     587 (STARTTLS) oder 465 (SSL)
  WACHE_SMTP_USER     Absender-Konto
  WACHE_SMTP_PASS     bei Gmail ein App-Passwort, NICHT das Kontopasswort
  WACHE_MAIL_FROM     Vorgabe: WACHE_SMTP_USER
  WACHE_URL           https://127.0.0.1:8080  (Funktionstest, lokal)
  WACHE_PUBLIC_URL    https://home.glappa.de:8080  (Erreichbarkeit + Zertifikat)
  WACHE_TESTVIDEO     https://www.youtube.com/watch?v=jNQXAC9IVRw
  WACHE_ERINNERUNG_H  12
  WACHE_NACHPRUEFEN_S 90   (0 = sofort melden)
  WACHE_CONTAINER     glappa

Nur Python-Bordmittel — auf dem VPS muss nichts installiert werden.
"""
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
    'WACHE_ERINNERUNG_H': '12',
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
                if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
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


def sende_mail(conf: dict, betreff: str, text: str) -> None:
    msg = EmailMessage()
    msg['Subject'] = betreff
    msg['From'] = conf['WACHE_MAIL_FROM'] or conf['WACHE_SMTP_USER']
    msg['To'] = conf['WACHE_MAIL_TO']
    msg['Date'] = formatdate(localtime=True)
    msg['Message-ID'] = make_msgid(domain='glappa-wache.local')
    # quoted-printable: kommt auch durch Mailserver ohne 8BITMIME heil an
    msg.set_content(text + '\n\n-- \nglappa-wache auf ' + socket.gethostname()
                    + ' (scripts/downloader-wache.py)\n', cte='quoted-printable')
    host, port = conf['WACHE_SMTP_HOST'], int(conf['WACHE_SMTP_PORT'] or 587)
    ctx = ssl.create_default_context()
    if port == 465:
        s = smtplib.SMTP_SSL(host, port, timeout=30, context=ctx)
    else:
        s = smtplib.SMTP(host, port, timeout=30)
    try:
        s.ehlo()
        if port != 465 and os.environ.get('WACHE_SMTP_PLAIN') != '1':
            s.starttls(context=ctx)
            s.ehlo()
        if conf['WACHE_SMTP_PASS'] and os.environ.get('WACHE_SMTP_PLAIN') != '1':
            s.login(conf['WACHE_SMTP_USER'], conf['WACHE_SMTP_PASS'])
        s.send_message(msg)
    finally:
        try:
            s.quit()
        except Exception:
            pass


def versuche_mail(conf: dict, st: dict, betreff: str, text: str) -> bool:
    if not mail_bereit(conf):
        log('KEINE MAIL: Mail-Zugang fehlt — einmal "python3 scripts/downloader-wache.py --setup" ausfuehren.')
        return False
    try:
        sende_mail(conf, betreff, text)
        log(f'Mail verschickt: {betreff}')
        st['last_mail'] = time.time()
        return True
    except Exception as e:
        log(f'Mail ging NICHT raus ({kurz(e)}) — naechster Lauf versucht es wieder.')
        return False


# ── Ein Wachgang ───────────────────────────────────────────────────
def wachgang(conf: dict) -> int:
    st = load_state()
    now = time.time()
    erg = durchlauf(conf)
    nach = int(conf['WACHE_NACHPRUEFEN_S'] or 0)
    if not erg['ok'] and nach > 0:
        log(f'Auffaellig, pruefe in {nach} s nochmal: ' + ' | '.join(erg['probleme']))
        time.sleep(nach)
        erg = durchlauf(conf)
    now = time.time()
    st['last_check'] = now

    if erg['ok']:
        log('OK. ' + ' '.join(erg['info']))
        if st.get('status') == 'fail':
            # Eckdaten der Stoerung festhalten: geht die Entwarnung jetzt
            # nicht raus, schickt sie der naechste Lauf mit denselben Daten.
            st['ausfall'] = {'von': st.get('since') or now, 'bis': now,
                             'fehler': st.get('last_error') or '?'}
            st['mail_pending'] = 'ok'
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
        st.update(status='ok', since=None, last_error=None)
        save_state(st)
        return 0

    fehltext = ' | '.join(erg['probleme'])
    log('STOERUNG: ' + fehltext)
    neu = st.get('status') != 'fail'
    if neu:
        st.update(status='fail', since=now, last_alarm=None)
    st['last_error'] = fehltext
    faellig = (neu or st.get('mail_pending') == 'fail'
               or now - (st.get('last_alarm') or 0) >= float(conf['WACHE_ERINNERUNG_H']) * 3600)
    if faellig:
        art = 'gestoert' if neu or not st.get('last_alarm') else 'immer noch gestoert'
        text = (f'Der Downloader ({conf["WACHE_PUBLIC_URL"] or conf["WACHE_URL"]}) ist {art}.\n\n'
                f'Seit: {zeit(st["since"])} (Dauer bisher {dauer(now - st["since"])})\n'
                f'Geprueft: {zeit(now)} — zweimal im Abstand von {nach} s\n\n'
                'Was nicht geht:\n' + '\n'.join('  * ' + p for p in erg['probleme']) + '\n\n'
                'Was hilft:\n' + ratschlag(erg['probleme']) + '\n\n'
                + (f'/healthz: {json.dumps(erg["puls"])}\n' if erg['puls'] else '')
                + docker_infos(conf))
        kurztitel = re.sub(r'\s+', ' ', erg['probleme'][0])[:70]
        if versuche_mail(conf, st, f'[glappa] Downloader {art}: {kurztitel}', text):
            st['last_alarm'] = now
            st['mail_pending'] = None
        else:
            st['mail_pending'] = 'fail'
    save_state(st)
    return 1


# ── Einrichtung ────────────────────────────────────────────────────
def setup() -> int:
    import getpass
    conf = load_conf()
    print('Mail-Zugang fuer die Downloader-Wache. Enter = Wert in [Klammern].')
    print('Gmail: Konto braucht 2-Faktor-Anmeldung, dann ein App-Passwort anlegen unter')
    print('       https://myaccount.google.com/apppasswords  (16 Zeichen, Leerzeichen egal)\n')

    def frage(k, text, geheim=False):
        alt = conf.get(k, '')
        zeig = ('*' * 8 if alt else '') if geheim else alt
        prompt = f'{text} [{zeig}]: '
        v = getpass.getpass(prompt) if geheim else input(prompt)
        v = v.strip()
        if geheim:
            v = v.replace(' ', '')
        return v or alt

    conf['WACHE_MAIL_TO'] = frage('WACHE_MAIL_TO', 'Benachrichtigung an (Mail-Adresse)')
    conf['WACHE_SMTP_HOST'] = frage('WACHE_SMTP_HOST', 'SMTP-Server')
    conf['WACHE_SMTP_PORT'] = frage('WACHE_SMTP_PORT', 'SMTP-Port (587 oder 465)')
    if not conf.get('WACHE_SMTP_USER'):
        conf['WACHE_SMTP_USER'] = conf['WACHE_MAIL_TO']
    conf['WACHE_SMTP_USER'] = frage('WACHE_SMTP_USER', 'Absender-Konto (Login)')
    conf['WACHE_SMTP_PASS'] = frage('WACHE_SMTP_PASS', 'Passwort / App-Passwort', geheim=True)
    conf['WACHE_MAIL_FROM'] = conf['WACHE_SMTP_USER']

    os.makedirs(os.path.dirname(CONF_FILE), exist_ok=True)
    alt_umask = os.umask(0o077)
    try:
        with open(CONF_FILE, 'w', encoding='utf-8') as f:
            f.write('# glappa-wache — NICHT ins Repo kopieren (enthaelt das Mail-Passwort)\n')
            for k in ('WACHE_MAIL_TO', 'WACHE_SMTP_HOST', 'WACHE_SMTP_PORT',
                      'WACHE_SMTP_USER', 'WACHE_SMTP_PASS', 'WACHE_MAIL_FROM'):
                f.write(f'{k}={conf[k]}\n')
    finally:
        os.umask(alt_umask)
    os.chmod(CONF_FILE, 0o600)
    print(f'\nGespeichert in {CONF_FILE} (nur fuer dich lesbar).')
    return test_mail()


def test_mail() -> int:
    conf = load_conf()
    if not mail_bereit(conf):
        print('Mail-Zugang unvollstaendig — erst --setup ausfuehren.')
        return 1
    try:
        sende_mail(conf, '[glappa] Testmail der Downloader-Wache',
                   'Wenn du das liest, kommen Stoerungsmeldungen des Downloaders an.\n')
        print(f'Testmail an {conf["WACHE_MAIL_TO"]} verschickt — Posteingang (und Spam) pruefen.')
        return 0
    except Exception as e:
        print(f'Testmail ging NICHT raus: {kurz(e)}')
        if 'gmail' in conf['WACHE_SMTP_HOST'] and 'auth' in str(e).lower() + kurz(e).lower():
            print('Bei Gmail heisst das fast immer: App-Passwort statt Kontopasswort verwenden.')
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
    if st.get('last_check'):
        print(f'letzte Pruefung: {zeit(st["last_check"])}')
    if st.get('last_mail'):
        print(f'letzte Mail:     {zeit(st["last_mail"])}')
    if st.get('mail_pending'):
        print(f'Mail ausstehend: {st["mail_pending"]}')
    print(f'Mail-Zugang:  {"eingerichtet → " + conf["WACHE_MAIL_TO"] if mail_bereit(conf) else "FEHLT (--setup)"}')
    cron = [z for z in crontab_lesen() if CRON_TAG in z]
    print(f'cron:         {" ".join(cron[0].split()[:5]) if cron else "nicht eingetragen (--install)"}')
    print(f'Log:          {LOG_FILE}')
    return 0


def main() -> int:
    global QUIET
    args = sys.argv[1:]
    if '--setup' in args:
        return setup()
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
