#!/usr/bin/env python3
"""Minimal ImageMagick `convert` stand-in for the AwesomeWM build.

AwesomeWM's CMake requires a `convert` program (a_find_program ...
TRUE) only to derive theme icons: the _normal variant of each _focus
icon (gamma 0.6 + alpha multiplied by 0.4) and the _inactive variant
of each _active icon (grayscale). Faseela has no ImageMagick recipe
and packaging all of it for six derived PNGs is not worth it, so this
shim implements exactly those two operations with Pillow and refuses
anything else loudly instead of silently producing a wrong icon.

Usage (the only shapes AwesomeWM's a_icon_convert macro emits):
  convert INPUT -strip -colorspace rgb -gamma 0.6 \
          -channel A -evaluate Multiply 0.4 OUTPUT
  convert INPUT -strip -colorspace Gray OUTPUT
"""
import sys

from PIL import Image


def main(argv):
    if len(argv) < 3:
        print("convert-shim: expected INPUT [ops] OUTPUT", file=sys.stderr)
        return 2
    src, dst, ops = argv[1], argv[-1], argv[2:-1]
    img = Image.open(src).convert("RGBA")
    i = 0
    while i < len(ops):
        op = ops[i]
        if op == "-strip":
            i += 1
        elif op == "-colorspace" and i + 1 < len(ops):
            space = ops[i + 1].lower()
            if space == "gray":
                gray = img.convert("L")
                img = Image.merge("RGBA", (gray, gray, gray,
                                           img.getchannel("A")))
            elif space != "rgb":
                print(f"convert-shim: unsupported colorspace {space}",
                      file=sys.stderr)
                return 2
            i += 2
        elif op == "-gamma" and i + 1 < len(ops):
            gamma = float(ops[i + 1])
            lut = [min(255, round((v / 255.0) ** (1.0 / gamma) * 255))
                   for v in range(256)]
            r, g, b, a = img.split()
            img = Image.merge("RGBA", (r.point(lut), g.point(lut),
                                       b.point(lut), a))
            i += 2
        elif op == "-channel" and i + 1 < len(ops):
            if ops[i + 1] != "A":
                print(f"convert-shim: unsupported channel {ops[i + 1]}",
                      file=sys.stderr)
                return 2
            i += 2  # the following -evaluate applies to alpha
        elif op == "-evaluate" and i + 2 < len(ops):
            if ops[i + 1].lower() != "multiply":
                print(f"convert-shim: unsupported evaluate {ops[i + 1]}",
                      file=sys.stderr)
                return 2
            factor = float(ops[i + 2])
            r, g, b, a = img.split()
            a = a.point(lambda v: round(v * factor))
            img = Image.merge("RGBA", (r, g, b, a))
            i += 3
        else:
            print(f"convert-shim: unsupported operation {op}",
                  file=sys.stderr)
            return 2
    img.save(dst, format="PNG")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
