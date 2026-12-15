"""Stress runs of application E (rttools/paper/stress.py, experiments/stress):
the execution-time levels of app/weird_a.c, the model with a skew bound, the
injection tables, the options of experiments/exp23/simulate.sh that the runs
use (stub tools), the ticks of a PE whose timer starts later
(rttools/paper/cputime.py) and the analysis of the stored runs against
reference.json."""
import json
import os
import re
import shutil
import stat
import subprocess

import pytest

from rttools.modules.routing import router
from rttools.paper import cputime, stress
from tests.conftest import REPO_ROOT

EXP = os.path.join(REPO_ROOT, "experiments", "stress")
APP_DIR = os.path.join(REPO_ROOT, "pkt-sim", "software", "ucx-os", "app")
SOURCE = os.path.join(APP_DIR, "weird_a.c")


def _cfg():
    return stress.load_config(os.path.join(EXP, "config.json"))


# ------------------------------------------------------------ execution times

def test_lfsr_visits_every_level_once_per_31_jobs():
    for taps in stress.EXEC_TAPS:
        s, seen = 1, []
        for _ in range(stress.EXEC_LEVELS):
            s = stress.exec_step(s, taps)
            seen.append(s)
        assert sorted(seen) == list(range(1, 32)) and s == 1


def test_levels_depend_on_seed_and_task_only():
    a = stress.exec_levels(1, "A", 40)
    assert a == stress.exec_levels(1, "A", 40) and a[:31] != stress.exec_levels(2, "A", 31)
    assert a[:31] != stress.exec_levels(1, "B", 31)
    assert sorted(a[:31]) == list(range(1, 32)) and a[31:] == a[:9]
    assert all(x != y for x, y in zip(a, a[1:]))


def test_count_spans_half_to_all_of_the_workload():
    work, pay = stress.exec_source(SOURCE)
    assert sorted(work) == list(stress.EXEC_TASKS) and pay == 2
    for w in work.values():
        assert w % 2 == 0
        assert stress.exec_count(w, 31, pay) == w - pay and stress.exec_count(w, 1, pay) == w // 2 - pay
        n = [stress.exec_count(w, level, pay) for level in range(1, 32)]
        assert n == sorted(n) and len(set(n)) == 31


def test_source_macros_match_the_model():
    text = open(SOURCE).read()
    assert int(re.search(r"^#define EXEC_LEVELS (\d+)$", text, re.M)[1]) == stress.EXEC_LEVELS
    taps = re.search(r"#define EXEC_TAPS\(i\) \\\n((?:.*\\\n)*.*)\n", text)[1]
    assert tuple(int(x, 16) for x in re.findall(r"0x[0-9A-F]{2}", taps)) == stress.EXEC_TAPS
    assert "#define EXEC_INIT(i) (1 + ((UCX_EXEC_SEED) * 7 + (i) * 11) % EXEC_LEVELS)" in text
    assert "#define EXEC_STEP(s, taps) (((s) >> 1) ^ (-((s) & 1u) & (taps)))" in text
    assert ("#define EXEC_N(W, L) ((W) - EXEC_PAY - (((W) / 2) * (EXEC_LEVELS - (L))) / (EXEC_LEVELS - 1))") in text
    for i, t in enumerate(stress.EXEC_TASKS):
        assert f"EXEC_STATE({i});" in text and f"WORK({i}, {t});" in text
    # without the macro the job is the call of the tree before the variant
    assert "#define WORK(i, name) ucx_sleep(TASK_##name##_WORKLOAD)" in text


def test_exec_stats():
    work, pay = {t: 1000 for t in stress.EXEC_TASKS}, 2
    lv = stress.exec_levels(3, "C", 33)
    d = {"C": {k: 50 + 10 * stress.exec_count(1000, lv[k - 1], pay) + (700 if k == 5 else 0) for k in range(1, 34)}}
    s = stress.exec_stats(3, d, work, pay, {"C": {1: 10050.0}})["C"]
    assert s["jobs"] == 33 and s["levels"] == 31 and s["top_level_jobs"] >= 1 and not s["repeated_level"]
    assert s["share_min_percent"] == pytest.approx(49.8) and s["share_max_percent"] == pytest.approx(99.8)
    assert s["uninterrupted_share_percent"] == pytest.approx(100 * 32 / 33)
    assert s["baseline_time_max_cycles"] == 10050


# ------------------------------------------------------------ model with a skew bound

def test_skew_model_restores_the_default():
    w = router.NI_WAIT_CYCLES
    with stress.skew_model(1000):
        assert router.parse_ni("tt") == (True, w + 1000) and router.skew() == 1000
    assert router.NI_WAIT_CYCLES == w and router.skew() == 0 and router.parse_ni("tt") == (True, w)


