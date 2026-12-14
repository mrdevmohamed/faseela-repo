/* Faseela dwm configuration.
 *
 * Based on upstream dwm 6.8 config.def.h with Faseela defaults:
 * dark bar, gold (#EBC156) selected tag and window border on lapis
 * (#0F196C), Super as MODKEY (matching Sway/Hyprland $mod, and it
 * keeps Alt+Shift free for the us/ara layout toggle), and keybinds
 * for the applications the suckless flavor ships. The status text
 * may carry status2d colour codes (^c#RRGGBB^ ... ^d^) written by
 * slstatus; see patches/status2d.patch.
 */

#include <X11/XF86keysym.h> /* XF86XK_Audio*/

/* appearance */
static const unsigned int borderpx  = 2;        /* border pixel of windows */
static const unsigned int snap      = 32;       /* snap pixel */
static const int showbar            = 1;        /* 0 means no bar */
static const int topbar             = 1;        /* 0 means bottom bar */
static const char *fonts[]          = { "DejaVu Sans Mono:size=11",
                                        "Symbols Nerd Font:size=11",
                                        "Noto Sans Arabic:size=11" };
static const char dmenufont[]       = "DejaVu Sans Mono:size=11";
static const char col_lapis[]       = "#0F196C";
static const char col_gold[]        = "#EBC156";
static const char col_barbg[]       = "#141A2E";
static const char col_gray[]        = "#BBBBBB";
static const char col_dim[]         = "#444444";
static const char *colors[][3]      = {
	/*               fg         bg         border   */
	[SchemeNorm] = { col_gray,  col_barbg, col_dim  },
	[SchemeSel]  = { col_lapis, col_gold,  col_gold },
};

/* tagging */
static const char *tags[] = { "1", "2", "3", "4", "5", "6", "7", "8", "9" };

static const Rule rules[] = {
	/* xprop(1):
	 *	WM_CLASS(STRING) = instance, class
	 *	WM_NAME(STRING) = title
	 */
	/* class      instance    title       tags mask     isfloating   monitor */
	{ "Gimp",     NULL,       NULL,       0,            1,           -1 },
	{ "Pavucontrol", NULL,    NULL,       0,            1,           -1 },
	{ "Blueman-manager", NULL, NULL,      0,            1,           -1 },
	{ "Nm-connection-editor", NULL, NULL, 0,            1,           -1 },
	/* No Firefox-to-tag-9 rule (upstream default): a first-boot user
	 * who launches the browser must see its window on the current tag. */
};

/* layout(s) */
static const float mfact     = 0.55; /* factor of master area size [0.05..0.95] */
static const int nmaster     = 1;    /* number of clients in master area */
static const int resizehints = 1;    /* 1 means respect size hints in tiled resizals */
static const int lockfullscreen = 1; /* 1 will force focus on the fullscreen window */
static const int refreshrate = 120;  /* refresh rate (per second) for client move/resize */

static const Layout layouts[] = {
	/* symbol     arrange function */
	{ "[]=",      tile },    /* first entry is default */
	{ "><>",      NULL },    /* no layout function means floating behavior */
	{ "[M]",      monocle },
};

/* key definitions */
#define MODKEY Mod4Mask
#define TAGKEYS(KEY,TAG) \
	{ MODKEY,                       KEY,      view,           {.ui = 1 << TAG} }, \
	{ MODKEY|ControlMask,           KEY,      toggleview,     {.ui = 1 << TAG} }, \
	{ MODKEY|ShiftMask,             KEY,      tag,            {.ui = 1 << TAG} }, \
	{ MODKEY|ControlMask|ShiftMask, KEY,      toggletag,      {.ui = 1 << TAG} },

/* helper for spawning shell commands in the pre dwm-5.0 fashion */
#define SHCMD(cmd) { .v = (const char*[]){ "/bin/sh", "-c", cmd, NULL } }

/* commands */
static char dmenumon[2] = "0"; /* component of dmenucmd, manipulated in spawn() */
static const char *dmenucmd[] = { "dmenu_run", "-m", dmenumon, "-fn", dmenufont, "-nb", col_barbg, "-nf", col_gray, "-sb", col_gold, "-sf", col_lapis, NULL };
static const char *termcmd[]  = { "st", NULL };
static const char *filecmd[]  = { "pcmanfm", NULL };
static const char *webcmd[]   = { "firefox", NULL };
static const char *storecmd[] = { "faseela-store", NULL };
static const char *helpcmd[]  = { "faseela-keys", NULL };
static const char *lockcmd[]  = { "slock", NULL };
/* Live-only: install-faseela exits quietly when the live installer
 * entry is absent (installed system), like the Waybar button. */
static const char *installcmd[] = { "install-faseela", NULL };
static const char *shotcmd[]  = { "xfce4-screenshooter", "-f", NULL };
static const char *shotrcmd[] = { "xfce4-screenshooter", "-r", NULL };

