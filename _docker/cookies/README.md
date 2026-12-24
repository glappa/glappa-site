# YouTube-Cookies fuer den Downloader (Server)

YouTube blockt manchmal die Adresse des Servers ("Bot-Check"). Dann warten die
Videos in der Warteschlange. Mit den Cookies eines angemeldeten Kontos fragt der
Server als dieses Konto an. Das hilft oft, versprechen kann es niemand.

**Nur ein eigenes Zweitkonto nehmen, nie das Hauptkonto.** YouTube kann Konten,
ueber die heruntergeladen wird, voruebergehend oder ganz sperren.

## Einmal einrichten

1. In Firefox die Erweiterung [cookies.txt](https://addons.mozilla.org/firefox/addon/cookies-txt/)
   installieren und ihr "In privaten Fenstern ausfuehren" erlauben.
2. Ein **privates Fenster** oeffnen und auf youtube.com mit dem Zweitkonto anmelden.
3. Im **selben Tab** <https://www.youtube.com/robots.txt> oeffnen. Kein anderer
   privater Tab darf offen sein.
4. Mit der Erweiterung die Cookies dieser Seite speichern ("Current Site").
5. Das private Fenster schliessen. **Nicht abmelden**, sonst gelten die Cookies nicht mehr.
6. Die Datei in `youtube.txt` umbenennen und auf den Server legen, zum Beispiel per
   Ziehen in die Dateiliste von MobaXterm:

   ```
   ~/glappa-site/_docker/cookies/youtube.txt
   ```

   Danach im Server-Terminal: `chmod 600 ~/glappa-site/_docker/cookies/youtube.txt`

Ein Neustart ist nicht noetig, der naechste Download liest die Datei schon.

Warum das private Fenster: In einem normalen, offenen YouTube-Tab tauscht YouTube
die Cookies laufend aus. Die gespeicherten sind dann nach kurzer Zeit ungueltig.

## Wenn es nicht (mehr) geht

- Schritte 2 bis 6 wiederholen, die Cookies laufen irgendwann ab.
- Steht im Log "keine YouTube-Cookies im Netscape-Format", ist es die falsche
  Datei (zum Beispiel JSON). Der Downloader laeuft dann ohne Cookies weiter.
- Zurueck auf ohne Cookies: die Datei loeschen.

## Privat

Die Datei ist so viel wert wie ein Passwort: nicht teilen, nicht hochladen.
`.gitignore` haelt sie aus dem Repo, und der Webserver gibt sie nicht heraus.
