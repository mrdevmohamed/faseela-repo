#!/usr/bin/env python3
"""Validate the Calamares unpackfs do_count fix (F6).

The first full install test failed at job 10/25 because unpackfs
do_count runs a bare `find / -type f` and the uncaught CalledProcessError
on its exit 1 aborted the whole install. On the live root find exits 1:
a debugfs loop under /sys/kernel/debug/pinctrl, the gvfs FUSE mount
(untraversable even as root), and transient /proc races. The count is
only a progress estimate, so the patch prunes the virtual filesystems —
the same list the rsync copy excludes — and tolerates whatever find
error remains, keeping the partial count.

This test proves both halves against the REAL patched file: it downloads
the pinned upstream tarball, verifies its sha256, applies the recipe's
patch to the pristine unpackfs/main.py, imports the result with a stubbed
libcalamares (whose host_env_process_output mimics the C++ binding: it
feeds stdout lines to the callback and raises CalledProcessError on a
non-zero exit), and exercises do_count.
"""

import hashlib
import importlib.util
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import types
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def recipe(category: str, name: str) -> dict:
    path = ROOT / "recipes" / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


# --- Recipe pins: the patch is declared, applied from the source root -----
calamares = recipe("desktop", "calamares")
assert calamares["package"]["version"] == "3.3.14"
assert calamares["package"]["rel"] >= 3, "Bump calamares rel when changing its shipped files"
patch_rel = "patches/unpackfs-do-count-tolerate-find-errors.patch"
assert patch_rel in calamares["assets"]["include"], "calamares is missing the unpackfs patch asset"
patch_path = ROOT / "recipes" / "desktop" / "calamares" / patch_rel
assert patch_path.is_file()
prepare = calamares["build"]["prepare"]
assert patch_rel in prepare, "calamares prepare must apply the unpackfs patch"
assert '(cd "$SOURCE_ROOT" && patch -p1' in prepare, (
    "nawa runs build steps in the source root's parent — patch from inside $SOURCE_ROOT (PR #315)"
)
assert 'rglob("src/modules/unpackfs/main.py")' in prepare, (
    ".faseela-source-root is written by systemd's own configure, not by nawa — "
    "prepare must locate the source root itself (first CI build of this patch "
    "failed with 'cat: .faseela-source-root: No such file or directory')"
)
assert "def run_count(args):" in prepare, "calamares prepare must guard that the patch landed"

# --- Fetch the pinned upstream source and apply the patch ------------------
source = calamares["package"]["sources"][0]
assert source["name"] == "calamares"
url = source["url"].replace("%{version}", calamares["package"]["version"])
expected_sha = source["sha256"]

tmp = Path(tempfile.mkdtemp(prefix="calamares-unpackfs-test-"))
try:
    tarball = tmp / "calamares.tar.gz"
    with urllib.request.urlopen(url, timeout=120) as resp, tarball.open("wb") as out:
        shutil.copyfileobj(resp, out)
    actual_sha = hashlib.sha256(tarball.read_bytes()).hexdigest()
    assert actual_sha == expected_sha, f"calamares tarball sha256 mismatch: {actual_sha}"
    with tarfile.open(tarball, "r:gz") as tf:
        tf.extract("calamares-3.3.14/src/modules/unpackfs/main.py", path=tmp, filter="data")
    src_dir = tmp / "calamares-3.3.14"
    main_py = src_dir / "src" / "modules" / "unpackfs" / "main.py"
    assert main_py.is_file()

    # The patch must apply cleanly to the exact pinned source.
    dry = subprocess.run(
        ["patch", "-p1", "--dry-run", "-i", str(patch_path)],
        cwd=src_dir, capture_output=True, text=True,
    )
    assert dry.returncode == 0, f"unpackfs patch does not apply to pinned source: {dry.stdout}{dry.stderr}"
    applied = subprocess.run(
        ["patch", "-p1", "-i", str(patch_path)],
        cwd=src_dir, capture_output=True, text=True,
    )
    assert applied.returncode == 0, f"unpackfs patch failed to apply: {applied.stdout}{applied.stderr}"
    patched_text = main_py.read_text(encoding="utf-8")
    assert "def run_count(args):" in patched_text
    assert '"-prune"' in patched_text

    # --- Import the patched module with a stubbed libcalamares --------------
    # The stub mimics the C++ binding (PythonJobApi.cpp): host_env_process_output
    # feeds each stdout line to the callback and raises CalledProcessError when
    # the command exits non-zero.
    seen_args = []
    fail_after = None  # feed this many lines, then raise (simulates /proc races)

    def fake_host_env_process_output(args, cb, *rest):
        seen_args.append(list(args))
        if fail_after is None:
            proc = subprocess.run(args, capture_output=True, text=True)
            for line in proc.stdout.splitlines():
                cb(line)
            if proc.returncode != 0:
                raise subprocess.CalledProcessError(proc.returncode, args)
            return 0
        for i in range(fail_after):
            cb(f"file{i}")
        raise subprocess.CalledProcessError(1, args)

    utils = types.SimpleNamespace(
        gettext_path=lambda: "/usr/share/locale",
        gettext_languages=lambda: [],
        host_env_process_output=fake_host_env_process_output,
        warning=lambda msg: None,
        debug=lambda msg: None,
    )
    libcalamares = types.ModuleType("libcalamares")
    libcalamares.utils = utils
    sys.modules["libcalamares"] = libcalamares

    spec = importlib.util.spec_from_file_location("unpackfs_main_patched", main_py)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    # 1. Real find on a fake live root: pruned dirs must not be counted.
    # (In production the source is "/" and the patterns are "/dev/*" etc.;
    # here the source is the temp root, so the patterns are root-relative —
    # the prune mechanics are the same.)
    live_root = tmp / "live-root"
    for d in ("dev", "proc", "sys", "run", "tmp", "media", "cdrom", "etc", "home"):
        (live_root / d).mkdir(parents=True)
        (live_root / d / "file.txt").write_text("x")
    (live_root / "etc" / "keep.txt").write_text("x")
    entry = mod.UnpackEntry(str(live_root), "file", "/dest")
    entry.exclude = [f"{live_root}/{d}/*" for d in ("dev", "proc", "sys", "run", "tmp", "media", "cdrom")]
    total = entry.do_count()
    assert total == 3, f"pruned find must count only etc/file, etc/keep, home/file, got {total}"
    find_args = seen_args[-1]
    for pruned in ("dev", "proc", "sys", "run", "tmp", "media", "cdrom"):
        assert str(live_root / pruned) in find_args, f"find args lack prune for {pruned}"
    assert find_args[-3:] == ["-type", "f", "-print"], find_args[-3:]

    # 2. Find dies after a partial count: do_count must return the partial
    # count instead of raising (the F6 failure mode).
    fail_after = 42
    entry = mod.UnpackEntry("/", "file", "/dest")
    entry.exclude = ["/dev/*", "/proc/*"]
    assert entry.do_count() == 42, "do_count must keep the partial count on find failure"

    # 3. Find dies immediately: do_count must return 0, not raise.
    fail_after = 0
    entry = mod.UnpackEntry("/", "file", "/dest")
    entry.exclude = None
    assert entry.do_count() == 0, "do_count must fall back to 0 on immediate find failure"

    # 4. The squashfs branch tolerates a failing count the same way.
    fail_after = 7
    entry = mod.UnpackEntry("/x.img", "squashfs", "/dest")
    assert entry.do_count() == 7, "squashfs do_count must keep the partial count on failure"
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print("CALAMARES UNPACKFS VALIDATION PASSED")
