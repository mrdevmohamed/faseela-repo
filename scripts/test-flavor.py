#!/usr/bin/env python3
"""scripts/test-flavor.py — flavor.py on a tiny synthetic tree, then the real one."""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flavor  # noqa: E402


def tree(d: Path, recipes: dict):
    for name, (cat, deps) in recipes.items():
        p = d / "recipes" / cat / name
        p.mkdir(parents=True)
        run = ", ".join(f'"{x}"' for x in deps.get("run", []))
        build = ", ".join(f'"{x}"' for x in deps.get("build", []))
        (p / "recipe.toml").write_text(
            f'[package]\nname = "{name}"\nversion = "1"\n[depends]\nbuild = [{build}]\nrun = [{run}]\n')
    return d / "recipes"


class Flavors(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.recipes = flavor.load_recipes(tree(d, {
            "libc": ("base", {}),
            "base-files": ("base", {}),
            "systemd": ("system", {"run": ["base-files >= 0.4-12"]}),
            "cc": ("base", {"run": ["libc"]}),
            "rust": ("extra", {"run": ["cc"]}),
            "nawa": ("base", {"build": ["rust"], "run": []}),
            "vim": ("extra", {"run": ["libc"]}),
            "sway": ("gui", {"run": ["libc"]}),
        }))
        (d / "f.toml").write_text(textwrap.dedent("""
            [flavor.systemd-test]
            include = ["systemd"]
            [flavor.boot]
            include = ["nawa"]
            closure = "build"
            disable_services = ["getty-tty1"]
            [flavor.boot-child]
            extends = ["boot"]
            enable_services = ["cosmic-greeter"]
            [flavor.min]
            include = ["nawa", "vim"]
            [flavor.big]
            extends = ["min"]
            include = ["@gui"]
            exclude = ["vim"]
        """))
        self.flavors = flavor.load_flavors(d / "f.toml")

    def tearDown(self):
        self.tmp.cleanup()

    def r(self, n):
        return flavor.resolve(self.flavors, self.recipes, n)

    def test_run_closure_skips_build_deps(self):
        self.assertEqual(self.r("min"), ["nawa", "libc", "vim"])

    def test_versioned_runtime_dependency_uses_package_name(self):
        self.assertEqual(self.r("systemd-test"), ["base-files", "systemd"])

    def test_build_closure_adds_build_deps_first(self):
        self.assertEqual(self.r("boot"), ["libc", "cc", "rust", "nawa"])

    def test_extends_include_exclude(self):
        self.assertEqual(self.r("big"), ["nawa", "libc", "sway"])

    def test_unknown_things_are_errors(self):
        for bad in ({"include": ["nope"]}, {"include": ["@nope"]}, {"extends": ["nope"]},
                    {"exclude": ["nope"]}):
            self.flavors["x"] = bad
            with self.assertRaises(flavor.FlavorError, msg=bad):
                self.r("x")

    def test_cycle(self):
        self.flavors["a"] = {"extends": ["b"]}
        self.flavors["b"] = {"extends": ["a"]}
        with self.assertRaises(flavor.FlavorError):
            self.r("a")

    def test_service_actions_are_inherited(self):
        self.assertEqual(
            flavor.resolve_services(self.flavors, "boot-child"),
            [("disable", "getty-tty1"), ("enable", "cosmic-greeter")],
        )

    def test_invalid_service_names_and_conflicts_are_rejected(self):
        path = Path(self.tmp.name) / "bad-services.toml"
        for fields in (
            'enable_services = ["../lightdm"]',
            'enable_services = ["getty/tty1"]',
            'enable_services = ["same"]\ndisable_services = ["same"]',
        ):
            path.write_text("[flavor.bad]\n" + fields + "\n", encoding="utf-8")
            with self.assertRaises(flavor.FlavorError):
                flavor.load_flavors(path)


class RealTree(unittest.TestCase):
    def test_every_flavor_resolves_and_bootstrap_is_contained(self):
        root = Path(__file__).resolve().parent.parent
        flavors = flavor.load_flavors(root / "flavors.toml")
        recipes = flavor.load_recipes(root / "recipes")
        got = {n: flavor.resolve(flavors, recipes, n) for n in flavors}
        for n in ("iso-nogui", "iso-sway", "iso-xfce", "iso-cinnamon", "iso-mate", "iso-enlightenment", "iso-cosmic", "iso-gnome", "iso-kde", "iso-hyprland", "iso-budgie", "iso-lxqt", "iso-openbox", "iso-awesome", "iso-icewm", "iso-i3", "iso-suckless", "rootfs-min"):
            # nawa must be installable into every image
            self.assertIn("nawa", got[n], n)
        self.assertIn("base-devel", got["rootfs-min"])
        # Live images ship prebuilt packages, not the build toolchain.
        heavy = {"base-devel", "rust", "binutils", "make", "linux-headers", "cmake", "meson",
                 "ninja", "autoconf", "automake", "libtool", "gdb", "valgrind"}
        for n in ("iso-nogui", "iso-sway", "iso-xfce", "iso-cinnamon", "iso-mate", "iso-enlightenment", "iso-cosmic", "iso-gnome", "iso-kde", "iso-hyprland", "iso-budgie", "iso-lxqt", "iso-openbox", "iso-awesome", "iso-icewm", "iso-i3", "iso-suckless"):
            self.assertFalse(heavy & set(got[n]), f"{n}: {sorted(heavy & set(got[n]))}")
        # ... but what installed packages load at run time must stay.
        for n in ("iso-nogui", "iso-xfce"):
            self.assertTrue({"gcc", "perl", "python", "pkgconf"} <= set(got[n]), n)
        self.assertIn("llvm", got["iso-xfce"])  # libLLVM for Mesa
        # seed extends bootstrap and deliberately adds the Rust toolchain.
        # Keep the bootstrap core intact without requiring both flavors to be identical.
        self.assertTrue(set(got["bootstrap"]) <= set(got["seed"]))
        self.assertIn("rust", got["seed"])
        self.assertNotIn("linux-firmware", got["iso-nogui"])
        self.assertIn("sway", got["iso-sway"])
        self.assertIn("cosmic-desktop", got["iso-cosmic"])
        self.assertIn("cosmic-comp", got["iso-cosmic"])
        self.assertIn("cosmic-files", got["iso-cosmic"])
        self.assertNotIn("sway", got["iso-cosmic"])
        self.assertIn("greetd", got["iso-cosmic"])
        self.assertIn("cosmic-greeter", got["iso-cosmic"])
        self.assertIn("mpv", got["iso-cosmic"])
        self.assertNotIn("lightdm", got["iso-cosmic"])
        self.assertNotIn("lightdm-gtk-greeter", got["iso-cosmic"])
        self.assertIn("gnome-desktop-session", got["iso-gnome"])
        self.assertIn("gnome-shell", got["iso-gnome"])
        self.assertIn("gdm", got["iso-gnome"])
        self.assertIn("nautilus", got["iso-gnome"])
        self.assertIn("gnome-console", got["iso-gnome"])
        self.assertIn("gnome-control-center", got["iso-gnome"])
        self.assertIn("firefox", got["iso-gnome"])
        self.assertIn("mpv", got["iso-gnome"])
        self.assertIn("atril", got["iso-gnome"])
        self.assertIn("eom", got["iso-gnome"])
        self.assertIn("engrampa", got["iso-gnome"])
        self.assertIn("flatpak", got["iso-gnome"])
        self.assertNotIn("lightdm", got["iso-gnome"])
        self.assertNotIn("lightdm-gtk-greeter", got["iso-gnome"])
        self.assertNotIn("sway", got["iso-gnome"])
        self.assertNotIn("cosmic-desktop", got["iso-gnome"])
        self.assertNotIn("xfce-session", got["iso-gnome"])
        self.assertIn("kde-session", got["iso-kde"])
        self.assertIn("plasma-workspace", got["iso-kde"])
        self.assertIn("kwin", got["iso-kde"])
        self.assertIn("sddm", got["iso-kde"])
        self.assertIn("dolphin", got["iso-kde"])
        self.assertIn("konsole", got["iso-kde"])
        self.assertIn("kate", got["iso-kde"])
        self.assertIn("gwenview", got["iso-kde"])
        self.assertIn("okular", got["iso-kde"])
        self.assertIn("ark", got["iso-kde"])
        self.assertIn("firefox", got["iso-kde"])
        self.assertIn("mpv", got["iso-kde"])
        self.assertIn("flatpak", got["iso-kde"])
        self.assertNotIn("lightdm", got["iso-kde"])
        self.assertNotIn("lightdm-gtk-greeter", got["iso-kde"])
        self.assertNotIn("sway", got["iso-kde"])
        self.assertNotIn("cosmic-desktop", got["iso-kde"])
        self.assertNotIn("gnome-desktop-session", got["iso-kde"])
        # LXQt: X11 session + Openbox + LightDM, recipes in recipes/lxqt/
        # so iso-sway's @desktop must not absorb them.
        self.assertIn("lxqt-desktop-session", got["iso-lxqt"])
        self.assertIn("lxqt-session", got["iso-lxqt"])
        self.assertIn("lxqt-panel", got["iso-lxqt"])
        self.assertIn("openbox", got["iso-lxqt"])
        self.assertIn("pcmanfm-qt", got["iso-lxqt"])
        self.assertIn("qterminal", got["iso-lxqt"])
        self.assertIn("lxqt-policykit", got["iso-lxqt"])
        self.assertIn("lightdm", got["iso-lxqt"])
        self.assertIn("lightdm-gtk-greeter", got["iso-lxqt"])
        self.assertIn("blueman", got["iso-lxqt"])
        self.assertIn("printing", got["iso-lxqt"])
        self.assertIn("faseela-store", got["iso-lxqt"])
        self.assertIn("firefox", got["iso-lxqt"])
        self.assertIn("flatpak", got["iso-lxqt"])
        self.assertNotIn("sway", got["iso-lxqt"])
        self.assertNotIn("gui-session", got["iso-lxqt"])
        self.assertNotIn("sddm", got["iso-lxqt"])
        self.assertNotIn("gdm", got["iso-lxqt"])
        self.assertNotIn("lxqt-panel", got["iso-sway"])
        self.assertNotIn("openbox", got["iso-sway"])
        # The shared openbox recipe (recipes/openbox/) now carries
        # imlib2 for both flavors; LXQt must not absorb the standalone
        # session/panel, and vice versa.
        self.assertIn("imlib2", got["iso-lxqt"])
        self.assertNotIn("openbox-session", got["iso-lxqt"])
        self.assertNotIn("tint2", got["iso-lxqt"])
        # Standalone Openbox (not LXQt): WM + tint2 + pcmanfm desktop,
        # LightDM greeter, store, printing/bluetooth; no lxqt/sway.
        self.assertIn("openbox-session", got["iso-openbox"])
        self.assertIn("openbox", got["iso-openbox"])
        self.assertIn("imlib2", got["iso-openbox"])
        self.assertIn("tint2", got["iso-openbox"])
        self.assertIn("pcmanfm", got["iso-openbox"])
        self.assertIn("lightdm", got["iso-openbox"])
        self.assertIn("lightdm-gtk-greeter", got["iso-openbox"])
        self.assertIn("faseela-store", got["iso-openbox"])
        self.assertIn("blueman", got["iso-openbox"])
        self.assertIn("printing", got["iso-openbox"])
        self.assertIn("firefox", got["iso-openbox"])
        self.assertNotIn("sway", got["iso-openbox"])
        self.assertFalse(any(x.startswith("lxqt") for x in got["iso-openbox"]))
        self.assertIn("lightdm", got["iso-xfce"])
        self.assertIn("lightdm-gtk-greeter", got["iso-xfce"])
        self.assertIn("mpv", got["iso-xfce"])
        self.assertIn("atril", got["iso-xfce"])
        self.assertIn("eom", got["iso-xfce"])
        self.assertIn("engrampa", got["iso-xfce"])
        self.assertIn("flatpak", got["iso-xfce"])
        self.assertIn("cinnamon-desktop-session", got["iso-cinnamon"])
        self.assertIn("cinnamon", got["iso-cinnamon"])
        self.assertIn("lightdm", got["iso-cinnamon"])
        self.assertIn("lightdm-gtk-greeter", got["iso-cinnamon"])
        self.assertNotIn("greetd", got["iso-cinnamon"])
        self.assertNotIn("mate-session", got["iso-cinnamon"])
        self.assertIn("mpv", got["iso-cinnamon"])
        self.assertIn("atril", got["iso-cinnamon"])
        self.assertIn("eom", got["iso-cinnamon"])
        self.assertIn("engrampa", got["iso-cinnamon"])
        self.assertIn("xfce4-screenshooter", got["iso-cinnamon"])
        self.assertIn("flatpak", got["iso-cinnamon"])
        self.assertIn("mate-session", got["iso-mate"])
        self.assertIn("marco", got["iso-mate"])
        self.assertIn("lightdm", got["iso-mate"])
        self.assertIn("lightdm-gtk-greeter", got["iso-mate"])
        self.assertNotIn("greetd", got["iso-mate"])
        self.assertIn("mpv", got["iso-mate"])
        self.assertIn("xfce4-screenshooter", got["iso-mate"])
        self.assertIn("flatpak", got["iso-mate"])
        self.assertNotIn("cinnamon-desktop-session", got["iso-mate"])
        self.assertIn("enlightenment-session", got["iso-enlightenment"])
        self.assertIn("enlightenment", got["iso-enlightenment"])
        self.assertIn("efl", got["iso-enlightenment"])
        self.assertIn("terminology", got["iso-enlightenment"])
        self.assertIn("pcmanfm", got["iso-enlightenment"])
        self.assertIn("lightdm", got["iso-enlightenment"])
        self.assertIn("lightdm-gtk-greeter", got["iso-enlightenment"])
        self.assertIn("firefox", got["iso-enlightenment"])
        self.assertIn("mpv", got["iso-enlightenment"])
        self.assertIn("atril", got["iso-enlightenment"])
        self.assertIn("eom", got["iso-enlightenment"])
        self.assertIn("engrampa", got["iso-enlightenment"])
        self.assertIn("mousepad", got["iso-enlightenment"])
        self.assertIn("flatpak", got["iso-enlightenment"])
        self.assertIn("faseela-store", got["iso-enlightenment"])
        self.assertIn("calamares", got["iso-enlightenment"])
        self.assertIn("blueman", got["iso-enlightenment"])
        self.assertIn("printing", got["iso-enlightenment"])
        for dm in ("greetd", "cosmic-greeter", "sddm", "gdm"):
            self.assertNotIn(dm, got["iso-enlightenment"])
        for other in ("xfce-session", "mate-session",
                      "cinnamon-desktop-session", "sway", "gui-session",
                      "hyprland-session", "gnome-desktop-session",
                      "kde-session", "cosmic-desktop",
                      "budgie-desktop-session", "lxqt-desktop-session"):
            self.assertNotIn(other, got["iso-enlightenment"])
        # The EFL stack must not leak into the Sway image via @desktop:
        # recipes/enlightenment/ is outside recipes/desktop/ on purpose.
        self.assertNotIn("enlightenment", got["iso-sway"])
        self.assertNotIn("efl", got["iso-sway"])
        self.assertIn("icewm-session", got["iso-icewm"])
        self.assertIn("icewm", got["iso-icewm"])
        self.assertIn("imlib2", got["iso-icewm"])
        self.assertIn("pcmanfm", got["iso-icewm"])
        self.assertIn("xfce4-terminal", got["iso-icewm"])
        self.assertIn("mate-polkit", got["iso-icewm"])
        self.assertIn("lightdm", got["iso-icewm"])
        self.assertIn("lightdm-gtk-greeter", got["iso-icewm"])
        self.assertIn("firefox", got["iso-icewm"])
        self.assertIn("mpv", got["iso-icewm"])
        self.assertIn("atril", got["iso-icewm"])
        self.assertIn("eom", got["iso-icewm"])
        self.assertIn("engrampa", got["iso-icewm"])
        self.assertIn("mousepad", got["iso-icewm"])
        self.assertIn("flatpak", got["iso-icewm"])
        self.assertIn("faseela-store", got["iso-icewm"])
        self.assertIn("calamares", got["iso-icewm"])
        self.assertIn("blueman", got["iso-icewm"])
        self.assertIn("printing", got["iso-icewm"])
        for dm in ("greetd", "cosmic-greeter", "sddm", "gdm"):
            self.assertNotIn(dm, got["iso-icewm"])
        for other in ("xfce-session", "mate-session",
                      "cinnamon-desktop-session", "sway", "gui-session",
                      "hyprland-session", "gnome-desktop-session",
                      "kde-session", "cosmic-desktop",
                      "budgie-desktop-session", "lxqt-desktop-session",
                      "enlightenment-session", "openbox-session",
                      "awesome-session"):
            self.assertNotIn(other, got["iso-icewm"])
        # The IceWM stack must not leak into the Sway image via
        # @desktop: recipes/icewm/ is outside recipes/desktop/ on
        # purpose (imlib2 lives in recipes/openbox/, shared).
        self.assertNotIn("icewm", got["iso-sway"])
        self.assertNotIn("imlib2", got["iso-sway"])
        self.assertNotIn("greetd", got["iso-xfce"])
        self.assertNotIn("cosmic-greeter", got["iso-xfce"])
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-cosmic"),
            [("disable", "getty@tty1"), ("disable", "lightdm"), ("enable", "cosmic-greeter")],
        )
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-gnome"),
            [("disable", "getty@tty1"), ("disable", "lightdm"), ("enable", "gdm")],
        )
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-kde"),
            [("disable", "getty@tty1"), ("disable", "lightdm"), ("enable", "sddm")],
        )
        # Hyprland: the Sway app set with the compositor/session swapped.
        self.assertIn("hyprland", got["iso-hyprland"])
        self.assertIn("hyprland-session", got["iso-hyprland"])
        self.assertIn("waybar", got["iso-hyprland"])
        self.assertIn("mako", got["iso-hyprland"])
        self.assertIn("swaybg", got["iso-hyprland"])
        self.assertIn("swaylock", got["iso-hyprland"])
        self.assertIn("mate-polkit", got["iso-hyprland"])
        self.assertIn("xdg-desktop-portal-wlr", got["iso-hyprland"])
        self.assertIn("firefox", got["iso-hyprland"])
        self.assertIn("mpv", got["iso-hyprland"])
        self.assertIn("atril", got["iso-hyprland"])
        self.assertIn("eom", got["iso-hyprland"])
        self.assertIn("engrampa", got["iso-hyprland"])
        self.assertIn("mousepad", got["iso-hyprland"])
        self.assertIn("flatpak", got["iso-hyprland"])
        self.assertIn("faseela-store", got["iso-hyprland"])
        self.assertIn("calamares", got["iso-hyprland"])
        # The Sway session is fully replaced: hyprland-session owns the
        # same mimeapps.list/defaults.list/settings.ini paths as
        # gui-session, so the two may never co-install. emptty
        # run-depends on gui-session and must go with it.
        self.assertNotIn("sway", got["iso-hyprland"])
        self.assertNotIn("gui-session", got["iso-hyprland"])
        self.assertNotIn("emptty", got["iso-hyprland"])
        self.assertNotIn("zed", got["iso-hyprland"])
        self.assertIn("budgie-desktop-session", got["iso-budgie"])
        self.assertIn("budgie-desktop", got["iso-budgie"])
        self.assertIn("budgie-control-center", got["iso-budgie"])
        self.assertIn("budgie-desktop-view", got["iso-budgie"])
        self.assertIn("labwc", got["iso-budgie"])
        self.assertIn("lightdm", got["iso-budgie"])
        self.assertIn("lightdm-gtk-greeter", got["iso-budgie"])
        self.assertIn("blueman", got["iso-budgie"])
        self.assertIn("printing", got["iso-budgie"])
        self.assertIn("faseela-store", got["iso-budgie"])
        self.assertIn("calamares", got["iso-budgie"])
        self.assertIn("firefox", got["iso-budgie"])
        self.assertNotIn("sway", got["iso-budgie"])
        self.assertNotIn("gui-session", got["iso-budgie"])
        self.assertNotIn("gnome-shell", got["iso-budgie"])
        self.assertNotIn("sddm", got["iso-budgie"])
        self.assertNotIn("gdm", got["iso-budgie"])
        # Budgie recipes must not leak into the Sway image via @desktop.
        self.assertNotIn("budgie-desktop", got["iso-sway"])
        self.assertNotIn("labwc", got["iso-sway"])
        # Hyprland starts from the tty1 text login (start-hyprland): no
        # other flavor's display manager may claim that VT.
        for dm in ("sddm", "lightdm", "lightdm-gtk-greeter", "gdm",
                   "greetd", "cosmic-greeter"):
            self.assertNotIn(dm, got["iso-hyprland"])
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-hyprland"),
            [],
        )
        # AwesomeWM: X11 tiling session on LightDM, recipes under
        # recipes/awesome/ so iso-sway's @desktop never absorbs them.
        for pkg in ("awesome", "awesome-session", "lua53", "lgi",
                    "lightdm", "lightdm-gtk-greeter", "blueman",
                    "mate-polkit", "printing", "system-config-printer",
                    "firefox", "mpv", "atril", "eom", "engrampa",
                    "flatpak", "faseela-store", "calamares"):
            self.assertIn(pkg, got["iso-awesome"], pkg)
        for pkg in ("sway", "gui-session", "hyprland", "hyprland-session",
                    "xfce-session", "greetd", "cosmic-greeter", "gdm",
                    "sddm", "zed"):
            self.assertNotIn(pkg, got["iso-awesome"], pkg)
        # The AwesomeWM stack must not leak into the Sway image.
        self.assertNotIn("awesome", got["iso-sway"])
        self.assertNotIn("awesome-session", got["iso-sway"])
        # i3: X11 tiling session with LightDM, like Xfce/MATE.
        for pkg in ("i3", "i3-session", "i3status", "i3lock", "rofi",
                    "dunst", "xwallpaper", "mate-polkit", "blueman",
                    "lightdm", "lightdm-gtk-greeter", "pipewire",
                    "wireplumber", "printing", "system-config-printer",
                    "firefox", "mpv", "atril", "eom", "engrampa",
                    "mousepad", "flatpak", "faseela-store", "calamares"):
            self.assertIn(pkg, got["iso-i3"], pkg)
        # No other flavor's session/compositor/DM may leak in:
        # i3-session owns the shared mimeapps/settings.ini paths.
        for other in ("sway", "gui-session", "hyprland-session",
                      "xfce-session", "mate-session",
                      "cinnamon-desktop-session", "gnome-desktop-session",
                      "kde-session", "cosmic-desktop", "sddm", "gdm",
                      "greetd", "cosmic-greeter", "emptty", "zed"):
            self.assertNotIn(other, got["iso-i3"], other)
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-i3"),
            [],
        )
        # Suckless: dwm stack in, no other session, LightDM enabled.
        for pkg in ("dwm", "st", "dmenu", "slstatus", "slock", "feh",
                    "dunst", "suckless-session", "lightdm",
                    "lightdm-gtk-greeter", "faseela-store", "blueman",
                    "printing", "pipewire"):
            self.assertIn(pkg, got["iso-suckless"])
        for pkg in ("sway", "gui-session", "hyprland-session",
                    "xfce-session", "mate-session", "sddm", "gdm"):
            self.assertNotIn(pkg, got["iso-suckless"])
        # The suckless recipes must not leak into Sway via @desktop.
        for pkg in ("dwm", "suckless-session"):
            self.assertNotIn(pkg, got["iso-sway"])
        self.assertEqual(
            flavor.resolve_services(flavors, "iso-suckless"),
            [("enable", "lightdm")],
        )
        self.assertNotIn("cosmic-desktop", got["iso-sway"])
        # Sway starts from the tty1 text login: no other flavor's display
        # manager may claim that VT (sddm under recipes/desktop/ leaked in
        # through @desktop and Sway never appeared, GUI 49045243823).
        for dm in ("sddm", "lightdm", "lightdm-gtk-greeter", "gdm",
                   "greetd", "cosmic-greeter"):
            self.assertNotIn(dm, got["iso-sway"])
        self.assertNotIn("sway", got["iso-nogui"])
        self.assertNotIn("zed", got["iso-sway"])
        self.assertNotIn("huiontablet", got["iso-sway"])
        self.assertNotIn("huiontablet", got["iso-xfce"])
        self.assertIn("firefox", got["iso-sway"])
        self.assertIn("mpv", got["iso-sway"])
        self.assertIn("atril", got["iso-sway"])
        self.assertIn("eom", got["iso-sway"])
        self.assertIn("engrampa", got["iso-sway"])
        self.assertIn("mousepad", got["iso-sway"])
        self.assertIn("flatpak", got["iso-sway"])
        self.assertIn("libpulse", got["iso-sway"])
        self.assertNotIn("telegram-desktop", got["iso-sway"])
        self.assertEqual(
            set(flavors),
            {"bootstrap", "seed", "rootfs-min", "iso-nogui", "iso-sway", "iso-xfce", "iso-cinnamon", "iso-mate", "iso-enlightenment", "iso-cosmic", "iso-gnome", "iso-kde", "iso-hyprland", "iso-budgie", "iso-lxqt", "iso-openbox", "iso-awesome", "iso-icewm", "iso-i3", "iso-suckless"},
        )

    def test_desktop_flavors_ship_arabic_and_emoji_fonts(self):
        # Every desktop flavor (explicit lists and @desktop/@cosmic alike)
        # must carry the Arabic UI font and the color emoji font, and the
        # installer, so Arabic text and emoji render everywhere.
        root = Path(__file__).resolve().parent.parent
        recipes = flavor.load_recipes(root / "recipes")
        flavors = flavor.load_flavors(root / "flavors.toml")
        for name in ("iso-sway", "iso-hyprland", "iso-xfce", "iso-cinnamon",
                     "iso-mate", "iso-enlightenment", "iso-cosmic", "iso-gnome",
                     "iso-kde", "iso-lxqt", "iso-openbox", "iso-awesome", "iso-icewm", "iso-i3", "iso-suckless"):
            got = flavor.resolve(flavors, recipes, name)
            for pkg in ("noto-fonts-arabic", "noto-color-emoji",
                        "calamares", "faseela-calamares-config"):
                self.assertIn(pkg, got, f"{name} is missing {pkg}")

    def test_base_files_first_everywhere(self):
        # base-files owns the merged-/usr symlinks (/sbin -> usr/bin ...). If glibc
        # lands first it owns /sbin and base-files fails with "file conflicts
        # installing base-files: /sbin (owned by glibc)" (iso-nogui/iso-sway, 1 Nov).
        root = Path(__file__).resolve().parent.parent
        flavors = flavor.load_flavors(root / "flavors.toml")
        recipes = flavor.load_recipes(root / "recipes")
        for n in flavors:
            got = flavor.resolve(flavors, recipes, n)
            if "base-files" in got:
                self.assertEqual(got[0], "base-files", n)
        # moving it to the front must not put it before a dependency of its own
        self.assertEqual(recipes["base-files"][1].get("run", []), [])

    def test_installed_packages_come_after_their_run_dependencies(self):
        # mkflavor installs one package at a time with --no-deps, so the order
        # is the only thing that makes each package's libraries available.
        root = Path(__file__).resolve().parent.parent
        flavors = flavor.load_flavors(root / "flavors.toml")
        recipes = flavor.load_recipes(root / "recipes")
        for n in flavors:
            got = flavor.resolve(flavors, recipes, n)
            pos = {p: i for i, p in enumerate(got)}
            for p in got:
                for raw_dep in recipes[p][1].get("run", []):
                    dep = flavor.requirement_name(raw_dep)
                    if dep in pos:
                        self.assertLess(pos[dep], pos[p], f"{n}: {dep} must precede {p}")
                    else:
                        self.assertIn(
                            dep,
                            flavors[n].get("exclude", [])
                            + [x for f in flavors.values() for x in f.get("exclude", [])],
                            f"{n}: {p} needs {dep}, which is not in the flavor",
                        )


if __name__ == "__main__":
    unittest.main()
