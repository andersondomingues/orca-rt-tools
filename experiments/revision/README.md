# Analysis-only results over every application

Three results of the analysis flow on more applications than `experiments/ablation` and `experiments/tt` cover, without RTL (`rttools/paper/revision.py`; the module docstring states the rules):

| Result | Applications | Output |
|---|---|---|
| Ablation of the terms of the flow (w_h, w_NI, handler charge of Eq. (7), handler windows of the link schedule) and the event-triggered baseline | The seventeen STR2RTS applications, with the model of their runs at the clock of the flow of their image (`../str2rts/rtl`) | `reference.json` (`ablation`), `build/table_ablation.{md,csv}` |
| Minimum frequency against the end-to-end deadline D | APP-SYN (E) and APP-CAR-V, models of `../tt` | `reference.json` (`deadline`), `build/table_deadline.md` |
| Run time of the flow | APP-SYN, APP-SYN-W, APP-CAR-V, APP-CAR, the seventeen STR2RTS applications and the ten engine-control workloads | `timing.json` |

| Target | Action | Run time on the machine of `timing.json` |
|---|---|---|
| `make` | `run` + `check` | |
| `make run` | `ablation` + `deadline`; `build/metrics.json` | |
| `make ablation` | 11 variants of each STR2RTS application, one process per variant, `JOBS` at a time (default 6); `build/jobs/<app>.<variant>.json` holds each result with its wall time | 10 min 29 s with `JOBS=6` (2,149 s of searches in all: APP-FMRADIO 1,275 s, APP-AUDIOBEAM 704 s, the other fifteen 170 s); 13 min 18 s with `JOBS=3` |
| `make deadline` | The two sweeps | 6 s |
| `make check` | `build/metrics.json` against `reference.json` | |
| `make timing` | Wall time of the flow per application, median of 5 runs, one application at a time (`TIMING_JOBS`); `build/timing/timing.json` | About 2 h 40 min one at a time: 31 min for the 21 applications of the files and 2 h 5 min for the ten workloads (58 min three at a time, `TIMING_JOBS=3 TIMING_ONLY="APP-ENG-1 ... APP-ENG-10"`) |

`ONLY="APP-CFAR APP-CFIR"` restricts the ablation to some applications (the result then differs from `reference.json`); `RESUME=1` keeps the variants that `build/jobs` already holds; `TIMING_ONLY` restricts the timing to some names. Requirements: Python with `orca-rt-tools/requirements.txt`. No target builds an image or starts a simulation; the inputs under `../str2rts/rtl` (costs and handlers files, `static.json`, `image-flow/tt_jobs.csv`) are stored in the repository.

## Ablation on the STR2RTS applications

Model of each application: the CSV and the `.map` of `apps/str2rts/<app>`, the mesh of its conversion, t(v) = max(CSV, static t(v) of the image) with the handler terms and budgets of that image (`../str2rts/rtl/<app>/costs_file.json` and `costs_file.handlers.json`), and the defaults of rttools, the model of `../str2rts/rtl/static_costs.py` (`flow_image`) and of the runs of `image-flow/`. The variant `flow` must return the stored f_CPU and f_search of `static.json` to the last digit before the other variants of the application run (`reproduces_stored`).

| Variant | Model |
|---|---|
| `flow`, `no_wh`, `no_wni`, `no_handlers`, `links_only`, `schedule_windows`, `no_wni_schedule_windows` | The settings of `rttools.paper.ablation` (`experiments/ablation`) |
| `no_wh_schedule_windows` | `schedule_windows` with w_h = 0 |
| `event_triggered` | Event-triggered injection, earliest release of each packet at the start of its phase (fraction 0) |
| `event_triggered_b100` | Event-triggered injection, every job executes for exactly t(v) (fraction 1) |
| `event_triggered_runs` | Event-triggered injection with the fraction of each source task in the stored run at the clock of the flow (`image-flow/tt_jobs.csv`; `run_fraction` of each row) |

Term that sets a clock (`sets.flow`, `sets.schedule_windows`): the rule of `rttools.paper.str2rts.setter` with the tolerance of the search (5 kHz). `cpu` when the clock is f_CPU; otherwise the terms whose removal alone lowers it, the largest drop first; `links` when no removal lowers it. `drop_hz` holds the drop of each removal.

The windows test of the search (`search.schedule_windows_fit`) takes the minimum of an empty list, and raises, when AGS leaves a packet without a start (a packet released after its deadline, which is in the skip list, so the candidate is not feasible) and the handlers fit with the windows of the packets that have one. The candidates of `experiments/ablation` never reach that case; with `no_wni_schedule_windows` those of seven STR2RTS applications do (APP-CFIR among them). `revision.placed_windows` answers False for a schedule with a packet without a start and calls the function of the search otherwise; `windows_test` of each row counts, per variant with the handler windows, the candidates that reach the test and those with a packet without a start.

