import sys
#!/usr/bin/env python3
"""Validate Faseela's desktop integration packages and the D-Bus session path."""

from pathlib import Path
import re
import subprocess
import tomllib

__import__('sys').path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import recipe_source as rs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def recipe(category: str, name: str) -> dict:
    path = ROOT / "recipes" / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def require_deps(category: str, name: str, kind: str, required: set[str]) -> None:
    actual = set(recipe(category, name).get("depends", {}).get(kind, []))
    missing = required - actual
    assert not missing, f"{name} is missing {kind} dependencies: {sorted(missing)}"


session = recipe("desktop", "gui-session")
assert session["package"]["rel"] >= 29, "Bump gui-session rel for AppImage runtime dependency changes"
require_deps("desktop", "gui-session", "run", {"xdg-utils", "gnome-keyring", "upower", "rsync", "xdg-desktop-portal-gtk"})

install_script = session["build"]["install"]
seatd_runit = recipe("desktop", "seatd-systemd")
seatd_install = seatd_runit["build"]["install"]
require_deps("desktop", "gui-session", "run", {"seatd-systemd"})
assert "%{pkgdir}/usr/lib/udev/rules.d/70-faseela-drm.rules" not in install_script
assert "%{pkgdir}/etc/sv/seatd/run" not in install_script
assert "%{pkgdir}/usr/lib/udev/rules.d/70-faseela-drm.rules" in seatd_install
assert "%{pkgdir}/usr/lib/systemd/system/seatd.service" in seatd_install
assert "ExecStart=/usr/bin/seatd -g seat" in seatd_install
assert "ensure-system-account group" in seatd_runit["hooks"]["post_install"]
assert (chr(36) + "{pkgdir}") not in install_script, (
    "Use the recipe %{pkgdir} macro; an unset shell variable breaks package staging"
)
assert "exec dbus-run-session -- sh -c" in install_script, (
    "Sway must run inside a user D-Bus session for Secret Service activation"
)
assert session["package"]["rel"] >= 15, "Bump gui-session rel for XDG portal integration"
require_deps("desktop", "gui-session", "run", {"audio-session"})
assert "faseela-audio-session" in install_script
assert "exec /usr/bin/faseela-audio-session" in install_script
# start-sway must not start the daemons itself: the service owns audio at
# login, and a second inline start wedges PipeWire's registry so no client
# ever completes (QEMU retest round 9: 2 wireplumbers, pactl/wpctl/pw-cli
# all time out until a manual service restart).
assert "pipewire &" not in install_script, (
    "start-sway must not start PipeWire inline — the audio service owns it"
)
assert "wireplumber &" not in install_script
assert "pipewire-pulse &" not in install_script

assert "sway-portals.conf" in install_script
assert "org.freedesktop.impl.portal.Secret=gnome-keyring" in install_script, (
    "Sway must route the Secret portal interface to the session GNOME Keyring backend"
)
assert "default=gtk;wlr" in install_script, (
    "The portal frontend must prefer GTK for the general interfaces and fall "
    "back to the wlr backend for ScreenCast"
)
assert "dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE" in install_script

# The frontend must own org.freedesktop.portal.Desktop, and the GTK backend
# must provide the general interfaces without depending on systemd.
portal = recipe("desktop", "xdg-desktop-portal")
assert portal["package"]["version"] == "1.22.1"
assert {"fuse3", "json-glib", "gdk-pixbuf", "pipewire", "bubblewrap"} <= set(portal["depends"]["run"])
assert "bubblewrap" in portal["depends"]["build"], "sandboxed image validation needs bwrap at build time"
assert "-D systemd=disabled" in portal["build"]["configure"]
assert "-D sandboxed-image-validation=enabled" in portal["build"]["configure"]

gtk_portal = recipe("desktop", "xdg-desktop-portal-gtk")
assert gtk_portal["package"]["version"] == "1.15.3"
assert {"gtk3", "xdg-desktop-portal"} <= set(gtk_portal["depends"]["run"])
assert "-D wallpaper=disabled" in gtk_portal["build"]["configure"]
assert "-D settings=enabled" in gtk_portal["build"]["configure"], (
    "GTK portal must implement org.freedesktop.portal.Settings for Qt toolkits"
)
assert {"fontconfig", "gsettings-desktop-schemas"} <= set(gtk_portal["depends"]["build"])
assert {"fontconfig", "gsettings-desktop-schemas"} <= set(gtk_portal["depends"]["run"])

fuse = recipe("desktop", "fuse3")
assert fuse["package"]["rel"] >= 3, "Bump fuse3 rel when preserving the installed setuid helper"
fuse_configure = fuse["build"]["configure"]
assert "install_helper.sh" in fuse_configure and "mknod" in fuse_configure, (
    "fuse3 must not try to create /dev/fuse inside the unprivileged package staging root"
)
assert "-D useroot=true" in fuse_configure, (
    "Keep fusermount3 ownership/mode and udev rule installation enabled"
)
fuse3_post_install = fuse.get("hooks", {}).get("post_install", "")
assert "chown root:root /usr/bin/fusermount3" in fuse3_post_install
assert "chmod 4755 /usr/bin/fusermount3" in fuse3_post_install, (
    "fusermount3 must retain setuid-root after Nawa installs/slims the package"
)

# AppImages from older runtimes may look specifically for /usr/bin/fusermount
# and require libfuse.so.2; keep FUSE 2 alongside the existing FUSE 3 stack.
fuse2 = recipe("desktop", "fuse2")
assert fuse2["package"]["version"] == "2.9.9"
assert rs.sha256(fuse2["package"]) == "d0e69d5d608cc22ff4843791ad097f554dd32540ddc9bed7638cc6fea7c1b4b5"
fuse2_prepare = fuse2["build"]["prepare"]
assert "AC_CHECK_FUNCS([closefrom])" in fuse2_prepare
assert "HAVE_CLOSEFROM" in fuse2_prepare
assert "autoreconf -fi -I/usr/share/gettext/m4" in fuse2_prepare
assert "AM_GNU_GETTEXT_VERSION([0.26])" in fuse2_prepare
fuse2_patch_script = re.search(
    r"python3 - <<'PY'\n(.*?)\nPY",
    fuse2_prepare,
    re.DOTALL,
)
assert fuse2_patch_script, "fuse2 must contain the checked glibc compatibility patch"
compile(fuse2_patch_script.group(1), "fuse2-prepare-patch", "exec")
fuse2_prepare_syntax = subprocess.run(
    ["bash", "-n"], input=fuse2_prepare, text=True, capture_output=True, check=False
)
assert fuse2_prepare_syntax.returncode == 0, (
    f"fuse2 compatibility patch has invalid shell syntax: {fuse2_prepare_syntax.stderr}"
)
fuse2_install = fuse2["build"]["install"]
assert "rm -f %{pkgdir}/etc/fuse.conf" in fuse2_install
assert "%{pkgdir}/usr/lib/udev/rules.d/99-fuse.rules" in fuse2_install
fuse2_post_install = fuse2.get("hooks", {}).get("post_install", "")
assert "chown root:root /usr/bin/fusermount" in fuse2_post_install
assert "chmod 4755 /usr/bin/fusermount" in fuse2_post_install

appimage = recipe("desktop", "appimage-support")
assert appimage["build"]["install"], "appimage-support must produce an installable meta-package archive"
assert {"fuse2", "fuse3"} <= set(appimage["depends"]["run"])
require_deps("desktop", "gui-session", "run", {"appimage-support"})
require_deps("xfce", "xfce-session", "run", {"appimage-support"})
require_deps("cosmic", "cosmic-desktop", "run", {"appimage-support"})
assert recipe("cosmic", "cosmic-desktop")["package"]["rel"] >= 2

for category, name in (("desktop", "fuse3"), ("desktop", "fuse2"), ("libs", "json-glib"), ("desktop", "bubblewrap")):
    assert rs.sha256(recipe(category, name)["package"]) == "0" * 64 or re.fullmatch(
        r"[0-9a-f]{64}", rs.sha256(recipe(category, name)["package"])
    ), f"{name} must have a SHA-256 field"
audio_session = recipe("desktop", "audio-session")
audio_install = audio_session["build"]["install"]
assert audio_session["package"]["rel"] >= 3, (
    "Bump audio-session rel when fixing desktop-session lifetime detection"
)
require_deps("desktop", "audio-session", "run", {"pipewire", "wireplumber", "procps-ng", "coreutils"})
for required in ("pipewire-pulse", "pulse/native", "pgrep -u", "wireplumber"):
    assert required in audio_install, f"audio-session must manage: {required}"
assert 'case "${XDG_CURRENT_DESKTOP:-}" in' in audio_install
assert "*XFCE*) session_process=xfce4-session ;;" in audio_install, (
    "The audio helper must stay alive for an XFCE session, not look for Sway"
)
assert "*sway*|*Sway*) session_process=sway ;;" in audio_install
assert "*COSMIC*|*cosmic*) session_process=cosmic-session ;;" in audio_install
assert "*Cinnamon*|*cinnamon*) session_process=cinnamon ;;" in audio_install, (
    "The audio helper must stay alive for a Cinnamon session (X-Cinnamon), "
    "not exit 1 with 'unsupported desktop session'"
)
assert audio_session["package"]["rel"] >= 6, (
    "Bump audio-session rel when adding the Cinnamon session branch"
)
assert "unsupported desktop session" in audio_install
assert audio_session["package"]["rel"] >= 7, (
    "Bump audio-session rel when adding the independent user service"
)
# Independent user service: audio starts at user login, not in the session
# autostart phase (Cinnamon's session can miss its 60 s registration
# timeout under TCG, which used to mean no audio at all).
for required in (
    "usr/lib/systemd/user/faseela-audio-session.service",
    "WantedBy=default.target",
    "Environment=FASEELA_AUDIO_SERVICE=1",
    "ExecStart=/usr/bin/faseela-audio-session",
    "Restart=on-failure",
    "usr/lib/systemd/user/default.target.wants/faseela-audio-session.service",
    'if [ -n "${FASEELA_AUDIO_SERVICE:-}" ]; then',
):
    assert required in audio_install, f"audio-session must install: {required}"
# No double-start: the helper starts each daemon only when its socket /
# process is absent, so the service and a session autostart entry can both
# run and the second one starts nothing.
for guard in (
    'if [ ! -S "$XDG_RUNTIME_DIR/pipewire-0" ]',
    '! pgrep -u "$uid" -x pipewire',
    '! pgrep -u "$uid" -x wireplumber',
    'if [ ! -S "$XDG_RUNTIME_DIR/pulse/native" ]',
):
    assert guard in audio_install, f"audio-session must keep the no-double-start guard: {guard}"
assert "exec /usr/bin/faseela-audio-session" in install_script

# Desktop files advertise MIME handlers; desktop-file-utils builds the
# reverse application index that GIO/Thunar consumes. The MIME/desktop
# transaction trigger used to live here; it moved to shared-mime-info,
# which is installed in every graphical image, while desktop-file-utils
# is not in the Cinnamon/MATE closures — the trigger file never reached
# those images (QEMU round 8).
desktop_file_utils = recipe("desktop", "desktop-file-utils")
assert desktop_file_utils["package"]["version"] == "0.29"
assert desktop_file_utils["package"]["rel"] >= 5, (
    "Bump desktop-file-utils rel when moving the MIME trigger to shared-mime-info"
)
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(desktop_file_utils["package"]))
require_deps("desktop", "desktop-file-utils", "build", {"meson", "ninja", "pkgconf", "glib"})
require_deps("xfce", "xfce-session", "run", {"desktop-file-utils"})
desktop_post_install = desktop_file_utils["hooks"]["post_install"]
assert "[ -d /usr/share/applications ]" in desktop_post_install
assert "update-desktop-database -q /usr/share/applications" in desktop_post_install
desktop_install = desktop_file_utils["build"]["install"]
assert "transaction-hooks.d/10-desktop-mime-cache.sh" not in desktop_install, (
    "The MIME/desktop transaction trigger moved to shared-mime-info"
)
shared_mime_info = recipe("desktop", "shared-mime-info")
assert shared_mime_info["package"]["version"] == "2.4"
assert shared_mime_info["package"]["rel"] >= 3, (
    "Bump shared-mime-info rel when taking over the MIME trigger"
)
shared_mime_install = shared_mime_info["build"]["install"]
for required in (
    "usr/lib/nawa/transaction-hooks.d/10-desktop-mime-cache.sh",
    "[ -d /usr/share/mime ]",
    "update-mime-database /usr/share/mime",
    "[ -d /usr/share/applications ]",
    "update-desktop-database -q /usr/share/applications",
):
    assert required in shared_mime_install, (
        f"shared-mime-info must install the Nawa transaction trigger: {required}"
    )
xfce_session_hooks = recipe("xfce", "xfce-session").get("hooks", {})
assert "update-desktop-database" not in xfce_session_hooks.get("post_install", ""), (
    "xfce-session must not repeat the MIME refresh owned by shared-mime-info's Nawa transaction hook"
)

# XFCE must start the same audio supervisor and establish a private runtime dir
# before the desktop is launched from LightDM.
xfce_session = recipe("xfce", "xfce-session")
assert xfce_session["package"]["rel"] >= 14, (
    "Bump xfce-session rel when adding XFCE XDG Desktop Portal integration"
)
require_deps("xfce", "xfce-session", "run", {
    "audio-session", "xdg-desktop-portal", "xdg-desktop-portal-gtk",
})
xfce_session_install = xfce_session["build"]["install"]
assert "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml" not in xfce_session_install, (
    "The Xfconf channel file belongs to xfce4-session; the meta package must not ship a duplicate"
)
assert "xfconf-query" not in xfce_session.get("hooks", {}).get("post_install", ""), (
    "Package post_install must not start xfconf-query outside a user D-Bus session"
)
xfce_install = xfce_session_install
assert "OnlyShowIn=XFCE;" in xfce_install
assert "Exec=/usr/bin/faseela-audio-sess" in xfce_install
assert "xfce-portals.conf" not in xfce_install, (
    "The XFCE portal policy must have one owner: xfce4-session"
)
xfce4_session = recipe("xfce", "xfce4-session")
assert xfce4_session["package"]["rel"] >= 9, (
    "Bump xfce4-session rel when changing the XFCE D-Bus activation environment"
)
xfce4_install = xfce4_session["build"]["install"]
for required in (
    "usr/share/xdg-desktop-portal/xfce-portals.conf",
    "default=gtk",
    "org.freedesktop.impl.portal.FileChooser=gtk",
    "org.freedesktop.impl.portal.Secret=gnome-keyring",
    "org.freedesktop.impl.portal.Screenshot=none",
    "org.freedesktop.impl.portal.ScreenCast=none",
    "org.freedesktop.impl.portal.RemoteDesktop=none",
):
    assert required in xfce4_install, (
        f"XFCE portal policy must be owned by xfce4-session: {required}"
    )
