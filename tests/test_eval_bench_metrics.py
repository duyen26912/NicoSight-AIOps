"""G3-16: metric bench RCAEval (eval/bench/metrics.py) — AC@k, Avg@5 theo công thức RCAEval."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval/bench"))
import metrics as m  # noqa: E402

ANS = {
    "c1": {"case_id": "c1", "dataset": "re2-ob", "service": "cart", "fault": "cpu"},
    "c2": {"case_id": "c2", "dataset": "re2-ob", "service": "cart", "fault": "delay"},
}


def test_service_ranks_dedup_and_strip():
    assert m.service_ranks(["cart_cpu", "cart_mem", "catalogue-db_cpu", "front"]) == ["cart", "catalogue", "front"]


def test_service_ranks_normalises_case_and_space():
    assert m.service_ranks([" Cart_CPU ", "cart"]) == ["cart"]


def test_indicator_ranks_match_rcaeval_scoring():
    # như RCAEval/benchmark/scoring.py: mỗi phần tử một hạng, service trơn → `<service>_unknown`, không khử trùng
    assert m.indicator_ranks(["cart_cpu", "front", "cart_cpu", "cart_latency"]) == [
        "cart_cpu", "front_unknown", "cart_cpu", "cart_latency"]


def test_bare_service_takes_a_rank_at_indicator_level():
    ans = {"c": {"case_id": "c", "dataset": "re2-ob", "service": "cart", "fault": "cpu"}}
    preds = {"c": ["a", "b", "c", "cart_cpu"]}
    assert m.ac_at_k(preds, ans, 3, level="indicator") == 0.0
    assert m.ac_at_k(preds, ans, 5, level="indicator") == 1.0


def test_indicator_level_keeps_db_suffix():
    ans = {"c": {"case_id": "c", "dataset": "re2-ss", "service": "carts-db", "fault": "cpu"}}
    assert m.ac_at_k({"c": ["carts-db_cpu"]}, ans, 1, level="indicator") == 1.0
    assert m.ac_at_k({"c": ["carts_cpu"]}, ans, 1, level="indicator") == 0.0
    assert m.ac_at_k({"c": ["carts_cpu"]}, ans, 1, level="service") == 1.0  # mức service vẫn bỏ -db


def test_ac_at_k_service_and_indicator():
    preds = {"c1": ["cart_cpu", "front"], "c2": ["front_mem", "cart_latency"]}
    assert m.ac_at_k(preds, ANS, 1, level="service") == 0.5
    assert m.ac_at_k(preds, ANS, 3, level="service") == 1.0
    assert m.ac_at_k(preds, ANS, 1, level="indicator") == 0.5
    assert m.ac_at_k(preds, ANS, 3, level="indicator") == 1.0  # delay → latency


def test_missing_prediction_is_miss():
    assert m.ac_at_k({}, ANS, 1, level="service") == 0.0
    assert m.ac_at_k({"c1": []}, ANS, 5, level="service") == 0.0


def test_ac_at_k_empty_answers_raises():
    with pytest.raises(ValueError):
        m.ac_at_k({}, {}, 1, level="service")


def test_avg5_formula():
    # đáp án đứng hạng 2 → AC@1..5 = 0, 1, 1, 1, 1 → Avg@5 = 0.8
    preds = {"c1": ["front", "cart_cpu"]}
    assert m.avg_at_k(preds, {"c1": ANS["c1"]}, 5, level="service") == pytest.approx(0.8)


def test_indicator_for_dataset():
    assert m.indicator_for("disk", "re1-ob") == "latency"
    assert m.indicator_for("disk", "re2-ob") == "diskio"
    assert m.indicator_for("loss", "re2-tt") == "latency"
    assert m.indicator_for("f3", "re3-ob") is None  # lỗi mức code: chỉ chấm service


def test_indicator_level_skips_cases_without_indicator():
    ans = {"c1": ANS["c1"], "r3": {"case_id": "r3", "dataset": "re3-ob", "service": "cart", "fault": "f1"}}
    preds = {"c1": ["cart_cpu"], "r3": ["cart"]}
    assert m.ac_at_k(preds, ans, 1, level="indicator") == 1.0  # r3 không tính ở mức indicator


def test_per_fault_avg5():
    preds = {"c1": ["cart_cpu"], "c2": ["front", "x", "y", "z", "w"]}
    assert m.per_fault_avg5(preds, ANS) == {"cpu": 1.0, "delay": 0.0}


def test_hits_vector_matches_ac():
    preds = {"c1": ["cart_cpu"], "c2": ["front"]}
    assert m.hits(preds, ANS, 1, level="service") == [True, False]


def test_summary_has_both_levels():
    s = m.summary({"c1": ["cart_cpu"], "c2": ["cart_latency"]}, ANS)
    assert s["n"] == 2 and s["service"]["ac@1"] == 1.0 and s["indicator"]["ac@1"] == 1.0
    assert set(s["service"]) >= {"ac@1", "ac@3", "ac@5", "avg@5"}


# ---- agent (G3-17 dùng lại) ----
RCA_OK = {
    "ranking": ["cart", "front"], "uncertain_reason": None, "confidence": "medium",
    "propagation_path": ["cart", "front"],
    "evidence": [{"id": "m-1"}, {"id": "l-2"}],
    "runs": [{"evidence_ids": ["m-1", "l-2", "t-9"]}],
}


def test_grounding_rate():
    assert m.grounding_rate(RCA_OK) == pytest.approx(2 / 3)
    assert m.grounding_rate({"runs": [{"evidence_ids": []}], "evidence": []}) is None


def test_path_valid():
    assert m.path_valid(RCA_OK)
    assert not m.path_valid({**RCA_OK, "uncertain_reason": "path_invalid"})
    assert not m.path_valid({**RCA_OK, "propagation_path": []})


def test_is_valid_output():
    assert m.is_valid_output(RCA_OK)
    assert not m.is_valid_output(None)
    assert not m.is_valid_output({**RCA_OK, "ranking": []})
    assert not m.is_valid_output({**RCA_OK, "uncertain_reason": "error"})
    assert m.is_valid_output({**RCA_OK, "confidence": "uncertain", "uncertain_reason": "insufficient_sources"})


# ---- chất lượng output agent (G3-17) ----
RCA_CONF = {"ranking": ["cartservice", "checkoutservice", "frontend"], "root_cause": "cartservice",
            "fault_type": "cpu", "confidence": "high", "uncertain_reason": None,
            "propagation_path": ["cartservice", "checkoutservice"],
            "runs": [{"evidence_ids": ["m-1", "l-2"]}], "evidence": [{"id": "m-1"}], "cost_usd": 0.002,
            "elapsed_s": 12.0}


def test_is_valid_output_timeout_invalid():
    assert not m.is_valid_output({**RCA_OK, "uncertain_reason": "timeout"})


def test_agent_ranks_root_first_with_indicator():
    assert m.agent_ranks(RCA_CONF, "re2-ob") == ["cartservice_cpu", "checkoutservice", "frontend"]
    assert m.agent_ranks({**RCA_CONF, "fault_type": "delay"}, "re2-ob")[0] == "cartservice_latency"
    assert m.agent_ranks({**RCA_CONF, "fault_type": "disk"}, "re1-ob")[0] == "cartservice_latency"


def test_agent_ranks_uncertain_uses_plain_ranking():
    rca = {**RCA_CONF, "root_cause": None, "fault_type": None, "confidence": "uncertain",
           "uncertain_reason": "insufficient_sources"}
    assert m.agent_ranks(rca, "re2-ob") == ["cartservice", "checkoutservice", "frontend"]


@pytest.mark.parametrize("reason", ["error", "not_implemented", "timeout"])
def test_agent_ranks_invalid_reasons_empty(reason):
    assert m.agent_ranks({**RCA_CONF, "uncertain_reason": reason}, "re2-ob") == []
    assert m.agent_ranks(None, "re2-ob") == []


def test_agent_ranks_root_without_indicator():
    r = m.agent_ranks({**RCA_CONF, "fault_type": "pod_failure"}, "re2-ob")
    assert r == ["cartservice", "checkoutservice", "frontend"]


def test_agent_ranks_root_not_in_ranking():
    r = m.agent_ranks({**RCA_CONF, "root_cause": "redis"}, "re2-ob")
    assert r == ["redis_cpu", "cartservice", "checkoutservice", "frontend"] and len(r) <= m.MAX_AGENT_RANKS


def test_percentile_nearest_rank():
    assert m.percentile([], 0.5) is None
    assert m.percentile([3.0, 1.0, 2.0, 4.0], 0.5) == 2.0
    assert m.percentile([float(i) for i in range(1, 11)], 0.9) == 9.0


def test_agent_quality_counts():
    bad = {**RCA_CONF, "uncertain_reason": "timeout", "cost_usd": 0.001, "elapsed_s": 150.0}
    q = m.agent_quality([RCA_CONF, bad, None])
    assert q["n"] == 3 and q["valid_outputs"] == 1
    assert q["grounding_mean"] == 0.5
    assert q["path_valid_rate"] == 1.0
    assert q["cost_usd"] == {"total": 0.003, "p50": 0.001, "p90": 0.002}
    assert q["uncertain_reasons"] == {"none": 1, "timeout": 1, "missing": 1}


def test_baro_fallback_ranking_is_not_agent_output():
    # diagnose điền ranking BARO khi investigator không trả ranking: ranking của agent (runs[].ranking) rỗng → không hợp lệ
    rca = {**RCA_CONF, "uncertain_reason": "insufficient_sources", "runs": [{"ranking": [], "evidence_ids": []}]}
    assert not m.is_valid_output(rca) and m.agent_ranks(rca, "re2-ob") == []
    ok = {**RCA_CONF, "runs": [{"ranking": ["cartservice"], "evidence_ids": ["m-1"]}]}
    assert m.is_valid_output(ok)


def test_rag_quality_counts_citations_and_dropped_refs():
    rcas = [
        {"citations": [{"source": "runbook", "ref": "rb-1"}], "runs": [{"references": ["rb-1", "fake"]}]},
        {"citations": [], "runs": [{"references": []}]},
    ]
    q = m.rag_quality(rcas)
    assert q == {"with_citation": 1, "n": 2, "by_source": {"runbook": 1}, "references": 2, "dropped_references": 1}
    assert m.agent_quality(rcas + [None])["rag"]["n"] == 2
