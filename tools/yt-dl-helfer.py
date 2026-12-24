"""Raeumt den frueheren PC-Helfer des YouTube-Downloaders weg.

Am 25.12.2026 gab es auf der Seite kurz ein Programm fuer Windows, das YouTube
ueber die Leitung des Besuchers lud (tools/yt-dl-einrichten.cmd). Niemand soll
etwas herunterladen muessen, darum gibt es das nicht mehr. Wer es eingerichtet
hat, dessen Programm holt sich einmal am Tag diese Datei als seine neue Fassung.
Beim naechsten Start nimmt es sich damit selbst heraus: Autostart, Link und den
eigenen Ordner, sonst nichts. Ab Fruehjahr 2027 kann diese Datei weg."""
import os
import subprocess
import winreg

HIER = os.path.dirname(os.path.abspath(__file__))
HKCU = winreg.HKEY_CURRENT_USER
RUN  = r'Software\Microsoft\Windows\CurrentVersion\Run'
LINK = r'Software\Classes\glappa-dl'


def zeigt_hierher(pfad: str, name: str) -> bool:
    try:
        with winreg.OpenKey(HKCU, pfad) as k:
            return HIER.lower() in str(winreg.QueryValueEx(k, name)[0]).lower()
    except OSError:
        return False


if zeigt_hierher(RUN, 'GlappaDownloader'):
    with winreg.OpenKey(HKCU, RUN, 0, winreg.KEY_SET_VALUE) as k:
        winreg.DeleteValue(k, 'GlappaDownloader')
if zeigt_hierher(LINK + r'\shell\open\command', ''):
    for teil in (r'\shell\open\command', r'\shell\open', r'\shell', ''):
        winreg.DeleteKey(HKCU, LINK + teil)
if os.path.basename(HIER).startswith('GlappaDownloader'):
    # Erst wenn dieses Programm zu Ende ist, laesst Windows den Ordner los.
    subprocess.Popen(f'cmd /c ping -n 4 127.0.0.1 >nul & rmdir /s /q "{HIER}"',
                     cwd=os.path.dirname(HIER), creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print('Das Programm ist entfernt. Der Downloader braucht es nicht mehr.')
