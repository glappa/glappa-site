/* aufl.exe: die Aufloesung von Windows XP und Server 2003 einstellen (Terminal, "Aufloesung ...").
 *   aufl 2560 1440         genau diese oder die groesste, die hineinpasst
 *   aufl folgen 1416 968   die, die einen Platz dieser Groesse am besten fuellt, und ab jetzt jeder neuen folgen: legt sich dafuer in die eigenen
 *                          Dateien des Benutzers, startet beim Anmelden mit und wartet unsichtbar auf Strg+Alt+Umschalt+Buchstabe.
 *                          Neun Stellen, A bis J fuer 0 bis 9: vier Breite, vier Hoehe, eine Pruefziffer. Mehr nimmt es
 *                          von niemandem an. Keine Ziffern: Strg+Alt+Ziffer nimmt QEMU selbst, es zeigt dann seine Konsole statt Windows
 * XP versteckt alles, was der virtuelle Monitor laut seiner Beschreibung nicht kann. PruningMode 0 ist der Haken "Modi ausblenden, die von diesem
 * Monitor nicht angezeigt werden koennen": danach stehen alle Groessen auch in den Eigenschaften von Anzeige.
 * Dazu der Mauszeiger, wie ihn die Guest-Tools von VMware oder VirtualBox zeigen: Ohne Grafiktreiber malt XP ihn ins Bild, und er hinkt der Hand
 * hinterher. Solange die Seite zusieht (sie laesst das Hilfsprogramm jede Sekunde einen Punkt an COM1 schicken, zuerst ein ?), sind die Zeiger von Windows
 * durchsichtig, und welcher es gerade waere, geht als Zeile an COM1: ZEIGER <Form wie in CSS> [<Bezugspunkt x> <y> <UND-Maske> <ODER-Maske>].
 * eigen: ein Programm malt sich seinen selbst, der bleibt im Bild. weg: gerade ausgeblendet. Bleibt der Punkt aus, kommen die von Windows zurueck,
 * und damit nie zwei zu sehen sind, sagt es das (fort). Farbige gehen als <Bezugspunkt x> <y> <RRGGBBAA je Punkt>, aber nur an ein Hilfsprogramm,
 * das sie versteht (es fragt mit ! und ?) */
