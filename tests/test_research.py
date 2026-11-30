import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from dealab.research import (  # noqa: E402
    CAP_FIXED_2026H2, NoteError, bid_price_scenarios, breakeven_discount, filter_notes, load_notes,
    parse_note, scenario_markdown, to_newsletter_markdown,
)

DATA = ROOT / "research" / "data"
GOOD = """---
title: 테스트 노트
date: 2026-12-31
issue: 99
tags: 해상풍력, ESS
summary: 요약
---
본문 *마크다운*
"""


def test_parse_ok():
    n = parse_note(GOOD, "t")
    assert n.issue == 99 and n.tags == ["해상풍력", "ESS"] and n.body.startswith("본문")
    assert n.date.isoformat() == "2026-12-31"


@pytest.mark.parametrize("bad, msg", [
    ("본문만", "front matter"),
    (GOOD.replace("issue: 99\n", ""), "issue"),
    (GOOD.replace("2026-12-31", "2026/12/31"), "YYYY-MM-DD"),
    (GOOD.replace("issue: 99", "issue: 아흔아홉"), "정수"),
])
def test_parse_errors(bad, msg):
    with pytest.raises(NoteError, match=msg):
        parse_note(bad, "t")


def test_duplicate_issue(tmp_path):
    (tmp_path / "a.md").write_text(GOOD, encoding="utf-8")
    (tmp_path / "b.md").write_text(GOOD.replace("테스트", "다른"), encoding="utf-8")
    with pytest.raises(NoteError, match="중복"):
        load_notes(tmp_path)


def test_repository_notes_valid_and_sorted():
    notes = load_notes()
    assert notes, "research/notes에 노트가 하나 이상 있어야 합니다"
    assert [n.date for n in notes] == sorted((n.date for n in notes), reverse=True)
    charts = json.loads((DATA / "charts.json").read_text(encoding="utf-8"))
    for n in notes:
        assert "## 출처" in n.body, f"{n.slug}: 출처 섹션 필수"
        for name in re.findall(r"<!--\s*chart:([\w-]+)\s*-->", n.body):
            assert name in charts and (DATA / f"{name}.csv").exists(), f"{n.slug}: 차트 {name} 데이터 없음"
        if "<!-- model -->" in n.body:
            assert n.model == "bid_price"


def test_filter():
    notes = load_notes()
    assert filter_notes(notes, ["ESS"]) and not filter_notes(notes, ["없는태그"])
    assert filter_notes(notes, query="호남")


def test_scenarios_monotonic_and_breakeven():
    rows = bid_price_scenarios()
    irrs = [r["equity_irr"] for r in rows]
    assert all(a > b for a, b in zip(irrs, irrs[1:])), "입찰가가 낮을수록 Equity IRR이 낮아야 함"
    assert rows[0]["bid_price"] == pytest.approx(CAP_FIXED_2026H2)
    assert all(r["min_dscr"] >= 1.30 - 1e-6 for r in rows)
    be = breakeven_discount(0.06)
    assert be is not None
    at = bid_price_scenarios(discounts=[be])[0]["equity_irr"]
    assert at == pytest.approx(0.06, abs=1e-4)
    cheaper = breakeven_discount(0.06, capex_per_mw=38)
    assert cheaper > be, "CAPEX가 낮으면 같은 목표 IRR에서 더 깎아 입찰할 수 있어야 함"


def test_newsletter_export():
    n = load_notes()[0]
    table = scenario_markdown(bid_price_scenarios(), CAP_FIXED_2026H2, 42.0)
    md = to_newsletter_markdown(n, [table])
    assert md.startswith(f"# {n.title}") and "투자자문을 제공하지 않습니다" in md and "| 0.0% |" in md


def test_page_smoke():
    st = pytest.importorskip("streamlit.testing.v1")
    at = st.AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60).run()
    at.switch_page("views/research_notes.py").run()
    assert not at.exception, at.exception
    assert any("모델 연결" in m.value for m in at.markdown)
    at.slider(key="rn_capex").set_value(36.0).run()
    assert not at.exception
    at.radio(key="rn_kind").set_value("부유식").run()
    assert not at.exception
