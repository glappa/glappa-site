	/* Glappa-Linux 64: Firefox, Firefox ueber Tor, Dateien, Bildschirmfoto (alles, Ausschnitt) */
	{ MODKEY,                       XK_w,      spawn,          SHCMD("web") },
	{ MODKEY|ShiftMask,             XK_w,      spawn,          SHCMD("anonym") },
	{ MODKEY,                       XK_e,      spawn,          SHCMD("terminal -e nnn") },
	{ 0,                            XK_Print,  spawn,          SHCMD("foto") },
	{ MODKEY,                       XK_Print,  spawn,          SHCMD("foto auswahl") },
