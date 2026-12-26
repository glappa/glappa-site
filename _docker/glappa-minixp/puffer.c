/* puffer: gibt ein Fenster beim Ziehen eine Stelle frei, malt der X-Server sie erst schwarz, bis das Programm darunter sie neu gemalt hat.
   Dagegen bekommt jedes Fenster von Wine, auch jedes neue: keinen Hintergrund (es bleibt so lange stehen, was da war) und einen Backing
   Store (der X-Server merkt sich Verdecktes, das spart Malen).
   Und es haelt Rueckfragen ueber ihrem Programm: Wine hebt manchmal nur das Hauptfenster nach oben, dann laege seine Rueckfrage
   unsichtbar dahinter und das Programm schiene zu haengen. Ohne Bibliotheken */
#include <string.h>
#include <unistd.h>
#include <poll.h>
#include <sys/socket.h>
#include <sys/un.h>
static int s, alt;
static unsigned short nr;                                                         /* laufende Nummer der Anfragen, daran erkennt man die Antwort */
static unsigned root;
static unsigned char m[1 << 18];
static int lies(void *p, int n) { char *c = p; int k; while (n > 0) { if ((k = read(s, c, n)) <= 0) return 0; c += k, n -= k; } return 1; }
static void frag(unsigned *r, int n) { r[0] |= n << 16, nr++; if (write(s, r, n * 4) != n * 4) _exit(1); }
static void stil(unsigned w) { unsigned r[5] = { 2, w, 1 | 64, 0, 1 }; frag(r, 5); }                                  /* ChangeWindowAttributes: Hintergrund keiner, Backing Store solange zu sehen */
static void maske(unsigned w, unsigned a, unsigned x) { unsigned r[4] = { 2, w, a, x }; frag(r, 4); }
static void kinder(unsigned w) { unsigned r[2] = { 15, w }; frag(r, 2); }                                             /* QueryTree, Antwort unten */
static void ereignis(unsigned char *b)
{
	unsigned i, z, w, eltern;
	unsigned short v;
	if (b[0] == 1) {                                                              /* QueryTree: die Fenster, die es schon gibt */
		memcpy(&z, b + 4, 4), memcpy(&eltern, b + 12, 4), memcpy(&v, b + 16, 2);
		if (z * 4 > sizeof m || !lies(m, z * 4)) _exit(1);
		for (i = 0; i < v; i++) memcpy(&w, m + i * 4, 4), stil(w), eltern ? (void)0 : (maske(w, 2048, 0x80000), kinder(w));
		return;
	}
	switch (b[0] & 127) {
	case 16: case 19:                                                             /* CreateNotify, MapNotify */
		memcpy(&eltern, b + 4, 4), memcpy(&w, b + 8, 4), stil(w), alt = 1;
		if (eltern == root && (b[0] & 127) == 16) maske(w, 2048, 0x80000), kinder(w);
		break;
	case 22: case 26: alt = 1; break;                                             /* ConfigureNotify, CirculateNotify: vielleicht anders gestapelt */
	}
}
static int antwort(unsigned *z, int n)                                            /* wartet auf die Antwort der letzten Anfrage, z: ihre Daten. Zurueck die Laenge in Worten, -1 Fehler */
{
	unsigned char b[32];
	unsigned l;
	unsigned short k;
	for (;;) {
		if (!lies(b, 32)) _exit(0);
		memcpy(&k, b + 2, 2), memcpy(&l, b + 4, 4);
		if (b[0] == 0) { if (k == nr) return -1; continue; }
		if (b[0] != 1 || k != nr) { ereignis(b); continue; }
		if (l * 4 > sizeof m || !lies(m, l * 4)) _exit(1);
		memcpy(z, m, (l < n ? l : n) * 4);
		return l < n ? l : n;
	}
}
static void stapel(unsigned d)                                                    /* jede Rueckfrage (WM_TRANSIENT_FOR, setzt Wine fuer Fenster mit Besitzer) ueber ihr Programm */
{
	static unsigned k[600];
	int i, j, n;
	kinder(d), n = antwort(k, 600);
	for (i = 0; i < n; i++) {
		unsigned r[6] = { 20, k[i], 68, 0, 0, 1 }, z = 0, w = k[i];
		frag(r, 6);
		if (antwort(&z, 1) < 1 || !z) continue;
		for (j = i + 1; j < n && k[j] != z; j++);
		if (j < n) { unsigned c[5] = { 12, w, 32 | 64, z, 0 }; frag(c, 5), memmove(k + i, k + i + 1, (j - i) * 4), k[j] = w, i--; }      /* ConfigureWindow: gleich ueber z */
	}
}
int main(void)
{
	struct sockaddr_un u = { AF_UNIX, "/tmp/.X11-unix/X0" };
	unsigned char k[12] = { 'l', 0, 11 }, b[32];
	unsigned short l, v;
	unsigned i, d[40];
	int n;
	s = socket(AF_UNIX, SOCK_STREAM, 0);
	if (connect(s, (void *)&u, sizeof u) || write(s, k, 12) != 12 || !lies(b, 8)) return 1;
	memcpy(&l, b + 6, 2), lies(m, l * 4);
	if (b[0] != 1) return 2;
	memcpy(&v, m + 16, 2), i = 32 + (v + 3) / 4 * 4 + 8 * m[21], memcpy(&root, m + i, 4);
	maske(root, 2048, 0x80000), kinder(root);                                     /* SubstructureNotify: neue Fenster melden */
	for (;;) {
		struct pollfd f = { s, POLLIN };
		if (!poll(&f, 1, alt ? 40 : 2000)) {
			if (alt) { alt = 0, kinder(root), n = antwort(d, 40); for (i = 0; (int)i < n; i++) stapel(d[i]); alt = 0; continue; }      /* erst wenn kurz Ruhe ist */
			kinder(root); continue;                                               /* Wine setzt beides bei manchen Aenderungen zurueck: alle zwei Sekunden Ruhe noch einmal */
		}
		if (!lies(b, 32)) return 0;
		ereignis(b);
	}
}
