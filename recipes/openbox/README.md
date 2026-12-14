# Openbox flavor (standalone)

Standalone Openbox desktop for Faseela — not LXQt. Recipes live here in
`recipes/openbox/`, not `recipes/desktop/`, so iso-sway's `@desktop`
selector does not absorb them.

| Package | What |
|---|---|
| `openbox` | Openbox 3.6.1 window manager (imlib2 menu icons enabled, Faseela-Dark openbox-3 themerc) — shared with LXQt |
| `imlib2` | image library tint2 requires and Openbox uses for menu icons — shared with LXQt and IceWM (1.13.0, SVG loader for IceWM's Faseela/Papirus icons) |
| `tint2` | panel: launcher, taskbar, systray, clock, battery |
| `openbox-session` | Faseela session wiring: rc.xml/menu/autostart defaults, tint2rc, pcmanfm desktop (wallpaper + live installer icon), LightDM session, polkit agent, PipeWire audio, us/ara Alt+Shift, shortcut help EN/AR |

Flavor: `iso-openbox` in `flavors.toml`; store group `openbox` in
`groups.toml` (EN+AR).

## Shared with LXQt (PR #440, merged first)

LXQt merged first with its own `recipes/lxqt/openbox/recipe.toml`
(rel 2, imlib2 disabled because imlib2 was not in the tree yet,
Super+E → pcmanfm-qt) and a Faseela-Dark `themerc` in
`lxqt-desktop-session`. Rebasing this flavor onto that main kept
exactly one `openbox` recipe — this one, rel 3, imlib2 enabled (a
superset: same version/source, menu icons on) — and removed the LXQt
copy; `lxqt-desktop-session` still depends on the `openbox` package
name. The system `/etc/xdg/openbox/rc.xml` keeps LXQt's Super+E →
pcmanfm-qt, while `openbox-session` seeds its own rc.xml with
Super+E → pcmanfm. The Faseela-Dark `themerc`
(`/usr/share/themes/Faseela-Dark/openbox-3/themerc`) is owned by the
`openbox` package itself, so both sessions get it through their
`openbox` dependency with one owner — neither session package ships
its own copy.
