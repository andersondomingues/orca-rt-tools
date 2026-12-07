# Stress runs of application E on the 2x2 manycore (RTL)

The stored runs of application E (`experiments/exp23`, runs XG and XH) start the tick timer of every PE in the same cycle, raise every release request 1,861 cycles before the tick of its phase, and run tasks that execute their whole workload in every job. The runs of this directory change these three things, one at a time and together, at the clock of the flow (449.152 MHz, 2x2 mesh, T = 0.5 ms, D = 2 ms), and check every run against every bound of the analysis flow with the analysis of the stored runs (`rttools/paper/stress.py`, which calls `rttools.paper.exp23`, `ttcheck`, `cputime` and `ttflow`).

## Commands

| Command | Effect | Needs |
|---|---|---|
| `make` | `flow`, `tables-check`, analysis and checks of the stored logs (`logs/<run>.events.txt`, `logs/<run>.RUN_INFO`), summary and check against `reference.json` (about 30 s) | Python with `orca-rt-tools/requirements.txt` |
| `make flow` | The analysis flow with each skew bound of `config.json` (`bounds`): f_CPU, f_NoC, the clock of a run, R_bound, F(v), the link schedule and the skew that the schedule tolerates beyond the bound | Python |
| `make tables`, `make tables-check` | Write, or compare with a new generation, the injection tables of the link schedules with a skew bound (`tables/weird_a_tt_skew<bound>.h`) | Python |
| `make sim-<run> SIMDIR=<dir>` | RTL simulation of one run of `config.json` (`../exp23/simulate.sh` with the parameters of the run) into `<dir>/<run>`; 20 ms of platform time take about 10 minutes of Questa alone and 11 to 21 minutes with three simulations at a time on a desktop in use | Questa, `riscv64-elf` toolchain (`ENV_SETUP` as in `../exp23`) |
| `make -j3 sim SIMDIR=<dir>` | Every run, three at a time | Same |
| `make store SIMDIR=<dir>` | Copy `events.txt`, `RUN_INFO` and `time.log` of each run to `logs/` | |
| `make analyze FROM=sim SIMDIR=<dir>` | Analysis of the runs of `<dir>` in place of the stored logs | Python |
| `make summary check` | `build/metrics.json` (the flow and every run) against `reference.json` | Python |
| `make phase-check` | `rttools.paper.phasecheck` on the exp23 metrics of each run (`build/results/<run>/exp23/metrics.json`) | Python |

Set `SIMDIR` to a directory of the simulation area (about 60 MB per run: the copy of `pkt-sim`, the build and the transcript).

## Mechanisms

Every parameter defaults to the behaviour of the stored runs: without it the image of application E is byte-identical to the image of run XH and a simulation gives the events log of run XH line for line.

| Parameter of a run (`config.json`) | Mechanism | Line of `RUN_INFO` |
|---|---|---|
| `pe_start_cycles` (start offset of PE 0, 1, 2, 3; node index 2 y + x) | `vsim +PE_START_<k>=<cycles>` (`VSIM_OPTS` of `simulate.sh`; `pkt-sim/manycore_modelsim/manycore_pe.sv`): the CPU and the peripherals of PE k leave reset that many cycles after the platform, so the boot code starts TIMER1 that many cycles later and every tick of the PE comes that many cycles later. The router, the DDMA, the memories and the release generator keep the reset of the platform | `vsim_opts` |
| `table` (skew bound sigma of the model) | `TT_TABLE` of `simulate.sh`: the build takes the injection table of the link schedule that the flow returns with the bound, `tables/weird_a_tt_skew<sigma>.h`. The flow adds sigma to w_NI (o_i = L0 + w_h (m + 1) + w_NI + sigma) and widens the window of each receive handler by sigma on both sides (`rttools.paper.ablation`, skew sweep) | `tt_table`, `skew_bound_cycles` |
| `release_shift_cycles` | `RELEASE_SHIFT` of `simulate.sh`: `WARMUP_CYCLES` of the release generator plus the shift, so every release request comes that many cycles later | `release_shift_cycles`, `warmup_cycles` |
| `exec_seed` | `EXEC_SEED` of `simulate.sh`: application E built with `-DUCX_EXEC_SEED=<seed>` (`pkt-sim/software/ucx-os/app/weird_a.c`) | `exec_seed` |

