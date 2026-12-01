#!/usr/bin/env python3
"""Validate Faseela's Unity 7 desktop recipes, session wiring and iso-unity flavor."""

from pathlib import Path
import re
import tomllib

ROOT = Path(__file__).resolve().parents[1]
UNITY = ROOT / "recipes" / "unity"


def recipe(category: str, name: str) -> dict:
    path = ROOT / "recipes" / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


# --- the Unity category must hold every component the session starts ---------
required = {
    "unity", "unity-session", "unity-desktop", "unity-settings-daemon", "unity-gtk-module",
    "compiz", "nux", "bamf", "zeitgeist", "dee", "libunity", "libunity-misc",
    "ido", "libindicator", "libappindicator", "indicator-application", "indicator-appmenu",
    "ibus", "gnome-desktop3", "accountsservice", "colord", "libgusb",
    "xpathselect", "gsettings-ubuntu-touch-schemas", "dconf",
    # Complete Unity 7: own greeter, control-center, Dash lenses + home scope,
    # the four panel indicators and Unity's notification daemon.
    "unity-greeter", "unity-control-center",
    "unity-lens-applications", "unity-lens-files", "unity-lens-music",
    "unity-lens-photos", "unity-lens-video", "unity-scope-home",
    "indicator-sound", "indicator-session", "indicator-datetime", "indicator-power",
    "notify-osd",
}
present = {p.parent.name for p in UNITY.glob("*/recipe.toml")}
assert required <= present, f"missing Unity recipes: {sorted(required - present)}"