#include <windows.h>
#define KLASSE L"GlappaAufloesung"
#define LAUF L"Software\\Microsoft\\Windows\\CurrentVersion\\Run"
static DEVMODEW m, best, jetzt;
static DISPLAY_DEVICEW d;
static WCHAR selbst[MAX_PATH], hier[MAX_PATH + 20], zeile[MAX_PATH + 60];
static WCHAR *zahl(WCHAR *p, int *z) { while (*p && (*p < '0' || *p > '9')) p++; for (*z = 0; *p >= '0' && *p <= '9'; p++) *z = *z * 10 + *p - '0'; return p; }
/* passt: 0 die groesste, die hineinpasst; 1 die, die den Platz am besten fuellt und dabei wenig vergroessert oder verkleinert wird */
static int stelle(int b, int h, int passt)
{
	DWORD null = 0;
	int i, w = 0, bestes = -100000;
	HKEY k;
	d.cb = sizeof d;
	if (EnumDisplayDevicesW(0, 0, &d, 0) && CompareStringW(LOCALE_INVARIANT, NORM_IGNORECASE, d.DeviceKey, 18, L"\\Registry\\Machine\\", 18) == CSTR_EQUAL && !RegOpenKeyExW(HKEY_LOCAL_MACHINE, d.DeviceKey + 18, 0, KEY_SET_VALUE, &k)) RegSetValueExW(k, L"PruningMode", 0, REG_DWORD, (BYTE *)&null, 4), RegCloseKey(k);
	best.dmPelsWidth = 0;
	for (i = 0; m.dmSize = sizeof m, EnumDisplaySettingsExW(0, i, &m, 2); i++) {
		int mb = m.dmPelsWidth, mh = m.dmPelsHeight;
		if (m.dmBitsPerPel < 24 || mb < 640 || mh < 480) continue;
		if (passt) {
			int kb = b * 1000 / mb, kh = h * 1000 / mh, s = min(kb, kh), voll = s * 1000 / max(kb, kh), fern = s >= 1000 ? s - 1000 : 1000000 / max(s, 1) - 1000;
			w = voll * 100 - fern * 20;
		}
		else { if ((b && mb > b) || (h && mh > h)) continue; w = mb * mh / 100; }
		w = w * 4 + (m.dmBitsPerPel == 32);
		if (w > bestes || !best.dmPelsWidth) bestes = w, best = m;
	}
	if (!best.dmPelsWidth) return 1;
	jetzt.dmSize = sizeof jetzt;
	if (EnumDisplaySettingsW(0, ENUM_CURRENT_SETTINGS, &jetzt) && jetzt.dmPelsWidth == best.dmPelsWidth && jetzt.dmPelsHeight == best.dmPelsHeight && jetzt.dmBitsPerPel == best.dmBitsPerPel) return 0;
	best.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL;
	return ChangeDisplaySettingsW(&best, CDS_TEST) || ChangeDisplaySettingsW(&best, CDS_UPDATEREGISTRY);
}
#pragma function(memset)
#pragma function(memcpy)
void *memset(void *d, int c, size_t n) { char *p = d; while (n--) *p++ = (char)c; return d; }        /* ohne C-Bibliothek gebaut, der Compiler setzt sie aber ein */
void *memcpy(void *d, const void *s, size_t n) { char *p = d; const char *q = s; while (n--) *p++ = *q++; return d; }
#define ZEIGER 14
static const WORD zid[ZEIGER] = { 32512, 32513, 32514, 32515, 32516, 32642, 32643, 32644, 32645, 32646, 32648, 32649, 32650, 32651 };
static const char *const zform[ZEIGER] = { "default", "text", "wait", "crosshair", "default", "nwse-resize", "nesw-resize", "ew-resize", "ns-resize", "move", "not-allowed", "pointer", "progress", "help" };
static char zbild[ZEIGER][540], zfarbe[ZEIGER][8 * 1024 + 20], zsatz[8 * 1024 + 60];
static HANDLE com = INVALID_HANDLE_VALUE;
static int zan, zbunt;
/* Unser durchsichtiger Zeiger, erkennbar an seinem Bezugspunkt (13, 11). bild: seine Form dazu holen, nur schwarzweisse mit 32 x 32 (die von XP) */
static int zeigerart(HCURSOR h, char *bild)
{
	static BYTE b[256];
	ICONINFO i;
	BITMAP m;
	int k, unser;
	if (bild) *bild = 0;
	if (!h || !GetIconInfo(h, &i)) return 0;
	unser = i.xHotspot == 13 && i.yHotspot == 11;
	if (bild && !i.hbmColor && GetObjectW(i.hbmMask, sizeof m, &m) && m.bmWidth == 32 && m.bmHeight == 64 && GetBitmapBits(i.hbmMask, 256, b) == 256) {
		bild += wsprintfA(bild, " %d %d ", i.xHotspot, i.yHotspot);
		for (k = 0; k < 256; k++) { if (k == 128) *bild++ = ' '; *bild++ = "0123456789abcdef"[b[k] >> 4], *bild++ = "0123456789abcdef"[b[k] & 15]; }
		*bild = 0;
	}
	if (i.hbmMask) DeleteObject(i.hbmMask);
	if (i.hbmColor) DeleteObject(i.hbmColor);
	return unser;
}
/* Farbige, bis 32 x 32, auch mit weichen Raendern: einmal auf Schwarz und einmal auf Weiss gezeichnet, der Unterschied ist die Deckung */
static void zeigerfarbe(HCURSOR h, char *ziel)
{
	static BITMAPINFO bi = { { sizeof(BITMAPINFOHEADER), 32, -32, 1, 32 } };
	static BYTE p[2][4096];
	BYTE *q = 0;
	ICONINFO i;
	BITMAP m;
	HBITMAP b;
	HGDIOBJ alt;
	HDC z;
	int k, n, ok;
	*ziel = 0;
	if (!h || !GetIconInfo(h, &i)) return;
	ok = i.hbmColor && GetObjectW(i.hbmColor, sizeof m, &m) && m.bmWidth <= 32 && m.bmHeight <= 32 && i.xHotspot < 32 && i.yHotspot < 32;
	if (i.hbmMask) DeleteObject(i.hbmMask);
	if (i.hbmColor) DeleteObject(i.hbmColor);
	if (!ok || !(z = CreateCompatibleDC(0))) return;
	if ((b = CreateDIBSection(z, &bi, DIB_RGB_COLORS, (void **)&q, 0, 0)) != 0) {
		alt = SelectObject(z, b);
		for (k = 0; k < 2; k++) {
			for (n = 0; n < 4096; n++) q[n] = k ? 255 : 0;
			ok = ok && DrawIconEx(z, 0, 0, h, 0, 0, 0, 0, DI_NORMAL);
			GdiFlush();
			for (n = 0; n < 4096; n++) p[k][n] = q[n];
		}
		if (ok) {
			ziel += wsprintfA(ziel, " %d %d ", i.xHotspot, i.yHotspot);
			for (n = 0; n < 4096; n += 4) {
				int a = 255 - (p[1][n + 1] - p[0][n + 1]), c, w;
				if (a < 0) a = 0;
				if (a > 255) a = 255;
				for (k = 2; k >= -1; k--) {
					if (k < 0) c = a;
					else c = a ? p[0][n + k] * 255 / a : 0;
					if (c > 255) c = 255;
					for (w = 4; w >= 0; w -= 4) *ziel++ = "0123456789abcdef"[c >> w & 15];
				}
			}
			*ziel = 0;
		}
		SelectObject(z, alt), DeleteObject(b);
	}
	DeleteDC(z);
}
static void sagen(void) { DWORD n; if (com != INVALID_HANDLE_VALUE && !WriteFile(com, zsatz, lstrlenA(zsatz), &n, 0)) CloseHandle(com), com = INVALID_HANDLE_VALUE; }
static void zeiger_zurueck(void) { if (zan) zan = 0, SystemParametersInfoW(SPI_SETCURSORS, 0, 0, 0), lstrcpyA(zsatz, "ZEIGER fort\n"), sagen(); }
static void zeiger_weg(void)
{
	static BYTE und[128], oder[128];
	HCURSOR h;
	int i;
	SystemParametersInfoW(SPI_SETCURSORS, 0, 0, 0);          /* erst die echten, falls unsere noch da sind */
	for (i = 0; i < 128; i++) und[i] = 255;
	for (i = 0; i < ZEIGER; i++) zeigerart(LoadCursorW(0, MAKEINTRESOURCEW(zid[i])), zbild[i]), zeigerfarbe(LoadCursorW(0, MAKEINTRESOURCEW(zid[i])), zfarbe[i]);
	for (i = 0; i < ZEIGER; i++) if ((h = CreateCursor(0, 13, 11, 32, 32, und, oder)) != 0) SetSystemCursor(h, zid[i]);
	zan = 1;
}
static void zeiger_takt(void)
{
	static DWORD punkt, gesagt, geprueft, versucht, frist = 20000;
	static int alt = -9, runde, unser;
	static HCURSOR vorher;
	CURSORINFO c;
	DWORD n, t = GetTickCount();
	BYTE b[32];
	int i;
	if (com == INVALID_HANDLE_VALUE) {
		COMMTIMEOUTS f = { MAXDWORD, 0, 0, 0, 400 };
		DCB d;
		if (versucht && t - versucht < 15000) return;
		versucht = t | 1;
		com = CreateFileW(L"COM1", GENERIC_READ | GENERIC_WRITE, 0, 0, OPEN_EXISTING, 0, 0);
		if (com == INVALID_HANDLE_VALUE) return;
		for (i = 0; i < (int)sizeof d; i++) ((char *)&d)[i] = 0;
		d.DCBlength = sizeof d, GetCommState(com, &d), d.BaudRate = 115200, d.ByteSize = 8, d.Parity = NOPARITY, d.StopBits = ONESTOPBIT, d.fBinary = 1, d.fOutxCtsFlow = d.fOutxDsrFlow = d.fOutX = d.fInX = 0;
		SetCommState(com, &d), SetCommTimeouts(com, &f), SetupComm(com, 256, 4096);
	}
	if (++runde % 4 == 0 && ReadFile(com, b, 32, &n, 0) && n) {
		/* Die serielle Schnittstelle von XP gibt erst weiter, wenn 14 Zeichen da sind. Das Hilfsprogramm schickt darum ab Fassung 37 jede Sekunde 16.
		   Von einem aelteren kommt nur eins: dann so lange warten, bis 14 beisammen sein muessen, sonst kaeme der gemalte zwischendurch zurueck */
		if (punkt && t - punkt > 300) frist = t - punkt < 3000 ? 4000 : 20000;
		punkt = b[n - 1] == '.' || b[n - 1] == '?' ? t | 1 : 0;
		for (i = 0; i < (int)n; i++) if (b[i] == '?') alt = -9; else if (b[i] == '!') zbunt = 1, alt = -9;
	}
	if (!punkt || t - punkt > frist) { punkt = 0, alt = -9, zeiger_zurueck(); return; }
	if (!zan || t - geprueft > 1000 && (geprueft = t, vorher = 0, !zeigerart(LoadCursorW(0, MAKEINTRESOURCEW(zid[0])), 0))) zeiger_weg(), alt = -9, vorher = 0;      /* anderes Design gewaehlt: Windows hat seine neu geladen */
	c.cbSize = sizeof c;
	if (!GetCursorInfo(&c)) return;          /* der gesicherte Desktop (Strg+Alt+Entf) */
	if (!(c.flags & CURSOR_SHOWING)) i = -1;
	else for (i = 0; i < ZEIGER && LoadCursorW(0, MAKEINTRESOURCEW(zid[i])) != c.hCursor; i++);
	/* bewegte Zeiger (.ani) laesst XP so nicht ersetzen: was es noch selbst malt, zeigt die Seite nicht auch noch */
	if (c.hCursor != vorher) vorher = c.hCursor, unser = zeigerart(c.hCursor, 0);
	if (i >= 0 && !unser) i = ZEIGER;
	if (i == alt && t - gesagt < 10000) return;
	alt = i, gesagt = t;
	wsprintfA(zsatz, "ZEIGER %s", i < 0 ? "weg" : i < ZEIGER ? zform[i] : "eigen");
	if (i >= 0 && i < ZEIGER) lstrcatA(zsatz, zbunt && zfarbe[i][0] ? zfarbe[i] : zbild[i]);
	lstrcatA(zsatz, "\n"), sagen();
}
static LRESULT CALLBACK proc(HWND w, UINT n, WPARAM wp, LPARAM lp)
{
	static int z[9], da;
	static DWORD zuletzt;
	if (n == WM_TIMER) { zeiger_takt(); return 0; }
	if (n == WM_ENDSESSION && wp) zeiger_zurueck();
	if (n == WM_HOTKEY) {
		if (GetTickCount() - zuletzt > 1500) da = 0;
		zuletzt = GetTickCount(), z[da++] = (int)wp;
		if (da == 9) {
			int i, s = 0;
			for (da = i = 0; i < 8; i++) s += z[i] * (i + 1);
			if (s % 10 == z[8]) stelle(z[0] * 1000 + z[1] * 100 + z[2] * 10 + z[3], z[4] * 1000 + z[5] * 100 + z[6] * 10 + z[7], 1);
		}
		return 0;
	}
	if (n == WM_CLOSE) { DestroyWindow(w); return 0; }
	if (n == WM_DESTROY) { zeiger_zurueck(), PostQuitMessage(0); return 0; }
	return DefWindowProcW(w, n, wp, lp);
}
static void wache_weg(void) { HWND w; int i; for (i = 0; i < 30 && (w = FindWindowW(KLASSE, 0)) != 0; i++) PostMessageW(w, WM_CLOSE, 0, 0), Sleep(100); }
static void wache(void)
{
	static WNDCLASSW k;
	HWND w;
	MSG n;
	int i;
	if (FindWindowW(KLASSE, 0)) return;
	k.lpfnWndProc = proc, k.hInstance = GetModuleHandleW(0), k.lpszClassName = KLASSE;
	if (!RegisterClassW(&k) || !(w = CreateWindowExW(WS_EX_TOOLWINDOW, KLASSE, L"", WS_POPUP, 0, 0, 0, 0, 0, 0, k.hInstance, 0))) return;
	for (i = 0; i < 10; i++) RegisterHotKey(w, i, MOD_CONTROL | MOD_ALT | MOD_SHIFT, 'A' + i);
	SetTimer(w, 1, 15, 0);
	SetProcessWorkingSetSize(GetCurrentProcess(), (SIZE_T)-1, (SIZE_T)-1);
	while (GetMessageW(&n, 0, 0, 0) > 0) DispatchMessageW(&n);
}
void __stdcall start(void)
{
	WCHAR *p = GetCommandLineW();
	int b = 0, h = 0, r;
	HKEY k;
	static STARTUPINFOW s;
	static PROCESS_INFORMATION q;
	s.cb = sizeof s;
	if (*p == '"') { for (p++; *p && *p != '"'; p++); if (*p) p++; } else while (*p && *p != ' ') p++;
	while (*p == ' ') p++;
	if (*p == 'w') { wache(); ExitProcess(0); }
	r = *p == 'f', zahl(zahl(p, &b), &h);
	wache_weg();
	RegCreateKeyExW(HKEY_CURRENT_USER, LAUF, 0, 0, 0, KEY_SET_VALUE, 0, &k, 0);
	if (!r) { RegDeleteValueW(k, L"Aufloesung"), RegCloseKey(k); ExitProcess(stelle(b, h, 0)); }
	GetModuleFileNameW(0, selbst, MAX_PATH), ExpandEnvironmentStringsW(L"%APPDATA%\\aufl.exe", hier, MAX_PATH);
	if (lstrcmpiW(selbst, hier)) SetFileAttributesW(hier, FILE_ATTRIBUTE_NORMAL), CopyFileW(selbst, hier, FALSE), SetFileAttributesW(hier, FILE_ATTRIBUTE_NORMAL);
	wsprintfW(zeile, L"\"%s\" wache", hier), RegSetValueExW(k, L"Aufloesung", 0, REG_SZ, (BYTE *)zeile, (lstrlenW(zeile) + 1) * 2), RegCloseKey(k);
	if (CreateProcessW(0, zeile, 0, 0, FALSE, 0, 0, 0, &s, &q)) CloseHandle(q.hThread), CloseHandle(q.hProcess);
	ExitProcess(stelle(b, h, 1));
}
