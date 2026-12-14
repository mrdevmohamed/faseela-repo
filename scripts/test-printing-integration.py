#!/usr/bin/env python3
"""Validate the printing stack wiring for every desktop flavor.

Driverless IPP Everywhere printing must reach all desktop flavors:
the `printing` meta package (cupsd, cups-filters, cups-browsed, Avahi,
cups-pk-helper) in every session, system-config-printer where there is
no native panel (Sway, Hyprland, Xfce, Cinnamon, MATE, IceWM, COSMIC),
gnome-control-center's Printers panel on GNOME, and print-manager on
KDE. iso-nogui stays print-free.
"""
from __future__ import annotations

import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def recipe(category: str, name: str) -> dict:
    path = ROOT / "recipes" / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def run_deps(category: str, name: str) -> set[str]:
    return set(recipe(category, name).get("depends", {}).get("run", []))


# The meta package carries the whole daemon/filter/discovery stack.
assert {"cups", "cups-filters", "cups-browsed", "avahi", "cups-pk-helper"} <= run_deps(
    "printing", "printing"
), "printing meta package must pull cupsd, filters, browsed, avahi, pk-helper"

# Sessions: printing everywhere; UI per flavor.
sessions = {
    ("desktop", "gui-session"): {"printing", "system-config-printer"},
    ("hyprland", "hyprland-session"): {"printing", "system-config-printer"},
    ("xfce", "xfce-session"): {"printing", "system-config-printer"},
    ("cinnamon", "cinnamon-desktop-session"): {"printing", "system-config-printer"},
    ("mate", "mate-session"): {"printing", "system-config-printer"},
    ("icewm", "icewm-session"): {"printing", "system-config-printer"},
    ("i3", "i3-session"): {"printing", "system-config-printer"},
    ("suckless", "suckless-session"): {"printing", "system-config-printer"},
    # cosmic-settings has no printers page yet: system-config-printer is
    # the COSMIC printer UI until the native panel lands.
    ("cosmic", "cosmic-desktop"): {"printing", "system-config-printer"},
    ("gnome", "gnome-desktop-session"): {"printing"},
    ("kde", "kde-session"): {"printing", "print-manager"},
}
for (category, name), required in sessions.items():
    missing = required - run_deps(category, name)
    assert not missing, f"{category}/{name}: missing printing deps {sorted(missing)}"

# GNOME's panel is gnome-control-center + cups-pk-helper; KDE's is
# print-manager. Both must link libcups.
assert "libcups" in run_deps("gnome", "gnome-control-center")
assert "libcups" in run_deps("kde", "print-manager")

# The cups/libcups file split: cups removes libcups' files and depends
# on the library instead of conflicting with it.
cups = recipe("printing", "cups")
assert "libcups" in cups["depends"]["run"]
assert cups["relations"]["conflicts"] == [] and cups["relations"]["replaces"] == []
install = cups["build"]["install"]
for owned in ("usr/bin/cups-config", "usr/lib/libcups.so.2", "usr/lib/pkgconfig/cups.pc"):
    assert f"test ! -e %{{pkgdir}}/{owned}" in install, f"cups must guard the split: {owned}"
assert "85-cups.preset" in str(cups["assets"]["include"])

# GTK apps need the CUPS print backend, not just print-to-file.
gtk3 = recipe("desktop", "gtk3")
assert "print_backends=cups,file" in gtk3["build"]["configure"]
assert "libcups" in gtk3["depends"]["run"]

# Flavor closures: stack present in every desktop ISO, absent in nogui.
stack = {"cups", "cups-filters", "cups-browsed", "avahi", "printing"}
for flavor in (
    "iso-sway", "iso-hyprland", "iso-xfce", "iso-cinnamon",
    "iso-mate", "iso-enlightenment", "iso-cosmic", "iso-gnome", "iso-kde", "iso-lxqt",
    "iso-openbox", "iso-awesome", "iso-icewm", "iso-i3", "iso-suckless",
):
    out = subprocess.run(
        [sys.executable, "-I", str(ROOT / "scripts" / "flavor.py"), "resolve", flavor],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    missing = stack - set(out)
    assert not missing, f"{flavor}: printing stack missing {sorted(missing)}"

out = subprocess.run(
    [sys.executable, "-I", str(ROOT / "scripts" / "flavor.py"), "resolve", "iso-nogui"],
    capture_output=True, text=True, check=True,
).stdout.split()
assert not (stack & set(out)), "iso-nogui must stay print-free"

print("printing integration: stack wired into all desktop flavors")
