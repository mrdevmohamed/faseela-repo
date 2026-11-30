#!/usr/bin/env python3
"""Guard: only `protobuf` may own /usr/bin/protoc and /usr/include/google.

protobuf-compiler (pinned modern protoc for Rust builds) and protobuf (3.21 for
Compiz) used to install the same files; installing both into one image failed
with "file conflicts" (iso-unity, --from auto pulls netavark's build deps).
"""
from __future__ import annotations

import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
load = lambda p: tomllib.loads((ROOT / p).read_text(encoding="utf-8"))
errors = []

compiler = load("recipes/dev/protobuf-compiler/recipe.toml")["build"]["install"]
writes = "\n".join(l for l in compiler.replace('"', "").splitlines() if not l.startswith("test "))
for bad in ('%{pkgdir}/usr/bin', '%{pkgdir}/usr/include'):
    if bad in writes:
        errors.append(f"protobuf-compiler must not install below {bad[10:]} (owned by protobuf)")
if "/usr/lib/protoc-36/bin/protoc" not in compiler:
    errors.append("protobuf-compiler must install /usr/lib/protoc-36/bin/protoc")

netavark = load("recipes/system/netavark/recipe.toml")["build"]["compile"]
if "PROTOC=/usr/lib/protoc-36/bin/protoc" not in netavark:
    errors.append("netavark must set PROTOC to the private protoc")
if "PROTOC_INCLUDE" in netavark:
    errors.append("netavark must not set PROTOC_INCLUDE (protoc then loses the cwd proto path)")

protobuf = load("recipes/unity/protobuf/recipe.toml")["build"]["install"]
if "usr/bin/protoc" not in protobuf:
    errors.append("protobuf is expected to keep /usr/bin/protoc")

if errors:
    print("PROTOC OWNERSHIP VIOLATIONS:", *errors, sep="\n  - ", file=sys.stderr)
    sys.exit(1)
print("PROTOC OWNERSHIP PASSED")