# Every Unity recipe is schema v5 with a pinned, checksummed source or is a meta package.
for path in sorted(UNITY.glob("*/recipe.toml")):
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    pkg = data["package"]
    assert pkg["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa", path
    assert pkg["rel"] >= 2, path
    for src in pkg.get("sources", []):
        assert src["url"].startswith("https://"), path
        assert re.fullmatch(r"[0-9a-f]{64}", src["sha256"]), path

# --- session: systemd user manager, no Lomiri, no cinnamon-session -----------
session = recipe("unity", "unity-session")
install = session["build"]["install"]
assert "run-systemd-session" in install
assert "XDG_CURRENT_DESKTOP=\"Unity:Unity7\"" in install
assert "dbus-update-activation-environment --systemd" in install
assert "lightdm.conf.d/50-unity.conf" in install, "LightDM must default to the unity session"
assert "xsessions" in install and "unity.desktop" in install
assert not [l for l in install.splitlines() if "cinnamon" in l and not l.lstrip().startswith("#")]
assert "sleep infinity" in install
assert {"unity", "unity-settings-daemon", "systemd", "dbus"} <= set(session["depends"]["run"])

# --- unity-settings-daemon is started by the session target ------------------
usd = recipe("unity", "unity-settings-daemon")["build"]["install"]
assert "unity-settings-daemon.service" in usd
assert "unity-session.target.wants" in usd
assert "/usr/bin/unity-settings-daemon" in usd

# --- the Unity shell (compiz) is started ONLY by unity7.service ------------
# (QEMU Unity ISO test 2026-11-30: wiring compiz.service into the session
# too started a SECOND compiz on the same display — the second instance died
# as a duplicate window manager, and the first one started before the
# profile-selector pre-step ran, so it loaded only core+ccp and idled
# forever. Upstream Unity starts compiz only through unity7.service, which
# runs compiz-profile-selector first.)
compiz_install = recipe("unity", "compiz")["build"]["install"]
assert "usr/lib/systemd/user/compiz.service" in compiz_install
assert "unity-session.target.wants/compiz.service" not in compiz_install, (
    "compiz.service must NOT be wired into the session: unity7.service is "
    "the only compiz launcher, otherwise two compiz instances fight over "
    "the display"
)
shell_install = recipe("unity", "unity")["build"]["install"]
assert "usr/lib/systemd/user/unity7.service" in shell_install
assert "unity-session.target.wants/unity7.service" in shell_install

# --- meta package: Xorg input, audio autostart, portals, device groups --------
desktop = recipe("unity", "unity-desktop")
d_install = desktop["build"]["install"]
d_run = set(desktop["depends"]["run"])
assert {"unity-session", "unity", "unity-settings-daemon", "compiz", "bamf", "zeitgeist",
        "audio-session", "xorg-server", "xf86-input-libinput", "polkit", "dbus-system",
        "xdg-desktop-portal-gtk", "xkeyboard-config", "xkbcomp",
        "unity-lens-applications", "unity-lens-files", "unity-lens-music",
        "unity-lens-photos", "unity-lens-video", "unity-scope-home",
        "indicator-sound", "indicator-session", "indicator-datetime", "indicator-power",
        "unity-control-center", "notify-osd", "appmenu-gtk-module"} <= d_run
assert "XkbLayout" in d_install and "us,ara" in d_install and "grp:alt_shift_toggle" in d_install
assert "OnlyShowIn=Unity;" in d_install
assert "faseela-audio-session" in d_install
assert "unity-portals.conf" in d_install and "default=gtk" in d_install
hook = desktop["hooks"]["post_install"]
assert "/tmp/.X11-unix" in hook and "/tmp/.ICE-unix" in hook
for group in ("video", "render", "input", "audio"):
    assert group in hook

# --- audio-session lifetime detection knows the Unity shell (compiz) ----------
audio = recipe("gui", "audio-session")
assert "*Unity*) session_process=compiz ;;" in audio["build"]["install"]
assert audio["package"]["rel"] >= 5

# --- Unity shell: no GEIS / AppStream, gestures compiled out -----------------
shell = recipe("unity", "unity")
assert (UNITY / "unity" / "patches" / "no-geis-no-appstream.patch").is_file()
assert "-DENABLE_UNIT_TESTS=OFF" in shell["build"]["configure"]
nux = recipe("unity", "nux")
assert "--disable-gestures" in nux["build"]["configure"]

# --- the image flavor ---------------------------------------------------------
flavors = tomllib.loads((ROOT / "flavors.toml").read_text(encoding="utf-8"))["flavor"]
unity_flavor = flavors["iso-unity"]
assert unity_flavor["extends"] == ["iso-nogui"]
assert {"unity-desktop", "lightdm", "unity-greeter"} <= set(unity_flavor["include"])
for forbidden in ("greetd", "cosmic-greeter", "sway"):
    assert forbidden not in unity_flavor["include"]
assert "disable_services" not in unity_flavor  # LightDM stays the login manager

# --- package group: Unity must be installable like Xfce and COSMIC ----------
groups = tomllib.loads((ROOT / "groups.toml").read_text(encoding="utf-8"))["group"]
unity_group = next(g for g in groups if g["id"] == "unity")
assert unity_group["mandatory"] == ["unity-desktop"]
assert {"lightdm", "unity-greeter", "firefox"} <= set(unity_group["default"])
# The group mirrors iso-unity's desktop applications (minus the meta package).
assert set(unity_flavor["include"]) - {"unity-desktop"} <= set(unity_group["default"])
# Every group member must be a real recipe (check-groups.py also enforces this).
all_recipes = {p.parent.name for p in (ROOT / "recipes").glob("*/*/recipe.toml")}
for member in unity_group["mandatory"] + unity_group["default"] + unity_group["optional"]:
    assert member in all_recipes, f"unity group member {member!r} has no recipe"

# --- documentation: recipe counts, layout and the runtime smoke checklist ----
recipes_readme = (ROOT / "recipes" / "README.md").read_text(encoding="utf-8")
assert "├── unity/" in recipes_readme, "recipes/README.md must list the unity category"
assert "73 Unity" in recipes_readme, "recipes/README.md must count the Unity recipes"
recipe_count = len(list((ROOT / "recipes").glob("*/*/recipe.toml")))
assert f"{recipe_count} recipes" in recipes_readme, (
    f"recipes/README.md must report the actual recipe file count ({recipe_count})"
)
assert str(recipe_count) in recipes_readme
layout = (ROOT / "docs" / "repository-layout.md").read_text(encoding="utf-8")
assert "| **unity** |" in layout, "docs/repository-layout.md must list the unity category"

smoke_doc = ROOT / "docs" / "unity-smoke-tests.md"
assert smoke_doc.is_file(), "docs/unity-smoke-tests.md: repeatable runtime checklist is missing"
doc = smoke_doc.read_text(encoding="utf-8")
for heading in (
    "## Test layers",
    "## A. Clean-install scenario",
    "### A3. Perform the controlled LightDM login test",
    "### A5. Exercise session services and desktop features",
    "### A6. Check systemd supervision after desktop use",
    "## B. Upgrade scenario",
    "## C. Failure report",
    "## D. Pull-request CI checks",
):
    assert heading in doc, f"docs/unity-smoke-tests.md: missing section: {heading}"
for required_text in (
    "iso-unity",
    "Exec=/usr/bin/unity-session",
    "user-session=unity",
    "unity-session.target",
    "unity-settings-daemon.service",
    "OnlyShowIn=Unity;",
    "unity-portals.conf",
    "libunityshell.so",
    "disposable VM",
):
    assert required_text in doc, f"docs/unity-smoke-tests.md: missing: {required_text}"

# --- Unity needs Ubuntu's ubuntu-lock-on-suspend screensaver key --------------
# (QEMU Unity ISO test 2026-12-01: compiz crashed in a loop with
# "Settings schema 'org.gnome.desktop.screensaver' does not contain a key
# named 'ubuntu-lock-on-suspend'" followed by "trap int3 ... in
# libglib-2.0.so.0.8200.2", status=5/TRAP — the Unity lockscreen reads the
# key with g_settings_get_boolean() during unityshell startup, and glib's
# missing-key path is g_error(), which is fatal before any caller code runs.
# The key must exist in the schema shipped in the image.)
gds = recipe("gui", "gsettings-desktop-schemas")
assert gds["package"]["rel"] >= 3
assert "patches/ubuntu-lock-on-suspend.patch" in gds["assets"]["include"]
assert "ubuntu-lock-on-suspend.patch" in gds["build"]["prepare"]
assert "ubuntu-lock-on-suspend" in gds["build"]["install"]
patch = ROOT / "recipes" / "gui" / "gsettings-desktop-schemas" / "patches" / "ubuntu-lock-on-suspend.patch"
assert patch.is_file()
patch_text = patch.read_text(encoding="utf-8")
assert '<key name="ubuntu-lock-on-suspend" type="b">' in patch_text
assert "<default>true</default>" in patch_text
assert "org.gnome.desktop.screensaver.gschema.xml.in" in patch_text

# --- Unity must not segfault in the DBusProxy async callbacks -----------------
# (QEMU Unity ISO retest 2026-12-01, run 46579571050: every compiz instance
# died ~5 s after unityshell started with "segfault at 18 ... in
# libsigc-2.0.so.0.0.0", status=11/SEGV, restart loop ~11 s/cycle. The fault
# address pins the crash to a sigc::signal at offset 0x10 of a NULL object,
# which in the bus-connection-arrival path is glib::DBusProxy::connected,
# emitted as owner_->connected.emit() in OnProxyConnectCallback /
# OnProxyNameOwnerChanged — the async creation callback can run after the
# proxy was destroyed. The recipe patch guards both emit sites.)
assert shell["package"]["rel"] >= 6
assert "patches/dbusproxy-null-owner-guard.patch" in shell["assets"]["include"]
assert "dbusproxy-null-owner-guard.patch" in shell["build"]["prepare"]
dbusproxy_patch = ROOT / "recipes" / "unity" / "unity" / "patches" / "dbusproxy-null-owner-guard.patch"
assert dbusproxy_patch.is_file()
dbusproxy_patch_text = dbusproxy_patch.read_text(encoding="utf-8")
assert "if (!self->owner_)" in dbusproxy_patch_text
assert "if (!owner_)" in dbusproxy_patch_text
assert "OnProxyConnectCallback" in dbusproxy_patch_text
assert "OnProxyNameOwnerChanged" in dbusproxy_patch_text
assert "UnityCore/GLibDBusProxy.cpp" in dbusproxy_patch_text

# --- Unity must not segfault building launcher device icons ------------------
# (QEMU Unity ISO debug run 2026-12-01, run 46621926705: the gdb backtrace
# PROVED the crash is sigc::signal_base::connect() in the
# StorageLauncherIcon constructor — FileManager::GetDefault() returns null
# when the default handler for inode/directory is neither Nautilus nor
# Nemo (Faseela ships Thunar as the only file manager), and the constructor
# does file_manager_->locations_changed.connect(...) on the signal at
# offset 0x10 of a null object → SIGSEGV at 0x18, compiz dies ~5 s after
# unityshell starts, shell never paints. The recipe patch falls back to
# GnomeFileManager::Get() for unknown handlers; its Open() delegates to
# the default handler via g_app_info_launch_default_for_uri, so device
# icons open in Thunar.)
assert shell["package"]["rel"] >= 7
assert "patches/filemanager-unknown-handler-fallback.patch" in shell["assets"]["include"]
assert "filemanager-unknown-handler-fallback.patch" in shell["build"]["prepare"]
fm_patch = ROOT / "recipes" / "unity" / "unity" / "patches" / "filemanager-unknown-handler-fallback.patch"
assert fm_patch.is_file()
fm_patch_text = fm_patch.read_text(encoding="utf-8")
assert "unity-shared/FileManager.cpp" in fm_patch_text
assert "GetDefault()" in fm_patch_text
assert "Faseela: the default handler may be neither Nautilus nor Nemo" in fm_patch_text
assert "fm = GnomeFileManager::Get();" in fm_patch_text

# --- Unity session defaults: Faseela theme, icons, cursor, wallpaper -------
# Unity's schema defaults are Adwaita/Adwaita; the session meta-package
# carries a per-package gschema override naming Faseela-Dark (theme),
# Adwaita (icons, stage 1 — Papirus lands in stage 2) and the shipped
# lapis wallpaper, plus the faseela-themes package itself. The hook
# compiles the schemas so the override takes effect at install time.
unity_desktop = recipe("unity", "unity-desktop")
assert unity_desktop["package"]["rel"] >= 5, "Bump unity-desktop rel for the Papirus-Dark icon default"
assert "faseela-themes" in unity_desktop["depends"]["run"]
assert "papirus-icon-theme" in unity_desktop["depends"]["run"]
unity_desktop_install = unity_desktop["build"]["install"]
assert "90-faseela-unity.gschema.override" in unity_desktop_install
assert "gtk-theme='Faseela-Dark'" in unity_desktop_install
assert "icon-theme='Papirus-Dark'" in unity_desktop_install
assert "cursor-theme='Adwaita'" in unity_desktop_install
assert "picture-uri='file:///usr/share/backgrounds/faseela/default.png'" in unity_desktop_install
assert "picture-uri-dark='file:///usr/share/backgrounds/faseela/default.png'" in unity_desktop_install
assert "glib-compile-schemas /usr/share/glib-2.0/schemas" in unity_desktop.get("hooks", {}).get("post_install", "")

print("Unity integration checks passed")
