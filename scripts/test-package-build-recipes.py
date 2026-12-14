import sys
#!/usr/bin/env python3
"""Regression checks for package recipes that failed in CI."""

from pathlib import Path
import re
import tomllib

__import__('sys').path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import recipe_source as rs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

assert not (ROOT / "scripts/write-nawa-lock.py").exists()
assert not (ROOT / "scripts/test-write-nawa-lock.py").exists()


def recipe(path: str) -> dict:
    return tomllib.loads((ROOT / path).read_text(encoding="utf-8"))


gcr = recipe("recipes/desktop/gcr/recipe.toml")
gcr_configure = gcr["build"]["configure"]
assert "ssh_add_path = ''" in gcr_configure
assert "ssh_agent_path = ''" in gcr_configure
assert "sed -i" not in gcr_configure

linux = recipe("recipes/boot/linux/recipe.toml")
linux_configure = linux["build"]["configure"]
assert "require_config CONFIG_MODULES y" in linux_configure
assert "require_config CONFIG_KMOD y" not in linux_configure

net_tools = recipe("recipes/system/net-tools/recipe.toml")
assert net_tools["package"]["version"] == "2.10"
assert net_tools["package"]["rel"] == 2
assert rs.sha256(net_tools["package"]) == (
    "b262435a5241e89bfa51c3cabd5133753952f7a7b7b93f32e08cb9d96f580d69"
)
assert net_tools["package"]["license"] == ["GPL-2.0-or-later"]
assert net_tools["depends"]["build"] == []
assert net_tools["depends"]["run"] == []
net_tools_configure = net_tools["build"]["configure"]
assert 'yes "" | make config' in net_tools_configure
for obsolete_family in ("/ROM/s/1/0/", "/X25/s/1/0/", "/ROSE/s/1/0/"):
    assert obsolete_family in net_tools_configure
net_tools_install = net_tools["build"]["install"]
assert "make DESTDIR=%{pkgdir} BINDIR=/usr/bin SBINDIR=/usr/sbin install" in net_tools_install
for duplicate in ("hostname", "dnsdomainname", "domainname", "nisdomainname", "ypdomainname"):
    assert f"/usr/bin/{duplicate}" in net_tools_install
for binary in ("ifconfig", "netstat", "route"):
    assert f'test -x "%{{pkgdir}}/usr/bin/$tool"' in net_tools_install

xdg = recipe("recipes/desktop/xdg-utils/recipe.toml")
xdg_compile = xdg["build"]["compile"]
assert "python" in xdg["depends"]["build"]
assert "xml.etree.ElementTree" in xdg_compile
assert "def synopsis_text(node):" in xdg_compile
assert "return synopsis_text(node)" in xdg_compile
assert 'Path("scripts/desc")' in xdg_compile
assert "Generated embedded help" in xdg_compile
assert r"\n" in xdg_compile
assert xdg_compile.index("python3 - <<'PY'") < xdg_compile.index("make -C scripts -j%{jobs} scripts")
assert "xmlto" not in xdg_compile

volk = recipe("recipes/media/volk/recipe.toml")
vulkan_tools = recipe("recipes/media/vulkan-tools/recipe.toml")
assert volk["package"]["version"] == vulkan_tools["package"]["version"] == "1.3.296"
assert rs.sha256(volk["package"]) == (
    "8ffd0e81e29688f4abaa39e598937160b098228f37503903b10d481d4862ab85"
)
assert {"cmake", "ninja", "vulkan-headers"} <= set(volk["depends"]["build"])
assert "volk" in set(vulkan_tools["depends"]["build"])

cjk = recipe("recipes/desktop/noto-cjk/recipe.toml")
cjk_install = cjk["build"]["install"]
assert rs.sha256(cjk["package"]) == (
    "f5dc28a754e17327d99f0a612134d92c8dd6187314ae967cb77f25df60860139"
)
assert "binutils" in cjk["depends"]["build"]
assert "fontconfig" in cjk["depends"]["run"]
for font in (
    "NotoSansCJK-Regular.ttc",
    "NotoSansCJK-Bold.ttc",
    "NotoSerifCJK-Regular.ttc",
    "NotoSerifCJK-Bold.ttc",
):
    assert font in cjk_install
assert "70-fonts-noto-cjk.conf" in cjk_install
assert "etc/fonts/conf.d" in cjk_install
assert "fc-cache -f" in cjk["hooks"]["post_install"]

