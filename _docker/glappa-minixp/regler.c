/* regler LINKS [RECHTS]: stellt den Regler "Master" der Soundkarte (den legt softvol an, siehe /etc/asound.conf). Ersetzt amixer. */
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sound/asound.h>
int main(int n, char **a)
{
	struct snd_ctl_elem_info i = { 0 };
	struct snd_ctl_elem_value v;
	int f = open("/dev/snd/controlC0", O_RDWR), l = n > 1 ? atoi(a[1]) : 100, r = n > 2 ? atoi(a[2]) : l, k;
	if (f < 0) return 1;
	i.id.iface = SNDRV_CTL_ELEM_IFACE_MIXER, strcpy((char *)i.id.name, "Master");
	if (ioctl(f, SNDRV_CTL_IOCTL_ELEM_INFO, &i)) return 2;
	memset(&v, 0, sizeof v), v.id = i.id;
	for (k = 0; k < (int)i.count; k++) v.value.integer.value[k] = i.value.integer.min + (i.value.integer.max - i.value.integer.min) * (k ? r : l) / 100;
	return ioctl(f, SNDRV_CTL_IOCTL_ELEM_WRITE, &v) < 0 ? 3 : 0;
}
