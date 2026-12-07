#!/usr/bin/env python3
"""Split a package build into dependency-ordered waves of parallel shards.

A single runner has a hard 6 h limit and every package after the slowest one
waits in one long queue, so a full build cannot finish in one job. This planner
turns the selected package list into

    wave 0   Bootstrap Toolchain targets (only when selected)
    wave 1.. packages cut at dependency-level boundaries; the packages of one
             wave are split into shards that GitHub runs in parallel

  When the whole todo is small (build minutes + one setup under
  SMALL_BUILD_MINUTES), the split buys nothing and costs a setup per shard
  plus inter-wave waiting, so the plan collapses to one wave with one shard;
  the shard still builds in dependency order (see `runnable`).

Rules that keep the result correct, not merely fast:

  * a package is only in a wave after every selected package it depends on
    (build OR run) is in an earlier wave or in the same shard, so a shard never
    needs another shard of its own wave;
  * packages of one wave that depend on each other (directly or through a
    chain inside the wave) always share a shard (connected components);
  * packages that own the same file never share a shard: a shard installs
    every one of its packages' closures into ONE build root, one after the
    other, and nawa refuses the second install of a file another installed
    package owns ("file conflicts installing X"). Two packages of one
    flavor never own the same file (scripts/check-file-conflicts.py enforces
    that), but a shard is not a flavor: the session meta-packages
    (mate/cinnamon/xfce/gui) all ship /etc/xdg/mimeapps.list and friends
    with per-desktop content, and one shard holding two of them failed the
    whole build (faseela-repo run 47824588841, PR #326) even though every
    flavor installs only one session. With a published catalog (--catalog)
    the planner splits such packages into separate shards (greedy
    first-fit on the shared-file graph); without one it plans as before
    and the build may still hit the conflict. A file shared INSIDE one
    dependency-connected component cannot be fixed by sharding at all
    (the component is indivisible): that happens when a new shared
    dependency glues its consumers together, e.g. faseela-icons in the
    todo makes the sessions one component (PR #320). Such a component is
    broken apart at the WAVE level instead: split the wave by dependency
    level, so the glue lands in an earlier wave and the conflicting
    packages become separate components the splitter can place in
    different shards;
  * packages whose archive already exists (published, or in the pull request
    cache with a matching build key) are not planned at all;
  * each shard lists the archives it needs from outside (`needs`: every
    transitive dependency, selected or not) so it downloads only those, and
    the selected dependencies built by earlier waves (`waits`) so a shard can
    skip a package whose dependency failed instead of compiling it again.

Subcommands:
  plan      recipes + selection -> plan.json
  emit      plan.json -> $GITHUB_OUTPUT lines (one matrix per wave)
  assets    archive file names of the given packages (what a shard downloads)
  runnable  inside a shard: which of its packages may still be built
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

MAX_WAVES = 8
DEFAULT_MINUTES = 0.4
SETUP_MINUTES = 8.0  # rootfs download + build root preparation of every shard
# When the whole todo fits in about an hour (build minutes + one setup),
# splitting it into waves only pays the fixed setup once per shard and adds
# inter-wave artifact passing for no parallelism gain: every shard of a wave
# repeats the ~8 min setup, and later waves wait on earlier ones. One wave
# with one shard is then faster, and still correct: the shard's build orders
# packages by dependencies internally (see `runnable`), so the wave split is
# a scheduling aid, not a correctness requirement.
SMALL_BUILD_MINUTES = 60.0


class PlanError(Exception):
    pass


def load_recipes(root: Path) -> dict[str, dict]:
    recipes: dict[str, dict] = {}
    for path in sorted(root.glob("*/*/recipe.toml")):
        try:
            doc = tomllib.loads(path.read_text(encoding="utf-8"))
            pkg = doc["package"]
            name = str(pkg["name"])
        except (OSError, KeyError, tomllib.TOMLDecodeError) as exc:
            raise PlanError(f"cannot read {path}: {exc}") from exc
        depends = doc.get("depends", {}) if isinstance(doc.get("depends"), dict) else {}
        deps: set[str] = set()
        for key in ("build", "run"):
            value = depends.get(key, [])
            for item in [value] if isinstance(value, str) else value:
                # "base-files >= 0.4-12": only the package name identifies a recipe
                match = re.match(r"[A-Za-z0-9][A-Za-z0-9._+-]*", str(item).strip())
                if match:
                    deps.add(match.group(0))
        deps.discard(name)
        recipes[name] = {
            "name": name,
            "category": path.parent.parent.name,
            "stem": f"{name}-{pkg['version']}-{pkg.get('rel', 1)}",
            "deps": deps,
            "relations": "relations" in doc,
        }
    return recipes


def closure(recipes: dict[str, dict], names: set[str]) -> set[str]:
    """Transitive build+run dependencies of `names` (not the names themselves)."""
    seen: set[str] = set()
    stack = [d for n in names if n in recipes for d in recipes[n]["deps"]]
    while stack:
        item = stack.pop()
        if item in seen:
            continue
        seen.add(item)
        if item in recipes:
            stack.extend(recipes[item]["deps"])
    return seen - names


def levels(todo: set[str], tdeps: dict[str, set[str]]) -> dict[str, int]:
    """Dependency level inside the todo graph (0 = depends on no todo package).

    `tdeps` holds the TRANSITIVE todo dependencies, so a chain through an
    up-to-date package (A -> done B -> C) still puts C before A."""
    result: dict[str, int] = {}
    active: set[str] = set()

    def visit(name: str) -> int:
        if name in result:
            return result[name]
        if name in active:  # a cycle is reported by recipe checks; do not loop
            return 0
        active.add(name)
        value = 1 + max((visit(d) for d in tdeps[name]), default=-1)
        active.discard(name)
        result[name] = value
        return value

    for name in sorted(todo):
        visit(name)
    return result


def split_waves(by_level: dict[int, list[str]], cost: dict[str, float], max_waves: int,
                max_levels: int | None = None) -> list[list[str]]:
    """Cut the level sequence into at most `max_waves` waves.

    A wave is closed after `max_levels` dependency levels (packages of one wave
    that depend on each other must share a shard, so shallow waves parallelize
    better; by default as few levels per wave as the wave limit allows) or when it holds its share of the total cost. The last wave takes
    whatever is left, so deep graphs still fit the fixed number of wave jobs."""
    ordered = sorted(by_level)
    if max_levels is None:
        # As shallow as the wave limit allows: with few levels every level is
        # its own wave (a chain A -> B -> C must not collapse into one serial shard).
        max_levels = max(1, math.ceil(len(ordered) / max_waves))
    total = sum(cost[n] for lv in ordered for n in by_level[lv])
    waves: list[list[str]] = []
    current: list[str] = []
    taken = 0
    acc = 0.0
    for index, lv in enumerate(ordered):
        current.extend(by_level[lv])
        taken += 1
        acc += sum(cost[n] for n in by_level[lv])
        more_levels = index + 1 < len(ordered)
        if not more_levels or len(waves) + 1 >= max_waves:
            continue
        # Spread the remaining levels over the remaining waves.
        left_levels = len(ordered) - index - 1
        left_waves = max_waves - len(waves) - 1
        fair = math.ceil(left_levels / left_waves) if left_waves else left_levels
        if taken >= max_levels or (acc >= total / max_waves and taken >= 1 and left_levels >= left_waves):
            waves.append(current)
            current, taken, acc = [], 0, 0.0
    if current:
        waves.append(current)
    return waves


def components(wave: list[str], recipes: dict[str, dict]) -> list[list[str]]:
    """Packages of a wave tied together by dependencies (directly or transitively)."""
    members = set(wave)
    parent = {n: n for n in wave}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Link through the FULL closure: A -> (unselected) B -> C joins A and C too,
    # because A's shard would otherwise try to build C's dependent chain itself.
    for name in wave:
        for dep in closure(recipes, {name}) & members:
            parent[find(name)] = find(dep)
    groups: dict[str, list[str]] = defaultdict(list)
    for name in wave:
        groups[find(name)].append(name)
    return [sorted(g) for g in groups.values()]


def pack(groups: list[list[str]], cost: dict[str, float], shard_minutes: float, max_shards: int) -> list[list[str]]:
    weights = [(sum(cost[n] for n in g), g) for g in groups]
    weights.sort(key=lambda item: (-item[0], item[1]))
    total = sum(w for w, _ in weights)
    count = max(1, min(max_shards, len(weights), math.ceil(total / shard_minutes)))
    bins: list[tuple[float, list[str]]] = [(0.0, []) for _ in range(count)]
    for weight, group in weights:
        index = min(range(count), key=lambda i: (bins[i][0], i))
        bins[index] = (bins[index][0] + weight, bins[index][1] + group)
    shards = [sorted(names) for _, names in bins if names]
    shards.sort(key=lambda names: names[0])
    return shards


MERGED_USR = {"bin": "usr/bin", "sbin": "usr/bin", "lib": "usr/lib", "lib64": "usr/lib64"}


def norm_catalog_path(path: str) -> str:
    """Normalise one catalog payload path the way check-file-conflicts.py does.

    Catalog records hold RAW payload paths (no leading slash, no `payload/`
    prefix). Paths below /bin, /sbin, /lib, /lib64 compare after the
    merged-/usr mapping base-files lays down, so a package shipping /bin/x
    collides with one shipping /usr/bin/x.
    """
    parts = [x for x in path.split("/") if x and x != "."]
    if len(parts) > 1 and parts[0] in MERGED_USR:
        parts[:1] = MERGED_USR[parts[0]].split("/")
    return "/".join(parts)


def _load_package_catalog():
    """package_catalog.py, loaded by file path, not sys.path.

    CI runs this script with `python3 -I`, which keeps the script's own
    directory OUT of sys.path, so a plain `import package_catalog` fails
    there (it works in a plain local run, which is how the bug slipped
    through). Loading by path works in both modes.
    """
    import importlib.util

    mod = sys.modules.get("package_catalog")
    if mod is not None:
        return mod
    path = Path(__file__).resolve().with_name("package_catalog.py")
    spec = importlib.util.spec_from_file_location("package_catalog", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["package_catalog"] = mod
    spec.loader.exec_module(mod)
    return mod


def catalog_files(catalog: dict) -> dict[str, set[str]]:
    """-> {package name: set of normalised non-directory files it ships}.

    `catalog` is {archive file name: record} as returned by
    package_catalog.load_catalog. Records are keyed by the PUBLISHED stem,
    which a PR branch may already have moved past (a rel bump changes the
    stem but not the file list), so records are grouped by package NAME and
    the files of every record of that name are unioned (main + -doc + -lang
    splits). Directories are shared by design and never split a shard.
    A package with no record is unknown: it gets no entry, and
    split_conflicting treats it as conflicting with nothing.
    """
    out: dict[str, set[str]] = {}
    package_catalog = _load_package_catalog()

    for record in catalog.values():
        name = record["name"]
        files = out.setdefault(name, set())
        for path, kind in package_catalog.files_of(record).items():
            if kind != "dir":
                files.add(norm_catalog_path(path))
    return out


def split_conflicting(groups: list[list[str]], files_by_pkg: dict[str, set[str]] | None) -> list[list[list[str]]]:
    """Partition `groups` (each an indivisible unit of packages, e.g. one
    dependency-connected component) into the fewest super-groups (greedy
    first-fit, deterministic order) such that no two units of one
    super-group own the same file.

    A shard installs its packages' closures into one build root, so two
    packages of one shard that ship the same path fail the second install
    even when no flavor ever installs them together (the session
    meta-packages all ship /etc/xdg/mimeapps.list with per-desktop
    content; one shard holding two of them failed run 47824588841).
    Units are never split across shards of one wave: packages tied by
    dependencies must share a shard there, so a file shared inside one
    unit cannot be fixed by sharding — it is broken apart at the wave
    level instead (see _split_conflicted_waves), which is safe because a
    shard only ever waits on earlier waves. Whether the shared file is a
    recipe bug is for the per-flavor check in
    scripts/check-file-conflicts.py to decide: a shard is not a flavor,
    and the sessions legitimately share spec-fixed paths that no flavor
    ever installs together. Without a catalog (`files_by_pkg` is None)
    there is nothing to split on and the input comes back unchanged.
    """
    if not files_by_pkg:
        return [groups] if groups else []
    owned_by_unit = [
        set().union(*(files_by_pkg.get(name) or set() for name in group))
        for group in groups
    ]
    order = sorted(range(len(groups)), key=lambda i: groups[i])
    parts: list[tuple[list[list[str]], set[str]]] = []
    for i in order:
        owned = owned_by_unit[i]
        for members, files in parts:
            if owned.isdisjoint(files):
                members.append(groups[i])
                files |= owned
                break
        else:
            parts.append(([groups[i]], set(owned)))
    return [members for members, _ in parts]


def flatten(groups: list[list[str]]) -> list[str]:
    """Package names of a super-group, sorted for a deterministic shard."""
    return sorted(n for group in groups for n in group)


def _shared_file(component: list[str], files_by_pkg: dict[str, set[str]] | None) -> str | None:
    """A file owned by two packages of `component`, or None.

    A dependency-connected component is indivisible for sharding, so a
    file shared inside one is a conflict no shard split can fix — the
    component must be broken apart at the wave level instead (see
    _split_conflicted_waves). Without a catalog there is nothing to
    check on and the answer is None.
    """
    if not files_by_pkg:
        return None
    seen: dict[str, str] = {}
    for name in sorted(component):
        for path in files_by_pkg.get(name) or set():
            if path in seen and seen[path] != name:
                return path
            seen[path] = name
    return None


def _component_conflicts(groups: list[list[str]], files_by_pkg: dict[str, set[str]] | None) -> bool:
    """True if any group owns the same file twice (see _shared_file)."""
    return any(_shared_file(group, files_by_pkg) is not None for group in groups)


def _split_conflicted_waves(waves: list[list[str]], level_of: dict[str, int],
                            recipes: dict[str, dict],
                            files_by_pkg: dict[str, set[str]] | None) -> list[list[str]]:
    """Split waves whose component owns the same file twice, by level.

    A wave cut by split_waves may merge several dependency levels; if the
    merged wave's component then owns a file twice, sharding cannot help
    (components are indivisible), so split that wave into one wave per
    dependency level, lowest first. Within one level no two packages can
    be dependency-linked — a link always goes to a strictly lower level —
    so each level's components are singletons and split_conflicting can
    place conflicting packages in different shards. The wave invariant
    holds: a package's selected dependencies are all in earlier waves.
    """
    out: list[list[str]] = []
    for wave in waves:
        if _component_conflicts(components(wave, recipes), files_by_pkg):
            by_level: dict[int, list[str]] = defaultdict(list)
            for name in wave:
                by_level[level_of[name]].append(name)
            out.extend(sorted(by_level[lv]) for lv in sorted(by_level))
        else:
            out.append(wave)
    return out


def make_shard(number: int, index: int, names: list[str], recipes: dict[str, dict],
               todo_deps_cache: dict[str, set[str]], cost: dict[str, float]) -> dict:
    """One shard dict in the plan.json shape, for `names` of wave `number`."""
    members = set(names)
    needs = sorted(closure(recipes, members))
    waits = sorted(set().union(*(todo_deps_cache[n] for n in names)) - members)
    return {
        "id": f"w{number}s{index}",
        "wave": number,
        "pkgs": " ".join(names),
        "count": len(names),
        "est_min": round(sum(cost[n] for n in names) + SETUP_MINUTES),
        "needs": " ".join(needs),
        "waits": " ".join(waits),
    }


def plan(
    recipes: dict[str, dict],
    selected: list[str],
    toolchain: list[str],
    done_stems: set[str],
    published_stems: set[str],
    minutes: dict[str, float],
    max_waves: int = MAX_WAVES,
    shard_minutes: float = 60.0,
    max_shards: int = 8,
    files_by_pkg: dict[str, set[str]] | None = None,
) -> dict:
    unknown = sorted(n for n in [*selected, *toolchain] if n not in recipes)
    if unknown:
        raise PlanError("selected package(s) have no recipe: " + ", ".join(unknown))

    todo: set[str] = set()
    done: list[str] = []
    for name in sorted(set(selected)):
        recipe = recipes[name]
        stem = recipe["stem"]
        if stem in published_stems or stem in done_stems:
            done.append(name)
        else:
            todo.add(name)

    cost = {n: float(minutes.get(n, DEFAULT_MINUTES)) for n in todo}
    todo_deps_cache = {n: closure(recipes, {n}) & todo for n in todo}
    # Small todo: one wave, one shard — unless two of its packages own the
    # same file, in which case each conflicting super-group gets its own
    # shard (see split_conflicting). That only works BETWEEN components: a
    # file shared INSIDE one component (a new shared dependency gluing its
    # consumers together, e.g. faseela-icons + the sessions) cannot be
    # split by sharding, so such a todo falls through to the level-based
    # path instead, which puts the glue in an earlier wave.
    # Dependency-connected components are never split across shards of one
    # wave: a shard must never need another shard of its own wave.
    # Everything still builds in dependency order inside a shard, and
    # `waits` stays empty because no earlier wave builds a selected
    # dependency of this one.
    collapse = (
        bool(todo)
        and sum(cost.values()) + SETUP_MINUTES < SMALL_BUILD_MINUTES
        and not _component_conflicts(components(sorted(todo), recipes), files_by_pkg)
    )
    if collapse:
        out_waves = [[
            make_shard(1, index, flatten(part), recipes, todo_deps_cache, cost)
            for index, part in enumerate(
                split_conflicting(components(sorted(todo), recipes), files_by_pkg), start=1)
        ]]
    else:
        level_of = levels(todo, todo_deps_cache)
        by_level: dict[int, list[str]] = defaultdict(list)
        for name, level in level_of.items():
            by_level[level].append(name)
        waves = split_waves(by_level, cost, max_waves) if todo else []
        # A merged wave whose component owns the same file twice cannot be
        # fixed by sharding either: split it by dependency level (see
        # _split_conflicted_waves) before numbering the waves.
        waves = _split_conflicted_waves(waves, level_of, recipes, files_by_pkg)
        out_waves = []
        for number, wave in enumerate(waves, start=1):
            shards = []
            index = 0
            # Split the wave's components by shared files BEFORE packing:
            # pack() bins whole components, so dependency-linked packages
            # stay together and conflicting components land in different
            # shards of this wave.
            for part in split_conflicting(components(wave, recipes), files_by_pkg):
                for names in pack(part, cost, shard_minutes, max_shards):
                    index += 1
                    shards.append(make_shard(number, index, names, recipes, todo_deps_cache, cost))
            out_waves.append(shards)

    # Bootstrap takes about an hour: when the repository already publishes the
    # archive of every requested Toolchain package, wave 0 is not repeated
    # (later waves still install those archives).
    toolchain_done = bool(toolchain) and all(
        recipes[n]["stem"] in done_stems or recipes[n]["stem"] in published_stems for n in set(toolchain))

    return {
        "schema": 1,
        "toolchain": " ".join(sorted(set(toolchain))),
        "toolchain_done": toolchain_done,
        "todo": sorted(todo),
        "done": done,
        "waves": out_waves,
    }


def read_names(path: Path | None) -> set[str]:
    if path is None or not path.is_file():
        return set()
    result = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().split("\t")[-1]
        if line:
            result.add(line.removesuffix(".nawa.tar.zst"))
    return result


def cmd_plan(args) -> int:
    recipes = load_recipes(args.recipes)
    minutes: dict[str, float] = {}
    if args.times and args.times.is_file():
        minutes = {k: float(v) for k, v in json.loads(args.times.read_text(encoding="utf-8")).items()
                   if not k.startswith("_")}
    files_by_pkg = None
    if args.catalog:
        try:
            package_catalog = _load_package_catalog()
            files_by_pkg = catalog_files(package_catalog.load_catalog(args.catalog))
            print(f"plan: catalog {args.catalog}: file lists for {len(files_by_pkg)} package(s)")
        except Exception as exc:  # corrupt/missing catalog must not sink the run
            print(f"::warning::cannot use catalog {args.catalog} for conflict-aware "
                  f"sharding ({exc}); planning without it", file=sys.stderr)
    result = plan(
        recipes, args.pkgs.split(), args.toolchain_pkgs.split(),
        read_names(args.cache_valid), read_names(args.published),
        minutes, args.max_waves, args.shard_minutes, args.max_shards,
        files_by_pkg,
    )
    args.output.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    shards = [s for wave in result["waves"] for s in wave]
    print(f"plan: {len(result['todo'])} to build, {len(result['done'])} up to date, "
          f"{len(result['waves'])} wave(s), {len(shards)} shard(s)"
          + (f", toolchain: {result['toolchain']}" if result["toolchain"] else ""))
    return 0


def matrix(shards: list[dict]) -> str:
    return json.dumps({"include": shards}, separators=(",", ":"), sort_keys=True)


def cmd_emit(args) -> int:
    value = json.loads(args.plan.read_text(encoding="utf-8"))
    lines = []
    toolchain = []
    if value["toolchain"] and not value.get("toolchain_done"):
        toolchain = [{"id": "tc", "wave": 0, "pkgs": "", "count": 0, "est_min": 0,
                      "needs": "", "waits": "", "toolchain": value["toolchain"]}]
    lines.append(f"wave0={matrix(toolchain)}")
    lines.append(f"wave0_count={len(toolchain)}")
    for number in range(1, MAX_WAVES + 1):
        shards = value["waves"][number - 1] if number <= len(value["waves"]) else []
        lines.append(f"wave{number}={matrix(shards)}")
        lines.append(f"wave{number}_count={len(shards)}")
    lines.append(f"todo={' '.join(value['todo'])}")
    lines.append(f"todo_count={len(value['todo'])}")
    lines.append(f"toolchain_done={'true' if value.get('toolchain_done') else 'false'}")
    text = "\n".join(lines) + "\n"
    if args.github_output:
        with open(args.github_output, "a", encoding="utf-8") as stream:
            stream.write(text)
    else:
        sys.stdout.write(text)
    return 0


def cmd_summary(args) -> int:
    value = json.loads(args.plan.read_text(encoding="utf-8"))
    print("### Build plan")
    print(f"- To build: **{len(value['todo'])}**; already up to date: **{len(value['done'])}**")
    if value["toolchain"]:
        state = "already in the build cache, not repeated" if value.get("toolchain_done") else "built first"
        print(f"- Bootstrap Toolchain (wave 0, {state}): `{value['toolchain']}`")
    for number, shards in enumerate(value["waves"], start=1):
        print(f"- Wave {number}: {sum(s['count'] for s in shards)} package(s) in {len(shards)} parallel shard(s)")
        for shard in shards:
            preview = " ".join(shard["pkgs"].split()[:8]) + (" …" if shard["count"] > 8 else "")
            print(f"  - `{shard['id']}` ~{shard['est_min']} min, {shard['count']} package(s): {preview}")
    return 0


def cmd_assets(args) -> int:
    """Archive file names (main + doc + lang split) of the named packages."""
    recipes = load_recipes(args.recipes)
    for name in sorted(set(args.names.split())):
        recipe = recipes.get(name)
        if recipe is None:
            continue  # not a recipe of this repository: nothing to fetch for it
        stem = recipe["stem"]
        version_rel = stem[len(name) + 1:]
        for file in (stem, f"{name}-doc-{version_rel}", f"{name}-lang-{version_rel}"):
            print(f"{file}.nawa.tar.zst")
    return 0


def cmd_runnable(args) -> int:
    recipes = load_recipes(args.recipes)
    shard = args.pkgs.split()
    waits = set(args.waits.split())
    available = {p.name.removesuffix(".nawa.tar.zst") for p in args.out_dir.glob("*.nawa.tar.zst")}
    todo = set(shard) | waits
    blocked: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        for name in shard:
            if name in blocked:
                continue
            for dep in sorted(closure(recipes, {name}) & todo):
                missing = dep in blocked or (dep in waits and recipes[dep]["stem"] not in available)
                if missing:
                    blocked[name] = dep
                    changed = True
                    break
    runnable = [n for n in shard if n not in blocked]
    if args.report:
        with args.report.open("a", encoding="utf-8") as stream:
            for name, dep in sorted(blocked.items()):
                stream.write(f"SKIPPED  {recipes[name]['stem']} (dependency {dep} was not built)\n")
    for name, dep in sorted(blocked.items()):
        print(f"::warning::skipping {name}: dependency {dep} was not built by an earlier wave", file=sys.stderr)
    print(" ".join(runnable))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("plan")
    p.add_argument("--recipes", type=Path, required=True)
    p.add_argument("--pkgs", default="")
    p.add_argument("--toolchain-pkgs", default="")
    p.add_argument("--published", type=Path, help="published archive list (one `tag<TAB>asset` or asset per line)")
    p.add_argument("--cache-valid", type=Path, help="extra stems to treat as up to date (optional)")
    p.add_argument("--times", type=Path, help="JSON {package: minutes} for the slow packages")
    p.add_argument("--catalog", type=Path,
                   help="published catalog (catalog-<sha256>.json.zst) for conflict-aware "
                        "sharding; without it, packages that own the same file may share a shard")
    p.add_argument("--max-waves", type=int, default=MAX_WAVES)
    p.add_argument("--shard-minutes", type=float, default=25.0)
    p.add_argument("--max-shards", type=int, default=8)
    p.add_argument("--output", type=Path, required=True)

    e = sub.add_parser("emit")
    e.add_argument("--plan", type=Path, required=True)
    e.add_argument("--github-output", type=Path)

    s = sub.add_parser("summary")
    s.add_argument("--plan", type=Path, required=True)

    a = sub.add_parser("assets")
    a.add_argument("--recipes", type=Path, required=True)
    a.add_argument("--names", default="")

    r = sub.add_parser("runnable")
    r.add_argument("--recipes", type=Path, required=True)
    r.add_argument("--pkgs", required=True)
    r.add_argument("--waits", default="")
    r.add_argument("--out-dir", type=Path, required=True)
    r.add_argument("--report", type=Path)

    args = parser.parse_args(argv)
    if getattr(args, "max_waves", 1) > MAX_WAVES or getattr(args, "max_waves", 1) < 1:
        parser.error(f"--max-waves must be 1..{MAX_WAVES} (the workflow has {MAX_WAVES} wave jobs)")
    try:
        return {"plan": cmd_plan, "emit": cmd_emit, "summary": cmd_summary, "assets": cmd_assets, "runnable": cmd_runnable}[args.command](args)
    except (PlanError, OSError, ValueError, KeyError) as exc:
        print(f"::error::plan-build-shards: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
