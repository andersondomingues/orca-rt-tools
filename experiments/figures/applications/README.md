# Mapping, task graph and phases of each application

One picture per application with one period that the paper simulates in RTL (20 applications: APP-SYN, APP-SYN-W, APP-CAR-V and the 17 applications of the STR2RTS benchmark). The paper shows two of them (APP-CAR-V and APP-FFT); this directory has all of them, as PDF and as PNG, with the TikZ source of each picture (`phases-<application>.tex`) next to it.

Each picture has three panels and a legend:

- **(i) Mapping.** Each tile of the mesh is a PE, at column x and row y, with its color. A tile lists its tasks in dispatch order; the tasks T001, T002, ... of the STR2RTS applications appear by their numbers, and a tile with many tasks gives their count in parentheses. The values beside the mesh are the clock f of the RTL run, the phase T, the response bound R_bound and the end-to-end deadline D.
- **(ii) Task graph.** One dot per task, with the color of its PE. A solid edge joins tasks on distinct PEs, so its message is a packet over the links of the NoC. A dashed edge joins tasks on one PE, which exchange the message in local memory. Applications with at most 30 tasks carry the name of each task.
- **(iii) Phases of one iteration.** The phase model of the analysis for one iteration, with one row per PE and the time from the release of the iteration in milliseconds. A colored bar spans S(v) to F(v) of a task in its phase n(v). A new iteration starts every phase T, so the iterations overlap as in a pipeline: the gray bars are the same tasks of the PE in the other phases, where they serve the iterations released before and after. Each arrow is a packet over the NoC links, from its injection instant at the source PE to the end of its occupancy at the target PE. The black line marks R_bound and the red line marks D.

APP-CAR and the APP-ENG workloads have several periods, so their schedule repeats over a hyperperiod and they have no picture here.

## Regenerate

`gen_app_phases.py` reads the stored runs of the repository (`experiments/tt/reference.json`, `experiments/exp23/reference_XH.json`, `experiments/wcet/reference_W7.json`, `experiments/car-v-rtl/reference_XCV.json` and `experiments/str2rts/rtl/app-*/image-flow/metrics.json`) and writes one standalone TikZ document per application. It needs Python 3, Graphviz (`dot`) for the layout of the graphs, and `pdflatex` with TikZ.

```sh
python3 experiments/figures/applications/gen_app_phases.py . build/applications
cd build/applications && for f in phases-*.tex; do pdflatex -interaction=batchmode $f; done
```

The `.tex` file next to each PDF of this directory is the document that `gen_app_phases.py` wrote for it, so one picture can also be changed by hand and compiled alone:

```sh
cd experiments/figures/applications && pdflatex -interaction=batchmode phases-fft.tex
```

## Pictures

