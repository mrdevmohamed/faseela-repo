# recipes/cosmic — COSMIC desktop for Faseela

This category contains 23 recipes for the System76 COSMIC Epoch 1.11.0
desktop. All upstream source archives are pinned to the coordinated
`epoch-1.11.0` tag; their SHA-256 values are calculated from the downloaded
archives by `scripts/update-cosmic-epoch.py`. The same updater resolves the
greeter's exact Vergen commit metadata from the annotated upstream tag.
Rust components use their committed Cargo lockfiles and Nawa's
`[fetch.cargo]` phase; workspace dependencies such as libcosmic are fetched
before the offline build.

## Package layout

| role | recipes |
|---|---|
| Session and shell | `cosmic-comp`, `cosmic-session`, `cosmic-panel`, `cosmic-applets`, `cosmic-launcher`, `cosmic-app-library`, `cosmic-notifications`, `cosmic-workspaces`, `cosmic-osd`, `cosmic-osk`, `cosmic-bg`, `cosmic-idle`, `cosmic-settings`, `cosmic-settings-daemon`, `cosmic-randr` |
| Portal and visual assets | `xdg-desktop-portal-cosmic`, `cosmic-icons`, `cosmic-screenshot` |
| Applications | `cosmic-files`, `cosmic-term`, `cosmic-edit`, `cosmic-store` |
| COSMIC login (separate `greeter/` category) | `greetd`, `cosmic-greeter` |
| Faseela integration | `cosmic-desktop` |

## Faseela integration

Faseela uses systemd as PID 1. COSMIC uses the system's own
infrastructure:

- **Session:** run `start-cosmic` from a tty. The upstream launcher creates a
  private D-Bus session and starts the COSMIC session manager. The desktop
  session entry is installed under `/usr/share/wayland-sessions`.
- **Seat and DRM:** `cosmic-comp` uses libseat with
  `LIBSEAT_BACKEND=seatd`. The shared `seatd-systemd` package owns the systemd
  unit and render-node udev rule used by both COSMIC and Sway.
- **Login/session tracking:** COSMIC's login1 D-Bus calls are served by
  systemd-logind.
- **Audio:** `cosmic-desktop` adds an XDG autostart entry that runs the shared
  `faseela-audio-session` helper. The helper keeps PipeWire, WirePlumber and
  pipewire-pulse alive for the COSMIC session.
- **Portals:** the COSMIC backend is activated by the session D-Bus; its
  `cosmic-portals.conf` prefers COSMIC and falls back to GTK, and routes Secret
  requests to GNOME Keyring.
- **Wallpaper:** the shared and per-mode (`.Dark` / `.Light`, Epoch
  1.12.0) COSMIC background schemas all point to
  `/usr/share/backgrounds/faseela/default.png`, provided by Faseela
  branding (a `cosmic-bg` run dependency).

The desktop meta-package is a normal opt-in package. It does not enable a
login manager, take over a virtual terminal, or install a greeter service.

## Login greeter

The greeter stack stays separate from `cosmic-desktop` so the desktop can be
installed without taking over a terminal. The complete `iso-cosmic` flavor
selects it and enables its systemd unit in the image:

```sh
doas nawa install cosmic-greeter
doas nawa service enable cosmic-greeter
```

The package includes greetd, its COSMIC greeter, PAM integration through
`pam_systemd.so`, and a systemd unit shipped disabled. Its dedicated
service account is provisioned when that unit starts, against the
installed account databases. The privileged
`cosmic-greeter-daemon` is started on demand by the system D-Bus activation
file, so no separate unit is needed for it. The COSMIC image flavor
disables `getty@tty1` and an enabled LightDM service before enabling
`cosmic-greeter`. A manual install on an existing system must perform that
switch explicitly. The package hook preserves a custom `/etc/greetd/config.toml`;
it only replaces the stock agreety sample.

## Flatpak and COSMIC Store

The COSMIC desktop includes the Flatpak engine and `libflatpak`, and builds
`cosmic-store` with its native Flatpak backend enabled. The Store discovers
both **per-user** and **system** installations through the upstream backend;
it does not shell out to a second package manager.

- **System installation:** applications and runtimes live under
  `/var/lib/flatpak`. Flathub is imported into this installation by the
  Flatpak package hook using its signed upstream `.flatpakrepo` descriptor.
- **User installation:** applications and runtimes stay in the logged-in
  user's Flatpak installation. COSMIC Store embeds the same official Flathub
  descriptor as a recommended source that can be enabled in the Store's
  repository manager.
- **Authorization:** system operations go through Flatpak's
  `org.freedesktop.Flatpak.SystemHelper` on the system D-Bus and are authorized
  by the existing Polkit daemon. COSMIC starts the GTK Polkit authentication
  agent inside its own session so password prompts are visible. Polkit uses
  `systemd-logind` session tracking; `dbus-system` and `polkit` run as systemd
  services.
- **No extra systemd units:** Flatpak and OSTree are built without libsystemd
  integration. The system helper is D-Bus activated, not installed as a systemd
  unit or a permanently running daemon.

This keeps Flatpak transactions separate from Nawa's native package
transactions while presenting Flatpak applications directly in COSMIC Store.

## Build and install

The `iso-cosmic` flavor selects `@cosmic`, Firefox, `greetd` and
`cosmic-greeter`. It excludes LightDM and configures systemd to start the COSMIC
greeter instead of a console getty on VT 1. The `cosmic` group keeps the greeter
optional for users who install the desktop onto an existing system.

Inspect the dependency closure:

```sh
python3 scripts/check-recipes.py cosmic-desktop
nawa --recipes recipes deps cosmic-desktop
```

## Scope and limitations

- The recipes are source-pinned but a complete clean end-to-end package build
  has not yet been recorded. Repository CI validates metadata, dependency
  declarations and Faseela integration contracts; it does not prove upstream
  compilation or runtime behavior.
- Cargo registry dependencies are locked. Cargo git dependencies referenced
  by upstream lockfiles are fetched by Nawa's Cargo fetch phase; they are not
  independently pinned by registry checksums.
- `cosmic-player` is not included because the source tree does not currently
  package the GStreamer stack it requires. Use the existing `mpv` package.

