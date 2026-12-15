"""Analysis-only results over every application (rttools/paper/revision.py,
experiments/revision): the ablation of three small STR2RTS applications
reproduces the stored flow of their image and reference.json; the windows
test rejects a link schedule that leaves a packet without a start; the
deadline sweep reproduces the points of experiments/ablation and stops at
the doublings of the config when no frequency is feasible; the timed flow of
an application returns its stored mapping and frequency."""
import json
import os

from rttools.modules.frequency import search
from rttools.paper import cputime, revision
from tests.conftest import REPO_ROOT

EXP = os.path.join(REPO_ROOT, "experiments")
CONFIG = os.path.join(EXP, "revision", "config.json")
SMALL = ["APP-CFIR", "APP-CFAR", "APP-DCT"]


def _reference():
    with open(os.path.join(EXP, "revision", "reference.json")) as f:
        return json.load(f)


def test_ablation_of_small_applications(tmp_path):
    cfg = revision.load_config(CONFIG)
    m = revision.ablation_run(cfg, str(tmp_path), only=SMALL)
    ref = _reference()["ablation"]["apps"]
    for name in SMALL:
        row = m["apps"][name]
        assert row["reproduces_stored"], name
        assert cputime._close(row, ref[name]), name
        # the removal of a term never raises the clock of these applications
        v = row["variants"]
        assert v["links_only"] <= min(v["no_wh"], v["no_wni"], v["no_handlers"]) <= v["flow"], name
    # APP-CFIR: the event-triggered baseline returns a lower clock than the flow
    assert m["apps"]["APP-CFIR"]["event_triggered_over_flow"]["event_triggered"] < 1


def test_windows_test_rejects_a_schedule_without_a_start():
    problem = {"packets": [{"name": "f1:0"}, {"name": "f2:0"}]}
    with revision.placed_windows():
        assert search.schedule_windows_fit(None, None, None, problem, [[10, None], [16, None]]) is False
    assert search.schedule_windows_fit.__module__ == search.__name__


def test_deadline_sweep_of_application_e():
    cfg = revision.load_config(CONFIG)
    cfg["deadline"]["apps"] = {"E": dict(cfg["deadline"]["apps"]["E"], deadlines_ms=["1.5", "1.73", "2"])}
    r = revision.deadline_run(cfg)["apps"]["E"]
    assert r["phase_last"] == 3 and r["sweep_from_n_T"] and r["sweep_to_n_plus_1_T"]
    assert r["csv_deadline"]["equals_stored_flow"]
    assert all(p["equal"] for p in r["stored_points"].values()) and set(r["stored_points"]) == {"1.730", "2.000"}
    none = r["sweep"]["1.500"]
    assert none["minimum_hz"] is None and none["feasible_attempts"] == 0
    assert none["attempts"] == cfg["deadline"]["max_doublings"] + 1
    assert none["highest_tried_hz"] == cfg["f0_hz"] * 2 ** cfg["deadline"]["max_doublings"]
    ref = _reference()["deadline"]["apps"]["E"]["sweep"]
    assert all(cputime._close(r["sweep"][k], ref[k]) for k in r["sweep"])


def test_timed_flow_returns_the_stored_mapping_and_frequency():
    cfg = revision.load_config(CONFIG)
    items = dict(revision.timing_items(cfg))
    assert len(items) == 4 + 17 + 10
    name, row = revision.time_item(("APP-CFIR", items["APP-CFIR"], 1))
    with open(os.path.join(EXP, "str2rts", "rtl", "app-cfir", "static.json")) as f:
        stored = json.load(f)["flow_image"]
    assert row["map_matches_stored"] and row["minimum_hz"] == stored["f_search_hz"]
    assert (row["tasks"], row["flows"], row["flows_between_pes"]) == (3, 2, 2)
