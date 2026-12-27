/* aufl.exe: stellt die Aufloesung von Windows XP ein.  aufl 2560 1440: genau diese oder die groesste, die hineinpasst; ohne Angabe die groesste mit voller Farbe.
 * XP versteckt alles, was der virtuelle Monitor laut seiner Beschreibung nicht kann. PruningMode 0 ist der Haken "Modi ausblenden, die von diesem Monitor
 * nicht angezeigt werden koennen": danach stehen alle Groessen auch in den Eigenschaften von Anzeige */
#include <windows.h>
static DEVMODEW m, best;
static DISPLAY_DEVICEW d;
static char t[160];
static WCHAR *zahl(WCHAR *p, int *z) { while (*p && (*p < '0' || *p > '9')) p++; for (*z = 0; *p >= '0' && *p <= '9'; p++) *z = *z * 10 + *p - '0'; return p; }
void __stdcall start(void)
{
	WCHAR *p = GetCommandLineW(), w[MAX_PATH];
	int i, b = 0, h = 0, r = -99, r2 = -99;
	DWORD g, null = 0;
	HANDLE f;
	HKEY k;
	if (*p == '"') { for (p++; *p && *p != '"'; p++); if (*p) p++; } else while (*p && *p != ' ') p++;
	p = zahl(p, &b), zahl(p, &h), d.cb = sizeof d;
	if (EnumDisplayDevicesW(0, 0, &d, 0) && CompareStringW(LOCALE_INVARIANT, NORM_IGNORECASE, d.DeviceKey, 18, L"\\Registry\\Machine\\", 18) == CSTR_EQUAL && !RegOpenKeyExW(HKEY_LOCAL_MACHINE, d.DeviceKey + 18, 0, KEY_SET_VALUE, &k)) RegSetValueExW(k, L"PruningMode", 0, REG_DWORD, (BYTE *)&null, 4), RegCloseKey(k);
	for (i = 0; m.dmSize = sizeof m, EnumDisplaySettingsExW(0, i, &m, 2); i++) {
		if (m.dmBitsPerPel < 24 || (b && (int)m.dmPelsWidth > b) || (h && (int)m.dmPelsHeight > h)) continue;
		if (m.dmPelsWidth * m.dmPelsHeight > best.dmPelsWidth * best.dmPelsHeight || (m.dmPelsWidth * m.dmPelsHeight == best.dmPelsWidth * best.dmPelsHeight && m.dmBitsPerPel > best.dmBitsPerPel)) best = m;
	}
	if (best.dmPelsWidth) best.dmFields = DM_PELSWIDTH | DM_PELSHEIGHT | DM_BITSPERPEL, r = ChangeDisplaySettingsW(&best, CDS_TEST), r2 = ChangeDisplaySettingsW(&best, CDS_UPDATEREGISTRY);
	GetTempPathW(MAX_PATH - 20, w), lstrcatW(w, L"aufl.txt"), f = CreateFileW(w, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, 0, 0);
	wsprintfA(t, "%d x %d x %d, Probe %d, Ergebnis %d\r\n%ls\r\n", best.dmPelsWidth, best.dmPelsHeight, best.dmBitsPerPel, r, r2, d.DeviceKey), WriteFile(f, t, lstrlenA(t), &g, 0), CloseHandle(f);
	ExitProcess(r2 == 0 ? 0 : 1);
}
