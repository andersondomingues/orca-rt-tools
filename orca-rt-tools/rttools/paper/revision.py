"""Analysis-only results over every application of the paper
(experiments/revision): the ablation of the terms of the flow and the
event-triggered baseline on the STR2RTS applications, the minimum frequency
against the end-to-end deadline, and the run time of the flow. No RTL.

    python -m rttools.paper.revision run --config <config.json> --out <dir> [--part ablation|deadline]
           [--jobs N] [--only APP ...] [--resume]
    python -m rttools.paper.revision timing --config <config.json> --out <dir> [--jobs N] [--only NAME ...]
           [--repeats N]
    python -m rttools.paper.revision check <dir>/metrics.json <reference.json>

Ablation (`run --part ablation`). Model of each STR2RTS application: the
model of the runs at the clock of the flow of its image (experiments/str2rts/
rtl, static_costs.py and pilot.sh with IMAGE_FLOW=1; the model of
experiments/tt): the CSV and the .map of apps/str2rts/<app>, the mesh of its
conversion, t(v) = max(CSV, static t(v) of the image) and the handler terms
and budgets of that image (rtl/<app>/costs_file.json and
costs_file.handlers.json), and the defaults of rttools (w_h = 20, the network
interface of each PE as a resource with w_NI in the occupancy, deadline of a
packet at the tick of its reader). The search of each variant is the function
that experiments/ablation calls (rttools.paper.ablation: setting, minimum,
_single, event_triggered_at, event_triggered_jitter, beta_of_runs):

| Variant | Model |
|---|---|
| flow, no_wh, no_wni, no_handlers, links_only, schedule_windows, no_wni_schedule_windows | SETTINGS of rttools.paper.ablation |
| no_wh_schedule_windows | schedule_windows with w_h = 0 (the removal of w_h under the handler windows of the link schedule, for the term that sets that clock) |
| event_triggered | event-triggered injection, earliest release of a packet at the start of its phase (fraction 0) |
| event_triggered_b100 | event-triggered injection, every job executes for exactly t(v) (fraction 1) |
| event_triggered_runs | event-triggered injection with the fraction of each source task in the stored run of the application at the clock of the flow (rtl/<app>/image-flow/tt_jobs.csv, ablation.beta_of_runs) |

The variant `flow` runs first for every application and must return the
stored f_CPU and f_search of the flow of the image (rtl/<app>/static.json,
flow_image) to the last digit; the other variants run only for the
applications that reproduce them ("reproduces_stored").

Term that sets a clock (rttools.paper.str2rts.setter, the rule of
experiments/str2rts, with the tolerance of the search, 5 kHz): "cpu" when the
clock is f_CPU; otherwise the terms whose removal alone lowers it, the
largest drop first ("handlers", "w_ni", "w_h"); "handlers, w_ni and w_h
together" when only the removal of the three lowers it; "links" when no
removal lowers it. For the clock of the flow the removals are no_handlers,
no_wni, no_wh and links_only; for the clock with the handler windows of the
link schedule they are no_handlers, no_wni_schedule_windows,
no_wh_schedule_windows and links_only (without the handler charge the
windows play no part). "windows_test" of each row: for each variant with the
handler windows, the candidates that reach the windows test and those whose
link schedule leaves a packet without a start (a packet released after its
deadline), which the windows cannot accept (revision.placed_windows).

Deadline sweep (`run --part deadline`): for the single-period applications of
the config (models of experiments/tt), the minimum frequency with the
end-to-end deadline D of every task set to each value from n(v_last) T to
(n(v_last) + 1) T, and R_bound at that frequency (the steps of
ablation.deadline_sweep, with the attempts of the search). A search without
a feasible frequency reports the attempts and the highest frequency tried.
The sweep limits the doublings of the first frequency (`max_doublings` of
the config, 8: 500 MHz to 128 GHz): AGS lists the candidate instants of a
packet at a fixed step in cycles (search3.candidates), so the memory of an
attempt grows with the frequency, about 5 GB at 5.2e14 Hz for application E,
and the 32 doublings of the default (2.1e18 Hz) do not fit in memory.

Timing (`timing`): wall time of the flow per application, measured as
rttools.paper.ttflow.timing does (time.perf_counter around the steps, median
of `repeats` runs, 5): steps 1 to 6 (reading the files, ORT/GCM and the
Spiral Mapping on the task graph, search.minimum_frequency) or steps 3 to 6
(mapping file) for the application of the general phase model of
experiments/tt. STR2RTS: the clustering and the mapping take the costs of the
CSV, the costs of the mapping that the image was built from; the result must
be the stored .map ("map_matches_stored"). Engine-control workloads
(experiments/automotive): the generation of the workload is outside the
timed steps; the timed steps are the mapping, the packet terms, the CSV
written and read back, and the search with the chain constraints and the
handler charge (the steps of automotive.run up to the minimum frequency).
`--jobs N` measures N applications at a time, each process on its own
physical core; the default is one at a time, and each row of timing.json
records it ("at_a_time"). With `--only`, the rows of the other names of an
earlier timing.json of the same machine stay.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import multiprocessing
import os
import platform
import statistics
import sys
import tempfile
import time
from decimal import Decimal

from rttools.modules.frequency import search
from rttools.modules.io import appparser, nocparser
from rttools.modules.mapping import mapfile, spiral
from rttools.paper import ablation, cputime, str2rts, ttflow
from rttools.paper.frequency import search_config
from rttools.tui.model import network as tnet

SETTINGS = dict(ablation.SETTINGS)
SETTINGS["no_wh_schedule_windows"] = {"wait": 0, "ni": "tt", "handlers": True, "schedule_windows": True}

# event-triggered variants: fraction of F(u) at which a packet is released at the earliest (None: phase start)
EVENT_TRIGGERED = {"event_triggered": None, "event_triggered_b100": 1.0}
RUN_FRACTION = "event_triggered_runs"
FLOW = "flow"

FLOW_REMOVALS = {"flow": "flow", "no_handlers": "no_handlers", "no_wni": "no_wni", "no_wh": "no_wh",
                 "links_only": "links_only"}
WINDOW_REMOVALS = {"flow": "schedule_windows", "no_handlers": "no_handlers", "no_wni": "no_wni_schedule_windows",
                   "no_wh": "no_wh_schedule_windows", "links_only": "links_only"}


def load_config(path):
    with open(path) as f:
        cfg = json.load(f)
    cfg["_base"] = os.path.dirname(os.path.abspath(path))
    return cfg


def _rel(cfg, path):
    return os.path.normpath(os.path.join(cfg["_base"], path))


# ------------------------------------------------------------ STR2RTS applications

def str2rts_apps(cfg, only=None):
    """{name: application of rttools.paper.ablation ("kind", "csv", "map",
    "arch", "costs", "f0_hz", "period_s") plus "mesh", "handlers_file",
    "stored" (static.json) and "jobs" (tt_jobs.csv of the stored run)} for
    the applications of the STR2RTS config, in its order."""
    s = cfg["str2rts"]
    with open(_rel(cfg, s["config"])) as f:
        suite = json.load(f)
    out = {}
    for entry in str2rts.selected(suite, only):
        name = entry["name"]
        d = str2rts.app_dir_name(name)
        base = os.path.join(_rel(cfg, s["apps"]), suite["dir"], d)
        with open(os.path.join(base, "conversion.json")) as f:
            conv = json.load(f)
        rtl = os.path.join(_rel(cfg, s["rtl"]), d)
        costs = os.path.join(rtl, s["costs"])
        out[name] = {"kind": "single", "csv": os.path.join(base, conv["files"]["csv"]),
                     "map": os.path.join(base, conv["files"]["map"]),
                     "arch": os.path.join(_rel(cfg, s["arch"]), conv["arch"]), "costs": costs,
                     "f0_hz": cfg["f0_hz"], "period_s": conv["period_s"], "mesh": conv["mesh"],
                     "handlers_file": costs[:-5] + ".handlers.json", "stored": os.path.join(rtl, s["stored"]),
                     "jobs": os.path.join(rtl, s["jobs"])}
    return out


def variants(cfg):
    names = list(cfg["ablation"]["settings"]) + list(cfg["ablation"]["event_triggered"])
    return names + ([RUN_FRACTION] if cfg["ablation"].get("run_fraction") else [])


@contextlib.contextmanager
def placed_windows():
    """search.schedule_windows_fit only for a link schedule that places every
    packet. AGS leaves a packet released after its deadline without a start
    (the candidate is not feasible: the packet is in the skip list), and the
    function of rttools.modules.frequency.search then takes the minimum of an
    empty list when the handlers fit with the windows of the other packets;
    the candidates of experiments/ablation never reach it with such a
    schedule. Yields the count of the candidates that reach the windows test
    (a link schedule whose handlers do not fit with the windows [F(u), a])
    and of those with a packet without a start."""
    fit = search.schedule_windows_fit
    count = {"candidates": 0, "with_unplaced_packet": 0}

    def guarded(instance, noc, mapping, problem, sched):
        count["candidates"] += 1
        if sched is not None and any(all(row[i] is None for row in sched) for i in range(len(problem["packets"]))):
            count["with_unplaced_packet"] += 1
            return False
        return fit(instance, noc, mapping, problem, sched)
    search.schedule_windows_fit = guarded
    try:
        yield count
    finally:
        search.schedule_windows_fit = fit


def variant(a, name):
    """Minimum frequency of one variant of application `a`: {"f_cpu_hz",
    "minimum_hz"}; the run fraction adds the keys of ablation.beta_of_runs
    and a variant with the handler windows of the link schedule adds
    "windows_test" (the counts of placed_windows)."""
    if name in SETTINGS:
        with ablation.setting(SETTINGS[name]), placed_windows() as count:
            res = ablation.minimum(a)
        if SETTINGS[name].get("schedule_windows"):
            res["windows_test"] = dict(count)
        return res
    extra = {}
    if name == RUN_FRACTION:
        extra = ablation.beta_of_runs(a, {"-": os.path.basename(a["jobs"])}, os.path.dirname(a["jobs"]))
        fn = ablation.event_triggered_jitter(extra["per_task"])
    else:
        beta = EVENT_TRIGGERED[name]
        fn = ablation.event_triggered_at if beta is None else ablation.event_triggered_jitter(beta)
    with ablation.setting(SETTINGS[FLOW]):
        et = ablation._single(a, schedule=fn)
    return dict(extra, f_cpu_hz=et["f_cpu_hz"], minimum_hz=et["frequency_hz"])


def _job_path(out_dir, name, var):
    return os.path.join(out_dir, "jobs", f"{str2rts.app_dir_name(name)}.{var}.json")


def _job(args):
    cfg, out_dir, name, var, resume = args
    path = _job_path(out_dir, name, var)
    if resume and os.path.exists(path):
        with open(path) as f:
            return name, var, json.load(f)
    a = str2rts_apps(cfg, [name])[name]
    t0 = time.time()
    res = {"result": variant(a, var)}
    res["wall_s"] = round(time.time() - t0, 2)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(res, f, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)
    return name, var, res


def _pool(work, jobs, report):
    out = {}
    if jobs > 1:
        # one process per variant: no state of an earlier search in the next one
        with multiprocessing.get_context("fork").Pool(jobs, maxtasksperchild=1) as pool:
            for name, var, res in pool.imap_unordered(_job, work, chunksize=1):
                out[(name, var)] = res
                report(name, var, res)
    else:
        for w in work:
            name, var, res = _job(w)
            out[(name, var)] = res
            report(name, var, res)
    return out


def describe(a):
    """Size of the model of one application: tasks, flows, flows between
    PEs and the handler terms of its image."""
    g, _, _, entries, _ = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
    with open(a["handlers_file"]) as f:
        h = json.load(f)
    return dict(sizes(g, entries), mesh=a["mesh"], period_ms=a["period_s"] * 1e3,
                handlers={"inject": h["inject"], "receive": h["receive"]})


def sizes(g, entries):
    node = {t: str(e["node"]) for e in entries for t in e["tasks"]}
    lab = {n: str(d.get("label", n)) for n, d in g.nodes(data=True)}
    pe = lambda n: node.get(n, node.get(lab[n]))
    return {"tasks": g.number_of_nodes(), "flows": g.number_of_edges(),
            "flows_between_pes": sum(1 for u, v in g.edges() if pe(u) != pe(v))}


def classify(vs, tolerance):
    """Term that sets the clock of the flow and the clock with the handler
    windows of the link schedule (str2rts.setter on the removals of each)."""
    out = {}
    for key, removals in (("flow", FLOW_REMOVALS), ("schedule_windows", WINDOW_REMOVALS)):
        label, drops = str2rts.setter({k: vs[v] for k, v in removals.items() if v in vs}, tolerance)
        out[key] = {"sets_clock": label, "drop_hz": drops}
    return out


def ablation_run(cfg, out_dir, jobs=1, only=None, resume=False):
    apps = str2rts_apps(cfg, only)
    log = lambda name, var, res: print(
        f"{name} {var}: " + ("none" if res["result"]["minimum_hz"] is None
                             else f"{res['result']['minimum_hz'] / 1e6:.3f} MHz") + f" ({res['wall_s']} s)", flush=True)
    first = _pool([(cfg, out_dir, n, FLOW, resume) for n in apps], jobs, log)
    rows, good = {}, []
    for name, a in apps.items():
        with open(a["stored"]) as f:
            st = json.load(f)["flow_image"]
        r = first[(name, FLOW)]["result"]
        ok = r["minimum_hz"] == st["f_search_hz"] and r["f_cpu_hz"] == st["f_cpu_hz"]
        rows[name] = dict(describe(a), stored={"f_cpu_hz": st["f_cpu_hz"], "f_search_hz": st["f_search_hz"]},
                          reproduces_stored=ok, f_cpu_hz=r["f_cpu_hz"], variants={FLOW: r["minimum_hz"]})
        if ok:
            good.append(name)
        else:
            print(f"{name}: the flow returns f_CPU {r['f_cpu_hz']!r} and f_search {r['minimum_hz']!r}; stored "
                  f"{st['f_cpu_hz']!r} and {st['f_search_hz']!r}: the other variants are not run", flush=True)
    # the longest searches first (wall time of the flow of each application)
    good.sort(key=lambda n: -first[(n, FLOW)]["wall_s"])
    rest = [v for v in variants(cfg) if v != FLOW]
    done = _pool([(cfg, out_dir, n, v, resume) for v in rest for n in good], jobs, log)
    tol = search_config(cfg["f0_hz"])["scaling_tolerance"]
    wall = {n: {FLOW: first[(n, FLOW)]["wall_s"]} for n in apps}
    for (name, var), res in done.items():
        r = res["result"]
        rows[name]["variants"][var] = r["minimum_hz"]
        wall[name][var] = res["wall_s"]
        if var == RUN_FRACTION:
            rows[name]["run_fraction"] = {k: r[k] for k in ("beta", "task", "sources", "per_task")}
        if "windows_test" in r:
            rows[name].setdefault("windows_test", {})[var] = r["windows_test"]
    for name in good:
        row = rows[name]
        vs = {v: {"minimum_hz": f, "f_cpu_hz": row["f_cpu_hz"]} for v, f in row["variants"].items()}
        row["sets"] = classify(vs, tol)
        flow = row["variants"][FLOW]
        row["event_triggered_over_flow"] = {v: (row["variants"][v] / flow if row["variants"].get(v) else None)
                                            for v in list(EVENT_TRIGGERED) + [RUN_FRACTION] if v in row["variants"]}
    out = {"model": {"header_wait_cycles": 20, "ni": "tt", "costs": "max(CSV, static t(v) of the image)",
                     "f0_hz": cfg["f0_hz"], "tolerance_hz": tol, "variants": variants(cfg)},
           "apps": rows, "summary": ablation_summary(rows)}
    with open(os.path.join(out_dir, "ablation_wall.json"), "w") as f:
        json.dump(wall, f, indent=1, sort_keys=True)
    return out


def ablation_summary(rows):
    good = {n: r for n, r in rows.items() if r.get("sets")}
    out = {"applications": len(rows), "reproduce_stored": len(good)}
    for key in ("flow", "schedule_windows"):
        count = {}
        for r in good.values():
            label = str(r["sets"][key]["sets_clock"])
            count[label] = count.get(label, 0) + 1
        out["sets_clock_" + key] = count
    ratio = {}
    for v in list(EVENT_TRIGGERED) + [RUN_FRACTION]:
        xs = {n: r["event_triggered_over_flow"].get(v) for n, r in good.items()}
        xs = {n: x for n, x in xs.items() if x is not None}
        if xs:
            lo, hi = min(xs, key=xs.get), max(xs, key=xs.get)
            ratio[v] = {"min": xs[lo], "min_app": lo, "max": xs[hi], "max_app": hi, "applications": len(xs),
                        "below_flow": sum(1 for x in xs.values() if x < 1)}
    out["event_triggered_over_flow"] = ratio
    return out


ABLATION_COLUMNS = [("flow", "Flow"), ("no_wh", "No w_h"), ("no_wni", "No w_NI"), ("no_handlers", "No handlers"),
                    ("links_only", "None of the three"), ("schedule_windows", "Handler windows"),
                    ("no_wni_schedule_windows", "Handler windows, no w_NI"),
                    ("no_wh_schedule_windows", "Handler windows, no w_h"), ("event_triggered", "ET fraction 0"),
                    ("event_triggered_b100", "ET fraction 1"), (RUN_FRACTION, "ET run fraction")]


def _mhz(v):
    return "-" if v is None else f"{v / 1e6:.3f}"


def ablation_table(m, out_dir):
    cols = [(k, t) for k, t in ABLATION_COLUMNS if k in m["model"]["variants"]]
    head = (["Application", "Mesh", "Tasks", "f_CPU"] + [t for _, t in cols]
            + ["Flow set by", "Handler windows set by", "ET 0 / flow", "ET 1 / flow", "ET run / flow", "Run fraction"])
    lines = []
    for name, r in m["apps"].items():
        e = r.get("event_triggered_over_flow", {})
        ratio = lambda k: "-" if e.get(k) is None else f"{e[k]:.3f}"
        s = r.get("sets", {})
        lines.append([name, r["mesh"], str(r["tasks"]), _mhz(r["f_cpu_hz"])]
                     + [_mhz(r["variants"].get(k)) for k, _ in cols]
                     + [str((s.get("flow") or {}).get("sets_clock", "not run")),
                        str((s.get("schedule_windows") or {}).get("sets_clock", "not run")),
                        ratio("event_triggered"), ratio("event_triggered_b100"), ratio(RUN_FRACTION),
                        f"{r['run_fraction']['beta']:.3f}" if "run_fraction" in r else "-"])
    with open(os.path.join(out_dir, "table_ablation.md"), "w") as f:
        f.write("Frequencies in MHz.\n\n| " + " | ".join(head) + " |\n|" + "---|" * len(head) + "\n")
        for row in lines:
            f.write("| " + " | ".join(row) + " |\n")
    with open(os.path.join(out_dir, "table_ablation.csv"), "w") as f:
        f.write(",".join(h.replace(",", ";") for h in head) + "\n")
        for row in lines:
            f.write(",".join(c.replace(",", ";") for c in row) + "\n")


# ------------------------------------------------------------ deadline sweep

def deadline_sweep(a, deadlines_ms, max_doublings):
    """Minimum frequency of a single-period application with the
    end-to-end deadline D of every task at each value (decimal texts, ms),
    as ablation.deadline_sweep, with the attempts of each search and at
    most `max_doublings` doublings of the first frequency."""
    out = {}
    sc = dict(search_config(a["f0_hz"]), max_doublings=max_doublings)
    for text in deadlines_ms:
        d = float(Decimal(text) / 1000)
        g, appname, noc, entries, _ = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
        g.graph["task_deadlines"] = {str(dd.get("label", n)): repr(d) for n, dd in g.nodes(data=True)}
        tried = []
        with tnet.quiet():
            f = search.minimum_frequency(g, noc, entries, appname, sc,
                                         on_attempt=lambda at, ok: tried.append((at["frequency"], ok)))
        row = {"deadline_ms": d * 1e3, "minimum_hz": f["frequency_hz"], "f_cpu_hz": f["f_cpu_hz"],
               "attempts": len(tried), "highest_tried_hz": max(x for x, _ in tried),
               "feasible_attempts": sum(1 for _, ok in tried if ok)}
        if f["frequency_hz"] is not None:
            with tnet.quiet():
                m = ttflow.phase_model(g, noc, entries, f["frequency_hz"])
            row["response_bound_ms"] = m["response_bound"]["ms"]
            row["response_bound_cycles"] = m["response_bound"]["cycles"]
            row["deadline_cycles"] = int(d * f["frequency_hz"])
        out[f"{d * 1e3:.3f}"] = row
    return out


def deadline_run(cfg):
    own = cfg["deadline"]
    tt = ttflow.load_config(_rel(cfg, own["include"]))
    with open(_rel(cfg, own["stored"])) as f:
        stored = json.load(f)["apps"]
    out = {"apps": {}}
    for name, spec in own["apps"].items():
        a = tt["apps"][name]
        with ablation.setting(SETTINGS[FLOW]):
            g, appname, noc, entries, _ = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
            with tnet.quiet():
                base = search.minimum_frequency(g, noc, entries, appname, search_config(a["f0_hz"]))
                m = ttflow.phase_model(g, noc, entries, base["frequency_hz"])
            sweep = deadline_sweep(a, spec["deadlines_ms"], own["max_doublings"])
        n_last, T = m["response_bound"]["phase"], a["period_s"]
        ds = sorted(r["deadline_ms"] for r in sweep.values())
        same = {}
        for key, ref in stored[name].get("deadline_sweep", {}).items():
            if key in sweep:
                same[key] = {"stored_hz": ref["minimum_hz"], "minimum_hz": sweep[key]["minimum_hz"],
                             "equal": ref["minimum_hz"] == sweep[key]["minimum_hz"]
                             and ref.get("response_bound_ms") == sweep[key].get("response_bound_ms")}
        out["apps"][name] = {
            "paper_name": spec["paper_name"], "period_ms": T * 1e3, "phase_last": n_last,
            "v_last": m["response_bound"]["task"], "f_cpu_hz": base["f_cpu_hz"],
            "csv_deadline": {"minimum_hz": base["frequency_hz"], "response_bound_ms": m["response_bound"]["ms"],
                             "equals_stored_flow": base["frequency_hz"] == stored[name]["flow"]["minimum_hz"]},
            "sweep_from_n_T": abs(ds[0] - n_last * T * 1e3) < 1e-9,
            "sweep_to_n_plus_1_T": abs(ds[-1] - (n_last + 1) * T * 1e3) < 1e-9,
            "first_frequency_hz": a["f0_hz"], "max_doublings": own["max_doublings"],
            "stored_points": same, "sweep": sweep}
    return out


def deadline_table(m, out_dir):
    with open(os.path.join(out_dir, "table_deadline.md"), "w") as f:
        for name, r in m["apps"].items():
            f.write(f"{r['paper_name']} ({name}): T = {r['period_ms']:g} ms, n(v_last) = {r['phase_last']}, "
                    f"f_CPU = {_mhz(r['f_cpu_hz'])} MHz\n\n")
            f.write("| D (ms) | Clock (MHz) | R_bound (ms) | Attempts | Highest frequency tried (Hz) |\n|---|---|---|---|---|\n")
            for key, row in sorted(r["sweep"].items(), key=lambda kv: kv[1]["deadline_ms"]):
                ok = row["minimum_hz"] is not None
                f.write(f"| {key} | {_mhz(row['minimum_hz']) if ok else 'infeasible'} | "
                        + (f"{row['response_bound_ms']:.4f}" if ok else "-")
                        + f" | {row['attempts']} | {row['highest_tried_hz']:.6g} |\n")
            f.write("\n")


# ------------------------------------------------------------ run and check

PARTS = ("ablation", "deadline")


def run(cfg_path, out_dir, part=None, jobs=1, only=None, resume=False):
    cfg = load_config(cfg_path)
    os.makedirs(out_dir, exist_ok=True)
    for p in PARTS if part is None else (part,):
        res = ablation_run(cfg, out_dir, jobs, only, resume) if p == "ablation" else deadline_run(cfg)
        with open(os.path.join(out_dir, p + ".json"), "w") as f:
            json.dump(res, f, indent=1, sort_keys=True)
    out = {"_doc": "rttools.paper.revision run --config " + os.path.basename(cfg_path)}
    for p in PARTS:
        path = os.path.join(out_dir, p + ".json")
        if os.path.exists(path):
            with open(path) as f:
                out[p] = json.load(f)
    with open(os.path.join(out_dir, "metrics.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    if "ablation" in out:
        ablation_table(out["ablation"], out_dir)
    if "deadline" in out:
        deadline_table(out["deadline"], out_dir)
    return out


def summary_lines(m):
    lines = []
    for name, r in m.get("ablation", {}).get("apps", {}).items():
        if not r["reproduces_stored"]:
            lines.append(f"{name}: flow {_mhz(r['variants'][FLOW])} MHz differs from the stored "
                         f"{_mhz(r['stored']['f_search_hz'])} MHz")
            continue
        lines.append(f"{name}: f_CPU {_mhz(r['f_cpu_hz'])}; "
                     + ", ".join(f"{k} {_mhz(v)}" for k, v in r["variants"].items())
                     + f" MHz; flow set by {r['sets']['flow']['sets_clock']}, handler windows by "
                     + str(r["sets"]["schedule_windows"]["sets_clock"]))
    s = m.get("ablation", {}).get("summary")
    if s:
        lines.append("summary: " + json.dumps(s, sort_keys=True))
    for name, r in m.get("deadline", {}).get("apps", {}).items():
        lines.append(f"{r['paper_name']}: " + "; ".join(
            f"D {k} ms: " + (f"{_mhz(v['minimum_hz'])} MHz, R_bound {v['response_bound_ms']:.4f} ms"
                             if v["minimum_hz"] is not None
                             else f"infeasible ({v['attempts']} attempts up to {v['highest_tried_hz']:.3g} Hz)")
            for k, v in sorted(r["sweep"].items(), key=lambda kv: kv[1]["deadline_ms"])))
    return lines


# ------------------------------------------------------------ timing

def _mesh(noc):
    xs = [int(d["X"]) for _, d in noc.nodes(data=True)]
    ys = [int(d["Y"]) for _, d in noc.nodes(data=True)]
    return max(xs) + 1, max(ys) + 1


def flow_of_files(a, steps, mapping_costs="graph"):
    """The steps of ttflow.timing on the files of one application: steps 1
    to 6 (the mapping from ORT/GCM and the Spiral Mapping) or 3 to 6 (the
    mapping file). mapping_costs "csv": the clustering takes the costs of
    the CSV instead of the costs of the rule max. Returns (graph, entries of
    the search, result of search.minimum_frequency)."""
    g, appname, noc, entries, costs = ttflow.load_app(a["csv"], a["map"], a["arch"], a["costs"])
    if steps == "1-6":
        tasks, edges = spiral.from_networkx(g)
        if mapping_costs == "csv":
            tasks = [(n, costs["tasks"][str(g.nodes[n].get("label", n))]["csv"]) for n, _ in tasks]
        width, height = _mesh(noc)
        res = spiral.map_application(tasks, edges, width, height)
        entries = mapfile.from_dict(res["mapping"])
    with tnet.quiet():
        freq = search.minimum_frequency(g, noc, entries, appname, search_config(a["f0_hz"]))
    return g, entries, freq


def flow_of_workload(app, wcfg, base, tmp):
    """The steps of automotive.run from the generated workload `app` to
    the minimum frequency."""
    from rttools.paper import automotive
    mres = automotive.mapping(app, wcfg)
    app = automotive.with_packet_terms(app, wcfg, mres["mapping"])
    csv_path = os.path.join(tmp, "automotive.csv")
    with open(csv_path, "w") as fh:
        fh.write(automotive.csv_text(app, wcfg, mres["mapping"], order="period"))
    with tnet.quiet():
        g, name = appparser.loadFromFile(csv_path)
        noc = nocparser.loadFromFile(os.path.join(base, wcfg["arch"]))
    entries = mapfile.from_dict(mres["mapping"])
    g.graph["chain_constraints"] = [(c["tasks"], c["constraint_ms"] / 1000) for c in app["chains"]]
    automotive.set_handlers(g, app, wcfg)
    with tnet.quiet():
        freq = search.minimum_frequency(g, noc, entries, name, search_config(wcfg["f0_hz"]))
    return g, entries, freq


def timing_items(cfg):
    """[(name, spec)] of the applications to time, in the order of the
    config: spec {"kind": "files" | "workload", ...}."""
    t = cfg["timing"]
    tt = ttflow.load_config(_rel(cfg, t["tt"]))
    items = []
    for paper, key in t["tt_apps"].items():
        items.append((paper, {"kind": "files", "app": tt["apps"][key], "steps": t["steps"].get(key, "1-6"),
                              "mapping_costs": "graph", "model": key}))
    for name, a in str2rts_apps(cfg).items():
        items.append((name, {"kind": "files", "app": a, "steps": "1-6", "mapping_costs": "csv", "model": name}))
    w = t["workloads"]
    for seed in w["seeds"]:
        items.append((w["paper_name"] + "-%d" % seed, {"kind": "workload", "config": _rel(cfg, w["config"]),
                                                       "seed": seed, "steps": "1-6"}))
    return items


def time_item(args):
    name, spec, repeats = args
    times = []
    if spec["kind"] == "files":
        a = spec["app"]
        for _ in range(repeats):
            t0 = time.perf_counter()
            g, entries, freq = flow_of_files(a, spec["steps"], spec["mapping_costs"])
            times.append(time.perf_counter() - t0)
        place = lambda es: {t: str(e["node"]) for e in es for t in e["tasks"]}
        same = place(entries) == place(mapfile.read(a["map"]))
        extra = {"model": spec["model"], "mapping_costs": spec["mapping_costs"] if spec["steps"] == "1-6" else None,
                 "map_matches_stored": same}
    else:
        from rttools.paper import automotive
        with open(spec["config"]) as f:
            wcfg = json.load(f)
        wcfg["seed"] = spec["seed"]
        app = automotive.generate(wcfg)
        with tempfile.TemporaryDirectory() as tmp:
            for _ in range(repeats):
                t0 = time.perf_counter()
                g, entries, freq = flow_of_workload(app, wcfg, os.path.dirname(spec["config"]), tmp)
                times.append(time.perf_counter() - t0)
        extra = {"model": "seed %d" % spec["seed"]}
    row = dict(extra, steps=spec["steps"], seconds=times, seconds_median=statistics.median(times),
               minimum_hz=freq["frequency_hz"], f_cpu_hz=freq["f_cpu_hz"], **sizes(g, entries))
    return name, row


def physical_cores():
    """One logical CPU per physical core among the CPUs of this process."""
    if not hasattr(os, "sched_getaffinity"):
        return []
    seen, out = set(), []
    for cpu in sorted(os.sched_getaffinity(0)):
        try:
            with open(f"/sys/devices/system/cpu/cpu{cpu}/topology/core_id") as f:
                core = f.read().strip()
            with open(f"/sys/devices/system/cpu/cpu{cpu}/topology/physical_package_id") as f:
                core = f.read().strip() + ":" + core
        except OSError:
            core = str(cpu)
        if core not in seen:
            seen.add(core)
            out.append(cpu)
    return out


def _pin(queue):
    cpu = queue.get()
    if cpu is not None:
        os.sched_setaffinity(0, {cpu})


def timing(cfg_path, out_dir, jobs=1, only=None, repeats=None):
    cfg = load_config(cfg_path)
    repeats = repeats or cfg["timing"]["repeats"]
    items = [(n, s) for n, s in timing_items(cfg) if not only or n in only]
    out = {"_doc": "rttools.paper.revision timing --config " + os.path.basename(cfg_path),
           "cpu": ttflow._cpu_model(), "python": platform.python_version(), "repeats": repeats, "apps": {}}
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "timing.json")
    if only and os.path.exists(path):
        # a run of some names keeps the rows of the others
        with open(path) as fh:
            old = json.load(fh)
        if (old["cpu"], old["python"], old["repeats"]) != (out["cpu"], out["python"], out["repeats"]):
            raise SystemExit(f"{path} comes from another machine, interpreter or number of repeats")
        out["apps"] = old["apps"]

    def save(name, row):
        out["apps"][name] = dict(row, at_a_time=jobs)
        print(f"{name}: steps {row['steps']}, {row['tasks']} tasks, {row['flows']} flows, median "
              f"{row['seconds_median']:.3f} s (min {min(row['seconds']):.3f}, max {max(row['seconds']):.3f}), "
              f"{_mhz(row['minimum_hz'])} MHz", flush=True)
        with open(path, "w") as fh:
            json.dump(out, fh, indent=1, sort_keys=True)

    work = [(n, s, repeats) for n, s in items]
    if jobs > 1:
        cores = physical_cores()
        if len(cores) < jobs:
            raise SystemExit(f"--jobs {jobs}: {len(cores)} physical cores available")
        ctx = multiprocessing.get_context("fork")
        queue = ctx.Queue()
        for cpu in cores[:jobs]:
            queue.put(cpu)
        with ctx.Pool(jobs, initializer=_pin, initargs=(queue,)) as pool:
            for name, row in pool.imap_unordered(time_item, work, chunksize=1):
                save(name, row)
    else:
        for w in work:
            save(*time_item(w))
    order = [n for n, _ in timing_items(cfg)]
    out["apps"] = {n: out["apps"][n] for n in order if n in out["apps"]}
    with open(path, "w") as fh:
        json.dump(out, fh, indent=1, sort_keys=True)
    return out


def main(argv=None):
    p = argparse.ArgumentParser(prog="rttools.paper.revision", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--config", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--part", choices=PARTS, default=None)
    r.add_argument("--jobs", type=int, default=1)
    r.add_argument("--only", nargs="*", default=None, help="STR2RTS applications of the ablation")
    r.add_argument("--resume", action="store_true", help="keep the finished variants of <out>/jobs")
    t = sub.add_parser("timing")
    t.add_argument("--config", required=True)
    t.add_argument("--out", required=True)
    t.add_argument("--jobs", type=int, default=1)
    t.add_argument("--only", nargs="*", default=None)
    t.add_argument("--repeats", type=int, default=None)
    c = sub.add_parser("check")
    c.add_argument("metrics")
    c.add_argument("reference")
    a = p.parse_args(argv)
    if a.cmd == "run":
        for line in summary_lines(run(a.config, a.out, a.part, a.jobs, a.only, a.resume)):
            print(line)
        return 0
    if a.cmd == "timing":
        timing(a.config, a.out, a.jobs, a.only, a.repeats)
        return 0
    return 0 if cputime.check(a.metrics, a.reference) else 1


if __name__ == "__main__":
    sys.exit(main())
