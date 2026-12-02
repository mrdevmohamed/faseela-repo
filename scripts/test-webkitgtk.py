#!/usr/bin/env python3
"""Regression checks for the optional WebKitGTK 4.1 / Telegram Web Apps stack."""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

__import__('sys').path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import recipe_source as rs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / "recipes"


def recipe(category: str, name: str) -> dict:
    path = RECIPES / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def require_deps(category: str, name: str, kind: str, required: set[str]) -> None:
    actual = set(recipe(category, name).get("depends", {}).get(kind, []))
    missing = required - actual
    assert not missing, f"{name} is missing {kind} dependencies: {sorted(missing)}"


telegram = recipe("messaging", "telegram-desktop")
assert telegram["package"]["rel"] >= 2, "Bump telegram-desktop rel when adding WebKitGTK"
require_deps("messaging", "telegram-desktop", "run", {"webkit2gtk-4.1"})

webkit = recipe("browser", "webkit2gtk-4.1")
assert webkit["package"]["version"] == "2.54.2"
assert webkit["package"]["rel"] >= 7, "Bump WebKitGTK rel when changing the WebKit build feature set"
assert rs.url(webkit["package"]).endswith("webkitgtk-%{version}.tar.xz")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(webkit["package"]))
require_deps("browser", "webkit2gtk-4.1", "build", {
    "cmake", "ninja", "ruby", "which", "gstreamer", "gst-plugins-base", "gst-plugins-good", "gst-plugins-bad", "gtk3", "glib", "cairo", "icu",
    "harfbuzz", "harfbuzz-icu", "fontconfig", "freetype", "mesa", "libdrm", "libgudev",
    "libsoup3", "libwebp", "lcms2", "openjpeg", "sqlite", "libxml2",
    "libxslt", "zlib", "brotli", "libpng", "libjpeg-turbo", "gdk-pixbuf",
    "libepoxy", "at-spi2-core", "libxkbcommon", "wayland", "wayland-protocols",
    "libX11", "libXext", "libXrender", "libxcb", "glib-networking", "libgcrypt", "libtasn1", "libseccomp", "bubblewrap", "xdg-dbus-proxy",
})

# GStreamer is an optional multimedia stack; all four modules must stay version-aligned.
gstreamer_packages = {
    "gstreamer": "gstreamer",
    "gst-plugins-base": "gst-plugins-base",
    "gst-plugins-good": "gst-plugins-good",
    "gst-plugins-bad": "gst-plugins-bad",
}
for package_name, source_name in gstreamer_packages.items():
    package = recipe("media", package_name)["package"]
    assert package["version"] == "1.28.9", f"{package_name} must match the GStreamer release"
    assert package["rel"] >= 1
    assert rs.url(package).endswith(f"{source_name}-%{{version}}.tar.xz")
    assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(package)), (
        f"{package_name} source checksum must be pinned"
    )

require_deps("media", "gst-plugins-base", "build", {
    "gstreamer", "glib", "alsa-lib", "libdrm", "libepoxy", "libogg",
    "libpng", "libvorbis", "opus", "pango", "mesa", "wayland",
})
require_deps("media", "gst-plugins-good", "build", {
    "gstreamer", "gst-plugins-base", "libpulse", "libvpx",
})
require_deps("media", "gst-plugins-bad", "build", {
    "gstreamer", "gst-plugins-base",
})
base_configure = recipe("media", "gst-plugins-base")["build"]["configure"]
for required in (
    "-Dgl=enabled", "-Dapp=enabled", "-Dplayback=enabled",
    "-Dvideoconvertscale=enabled", "-Daudioconvert=enabled",
    "-Daudioresample=enabled", "-Dgl_winsys=x11,wayland,gbm",
):
    assert required in base_configure, f"gst-plugins-base is missing: {required}"
good_configure = recipe("media", "gst-plugins-good")["build"]["configure"]
for required in ("-Disomp4=enabled", "-Dmatroska=enabled", "-Dvpx=enabled", "-Dpulse=enabled"):
    assert required in good_configure, f"gst-plugins-good is missing: {required}"
bad_configure = recipe("media", "gst-plugins-bad")["build"]["configure"]
assert "-Dmpegtsdemux=enabled" in bad_configure, (
    "gst-plugins-bad must provide WebKitGTK's MPEG-TS library"
)

