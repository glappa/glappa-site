"""Zweitkonto fuer den YouTube-Downloader: einmal anmelden, einmal einfuegen.

YouTube verlangt vom Server zeitweise eine Anmeldung. Dieses Skript oeffnet am
Windows-PC ein eigenes, leeres Firefox-Fenster. Dort meldet man sich mit dem
ZWEITKONTO an (nie mit dem Hauptkonto, YouTube kann es sperren) und macht das
Fenster zu. Danach liegt eine fertige Zeile in der Zwischenablage, die man im
VPS-Terminal einfuegt. Den Rest macht scripts/zweitkonto.sh.

    python scripts/zweitkonto.py

Weitergegeben werden nur die Cookies von youtube.com aus diesem Fenster, nicht
die von Google und nichts aus dem normalen Firefox. Das Profil wird danach
geloescht: YouTube erneuert Cookies nur in offenen Fenstern, und so bleiben die
auf dem Server gueltig (empfiehlt auch das Wiki von yt-dlp)."""
import base64
import ctypes
import glob
import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

ANMELDEN = ('https://accounts.google.com/ServiceLogin?service=youtube&hl=de&continue='
            'https%3A%2F%2Fwww.youtube.com%2Fsignin%3Faction_handle_signin%3Dtrue%26app%3Ddesktop%26next%3D%252F')
EINSTELLUNGEN = '''user_pref("browser.aboutwelcome.enabled", false);
user_pref("browser.shell.checkDefaultBrowser", false);
user_pref("browser.startup.homepage_override.mstone", "ignore");
user_pref("browser.warnOnQuit", false);
user_pref("datareporting.policy.dataSubmissionEnabled", false);
user_pref("signon.rememberSignons", false);
user_pref("termsofuse.bypassNotification", true);
'''
LEEREN_NACH = 600       # Sekunden, dann ist die Zeile wieder aus der Zwischenablage


def firefox() -> str:
    for basis in ('ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
        pfad = os.path.join(os.environ.get(basis, ''), 'Mozilla Firefox', 'firefox.exe')
        if os.path.isfile(pfad):
            return pfad
    raise SystemExit('Firefox ist nicht installiert.')


def cookies(profil: str) -> list:
    """Die Cookies von youtube.com als Zeilen im Netscape-Format."""
    db = sqlite3.connect(os.path.join(profil, 'cookies.sqlite'))
    try:
        reihen = db.execute("SELECT host, path, isSecure, expiry, name, value FROM moz_cookies "
                            "WHERE host = 'youtube.com' OR host LIKE '%.youtube.com'").fetchall()
    finally:
        db.close()
    zeilen = []
    for host, pfad, sicher, ende, name, wert in reihen:
        if ende > 10 ** 11:             # neuere Firefox zaehlen Millisekunden
            ende //= 1000
        zeilen.append('\t'.join((host, 'TRUE' if host.startswith('.') else 'FALSE', pfad,
                                 'TRUE' if sicher else 'FALSE', str(ende), name, wert)))
    return zeilen


def anmelden() -> list:
    profil = tempfile.mkdtemp(prefix='yt-zweitkonto-')
    try:
        with open(os.path.join(profil, 'user.js'), 'w', encoding='utf-8') as fh:
            fh.write(EINSTELLUNGEN)
        subprocess.run([firefox(), '-no-remote', '-wait-for-browser', '-profile', profil, ANMELDEN])
        return cookies(profil) if glob.glob(os.path.join(profil, 'cookies.sqlite')) else []
    finally:
        for _ in range(20):             # Firefox laesst die Dateien erst nach und nach los
            shutil.rmtree(profil, ignore_errors=True)
            if not os.path.exists(profil):
                break
            time.sleep(0.5)
        else:
            print(f'Bitte von Hand loeschen: {profil}')


def zwischenablage(text: str) -> int:
    """Legt text hinein und gibt die Nummer dieses Stands zurueck. Der Verlauf
    (Win+V) und andere Geraete bekommen ihn nicht zu sehen."""
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    k.GlobalAlloc.restype = k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalAlloc.argtypes = ctypes.c_uint, ctypes.c_size_t
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = (ctypes.c_void_p,)
    u.SetClipboardData.argtypes = ctypes.c_uint, ctypes.c_void_p
    u.SetClipboardData.restype = ctypes.c_void_p

    def lege(art: int, daten: bytes) -> None:
        h = k.GlobalAlloc(2, len(daten))
        ctypes.memmove(k.GlobalLock(h), daten, len(daten))
        k.GlobalUnlock(h)
        if not u.SetClipboardData(art, h):
            raise SystemExit('Die Zwischenablage nimmt die Zeile nicht an.')

    for _ in range(50):
        if u.OpenClipboard(None):
            break
        time.sleep(0.1)
    else:
        raise SystemExit('Die Zwischenablage ist gerade von einem anderen Programm belegt.')
    try:
        u.EmptyClipboard()
        if text:
            for name in ('ExcludeClipboardContentFromMonitorProcessing',
                         'CanIncludeInClipboardHistory', 'CanUploadToCloudClipboard'):
                lege(u.RegisterClipboardFormatW(name), bytes(4))
            lege(13, (text + '\0').encode('utf-16-le'))
    finally:
        u.CloseClipboard()
    return u.GetClipboardSequenceNumber()


def main() -> None:
    print('Melde dich im neuen Firefox-Fenster mit dem ZWEITKONTO an.\n'
          'Wenn du die YouTube-Startseite siehst, mach das Fenster zu.', flush=True)
    zeilen = anmelden()
    if not any('\tLOGIN_INFO\t' in z for z in zeilen):
        raise SystemExit('Da war noch keine Anmeldung bei YouTube. Starte das Skript nochmal und '
                         'mach das Fenster erst zu, wenn YouTube dein Zweitkonto zeigt.')
    datei = '# Netscape HTTP Cookie File\n' + '\n'.join(zeilen) + '\n'
    paket = base64.b64encode(gzip.compress(datei.encode())).decode()
    # Leerzeichen davor: So merkt sich die Bash die Zeile nicht im Verlauf.
    stand = zwischenablage(f' echo {paket} | bash ~/glappa-site/scripts/zweitkonto.sh')
    print(f'\nFertig. Jetzt im VPS-Terminal einfuegen (Rechtsklick) und Enter druecken. Die Zeile liegt noch '
          f'{LEEREN_NACH // 60} Minuten in der Zwischenablage.', flush=True)
    ende = time.time() + LEEREN_NACH
    while time.time() < ende:
        time.sleep(1)
        if ctypes.windll.user32.GetClipboardSequenceNumber() != stand:
            return                      # der User hat laengst etwas anderes kopiert
    zwischenablage('')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    main()
