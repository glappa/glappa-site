# Glappa-Linux, fertig gebaut

Erzeugt von `_docker/glappa-linux/build.sh`, nicht von Hand aendern. Enthaelt Alpine
Linux 3.22 (x86) und dwm, st, dmenu von suckless.org in unveraenderter Fassung, nur
mit eigener `config.h`. Welche Pakete drin sind und woher, steht im Dockerfile dort;
die Quelltexte gibt es bei alpinelinux.org und suckless.org.

`base/` ist die Platte in Stuecken zu 512 KB (gzip), benannt nach ihrem
Inhalt, `base.json` das Verzeichnis dazu. So kann eine laufende VM nie Stuecke aus zwei
Fassungen mischen, wenn waehrenddessen eine neue hochgeladen wird.
