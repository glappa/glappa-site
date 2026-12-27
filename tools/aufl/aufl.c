/* aufl.exe: die Aufloesung von Windows XP und Server 2003 einstellen (Terminal, "Aufloesung ...").
 *   aufl 2560 1440         genau diese oder die groesste, die hineinpasst
 *   aufl folgen 1416 968   die, die einen Platz dieser Groesse am besten fuellt, und ab jetzt jeder neuen folgen: legt sich dafuer in die eigenen
 *                          Dateien des Benutzers, startet beim Anmelden mit und wartet unsichtbar auf Strg+Alt+Umschalt+Buchstabe.
 *                          Neun Stellen, A bis J fuer 0 bis 9: vier Breite, vier Hoehe, eine Pruefziffer. Mehr nimmt es
 *                          von niemandem an. Keine Ziffern: Strg+Alt+Ziffer nimmt QEMU selbst, es zeigt dann seine Konsole statt Windows
 * XP versteckt alles, was der virtuelle Monitor laut seiner Beschreibung nicht kann. PruningMode 0 ist der Haken "Modi ausblenden, die von diesem
 * Monitor nicht angezeigt werden koennen": danach stehen alle Groessen auch in den Eigenschaften von Anzeige */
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
static LRESULT CALLBACK proc(HWND w, UINT n, WPARAM wp, LPARAM lp)
{
	static int z[9], da;
	static DWORD zuletzt;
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
	if (n == WM_DESTROY) { PostQuitMessage(0); return 0; }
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