Result (`reference.json`, frequencies in MHz; `build/table_ablation.md` adds `no_wni_schedule_windows`, `no_wh_schedule_windows` and the run fraction of each application). The flow of every application returns the stored f_CPU and f_search.

| Application | Mesh | f_CPU | Flow | No w_h | No w_NI | No handlers | None of the three | Handler windows | ET, fraction 0 | ET, fraction 1 | ET, run fraction | Flow set by | ET 0 / flow | ET 1 / flow |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| APP-80211A | 4x4 | 531.622 | 548.630 | 548.550 | 533.459 | 548.630 | 533.379 | 548.630 | 715.652 | 657.696 | 715.652 | w_ni + w_h | 1.304 | 1.199 |
| APP-AUDIOBEAM | 4x4 | 510.598 | 728.539 | 728.378 | 664.925 | 728.539 | 510.674 | 728.539 | 3920.078 | 3897.453 | 3920.078 | w_ni + w_h | 5.381 | 5.350 |
| APP-BEAMFORMER | 4x4 | 383.595 | 454.842 | 454.742 | 396.503 | 446.079 | 387.638 | 454.842 | 1498.009 | 1497.990 | 1498.009 | w_ni + handlers + w_h | 3.293 | 3.293 |
| APP-BITONIC | 4x4 | 555.516 | 570.812 | 570.732 | 555.641 | 570.812 | 555.561 | 570.812 | 718.433 | 570.812 | 718.433 | w_ni + w_h | 1.259 | 1.000 |
| APP-CFAR | 2x2 | 378.972 | 409.824 | 409.744 | 379.486 | 409.824 | 379.406 | 409.824 | 411.587 | 409.824 | 411.068 | w_ni + w_h | 1.004 | 1.000 |
| APP-CFIR | 2x2 | 379.992 | 416.569 | 416.489 | 386.230 | 410.446 | 380.032 | 416.569 | 411.724 | 410.446 | 411.694 | w_ni + handlers + w_h | 0.988 | 0.985 |
| APP-DCALC | 4x4 | 383.012 | 406.422 | 406.303 | 391.254 | 398.354 | 383.064 | 406.422 | 433.090 | 398.354 | 398.975 | w_ni + handlers + w_h | 1.066 | 0.980 |
| APP-DCT | 2x2 | 379.504 | 410.213 | 410.133 | 379.875 | 410.213 | 379.795 | 410.213 | 434.486 | 410.213 | 411.457 | w_ni + w_h | 1.059 | 1.000 |
| APP-DES | 4x4 | 725.760 | 725.761 | 725.761 | 725.761 | 725.761 | 725.761 | 725.761 | 725.761 | 725.761 | 725.761 | cpu | 1.000 | 1.000 |
| APP-FFT | 4x4 | 379.970 | 450.531 | 450.253 | 389.854 | 441.544 | 380.585 | 450.531 | 458.984 | 433.678 | 434.921 | w_ni + handlers + w_h | 1.019 | 0.963 |
| APP-FILTERBANK | 4x4 | 477.898 | 534.286 | 534.286 | 534.286 | 477.898 | 477.898 | 534.286 | 895.306 | 544.338 | 894.062 | handlers | 1.676 | 1.019 |
| APP-FIR | 4x4 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | 424.358 | cpu | 1.000 | 1.000 |
| APP-FIRBANK | 4x4 | 583.896 | 583.897 | 583.897 | 583.897 | 583.896 | 583.896 | 583.897 | 1441.101 | 722.034 | 1439.194 | cpu | 2.468 | 1.237 |
| APP-FMRADIO | 4x4 | 509.308 | 706.421 | 706.177 | 576.138 | 706.421 | 509.308 | 706.421 | 1973.061 | 1407.413 | 1859.932 | w_ni + w_h | 2.793 | 1.992 |
| APP-MATMULT | 4x4 | 379.974 | 418.064 | 417.946 | 387.730 | 410.503 | 380.043 | 418.064 | 434.700 | 410.503 | 411.747 | w_ni + handlers + w_h | 1.040 | 0.982 |
| APP-PERFTEST | 4x4 | 379.918 | 448.639 | 448.280 | 387.737 | 441.113 | 380.009 | 448.639 | 475.441 | 421.089 | 422.333 | w_ni + handlers + w_h | 1.060 | 0.939 |
| APP-SERPENT | 4x4 | 598.523 | 608.845 | 608.818 | 598.732 | 608.845 | 598.705 | 608.845 | 609.055 | 608.845 | 609.055 | w_ni + w_h | 1.000 | 1.000 |

