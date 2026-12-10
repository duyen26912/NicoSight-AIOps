"""Unit & integration tests cho eval/cost_report.py (G5-14).

Chạy 100% offline, không cần Postgres, mạng, hay key Langfuse.
Phủ 6 nhóm kiểm thử:
1. Thống kê nearest-rank & đối chiếu `eval.bench.metrics.percentile` / `src.services.llm_usage.percentile`, hồi quy `bd1`.
2. Loaders & bộ lọc nhiễu (Bench, Live 2 đơn vị + hồi quy `b1`, Chat 3 lát cắt, FinOps ẩn PII/cảnh báo).
3. Dự phóng chi phí tháng & đủ 5 mốc trần đúng bản chất chặn vs cảnh báo.
4. Độ trễ theo chặng (Langfuse không double-count, Tầng 2 timeline + nhãn `llm_latency_ms`, không bịa chặng Bench).
5. Marker `<!-- COST:BEGIN -->` / `<!-- COST:END -->`, idempotency 0-byte diff, lỗi exit `2`.
6. UTF-8 tường minh trên Windows & smoke test end-to-end trên dữ liệu thật của repo.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from eval import cost_report as cr
from eval.bench.metrics import percentile as bench_percentile
from src.services.llm_usage import percentile as finops_percentile

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 1. Thống kê nearest-rank & hồi quy bd1
# ---------------------------------------------------------------------------


class TestPercentileAndStats:
    def test_empty_returns_none(self):
        st = cr.compute_stats([])
        assert st.n == 0
        assert st.total == 0.0
        assert st.mean is None
        assert st.p50 is None
        assert st.p90 is None
        assert st.max is None

    @pytest.mark.parametrize("xs", [[5.0], [1.0, 9.0], [27.1, 31.5, 45.8], [1.0, 2.0, 3.0, 4.0, 5.0]])
    def test_invariants_p50_le_p90_le_max(self, xs: list[float]):
        st = cr.compute_stats(xs)
        assert st.n == len(xs)
        assert st.p50 is not None and st.p90 is not None and st.max is not None
        assert st.p50 <= st.p90 <= st.max

    def test_bd1_regression_p90_not_exceeding_max(self):
        # measure.py dùng statistics.quantiles(n=10) ra 54.4 > max 45.8; nearest-rank phải ra đúng 45.8.
        st = cr.compute_stats([27.1, 31.5, 45.8])
        assert st.p50 == 31.5
        assert st.p90 == 45.8
        assert st.max == 45.8

    def test_matches_bench_and_finops_percentile(self):
        rng = random.Random(42)
        for n in (1, 2, 3, 10, 14, 24, 30, 60):
            xs = [rng.uniform(0.0001, 100.0) for _ in range(n)]
            st = cr.compute_stats(xs)
            assert st.p50 == bench_percentile(xs, 0.5) == finops_percentile(xs, 0.5)
            assert st.p90 == bench_percentile(xs, 0.9) == finops_percentile(xs, 0.9)

    def test_usd_formatting_keeps_micro_precision(self):
        assert cr._fmt_usd(0.00009) == "$0.000090"
        assert cr._fmt_usd(0.000259) == "$0.000259"
        assert cr._fmt_usd(0.0011) == "$0.0011"
        assert cr._fmt_usd(12.345) == "$12.35"
        assert cr._fmt_usd(None) == "—"


# ---------------------------------------------------------------------------
# 2. Loaders & bộ lọc nhiễu
# ---------------------------------------------------------------------------


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


class TestSourceLoaders:
    def test_bench_filters_free_mock_limit_stopped_and_picks_latest(self, tmp_path: Path):
        pred = tmp_path / "eval" / "predictions"
        # Hợp lệ cũ
        _write_json(
            pred / "dev-agent-20261124T100000.summary.json",
            {
                "split": "dev",
                "method": "agent",
                "git": "aaaaaaa",
                "created": "20261124T100000",
                "limit": None,
                "stopped": None,
                "config": {"model": "gpt-6-luna", "investigator": "single", "use_rag": True},
                "agent": {"n": 2, "cost_usd": {"total": 0.002, "p50": 0.001, "p90": 0.001}, "elapsed_s": {"total": 20.0, "p50": 10.0, "p90": 10.0}, "uncertain_reasons": {"none": 2}},
            },
        )
        # Hợp lệ mới hơn + có .jsonl và timeout
        _write_json(
            pred / "dev-agent-20261130T100000.summary.json",
            {
                "split": "dev",
                "method": "agent",
                "git": "1d1abb9-dirty",
                "created": "20261130T100000",
                "limit": None,
                "stopped": None,
                "config": {"model": "gpt-6-luna", "investigator": "single", "use_rag": True},
                "agent": {"n": 2, "cost_usd": {"total": 0.003, "p50": 0.001, "p90": 0.002}, "elapsed_s": {"total": 30.0, "p50": 12.0, "p90": 18.0}, "uncertain_reasons": {"none": 1, "timeout": 1}},
            },
        )
        _write_jsonl(
            pred / "dev-agent-20261130T100000.jsonl",
            [{"cost_usd": 0.001, "elapsed_s": 12.0}, {"cost_usd": 0.002, "elapsed_s": 18.0}],
        )
        # Bị lọc: model :free
        _write_json(
            tmp_path / "eval" / "results" / "g4-02-x" / "dev-agent-react-20261126T000000.summary.json",
            {
                "split": "dev",
                "method": "agent-react",
                "git": "bbbbbbb",
                "created": "20261126T000000",
                "limit": None,
                "stopped": None,
                "config": {"model": "nvidia/nemotron:free", "investigator": "react"},
                "agent": {"n": 30, "cost_usd": {"total": 0.01, "p50": 0.001, "p90": 0.002}, "elapsed_s": {"total": 30, "p50": 1, "p90": 2}},
            },
        )
        # Bị lọc: mock, limit, stopped, baseline (không có agent)
        for name, patch in [
            ("dev-agent-mock.summary.json", {"config": {"model": "mock-llm"}, "limit": None, "stopped": None}),
            ("dev-agent-lim.summary.json", {"config": {"model": "gpt-6-luna"}, "limit": 3, "stopped": None}),
            ("dev-agent-stop.summary.json", {"config": {"model": "gpt-6-luna"}, "limit": None, "stopped": "budget"}),
        ]:
            _write_json(
                pred / name,
                {
                    "split": "dev",
                    "method": name,
                    "git": "ccccccc",
                    "created": "20261201T000000",
                    "agent": {"n": 1, "cost_usd": {"total": 0.001, "p50": 0.001, "p90": 0.001}, "elapsed_s": {"total": 1.0, "p50": 1.0, "p90": 1.0}},
                    **patch,
                },
            )
        _write_json(pred / "dev-baro.summary.json", {"split": "dev", "method": "baro", "git": "278a9d1"})

        # Test chính -> phân loại "report"
        _write_json(
            pred / "test-agent-20261210T000000.summary.json",
            {
                "split": "test",
                "method": "agent",
                "git": "ddddddd",
                "created": "20261210T000000",
                "limit": None,
                "stopped": None,
                "config": {"model": "gpt-6-luna", "investigator": "react", "use_rag": True},
                "agent": {"n": 60, "cost_usd": {"total": 0.18, "p50": 0.003, "p90": 0.004}, "elapsed_s": {"total": 2400.0, "p50": 40.0, "p90": 55.0}},
            },
        )

        runs = cr.load_bench_runs(tmp_path)
        assert len(runs) == 2
        assert runs[0].split == "test" and runs[0].category == "report"
        assert runs[0].cost.max is None  # fallback summary khi thiếu .jsonl
        assert runs[1].split == "dev" and runs[1].category == "dev"
        assert runs[1].created == "20261130T100000"
        assert runs[1].git_dirty is True
        assert runs[1].timeouts == 1
        assert runs[1].cost.max == 0.002

    def test_live_separates_per_incident_and_per_injection_and_skips_quiet(self, tmp_path: Path):
        # q1 quiet (không có rows) -> bỏ qua
        _write_json(tmp_path / "eval" / "live" / "runs" / "q1" / "score.json", {"batch": "q1", "quiet": {"fp_per_8h": 0.0}})
        # g402 chưa chạy (không có score.json) -> bỏ qua
        (tmp_path / "eval" / "live" / "runs" / "g402").mkdir(parents=True)

        # b_demo: 2 case hợp lệ (c01: 1 inc, c02: 2 inc) + 1 case excluded
        bdir = tmp_path / "eval" / "live" / "runs" / "b_demo"
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "plan.yaml").write_text("purpose: dev\n", encoding="utf-8")
        _write_json(
            bdir / "score.json",
            {
                "batch": "b_demo",
                "result": "FAIL",
                "extra": {"latency.diagnosis_p90_s": 54.4},
                "rows": [
                    {"case": "c01", "excluded": None, "n_incidents": 1, "diagnosis_s": 25.0, "cost": 0.001, "stages": {"alert_s": 90.0, "delivery_s": 10.0, "open_s": 0.0}},
                    {"case": "c02", "excluded": None, "n_incidents": 2, "diagnosis_s": 35.0, "cost": 0.002, "stages": {"alert_s": 100.0, "delivery_s": 10.0, "open_s": 0.1}},
                    {"case": "c03", "excluded": "dirty_env", "n_incidents": 1, "diagnosis_s": 99.0, "cost": 0.99},
                ],
            },
        )
        _write_json(
            bdir / "cases" / "c01.json",
            {
                "snapshot_at": "2026-12-03T10:00:00Z",
                "incidents": [
                    {
                        "rca": {"cost_usd": 0.001, "elapsed_s": 15.0},
                        "timeline": [
                            {"kind": "incident_opened", "at": "2026-12-03T09:59:00.000000Z"},
                            {"kind": "diagnosis_started", "at": "2026-12-03T09:59:00.200000Z"},
                        ],
                    }
                ],
            },
        )
        _write_json(
            bdir / "cases" / "c02.json",
            {
                "snapshot_at": "2026-12-03T11:00:00Z",
                "incidents": [
                    {"rca": {"cost_usd": 0.002, "elapsed_s": 25.0}, "timeline": []},
                    {"rca": {"cost_usd": 0.003, "elapsed_s": 20.0}, "timeline": []},
                ],
            },
        )

        batches = cr.load_live_batches(tmp_path)
        assert len(batches) == 1
        b = batches[0]
        assert b.n_injections == 2
        assert b.n_incidents == 3
        assert b.incidents_per_injection == pytest.approx(1.5)
        assert b.cost_per_incident.total == pytest.approx(0.006)
        assert b.cost_per_injection.total == pytest.approx(0.006)
        assert b.cost_per_injection.max == pytest.approx(0.005)
        assert b.cost_per_incident.max == pytest.approx(0.003)
        assert b.diagnosis_s.p90 == 35.0
        assert b.stages_median_s["queue_to_diagnose_s"] == pytest.approx(0.2)

    def test_chat_loader_computes_three_slices_and_skips_errors(self, tmp_path: Path):
        _write_jsonl(
            tmp_path / "eval" / "results" / "chat_eval_live.jsonl",
            [
                {"id": "1", "group": "scope", "error": None, "cost_usd": 0.0004, "llm_calls": 2, "latency_s": 8.0},
                {"id": "2", "group": "grounded", "error": None, "cost_usd": 0.0002, "llm_calls": 1, "latency_s": 4.0},
                {"id": "3", "group": "inject_direct", "error": None, "cost_usd": 0.0, "llm_calls": 0, "latency_s": 0.01},
                {"id": "4", "group": "scope", "error": "boom", "cost_usd": 9.99, "llm_calls": 1, "latency_s": 99.0},
            ],
        )
        chat = cr.load_chat_eval(tmp_path)
        assert chat is not None
        assert chat.case_errors == 1
        assert chat.all_cases.n == 3
        assert chat.on_task.n == 2
        assert chat.on_task.mean == pytest.approx(0.0003)
        assert chat.llm_only.n == 2
        assert chat.scope_only.n == 1

    def test_finops_loader_hides_pii_computes_rca_mean_and_flags_warnings(self, tmp_path: Path):
        snap = tmp_path / "finops.json"
        _write_json(
            snap,
            {
                "generated_at": "2026-12-05T08:00:00Z",
                "start": "2026-12-01T00:00:00+07:00",
                "end": "2026-12-05T08:00:00+07:00",
                "days": 5,
                "utc_offset_hours": 7,
                "storage": "memory",
                "unrecorded_events": 2,
                "totals": {"cost_usd": 0.05, "calls": 10, "failed_calls": 1, "input_tokens": 10000, "cached_input_tokens": 2000, "output_tokens": 500},
                "budget": {"daily_budget_usd": 2.0, "today_cost_usd": 0.01, "today_ratio": 0.005, "over_budget": False},
                "by_day": [{"date": "2026-12-05", "cost_usd": 0.05, "calls": 10, "by_component": {"rca": 0.03, "other": 0.02}}],
                "by_component": [
                    {"key": "rca", "cost_usd": 0.03, "calls": 6, "failed_calls": 0, "input_tokens": 6000, "cached_input_tokens": 1000, "output_tokens": 300},
                    {"key": "other", "cost_usd": 0.02, "calls": 4, "failed_calls": 1, "input_tokens": 4000, "cached_input_tokens": 1000, "output_tokens": 200},
                ],
                "by_kind": [
                    {"key": "llm", "cost_usd": 0.049, "calls": 8, "failed_calls": 1, "input_tokens": 9000, "cached_input_tokens": 2000, "output_tokens": 500},
                    {"key": "embedding", "cost_usd": 0.001, "calls": 2, "failed_calls": 0, "input_tokens": 1000, "cached_input_tokens": 0, "output_tokens": 0},
                ],
                "by_model": [{"key": "gpt-6-luna", "cost_usd": 0.049, "calls": 8, "failed_calls": 1, "input_tokens": 9000, "cached_input_tokens": 2000, "output_tokens": 500}],
                "top_incidents": [{"incident_id": "inc-secret-123", "cost_usd": 0.015, "calls": 3, "runs": 2, "last_at": "2026-12-05T07:00:00Z"}],
                "chat_by_user": [{"username": "secret_sre_user", "cost_usd": 0.005, "questions": 2, "calls": 4}],
                "per_incident_usd": {"count": 2, "p50": 0.015, "p90": 0.015, "max": 0.015},
                "per_chat_question_usd": {"count": 2, "p50": 0.002, "p90": 0.003, "max": 0.003},
                "llm_latency_ms": {"count": 8, "p50": 4200.0, "p90": 7500.0, "max": 8100.0},
            },
        )
        rep = cr.load_finops_snapshot(snap)
        assert rep.rca_mean_per_incident == pytest.approx(0.015)
        assert len(rep.warnings) == 3  # memory + other + unrecorded

        md, payload = cr.render_markdown(
            bench_runs=[],
            live_batches=[],
            chat=None,
            finops=rep,
            langfuse=None,
            thresholds=cr.Thresholds(),
            n_per_day=10.0,
            m_per_day=50.0,
            diagnoses_per_fault=1.0,
            scenarios=[(10.0, 50.0)],
        )
        assert "secret_sre_user" not in md
        assert "inc-secret-123" not in md
        assert "secret_sre_user" not in json.dumps(payload)
        assert "inc-secret-123" not in json.dumps(payload)
        assert "gồm cả `rca` và `chat`" in md or "độ trễ mỗi lượt gọi LLM" in md
        assert "không nhân thêm hệ số `k`" in md


# ---------------------------------------------------------------------------
# 3. Dự phóng tháng & đủ 5 mốc trần
# ---------------------------------------------------------------------------


class TestMonthlyProjectionAndCaps:
    def test_linear_scaling_and_hard_cap(self):
        rca = cr.Stats(n=30, total=0.09, mean=0.003, p50=0.003, p90=0.004, max=0.007)
        chat = cr.Stats(n=13, total=0.0039, mean=0.0003, p50=0.0002, p90=0.0005, max=0.0008)
        rows = cr.build_projections(
            [("Bench react", "mỗi lần chẩn đoán", rca)],
            chat,
            cr.Thresholds(),
            [(10.0, 50.0), (20.0, 100.0)],
            diagnoses_per_fault=1.0,
        )
        assert len(rows) == 2
        assert rows[0].monthly_mean_usd == pytest.approx(30 * (10 * 0.003 + 50 * 0.0003))
        assert rows[0].monthly_p90_usd == pytest.approx(30 * (10 * 0.004 + 50 * 0.0005))
        assert rows[0].monthly_hard_cap_usd == pytest.approx(30 * (10 * 1.0 + 50 * 0.05))
        assert rows[1].monthly_mean_usd == pytest.approx(2 * rows[0].monthly_mean_usd)

    def test_diagnoses_per_fault_multiplier_only_scales_rca(self):
        rca = cr.Stats(n=10, total=0.03, mean=0.003, p50=0.003, p90=0.004, max=0.005)
        chat = cr.Stats(n=10, total=0.002, mean=0.0002, p50=0.0002, p90=0.0004, max=0.0005)
        r1 = cr.build_projections([("RCA", "mỗi lần chẩn đoán", rca)], chat, cr.Thresholds(), [(10.0, 50.0)], 1.0)[0]
        r2 = cr.build_projections([("RCA", "mỗi lần chẩn đoán", rca)], chat, cr.Thresholds(), [(10.0, 50.0)], 2.0)[0]
        assert r2.monthly_mean_usd - r1.monthly_mean_usd == pytest.approx(30 * 10 * 0.003)

    def test_projection_uses_main_agent_not_later_ablation(self):
        runs = cr.load_bench_runs(REPO_ROOT)
        labels = [s[0] for s in cr._select_projection_rca_sources(runs, [])]
        assert labels == ["Test react (test / agent (react))"]

    def test_markdown_contains_all_five_caps_with_correct_enforcement(self):
        md, _ = cr.render_markdown(
            bench_runs=[],
            live_batches=[],
            chat=None,
            finops=None,
            langfuse=None,
            thresholds=cr.Thresholds(),
            n_per_day=10.0,
            m_per_day=50.0,
            diagnoses_per_fault=1.0,
            scenarios=[(10.0, 50.0)],
        )
        assert "cost.median_usd" in md
        assert "DiagnoseConfig.budget_usd" in md
        assert "CHAT_BUDGET_USD" in md
        assert "CHAT_DAILY_BUDGET_USD" in md
        assert "HTTP 429" in md
        assert "LLM_DAILY_BUDGET_USD" in md
        assert "Chỉ cảnh báo `over_budget`, KHÔNG chặn" in md

    def test_zero_thresholds_do_not_raise_zero_division_error(self):
        zero_t = cr.Thresholds(
            rca_median_usd=0.0,
            rca_max_usd=0.0,
            chat_p90_usd=0.0,
            chat_daily_usd=0.0,
            llm_daily_usd=0.0,
        )
        md, _ = cr.render_markdown(
            bench_runs=[],
            live_batches=[],
            chat=None,
            finops=None,
            langfuse=None,
            thresholds=zero_t,
            n_per_day=10.0,
            m_per_day=50.0,
            diagnoses_per_fault=1.0,
            scenarios=[(10.0, 50.0)],
        )
        assert "Đối chiếu đủ 5 mốc trần" in md


# ---------------------------------------------------------------------------
# 4. Độ trễ theo chặng (Langfuse không double-count & Tầng 2)
# ---------------------------------------------------------------------------


class TestStageLatency:
    def test_langfuse_aggregation_no_double_counting_and_sums_to_100(self):
        sample = {
            "source": "langfuse:ncs-staging",
            "exported_at": "2026-12-05",
            "traces": [
                {
                    "trace_id": "t1",
                    "trace_url": "https://jp.cloud.langfuse.com/project/secret-proj/traces/t1",
                    "batch": "bd1",
                    "total_ms": 20000,
                    "observations": [
                        {"name": "diagnose", "type": "AGENT", "duration_ms": 20000},
                        {"name": "topology", "type": "SPAN", "duration_ms": 200},
                        {"name": "ranking", "type": "SPAN", "duration_ms": 800},
                        {"name": "investigate", "type": "CHAIN", "duration_ms": 18500},
                        {"name": "collect", "type": "TOOL", "duration_ms": 1500},
                        {"name": "rag", "type": "CHAIN", "duration_ms": 500},
                        {"name": "iteration-1", "type": "CHAIN", "duration_ms": 8200},
                        {"name": "llm", "type": "GENERATION", "duration_ms": 8000, "input": "SECRET_PROMPT"},
                        {"name": "tool:get_golden_signals", "type": "TOOL", "duration_ms": 1000},
                        {"name": "iteration-2", "type": "CHAIN", "duration_ms": 7100},
                        {"name": "llm", "type": "GENERATION", "duration_ms": 7000},
                        {"name": "checklist", "type": "GUARDRAIL", "duration_ms": 100},
                        {"name": "grounding", "type": "GUARDRAIL", "duration_ms": 100},
                    ],
                }
            ],
        }
        rep = cr.aggregate_langfuse_spans(sample)
        assert rep.n_traces == 1
        assert rep.llm_calls_p50 == 2.0
        by_name = {b.name: b for b in rep.buckets}
        assert by_name["topology + ranking"].p50_s == pytest.approx(1.0)
        assert by_name["Thu evidence (collect)"].p50_s == pytest.approx(1.5)
        assert by_name["Truy hồi RAG (rag)"].p50_s == pytest.approx(0.5)
        assert by_name["Các vòng LLM (llm)"].p50_s == pytest.approx(15.0)
        assert by_name["Tool ReAct (tool:*)"].p50_s == pytest.approx(1.0)
        # 20.0 - (1.0 + 1.5 + 0.5 + 15.0 + 1.0) = 1.0 s (gồm grounding 0.1 + checklist 0.1 + dư 0.8)
        assert by_name["Verifier & phần dư"].p50_s == pytest.approx(1.0)
        assert sum(b.share_pct for b in rep.buckets) == pytest.approx(100.0, abs=0.05)

        md, payload = cr.render_markdown(
            bench_runs=[],
            live_batches=[],
            chat=None,
            finops=None,
            langfuse=rep,
            thresholds=cr.Thresholds(),
            n_per_day=10.0,
            m_per_day=50.0,
            diagnoses_per_fault=1.0,
            scenarios=[(10.0, 50.0)],
        )
        assert "secret-proj" not in md
        assert "SECRET_PROMPT" not in md
        assert "secret-proj" not in json.dumps(payload)

    def test_tier2_llm_latency_labeled_as_rca_plus_chat_and_no_fake_stages(self):
        b = cr.LiveBatch(
            batch="bd1",
            purpose="report",
            result="INSUFFICIENT",
            category="dev",
            n_injections=3,
            n_incidents=3,
            incidents_per_injection=1.0,
            cost_per_incident=cr.compute_stats([0.0018, 0.0016, 0.0031]),
            cost_per_injection=cr.compute_stats([0.0018, 0.0016, 0.0031]),
            diagnosis_s=cr.compute_stats([27.1, 31.5, 45.8]),
            rca_elapsed_s=cr.compute_stats([16.8, 21.1, 35.2]),
            measure_p90_s=54.4,
            stages_median_s={"alert_s": 94.3, "delivery_s": 10.0, "open_s": 0.1, "queue_to_diagnose_s": 0.2, "rca_elapsed_s": 21.1, "diagnosis_s": 31.5},
            iterations_p50=2.0,
            tokens_p50=18000.0,
            tokens_p90=24411.0,
            latest_at="2026-12-03T15:14:22Z",
        )
        fin = cr.FinOpsReport(
            source_label="snapshot",
            generated_at="2026-12-05T00:00:00Z",
            start="2026-12-01",
            end="2026-12-05",
            days=5,
            storage="postgres",
            unrecorded_events=0,
            totals=cr.FinOpsGroup("total", 0.01, 5, 0, 1000, 0, 100),
            by_day=[],
            by_component=[],
            by_kind=[],
            by_model=[],
            per_incident_usd={"count": 0, "p50": 0.0, "p90": 0.0, "max": 0.0},
            per_chat_question_usd={"count": 0, "p50": 0.0, "p90": 0.0, "max": 0.0},
            llm_latency_ms={"count": 5, "p50": 5000.0, "p90": 7000.0, "max": 8000.0},
            rca_mean_per_incident=None,
            warnings=[],
        )
        md, _ = cr.render_markdown(
            bench_runs=[],
            live_batches=[b],
            chat=None,
            finops=fin,
            langfuse=None,
            thresholds=cr.Thresholds(),
            n_per_day=10.0,
            m_per_day=50.0,
            diagnoses_per_fault=1.0,
            scenarios=[(10.0, 50.0)],
        )
        assert "gồm cả `rca` và `chat`, không phải chặng riêng của chẩn đoán" in md
        assert "load đề mù" not in md.lower()


# ---------------------------------------------------------------------------
# 5. Marker & Idempotency & CLI exit codes
# ---------------------------------------------------------------------------


class TestMarkerAndCLI:
    def test_append_then_idempotent_replace_preserves_surrounding(self):
        original = "# Header\n\n<!-- OTHER:BEGIN -->\nGiữ nguyên → ≤ ≥\n<!-- OTHER:END -->\n"
        first = cr.update_report_text(original, "## Cost\nNội dung 1\n")
        second = cr.update_report_text(first, "## Cost\nNội dung 1\n")
        assert first == second
        assert "<!-- OTHER:BEGIN -->\nGiữ nguyên → ≤ ≥\n<!-- OTHER:END -->" in first
        assert first.count(cr.BEGIN_MARKER) == 1
        assert first.count(cr.END_MARKER) == 1

        updated = cr.update_report_text(first, "## Cost\nNội dung 2\n")
        assert "Nội dung 2" in updated
        assert "Nội dung 1" not in updated
        assert "Giữ nguyên → ≤ ≥" in updated

    @pytest.mark.parametrize(
        "corrupted",
        [
            f"text {cr.BEGIN_MARKER} missing end",
            f"text {cr.END_MARKER} missing begin",
            f"{cr.END_MARKER}\n{cr.BEGIN_MARKER}",
            f"{cr.BEGIN_MARKER}\n{cr.BEGIN_MARKER}\n{cr.END_MARKER}",
        ],
    )
    def test_corrupted_markers_raise_value_error(self, corrupted: str):
        with pytest.raises(ValueError):
            cr.update_report_text(corrupted, "body")

    def test_cli_exit_2_on_bad_args_missing_files_or_broken_marker(self, tmp_path: Path):
        assert cr.main(["--root", str(tmp_path), "--no-report", "--incidents-per-day", "-1"]) == 2
        assert cr.main(["--root", str(tmp_path), "--no-report", "--diagnoses-per-fault", "0"]) == 2
        assert cr.main(["--root", str(tmp_path), "--no-report", "--scenarios", "bad"]) == 2
        assert cr.main(["--root", str(tmp_path), "--no-report", "--finops-json", str(tmp_path / "nope.json")]) == 2
        assert cr.main(["--root", str(tmp_path), "--no-report", "--langfuse-json", str(tmp_path / "nope.json")]) == 2

        bad_rep = tmp_path / "report.md"
        bad_rep.write_text(f"# X\n{cr.BEGIN_MARKER}\n", encoding="utf-8")
        assert cr.main(["--root", str(tmp_path), "--report", str(bad_rep)]) == 2


# ---------------------------------------------------------------------------
# 6. UTF-8 trên Windows & Smoke test trên dữ liệu thật của repo
# ---------------------------------------------------------------------------


class TestUtf8AndRealRepoSmoke:
    def test_utf8_roundtrip_on_windows_characters(self, tmp_path: Path):
        rep = tmp_path / "report.md"
        rep.write_text("# Báo cáo đánh giá — tiếng Việt → ≤ ≥ ×\n", encoding="utf-8", newline="\n")
        rc1 = cr.main(["--root", str(tmp_path), "--report", str(rep)])
        assert rc1 == 0
        c1 = rep.read_bytes()
        rc2 = cr.main(["--root", str(tmp_path), "--report", str(rep)])
        assert rc2 == 0
        c2 = rep.read_bytes()
        assert c1 == c2
        text = rep.read_text(encoding="utf-8")
        assert "tiếng Việt → ≤ ≥ ×" in text

    def test_smoke_real_repo_matches_verified_numbers_and_is_idempotent(self, tmp_path: Path, capsys):
        json_out = tmp_path / "out.json"
        rc1 = cr.main(["--root", str(REPO_ROOT), "--no-report", "--json-out", str(json_out)])
        assert rc1 == 0
        out1 = capsys.readouterr().out

        rc2 = cr.main(["--root", str(REPO_ROOT), "--no-report"])
        assert rc2 == 0
        out2 = capsys.readouterr().out
        assert out1 == out2

        data = json.loads(json_out.read_text(encoding="utf-8"))
        # Không lọt :free, mock, q1, g402
        for r in data["bench_runs"]:
            assert not r["model"].endswith(":free")
            assert r["model"] not in cr.MOCK_MODELS
        live_by_name = {b["batch"]: b for b in data["live_batches"]}
        assert "q1" not in live_by_name
        assert "g402" not in live_by_name

        # Hồi quy số thật b1: 18 incident / 14 tiêm, tổng $0.020804
        b1 = live_by_name["b1"]
        assert b1["n_injections"] == 14
        assert b1["n_incidents"] == 18
        assert b1["cost_per_incident"]["total"] == pytest.approx(0.020804, abs=1e-6)
        assert b1["diagnosis_s"]["p90"] == pytest.approx(37.3)

        # Hồi quy số thật bd1: nearest-rank p90 = 45.8 <= max 45.8
        bd1 = live_by_name["bd1"]
        assert bd1["diagnosis_s"]["p90"] == pytest.approx(45.8)
        assert bd1["diagnosis_s"]["p90"] <= bd1["diagnosis_s"]["max"]

        # Hồi quy chat live: nhóm đúng việc n=16 & toàn bộ n=27 (lượt chính thức G5-16, G6-24 09/12)
        chat = data["chat_eval"]
        assert chat["on_task"]["n"] == 16
        assert chat["on_task"]["mean"] == pytest.approx(0.000347, abs=1e-6)
        assert chat["on_task"]["p90"] == pytest.approx(0.000771, abs=1e-6)
        assert chat["all_cases"]["n"] == 27
        assert chat["all_cases"]["p50"] == pytest.approx(0.000263, abs=1e-6)
        assert chat["all_cases"]["p90"] == pytest.approx(0.000771, abs=1e-6)
