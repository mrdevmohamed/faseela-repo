#!/usr/bin/env python3
"""Regression tests for scripts/plan-build-shards.py."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("plan-build-shards.py")
spec = importlib.util.spec_from_file_location("plan_build_shards", SCRIPT)
planner = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = planner
spec.loader.exec_module(planner)


def recipe(name, build=(), run=(), category="extra", relations=False, rel=1):
    return {"name": name, "category": category, "stem": f"{name}-1.0-{rel}",
            "deps": set(build) | set(run), "relations": relations}


def make(*items):
    return {r["name"]: r for r in items}


def shards(result):
    return [s for wave in result["waves"] for s in wave]


class PlanTests(unittest.TestCase):
    def test_dependency_is_never_in_a_later_wave_than_its_dependent(self):
        chain = [recipe(f"p{i}", build=[f"p{i-1}"] if i else []) for i in range(10)]
        result = planner.plan(make(*chain), [r["name"] for r in chain], [], set(), set(), {"p0": 55}, max_waves=4, max_levels=2) \
            if False else planner.plan(make(*chain), [r["name"] for r in chain], [], set(), set(), {"p0": 55}, max_waves=4)
        wave_of = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        for i in range(1, 10):
            self.assertGreaterEqual(wave_of[f"p{i}"], wave_of[f"p{i-1}"])
        self.assertLessEqual(len(result["waves"]), 4)

    def test_dependent_packages_of_one_wave_share_a_shard(self):
        recipes = make(recipe("lib"), recipe("app", build=["lib"]), *[recipe(f"x{i}") for i in range(6)])
        result = planner.plan(recipes, list(recipes), [], set(), set(), {"x0": 30, "x1": 30, "x2": 30},
                              shard_minutes=20, max_shards=6)
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertEqual(owner["lib"] if result["waves"][0] and "lib" in owner else None,
                         owner["lib"])
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        if wave["lib"] == wave["app"]:
            self.assertEqual(owner["lib"], owner["app"])

    def test_dependency_through_unselected_package_still_orders(self):
        # A -> B (not selected, up to date) -> C: C must be built before A.
        recipes = make(recipe("c"), recipe("b", build=["c"]), recipe("a", build=["b"]))
        result = planner.plan(recipes, ["a", "c"], [], set(), set(), {}, max_waves=4)
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertTrue(wave["c"] < wave["a"] or owner["c"] == owner["a"])

    def test_up_to_date_packages_are_not_planned(self):
        recipes = make(recipe("a"), recipe("b"), recipe("c"))
        result = planner.plan(recipes, ["a", "b", "c"], [], {"b-1.0-1"}, {"c-1.0-1"}, {})
        self.assertEqual(result["todo"], ["a"])
        self.assertEqual(sorted(result["done"]), ["b", "c"])

    def test_published_relation_recipe_is_up_to_date(self):
        # the published repository is schema v5 only: a published archive is current
        recipes = make(recipe("new", relations=True))
        result = planner.plan(recipes, ["new"], [], set(), {"new-1.0-1"}, {})
        self.assertEqual(result["todo"], [])
        self.assertEqual(result["waves"], [])

    def test_needs_and_waits(self):
        recipes = make(recipe("base"), recipe("mid", build=["base"]), recipe("top", run=["mid"]))
        result = planner.plan(recipes, ["mid", "top"], [], {"mid-1.0-1"}, set(), {})
        (shard,) = shards(result)
        self.assertEqual(shard["pkgs"], "top")
        self.assertEqual(shard["needs"].split(), ["base", "mid"])
        self.assertEqual(shard["waits"], "")

    def test_waits_lists_selected_dependencies_of_earlier_waves(self):
        chain = [recipe(f"p{i}", build=[f"p{i-1}"] if i else []) for i in range(8)]
        # keep the total above the small-build threshold so the chain is not collapsed
        result = planner.plan(make(*chain), [r["name"] for r in chain], [], set(), set(), {"p0": 60}, max_waves=4)
        last = shards(result)[-1]
        self.assertIn("p0", last["waits"].split())

    def test_heavy_package_gets_its_own_shard(self):
        recipes = make(recipe("llvm"), *[recipe(f"s{i}") for i in range(30)])
        result = planner.plan(recipes, list(recipes), [], set(), set(), {"llvm": 86}, shard_minutes=25, max_shards=8)
        owner = {n: s for s in shards(result) for n in s["pkgs"].split()}
        self.assertEqual(owner["llvm"]["pkgs"], "llvm")

    def test_unknown_package_is_an_error(self):
        with self.assertRaises(planner.PlanError):
            planner.plan(make(recipe("a")), ["nope"], [], set(), set(), {})

    def test_cycle_does_not_hang(self):
        recipes = make(recipe("a", build=["b"]), recipe("b", build=["a"]))
        result = planner.plan(recipes, ["a", "b"], [], set(), set(), {})
        self.assertEqual(sorted(result["todo"]), ["a", "b"])

    def test_every_todo_package_is_planned_exactly_once(self):
        items = [recipe(f"p{i}", build=[f"p{j}" for j in range(i) if (i + j) % 3 == 0]) for i in range(60)]
        recipes = make(*items)
        result = planner.plan(recipes, list(recipes), [], set(), set(), {}, max_waves=8, shard_minutes=5)
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(recipes))
        self.assertEqual(len(planned), len(set(planned)))
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        for name, rec in recipes.items():
            for dep in planner.closure(recipes, {name}):
                self.assertTrue(wave[dep] < wave[name] or owner[dep] == owner[name], (dep, name))


class SmallBuildTests(unittest.TestCase):
    def test_small_todo_collapses_to_one_wave_one_shard(self):
        chain = [recipe(f"p{i}", build=[f"p{i-1}"] if i else []) for i in range(6)]
        result = planner.plan(make(*chain), [r["name"] for r in chain], [], set(), set(), {}, max_waves=8)
        self.assertEqual(len(result["waves"]), 1)
        (shard,) = shards(result)
        self.assertEqual(shard["id"], "w1s1")
        self.assertEqual(shard["pkgs"], "p0 p1 p2 p3 p4 p5")
        # no earlier wave builds a selected dependency of this shard
        self.assertEqual(shard["waits"], "")
        # needs is the dependency closure minus the shard's own packages:
        # it builds those itself and must not download them
        self.assertEqual(shard["needs"], "")
        self.assertEqual(shard["est_min"], round(6 * planner.DEFAULT_MINUTES + planner.SETUP_MINUTES))

    def test_collapsed_shard_needs_the_full_closure_of_unselected_dependencies(self):
        recipes = make(recipe("base"), recipe("mid", build=["base"]), recipe("top", run=["mid"]))
        result = planner.plan(recipes, ["mid", "top"], [], {"mid-1.0-1"}, set(), {})
        (shard,) = shards(result)
        self.assertEqual(len(result["waves"]), 1)
        self.assertEqual(shard["pkgs"], "top")
        self.assertEqual(shard["needs"].split(), ["base", "mid"])
        self.assertEqual(shard["waits"], "")

    def test_collapsed_plan_still_plans_every_todo_package_exactly_once(self):
        items = [recipe(f"p{i}", build=[f"p{j}" for j in range(i) if (i + j) % 3 == 0]) for i in range(60)]
        recipes = make(*items)
        result = planner.plan(recipes, list(recipes), [], set(), set(), {}, max_waves=8, shard_minutes=5)
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(len(result["waves"]), 1)
        self.assertEqual(sorted(planned), sorted(recipes))
        self.assertEqual(len(planned), len(set(planned)))

    def test_large_todo_keeps_multiple_waves(self):
        chain = [recipe(f"p{i}", build=[f"p{i-1}"] if i else []) for i in range(6)]
        result = planner.plan(make(*chain), [r["name"] for r in chain], [], set(), set(), {"p0": 100}, max_waves=8)
        self.assertGreater(len(result["waves"]), 1)

    def test_collapse_boundary_is_the_cost_model_threshold(self):
        chain = [recipe(f"p{i}", build=[f"p{i-1}"] if i else []) for i in range(4)]
        names = [r["name"] for r in chain]
        under = planner.plan(make(*chain), names, [], set(), set(),
                             {n: 12.9 for n in names}, max_waves=8)
        self.assertEqual(len(under["waves"]), 1)  # 4*12.9 + 8 = 59.6 < 60
        over = planner.plan(make(*chain), names, [], set(), set(),
                            {n: 13.0 for n in names}, max_waves=8)
        self.assertGreater(len(over["waves"]), 1)  # 4*13 + 8 = 60, not < 60

    def test_collapsed_plan_emits_one_wave_and_empty_later_waves(self):
        recipes = make(recipe("a"), recipe("b", build=["a"]))
        result = planner.plan(recipes, ["a", "b"], [], set(), set(), {})
        with tempfile.TemporaryDirectory() as tmp:
            plan_file = Path(tmp) / "plan.json"
            out = Path(tmp) / "out"
            plan_file.write_text(json.dumps(result), encoding="utf-8")
            self.assertEqual(planner.main(["emit", "--plan", str(plan_file), "--github-output", str(out)]), 0)
            values = dict(line.split("=", 1) for line in out.read_text().splitlines())
        self.assertEqual(values["wave1_count"], "1")
        self.assertEqual(len(json.loads(values["wave1"])["include"]), 1)
        for number in range(2, planner.MAX_WAVES + 1):
            self.assertEqual(values[f"wave{number}_count"], "0")
            self.assertEqual(json.loads(values[f"wave{number}"])["include"], [])


class ShallowWaveTests(unittest.TestCase):
    def test_few_levels_get_one_wave_each_so_independent_packages_run_in_parallel(self):
        # The real case that built serially: x265/lsof/ruby, then ffmpeg (x265),
        # then mpv (ffmpeg) and webkit (ruby) side by side.
        recipes = make(recipe("x265"), recipe("lsof"), recipe("ruby"), recipe("ffmpeg", build=["x265"]),
                       recipe("mpv", build=["ffmpeg"]), recipe("webkit", build=["ruby"]))
        result = planner.plan(recipes, list(recipes), [], set(), set(), {"webkit": 120}, shard_minutes=25)
        waves = [{n for s in w for n in s["pkgs"].split()} for w in result["waves"]]
        self.assertEqual(waves, [{"x265", "lsof", "ruby"}, {"ffmpeg", "webkit"}, {"mpv"}])
        # the 2-hour package does not hold the quick one back inside its wave
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertNotEqual(owner["ffmpeg"], owner["webkit"])


class ToolchainTests(unittest.TestCase):
    def test_wave_zero_is_skipped_only_when_every_toolchain_archive_is_cached(self):
        recipes = make(recipe("gcc", category="toolchain"), recipe("glibc", category="toolchain"), recipe("a"))
        todo = planner.plan(recipes, ["a"], ["gcc", "glibc"], {"gcc-1.0-1"}, set(), {})
        self.assertFalse(todo["toolchain_done"])
        done = planner.plan(recipes, ["a"], ["gcc", "glibc"], {"gcc-1.0-1", "glibc-1.0-1"}, set(), {})
        self.assertTrue(done["toolchain_done"])
        for value, expected in ((todo, "1"), (done, "0")):
            with tempfile.TemporaryDirectory() as tmp:
                plan_file, out = Path(tmp) / "p.json", Path(tmp) / "o"
                plan_file.write_text(json.dumps(value), encoding="utf-8")
                planner.main(["emit", "--plan", str(plan_file), "--github-output", str(out)])
                self.assertIn(f"wave0_count={expected}", out.read_text().splitlines())

    def test_published_toolchain_archives_skip_wave_zero(self):
        recipes = make(recipe("gcc", category="toolchain"), recipe("glibc", category="toolchain"))
        self.assertTrue(planner.plan(recipes, [], ["gcc", "glibc"], set(), {"gcc-1.0-1", "glibc-1.0-1"}, {})["toolchain_done"])
        self.assertFalse(planner.plan(recipes, [], ["gcc", "glibc"], set(), {"gcc-1.0-1"}, {})["toolchain_done"])


class LoadTests(unittest.TestCase):
    def test_version_constraints_do_not_leak_into_dependency_names(self):
        root = Path(tempfile.mkdtemp())
        for name, run in (("base-files", []), ("app", ["base-files >= 0.4-12", "libx>=2"])):
            d = root / "extra" / name
            d.mkdir(parents=True)
            deps = ", ".join(f'"{x}"' for x in run)
            (d / "recipe.toml").write_text(
                f'[package]\nname = "{name}"\nversion = "1"\nrel = 1\n[depends]\nrun = [{deps}]\n')
        recipes = planner.load_recipes(root)
        self.assertEqual(recipes["app"]["deps"], {"base-files", "libx"})
        result = planner.plan(recipes, ["app", "base-files"], [], set(), set(), {})
        self.assertEqual(sorted(planner.closure(recipes, {"app"})), ["base-files", "libx"])
        self.assertNotIn(">=", " ".join(s["needs"] for w in result["waves"] for s in w))


class EmitAndRunnableTests(unittest.TestCase):
    def test_emit_builds_one_matrix_per_wave_and_toolchain(self):
        recipes = make(recipe("a"), recipe("b", build=["a"]))
        result = planner.plan(recipes, ["a", "b"], ["glibc"], set(), set(), {}) if False else \
            planner.plan(make(recipe("a"), recipe("b", build=["a"]), recipe("glibc", category="toolchain")),
                         ["a", "b"], ["glibc"], set(), set(), {})
        with tempfile.TemporaryDirectory() as tmp:
            plan_file = Path(tmp) / "plan.json"
            out = Path(tmp) / "out"
            plan_file.write_text(json.dumps(result), encoding="utf-8")
            self.assertEqual(planner.main(["emit", "--plan", str(plan_file), "--github-output", str(out)]), 0)
            values = dict(line.split("=", 1) for line in out.read_text().splitlines())
        self.assertEqual(values["wave0_count"], "1")
        self.assertEqual(json.loads(values["wave0"])["include"][0]["toolchain"], "glibc")
        self.assertEqual(values["todo"], "a b")
        for number in range(1, planner.MAX_WAVES + 1):
            self.assertIn(f"wave{number}", values)
            json.loads(values[f"wave{number}"])
        self.assertLessEqual(len(values["wave1"]), 1024 * 1024)

    def test_runnable_skips_packages_whose_dependency_was_not_built(self):
        recipes_dir = Path(tempfile.mkdtemp())
        for name, build in (("lib", []), ("app", ["lib"]), ("tool", [])):
            d = recipes_dir / "extra" / name
            d.mkdir(parents=True)
            deps = ", ".join(f'"{x}"' for x in build)
            (d / "recipe.toml").write_text(
                f'[package]\nname = "{name}"\nversion = "1.0"\nrel = 1\n[depends]\nbuild = [{deps}]\n')
        out = Path(tempfile.mkdtemp())
        report = out / "report.txt"
        argv = ["runnable", "--recipes", str(recipes_dir), "--pkgs", "app tool", "--waits", "lib",
                "--out-dir", str(out), "--report", str(report)]
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            planner.main(argv)
        self.assertEqual(buf.getvalue().split(), ["tool"])
        self.assertIn("SKIPPED  app-1.0-1 (dependency lib was not built)", report.read_text())
        (out / "lib-1.0-1.nawa.tar.zst").write_bytes(b"x")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            planner.main(argv)
        self.assertEqual(buf.getvalue().split(), ["app", "tool"])


class RealRecipesTests(unittest.TestCase):
    def test_timing_file_names_real_recipes(self):
        root = Path(__file__).resolve().parent.parent / "recipes"
        names = set(planner.load_recipes(root))
        times = json.loads((Path(__file__).resolve().parent / "build-times.json").read_text())
        self.assertEqual([k for k in times if not k.startswith("_") and k not in names], [])

    def test_every_non_toolchain_recipe_is_planned_consistently(self):
        root = Path(__file__).resolve().parent.parent / "recipes"
        recipes = planner.load_recipes(root)
        names = [n for n, r in recipes.items() if r["category"] != "toolchain"]
        minutes = json.loads((Path(__file__).resolve().parent / "build-times.json").read_text())
        minutes = {k: v for k, v in minutes.items() if not k.startswith("_")}
        result = planner.plan(recipes, names, [], set(), set(), minutes, max_waves=planner.MAX_WAVES, shard_minutes=25)
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(names))
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        for name in names:
            for dep in planner.closure(recipes, {name}) & set(names):
                self.assertTrue(wave[dep] < wave[name] or owner[dep] == owner[name], (dep, name))
        self.assertLessEqual(len(result["waves"]), planner.MAX_WAVES)
        for s in shards(result):
            self.assertLessEqual(len(json.dumps(s)), 200_000)


class ConflictSplitTests(unittest.TestCase):
    # Run 47824588841 (PR #326): one shard held mate/cinnamon/xfce sessions
    # and nawa refused the second install of the four files they all ship
    # (01-faseela-keyboard.conf, faseela-audio-session.desktop,
    # /etc/xdg/mimeapps.list, /usr/share/applications/defaults.list),
    # although no flavor installs two sessions together.
    SESSIONS = ("mate-session", "cinnamon-desktop-session", "xfce-session")
    SHARED = {"etc/X11/xorg.conf.d/01-faseela-keyboard.conf",
              "etc/xdg/autostart/faseela-audio-session.desktop",
              "etc/xdg/mimeapps.list",
              "usr/share/applications/defaults.list"}

    def test_sessions_sharing_files_split_into_separate_shards(self):
        recipes = make(*[recipe(n) for n in self.SESSIONS])
        files = {n: set(self.SHARED) for n in self.SESSIONS}
        result = planner.plan(recipes, list(self.SESSIONS), [], set(), set(), {}, files_by_pkg=files)
        (wave,) = result["waves"]
        self.assertEqual(len(wave), 3)
        self.assertEqual(sorted(s["pkgs"] for s in wave), sorted(self.SESSIONS))
        self.assertEqual([s["id"] for s in wave], ["w1s1", "w1s2", "w1s3"])
        planned = [n for s in wave for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(self.SESSIONS))

    def test_no_catalog_means_no_split(self):
        recipes = make(*[recipe(n) for n in self.SESSIONS])
        result = planner.plan(recipes, list(self.SESSIONS), [], set(), set(), {})
        (shard,) = shards(result)
        self.assertEqual(shard["id"], "w1s1")
        self.assertEqual(shard["pkgs"], " ".join(sorted(self.SESSIONS)))

    def test_packages_without_shared_files_stay_together(self):
        recipes = make(recipe("a"), recipe("b"), recipe("c"))
        files = {"a": {"usr/bin/a"}, "b": {"usr/bin/b"}, "c": {"usr/bin/c"}}
        result = planner.plan(recipes, ["a", "b", "c"], [], set(), set(), {}, files_by_pkg=files)
        (shard,) = shards(result)
        self.assertEqual(shard["pkgs"], "a b c")

    def test_dependency_linked_conflicting_packages_split_across_waves(self):
        # A file shared inside one dependency-connected component used to
        # be treated as a recipe bug the planner must not touch — but a
        # shard is not a flavor: the sessions legitimately share spec-fixed
        # paths (PR #320: a new shared dep glues its consumers into one
        # component) and the per-flavor check is the recipe-bug authority.
        # What the planner must never do is separate linked packages
        # across shards OF ONE WAVE (a shard would need another shard's
        # output mid-wave). Separating them across WAVES is safe: the
        # later shard waits on the earlier one.
        recipes = make(recipe("b"), recipe("a", build=["b"]))
        files = {"a": {"etc/xdg/mimeapps.list"}, "b": {"etc/xdg/mimeapps.list"}}
        result = planner.plan(recipes, ["a", "b"], [], set(), set(), {}, files_by_pkg=files)
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertLess(wave["b"], wave["a"])
        self.assertNotEqual(owner["a"], owner["b"])
        a_shard = [s for s in shards(result) if "a" in s["pkgs"].split()][0]
        self.assertIn("b", a_shard["waits"].split())
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), ["a", "b"])

    def test_new_shared_dep_gluing_conflicting_consumers(self):
        # PR #320: a new shared dependency (faseela-icons) in the todo
        # glues its consumers into ONE dependency-connected component, so
        # split_conflicting cannot separate the sessions by sharding —
        # the small-todo collapse would put them all in one shard and the
        # build would fail on the shared files (run 47825108746). The
        # planner must break the component at the wave level instead: the
        # glue in an earlier wave, the sessions split across shards.
        recipes = make(
            recipe("faseela-icons"),
            recipe("mate-session", run=["faseela-icons"]),
            recipe("cinnamon-desktop-session", run=["faseela-icons"]),
            recipe("xfce-session", run=["faseela-icons"]),
            recipe("gui-session", run=["faseela-icons"]),
        )
        sessions = ("mate-session", "cinnamon-desktop-session", "xfce-session", "gui-session")
        files = {n: set(self.SHARED) for n in sessions}
        files["faseela-icons"] = {"usr/share/icons/Faseela/index.theme"}
        result = planner.plan(recipes, list(recipes), [], set(), set(), {}, files_by_pkg=files)
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        for session in sessions:
            self.assertLess(wave["faseela-icons"], wave[session])
            self.assertIn("faseela-icons",
                          [s for s in shards(result) if session in s["pkgs"].split()][0]["waits"].split())
        self.assertEqual(len({owner[s] for s in sessions}), len(sessions))
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(recipes))

    def test_merged_wave_with_internal_conflict_splits_by_level(self):
        # When split_waves merges several levels into one wave (here
        # forced with max_waves=1), the merged wave's component may own a
        # file twice. The planner must re-split that wave by dependency
        # level instead of letting the conflict through to a shard.
        recipes = make(
            recipe("faseela-icons"),
            recipe("mate-session", run=["faseela-icons"]),
            recipe("cinnamon-desktop-session", run=["faseela-icons"]),
        )
        sessions = ("mate-session", "cinnamon-desktop-session")
        files = {n: set(self.SHARED) for n in sessions}
        files["faseela-icons"] = {"usr/share/icons/Faseela/index.theme"}
        result = planner.plan(recipes, list(recipes), [], set(), set(), {},
                              files_by_pkg=files, max_waves=1)
        wave = {n: s["wave"] for s in shards(result) for n in s["pkgs"].split()}
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertLess(wave["faseela-icons"], wave["mate-session"])
        self.assertLess(wave["faseela-icons"], wave["cinnamon-desktop-session"])
        self.assertNotEqual(owner["mate-session"], owner["cinnamon-desktop-session"])
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(recipes))

    def test_partial_overlap_colors_greedily(self):
        # A shares with B, B shares with C, A and C are disjoint:
        # two shards, A+C together and B alone.
        groups = [["a"], ["b"], ["c"]]
        files = {"a": {"f1"}, "b": {"f1", "f2"}, "c": {"f2"}}
        parts = planner.split_conflicting(groups, files)
        self.assertEqual([sorted(planner.flatten(p)) for p in parts], [["a", "c"], ["b"]])

    def test_split_applies_in_the_normal_branch_too(self):
        names = [f"p{i}" for i in range(8)]
        recipes = make(*[recipe(n) for n in names])
        files = {"p0": {"etc/xdg/mimeapps.list"}, "p1": {"etc/xdg/mimeapps.list"}}
        result = planner.plan(recipes, names, [], set(), set(),
                              {n: 30 for n in names}, files_by_pkg=files,
                              shard_minutes=300, max_shards=8)
        owner = {n: s["id"] for s in shards(result) for n in s["pkgs"].split()}
        self.assertNotEqual(owner["p0"], owner["p1"])
        self.assertEqual(owner["p0"], owner["p2"])
        planned = [n for s in shards(result) for n in s["pkgs"].split()]
        self.assertEqual(sorted(planned), sorted(names))

    def test_merged_usr_paths_count_as_shared(self):
        self.assertEqual(planner.norm_catalog_path("bin/foo"), "usr/bin/foo")
        self.assertEqual(planner.norm_catalog_path("usr/bin/foo"), "usr/bin/foo")
        self.assertEqual(planner.norm_catalog_path("etc/xdg/mimeapps.list"),
                         "etc/xdg/mimeapps.list")
        catalog = {
            "a-1.0-1.nawa.tar.zst": {"name": "a", "files": [
                {"path": "bin/x", "kind": "other"},
                {"path": "usr/share/doc/a", "kind": "dir"}]},
            "b-1.0-1.nawa.tar.zst": {"name": "b", "files": [
                {"path": "usr/bin/x", "kind": "other"}]},
        }
        files = planner.catalog_files(catalog)
        self.assertEqual(files["a"], {"usr/bin/x"})
        self.assertEqual(files["b"], {"usr/bin/x"})
        self.assertEqual(planner.split_conflicting([["a"], ["b"]], files), [[["a"]], [["b"]]])

    def test_unknown_package_does_not_force_a_split(self):
        recipes = make(recipe("a"), recipe("new"))
        files = {"a": {"usr/bin/a"}}
        result = planner.plan(recipes, ["a", "new"], [], set(), set(), {}, files_by_pkg=files)
        (shard,) = shards(result)
        self.assertEqual(shard["pkgs"], "a new")


if __name__ == "__main__":
    unittest.main()