assert "Exec=startxfce4" in xfce4_install
assert "/tmp/runtime-$uid" in xfce4_install
assert "chmod 700" in xfce4_install
assert "dbus-update-activation-environment DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_RUNTIME_DIR" in xfce4_install
assert "dbus-update-activation-environment XAUTHORITY" in xfce4_install
assert "grep -Fqx 'Exec=startxfce4'" in xfce4_install
assert "etc/xdg/xfce4/xfconf/xfce-perchannel-xml/xfce4-session.xml" in xfce4_install
assert '<property name="LaunchGNOME" type="bool" value="true"/>' in xfce4_install
assert "elif grep -Fq '<property name=\"compat\" type=\"empty\">'" in xfce4_install
assert "sed -i '/<\\/channel>/i" in xfce4_install
assert "xfconf_file" in xfce4_install and "sed -i" in xfce4_install, (
    "xfce4-session must update the upstream-owned Xfconf profile in place"
)
lightdm = recipe("greeter", "lightdm")
assert re.search(
    r"^\s*session\s+optional\s+pam_systemd\.so",
    lightdm["build"]["install"],
    re.MULTILINE,
), "LightDM PAM must register sessions through pam_systemd"

# LightDM, systemd-logind and Polkit must use one login1 session-tracking backend.
assert lightdm["package"]["rel"] >= 9
lightdm_install = lightdm["build"]["install"]
assert "pam_systemd.so class=user type=x11 desktop=xfce" in lightdm_install
assert "pam_systemd.so class=greeter type=x11 desktop=lightdm-greeter" in lightdm_install
require_deps("greeter", "lightdm", "run", {"systemd"})
require_deps("xfce", "xfce-session", "run", {"systemd", "xfce-polkit"})

polkit = recipe("desktop", "polkit")
assert polkit["package"]["rel"] >= 6, "Bump Polkit rel when wiring logind_dep into polkitd"
require_deps("desktop", "polkit", "build", {"systemd"})
require_deps("desktop", "polkit", "run", {"systemd"})
assert "-Dsession_tracking=logind" in polkit["build"]["configure"]
polkit_prepare = polkit["build"].get("prepare", "")
# Polkit 128 wires logind_dep into polkitd's own dependencies upstream
# (meson.build), so the 126-era prepare patch is gone and must stay gone.
assert polkit_prepare == "", (
    "Polkit's logind wiring is upstream in 128; the prepare patch must stay removed"
)

# systemd replaces elogind: it provides login1, libudev and pam_systemd.so.
systemd = recipe("system", "systemd")
assert systemd["package"]["version"] == "262.2"
require_deps("system", "systemd", "build", {"meson", "ninja", "pkgconf", "gperf", "libcap", "kmod", "linux-pam", "util-linux"})
assert "pamlibdir" in systemd["build"]["configure"], "pam_systemd.so must land in /usr/lib/security"
assert "usr/lib/systemd/systemd-logind" in systemd["build"]["install"]

jinja = recipe("devtools", "python-jinja2")
assert jinja["package"]["version"] == "3.1.6"
assert rs.sha256(jinja["package"]) == "2074b22a72caa65474902234b320d73463d6d4c223ee49f4b433495758356337"
require_deps("devtools", "python-jinja2", "run", {"python", "python-markupsafe"})
markupsafe = recipe("devtools", "python-markupsafe")
assert markupsafe["package"]["version"] == "3.0.4"
require_deps("devtools", "python-markupsafe", "run", {"python"})
xfce_polkit = recipe("xfce", "xfce-polkit")
assert xfce_polkit["package"]["version"] == "0.3"
polkit_configure_ac = (ROOT / "recipes" / "xfce" / "xfce-polkit" / "assets/upstream/configure.ac").read_text(encoding="utf-8")
assert "AM_INIT_AUTOMAKE([foreign])" in polkit_configure_ac, (
    "xfce-polkit is a small Autotools project without GNU standard files; "
    "use Automake foreign strictness to avoid requiring AUTHORS/NEWS/ChangeLog/README"
)
assert xfce_polkit["package"]["source_date_epoch"] == 1767225600, (
    "asset-only xfce-polkit builds must pin SOURCE_DATE_EPOCH for reproducible packages"
)
assert "workdir" not in xfce_polkit["package"], (
    "xfce-polkit uses recipe-local assets and the default source workspace; "
    "workdir is valid only with [[package.sources]]"
)
require_deps("xfce", "xfce-polkit", "build", {
    "autoconf", "automake", "pkgconf", "glib", "libxfce4ui", "polkit",
})
require_deps("xfce", "xfce-polkit", "run", {"glib", "libxfce4ui", "polkit"})
for asset in xfce_polkit["assets"]["include"]:
    assert asset.startswith("assets/upstream/"), (
        f"xfce-polkit asset include must match the recipe-root layout: {asset}"
    )
    assert (ROOT / "recipes" / "xfce" / "xfce-polkit" / asset).is_file(), (
        f"missing xfce-polkit upstream asset: {asset}"
    )
assert "assets/upstream/xfce-polkit.desktop.in" in xfce_polkit["assets"]["include"]
for required in (
    "usr/libexec/xfce-polkit",
    "etc/xdg/autostart/xfce-polkit.desktop",
    "OnlyShowIn=XFCE;",
):
    assert required in xfce_polkit["build"]["install"], (
        f"XFCE Polkit agent must be installed and scoped to XFCE: {required}"
    )

# Removable storage is integrated through system D-Bus -> UDisks2 -> GVfs.
libblockdev = recipe("desktop", "libblockdev")
assert libblockdev["package"]["version"] == "3.6.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(libblockdev["package"]))
require_deps("desktop", "libblockdev", "build", {
    "glib", "systemd", "kmod", "util-linux", "e2fsprogs",
    "libbytesize", "libnvme", "cryptsetup", "keyutils",
})
require_deps("desktop", "libblockdev", "run", {
    "glib", "systemd", "kmod", "util-linux", "e2fsprogs",
    "libbytesize", "libnvme", "cryptsetup", "keyutils", "mdadm",
})
libblockdev_configure = libblockdev["build"]["configure"]
for flag in (
    "--with-part", "--with-fs", "--with-loop", "--with-swap",
    "--with-crypto", "--with-mdraid", "--with-nvme", "--without-escrow",
    "--without-lvm",
):
    assert flag in libblockdev_configure, (
        f"libblockdev must enable UDisks2's mandatory plugins and omit escrow/LVM: {flag}"
    )
for flag in (
    "--without-btrfs", "--without-dm", "--without-lvm", "--without-lvm_dbus",
    "--without-mpath", "--without-smart", "--without-smartmontools", "--without-tools",
):
    assert flag in libblockdev_configure, (
        f"libblockdev should keep this optional storage stack disabled: {flag}"
    )
assert "--without-swap" not in libblockdev_configure, (
    "UDisks2 requires libblockdev-swap for its daemon"
)
assert "--without-loop" not in libblockdev_configure, (
    "UDisks2 requires libblockdev-loop for its Loop interface"
)
assert "--without-mdraid" not in libblockdev_configure, (
    "UDisks2 2.11.2 requires libblockdev-mdraid"
)
assert "--without-nvme" not in libblockdev_configure, (
    "UDisks2 2.11.2 requires libblockdev-nvme"
)

libbytesize = recipe("desktop", "libbytesize")
assert libbytesize["package"]["version"] == "2.12"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(libbytesize["package"]))
require_deps("desktop", "libbytesize", "build", {"gettext", "pcre2", "python"})
require_deps("desktop", "libbytesize", "run", {"pcre2"})

libnvme = recipe("desktop", "libnvme")
assert libnvme["package"]["version"] == "1.16.2"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(libnvme["package"]))
require_deps("desktop", "libnvme", "build", {"meson", "ninja", "pkgconf", "json-c"})
require_deps("desktop", "libnvme", "run", {"json-c"})

keyutils = recipe("system", "keyutils")
assert keyutils["package"]["version"] == "1.6.3"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(keyutils["package"]))

udisks2 = recipe("desktop", "udisks2")
assert udisks2["package"]["version"] == "2.12.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(udisks2["package"]))
require_deps("desktop", "udisks2", "run", {"dbus-system", "polkit", "libblockdev", "libgudev"})
udisks_configure = udisks2["build"]["configure"]
for flag in (
    "--with-systemdsystemunitdir=no", "--with-tmpfilesdir=no",
    "--with-udevdir=/usr/lib/udev", "--disable-smart",
):
    assert flag in udisks_configure, (
        f"UDisks2 must use Faseela's non-systemd paths and avoid unavailable optional SMART: {flag}"
    )
udisks_install = udisks2["build"]["install"]
for required in (
    "org.freedesktop.UDisks2.service",
    "org.freedesktop.UDisks2.conf",
    "org.freedesktop.UDisks2.policy",
    "80-udisks2.rules",
    "Exec=/usr/libexec/udisks2/udisksd",
    "sed -i '/^SystemdService=/d'",
    "! grep -q '^SystemdService='",
    "check_mount_policy org.freedesktop.udisks2.filesystem-mount yes",
    "check_mount_policy org.freedesktop.udisks2.filesystem-mount-system auth_admin_keep",
    "<allow_any>auth_admin",
    "<allow_inactive>auth_admin",
):
    assert required in udisks_install, f"UDisks2 install must provide/validate: {required}"
assert "runit" not in udisks2["depends"]["run"], (
    "UDisks2 is activated by dbus-system and must not get a duplicate runit daemon"
)

gvfs = recipe("desktop", "gvfs")
assert gvfs["package"]["version"] == "1.62.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(gvfs["package"]))
require_deps("desktop", "gvfs", "run", {"dbus", "udisks2", "libgudev", "fuse3", "gsettings-desktop-schemas"})
gvfs_configure = gvfs["build"]["configure"]
for flag in ("-D udisks2=true", "-D gudev=true", "-D logind=false",
             "-D systemduserunitdir=no", "-D tmpfilesdir=no"):
    assert flag in gvfs_configure, f"GVfs must provide UDisks2 volume monitoring without systemd: {flag}"

thunar = recipe("xfce", "thunar")
require_deps("xfce", "thunar", "run", {"gvfs", "tumbler"})
thunar_volman = recipe("xfce", "thunar-volman")
require_deps("xfce", "thunar-volman", "run", {"thunar", "gvfs", "udisks2", "dbus"})
require_deps("xfce", "xfce-session", "run", {"thunar", "thunar-volman", "gvfs", "udisks2"})
assert thunar_volman["package"]["rel"] >= 3
xfce_install = xfce_session["build"]["install"]
for required in (
    "thunar-daemon.desktop",
    "Exec=thunar --daemon",
    "TryExec=thunar",
    "OnlyShowIn=XFCE;",
    "chmod 644 %{pkgdir}/etc/xdg/autostart/thunar-daemon.desktop",
):
    assert required in xfce_install, f"Xfce must autostart the Thunar volume-manager host: {required}"
xfce_group = next(group for group in tomllib.loads(
    (ROOT / "groups.toml").read_text(encoding="utf-8")
)["group"] if group["id"] == "xfce")
assert "thunar-volman" in xfce_group["default"]
assert "thunar-volman" not in xfce_group["optional"]

# Clipman must install its panel icon assets and refresh the hicolor cache.
clipman = recipe("xfce", "xfce4-clipman-plugin")
assert clipman["package"]["rel"] >= 3, (
    "Bump Clipman rel when fixing missing panel icon assets/cache"
)
clipman_install = clipman["build"]["install"]
for icon_path in (
    "16x16/apps/xfce4-clipman-plugin.png",
    "24x24/apps/xfce4-clipman-plugin.png",
    "32x32/apps/xfce4-clipman-plugin.png",
    "48x48/apps/xfce4-clipman-plugin.png",
    "64x64/apps/xfce4-clipman-plugin.png",
    "scalable/apps/xfce4-clipman-plugin.svg",
    "16x16/apps/clipman-symbolic.svg",
):
    assert icon_path in clipman_install, (
        f"Clipman package must validate installed panel icon: {icon_path}"
    )
clipman_hook = clipman.get("hooks", {}).get("post_install", "")
assert 'if [ -s "$theme_dir/index.theme" ]; then' in clipman_hook, (
    "Clipman must skip icon-cache refresh in staging roots without hicolor/index.theme"
)
assert 'gtk-update-icon-cache --force "$theme_dir"' in clipman_hook, (
    "Clipman must refresh the hicolor icon cache when the theme index is installed"
)

# The default XFCE profile must carry the complete desktop integration set.
xfce_default = set(xfce_group["default"])
for package_name in (
    "xfce4-power-manager", "xfce4-notifyd", "xfce4-screenshooter",
    "xfce4-clipman-plugin", "network-manager-applet", "tumbler",
    "thunar-archive-plugin", "xarchiver", "mpv", "atril", "eom",
    "engrampa", "flatpak",
):
    assert package_name in xfce_default, f"{package_name} must be a default XFCE package"
assert "xfce4-clipman-plugin" not in xfce_group["optional"], (
    "Clipman is part of the default clipboard experience, not an optional-only plugin"
)

network_applet = recipe("desktop", "network-manager-applet")
assert network_applet["package"]["version"] == "1.36.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(network_applet["package"]))
assert network_applet["package"]["rel"] >= 2, (
    "Bump network-manager-applet rel when fixing its GSettings schema installation"
)
require_deps("desktop", "network-manager-applet", "run", {
    "network-manager", "libnma", "libsecret", "gnome-keyring", "dbus", "polkit",
})
applet_install = network_applet["build"]["install"]
for required in (
    "usr/share/glib-2.0/schemas/org.gnome.nm-applet.gschema.xml",
    'test -s "$schema"',
    "etc/xdg/autostart/nm-applet.desktop",
    "Exec=nm-applet",
):
    assert required in applet_install, f"NetworkManager applet install validation missing: {required}"
applet_hooks = network_applet.get("hooks", {})
assert "glib-compile-schemas /usr/share/glib-2.0/schemas" in applet_hooks.get("post_install", ""), (
    "network-manager-applet must rebuild the compiled GSettings database after installing its schema"
)

libnma = recipe("desktop", "libnma")
assert libnma["package"]["version"] == "1.10.6"
require_deps("desktop", "libnma", "run", {"gtk3", "gcr", "iso-codes", "network-manager"})
libsecret = recipe("desktop", "libsecret")
assert libsecret["package"]["version"] == "0.21.8.2"
require_deps("desktop", "libsecret", "run", {"glib", "libgcrypt"})

notifyd = recipe("xfce", "xfce4-notifyd")
require_deps("xfce", "xfce4-notifyd", "run", {"dbus"})
tumbler = recipe("xfce", "tumbler")
require_deps("xfce", "tumbler", "run", {"dbus"})

