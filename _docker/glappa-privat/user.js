// Nur die Sprache der Bedienung. Webseiten sehen weiter Englisch, wie bei allen (so macht es der Tor Browser
// selbst, wenn man seine Frage danach mit Ja beantwortet). Sonst bleibt er genau, wie er ist.
user_pref("intl.locale.requested", "de");
user_pref("privacy.spoof_english", 2);
// Das Aussehen von glappa.de fuer Leisten, Menues und seine eigenen Seiten (chrome/userChrome.css, userContent.css).
// Webseiten sehen davon nichts: die Regeln greifen nur bei chrome:// und seinen about:-Seiten.
user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);
// Webseiten bekommen 1400 x 900, die Groesse der meisten Tor-Nutzer, auch wenn das Fenster groesser ist: er fuellt es
// mit seinen Leisten, um die Seite liegt ein Rand (Letterboxing). Die Seite der VM macht den Bildschirm dafuer gross
// genug (term/turbo.js privatgroesse). Macht man das Fenster kleiner, passt er die naechste Stufe hinein, dieselben wie
// bei jedem Tor Browser (200 x 100). Stuende hier nur die eine, saehen Webseiten dann die genaue Groesse des Fensters.
user_pref("privacy.resistFingerprinting.letterboxing.dimensions", "1400x900, 1400x800, 1400x700, 1400x600, 1400x500, 1400x400, 1400x300, 1400x200, 1400x100, 1200x900, 1200x800, 1200x700, 1200x600, 1200x500, 1200x400, 1200x300, 1200x200, 1200x100, 1000x900, 1000x800, 1000x700, 1000x600, 1000x500, 1000x400, 1000x300, 1000x200, 1000x100, 800x900, 800x800, 800x700, 800x600, 800x500, 800x400, 800x300, 800x200, 800x100, 600x900, 600x800, 600x700, 600x600, 600x500, 600x400, 600x300, 600x200, 600x100, 400x900, 400x800, 400x700, 400x600, 400x500, 400x400, 400x300, 400x200, 400x100, 200x900, 200x800, 200x700, 200x600, 200x500, 200x400, 200x300, 200x200, 200x100");
