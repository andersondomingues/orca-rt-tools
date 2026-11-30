#!/usr/bin/env python3
"""Draws, for each single-period application simulated in RTL, one picture with three panels:
(i) the mapping of its tasks on the mesh, (ii) its task graph, and (iii) the phase diagram of one
iteration (the sequence of each PE in each phase and the packets between PEs).

Usage: python3 gen_app_phases.py <repository> <out dir> [<application> ...]
       (from the repository root: python3 experiments/figures/applications/gen_app_phases.py . <out dir>)

Sources, all in the repository: experiments/tt/reference.json (S(v), F(v), n(v) of APP-SYN, APP-SYN-W
and APP-CAR-V), experiments/exp23/reference_XH.json, experiments/wcet/reference_W7.json and
experiments/car-v-rtl/reference_XCV.json (their flows and injection instants), and
experiments/str2rts/rtl/app-*/image-flow/metrics.json with the manifest of each STR2RTS run.
Each picture is a standalone TikZ document <out dir>/phases-<application>.tex of the text width of the paper,
with the mapping and the task graph on the left and the phase diagram on the right:
compile it once with pdflatex and include the PDF. Graphviz (dot) gives the layout of each graph.
"""
import csv
import glob
import json
import math
import os
import subprocess
import sys

REPO, OUT = sys.argv[1], sys.argv[2]
ONLY = set(sys.argv[3:])

PALETTE = ["4E79A7", "F28E2B", "59A14F", "E15759", "B07AA1", "76B7B2", "EDC948", "9C755F",
           "FF9DA7", "BAB0AC", "1F77B4", "D37295", "8CD17D", "499894", "F1CE63", "79706E"]
W_NI, W_H = 15169, 20
PAGE_W, LEFT_W, MAP_H, GAP, H = 17.02, 5.3, 2.5, 0.4, 5.5


def occupancy(nbytes, src, dst):
    hops = abs(src[0] - dst[0]) + abs(src[1] - dst[1])
    flits = math.ceil(nbytes / 4) + 3
    return 6 * (hops + 1) + flits + 1 + W_H * (hops + 1) + W_NI


def xy(label):
    x, y = label.split("-")
    return int(x), int(y)


def load_rtlapp(name, m, mesh, tasks=None, starts=None):
    """An application from a run in the format of rttools.paper.rtlapp."""
    model = m["model"]
    if tasks is None:
        tasks = {t: {"pe": xy(v["pe"]), "start": v["start"], "finish": v["finish"], "phase": v["phase"]}
                 for t, v in m["model_tasks"].items()}
    if starts is None:
        starts = {int(k): v for k, v in m["link_schedule"]["starts"].items()}
    edges, flows = [], []
    for f in m["packets"]["flows"]:
        edges.append((f["source"], f["target"]))
        if not f["local"]:
            flows.append({"src": f["source"], "dst": f["target"], "s": starts[int(f["flow"])],
                          "o": occupancy(f["bytes"], xy(f["src_pe"]), xy(f["dst_pe"]))})
    rb = model["response_bound"]
    return {"name": name, "mesh": mesh, "P": model["period_cycles"], "clock": model["clock_hz"],
            "D": model["deadline"]["cycles"], "rb": rb["cycles"], "tasks": tasks, "edges": edges, "flows": flows}


