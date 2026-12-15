# Analysis-only results over every application of the paper (rttools/paper/revision.py), no RTL:
# the ablation of the terms of the flow and the event-triggered baseline on the seventeen STR2RTS
# applications (the model of their runs at the clock of the flow of their image, ../str2rts/rtl), the
# minimum frequency of APP-SYN and APP-CAR-V against the end-to-end deadline D, and the run time of
# the flow for every application.
#
#   make           run and check against reference.json
#   make run       ablation and deadline: $(BUILD)/metrics.json, $(BUILD)/table_ablation.{md,csv},
#                  $(BUILD)/table_deadline.md, one file per application and variant in $(BUILD)/jobs
#   make ablation  the ablation alone (README.md gives the run time: the link schedules of
#                  APP-FMRADIO and APP-AUDIOBEAM take most of it)
#   make deadline  the deadline sweep alone (seconds)
#   make check     $(BUILD)/metrics.json against reference.json ("match")
#   make timing    wall time of the flow per application, median of 5 runs
#                  ($(BUILD)/timing/timing.json; timing.json holds the stored run)
#   make clean
#
# JOBS: variants of the ablation at the same time (default 6). ONLY="APP-CFAR APP-CFIR" restricts the
# ablation to some applications (the result then differs from reference.json). RESUME=1 keeps the
# variants that $(BUILD)/jobs already holds. TIMING_JOBS: applications timed at the same time, each on
# its own physical core (default 1, as ../tt); TIMING_ONLY restricts the timing to some names.

PYTHON      ?= python3
BUILD       ?= build
JOBS        ?= 6
ONLY        ?=
RESUME      ?=
TIMING_JOBS ?= 1
TIMING_ONLY ?=
RTTOOLS     := ../../orca-rt-tools
RUN          = PYTHONPATH=$(RTTOOLS) $(PYTHON) -m rttools.paper.revision

.PHONY: all run ablation deadline check timing clean

all: run check

run: ablation deadline

ablation:
	$(RUN) run --config config.json --out $(BUILD) --part ablation --jobs $(JOBS) \
		$(if $(ONLY),--only $(ONLY)) $(if $(RESUME),--resume)

deadline:
	$(RUN) run --config config.json --out $(BUILD) --part deadline

check:
	$(RUN) check $(BUILD)/metrics.json reference.json

timing:
	$(RUN) timing --config config.json --out $(BUILD)/timing --jobs $(TIMING_JOBS) \
		$(if $(TIMING_ONLY),--only $(TIMING_ONLY))

clean:
	rm -rf $(BUILD)