- Term that sets the clock of the flow: the CPU test in 3 applications (APP-DES, APP-FIR, APP-FIRBANK), the handler charge alone in 1 (APP-FILTERBANK), w_NI with w_h in 7, and w_NI, the handler charge and w_h in 6 (w_NI with the largest drop in each). The drop of w_h is 27 to 359 kHz; `links` (no removal lowers the clock) in none.
- Handler windows of the link schedule: the same clock as the flow in the seventeen applications, and the same term sets it. In thirteen applications every candidate that reaches the windows test (1 to 3 per application) has a packet without a start, which the windows cannot accept. APP-FILTERBANK, whose clock the handler charge sets, reaches the test with a complete link schedule in 8 candidates and stays at the clock of the flow, as do APP-DES, APP-FIR and APP-FIRBANK, whose clock is f_CPU (`windows_test` of each row).
- Event-triggered baseline over the flow: 0.988 (APP-CFIR) to 5.381 (APP-AUDIOBEAM) with fraction 0, below 1 in one application; 0.939 (APP-PERFTEST) to 5.350 (APP-AUDIOBEAM) with fraction 1, below 1 in five (APP-CFIR, APP-DCALC, APP-FFT, APP-MATMULT, APP-PERFTEST); 0.941 to 5.381 with the fraction of the runs, below 1 in the same five.

## Deadline sweep

D of every task from n(v_last) T to (n(v_last) + 1) T in steps of T / 10, and the point D = 1.73 ms of APP-SYN that `../ablation/reference.json` stores (`stored_points`: every stored point is reproduced to the last digit). `max_doublings` (8) bounds the search when no frequency is feasible: 9 attempts from 500 MHz to 128 GHz. With the 32 doublings of the default the search does not end: AGS lists the candidate instants of a packet at a fixed step in cycles, so the memory of an attempt doubles with the frequency (5 GB at 5.2e14 Hz for APP-SYN) and the process runs out of memory before 2.1e18 Hz.

APP-SYN: T = 0.5 ms, n(v_last) = 3, f_CPU = 434.900 MHz, R_bound = 1.7481 ms at the clock of the flow.

| D (ms) | 1.500 | 1.550 | 1.600 | 1.650 | 1.700 | 1.730 | 1.750 | 1.800 | 1.850 | 1.900 | 1.950 | 2.000 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Clock (MHz) | none | 2228.840 | 1114.422 | 742.950 | 557.209 | 484.524 | 449.150 | 449.150 | 449.150 | 449.150 | 449.150 | 449.150 |
| R_bound (ms) | - | 1.5500 | 1.6000 | 1.6500 | 1.7000 | 1.7300 | 1.7481 | 1.7481 | 1.7481 | 1.7481 | 1.7481 | 1.7481 |

APP-CAR-V: T = 0.5 ms, n(v_last) = 4, f_CPU = 380.000 MHz, R_bound = 2.2154 ms at the clock of the flow.

| D (ms) | 2.000 | 2.050 | 2.100 | 2.150 | 2.200 | 2.250 | 2.300 | 2.350 | 2.400 | 2.450 | 2.500 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Clock (MHz) | none | 1899.952 | 949.978 | 633.320 | 474.995 | 441.082 | 441.082 | 441.082 | 441.082 | 441.082 | 441.082 |
| R_bound (ms) | - | 2.0500 | 2.1000 | 2.1500 | 2.2000 | 2.2154 | 2.2154 | 2.2154 | 2.2154 | 2.2154 | 2.2154 |

Below D = R_bound of the clock of the flow the search returns the clock at which R_bound = D. F(v_last) is 111,443 cycles (APP-SYN) and 95,000 cycles (APP-CAR-V) at every clock of the sweep, so that clock is F(v_last) / (D - n(v_last) T), within the tolerance of the search. At D = n(v_last) T no clock is feasible.

## Run time

`timing.json`: the run of the reference, with the CPU model and the Python version. Steps 1 to 6 (reading the files, ORT/GCM and the Spiral Mapping, `search.minimum_frequency`), `time.perf_counter`, median of 5 runs, as `make -C ../tt timing`. APP-CAR and APP-SYN-W take the mapping file (steps 3 to 6): APP-CAR as in `../tt`, and APP-SYN-W keeps the mapping and the creation order of APP-SYN, which the clustering of its own costs does not return. For the STR2RTS applications the clustering and the mapping take the costs of the CSV, as the conversion did, and return the stored `.map` (`map_matches_stored`); with the costs of the rule max the Spiral Mapping returns another mapping for ten of them. For the engine-control workloads the generation of the workload is outside the timed steps.

Run of `timing.json`: Intel Xeon E5-1650 v2 at 3.50 GHz (6 cores), Python 3.12.13, a desktop machine with other light work. APP-SYN, APP-SYN-W, APP-CAR-V, APP-CAR and the STR2RTS applications ran one at a time; the ten workloads ran three at a time, each process on its own physical core (`at_a_time` of each row). APP-ENG-1 alone takes 48.5 s (median of 5); its row, three at a time, is 4.4 % above that. Every row returns the minimum frequency of its reference (`../tt/reference.json`, `../str2rts/rtl/<app>/static.json`, `../automotive/reference_seeds.json`).

