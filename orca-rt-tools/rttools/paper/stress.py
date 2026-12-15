"""Stress runs of application E on the 2x2 manycore (experiments/stress): RTL
runs in which the tick timers of the PEs start at different cycles, the
release request precedes the tick by another lead, and the jobs execute for
a share of their capacity that changes from job to job; each run against the
bounds of the analysis flow, with the analysis of the stored runs
(rttools.paper.exp23, ttcheck, cputime).

| Parameter of a run | Mechanism | RUN_INFO |
|---|---|---|
| Start offset of each PE (pe_start, cycles) | vsim +PE_START_<k>=<cycles> (pkt-sim/manycore_modelsim/manycore_pe.sv): the CPU and the peripherals of PE k leave reset that many cycles after the platform, so its tick timer starts that many cycles later | vsim_opts |
| Skew bound sigma of the model (table) | injection table of the link schedule of the flow with w_NI + sigma and the receive-handler windows widened by sigma (router.set_skew; rttools.paper.ablation, skew_sweep), TT_TABLE of experiments/exp23/simulate.sh | skew_bound_cycles (line "Skew bound:" of the table) |
| Release shift (release_shift, cycles) | RELEASE_SHIFT of simulate.sh: every release request that many cycles later | release_shift_cycles |
| Seed of the execution times (exec_seed) | EXEC_SEED of simulate.sh: -DUCX_EXEC_SEED of app/weird_a.c | exec_seed |

Lead of a PE: cycles from the release request (cycle warmup_cycles + q P of
the release generator) to the first tick of the PE at or after it.

Checks of a run (metrics.json "checks", each "pass" with the first failing
item otherwise):

| Check | Passes when |
|---|---|
| cpu_estimate | t(V_k) of every PE is at or above its CPU time t_RTL in every window and every phase (rttools.paper.cputime: busy time, measured tick-to-dispatch time and static handler bounds in idle slices) |
| response_bound | the end marker of J of every iteration comes at most R_bound after the tick that applies its release on the PE of the source task |
| response_from_request | the same from the release request (the response of the stored runs counts from the release line, the acknowledgment of the request by the PE of the source task) |
| deadline | the end marker of J comes at most D after the release request |
| packet_deadlines | every packet between PEs ends its reception (handshake of the CPU) by its deadline |
| injection | every packet enters the NoC at or after its instant s and within the injection bound, and the header and receive waits stay within their bounds |
| reception_end | every packet ends its reception by s + o_i, and no two packets overlap at a network interface |
| job_finish | every job ends (ITER end marker) at or before F(v) after the tick of its phase on its PE |
| enqueue | every packet between PEs is enqueued at or before its instant s |
| release_handler | on every PE, every release request is acknowledged (the last action of the release handler) before the first tick at or after the request, the phases are one tick apart, the lead of every PE is above the floor of the config and premise (ii) holds for the link schedule with the lead of every PE (rttools.paper.ttflow.premise_release) |
| phase_conformance | rttools.paper.phasecheck: no task twice in a phase, no early execution, no phase above t(V_k) |
| monitor | the packet monitor reports no error |

With a skew bound in the RUN_INFO the model of the analysis is the model of
the table: o_i = L0 + w_h (m + 1) + w_NI + sigma and the handler windows
widened by sigma (skew_model).

    python -m rttools.paper.stress flow --config experiments/stress/config.json --out <dir>
    python -m rttools.paper.stress tables --config experiments/stress/config.json [--check]
    python -m rttools.paper.stress simulate --config experiments/stress/config.json --run <name> --out <dir>
    python -m rttools.paper.stress analyze --config experiments/stress/config.json --run <name> --log <events.txt> --out <dir>
    python -m rttools.paper.stress summary --config experiments/stress/config.json --results <dir> --out <file.json>
    python -m rttools.paper.stress check <summary.json> experiments/stress/reference.json
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter

from rttools.modules.routing import router
from rttools.paper import cputime, exp23, ttcheck, ttflow

# ------------------------------------------------------------ execution times (app/weird_a.c, UCX_EXEC_SEED)

EXEC_LEVELS = 31
EXEC_TAPS = (0x12, 0x14, 0x17, 0x1B, 0x1D, 0x1E)     # primitive polynomials of degree 5, right-shift Galois form
EXEC_TASKS = "ABCDEFGHIJ"
SLEEP_LOOP_CYCLES = 10                                # one iteration of the loop of ucx_sleep (lw, addi, sw, bne)


def exec_step(state, taps):
    """One step of the 5-bit Galois LFSR of weird_a.c (EXEC_STEP)."""
    return (state >> 1) ^ (-(state & 1) & taps)


def exec_levels(seed, task, jobs):
    """Level L (1..31) of jobs 1..`jobs` of `task` (letter A to J) in the
    image built with -DUCX_EXEC_SEED=<seed> (EXEC_TAPS, EXEC_INIT)."""
    i = EXEC_TASKS.index(task)
    taps = EXEC_TAPS[(seed + i) % len(EXEC_TAPS)]
    s = 1 + (seed * 7 + i * 11) % EXEC_LEVELS
    out = []
    for _ in range(jobs):
        s = exec_step(s, taps)
        out.append(s)
    return out


def exec_count(workload, level, pay):
    """Iterations of ucx_sleep of a job at `level` (EXEC_N of weird_a.c)."""
    return workload - pay - ((workload // 2) * (EXEC_LEVELS - level)) // (EXEC_LEVELS - 1)


def exec_source(path):
    """({task: TASK_<task>_WORKLOAD}, EXEC_PAY) of app/weird_a.c."""
    text = open(path).read()
    work = {m[1]: int(m[2]) for m in re.finditer(r"^#define TASK_([A-J])_WORKLOAD (\d+)$", text, re.M)}
    pay = int(re.search(r"^#define EXEC_PAY (\d+)$", text, re.M)[1])
    return work, pay


def exec_stats(seed, durations, work, pay, baseline=None):
    """Executed share of the workload of every job of a run with EXEC_SEED.
    `durations`: {task: {k: cycles from the begin marker to the end marker
    of job k}}; `baseline`: the same of a run without the seed. Per task:
    jobs, the smallest and the largest share n / W, the jobs at the top
    level (the whole workload less EXEC_PAY iterations), the distinct levels,
    whether two consecutive jobs ever take the same level, the share of the
    jobs whose time minus 10 n equals the most frequent value (the jobs that
    no handler interrupts: the model of the levels matches the image), and
    the longest job at the top level against the longest job of the
    baseline."""
    out = {}
    for task in EXEC_TASKS:
        ks = sorted(durations.get(task, {}))
        if not ks:
            continue
        levels = exec_levels(seed, task, max(ks))
        n = {k: exec_count(work[task], levels[k - 1], pay) for k in ks}
        rest = Counter(round(durations[task][k] - SLEEP_LOOP_CYCLES * n[k]) for k in ks)
        top = [k for k in ks if levels[k - 1] == EXEC_LEVELS]
        row = {"jobs": len(ks), "workload": work[task],
               "share_min_percent": 100 * min(n.values()) / work[task],
               "share_max_percent": 100 * max(n.values()) / work[task],
               "top_level_jobs": len(top), "levels": len({levels[k - 1] for k in ks}),
               "repeated_level": any(levels[k - 1] == levels[k - 2] for k in ks if k >= 2),
               "uninterrupted_share_percent": 100 * rest.most_common(1)[0][1] / len(ks),
               "time_min_cycles": exp23.exact(min(durations[task].values())),
               "time_max_cycles": exp23.exact(max(durations[task].values())),
               "top_level_time_max_cycles": exp23.exact(max(durations[task][k] for k in top)) if top else None}
        if baseline and baseline.get(task):
            row["baseline_time_max_cycles"] = exp23.exact(max(baseline[task].values()))
            row["baseline_time_min_cycles"] = exp23.exact(min(baseline[task].values()))
        out[task] = row
    return out


# ------------------------------------------------------------ model with a skew bound

@contextlib.contextmanager
def skew_model(bound):
    """The model of the flow with a skew bound sigma between the ticks of
    two PEs, for every selection of the network-interface model tt inside
    the block: w_NI = NI_WAIT_CYCLES + sigma and the receive-handler windows
    widened by sigma (the settings of rttools.paper.ablation, skew_sweep).
    The analysis of a run selects "tt" itself (ttcheck.run_ni, exp23.
    tt_finish, ttcheck.schedule_rows), so the block raises the constant that
    "tt" stands for and restores it."""
    bound = int(bound or 0)
    base = router.NI_WAIT_CYCLES
    prev = router.set_skew(bound)
    router.NI_WAIT_CYCLES = base + bound
    try:
        yield
    finally:
        router.NI_WAIT_CYCLES = base
        router.set_skew(prev)


def load_config(path):
    with open(path) as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    cfg["_base"] = base
    for k, v in cfg["app"].items():
        if isinstance(v, str) and ("/" in v):
            cfg["app"][k] = os.path.normpath(os.path.join(base, v))
    return cfg


def _terms(app):
    with open(app["terms"]) as f:
        return json.load(f)["ni_images"][app["terms_image"]]


def flow(cfg, bound):
    """The analysis flow of the application with the skew bound `bound`:
    f_CPU, f_NoC, the minimum frequency, the clock of a run (exp23.
    flow_clock), and at that clock the period, F(v), R_bound, the link
    schedule and the skew that the schedule tolerates (ablation.
    skew_tolerance: the smallest deadline slack and gap between the
    reservations of two source PEs on one resource)."""
    from rttools.modules.frequency import search
    from rttools.paper import ablation
    from rttools.paper.frequency import search_config
    from rttools.tui.model import network as tnet
    a = cfg["app"]
    with skew_model(bound):
        g, appname, noc, entries, _ = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
        with tnet.quiet():
            f = search.minimum_frequency(g, noc, entries, appname, search_config(a["f0_hz"]))
        clock = exp23.flow_clock(f["frequency_hz"], a["period_s"])["f_clk_hz"]
        rows = ttflow.tt_rows(g, noc, entries, appname, clock)["rows"]
        pm = ttflow.phase_model(g, noc, entries, clock)
        tol = ablation.skew_tolerance(a, clock)
    return {"skew_bound_cycles": int(bound), "w_ni_cycles": router.NI_WAIT_CYCLES + int(bound),
            "f_cpu_hz": f["f_cpu_hz"], "f_noc_hz": f["f_star_hz"], "minimum_hz": f["frequency_hz"], "clock_hz": clock,
            "clock_over_baseline_percent": None, "period_cycles": pm["period_cycles"],
            "response_bound": pm["response_bound"],
            "finish": {t: x["finish"] for t, x in sorted(pm["tasks"].items())},
            "schedule": [{"flow": r["flow"], "source": r["source"], "target": r["target"], "s": r["offset"],
                          "s16": r["s16"], "release": r["release"] - r["phase_start"],
                          "deadline": r["deadline"] - r["phase_start"], "occupancy": r["occupancy"]} for r in rows],
            "schedule_tolerance": {k: tol[k] for k in ("deadline_slack_min", "gap_min", "sigma_cycles")}}


def flows(cfg):
    """flow() of every skew bound of the config ("bounds"), with the clock
    of each against the clock without a bound."""
    out = {str(b): flow(cfg, b) for b in cfg["bounds"]}
    base = out[str(cfg["bounds"][0])]["clock_hz"]
    for r in out.values():
        r["clock_over_baseline_percent"] = 100 * (r["clock_hz"] - base) / base
    return out


SKEW_LINE = (" * Skew bound: {bound} cycles between the ticks of two PEs: w_NI above includes it, and the handlers of a\n"
             " * packet at its target start up to that many cycles before or after its window (rttools.paper.stress)\n")


def table_text(cfg, name):
    """Text of the injection table `name` of the config ("tables": skew
    bound and clocks): the table of rttools.ucxgen tt for the link schedule
    of the flow with the skew bound, with the line "Skew bound:" that
    experiments/exp23/simulate.sh copies to RUN_INFO."""
    from rttools.ucxgen import model, tt
    from rttools.wcet import costs as wcosts
    a, t = cfg["app"], cfg["tables"][name]
    rel = os.path.basename
    clocks = sorted(set(t["clocks_hz"]))
    with skew_model(t["skew_bound_cycles"]):
        g, appname, noc, entries, _ = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
        tables = [tt.single(g, noc, entries, appname, f) for f in clocks]
        _, csv_flows, _ = model.read_csv(a["csv"])
        fl = [{"id": int(f["id"]), "csv_id": int(f["id"]), "source": f["source"], "target": f["target"]}
              for f in csv_flows]
        paths = [a["csv"], a["map"], a["arch"], a["costs"]]
        if os.path.exists(wcosts.handlers_path(a["costs"])):
            paths.append(wcosts.handlers_path(a["costs"]))
        cmd = f"-m rttools.paper.stress tables --config config.json   (table {name})"
        text = tt.header(a["image"], cmd, tt.inputs_comment(paths), tables, fl, "named",
                         costs=f"max(CSV, static) {rel(a['costs'])} sha256 {model.sha256(a['costs'])}")
    text = text.replace("python -m rttools.ucxgen -m rttools.paper.stress", "python -m rttools.paper.stress", 1)
    end = text.index(" */\n")
    return text[:end] + SKEW_LINE.format(bound=int(t["skew_bound_cycles"])) + text[end:]


def table_path(cfg, name):
    return os.path.join(cfg["_base"], cfg["tables"][name]["file"])


# ------------------------------------------------------------ parameters of a run

def run_parameters(info_path):
    """Stress parameters of a run from its RUN_INFO: {"skew_bound_cycles",
    "pe_start_cycles": {node index: cycles}, "release_shift_cycles",
    "exec_seed" (None without one)}."""
    text = open(info_path).read() if info_path and os.path.exists(info_path) else ""
    info = exp23.read_run_info(info_path) if text else {}
    opts = "\n".join(line for line in text.splitlines() if line.startswith("vsim_opts="))
    return {"skew_bound_cycles": int(info.get("skew_bound_cycles", 0)),
            "pe_start_cycles": {int(k): int(v) for k, v in re.findall(r"\+PE_START_(\d+)=(\d+)", opts)},
            "release_shift_cycles": int(info.get("release_shift_cycles", 0)),
            "exec_seed": int(info["exec_seed"]) if "exec_seed" in info else None,
            "table": info.get("tt_table")}


def simulate_env(cfg, name):
    """Environment variables of experiments/exp23/simulate.sh for run
    `name` of the config, and its length in ns."""
    r = cfg["runs"][name]
    env = {"F_CLK": str(r["clock_hz"])}
    if r.get("pe_start_cycles"):
        env["VSIM_OPTS"] = " ".join(f"+PE_START_{k}={d}" for k, d in enumerate(r["pe_start_cycles"]) if d)
    if r.get("release_shift_cycles"):
        env["RELEASE_SHIFT"] = str(r["release_shift_cycles"])
    if r.get("exec_seed") is not None:
        env["EXEC_SEED"] = str(r["exec_seed"])
    if r.get("table"):
        env["TT_TABLE"] = table_path(cfg, r["table"])
    return env, int(r.get("sim_ns", cfg["sim_ns"]))


def simulate(cfg, name, out_dir):
    env, sim_ns = simulate_env(cfg, name)
    sh = os.path.join(cfg["_base"], "..", "exp23", "simulate.sh")
    print(f"{name}: " + " ".join(f"{k}='{v}'" for k, v in sorted(env.items())) + f" simulate.sh {out_dir} {sim_ns}",
          flush=True)
    return subprocess.call(["bash", sh, out_dir, str(sim_ns)], env=dict(os.environ, **env))


# ------------------------------------------------------------ analysis of a run

def _node(label):
    """Node index of a PE label Y-X of the analysis of application E on the 2x2 mesh (y * 2 + x)."""
    y, x = (int(v) for v in label.split("-"))
    return y * 2 + x


def _first(rows, bad, fields):
    for r in rows:
        if bad(r):
            return {k: r.get(k) for k in fields}
    return None


def _read_csv(path):
    if not os.path.exists(path):
        return []

    def num(v):
        if v in ("", None):
            return None
        try:
            return int(v)
        except ValueError:
            try:
                return float(v)
            except ValueError:
                return v
    with open(path) as f:
        return [{k: num(v) for k, v in r.items()} for r in csv.DictReader(f)]


def release_handlers(log_path, tr, clk, info, period, floor):
    """Release requests against the ticks of every PE. Request q rises at
    cycle warmup_cycles + q P of the release generator; a PE acknowledges
    it in its release handler (TRIGGER and TRIGGER-PE lines), and its tick
    hook applies it at the first tick at or after the request. Per PE: the
    lead (first tick at or after a request minus the request), the requests,
    the acknowledgments, the acknowledgments at or after their tick (late),
    the smallest tick minus acknowledgment (margin) and the largest
    acknowledgment minus request."""
    swap = bool(tr.meta.get("swap_xy"))
    _, timers = ttcheck.read(log_path)
    from rttools.tui.model import parsers
    if swap:
        for x in timers:
            x["pe"] = parsers.swap_node(x["pe"])
    ns_raw = 1e-9 / clk.unit.seconds
    edge = getattr(clk, "edge", None) or (lambda t: t)
    cyc = lambda t_ns: clk.cycles(edge(t_ns * ns_raw))
    c0 = ttcheck.cycle_offset(timers, cyc)
    grids = ttcheck.tick_grid(timers, period)
    acks = {pe: sorted(e.get("release", [])) for pe, e in cputime.kernel_events(log_path, swap, period).items()}
    warm = int(info["warmup_cycles"])
    end = clk.cycles(tr.t1) - c0
    out = {}
    for pe, g in sorted(grids.items()):
        ticks, rows = [], []
        q = 0
        while True:
            req = warm + q * period
            tick = ttcheck.release_tick(g, req, period)
            if tick > end:
                break
            ticks.append((req, tick))
            q += 1
        got = [exp23.exact(cyc(t) - c0) for t in acks.get(pe, [])]
        late, margin, latency, first = 0, None, None, None
        for i, (req, tick) in enumerate(ticks):
            if i >= len(got):
                late += 1
                first = first or {"pe": pe, "release": i, "request": req, "tick": tick, "acknowledged": None}
                continue
            a = got[i]
            margin = tick - a if margin is None else min(margin, tick - a)
            latency = a - req if latency is None else max(latency, a - req)
            if not req <= a < tick:
                late += 1
                first = first or {"pe": pe, "release": i, "request": req, "tick": tick, "acknowledged": a}
        lead = ticks[0][1] - ticks[0][0] if ticks else None
        out[pe] = {"node": _node(pe), "tick_residue": g["residue"], "lead_cycles": lead, "requests": len(ticks),
                   "acknowledged": min(len(got), len(ticks)), "late": late, "margin_min_cycles": margin,
                   "acknowledge_latency_max_cycles": latency, "lead_above_floor": lead is not None and lead > floor,
                   "first_late": first}
    return out, c0, grids


def job_times(tr, clk):
    """{task: {k: cycles from the begin marker to the end marker of job k}}."""
    out = {}
    for task, its in exp23.iteration_marks(tr).items():
        for k, it in its.items():
            if it["begin"] is not None and it["end"] is not None:
                out.setdefault(task, {})[k] = clk.cycles(it["end"] - it["begin"])
    return out


def responses(tr, cfg0, clk, c0, grids, warm, period):
    """Response of every complete iteration k (release q = k - 1): the end
    marker of J minus the release request, and minus the tick that applies
    the release on the PE of the source task."""
    marks = exp23.iteration_marks(tr)
    src, j = cfg0["source"], cfg0["join"]["task"]
    g = grids[src["pe"]]
    rows = []
    for k, it in sorted(marks.get(j, {}).items()):
        if it["end"] is None:
            continue
        req = warm + (k - 1) * period
        tick = ttcheck.release_tick(g, req, period)
        e = clk.cycles(it["end"]) - c0
        rows.append({"iteration": k, "from_request": exp23.exact(e - req), "from_tick": exp23.exact(e - tick)})
    return rows


def analyze(cfg, name, log_path, out_dir):
    """Analysis and checks of one run; writes the files of rttools.paper.
    exp23 into out_dir/exp23 and metrics.json ("stress": the result of this
    function) into out_dir, and returns the result."""
    a = cfg["app"]
    info_path = exp23.run_info_path(log_path)
    info = exp23.read_run_info(info_path)
    par = run_parameters(info_path)
    want = cfg["runs"].get(name)
    if want is not None:
        exp = {"skew_bound_cycles": cfg["tables"][want["table"]]["skew_bound_cycles"] if want.get("table") else 0,
               "pe_start_cycles": {k: d for k, d in enumerate(want.get("pe_start_cycles", [])) if d},
               "release_shift_cycles": want.get("release_shift_cycles", 0), "exec_seed": want.get("exec_seed")}
        for k, v in exp.items():
            if par[k] != v:
                raise ValueError(f"run {name}: RUN_INFO has {k} = {par[k]!r}, the config {v!r}")
        if int(info["f_clk_hz"]) != want["clock_hz"]:
            raise ValueError(f"run {name}: RUN_INFO has f_clk_hz = {info['f_clk_hz']}, the config {want['clock_hz']}")
    bound = par["skew_bound_cycles"]
    cfg0 = exp23.load_config(a["exp23_config"])
    sub = os.path.join(out_dir, "exp23")
    os.makedirs(sub, exist_ok=True)
    with skew_model(bound):
        m = exp23.analyze(log_path, cfg0, sub, arch=a["arch"], mapping=a["map"])
        rows = ttcheck.schedule_rows(cfg0["application"], a["map"], a["arch"], int(info["f_clk_hz"]),
                                     costs=ttcheck.costs_of_run(info))["rows"]
    tr, run_cfg, clk, _ = exp23.load_run(log_path, cfg0)
    period = m["parameters"]["release_period_cycles"]
    rb = m["response_bound"]["cycles"]
    deadline = exp23.exact(cfg0["response_deadline_s"] * run_cfg["clock_hz"])
    t = m["tt"]
    rel, c0, grids = release_handlers(log_path, tr, clk, info, period, cfg["premise"]["lead_floor_cycles"])
    terms = _terms(a)
    for pe, r in rel.items():
        p = ttflow.premise_release(rows, r["lead_cycles"], terms)
        r["premise"] = {k: p[k] for k in ("holds", "activity_in_lead_cycles", "violations", "after_request",
                                          "margin_min_cycles", "required_margin_cycles")}
    resp = responses(tr, cfg0, clk, c0, grids, int(info["warmup_cycles"]), period)
    # CPU time of each PE as an interval (rttools.paper.cputime) against t(V_k)
    cpu = cputime.analyze_run({"kind": "exp23", "log": log_path, "exp23_config": a["exp23_config"],
                               "reference": os.path.join(sub, "metrics.json"), "handlers": a["handlers"],
                               "release_isr": a["release_isr"], "rx_isr": a["rx_isr"]}, cfg["_base"])
    packets = _read_csv(os.path.join(sub, "tt_packets.csv"))
    jobs = _read_csv(os.path.join(sub, "tt_jobs.csv"))
    ready = _read_csv(os.path.join(sub, "tt_ready.csv"))
    pk = ("flow", "phase", "src", "dst", "tau", "s", "occupancy", "deadline", "inject_delay", "header_wait",
          "header_wait_bound", "rx_wait",
          "end_wait", "occupancy_used", "arrival", "occupancy_slack", "deadline_slack")
    b = t["bounds"]
    checks = {}

    def put(key, ok, first=None, **values):
        checks[key] = dict({"pass": bool(ok)}, **values)
        if not ok:
            checks[key]["first_failure"] = first

    worst_cpu = min(cpu["pes"].items(), key=lambda x: x[1]["over_window_max_percent"])
    put("cpu_estimate", cpu["every_phase_below_estimate"] and worst_cpu[1]["over_window_max_percent"] >= 0,
        {"pe": worst_cpu[0], "estimated": worst_cpu[1]["estimated"], "window_max": worst_cpu[1]["window_max"],
         "phase_max": worst_cpu[1]["phase_max"]},
        over_t_rtl_percent=cpu["over_mean_percent"], over_measured_percent=cpu["over_measured_percent"],
        phase_max_over_estimate_percent=max(100 * (q["phase_max"] - q["estimated"]) / q["estimated"]
                                            for q in cpu["pes"].values()))
    tick_max = max((r["from_tick"] for r in resp), default=None)
    req_max = max((r["from_request"] for r in resp), default=None)
    put("response_bound", resp and tick_max <= rb, _first(resp, lambda r: r["from_tick"] > rb, ("iteration", "from_tick")),
        max_cycles=tick_max, bound_cycles=rb, slack_cycles=None if tick_max is None else rb - tick_max)
    put("response_from_request", resp and req_max <= rb,
        _first(resp, lambda r: r["from_request"] > rb, ("iteration", "from_request")),
        max_cycles=req_max, bound_cycles=rb, slack_cycles=None if req_max is None else rb - req_max,
        release_line_max_cycles=m["per_iteration"]["responses"]["max_from_release_cycles"])
    put("deadline", resp and req_max <= deadline,
        _first(resp, lambda r: r["from_request"] > deadline, ("iteration", "from_request")),
        max_cycles=req_max, deadline_cycles=deadline, slack_cycles=None if req_max is None else deadline - req_max)
    put("packet_deadlines", t["late"] == 0 and t["unchecked"] == 0,
        _first(packets, lambda r: r["deadline_slack"] is not None and r["deadline_slack"] < 0, pk),
        packets=t["packets"], unchecked=t["unchecked"], late=t["late"], slack_min_cycles=t["deadline_slack_min"])
    inj = ("early", "inject_above_bound", "header_above_bound", "rx_wait_above_bound", "end_wait_above_bound")
    put("injection", all(t[k] == 0 for k in inj),
        _first(packets, lambda r: r["inject_delay"] < 0 or r["inject_delay"] > b["inject"]
               or r["header_wait"] > r["header_wait_bound"] or r["rx_wait"] > b["rx_size"]
               or r["end_wait"] > b["rx_end"], pk),
        inject_delay_min_cycles=t["inject_delay_min"], inject_delay_max_cycles=t["inject_delay_max"],
        header_wait_max_cycles=t["header_wait_max"], rx_wait_max_cycles=t["rx_wait_max"],
        end_wait_max_cycles=t["end_wait_max"], **{k: t[k] for k in inj})
    occ = ("occupancy_above", "latency_above_occupancy", "ni_overlaps")
    put("reception_end", all(t[k] == 0 for k in occ),
        _first(packets, lambda r: r["occupancy_slack"] < 0, pk),
        slack_min_cycles=t["occupancy_slack_min"], **{k: t[k] for k in occ})
    put("job_finish", t["jobs"]["late"] == 0 and t["jobs"]["unchecked"] == 0,
        _first(jobs, lambda r: r["slack"] < 0, ("pe", "task", "j", "q", "bound", "after_tick", "slack")),
        jobs=t["jobs"]["events"], unchecked=t["jobs"]["unchecked"], late=t["jobs"]["late"],
        slack_min_cycles=t["jobs"]["slack_min"])
    put("enqueue", t["ready"]["late"] == 0 and t["ready"]["unchecked"] == 0,
        _first(ready, lambda r: r["slack"] < 0, ("pe", "flow", "n", "q", "bound", "after_tick", "slack")),
        packets=t["ready"]["events"], late=t["ready"]["late"], slack_min_cycles=t["ready"]["slack_min"])
    bad = [r for r in rel.values() if r["late"] or not r["lead_above_floor"] or not r["premise"]["holds"]]
    put("release_handler", not bad and t["phase_ticks_irregular_pes"] == 0
        and t["tick_grid_coverage_min"] >= ttcheck.GRID_MIN_COVERAGE,
        (bad[0]["first_late"] or {"node": bad[0]["node"], "lead_cycles": bad[0]["lead_cycles"],
                                  "premise": bad[0]["premise"]}) if bad else {"phase_ticks_irregular_pes":
                                                                               t["phase_ticks_irregular_pes"]},
        lead_cycles={str(r["node"]): r["lead_cycles"] for r in rel.values()},
        lead_min_cycles=min(r["lead_cycles"] for r in rel.values()),
        lead_max_cycles=max(r["lead_cycles"] for r in rel.values()),
        lead_floor_cycles=cfg["premise"]["lead_floor_cycles"],
        requests=sum(r["requests"] for r in rel.values()), late=sum(r["late"] for r in rel.values()),
        margin_min_cycles=min(r["margin_min_cycles"] for r in rel.values()),
        acknowledge_latency_max_cycles=max(r["acknowledge_latency_max_cycles"] for r in rel.values()),
        premise_holds=all(r["premise"]["holds"] for r in rel.values()))
    pc = m["phase_conformance"]
    put("phase_conformance", pc["conforms"], (pc.get("rows") or [None])[0],
        phases=pc["phases"], jobs=pc["jobs"], phases_with_a_task_twice=pc["phases_with_a_task_twice"],
        early_jobs=pc["early_jobs"], phases_cpu_above=pc["phases_cpu_above"])
    put("monitor", m["monitor"]["errors"] == 0, {k: v for k, v in m["monitor"].items() if v},
        packets_sent=m["monitor"]["send_pkts"], packets_received=m["monitor"]["recv_pkts"])
    out = {"run": name, "log": os.path.basename(log_path), "parameters": par, "clock_hz": int(info["f_clk_hz"]),
           "period_cycles": period, "sim_ns": int(info["sim_ns"]),
           "model": {"skew_bound_cycles": bound, "w_ni_cycles": b["w_ni"], "response_bound_cycles": rb,
                     "response_bound_ms": m["response_bound"]["ms"], "deadline_cycles": deadline},
           "iterations_complete": len(resp), "releases": m["iterations"]["release_to_dispatch_all_releases"]["releases"],
           "tick_skew_cycles": max(r["tick_residue"] for r in rel.values()) - min(r["tick_residue"] for r in rel.values()),
           "release": rel,
           "cpu": {pe: {k: q[k] for k in ("name", "estimated", "measured_mean", "mean", "window_max", "phase_max",
                                           "over_mean_percent", "over_measured_percent")}
                   for pe, q in cpu["pes"].items()},
           "checks": checks, "passed": all(c["pass"] for c in checks.values()),
           "failed": [k for k, c in checks.items() if not c["pass"]]}
    if par["exec_seed"] is not None:
        work, pay = exec_source(a["source"])
        base = None
        if cfg.get("baseline"):
            btr, _, bclk, _ = exp23.load_run(os.path.join(cfg["_base"], cfg["baseline"]["log"]), cfg0)
            base = job_times(btr, bclk)
        ex = exec_stats(par["exec_seed"], job_times(tr, clk), work, pay, base)
        out["execution"] = {"seed": par["exec_seed"], "pay_iterations": pay, "tasks": ex,
                            "share_min_percent": min(r["share_min_percent"] for r in ex.values()),
                            "share_max_percent": max(r["share_max_percent"] for r in ex.values()),
                            "every_task_at_top_level": all(r["top_level_jobs"] >= 1 for r in ex.values()),
                            "every_task_every_level": all(r["levels"] == EXEC_LEVELS for r in ex.values()),
                            "top_level_within_baseline": all(
                                r["top_level_time_max_cycles"] is not None
                                and r["top_level_time_max_cycles"] <= r.get("baseline_time_max_cycles", math.inf)
                                for r in ex.values())}
    with open(os.path.join(out_dir, "metrics.json"), "w") as f:
        json.dump({"_doc": "rttools.paper.stress analyze", "stress": out}, f, indent=1, sort_keys=True)
    return out


CHECKS = ("cpu_estimate", "response_bound", "response_from_request", "deadline", "packet_deadlines", "injection",
          "reception_end", "job_finish", "enqueue", "release_handler", "phase_conformance", "monitor")


def row(s):
    """One line of the table of the runs."""
    c = s["checks"]
    p = s["parameters"]
    offs = ",".join(str(p["pe_start_cycles"].get(k, p["pe_start_cycles"].get(str(k), 0))) for k in range(4))
    cpu = c["cpu_estimate"]["over_t_rtl_percent"]
    res = " ".join(f"{k}={'PASS' if c[k]['pass'] else 'FAIL'}" for k in CHECKS)
    return (f"{s['run']}: clock {s['clock_hz'] / 1e6:.3f} MHz, sigma {s['model']['skew_bound_cycles']}, offsets {offs}, "
            f"leads {c['release_handler']['lead_min_cycles']}..{c['release_handler']['lead_max_cycles']}, seed "
            f"{p['exec_seed']}; iterations {s['iterations_complete']}; response {c['response_bound']['max_cycles']} "
            f"from the tick ({c['response_from_request']['max_cycles']} from the request) of R_bound "
            f"{s['model']['response_bound_cycles']}, D {s['model']['deadline_cycles']}; packet slack "
            f"{c['packet_deadlines']['slack_min_cycles']} (deadline) {c['reception_end']['slack_min_cycles']} (s + o_i); "
            f"job slack {c['job_finish']['slack_min_cycles']}; t(V_k) over t_RTL {cpu['min']:.2f} to {cpu['max']:.2f} %; "
            f"release margin {c['release_handler']['margin_min_cycles']}; {res}")


def summary(cfg, results_dir):
    """{"flow": flows of the bounds, "runs": {name: result of analyze}} of
    the runs of the config whose <results_dir>/<name>/metrics.json exists."""
    out = {"_doc": "rttools.paper.stress summary --config config.json", "flow": flows(cfg), "runs": {}}
    for name in cfg["runs"]:
        path = os.path.join(results_dir, name, "metrics.json")
        if os.path.exists(path):
            with open(path) as f:
                out["runs"][name] = json.load(f)["stress"]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rttools.paper.stress")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("flow", "tables", "simulate", "analyze", "summary", "env"):
        p = sub.add_parser(cmd)
        p.add_argument("--config", required=True)
        if cmd in ("simulate", "analyze", "env"):
            p.add_argument("--run", required=True)
        if cmd in ("flow", "simulate", "analyze", "summary"):
            p.add_argument("--out", required=True)
        if cmd == "analyze":
            p.add_argument("--log", required=True)
        if cmd == "summary":
            p.add_argument("--results", required=True)
        if cmd == "tables":
            p.add_argument("--check", action="store_true")
    c = sub.add_parser("check")
    c.add_argument("metrics")
    c.add_argument("reference")
    args = ap.parse_args(argv)
    if args.cmd == "check":
        return 0 if cputime.check(args.metrics, args.reference) else 1
    cfg = load_config(args.config)
    if args.cmd == "flow":
        res = flows(cfg)
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "flow.json"), "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
        for b, r in res.items():
            print(f"sigma {b}: f_CPU {r['f_cpu_hz'] / 1e6:.3f}, f_NoC {r['f_noc_hz'] / 1e6:.3f}, clock "
                  f"{r['clock_hz'] / 1e6:.3f} MHz ({r['clock_over_baseline_percent']:+.2f} %), R_bound "
                  f"{r['response_bound']['cycles']} cycles ({r['response_bound']['ms']:.4f} ms); the schedule "
                  f"tolerates {r['schedule_tolerance']['sigma_cycles']} cycles beyond the bound")
        return 0
    if args.cmd == "tables":
        bad = 0
        for name in cfg["tables"]:
            text, path = table_text(cfg, name), table_path(cfg, name)
            if args.check:
                same = os.path.exists(path) and open(path).read() == text
                print(f"{name}: " + ("injection table matches" if same else "differs from the generator") + f" ({path})")
                bad += not same
            else:
                with open(path, "w") as f:
                    f.write(text)
                print(f"{name}: skew bound {cfg['tables'][name]['skew_bound_cycles']} cycles -> {path}")
        return 1 if bad else 0
    if args.cmd == "env":
        env, sim_ns = simulate_env(cfg, args.run)
        print(" ".join(f"{k}='{v}'" for k, v in sorted(env.items())) + f" SIM_NS={sim_ns}")
        return 0
    if args.cmd == "simulate":
        return simulate(cfg, args.run, args.out)
    if args.cmd == "analyze":
        s = analyze(cfg, args.run, args.log, args.out)
        print(row(s))
        for k in s["failed"]:
            print(f"  FAIL {k}: {json.dumps(s['checks'][k].get('first_failure'))}")
        return 0
    res = summary(cfg, args.results)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    for s in res["runs"].values():
        print(row(s))
    return 0


if __name__ == "__main__":
    sys.exit(main())