def tt_tasks(app, run, mesh):
    r = json.load(open(f"{REPO}/experiments/tt/reference.json"))["apps"][app]["runs"][run]
    return r, {t: {"pe": (int(v["pe"]) % mesh[0], int(v["pe"]) // mesh[0]), "start": v["start"],
                   "finish": v["finish"], "phase": v["phase"]} for t, v in r["tasks"].items()}


def load_syn(name, run, tt, deadline_s):
    """APP-SYN and APP-SYN-W: the task graph of apps/synthetic-app-e and the flows of the run."""
    mesh = (2, 2)
    r, tasks = tt_tasks("E" if name == "APP-SYN" else "WCET-E", run, mesh)
    rows = list(csv.reader(open(f"{REPO}/apps/synthetic-app-e/synthetic-app-e.csv", encoding="utf-8")))
    a = next(i for i, x in enumerate(rows) if x and x[0] == "Flow")
    edges, nbytes = [], {}
    for x in rows[a + 1:]:
        if not x or not x[0].isdigit():
            break
        edges.append((x[4], x[5]))
        nbytes[(x[4], x[5])] = int(x[2])
    remote = [e for e in edges if tasks[e[0]]["pe"] != tasks[e[1]]["pe"]]
    occ = {e: occupancy(nbytes[e], tasks[e[0]]["pe"], tasks[e[1]]["pe"]) for e in remote}
    flows = []
    for f in tt["flows"]:  # the PE labels of this file differ between runs, so the occupancy identifies the edge
        match = [e for e in remote if occ[e] == f["occupancy"]]
        assert len(match) == 1 and len(f["s"]) == 1, (f["flow"], match)
        flows.append({"src": match[0][0], "dst": match[0][1], "s": f["s"][0], "o": f["occupancy"]})
    assert len(flows) == sum(tasks[a]["pe"] != tasks[b]["pe"] for a, b in edges)
    P = r["period_cycles"]
    return {"name": name, "mesh": mesh, "P": P, "clock": r["clock_hz"], "D": round(deadline_s * r["clock_hz"]),
            "rb": r["response_bound"]["cycles"], "tasks": tasks, "edges": edges, "flows": flows}


def load_all():
    apps = []
    x = json.load(open(f"{REPO}/experiments/exp23/reference_XH.json"))
    apps.append(load_syn("APP-SYN", "XH", x["tt"], x["response_bound"]["deadline_ms"] / 1e3))
    w = json.load(open(f"{REPO}/experiments/wcet/reference_W7.json"))["rtlapp"]
    apps.append(load_syn("APP-SYN-W", "W7", w["tt"], w["model"]["deadline"]["s"]))
    c = json.load(open(f"{REPO}/experiments/car-v-rtl/reference_XCV.json"))
    _, tasks = tt_tasks("CAR-V", "XCV", (4, 4))
    apps.append(load_rtlapp("APP-CAR-V", c, (4, 4), tasks))
    for d in sorted(glob.glob(f"{REPO}/experiments/str2rts/rtl/app-*")):
        m = json.load(open(f"{d}/image-flow/metrics.json"))
        man = json.load(open(f"{d}/{m['inputs']['manifest']}"))
        apps.append(load_rtlapp("APP-" + os.path.basename(d)[4:].upper(), m, tuple(man["mesh"])))
    return apps


def layout(tasks, edges):
    index = {name: i for i, name in enumerate(tasks)}
    dot = ["digraph g {", "rankdir=LR; nodesep=0.08; ranksep=0.25;", "node [shape=point, width=0.05];", "edge [arrowhead=none];"]
    dot += [f"n{i};" for i in range(len(tasks))]
    dot += [f"n{index[a]} -> n{index[b]};" for a, b in edges]
    dot.append("}")
    plain = subprocess.run(["dot", "-Tplain"], input="\n".join(dot), capture_output=True, text=True, check=True).stdout
    pos = {}
    for line in plain.splitlines():
        p = line.split()
        if p[0] == "node":
            pos[int(p[1][1:])] = (float(p[2]), float(p[3]))
    return [pos[i] for i in range(len(tasks))]


def snake(points, rows):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    width = (x1 - x0) / rows or 1.0
    height = (y1 - y0) + 0.6
    out = []
    for x, y in points:
        r = min(rows - 1, int((x - x0) / width))
        local = (x - x0) - r * width
        if r % 2:
            local = width - local
        out.append((local, (y - y0) + (rows - 1 - r) * height))
    return out


def fit(points, w, h):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    sx = w / (x1 - x0) if x1 > x0 else 0.0
    sy = h / (y1 - y0) if y1 > y0 else 0.0
    return [((x - x0) * sx if sx else w / 2, (y - y0) * sy if sy else h / 2) for x, y in points]


def draw(app):
    X, Y = app["mesh"]
    tasks, P = app["tasks"], app["P"]
    color = lambda pe: f"pe{(pe[1] * X + pe[0]) % 16}"
    ms = lambda c: f"{c / app['clock'] * 1e3:.3f}"
    L = [f"% {app['name']}: mapping, task graph and phase diagram of one iteration. Written by gen_app_phases.py.",
         f"% {len(tasks)} tasks, {len(app['edges'])} edges, {len(app['flows'])} flows between PEs, mesh {X}x{Y}, clock {app['clock']} Hz,",
         f"% P = {P} cycles, R_bound = {app['rb']} cycles, D = {app['D']} cycles.",
         "\\documentclass{article}",
         f"\\usepackage[paperwidth={PAGE_W:.2f}cm,paperheight={H + 0.75:.2f}cm,margin=0.02cm]{{geometry}}",
         "\\usepackage{tikz}", "\\usetikzlibrary{arrows.meta}", "\\pagestyle{empty}\\setlength{\\parindent}{0pt}",
         "\\usepackage[T1]{fontenc}", "\\usepackage{mathptmx}"]
    L += [f"\\definecolor{{pe{i}}}{{HTML}}{{{c}}}" for i, c in enumerate(PALETTE)]
    L += ["\\definecolor{cGray}{HTML}{7F7F7F}", "\\definecolor{cD}{HTML}{C00000}", "\\begin{document}",
          "\\noindent\\begin{tikzpicture}[x=1cm, y=1cm]",
          "  \\tikzset{sn/.style={circle, inner sep=0pt, minimum size=#1, draw=black!70, line width=0.2pt}, se/.style={cGray!70, line width=0.3pt},",
          "    tx/.style={font=\\fontsize{7}{8}\\selectfont, inner sep=0.5pt}, ts/.style={font=\\fontsize{6}{6.6}\\selectfont, inner sep=0.3pt},",
          "    pcap/.style={font=\\fontsize{8}{9}\\selectfont, anchor=north, inner sep=1.5pt},",
          "    pk/.style={-{Stealth[length=1.3mm, width=1.0mm]}, black, line width=0.35pt}}",
          f"  \\path[use as bounding box] (0,-0.62) rectangle ({PAGE_W - 0.06:.2f},{H + 0.06:.2f});"]

    # ---- (i) mapping, at the top of the left column, with the parameters of the run beside it
    side = min(MAP_H / X, MAP_H / Y)
    mx, my = 0.32, H - side * Y - 0.02
    per_pe = {}
    for t, v in tasks.items():
        per_pe.setdefault(v["pe"], []).append(t)
    letters = all(len(t) == 1 for t in tasks)
    counted = False
    for y in range(Y):
        for x in range(X):
            names = sorted(per_pe.get((x, y), []), key=lambda t: tasks[t]["start"])
            fill = f"{color((x, y))}!45" if names else "white"
            L.append(f"  \\draw[black!60, line width=0.3pt, fill={fill}] ({mx + x * side:.3f},{my + y * side:.3f}) rectangle ++({side:.3f},{side:.3f});")
            if names:
                if letters:
                    style, text = "tx", "".join(names)
                elif len(names) <= 2 and side > 0.6:
                    style, text = "ts", "\\\\".join(names)
                else:
                    style, text, counted = "tx", str(len(names)), True
                L.append(f"  \\node[{style}, align=center] at ({mx + (x + 0.5) * side:.3f},{my + (y + 0.5) * side:.3f}) {{{text}}};")
    for x in range(X):
        L.append(f"  \\node[tx, anchor=north] at ({mx + (x + 0.5) * side:.3f},{my - 0.04:.3f}) {{{x}}};")
    for y in range(Y):
        L.append(f"  \\node[tx, anchor=east] at ({mx - 0.05:.3f},{my + (y + 0.5) * side:.3f}) {{{y}}};")
    L.append(f"  \\node[pcap] at ({mx + side * X / 2:.2f},{my - 0.3:.2f}) {{(i) Mapping{' (tasks per PE)' if counted else ''}}};")
    info = [f"$f$ = {app['clock'] / 1e6:.3f}\\,MHz", f"$T$ = {P / app['clock'] * 1e3:.4g}\\,ms",
            f"$R_{{\\mathrm{{bound}}}}$ = {ms(app['rb'])}\\,ms", f"$D$ = {app['D'] / app['clock'] * 1e3:.4g}\\,ms",
            f"{len(app['flows'])} packets between", "PEs per iteration"]
    for i, text in enumerate(info):
        L.append(f"  \\node[tx, anchor=north west] at ({mx + side * X + 0.2:.3f},{H - 0.05 - 0.36 * i:.3f}) {{{text}}};")

    # ---- (ii) task graph, below the mapping
    gtop = my - 0.82
    names = list(tasks)
    pts = layout(names, app["edges"])
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    aspect = (max(xs) - min(xs) + 0.2) / (max(ys) - min(ys) + 0.2)
    rows = 1
    while len(names) >= 20 and aspect / (rows * rows) > 2.4 and rows < 9:
        rows += 1
    if rows > 1:
        pts = snake(pts, rows)
    pts = fit(pts, LEFT_W - 0.36, gtop - 0.36)
    index = {n: i for i, n in enumerate(names)}
    L.append(f"  \\draw[black!25, line width=0.3pt, rounded corners=1pt] (0,0) rectangle ({LEFT_W:.2f},{gtop:.2f});")
    for a, b in app["edges"]:
        pa, pb = pts[index[a]], pts[index[b]]
        L.append(f"  \\draw[se] ({0.18 + pa[0]:.3f},{0.18 + pa[1]:.3f}) -- ({0.18 + pb[0]:.3f},{0.18 + pb[1]:.3f});")
    size = "3.4pt" if len(names) <= 30 else ("2.6pt" if len(names) <= 60 else ("1.9pt" if len(names) <= 150 else "1.4pt"))
    for n, (x, y) in zip(names, pts):
        L.append(f"  \\node[sn={size}, fill={color(tasks[n]['pe'])}] at ({0.18 + x:.3f},{0.18 + y:.3f}) {{}};")
    L.append(f"  \\node[pcap] at ({LEFT_W / 2:.2f},-0.12) {{(ii) Task graph ({len(names)} tasks, {len(app['edges'])} edges)}};")

    # ---- (iii) phase diagram, on the right, over the whole height
    px = LEFT_W + GAP + 0.62
    pw = PAGE_W - 0.1 - px
    last = max(v["phase"] for v in tasks.values())
    K = last + 1
    show_d = app["D"] / P <= K + 1.0
    span = max(K, app["D"] / P if show_d else K) * 1.0
    ux = pw / span
    pes = sorted(per_pe, key=lambda pe: (pe[1], pe[0]))
    top = H - 0.32
    rh = min(0.62, (top - 0.05) / len(pes))
    row = {pe: top - (i + 0.5) * rh for i, pe in enumerate(pes)}
    for k in range(int(math.floor(span)) + 1):
        L.append(f"  \\draw[black!35, densely dashed, line width=0.25pt] ({px + k * ux:.3f},{top + 0.02:.3f}) -- ({px + k * ux:.3f},{top - len(pes) * rh - 0.02:.3f});")
    for k in range(K):
        L.append(f"  \\node[tx, anchor=south] at ({px + (k + 0.5) * ux:.3f},{top + 0.03:.3f}) {{{'phase ' if K <= 8 else ''}{k}}};")
    for pe in pes:
        L.append(f"  \\node[tx, anchor=east] at ({px - 0.05:.3f},{row[pe]:.3f}) {{({pe[0]},{pe[1]})}};")
        s0 = min(tasks[t]["start"] for t in per_pe[pe])
        f1 = max(tasks[t]["finish"] for t in per_pe[pe])
        for k in range(int(math.ceil(span))):
            xa, xb = px + (k + s0 / P) * ux, min(px + (k + f1 / P) * ux, px + pw)
            if xb > xa:
                L.append(f"  \\fill[black!10] ({xa:.3f},{row[pe] - 0.36 * rh:.3f}) rectangle ({xb:.3f},{row[pe] + 0.36 * rh:.3f});")
        for t in per_pe[pe]:
            v = tasks[t]
            xa, xb = px + (v["phase"] + v["start"] / P) * ux, px + (v["phase"] + v["finish"] / P) * ux
            xb = max(xb, xa + 0.05)  # a task shorter than the line width stays visible
            L.append(f"  \\draw[black!70, line width=0.15pt, fill={color(pe)}] ({xa:.3f},{row[pe] - 0.36 * rh:.3f}) rectangle ({xb:.3f},{row[pe] + 0.36 * rh:.3f});")
            if len(tasks) <= 30 and xb - xa > 0.13 * len(t) + 0.1 and 0.72 * rh > 0.22:
                L.append(f"  \\node[tx, text=white, font=\\fontsize{{7}}{{8}}\\bfseries\\selectfont] at ({(xa + xb) / 2:.3f},{row[pe]:.3f}) {{{t}}};")
    for f in app["flows"]:
        u, v = tasks[f["src"]], tasks[f["dst"]]
        xa = px + (u["phase"] + f["s"] / P) * ux
        xb = px + (u["phase"] + (f["s"] + f["o"]) / P) * ux
        down = row[v["pe"]] < row[u["pe"]]
        ya = row[u["pe"]] - (0.36 * rh if down else -0.36 * rh)
        yb = row[v["pe"]] + (0.36 * rh if down else -0.36 * rh)
        L.append(f"  \\draw[pk] ({xa:.3f},{ya:.3f}) -- ({xb:.3f},{yb:.3f});")
    bottom = top - len(pes) * rh - 0.02
    L.append(f"  \\draw[black!60, line width=0.3pt] ({px:.3f},{bottom:.3f}) -- ({px + pw:.3f},{bottom:.3f});")
    xr = px + app["rb"] / P * ux
    L.append(f"  \\draw[black, line width=0.7pt] ({xr:.3f},{bottom - 0.02:.3f}) -- ({xr:.3f},{top + 0.02:.3f});")
    if show_d:
        xd = px + app["D"] / P * ux
        L.append(f"  \\draw[cD, line width=0.9pt] ({xd:.3f},{bottom - 0.02:.3f}) -- ({xd:.3f},{top + 0.02:.3f});")
    L.append(f"  \\node[pcap] at ({px + pw / 2:.2f},{min(-0.12, bottom - 0.08):.2f}) {{(iii) Phases of one iteration, from its release}};")
    L += ["\\end{tikzpicture}", "\\end{document}"]
    return "\n".join(L) + "\n"


os.makedirs(OUT, exist_ok=True)
summary = []
for app in load_all():
    if ONLY and app["name"] not in ONLY:
        continue
    path = f"{OUT}/phases-{app['name'][4:].lower()}.tex"
    open(path, "w", encoding="utf-8").write(draw(app))
    summary.append({"name": app["name"], "tasks": len(app["tasks"]), "edges": len(app["edges"]), "flows": len(app["flows"]), "show_d": app["D"] / app["P"] <= max(v["phase"] for v in app["tasks"].values()) + 2.0,
                    "mesh": app["mesh"], "phases": max(v["phase"] for v in app["tasks"].values()) + 1,
                    "P": app["P"], "clock": app["clock"], "rb": app["rb"], "D": app["D"]})
print(json.dumps(summary))
