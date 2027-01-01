#!/usr/bin/env python3
"""Regression checks for Faseela's systemd-only core integration."""

from pathlib import Path
import importlib.util
import re
import subprocess
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]


def recipe(category: str, name: str) -> dict:
    path = ROOT / "recipes" / category / name / "recipe.toml"
    return tomllib.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    assert condition, message


systemd = recipe("system", "systemd")
systemd_pkg = systemd["package"]
require(systemd_pkg["name"] == "systemd", "system/systemd package name changed")
require(systemd_pkg["version"] == "262.2", "Review the pinned systemd version and update this test")
require(systemd_pkg["rel"] >= 6, "Bump systemd rel when changing its authenticated package metadata")

# The Cosmic flavor's systemd-vconsole-setup failed because localed derived
# KEYMAP=ara from the distro's "us,ara" XKB layout, and kbd 2.10.0 ships no
# ara console keymap. The recipe patches kbd-model-map so the ara XKB row
# maps to the us console keymap instead; the GUI layout stays "us,ara".
require(
    "patches/kbd-model-map-ara-console-us.patch" in systemd.get("assets", {}).get("include", []),
    "systemd must ship the kbd-model-map patch mapping ara to the us console keymap",
)
patch_path = ROOT / "recipes" / "system" / "systemd" / "patches" / "kbd-model-map-ara-console-us.patch"
require(patch_path.is_file(), "systemd kbd-model-map patch file is missing")
patch_lines = patch_path.read_text(encoding="utf-8").splitlines()
require(
    any(line.startswith("+us\t") and "ara,us" in line for line in patch_lines),
    "systemd kbd-model-map patch must add a row mapping the ara XKB layout to the us console keymap",
)
require(
    any(line.startswith("-ara\t") and "ara,us" in line for line in patch_lines),
    "systemd kbd-model-map patch must remove the row mapping the ara XKB layout to the ara console keymap",
)
require(
    "kbd-model-map-ara-console-us.patch" in systemd.get("build", {}).get("configure", ""),
    "systemd configure step must apply the kbd-model-map patch",
)
require(systemd_pkg["arch"] == ["x86_64"], "systemd must be restricted to the supported architecture")
require(
    systemd_pkg["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa",
    "systemd relations must use Nawa's fail-closed relations marker",
)
systemd_sources = systemd_pkg.get("sources", [])
systemd_source_url = systemd_sources[0].get("url", "") if len(systemd_sources) == 1 else ""
# SourceForge was the original verified source, but repeated timeouts made it
# unreliable in CI. The GitHub codeload tag archive is an approved alternative;
# both locations must remain pinned in [[package.sources]] with a SHA-256.
approved_systemd_sources = (
    systemd_source_url.startswith("https://sourceforge.net/projects/systemd.mirror/")
    or systemd_source_url == "https://codeload.github.com/systemd/systemd/tar.gz/refs/tags/v%{version}"
)
require(
    len(systemd_sources) == 1
    and systemd_sources[0]["name"] == "systemd"
    and approved_systemd_sources
    and re.fullmatch(r"[0-9a-f]{64}", systemd_sources[0]["sha256"]) is not None,
    "systemd must keep its verified SourceForge or GitHub codeload source pin in the new-schema source table",
)
require(
    not systemd_pkg.get("sha256")
    and not systemd_pkg.get("mirrors")
    and not systemd_pkg.get("source_dir"),
    "systemd must not mix legacy source fields with [[package.sources]]",
)
expected_replacements = {"eudev", "elogind"}
relations = systemd.get("relations", {})
require(
    relations.get("schema") == 1
    and set(relations.get("conflicts", [])) == expected_replacements
    and set(relations.get("replaces", [])) == expected_replacements,
    "systemd must explicitly conflict with and replace the two legacy udev/logind file owners",
)
require(
    systemd.get("capabilities", {}).get("provides") == ["init-system=systemd"],
    "systemd must declare its init-system capability",
)

# These existing recipe comments already describe real supersession behavior.
# Make it solver-visible rather than leaving it as prose only.
for category, name, old_package, expected_workdir in (
    ("system", "iw", "wireless-tools", "iw-6.17"),
    ("desktop", "network-manager", "dhcpcd", "NetworkManager-1.58.1"),
):
    package_doc = recipe(category, name)
    package_meta = package_doc["package"]
    require(
        package_meta["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa",
        f"{name} relations must use the fail-closed relations marker",
    )
    require(
        package_meta.get("workdir") == expected_workdir
        and "%{" not in package_meta.get("workdir", ""),
        f"{name} new-schema workdir must be a literal directory in the staged workspace",
    )
    sources = package_meta.get("sources", [])
    require(
        len(sources) == 1
        and sources[0]["name"] == name
        and re.fullmatch(r"[0-9a-f]{64}", sources[0]["sha256"]) is not None
        and not package_meta.get("sha256")
        and not package_meta.get("source_dir"),
        f"{name} must pin its source in the new-schema source table",
    )
    if name == "network-manager":
        require(
            "gettext" in package_doc.get("depends", {}).get("build", []),
            "network-manager must declare gettext because Meson requires msgfmt",
        )
    package_relations = package_doc.get("relations", {})
    require(
        package_relations.get("schema") == 1
        and set(package_relations.get("conflicts", [])) == {old_package}
        and set(package_relations.get("replaces", [])) == {old_package},
        f"{name} must declare its documented replacement of {old_package}",
    )
    require(
        "glibc" in package_doc.get("depends", {}).get("run", []),
        f"{name} must declare glibc for its libc-linked ELF files",
    )
    require(
        package_doc.get("capabilities", {}).get("provides") == [],
        f"{name} must declare an explicit empty capabilities list",
    )

# The network-manager build closure rebuilds these from source in a closure
# build root, which contains base-devel only. Their configure/make steps run
# flex and bison, so both must be declared or the PR package build fails with
# "flex not found" at libnl's configure.
for category, name in (("system", "libnl"), ("system", "iproute2")):
    build_deps = recipe(category, name).get("depends", {}).get("build", [])
    for tool in ("flex", "bison"):
        require(
            tool in build_deps,
            f"{name} must declare {tool} as a build dependency (not part of base-devel)",
        )

# Rebuilt USB tooling must stop retaining eudev as a reverse dependency before
# systemd can safely replace eudev. Keep the source generator in sync with the
# checked-in recipes so regenerating extra3 cannot reintroduce the old provider.
libusb = recipe("libs", "libusb")
usbutils = recipe("tools", "usbutils")
for pkg in (libusb, usbutils):
    deps = set(pkg.get("depends", {}).get("build", [])) | set(pkg.get("depends", {}).get("run", []))
    require("systemd" in deps and "eudev" not in deps,
            f"{pkg['package']['name']} must use systemd's libudev provider, not eudev")

# The extra3 generator is the source of truth for these generated recipes.
# Guard both layers so a future regeneration cannot restore the reverse edge.
extra_data_spec = importlib.util.spec_from_file_location(
    "recipe_data_extra", ROOT / "scripts" / "recipe_data_extra.py"
)
require(
    extra_data_spec is not None and extra_data_spec.loader is not None,
    "could not load the extra recipe source data",
)
extra_data = importlib.util.module_from_spec(extra_data_spec)
extra_data_spec.loader.exec_module(extra_data)
generated = {item["name"]: item for item in extra_data.EXTRA}
for name in ("libusb", "usbutils"):
    item = generated[name]
    deps = set(item.get("bdeps", [])) | set(item.get("rdeps", []))
    require("systemd" in deps and "eudev" not in deps,
            f"extra3 generator data for {name} must not reintroduce eudev")


require("glibc" in set(systemd.get("depends", {}).get("run", [])), "systemd must declare glibc for its libc-linked ELF files")
require("base-files >= 0.4-12" in systemd.get("depends", {}).get("run", []), "systemd must require the base-files release that ships /etc/environment")

obsolete = {
    "runit", "runit-services", "eudev", "elogind",
    "sysklogd", "dhcpcd", "chrony", "cronie",
}
for kind in ("build", "run"):
    dependencies = set(systemd.get("depends", {}).get(kind, []))
    require(
        not dependencies & obsolete,
        f"systemd {kind} dependencies still contain replaced packages: {sorted(dependencies & obsolete)}",
    )

require(
    systemd_pkg.get("workdir") == ".",
    "systemd must preserve the legacy source_dir='.' extraction root as workdir='.'",
)

configure = systemd["build"]["configure"]
for marker in (
    "expected exactly one libcore install stanza to add its private RUNPATH",
    'Path(".").rglob("meson_options.txt")',
    '(path.parent / "meson.build").is_file()',
    'required = ["pam", "kmod", "seccomp", "logind", "networkd", "resolve", "timesyncd"]',
    'Path(".faseela-meson-args")',
    '"hibernate": "off", "initrd": "off",',
    '"shared-lib-tag": "lit:262",',
    "install_rpath : '$ORIGIN'",
    'Path(".faseela-source-root")',
    'meson setup "$SOURCE_ROOT/build" "$SOURCE_ROOT"',
    '$(cat .faseela-meson-args)',
):
    require(marker in configure, f"systemd configure phase is missing: {marker}")

compile_script = systemd["build"]["compile"]
require(
    'SOURCE_ROOT="$(cat .faseela-source-root)"' in compile_script
    and 'ninja -C "$SOURCE_ROOT/build"' in compile_script,
    "systemd compile phase must use the detected source root",
)

install_script = systemd["build"]["install"]
require(
    'SOURCE_ROOT="$(cat .faseela-source-root)"' in install_script
    and 'meson install -C "$SOURCE_ROOT/build" --no-rebuild' in install_script,
    "systemd install phase must use the same detected source root",
)

for phase_name, phase_script in (
    ("configure", configure),
    ("compile", compile_script),
    ("install", install_script),
):
    syntax = subprocess.run(
        ["bash", "-n"], input=phase_script, text=True, capture_output=True, check=False
    )
    require(
        syntax.returncode == 0,
        f"systemd {phase_name} phase has invalid shell syntax: {syntax.stderr}",
    )

python_block = re.search(r"python3 - <<'PY'\n(.*?)\nPY", configure, re.DOTALL)
require(python_block is not None, "systemd configure phase must contain its Meson option filter")
try:
    compile(python_block.group(1), "systemd-configure-options", "exec")
except SyntaxError as error:
    raise AssertionError(f"systemd Meson option filter has invalid Python syntax: {error}") from error

rpath_patch = re.search(
    r"python3 - \"\$SOURCE_ROOT/src/core/meson\.build\" <<'PATCH'\n(.*?)\nPATCH",
    configure,
    re.DOTALL,
)
require(rpath_patch is not None, "systemd configure phase must patch libcore RUNPATH")
try:
    compile(rpath_patch.group(1), "systemd-private-rpath-patch", "exec")
except SyntaxError as error:
    raise AssertionError(f"systemd private RUNPATH patch has invalid Python syntax: {error}") from error

systemd_install = systemd["build"]["install"]
for path in (
    "usr/lib/systemd/systemd",
    "usr/lib/systemd/libsystemd-core-262.so",
    "usr/lib/systemd/libsystemd-shared-262.so",
    "usr/lib/systemd/systemd-udevd",
    "usr/lib/systemd/systemd-journald",
    "usr/lib/systemd/systemd-logind",
    "usr/lib/systemd/systemd-networkd",
    "usr/lib/systemd/systemd-resolved",
    "usr/lib/systemd/systemd-timesyncd",
    "usr/bin/systemctl",
    "usr/bin/journalctl",
    "usr/bin/loginctl",
    "usr/bin/udevadm",
    "usr/bin/busctl",
    "usr/bin/userdbctl",
    "usr/bin/varlinkctl",
):
    require(path in systemd_install, f"systemd install phase does not verify {path}")
# Init and power-control entry points are not a generic package replacement:
# they remain owned by runit-services until the separately approved migration.
require(
    "ln -sf ../lib/systemd/systemd %{pkgdir}/usr/bin/init" not in systemd_install
    and "ln -s systemctl %{pkgdir}/usr/bin/$c" not in systemd_install
    and "for c in poweroff reboot halt shutdown" not in systemd_install,
    "systemd must not stage init or power-control aliases during an ordinary package install",
)
require(
    "Nawa's explicitly approved runit -> systemd migration" in systemd_install,
    "systemd recipe must document the migration-only init handoff",
)
for path in (
    "etc/udev/udev.conf",
    "usr/include/libudev.h",
    "usr/lib/libudev.so",
    "usr/lib/libudev.so.1",
    "usr/lib/pkgconfig/libudev.pc",
    "usr/lib/udev/ata_id",
    "usr/lib/udev/rules.d/50-udev-default.rules",
):
    require(
        f'test -e "%{{pkgdir}}/$f"' in systemd_install and path in systemd_install,
        f"systemd install phase must verify the eudev replacement file {path}",
    )

base_files = recipe("base", "base-files")
base_install = base_files["build"]["install"]
require(base_files["package"]["rel"] >= 12, "base-files rel must include the system profile and /etc/environment")
require("etc/environment" in base_files["build"]["install"], "base-files must create the target of systemd’s environment.d compatibility symlink")
for marker in (
    "usr/share/nawa/system-profile.toml",
    'distribution = "faseela"',
    'architecture = "x86_64"',
    'init-system = "systemd"',
):
    require(marker in base_install, f"base-files must ship the Nawa system profile: {marker}")

# nsswitch must consult systemd's user database: GDM allocates its greeter
# as a systemd DynamicUser (gdm-greeter-N) and the session worker resolves
# it via getpwnam/getspnam — with `files` only the lookup fails and the
# greeter never spawns (and user@.service fails the same way in unix_chkpwd).
require(base_files["package"]["rel"] >= 17, "base-files rel must include the systemd nsswitch entries")
for nss_line in (
    "passwd: files systemd",
    "group: files systemd",
    "shadow: files systemd",
):
    require(nss_line in base_install, f"base-files must ship nsswitch line: {nss_line}")

units = recipe("system", "systemd-units")
units_run = set(units["depends"]["run"])
require(
    {"systemd", "linux-pam", "dbus-system"} <= units_run,
    "systemd-units must depend on systemd, Linux-PAM and system D-Bus",
)
require(
    not units_run & obsolete,
    f"systemd-units still depends on replaced packages: {sorted(units_run & obsolete)}",
)
units_install = units["build"]["install"]

# systemd-resolved is ordered before sysinit.target for early name resolution,
# while dbus.socket starts after sysinit.target. Adding After=dbus.service to
# resolved creates the cycle:
# resolved -> dbus.service -> dbus.socket -> sysinit.target -> resolved.
# The D-Bus ordering drop-in is valid for logind and networkd, but not resolved.
dbus_dropin_loop = re.search(
    r"for u in ([^\n]+); do\n(.*?)\ndone",
    units_install,
    re.DOTALL,
)
require(
    dbus_dropin_loop is not None
    and set(dbus_dropin_loop.group(1).split()) == {"systemd-logind", "systemd-networkd"},
    "D-Bus ordering drop-in must target logind and networkd only; resolved must not wait for dbus.service",
)
require(
    "systemd-resolved.service.d/10-faseela-dbus.conf" not in units_install,
    "systemd-resolved must not receive the D-Bus ordering drop-in (boot ordering cycle)",
)
require(
    "[Unit]\nWants=dbus.service\nAfter=dbus.service\nEOF" in units_install,
    "logind/networkd D-Bus drop-in must retain Wants and After",
)

for marker in (
    "80-faseela.preset",
    "enable systemd-networkd.service",
    "enable systemd-resolved.service",
    "enable systemd-timesyncd.service",
    "80-faseela-wired.network",
    "80-faseela-wireless.network",
    "L+ /etc/resolv.conf",
    "d /var/log/journal",
    "session   optional pam_systemd.so",
    "sshd.service",
):
    require(marker in units_install, f"systemd-units is missing core integration: {marker}")
require("pam_elogind.so" not in units_install, "systemd-units must use pam_systemd, not pam_elogind")
require(
    "post_install" not in units.get("hooks", {}),
    "systemd-units must ship preset files, not apply service policy from a package hook",
)

# rel 6: the display manager must not race the native GPU driver. Native
# drivers are modules loaded by udev coldplug after switch_root (no GPU
# module/firmware in either initramfs) while simpledrm is built in, and no
# display-manager unit waits for udev; a compositor starting in that window
# binds simpledrm alone and software-renders through llvmpipe forever
# (KDE live ISO, AMD RX 550, 2027-01-01). faseela-gpu-wait.service is the
# bounded oneshot ordered before display-manager.service (every Faseela
# display manager aliases that name); seatd gets the same ordering.
require(units["package"]["rel"] >= 6, "systemd-units rel must include faseela-gpu-wait")
require(
    set(units.get("assets", {}).get("include", []))
    == {"assets/faseela-gpu-wait", "assets/faseela-gpu-wait.service"},
    "systemd-units must ship the gpu-wait script and unit as assets",
)
gpu_wait_unit = (
    ROOT / "recipes/system/systemd-units/assets/faseela-gpu-wait.service"
).read_text(encoding="utf-8")
for marker in (
    "Before=display-manager.service",
    "After=systemd-udev-trigger.service",
    "ConditionPathExists=/etc/systemd/system/display-manager.service",
    "Type=oneshot",
    "TimeoutStartSec=30",
    "ExecStart=/usr/libexec/faseela/gpu-wait",
    "WantedBy=graphical.target",
):
    require(marker in gpu_wait_unit, f"faseela-gpu-wait.service is missing: {marker}")
gpu_wait_script = (
    ROOT / "recipes/system/systemd-units/assets/faseela-gpu-wait"
).read_text(encoding="utf-8")
for marker in ("renderD", "settle --timeout=1", "exit 0"):
    require(marker in gpu_wait_script, f"faseela-gpu-wait script is missing: {marker}")
require(
    "graphical.target.wants/faseela-gpu-wait.service" in units_install,
    "systemd-units must pull gpu-wait into graphical boots via vendor wants symlink",
)
seatd_systemd = recipe("desktop", "seatd-systemd")
require(
    seatd_systemd["package"]["rel"] >= 6,
    "seatd-systemd rel must include display-manager ordering",
)
require(
    "Before=display-manager.service" in seatd_systemd["build"]["install"],
    "seatd.service must be ordered before display-manager.service",
)

dbus_system = recipe("desktop", "dbus-system")
dbus_run = set(dbus_system["depends"]["run"])
require({"dbus", "base-files"} <= dbus_run, "dbus-system runtime closure is incomplete")
dbus_install = dbus_system["build"]["install"]
require("usr/lib/systemd/system" not in dbus_install,
        "dbus-system must not ship its own dbus units: dbus.socket/dbus.service come from dbus")
require("ensure-system-account user messagebus" in dbus_system["hooks"]["post_install"],
        "dbus-system must create the messagebus account")
dbus_pkg = recipe("system", "dbus")
require("-D systemd=enabled" in dbus_pkg["build"]["configure"], "dbus must be built with systemd support")
require("systemd" in dbus_pkg["depends"]["build"] and "systemd" in dbus_pkg["depends"]["run"],
        "dbus must depend on systemd (libsystemd)")
require("sockets.target.wants/dbus.socket" in dbus_pkg["build"]["install"],
        "dbus install must verify socket activation wiring")

shadow = recipe("system", "shadow")
require("--with-libpam" in shadow["build"]["configure"], "shadow must be built with PAM")
require({"linux-pam"} <= set(shadow["depends"]["build"]) and {"linux-pam", "systemd"} <= set(shadow["depends"]["run"]),
        "shadow must depend on linux-pam (build/run) and systemd (pam_systemd)")
shadow_install = shadow["build"]["install"]
for svc in ("login", "su", "su-l", "passwd", "chfn", "chsh", "chpasswd", "newusers"):
    require(f"etc/pam.d/{svc}" in shadow_install or svc in shadow_install, f"shadow does not ship PAM service {svc}")
require("pam_systemd.so" in shadow_install, "shadow login must register console sessions with pam_systemd")
require("nullok" in shadow_install, "shadow login must accept the live session's empty password (nullok)")
# use_authtok demands a PAM_AUTHTOK set by an earlier password module
# (pam_pwquality pattern); pam_unix is alone in these stacks, so it made
# every chpasswd/newusers fail with "Authentication token manipulation
# error" (proven live + chroot, 2026-12-12). The conversation supplies
# the new password instead.
require("pam_unix.so sha512 shadow use_authtok" not in shadow_install,
        "shadow chpasswd/newusers must not use use_authtok with no token-setting module before pam_unix")
require("chmod 4755" in shadow["hooks"]["post_install"], "shadow must restore SUID on su/passwd")


# Nawa also executes .sh files from /usr/lib/nawa/transaction-hooks.d.
# Verify that the recipe CI guard inspects those sources, not only [hooks].
checker_spec = importlib.util.spec_from_file_location(
    "check_recipes", ROOT / "scripts" / "check-recipes.py"
)
require(
    checker_spec is not None and checker_spec.loader is not None,
    "could not load the recipe policy checker",
)
checker = importlib.util.module_from_spec(checker_spec)
checker_spec.loader.exec_module(checker)

with tempfile.TemporaryDirectory(prefix="faseela-trigger-policy-") as temporary:
    trigger_dir = Path(temporary)
    trigger_recipe_path = trigger_dir / "recipe.toml"
    trigger_recipe_path.write_text(
        """[package]
name = "trigger-fixture"
[build]
install = "install refresh.sh %{pkgdir}/usr/lib/nawa/transaction-hooks.d/refresh.sh"
""",
        encoding="utf-8",
    )
    trigger_asset = trigger_dir / "refresh.sh"
    trigger_asset.write_text(
        """#!/bin/sh
systemctl preset example.service
""",
        encoding="utf-8",
    )
    fixture = {
        "trigger-fixture": {
            "_path": trigger_recipe_path,
            "hooks": {},
            "build": {
                "install": (
                    "install refresh.sh "
                    "%{pkgdir}/usr/lib/nawa/transaction-hooks.d/refresh.sh"
                )
            },
        }
    }
    trigger_errors = checker.service_hook_policy(fixture)
    require(
        any(
            "transaction-trigger source" in error and "systemctl preset" in error
            for error in trigger_errors
        ),
        "recipe policy must reject service-manager calls in transaction-trigger assets",
    )
    trigger_asset.write_text(
        """#!/bin/sh
update-desktop-database -q
""",
        encoding="utf-8",
    )
    require(
        not checker.service_hook_policy(fixture),
        "recipe policy should allow non-service transaction-trigger work",
    )

print("SYSTEMD CORE INTEGRATION VALIDATION PASSED")
