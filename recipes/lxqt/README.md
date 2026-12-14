# recipes/lxqt — the LXQt 2.5 desktop (X11)

The LXQt desktop, its applications, and the Openbox window manager.
Recipes live here, NOT in `recipes/desktop/`, so iso-sway's `@desktop`
selector does not absorb them; LightDM stays in `recipes/greeter/`.
The `lxqt-desktop-session` meta-package supplies the core X11/LXQt
runtime closure, Faseela's keyboard-layout configuration (us,ara,
Alt+Shift), shared per-user PipeWire startup, the LXQt Polkit agent,
printing, blueman, and removable-storage integration through GVfs and
UDisks2.

Everything is opt-in. The supported image is `iso-lxqt`, which includes
Xorg, LXQt, Openbox, LightDM and the standard desktop applications.
LightDM is not required by `lxqt-desktop-session`; it can be installed
separately.

Faseela defaults are patched into the shipped upstream defaults (dark
theme + dark Qt palette, Faseela icons, lapis wallpaper, panel with
keyboard-layout indicator and pinned apps, Openbox Faseela-Dark theme)
so the first boot is usable without config editing. A bilingual
(English/Arabic) keyboard-shortcut guide ships in
`lxqt-desktop-session` (Preferences > Keyboard Shortcuts).

## Layout

* **Support libraries**: `lxqt-build-tools`, `libqtxdg`, `qtxdg-tools`,
  `liblxqt`, `libdbusmenu-lxqt`, `libfm-qt`, `libsysstat`,
  `lxqt-menu-data`, `qtermwidget`.
* **LXQt core**: `lxqt-session`, `lxqt-panel`, `lxqt-config`,
  `lxqt-qtplugin`, `lxqt-globalkeys`, `lxqt-notificationd`,
  `lxqt-policykit`, `lxqt-powermanagement`, `lxqt-runner`,
  `lxqt-about`, `lxqt-themes`, `xdg-desktop-portal-lxqt`, plus
  `openbox` + `obconf-qt`.
* **Applications**: `pcmanfm-qt` (file manager + desktop), `qterminal`,
  `lximage-qt`, `lxqt-archiver`, `pavucontrol-qt`, `screengrab`, `qps`.
