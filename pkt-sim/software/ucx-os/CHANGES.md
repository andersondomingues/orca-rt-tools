# Changes in µ-Disco against UCX/OS

This directory holds a modified version of UCX/OS (<https://github.com/sjohann81/ucx-os>, by Sergio Johann Filho), named the µ-Disco kernel. The base version is the commit `cf7101b0498eddf434a8be0574d8eb148b440903` of UCX/OS (2023-07-25). The authors of ORCA RT-Tools made the changes below between that date and December 2026; the history of this repository has the later ones. The licence is the one of UCX/OS, the GNU General Public License, version 2 ([`LICENSE`](LICENSE)).

Of the 236 files of the base version, 220 are unchanged (the README is renamed to `README-UCX-OS.md`), 16 are modified, and none is removed. This directory adds 54 files, besides `README.md` and this file.

## Modified files

| File | Change |
|---|---|
| `Makefile` | Build parameters for the tick in cycles, the kernel limits, the release by tick and the time-triggered injection; rules for the applications of the paper |
| `arch/riscv/hf-riscv-e/arch.mak` | Clock, tick and compiler flags of the ORCA2 PE |
| `arch/riscv/hf-riscv-e/crt0.s` | Interrupt routine: guard for an interrupt taken during the return of another one; read-back after interrupts are disabled |
| `arch/riscv/hf-riscv-e/hal.c` | Tick of TIMER1 in cycles, with 32-bit registers; first entry of a task with interrupts enabled |
| `arch/riscv/hf-riscv-e/hal.h` | Context index and `vprintf` macro |
| `arch/riscv/hf-riscv-e/hf-risc.ld` | RAM of 64 KiB |
| `arch/riscv/hf-riscv-e/interrupt.c` | Timer handler that serves the tick and the compare of TIMER1 |
| `include/kernel/kernel.h` | Task name and period, capacity and deadline in the task control block; `krnl_schedule(block)`; new prototypes |
| `include/lib/libc.h`, `lib/libc.c` | `ucx_vsprintf()` exported |
| `include/ucx.h` | Includes of the new drivers and libraries |
| `init/main.c` | Start-up: heap between the image and the stack, network driver, release input |
| `kernel/event.c` | Return values |
| `kernel/sched.c` | Round-robin scheduler without priorities, with an idle task; tick hooks of the release by tick and of the time-triggered injection; dispatch and yield with interrupts disabled |
| `kernel/ucx.c` | `ucx_task_add()` with name, period, capacity and deadline, returning the task id; `ucx_task_name()`, `ucx_sleep()`, `tprintf()` |
| `arch/arm/stm32f401_blackpill/usart.c` | Author line as in the previous commit of UCX/OS (`ec9c2a2`); no change of code |

## Added files

| Files | Content |
|---|---|
| `device/ddma.c`, `include/device/ddma.h` | Driver of the DDMA network interface of ORCA2 |
| `device/cacc.c`, `include/device/cacc.h` | Counters and iteration marker of the simulation model |
| `lib/noc.c`, `include/lib/noc.h` | Packet driver: header, ports, one receive queue per task, local delivery, critical section around each queue |
| `lib/noc_tt.c`, `include/lib/noc_tt.h` | Time-triggered injection of the packets between PEs |
| `lib/tick_release.c`, `include/lib/tick_release.h` | Release by tick and phase wait of the phase model |
| `include/lib/wcet.h`, `wcet/` | Loop bounds and inputs of the static WCET analysis |
| `app/car_full*`, `app/car_v*`, `app/carv_e*`, `app/e_ucx*`, `app/wcet_e*`, `app/weird_a*`, `app/cfar.c`, `app/noc_test.c`, `app/shi2010.c` | Applications of the paper and of the tests, with their injection tables and simulation parameters |
| `tests/host/` | Tests of the drivers and of the applications on the host |
| `img/keep.me` | Placeholder of the image directory |
| `README.md`, `CHANGES.md` | This documentation; the README of UCX/OS is now `README-UCX-OS.md` |
