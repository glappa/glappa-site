#!/usr/bin/env python3
"""Die Konsole von Wine spricht wie die von Windows XP: cmdtext.py cmd.exe ZIEL [de] (64 oder 32 Bit).
Wine hat die Zeilen von "dir" fest auf Englisch im Programm und fasst einige Meldungen anders. Die neuen Zeilen kommen in den freien
Platz am Ende von .rdata, die Verweise darauf werden umgestellt. Findet das Skript etwas nicht, bricht es ab."""
import struct, sys

de = 'de' in sys.argv[3:]                                                # nur "dir" gibt es je Datei in einer Sprache, die Meldungen in beiden
d = bytearray(open(sys.argv[1], 'rb').read())
pe = struct.unpack_from('<I', d, 60)[0]
n, og = struct.unpack_from('<H', d, pe + 6)[0], struct.unpack_from('<H', d, pe + 20)[0]
weit = struct.unpack_from('<H', d, pe + 24)[0] == 0x20b
basis = struct.unpack_from('<Q', d, pe + 24 + 24)[0] if weit else struct.unpack_from('<I', d, pe + 24 + 28)[0]
S = {}
for i in range(n):
    o = pe + 24 + og + i * 40
    S[bytes(d[o:o + 8]).rstrip(b'\0').decode()] = [o, *struct.unpack_from('<IIII', d, o + 8)]      # Kopf, vgroesse, rva, rgroesse, ort

class Platz:
    """Der Rest der letzten Seite eines Abschnitts"""
    def __init__(self, name):
        self.o, self.v, self.rva, self.r, self.ort = S[name]
        self.p = self.v + 15 & ~15
    def lege(self, b):
        a = self.p
        assert a + len(b) <= self.r and not any(d[self.ort + a:self.ort + a + len(b)]), 'kein Platz'
        d[self.ort + a:self.ort + a + len(b)] = b
        self.p = a + len(b) + 7 & ~7
        struct.pack_into('<I', d, self.o + 8, self.r)
        return self.rva + a

# ── die festen Zeilen von dir ──
DIR = {
    '\n     Total files listed:\n%1!8d! files%2!25s! bytes\n': '\n     Anzahl der angezeigten Dateien:\n%1!16d! Datei(en) %2!14s! Bytes\n',
    '%1!8d! directories %2!18s! bytes free\n\n': '%1!16d! Verzeichnis(se), %2!14s! Bytes frei\n',
    ' %1!18s! bytes free\n\n': ' %1!14s! Bytes frei\n',
    'Directory of %1\n\n': ' Verzeichnis von %1\n\n',
    '       1 file %1!25s! bytes\n': '               1 Datei(en) %1!14s! Bytes\n',
    '%1!8d! files %2!24s! bytes\n': '%1!16d! Datei(en) %2!14s! Bytes\n',
    '%1!8d! directory         ': '               %1!d! Verzeichnis(se),',
    '%1!8d! directories': '%1!16d! Verzeichnis(se),',
}
if not de:
    DIR = dict(zip(DIR, ('\n     Total Files Listed:\n%1!16d! File(s) %2!14s! bytes\n', '%1!16d! Dir(s) %2!15s! bytes free\n', '%1!15s! bytes free\n', ' Directory of %1\n\n',
                         '               1 File(s) %1!14s! bytes\n', '%1!16d! File(s) %2!14s! bytes\n', '%1!16d! Dir(s) ', '%1!16d! Dir(s) ')))
_, tv, trva, tr, tort = S['.text']
_, rv, rrva, rr, rort = S['.rdata']
frei = Platz('.rdata')
for alt, neu in DIR.items():
    b = alt.encode('utf-16-le') + b'\0\0'
    p = d.find(b, rort, rort + rv)
    assert p >= 0, alt
    ziel, wohin, zahl = rrva + p - rort, frei.lege(neu.encode('utf-16-le') + b'\0\0'), 0
    if weit:                                                            # lea reg,[rip+x]
        for i in range(tort, tort + tv - 7):
            if d[i] in (0x48, 0x4c) and d[i + 1] == 0x8d and d[i + 2] & 0xc7 == 5 and trva + i - tort + 7 + struct.unpack_from('<i', d, i + 3)[0] == ziel:
                struct.pack_into('<i', d, i + 3, wohin - (trva + i - tort + 7)); zahl += 1
    else:                                                               # die Adresse selbst, ihr Eintrag in .reloc bleibt gueltig
        w, i = struct.pack('<I', basis + ziel), tort
        while (i := d.find(w, i, tort + tv)) >= 0:
            struct.pack_into('<I', d, i, basis + wohin); zahl += 1; i += 4
    assert zahl, 'kein Verweis: ' + alt

# ── 1.234 statt 1,234 ──
m = bytes.fromhex('ba2c0000004883c10266418912' if weit else 'ba2c00000083c102668910')
assert d.count(m) == 1
if de: d[d.find(m) + 1] = 0x2e