nghttp2_recipe = recipe("browser", "nghttp2")
nghttp2 = nghttp2_recipe["package"]
assert nghttp2["version"] == "1.71.0"
assert rs.url(nghttp2).endswith("nghttp2-%{version}.tar.xz")
assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(nghttp2))
assert "--enable-lib-only" in nghttp2_recipe["build"]["configure"], (
    "Build only the nghttp2 library needed by libsoup3"
)
require_deps("browser", "libsoup3", "build", {"nghttp2"})
require_deps("browser", "libsoup3", "run", {"nghttp2"})
require_deps("browser", "gnutls", "build", {"pkgconf", "nettle", "libtasn1", "libidn2", "p11-kit"})
gnutls_configure = recipe("browser", "gnutls")["build"]["configure"]
assert "/usr/lib64" not in gnutls_configure, (
    "GnuTLS must not depend on /usr/lib64: Faseela's loader only searches /usr/lib"
)
nettle_configure = recipe("browser", "nettle")["build"]["configure"]
assert "--libdir=/usr/lib" in nettle_configure, (
    "Nettle must install libnettle/libhogweed into /usr/lib (its configure picks "
    "/usr/lib64 otherwise, which Faseela's dynamic loader does not search)"
)
networking = recipe("browser", "glib-networking")
assert networking["package"]["rel"] >= 4, "Bump glib-networking rel when changing its runtime module-cache hook"
require_deps("browser", "glib-networking", "build", {"gsettings-desktop-schemas"})
networking_configure = networking["build"]["configure"]
assert "/usr/lib64" not in networking_configure, (
    "glib-networking must not depend on /usr/lib64: Faseela's loader only searches /usr/lib"
)
for required in ("-D gnutls=enabled", "-D openssl=disabled", "-D libproxy=disabled"):
    assert required in networking_configure, (
        f"glib-networking is missing Meson option: {required}"
    )
assert "-D tests=" not in networking_configure, (
    "glib-networking 2.80.1 has no Meson 'tests' option"
)
assert networking["build"]["install"] == (
    "DESTDIR=%{pkgdir} meson install -C build"
), "Do not generate a host-specific GIO cache inside the package archive"
networking_hook = networking.get("hooks", {}).get("post_install", "")
assert networking_hook == "gio-querymodules /usr/lib/gio/modules", (
    "Refresh the installed GIO module cache after the target payload is installed"
)
assert "|| true" not in networking_hook, (
    "Do not hide failures to execute the GIO module-cache hook"
)

libsoup = recipe("browser", "libsoup3")
assert libsoup["package"]["rel"] >= 4, "Bump libsoup3 rel when changing its TLS packaging check"
libsoup_configure = libsoup["build"]["configure"]
assert "GIO_MODULE_DIR=" not in libsoup_configure, (
    "Do not couple libsoup's package build to a staged GIO module directory"
)
assert "-D tls_check=false" in libsoup_configure, (
    "Disable only the upstream packaging-time TLS probe; glib-networking remains a runtime dependency"
)
require_deps("browser", "libsoup3", "run", {"glib-networking"})
require_deps("browser", "webkit2gtk-4.1", "run", {
    "gstreamer", "gst-plugins-base", "gst-plugins-good", "gst-plugins-bad", "gtk3", "glib", "cairo", "icu", "harfbuzz", "harfbuzz-icu", "fontconfig", "freetype",
    "mesa", "libdrm", "libgudev", "libsoup3", "glib-networking", "gnutls",
    "libtasn1", "nettle", "libwebp", "lcms2", "openjpeg", "sqlite",
    "libxml2", "libxslt", "zlib", "brotli", "libpng", "libjpeg-turbo",
    "gdk-pixbuf", "libepoxy", "at-spi2-core", "libxkbcommon", "wayland",
    "libX11", "libXext", "libXrender", "libxcb", "bubblewrap", "xdg-dbus-proxy", "libgcrypt", "libseccomp",
    "gcc", "glibc",
})


proxy = recipe("browser", "xdg-dbus-proxy")
require_deps("browser", "xdg-dbus-proxy", "build", {"meson", "ninja", "pkgconf", "glib"})
require_deps("browser", "xdg-dbus-proxy", "run", {"glib"})
assert "-D man=disabled" in proxy["build"]["configure"]
assert "-D tests=false" in proxy["build"]["configure"]

