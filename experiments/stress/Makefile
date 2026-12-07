# RTL stress runs of application E on the 2x2 manycore (rttools/paper/stress.py, config.json): the tick
# timers of the PEs start at different cycles (S1), the release request precedes the tick by another
# lead (S2), the jobs execute for a share of their workload that changes from job to job (S3), and the
# three together (S4); each run against every bound of the analysis flow.
#
#   make           flow, tables-check, analyze, summary and check on the stored logs (logs/<run>.*; about 30 s)
#   make flow      the analysis flow with each skew bound of config.json: f_CPU, f_NoC, the clock, R_bound,
#                  F(v) and the link schedule ($(BUILD)/flow/flow.json)
#   make tables    write the injection tables of the link schedules with a skew bound (tables/*.h)
#   make tables-check  the stored tables equal a new generation
#   make sim-<run> RTL simulation of one run of config.json (Questa and riscv64-elf; ENV_SETUP as in
#                  ../exp23) into $(SIMDIR)/<run>; a run of 20 ms takes about 10 minutes
#   make sim       every run of RUNS, one after the other (make -j3 sim: three at a time)
#   make store     copy events.txt, RUN_INFO and time.log of the runs of $(SIMDIR) to logs/
#   make analyze   analysis and checks of each run of RUNS ($(BUILD)/results/<run>/metrics.json and the
#                  files of rttools.paper.exp23 in $(BUILD)/results/<run>/exp23); FROM=sim reads the logs
#                  of $(SIMDIR) in place of logs/
#   make summary   $(BUILD)/metrics.json: the flow and the result of every analyzed run, one line per run
#   make check     $(BUILD)/metrics.json against reference.json ("match")
#   make phase-check  rttools.paper.phasecheck on the exp23 metrics of each run
#   make clean
#
# SIMDIR holds the copies of pkt-sim, the builds and the transcripts (about 60 MB per run): on the
# simulation host, set it to a directory of the simulation area.

PYTHON  ?= python3
RTTOOLS := $(abspath ../../orca-rt-tools)
BUILD   ?= build
SIMDIR  ?= $(BUILD)/sim
RUNS    ?= S1a S1b S1c S2a S2b S3-1 S3-2 S3-3 S4
FROM    ?= logs
RUN      = PYTHONPATH=$(RTTOOLS) $(PYTHON) -m rttools.paper.stress
log      = $(if $(filter sim,$(FROM)),$(SIMDIR)/$(1)/events.txt,logs/$(1).events.txt)

.PHONY: all run flow tables tables-check sim store analyze summary check phase-check clean

all: run check

run: flow tables-check analyze summary

flow:
	$(RUN) flow --config config.json --out $(BUILD)/flow

tables:
	$(RUN) tables --config config.json

tables-check:
	$(RUN) tables --config config.json --check

sim-%:
	$(RUN) simulate --config config.json --run $* --out $(SIMDIR)/$*

sim: $(addprefix sim-,$(RUNS))

store:
	mkdir -p logs
	for r in $(RUNS); do [ -f $(SIMDIR)/$$r/events.txt ] || continue; \
		cp $(SIMDIR)/$$r/events.txt logs/$$r.events.txt; cp $(SIMDIR)/$$r/RUN_INFO logs/$$r.RUN_INFO; \
		cp $(SIMDIR)/$$r/time.log logs/$$r.time.txt; done

analyze:
	$(foreach r,$(RUNS),$(RUN) analyze --config config.json --run $(r) --log $(call log,$(r)) --out $(BUILD)/results/$(r) &&) true

summary:
	$(RUN) summary --config config.json --results $(BUILD)/results --out $(BUILD)/metrics.json

check:
	$(RUN) check $(BUILD)/metrics.json reference.json

phase-check:
	PYTHONPATH=$(RTTOOLS) $(PYTHON) -m rttools.paper.phasecheck $(foreach r,$(RUNS),$(BUILD)/results/$(r)/exp23/metrics.json) --rows 5

clean:
	rm -rf $(BUILD)
