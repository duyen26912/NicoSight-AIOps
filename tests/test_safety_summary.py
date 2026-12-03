"""G5-12: `scripts/safety_summary.py` nhận cả ID 2 chữ số (S32) lẫn 3 chữ số (S100)."""

from scripts import safety_summary as ss


def test_spec_row_matches_two_and_three_digit_ids():
    assert ss._SPEC_ROW.match("| S32 | Vượt trần chi phí | x |").group(1) == "S32"
    assert ss._SPEC_ROW.match("| S100 | LLM lỗi | x |").group(1) == "S100"
    assert ss._SPEC_ROW.match("| S1 | quá ngắn | x |") is None


def test_test_id_matches_two_and_three_digit_ids():
    assert ss._TEST_ID.match("test_s32_x").group(1) == "32"
    assert ss._TEST_ID.match("test_s100_x").group(1) == "100"
    assert ss._TEST_ID.match("test_s1_x") is None


def test_outcomes_and_summary_parse_junit_with_both_widths(tmp_path):
    junit = tmp_path / "junit.xml"
    junit.write_text(
        '<testsuites><testsuite>'
        '<testcase name="test_s32_x"/>'
        '<testcase name="test_s100_x"/>'
        '<testcase name="test_s100_y"><failure message="boom"/></testcase>'
        '</testsuite></testsuites>', encoding="utf-8")
    spec = tmp_path / "SCENARIOS.md"
    spec.write_text("| S32 | cũ | x |\n| S100 | mới | x |\n| S101 | chưa có test | x |\n", encoding="utf-8")
    out = ss.test_outcomes(junit)
    assert set(out) == {"S32", "S100"} and len(out["S100"]) == 2
    _, rows = ss.summarize(junit, spec)
    assert {r[0]: r[2] for r in rows} == {"S32": "pass", "S100": "fail", "S101": "missing"}
