# Hinweise fuer Claude (glappa-site)

- Zuerst `UEBERGABE_GLAPPA64.md` lesen (Spiel: `secret/glappa64.html` + `secret/glappa64.js`).
- **Alle Aenderungen direkt auf GitHub schreiben** (Wunsch des Users, 2026-09-28): fertig getestete Aenderungen committen
  und auf `main` pushen (der VPS holt `main`). Danach dem User die VPS-Zeile nennen — sie steht in
  `CLAUDE.local.md` (liegt nur lokal, ist gitignoriert).
- **Das Repo ist oeffentlich:** keine Daten des Users in Dateien, Kommentaren oder Commit-Texten — keine Konten,
  Mail-Adressen, Server-IPs, lokale Benutzernamen/Pfade, Schluesselnamen, Mail-/Hosting-Anbieter, Cookies.
  Solche Werte kommen aus Umgebungsvariablen oder gitignorierten `*.local*`-Dateien.
- Vorher selbst testen (Headless-Chromium, siehe Uebergabe 3.x). `test-lokal.bat` bleibt fuer den User zum Ausprobieren
  eines Patches (neuester `glappa64-*.patch` aus Downloads -> Testkopie `..\glappa-test` -> 127.0.0.1:8097).
- Private Dateien des Users nie mit committen (Liste in der Uebergabe, Abschnitt 0).