static const Key keys[] = {
	/* modifier                     key        function        argument */
	{ MODKEY,                       XK_Return, spawn,          {.v = termcmd } },
	{ MODKEY,                       XK_d,      spawn,          {.v = dmenucmd } },
	{ MODKEY,                       XK_p,      spawn,          {.v = dmenucmd } },
	{ MODKEY,                       XK_e,      spawn,          {.v = filecmd } },
	{ MODKEY,                       XK_w,      spawn,          {.v = webcmd } },
	{ MODKEY,                       XK_s,      spawn,          {.v = storecmd } },
	{ MODKEY,                       XK_F1,     spawn,          {.v = helpcmd } },
	{ MODKEY|ShiftMask,             XK_h,      spawn,          {.v = helpcmd } },
	{ MODKEY|ShiftMask,             XK_i,      spawn,          {.v = installcmd } },
	{ MODKEY,                       XK_Escape, spawn,          {.v = lockcmd } },
	{ 0,                            XK_Print,  spawn,          {.v = shotcmd } },
	{ MODKEY,                       XK_Print,  spawn,          {.v = shotrcmd } },
	{ 0,                            XF86XK_AudioRaiseVolume,  spawn, SHCMD("amixer -q sset Master 5%+ unmute") },
	{ 0,                            XF86XK_AudioLowerVolume,  spawn, SHCMD("amixer -q sset Master 5%- unmute") },
	{ 0,                            XF86XK_AudioMute,         spawn, SHCMD("amixer -q sset Master toggle") },
	{ 0,                            XF86XK_MonBrightnessUp,   spawn, SHCMD("brightnessctl set 5%+") },
	{ 0,                            XF86XK_MonBrightnessDown, spawn, SHCMD("brightnessctl set 5%-") },
	{ MODKEY,                       XK_b,      togglebar,      {0} },
	{ MODKEY,                       XK_j,      focusstack,     {.i = +1 } },
	{ MODKEY,                       XK_k,      focusstack,     {.i = -1 } },
	{ MODKEY,                       XK_i,      incnmaster,     {.i = +1 } },
	{ MODKEY|ShiftMask,             XK_d,      incnmaster,     {.i = -1 } },
	{ MODKEY,                       XK_h,      setmfact,       {.f = -0.05} },
	{ MODKEY,                       XK_l,      setmfact,       {.f = +0.05} },
	{ MODKEY|ShiftMask,             XK_Return, zoom,           {0} },
	{ MODKEY,                       XK_Tab,    view,           {0} },
	{ MODKEY,                       XK_q,      killclient,     {0} },
	{ MODKEY|ShiftMask,             XK_c,      killclient,     {0} },
	{ MODKEY,                       XK_t,      setlayout,      {.v = &layouts[0]} },
	{ MODKEY,                       XK_f,      setlayout,      {.v = &layouts[1]} },
	{ MODKEY,                       XK_m,      setlayout,      {.v = &layouts[2]} },
	{ MODKEY,                       XK_space,  setlayout,      {0} },
	{ MODKEY|ShiftMask,             XK_space,  togglefloating, {0} },
	{ MODKEY,                       XK_0,      view,           {.ui = ~0 } },
	{ MODKEY|ShiftMask,             XK_0,      tag,            {.ui = ~0 } },
	{ MODKEY,                       XK_comma,  focusmon,       {.i = -1 } },
	{ MODKEY,                       XK_period, focusmon,       {.i = +1 } },
	{ MODKEY|ShiftMask,             XK_comma,  tagmon,         {.i = -1 } },
	{ MODKEY|ShiftMask,             XK_period, tagmon,         {.i = +1 } },
	TAGKEYS(                        XK_1,                      0)
	TAGKEYS(                        XK_2,                      1)
	TAGKEYS(                        XK_3,                      2)
	TAGKEYS(                        XK_4,                      3)
	TAGKEYS(                        XK_5,                      4)
	TAGKEYS(                        XK_6,                      5)
	TAGKEYS(                        XK_7,                      6)
	TAGKEYS(                        XK_8,                      7)
	TAGKEYS(                        XK_9,                      8)
	{ MODKEY|ShiftMask,             XK_q,      quit,           {0} },
};

/* button definitions */
/* click can be ClkTagBar, ClkLtSymbol, ClkStatusText, ClkWinTitle, ClkClientWin, or ClkRootWin */
static const Button buttons[] = {
	/* click                event mask      button          function        argument */
	{ ClkLtSymbol,          0,              Button1,        setlayout,      {0} },
	{ ClkLtSymbol,          0,              Button3,        setlayout,      {.v = &layouts[2]} },
	{ ClkWinTitle,          0,              Button2,        zoom,           {0} },
	{ ClkStatusText,        0,              Button2,        spawn,          {.v = termcmd } },
	{ ClkClientWin,         MODKEY,         Button1,        movemouse,      {0} },
	{ ClkClientWin,         MODKEY,         Button2,        togglefloating, {0} },
	{ ClkClientWin,         MODKEY,         Button3,        resizemouse,    {0} },
	{ ClkTagBar,            0,              Button1,        view,           {0} },
	{ ClkTagBar,            0,              Button3,        toggleview,     {0} },
	{ ClkTagBar,            MODKEY,         Button1,        tag,            {0} },
	{ ClkTagBar,            MODKEY,         Button3,        toggletag,      {0} },
};