# ── die uebrigen Meldungen: Zeichenfolgen auf Deutsch ──
TEXT = {
    1004: 'Dateizuordnung für die Erweiterung %1 nicht gefunden.\n',
    1005: 'Dateityp "%1" nicht gefunden, oder diesem Dateityp wurde kein Öffnen-Befehl\nzugeordnet.\n',
    1010: 'Syntaxfehler.\n', 1011: 'Syntaxfehler.\n',
    1012: 'Die Datei "%1" kann nicht gefunden werden.\n',
    1014: 'Das Sprungziel wurde nicht gefunden.\n',
    1015: 'Aktuelles Datum: %1\n', 1016: 'Aktuelle Zeit: %1\n',
    1017: 'Geben Sie das neue Datum ein: (TT-MM-JJ) ',
    1019: 'Die Umgebungsvariable "%1" ist nicht definiert.\n',
    1020: 'Die Datei "%1" konnte nicht geöffnet werden.\n',
    1021: 'Ungültiger Versuch, ein Sprungziel außerhalb einer Batchdatei aufzurufen.\n',
    1024: 'ECHO ist %1.\n', 1025: 'VERIFY ist %1.\n', 1026: 'Geben Sie ON oder OFF an.\n',
    1027: 'Es wurde ein falscher Parameter\nfür den Befehl angegeben.\n',
    1028: ' Volumeseriennummer: %1!04X!-%2!04X!\n\n',
    1029: 'Volumebezeichnung (11 Zeichen, EINGABETASTE für keine)? ',
    1031: 'Drücken Sie eine beliebige Taste . . . ',
    1032: 'Eingabeaufforderung',
    1036: ' Volume in Laufwerk %1!c!: ist %2\n', 1037: ' Volume in Laufwerk %1!c!: hat keine Bezeichnung.\n',
    1038: ' (Ja/Nein): ', 1039: ' (Ja/Nein/Alle): ',
    1040: 'Der Befehl "%1" ist entweder falsch geschrieben oder\nkonnte nicht gefunden werden.\n',
    1047: '"%1" kann syntaktisch an dieser Stelle nicht verarbeitet werden.\n', 1048: 'Zeilenende', 1049: 'Dateiende',
}
EN = {
    1004: 'File association not found for extension %1\n',
    1005: 'File type "%1" not found or no open command associated with it.\n',
    1010: 'The syntax of the command is incorrect.\n', 1011: 'The syntax of the command is incorrect.\n',
    1012: 'The system cannot find the file specified.\n',
    1014: 'The system cannot find the batch label specified.\n',
    1015: 'The current date is: %1\n', 1016: 'The current time is: %1\n',
    1017: 'Enter the new date: (mm-dd-yy) ',
    1019: 'Environment variable %1 not defined\n',
    1024: 'ECHO is %1.\n', 1025: 'VERIFY is %1.\n',
    1028: ' Volume Serial Number is %1!04X!-%2!04X!\n\n',
    1029: 'Volume label (11 characters, ENTER for none)? ',
    1031: 'Press any key to continue . . . ',
    1032: 'Command Prompt',
    1036: ' Volume in drive %1!c! is %2\n', 1037: ' Volume in drive %1!c! has no label.\n',
    1040: "'%1' is not recognized as an internal or external command,\noperable program or batch file.\n",
    1047: '%1 was unexpected at this time.\n',
}
_, _, srva, _, sort = S['.rsrc']
def ein(p):
    a, c = struct.unpack_from('<HH', d, sort + p + 12)
    return [struct.unpack_from('<II', d, sort + p + 16 + i * 8) for i in range(a + c)]
fertig, weg = {7: set(), 9: set()}, set()
fremd = [(*struct.unpack_from('<II', d, sort + z)[::-1], z) for t, x in ein(0) if t == 6 for k, y in ein(x & 0x7fffffff) for l, z in ein(y & 0x7fffffff) if l & 0x3ff not in (7, 9)]
for t, x in ein(0):
    for k, y in (ein(x & 0x7fffffff) if t == 6 else ()):
        for l, z in ein(y & 0x7fffffff):
            ids = range((k - 1) * 16, k * 16)
            spr = l & 0x3ff
            if spr not in (7, 9) or l >> 10 > 1:
                continue
            text = TEXT if spr == 7 else EN
            rva, gr = struct.unpack_from('<II', d, sort + z)
            p, neu = rva - srva + sort, b''
            for i in ids:
                m = struct.unpack_from('<H', d, p)[0]
                s = d[p + 2:p + 2 + m * 2].decode('utf-16-le'); p += 2 + m * 2
                if i in text:
                    assert s, i
                    s = text[i]; fertig[spr].add(i)
                if s.startswith('Microsoft Windows %1'): s = 'Microsoft Windows XP [Version 5.1.2600]\n'; fertig[spr].add('ver')
                s = s.replace('hat keine Funktion in Wine', 'hat hier keine Funktion')
                neu += struct.pack('<H', len(s)) + s.encode('utf-16-le')
            if len(neu) <= gr and neu == d[rva - srva + sort:rva - srva + sort + len(neu)]:
                continue
            if len(neu) <= gr:
                d[rva - srva + sort:rva - srva + sort + gr] = neu.ljust(gr, b'\0')
            else:                                                       # zu lang: in den Platz einer anderen Sprache, die hier keiner braucht
                gr, rva, o = min((g, r, w) for g, r, w in fremd if g >= len(neu) and w not in weg)
                weg.add(o); struct.pack_into('<II', d, sort + o, rva, len(neu))
                d[rva - srva + sort:rva - srva + sort + gr] = neu.ljust(gr, b'\0')
            struct.pack_into('<II', d, sort + z, rva, len(neu))
assert fertig[7] == set(TEXT) | {'ver'} and fertig[9] == set(EN) | {'ver'}, (set(TEXT) - fertig[7], set(EN) - fertig[9])
struct.pack_into('<I', d, pe + 24 + 64, 0)                              # Pruefsumme: braucht nur Windows selbst
open(sys.argv[2], 'wb').write(d)
print('ok')
