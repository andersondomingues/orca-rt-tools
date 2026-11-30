"""VHDL simulators of the test benches of this directory: Questa (vcom, vsim) or GHDL.

    sim = choose("auto")                      # "questa" when vsim is on the PATH, otherwise "ghdl"
    build(sim, work, sources, tb_file)        # compiles the sources and the test bench into <work>
    texts = run(sim, work, "tb_cont", cases, stop_us=100, jobs=4)

A case is the list of the generics of one simulation ("-gP=4", ...). run() returns the output of
each simulation in the order of the cases. With Questa, each job is one vsim process that simulates
its share of the cases, because the start of vsim takes longer than one case, and each process
takes one license. With GHDL, each case is one process.
"""
import concurrent.futures
import os
import shutil
import subprocess

GHDL_FLAGS = ["-fsynopsys", "-fexplicit"]


def choose(name):
    if name != "auto":
        return name
    return "questa" if shutil.which("vsim") else "ghdl"


def default_jobs(sim):
    return min(4, os.cpu_count() or 1) if sim == "questa" else (os.cpu_count() or 1)


def version(sim, ghdl="ghdl"):
    if sim == "questa":
        return subprocess.run(["vsim", "-version"], capture_output=True, text=True).stdout.strip().split("\n")[0]
    return subprocess.run([ghdl, "--version"], capture_output=True, text=True).stdout.split("\n")[0].split(" (")[0]


def build(sim, work, sources, tb_file, ghdl="ghdl"):
    os.makedirs(work, exist_ok=True)
    tb = os.path.splitext(os.path.basename(tb_file))[0]
    if sim == "questa":
        if not os.path.isdir(os.path.join(work, "work")):
            subprocess.run(["vlib", "work"], check=True, capture_output=True, cwd=work)
        r = subprocess.run(["vcom", "-quiet", "-93", "-explicit", "-work", "work"] + sources + [tb_file],
                           capture_output=True, text=True, cwd=work)
        if r.returncode:
            raise SystemExit(r.stdout + r.stderr)
        # one optimized design whose generics stay open, so that a case does not optimize the design again
        r = subprocess.run(["vopt", "-quiet", "+floatgenerics", "work." + tb, "-o", tb + "_opt"],
                           capture_output=True, text=True, cwd=work)
        if r.returncode:
            raise SystemExit(r.stdout + r.stderr)
        return
    flags = ["--workdir=" + work] + GHDL_FLAGS
    for f in sources:
        subprocess.run([ghdl, "-a"] + flags + [f], check=True, capture_output=True, text=True)
    subprocess.run([ghdl, "-a"] + flags + [tb_file], check=True)
    subprocess.run([ghdl, "-e"] + flags + [tb], check=True, cwd=work)


def _questa_share(work, tb, cases, ids, stop_us, k):
    do = os.path.join(work, "cases%d.do" % k)
    with open(do, "w") as f:
        for i in ids:
            f.write("echo CASE %d\n" % i)
            f.write("vsim -quiet %s work.%s_opt\n" % (" ".join(cases[i]), tb))
            f.write("set NumericStdNoWarnings 1\nset StdArithNoWarnings 1\n")  # as --ieee-asserts=disable of GHDL
            f.write("run %d us\nquit -sim\n" % stop_us)
        f.write("quit -f\n")
    r = subprocess.run(["vsim", "-c", "-quiet", "-nolog", "-do", do], capture_output=True, text=True, cwd=work)
    out, current = {}, None
    for line in (r.stdout + r.stderr).splitlines():
        if line.startswith("# CASE "):
            current = int(line.split()[2])
            out[current] = []
        elif current is not None:
            out[current].append(line)
    return {i: "\n".join(out.get(i, [])) for i in ids}


def run(sim, work, tb, cases, stop_us, jobs, ghdl="ghdl"):
    if sim == "questa":
        jobs = max(1, min(jobs, len(cases)))
        shares = [list(range(k, len(cases), jobs)) for k in range(jobs)]
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
            parts = list(ex.map(lambda a: _questa_share(work, tb, cases, a[1], stop_us, a[0]), enumerate(shares)))
        texts = {}
        for p in parts:
            texts.update(p)
        return [texts[i] for i in range(len(cases))]
    flags = ["--workdir=" + work] + GHDL_FLAGS

    def one(g):
        r = subprocess.run([ghdl, "-r"] + flags + [tb] + g + ["--ieee-asserts=disable", "--stop-time=%dus" % stop_us],
                           capture_output=True, text=True, cwd=work)
        return r.stdout + r.stderr

    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        return list(ex.map(one, cases))
