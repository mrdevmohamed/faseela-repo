#!/usr/bin/env python3
"""Generate the Faseela xfwm4 title-button XPMs (macOS traffic lights).

Xfce's window manager draws its title buttons from 16x16 XPM files named
<function>-<state>.xpm (close, hide, maximize, menu, shade, stick, plus
<function>-toggled-<state>.xpm for the maximized/shaded/stuck states).
Each file is three colours: transparent background, a filled circle in
the button's traffic-light colour, and — only on prelight/pressed, as on
macOS — a dark glyph on top of the circle. At rest (active) and on
unfocused windows (inactive) the button is a plain coloured / gray
circle with no glyph. Close is red #FF5F57, hide (minimize) is yellow
#FEBC2E, maximize is green #28C840; menu/shade/stick use a neutral gray
circle. The circle colours come from the command line, so the same
script produces both variants (only the neutral/inactive grays differ).

Usage: gen-buttons.py --out <dir> --close #FF5F57 --hide #FEBC2E \
         --maximize #28C840 --neutral #8E8E93 --glyph #1D1D1F \
         --inactive #636366
"""
import argparse
from pathlib import Path

SIZE = 16


def blank():
    return [[" "] * SIZE for _ in range(SIZE)]


def hline(g, x0, x1, y, t=1):
    for yy in range(y, min(y + t, SIZE)):
        for x in range(max(x0, 0), min(x1 + 1, SIZE)):
            g[yy][x] = "X"


def vline(g, x, y0, y1, t=1):
    for xx in range(x, min(x + t, SIZE)):
        for y in range(max(y0, 0), min(y1 + 1, SIZE)):
            g[y][xx] = "X"


def diag(g, x0, y0, x1, y1, t=1):
    # 45-degree diagonal; thickness t draws t parallel lines offset in +x.
    steps = abs(x1 - x0)
    sx = 1 if x1 > x0 else -1
    sy = 1 if y1 > y0 else -1
    for i in range(steps + 1):
        for k in range(t):
            x, y = x0 + sx * i + k, y0 + sy * i
            if 0 <= x < SIZE and 0 <= y < SIZE:
                g[y][x] = "X"


def rect_outline(g, x0, y0, x1, y1, t=1):
    hline(g, x0, x1, y0, t)
    hline(g, x0, x1, y1 - t + 1, t)
    vline(g, x0, y0, y1, t)
    vline(g, x1 - t + 1, y0, y1, t)


def fill_rect(g, x0, y0, x1, y1):
    for y in range(y0, y1 + 1):
        hline(g, x0, x1, y, 1)


def triangle_up(g, cx, y_top, y_bot, half):
    for y in range(y_top, y_bot + 1):
        w = (y - y_top) * half // max(y_bot - y_top, 1)
        for x in range(cx - w, cx + w + 1):
            if 0 <= x < SIZE:
                g[y][x] = "X"


def triangle_down(g, cx, y_top, y_bot, half):
    for y in range(y_top, y_bot + 1):
        w = (y_bot - y) * half // max(y_bot - y_top, 1)
        for x in range(cx - w, cx + w + 1):
            if 0 <= x < SIZE:
                g[y][x] = "X"


def fill_circle(g, cx=8, cy=8, r=6):
    # Filled disc, radius r, drawn with "O" (the circle colour). The
    # glyphs below are drawn with "X" on top of it.
    for y in range(cy - r, cy + r + 1):
        for x in range(cx - r, cx + r + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                if 0 <= x < SIZE and 0 <= y < SIZE:
                    g[y][x] = "O"


def glyph_close(g):
    diag(g, 5, 5, 10, 10, 1)
    diag(g, 10, 5, 5, 10, 1)


def glyph_hide(g):
    hline(g, 4, 11, 8, 2)


def glyph_maximize(g):
    rect_outline(g, 4, 4, 11, 11, 1)


def glyph_maximize_toggled(g):
    # Restore: a square behind (top right) and one in front (bottom left).
    rect_outline(g, 7, 3, 12, 8, 1)
    rect_outline(g, 3, 7, 8, 12, 1)


def glyph_menu(g):
    hline(g, 4, 11, 4, 1)
    hline(g, 4, 11, 7, 1)
    hline(g, 4, 11, 10, 1)


def glyph_shade(g):
    triangle_up(g, 7, 4, 10, 4)


def glyph_shade_toggled(g):
    triangle_down(g, 7, 5, 10, 4)


def glyph_stick(g):
    fill_rect(g, 6, 3, 9, 6)
    vline(g, 7, 7, 12, 2)


def glyph_stick_toggled(g):
    glyph_stick(g)
    hline(g, 3, 12, 13, 1)


GLYPHS = {
    "close": glyph_close,
    "hide": glyph_hide,
    "maximize": glyph_maximize,
    "maximize-toggled": glyph_maximize_toggled,
    "menu": glyph_menu,
    "shade": glyph_shade,
    "shade-toggled": glyph_shade_toggled,
    "stick": glyph_stick,
    "stick-toggled": glyph_stick_toggled,
}

# Which circle colour each button uses. Close/hide/maximize are the
# traffic lights; menu/shade/stick share the neutral gray.
CIRCLE_FUNCTIONS = {
    "close": "close",
    "hide": "hide",
    "maximize": "maximize",
    "maximize-toggled": "maximize",
    "menu": "neutral",
    "shade": "neutral",
    "shade-toggled": "neutral",
    "stick": "neutral",
    "stick-toggled": "neutral",
}

STATES = ("active", "inactive", "prelight", "pressed")


def darken(hex_color, factor=0.8):
    """Scale an #RRGGBB colour towards black (pressed-state circles)."""
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    return "#%02X%02X%02X" % (
        round(r * factor),
        round(g * factor),
        round(b * factor),
    )


def write_xpm(path, grid, circle_color, glyph_color):
    lines = [
        "/* XPM */",
        f"static char * {path.stem}[] = {{",
        '"16 16 3 1",',
        '"  c None",',
        f'"O c {circle_color}",',
        f'"X c {glyph_color}",',
    ]
    for row in grid:
        lines.append('"' + "".join(row) + '",')
    lines[-1] = lines[-1].rstrip(",")
    lines.append("};")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--close", required=True, help="close (red) circle colour")
    ap.add_argument("--hide", required=True, help="hide/minimize (yellow) circle colour")
    ap.add_argument("--maximize", required=True, help="maximize (green) circle colour")
    ap.add_argument("--neutral", required=True, help="menu/shade/stick circle colour")
    ap.add_argument("--glyph", required=True, help="glyph colour (prelight/pressed states)")
    ap.add_argument("--inactive", required=True, help="circle colour (inactive state)")
    args = ap.parse_args()
    circles = {
        "close": args.close,
        "hide": args.hide,
        "maximize": args.maximize,
        "neutral": args.neutral,
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, draw in GLYPHS.items():
        for state in STATES:
            grid = blank()
            if state == "inactive":
                fill_circle(grid)
                circle = args.inactive
            elif state == "pressed":
                fill_circle(grid)
                draw(grid)
                circle = darken(circles[CIRCLE_FUNCTIONS[name]])
            elif state == "prelight":
                fill_circle(grid)
                draw(grid)
                circle = circles[CIRCLE_FUNCTIONS[name]]
            else:  # active: plain circle, no glyph (macOS at rest)
                fill_circle(grid)
                circle = circles[CIRCLE_FUNCTIONS[name]]
            write_xpm(out / f"{name}-{state}.xpm", grid, circle, args.glyph)
    print(f"wrote {len(GLYPHS) * len(STATES)} XPM files to {out}")


if __name__ == "__main__":
    main()
