// Seine Oberflaeche zeichnet Firefox selbst: ueber die Grafikkarte der VM (virgl) fehlen ihr Schrift und Symbole. WebGL nimmt die Karte trotzdem
pref("gfx.webrender.software", true);