Lead of a PE: cycles from the release request (cycle `warmup_cycles` + q P of the release generator) to the first tick of the PE at or after it. In the stored runs every PE has a lead of 1,861 cycles (the boot code starts TIMER1 1,861 cycles after reset and the first request comes at a multiple of the phase). In a run of this directory the lead of PE k is 1,861 + its start offset - the release shift.

Premise (ii) of the analysis (`rttools.paper.ttflow.premise_release`): the release handler of each phase ends on every PE before the tick of that phase. An activity of at most 1,504 cycles can precede the handler in the lead (the longest kernel section of the images, 1,191 cycles, the entry of the interrupt routine, 60, and the release handler, 253; 1,464 cycles for the image of application E), so the lead of every PE must exceed 1,504 cycles. With a skew bound sigma the tick of a PE can come up to sigma cycles before the tick of the PE that defines the lead, so that lead must exceed 1,504 + sigma. The runs with start offsets take the PE with the largest offset as that PE.

Execution times (`exec_seed`): job k of task v runs `ucx_sleep(n)` with n = W - 2 - ((W / 2) (31 - L)) / 30, where W is the workload of v (`TASK_v_WORKLOAD`) and the level L in 1..31 is the state of a 5-bit maximal-length LFSR that the task steps once per job; the seed and the task select the feedback taps (one of the six primitive polynomials of degree 5) and the first state. L = 31 gives the whole workload and L = 1 half of it; 31 consecutive jobs of a task take every level once, so a run of at least 31 iterations holds the largest execution time of every task once and no two consecutive jobs of a task take the same level. No host randomness: the sequence depends on the seed and the task alone (`stress.exec_levels` computes it). The two iterations of the loop of `ucx_sleep` that the count gives up (20 cycles) pay for the LFSR step and the table read of the job (12 to 18 cycles in the loop of each task, from the listings of the images), so no job of the variant runs longer than the same job of the image of run XH and the costs of the model, t(v) = max(CSV, static t(v) of the image of XH), bound the variant.

## Runs

| Run | What changes against run XH |
|---|---|
| S1a | Start offsets 53, 35, 0, 17 cycles (PE 0, 1, 2, 3), the skew that the link schedule of the stored runs tolerates (`../ablation`: 53 cycles, the gap between the reservation of F->G, from PE 0, and the reservation of I->J, from PE 2, at the network interface of PE 3). PE 0 starts last and PE 2 first, so that gap closes to zero. Table and model of the stored runs |
| S1b | Skew bound sigma = 3,147 cycles (the bound of `../ablation/config.json`): the flow returns the same clock and R_bound and another link schedule (`tables/weird_a_tt_skew3147.h`). Start offsets 0, 1,049, 3,147, 2,098 cycles; leads 1,861 to 5,008 cycles |
| S1c | Skew bound sigma = 10,000 cycles: the flow returns 453.952 MHz (+1.07 %) and R_bound = 792,371 cycles (1.7455 ms). Start offsets 0, 3,333, 10,000, 6,667 cycles |
| S2a | Release shift +356 cycles: every PE has a lead of 1,505 cycles, the smallest that premise (ii) allows |
| S2b | Release shift -110,427 cycles: every PE has a lead of 112,288 cycles, half a phase |
| S3-1, S3-2, S3-3 | Execution times with seeds 1, 2 and 3; 21 ms (36 releases, at least 33 jobs per task) |
| S4 | S1b, S2a and S3 together: sigma = 3,147 with start offsets 1,049, 2,098, 3,147, 0 (PE 3, which receives F->G, H->J and I->J, starts first, and PE 2, which sends H->J and I->J, last), release shift +356 (leads 2,554, 3,603, 4,652 and 1,505 cycles: PE 3 has the smallest lead that premise (ii) allows and PE 2 the lead 1,504 + sigma + 1), execution times with seed 4; 21 ms |

## Checks

`make analyze` writes `build/results/<run>/metrics.json` with one entry per check (`pass`, the values, and the first failing item otherwise):