def test_flow_with_the_bound_of_the_ablation():
    """The flow with sigma = 3147 is the skew sweep of experiments/ablation; without a bound, the
    model of run XH of experiments/tt."""
    cfg = _cfg()
    abl = json.load(open(os.path.join(REPO_ROOT, "experiments", "ablation", "reference.json")))["apps"]["E"]
    f = stress.flow(cfg, 3147)
    assert f["minimum_hz"] == pytest.approx(abl["skew_sweep"]["3147"]["minimum_hz"])
    assert f["clock_hz"] == 449152000 and f["schedule_tolerance"]["sigma_cycles"] >= 0
    tt = json.load(open(os.path.join(REPO_ROOT, "experiments", "tt", "reference.json")))["apps"]["E"]
    f0 = stress.flow(cfg, 0)
    assert f0["minimum_hz"] == pytest.approx(tt["minimum_hz"]) and f0["clock_hz"] == 449152000
    assert f0["response_bound"]["cycles"] == tt["runs"]["XH"]["response_bound"]["cycles"]
    assert f0["schedule_tolerance"]["sigma_cycles"] == abl["skew"]["sigma_cycles"] == 53
    # every reservation of the schedule with the bound holds the bound on top of the default occupancy
    o0 = {r["flow"]: r["occupancy"] for r in f0["schedule"]}
    assert all(r["occupancy"] == o0[r["flow"]] + 3147 for r in f["schedule"])


def test_stored_tables_match_the_generator():
    cfg = _cfg()
    for name, t in cfg["tables"].items():
        text = stress.table_text(cfg, name)
        assert open(stress.table_path(cfg, name)).read() == text, name
        assert f" * Skew bound: {t['skew_bound_cycles']} cycles" in text
        assert f"w_NI = {router.NI_WAIT_CYCLES + t['skew_bound_cycles']} cycles" in text
        assert all(f"#if F_CPU == {f}" in text or f"#elif F_CPU == {f}" in text for f in t["clocks_hz"])


def test_table_without_a_bound_is_the_table_of_the_tree():
    cfg = _cfg()
    cfg["tables"]["none"] = {"skew_bound_cycles": 0, "clocks_hz": [449152000, 500000000], "file": "x"}
    body = lambda text: text[text.index("#if F_CPU"):]
    assert body(stress.table_text(cfg, "none")) == body(open(os.path.join(APP_DIR, "weird_a_tt.h")).read())


# ------------------------------------------------------------ options of simulate.sh (stub tools)

def _stub_repo(tmp_path):
    repo = tmp_path / "repo"
    e = repo / "experiments" / "exp23"
    (e / "rtl").mkdir(parents=True)
    for f in ("source_info.sh", "simulate.sh", "build_sw.sh", "VERSION"):
        shutil.copy2(os.path.join(REPO_ROOT, "experiments", "exp23", f), e / f)
    mc = repo / "pkt-sim" / "manycore_modelsim"
    mc.mkdir(parents=True)
    (mc / "sim.do").write_text("vlog x\nvsim work.manycore_top\nrun 1000ms\n")
    app = repo / "pkt-sim" / "software" / "ucx-os" / "app"
    app.mkdir(parents=True)
    (repo / "pkt-sim" / "software" / "hfrisc-software").mkdir()
    for f in ("weird_a.sim", "weird_a.c", "weird_a_tt.h"):
        shutil.copy2(os.path.join(APP_DIR, f), app / f)
    b = tmp_path / "bin"
    b.mkdir()
    log = tmp_path / "make.log"
    for name, body in {"vsim": 'echo "Questa stub"\n', "riscv64-elf-gcc": 'echo "gcc stub"\n',
                       "make": f'echo "$@" >> {log}\n'}.items():
        p = b / name
        p.write_text("#!/bin/sh\n" + body)
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    env = {k: v for k, v in os.environ.items() if k not in ("RELEASE_SHIFT", "EXEC_SEED", "TT_TABLE", "VSIM_OPTS")}
    return repo, {**env, "PATH": f"{b}:{os.environ['PATH']}"}, log


def _simulate(tmp_path, **extra):
    repo, env, log = _stub_repo(tmp_path)
    r = subprocess.run(["bash", str(repo / "experiments" / "exp23" / "simulate.sh"), str(tmp_path / "o"), "1000"],
                       capture_output=True, text=True, env={**env, "F_CLK": "449152000", **extra})
    out = tmp_path / "o"
    return r, (out / "RUN_INFO").read_text() if (out / "RUN_INFO").exists() else "", log, out