archive_plugin = recipe("xfce", "thunar-archive-plugin")
assert archive_plugin["package"]["version"] == "0.6.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(archive_plugin["package"]))
require_deps("xfce", "thunar-archive-plugin", "run", {"thunar", "xarchiver"})
xarchiver = recipe("xfce", "xarchiver")
assert xarchiver["package"]["version"] == "0.5.4.27"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(xarchiver["package"]))
require_deps("xfce", "xarchiver", "run", {"tar", "gzip", "bzip2", "xz", "zip", "unzip", "p7zip"})
xarchiver_configure_check = subprocess.run(
    ["bash", "-n"],
    input=xarchiver["build"]["configure"],
    text=True,
    capture_output=True,
    check=False,
)
assert xarchiver_configure_check.returncode == 0, (
    f"Xarchiver configure stub has invalid shell syntax: {xarchiver_configure_check.stderr}"
)
require_deps("xfce", "xfce-session", "run", {
    "xfce4-power-manager", "xfce4-notifyd", "xfce4-screenshooter",
    "xfce4-clipman-plugin", "network-manager-applet", "tumbler",
    "thunar-archive-plugin", "xarchiver",
})
xfce_flavor = tomllib.loads((ROOT / "flavors.toml").read_text(encoding="utf-8"))["flavor"]["iso-xfce"]
for package_name in (
    "xfce4-clipman-plugin", "network-manager-applet",
    "thunar-archive-plugin", "xarchiver",
):
    assert package_name in xfce_flavor["include"], (
        f"iso-xfce must include {package_name}"
    )

# Parse the actual shell snippets embedded in the affected recipes. This
# catches broken TOML multiline strings and shell quoting before package CI.
for category, package_name in (
    ("desktop", "audio-session"),
    ("desktop", "udisks2"),
    ("devtools", "python-jinja2"),
    ("devtools", "python-markupsafe"),
    ("greeter", "lightdm"),
    ("xfce", "xfce-polkit"),
    ("xfce", "xfce-session"),
    ("desktop", "network-manager-applet"),
    ("xfce", "xfce4-session"),
):
    recipe_install_script = recipe(category, package_name)["build"]["install"]
    result = subprocess.run(
        ["bash", "-n"],
        input=recipe_install_script,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, (
        f"{package_name} install script has invalid shell syntax: {result.stderr}"
    )


# --- desktop session packages added with the wlr portal, panel and fonts ----
# Every autostarted program must be a run dependency of the session package:
# the flavor installs only what the recipe graph pulls in.
require_deps("desktop", "gui-session", "run", {
    "xdg-desktop-portal-wlr", "mako", "waybar", "xdg-user-dirs",
    "pavucontrol", "noto-fonts", "noto-fonts-arabic", "noto-naskh-arabic", "noto-color-emoji",
})
for program in ("exec mako", "exec waybar", "exec xdg-user-dirs-update"):
    assert program in install_script, f"gui-session must autostart: {program}"

# The ScreenCast backend: basu replaces libsystemd for sd-bus, inih parses
# its config, and the systemd user unit must not be installed.
portal_wlr = recipe("desktop", "xdg-desktop-portal-wlr")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(portal_wlr["package"]))
require_deps("desktop", "xdg-desktop-portal-wlr", "run", {"xdg-desktop-portal", "pipewire", "basu", "inih"})
for flag in ("-D sd-bus-provider=basu", "-D systemd=disabled"):
    assert flag in portal_wlr["build"]["configure"], (
        f"xdg-desktop-portal-wlr must build without systemd: {flag}"
    )

basu = recipe("desktop", "basu")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(basu["package"]))
assert "-D audit=false" in basu["build"]["configure"], "basu must not require the audit library"

# The notification daemon and the status bar, both on basu's sd-bus.
mako = recipe("desktop", "mako")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(mako["package"]))
assert "basu" in mako["depends"]["run"], "mako speaks D-Bus through basu's sd-bus"
assert "-D sd-bus-provider=basu" in mako["build"]["configure"]

waybar = recipe("desktop", "waybar")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(waybar["package"]))
for flag in ("-D systemd=disabled", "-D man-pages=disabled", "-D logind=disabled"):
    assert flag in waybar["build"]["configure"], f"waybar must not need systemd: {flag}"
require_deps("desktop", "waybar", "run", {"gtk-layer-shell", "fmt", "spdlog", "jsoncpp", "gtkmm"})
# Waybar's tray is optional upstream; require the GTK3 D-Bus menu module so
# Meson cannot silently publish a bar without StatusNotifier support.
dbusmenu = recipe("desktop", "libdbusmenu")
assert dbusmenu["package"]["version"] == "18.10.20180917"
assert dbusmenu["package"]["rel"] >= 3
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(dbusmenu["package"]))
assert rs.primary(dbusmenu["package"]).get("strip_components") == 1, (
    "Debian's repacked orig archive extracts under the bzr revision name without +repack1; "
    "strip it so the build runs from that single source directory"
)
require_deps("desktop", "libdbusmenu", "build", {
    "pkgconf", "glib", "gtk3", "autoconf", "automake", "libtool", "gettext",
})
require_deps("desktop", "libdbusmenu", "run", {"glib", "gtk3"})
assert "autoreconf -fi" in dbusmenu["build"]["prepare"], (
    "The Debian orig archive omits generated configure; regenerate it before configure"
)
assert "IT_PROG_INTLTOOL" in dbusmenu["build"]["prepare"]
assert "AM_CONDITIONAL([ENABLE_GTK_DOC], [false])" in dbusmenu["build"]["prepare"], (
    "Keep the disabled gtk-doc conditional defined because tests/Makefile.am references it"
)
require_deps("desktop", "waybar", "build", {"libdbusmenu"})
require_deps("desktop", "waybar", "run", {"libdbusmenu"})
assert "-D dbusmenu-gtk=enabled" in waybar["build"]["configure"], (
    "Waybar must fail Meson configure when the GTK3 StatusNotifier dependency is missing"
)


# Telegram and other Qt tray clients look up org.kde.StatusNotifierWatcher.
# Waybar's tray module owns the name inside the already-running bar. Do not
# provide a D-Bus activation .service for the watcher: Exec=waybar would launch
# a second independent bar whenever the name was not owned yet.
assert '"tray"' in waybar["build"]["install"], "Waybar's packaged config must enable its tray module"
assert install_script.count("exec waybar") == 1, "Sway must start exactly one Waybar instance"
assert "org.kde.StatusNotifierWatcher.service" not in install_script, (
    "Do not D-Bus-activate Waybar: it can start a duplicate status bar"
)
assert "Exec=/usr/bin/waybar" not in install_script
assert session["package"]["rel"] >= 21, "Bump gui-session rel for single-instance Waybar startup"
assert session["package"]["rel"] >= 22, "Bump gui-session rel when changing Xwayland startup"
assert session["package"]["rel"] >= 27, (
    "Bump gui-session rel when transferring faseela-audio-session ownership"
)
assert session["package"]["rel"] >= 31, (
    "Bump gui-session rel when defaulting XDG_CURRENT_DESKTOP in the tty launch path"
)
# QEMU Sway ISO test 2026-11-30 (fresh ISO run 46387543086): Waybar never
# painted because faseela-audio-session aborted with
# "unsupported desktop session: unset" — XDG_CURRENT_DESKTOP is unset when
# sway is launched as a plain `sway` from a tty, and only start-sway set it.
# /etc/profile.d/gui-session.sh is sourced by every login shell, so it must
# set the variable too; it may only fill it in when unset so a session
# launcher's own value is never clobbered. Assert against the profile.d
# heredoc specifically: start-sway already exports it, which is not the fix.
gui_session_sh = re.search(
    r"cat > \%\{pkgdir\}/etc/profile\.d/gui-session\.sh <<'EOF'\n(.*?)\nEOF",
    install_script,
    re.DOTALL,
)
assert gui_session_sh, "gui-session must install /etc/profile.d/gui-session.sh"
assert ': "${XDG_CURRENT_DESKTOP:=sway}"' in gui_session_sh.group(1), (
    "gui-session.sh must default XDG_CURRENT_DESKTOP to sway for a plain sway launch from a tty"
)
assert "export XDG_CURRENT_DESKTOP" in gui_session_sh.group(1), (
    "gui-session.sh must export XDG_CURRENT_DESKTOP so sway's children inherit it"
)
assert "cat > %{pkgdir}/usr/bin/faseela-audio-session" not in install_script, (
    "gui-session must not own the helper now provided by audio-session"
)
assert "xwayland force" in install_script, (
    "Start Xwayland immediately so X11-only Qt applications can use the XCB platform"
)
assert "00-xwayland.conf" in install_script, (
    "gui-session must persist the Xwayland startup setting in the Sway config drop-ins"
)

# --- regression coverage for package build failures seen in CI ------------
# These assertions cover build-time requirements, not just the final session
# dependency graph, so package selection cannot silently omit a required API.
basu = recipe("desktop", "basu")
assert "gperf" in basu["depends"]["build"], "basu's Meson configure requires gperf"

# Cinnamon shell startup deps (QEMU Cinnamon ISO test 2026-11-30): the shell
# died at startup twice — first /usr/bin/cinnamon-launcher failed with
# "ModuleNotFoundError: No module named 'setproctitle'" (it also imports
# psutil, which was likewise missing from the ISO), then the shell itself
# died with "Typelib file for namespace 'IBus' (any version) not found"
# from js/ui/keyboardManager.js. All three are runtime requirements of the
# cinnamon package, so they live in its run deps.
# (QEMU Cinnamon ISO retest 2026-12-01, run 46556322388: the same bug class
# struck two namespaces further along — the shell died with "Typelib file
# for namespace 'AccountsService' (any version) not found" from
# js/ui/polkitAuthenticationAgent.js:25, and cinnamon-killer-daemon died
# with "ValueError: Namespace Keybinder not available". Both typelibs are
# runtime requirements of the cinnamon package too.)
# (QEMU Cinnamon ISO retest round 3, 2026-12-01, run 46579571050: the same
# bug class struck three applets further along — calendar + power failed on
# "Typelib file for namespace 'UPowerGlib' (any version) not found" and
# network on "Typelib file for namespace 'NMA' (any version) not found".
# upower + libnma are runtime requirements of the cinnamon package too.)
require_deps("cinnamon", "cinnamon", "run", {"setproctitle", "psutil", "ibus", "accountsservice", "keybinder-3.0", "upower", "libnma"})

# The AccountsService + Keybinder typelibs must actually be built: both
# providers ship them only when introspection is on (same treatment PR #252
# gave ibus), with a build-time assert that the gir/typelib land in the
# package.
accts = recipe("base", "accountsservice")
assert "-Dintrospection=true" in accts["build"]["configure"]
assert "AccountsService-1.0.gir" in accts["build"]["install"]
assert "AccountsService-1.0.typelib" in accts["build"]["install"]
keybinder = recipe("desktop", "keybinder-3.0")
assert "--enable-introspection=yes" in keybinder["build"]["configure"]
assert "Keybinder-3.0.gir" in keybinder["build"]["install"]
assert "Keybinder-3.0.typelib" in keybinder["build"]["install"]

# Cinnamon screensaver needs the Python xapp module (same retest: its
# util/utils.py does `import xapp.os` and died with "ModuleNotFoundError:
# No module named 'xapp'").
pxapp = recipe("cinnamon", "python-xapp")
assert pxapp["package"]["rel"] >= 2
require_deps("cinnamon", "cinnamon-screensaver", "run", {"python", "python-xapp"})

# Cinnamon default session (same QEMU test, run 46387543086): the shared
# fragment /etc/lightdm/lightdm.conf.d/50-faseela-xfce.conf (installed by
# lightdm-gtk-greeter) says user-session=xfce, but the Cinnamon image ships
# only cinnamon.desktop + cinnamon2d.desktop under /usr/share/xsessions/.
# The greeter-login path survived because the greeter requests the cinnamon
# session itself (lightdm.log: "Running command /usr/bin/lightdm-session
# cinnamon-session-cinnamon", no "Failed to find session configuration
# xfce" line) — but autologin uses the configured default and fails exactly
# as MATE did ("Seat seat0: Failed to find session configuration xfce" /
# "Can't find session 'xfce'", LightDM falls back to the greeter). The
# shared fragment must keep user-session=xfce (XFCE needs it), so the
# Cinnamon session meta-package installs an override: LightDM reads conf.d
# files in lexical order with later files overriding earlier keys, so
# 60-faseela-cinnamon.conf wins over 50-faseela-xfce.conf for user-session.
cinn_session = recipe("cinnamon", "cinnamon-desktop-session")
assert cinn_session["package"]["rel"] >= 3, (
    "Bump cinnamon-desktop-session rel when adding the LightDM default-session override"
)
cinn_session_install = cinn_session["build"]["install"]
for required in (
    "etc/lightdm/lightdm.conf.d/60-faseela-cinnamon.conf",
    "[Seat:*]",
    "user-session=cinnamon",
):
    assert required in cinn_session_install, (
        f"cinnamon/cinnamon-desktop-session: missing LightDM default-session override: {required}"
    )
assert "greeter-session=" not in cinn_session_install, (
    "cinnamon/cinnamon-desktop-session: the override must only fix "
    "user-session; greeter-session stays owned by the shared fragment"
)
cinn_fragment = re.search(
    r"cat > %\{pkgdir\}/etc/lightdm/lightdm\.conf\.d/(\S+\.conf)",
    cinn_session_install,
)
assert cinn_fragment is not None, (
    "cinnamon/cinnamon-desktop-session: could not find the LightDM override filename"
)
assert cinn_fragment.group(1) > "50-faseela-xfce.conf", (
    "The override filename must sort after 50-faseela-xfce.conf so LightDM "
    "reads it later and its user-session wins"
)
assert "cat > %{pkgdir}/etc/lightdm/lightdm.conf.d/50-faseela-xfce.conf" not in cinn_session_install, (
    "cinnamon/cinnamon-desktop-session: must not own or rewrite the shared fragment"
)

# MATE input driver + default session (same QEMU test, run 46387543086): the
# MATE image shipped no X input driver at all — xf86-input-libinput was
# absent, so nobody could type or click in any X session — and the shared
# fragment /etc/lightdm/lightdm.conf.d/50-faseela-xfce.conf (installed by
# lightdm-gtk-greeter) says user-session=xfce, but the MATE image ships only
# mate.desktop under /usr/share/xsessions/. The greeter-login path failed
# ("Seat seat0: Failed to find session configuration xfce" / "Can't find
# session 'xfce'", LightDM falls back to the greeter); the desktop itself
# ran fully healthy via live autologin-session=mate. The shared fragment
# must keep user-session=xfce (XFCE needs it), so the MATE session
# meta-package installs an override: LightDM reads conf.d files in lexical
# order with later files overriding earlier keys, so 60-faseela-mate.conf
# wins over 50-faseela-xfce.conf for user-session.
mate_session = recipe("mate", "mate-session")
assert mate_session["package"]["rel"] >= 3, (
    "Bump mate-session rel when adding the input driver and LightDM default-session override"
)
require_deps("mate", "mate-session", "run", {"xf86-input-libinput"})
mate_session_install = mate_session["build"]["install"]
for required in (
    "etc/lightdm/lightdm.conf.d/60-faseela-mate.conf",
    "[Seat:*]",
    "user-session=mate",
):
    assert required in mate_session_install, (
        f"mate/mate-session: missing LightDM default-session override: {required}"
    )