| Check | Passes when |
|---|---|
| `cpu_estimate` | t(V_k) of every PE is at or above its CPU time t_RTL in every window and in every phase (`rttools.paper.cputime`: busy time, measured tick-to-dispatch time and the static bounds of the handlers that start in idle slices) |
| `response_bound` | The end marker of J of every iteration comes at most R_bound after the tick that applies its release on the PE of A |
| `response_from_request` | The same from the release request |
| `deadline` | The end marker of J comes at most D after the release request |
| `packet_deadlines` | Every packet between PEs ends its reception by its deadline (the tick of the job that reads it, on the PE of that job) |
| `injection` | Every packet enters the NoC at or after its instant s and within the injection bound; header and receive waits within their bounds |
| `reception_end` | Every packet ends its reception by s + o_i; no two packets overlap at a network interface |
| `job_finish` | Every job ends at or before F(v) after the tick of its phase on its PE |
| `enqueue` | Every packet between PEs is enqueued at or before s |
| `release_handler` | On every PE every release request is acknowledged (the last action of the release handler) before the first tick at or after it, the phases are one tick apart, the lead of every PE is above 1,504 cycles, and `premise_release` holds for the link schedule of the run with the lead of every PE |
| `phase_conformance` | `rttools.paper.phasecheck`: no task twice in a phase, no early execution, no phase above t(V_k) |
| `monitor` | The packet monitor reports no error |

A run with `skew_bound_cycles` in its `RUN_INFO` is checked against the model of its table (o_i and the handler windows with sigma); the other runs against the model of the stored runs.

## Results (`reference.json`)

The flow with a skew bound (`make flow`): sigma = 3,147 cycles keeps f_NoC = 449.150 MHz, the clock 449.152 MHz and R_bound = 785,171 cycles (1.7481 ms) and moves three packets of the link schedule; sigma = 10,000 cycles gives f_NoC = 453.922 MHz, the clock 453.952 MHz (+1.07 %) and R_bound = 792,371 cycles (1.7455 ms). The schedule without a bound tolerates 53 cycles.

Cycles of the clock of the run. Response: the end marker of J of an iteration from the tick that applies its release on the PE of A, and from the release request. Packet slack: the smallest deadline minus end of reception, and the smallest s + o_i minus end of reception. Job slack: the smallest F(v) minus job end. Release margin: the smallest tick minus acknowledgment of the request.

| Run | Clock (MHz) | sigma | Start offsets (PE 0, 1, 2, 3) | Leads (PE 0, 1, 2, 3) | Seed | Complete iterations | Response from the tick | Response from the request | R_bound | Packet slack to the deadline | Packet slack to s + o_i | Job slack | t(V_k) over t_RTL (%) | Release margin | Checks that do not pass |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S1a | 449.152 | 0 | 53, 35, 0, 17 | 1,914, 1,896, 1,861, 1,878 | - | 31 | 764,777 | 766,691 | 785,171 | 16,815 | 13,997 | 11,730 | 13.49 to 38.80 | 1,719 | none |
| S1b | 449.152 | 3,147 | 0, 1,049, 3,147, 2,098 | 1,861, 2,910, 5,008, 3,959 | - | 31 | 766,911 | 768,772 | 785,171 | 29,447 | 17,143 | 11,730 | 15.42 to 38.81 | 1,719 | none |
| S1c | 453.952 | 10,000 | 0, 3,333, 10,000, 6,667 | 1,861, 5,194, 11,861, 8,528 | - | 31 | 778,680 | 780,541 | 792,371 | 30,767 | 23,998 | 11,730 | 15.42 to 38.81 | 1,719 | none |
| S2a | 449.152 | 0 | 0, 0, 0, 0 | 1,505, 1,505, 1,505, 1,505 | - | 31 | 764,813 | 766,318 | 785,171 | 16,800 | 13,997 | 11,730 | 13.49 to 38.79 | 1,363 | none |
| S2b | 449.152 | 0 | 0, 0, 0, 0 | 112,288, 112,288, 112,288, 112,288 | - | 31 | 764,813 | 877,101 | 785,171 | 16,799 | 13,999 | 11,730 | 15.06 to 38.87 | 112,146 | response_from_request |
| S3-1 | 449.152 | 0 | 0, 0, 0, 0 | 1,861, 1,861, 1,861, 1,861 | 1 | 33 | 764,534 | 766,395 | 785,171 | 16,798 | 13,997 | 11,738 | 48.29 to 74.52 | 1,719 | none |
| S3-2 | 449.152 | 0 | 0, 0, 0, 0 | 1,861, 1,861, 1,861, 1,861 | 2 | 33 | 764,536 | 766,397 | 785,171 | 16,798 | 13,779 | 11,739 | 47.82 to 73.48 | 1,719 | none |
| S3-3 | 449.152 | 0 | 0, 0, 0, 0 | 1,861, 1,861, 1,861, 1,861 | 3 | 33 | 764,534 | 766,395 | 785,171 | 16,798 | 13,964 | 11,737 | 47.96 to 74.61 | 1,719 | none |
| S4 | 449.152 | 3,147 | 1,049, 2,098, 3,147, 0 | 2,554, 3,603, 4,652, 1,505 | 4 | 33 | 763,487 | 766,041 | 785,171 | 26,300 | 17,144 | 11,738 | 48.62 to 74.92 | 1,363 | none |