def test_simulate_defaults_have_no_stress_line(tmp_path):
    r, info, log, out = _simulate(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "-gWARMUP_CYCLES=1347456 " in (out / "pkt-sim" / "manycore_modelsim" / "run.do").read_text()
    assert not re.search(r"release_shift|exec_seed|tt_table|skew_bound|vsim_opts", info)
    assert "UCX_EXEC_SEED" not in log.read_text() and "CC=" not in log.read_text()
    tree = os.path.join(APP_DIR, "weird_a_tt.h")
    assert (out / "pkt-sim" / "software" / "ucx-os" / "app" / "weird_a_tt.h").read_text() == open(tree).read()


def test_simulate_stress_options(tmp_path):
    cfg = _cfg()
    env, sim_ns = stress.simulate_env(cfg, "S4")
    assert sim_ns == 21000000 and env["F_CLK"] == "449152000" and env["RELEASE_SHIFT"] == "356"
    assert env["VSIM_OPTS"] == "+PE_START_0=1049 +PE_START_1=2098 +PE_START_2=3147" and env["EXEC_SEED"] == "4"
    r, info, log, out = _simulate(tmp_path, **env)
    assert r.returncode == 0, r.stdout + r.stderr
    do = (out / "pkt-sim" / "manycore_modelsim" / "run.do").read_text()
    assert "-gWARMUP_CYCLES=1347812 " in do and do.count("+PE_START_") == 3
    assert "warmup_cycles=1347812\nrelease_shift_cycles=356\nexec_seed=4\ntt_table=weird_a_tt_skew3147.h " in info
    assert "\nskew_bound_cycles=3147\n" in info and "costs=max_csv_static costs_file=weird_a.json" in info
    assert "CC=riscv64-elf-gcc -DUCX_EXEC_SEED=4" in log.read_text()
    assert ((out / "pkt-sim" / "software" / "ucx-os" / "app" / "weird_a_tt.h").read_text()
            == open(stress.table_path(cfg, "skew3147")).read())
    p = stress.run_parameters(str(out / "RUN_INFO"))
    assert p == {"skew_bound_cycles": 3147, "pe_start_cycles": {0: 1049, 1: 2098, 2: 3147},
                 "release_shift_cycles": 356, "exec_seed": 4, "table": "weird_a_tt_skew3147.h"}


def test_simulate_rejects_a_seed_without_the_variant(tmp_path):
    repo, env, _ = _stub_repo(tmp_path)
    app = repo / "pkt-sim" / "software" / "ucx-os" / "app" / "plain.c"
    app.write_text("int app_main(void) { return 1; }\n")
    r = subprocess.run(["bash", str(repo / "experiments" / "exp23" / "simulate.sh"), str(tmp_path / "o"), "1000",
                        "plain"], capture_output=True, text=True, env={**env, "EXEC_SEED": "1"})
    assert r.returncode == 2 and "no UCX_EXEC_SEED variant" in r.stderr


# ------------------------------------------------------------ ticks of a PE whose timer starts later

def test_ticks_of_each_pe_on_its_own_residue(tmp_path):
    """Two PEs whose ticks are 100 cycles apart, each with one compare
    interrupt per tick: every PE gets its ticks and its compare lines."""
    lines = []
    for k in range(1, 6):
        for pe, off in (("0-0", 0), ("1-0", 100)):
            lines.append(f"TIMER t={2 * (1000 * k + off)} pe={pe} cyc={1000 * k + off}")
            if k > 1:
                lines.append(f"TIMER t={2 * (1000 * k + off + 300)} pe={pe} cyc={1000 * k + off + 300}")
    log = tmp_path / "events.txt"
    log.write_text("\n".join(lines) + "\n")
    ev = cputime.kernel_events(str(log), False, 1000)
    for pe, off in (("0-0", 0), ("1-0", 100)):
        assert ev[pe]["tick"] == [2 * (1000 * k + off) for k in range(1, 6)]
        assert ev[pe]["compare"] == [2 * (1000 * k + off + 300) for k in range(2, 6)]


# ------------------------------------------------------------ stored runs

STORED = [r for r in ("S1b", "S2b", "S4") if os.path.exists(os.path.join(EXP, "logs", r + ".events.txt"))]


@pytest.mark.parametrize("run", STORED)
def test_stored_run_reproduces_the_reference(run, tmp_path):
    cfg = _cfg()
    ref = json.load(open(os.path.join(EXP, "reference.json")))["runs"][run]
    got = stress.analyze(cfg, run, os.path.join(EXP, "logs", run + ".events.txt"), str(tmp_path))
    assert cputime._close(json.loads(json.dumps(got)), ref)
    p = cfg["runs"][run]
    rel = got["checks"]["release_handler"]
    assert got["tick_skew_cycles"] == max(p.get("pe_start_cycles", [0])) - min(p.get("pe_start_cycles", [0]))
    assert rel["lead_min_cycles"] == (cfg["baseline"]["lead_cycles"] + min(p.get("pe_start_cycles", [0]))
                                      - p.get("release_shift_cycles", 0))


def test_reference_lists_every_run_and_check():
    cfg = _cfg()
    ref = json.load(open(os.path.join(EXP, "reference.json")))
    assert sorted(ref["runs"]) == sorted(cfg["runs"]) and sorted(ref["flow"]) == sorted(str(b) for b in cfg["bounds"])
    for name, s in ref["runs"].items():
        assert sorted(s["checks"]) == sorted(stress.CHECKS), name
        assert s["passed"] == (not s["failed"]) == all(c["pass"] for c in s["checks"].values()), name
        assert all("first_failure" in s["checks"][k] for k in s["failed"]), name