# WebKit requires HarfBuzz's separately packaged ICU integration. Keep it
# opt-in so the regular GUI HarfBuzz package does not pull ICU into base flavors.
harfbuzz = recipe("gui", "harfbuzz")
harfbuzz_icu_recipe = recipe("browser", "harfbuzz-icu")
assert harfbuzz_icu_recipe["package"]["version"] == harfbuzz["package"]["version"]
assert harfbuzz_icu_recipe["package"]["rel"] >= 2, "Bump HarfBuzz ICU rel when correcting source staging"
assert rs.primary(harfbuzz_icu_recipe["package"]).get("strip_components") == 1, (
    "HarfBuzz ICU must build from the upstream harfbuzz-version source directory"
)
assert rs.sha256(harfbuzz_icu_recipe["package"]) == rs.sha256(harfbuzz["package"])
require_deps("browser", "harfbuzz-icu", "build", {"icu"})
require_deps("browser", "harfbuzz-icu", "run", {"harfbuzz", "icu"})
hb_icu_configure = harfbuzz_icu_recipe["build"]["configure"]
assert "-D icu=enabled" in hb_icu_configure
assert "-D icu_builtin=false" in hb_icu_configure
assert "-D icu=disabled" in harfbuzz["build"]["configure"], (
    "Keep the regular HarfBuzz package independent of ICU"
)
assert "libharfbuzz-icu.so" in harfbuzz_icu_recipe["build"]["install"]
assert "harfbuzz-icu.pc" in harfbuzz_icu_recipe["build"]["install"]

configure = webkit["build"]["configure"]
assert "USE_OPENSSL" not in configure, "WebKitGTK 2.54.2 uses its required libgcrypt backend"
for required in (
    "-DPORT=GTK",
    "-DUSE_GTK4=OFF",
    "-DENABLE_BUBBLEWRAP_SANDBOX=ON",
    "-DENABLE_JOURNALD_LOG=OFF",
    "-DUSE_GSTREAMER=ON",
    "-DUSE_GSTREAMER_GL=ON",
    "-DUSE_GSTREAMER_MPEGTS=OFF",
    "-DUSE_GSTREAMER_WEBRTC=OFF",
    "-DENABLE_VIDEO=ON",
    "-DENABLE_WEB_RTC=OFF",
    "-DENABLE_WEB_AUDIO=ON",
    "-DENABLE_MEDIA_RECORDER=OFF",
):
    assert required in configure, f"WebKitGTK is missing build option: {required}"
assert "ninja -C build -j2" == webkit["build"]["compile"], (
    "Keep WebKitGTK builds capped at two jobs for hosted-runner memory limits"
)
assert webkit.get("slim", {}).get("strip") is False, (
    "Do not strip the large WebKitGTK shared libraries"
)

for category, package_name, min_version in (
    ("dev", "ruby", (4, 0, 9)),
    ("extra", "cmake", (4, 4, 5)),
    ("gui", "cairo", (1, 18, 6)),
    ("extra", "which", (2, 25)),
    ("system", "libseccomp", (2, 6, 1)),
    ("browser", "xdg-dbus-proxy", (0, 1, 9)),
):
    package = recipe(category, package_name)["package"]
    version = tuple(int(part) for part in package["version"].split(".")[:3])
    assert version >= min_version, f"{package_name} is too old for WebKitGTK"
    assert re.fullmatch(r"[0-9a-f]{64}", rs.sha256(package)), (
        f"{package_name} source checksum must be pinned"
    )

# No user-facing ISO or bootstrap profile should silently absorb this large stack.
import sys
sys.path.insert(0, str(ROOT / "scripts"))
import flavor

recipes = flavor.load_recipes(RECIPES)
flavors = flavor.load_flavors(ROOT / "flavors.toml")
for flavor_name in ("bootstrap", "seed", "rootfs-min", "iso-nogui", "iso-sway", "iso-xfce"):
    resolved = set(flavor.resolve(flavors, recipes, flavor_name))
    assert "webkit2gtk-4.1" not in resolved, (
        f"WebKitGTK unexpectedly entered the {flavor_name} flavor"
    )
    assert "telegram-desktop" not in resolved, (
        f"Telegram unexpectedly entered the {flavor_name} flavor"
    )
    assert "harfbuzz-icu" not in resolved, (
        f"HarfBuzz ICU unexpectedly entered the {flavor_name} flavor"
    )
    for package_name in ("gstreamer", "gst-plugins-base", "gst-plugins-good", "gst-plugins-bad"):
        assert package_name not in resolved, (
            f"{package_name} unexpectedly entered the {flavor_name} flavor"
        )
    # xdg-dbus-proxy is also flatpak's system D-Bus proxy (meson
    # -Dsystem_dbus_proxy=xdg-dbus-proxy), so a flavor that deliberately
    # ships flatpak legitimately contains it. The proxy is inert unless
    # invoked and does not conflict with the portal stack; the guard's
    # intent -- keeping the large WebKitGTK stack out -- is preserved by
    # the webkit2gtk-4.1 / telegram-desktop / harfbuzz-icu / gstreamer
    # assertions above, which stay unconditional.
    if "flatpak" not in resolved:
        assert "xdg-dbus-proxy" not in resolved, (
            f"xdg-dbus-proxy unexpectedly entered the {flavor_name} flavor"
        )

print("WEBKITGTK / TELEGRAM WEB APPS VALIDATION PASSED")