| Application | Tasks | Edges | Packets between PEs | Mesh | Clock (MHz) | T (ms) | R_bound (ms) | D (ms) |
|---|---|---|---|---|---|---|---|---|
| [APP-SYN](#app-syn) | 10 | 11 | 5 | 2x2 | 449.152 | 0.5 | 1.748 | 2 |
| [APP-SYN-W](#app-syn-w) | 10 | 11 | 5 | 2x2 | 234.784 | 0.5 | 1.698 | 2 |
| [APP-CAR-V](#app-car-v) | 23 | 23 | 16 | 4x4 | 441.088 | 0.5 | 2.215 | 2.5 |
| [APP-CFIR](#app-cfir) | 3 | 2 | 2 | 2x2 | 416.576 | 0.5 | 1.035 | 1.5 |
| [APP-CFAR](#app-cfar) | 4 | 3 | 3 | 2x2 | 409.856 | 0.5 | 1.527 | 2 |
| [APP-DCT](#app-dct) | 7 | 7 | 4 | 2x2 | 410.240 | 0.5 | 2.140 | 2.5 |
| [APP-PERFTEST](#app-perftest) | 16 | 18 | 18 | 4x4 | 448.640 | 0.5 | 3.025 | 3.5 |
| [APP-AUDIOBEAM](#app-audiobeam) | 20 | 33 | 29 | 4x4 | 728.544 | 0.5 | 2.549 | 3 |
| [APP-MATMULT](#app-matmult) | 23 | 23 | 16 | 4x4 | 418.080 | 0.5 | 5.602 | 6 |
| [APP-FFT](#app-fft) | 26 | 26 | 16 | 4x4 | 450.560 | 0.5 | 4.059 | 4.5 |
| [APP-FILTERBANK](#app-filterbank) | 53 | 59 | 22 | 4x4 | 534.304 | 0.5 | 2.000 | 2 |
| [APP-BEAMFORMER](#app-beamformer) | 56 | 69 | 29 | 4x4 | 454.848 | 1 | 4.395 | 5 |
| [APP-FMRADIO](#app-fmradio) | 67 | 85 | 34 | 4x4 | 706.432 | 0.5 | 2.408 | 2.5 |
| [APP-DCALC](#app-dcalc) | 84 | 101 | 27 | 4x4 | 406.432 | 1 | 16.362 | 17 |
| [APP-80211A](#app-80211a) | 117 | 148 | 22 | 4x4 | 548.640 | 1 | 13.938 | 14 |
| [APP-BITONIC](#app-bitonic) | 122 | 151 | 28 | 4x4 | 570.816 | 1 | 12.441 | 13 |
| [APP-FIR](#app-fir) | 132 | 131 | 15 | 4x4 | 424.368 | 1 | 16.000 | 16 |
| [APP-SERPENT](#app-serpent) | 234 | 266 | 15 | 4x4 | 608.864 | 1.5 | 23.285 | 24 |
| [APP-FIRBANK](#app-firbank) | 340 | 350 | 26 | 4x4 | 583.904 | 2 | 7.567 | 8 |
| [APP-DES](#app-des) | 423 | 598 | 15 | 4x4 | 725.768 | 2 | 32.000 | 32 |

### APP-SYN

![APP-SYN: mapping, task graph and phases of one iteration](phases-syn.png)

[PDF](phases-syn.pdf)

### APP-SYN-W

![APP-SYN-W: mapping, task graph and phases of one iteration](phases-syn-w.png)

[PDF](phases-syn-w.pdf)

### APP-CAR-V

![APP-CAR-V: mapping, task graph and phases of one iteration](phases-car-v.png)

[PDF](phases-car-v.pdf)

### APP-CFIR

![APP-CFIR: mapping, task graph and phases of one iteration](phases-cfir.png)

[PDF](phases-cfir.pdf)

### APP-CFAR

![APP-CFAR: mapping, task graph and phases of one iteration](phases-cfar.png)

[PDF](phases-cfar.pdf)

### APP-DCT

![APP-DCT: mapping, task graph and phases of one iteration](phases-dct.png)

[PDF](phases-dct.pdf)

### APP-PERFTEST

![APP-PERFTEST: mapping, task graph and phases of one iteration](phases-perftest.png)

[PDF](phases-perftest.pdf)

### APP-AUDIOBEAM

![APP-AUDIOBEAM: mapping, task graph and phases of one iteration](phases-audiobeam.png)

[PDF](phases-audiobeam.pdf)

### APP-MATMULT

![APP-MATMULT: mapping, task graph and phases of one iteration](phases-matmult.png)

[PDF](phases-matmult.pdf)

### APP-FFT

![APP-FFT: mapping, task graph and phases of one iteration](phases-fft.png)

[PDF](phases-fft.pdf)

### APP-FILTERBANK

![APP-FILTERBANK: mapping, task graph and phases of one iteration](phases-filterbank.png)

[PDF](phases-filterbank.pdf)

### APP-BEAMFORMER

![APP-BEAMFORMER: mapping, task graph and phases of one iteration](phases-beamformer.png)

[PDF](phases-beamformer.pdf)

### APP-FMRADIO

![APP-FMRADIO: mapping, task graph and phases of one iteration](phases-fmradio.png)

[PDF](phases-fmradio.pdf)

### APP-DCALC

![APP-DCALC: mapping, task graph and phases of one iteration](phases-dcalc.png)

[PDF](phases-dcalc.pdf)

### APP-80211A

![APP-80211A: mapping, task graph and phases of one iteration](phases-80211a.png)

[PDF](phases-80211a.pdf)

### APP-BITONIC

![APP-BITONIC: mapping, task graph and phases of one iteration](phases-bitonic.png)

[PDF](phases-bitonic.pdf)

### APP-FIR

![APP-FIR: mapping, task graph and phases of one iteration](phases-fir.png)

[PDF](phases-fir.pdf)

### APP-SERPENT

![APP-SERPENT: mapping, task graph and phases of one iteration](phases-serpent.png)

[PDF](phases-serpent.pdf)

### APP-FIRBANK

![APP-FIRBANK: mapping, task graph and phases of one iteration](phases-firbank.png)

[PDF](phases-firbank.pdf)

### APP-DES

![APP-DES: mapping, task graph and phases of one iteration](phases-des.png)

[PDF](phases-des.pdf)
