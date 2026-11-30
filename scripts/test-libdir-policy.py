#!/usr/bin/env python3
"""Guard: libraries must be installed into /usr/lib, never /usr/lib64.

Faseela's glibc is built with slibdir=/usr/lib and /etc/ld.so.conf.d only lists
/usr/lib; /usr/lib64 is a real directory that holds just the ld-linux symlink.
Anything installed below /usr/lib64 is therefore invisible to the dynamic loader
("libhogweed.so.6: cannot open shared object file" from libgiognutls, and
desktop sessions dying on missing libraries).

Build systems pick lib64 on their own when /usr/lib64 exists as a real directory
(nettle's configure, Meson, CMake's GNUInstallDirs), so each recipe has to ask for
/usr/lib explicitly. Autotools recipes that do not probe for lib64 are fine and
are not checked here; nettle is pinned explicitly because it does probe.
"""
from __future__ import annotations

import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Recipes that install no shared libraries (headers, data files or binaries
# only), so the default libdir has no effect on what the loader needs.
CMAKE_NO_LIBS = {"spirv-headers", "vulkan-headers"}
MESON_NO_LIBS = {"desktop-file-utils", "hicolor-icon-theme", "shared-mime-info", "xorgproto"}

errors: list[str] = []
checked = 0

for path in sorted((ROOT / "recipes").glob("*/*/recipe.toml")):
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    name = data.get("package", {}).get("name", path.parent.name)
    configure = str(data.get("build", {}).get("configure", ""))
    if not configure:
        continue
    checked += 1
    where = f"{path.parent.parent.name}/{name}"

    if "/usr/lib64" in configure:
        errors.append(f"{where}: configure refers to /usr/lib64, which the loader does not search")

    if re.search(r"\bmeson\b", configure) and name not in MESON_NO_LIBS:
        if not re.search(r"--libdir[= ]|-D\s*libdir=", configure):
            errors.append(f"{where}: meson build without --libdir=lib (Meson picks lib64 here)")

    if re.search(r"\bcmake\b", configure) and name not in CMAKE_NO_LIBS:
        if "CMAKE_INSTALL_LIBDIR" not in configure:
            errors.append(f"{where}: cmake build without -DCMAKE_INSTALL_LIBDIR=lib (picks lib64 here)")

nettle = tomllib.loads((ROOT / "recipes/browser/nettle/recipe.toml").read_text(encoding="utf-8"))
if "--libdir=/usr/lib" not in nettle["build"]["configure"]:
    errors.append(
        "browser/nettle: configure must pass --libdir=/usr/lib (its configure installs into "
        "/usr/lib64 when that directory exists)"
    )

if errors:
    print("LIBDIR POLICY VIOLATIONS:", file=sys.stderr)
    for e in errors:
        print(f"  - {e}", file=sys.stderr)
    sys.exit(1)

print(f"LIBDIR POLICY PASSED ({checked} recipes with a configure step)")
