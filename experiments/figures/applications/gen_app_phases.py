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
import re
import subprocess
import sys

REPO, OUT = sys.argv[1], sys.argv[2]
ONLY = set(sys.argv[3:])

PALETTE = ["4E79A7", "F28E2B", "59A14F", "E15759", "B07AA1", "76B7B2", "EDC948", "9C755F",
           "FF9DA7", "BAB0AC", "1F77B4", "D37295", "8CD17D", "499894", "F1CE63", "79706E"]
W_NI, W_H = 15169, 20
PAGE_W, LEFT_W, MAP_H, GAP, H = 17.02, 5.3, 2.5, 0.4, 6.6
BASE, FOOT = 1.0, 1.45  # room for the time axis under the phase diagram, and for the legend under the picture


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


def short_names(tasks):
    """The label of each task in the picture: the number k of a task named Tk (STR2RTS), otherwise its name."""
    if all(re.fullmatch(r"T\d+", t) for t in tasks):
        return {t: str(int(t[1:])) for t in tasks}, True
    return {t: t for t in tasks}, False


def draw(app):
    X, Y = app["mesh"]
    tasks, P = app["tasks"], app["P"]
    lab, numbered = short_names(tasks)
    named = len(tasks) <= 30  # every task carries its name in the graph and in the phase diagram
    color = lambda pe: f"pe{(pe[1] * X + pe[0]) % 16}"
    ms = lambda c: f"{c / app['clock'] * 1e3:.3f}"
    L = [f"% {app['name']}: mapping, task graph and phase diagram of one iteration. Written by gen_app_phases.py.",
         f"% {len(tasks)} tasks, {len(app['edges'])} edges, {len(app['flows'])} flows between PEs, mesh {X}x{Y}, clock {app['clock']} Hz,",
         f"% P = {P} cycles, R_bound = {app['rb']} cycles, D = {app['D']} cycles.",
         "\\documentclass{article}",
         f"\\usepackage[paperwidth={PAGE_W:.2f}cm,paperheight={H + FOOT + 0.14:.2f}cm,margin=0.02cm]{{geometry}}",
         "\\usepackage{tikz}", "\\usetikzlibrary{arrows.meta}", "\\pagestyle{empty}\\setlength{\\parindent}{0pt}",
         "\\usepackage[T1]{fontenc}", "\\usepackage{mathptmx}"]
    L += [f"\\definecolor{{pe{i}}}{{HTML}}{{{c}}}" for i, c in enumerate(PALETTE)]
    L += ["\\definecolor{cGray}{HTML}{7F7F7F}", "\\definecolor{cD}{HTML}{C00000}", "\\begin{document}",
          "\\noindent\\begin{tikzpicture}[x=1cm, y=1cm]",
          "  \\tikzset{sn/.style={circle, inner sep=0pt, minimum size=#1, draw=black!70, line width=0.2pt},",
          "    en/.style={black!75, line width=0.4pt}, el/.style={cGray!80, line width=0.3pt, densely dashed},",
          "    tx/.style={font=\\fontsize{7}{8}\\selectfont, inner sep=0.5pt}, ts/.style={font=\\fontsize{6}{6.6}\\selectfont, inner sep=0.3pt},",
          "    tl/.style={font=\\fontsize{5.5}{6}\\selectfont, inner sep=0.4pt, text=black!85},",
          "    pcap/.style={font=\\fontsize{8}{9}\\selectfont, anchor=north, inner sep=1.5pt},",
          "    pk/.style={-{Stealth[length=1.3mm, width=1.0mm]}, black, line width=0.35pt}}",
          f"  \\path[use as bounding box] (0,{-FOOT:.2f}) rectangle ({PAGE_W - 0.06:.2f},{H + 0.06:.2f});"]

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
                elif numbered and len(names) <= 6 and side > 0.6:
                    per_line = 2 if len(names) <= 4 else 3
                    style = "ts"
                    text = "\\\\".join(" ".join(lab[n] for n in names[i:i + per_line]) for i in range(0, len(names), per_line))
                elif not numbered and len(names) <= 2 and side > 0.6:
                    style, text = "ts", "\\\\".join(names)
                else:
                    style, text, counted = "tx", f"({len(names)})", True
                L.append(f"  \\node[{style}, align=center] at ({mx + (x + 0.5) * side:.3f},{my + (y + 0.5) * side:.3f}) {{{text}}};")
    for x in range(X):
        L.append(f"  \\node[tx, anchor=north] at ({mx + (x + 0.5) * side:.3f},{my - 0.04:.3f}) {{{x}}};")
    for y in range(Y):
        L.append(f"  \\node[tx, anchor=east] at ({mx - 0.05:.3f},{my + (y + 0.5) * side:.3f}) {{{y}}};")
    L.append(f"  \\node[pcap, anchor=north west] at (0,{my - 0.3:.2f}) {{(i) Mapping: one cluster per PE}};")
    info = [f"$f$ = {app['clock'] / 1e6:.3f}\\,MHz", f"$T$ = {P / app['clock'] * 1e3:.4g}\\,ms",
            f"$R_{{\\mathrm{{bound}}}}$ = {ms(app['rb'])}\\,ms", f"$D$ = {app['D'] / app['clock'] * 1e3:.4g}\\,ms",
            f"{len(app['flows'])} packets between", "PEs per iteration"]
    if counted:
        info.append("($k$): $k$ tasks on the PE")
    for i, text in enumerate(info):
        L.append(f"  \\node[tx, anchor=north west] at ({mx + side * X + 0.2:.3f},{H - 0.05 - 0.36 * i:.3f}) {{{text}}};")

    # ---- (ii) task graph, below the mapping: solid edges cross the NoC, dashed edges stay inside a PE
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
    pad = 0.3 if named else 0.18
    pts = fit(pts, LEFT_W - 2 * pad - (0.25 if named else 0.0), gtop - 2 * pad)
    index = {n: i for i, n in enumerate(names)}
    L.append(f"  \\draw[black!25, line width=0.3pt, rounded corners=1pt] (0,0) rectangle ({LEFT_W:.2f},{gtop:.2f});")
    for a, b in app["edges"]:
        pa, pb = pts[index[a]], pts[index[b]]
        style = "el" if tasks[a]["pe"] == tasks[b]["pe"] else "en"
        L.append(f"  \\draw[{style}] ({pad + pa[0]:.3f},{pad + pa[1]:.3f}) -- ({pad + pb[0]:.3f},{pad + pb[1]:.3f});")
    size = "3.4pt" if len(names) <= 30 else ("2.6pt" if len(names) <= 60 else ("1.9pt" if len(names) <= 150 else "1.4pt"))
    if named:
        # each name sits on a white patch over the edges; a name that would cross the right border of the
        # panel ends at this border, above its dot; the names come before the dots, so that no patch hides a dot
        patch = "tl, fill=white, fill opacity=0.8, text opacity=1"
        for n, (x, y) in zip(names, pts):
            if pad + x + 0.04 + 0.14 * len(lab[n]) > LEFT_W - 0.03:
                L.append(f"  \\node[{patch}, anchor=south east] at ({LEFT_W - 0.05:.3f},{pad + y + 0.07:.3f}) {{{lab[n]}}};")
            else:
                L.append(f"  \\node[{patch}, anchor=south west] at ({pad + x + 0.04:.3f},{pad + y + 0.03:.3f}) {{{lab[n]}}};")
    for n, (x, y) in zip(names, pts):
        L.append(f"  \\node[sn={size}, fill={color(tasks[n]['pe'])}] at ({pad + x:.3f},{pad + y:.3f}) {{}};")
    L.append(f"  \\node[pcap] at ({LEFT_W / 2:.2f},-0.12) {{(ii) Task graph ({len(names)} tasks, {len(app['edges'])} edges)}};")

    # ---- (iii) phase diagram, on the right, over the whole height, with its time axis in ms
    px = LEFT_W + GAP + 0.62
    pw = PAGE_W - 0.1 - px
    last = max(v["phase"] for v in tasks.values())
    K = last + 1
    show_d = app["D"] / P <= K + 1.0
    span = max(K, app["D"] / P if show_d else K) * 1.0
    ux = pw / span
    pes = sorted(per_pe, key=lambda pe: (pe[1], pe[0]))
    top = H - 0.32
    rh = min(0.62, (top - BASE) / len(pes))
    row = {pe: top - (i + 0.5) * rh for i, pe in enumerate(pes)}
    bottom = top - len(pes) * rh - 0.02
    t_ms = P / app["clock"] * 1e3
    every = 1 if span <= 10 else 2
    for k in range(int(math.floor(span)) + 1):
        L.append(f"  \\draw[black!35, densely dashed, line width=0.25pt] ({px + k * ux:.3f},{top + 0.02:.3f}) -- ({px + k * ux:.3f},{bottom:.3f});")
        L.append(f"  \\draw[black!60, line width=0.3pt] ({px + k * ux:.3f},{bottom:.3f}) -- ({px + k * ux:.3f},{bottom - 0.07:.3f});")
        if k % every == 0:
            anchor = "north east" if k * ux > pw - 0.2 else "north"  # the last label stays inside the picture
            L.append(f"  \\node[tx, anchor={anchor}] at ({px + k * ux:.3f},{bottom - 0.09:.3f}) {{{k * t_ms:.4g}}};")
    L.append(f"  \\node[tx, anchor=north] at ({px + pw / 2:.3f},{bottom - 0.38:.3f}) {{time from the release of the iteration (ms)}};")
    for k in range(K):
        L.append(f"  \\node[tx, anchor=south] at ({px + (k + 0.5) * ux:.3f},{top + 0.03:.3f}) {{{'phase ' if K <= 8 else ''}{k}}};")
    for pe in pes:
        L.append(f"  \\node[tx, anchor=east] at ({px - 0.05:.3f},{row[pe]:.3f}) {{PE ({pe[0]},{pe[1]})}};")
        s0 = min(tasks[t]["start"] for t in per_pe[pe])
        f1 = max(tasks[t]["finish"] for t in per_pe[pe])
        for k in range(int(math.ceil(span))):
            xa, xb = px + (k + s0 / P) * ux, min(px + (k + f1 / P) * ux, px + pw)
            if xb > xa:
                L.append(f"  \\fill[black!10] ({xa:.3f},{row[pe] - 0.36 * rh:.3f}) rectangle ({xb:.3f},{row[pe] + 0.36 * rh:.3f});")
    outside = []
    inside = []  # names inside the bars, drawn after the packet arrows so that no arrow crosses a name
    for pe in pes:
        run = []  # short bars in a row of this PE whose names wait for the end of the run
        prev_end = None
        for t in sorted(per_pe[pe], key=lambda t: (tasks[t]["phase"], tasks[t]["start"])):
            v = tasks[t]
            xa, xb = px + (v["phase"] + v["start"] / P) * ux, px + (v["phase"] + v["finish"] / P) * ux
            xb = max(xb, xa + 0.05)  # a task shorter than the line width stays visible
            L.append(f"  \\draw[black!70, line width=0.15pt, fill={color(pe)}] ({xa:.3f},{row[pe] - 0.36 * rh:.3f}) rectangle ({xb:.3f},{row[pe] + 0.36 * rh:.3f});")
            if not named:
                continue
            fits = xb - xa > 0.13 * len(lab[t]) + 0.1 and 0.72 * rh > 0.22
            if run and (fits or xa - prev_end > 0.35):
                # a long bar right after short bars hides their names (the mapping lists the dispatch order);
                # a gap ends the run, and the names of its bars go to the right of its last bar
                if xa - prev_end > 0.35:
                    outside.append((prev_end, row[pe], " ".join(run)))
                run = []
            if fits:
                inside.append(f"  \\node[tx, text=white, font=\\fontsize{{7}}{{8}}\\bfseries\\selectfont] at ({(xa + xb) / 2:.3f},{row[pe]:.3f}) {{{lab[t]}}};")
            else:
                run.append(lab[t])
            prev_end = xb
        if run:
            outside.append((prev_end, row[pe], " ".join(run)))
    for f in app["flows"]:
        u, v = tasks[f["src"]], tasks[f["dst"]]
        xa = px + (u["phase"] + f["s"] / P) * ux
        xb = px + (u["phase"] + (f["s"] + f["o"]) / P) * ux
        down = row[v["pe"]] < row[u["pe"]]
        ya = row[u["pe"]] - (0.36 * rh if down else -0.36 * rh)
        yb = row[v["pe"]] + (0.36 * rh if down else -0.36 * rh)
        L.append(f"  \\draw[pk] ({xa:.3f},{ya:.3f}) -- ({xb:.3f},{yb:.3f});")
    L += inside
    for x, y, text in outside:  # the name of a task whose bar is too short goes to the right of the bar
        L.append(f"  \\node[tl, anchor=west, fill=white, fill opacity=0.75, text opacity=1] at ({x + 0.03:.3f},{y:.3f}) {{{text}}};")
    L.append(f"  \\draw[black!60, line width=0.3pt] ({px:.3f},{bottom:.3f}) -- ({px + pw:.3f},{bottom:.3f});")
    xr = px + app["rb"] / P * ux
    L.append(f"  \\draw[black, line width=0.7pt] ({xr:.3f},{bottom:.3f}) -- ({xr:.3f},{top + 0.02:.3f});")
    if show_d:
        xd = px + app["D"] / P * ux
        L.append(f"  \\draw[cD, line width=0.9pt] ({xd:.3f},{bottom:.3f}) -- ({xd:.3f},{top + 0.02:.3f});")
    L.append(f"  \\node[pcap] at ({px + pw / 2:.2f},{bottom - 0.72:.2f}) {{(iii) Phases of one iteration: one row per PE}};")

    # ---- legend, over the whole width
    y1, y2 = -FOOT + 0.62, -FOOT + 0.22
    def item(x, y, sample, text):
        L.append(sample.format(x=x, y=y, x2=x + 0.45, ya=y - 0.09, yb=y + 0.09))
        L.append(f"  \\node[tx, anchor=west] at ({x + 0.55:.3f},{y:.3f}) {{{text}}};")
    bar = "  \\draw[black!70, line width=0.15pt, fill=pe0] ({x:.3f},{ya:.3f}) rectangle ({x2:.3f},{yb:.3f});"
    gray = "  \\fill[black!10] ({x:.3f},{ya:.3f}) rectangle ({x2:.3f},{yb:.3f});"
    item(0.1, y1, bar, "task of the iteration, from $S(v)$ to $F(v)$ (color and row: its PE)")
    item(7.3, y1, gray, "same tasks of the PE, for the other iterations")
    item(12.6, y1, "  \\draw[pk] ({x:.3f},{yb:.3f}) -- ({x2:.3f},{ya:.3f});", "packet over the NoC links")
    item(0.1, y2, "  \\draw[en] ({x:.3f},{y:.3f}) -- ({x2:.3f},{y:.3f});", "edge between PEs (packet over the NoC)")
    item(5.3, y2, "  \\draw[el] ({x:.3f},{y:.3f}) -- ({x2:.3f},{y:.3f});", "edge inside a PE (local memory)")
    item(9.7, y2, "  \\draw[black, line width=0.7pt] ({x:.3f},{ya:.3f}) -- ({x:.3f},{yb:.3f});", "response bound $R_{\\mathrm{bound}}$")
    item(13.2, y2, "  \\draw[cD, line width=0.9pt] ({x:.3f},{ya:.3f}) -- ({x:.3f},{yb:.3f});", "end-to-end deadline $D$")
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
