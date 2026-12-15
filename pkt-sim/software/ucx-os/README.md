# µ-Disco kernel

µ-Disco is the kernel that runs on every processing element (PE) of the ORCA2 manycore in the experiments of the paper. It is a modified version of UCX/OS, and the paper names it the µ-Disco kernel.

| Item | Value |
|---|---|
| Original project | UCX/OS, by Sergio Johann Filho: <https://github.com/sjohann81/ucx-os> |
| Base version | UCX/OS at commit `cf7101b0498eddf434a8be0574d8eb148b440903` (2023-07-25) |
| Licence | GNU General Public License, version 2 ([`LICENSE`](LICENSE)), the licence of UCX/OS, unchanged |
| Changes | [`CHANGES.md`](CHANGES.md) lists every file that differs from the base version |
| Original documentation | [`README-UCX-OS.md`](README-UCX-OS.md), the README of UCX/OS at the base version, unchanged |

The licence of this directory is the one of UCX/OS. The other directories of the repository follow the licence at the root of the repository.

The directory keeps the name `ucx-os`, and the functions, macros and build rules keep the names of UCX/OS (`ucx_`, `UCX_`, `make ucx`), so that the paths in `ARTIFACT.md`, the stored runs and the tools stay valid.

## What µ-Disco changes in UCX/OS

| Area | Change | Files |
|---|---|---|
| Scheduler | Round-robin over the ready tasks in creation order, without priorities, with an idle task; a tick hook runs before the scheduler; a task that ends its job blocks and the scheduler selects the next task without waiting for a tick | `kernel/sched.c`, `kernel/ucx.c`, `include/kernel/kernel.h` |
| Interrupts | The handlers run with interrupts disabled until the interrupt routine returns (no nesting); guards in the interrupt routine for an interrupt taken during its return | `arch/riscv/hf-riscv-e/crt0.s`, `interrupt.c`, `hal.c`, `kernel/sched.c` |
| Release by tick | A release request (IRQ4) counts the phases; at each tick the kernel readies the tasks whose phase has come; `ucx_phase_wait()` blocks a task until its phase | `lib/tick_release.c`, `include/lib/tick_release.h` |
| Network driver | Driver of the DDMA network interface of ORCA2 and packet driver with one receive queue per task, local delivery between tasks of one PE, and a critical section around each queue | `device/ddma.c`, `lib/noc.c`, `include/device/ddma.h`, `include/lib/noc.h` |
| Time-triggered injection | The kernel injects each packet at its instant of the link schedule, at the tick or at a compare interrupt of TIMER1 | `lib/noc_tt.c`, `include/lib/noc_tt.h`, `arch/riscv/hf-riscv-e/interrupt.c` |
| Timer and limits | Tick given in cycles, up to 16 * 2^32 cycles; tasks per PE, queue slots and injection slots as build parameters; 64 KiB of RAM | `arch/riscv/hf-riscv-e/hal.c`, `arch.mak`, `hf-risc.ld`, `Makefile`, `include/lib/noc.h` |
| Measurement | Registers of the simulation model that mark iterations and count cycles; `tprintf()` with the task name | `device/cacc.c`, `include/device/cacc.h`, `kernel/ucx.c` |
| Static WCET analysis | Loop bounds in the sources and inputs of the analysis of `rttools.wcet` | `include/lib/wcet.h`, `wcet/` |
| Applications and tests | Applications of the paper and tests of the drivers on the host | `app/`, `tests/host/` |

`ucx_task_add()` takes the task name, period, capacity and deadline besides the stack size, so the description of this call in `README-UCX-OS.md` does not apply here.

## Use

`ARTIFACT.md` at the root of the repository maps each result of the paper to the application, the build parameters and the stored run. `tests/host/run.sh` runs the tests of the drivers on the host.
