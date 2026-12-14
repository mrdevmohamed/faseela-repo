# IceWM recipes

IceWM 4.2 X11 desktop for Faseela: a lightweight stacking window
manager with taskbar, start menu, workspaces and systray, for
machines where a full desktop environment is too heavy. Recipes
live here, NOT in `recipes/desktop/`: `iso-sway` includes `@desktop`
wholesale, so a desktop stack there would be absorbed into the Sway
image (hyprland precedent).

## Packages

| Package | Version | Purpose |
| --- | --- | --- |
| icewm | 4.2.0 | Window manager, taskbar, menu, systray, FDO menu generator |
| icewm-session | 0.1 | Meta: Faseela defaults, session wrapper, keybinds help |

`imlib2` 1.13.0 (the image loader IceWM renders icons/backgrounds
with, SVG via librsvg) is shared with the Openbox/LXQt flavors: its
single recipe lives in `recipes/openbox/imlib2/`, because the
Openbox flavor merged first with its own copy. Rebasing IceWM onto
that main kept exactly one `imlib2` recipe — the Openbox location,
upgraded to 1.13.0 with the SVG loader and pinned loader set (a
superset of the 1.12.5 recipe tint2/Openbox need) — and removed the
`recipes/icewm/imlib2/` copy; `icewm` still depends on the `imlib2`
package name.

## Faseela defaults (first boot, no config editing)

- Dark Faseela IceWM theme (lapis/gold, flat look) in
  `/usr/share/icewm/themes/Faseela`, Faseela icon theme with
  Papirus-Dark fallback, Faseela wallpaper (PCManFM desktop layer,
  seeded only when the user has no config of their own).
- System defaults in `/etc/icewm/{preferences,keys,menu,toolbar}` —
  `~/.icewm` still wins per user. Taskbar at the bottom: start menu,
  pinned Firefox/Files/Terminal/Faseela Store, workspaces, window
  buttons, tray (network, Bluetooth), clock, battery when present.
- Keyboard us+ara, Alt+Shift toggles — Xorg drop-in for the greeter
  and `setxkbmap` in the session wrapper. No forced UI language:
  the installer's Arabic/English choice wins.
- Super opens the start menu; Ctrl+Alt+T/E/B, Super+S/L, Super+1..4,
  Print/Shift+Print screenshots, volume/brightness keys —
  documented EN/AR in `/usr/share/faseela/icewm-keybinds.txt`.
- IceWM runs no XDG autostart, so `faseela-icewm-session` starts the
  helpers: PipeWire audio supervisor, mate-polkit authentication
  agent (exec'd directly; its autostart entry is
  OnlyShowIn=MATE;COSMIC), nm-applet, blueman-applet, xfce4-notifyd,
  xfce4-screensaver, and `pcmanfm --desktop` for desktop icons.
- Installer icon: `faseela-calamares-config`'s skel Desktop copy,
  shown by the PCManFM desktop layer and in the FDO start menu,
  removed on install (live-only). No static installer entry in
  `/etc/icewm/menu`, so nothing dead survives installation.
- Printing (CUPS + system-config-printer) and Bluetooth (bluez +
  blueman) come with the session, like every other flavor.