D is 898,304 cycles at 449.152 MHz and 907,904 cycles at 453.952 MHz. The stored run XH gives, with the same analysis: 31 iterations, response 764,813 cycles from the tick and 766,674 from the request, packet slack 16,800 and 13,997 cycles, job slack 11,730 cycles, t(V_k) 13.50 to 38.81 % over t_RTL, release margin 1,719 cycles.

| Result | Runs |
|---|---|
| Every check passes | S1a, S1b, S1c, S2a, S3-1, S3-2, S3-3, S4 |
| `response_from_request` does not pass; every other check passes | S2b: the end of J comes up to 877,101 cycles after the release request, 91,930 cycles above R_bound, and 21,203 cycles before D. R_bound = n(J) P + F(J) counts from the tick that applies the release, and from that tick the response is 764,813 cycles, as in run XH. From the request the bound is the lead plus R_bound (plus the skew bound when the PE of J can start later than the PE of A): with the lead of 112,288 cycles, 897,459 cycles, below D by 845 cycles. A lead above D - R_bound = 113,133 cycles (0.252 ms) at this clock would let an iteration end after D counted from the request |

Observations:

- Skew: every tick of PE k comes exactly its start offset later (tick residues 1,861 + offset), and the response from the tick of the PE of A moves by the offset of the PE of J minus the offset of the PE of A (S1b: +2,098 cycles against XH).
- The packets use a small part of their reservations in every run (injection 257 to 488 cycles after s, receive waits at most 724 and 341 cycles of the 7,113 and 4,157 of w_NI), so the reservations that a skew brings together in the model stay more than 14,000 cycles apart in the runs: the runs confirm that the bounds hold with the skew, and do not reach the worst case of the network interface.
- Every release request is acknowledged at most 142 cycles after it in every run (the PE is idle at the request, or runs a task with interrupts enabled in S2b): the runs with the smallest lead (S2a, S4) do not hold a kernel section of 1,191 cycles in progress at the request, the case that the floor of 1,504 cycles covers.
- S2b: the release handler runs inside the jobs of F, G and I and moves their ends by 193 cycles; the job slack does not change.
- Execution times (S3, S4): every task takes each of the 31 levels and its top level at least once in every run; the executed share of the workload loop goes from 49.83 % to 99.98 % (the top level less the two iterations that pay for the draw), and the longest job at the top level is 3 to 9 cycles shorter than the same job of run XH when no handler interrupts it (A: 14,140 against 14,147 cycles). The CPU time falls to about three quarters of the run XH, so t(V_k) stands 48 to 75 % above t_RTL; the largest CPU time of one phase stays 13 % below t(V_k).

The runs come from the work tree that added the parameters above (`repo_state=dirty` in the `RUN_INFO` files); `logs/<run>.time.txt` holds the time of `vsim` (11 to 21 minutes per run with three simulations at a time on a desktop in use).