| Application | Steps | Tasks | Flows | Flows between PEs | Median (s) | Smallest and largest (s) | At a time |
|---|---|---|---|---|---|---|---|
| APP-SYN | 1 to 6 | 10 | 11 | 5 | 0.078 | 0.078 to 0.080 | 1 |
| APP-SYN-W | 3 to 6 | 10 | 11 | 5 | 0.057 | 0.055 to 0.063 | 1 |
| APP-CAR-V | 1 to 6 | 23 | 23 | 16 | 0.510 | 0.503 to 0.517 | 1 |
| APP-CAR | 3 to 6 | 33 | 38 | 20 | 8.645 | 8.343 to 8.703 | 1 |
| APP-80211A | 1 to 6 | 117 | 148 | 22 | 0.689 | 0.678 to 0.695 | 1 |
| APP-AUDIOBEAM | 1 to 6 | 20 | 33 | 29 | 107.2 | 106.5 to 110.6 | 1 |
| APP-BEAMFORMER | 1 to 6 | 56 | 69 | 29 | 3.361 | 3.350 to 3.474 | 1 |
| APP-CFIR | 1 to 6 | 3 | 2 | 2 | 0.036 | 0.035 to 0.040 | 1 |
| APP-FIR | 1 to 6 | 132 | 131 | 15 | 0.583 | 0.569 to 0.600 | 1 |
| APP-FMRADIO | 1 to 6 | 67 | 85 | 34 | 244.8 | 234.9 to 247.4 | 1 |
| APP-FILTERBANK | 1 to 6 | 53 | 59 | 22 | 0.303 | 0.301 to 0.312 | 1 |
| APP-BITONIC | 1 to 6 | 122 | 151 | 28 | 0.713 | 0.709 to 0.726 | 1 |
| APP-CFAR | 1 to 6 | 4 | 3 | 3 | 0.042 | 0.042 to 0.047 | 1 |
| APP-DCALC | 1 to 6 | 84 | 101 | 27 | 0.481 | 0.478 to 0.491 | 1 |
| APP-DCT | 1 to 6 | 7 | 7 | 4 | 0.054 | 0.053 to 0.068 | 1 |
| APP-DES | 1 to 6 | 423 | 598 | 15 | 3.382 | 3.376 to 3.414 | 1 |
| APP-FFT | 1 to 6 | 26 | 26 | 16 | 0.452 | 0.450 to 0.456 | 1 |
| APP-FIRBANK | 1 to 6 | 340 | 350 | 26 | 2.109 | 2.085 to 2.178 | 1 |
| APP-MATMULT | 1 to 6 | 23 | 23 | 16 | 0.207 | 0.195 to 0.215 | 1 |
| APP-PERFTEST | 1 to 6 | 16 | 18 | 18 | 1.453 | 1.425 to 1.461 | 1 |
| APP-SERPENT | 1 to 6 | 234 | 266 | 15 | 1.304 | 1.299 to 1.312 | 1 |
| APP-ENG-1 | 1 to 6 | 54 | 53 | 15 | 50.7 | 49.9 to 50.7 | 3 |
| APP-ENG-2 | 1 to 6 | 47 | 46 | 15 | 315.9 | 314.7 to 317.4 | 3 |
| APP-ENG-3 | 1 to 6 | 60 | 59 | 15 | 40.0 | 39.6 to 40.1 | 3 |
| APP-ENG-4 | 1 to 6 | 56 | 55 | 15 | 99.9 | 98.6 to 100.1 | 3 |
| APP-ENG-5 | 1 to 6 | 53 | 52 | 15 | 650.1 | 626.8 to 657.4 | 3 |
| APP-ENG-6 | 1 to 6 | 58 | 57 | 15 | 16.9 | 16.8 to 17.1 | 3 |
| APP-ENG-7 | 1 to 6 | 57 | 56 | 15 | 109.9 | 108.7 to 110.1 | 3 |
| APP-ENG-8 | 1 to 6 | 58 | 57 | 15 | 58.6 | 57.5 to 59.0 | 3 |
| APP-ENG-9 | 1 to 6 | 51 | 50 | 15 | 92.4 | 91.0 to 93.2 | 3 |
| APP-ENG-10 | 1 to 6 | 53 | 52 | 15 | 71.4 | 70.7 to 71.7 | 3 |

`map_matches_stored` is false for APP-SYN alone: the Spiral Mapping places the four clusters of the stored `.map` on the mirrored nodes of the 2x2 mesh, and the search returns the same frequency (the flow that `../tt` times).