assert "greeter-session=" not in mate_session_install, (
    "mate/mate-session: the override must only fix "
    "user-session; greeter-session stays owned by the shared fragment"
)
mate_fragment = re.search(
    r"cat > %\{pkgdir\}/etc/lightdm/lightdm\.conf\.d/(\S+\.conf)",
    mate_session_install,
)
assert mate_fragment is not None, (
    "mate/mate-session: could not find the LightDM override filename"
)
assert mate_fragment.group(1) > "50-faseela-xfce.conf", (
    "The override filename must sort after 50-faseela-xfce.conf so LightDM "
    "reads it later and its user-session wins"
)
assert "cat > %{pkgdir}/etc/lightdm/lightdm.conf.d/50-faseela-xfce.conf" not in mate_session_install, (
    "mate/mate-session: must not own or rewrite the shared fragment"
)

# Budgie seat service (iso-budgie GUI run 49445142602): once the
# greeter could receive input, login reached startbudgielabwc and
# labwc died instantly — libseat here is seatd-only (logind backend
# disabled) and nothing enabled seatd.service, so no backend could
# open a seat. The session package must depend on seatd-systemd,
# like gui-session (Sway) and hyprland-session do.
# Budgie greeter input driver (iso-budgie GUI runs 49415357750,
# 49427578077, 49430591248, 49432389227): the Budgie session is
# Wayland-only (labwc), so its session package omitted
# xf86-input-libinput — but the LightDM GTK greeter runs on Xorg and
# xorg-server ships no input driver. The greeter painted and
# authenticated the passwordless live user ("User live authorized"),
# yet Enter, Alt+L, Tab+Enter and an OCR-located click on Log In all
# did nothing and no start-session request ever reached the daemon:
# no input event could reach the greeter. Same bug class as MATE
# above; the session package must depend on the driver for its
# greeter even though the desktop itself never uses Xorg.
budgie_session = recipe("budgie", "budgie-desktop-session")
assert budgie_session["package"]["rel"] >= 5, (
    "Bump budgie-desktop-session rel when adding the greeter input driver "
    "and the seatd service"
)
require_deps(
    "budgie",
    "budgie-desktop-session",
    "run",
    {"xf86-input-libinput", "seatd-systemd"},
)
# Budgie wallpaper vendor override (iso-budgie GUI runs 49473059430,
# 49478540815): budgie-desktop ships
# [org.gnome.desktop.background:Budgie] picture-uri=default.jpg
# (screensaver too) in its own gschema override, and GLib vendor
# overrides beat plain overrides when XDG_CURRENT_DESKTOP=Budgie.
# Faseela's plain picture-uri therefore never reached
# budgie-daemon: swaybg ran on backgrounds/budgie/default.jpg,
# which this tree's swaybg (no gdk-pixbuf, PNG only) cannot load,
# so the panel painted over a pure-black wallpaper. The session
# override must repeat the Faseela wallpaper as :Budgie vendor
# sections (background + screensaver).
assert budgie_session["package"]["rel"] >= 6, (
    "Bump budgie-desktop-session rel when adding the :Budgie vendor "
    "wallpaper override sections"
)
budgie_override = (
    ROOT / "recipes" / "budgie" / "budgie-desktop-session" / "assets"
    / "90-faseela-budgie.gschema.override"
).read_text(encoding="utf-8")
for section in ("[org.gnome.desktop.background:Budgie]",
                "[org.gnome.desktop.screensaver:Budgie]"):
    assert section in budgie_override, (
        f"90-faseela-budgie.gschema.override must carry {section} with "
        "the Faseela wallpaper, or budgie-desktop's vendor override "
        "(default.jpg) wins in-session and swaybg paints black"
    )
assert budgie_override.count(
    "picture-uri='file:///usr/share/backgrounds/faseela/default.png'"
) >= 3, "Faseela picture-uri must cover plain, :Budgie background and :Budgie screensaver"

# Enlightenment first boot (iso-enlightenment GUI run 49525016265):
# a fresh live user landed in the first-run wizard (default
# profile, wizard module only: no Faseela wallpaper, polkit module
# off, blueman-applet dead without a systray) even though the
# shipped profile.cfg reads "standard". The enlightenment recipe
# must copy the patched standard profile over the default profile
# in prepare, so whichever profile name resolves on first boot is
# the full Faseela desktop.
_enlightenment = recipe("enlightenment", "enlightenment")
assert _enlightenment["package"]["rel"] >= 3, (
    "Bump enlightenment rel when making the default profile the "
    "Faseela standard profile"
)
_e_prepare = _enlightenment["build"]["prepare"]
assert "cp data/config/standard/e.src data/config/default/e.src" in _e_prepare, (
    "enlightenment prepare must copy the standard profile over the "
    "wizard-only default profile, or first boot lands in the wizard"
)
assert "data/config/default/meson.build" in _e_prepare

# The IBus typelib only exists when the ibus recipe builds with introspection.
ibus = recipe("desktop", "ibus")
assert "-Dintrospection=true" in ibus["build"]["configure"], (
    "ibus must build with introspection so it ships IBus-1.0.gir/.typelib"
)
require_deps("desktop", "ibus", "build", {"gobject-introspection", "glib-gir", "setuptools"})
assert "IBus-1.0.typelib" in ibus["build"]["install"]

# The UPowerGlib + NMA typelibs only exist when their recipes build with
# introspection (same bug class as ibus: the Cinnamon applets fail to import
# without them — QEMU Cinnamon ISO retest round 3, 2026-12-01).
upower = recipe("desktop", "upower")
assert "introspection=enabled" in upower["build"]["configure"], (
    "upower must build with introspection so it ships UPowerGlib-1.0.gir/.typelib"
)
require_deps("desktop", "upower", "build", {"gobject-introspection", "glib-gir", "setuptools"})
assert "UPowerGlib-1.0.gir" in upower["build"]["install"]
assert "UPowerGlib-1.0.typelib" in upower["build"]["install"]
libnma = recipe("desktop", "libnma")
assert "-Dintrospection=true" in libnma["build"]["configure"], (
    "libnma must build with introspection so it ships NMA-1.0.gir/.typelib"
)
require_deps("desktop", "libnma", "build", {"gobject-introspection", "glib-gir", "setuptools"})
assert "NMA-1.0.gir" in libnma["build"]["install"]
assert "NMA-1.0.typelib" in libnma["build"]["install"]

deno = recipe("devtools", "deno")
assert rs.url(deno["package"]).endswith(".zip")
assert "unzip" in deno["depends"]["build"]
assert "unzip " in deno["build"]["install"] and "install -Dm755 deno " in deno["build"]["install"]

libxkbfile = recipe("xorg", "libxkbfile")
assert libxkbfile["build"]["configure"].startswith("meson setup "), (
    "libxkbfile 1.2.0 uses Meson; do not invoke the removed Autoconf configure script"
)
assert {"meson", "ninja"} <= set(libxkbfile["depends"]["build"])

xkbcommon = recipe("libs", "libxkbcommon")
assert "-D enable-xkbregistry=true" in xkbcommon["build"]["configure"]
require_deps("desktop", "waybar", "build", {"libxkbcommon"})
require_deps("desktop", "waybar", "run", {"libxkbcommon"})

libpulse = recipe("media", "libpulse")
assert {"glib"} <= set(libpulse["depends"]["build"])
assert "glib" in libpulse["depends"]["run"]
assert "-D glib=enabled" in libpulse["build"]["configure"]

arabic = recipe("desktop", "noto-fonts-arabic")
arabic_install = arabic["build"]["install"]
assert "curl " not in arabic_install and "wget " not in arabic_install, (
    "Arabic font installation must not fetch a second archive inside the offline sandbox"
)
assert "noto-naskh-arabic" in session["depends"]["run"], (
    "Noto Naskh Arabic must be installed through its own pinned recipe"
)

yt_dlp = recipe("tools", "yt-dlp")
yt_install = yt_dlp["build"]["install"]
assert "install -Dm755 yt-dlp" in yt_install
assert "curl " not in yt_install and "wget " not in yt_install, (
    "yt-dlp installation must not download its man page inside the offline sandbox"
)

# Fonts: the session ships Latin/Greek/Cyrillic, Arabic and color emoji, all
# under OFL, all hashed, all refreshing the fontconfig cache on install.
for name in ("noto-fonts", "noto-fonts-arabic", "noto-naskh-arabic", "noto-color-emoji"):
    fonts = recipe("desktop", name)
    assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(fonts["package"])), f"{name} sha256 must be pinned"
    assert fonts["package"]["license"] == ["OFL-1.1"]
    assert "fc-cache" in fonts.get("hooks", {}).get("post_install", "")
    assert "fontconfig" in fonts["depends"]["run"]
naskh = recipe("desktop", "noto-naskh-arabic")
assert naskh["package"]["version"] == "2.021"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(naskh["package"]))
assert "NotoNaskhArabic/hinted/ttf/*.ttf" in naskh["build"]["install"]

# Xwayland: wlroots enables the feature and sway picks it up; the session
# inherits it through wlroots' run dependency.
wlroots = recipe("desktop", "wlroots")
assert "-D xwayland=enabled" in wlroots["build"]["configure"], "wlroots must build Xwayland support"
assert "xwayland" in wlroots["depends"]["run"], "wlroots must run-depend on the Xwayland server"
sway = recipe("desktop", "sway")
assert sway["package"]["rel"] >= 3, "Bump sway rel when wlroots gains Xwayland support"
xkbcomp = recipe("xorg", "xkbcomp")
assert xkbcomp["package"]["version"] == "1.5.0"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(xkbcomp["package"]))
assert {"libX11", "libxkbfile"} <= set(xkbcomp["depends"]["run"]), (
    "xkbcomp must ship its X11 and XKB file library runtime dependencies"
)
assert "install" in xkbcomp["build"] and "DESTDIR=%{pkgdir}" in xkbcomp["build"]["install"]

xwayland = recipe("desktop", "xwayland")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(xwayland["package"]))
for flag in ("-D xdmcp=false", "-D xdm-auth-1=false", "-D systemd_notify=false"):
    assert flag in xwayland["build"]["configure"], f"Xwayland must not need extra daemons: {flag}"
assert xwayland["package"]["rel"] >= 2, "Bump Xwayland rel when changing its XKB runtime"
assert {"xkbcomp", "xkeyboard-config"} <= set(xwayland["depends"]["run"]), (
    "Xwayland must install xkbcomp and the XKB rules/layout data it uses at startup"
)

assert session["package"]["rel"] >= 24, "Bump gui-session rel for Secret portal and UPower integration"
for required in (
    "mkdir -p /tmp/.X11-unix",
    "chown root:root /tmp/.X11-unix",
    "chmod 1777 /tmp/.X11-unix",
):
    assert required in session["hooks"]["post_install"], (
        f"gui-session must establish secure X11 socket directory ownership: {required}"
    )

# pavucontrol mixes PipeWire's PulseAudio server on the gtkmm 3 stack.
pavucontrol = recipe("desktop", "pavucontrol")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(pavucontrol["package"]))
require_deps("desktop", "pavucontrol", "run", {"gtkmm", "libpulse"})
assert "pavucontrol.desktop" in pavucontrol["build"]["install"]

# xdg-user-dirs ships the update helper the session autostarts.
user_dirs = recipe("desktop", "xdg-user-dirs")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(user_dirs["package"]))

# NetworkManager's dispatcher is D-Bus-activated, not a persistent runit
# service. The package install step must validate all three staged artifacts
# and ensure the activation descriptor points at the installed executable.
nm = recipe("desktop", "network-manager")
assert nm["package"]["rel"] >= 4, "Bump NetworkManager rel for dispatcher packaging checks"
assert "dbus-system" in nm["depends"]["run"]
nm_install = nm["build"]["install"]
for required in (
    "usr/libexec/nm-dispatcher",
    "usr/share/dbus-1/system-services/org.freedesktop.nm_dispatcher.service",
    "usr/share/dbus-1/system.d/nm-dispatcher.conf",
    "test -x \"$NM_DISPATCHER\"",
    "test -s \"$NM_DISPATCHER_SERVICE\"",
    "Name=org.freedesktop.nm_dispatcher",
    "Exec=/usr/libexec/nm-dispatcher",
    "User=root",
    "test -s \"$NM_DISPATCHER_POLICY\"",
):
    assert required in nm_install, f"NetworkManager install validation is missing: {required}"
assert "nm-dispatcher" not in nm.get("depends", {}).get("run", []), (
    "nm-dispatcher is part of NetworkManager and must not be modeled as a separate service package"
)

xdg = recipe("desktop", "xdg-utils")
assert xdg["package"]["version"] == "1.2.1"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(xdg["package"]))
assert "./configure" in xdg["build"]["configure"]
assert "make DESTDIR=%{pkgdir} install" in xdg["build"]["install"]
assert {"bash", "dbus", "file", "glib"} <= set(xdg["depends"]["run"])

rsync = recipe("tools", "rsync")
assert rsync["package"]["name"] == "rsync"

gkr = recipe("desktop", "gnome-keyring")
assert gkr["package"]["version"] == "51.1"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(gkr["package"]))
assert {"dbus", "glib", "gcr", "libgcrypt", "p11-kit"} <= set(gkr["depends"]["run"])
gkr_configure = gkr["build"]["configure"]
for flag in ("-Dsystemd=disabled", "-Dpam=false", "-Dssh-agent=false"):
    assert flag in gkr_configure, f"gnome-keyring must not require systemd/PAM/SSH agent: {flag}"


gudev = recipe("libs", "libgudev")
assert gudev["package"]["version"] == "238"
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(gudev["package"]))
assert rs.sha256(gudev["package"]) != "0" * 64, "libgudev source checksum must be pinned"
require_deps("libs", "libgudev", "build", {"meson", "ninja", "pkgconf", "glib", "systemd"})
require_deps("libs", "libgudev", "run", {"glib", "systemd"})
assert "-D gtk_doc=false" in gudev["build"]["configure"]