# Nawa's crates are fetched by the package manager's Cargo backend. There is
# deliberately no vendor tree and no recipe-side cargo fetch command.
nawa = recipe("recipes/base/nawa/recipe.toml")
nawa_text = (ROOT / "recipes/base/nawa/recipe.toml").read_text(encoding="utf-8")
# The commit, release and hash are bumped by scripts/pin-nawa-source.py (and by
# the automation that runs it), so check their shape rather than one pin.
assert nawa["package"]["rel"] >= 21
assert nawa["package"]["source"] == "local:/nawa-package-relations-1-requires-a-newer-nawa"
# Cargo has to be reachable from Nawa's fetch phase and the sandbox, so the
# recipe depends on the db-owned rust package (stage 2 failed without it).
assert nawa["depends"]["build"] == ["rust"]
assert nawa["depends"]["run"] == ["gcc", "glibc"]
assert nawa["capabilities"]["provides"] == []
assert nawa["relations"] == {"schema": 1, "conflicts": [], "replaces": []}
# The previously published stable-v3 archive and standalone transition
# release remain the bootstrap path; this recipe revision is schema-v5-only.
assert [source["name"] for source in nawa["package"]["sources"]] == ["nawa"]
assert re.fullmatch(
    r"https://github\.com/mrdevmohamed/nawa/archive/[0-9a-f]{40}\.tar\.gz",
    nawa["package"]["sources"][0]["url"],
)
assert re.fullmatch(r"[0-9a-f]{64}", nawa["package"]["sources"][0]["sha256"])
assert nawa["fetch"]["cargo"]["dir"] == "."
assert "rust" in nawa["depends"]["build"]
assert nawa["build"]["compile"] == "cargo build --release --offline --locked"
assert "vendor/" not in nawa_text
assert "cargo fetch" not in nawa["build"]["compile"]

# A selected Nawa target must be bootstrapped from the pinned source with the
# seed Rust toolchain before the ordinary package loop can parse its recipe.
# The selection lives in packages.yml, the build steps in packages-build.yml.
workflow = "\n".join(
    (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")
    for name in ("packages-build.yml", "packages.yml")
)
assert "write-nawa-lock" not in workflow
assert "nawa-source.toml" not in workflow
assert 'RECIPE="$REPO/recipes/base/nawa/recipe.toml"' in workflow
assert "the pinned Nawa is compiled in every shard" in workflow
assert "Bootstrapping the selected Nawa source with the seed Rust toolchain." in workflow
assert "cargo fetch --locked" in workflow
# The stage-3-derived seed has no /opt/cargo: the pinned Rust (recipe sha256) is
# installed there first, before Nawa is bootstrapped with it.
assert "has_cargo()" in workflow
assert 'recipes/base/rust/recipe.toml' in workflow
assert "sha256sum --check --status" in workflow
assert "--prefix=/opt/cargo" in workflow
assert workflow.index("has_cargo()") < workflow.index("cargo fetch --locked")
assert "deps nawa" in workflow
# no legacy transition package: the pinned source is always compiled
assert "supports_schema_v3()" not in workflow
assert "nawa-transition" not in workflow
assert workflow.index("cargo fetch --locked") < workflow.index("bash /faseela/bootstrap/build-packages-inner.sh")

# Arabic/English locales: glibc must compile ar_EG.UTF-8 and en_US.UTF-8 (not
# only C.UTF-8), or an Arabic/English UI or installer choice falls back
# silently; base-files' default LANG must name a locale glibc actually ships.
glibc = recipe("recipes/toolchain/glibc/recipe.toml")
assert glibc["package"]["version"] == "2.40"
assert glibc["package"]["rel"] >= 6
glibc_install = glibc["build"]["install"]
for locale in ("C.UTF-8", "en_US.UTF-8", "ar_EG.UTF-8"):
    assert locale in glibc_install
assert "localedef" in glibc_install
assert "LC_CTYPE" in glibc_install  # guard must not pass on an empty locale dir
base_files = recipe("recipes/base/base-files/recipe.toml")
assert base_files["package"]["rel"] >= 18
assert "LANG=en_US.UTF-8" in base_files["build"]["install"]

print("PACKAGE BUILD RECIPE REGRESSION CHECKS PASSED")
