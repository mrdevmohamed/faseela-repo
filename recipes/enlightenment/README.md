# Enlightenment recipes

Enlightenment 0.28 X11 desktop for Faseela, built from the official
`download.enlightenment.org` release tarballs. Recipes live here, NOT
in `recipes/desktop/`: `iso-sway` includes `@desktop` wholesale, so a
desktop stack there would be absorbed into the Sway image (hyprland
precedent).

## Packages

| Package | Version | Purpose |
| --- | --- | --- |
| efl | 1.29.0 | Enlightenment Foundation Libraries (X11, GLES/EGL, LuaJIT, PipeWire+PulseAudio, IBus) |
| enlightenment | 0.28.0 | Window manager, shelf/panel, desktop icons, gadgets, native polkit agent, lock screen |
| terminology | 1.14.0 | EFL terminal emulator |
| enlightenment-session | 0.1 | Meta: Faseela defaults, startup applets, ibar pins, keybinds help |

## Faseela defaults (first boot, no config editing)

- The system profile is `standard`, not `default`: no first-run
  wizard; the shelf (menu, pager, ibar, systray, backlight, battery,
  clock, mixer, Bluetooth, tasks, xkbswitch, syscon, NetworkManager)
  is up immediately. See
  `enlightenment/assets/patches/faseela-profile.patch`.
- Faseela wallpaper, Faseela icon theme, dark default theme; GTK apps
  get Faseela-Dark/Faseela via settings.ini + gschema override.
- Keyboard us+ara, Alt+Shift toggles — seeded in the E profile
  (Enlightenment reconfigures XKB itself) and in the Xorg drop-in
  for the greeter. No forced UI language: the installer's
  Arabic/English choice wins.
- Super-key bindings (Super menu, Super+Return Terminology, Super+E
  PCManFM, Super+B Firefox, Super+S Faseela Store, Super+L lock…),
  documented in `/usr/share/faseela/enlightenment-keybinds.txt`.
- Enlightenment does not run `/etc/xdg/autostart`; startup applets
  (audio supervisor fallback, blueman, nm-applet) are named in the
  system `data/applications/startup/.order`. Polkit is E's own agent
  module — do not autostart a second agent.
- Installer icon: `faseela-calamares-config`'s skel Desktop copy,
  shown by the fileman desktop icons, removed on install
  (live-only).

## Size notes

The upstream tarballs are large (EFL 161 MiB, Enlightenment
392 MiB, mostly `.edj` wallpapers). The enlightenment recipe trims
the installed wallpapers to a small set; the Faseela wallpaper is
the default.