upower = recipe("desktop", "upower")
assert upower["package"]["version"] == "1.91.5"
assert upower["package"]["rel"] >= 2, "Bump UPower rel when fixing build metadata"
assert rs.primary(upower["package"]).get("strip_components") == 1, (
    "UPower GitLab archives extract into upower-v<version>; configure must run from that source tree"
)
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(upower["package"]))
require_deps("desktop", "upower", "build", {
    "meson", "ninja", "pkgconf", "glib", "libgudev", "libusb", "polkit",
})
require_deps("desktop", "upower", "run", {
    "dbus-system", "glib", "libgudev", "libusb", "polkit",
})
upower_configure = upower["build"]["configure"]
for flag in ("-D gtk-doc=false", "-D man=false", "-D systemdsystemunitdir=no",
             "-D udevrulesdir=/usr/lib/udev/rules.d"):
    assert flag in upower_configure, f"UPower must be built without systemd units: {flag}"
upower_install = upower["build"]["install"]
for required in (
    "usr/share/dbus-1/system-services/org.freedesktop.UPower.service",
    "usr/share/dbus-1/system.d/org.freedesktop.UPower.conf",
    "Name=org.freedesktop.UPower",
    "Exec=/usr/libexec/upowerd",
    "test -x",
):
    assert required in upower_install, f"UPower must ship system D-Bus activation: {required}"
assert "runit" not in upower.get("depends", {}).get("run", []), (
    "UPower is D-Bus-activated on demand; dbus-system, not a dedicated runit service, owns the bus"
)

libusb = recipe("libs", "libusb")
assert libusb["package"]["version"] == "1.0.30"
assert libusb["package"]["rel"] >= 2
assert rs.sha256(libusb["package"]) == "fea36f34f9156400209595e300840767ab1a385ede1dc7ee893015aea9c6dbaf"

gcr = recipe("desktop", "gcr")
assert {"glib", "libgcrypt", "p11-kit"} <= set(gcr["depends"]["run"])
assert "-Dsystemd=disabled" in gcr["build"]["configure"]
assert gcr["package"]["rel"] >= 2, "Bump GCR rel for the optional ssh-agent Meson fix"
gcr_configure = gcr["build"]["configure"]
assert "-Dssh_agent=false" in gcr_configure
assert "ssh_add_path = ''" in gcr_configure
assert "ssh_agent_path = ''" in gcr_configure
assert "find_program('ssh-add'" in gcr_configure

p11 = recipe("system", "p11-kit")
assert p11["package"]["version"] == "0.26.6"
assert "-Dsystemd=disabled" in p11["build"]["configure"]
assert "-Dtrust_module=disabled" in p11["build"]["configure"]
assert "libffi" in p11["depends"]["run"]

gcrypt = recipe("system", "libgcrypt")
assert "libgpg-error" in gcrypt["depends"]["run"]
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(gcrypt["package"]))
libgpg = recipe("system", "libgpg-error")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(libgpg["package"]))

readme = (ROOT / "recipes" / "desktop" / "README.md").read_text(encoding="utf-8")
assert "org.freedesktop.secrets.service" in readme
assert "does not automatically unlock" in readme
assert "no D-Bus" not in readme


kernel = recipe("boot", "linux")
assert kernel["package"]["rel"] >= 21, "Bump linux rel when changing portal sandbox requirements"
kernel_config = kernel["build"]["configure"]
for option in ("NAMESPACES", "USER_NS", "FUSE_FS"):
    assert f"--enable {option}" in kernel_config, f"kernel config no longer enables {option}"
first_config_line = next(line for line in kernel_config.splitlines() if "--enable FW_LOADER" in line)
assert first_config_line.endswith("\\\\") is False and first_config_line.endswith("\\"), (
    "Kernel scripts/config command must end with exactly one shell continuation backslash"
)
for option in ("CONFIG_NAMESPACES", "CONFIG_USER_NS", "CONFIG_FUSE_FS"):
    assert f"require_config {option} y" in kernel_config

