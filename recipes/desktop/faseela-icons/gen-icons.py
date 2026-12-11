#!/usr/bin/env python3
"""Generate the Faseela icon theme's SVG files (macOS Big Sur look).

Faseela's own icons, drawn from scratch in this file — no files are copied
from any other icon theme. The style reference is WhiteSur (the standard
Big Sur look on Linux: rounded-square app icons with soft vertical
gradients, macOS-style folders, freedesktop contexts under scalable/);
only the layout convention is borrowed, so no third-party license applies
to these SVGs. The theme is intentionally small: hand-made icons for what
the user actually sees (the default apps, the folders, the common
mimetypes) and Papirus-Dark as the Inherits fallback for everything else,
including the xsi-*-symbolic aliases Papirus ships.

Usage: python3 gen-icons.py --out <dir>
Writes scalable/apps/*.svg, scalable/places/*.svg and
scalable/mimetypes/*.svg under <dir>. Every icon is a standalone SVG
(viewBox 0 0 48 48, primitives only — no <text>, so rendering never
depends on an installed font).

The icon inventory is the single source of truth: icon_files() lists every
file generate() writes, and scripts/test-desktop-integration.py pins that
list, so adding an icon means adding it here AND to the test.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def _grad(gid: str, c1: str, c2: str) -> str:
    return (
        f'<linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{c1}"/>'
        f'<stop offset="1" stop-color="{c2}"/>'
        f"</linearGradient>"
    )


def _svg(inner: str, defs: str = "") -> str:
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" '
        'viewBox="0 0 48 48">'
        + (f"<defs>{defs}</defs>" if defs else "")
        + inner
        + "</svg>\n"
    )


def _squircle(c1: str, c2: str, inner: str, gid: str = "g") -> str:
    """A Big Sur rounded square (rx ~11 on 44px) with a soft gradient."""
    return _svg(
        f'<rect x="2" y="2" width="44" height="44" rx="11" fill="url(#{gid})"/>'
        '<rect x="2.5" y="2.5" width="43" height="43" rx="10.5" fill="none" '
        'stroke="#ffffff" stroke-opacity="0.16"/>'
        + inner,
        _grad(gid, c1, c2),
    )


# --- shared shapes -----------------------------------------------------------
# A white document page (used by the editor, PDF and mimetype icons).
_PAGE = (
    'M17 11 h9 l6 6 v19 a2 2 0 0 1-2 2 H17 a2 2 0 0 1-2-2 V13 a2 2 0 0 1 2-2 z'
)
_FOLD = "M26 11 l6 6 h-4 a2 2 0 0 1-2-2 z"


def _page(fill: str = "#ffffff") -> str:
    return f'<path d="{_PAGE}" fill="{fill}"/><path d="{_FOLD}" fill="#cfd8e3"/>'


def _folder_inner(back: str = "#93a9cf") -> str:
    """macOS-style folder: back with tab + light front (no badge)."""
    return (
        f'<path d="M9 15 q0-2 2-2 h7 l3 3 h16 q2 0 2 2 v15 q0 2-2 2 H11 '
        f'q-2 0-2-2 z" fill="{back}"/>'
        '<rect x="7" y="19" width="34" height="17" rx="2.5" fill="url(#f)"/>'
    )


_FOLDER_DEFS = _grad("f", "#eef2f8", "#c2d0e8")


def _badge(inner: str, fill: str = "#ffffff") -> str:
    return (
        f'<circle cx="36" cy="34" r="7.5" fill="{fill}" '
        'stroke="#c9d4e0" stroke-width="0.75"/>'
        + inner
    )


# --- app glyphs (each returns a full SVG) ------------------------------------
def _firefox() -> str:
    # Simplified fox-around-globe: blue globe, orange crescent cap, tail.
    return _squircle(
        "#ff8a3d",
        "#ef4d0c",
        '<circle cx="24" cy="25" r="10.5" fill="#1c6fd9"/>'
        '<path d="M17 22 a8 8 0 0 1 10-4" fill="none" stroke="#ffffff" '
        'stroke-opacity="0.8" stroke-width="1.6" stroke-linecap="round"/>'
        '<path d="M24 12 C31 12 37 17 38 24 C38 25 38 26 37.5 27 C35 20 30 16 '
        '24 16 C18 16 14 19 12 24 C11.5 20 12 17 14 15 C17 13 20 12 24 12 z" '
        'fill="#ffb13d"/>'
        '<path d="M14 30 C16 35 20 37.5 24 37.5 C20 36.5 17 33.5 14 30 z" '
        'fill="#ff7139"/>',
    )


def _finder(c1: str, c2: str) -> str:
    # Finder-style face: a folder with two eyes and a smile.
    return _svg(
        '<rect x="2" y="2" width="44" height="44" rx="11" fill="url(#g)"/>'
        '<rect x="2.5" y="2.5" width="43" height="43" rx="10.5" fill="none" '
        'stroke="#ffffff" stroke-opacity="0.16"/>'
        '<g transform="translate(4.5,6) scale(0.81)">'
        '<path d="M9 15 q0-2 2-2 h7 l3 3 h16 q2 0 2 2 v15 q0 2-2 2 H11 '
        'q-2 0-2-2 z" fill="#ffffff"/>'
        '<rect x="7" y="19" width="34" height="17" rx="2.5" fill="#dce6f2"/>'
        "</g>"
        '<ellipse cx="19" cy="27" rx="1.8" ry="2.6" fill="#37474f"/>'
        '<ellipse cx="29" cy="27" rx="1.8" ry="2.6" fill="#37474f"/>'
        '<path d="M19 31 q5 4 10 0" fill="none" stroke="#37474f" '
        'stroke-width="1.8" stroke-linecap="round"/>',
        _grad("g", c1, c2),
    )


def _terminal(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<polyline points="15,19 21,24 15,29" fill="none" stroke="#4ade80" '
        'stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
        '<rect x="23" y="27.5" width="10" height="3" rx="1" fill="#4ade80"/>',
    )


def _editor(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        _page()
        + '<rect x="18" y="22" width="12" height="2" rx="1" fill="#90a4b8"/>'
        + '<rect x="18" y="26" width="12" height="2" rx="1" fill="#90a4b8"/>'
        + '<rect x="18" y="30" width="8" height="2" rx="1" fill="#90a4b8"/>',
    )


def _pdf_app() -> str:
    return _squircle(
        "#ef5350",
        "#b71c1c",
        _page()
        + '<rect x="15" y="21" width="17" height="7" rx="1" fill="#e53935"/>'
        + '<rect x="18" y="31" width="11" height="2" rx="1" fill="#90a4b8"/>',
    )


def _photo(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<rect x="12" y="14" width="24" height="20" rx="3" fill="#ffffff"/>'
        '<circle cx="29" cy="20" r="2.6" fill="#f6b73c"/>'
        '<polyline points="12,34 20,24 26,30 30,25 36,34" fill="#5b8def"/>',
    )


def _archive(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<rect x="13" y="19" width="22" height="15" rx="2" fill="#f5e6c8"/>'
        '<rect x="13" y="19" width="22" height="5" rx="2" fill="#c98f2e"/>'
        '<rect x="23" y="19" width="2" height="15" fill="#b07d2a"/>',
    )


def _monitor(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<rect x="14" y="25" width="4" height="8" rx="1" fill="#ffffff" '
        'fill-opacity="0.9"/>'
        '<rect x="20" y="20" width="4" height="13" rx="1" fill="#ffffff" '
        'fill-opacity="0.65"/>'
        '<rect x="26" y="23" width="4" height="10" rx="1" fill="#ffffff" '
        'fill-opacity="0.8"/>'
        '<polyline points="14,26 20,20 26,22 33,15" fill="none" '
        'stroke="#a5d6a7" stroke-width="2.5" stroke-linecap="round" '
        'stroke-linejoin="round"/>',
    )


def _gear(c1: str, c2: str) -> str:
    teeth = "".join(
        f'<rect x="22.6" y="9" width="2.8" height="8.5" rx="1" fill="#ffffff" '
        f'transform="rotate({a} 24 24)"/>'
        for a in range(0, 360, 45)
    )
    return _squircle(
        c1,
        c2,
        teeth
        + '<circle cx="24" cy="24" r="7" fill="#ffffff"/>'
        + f'<circle cx="24" cy="24" r="3" fill="{c2}"/>',
    )


def _play(c1: str, c2: str) -> str:
    return _squircle(c1, c2, '<polygon points="20,16 34,24 20,32" fill="#ffffff"/>')


def _speaker(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<polygon points="12,21 18,21 24,15 24,33 18,27 12,27" fill="#ffffff"/>'
        '<path d="M27 19 a7 7 0 0 1 0 10" fill="none" stroke="#ffffff" '
        'stroke-width="2.5" stroke-linecap="round"/>'
        '<path d="M30.5 16 a11 11 0 0 1 0 16" fill="none" stroke="#ffffff" '
        'stroke-opacity="0.7" stroke-width="2.5" stroke-linecap="round"/>',
    )


def _camera(c1: str, c2: str) -> str:
    return _squircle(
        c1,
        c2,
        '<rect x="19" y="14" width="10" height="4" rx="1.5" fill="#ffffff"/>'
        '<rect x="11" y="17" width="26" height="17" rx="3" fill="#ffffff"/>'
        '<circle cx="24" cy="25.5" r="5.5" fill="#ef5350"/>'
        '<circle cx="24" cy="25.5" r="2.5" fill="#ffffff"/>',
    )


def _installer() -> str:
    # Calamares: Faseela lapis squircle, gold install arrow.
    return _squircle(
        "#0f196c",
        "#0a1248",
        '<polygon points="24,13 31,21 27,21 27,30 21,30 21,21 17,21" '
        'fill="#ebc156"/>'
        '<rect x="14" y="33" width="20" height="3" rx="1" fill="#ebc156"/>',
    )


def _calculator(c1: str, c2: str) -> str:
    keys = "".join(
        f'<rect x="{x}" y="{y}" width="4" height="4" rx="1" fill="#90a4ae"/>'
        for x in (17, 22.5, 28)
        for y in (21, 27)
    )
    return _squircle(
        c1,
        c2,
        '<rect x="14" y="10" width="20" height="28" rx="3" fill="#eceff1"/>'
        '<rect x="17" y="13" width="14" height="5" rx="1" fill="#37474f"/>'
        + keys
        + '<rect x="17" y="33" width="14" height="2.5" rx="1" fill="#ebc156"/>',
    )

# --- places: macOS-style folders ---------------------------------------------
# One folder shape; named folders add a small badge in the bottom-right.
def _folder(badge: str = "") -> str:
    return _svg(_folder_inner() + badge, _FOLDER_DEFS)


def _folder_open() -> str:
    # A sheet of paper peeks out above the front, suggesting "open".
    return _svg(
        _folder_inner()
        + '<rect x="12" y="13" width="24" height="9" rx="1.5" fill="#ffffff" '
        'fill-opacity="0.9"/>',
        _FOLDER_DEFS,
    )


_DOWN = _badge(
    '<polygon points="36,29 40,33 38,33 38,37 34,37 34,33 32,33" fill="#1565c0"/>'
)
_PAGE_BADGE = _badge(
    '<rect x="32.5" y="29" width="7" height="10" rx="1" fill="#5b7db1"/>'
    '<rect x="34" y="32" width="4" height="1" fill="#ffffff"/>'
    '<rect x="34" y="34.5" width="4" height="1" fill="#ffffff"/>'
)
_NOTE = _badge(
    '<ellipse cx="33.5" cy="36" rx="2.4" ry="1.9" fill="#1d9e75"/>'
    '<rect x="35.4" y="29" width="1.6" height="7" fill="#1d9e75"/>'
    '<rect x="35.4" y="29" width="4.5" height="1.6" fill="#1d9e75"/>'
)
_PHOTO_BADGE = _badge(
    '<circle cx="38.5" cy="31" r="1.6" fill="#f6b73c"/>'
    '<polyline points="30.5,38 34,33.5 36.5,36 38,34.5 41.5,38" fill="#5b8def"/>'
)
_PLAY_BADGE = _badge('<polygon points="34,30 40,34 34,38" fill="#7e57c2"/>')
_MONITOR_BADGE = _badge(
    '<rect x="31" y="30" width="10" height="6.5" rx="1" fill="#5b7db1"/>'
    '<rect x="34.5" y="36.5" width="3" height="1.4" fill="#5b7db1"/>'
)
_HOME_BADGE = _badge(
    '<polygon points="36,29.5 41,34 41,38.5 31,38.5 31,34" fill="#5b7db1"/>'
    '<rect x="34.5" y="34.5" width="3" height="4" fill="#ffffff"/>'
)
_TRASH_BADGE = _badge(
    '<rect x="31.5" y="29.5" width="9" height="1.8" rx="0.9" fill="#78909c"/>'
    '<rect x="32.5" y="31.5" width="7" height="7" rx="1" fill="#78909c"/>'
)
_GLOBE_BADGE = _badge(
    '<circle cx="36" cy="34" r="4.5" fill="none" stroke="#2f6fb2" '
    'stroke-width="1.6"/>'
    '<ellipse cx="36" cy="34" rx="2" ry="4.5" fill="none" stroke="#2f6fb2" '
    'stroke-width="1.2"/>'
)


def _palm() -> str:
    # Faseela's own brand mark (faseela-branding assets/mark/mark-light.svg,
    # approved 2026-11-28): six smooth gold leaves, tapered trunk, solid sun
    # disc — single colour gold #EBC156, for dark backgrounds. The path data
    # is the mark's own (same project, same artwork), scaled from its
    # 120x120 viewBox into this file's 48x48 grid. Fixed fill, no
    # currentColor: the kickoff button asks for "start-here-kde-symbolic",
    # and a symbolic icon with currentColor would be recoloured dark like
    # Papirus's — this one stays gold on the dark panel.
    leaf = "M0 0 C-6 -14 -7 -30 0 -42 C7 -30 6 -14 0 0Z"
    leaves = "".join(
        f'<path transform="rotate({a})" d="{leaf}"/>'
        for a in (-68, -40, -14, 14, 40, 68)
    )
    return _svg(
        '<g fill="#EBC156" transform="translate(24 24) scale(0.42) '
        'translate(-60 -60.5)">'
        '<circle cx="60" cy="15" r="6"/>'
        f"<g transform=\"translate(60 66)\">{leaves}</g>"
        '<path d="M56 66 C57 84 56 98 50 112 L70 112 C64 98 63 84 64 66Z"/>'
        "</g>"
    )


def _places() -> dict[str, str]:
    base = {
        "start-here-kde-symbolic": _palm(),
        "folder": _folder(),
        "folder-open": _folder_open(),
        "folder-documents": _folder(_PAGE_BADGE),
        "folder-download": _folder(_DOWN),
        "folder-downloads": _folder(_DOWN),
        "folder-music": _folder(_NOTE),
        "folder-pictures": _folder(_PHOTO_BADGE),
        "folder-videos": _folder(_PLAY_BADGE),
        "folder-desktop": _folder(_MONITOR_BADGE),
        "folder-home": _folder(_HOME_BADGE),
        "folder-publicshare": _folder(_GLOBE_BADGE),
        "folder-templates": _folder(_PAGE_BADGE),
        "folder-remote": _folder(_GLOBE_BADGE),
        "folder-network": _folder(_GLOBE_BADGE),
        "folder-trash": _folder(_TRASH_BADGE),
        "user-trash": _folder(_TRASH_BADGE),
        "user-trash-full": _folder(_TRASH_BADGE),
        "user-home": _folder(_HOME_BADGE),
        "user-desktop": _folder(_MONITOR_BADGE),
        "user-documents": _folder(_PAGE_BADGE),
        "user-download": _folder(_DOWN),
        "user-music": _folder(_NOTE),
        "user-pictures": _folder(_PHOTO_BADGE),
        "user-videos": _folder(_PLAY_BADGE),
    }
    return base


# --- mimetypes: document pages with an accent glyph ---------------------------
def _mime_page(accent: str) -> str:
    return _svg(
        '<path d="M15 9 h13 l8 8 v19 a2 2 0 0 1-2 2 H15 a2 2 0 0 1-2-2 V11 '
        'a2 2 0 0 1 2-2 z" fill="#f4f6f9" stroke="#c9d4e0" stroke-width="1"/>'
        '<path d="M28 9 l8 8 h-6 a2 2 0 0 1-2-2 z" fill="#cfd8e3"/>'
        + accent,
        "",
    )


def _mimes() -> dict[str, str]:
    lines = (
        '<rect x="17" y="21" width="12" height="2" rx="1" fill="#90a4b8"/>'
        '<rect x="17" y="25" width="12" height="2" rx="1" fill="#90a4b8"/>'
        '<rect x="17" y="29" width="8" height="2" rx="1" fill="#90a4b8"/>'
    )
    html = (
        '<polyline points="20,20 16,24 20,28" fill="none" stroke="#e8590c" '
        'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
        '<polyline points="28,20 32,24 28,28" fill="none" stroke="#e8590c" '
        'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
        '<line x1="25.5" y1="18" x2="22.5" y2="30" stroke="#495057" '
        'stroke-width="2.5" stroke-linecap="round"/>'
    )
    pdf_band = (
        '<rect x="13" y="20" width="22" height="8" rx="1" fill="#e53935"/>'
        '<rect x="16" y="31" width="11" height="2" rx="1" fill="#90a4b8"/>'
    )
    photo = (
        '<rect x="17" y="20" width="14" height="11" rx="1.5" fill="#dbe7f5"/>'
        '<circle cx="27" cy="23.5" r="1.8" fill="#f6b73c"/>'
        '<polyline points="17,31 22,25 26,29 28.5,26.5 31,31" fill="#5b8def"/>'
    )
    vector = (
        '<line x1="20" y1="22" x2="28" y2="22" stroke="#7e57c2" '
        'stroke-width="1.6"/>'
        '<line x1="20" y1="22" x2="24" y2="29" stroke="#7e57c2" '
        'stroke-width="1.6"/>'
        '<line x1="28" y1="22" x2="24" y2="29" stroke="#7e57c2" '
        'stroke-width="1.6"/>'
        '<circle cx="20" cy="22" r="2.2" fill="#7e57c2"/>'
        '<circle cx="28" cy="22" r="2.2" fill="#7e57c2"/>'
        '<circle cx="24" cy="29" r="2.2" fill="#7e57c2"/>'
    )
    note = (
        '<ellipse cx="21" cy="29" rx="2.6" ry="2.1" fill="#1d9e75"/>'
        '<rect x="23.1" y="18" width="1.8" height="11" fill="#1d9e75"/>'
        '<rect x="23.1" y="18" width="6" height="1.8" fill="#1d9e75"/>'
        '<ellipse cx="30.5" cy="27.5" rx="2.4" ry="1.9" fill="#1d9e75"/>'
        '<rect x="32.4" y="17" width="1.6" height="10.5" fill="#1d9e75"/>'
    )
    video = (
        '<rect x="16" y="20" width="16" height="12" rx="2" fill="#37474f"/>'
        '<polygon points="22,23 28,26 22,29" fill="#ffffff"/>'
    )
    box = (
        '<rect x="16" y="21" width="16" height="11" rx="1.5" fill="#f5e6c8" '
        'stroke="#c98f2e" stroke-width="1"/>'
        '<rect x="16" y="21" width="16" height="4" fill="#c98f2e"/>'
        '<rect x="23" y="21" width="1.6" height="11" fill="#b07d2a"/>'
    )
    term = (
        '<polyline points="18,21 23,25 18,29" fill="none" stroke="#2e7d32" '
        'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
        '<rect x="25" y="27.5" width="7" height="2.4" rx="1" fill="#2e7d32"/>'
    )
    letter_a = (
        '<polyline points="18,32 24,17 30,32" fill="none" stroke="#5b4a8a" '
        'stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>'
        '<line x1="20.5" y1="27" x2="27.5" y2="27" stroke="#5b4a8a" '
        'stroke-width="2"/>'
    )
    link = (
        '<circle cx="20" cy="25" r="3.2" fill="none" stroke="#607d8b" '
        'stroke-width="2"/>'
        '<circle cx="28" cy="25" r="3.2" fill="none" stroke="#607d8b" '
        'stroke-width="2"/>'
        '<line x1="23" y1="25" x2="25" y2="25" stroke="#607d8b" '
        'stroke-width="2"/>'
    )
    return {
        "text-x-generic": _mime_page(lines),
        "text-html": _mime_page(html),
        "application-pdf": _mime_page(pdf_band),
        "image-x-generic": _mime_page(photo),
        "image-png": _mime_page(photo),
        "image-jpeg": _mime_page(photo),
        "image-svg+xml": _mime_page(vector),
        "audio-x-generic": _mime_page(note),
        "video-x-generic": _mime_page(video),
        "application-x-archive": _mime_page(box),
        "application-x-executable": _mime_page(term),
        "package-x-generic": _mime_page(box),
        "font-x-generic": _mime_page(letter_a),
        "application-x-sharedlib": _mime_page(link),
        "inode-directory": _folder(),
    }


# --- inventory ----------------------------------------------------------------
def _apps() -> dict[str, str]:
    finder_blue = ("#42a5f5", "#1565c0")
    return {
        "firefox": _firefox(),
        "caja": _finder("#58a05c", "#2e7d32"),
        "nemo": _finder("#78909c", "#455a64"),
        "thunar": _finder(*finder_blue),
        "pcmanfm": _finder("#26a69a", "#00695c"),
        "system-file-manager": _finder(*finder_blue),
        "mate-terminal": _terminal("#546e7a", "#263238"),
        "xfce4-terminal": _terminal("#1e88e5", "#0d47a1"),
        "foot": _terminal("#616161", "#212121"),
        "utilities-terminal": _terminal("#546e7a", "#263238"),
        "pluma": _editor("#5c9ded", "#2f6fb2"),
        "mousepad": _editor("#f2c14e", "#d18f12"),
        "org.xfce.mousepad": _editor("#f2c14e", "#d18f12"),
        "accessories-text-editor": _editor("#5c9ded", "#2f6fb2"),
        "atril": _pdf_app(),
        "eom": _photo("#7e57c2", "#4527a0"),
        "ristretto": _photo("#26a69a", "#00695c"),
        "org.xfce.ristretto": _photo("#26a69a", "#00695c"),
        "eog": _photo("#7e57c2", "#4527a0"),
        "engrampa": _archive("#ffb74d", "#ef6c00"),
        "xarchiver": _archive("#ffb74d", "#ef6c00"),
        "mate-system-monitor": _monitor("#66bb6a", "#2e7d32"),
        "xfce4-taskmanager": _monitor("#66bb6a", "#2e7d32"),
        "utilities-system-monitor": _monitor("#66bb6a", "#2e7d32"),
        "preferences-desktop": _gear("#8d9bb5", "#5d6b84"),
        "preferences-system": _gear("#8d9bb5", "#5d6b84"),
        "cinnamon-settings": _gear("#7c8aa5", "#4a5870"),
        "mate-control-center": _gear("#8d9bb5", "#5d6b84"),
        "mpv": _play("#9575cd", "#4527a0"),
        "pavucontrol": _speaker("#78909c", "#37474f"),
        "xfce4-screenshooter": _camera("#ef5350", "#b71c1c"),
        "applets-screenshooter": _camera("#ef5350", "#b71c1c"),
        "calamares": _installer(),
        "accessories-calculator": _calculator("#546e7a", "#263238"),
        "gnome-calculator": _calculator("#546e7a", "#263238"),
    }


def icon_files() -> list[str]:
    """Every file generate() writes, relative to the theme root."""
    files = [f"scalable/apps/{name}.svg" for name in _apps()]
    files += [f"scalable/places/{name}.svg" for name in _places()]
    files += [f"scalable/mimetypes/{name}.svg" for name in _mimes()]
    return sorted(files)


def generate(out: Path) -> list[Path]:
    """Write every icon under out/; return the written paths."""
    written: list[Path] = []
    for context, icons in (
        ("apps", _apps()),
        ("places", _places()),
        ("mimetypes", _mimes()),
    ):
        target = out / "scalable" / context
        target.mkdir(parents=True, exist_ok=True)
        for name, svg in sorted(icons.items()):
            path = target / f"{name}.svg"
            path.write_text(svg, encoding="utf-8")
            written.append(path)
    return sorted(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="theme root to write")
    args = parser.parse_args(argv)
    written = generate(Path(args.out))
    print(f"faseela-icons: wrote {len(written)} icons to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
