/* tasten VERZOEGERUNG ABSTAND (beides in ms): stellt die Tastenwiederholung des X-Servers ueber dessen Erweiterung XKEYBOARD. Ersetzt "xset r rate" */
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/socket.h>
#include <sys/un.h>
static int s;
static int lies(void *p, int n) { char *c = p; int k; while (n > 0) { if ((k = read(s, c, n)) <= 0) return 0; c += k, n -= k; } return 1; }
static int antwort(unsigned char *a) { static unsigned char m[65536]; unsigned l; do if (!lies(a, 32) || !a[0]) return 0; while (a[0] != 1); memcpy(&l, a + 4, 4); return l * 4 <= sizeof m && lies(m, l * 4); }
int main(int n, char **v)
{
	struct sockaddr_un u = { AF_UNIX, "/tmp/.X11-unix/X0" };
	unsigned char k[12] = { 'l', 0, 11 }, a[32], q[20] = { 98, 0, 5, 0, 9, 0, 0, 0, 'X', 'K', 'E', 'Y', 'B', 'O', 'A', 'R', 'D' }, b[8] = { 0, 0, 2, 0, 1, 0, 0, 0 }, c[100] = { 0, 7, 25, 0, 0, 1 };
	static unsigned char m[65536];
	unsigned short l, d = n > 1 ? atoi(v[1]) : 500, i = n > 2 ? atoi(v[2]) : 33;
	if (d < 100) d = 100;
	if (i < 10) i = 10;
	s = socket(AF_UNIX, SOCK_STREAM, 0);
	if (connect(s, (void *)&u, sizeof u) || write(s, k, 12) != 12 || !lies(a, 8) || a[0] != 1) return 1;
	memcpy(&l, a + 6, 2), lies(m, l * 4);
	if (write(s, q, 20) != 20 || !antwort(a) || !a[8]) return 2;
	b[0] = c[0] = a[9];
	if (write(s, b, 8) != 8 || !antwort(a)) return 3;
	c[32] = 1, memcpy(c + 36, &d, 2), memcpy(c + 38, &i, 2);                                  /* changeControls: RepeatKeys */
	if (write(s, c, 100) != 100) return 4;
	k[0] = 43, k[1] = 0, k[2] = 1, k[3] = 0;                                                  /* GetInputFocus: wartet, bis alles angekommen ist */
	return write(s, k, 4) != 4 || !antwort(a) ? 5 : 0;
}