# --- Faseela themes: one shared Dark (+ Light) theme for every desktop -----
# The theme is Adwaita 3.24.52's SCSS (from the gtk3 tarball) recolored to
# the macOS design language — light: window #F0F0F0 / content white / text
# #1D1D1F; dark: window #323232 / content #2E2E2E / text #F5F5F7; accent
# macOS blue #0A84FF in both variants. Only the eight base variables in
# _colors.scss change — the rest of Adwaita derives from them. The SCSS is
# compiled with sassc at build time (same flags gtk's own meson build
# uses); before the recolor that compile was verified locally to reproduce
# upstream's shipped gtk-contained.css byte-for-byte. The traffic-light
# headerbar buttons (red #FF5F57 / yellow #FEBC2E / green #28C840 circles
# on the left) come from assets/gtk-macos-overrides.css, appended to the
# compiled CSS — the base variables cannot express them. (The brand mark,
# logo, boot splash and GRUB theme stay lapis+gold; this is the desktop
# look only.)
themes = recipe("desktop", "faseela-themes")
assert themes["package"]["version"] == "1.0"
assert themes["package"]["rel"] >= 10, "Bump faseela-themes rel when changing its shipped files"
assert themes["package"]["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa"
themes_source = themes["package"]["sources"][0]
assert themes_source["url"] == "https://download.gnome.org/sources/gtk/3.24/gtk-3.24.52.tar.xz"
assert themes_source["sha256"] == "80931fa472a77b9a164f6740e3c0b444fac6770054632d35a7ff9d679e5e7b9f"
assert {"sassc", "python"} <= set(themes["depends"]["build"])
assert "sassc" in themes["depends"]["build"]
for asset in (
    "patches/faseela-colors.patch",
    "index.theme-dark",
    "index.theme-light",
    "metacity-1/metacity-theme-3-dark.xml",
    "metacity-1/metacity-theme-3-light.xml",
    "metacity-1/metacity-theme-1-dark.xml",
    "metacity-1/metacity-theme-1-light.xml",
    "xfwm4/themerc-dark",
    "xfwm4/themerc-light",
    "xfwm4/gen-buttons.py",
    "assets/gtk-macos-overrides.css",
):
    assert asset in themes["assets"]["include"], f"faseela-themes is missing asset: {asset}"
    assert (ROOT / "recipes" / "desktop" / "faseela-themes" / asset).is_file()
themes_patch = (ROOT / "recipes" / "desktop" / "faseela-themes" / "patches" / "faseela-colors.patch").read_text(encoding="utf-8")
assert "Faseela recolor" in themes_patch
assert "#0A84FF" in themes_patch
assert "#F0F0F0" in themes_patch
assert "#323232" in themes_patch
assert "#2E2E2E" in themes_patch
assert "gtk/theme/Adwaita/_colors.scss" in themes_patch
assert "patches/faseela-colors.patch" in themes["build"]["prepare"]
assert "sassc -a -M -t compact gtk/theme/Adwaita/gtk-contained.scss" in themes["build"]["compile"]
assert "sassc -a -M -t compact gtk/theme/Adwaita/gtk-contained-dark.scss" in themes["build"]["compile"]
assert "assets/gtk-macos-overrides.css" in themes["build"]["compile"], (
    "The compile must append the macOS traffic-light overrides to the built CSS"
)
assert "#3584e4" in themes["build"]["compile"], (
    "The compile must guard against Adwaita blue surviving the recolor"
)
themes_install = themes["build"]["install"]
for required in (
    '"$theme_dir/gtk-3.0/gtk.css"',
    '"$theme_dir/gtk-3.0/gtk-dark.css"',
    '"$theme_dir/metacity-1/metacity-theme-3.xml"',
    '"$theme_dir/metacity-1/metacity-theme-1.xml"',
    '"$theme_dir/xfwm4/themerc"',
    "xfwm4/gen-buttons.py",
    "close-active.xpm",
    "maximize-toggled-active.xpm",
    "theme_bg_color #323232",
    "theme_bg_color #F0F0F0",
):
    assert required in themes_install, f"faseela-themes install is missing: {required}"
# The metacity themes must be well-formed XML — marco falls back silently
# on a broken theme, so a parse error here would ship invisible breakage.
import xml.etree.ElementTree as _et
for variant in ("dark", "light"):
    _xml = ROOT / "recipes" / "desktop" / "faseela-themes" / "metacity-1" / f"metacity-theme-3-{variant}.xml"
    _root = _et.parse(_xml).getroot()
    assert _root.tag == "metacity_theme", f"{_xml.name}: wrong root element"
    # The v3 root MUST carry version=">= 3.0": marco 1.28.2's check_version
    # regex requires a comparison operator, and a bare "3.0" is a FATAL
    # parse error ("Bad version specification '3.0'") — theme_error_is_fatal
    # aborts the load before the v1 twin is ever tried (marco
    # src/ui/theme-parser.c). PR #310's v1 twin alone did not fix MATE.
    assert _root.attrib.get("version") == ">= 3.0", (
        f"{_xml.name}: v3 root version must be '>= 3.0', got {_root.attrib.get('version')!r}"
    )
    # The v1 twin stays as a fallback for older parsers: same root, but NO
    # version attribute anywhere — the v1 parser forbids it.
    _xml1 = ROOT / "recipes" / "desktop" / "faseela-themes" / "metacity-1" / f"metacity-theme-1-{variant}.xml"
    _root1 = _et.parse(_xml1).getroot()
    assert _root1.tag == "metacity_theme", f"{_xml1.name}: wrong root element"
    assert "version" not in _root1.attrib, f"{_xml1.name}: v1 file must not carry a version attribute"
    # The traffic-light buttons must be in both variants: red close,
    # yellow minimize, green maximize (drawn with <arc> — marco 1.28.2's
    # parser has no <circle> op; a filled 360-degree arc is the circle).
    for _fxml in (_xml, _xml1):
        _ftext = _fxml.read_text(encoding="utf-8")
        for _tl in ("#FF5F57", "#FEBC2E", "#28C840"):
            assert _tl in _ftext, f"{_fxml.name}: missing traffic-light colour {_tl}"
    # Every frame_geometry MUST declare title_border and button_border:
    # marco 1.28.2's meta_frame_layout_validate (src/ui/theme.c) defaults
    # every border side to -1 and rejects the geometry if any side is
    # still -1 — the first missing one ("top" for title_border) is a
    # FATAL parse error, so the theme never loads. Round-14 MATE proved
    # it: 13/14 checks passed, only the Marco theme check failed on
    # `frame geometry does not specify dimension "top" for border
    # "title_border"`. Zeroes are valid (no padding beyond the distances).
    for _fxml in (_xml, _xml1):
        _froot = _et.parse(_fxml).getroot()
        for _geom in _froot.iter("frame_geometry"):
            _gname = _geom.attrib.get("name")
            for _bname in ("title_border", "button_border"):
                _b = _geom.find(f"border[@name='{_bname}']")
                assert _b is not None, (
                    f"{_fxml.name}: frame_geometry {_gname!r} is missing <border name='{_bname}'>"
                )
                for _side in ("left", "right", "top", "bottom"):
                    assert _side in _b.attrib and _b.attrib[_side].isdigit(), (
                        f"{_fxml.name}: border {_bname!r} must specify dimension {_side!r} "
                        f"as a non-negative integer, got {_b.attrib.get(_side)!r}"
                    )
    # No version-gated features at the file's declared version: marco
    # 1.28.2's parser rejects them as FATAL parse errors, and the v3 file
    # declares ">= 3.0" — ellipsize_width on <title> needs format >= 3.1
    # (theme-parser.c: peek_required_version < 3001) and <window
    # type="attached"> needs >= 3.2. The MATE-only retest after PR #319
    # proved the first one (13/14: Line 61 `No "ellipsize_width"
    # attribute on element <title>`); the attached window would be the
    # next fatal error after it. Both twins must be clean — the v1 files
    # already drop both for the same reason.
    for _fxml in (_xml, _xml1):
        _froot = _et.parse(_fxml).getroot()
        for _title in _froot.iter("title"):
            assert "ellipsize_width" not in _title.attrib, (
                f"{_fxml.name}: <title> must not carry ellipsize_width "
                f"(needs format >= 3.1, file declares an older version)"
            )
        assert _froot.find("window[@type='attached']") is None, (
            f"{_fxml.name}: <window type='attached'> needs format >= 3.2 "
            f"(attached windows fall back to the normal style at runtime)"
        )
    # Structural validation mirroring marco 1.28.2's parser + validators
    # (src/ui/theme-parser.c, src/ui/theme.c) — the FULL audit, not a
    # denylist of known-bad attributes. Every rule below is a FATAL load
    # failure if broken, and each one already cost a full ISO round:
    # bare v3 version (#310), aspect_ratio (#316), title/button borders
    # (#319), ellipsize_width + attached + un* buttons (#322), frame
    # resize (this fix). The audit was done against marco 1.28.2 source
    # + the Menta reference theme; the v3 file declares ">= 3.0" (format
    # 3000), the v1 twins format 1.0 (1000).
    for _fxml, _froot, _is_v3 in ((_xml, _root, True), (_xml1, _root1, False)):
        # <info>: meta_theme_validate requires all five, non-empty.
        _info = _froot.find("info")
        assert _info is not None, f"{_fxml.name}: missing <info>"
        for _tag in ("name", "author", "copyright", "date", "description"):
            _el = _info.find(_tag)
            assert _el is not None and (_el.text or "").strip(), (
                f"{_fxml.name}: <info> is missing non-empty <{_tag}>"
            )
        # Name registries: duplicates are a FATAL parse error, and every
        # reference below must resolve.
        _geoms = list(_froot.iter("frame_geometry"))
        _geom_names = [_g.attrib.get("name") for _g in _geoms]
        assert len(set(_geom_names)) == len(_geom_names), (
            f"{_fxml.name}: duplicate frame_geometry name"
        )
        _style_names = [_s.attrib.get("name") for _s in _froot.iter("frame_style")]
        assert len(set(_style_names)) == len(_style_names), (
            f"{_fxml.name}: duplicate frame_style name"
        )
        _ops_names = [_o.attrib.get("name") for _o in _froot.iter("draw_ops")]
        assert len(set(_ops_names)) == len(_ops_names), (
            f"{_fxml.name}: duplicate draw_ops name"
        )
        # Geometry completeness: meta_frame_layout_validate requires
        # every distance below (default -1 = missing), both borders in
        # full (pinned above), and a button sizing — FIXED here via
        # button_width/button_height (aspect_ratio name="button" would
        # conflict with them, #316). top_height is NOT required.
        for _geom in _geoms:
            _gname = _geom.attrib.get("name")
            assert _geom.attrib.get("title_scale", "medium") in (
                "small", "medium", "large"), (
                f"{_fxml.name}: frame_geometry {_gname!r} has unknown "
                f"title_scale {_geom.attrib.get('title_scale')!r}"
            )
            for _dname in ("left_width", "right_width", "bottom_height",
                           "title_vertical_pad", "left_titlebar_edge",
                           "right_titlebar_edge", "button_width",
                           "button_height"):
                _d = _geom.find(f"distance[@name='{_dname}']")
                assert _d is not None and _d.attrib.get("value", "").isdigit(), (
                    f"{_fxml.name}: frame_geometry {_gname!r} is missing "
                    f"<distance name='{_dname}'> as a non-negative integer"
                )
            assert _geom.find("aspect_ratio[@name='button']") is None, (
                f"{_fxml.name}: frame_geometry {_gname!r} must not combine "
                f"aspect_ratio name='button' with button_width/button_height"
            )
        # Window types: meta_theme_validate requires a style set for
        # every type except attached (attached needs format >= 3.2).
        for _wtype in ("normal", "dialog", "modal_dialog", "utility",
                       "menu", "border"):
            assert _froot.find(f"window[@type='{_wtype}']") is not None, (
                f"{_fxml.name}: missing <window type='{_wtype}'>"
            )
        # Buttons: meta_frame_style_validate requires every function
        # whose earliest version is <= the declared format, in all three
        # states, in every frame_style. At 3.0 that is close/maximize/
        # minimize/menu/shade/above/stick/unshade/unabove/unstick
        # (appmenu needs 3.5, single-background buttons 3.3 — both would
        # be FATAL if used here); at 1.0 only close/maximize/minimize/
        # menu. Every piece/button must reference a defined draw_ops,
        # and every frame_style must reference a defined geometry.
        _required_buttons = (
            ("close", "maximize", "minimize", "menu", "shade", "above",
             "stick", "unshade", "unabove", "unstick") if _is_v3 else
            ("close", "maximize", "minimize", "menu")
        )
        for _style in _froot.iter("frame_style"):
            _sname = _style.attrib.get("name")
            assert _style.attrib.get("geometry") in _geom_names, (
                f"{_fxml.name}: frame_style {_sname!r} references unknown "
                f"geometry {_style.attrib.get('geometry')!r}"
            )
            for _fname in _required_buttons:
                for _state in ("normal", "prelight", "pressed"):
                    _btn = _style.find(
                        f"button[@function='{_fname}'][@state='{_state}']")
                    assert _btn is not None, (
                        f"{_fxml.name}: frame_style {_sname!r} is missing "
                        f"<button function='{_fname}' state='{_state}'>"
                    )
                    assert _btn.attrib.get("draw_ops") in _ops_names, (
                        f"{_fxml.name}: frame_style {_sname!r} button "
                        f"{_fname}/{_state} references unknown draw_ops "
                        f"{_btn.attrib.get('draw_ops')!r}"
                    )
            for _piece in _style.iter("piece"):
                assert _piece.attrib.get("draw_ops") in _ops_names, (
                    f"{_fxml.name}: frame_style {_sname!r} piece "
                    f"{_piece.attrib.get('position')!r} references unknown "
                    f"draw_ops {_piece.attrib.get('draw_ops')!r}"
                )
        # <frame> resize rules (parse_style_set_element): a
        # state="normal" frame REQUIRES resize (none/vertical/horizontal/
        # both) — missing it is FATAL (MATE-only retest after PR #322,
        # 13/14: Line 265 `No "resize" attribute on element <frame>`).
        # Maximized, tiled and maximized_and_shaded frames must NOT carry
        # resize; shaded frames may carry it at v3 (defaults to "both")
        # but must NOT at v1. Menta does exactly this.
        for _set in _froot.iter("frame_style_set"):
            for _frame in _set.iter("frame"):
                _fstate = _frame.attrib.get("state")
                _fresize = _frame.attrib.get("resize")
                assert _frame.attrib.get("focus") in ("yes", "no"), (
                    f"{_fxml.name}: <frame> focus must be 'yes'/'no', got "
                    f"{_frame.attrib.get('focus')!r}"
                )
                assert _frame.attrib.get("style") in _style_names, (
                    f"{_fxml.name}: <frame> references unknown style "
                    f"{_frame.attrib.get('style')!r}"
                )
                if _fstate == "normal":
                    assert _fresize in ("none", "vertical", "horizontal",
                                        "both"), (
                        f"{_fxml.name}: <frame state='normal'> must carry "
                        f"resize='both' (or none/vertical/horizontal), got "
                        f"{_fresize!r}"
                    )
                elif _fstate in ("maximized", "maximized_and_shaded",
                                 "tiled_left", "tiled_right",
                                 "tiled_left_and_shaded",
                                 "tiled_right_and_shaded"):
                    assert _fresize is None, (
                        f"{_fxml.name}: <frame state='{_fstate}'> must NOT "
                        f"carry resize (got {_fresize!r})"
                    )
                elif _fstate == "shaded":
                    if not _is_v3:
                        assert _fresize is None, (
                            f"{_fxml.name}: v1 <frame state='shaded'> must "
                            f"NOT carry resize (got {_fresize!r})"
                        )
                    elif _fresize is not None:
                        assert _fresize in ("none", "vertical", "horizontal",
                                            "both"), (
                            f"{_fxml.name}: <frame state='shaded'> resize "
                            f"must be none/vertical/horizontal/both, got "
                            f"{_fresize!r}"
                        )
                else:
                    assert False, (
                        f"{_fxml.name}: <frame> has unknown state "
                        f"{_fstate!r}"
                    )

# The theme's own index.theme names the matching icon theme (Dark pairs
# with Papirus-Dark, Light with Papirus-Light — stage 2 wiring) and puts
# the traffic-light buttons on the LEFT (macOS order: close, minimize,
# maximize).
themes_dark_index = (ROOT / "recipes" / "desktop" / "faseela-themes" / "index.theme-dark").read_text(encoding="utf-8")
themes_light_index = (ROOT / "recipes" / "desktop" / "faseela-themes" / "index.theme-light").read_text(encoding="utf-8")
assert "IconTheme=Papirus-Dark" in themes_dark_index
assert "IconTheme=Papirus-Light" in themes_light_index
assert "ButtonLayout=close,minimize,maximize:" in themes_dark_index
assert "ButtonLayout=close,minimize,maximize:" in themes_light_index

# --- Session defaults: every graphical session names Faseela-Dark ----------
# The override filenames are per-package so no two packages own the same
# file (file-ownership rule); each post_install hook compiles the schemas.
# The override filenames are per-package so no two packages own the same
# file (file-ownership rule); each post_install hook compiles the schemas.
def _check_gschema_override(category, name, rel, override, keys, hook=True):
    pkg = recipe(category, name)
    assert pkg["package"]["rel"] >= rel, f"Bump {name} rel for the Faseela theme defaults"
    assert "faseela-themes" in pkg["depends"]["run"], f"{name} must pull in faseela-themes"
    install = pkg["build"]["install"]
    assert override in install, f"{name} is missing its Faseela gschema override"
    for key in keys:
        assert key in install, f"{name}: missing override key: {key}"
    if hook:
        assert "glib-compile-schemas /usr/share/glib-2.0/schemas" in pkg.get("hooks", {}).get("post_install", ""), (
            f"{name}: post_install must compile the schemas for the override"
        )
    return pkg

_check_gschema_override("cinnamon", "cinnamon-desktop-session", 8,
                        "90-faseela-cinnamon.gschema.override", (
                            "[org.cinnamon.desktop.interface]",
                            "gtk-theme='Faseela-Dark'",
                            "icon-theme='Faseela'",
                            "cursor-theme='Adwaita'",
                            "[org.cinnamon.desktop.background]",
                            "picture-uri='file:///usr/share/backgrounds/faseela/default.png'",
                        ))
cinnamon_session = recipe("cinnamon", "cinnamon-desktop-session")
assert "faseela-icons" in cinnamon_session["depends"]["run"], (
    "Cinnamon must ship Faseela, its default icon theme"
)
assert "papirus-icon-theme" in cinnamon_session["depends"]["run"], (
    "Cinnamon must keep Papirus-Dark installed: Faseela inherits it as fallback"
)
assert "adwaita-icon-theme" in cinnamon_session["depends"]["run"], (
    "Adwaita stays installed as a fallback icon theme"
)

_check_gschema_override("mate", "mate-session", 9,
                        "90-faseela-mate.gschema.override", (
                            "[org.mate.interface]",
                            "gtk-theme='Faseela-Dark'",
                            "icon-theme='Faseela'",
                            "[org.mate.background]",
                            "picture-filename='/usr/share/backgrounds/faseela/default.png'",
                            "[org.mate.peripherals-mouse]",
                            "cursor-theme='Adwaita'",
                        ))
mate_session = recipe("mate", "mate-session")
assert "faseela-icons" in mate_session["depends"]["run"], (
    "MATE must ship Faseela, its default icon theme"
)
assert "papirus-icon-theme" in mate_session["depends"]["run"], (
    "MATE must keep Papirus-Dark installed: Faseela inherits it as fallback"
)
assert "adwaita-icon-theme" in mate_session["depends"]["run"], (
    "Adwaita stays installed as a fallback icon theme"
)

# MATE screensaver off by default (retest-13 Firefox deep-dive): after a
# few idle minutes mate-screensaver activates and holds an X keyboard grab,
# so no input reaches any client — including the Firefox the CI waits for
# to map under TCG. The owning package ships the default as a gschema
# override (same principle as PR #307 for xfce4-screensaver).
mate_screensaver = recipe("mate", "mate-screensaver")
assert mate_screensaver["package"]["rel"] >= 3, (
    "Bump mate-screensaver rel for the screensaver-off default"
)
mate_screensaver_install = mate_screensaver["build"]["install"]
assert "90-faseela-mate-screensaver.gschema.override" in mate_screensaver_install
assert "[org.mate.screensaver]" in mate_screensaver_install
assert "idle-activation-enabled=false" in mate_screensaver_install
assert "lock-enabled=false" in mate_screensaver_install
assert "glib-compile-schemas /usr/share/glib-2.0/schemas" in mate_screensaver.get("hooks", {}).get("post_install", ""), (
    "mate-screensaver: post_install must compile the schemas for the override"
)

# Sway: GTK apps read org.gnome.desktop.interface from dconf, and the
# dconf default (Adwaita) beats /etc/xdg/gtk-3.0/settings.ini — without
# this override every GTK app renders Adwaita-light (QEMU retest round 9).
# No background key: Sway sets its wallpaper via swaybg, not gsettings.
_check_gschema_override("desktop", "gui-session", 36,
                        "90-faseela-sway.gschema.override", (
                            "[org.gnome.desktop.interface]",
                            "gtk-theme='Faseela-Dark'",
                            "icon-theme='Faseela'",
                            "cursor-theme='Adwaita'",
                        ))
gui_session = recipe("desktop", "gui-session")
assert "faseela-icons" in gui_session["depends"]["run"], (
    "Sway must ship Faseela, its default icon theme"
)
assert "papirus-icon-theme" in gui_session["depends"]["run"], (
    "Sway must keep Papirus-Dark installed: Faseela inherits it as fallback"
)
assert "adwaita-icon-theme" in gui_session["depends"]["run"], (
    "Adwaita stays installed as a fallback icon theme"
)

# XFCE: the theme comes from xfce4-settings' shipped xsettings.xml (the
# source of the defaults xfsettingsd applies), not from a gschema override.
xfce_settings = recipe("xfce", "xfce4-settings")
assert xfce_settings["package"]["rel"] >= 6, "Bump xfce4-settings rel for the Faseela icon default"
assert "Faseela-Dark" in xfce_settings["build"]["prepare"]
assert 'name="CursorThemeName" type="string" value="Adwaita"' in xfce_settings["build"]["prepare"]
assert 'name="IconThemeName" type="string" value="Faseela"' in xfce_settings["build"]["prepare"]
xfce_session = recipe("xfce", "xfce-session")
assert xfce_session["package"]["rel"] >= 21, "Bump xfce-session rel for the Faseela icon default"
assert "faseela-themes" in xfce_session["depends"]["run"]
assert "faseela-icons" in xfce_session["depends"]["run"]
assert "papirus-icon-theme" in xfce_session["depends"]["run"]
xfce_session_install = xfce_session["build"]["install"]
# xfdesktop addresses backdrops by RandR connector name, so a static
# xfce4-desktop.xml with `monitor0` would match nothing — the wallpaper
# is set per connected monitor at login, only where none is set yet.
assert "faseela-xfce-wallpaper" in xfce_session_install
assert "default.png" in xfce_session_install
assert "xrandr" in xfce_session_install
assert "xfconf-query" in xfce_session_install
assert "faseela-xfce-wallpaper.desktop" in xfce_session_install
assert "OnlyShowIn=XFCE;" in xfce_session_install

# The greeter paints in Faseela-Dark too.
greeter = recipe("greeter", "lightdm-gtk-greeter")
assert greeter["package"]["rel"] >= 9, "Bump lightdm-gtk-greeter rel for the Faseela icon default"
assert "faseela-themes" in greeter["depends"]["run"]
assert "faseela-icons" in greeter["depends"]["run"]
assert "papirus-icon-theme" in greeter["depends"]["run"]
greeter_install = greeter["build"]["install"]
assert "theme-name=Faseela-Dark" in greeter_install
assert "icon-theme-name=Faseela" in greeter_install
assert "cursor-theme-name=Adwaita" in greeter_install

# Sway has no settings daemon: GTK apps read /etc/xdg/gtk-3.0/settings.ini.
sway_session = recipe("desktop", "gui-session")
assert sway_session["package"]["rel"] >= 36, "Bump gui-session rel for the Faseela icon default"
assert "faseela-themes" in sway_session["depends"]["run"]
assert "faseela-icons" in sway_session["depends"]["run"]
assert "papirus-icon-theme" in sway_session["depends"]["run"]
assert "adwaita-icon-theme" in sway_session["depends"]["run"]
sway_install = sway_session["build"]["install"]
assert "etc/xdg/gtk-3.0/settings.ini" in sway_install
assert "gtk-theme-name=Faseela-Dark" in sway_install
assert "gtk-icon-theme-name=Faseela" in sway_install
assert "gtk-cursor-theme-name=Adwaita" in sway_install

# --- P0 UX wiring: default applications + missing icons ----------------------
# Every graphical session ships /etc/xdg/mimeapps.list and
# /usr/share/applications/defaults.list so file-open, link-open and
# "default browser/editor" stop being upstream fallbacks (and Cinnamon's
# Nemo-vs-Thunar default stops being a coin flip).
def _check_mimeapps_defaults(category, name, rel, fm, editor, image, pdf):
    pkg = recipe(category, name)
    assert pkg["package"]["rel"] >= rel, f"Bump {name} rel for the default applications"
    install = pkg["build"]["install"]
    for path in ("etc/xdg/mimeapps.list", "usr/share/applications/defaults.list"):
        assert path in install, f"{name} must ship {path}"
    for mapping in (
        f"inode/directory={fm}",
        f"text/plain={editor}",
        "text/html=firefox.desktop",
        "x-scheme-handler/http=firefox.desktop",
        "x-scheme-handler/https=firefox.desktop",
        "audio/*=mpv.desktop",
        "video/*=mpv.desktop",
    ):
        assert mapping in install, f"{name}: missing default mapping: {mapping}"
    if image:
        assert f"image/*={image}" in install, f"{name}: missing image viewer default"
    if pdf:
        assert f"application/pdf={pdf}" in install, f"{name}: missing PDF viewer default"
    return pkg

_check_mimeapps_defaults("cinnamon", "cinnamon-desktop-session", 6,
                         "nemo.desktop", "org.xfce.mousepad.desktop",
                         "org.xfce.ristretto.desktop", "atril.desktop")
_check_mimeapps_defaults("mate", "mate-session", 6,
                         "caja.desktop", "pluma.desktop",
                         "eom.desktop", "atril.desktop")
_check_mimeapps_defaults("xfce", "xfce-session", 19,
                         "thunar.desktop", "org.xfce.mousepad.desktop",
                         "org.xfce.ristretto.desktop", "atril.desktop")
_check_mimeapps_defaults("desktop", "gui-session", 34,
                         "pcmanfm.desktop", "org.xfce.mousepad.desktop",
                         "eom.desktop", "atril.desktop")

# Cinnamon: the three missing icons (calendar + removable-drives applets,
# menu editor) are retargeted to names Papirus/Adwaita resolve, via a patch
# on the cinnamon recipe.
cinnamon = recipe("cinnamon", "cinnamon")
assert cinnamon["package"]["rel"] >= 6, "Bump cinnamon rel for the icon retarget patch"
assert "patches/faseela-icon-retarget.patch" in cinnamon.get("assets", {}).get("include", []), (
    "cinnamon must ship the icon-retarget patch as an asset"
)
assert "patches/faseela-icon-retarget.patch" in cinnamon["build"]["prepare"], (
    "cinnamon must apply the icon-retarget patch"
)

# COSMIC: the accessibility applet ships no icon upstream; the Papirus
# accessibility-symbolic icon is bundled under both lookup names.
applets = recipe("cosmic", "cosmic-applets")
assert applets["package"]["rel"] >= 4, "Bump cosmic-applets rel for the a11y applet icon"
for a11y_icon in ("com.system76.CosmicAppletA11y.svg",
                  "com.system76.CosmicAppletA11y-symbolic.svg"):
    assert any(entry.endswith(a11y_icon)
           for entry in applets.get("assets", {}).get("include", [])), (
        f"cosmic-applets must ship the a11y icon asset: {a11y_icon}"
    )
    assert a11y_icon in applets["build"]["install"], (
        f"cosmic-applets must install the a11y icon: {a11y_icon}"
    )

# --- Papirus + the SVG loader: stage 2 --------------------------------------
# gdk-pixbuf is built PNG+JPEG only and librsvg's pixbuf loader was
# disabled, so no SVG icon theme could render in GTK apps. Stage 2
# enables the loader, registers it in the post_install hook, and ships
# Papirus (base + Dark + Light) with gold folders as the fallback under
# the Faseela icon theme of the four GTK flavors. Papirus-Dark is the dark pairing:
# its light panel/status icons are what a dark bar needs (the base
# Papirus panel icons are dark-on-dark). Its large size dirs are
# symlinks into ../Papirus, so all three variants ship in the one
# package and resolve together.
librsvg = recipe("desktop", "librsvg")
assert librsvg["package"]["rel"] >= 3, "Bump librsvg rel when enabling the pixbuf loader"
assert "-Dpixbuf-loader=enabled" in librsvg["build"]["configure"]
assert "-Dpixbuf-loader=disabled" not in librsvg["build"]["configure"]
librsvg_install = librsvg["build"]["install"]
assert "libpixbufloader_svg.so" in librsvg_install, (
    "librsvg must guard that the pixbuf loader .so was built and installed"
)
assert "gdk-pixbuf-query-loaders --update-cache" in librsvg.get("hooks", {}).get("post_install", ""), (
    "librsvg must register its loader in the gdk-pixbuf cache at install time"
)

# Rsvg typelib: gnome-shell requires it to start. With librsvg built
# -Dintrospection=disabled the shell dies on launch (GJS cannot find the
# Rsvg-2.0 typelib), so the GDM greeter session exits and no GNOME session
# can start at all.
assert librsvg["package"]["rel"] >= 4, "Bump librsvg rel when enabling introspection"
assert "-Dintrospection=enabled" in librsvg["build"]["configure"]
assert "-Dintrospection=disabled" not in librsvg["build"]["configure"]
assert "Rsvg-2.0.typelib" in librsvg_install, (
    "librsvg must guard that the Rsvg typelib was built and installed"
)
assert {"gobject-introspection", "glib-gir", "setuptools"} <= set(librsvg["depends"]["build"]), (
    "librsvg needs g-ir-scanner, the Gio .gir files and setuptools to build introspection"
)
assert "glib-gir" in librsvg["depends"]["run"], (
    "librsvg must carry glib-gir at runtime: the Rsvg typelib references Gio"
)

papirus = recipe("desktop", "papirus-icon-theme")
assert papirus["package"]["version"] == "20260801"
assert papirus["package"]["rel"] >= 2, "New recipes must start at rel >= 2"
assert papirus["package"]["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa"
papirus_source = papirus["package"]["sources"][0]
assert papirus_source["url"] == "https://github.com/PapirusDevelopmentTeam/papirus-icon-theme/archive/refs/tags/20260801.tar.gz"
assert papirus_source["sha256"] == "646f622e9e7e9e65eef9d0ab58999d4920ddb33d98e6a75232627cfe3bd508f9"
assert {"librsvg", "gtk3"} <= set(papirus["depends"]["run"]), (
    "Papirus needs the librsvg pixbuf loader to render and gtk3 for "
    "gtk-update-icon-cache in its post_install hook"
)
papirus_prepare = papirus["build"]["prepare"]
for required in (
    "*/places/folder*.svg",
    "s/#5294e2/#EBC156/g",
    "s/#4877b1/#D9A21B/g",
    "Papirus/48x48/places/folder.svg",
    "Papirus/48x48/apps/system-file-manager.svg",
):
    assert required in papirus_prepare, f"papirus-icon-theme prepare is missing: {required}"
papirus_install = papirus["build"]["install"]
for required in (
    "make install DESTDIR=%{pkgdir} PREFIX=/usr",
    "usr/share/icons/Papirus/index.theme",
    "usr/share/icons/Papirus-Dark/index.theme",
    "usr/share/icons/Papirus-Light/index.theme",
    "Papirus/48x48/places/folder.svg",
    "Papirus-Dark/48x48",
    "Papirus-Light/48x48",
):
    assert required in papirus_install, f"papirus-icon-theme install is missing: {required}"
papirus_hook = papirus.get("hooks", {}).get("post_install", "")
assert "gtk-update-icon-cache --force" in papirus_hook, (
    "papirus-icon-theme must refresh the icon caches at install time"
)
assert "/usr/share/icons/Papirus-Dark" in papirus_hook

# --- Faseela icons: macOS-style (Big Sur) theme, stage 3 --------------------
# The default icon theme of the four GTK flavors is now Faseela, not
# Papirus-Dark: hand-made rounded-square app icons with soft gradients
# and macOS-style light folders (NOT gold — the gold folder recolor stays
# in papirus-icon-theme, which is now the fallback). The theme is
# intentionally small: icons for the default apps, the folders and the
# common mimetypes, generated from scratch by gen-icons.py (no WhiteSur
# file is vendored — WhiteSur is only the style/layout reference). Every
# other name resolves through Inherits=Papirus-Dark,Papirus,hicolor,
# including the xsi-*-symbolic aliases Papirus ships.
# COSMIC is deliberately untouched: cosmic-desktop hardcodes
# icon-theme='Cosmic' (its own theme, kept on purpose) and its
# closure must not pull in faseela-icons (see the closure checks below).
faseela_icons = recipe("desktop", "faseela-icons")
assert faseela_icons["package"]["version"] == "1.0"
assert faseela_icons["package"]["rel"] >= 2, "New recipes must start at rel >= 2"
assert faseela_icons["package"]["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa"
assert faseela_icons["package"]["source_date_epoch"] is not None, (
    "faseela-icons is relation-only and must pin source_date_epoch"
)
assert "python" in faseela_icons["depends"]["build"], (
    "faseela-icons runs gen-icons.py at install time"
)
assert {"librsvg", "gtk3", "papirus-icon-theme"} <= set(faseela_icons["depends"]["run"]), (
    "faseela-icons needs the librsvg loader to render, gtk3 for "
    "gtk-update-icon-cache, and papirus-icon-theme as its Inherits fallback"
)
for asset in ("index.theme", "gen-icons.py"):
    assert asset in faseela_icons["assets"]["include"], f"faseela-icons is missing asset: {asset}"
    assert (ROOT / "recipes" / "desktop" / "faseela-icons" / asset).is_file()
faseela_index = (ROOT / "recipes" / "desktop" / "faseela-icons" / "index.theme").read_text(encoding="utf-8")
assert "Name=Faseela" in faseela_index
assert "Inherits=Papirus-Dark,Papirus,hicolor" in faseela_index, (
    "Faseela must inherit Papirus-Dark so the fallback + xsi aliases keep working"
)
assert "Directories=scalable/apps,scalable/places,scalable/mimetypes" in faseela_index
faseela_install = faseela_icons["build"]["install"]
for required in (
    'gen-icons.py" --out "$theme"',
    'index.theme" "$theme/index.theme',
    "usr/share/icons/Faseela",
    "scalable/apps/firefox.svg",
    "scalable/places/folder.svg",
    "scalable/mimetypes/application-pdf.svg",
    "#EBC156",
):
    assert required in faseela_install, f"faseela-icons install is missing: {required}"
faseela_hook = faseela_icons.get("hooks", {}).get("post_install", "")
assert "gtk-update-icon-cache --force" in faseela_hook, (
    "faseela-icons must refresh the icon cache at install time"
)
assert "/usr/share/icons/Faseela" in faseela_hook
# Run the generator and pin the whole inventory: every icon it writes
# must exist, parse as SVG, and the folders must carry no gold (the
# macOS folders are light, not the Papirus gold).
import importlib.util as _ilu
import tempfile as _tf
import xml.etree.ElementTree as _et2
_gen_spec = _ilu.spec_from_file_location(
    "faseela_gen_icons", ROOT / "recipes" / "desktop" / "faseela-icons" / "gen-icons.py"
)
_gen = _ilu.module_from_spec(_gen_spec)
_gen_spec.loader.exec_module(_gen)
_expected_icons = [
    "scalable/apps/accessories-calculator.svg",
    "scalable/apps/accessories-text-editor.svg",
    "scalable/apps/applets-screenshooter.svg",
    "scalable/apps/atril.svg",
    "scalable/apps/caja.svg",
    "scalable/apps/calamares.svg",
    "scalable/apps/cinnamon-settings.svg",
    "scalable/apps/engrampa.svg",
    "scalable/apps/eog.svg",
    "scalable/apps/eom.svg",
    "scalable/apps/firefox.svg",
    "scalable/apps/foot.svg",
    "scalable/apps/gnome-calculator.svg",
    "scalable/apps/mate-control-center.svg",
    "scalable/apps/mate-system-monitor.svg",
    "scalable/apps/mate-terminal.svg",
    "scalable/apps/mousepad.svg",
    "scalable/apps/mpv.svg",
    "scalable/apps/nemo.svg",
    "scalable/apps/org.xfce.mousepad.svg",
    "scalable/apps/org.xfce.ristretto.svg",
    "scalable/apps/pavucontrol.svg",
    "scalable/apps/pcmanfm.svg",
    "scalable/apps/pluma.svg",
    "scalable/apps/preferences-desktop.svg",
    "scalable/apps/preferences-system.svg",
    "scalable/apps/ristretto.svg",
    "scalable/apps/system-file-manager.svg",
    "scalable/apps/thunar.svg",
    "scalable/apps/utilities-system-monitor.svg",
    "scalable/apps/utilities-terminal.svg",
    "scalable/apps/xarchiver.svg",
    "scalable/apps/xfce4-screenshooter.svg",
    "scalable/apps/xfce4-taskmanager.svg",
    "scalable/apps/xfce4-terminal.svg",
    "scalable/mimetypes/application-pdf.svg",
    "scalable/mimetypes/application-x-archive.svg",
    "scalable/mimetypes/application-x-executable.svg",
    "scalable/mimetypes/application-x-sharedlib.svg",
    "scalable/mimetypes/audio-x-generic.svg",
    "scalable/mimetypes/font-x-generic.svg",
    "scalable/mimetypes/image-jpeg.svg",
    "scalable/mimetypes/image-png.svg",
    "scalable/mimetypes/image-svg+xml.svg",
    "scalable/mimetypes/image-x-generic.svg",
    "scalable/mimetypes/inode-directory.svg",
    "scalable/mimetypes/package-x-generic.svg",
    "scalable/mimetypes/text-html.svg",
    "scalable/mimetypes/text-x-generic.svg",
    "scalable/mimetypes/video-x-generic.svg",
    "scalable/places/folder-desktop.svg",
    "scalable/places/folder-documents.svg",
    "scalable/places/folder-download.svg",
    "scalable/places/folder-downloads.svg",
    "scalable/places/folder-home.svg",
    "scalable/places/folder-music.svg",
    "scalable/places/folder-network.svg",
    "scalable/places/folder-open.svg",
    "scalable/places/folder-pictures.svg",
    "scalable/places/folder-publicshare.svg",
    "scalable/places/folder-remote.svg",
    "scalable/places/folder-templates.svg",
    "scalable/places/folder-trash.svg",
    "scalable/places/folder-videos.svg",
    "scalable/places/folder.svg",
    "scalable/places/start-here-kde-symbolic.svg",
    "scalable/places/user-desktop.svg",
    "scalable/places/user-documents.svg",
    "scalable/places/user-download.svg",
    "scalable/places/user-home.svg",
    "scalable/places/user-music.svg",
    "scalable/places/user-pictures.svg",
    "scalable/places/user-trash-full.svg",
    "scalable/places/user-trash.svg",
    "scalable/places/user-videos.svg",
]
assert _gen.icon_files() == _expected_icons, (
    "faseela-icons inventory changed: update gen-icons.py AND this pin together"
)
with _tf.TemporaryDirectory() as _tmp:
    _written = _gen.generate(Path(_tmp))
    assert sorted(str(p.relative_to(_tmp)) for p in _written) == _expected_icons
    for _svg in _written:
        assert _et2.parse(_svg).getroot().tag == "{http://www.w3.org/2000/svg}svg", (
            f"{_svg.name}: not a well-formed SVG"
        )
        # The folders must carry no gold (macOS folders are light, not the
        # Papirus gold) — except start-here-kde-symbolic, which is the gold
        # brand palm for the kickoff button by design.
        if "places" in str(_svg) and _svg.name != "start-here-kde-symbolic.svg":
            assert "#EBC156" not in _svg.read_text(encoding="utf-8"), (
                f"{_svg.name}: gold leaked into the macOS folders"
            )

# --- Closure: faseela-themes must reach every graphical flavor -------------
# (and stay out of the text-only flavor, which ships no GTK session).
# Papirus + the librsvg loader reach the three GTK flavors and Sway through
# their sessions; COSMIC keeps cosmic-icons and pulls neither (its GTK apps
# render SVG via librsvg only if something else in its closure needs it).
for flavor in ("iso-cinnamon", "iso-mate", "iso-xfce", "iso-sway", "iso-enlightenment", "iso-icewm"):
    resolved = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "flavor.py"), "resolve", flavor],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    assert "faseela-themes" in resolved, f"{flavor} does not resolve faseela-themes"
    assert "faseela-icons" in resolved, f"{flavor} does not resolve faseela-icons"
    assert "papirus-icon-theme" in resolved, f"{flavor} does not resolve papirus-icon-theme"
    assert "librsvg" in resolved, f"{flavor} does not resolve librsvg"
cosmic_resolved = subprocess.run(
    [sys.executable, str(ROOT / "scripts" / "flavor.py"), "resolve", "iso-cosmic"],
    capture_output=True, text=True, check=True,
).stdout.split()
assert "faseela-themes" in cosmic_resolved, "iso-cosmic does not resolve faseela-themes"
assert "faseela-icons" not in cosmic_resolved, (
    "iso-cosmic keeps cosmic-icons; it must not pull in faseela-icons"
)
assert "papirus-icon-theme" not in cosmic_resolved, (
    "iso-cosmic keeps cosmic-icons; it must not pull in Papirus"
)
nogui_resolved = subprocess.run(
    [sys.executable, str(ROOT / "scripts" / "flavor.py"), "resolve", "iso-nogui"],
    capture_output=True, text=True, check=True,
).stdout.split()
assert "faseela-themes" not in nogui_resolved, "iso-nogui must not pull in the GTK themes"
assert "faseela-icons" not in nogui_resolved, "iso-nogui must not pull in Faseela icons"
assert "papirus-icon-theme" not in nogui_resolved, "iso-nogui must not pull in Papirus"

# --- Calamares installer branding ------------------------------------------
# Calamares 3.3.14 treats a missing `slideshow` key in branding.desc as
# FATAL and exits on start ("key not found: slideshow"), so the installer
# could not start at all as shipped — proven live in the first full
# install test (F2). The slideshow is empty in v1 (QML is off), but the
# key must be present.
calamares_config = recipe("desktop", "faseela-calamares-config")
assert calamares_config["package"]["rel"] >= 9, "Bump faseela-calamares-config rel when changing its shipped files"
assert "assets/calamares/branding/faseela/branding.desc" in calamares_config["assets"]["include"]
assert "branding/faseela/branding.desc" in calamares_config["build"]["install"]
_branding_desc = (ROOT / "recipes" / "desktop" / "faseela-calamares-config" / "assets" / "calamares" / "branding" / "faseela" / "branding.desc").read_text(encoding="utf-8")
assert "slideshow:" in _branding_desc, (
    "branding.desc must carry a slideshow key (empty in v1) — Calamares 3.3.14 exits FATAL without it"
)

# --- Bluetooth UI for every flavor -----------------------------------------
# bluez (bluetoothd) ships everywhere, but a pairing UI did not: GNOME
# (gnome-control-center) and COSMIC (cosmic-settings) have native panels,
# KDE gets bluedevil, and XFCE/Cinnamon/MATE/Sway/Hyprland get blueman.
# blueman lives in peripherals, not desktop, so iso-sway's @desktop does
# not absorb it implicitly — each session run-depends on it explicitly.
# Modern blueman uses GDBus: dbus-python/libnotify must not creep back in.
blueman = recipe("peripherals", "blueman")
# rel 3: GLibUnix SIGINT patch — GLib >= 2.87 removed
# GLib.unix_signal_source_new from the introspection namespace and
# every blueman app crashed at startup on GLib 2.90
# (iso-enlightenment GUI 49560688530/49568578214).
assert blueman["package"]["rel"] >= 3
assert "assets/patches/glibunix-signal-source.patch" in \
    blueman["assets"]["include"]
assert "glibunix-signal-source.patch" in blueman["build"]["prepare"]
require_deps("peripherals", "blueman", "build", {"cython", "pygobject", "bluez"})
require_deps("peripherals", "blueman", "run", {
    "python", "pygobject", "pycairo", "gtk3", "bluez", "polkit",
    "network-manager", "libpulse",
})
assert "dbus-python" not in blueman["depends"]["run"]
assert "libnotify" not in blueman["depends"]["run"]
assert "etc/xdg/autostart/blueman.desktop" in blueman["build"]["install"]
for category, session in (
    ("desktop", "gui-session"),
    ("hyprland", "hyprland-session"),
    ("xfce", "xfce-session"),
    ("cinnamon", "cinnamon-desktop-session"),
    ("mate", "mate-session"),
    ("enlightenment", "enlightenment-session"),
    ("awesome", "awesome-session"),
    ("icewm", "icewm-session"),
    ("i3", "i3-session"),
    ("suckless", "suckless-session"),
):
    require_deps(category, session, "run", {"bluez", "blueman"})
# Sway/Hyprland run no XDG autostart: the applet must be exec'd by the
# session config itself (XFCE/Cinnamon/MATE use the autostart entry).
assert "exec blueman-applet" in recipe("desktop", "gui-session")["build"]["install"]
assert 'hl.exec_cmd("blueman-applet")' in recipe(
    "hyprland", "hyprland-session")["build"]["install"]
# AwesomeWM runs no XDG autostart either: rc.lua execs the applet
# (and the polkit agent / audio helper) itself.
_rc = (ROOT / "recipes" / "awesome" / "awesome-session" / "assets"
       / "awesome" / "rc.lua").read_text(encoding="utf-8")
assert 'spawn_once("blueman-applet", "blueman-applet")' in _rc
assert "polkit-mate-authentication-agent-1" in _rc
assert "faseela-audio-session" in _rc
assert "grp:alt_shift_toggle" in _rc
# spawn_once must probe with an argv pgrep (easy_async), never a
# shell line: the shell's own command line contains the command
# being probed for, so pgrep -f matches the shell itself and
# polkit/nm/blueman/screensaver never start. Bracketing the pattern
# did not help (GUI 49659137052 and 49674021858, both 22/23).
assert "awful.spawn.easy_async(" in _rc
assert '{ "pgrep", "-u", os.getenv("USER") or "", "-f", match }' in _rc
assert "pgrep -u" not in _rc
assert recipe("awesome", "awesome-session")["package"]["rel"] >= 5
# IceWM runs no XDG autostart either: the session wrapper asset must
# exec the applet (and the polkit agent, whose autostart entry is
# OnlyShowIn=MATE;COSMIC).
_icewm_wrapper = (ROOT / "recipes" / "icewm" / "icewm-session" /
                  "assets" / "faseela-icewm-session").read_text(encoding="utf-8")
assert "blueman-applet" in _icewm_wrapper
assert "polkit-mate-authentication-agent-1" in _icewm_wrapper
assert "pcmanfm --desktop" in _icewm_wrapper
# KDE: native bluedevil + its bluez-qt framework, wired into kde-session.
require_deps("desktop", "bluez-qt", "build", {"qtbase", "qtdeclarative"})
require_deps("kde", "bluedevil", "run", {"bluez", "bluez-qt", "kcmutils", "libplasma", "kirigami"})
require_deps("kde", "kde-session", "run", {"bluez", "bluedevil"})
# GNOME/COSMIC already ship a Bluetooth panel; they must not gain blueman.
assert "blueman" not in recipe("gnome", "gnome-desktop-session")["depends"]["run"]
require_deps("gnome", "gnome-desktop-session", "run", {"gnome-control-center", "bluez"})
require_deps("cosmic", "cosmic-desktop", "run", {"cosmic-settings", "bluez"})

# The welcome/locale language choice (Arabic/English) must reach the
# installed system: localecfg is the only module that writes it to the
# target /etc/locale.conf, so it must be built (not in SKIP_MODULES) and
# run in the exec sequence after unpackfs has copied the live root.
_calamares = recipe("desktop", "calamares")
assert _calamares["package"]["rel"] >= 4, "Bump calamares rel when changing its shipped files"
assert "localecfg" not in _calamares["build"]["configure"].split("SKIP_MODULES=")[1], (
    "localecfg must not be skipped: it writes the chosen language to the target"
)
_settings = (ROOT / "recipes" / "desktop" / "faseela-calamares-config" / "assets" / "calamares" / "settings.conf").read_text(encoding="utf-8")
_exec = _settings.split("- exec:")[1].split("- show:")[0]
assert "  - localecfg" in _exec, "settings.conf exec sequence must run localecfg"
assert _exec.index("  - unpackfs") < _exec.index("  - localecfg"), (
    "localecfg writes into the target root, so it must run after unpackfs"
)

# --- i3 flavor -------------------------------------------------------------
# The i3 session must wire the same standards as the other flavors:
# dark Faseela theme/icons, wallpaper, US+Arabic Alt+Shift, polkit
# agent, blueman, printing, PipeWire audio, live-only installer.
require_deps("i3", "i3-session", "run", {
    "i3", "i3status", "i3lock", "rofi", "dunst", "xwallpaper",
    "mate-polkit", "polkit", "bluez", "blueman", "printing",
    "system-config-printer", "audio-session", "pipewire",
    "wireplumber", "faseela-branding", "faseela-themes",
    "faseela-icons", "papirus-icon-theme", "xorg-server",
    "xf86-input-libinput",
})
_i3_assets = ROOT / "recipes" / "i3" / "i3-session" / "assets"
_i3_config = (_i3_assets / "i3-config").read_text(encoding="utf-8")
for needle in (
    "xwallpaper --zoom /usr/share/backgrounds/faseela/default.png",
    "setxkbmap -layout us,ara -option grp:alt_shift_toggle",
    "polkit-mate-authentication-agent-1",
    "exec --no-startup-id blueman-applet",
    "exec --no-startup-id nm-applet",
    "status_command i3status",
    "bindsym $mod+F1 exec --no-startup-id faseela-i3-help",
    "bindsym $mod+d exec --no-startup-id $menu",
    "faseela-i3-install",
    "#ebc156",
):
    assert needle in _i3_config, f"i3 config missing {needle!r}"
_i3status = (_i3_assets / "i3status-config").read_text(encoding="utf-8")
assert "colors = true" in _i3status, "i3status must be colored"
# iso-i3 GUI run 49709335529 (20/22): i3status exited 1 and i3bar
# showed "status_command process exited unexpectedly" — the config
# named a keyboard_layout module upstream i3status does not have
# (that name is i3status-rust), a fatal parse error. Rofi likewise
# never loaded /etc/xdg/rofi/config.rasi (icon-theme stayed empty):
# its system-config path is $XDG_CONFIG_DIRS/rofi.rasi.
assert 'order += "keyboard_layout"' not in _i3status, (
    "i3status has no keyboard_layout module; naming it kills the bar"
)
assert "\nkeyboard_layout {" not in _i3status
_i3_session = recipe("i3", "i3-session")
assert _i3_session["package"]["rel"] >= 3, (
    "Bump i3-session rel when fixing the i3status/rofi config paths"
)
_i3_install = _i3_session["build"]["install"]
assert "%{pkgdir}/etc/xdg/rofi.rasi" in _i3_install, (
    "rofi system config must install as /etc/xdg/rofi.rasi"
)
assert "%{pkgdir}/etc/xdg/rofi/config.rasi" not in _i3_install, (
    "rofi never reads /etc/xdg/rofi/config.rasi"
)
for help_file in ("keybinds-en.txt", "keybinds-ar.txt"):
    assert (_i3_assets / help_file).is_file(), f"missing {help_file}"
assert "user-session=i3" in (_i3_assets / "60-faseela-i3.conf").read_text(encoding="utf-8")
assert '"us,ara"' in (_i3_assets / "01-faseela-keyboard.conf").read_text(encoding="utf-8")
assert "gtk-theme-name=Faseela-Dark" in (_i3_assets / "gtk-settings.ini").read_text(encoding="utf-8")
assert "gtk-icon-theme-name=Faseela" in (_i3_assets / "gtk-settings.ini").read_text(encoding="utf-8")
# Audio fallback must recognise the i3 session.
assert "*i3*) session_process=i3" in recipe("desktop", "audio-session")["build"]["install"]


# Shortcut help must not live under /usr/share/doc (iso-openbox GUI
# run 49599722861, 17/18): nawa splits /usr/share/doc into a -doc
# subpackage the ISO does not install, so the Openbox/LXQt help
# entries opened a missing file. The guide ships in the session
# package itself under /usr/share/faseela/<flavor>/.
for _cat, _name, _rel, _flavor, _help in (
    ("openbox", "openbox-session", 3, "openbox", "shortcuts.txt"),
    ("lxqt", "lxqt-desktop-session", 4, "lxqt", "shortcuts.txt"),
    ("awesome", "awesome-session", 3, "awesome", "keybinds.txt"),
):
    _session = recipe(_cat, _name)
    assert _session["package"]["rel"] >= _rel, (
        f"Bump {_name} rel when moving the help file out of "
        "/usr/share/doc"
    )
    _install = _session["build"]["install"]
    assert f"/usr/share/faseela/{_flavor}/{_help}" in _install
    assert "/usr/share/doc/faseela-" not in _install, (
        f"{_name} must not install the help file under /usr/share/doc "
        "(split into an uninstalled -doc subpackage)"
    )
    _assets = ROOT / "recipes" / _cat / _name / "assets"
    for _asset in _assets.rglob("*"):
        if _asset.is_file():
            assert "/usr/share/doc/faseela-" not in _asset.read_text(
                encoding="utf-8", errors="ignore"), (
                f"{_asset} still points at the -doc help-file path"
            )

# AwesomeWM spawn.lua must resolve UnixInputStream from GioUnix
# (as GioUnix.InputStream — GioUnix drops the Unix prefix; rel 3
# used GioUnix.UnixInputStream and stayed nil, GUI 49647247118):
# GLib >= 2.87 removed Gio.UnixInputStream from the introspection
# namespace, so awful.widget.watch crashed the Awesome session at
# login on GLib 2.90 (iso-awesome GUI 49634669503).
_awesome = recipe("awesome", "awesome")
assert _awesome["package"]["rel"] >= 4
assert "assets/patches/giounix-unixinputstream.patch" in \
    _awesome["assets"]["include"]
assert "giounix-unixinputstream.patch" in _awesome["build"]["prepare"]
assert "GioUnix.InputStream" in _awesome["build"]["install"]

print("DESKTOP INTEGRATION VALIDATION PASSED")
